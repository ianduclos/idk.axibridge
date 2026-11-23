//! `magnetic_field` <- axibridge/sources/magnetic_field.py
//!
//! Softened planar pole-field routes traced with a midpoint step, an occupancy
//! grid that admits a route only when it mostly crosses new cells, optional
//! thinning near the poles, then one of three mark treatments (continuous,
//! chains, filings) and the magnets' outlines and N/S glyphs.
//!
//! Python details reproduced (aimed at bit-identical output, measured by
//! `parity/rsmag.py` and `parity.py magnetic_field`):
//! * `math.hypot` is CPython's (`pyfloat::hypot`), `(a - b) ** 2` is libm
//!   `pow(d, 2.0)` (`pyfloat::pow`, NOT always `d * d` on macOS);
//! * the seed jitter is numpy's `default_rng(seed).normal` (`gesture::nprandom`),
//!   the angles `np.linspace(..., endpoint=False)`, the frame seeds `np.arange`;
//! * the marks use numpy's `interp` (FMA), `cumsum` (a left fold),
//!   `linalg.norm` of a 1-D vector (Accelerate's `cblas_ddot`), and the filings'
//!   rotation `(mark - center) @ rotation.T` is the `cblas_dgemm` call numpy's
//!   `matmul` makes (RowMajor, NoTrans, Trans), so it is Accelerate's bits too.
//!
//! What is NOT Python's: speed. Routes are traced speculatively in parallel in
//! batches, then admitted in seed order against the occupancy grid exactly as
//! the sequential loop admits them (a trace depends only on its seed and the
//! scene, and occupancy only grows, so a seed already occupied at batch start is
//! skipped without tracing and every other one is re-checked in order). The
//! output does not depend on the thread count. The thinning's nearest-point
//! search runs on `d * d` and re-ranks the near-ties with the exact `pow` form.
//! Python's `report_progress` has no Rust equivalent (the registry has no
//! progress channel); a redraw takes milliseconds.
//!
//! Registered by default; `AXENGINE_RSMAG=0` (or false/off/no) leaves the id
//! unclaimed so the app falls back to the Python door ([`enabled`]).

use std::sync::OnceLock;

use rayon::prelude::*;
use serde_json::{json, Value};

use crate::fasthash::FxHashMap;
use crate::geom::{Layer, Path, PathDocument, Pt};
use crate::gesture::kitpros::arange;
use crate::gesture::npmath::{interp, linspace_open};
use crate::gesture::nprandom::Rng;
use crate::params::{as_list, ge_le, FromParams, Params};
use crate::pyfloat::{cos, hypot, max, min, pow, radians, sin};
use crate::registry::SourceModule;

/// `AXENGINE_RSMAG`: unset or anything but 0/false/off/no registers the Rust
/// port under `magnetic_field`. Read once per process.
pub fn enabled() -> bool {
    static ON: OnceLock<bool> = OnceLock::new();
    *ON.get_or_init(|| {
        std::env::var("AXENGINE_RSMAG")
            .map(|v| !matches!(v.trim().to_ascii_lowercase().as_str(), "0" | "false" | "off" | "no"))
            .unwrap_or(true)
    })
}

const STEP: f64 = 0.42;
const SOFTENING_SQ: f64 = 0.7 * 0.7; // 0.7**2 == 0.48999999999999994 either way
const POLE_BODY_RADIUS: f64 = 4.0;
const HIDDEN_POLE_CORE_RADIUS: f64 = 0.7;
const TRACE_STEPS: usize = 2200;
const OCCUPANCY_PITCH: f64 = 0.9;
const MAX_OUTPUT_POINTS: usize = 500_000;
const POLE_SPACING_ZONE_RADIUS: f64 = 12.0;
const INK: &str = "#100f0f";

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Kind {
    Bar,
    North,
    South,
}

#[derive(Clone, Debug)]
pub struct Magnet {
    pub kind: Kind,
    pub x: f64,
    pub y: f64,
    pub rotation: f64,
    pub length: f64,
    pub thickness: f64,
    pub strength: f64,
    pub flipped: bool,
}

fn default_magnets_json() -> Value {
    let m = |x: f64| {
        json!({"kind": "bar", "x": x, "y": 85.0, "rotation": 0.0, "length": 48.0, "thickness": 12.0,
               "strength": 1.0, "flipped": false, "locked": false})
    };
    json!([m(70.0), m(170.0)])
}

fn need_object<'a>(name: &str, v: &'a Value) -> Result<&'a Value, String> {
    if v.is_object() { Ok(v) } else { Err(format!("{name}: not an object: {v}")) }
}

/// `Magnet(**item)`: extra="forbid", bounded fields.
fn read_magnet(v: &Value) -> Result<Magnet, String> {
    let mut r = Params::new(need_object("magnet", v)?)?;
    let kind = match r.choice("kind", "bar", &["bar", "north", "south"])?.as_str() {
        "bar" => Kind::Bar,
        "north" => Kind::North,
        _ => Kind::South,
    };
    let m = Magnet {
        kind,
        x: r.float("x", 70.0, ge_le(0.0, 300.0))?,
        y: r.float("y", 85.0, ge_le(0.0, 218.0))?,
        rotation: r.float("rotation", 0.0, ge_le(-180.0, 180.0))?,
        length: r.float("length", 48.0, ge_le(8.0, 80.0))?,
        thickness: r.float("thickness", 12.0, ge_le(4.0, 24.0))?,
        strength: r.float("strength", 1.0, ge_le(0.1, 3.0))?,
        flipped: r.bool("flipped", false)?,
    };
    r.bool("locked", false)?;
    r.forbid_extra()?;
    Ok(m)
}

fn read_magnets(name: &str, v: &Value, max_len: Option<usize>) -> Result<Vec<Magnet>, String> {
    let a = as_list(name, v)?;
    if let Some(n) = max_len {
        if a.len() > n {
            return Err(format!("{name}: at most {n} items"));
        }
    }
    a.iter().map(read_magnet).collect()
}

/// `MagnetSize(**item)`: both fields required.
fn read_size(v: &Value) -> Result<(), String> {
    let mut r = Params::new(need_object("preset size", v)?)?;
    r.float_required("length", ge_le(8.0, 80.0))?;
    r.float_required("thickness", ge_le(4.0, 24.0))?;
    r.forbid_extra()
}

pub struct MagneticFieldParams {
    pub width: f64,
    pub height: f64,
    pub density: i64,
    pub style: String,
    pub show_magnets: bool,
    pub keep_silhouettes: bool,
    pub remove_escaping: bool,
    pub seed: i64,
    pub magnets: Vec<Magnet>,
    pub pole_spacing: f64,
}

/// `check_fit` of `validate_recipe`: the body inside the frame (1e-9 slack).
fn check_fit(m: &Magnet, w: f64, h: f64, label: &str) -> Result<(), String> {
    let eps = 1e-9;
    let (xe, ye) = if m.kind == Kind::Bar {
        let angle = radians(m.rotation);
        let (c, s) = (cos(angle).abs(), sin(angle).abs());
        (c * m.length * 0.5 + s * m.thickness * 0.5, s * m.length * 0.5 + c * m.thickness * 0.5)
    } else {
        (POLE_BODY_RADIUS, POLE_BODY_RADIUS)
    };
    if m.x - xe < -eps || m.x + xe > w + eps || m.y - ye < -eps || m.y + ye > h + eps {
        return Err(format!("{label} body must stay inside the frame"));
    }
    Ok(())
}

impl FromParams for MagneticFieldParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        let width = r.float("width", 240.0, ge_le(40.0, 300.0))?;
        let height = r.float("height", 170.0, ge_le(40.0, 218.0))?;
        let density = r.int("density", 72, ge_le(24.0, 100.0))?;
        let style = r.choice("style", "continuous", &["continuous", "chains", "filings"])?;
        let show_magnets = r.bool("show_magnets", true)?;
        let keep_silhouettes = r.bool("keep_silhouettes", true)?;
        let remove_escaping = r.bool("remove_escaping", false)?;
        let seed = r.int("seed", 90826, ge_le(0.0, 2_147_483_647.0))?;
        let magnets = match r.raw("magnets", "list", default_magnets_json()) {
            None => read_magnets("magnets", &default_magnets_json(), None)?,
            Some(v) => read_magnets("magnets", v, Some(16))?,
        };
        let smin = r.float("scatter_strength_min", 1.0, ge_le(0.1, 3.0))?;
        let smax = r.float("scatter_strength_max", 1.0, ge_le(0.1, 3.0))?;
        let presets: Vec<Option<Vec<Magnet>>> = match r.raw("presets", "list", json!([null, null, null, null])) {
            None => vec![None, None, None, None],
            Some(v) => {
                let a = as_list("presets", v)?;
                if a.len() != 4 {
                    return Err(format!("presets: exactly 4 items, got {}", a.len()));
                }
                a.iter().map(|p| if p.is_null() { Ok(None) } else { read_magnets("presets", p, None).map(Some) })
                    .collect::<Result<_, _>>()?
            }
        };
        let preset_sizes: Option<usize> = match r.raw("preset_sizes", "list", Value::Null) {
            None | Some(Value::Null) => None,
            Some(v) => {
                let a = as_list("preset_sizes", v)?;
                if a.len() > 16 {
                    return Err("preset_sizes: at most 16 items".into());
                }
                for s in a {
                    read_size(s)?;
                }
                Some(a.len())
            }
        };
        r.float("mix_x", 0.0, ge_le(0.0, 1.0))?;
        r.float("mix_y", 0.0, ge_le(0.0, 1.0))?;
        let mix_active = r.bool("mix_active", false)?;
        let pole_spacing = r.float("pole_spacing", 0.0, ge_le(0.0, 3.0))?;
        r.forbid_extra()?;

        // validate_recipe
        if smin > smax {
            return Err("scatter strength minimum must not exceed maximum".into());
        }
        if mix_active && presets.iter().any(Option::is_none) {
            return Err("active mixing requires all four presets".into());
        }
        if preset_sizes.is_some_and(|n| n != magnets.len()) {
            return Err("preset sizes must have the current magnet count".into());
        }
        for (i, m) in magnets.iter().enumerate() {
            check_fit(m, width, height, &format!("magnet {i}"))?;
        }
        for (pi, preset) in presets.iter().enumerate() {
            let Some(preset) = preset else { continue };
            if preset.len() != magnets.len() {
                return Err(format!("preset {pi} must have the current magnet count"));
            }
            for (mi, (cur, cap)) in magnets.iter().zip(preset).enumerate() {
                if (cap.kind, cap.flipped) != (cur.kind, cur.flipped) {
                    return Err(format!("preset {pi} magnet {mi} kind and flipped must match the current magnet"));
                }
                check_fit(cap, width, height, &format!("preset {pi} magnet {mi}"))?;
            }
        }
        Ok(MagneticFieldParams {
            width, height, density, style, show_magnets, keep_silhouettes, remove_escaping, seed, magnets,
            pole_spacing,
        })
    }
}

// ---------------------------------------------------------------------------
// the scene
// ---------------------------------------------------------------------------

struct Bar {
    cx: f64,
    cy: f64,
    ux: f64,
    uy: f64,
    vx: f64,
    vy: f64,
    half_length: f64,
    half_thickness: f64,
}

struct Scene {
    width: f64,
    height: f64,
    bars: Vec<Bar>,
    circles: Vec<(f64, f64, f64)>,
    /// `(radius + padding) ** 2` per circle, per [`Pad`]
    circle_r2: Vec<[f64; 3]>,
    poles: Vec<(f64, f64, f64)>,
}

fn scene(p: &MagneticFieldParams) -> Scene {
    let mut bars = Vec::new();
    let mut circles = Vec::new();
    let mut poles = Vec::new();
    for m in &p.magnets {
        let charge = m.strength;
        if m.kind == Kind::Bar {
            let angle = radians(m.rotation);
            let (ux, uy) = (cos(angle), sin(angle));
            let bar = Bar {
                cx: m.x, cy: m.y, ux, uy, vx: -uy, vy: ux,
                half_length: m.length * 0.5, half_thickness: m.thickness * 0.5,
            };
            let neg = if m.flipped { -1.0 } else { 1.0 };
            poles.push((m.x - bar.half_length * ux, m.y - bar.half_length * uy, neg * charge));
            poles.push((m.x + bar.half_length * ux, m.y + bar.half_length * uy, -neg * charge));
            bars.push(bar);
        } else {
            circles.push((m.x, m.y, POLE_BODY_RADIUS));
            poles.push((m.x, m.y, if m.kind == Kind::North { charge } else { -charge }));
        }
    }
    if !p.show_magnets && !p.keep_silhouettes {
        bars.clear();
        circles = poles.iter().map(|&(x, y, _)| (x, y, HIDDEN_POLE_CORE_RADIUS)).collect();
    }
    let circle_r2 = circles.iter().map(|&(_, _, r)| PADS.map(|pad| pow(r + pad, 2.0))).collect();
    Scene { width: p.width, height: p.height, bars, circles, circle_r2, poles }
}

/// The paddings `_inside` is called with: tracing, seeds, marks.
#[derive(Clone, Copy)]
enum Pad {
    Trace = 0,
    Seed = 1,
    Mark = 2,
}
const PADS: [f64; 3] = [0.18, 0.3, 0.12];

/// `_inside(x, y, scene, padding)`. The circle test is Python's `(x - cx) ** 2 + (y - cy) ** 2
/// <= (radius + padding) ** 2` (libm `pow`): decided by `d * d` when it is clearly on one side,
/// by the exact `pow` form only within 1e-12 of the boundary (`pow(d, 2)` is within an ulp of `d * d`).
#[inline]
fn inside(x: f64, y: f64, s: &Scene, pad: Pad) -> bool {
    let padding = PADS[pad as usize];
    for b in &s.bars {
        let (dx, dy) = (x - b.cx, y - b.cy);
        if (dx * b.ux + dy * b.uy).abs() <= b.half_length + padding
            && (dx * b.vx + dy * b.vy).abs() <= b.half_thickness + padding
        {
            return true;
        }
    }
    s.circles.iter().zip(&s.circle_r2).any(|(&(cx, cy, _), r2)| {
        let r2 = r2[pad as usize];
        let (dx, dy) = (x - cx, y - cy);
        let d = dx * dx + dy * dy;
        if d < r2 * (1.0 - 1e-12) {
            true
        } else if d > r2 * (1.0 + 1e-12) {
            false
        } else {
            pow(dx, 2.0) + pow(dy, 2.0) <= r2
        }
    })
}

/// `_field(x, y, poles)`: the unit field direction, None where it vanishes.
#[inline]
fn field(x: f64, y: f64, poles: &[(f64, f64, f64)]) -> Option<(f64, f64)> {
    let (mut bx, mut by) = (0.0, 0.0);
    for &(px, py, charge) in poles {
        let (dx, dy) = (x - px, y - py);
        let inv = charge / (dx * dx + dy * dy + SOFTENING_SQ);
        bx += dx * inv;
        by += dy * inv;
    }
    let mag = hypot(bx, by);
    if mag <= 1e-9 || !mag.is_finite() {
        return None;
    }
    Some((bx / mag, by / mag))
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
enum End {
    Body,
    Boundary,
    Null,
    Turn,
    Loop,
    StepLimit,
}

/// `_trace(seed, direction, scene)`.
fn trace(seed: Pt, direction: f64, s: &Scene) -> (Vec<Pt>, End) {
    let (mut x, mut y) = seed;
    let mut pts: Vec<Pt> = Vec::with_capacity(256);
    pts.push((x, y));
    for _ in 0..TRACE_STEPS {
        let Some((fx, fy)) = field(x, y, &s.poles) else { return (pts, End::Null) };
        let midx = x + direction * STEP * 0.5 * fx;
        let midy = y + direction * STEP * 0.5 * fy;
        let Some((mfx, mfy)) = field(midx, midy, &s.poles) else { return (pts, End::Null) };
        let nextx = x + direction * STEP * mfx;
        let nexty = y + direction * STEP * mfy;
        if !(nextx.is_finite() && nexty.is_finite()) {
            return (pts, End::Null);
        }
        if inside(nextx, nexty, s, Pad::Trace) {
            return (pts, End::Body);
        }
        if !(0.0 <= nextx && nextx <= s.width && 0.0 <= nexty && nexty <= s.height) {
            let (dx, dy) = (nextx - x, nexty - y);
            let mut fraction = 1.0;
            if nextx < 0.0 && dx != 0.0 {
                fraction = min(fraction, -x / dx);
            } else if nextx > s.width && dx != 0.0 {
                fraction = min(fraction, (s.width - x) / dx);
            }
            if nexty < 0.0 && dy != 0.0 {
                fraction = min(fraction, -y / dy);
            } else if nexty > s.height && dy != 0.0 {
                fraction = min(fraction, (s.height - y) / dy);
            }
            let endx = min(s.width, max(0.0, x + fraction * dx));
            let endy = min(s.height, max(0.0, y + fraction * dy));
            if (endx, endy) != *pts.last().unwrap() {
                pts.push((endx, endy));
            }
            return (pts, End::Boundary);
        }
        if pts.len() > 12 {
            let (prx, pry) = pts[pts.len() - 2];
            if (nextx - x) * (x - prx) + (nexty - y) * (y - pry) < 0.0 {
                return (pts, End::Turn);
            }
        }
        pts.push((nextx, nexty));
        x = nextx;
        y = nexty;
        if pts.len() > 40 {
            let (ox, oy) = pts[pts.len() - 30];
            if hypot(x - ox, y - oy) < STEP * 2.0 {
                return (pts, End::Loop);
            }
        }
    }
    (pts, End::StepLimit)
}

/// `_route_seeds(scene, density, seed)`.
fn route_seeds(s: &Scene, density: i64, seed: i64) -> Vec<Pt> {
    let mut rng = Rng::from_int(seed as u128);
    let mut seeds = Vec::new();
    let angles = linspace_open(0.0, 2.0 * std::f64::consts::PI, density as usize);
    for &(x, y, _) in &s.poles {
        for &angle in &angles {
            let varied = angle + rng.normal(0.0, 0.006);
            let (sx, sy) = (x + 9.0 * cos(varied), y + 9.0 * sin(varied));
            if 0.0 <= sx && sx <= s.width && 0.0 <= sy && sy <= s.height {
                seeds.push((sx, sy));
            }
        }
    }
    for x in arange(2.0, s.width, 4.4) {
        seeds.push((x, 0.02));
        seeds.push((x, s.height - 0.02));
    }
    for y in arange(2.0, s.height, 4.4) {
        seeds.push((0.02, y));
        seeds.push((s.width - 0.02, y));
    }
    seeds
}

struct Route {
    points: Vec<Pt>,
    touches_boundary: bool,
}

struct Grid {
    rows: usize,
    columns: usize,
    occupied: Vec<bool>,
}

impl Grid {
    #[inline]
    fn cell(&self, (x, y): Pt) -> usize {
        // int() truncates toward zero; min/max as Python's on ints
        let ix = ((x / OCCUPANCY_PITCH) as i64).max(0).min(self.columns as i64 - 1) as usize;
        let iy = ((y / OCCUPANCY_PITCH) as i64).max(0).min(self.rows as i64 - 1) as usize;
        iy * self.columns + ix
    }
}

/// Seeds traced per speculative batch: one at a time on one thread (nothing is traced in vain),
/// else a few per thread. The output never depends on it.
fn batch() -> usize {
    match std::env::var("AXENGINE_RSMAG_BATCH").ok().and_then(|v| v.parse().ok()) {
        Some(b) => std::cmp::max(1, b),
        None => {
            let t = rayon::current_num_threads();
            if t <= 1 { 1 } else { 128 }
        }
    }
}

/// `_trace_routes(scene, density, seed)`.
fn trace_routes(s: &Scene, density: i64, seed: i64) -> Vec<Route> {
    trace_routes_batched(s, density, seed, batch())
}

fn trace_routes_batched(s: &Scene, density: i64, seed: i64, step: usize) -> Vec<Route> {
    let seeds = route_seeds(s, density, seed);
    let rows = (s.height / OCCUPANCY_PITCH) as usize + 2;
    let columns = (s.width / OCCUPANCY_PITCH) as usize + 2;
    let mut g = Grid { rows, columns, occupied: vec![false; rows * columns] };
    let mut routes = Vec::new();
    let mut output_points = 0usize;
    // a seed inside a body is skipped whatever the occupancy
    let live: Vec<usize> = (0..seeds.len()).filter(|&i| !inside(seeds[i].0, seeds[i].1, s, Pad::Seed)).collect();
    let mut at = 0;
    let (mut n_traced, mut n_kept) = (0usize, 0usize);
    while at < live.len() {
        let end = (at + step).min(live.len());
        // seeds already occupied now stay occupied: skip them without tracing
        let todo: Vec<usize> = live[at..end].iter().copied().filter(|&i| !g.occupied[g.cell(seeds[i])]).collect();
        let traced: Vec<(usize, Vec<Pt>, bool)> = todo
            .par_iter()
            .map(|&i| {
                let start = seeds[i];
                let (left, le) = trace(start, -1.0, s);
                let (right, re) = trace(start, 1.0, s);
                let mut pts = Vec::with_capacity(left.len() - 1 + right.len());
                pts.extend(left[1..].iter().rev());
                pts.extend_from_slice(&right);
                (i, pts, le == End::Boundary || re == End::Boundary)
            })
            .collect();
        n_traced += traced.len();
        for (i, pts, touches_boundary) in traced {
            if g.occupied[g.cell(seeds[i])] {
                continue;
            }
            if pts.len() < 18 {
                continue;
            }
            let cells: Vec<usize> = pts.iter().map(|&p| g.cell(p)).collect();
            let hit = cells.iter().filter(|&&c| g.occupied[c]).count();
            if hit as f64 / cells.len() as f64 > 0.42 {
                continue;
            }
            if output_points + pts.len() > MAX_OUTPUT_POINTS {
                return routes;
            }
            for &c in &cells {
                g.occupied[c] = true;
            }
            output_points += pts.len();
            n_kept += 1;
            routes.push(Route { points: pts, touches_boundary });
        }
        at = end;
    }
    if std::env::var_os("AXENGINE_RSMAG_STATS").is_some() {
        eprintln!("rsmag: {} seeds, {} live, {} traced, {} kept (batch {step})", seeds.len(), live.len(), n_traced, n_kept);
    }
    routes
}

/// `(a - px) ** 2 + (b - py) ** 2` as Python computes it.
#[inline]
fn dist_sq_py((x, y): Pt, px: f64, py: f64) -> f64 {
    pow(x - px, 2.0) + pow(y - py, 2.0)
}

/// `min(points, key=dist_sq_py)`: the first point at the exact minimum. The
/// scan uses `d * d` (within an ulp of `pow`), then the near-ties re-rank exactly.
fn nearest(points: &[Pt], px: f64, py: f64) -> Pt {
    let fast = |&(x, y): &Pt| {
        let (dx, dy) = (x - px, y - py);
        dx * dx + dy * dy
    };
    let best = points.iter().map(fast).fold(f64::INFINITY, f64::min);
    let tol = best * 1e-12 + 1e-300;
    let mut out: Option<(Pt, f64)> = None;
    for p in points {
        if fast(p) <= best + tol {
            let d = dist_sq_py(*p, px, py);
            if out.is_none_or(|(_, od)| d < od) {
                out = Some((*p, d));
            }
        }
    }
    out.unwrap().0
}

/// `_thin_routes_near_poles(routes, scene, spacing)`.
fn thin_routes_near_poles(routes: Vec<Route>, s: &Scene, spacing: f64) -> Vec<Route> {
    if spacing <= 0.0 || routes.is_empty() || s.poles.is_empty() {
        return routes;
    }
    let zone_sq = pow(POLE_SPACING_ZONE_RADIUS, 2.0);
    let spacing_sq = pow(spacing, 2.0);
    let cell_size = max(spacing, 1e-6);
    let key = |v: f64| (v / cell_size).floor() as i64;
    // each route's anchors, in parallel (they depend on the route alone)
    let anchors: Vec<Vec<(usize, f64, f64)>> = routes
        .par_iter()
        .map(|r| {
            s.poles.iter().enumerate().filter_map(|(pi, &(px, py, _))| {
                let (ax, ay) = nearest(&r.points, px, py);
                (dist_sq_py((ax, ay), px, py) <= zone_sq).then_some((pi, ax, ay))
            }).collect()
        })
        .collect();
    let mut occupied: Vec<FxHashMap<(i64, i64), Vec<Pt>>> = vec![FxHashMap::default(); s.poles.len()];
    let mut kept = Vec::new();
    for (route, anchors) in routes.into_iter().zip(anchors) {
        let crowded = anchors.iter().any(|&(pi, ax, ay)| {
            let (cx, cy) = (key(ax), key(ay));
            (-1..=1).any(|ox| (-1..=1).any(|oy| {
                occupied[pi].get(&(cx + ox, cy + oy)).is_some_and(|v| {
                    v.iter().any(|&(qx, qy)| pow(ax - qx, 2.0) + pow(ay - qy, 2.0) < spacing_sq)
                })
            }))
        });
        if crowded {
            continue;
        }
        for &(pi, ax, ay) in &anchors {
            occupied[pi].entry((key(ax), key(ay))).or_default().push((ax, ay));
        }
        kept.push(route);
    }
    kept
}

// ---------------------------------------------------------------------------
// marks
// ---------------------------------------------------------------------------

/// `(float(np.interp(v, arc, xs)), float(np.interp(v, arc, ys)))` for one scalar `v` (numpy's
/// `interp` with `len(xp) > 1 == len(x)`: no slope table, the slope of the bracketing segment,
/// FMA-contracted; the same arithmetic as `npmath::interp`, without its allocations).
#[inline]
fn interp_xy(v: f64, arc: &[f64], xs: &[f64], ys: &[f64]) -> Pt {
    let n = arc.len();
    if n < 2 {
        return (interp(&[v], arc, xs)[0], interp(&[v], arc, ys)[0]);
    }
    if v.is_nan() {
        return (v, v);
    }
    if v > arc[n - 1] {
        return (xs[n - 1], ys[n - 1]);
    }
    if v < arc[0] {
        return (xs[0], ys[0]);
    }
    let j = arc.partition_point(|&a| a <= v) - 1;
    if j == n - 1 || arc[j] == v {
        return (xs[j], ys[j]);
    }
    let one = |fp: &[f64]| {
        let slope = (fp[j + 1] - fp[j]) / (arc[j + 1] - arc[j]);
        let mut r = slope.mul_add(v - arc[j], fp[j]);
        if r.is_nan() {
            r = slope.mul_add(v - arc[j + 1], fp[j + 1]);
            if r.is_nan() && fp[j] == fp[j + 1] {
                r = fp[j];
            }
        }
        r
    };
    (one(xs), one(ys))
}

/// `_portion(path, arc, start, end)`: the interpolated ends around the vertices with
/// `start < arc < end` (a contiguous run: `arc` never decreases).
fn portion(xs: &[f64], ys: &[f64], arc: &[f64], start: f64, end: f64) -> Vec<Pt> {
    let lo = arc.partition_point(|&a| a <= start);
    let hi = arc.partition_point(|&a| a < end).max(lo);
    let mut out = Vec::with_capacity(hi - lo + 2);
    out.push(interp_xy(start, arc, xs, ys));
    out.extend((lo..hi).map(|i| (xs[i], ys[i])));
    out.push(interp_xy(end, arc, xs, ys));
    out
}

/// `np.linalg.norm(v)` of a 2-vector: `sqrt(v.dot(v))` (Accelerate's ddot).
#[inline]
fn norm2(dx: f64, dy: f64) -> f64 {
    let v = [dx, dy];
    crate::gesture::accel::dot(&v, &v).sqrt()
}

#[cfg(target_os = "macos")]
mod blas {
    pub const ROW_MAJOR: i32 = 101;
    pub const NO_TRANS: i32 = 111;
    pub const TRANS: i32 = 112;
    #[link(name = "Accelerate", kind = "framework")]
    extern "C" {
        #[link_name = "cblas_dgemm$NEWLAPACK$ILP64"]
        pub fn cblas_dgemm(order: i32, ta: i32, tb: i32, m: i64, n: i64, k: i64, alpha: f64, a: *const f64,
                           lda: i64, b: *const f64, ldb: i64, beta: f64, c: *mut f64, ldc: i64);
    }
}

/// `(mark - center) @ rotation.T + center` for an (n, 2) mark, n >= 2: numpy's
/// matmul matrix-matrix case, `cblas_dgemm(RowMajor, NoTrans, Trans, n, 2, 2, 1,
/// a, 2, rotation, 2, 0, c, 2)` (rotation.T is a Fortran-order view).
fn rotate_about(mark: &mut [Pt], center: Pt, cosine: f64, sine: f64) {
    let n = mark.len();
    let a: Vec<f64> = mark.iter().flat_map(|&(x, y)| [x - center.0, y - center.1]).collect();
    let rot = [cosine, -sine, sine, cosine];
    #[cfg(target_os = "macos")]
    let c = {
        let mut c = vec![0.0; 2 * n];
        // SAFETY: a is n x 2 (lda 2), rot 2 x 2 (ldb 2), c n x 2 (ldc 2)
        unsafe {
            blas::cblas_dgemm(blas::ROW_MAJOR, blas::NO_TRANS, blas::TRANS, n as i64, 2, 2, 1.0, a.as_ptr(), 2,
                              rot.as_ptr(), 2, 0.0, c.as_mut_ptr(), 2);
        }
        c
    };
    #[cfg(not(target_os = "macos"))]
    let c: Vec<f64> = (0..n)
        .flat_map(|i| [a[2 * i] * rot[0] + a[2 * i + 1] * rot[1], a[2 * i] * rot[2] + a[2 * i + 1] * rot[3]])
        .collect();
    for (i, p) in mark.iter_mut().enumerate() {
        *p = (c[2 * i] + center.0, c[2 * i + 1] + center.1);
    }
}

/// `mark.mean(axis=0)`: a sequential sum per column (the reduction is the outer loop), / n.
fn mean_rows(mark: &[Pt]) -> Pt {
    let (mut sx, mut sy) = mark[0];
    for &(x, y) in &mark[1..] {
        sx += x;
        sy += y;
    }
    (sx / mark.len() as f64, sy / mark.len() as f64)
}

/// `np.clip(v, 0.0, hi)`: `_NPY_MIN(_NPY_MAX(v, 0), hi)` with numpy's `a > b ? a : b`.
#[inline]
fn np_clip(v: f64, hi: f64) -> f64 {
    let t = if v.is_nan() || v > 0.0 { v } else { 0.0 };
    if t.is_nan() || t < hi { t } else { hi }
}

/// `np.linalg.norm(np.diff(mark, axis=0), axis=1).sum()` (`segs` is scratch).
fn ink_length(mark: &[Pt], segs: &mut Vec<f64>) -> f64 {
    segs.clear();
    segs.extend(mark.windows(2).map(|w| {
        let (dx, dy) = (w[1].0 - w[0].0, w[1].1 - w[0].1);
        (dx * dx + dy * dy).sqrt()
    }));
    crate::gesture::npmath::sum(segs)
}

/// `_texture(routes, style, scene, seed)`.
fn texture(routes: Vec<Route>, style: &str, s: &Scene, seed: i64) -> Vec<Vec<Pt>> {
    if style == "continuous" {
        return routes.into_iter().map(|r| r.points).collect();
    }
    let chains = style == "chains";
    let mut rng = Rng::from_int((seed + if chains { 1 } else { 2 }) as u128);
    let mut marks = Vec::new();
    let mut segs = Vec::new();
    for (route_index, route) in routes.iter().enumerate() {
        let xs: Vec<f64> = route.points.iter().map(|p| p.0).collect();
        let ys: Vec<f64> = route.points.iter().map(|p| p.1).collect();
        let mut arc = Vec::with_capacity(xs.len());
        arc.push(0.0);
        let mut acc = 0.0;
        for i in 1..xs.len() {
            let (dx, dy) = (xs[i] - xs[i - 1], ys[i] - ys[i - 1]);
            let d = (dx * dx + dy * dy).sqrt();
            acc = if i == 1 { d } else { acc + d };
            arc.push(acc);
        }
        let total = *arc.last().unwrap();
        let mut position = rng.uniform(0.0, 1.8);
        while position < total - 0.15 {
            let (x, y) = interp_xy(position, &arc, &xs, &ys);
            let patch = (sin(x * 0.072 + y * 0.043) + sin(y * 0.119 - x * 0.028) + 2.0) / 4.0;
            let (length, gap, mut mark);
            if chains {
                let mut l = rng.uniform(0.28, 1.8) * (0.55 + patch * 1.3);
                gap = rng.uniform(0.18, 0.95) * (1.35 - patch * 0.7);
                if rng.random() < 0.045 {
                    l *= 3.8;
                }
                length = l;
                mark = portion(&xs, &ys, &arc, position, min(total, position + length));
                let (a, b) = (mark[0], *mark.last().unwrap());
                let (dx, dy) = (b.0 - a.0, b.1 - a.1);
                let norm = norm2(dx, dy);
                if norm > 0.0 {
                    let (nx, ny) = (-dy / norm, dx / norm);
                    let shift = 0.09 * sin(position * 0.65 + route_index as f64 * 1.7) + rng.normal(0.0, 0.045);
                    let (ox, oy) = (nx * shift, ny * shift);
                    for p in mark.iter_mut() {
                        *p = (p.0 + ox, p.1 + oy);
                    }
                }
            } else {
                length = rng.uniform(0.32, 1.32) * (0.8 + patch * 0.8);
                gap = rng.uniform(0.6, 1.9);
                mark = portion(&xs, &ys, &arc, position, min(total, position + length));
                let (a, b) = (mark[0], *mark.last().unwrap());
                let (dx, dy) = (b.0 - a.0, b.1 - a.1);
                let norm = norm2(dx, dy);
                if norm > 0.0 {
                    let (nx, ny) = (-dy / norm, dx / norm);
                    let k = rng.normal(0.0, 0.58);
                    let (ox, oy) = (nx * k, ny * k);
                    for p in mark.iter_mut() {
                        *p = (p.0 + ox, p.1 + oy);
                    }
                    let theta = rng.normal(0.0, 0.13);
                    let (cosine, sine) = (cos(theta), sin(theta));
                    let center = mean_rows(&mark);
                    rotate_about(&mut mark, center, cosine, sine);
                }
            }
            for p in mark.iter_mut() {
                p.0 = np_clip(p.0, s.width);
                p.1 = np_clip(p.1, s.height);
            }
            if !mark.iter().any(|&(px, py)| inside(px, py, s, Pad::Mark)) && ink_length(&mark, &mut segs) > 0.08 {
                marks.push(mark);
            }
            position += length + gap;
        }
    }
    marks
}

// ---------------------------------------------------------------------------
// annotations
// ---------------------------------------------------------------------------

#[allow(clippy::too_many_arguments)]
fn glyph(north: bool, x: f64, y: f64, ux: f64, uy: f64, vx: f64, vy: f64, hw: f64, hh: f64) -> Vec<Vec<Pt>> {
    let world = |lx: f64, ly: f64| (x + lx * ux + ly * vx, y + lx * uy + ly * vy);
    let local: Vec<Vec<Pt>> = if north {
        vec![vec![(-1.0, 1.0), (-1.0, -1.0)], vec![(-1.0, -1.0), (1.0, 1.0)], vec![(1.0, 1.0), (1.0, -1.0)]]
    } else {
        vec![vec![(1.0, -1.0), (-0.44, -1.0), (-1.0, -0.56), (-1.0, -0.16), (1.0, 0.16), (1.0, 0.56),
                  (0.44, 1.0), (-1.0, 1.0)]]
    };
    local.into_iter().map(|st| st.into_iter().map(|(px, py)| world(px * hw, py * hh)).collect()).collect()
}

fn annotations(p: &MagneticFieldParams) -> Vec<Path> {
    let mut paths = Vec::new();
    let mut add = |pts: Vec<Pt>| {
        let mut clipped: Vec<Pt> = Vec::with_capacity(pts.len());
        for (x, y) in pts {
            let q = (min(p.width, max(0.0, x)), min(p.height, max(0.0, y)));
            if clipped.last() != Some(&q) {
                clipped.push(q);
            }
        }
        if clipped.len() >= 2 && clipped.windows(2).any(|w| w[0] != w[1]) {
            paths.push(Path::new(clipped, false));
        }
    };
    for m in &p.magnets {
        if m.kind == Kind::Bar {
            let angle = radians(m.rotation);
            let (ux, uy) = (cos(angle), sin(angle));
            let (vx, vy) = (-uy, ux);
            let (hl, ht) = (m.length * 0.5, m.thickness * 0.5);
            let mut corners: Vec<Pt> = [(-1.0, -1.0), (1.0, -1.0), (1.0, 1.0), (-1.0, 1.0)]
                .iter()
                .map(|&(su, sv): &(f64, f64)| {
                    (m.x + su * hl * ux + sv * ht * vx, m.y + su * hl * uy + sv * ht * vy)
                })
                .collect();
            corners.push(corners[0]);
            add(corners);
            let neg_north = !m.flipped; // negative end: "S" if flipped else "N"
            let label_offset = min(17.0, hl * 0.65);
            let ghw = min(1.6, max(0.5, hl - label_offset - 0.4));
            let ghh = min(2.5, max(0.5, ht - 0.4));
            for (sign, north) in [(-1.0, neg_north), (1.0, !neg_north)] {
                let lx = m.x + sign * label_offset * ux;
                let ly = m.y + sign * label_offset * uy;
                for st in glyph(north, lx, ly, ux, uy, vx, vy, ghw, ghh) {
                    add(st);
                }
            }
        } else {
            let mut outline: Vec<Pt> = (0..24)
                .map(|i| {
                    let a = i as f64 * 2.0 * std::f64::consts::PI / 24.0;
                    (m.x + POLE_BODY_RADIUS * cos(a), m.y + POLE_BODY_RADIUS * sin(a))
                })
                .collect();
            outline.push(outline[0]);
            add(outline);
            for st in glyph(m.kind == Kind::North, m.x, m.y, 1.0, 0.0, 0.0, 1.0, 1.6, 2.5) {
                add(st);
            }
        }
    }
    paths
}

pub struct MagneticField;

impl SourceModule for MagneticField {
    type P = MagneticFieldParams;
    const ID: &'static str = "magnetic_field";

    fn generate(p: &MagneticFieldParams) -> PathDocument {
        if p.magnets.is_empty() {
            return PathDocument {
                layers: vec![], width: Some(p.width), height: Some(p.height),
                source: "magnetic_field (empty)".into(),
            };
        }
        let sc = scene(p);
        let mut routes = trace_routes(&sc, p.density, p.seed);
        if p.remove_escaping {
            routes.retain(|r| !r.touches_boundary);
        }
        let routes = thin_routes_near_poles(routes, &sc, p.pole_spacing);
        let marks = texture(routes, &p.style, &sc, p.seed);
        let mut layers = Vec::new();
        if !marks.is_empty() {
            layers.push(Layer::new(1, "Magnetic field", INK, marks.into_iter().map(|m| Path::new(m, false)).collect()));
        }
        if p.show_magnets {
            let ann = annotations(p);
            if !ann.is_empty() {
                layers.push(Layer::new(2, "Magnets", INK, ann));
            }
        }
        PathDocument {
            layers, width: Some(p.width), height: Some(p.height),
            source: format!("magnetic_field {} ({} magnets)", p.style, p.magnets.len()),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn params(v: Value) -> MagneticFieldParams {
        MagneticFieldParams::from_json(&v).expect("params")
    }

    /// The speculative batches never change the routes (batch 1 is Python's sequential loop).
    #[test]
    fn batching_is_invisible() {
        let p = params(json!({"magnets": [
            {"kind": "bar", "x": 60.0, "y": 60.0, "rotation": 30.0},
            {"kind": "north", "x": 170.0, "y": 120.0, "strength": 2.0},
            {"kind": "south", "x": 200.0, "y": 40.0}]}));
        let sc = scene(&p);
        let one = trace_routes_batched(&sc, p.density, p.seed, 1);
        assert!(one.len() > 50);
        for step in [7, 128] {
            let other = trace_routes_batched(&sc, p.density, p.seed, step);
            assert_eq!(one.len(), other.len());
            for (a, b) in one.iter().zip(&other) {
                assert_eq!(a.points, b.points);
                assert_eq!(a.touches_boundary, b.touches_boundary);
            }
        }
    }

    #[test]
    fn recipe_validation() {
        assert!(MagneticFieldParams::from_json(&json!({"magnets": [{"kind": "bar", "x": 5.0}]})).is_err());
        assert!(MagneticFieldParams::from_json(&json!({"mix_active": true})).is_err());
        assert!(MagneticFieldParams::from_json(&json!({"magnets": [{"kind": "north", "zz": 1}]})).is_err());
        assert!(MagneticFieldParams::from_json(&json!({"scatter_strength_min": 2.0})).is_err());
        let doc = MagneticField::generate(&params(json!({"magnets": []})));
        assert!(doc.layers.is_empty());
        assert_eq!(doc.source, "magnetic_field (empty)");
    }
}
