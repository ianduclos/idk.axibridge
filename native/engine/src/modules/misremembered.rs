//! `misremembered` <- axibridge/sources/misremembered.py
//!
//! The numpy steps it takes, each reproduced element for element:
//! * `np.gradient` (unit spacing): `(f[i+1] - f[i-1]) / 2.0` inside,
//!   `(f[1] - f[0]) / 1.0` and `(f[-1] - f[-2]) / 1.0` at the edges, per axis;
//! * `np.hypot` is libm `hypot` element-wise (NOT CPython's `math.hypot`,
//!   which the scalar code uses: `pyfloat::hypot`);
//! * `np.roll`, `max`, `argmax` (first maximum, row-major);
//! * `array ** 2` in `_stamp` is numpy's fast scalar power, i.e. `x * x`
//!   (unlike Python's `float ** 2`, which is libm `pow`);
//! * numpy float64 scalar maths in `_bilinear` is plain IEEE double.
//! Randomness is CPython `random.Random(seed)`, drawn in Python's order.

use std::f64::consts::TAU;

use crate::geom::{Layer, Path, PathDocument, Pt};
use crate::modules::pixelgen::{PixelGen, Sampler};
use crate::params::{ge_le, FromParams, Params};
use crate::pyfloat::{cos, hypot, max, min, round, sin, sum};
use crate::pyrandom::PyRandom;
use crate::registry::SourceModule;

const TUBE_FRAC: f64 = 0.009;
const ARM_FRAC: f64 = 0.11;
const BLOB_FRAC: f64 = 0.11;
const BLOB_SHARE: f64 = 0.12;

pub struct MisrememberedParams {
    pub g: PixelGen,
    pub budget: i64,
    pub detail: f64,
    pub tone: f64,
    pub mass_style: String,
    pub seed: i64,
}

impl FromParams for MisrememberedParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        Ok(MisrememberedParams {
            g: PixelGen::read(r)?,
            budget: r.int("budget", 120, ge_le(10.0, 800.0))?,
            detail: r.float("detail", 0.5, ge_le(0.0, 1.0))?,
            tone: r.float("tone", 0.35, ge_le(0.0, 1.0))?,
            mass_style: r.choice("mass_style", "scribble", &["scribble", "blob", "off"])?,
            seed: r.int("seed", 0, ge_le(0.0, 99999.0))?,
        })
    }
}

/// A row-major float64 array.
#[derive(Clone)]
struct Arr {
    w: usize,
    h: usize,
    v: Vec<f64>,
}

impl Arr {
    #[inline]
    fn at(&self, x: usize, y: usize) -> f64 {
        self.v[y * self.w + x]
    }
    fn max(&self) -> f64 {
        fast_max(&self.v)
    }
    /// `np.unravel_index(np.argmax(a), a.shape)` -> (ix, iy)
    fn argmax(&self) -> (usize, usize) {
        argmax_of(&self.v, self.w)
    }
}

/// `ndarray.max()` for NaN-free data (every array here is finite): eight
/// independent lanes so the scan vectorises; the maximum of a set does not
/// depend on the order it is taken in.
fn fast_max(v: &[f64]) -> f64 {
    let mut lanes = [f64::NEG_INFINITY; 8];
    let mut chunks = v.chunks_exact(8);
    for c in &mut chunks {
        for k in 0..8 {
            lanes[k] = if c[k] > lanes[k] { c[k] } else { lanes[k] };
        }
    }
    let mut m = f64::NEG_INFINITY;
    for &x in lanes.iter().chain(chunks.remainder()) {
        if x > m {
            m = x;
        }
    }
    m
}

/// `np.argmax` (first index of the maximum), as (ix, iy) for row width `w`.
fn argmax_of(v: &[f64], w: usize) -> (usize, usize) {
    let m = fast_max(v);
    let i = v.iter().position(|&x| x == m).unwrap_or(0);
    (i % w, i / w)
}

/// `_bilinear(a, x, y)`
fn bilinear(a: &Arr, x: f64, y: f64) -> f64 {
    let x = min(max(x, 0.0), a.w as f64 - 1.001);
    let y = min(max(y, 0.0), a.h as f64 - 1.001);
    let (x0, y0) = (x as usize, y as usize);
    let (fx, fy) = (x - x0 as f64, y - y0 as f64);
    a.at(x0, y0) * (1.0 - fx) * (1.0 - fy) + a.at(x0 + 1, y0) * fx * (1.0 - fy) + a.at(x0, y0 + 1) * (1.0 - fx) * fy
        + a.at(x0 + 1, y0 + 1) * fx * fy
}

/// `_stamp(a, x, y, r, factor)`: multiply a disk by `factor`.
fn stamp(a: &mut Arr, x: f64, y: f64, r: f64, factor: f64) {
    let (w, h) = (a.w as i64, a.h as i64);
    let x0 = ((x - r) as i64).max(0);
    let x1 = ((x + r) as i64 + 1).min(w);
    let y0 = ((y - r) as i64).max(0);
    let y1 = ((y + r) as i64 + 1).min(h);
    if x0 >= x1 || y0 >= y1 {
        return;
    }
    let rr = r * r;
    for yy in y0..y1 {
        let dy = yy as f64 - y;
        for xx in x0..x1 {
            let dx = xx as f64 - x;
            if dx * dx + dy * dy <= rr {
                a.v[(yy * w + xx) as usize] *= factor;
            }
        }
    }
}

/// `np.gradient(f)` -> (d/drow, d/dcol)
fn gradient(f: &Arr) -> (Arr, Arr) {
    let (w, h) = (f.w, f.h);
    let mut gy = vec![0.0; w * h];
    let mut gx = vec![0.0; w * h];
    for y in 0..h {
        for x in 0..w {
            gy[y * w + x] = if y == 0 {
                (f.at(x, 1) - f.at(x, 0)) / 1.0
            } else if y == h - 1 {
                (f.at(x, h - 1) - f.at(x, h - 2)) / 1.0
            } else {
                (f.at(x, y + 1) - f.at(x, y - 1)) / 2.0
            };
            gx[y * w + x] = if x == 0 {
                (f.at(1, y) - f.at(0, y)) / 1.0
            } else if x == w - 1 {
                (f.at(w - 1, y) - f.at(w - 2, y)) / 1.0
            } else {
                (f.at(x + 1, y) - f.at(x - 1, y)) / 2.0
            };
        }
    }
    (Arr { w, h, v: gy }, Arr { w, h, v: gx })
}

/// libm `hypot` (numpy's element-wise `np.hypot`), kept out of line.
#[inline(never)]
fn c_hypot(a: f64, b: f64) -> f64 {
    a.hypot(b)
}

fn smooth(mut pts: Vec<Pt>, passes: usize) -> Vec<Pt> {
    for _ in 0..passes {
        if pts.len() < 3 {
            return pts;
        }
        let mut out = Vec::with_capacity(pts.len());
        out.push(pts[0]);
        for k in 0..pts.len() - 2 {
            let (a, b, c) = (pts[k], pts[k + 1], pts[k + 2]);
            out.push(((a.0 + 2.0 * b.0 + c.0) / 4.0, (a.1 + 2.0 * b.1 + c.1) / 4.0));
        }
        out.push(pts[pts.len() - 1]);
        pts = out;
    }
    pts
}

struct Ctx<'a> {
    gx: &'a Arr,
    gy: &'a Arr,
    tube_r: f64,
    max_steps: i64,
}

fn trace(c: &Ctx, edge: &mut Arr, bias: &Arr, floor: f64) -> Option<(Vec<Pt>, f64)> {
    let prod: Vec<f64> = edge.v.iter().zip(&bias.v).map(|(e, b)| e * b).collect();
    let (ix, iy) = argmax_of(&prod, edge.w);
    let seed = (ix as f64, iy as f64);
    let (ew, eh) = (edge.w as f64, edge.h as f64);
    let arm = |sign: f64| -> (Vec<Pt>, Vec<f64>) {
        let (mut x, mut y) = seed;
        let (dx0, dy0) = (bilinear(c.gy, x, y), -bilinear(c.gx, x, y));
        let n = hypot(dx0, dy0);
        if n < 1e-9 {
            return (vec![], vec![]);
        }
        let (mut dx, mut dy) = (sign * dx0 / n, sign * dy0 / n);
        let (mut pts, mut mags) = (Vec::new(), Vec::new());
        for _ in 0..c.max_steps {
            x += dx * 2.0;
            y += dy * 2.0;
            if !(0.0 <= x && x < ew && 0.0 <= y && y < eh) {
                break;
            }
            let m = bilinear(edge, x, y);
            if m < floor {
                break;
            }
            let (mut ndx, mut ndy) = (bilinear(c.gy, x, y), -bilinear(c.gx, x, y));
            let nn = hypot(ndx, ndy);
            if nn < 1e-9 {
                break;
            }
            ndx /= nn;
            ndy /= nn;
            if ndx * dx + ndy * dy < 0.0 {
                ndx = -ndx;
                ndy = -ndy;
            }
            if ndx * dx + ndy * dy < 0.3 {
                break;
            }
            dx = ndx;
            dy = ndy;
            pts.push((x, y));
            mags.push(m);
        }
        (pts, mags)
    };
    let (fwd, fmag) = arm(1.0);
    let (bwd, bmag) = arm(-1.0);
    let mut pts: Vec<Pt> = bwd.into_iter().rev().collect();
    pts.push(seed);
    pts.extend(fwd);
    let mut mags = bmag;
    mags.push(bilinear(edge, seed.0, seed.1));
    mags.extend(fmag);
    for &(x, y) in pts.iter().step_by(2) {
        stamp(edge, x, y, c.tube_r, 0.08);
    }
    stamp(edge, seed.0, seed.1, c.tube_r, 0.08);
    if pts.len() < 4 {
        return None;
    }
    let n = mags.len() as f64;
    Some((pts, sum(mags) / n))
}

fn tone_stroke(c: &Ctx, dark: &Arr, cover: &mut Arr, rng: &mut PyRandom) -> Option<(Vec<Pt>, f64)> {
    let (w, h) = (dark.w as f64, dark.h as f64);
    let (mut best, mut bestv) = (None, 60.0);
    for _ in 0..24 {
        let x = rng.uniform(1.0, w - 2.0);
        let y = rng.uniform(1.0, h - 2.0);
        let v = bilinear(dark, x, y) * bilinear(cover, x, y);
        if v > bestv {
            best = Some((x, y));
            bestv = v;
        }
    }
    let (mut x, mut y) = best?;
    let (mut dx, mut dy) = (bilinear(c.gy, x, y), -bilinear(c.gx, x, y));
    let n = hypot(dx, dy);
    if n < 1e-9 {
        let ang = rng.random() * TAU;
        dx = cos(ang);
        dy = sin(ang);
    } else {
        dx /= n;
        dy /= n;
    }
    if rng.random() < 0.5 {
        dx = -dx;
        dy = -dy;
    }
    let mut pts = vec![(x, y)];
    let mut darks = vec![bilinear(dark, x, y)];
    let steps = (c.max_steps as f64 * (0.35 + 0.65 * darks[0] / 255.0)) as i64;
    for _ in 0..steps {
        let (mut ndx, mut ndy) = (bilinear(c.gy, x, y), -bilinear(c.gx, x, y));
        let nn = hypot(ndx, ndy);
        if nn > 1e-9 {
            ndx /= nn;
            ndy /= nn;
            if ndx * dx + ndy * dy < 0.0 {
                ndx = -ndx;
                ndy = -ndy;
            }
            let (bx, by) = (dx * 0.6 + ndx * 0.4, dy * 0.6 + ndy * 0.4);
            let bh = hypot(bx, by);
            let bn = if bh != 0.0 { bh } else { 1.0 };
            dx = bx / bn;
            dy = by / bn;
        }
        x += dx * 2.0;
        y += dy * 2.0;
        if !(0.0 <= x && x < w - 1.0 && 0.0 <= y && y < h - 1.0) {
            break;
        }
        let d = bilinear(dark, x, y);
        if d < 55.0 {
            break;
        }
        pts.push((x, y));
        darks.push(d);
    }
    if pts.len() < 4 {
        return None;
    }
    for &(px, py) in pts.iter().step_by(3) {
        stamp(cover, px, py, c.tube_r * 2.0, 0.25);
    }
    let nd = darks.len() as f64;
    let mean_dark = sum(darks) / nd;
    Some((pts, 0.2 + 0.4 * mean_dark / 255.0))
}

/// the lateral offset of point `j` of `seg` (shared by both branches of `_mark`)
fn lateral(seg: &[Pt], j: usize, lat: f64) -> (f64, f64) {
    let (a, b) = (seg[j.saturating_sub(1)], seg[(j + 1).min(seg.len() - 1)]);
    let (tx, ty) = (b.0 - a.0, b.1 - a.1);
    let th = hypot(tx, ty);
    let tn = if th != 0.0 { th } else { 1.0 };
    (ty / tn * lat, tx / tn * lat)
}

fn mark(pts: &[Pt], conf: f64, rng: &mut PyRandom) -> Vec<Path> {
    let conf = min(max(conf, 0.0), 1.0);
    if conf > 0.55 {
        let amp = (1.0 - conf) * 5.0 + 0.8;
        let freq = 0.04 + rng.random() * 0.05;
        let phase = rng.random() * TAU;
        let drifted = pts
            .iter()
            .enumerate()
            .map(|(j, &(x, y))| {
                let lat = sin(j as f64 * freq + phase) * amp;
                let (ox, oy) = lateral(pts, j, lat);
                (x - ox, y + oy)
            })
            .collect();
        return vec![Path::new(smooth(drifted, 2), false)];
    }
    let mut n_seg = 2 + ((0.55 - conf) * 5.0) as i64;
    n_seg = n_seg.min(((pts.len() / 4) as i64).max(1)).min(4);
    let chunk = pts.len() / n_seg as usize;
    let wander = (1.0 - conf) * 9.0;
    let drift = (0.9 - conf) * 16.0;
    let mut out = Vec::new();
    for k in 0..n_seg as usize {
        let lo = (k * chunk).min(pts.len());
        let hi = ((k + 1) * chunk).min(pts.len());
        let seg = &pts[lo..hi];
        let keep = ((seg.len() as f64 * 0.72) as usize).max(2).min(seg.len());
        let seg = &seg[..keep];
        if seg.len() < 2 {
            continue;
        }
        let ox = (rng.random() - 0.5) * drift;
        let oy = (rng.random() - 0.5) * drift;
        let freq = 0.15 + rng.random() * 0.14;
        let phase = rng.random() * TAU;
        let jittered = seg
            .iter()
            .enumerate()
            .map(|(j, &(x, y))| {
                let lat = sin(j as f64 * freq + phase) * wander;
                let (lx, ly) = lateral(seg, j, lat);
                (x + ox - lx, y + oy + ly)
            })
            .collect();
        out.push(Path::new(smooth(jittered, 2), false));
    }
    out
}

fn scrub(mass: &mut Arr, r_max: f64, rng: &mut PyRandom) -> Vec<Path> {
    let peak = mass.max();
    let (ix, iy) = mass.argmax();
    let (cx, cy) = (ix as f64, iy as f64);
    let ang = rng.random() * TAU;
    let (dxa, dya) = (cos(ang), sin(ang));
    let (nxa, nya) = (-dya, dxa);
    let spacing = max(2.5, r_max / rng.uniform(6.0, 11.0));
    let lvl = 0.55 * peak;
    let (mw, mh) = (mass.w as f64, mass.h as f64);
    let mut chords: Vec<Vec<Pt>> = Vec::new();
    let mut o = -r_max;
    while o <= r_max {
        let mut run: Vec<Pt> = Vec::new();
        let freq = rng.uniform(0.28, 0.7);
        let wob_amp = spacing * rng.uniform(0.25, 0.55);
        let phase = rng.random() * TAU;
        let mut s = -r_max;
        let mut j = 0i64;
        while s <= r_max {
            let x = cx + nxa * o + dxa * s;
            let y = cy + nya * o + dya * s;
            let inside = 0.0 <= x && x < mw - 1.0 && 0.0 <= y && y < mh - 1.0 && bilinear(mass, x, y) > lvl;
            if inside {
                let lat = sin(j as f64 * freq + phase) * wob_amp;
                run.push((x + nxa * lat, y + nya * lat));
                j += 1;
            } else if !run.is_empty() {
                break;
            }
            s += 2.0;
        }
        if run.len() >= 2 {
            chords.push(run);
        }
        o += spacing;
    }
    stamp(mass, cx, cy, r_max * 1.2, 0.1);
    if chords.is_empty() {
        return vec![];
    }
    let mut pts = Vec::new();
    for (i, run) in chords.into_iter().enumerate() {
        if i % 2 == 0 {
            pts.extend(run);
        } else {
            pts.extend(run.into_iter().rev());
        }
    }
    vec![Path::new(smooth(pts, 1), false)]
}

fn blob(mass: &mut Arr, r_max: f64, rng: &mut PyRandom) -> Path {
    let peak = mass.max();
    let (ix, iy) = mass.argmax();
    let (cx, cy) = (ix as f64, iy as f64);
    let mut radii = Vec::with_capacity(8);
    for k in 0..8 {
        let t = TAU * k as f64 / 8.0;
        let mut r = min(5.0, r_max);
        while r < r_max && bilinear(mass, cx + r * cos(t), cy + r * sin(t)) > 0.55 * peak {
            r += 2.0;
        }
        radii.push(r);
    }
    let phase = rng.random() * TAU;
    let mut pts = Vec::with_capacity(34);
    for k in 0..33 {
        let t = TAU * k as f64 / 32.0;
        let f = t / TAU * 8.0;
        let i0 = (f as i64 % 8) as usize;
        let fr = f - (f as i64) as f64;
        let r = radii[i0] * (1.0 - fr) + radii[(i0 + 1) % 8] * fr;
        let rr = r * (1.0 + 0.14 * sin(3.0 * t + phase) + 0.07 * sin(5.0 * t - phase));
        pts.push((cx + rr * cos(t), cy + rr * sin(t)));
    }
    pts.push(pts[0]);
    let rmax = radii.iter().copied().fold(f64::NEG_INFINITY, |a, b| if b > a { b } else { a });
    stamp(mass, cx, cy, rmax * 1.35, 0.1);
    Path::new(pts, true)
}

fn gen(p: &MisrememberedParams) -> Result<PathDocument, String> {
    let sam = Sampler::new(&p.g, 2.0)?;
    let (w, h) = (sam.w, sam.h);
    let dark = Arr { w, h, v: sam.grid().to_vec() };
    if w < 2 || h < 2 {
        return Err("Shape of array too small to calculate a numerical gradient".into());
    }
    let (gy, gx) = gradient(&dark);
    let mut edge = Arr { w, h, v: gx.v.iter().zip(&gy.v).map(|(&a, &b)| c_hypot(a, b)).collect() };
    let peak = edge.max();
    if peak < 1e-9 {
        return Err("image has no structure to remember (flat after processing)".into());
    }
    let mut mass = dark.clone();
    for _ in 0..2 {
        let m = &mass;
        let roll = |x: usize, y: usize, dy: i64, dx: i64| {
            let yy = (y as i64 - dy).rem_euclid(h as i64) as usize;
            let xx = (x as i64 - dx).rem_euclid(w as i64) as usize;
            m.at(xx, yy)
        };
        let mut v = vec![0.0; w * h];
        for y in 0..h {
            for x in 0..w {
                v[y * w + x] =
                    (m.at(x, y) + roll(x, y, 3, 0) + roll(x, y, -3, 0) + roll(x, y, 0, 3) + roll(x, y, 0, -3)) / 5.0;
            }
        }
        mass = Arr { w, h, v };
    }
    let mut rng = PyRandom::new(p.seed as i128);
    // _bias_field(shape, rng, lo=0.5)
    let (gh, gw) = (h / 32 + 2, w / 32 + 2);
    let g: Vec<f64> = (0..gh * gw).map(|_| 0.5 + (1.0 - 0.5) * rng.random()).collect();
    let bias = Arr { w, h, v: (0..w * h).map(|i| g[(i / w / 32) * gw + (i % w) / 32]).collect() };
    let mut floor = (0.30 - 0.24 * p.detail) * peak;
    let c = Ctx {
        gx: &gx,
        gy: &gy,
        tube_r: max(2.0, w as f64 * TUBE_FRAC),
        max_steps: 20i64.max((w as f64 * ARM_FRAC) as i64),
    };
    let blob_r_max = max(6.0, w as f64 * BLOB_FRAC);
    let mut paths: Vec<Path> = Vec::new();
    let mut spent = 0i64;
    if p.mass_style != "off" {
        for _ in 0..round(p.budget as f64 * BLOB_SHARE).max(1) {
            if mass.max() < 110.0 {
                break;
            }
            if p.mass_style == "blob" {
                paths.push(blob(&mut mass, blob_r_max, &mut rng));
            } else {
                paths.extend(scrub(&mut mass, blob_r_max, &mut rng));
            }
            spent += 1;
        }
    }
    let stroke_budget = (p.budget - spent).max(0);
    let n_tone = round(stroke_budget as f64 * p.tone);
    let n_edge = stroke_budget - n_tone;
    for _ in 0..n_edge {
        while edge.max() <= floor {
            floor *= 0.55;
            if floor < 0.03 * peak {
                break;
            }
        }
        if floor < 0.03 * peak {
            break;
        }
        if let Some((pts, m)) = trace(&c, &mut edge, &bias, floor) {
            paths.extend(mark(&pts, m / peak, &mut rng));
        }
    }
    let mut cover = Arr { w, h, v: vec![1.0; w * h] };
    for _ in 0..n_tone {
        if let Some((pts, conf)) = tone_stroke(&c, &dark, &mut cover, &mut rng) {
            paths.extend(mark(&pts, conf, &mut rng));
        }
    }
    let s = p.g.width / w as f64;
    let out = paths
        .into_iter()
        .map(|q| Path::new(q.points.into_iter().map(|(x, y)| (max(x * s, 0.0), max(y * s, 0.0))).collect(), q.filled))
        .collect();
    Ok(PathDocument {
        layers: vec![Layer::new(1, "misremembered", "#26241f", out)],
        width: Some(p.g.width),
        height: Some(h as f64 * s),
        source: format!("misremembered {}", p.g.image),
    })
}

pub struct Misremembered;

impl SourceModule for Misremembered {
    type P = MisrememberedParams;
    const ID: &'static str = "misremembered";
    fn generate(p: &MisrememberedParams) -> PathDocument {
        gen(p).expect("misremembered")
    }
    fn try_generate(p: &MisrememberedParams) -> Result<PathDocument, String> {
        gen(p)
    }
}
