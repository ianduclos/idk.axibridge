//! `arrangers_listen.py`: the `listen` arranger (round 15 thread A). A `Composer` grows its own
//! lines (`hand_line`: a `hand` voice as part 400 + k; `river_line`: a `river_zoom` voice as part
//! 460 + k), lets speakers draw, then listeners that splice an earlier layer's gesture into their
//! own line (imitate / exaggerate / translate) or walk its halo (refuse), then small later layers
//! (echo / calm / nest / bind), a rare partial void (`mask` / `ignore`), and finally every crossing
//! between two layers woven or yielded.
//!
//! The score (`_score.Score`, `ctx.note("score")`) is sheet meta and never reaches an ink, so it is
//! not built; none of its arguments draws from the stream. `empty_spot` and `s_offset` are not
//! reached by any ink either.
//!
//! Numbers as the kit computes them (each measured, see GESTURE-PORT.md "Slice 6, part 2b"):
//! - `distance_transform_edt` is exact (`scipy::distance_transform_edt`), `binary_dilation(m,
//!   iterations=k)` the cross k times.
//! - `x.mean(axis=0)` of points is a left fold per column ([`mean0`]); `th.mean()` of one array is
//!   pairwise ([`npmath::mean`]); `np.abs(np.diff(th)).sum()` pairwise.
//! - `(g - a) @ u` is Accelerate's `dgemv` ([`accel::matvec`]), `np.dot` / `np.linalg.norm` of one
//!   vector `ddot` ([`accel::dot`], [`accel::norm`]); `norm(..., axis=1)` is `sqrt(dx*dx + dy*dy)`.
//! - `(n, 2) @ R.T` is slice 3's dgemm rule (`kitrzoom::rotate`, `kitnext::matmul_n22`).
//! - `u ** 3` is libm `pow`, `u ** 2` and `(..) ** 2` of an array `x * x`, `** 0.3` libm `pow`; a
//!   numpy float64 scalar `** 2` is libm `pow`.
//! - Python's builtin `sum()` of numpy floats (`ink_mm`, detour's `s0`) is a plain left fold.
//! - `shapely.contains_xy` is a prepared point-in-polygon test (any exact test gives its answer).

use std::collections::BTreeMap;

use serde_json::{Map, Value};

use crate::geom::poly::{self, Buffer, Geom, GeomLike, GeomOps};
use crate::geom::Pt;
use crate::pyfloat;

use super::accel;
use super::kit::{self, Ctx, Mark, Part, Tag};
use super::kitfound::{arclen, cover_polygon, resample, FLEXOKI};
use super::kitmeasure::mean0;
use super::kitnext::matmul_n22;
use super::kitrzoom::{principal_axis, rotate};
use super::nprandom::Rng;
use super::{npmath, scipy};

const PI: f64 = std::f64::consts::PI;
pub(crate) const STEP: f64 = 0.5;
const SPLICED: [&str; 4] = ["imitate", "exaggerate", "translate", "refuse"];
const LATER: [&str; 4] = ["echo", "calm", "nest", "bind"];
const DARK: [&str; 8] = ["black", "blue", "red", "green", "purple", "magenta", "cyan", "orange"];

fn cap(k: &str) -> usize {
    match k { "imitate" | "translate" => 2, _ => 1 }
}

fn weight(k: &str) -> f64 {
    match k {
        "imitate" => 0.22, "exaggerate" => 0.09, "translate" => 0.2, "refuse" => 0.13,
        "echo" => 0.14, "calm" => 0.1, "nest" => 0.07, _ => 0.05,
    }
}

/// A Flexoki pen name as a static string.
fn pen_name(s: &str) -> &'static str {
    FLEXOKI.iter().find(|(k, _)| *k == s).map(|(k, _)| *k).unwrap_or("black")
}

fn hue(c: &str) -> &str {
    c.split('-').next().unwrap_or(c)
}

fn light_of(c: &str) -> &'static str {
    let h = hue(c);
    if h == "black" { "black" } else { pen_name(&format!("{h}-400")) }
}

// ---------------------------------------------------------------------------
// random helpers (ccolour's `_u`, `_pick`)
// ---------------------------------------------------------------------------

pub(crate) fn u(rng: &mut Rng, a: f64, b: f64) -> f64 {
    rng.uniform(a, b)
}

/// `_pick(rng, items, p)`: the index (`p / np.sum(p)`, then `choice`).
pub(crate) fn pick_p(rng: &mut Rng, p: &[f64]) -> usize {
    let s = npmath::sum(p);
    let q: Vec<f64> = p.iter().map(|x| x / s).collect();
    rng.choice_p(&q)
}

/// `_pick(rng, items)` without weights: `choice(len(items))`.
pub(crate) fn pick_n(rng: &mut Rng, n: usize) -> usize {
    rng.integers(n as u64) as usize
}

// ---------------------------------------------------------------------------
// heading geometry
// ---------------------------------------------------------------------------

fn sub(a: Pt, b: Pt) -> Pt {
    (a.0 - b.0, a.1 - b.1)
}

fn add(a: Pt, b: Pt) -> Pt {
    (a.0 + b.0, a.1 + b.1)
}

fn norm(v: Pt) -> f64 {
    accel::norm(&[v.0, v.1])
}

pub(crate) fn headings(p: &[Pt]) -> Vec<f64> {
    npmath::unwrap(&p.windows(2).map(|w| (w[1].1 - w[0].1).atan2(w[1].0 - w[0].0)).collect::<Vec<_>>())
}

pub(crate) fn integrate(th: &[f64], start: Pt, step: f64) -> Vec<Pt> {
    let mut out = Vec::with_capacity(th.len() + 1);
    out.push(start);
    let (mut cx, mut cy) = (0.0, 0.0);
    for (i, &t) in th.iter().enumerate() {
        let (dx, dy) = (step * pyfloat::cos(t), step * pyfloat::sin(t));
        if i == 0 {
            cx = dx;
            cy = dy;
        } else {
            cx += dx;
            cy += dy;
        }
        out.push((start.0 + cx, start.1 + cy));
    }
    out
}

pub(crate) fn turning(p: &[Pt]) -> f64 {
    let th = headings(p);
    if th.len() > 1 {
        npmath::sum(&th.windows(2).map(|w| (w[1] - w[0]).abs()).collect::<Vec<_>>())
    } else {
        0.0
    }
}

pub(crate) fn chord_normal(p: &[Pt]) -> Pt {
    let c = sub(p[p.len() - 1], p[0]);
    let n = (-c.1, c.0);
    let l = norm(n);
    if l > 1e-9 { (n.0 / l, n.1 / l) } else { (0.0, 1.0) }
}

pub(crate) fn similar_to(q: &[Pt], a: Pt, b: Pt) -> Vec<Pt> {
    let (uu, v) = (sub(q[q.len() - 1], q[0]), sub(b, a));
    let lu = norm(uu);
    if lu < 1e-9 {
        return q.iter().map(|&z| add(sub(z, q[0]), a)).collect();
    }
    let k = norm(v) / lu;
    let ang = v.1.atan2(v.0) - uu.1.atan2(uu.0);
    let (c, s) = (pyfloat::cos(ang), pyfloat::sin(ang));
    let z: Vec<Pt> = q.iter().map(|&p| sub(p, q[0])).collect();
    matmul_n22(&z, [c, s, -s, c]).into_iter().map(|p| (p.0 * k + a.0, p.1 * k + a.1)).collect()
}

/// `push(g, gain, scale, trend_mm=0)` (calm's only use).
pub(crate) fn push0(g: &[Pt], gain: f64, scale: f64) -> Vec<Pt> {
    let th = headings(g);
    let d = sub(g[g.len() - 1], g[0]);
    let b0 = d.1.atan2(d.0);
    let r = ((npmath::mean(&th) - b0) / (2.0 * PI)).round_ties_even();
    let base = b0 + r * 2.0 * PI;
    let t: Vec<f64> = th.iter().map(|&x| base + gain * (x - base)).collect();
    integrate(&t, g[0], STEP * scale)
}

pub(crate) fn amplify(g: &[Pt], amp: f64, scale: f64) -> Vec<Pt> {
    let a = g[0];
    let c = sub(g[g.len() - 1], a);
    let l = norm(c);
    if l < 1e-6 {
        let m = mean0(g);
        let q: Vec<Pt> = g.iter().map(|&p| (((p.0 - m.0) * amp) * scale + m.0, ((p.1 - m.1) * amp) * scale + m.1)).collect();
        return resample(&q, STEP);
    }
    let uu = (c.0 / l, c.1 / l);
    let n = (-uu.1, uu.0);
    let ga: Vec<f64> = g.iter().flat_map(|&p| [p.0 - a.0, p.1 - a.1]).collect();
    let x = accel::matvec(&ga, g.len(), 2, &[uu.0, uu.1]);
    let y = accel::matvec(&ga, g.len(), 2, &[n.0, n.1]);
    let q: Vec<Pt> = x.iter().zip(&y).map(|(&xi, &yi)| {
        let ya = yi * amp;
        ((a.0 + xi * uu.0) + ya * n.0, (a.1 + xi * uu.1) + ya * n.1)
    }).collect();
    let m = mean0(&q);
    resample(&q.iter().map(|&p| ((p.0 - m.0) * scale + m.0, (p.1 - m.1) * scale + m.1)).collect::<Vec<_>>(), STEP)
}

pub(crate) fn ruled(g: &[Pt], tol: f64) -> Result<Vec<Pt>, String> {
    let q = Geom::line_string(g)?.simplify_dp(tol)?.coords();
    Ok(if q.len() >= 2 { resample(&q, STEP) } else { g.to_vec() })
}

fn gf_nearest(v: &[f64], sigma: f64) -> Vec<f64> {
    scipy::gaussian_filter1d(v, sigma, scipy::Mode::Nearest)
}

pub(crate) fn in_hand(g: &[Pt], own: &[Pt], sigma_mm: f64, amp: f64) -> Vec<Pt> {
    let th = headings(g);
    let course = gf_nearest(&th, sigma_mm / STEP);
    let o = headings(own);
    let reps = (th.len() as f64 / o.len().max(1) as f64).ceil() as usize;
    let o: Vec<f64> = if reps > 1 {
        (0..th.len()).map(|i| o[i % o.len()]).collect()
    } else {
        o[..th.len().min(o.len())].to_vec()
    };
    let sm = gf_nearest(&o, sigma_mm / STEP);
    let t: Vec<f64> = course.iter().zip(o.iter().zip(&sm)).map(|(&c, (&a, &b))| c + amp * (a - b)).collect();
    integrate(&t, g[0], STEP)
}

pub(crate) fn meander(g: &[Pt], amp: f64, wave_mm: f64, sigma_mm: f64) -> Vec<Pt> {
    let th = headings(g);
    let course = gf_nearest(&th, sigma_mm / STEP);
    let s: Vec<f64> = (0..th.len()).map(|i| i as f64 * STEP).collect();
    let last = pyfloat::max(s[s.len() - 1], STEP);
    let tp = 2.0 * PI;
    let th2: Vec<f64> = (0..th.len()).map(|i| {
        let w = libm_sin(tp * s[i] / wave_mm);
        let e = libm_sin(PI * s[i] / last);
        let e = if e < 0.0 { 0.0 } else if e > 1.0 { 1.0 } else { e };
        course[i] + (amp * w) * super::kitmods::np_pow(e, 0.3)
    }).collect();
    let q = integrate(&th2, g[0], STEP);
    similar_to(&q, g[0], g[g.len() - 1])
}

#[inline(never)]
fn libm_sin(x: f64) -> f64 {
    pyfloat::sin(x)
}

pub(crate) fn bounds(g: &[Pt]) -> (Pt, Pt) {
    let mut lo = g[0];
    let mut hi = g[0];
    for &(x, y) in &g[1..] {
        lo = (lo.0.min(x), lo.1.min(y));
        hi = (hi.0.max(x), hi.1.max(y));
    }
    (lo, hi)
}

/// `pick_gesture(rng, line, Lmin, Lmax, open_ends, crowd, min_turn=2)`: (i0, i1) or None.
pub(crate) fn pick_gesture(rng: &mut Rng, line: &[Pt], lmin: f64, lmax: f64, open_ends: bool,
                crowd: Option<&dyn Fn(&[Pt]) -> f64>) -> Option<(usize, usize)> {
    let n = line.len() as i64;
    let mut best = -1.0;
    let mut arg = None;
    for _ in 0..40 {
        let mut m = pyfloat::int(u(rng, lmin, lmax) / STEP);
        if m >= n - 2 {
            m = n - 3;
        }
        if m < 12 {
            return None;
        }
        let i0 = rng.integers_range(0, n - m) as usize;
        let mu = m as usize;
        let g = &line[i0..i0 + mu + 1];
        let t = turning(g);
        let (lo, hi) = bounds(g);
        let span = norm(sub(hi, lo));
        if span < 0.3 * m as f64 * STEP || t < 2.0 {
            continue;
        }
        if open_ends && norm(sub(g[g.len() - 1], g[0])) < 0.4 * m as f64 * STEP {
            continue;
        }
        let mut sc = pyfloat::min(t, 6.5) - pyfloat::max(t - 8.0, 0.0) * 0.8;
        sc *= u(rng, 0.8, 1.2);
        if let Some(c) = crowd {
            sc *= 1.0 - 0.75 * c(g);
        }
        if sc > best {
            best = sc;
            arg = Some((i0, i0 + mu));
        }
    }
    arg
}

// ---------------------------------------------------------------------------
// the sheet as layers
// ---------------------------------------------------------------------------

#[derive(Clone)]
struct Layer {
    role: &'static str,
    ink: &'static str,
    pen: f64,
    lines: Vec<Vec<Pt>>,
    inks: Vec<&'static str>,
    full: Option<Vec<Pt>>,
    hand: Option<String>,
}

fn longest(lines: &[Vec<Pt>]) -> Option<Vec<Pt>> {
    let mut best: Option<(f64, &Vec<Pt>)> = None;
    for l in lines {
        let s = *arclen(l).last().unwrap_or(&0.0);
        if best.as_ref().is_none_or(|(b, _)| s > *b) {
            best = Some((s, l));
        }
    }
    best.map(|(_, l)| l.clone())
}

impl Layer {
    fn new(role: &'static str, ink: &'static str, pen: f64, lines: Vec<Vec<Pt>>, hand: Option<String>) -> Layer {
        let full = longest(&lines);
        let inks = vec![ink; lines.len()];
        Layer { role, ink, pen, lines, inks, full, hand }
    }
}

fn inside(p: &[Pt], w: f64, h: f64, m: f64) -> bool {
    p.iter().all(|q| q.0 >= m) && p.iter().all(|q| q.0 <= w - m) && p.iter().all(|q| q.1 >= m) && p.iter().all(|q| q.1 <= h - m)
}

fn fit_tails(line: &[Pt], i0: usize, i1: usize, w: f64, h: f64, m: f64) -> Option<Vec<Pt>> {
    if !inside(&line[i0..=i1], w, h, m) {
        return None;
    }
    let mut out = line.to_vec();
    for (lo, hi, anchor) in [(0, i0, line[i0]), (i1 + 1, line.len(), line[i1])] {
        if lo >= hi {
            continue;
        }
        let seg = &line[lo..hi];
        let mut done = false;
        for f in [1.0, 0.85, 0.7, 0.58, 0.48, 0.4, 0.33] {
            let q: Vec<Pt> = seg.iter().map(|&p| (anchor.0 + (p.0 - anchor.0) * f, anchor.1 + (p.1 - anchor.1) * f)).collect();
            if inside(&q, w, h, m) {
                out[lo..hi].copy_from_slice(&q);
                done = true;
                break;
            }
        }
        if !done {
            return None;
        }
    }
    Some(out)
}

/// An occupancy grid (row-major, ny x nx).
struct Grid {
    occ: Vec<bool>,
    ny: usize,
    nx: usize,
}

impl Grid {
    fn at(&self, q: Pt, cell: f64) -> bool {
        let ix = ((q.0 / cell) as i64).clamp(0, self.nx as i64 - 1) as usize;
        let iy = ((q.1 / cell) as i64).clamp(0, self.ny as i64 - 1) as usize;
        self.occ[iy * self.nx + ix]
    }

    /// `occ[ij[:, 1], ij[:, 0]].mean()`.
    fn share(&self, q: &[Pt], cell: f64) -> f64 {
        let k = q.iter().filter(|&&p| self.at(p, cell)).count();
        k as f64 / q.len() as f64
    }

    fn dilated(self, iterations: usize) -> Grid {
        let occ = scipy::binary_dilation_cross(&self.occ, self.ny, self.nx, iterations);
        Grid { occ, ..self }
    }

    /// `distance_transform_edt(~occ) * cell`.
    fn edt(&self, cell: f64) -> Vec<f64> {
        let free: Vec<bool> = self.occ.iter().map(|&b| !b).collect();
        scipy::distance_transform_edt(&free, self.ny, self.nx).into_iter().map(|d| d * cell).collect()
    }
}

fn raster<'a>(layers: impl IntoIterator<Item = &'a Layer>, w: f64, h: f64, cell: f64) -> Grid {
    let (nx, ny) = ((w / cell).ceil() as usize, (h / cell).ceil() as usize);
    let mut g = Grid { occ: vec![false; nx * ny], ny, nx };
    for l in layers {
        for line in &l.lines {
            for &p in line {
                let ix = ((p.0 / cell) as i64).clamp(0, nx as i64 - 1) as usize;
                let iy = ((p.1 / cell) as i64).clamp(0, ny as i64 - 1) as usize;
                g.occ[iy * nx + ix] = true;
            }
        }
    }
    g
}

fn ink_mm(layers: &[Layer]) -> f64 {
    let mut acc = 0.0;
    let mut first = true;
    for l in layers {
        for line in &l.lines {
            if line.len() > 1 {
                let s = *arclen(line).last().unwrap();
                if first {
                    acc = s;
                    first = false;
                } else {
                    acc += s;
                }
            }
        }
    }
    acc
}

// ---------------------------------------------------------------------------
// the composer
// ---------------------------------------------------------------------------

struct Composer<'c, 'l> {
    ctx: &'c Ctx<'l>,
    w: f64,
    h: f64,
    m: f64,
    hands: Vec<String>,
    rng: Rng,
    layers: Vec<Layer>,
    k: usize,
    band: (f64, f64),
    mask_p: f64,
    river_p: f64,
    kinds: Vec<&'static str>,
    palette: Vec<&'static str>,
    mode: &'static str,
    /// (layer index of the void, its polygon, the index it was drawn at)
    mask: Option<(usize, Vec<Pt>, usize)>,
    flow: Pt,
    bold: f64,
    bold_speaker: i64,
}

impl<'c, 'l> Composer<'c, 'l> {
    #[allow(clippy::too_many_arguments)]
    fn new(ctx: &'c Ctx<'l>, hands: Vec<String>, density: f64, mask_p: f64, river_p: f64, kinds: &[String], pens: i64)
           -> Composer<'c, 'l> {
        let [w, h] = ctx.frame;
        let hands = if hands.is_empty() {
            ["dance_thrusting", "river_bend", "trail_miner", "dancer_madeline", "mime_mantis", "fly_fru", "hokusai",
             "dance_staccato", "mime_roadrunner", "river_belt", "trail_slime"].iter().map(|s| s.to_string()).collect()
        } else {
            hands
        };
        let mut rng = ctx.rng(&[Tag::Str("compose")]);
        let all = ["imitate", "exaggerate", "translate", "refuse", "echo", "calm", "nest", "bind"];
        let kinds: Vec<&'static str> = all.iter().copied().filter(|k| kinds.iter().any(|x| x == k)).collect();
        // _palette
        let n = if pens != 0 { pens as usize } else { [2, 3][rng.choice_p(&[0.55, 0.45])] };
        let first = DARK[pick_p(&mut rng, &[0.4, 0.15, 0.12, 0.1, 0.13, 0.1])];
        let mut palette = vec![first];
        let mut pool: Vec<&'static str> = DARK.iter().copied().filter(|c| hue(c) != hue(first)).collect();
        while palette.len() < n && !pool.is_empty() {
            let c = pool[pick_n(&mut rng, pool.len())];
            palette.push(c);
            pool.retain(|q| hue(q) != hue(c));
        }
        let mode = if palette.len() < 2 { "mono" } else { ["accent", "pair", "mono"][pick_p(&mut rng, &[0.55, 0.3, 0.15])] };
        let a0 = if w >= h { 0.0 } else { 90.0 };
        let a = a0 + u(&mut rng, -35.0, 35.0) + if rng.random() < 0.5 { 180.0 } else { 0.0 };
        let ar = pyfloat::radians(a);
        let flow = (pyfloat::cos(ar), pyfloat::sin(ar));
        let bold = pyfloat::round_ndigits([0.6, 0.8, 1.0][pick_p(&mut rng, &[0.35, 0.4, 0.25])], 2);
        let bold_speaker = [0, 1, -1][pick_p(&mut rng, &[0.7, 0.12, 0.18])];
        Composer { ctx, w, h, m: 7.0, hands, rng, layers: Vec::new(), k: 0, band: (8.0 + 6.0 * density, 12.0 + 8.0 * density),
                   mask_p, river_p, kinds, palette, mode, mask: None, flow, bold, bold_speaker }
    }

    // -- pens ----------------------------------------------------------------
    fn pen_other_than(&mut self, c: &str) -> &'static str {
        let free: Vec<&'static str> = self.palette.iter().copied().filter(|x| *x != c).collect();
        if free.is_empty() { self.palette[self.palette.len() - 1] } else { free[pick_n(&mut self.rng, free.len())] }
    }

    fn accent(&self) -> &'static str {
        if self.palette.len() > 1 { self.palette[1] } else { self.palette[0] }
    }

    fn own_pen(&mut self, src_ink: &str) -> &'static str {
        if self.mode == "pair" {
            if self.palette[..2].contains(&src_ink) { self.pen_other_than(src_ink) } else { self.palette[0] }
        } else {
            self.palette[0]
        }
    }

    fn heard_pen(&self, src_ink: &'static str, own: &'static str) -> &'static str {
        match self.mode { "accent" => self.accent(), "pair" => src_ink, _ => own }
    }

    // -- lines ---------------------------------------------------------------
    fn part(&self, index: usize, v: Map<String, Value>) -> Result<Part<'l>, String> {
        let id = v["id"].as_str().unwrap().to_string();
        let spec = kit::module("voice", &id)?.validate(&v, &format!("ccolour part {index} (voice {id:?})"))?;
        let mut p = Map::new();
        p.insert("voice".into(), Value::Object(spec));
        p.insert("modulators".into(), Value::Array(Vec::new()));
        Ok(Part { index, spec: p, seed: self.ctx.sheet_seed + index as i64, frame: self.ctx.frame,
                  sheet_seed: self.ctx.sheet_seed, lib: self.ctx.lib })
    }

    fn grow(&self, index: usize, v: Map<String, Value>, wh: Pt) -> Result<Vec<Pt>, String> {
        let bx = [0.0, 0.0, wh.0, wh.1];
        let marks = self.part(index, v)?.voice(bx)?;
        let pts = longest(&marks.into_iter().map(|m| m.points).collect::<Vec<_>>()).ok_or("listen: a voice drew nothing")?;
        Ok(resample(&pts, STEP))
    }

    fn hand_line(&mut self, hand: &str, length: f64, wh: Pt) -> Result<Vec<Pt>, String> {
        let k = self.k;
        self.k += 1;
        let mut v = Map::new();
        v.insert("id".into(), "hand".into());
        v.insert("hand".into(), hand.into());
        v.insert("length".into(), Value::from(length));
        v.insert("joins".into(), "smooth".into());
        self.grow(400 + k, v, wh)
    }

    fn river_line(&mut self, wh: Pt) -> Result<Vec<Pt>, String> {
        let k = self.k;
        self.k += 1;
        let zoom = pyfloat::round_ndigits(u(&mut self.rng, 10.0, 26.0), 1);
        let recur = self.rng.integers_range(2, 4);
        let start = pyfloat::round_ndigits(u(&mut self.rng, 0.0, 0.7), 3);
        let max_mm = pyfloat::round_ndigits(u(&mut self.rng, 0.9, 1.5) * (wh.0 + wh.1) * 2.0, 0);
        let v: Map<String, Value> = serde_json::from_value(serde_json::json!({
            "id": "river_zoom", "mode": "magnify", "schedule": "push", "course": "free", "zoom": zoom, "recur": recur,
            "start": start, "pace": 0.5, "max_mm": max_mm})).unwrap();
        self.grow(460 + k, v, wh)
    }

    fn crowd(&self, skip: Option<usize>) -> Grid {
        let ls = self.layers.iter().enumerate().filter(|(i, _)| Some(*i) != skip).map(|(_, l)| l);
        raster(ls, self.w, self.h, 3.0).dilated(2)
    }

    fn density_now(&self) -> f64 {
        ink_mm(&self.layers) / (self.w * self.h / 100.0)
    }

    fn settle(&self, line: &[Pt]) -> Vec<Pt> {
        let (w, h, m) = (self.w, self.h, self.m);
        let (lo, hi) = bounds(line);
        let k = pyfloat::min(pyfloat::min(1.0, (w - 2.0 * m) / pyfloat::max(hi.0 - lo.0, 1e-9)),
                             (h - 2.0 * m) / pyfloat::max(hi.1 - lo.1, 1e-9));
        let mid = ((lo.0 + hi.0) / 2.0, (lo.1 + hi.1) / 2.0);
        let line: Vec<Pt> = line.iter().map(|&p| ((p.0 - mid.0) * k + mid.0, (p.1 - mid.1) * k + mid.1)).collect();
        let (lo, hi) = bounds(&line);
        let c0 = |v: f64| if v > 0.0 { v } else { 0.0 };
        let shift = (c0(m - lo.0) - c0(hi.0 - (w - m)), c0(m - lo.1) - c0(hi.1 - (h - m)));
        line.iter().map(|&p| add(p, shift)).collect()
    }

    fn push_layer(&mut self, l: Layer) -> usize {
        self.layers.push(l);
        self.layers.len() - 1
    }

    // -- acts ----------------------------------------------------------------
    fn speaker(&mut self, i: i64) -> Result<(), String> {
        let (w, h) = (self.w, self.h);
        let hand = self.hands[pick_n(&mut self.rng, self.hands.len())].clone();
        let wh = (w * u(&mut self.rng, 0.65, 0.95), h * u(&mut self.rng, 0.65, 0.95));
        let len = pyfloat::round_ndigits(u(&mut self.rng, 3.0, 5.0), 1);
        let line = self.hand_line(&hand, len, wh)?;
        let f = self.flow;
        let c = if i == 0 {
            let t = u(&mut self.rng, 0.05, 0.18);
            (w / 2.0 - (f.0 * w) * t, h / 2.0 - (f.1 * h) * t)
        } else {
            let t = u(&mut self.rng, 0.12, 0.25);
            (w / 2.0 + (f.0 * w) * t, h / 2.0 + (f.1 * h) * t)
        };
        let (n0, n1) = (self.rng.normal(0.0, 0.04), self.rng.normal(0.0, 0.04));
        let c = (c.0 + n0 * w, c.1 + n1 * h);
        let tilt = if pyfloat::max(w, h) / pyfloat::min(w, h) < 1.3 { 30.0 } else { 8.0 };
        let m = mean0(&line);
        let ev = principal_axis(&line.iter().map(|&p| sub(p, m)).collect::<Vec<_>>())?;
        let axis = pyfloat::degrees(ev.1.atan2(ev.0));
        let turn = (if w >= h { 0.0 } else { 90.0 }) - axis + u(&mut self.rng, -tilt, tilt);
        let line = rotate(&line, mean0(&line), turn);
        let m = mean0(&line);
        let line = self.settle(&line.iter().map(|&p| add(sub(p, m), c)).collect::<Vec<_>>());
        let ink = if i == 1 && self.mode == "pair" { self.palette[1] } else { self.palette[0] };
        let pen = if i == self.bold_speaker { self.bold } else { pyfloat::round_ndigits([0.35, 0.45][pick_n(&mut self.rng, 2)], 2) };
        self.push_layer(Layer::new("speaker", ink, pen, vec![line], Some(hand)));
        Ok(())
    }

    fn river(&mut self) -> Result<(), String> {
        let (w, h) = (self.w, self.h);
        let wh = (w * u(&mut self.rng, 0.6, 0.9), h * u(&mut self.rng, 0.18, 0.35));
        let line = self.river_line(wh)?;
        let ang = pyfloat::degrees(self.flow.1.atan2(self.flow.0));
        let line = rotate(&line, mean0(&line), ang + u(&mut self.rng, -12.0, 12.0));
        let c = (w * u(&mut self.rng, 0.35, 0.65), h * u(&mut self.rng, 0.3, 0.7));
        let m = mean0(&line);
        let line = self.settle(&line.iter().map(|&p| add(sub(p, m), c)).collect::<Vec<_>>());
        let ink = light_of(self.palette[self.palette.len() - 1]);
        self.push_layer(Layer::new("found", ink, 0.3, vec![line], None));
        Ok(())
    }

    fn borrow(&mut self, kind: &str, g: &[Pt], own: &[Pt]) -> Result<Vec<Pt>, String> {
        let rng = &mut self.rng;
        if kind == "imitate" {
            let th = headings(g);
            let noise: Vec<f64> = (0..th.len()).map(|_| rng.normal(0.0, 0.05)).collect();
            let sm = scipy::gaussian_filter1d(&noise, 6.0, scipy::Mode::Reflect);
            let t: Vec<f64> = th.iter().zip(&sm).map(|(a, b)| a + b).collect();
            return Ok(integrate(&t, g[0], STEP));
        }
        if kind == "exaggerate" {
            let (gain, scale) = (u(rng, 1.7, 2.5), u(rng, 1.2, 1.5));
            return Ok(amplify(g, gain, scale));
        }
        let style = ["ruled", "meander", "hand"][pick_p(rng, &[0.25, 0.4, 0.35])];
        match style {
            "ruled" => {
                let t = u(rng, 1.2, 2.2);
                ruled(g, t)
            }
            "meander" => {
                let (a, b, c) = (u(rng, 0.8, 1.2), u(rng, 5.0, 9.0), u(rng, 5.0, 9.0));
                Ok(meander(g, a, b, c))
            }
            _ => {
                let (a, b) = (u(rng, 5.0, 8.0), u(rng, 1.6, 2.2));
                Ok(in_hand(g, own, a, b))
            }
        }
    }

    fn coverage_cost(&self, q: &[Pt], j0: usize, j1: usize, occ: &Grid) -> f64 {
        let tails: Vec<Pt> = if j0 > 0 || j1 < q.len() { q[..j0].iter().chain(&q[j1..]).copied().collect() } else { q.to_vec() };
        let on = occ.share(&tails, 3.0);
        let mid = ((q[j0].0 + q[j1].0) / 2.0, (q[j0].1 + q[j1].1) / 2.0);
        let tm = mean0(&tails);
        let drift = accel::dot(&[tm.0 - mid.0, tm.1 - mid.1], &[self.flow.0, self.flow.1]) / pyfloat::hypot(self.w, self.h);
        on - 0.8 * drift
    }

    fn other_hands(&self, src: usize) -> Vec<String> {
        let sh = self.layers[src].hand.clone();
        let v: Vec<String> = self.hands.iter().filter(|h| Some(*h) != sh.as_ref()).cloned().collect();
        if v.is_empty() { self.hands.clone() } else { v }
    }

    fn listener(&mut self, kind: &str, src: usize) -> Result<bool, String> {
        let (w, h) = (self.w, self.h);
        let s_line = self.layers[src].full.clone().unwrap();
        let (lmin, lmax) = if kind == "exaggerate" { (35.0, 70.0) } else { (55.0, 120.0) };
        let crowd = self.crowd(Some(src));
        let cf = |q: &[Pt]| crowd.share(q, 3.0);
        let Some((i0, i1)) = pick_gesture(&mut self.rng, &s_line, lmin, lmax, false, Some(&cf)) else { return Ok(false) };
        let g = s_line[i0..=i1].to_vec();
        let hs = self.other_hands(src);
        let hand = hs[pick_n(&mut self.rng, hs.len())].clone();
        let occ = raster(&self.layers, w, h, 3.0).dilated(1);
        let n = chord_normal(&g);
        let g_im = u(&mut self.rng, 3.0, 5.0);
        let g_ex = u(&mut self.rng, 1.5, 3.0);
        let g_other = u(&mut self.rng, 6.0, 10.0);
        let gap = match kind { "imitate" => g_im, "exaggerate" => g_ex, _ => g_other };
        let mut best: Option<(f64, Vec<Pt>, usize, usize)> = None;
        let gm = mean0(&g);
        let gmid = ((g[0].0 + g[g.len() - 1].0) / 2.0, (g[0].1 + g[g.len() - 1].1) / 2.0);
        for _trial in 0..3 {
            let len = pyfloat::round_ndigits(u(&mut self.rng, 1.4, 2.4), 1);
            let wh = (w * u(&mut self.rng, 0.35, 0.55), h * u(&mut self.rng, 0.35, 0.55));
            let own = self.hand_line(&hand, len, wh)?;
            let ins = self.borrow(kind, &g, &own)?;
            let (tho, thi) = (headings(&own), headings(&ins));
            let kfs = [u(&mut self.rng, 0.15, 0.4), u(&mut self.rng, 0.6, 0.85)];
            for kf in kfs {
                let k = pyfloat::int(tho.len() as f64 * kf) as usize;
                let th_ins: Vec<f64> = thi.iter().map(|&t| (t - thi[0]) + tho[k]).collect();
                let last = th_ins[th_ins.len() - 1];
                let mut th: Vec<f64> = tho[..k].to_vec();
                th.extend_from_slice(&th_ins);
                th.extend(tho[k..].iter().map(|&t| (t - tho[k]) + last));
                let line = integrate(&th, (0.0, 0.0), STEP);
                let (j0, j1) = (k, k + th_ins.len());
                let line = rotate(&line, line[j0], -pyfloat::degrees(tho[k] - thi[0]));
                for sgn in [1.0, -1.0] {
                    let off = ((n.0 * sgn) * gap, (n.1 * sgn) * gap);
                    let q: Vec<Pt> = if kind == "exaggerate" {
                        let lm = mean0(&line[j0..=j1]);
                        line.iter().map(|&p| add(add(sub(p, lm), gm), off)).collect()
                    } else {
                        let lmid = ((line[j0].0 + line[j1].0) / 2.0, (line[j0].1 + line[j1].1) / 2.0);
                        line.iter().map(|&p| add(add(sub(p, lmid), gmid), off)).collect()
                    };
                    let Some(q) = fit_tails(&q, j0, j1, w, h, self.m) else { continue };
                    let cost = self.coverage_cost(&q, j0, j1, &occ) + 0.05 * self.rng.random();
                    if best.as_ref().is_none_or(|b| cost < b.0) {
                        best = Some((cost, q, j0, j1));
                    }
                }
            }
        }
        let Some((_, placed, j0, j1)) = best else { return Ok(false) };
        let src_ink = self.layers[src].ink;
        let ink = self.own_pen(src_ink);
        let has_bold = self.layers.iter().any(|l| l.pen >= self.bold);
        let pen = if kind == "exaggerate" {
            if has_bold { 0.5 } else { self.bold }
        } else {
            pyfloat::round_ndigits([0.3, 0.35][pick_n(&mut self.rng, 2)], 2)
        };
        let heard = self.heard_pen(src_ink, ink);
        let lines = [placed[..=j0].to_vec(), placed[j0..=j1].to_vec(), placed[j1..].to_vec()];
        let inks = [ink, heard, ink];
        let keep: Vec<usize> = (0..3).filter(|&i| lines[i].len() >= 2).collect();
        let mut l = Layer::new("listener", ink, pen, keep.iter().map(|&i| lines[i].clone()).collect(), Some(hand));
        l.inks = keep.iter().map(|&i| inks[i]).collect();
        l.full = Some(placed);
        self.push_layer(l);
        Ok(true)
    }

    fn refuser(&mut self, src: usize) -> Result<bool, String> {
        let (w, h) = (self.w, self.h);
        let r = u(&mut self.rng, 2.5, 5.0);
        let hs = self.other_hands(src);
        let hand = hs[pick_n(&mut self.rng, hs.len())].clone();
        let len = pyfloat::round_ndigits(u(&mut self.rng, 1.4, 2.4), 1);
        let wh = (w * u(&mut self.rng, 0.3, 0.5), h * u(&mut self.rng, 0.3, 0.5));
        let own = self.hand_line(&hand, len, wh)?;
        let s_line = self.layers[src].full.clone().unwrap();
        let others = self.layers[src].lines.clone();
        for _ in 0..6 {
            let p = s_line[self.rng.integers(s_line.len() as u64) as usize];
            let (n0, n1) = (self.rng.normal(0.0, 6.0), self.rng.normal(0.0, 6.0));
            let c = (p.0 + n0, p.1 + n1);
            let q = rotate(&own, mean0(&own), u(&mut self.rng, 0.0, 360.0));
            let m = mean0(&q);
            let q = self.settle(&q.iter().map(|&z| add(sub(z, m), c)).collect::<Vec<_>>());
            let (out, wh_) = detour(&q, &others, r)?;
            let Some(out) = out else { continue };
            if wh_.is_empty() || !inside(&out, w, h, 2.0) {
                continue;
            }
            let src_ink = self.layers[src].ink;
            let ink = self.own_pen(src_ink);
            let heard = self.heard_pen(src_ink, ink);
            let sa = arclen(&out);
            let mut cuts: Vec<usize> = vec![0, out.len() - 1];
            for &(s0, s1) in &wh_ {
                for v in [s0, s1] {
                    cuts.push(sa.partition_point(|&x| x < v));
                }
            }
            cuts.sort_unstable();
            cuts.dedup();
            let (mut lines, mut inks) = (Vec::new(), Vec::new());
            for wv in cuts.windows(2) {
                let (i0, i1) = (wv[0], wv[1]);
                if i1 < i0 + 1 {
                    continue;
                }
                let mid = sa[(i0 + i1) / 2];
                lines.push(out[i0..(i1 + 1).min(out.len())].to_vec());
                inks.push(if wh_.iter().any(|&(s0, s1)| s0 <= mid && mid <= s1) { heard } else { ink });
            }
            let pen = pyfloat::round_ndigits([0.3, 0.35][pick_n(&mut self.rng, 2)], 2);
            let mut l = Layer::new("listener", ink, pen, lines, Some(hand));
            l.inks = inks;
            l.full = Some(out);
            self.push_layer(l);
            return Ok(true);
        }
        Ok(false)
    }

    fn echo_spot(&mut self, gc: Pt) -> Option<Pt> {
        let cell = 2.0;
        let occ = raster(&self.layers, self.w, self.h, cell);
        let d = occ.edt(cell);
        let (ny, nx) = (occ.ny, occ.nx);
        let mut best = (f64::NEG_INFINITY, 0usize);
        for j in 0..ny * nx {
            let (yy, xx) = (j / nx, j % nx);
            let (cx, cy) = ((xx as f64 + 0.5) * cell, (yy as f64 + 0.5) * cell);
            let edge = cx.min(cy).min(self.w - cx).min(self.h - cy);
            let dist = npmath::hypot(cx - gc.0, cy - gc.1);
            let ok = dist > 35.0 && dist < 90.0 && edge > 16.0 && d[j] > 6.0 && d[j] < 16.0;
            let r = self.rng.random();
            let sc = if ok { d[j] + r * 3.0 } else { -1.0 };
            if sc > best.0 {
                best = (sc, j);
            }
        }
        let j = best.1;
        if best.0 < 0.0 {
            return None;
        }
        Some((((j % nx) as f64 + 0.5) * cell, ((j / nx) as f64 + 0.5) * cell))
    }

    fn echo(&mut self, src: usize) -> Result<bool, String> {
        let s_line = self.layers[src].full.clone().unwrap();
        let Some((a, b)) = pick_gesture(&mut self.rng, &s_line, 25.0, 55.0, false, None) else { return Ok(false) };
        let g = &s_line[a..=b];
        let gc = mean0(g);
        let Some(spot) = self.echo_spot(gc) else { return Ok(false) };
        let reps = [1, 2, 3][pick_p(&mut self.rng, &[0.25, 0.45, 0.3])];
        let (lo, hi) = bounds(g);
        let size = pyfloat::max(pyfloat::max(hi.0 - lo.0, hi.1 - lo.1), 1e-9);
        let lo_k = pyfloat::min(28.0 / size, 1.0);
        let k0 = u(&mut self.rng, 0.75, 1.0).max(lo_k).min(1.0);
        let ang = u(&mut self.rng, -25.0, 25.0);
        let s0 = pyfloat::cos(pyfloat::radians(u(&mut self.rng, 0.0, 360.0)));
        let sq = pyfloat::pow(s0, 2.0);
        let one = 1.0 - sq;
        let sgn = [-1.0, 1.0][self.rng.integers(2) as usize];
        let step_dir = (s0, (if 0.0 > one { 0.0 } else { one }).sqrt() * sgn);
        let (mut pos, mut k) = (spot, k0);
        let mut lines = Vec::new();
        for _ in 0..reps {
            let z: Vec<Pt> = g.iter().map(|&p| ((p.0 - gc.0) * k, (p.1 - gc.1) * k)).collect();
            let q: Vec<Pt> = rotate(&z, (0.0, 0.0), ang).into_iter().map(|p| add(p, pos)).collect();
            if !inside(&q, self.w, self.h, self.m) {
                break;
            }
            let (ql, qh) = bounds(&q);
            let ext = pyfloat::max(qh.0 - ql.0, qh.1 - ql.1);
            lines.push(q);
            let st = ext * 0.75 + 3.0;
            pos = (pos.0 + step_dir.0 * st, pos.1 + step_dir.1 * st);
            k *= u(&mut self.rng, 0.7, 0.82);
            if k * size < 20.0 {
                break;
            }
        }
        if lines.is_empty() {
            return Ok(false);
        }
        let ink = light_of(if self.mode == "accent" { self.accent() } else { self.layers[src].ink });
        let pen = pyfloat::round_ndigits([0.3, 0.35][pick_n(&mut self.rng, 2)], 2);
        self.push_layer(Layer::new("echo", ink, pen, lines, None));
        Ok(true)
    }

    fn calm(&mut self, src: usize) -> Result<bool, String> {
        let s_line = self.layers[src].full.clone().unwrap();
        let Some((a, b)) = pick_gesture(&mut self.rng, &s_line, 30.0, 70.0, true, None) else { return Ok(false) };
        let g = &s_line[a..=b];
        let gain = u(&mut self.rng, 0.12, 0.3);
        let q = push0(g, gain, 1.0);
        let q = similar_to(&q, g[0], g[g.len() - 1]);
        let q = resample(&q, STEP);
        if !inside(&q, self.w, self.h, 3.0) {
            return Ok(false);
        }
        let src_ink = self.layers[src].ink;
        let own = self.own_pen(src_ink);
        let ink = self.heard_pen(src_ink, own);
        self.push_layer(Layer::new("calm", ink, 0.3, vec![q], None));
        Ok(true)
    }

    fn nest(&mut self, src: usize) -> Result<bool, String> {
        let cell = 1.0;
        let occ = raster(std::iter::once(&self.layers[src]), self.w, self.h, cell);
        let d = occ.edt(cell);
        let (ny, nx) = (occ.ny, occ.nx);
        let cand: Vec<(usize, usize)> = (0..ny * nx).filter(|&j| d[j] > 7.0 && d[j] < 18.0).map(|j| (j / nx, j % nx)).collect();
        if cand.is_empty() {
            return Ok(false);
        }
        let order = self.rng.permutation(cand.len());
        let angs = npmath::linspace_open(0.0, 2.0 * PI, 12);
        let mut best: Option<(f64, Pt)> = None;
        for &j in order.iter().take(600) {
            let (y, x) = cand[j];
            let r = d[y * nx + x];
            let mut hits = 0;
            let ts = super::kitpros::arange(r, 3.2 * r, cell);
            for &a in &angs {
                let (ca, sa) = (pyfloat::cos(a), pyfloat::sin(a));
                for &t in &ts {
                    let xx = (x as f64 + ca * t / cell) as i64;
                    let yy = (y as f64 + sa * t / cell) as i64;
                    if !(0 <= xx && xx < nx as i64 && 0 <= yy && yy < ny as i64) {
                        break;
                    }
                    if occ.occ[yy as usize * nx + xx as usize] {
                        hits += 1;
                        break;
                    }
                }
            }
            if hits >= 9 && best.as_ref().is_none_or(|b| r > b.0) {
                best = Some((r, ((x as f64 + 0.5) * cell, (y as f64 + 0.5) * cell)));
            }
        }
        let Some((r, c)) = best else { return Ok(false) };
        let s_line = self.layers[src].full.clone().unwrap();
        let Some((a, b)) = pick_gesture(&mut self.rng, &s_line, 20.0, 45.0, false, None) else { return Ok(false) };
        let g = &s_line[a..=b];
        let gm = mean0(g);
        let mut mx = f64::NEG_INFINITY;
        for &p in g {
            let (dx, dy) = (p.0 - gm.0, p.1 - gm.1);
            let v = (dx * dx + dy * dy).sqrt();
            if v > mx || v.is_nan() {
                mx = v;
            }
        }
        let k = 0.62 * r / pyfloat::max(mx, 1e-9);
        let z: Vec<Pt> = g.iter().map(|&p| ((p.0 - gm.0) * k, (p.1 - gm.1) * k)).collect();
        let ang = u(&mut self.rng, 0.0, 360.0);
        let q: Vec<Pt> = rotate(&z, (0.0, 0.0), ang).into_iter().map(|p| add(p, c)).collect();
        let src_ink = self.layers[src].ink;
        let own = self.own_pen(src_ink);
        let ink = self.heard_pen(src_ink, own);
        let pen = pyfloat::round_ndigits([0.3, 0.4, 0.5][pick_n(&mut self.rng, 3)], 2);
        self.push_layer(Layer::new("nest", ink, pen, vec![q], None));
        Ok(true)
    }

    fn bind(&mut self, a: usize, b: usize) -> Result<bool, String> {
        let la = self.layers[a].full.clone().unwrap();
        let lb = self.layers[b].full.clone().unwrap();
        if la.len() < 8 || lb.len() < 8 {
            return Err("IndexError: index -8 is out of bounds".into());
        }
        let (na, nb) = (la.len(), lb.len());
        let mut best: Option<(f64, Pt, Pt, Pt, Pt)> = None;
        for (ea, ta) in [(la[na - 1], sub(la[na - 1], la[na - 8])), (la[0], sub(la[0], la[7]))] {
            for (sb, tb) in [(lb[0], sub(lb[7], lb[0])), (lb[nb - 1], sub(lb[nb - 8], lb[nb - 1]))] {
                let dist = norm(sub(sb, ea));
                if (25.0..=150.0).contains(&dist) && best.as_ref().is_none_or(|bb| dist < bb.0) {
                    best = Some((dist, ea, ta, sb, tb));
                }
            }
        }
        let Some((dist, p0, t0, p1, t1)) = best else { return Ok(false) };
        let n0 = pyfloat::max(norm(t0), 1e-9);
        let t0 = (t0.0 / n0, t0.1 / n0);
        let n1 = pyfloat::max(norm(t1), 1e-9);
        let t1 = (t1.0 / n1, t1.1 / n1);
        let hh = dist * u(&mut self.rng, 0.35, 0.6);
        let num = (pyfloat::int(dist * 3.0 / STEP)).max(20) as usize;
        let us = npmath::linspace(0.0, 1.0, num);
        let q: Vec<Pt> = us.iter().map(|&x| {
            let u3 = pyfloat::pow(x, 3.0);
            let u2 = x * x;
            let a_ = (2.0 * u3 - 3.0 * u2) + 1.0;
            let b_ = ((u3 - 2.0 * u2) + x) * hh;
            let c_ = -2.0 * u3 + 3.0 * u2;
            let d_ = (u3 - u2) * hh;
            let f = |p0: f64, t0: f64, p1: f64, t1: f64| ((a_ * p0 + (b_ * t0) * 3.0) + c_ * p1) + (d_ * t1) * 3.0;
            (f(p0.0, t0.0, p1.0, t1.0), f(p0.1, t0.1, p1.1, t1.1))
        }).collect();
        let q = resample(&q, STEP);
        if !inside(&q, self.w, self.h, 2.0) {
            return Ok(false);
        }
        let mid = q.len() / 2;
        let (ia, ib) = (self.layers[a].ink, self.layers[b].ink);
        let mut l = Layer::new("bind", ia, 0.35, vec![q[..=mid].to_vec(), q[mid..].to_vec()], None);
        l.inks = if self.mode == "pair" { vec![ia, ib] } else { vec![self.accent(), self.accent()] };
        l.full = Some(q);
        self.push_layer(l);
        Ok(true)
    }

    fn place_mask(&mut self) -> Result<(), String> {
        let (w, h) = (self.w, self.h);
        let cell = 4.0;
        let rs: Vec<Grid> = self.layers.iter().map(|l| raster(std::iter::once(l), w, h, cell).dilated(2)).collect();
        let (nx, ny) = ((w / cell).ceil() as usize, (h / cell).ceil() as usize);
        let mut best = (f64::NEG_INFINITY, 0usize);
        for j in 0..ny * nx {
            let cnt = rs.iter().filter(|g| g.occ[j]).count() as f64;
            let (yy, xx) = (j / nx, j % nx);
            let (cx, cy) = ((xx as f64 + 0.5) * cell, (yy as f64 + 0.5) * cell);
            let ex = (cx - w / 2.0) / (0.35 * w);
            let ey = (cy - h / 2.0) / (0.35 * h);
            let central = libm_exp(-(ex * ex + ey * ey));
            let b = if cnt >= 2.0 { 1.0 } else { 0.0 };
            let r = self.rng.random();
            let sc = (b * cnt) * central + r * 0.2;
            if sc > best.0 {
                best = (sc, j);
            }
        }
        let j = best.1;
        let c = (((j % nx) as f64 + 0.5) * cell, ((j / nx) as f64 + 0.5) * cell);
        let mn = pyfloat::min(w, h);
        let mut bw = mn * u(&mut self.rng, 0.13, 0.22);
        let mut bh = mn * u(&mut self.rng, 0.28, 0.45);
        if self.rng.random() < 0.4 {
            std::mem::swap(&mut bw, &mut bh);
        }
        let shape = ["torn", "cut"][pick_p(&mut self.rng, &[0.6, 0.4])];
        let poly = cover_polygon(&mut self.rng, c, bw, bh, shape, 8.0, None, None);
        let ring = resample(&poly, STEP);
        let s = arclen(&ring);
        let total = s[s.len() - 1];
        let mut runs = Vec::new();
        let nr = [0, 1, 2][pick_p(&mut self.rng, &[0.15, 0.5, 0.35])];
        for _ in 0..nr {
            let a = u(&mut self.rng, 0.0, total);
            let b = a + u(&mut self.rng, 0.15, 0.35) * total;
            let idx: Vec<usize> = if b <= total {
                (0..s.len()).filter(|&i| s[i] >= a && s[i] <= b).collect()
            } else {
                (0..s.len()).filter(|&i| s[i] >= a).chain((0..s.len()).filter(|&i| s[i] <= b - total)).collect()
            };
            if idx.len() > 4 {
                runs.push(idx.iter().map(|&i| ring[i]).collect::<Vec<Pt>>());
            }
        }
        let ink = light_of(self.accent());
        let at = self.push_layer(Layer::new("mask", ink, 0.3, runs, None));
        self.mask = Some((at, poly, at));
        Ok(())
    }

    // -- the whole sheet -----------------------------------------------------
    fn cands(&self) -> Vec<usize> {
        (0..self.layers.len()).filter(|&i| matches!(self.layers[i].role, "speaker" | "listener" | "found")).collect()
    }

    fn compose(&mut self) -> Result<(), String> {
        let n_speak = [1, 2][pick_p(&mut self.rng, &[0.4, 0.6])];
        if self.rng.random() < self.river_p {
            self.river()?;
        }
        for i in 0..n_speak {
            self.speaker(i)?;
        }
        let n_listen: usize = [3, 4][pick_p(&mut self.rng, &[0.6, 0.4])];
        let mut mask_after: Option<usize> = None;
        if self.rng.random() < self.mask_p {
            let d = self.rng.integers_range(1, 3) as i64;
            mask_after = Some((n_listen as i64 - d).max(1) as usize);
        }
        let n_later = [1, 2][pick_p(&mut self.rng, &[0.5, 0.5])];
        let mut used: BTreeMap<&str, usize> = BTreeMap::new();
        let (mut heard, mut tries) = (0usize, 0);
        while tries < 16 {
            tries += 1;
            let want = n_listen + if self.density_now() < self.band.0 { 1 } else { 0 };
            if heard >= want.min(5) || self.density_now() > self.band.1 {
                break;
            }
            if mask_after == Some(heard) && self.mask.is_none() {
                self.place_mask()?;
            }
            let spliced: Vec<&'static str> = self.kinds.iter().copied()
                .filter(|k| SPLICED.contains(k) && *used.get(k).unwrap_or(&0) < cap(k)).collect();
            if spliced.is_empty() {
                break;
            }
            let kind = spliced[pick_p(&mut self.rng, &spliced.iter().map(|k| weight(k)).collect::<Vec<_>>())];
            let cands = self.cands();
            let wv: Vec<f64> = (0..cands.len()).map(|i| 1.0 + 1.0 * i as f64).collect();
            let s = npmath::sum(&wv);
            let p: Vec<f64> = wv.iter().map(|x| x / s).collect();
            let src = cands[self.rng.choice_p(&p)];
            let ok = if kind == "refuse" { self.refuser(src)? } else { self.listener(kind, src)? };
            if ok {
                heard += 1;
                *used.entry(kind).or_insert(0) += 1;
            }
        }
        if mask_after.is_some() && self.mask.is_none() {
            self.place_mask()?;
        }
        let (mut done, mut tries) = (0, 0);
        while done < n_later && tries < 10 {
            tries += 1;
            let later: Vec<&'static str> = self.kinds.iter().copied()
                .filter(|k| LATER.contains(k) && *used.get(k).unwrap_or(&0) < cap(k)).collect();
            if later.is_empty() || self.density_now() > self.band.1 {
                break;
            }
            let kind = later[pick_p(&mut self.rng, &later.iter().map(|k| weight(k)).collect::<Vec<_>>())];
            let cands = self.cands();
            let src = cands[self.rng.integers(cands.len() as u64) as usize];
            let ok = match kind {
                "bind" => {
                    if cands.len() < 2 {
                        continue;
                    }
                    let ij = self.rng.choice_noreplace(cands.len(), 2)?;
                    self.bind(cands[ij[0]], cands[ij[1]])?
                }
                "echo" => self.echo(src)?,
                "calm" => self.calm(src)?,
                _ => self.nest(src)?,
            };
            if ok {
                done += 1;
                *used.entry(kind).or_insert(0) += 1;
            }
        }
        self.apply_mask()?;
        self.overlaps()
    }

    fn apply_mask(&mut self) -> Result<(), String> {
        let Some((mi, poly, at_index)) = self.mask.clone() else { return Ok(()) };
        let mut pg = Geom::polygon(&poly)?;
        pg.prepare();
        let contains = |l: &[Pt]| -> Result<Vec<bool>, String> { l.iter().map(|&(x, y)| pg.contains(&Geom::point(x, y))).collect() };
        // [layer, respect]
        let mut plan: Vec<(usize, bool)> = Vec::new();
        for i in 0..self.layers.len() {
            if i == mi {
                continue;
            }
            let mut hit = false;
            for l in &self.layers[i].lines {
                if contains(l)?.iter().any(|&b| b) {
                    hit = true;
                }
            }
            if !hit {
                continue;
            }
            let mut respect = i < at_index;
            if self.rng.random() < 0.15 {
                respect = !respect;
            }
            plan.push((i, respect));
        }
        if plan.len() >= 2 && plan.iter().all(|p| p.1) {
            plan.last_mut().unwrap().1 = false;
        }
        if plan.len() >= 2 && !plan.iter().any(|p| p.1) {
            plan[0].1 = true;
        }
        for (i, respect) in plan {
            if !respect {
                continue;
            }
            let (mut lines, mut inks) = (Vec::new(), Vec::new());
            for (l, &ink) in self.layers[i].lines.iter().zip(&self.layers[i].inks) {
                let ins = contains(l)?;
                for (a, b) in runs(&ins.iter().map(|&x| !x).collect::<Vec<_>>()) {
                    let q = &l[a..=b];
                    if q.len() >= 2 && (*arclen(q).last().unwrap() >= 3.0 || (a == 0 && b == l.len() - 1)) {
                        lines.push(q.to_vec());
                        inks.push(ink);
                    }
                }
            }
            self.layers[i].lines = lines;
            self.layers[i].inks = inks;
        }
        Ok(())
    }

    fn overlaps(&mut self) -> Result<(), String> {
        let mut ls: BTreeMap<(usize, usize), Geom> = BTreeMap::new();
        for (i, l) in self.layers.iter().enumerate() {
            for (j, q) in l.lines.iter().enumerate() {
                if q.len() > 1 {
                    ls.insert((i, j), Geom::line_string(q)?);
                }
            }
        }
        let mut gaps: BTreeMap<(usize, usize), Vec<(f64, f64)>> = BTreeMap::new();
        let nl = self.layers.len();
        for a in 0..nl {
            for b in a + 1..nl {
                if self.layers[a].role == "mask" || self.layers[b].role == "mask" {
                    continue;
                }
                // (sa, (a, ja), sb, (b, jb))
                let mut pts: Vec<(f64, usize, f64, usize)> = Vec::new();
                for ja in 0..self.layers[a].lines.len() {
                    for jb in 0..self.layers[b].lines.len() {
                        let (Some(la), Some(lb)) = (ls.get(&(a, ja)), ls.get(&(b, jb))) else { continue };
                        let x = la.intersection(lb)?;
                        for p in points_of(&x)? {
                            pts.push((la.project(&p)?, ja, lb.project(&p)?, jb));
                        }
                    }
                }
                if pts.is_empty() {
                    continue;
                }
                let mut mode = ["weave", "yield"][pick_p(&mut self.rng, &[0.6, 0.4])];
                if matches!(self.layers[b].role, "echo" | "calm" | "nest") && mode == "weave" {
                    mode = ["weave", "yield"][pick_p(&mut self.rng, &[0.5, 0.5])];
                }
                // sort by ((a, ja), sa): a is fixed, so ja then sa (stable)
                pts.sort_by(|x, y| x.1.cmp(&y.1).then(x.0.partial_cmp(&y.0).unwrap_or(std::cmp::Ordering::Equal)));
                for (n, &(sa, ja, sb, jb)) in pts.iter().enumerate() {
                    let (under, s, half) = if mode == "weave" {
                        if n % 2 == 0 {
                            ((b, jb), sb, self.layers[a].pen / 2.0 + 0.5)
                        } else {
                            ((a, ja), sa, self.layers[b].pen / 2.0 + 0.5)
                        }
                    } else {
                        ((b, jb), sb, self.layers[a].pen / 2.0 + u(&mut self.rng, 1.0, 1.6))
                    };
                    gaps.entry(under).or_default().push((s - half, s + half));
                }
            }
        }
        // each line becomes its pieces, then short pieces are dropped
        let mut pieces: Vec<Vec<Vec<Vec<Pt>>>> = self.layers.iter().map(|l| l.lines.iter().map(|q| vec![q.clone()]).collect()).collect();
        for ((i, j), cuts) in &gaps {
            pieces[*i][*j] = gapped(&self.layers[*i].lines[*j], cuts);
        }
        for (l, ps) in self.layers.iter_mut().zip(pieces) {
            let (mut flat, mut inks) = (Vec::new(), Vec::new());
            for (qs, &ink) in ps.into_iter().zip(&l.inks) {
                for q in qs {
                    if q.len() >= 2 && *arclen(&q).last().unwrap() >= 1.5 {
                        flat.push(q);
                        inks.push(ink);
                    }
                }
            }
            l.lines = flat;
            l.inks = inks;
        }
        Ok(())
    }
}

extern "C" {
    #[link_name = "exp"]
    fn c_exp(x: f64) -> f64;
}

#[inline(never)]
fn libm_exp(x: f64) -> f64 {
    // SAFETY: libm's exp
    unsafe { c_exp(x) }
}

/// `_points(x)`: the crossing points of an intersection (a line overlap as its midpoint).
fn points_of(x: &Geom) -> Result<Vec<Geom>, String> {
    if x.is_empty() {
        return Ok(Vec::new());
    }
    match x.type_id() {
        poly::POINT => Ok(vec![x.to_owned_geom()]),
        poly::MULTIPOINT => Ok(x.parts().iter().map(|g| g.to_owned_geom()).collect()),
        poly::GEOMETRYCOLLECTION | poly::MULTILINESTRING | poly::LINESTRING => {
            let parts: Vec<Geom> = if x.type_id() == poly::LINESTRING { vec![x.to_owned_geom()] }
                                   else { x.parts().iter().map(|g| g.to_owned_geom()).collect() };
            let mut out = Vec::new();
            for g in parts {
                match g.type_id() {
                    poly::POINT => out.push(g),
                    poly::LINESTRING => out.push(g.interpolate_normalized(0.5)?),
                    _ => {}
                }
            }
            Ok(out)
        }
        _ => Ok(Vec::new()),
    }
}

/// `_runs(mask)`: (first, last) index of each run of true values.
fn runs(mask: &[bool]) -> Vec<(usize, usize)> {
    let mut out = Vec::new();
    let mut start = None;
    for (i, &m) in mask.iter().enumerate() {
        match (m, start) {
            (true, None) => start = Some(i),
            (false, Some(s)) => {
                out.push((s, i - 1));
                start = None;
            }
            _ => {}
        }
    }
    if let Some(s) = start {
        out.push((s, mask.len() - 1));
    }
    out
}

fn gapped(l: &[Pt], cuts: &[(f64, f64)]) -> Vec<Vec<Pt>> {
    let s = arclen(l);
    let keep: Vec<bool> = s.iter().map(|&v| !cuts.iter().any(|&(a, b)| v > a && v < b)).collect();
    runs(&keep).into_iter().filter(|(a, b)| b > a).map(|(a, b)| l[a..=b].to_vec()).collect()
}

/// `detour(line, others, r)`: (the line walking the others' halo, [(s0, s1)]); (None, []) when a
/// run cannot be resolved.
#[allow(clippy::type_complexity)]
pub(crate) fn detour(line: &[Pt], others: &[Vec<Pt>], r: f64) -> Result<(Option<Vec<Pt>>, Vec<(f64, f64)>), String> {
    let b12 = Buffer { quad_segs: 12, ..Buffer::METHOD };
    let mut bufs = Vec::new();
    for o in others {
        if o.len() > 1 {
            bufs.push(Geom::line_string(o)?.buffer(r, &b12)?);
        }
    }
    let mut buf = poly::unary_union(bufs.iter())?;
    buf.prepare();
    let ins: Vec<bool> = line.iter().map(|&(x, y)| buf.contains(&Geom::point(x, y))).collect::<Result<_, _>>()?;
    if !ins.iter().any(|&b| b) {
        return Ok((Some(line.to_vec()), Vec::new()));
    }
    let mut rings: Vec<Vec<Pt>> = Vec::new();
    let polys: Vec<Geom> = if buf.type_id() == poly::POLYGON { vec![buf.to_owned_geom()] }
                           else { buf.parts().iter().map(|g| g.to_owned_geom()).collect() };
    for pg in &polys {
        rings.push(resample(&pg.exterior().coords(), STEP));
        for hole in pg.interiors() {
            rings.push(resample(&hole.coords(), STEP));
        }
    }
    let mut pieces: Vec<Vec<Pt>> = Vec::new();
    let mut where_: Vec<(f64, f64)> = Vec::new();
    let n = line.len();
    let mut a0: Option<usize> = Some(0);
    for (a, b) in runs(&ins) {
        if a == 0 || b == n - 1 {
            if a == 0 {
                a0 = Some(b + 1);
            } else {
                pieces.push(line[a0.unwrap().min(a)..a].to_vec());
                a0 = None;
            }
            continue;
        }
        let (p, q) = (line[a - 1], line[b + 1]);
        let mut best: Option<Vec<Pt>> = None;
        for rr in &rings {
            let near = |z: Pt| -> usize {
                let mut bi = 0;
                let mut bv = f64::INFINITY;
                for (i, &v) in rr.iter().enumerate() {
                    let (dx, dy) = (v.0 - z.0, v.1 - z.1);
                    let d = (dx * dx + dy * dy).sqrt();
                    if d < bv {
                        bv = d;
                        bi = i;
                    }
                }
                bi
            };
            let (i0, i1) = (near(p), near(q));
            if norm(sub(rr[i0], p)) > 1.5 || norm(sub(rr[i1], q)) > 1.5 {
                continue;
            }
            let nn = (rr.len() - 1) as i64;
            let (i0, i1) = (i0 as i64, i1 as i64);
            let fwd = (i1 - i0).rem_euclid(nn);
            let bwd = (i0 - i1).rem_euclid(nn);
            let path: Vec<Pt> = if fwd <= bwd {
                (0..=fwd).map(|t| rr[(i0 + t).rem_euclid(nn) as usize]).collect()
            } else {
                (0..=bwd).map(|t| rr[(i0 - t).rem_euclid(nn) as usize]).collect()
            };
            if best.as_ref().is_none_or(|bb| path.len() < bb.len()) {
                best = Some(path);
            }
        }
        let Some(best) = best else { return Ok((None, Vec::new())) };
        let straight = (b - a + 2) as f64 * STEP;
        if best.len() as f64 * STEP > pyfloat::max(5.0 * straight, 12.0 * r) {
            return Ok((None, Vec::new()));
        }
        let start = a0.unwrap_or(0);
        pieces.push(if start <= a { line[start..a].to_vec() } else { Vec::new() });
        let mut s0 = 0.0;
        let mut first = true;
        for x in &pieces {
            if x.len() > 1 {
                let v = *arclen(x).last().unwrap();
                if first {
                    s0 = v;
                    first = false;
                } else {
                    s0 += v;
                }
            }
        }
        let lb = *arclen(&best).last().unwrap();
        pieces.push(best);
        where_.push((s0, s0 + lb));
        a0 = Some(b + 1);
    }
    if let Some(s) = a0 {
        pieces.push(if s <= n { line[s..].to_vec() } else { Vec::new() });
    }
    let pieces: Vec<Vec<Pt>> = pieces.into_iter().filter(|x| !x.is_empty()).collect();
    if pieces.is_empty() {
        return Ok((None, Vec::new()));
    }
    let out = resample(&pieces.concat(), STEP);
    if out.len() < 20 {
        return Ok((None, Vec::new()));
    }
    Ok((Some(out), where_))
}

// ---------------------------------------------------------------------------
// the arranger
// ---------------------------------------------------------------------------

/// The arranger `listen`.
pub fn listen(ctx: &Ctx, parts: &[Part], a: &Map<String, Value>) -> Result<Vec<Mark>, String> {
    let [w, h] = ctx.frame;
    let hands: Vec<String> = parts.iter().filter_map(|p| p.voice_spec().get("hand").and_then(Value::as_str))
        .filter(|s| !s.is_empty()).map(str::to_string).collect();
    let kinds: Vec<String> = a["relations"].as_str().unwrap().split(',').map(|k| k.trim().to_string()).filter(|k| !k.is_empty()).collect();
    let mut c = Composer::new(ctx, hands, a["density"].as_f64().unwrap(), a["mask_p"].as_f64().unwrap(),
                              a["river_p"].as_f64().unwrap(), &kinds, a["pens"].as_i64().unwrap());
    c.compose()?;
    let (lo, hi) = ((1.0, 1.0), (w - 1.0, h - 1.0));
    let mut out = Vec::new();
    for l in &c.layers {
        for (j, q) in l.lines.iter().enumerate() {
            let pts: Vec<Pt> = q.iter().map(|p| (p.0.max(lo.0).min(hi.0), p.1.max(lo.1).min(hi.1))).collect();
            let mut m = Mark::new(pts);
            m.part = 0;
            m.meta.ink = Some(l.inks[j]);
            m.meta.pen = Some(l.pen);
            m.meta.of_role = Some(l.role);
            out.push(m);
        }
    }
    Ok(out)
}
