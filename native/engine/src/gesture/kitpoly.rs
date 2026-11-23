//! The polyphonic-sheet arrangers (`kit/poly_sheets.py`, `kit/poly_converse.py`, research commit
//! c712045): units of each part placed on the sheet, and annotation (one part comments on the
//! others' units by a band warped along a route).
//!
//! Ported: `poly_converse` (turns, reply by contrast / echo / alternate from measured line
//! statistics, length and weight answers, placement among 8 orientations, new topics) and
//! `poly_page` (body words in rows and columns, ltr / rtl, justified, glosses in the margin),
//! both with every annotation mode (`underline`, `bracket`, `encircle`, `tether`, `point`, `echo`,
//! `mixed`). `poly_scatter` is not ported (no built-in study uses it).
//!
//! numpy facts used here (measured on the installed wheels): reductions along axis 0 of an (N, k)
//! array are left folds from the first row (0 misses of 6,000 columns; pairwise misses 7,060);
//! `np.std(axis=0)` is that fold / n, the squared deviations folded again / n, `sqrt`;
//! `band_warp`'s `np.linalg.svd`, every `@` with a vector and `np.dot` / 1-D `np.linalg.norm` go
//! through Accelerate ([`accel`]); `Generator.gamma` is [`Rng::gamma`]. Builtin `sum()` over a
//! generator of numpy scalars is a plain left fold (CPython leaves its compensated float path at
//! the first non-exact float).

use serde_json::{Map, Value};

use crate::geom::Pt;
use crate::pyfloat;

use super::accel;
use super::kit::{self, Ctx, Mark, Part, Tag};
use super::kitnib::{self, arclength};
use super::npmath;
use super::nprandom::{Rng, SeedItem};
use super::regime::{maximum, minimum};
use super::scipy::{gaussian_filter1d, Mode};

const PI: f64 = std::f64::consts::PI;
const MIXABLE: [&str; 6] = ["underline", "bracket", "encircle", "tether", "point", "echo"];

fn f(p: &Map<String, Value>, k: &str) -> f64 {
    p[k].as_f64().unwrap()
}

fn i(p: &Map<String, Value>, k: &str) -> i64 {
    p[k].as_i64().unwrap()
}

fn st<'a>(p: &'a Map<String, Value>, k: &str) -> &'a str {
    p[k].as_str().unwrap()
}

/// `np.linalg.norm(x, axis=1)` of 2-vectors: `sqrt(a*a + b*b)`.
fn norm2(a: f64, b: f64) -> f64 {
    (a * a + b * b).sqrt()
}

/// A mean along axis 0 of points (numpy: a left fold from the first row, / n).
fn mean0(p: &[Pt]) -> Pt {
    let mut s = p[0];
    for q in &p[1..] {
        s.0 += q.0;
        s.1 += q.1;
    }
    (s.0 / p.len() as f64, s.1 / p.len() as f64)
}

// ---------------------------------------------------------------------------
// parts
// ---------------------------------------------------------------------------

/// `_variant(part, k, spec)`: the part restated with a seed derived from (part seed, k).
pub fn variant<'a>(part: &Part<'a>, k: i64, spec: Option<Map<String, Value>>) -> Part<'a> {
    let mut q = part.clone();
    if k != 0 {
        let mut r = Rng::from_items(&[SeedItem::Int(part.seed as u128), SeedItem::Int(0x9017), SeedItem::Int(k as u128)]);
        q.seed = r.integers_range(0, (1i64 << 31) - 1);
    }
    if let Some(s) = spec {
        q.spec = s;
    }
    q
}

fn grow(part: &Part, box_: [f64; 4], k: i64) -> Result<Vec<Mark>, String> {
    variant(part, k, None).voice(box_)
}

// ---------------------------------------------------------------------------
// geometry
// ---------------------------------------------------------------------------

/// `_bbox(marks)`: (lo, hi) of every point.
pub fn bbox(marks: &[Mark]) -> (Pt, Pt) {
    let mut lo = (f64::INFINITY, f64::INFINITY);
    let mut hi = (f64::NEG_INFINITY, f64::NEG_INFINITY);
    let mut any = false;
    for m in marks {
        for &(x, y) in &m.points {
            any = true;
            lo = (lo.0.min(x), lo.1.min(y));
            hi = (hi.0.max(x), hi.1.max(y));
        }
    }
    if !any {
        return ((f64::NAN, f64::NAN), (f64::NAN, f64::NAN));
    }
    (lo, hi)
}

fn bbox_checked(marks: &[Mark]) -> Result<(Pt, Pt), String> {
    if marks.iter().all(|m| m.points.is_empty()) {
        return Err("need at least one array to concatenate".into());
    }
    Ok(bbox(marks))
}

/// `core.native_bbox(marks)`: (lo, hi, scale) in native units, or None.
fn native_bbox(marks: &[Mark]) -> Option<(Pt, Pt, f64)> {
    if marks.is_empty() || marks.iter().any(|m| m.fit.is_none()) {
        return None;
    }
    let s0 = marks[0].fit.unwrap().0;
    let mut lo = (f64::INFINITY, f64::INFINITY);
    let mut hi = (f64::NEG_INFINITY, f64::NEG_INFINITY);
    for m in marks {
        let (s, o) = m.fit.unwrap();
        for &(x, y) in &m.points {
            let (a, b) = ((x - o.0) / s, (y - o.1) / s);
            lo = (lo.0.min(a), lo.1.min(b));
            hi = (hi.0.max(a), hi.1.max(b));
        }
    }
    Some((lo, hi, s0))
}

/// `_native_size(marks)`.
fn native_size(marks: &[Mark]) -> Result<Pt, String> {
    let (lo, hi) = match native_bbox(marks) {
        Some((lo, hi, _)) => (lo, hi),
        None => bbox_checked(marks)?,
    };
    Ok((maximum(hi.0 - lo.0, 1e-9), maximum(hi.1 - lo.1, 1e-9)))
}

/// `_at_native(marks, scale, centre)`.
fn at_native(marks: &[Mark], scale: f64, centre: Pt) -> Result<Vec<Mark>, String> {
    let (lo, hi) = bbox_checked(marks)?;
    let k = match native_bbox(marks) {
        Some((_, _, s)) => scale / s,
        None => scale,
    };
    let off = (centre.0 - (lo.0 + hi.0) / 2.0 * k, centre.1 - (lo.1 + hi.1) / 2.0 * k);
    Ok(marks.iter().map(|m| m.transformed(k, off)).collect())
}

/// `_rotate(marks, quarter, flip)`: quarter turns (x mirrored first) about the bbox centre.
fn rotate(marks: &[Mark], quarter: i64, flip: bool) -> Vec<Mark> {
    let q4 = quarter.rem_euclid(4);
    if marks.is_empty() || (q4 == 0 && !flip) {
        return marks.to_vec();
    }
    let (lo, hi) = bbox(marks);
    let c = ((lo.0 + hi.0) / 2.0, (lo.1 + hi.1) / 2.0);
    marks.iter().map(|m| {
        let mut out = m.clone();
        out.points = m.points.iter().map(|&(x, y)| {
            let mut q = (x - c.0, y - c.1);
            if flip {
                q = (q.0 * -1.0, q.1 * 1.0);
            }
            for _ in 0..q4 {
                q = (-q.1, q.0);
            }
            (q.0 + c.0, q.1 + c.1)
        }).collect();
        out.fit = None;
        out
    }).collect()
}

fn inside(p: Pt, r: [f64; 4]) -> bool {
    let [x0, y0, w, h] = r;
    p.0 >= x0 && p.0 <= x0 + w && p.1 >= y0 && p.1 <= y0 + h
}

/// `_cross`: the arc length where a segment from outside to inside crosses the rect (26 halvings).
fn cross(p_out: Pt, p_in: Pt, s_out: f64, s_in: f64, r: [f64; 4]) -> f64 {
    let (mut lo, mut hi) = (0.0, 1.0);
    let d = (p_in.0 - p_out.0, p_in.1 - p_out.1);
    for _ in 0..26 {
        let mid = 0.5 * (lo + hi);
        if inside((p_out.0 + mid * d.0, p_out.1 + mid * d.1), r) {
            hi = mid;
        } else {
            lo = mid;
        }
    }
    s_out + hi * (s_in - s_out)
}

/// `np.unique` of floats: sorted, equal values once.
fn unique(mut v: Vec<f64>) -> Vec<f64> {
    v.sort_by(|a, b| a.partial_cmp(b).unwrap());
    v.dedup();
    v
}

/// `clip_marks(marks, rect, min_len=0.8)`.
pub fn clip_marks(marks: Vec<Mark>, r: [f64; 4]) -> Vec<Mark> {
    let mut out = Vec::new();
    for m in marks {
        let p = &m.points;
        if p.len() < 2 {
            continue;
        }
        let ins: Vec<bool> = p.iter().map(|&q| inside(q, r)).collect();
        if ins.iter().all(|&b| b) {
            out.push(m);
            continue;
        }
        if !ins.iter().any(|&b| b) {
            continue;
        }
        let s = arclength(p);
        let n = p.len();
        let mut runs = Vec::new();
        let mut a = None;
        for j in 0..=n {
            let on = j < n && ins[j];
            match (a, on) {
                (None, true) => a = Some(j),
                (Some(st), false) => {
                    runs.push((st, j - 1));
                    a = None;
                }
                _ => {}
            }
        }
        for (a, b) in runs {
            let sa = if a > 0 { cross(p[a - 1], p[a], s[a - 1], s[a], r) } else { s[a] };
            let sb = if b < n - 1 { cross(p[b + 1], p[b], s[b + 1], s[b], r) } else { s[b] };
            let mut v = vec![sa];
            v.extend_from_slice(&s[a..=b]);
            v.push(sb);
            let ss = unique(v);
            if ss.len() < 2 || ss[ss.len() - 1] - ss[0] < 0.8 {
                continue;
            }
            let mut q = kitnib::remap(&m, &ss);
            q.fit = None;
            out.push(q);
        }
    }
    out
}

/// `cut_marks(marks, cuts)`: the voice's marks as one sequence, cut at global arc lengths.
fn cut_marks(marks: &[Mark], cuts: &[f64]) -> Vec<Vec<Mark>> {
    let lens: Vec<f64> = marks.iter().map(|m| kitnib::length(&m.points)).collect();
    let mut starts = vec![0.0];
    starts.extend(npmath::cumsum(&lens));
    let total = starts[starts.len() - 1];
    let mut edges = vec![0.0];
    edges.extend_from_slice(cuts);
    edges.push(total);
    let mut pieces = Vec::new();
    for w in edges.windows(2) {
        let (a, b) = (w[0], w[1]);
        let mut piece = Vec::new();
        for (j, m) in marks.iter().enumerate() {
            let (s0, l) = (starts[j], lens[j]);
            let lo = pyfloat::max(a, s0);
            let hi = pyfloat::min(b, s0 + l);
            if hi - lo <= 1e-9 {
                continue;
            }
            let s = arclength(&m.points);
            let (l0, h0) = (lo - s0, hi - s0);
            let mut v = vec![l0];
            v.extend(s.iter().copied().filter(|&x| x > l0 && x < h0));
            v.push(h0);
            let ss = unique(v);
            if ss.len() >= 2 {
                piece.push(kitnib::remap(m, &ss));
            }
        }
        if !piece.is_empty() {
            pieces.push(piece);
        }
    }
    pieces
}

fn smooth_path(p: &[Pt], sigma: f64) -> Vec<Pt> {
    if sigma <= 0.0 || p.len() < 3 {
        return p.to_vec();
    }
    let xs: Vec<f64> = p.iter().map(|q| q.0).collect();
    let ys: Vec<f64> = p.iter().map(|q| q.1).collect();
    gaussian_filter1d(&xs, sigma, Mode::Nearest).into_iter().zip(gaussian_filter1d(&ys, sigma, Mode::Nearest)).collect()
}

/// `_resample_path(path, n)`.
fn resample_path(p: &[Pt], n: usize) -> Vec<Pt> {
    let s = arclength(p);
    let l = s[s.len() - 1];
    if l <= 0.0 {
        return vec![p[0]; n];
    }
    let u = npmath::linspace(0.0, l, n);
    let xs: Vec<f64> = p.iter().map(|q| q.0).collect();
    let ys: Vec<f64> = p.iter().map(|q| q.1).collect();
    npmath::interp(&u, &s, &xs).into_iter().zip(npmath::interp(&u, &s, &ys)).collect()
}

/// Unit normals of a path: `np.gradient(p, axis=0)` normalised (+1e-12), turned left.
fn normals(p: &[Pt]) -> Result<Vec<Pt>, String> {
    if p.len() < 2 {
        return Err("Shape of array too small to calculate a numerical gradient".into());
    }
    let gx = npmath::gradient(&p.iter().map(|q| q.0).collect::<Vec<_>>());
    let gy = npmath::gradient(&p.iter().map(|q| q.1).collect::<Vec<_>>());
    Ok(gx.into_iter().zip(gy).map(|(a, b)| {
        let n = norm2(a, b) + 1e-12;
        let (a, b) = (a / n, b / n);
        (-b, a)
    }).collect())
}

/// `band_warp(lines, path, amp, reverse)`: the lines' principal axis along the path's arc length,
/// their minor axis along its normal (half-width amp at the 95th percentile).
fn band_warp(lines: &[Vec<Pt>], path: &[Pt], amp: f64, reverse: bool) -> Result<Vec<Vec<Pt>>, String> {
    let allp: Vec<Pt> = lines.iter().flatten().copied().collect();
    if allp.is_empty() {
        return Err("need at least one array to concatenate".into());
    }
    let c = mean0(&allp);
    let centred = |q: &[Pt]| -> Vec<f64> { q.iter().flat_map(|&(x, y)| [x - c.0, y - c.1]).collect() };
    let a0 = centred(&allp);
    let (_, _, vt) = accel::svd_thin(&a0, allp.len(), 2)?;
    if vt.len() < 4 {
        return Err("band_warp: a line of one point has no minor axis".into());
    }
    let (ax, mn) = ([vt[0], vt[1]], [vt[2], vt[3]]);
    let a_all = accel::matvec(&a0, allp.len(), 2, &ax);
    let p0 = lines[0][0];
    let first = accel::dot(&[p0.0 - c.0, p0.1 - c.1], &ax);
    let sgn = if (first > npmath::median(&a_all)) != reverse { -1.0 } else { 1.0 };
    let sa: Vec<f64> = a_all.iter().map(|v| sgn * v).collect();
    let a_lo = sa.iter().copied().fold(f64::INFINITY, f64::min);
    let a_hi = sa.iter().copied().fold(f64::NEG_INFINITY, f64::max);
    let b_all = accel::matvec(&a0, allp.len(), 2, &mn);
    let babs: Vec<f64> = b_all.iter().map(|v| v.abs()).collect();
    let b_max = pyfloat::max(npmath::percentile(&babs, 95.0), 1e-9);
    let path = resample_path(path, 600);
    let sp = arclength(&path);
    let l = sp[sp.len() - 1];
    let nrm = normals(&path)?;
    let (px, py): (Vec<f64>, Vec<f64>) = path.iter().copied().unzip();
    let (nx_, ny_): (Vec<f64>, Vec<f64>) = nrm.iter().copied().unzip();
    let span = pyfloat::max(a_hi - a_lo, 1e-9);
    let mut out = Vec::new();
    for q in lines {
        let qc = centred(q);
        let (a, b) = if q.len() == allp.len() && lines.len() == 1 {
            (a_all.clone(), b_all.clone())
        } else {
            (accel::matvec(&qc, q.len(), 2, &ax), accel::matvec(&qc, q.len(), 2, &mn))
        };
        let u: Vec<f64> = a.iter().map(|&v| (sgn * v - a_lo) / span * l).collect();
        let b: Vec<f64> = b.iter().map(|&v| v / b_max * amp).collect();
        let (x, y) = (npmath::interp(&u, &sp, &px), npmath::interp(&u, &sp, &py));
        let (nx, ny) = (npmath::interp(&u, &sp, &nx_), npmath::interp(&u, &sp, &ny_));
        out.push((0..u.len()).map(|j| (x[j] + nx[j] * b[j], y[j] + ny[j] * b[j])).collect());
    }
    Ok(out)
}

/// `_overlap(a, b, gap)`: box overlap (inflated by gap) as a share of the smaller box.
fn overlap(a: [f64; 4], b: [f64; 4], gap: f64) -> f64 {
    let [ax0, ay0, aw, ah] = a;
    let [bx0, by0, bw, bh] = b;
    let ix = pyfloat::min(ax0 + aw + gap, bx0 + bw + gap) - pyfloat::max(ax0 - gap, bx0 - gap);
    let iy = pyfloat::min(ay0 + ah + gap, by0 + bh + gap) - pyfloat::max(ay0 - gap, by0 - gap);
    if ix <= 0.0 || iy <= 0.0 {
        return 0.0;
    }
    ix * iy / pyfloat::max(pyfloat::min(aw * ah, bw * bh), 1e-9)
}

// ---------------------------------------------------------------------------
// units + annotation
// ---------------------------------------------------------------------------

/// One placed unit (`Unit`).
pub struct Unit {
    pub uid: usize,
    pub part: usize,
    pub marks: Vec<Mark>,
    pub lo: Pt,
    pub hi: Pt,
    /// ("row" | "gloss", row) on a page
    pub gloss: bool,
}

impl Unit {
    fn new(uid: usize, part: usize, marks: Vec<Mark>, gloss: bool) -> Unit {
        let (lo, hi) = bbox(&marks);
        Unit { uid, part, marks, lo, hi, gloss }
    }

    fn box_(&self) -> [f64; 4] {
        [self.lo.0, self.lo.1, self.hi.0 - self.lo.0, self.hi.1 - self.lo.1]
    }

    fn centre(&self) -> Pt {
        ((self.lo.0 + self.hi.0) / 2.0, (self.lo.1 + self.hi.1) / 2.0)
    }
}

/// An annotation target: (lo, hi, unit indices, mode).
struct Target {
    lo: Pt,
    hi: Pt,
    members: Vec<usize>,
    mode: Option<&'static str>,
}

fn longest<'u>(units: &'u [Unit], members: &[usize]) -> &'u Mark {
    // max(..., key=length): the first longest
    let mut best: Option<(&Mark, f64)> = None;
    for &j in members {
        for m in &units[j].marks {
            let l = kitnib::length(&m.points);
            if best.is_none_or(|(_, b)| l > b) {
                best = Some((m, l));
            }
        }
    }
    best.unwrap().0
}

/// `_bow(a, b, k)`: a quadratic arc from a to b bowed by k of the chord.
fn bow(a: Pt, b: Pt, k: f64) -> Vec<Pt> {
    let t = npmath::linspace(0.0, 1.0, 80);
    let v = (b.0 - a.0, b.1 - a.1);
    let n = (-v.1, v.0);
    let ctrl = ((a.0 + b.0) / 2.0 + n.0 * k, (a.1 + b.1) / 2.0 + n.1 * k);
    t.iter().map(|&t| {
        let u = 1.0 - t;
        let (c1, c2, c3) = (u * u, 2.0 * u * t, t * t);
        (c1 * a.0 + c2 * ctrl.0 + c3 * b.0, c1 * a.1 + c2 * ctrl.1 + c3 * b.1)
    }).collect()
}

/// `_annot_route(mode, tgt, units, frame_box, rng, gap)`: the route (mm), or None.
fn annot_route(md: &str, tg: &Target, units: &[Unit], fb: [f64; 4], rng: &mut Rng, gap: f64) -> Result<Option<Vec<Pt>>, String> {
    let (lo, hi) = (tg.lo, tg.hi);
    let (w, h) = (hi.0 - lo.0, hi.1 - lo.1);
    let [x0, y0, ww, hh] = fb;
    Ok(Some(match md {
        "underline" => {
            let y = hi.1 + gap;
            let sag = rng.uniform(-0.04, 0.04) * w;
            let xs = npmath::linspace(lo.0 - 0.06 * w, hi.0 + 0.06 * w, 50);
            let th = npmath::linspace(0.0, PI, 50);
            xs.into_iter().zip(th).map(|(x, t)| (x, y + sag * pyfloat::sin(t))).collect()
        }
        "bracket" => {
            let left_free = lo.0 - x0;
            let right_free = x0 + ww - hi.0;
            let side = if left_free >= right_free { -1.0 } else { 1.0 };
            let x = if side < 0.0 { lo.0 - gap } else { hi.0 + gap };
            let t = -side * pyfloat::min(pyfloat::max(0.12 * w, 2.0), 8.0);
            vec![(x + t, lo.1), (x, lo.1), (x, hi.1), (x + t, hi.1)]
        }
        "encircle" => {
            let c = ((lo.0 + hi.0) / 2.0, (lo.1 + hi.1) / 2.0);
            let (rx, ry) = (w / 2.0 * 1.18 + gap, h / 2.0 * 1.25 + gap);
            let a0 = rng.uniform(0.0, 2.0 * PI);
            let turn = rng.uniform(1.05, 1.25) * 2.0 * PI;
            let th: Vec<f64> = npmath::linspace(0.0, turn, 160).into_iter().map(|t| a0 + t).collect();
            let g = npmath::linspace(1.0, rng.uniform(1.06, 1.18), 160);
            th.iter().zip(&g).map(|(&t, &g)| (c.0 + rx * g * pyfloat::cos(t), c.1 + ry * g * pyfloat::sin(t))).collect()
        }
        "echo" => {
            let m = longest(units, &tg.members);
            let p = smooth_path(&resample_path(&m.points, 500), 500.0 * 0.035);
            let nrm = normals(&p)?;
            let sgn = [-1.0, 1.0][rng.integers(2) as usize];
            let p: Vec<Pt> = p.iter().zip(&nrm).map(|(&(x, y), &(a, b))| (x + a * gap * sgn, y + b * gap * sgn)).collect();
            let a = rng.uniform(0.0, 0.4);
            let b = pyfloat::min(1.0, a + rng.uniform(0.35, 0.6));
            let (i0, i1) = ((a * 499.0) as usize, (b * 499.0) as usize + 1);
            p[i0.min(p.len())..i1.min(p.len())].to_vec()
        }
        "point" => {
            let c = ((lo.0 + hi.0) / 2.0, (lo.1 + hi.1) / 2.0);
            // max(sorted(dists), key=...): keys drawn in sorted order b, l, r, t; the first max wins
            let dists = [("b", y0 + hh - c.1), ("l", c.0 - x0), ("r", x0 + ww - c.0), ("t", c.1 - y0)];
            let mut best: Option<(&str, f64)> = None;
            for (e, d) in dists {
                let key = d * rng.uniform(0.3, 1.0);
                if best.is_none_or(|(_, b)| key > b) {
                    best = Some((e, key));
                }
            }
            let along = rng.uniform(-0.25, 0.25);
            let start = match best.unwrap().0 {
                "l" => (x0 - 4.0, c.1 + along * hh),
                "r" => (x0 + ww + 4.0, c.1 + along * hh),
                "t" => (c.0 + along * ww, y0 - 4.0),
                _ => (c.0 + along * ww, y0 + hh + 4.0),
            };
            let v = (c.0 - start.0, c.1 - start.1);
            let d = accel::norm(&[v.0, v.1]);
            let r_stop = 0.5 * pyfloat::hypot(w, h) + gap;
            let k = pyfloat::max(d - r_stop, 0.3 * d);
            let dd = pyfloat::max(d, 1e-9);
            let end = (start.0 + v.0 * k / dd, start.1 + v.1 * k / dd);
            bow(start, end, rng.uniform(-0.12, 0.12))
        }
        _ => {
            // tether: from this unit's free end to the nearest unit of another voice
            let src = longest(units, &tg.members);
            let start = src.points[src.points.len() - 1];
            let parts: Vec<usize> = tg.members.iter().map(|&j| units[j].part).collect();
            let mut others: Vec<usize> = (0..units.len()).filter(|j| !parts.contains(&units[*j].part) && !tg.members.contains(j))
                .collect();
            if others.is_empty() {
                others = (0..units.len()).filter(|j| !tg.members.contains(j)).collect();
            }
            if others.is_empty() {
                return Ok(None);
            }
            let key = |j: &usize| {
                let c = units[*j].centre();
                accel::norm(&[c.0 - start.0, c.1 - start.1])
            };
            let keys: Vec<f64> = others.iter().map(key).collect();
            let mut order: Vec<usize> = (0..others.len()).collect();
            order.sort_by(|&a, &b| keys[a].partial_cmp(&keys[b]).unwrap());
            let cand: Vec<usize> = order.iter().take(3).map(|&o| others[o]).collect();
            let o = &units[cand[rng.integers(cand.len() as u64) as usize]];
            let mut best: Option<(Pt, f64)> = None;
            for mk in &o.marks {
                let step = (mk.points.len() / 200).max(1);
                for &q in mk.points.iter().step_by(step) {
                    let d = norm2(q.0 - start.0, q.1 - start.1);
                    if best.is_none_or(|(_, b)| d < b) {
                        best = Some((q, d));
                    }
                }
            }
            bow(start, best.unwrap().0, rng.uniform(-0.25, 0.25))
        }
    }))
}

/// `annotate_units(ctx, parts, units, annotator, mode, n, amp, targets, gap)` with targets given
/// (the page) or drawn from the units by size (the converse).
#[allow(clippy::too_many_arguments)]
fn annotate_units(ctx: &Ctx, parts: &[Part], units: &[Unit], annotator: usize, mode: &str, n: i64, amp: f64,
                  targets: Option<Vec<Target>>, gap: Option<f64>) -> Result<Vec<Mark>, String> {
    if mode == "none" || n <= 0 || units.is_empty() {
        return Ok(Vec::new());
    }
    let ap = &parts[annotator];
    let mut rng = ctx.rng(&[Tag::Str("annotate"), Tag::Str(mode)]);
    let targets = match targets {
        Some(t) => t.into_iter().take(n as usize).collect::<Vec<_>>(),
        None => {
            let sizes: Vec<f64> = units.iter().map(|u| pyfloat::pow((u.hi.0 - u.lo.0) * (u.hi.1 - u.lo.1), 0.5)).collect();
            let tot = npmath::sum(&sizes);
            let pw: Vec<f64> = sizes.iter().map(|s| s / tot).collect();
            let k = (n as usize).min(units.len());
            let mut pick = rng.choice_noreplace_p(&pw, k)?;
            pick.sort();
            let ts: Vec<Target> = pick.iter().map(|&j| Target { lo: units[j].lo, hi: units[j].hi, members: vec![j], mode: None })
                .collect();
            let perm = rng.permutation(ts.len());
            let mut ts: Vec<Option<Target>> = ts.into_iter().map(Some).collect();
            perm.iter().map(|&j| ts[j].take().unwrap()).collect()
        }
    };
    let mut out = Vec::new();
    for (j, tg) in targets.iter().enumerate() {
        let mut md: &str = tg.mode.unwrap_or(mode);
        if md == "mixed" {
            md = MIXABLE[rng.integers(MIXABLE.len() as u64) as usize];
        }
        let g = gap.unwrap_or_else(|| pyfloat::max(1.2, 0.06 * npmath::hypot(tg.hi.0 - tg.lo.0, tg.hi.1 - tg.lo.1)));
        let Some(path) = annot_route(md, tg, units, ctx.box_, &mut rng, g)? else { continue };
        if path.is_empty() {
            return Err("index -1 is out of bounds for axis 0 with size 0".into());
        }
        let s = arclength(&path);
        if s[s.len() - 1] < 1.0 {
            continue;
        }
        let marks = grow(ap, ctx.box_, 101 + j as i64)?;
        if marks.is_empty() {
            continue;
        }
        let a = if md != "echo" { amp } else { 0.4 * amp };
        let lines: Vec<Vec<Pt>> = marks.iter().map(|m| m.points.clone()).collect();
        let warped = band_warp(&lines, &path, a, false)?;
        let placed: Vec<Mark> = marks.into_iter().zip(warped).map(|(mut m, w)| {
            m.points = w;
            m.fit = None;
            m
        }).collect();
        let placed = clip_marks(placed, ctx.box_);
        if !placed.is_empty() {
            out.extend(ap.modulate(placed, ctx.box_)?);
        }
    }
    Ok(out)
}

fn annotator_index(nparts: usize, annotator: i64, mode: &str) -> Result<Option<usize>, String> {
    if mode == "none" {
        return Ok(None);
    }
    if nparts < 2 {
        return Err("annotation needs at least two parts (one speaks, one annotates)".into());
    }
    let a = if annotator < 0 { nparts as i64 - 1 } else { annotator };
    if a >= nparts as i64 {
        return Err(format!("annotator={annotator} but the recipe has {nparts} parts"));
    }
    Ok(Some(a as usize))
}

// ---------------------------------------------------------------------------
// poly_converse
// ---------------------------------------------------------------------------

/// `line_stats(marks)`: [log turning per radius of gyration, straight share, log compactness].
fn line_stats(marks: &[Mark]) -> [f64; 3] {
    let pts: Vec<&Vec<Pt>> = marks.iter().filter(|m| m.points.len() >= 3).map(|m| &m.points).collect();
    if pts.is_empty() {
        return [0.0; 3];
    }
    let allp: Vec<Pt> = pts.iter().flat_map(|p| p.iter().copied()).collect();
    let c = mean0(&allp);
    let sq: Vec<f64> = allp.iter().map(|&(x, y)| {
        let (a, b) = (x - c.0, y - c.1);
        a * a + b * b
    }).collect();
    let rg = npmath::mean(&sq).sqrt() + 1e-9;
    let (mut l, mut turn, mut straight) = (0.0, 0.0, 0.0);
    for p in pts {
        let d: Vec<Pt> = p.windows(2).map(|w| (w[1].0 - w[0].0, w[1].1 - w[0].1)).collect();
        let keep: Vec<(Pt, f64)> = d.iter().map(|&v| (v, norm2(v.0, v.1))).filter(|(_, s)| *s > 1e-9).collect();
        if keep.len() < 2 {
            continue;
        }
        let ang: Vec<f64> = keep.iter().map(|((x, y), _)| y.atan2(*x)).collect();
        let a = npmath::unwrap(&ang);
        let da: Vec<f64> = a.windows(2).map(|w| (w[1] - w[0]).abs()).collect();
        let sl: Vec<f64> = keep.iter().map(|(_, s)| *s).collect();
        l += npmath::sum(&sl);
        turn += npmath::sum(&da);
        let prod: Vec<f64> = (0..da.len()).map(|j| {
            let k = da[j] / maximum(0.5 * (sl[j + 1] + sl[j]), 1e-9);
            sl[j + 1] * if k * rg < 0.5 { 1.0 } else { 0.0 }
        }).collect();
        straight += npmath::sum(&prod);
    }
    if l <= 0.0 {
        return [0.0; 3];
    }
    [(turn * rg / l + 1e-6).ln(), straight / l, (rg / l).ln()]
}

/// `_ends(marks)`: (start, start heading, end, end heading).
fn ends(marks: &[Mark]) -> Result<(Pt, Pt, Pt, Pt), String> {
    let head = |p: &[Pt], rev: bool| -> Result<Pt, String> {
        let n = p.len();
        let k = (n / 30).max(2);
        if k >= n {
            return Err(format!("index {k} is out of bounds for axis 0 with size {n}"));
        }
        let v = if rev { (p[n - 1].0 - p[n - 1 - k].0, p[n - 1].1 - p[n - 1 - k].1) } else { (p[k].0 - p[0].0, p[k].1 - p[0].1) };
        let nv = accel::norm(&[v.0, v.1]);
        Ok(if nv > 1e-9 { (v.0 / nv, v.1 / nv) } else { (1.0, 0.0) })
    };
    let first = &marks[0].points;
    let last = &marks[marks.len() - 1].points;
    Ok((first[0], head(first, false)?, last[last.len() - 1], head(last, true)?))
}

/// `_hand_param(module)`: the voice's hand ref / refs param.
fn hand_param(id: &str) -> Result<Option<&'static kit::PSpec>, String> {
    Ok(kit::module("voice", id)?.params.iter().find(|p| p.kind.as_deref() == Some("hand") && (p.ty == "ref" || p.ty == "refs")))
}

/// `_reply_spec(spec, prev_hand, new_hand, length_k, dry)`.
fn reply_spec(spec: &Map<String, Value>, prev_hand: Option<&str>, new_hand: Option<&str>, length_k: f64, dry: bool)
              -> Result<Map<String, Value>, String> {
    let mut vs = spec["voice"].as_object().unwrap().clone();
    let id = vs["id"].as_str().unwrap().to_string();
    let m = kit::module("voice", &id)?;
    if let (Some(hp), Some(nh)) = (hand_param(&id)?, new_hand) {
        if hp.ty == "ref" {
            vs.insert(hp.name.clone(), Value::from(nh));
        } else {
            let mut route: Vec<&str> = [prev_hand, Some(nh)].into_iter().flatten().filter(|h| !h.is_empty()).collect();
            if route.len() == 2 && route[0] == route[1] {
                route.truncate(1);
            }
            if let Some(ml) = hp.max_len.filter(|&x| x > 0) {
                route.truncate(ml as usize);
            }
            vs.insert(hp.name.clone(), Value::from(route));
        }
    }
    if let Some(lp) = m.param("length") {
        let cur = vs.get("length").and_then(Value::as_f64).unwrap_or_else(|| lp.default.as_f64().unwrap());
        let x = minimum(maximum(cur * length_k, lp.min.unwrap()), lp.max.unwrap());
        vs.insert("length".into(), Value::from(x));
    }
    let mut out = spec.clone();
    out.insert("voice".into(), Value::Object(m.validate(&vs, &format!("poly_converse reply ({id})"))?));
    if dry {
        let mut mods = out["modulators"].as_array().unwrap().clone();
        let mut w = Map::new();
        w.insert("id".into(), Value::from("wire"));
        mods.push(Value::Object(w));
        out.insert("modulators".into(), Value::Array(mods));
    }
    Ok(out)
}

/// `np.std(a, axis=0)` of an (n, 3) array.
fn std0(rows: &[[f64; 3]]) -> [f64; 3] {
    let n = rows.len() as f64;
    let mut out = [0.0; 3];
    for j in 0..3 {
        let mut s = rows[0][j];
        for r in &rows[1..] {
            s += r[j];
        }
        let mu = s / n;
        let d0 = rows[0][j] - mu;
        let mut q = d0 * d0;
        for r in &rows[1..] {
            let d = r[j] - mu;
            q += d * d;
        }
        out[j] = (q / n).sqrt();
    }
    out
}

struct Prev {
    stats: [f64; 3],
    hand: Option<String>,
    r: f64,
    end: Pt,
    head: Pt,
}

/// The `poly_converse` arranger.
pub fn poly_converse(ctx: &Ctx, parts: &[Part], a: &Map<String, Value>) -> Result<Vec<Mark>, String> {
    let (turns, reply, pool, size, memory, gap, weight, length_follow) =
        (i(a, "turns"), st(a, "reply"), st(a, "pool"), f(a, "size"), i(a, "memory"), f(a, "gap"), st(a, "weight"),
         f(a, "length_follow"));
    let annotate = st(a, "annotate");
    let a_idx = annotator_index(parts.len(), i(a, "annotator"), annotate)?;
    let speakers: Vec<usize> = (0..parts.len()).filter(|&j| Some(j) != a_idx).collect();
    let lib = ctx.lib;
    let hands: Vec<String> = if pool.split_whitespace().next().is_some() {
        pool.split_whitespace().map(str::to_string).collect()
    } else {
        let mut v = Vec::new();
        for h in lib.ids("hand") {
            if lib.entry("hand", &h)?.get("policy").and_then(Value::as_str) == Some("generative") {
                v.push(h);
            }
        }
        v
    };
    let missing: Vec<&String> = hands.iter().filter(|h| !lib.has("hand", h)).collect();
    if !missing.is_empty() {
        return Err(format!("poly_converse pool: no library hand {missing:?}"));
    }
    let [x0, y0, ww, hh] = ctx.box_;
    let short = pyfloat::min(ww, hh);
    let mut rng = ctx.rng(&[Tag::Str("converse")]);
    // probe statistics per hand: one short line each, the same seed for all
    let pctx = parts[speakers[0]].ctx("voice", "poly_probe", ctx.box_);
    let mut probes: Vec<[f64; 3]> = Vec::new();
    for h in &hands {
        let mut v = Map::new();
        v.insert("id".into(), Value::from("hand"));
        v.insert("hand".into(), Value::from(h.clone()));
        v.insert("length".into(), Value::from(1.2));
        v.insert("joins".into(), Value::from("smooth"));
        probes.push(line_stats(&super::kitmods::voice(&pctx, &v)?));
    }
    let spread = std0(&probes).map(|s| maximum(s, 1e-6));
    let turn_ref = npmath::median(&probes.iter().map(|p| p[0]).collect::<Vec<_>>());
    let mut units: Vec<Unit> = Vec::new();
    let mut out: Vec<Mark> = Vec::new();
    let mut log: Vec<Option<String>> = Vec::new();
    let mut prev: Option<Prev> = None;
    for t in 0..turns {
        let si = speakers[t as usize % speakers.len()];
        let part = &parts[si];
        let mut spec = part.spec.clone();
        let mut new_hand: Option<String> = None;
        if let Some(pv) = &prev {
            let prev_hand = pv.hand.clone();
            let mode_t = if reply != "alternate" { reply } else if t % 2 != 0 { "contrast" } else { "echo" };
            let recent: Vec<&Option<String>> = if memory > 0 {
                log.iter().skip(log.len().saturating_sub(memory as usize)).collect()
            } else {
                Vec::new()
            };
            let is_prev = |h: &String| prev_hand.as_deref() == Some(h.as_str());
            let mut cands: Vec<&String> = hands.iter().filter(|h| !is_prev(h) && !recent.iter().any(|r| r.as_deref() == Some(h.as_str())))
                .collect();
            if cands.is_empty() {
                cands = hands.iter().filter(|h| !is_prev(h)).collect();
            }
            if cands.is_empty() {
                cands = hands.iter().collect();
            }
            let d: Vec<f64> = cands.iter().map(|h| {
                let p = probes[hands.iter().position(|x| x == *h).unwrap()];
                accel::norm(&[(p[0] - pv.stats[0]) / spread[0], (p[1] - pv.stats[1]) / spread[1], (p[2] - pv.stats[2]) / spread[2]])
            }).collect();
            let mut bi = 0;
            for (j, &x) in d.iter().enumerate() {
                let better = if mode_t == "contrast" { x > d[bi] } else { x < d[bi] };
                if better {
                    bi = j;
                }
            }
            new_hand = Some(cands[bi].clone());
            let busy = pv.stats[0] - turn_ref;
            let length_k = (-length_follow * busy).exp();
            let dry = weight == "invert" && pv.r > 0.5;
            spec = reply_spec(&spec, prev_hand.as_deref(), new_hand.as_deref(), length_k, dry)?;
        }
        let q = variant(part, t, Some(spec.clone()));
        let grown = q.voice(ctx.box_)?;
        if grown.is_empty() {
            continue;
        }
        let n_ = native_size(&grown)?;
        let k = size * short * rng.uniform(0.85, 1.15) / pyfloat::max(n_.0.max(n_.1), 1e-9);
        let base = at_native(&grown, k, (0.0, 0.0))?;
        let mut best: Option<(f64, Vec<Mark>, Pt, f64, f64)> = None;
        for turn in 0..4 {
            for flip in [false, true] {
                let cand = rotate(&base, turn, flip);
                let (s0, h0, _, _) = ends(&cand)?;
                let (off, align) = match &prev {
                    None => {
                        let ax_ = x0 + rng.uniform(0.2, 0.45) * ww;
                        let ay_ = y0 + rng.uniform(0.3, 0.7) * hh;
                        let all: Vec<Pt> = cand.iter().flat_map(|m| m.points.iter().copied()).collect();
                        let mu = mean0(&all);
                        ((ax_ - mu.0, ay_ - mu.1), 0.0)
                    }
                    Some(pv) => (((pv.end.0 + gap * pv.head.0) - s0.0, (pv.end.1 + gap * pv.head.1) - s0.1),
                                 accel::dot(&[h0.0, h0.1], &[pv.head.0, pv.head.1])),
                };
                let (lo, hi) = bbox(&cand);
                let bx = [lo.0 + off.0, lo.1 + off.1, hi.0 - lo.0, hi.1 - lo.1];
                let mut ov = 0.0;
                for u in &units {
                    ov += overlap(bx, u.box_(), 0.0);
                }
                let ix = pyfloat::max(0.0, pyfloat::min(bx[0] + bx[2], x0 + ww) - pyfloat::max(bx[0], x0));
                let iy = pyfloat::max(0.0, pyfloat::min(bx[1] + bx[3], y0 + hh) - pyfloat::max(bx[1], y0));
                let ins = ix * iy / pyfloat::max(bx[2] * bx[3], 1e-9);
                let cost = 4.0 * ov + 2.0 * (1.0 - ins) - 0.6 * align + 0.01 * rng.random();
                if best.as_ref().is_none_or(|b| cost < b.0) {
                    best = Some((cost, cand, off, ins, ov));
                }
            }
        }
        let (_, mut cand, mut off, ins, ov) = best.unwrap();
        if prev.is_some() && (ins < 0.45 || ov > 0.35) {
            // a new topic: the emptiest place
            let pts: Vec<Pt> = units.iter().flat_map(|u| u.marks.iter())
                .flat_map(|m| m.points.iter().step_by((m.points.len() / 100).max(1)).copied()).collect();
            let trial: Vec<Pt> = (0..200).map(|_| {
                let x = rng.uniform(x0, x0 + ww);
                let y = rng.uniform(y0, y0 + hh);
                (x, y)
            }).collect();
            let mut far = 0;
            let mut far_d = f64::NAN;
            for (j, &tp) in trial.iter().enumerate() {
                let dmin = pts.iter().map(|&q| norm2(tp.0 - q.0, tp.1 - q.1)).fold(f64::INFINITY, f64::min);
                if j == 0 || dmin > far_d {
                    far = j;
                    far_d = dmin;
                }
            }
            if pts.is_empty() {
                return Err("zero-size array to reduction operation minimum which has no identity".into());
            }
            cand = rotate(&base, rng.integers(4) as i64, false);
            let all: Vec<Pt> = cand.iter().flat_map(|m| m.points.iter().copied()).collect();
            let mu = mean0(&all);
            off = (trial[far].0 - mu.0, trial[far].1 - mu.1);
        }
        let placed: Vec<Mark> = cand.iter().map(|m| m.transformed(1.0, off)).collect();
        let placed = clip_marks(placed, ctx.box_);
        if placed.is_empty() {
            continue;
        }
        let u = Unit::new(units.len(), si, placed, false);
        let md = q.modulate(u.marks.clone(), u.box_())?;
        let r_all: Vec<f64> = md.iter().flat_map(|m| m.chan("r")).collect();
        let r_mean = if md.is_empty() { 0.0 } else { npmath::mean(&r_all) };
        let (_, _, e, he) = ends(&u.marks)?;
        let hand_used = match new_hand {
            Some(h) => Some(h),
            None => {
                let vid = spec["voice"]["id"].as_str().unwrap();
                match hand_param(vid)? {
                    Some(hp) => match &spec["voice"][&hp.name] {
                        Value::String(s) => Some(s.clone()),
                        Value::Array(a) => a.last().and_then(Value::as_str).map(str::to_string),
                        _ => None,
                    },
                    None => None,
                }
            }
        };
        prev = Some(Prev { stats: line_stats(&u.marks), hand: hand_used.clone(), r: r_mean, end: e, head: he });
        log.push(hand_used);
        units.push(u);
        out.extend(md);
    }
    if let Some(ai) = a_idx {
        out.extend(annotate_units(ctx, parts, &units, ai, annotate, i(a, "n_annot"), f(a, "annot_amp"), None, None)?);
    }
    Ok(out)
}

// ---------------------------------------------------------------------------
// poly_scatter
// ---------------------------------------------------------------------------

/// `_fill(lst, n, default)` of numbers.
fn fill_f(lst: &[f64], n: usize, default: f64) -> Vec<f64> {
    let l: Vec<f64> = if lst.is_empty() { vec![default] } else { lst.to_vec() };
    (0..n).map(|j| l[j % l.len()]).collect()
}

/// `_unit_pieces(part, idx, count, mode, box, rng)`: `count` pieces of the part's voice.
fn unit_pieces(part: &Part, count: usize, mode: &str, box_: [f64; 4], rng: &mut Rng) -> Result<Vec<Vec<Mark>>, String> {
    if mode == "restate" || count == 1 {
        return (0..count).map(|k| grow(part, box_, k as i64)).collect();
    }
    let marks = grow(part, box_, 0)?;
    let total = pyfloat::sum(marks.iter().map(|m| kitnib::length(&m.points)));
    let w: Vec<f64> = (0..count).map(|_| rng.gamma(2.0, 1.0)).collect();
    let ws = npmath::sum(&w);
    let cs = npmath::cumsum(&w.iter().map(|x| x / ws).collect::<Vec<_>>());
    let cuts: Vec<f64> = cs[..cs.len() - 1].iter().map(|c| c * total).collect();
    Ok(cut_marks(&marks, &cuts))
}

/// The `poly_scatter` arranger: units of each voice scattered over the sheet, some bled off an edge.
pub fn poly_scatter(ctx: &Ctx, parts: &[Part], a: &Map<String, Value>) -> Result<Vec<Mark>, String> {
    let annotate: &'static str = match st(a, "annotate") {
        "none" => "none", "underline" => "underline", "bracket" => "bracket", "encircle" => "encircle",
        "tether" => "tether", "point" => "point", "echo" => "echo", _ => "mixed",
    };
    let a_idx = annotator_index(parts.len(), i(a, "annotator"), annotate)?;
    let [x0, y0, ww, hh] = ctx.box_;
    let short = pyfloat::min(ww, hh);
    let mut rng = ctx.rng(&[Tag::Str("scatter")]);
    let nums = |k: &str| -> Vec<f64> { a[k].as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect() };
    let counts: Vec<usize> = fill_f(&nums("counts"), parts.len(), 1.0).into_iter().map(|c| pyfloat::round(c) as usize).collect();
    let sizes = fill_f(&nums("sizes"), parts.len(), 0.3);
    let (mode, bleed, pull, gap, overlap_tol, rot) = (st(a, "mode"), f(a, "bleed"), st(a, "pull"), f(a, "gap"), f(a, "overlap"), st(a, "rotate"));
    let voice_turn: Vec<i64> = (0..parts.len()).map(|_| rng.integers(4) as i64).collect();
    let mut pending: Vec<(f64, usize, Vec<Mark>)> = Vec::new();
    for (pi, p) in parts.iter().enumerate() {
        if Some(pi) == a_idx {
            continue;
        }
        let mut prng = ctx.rng(&[Tag::Str("pieces"), Tag::Int(pi as u64)]);
        let pieces = unit_pieces(p, counts[pi], mode, ctx.box_, &mut prng)?;
        let nat: Vec<Pt> = pieces.iter().map(|pc| native_size(pc)).collect::<Result<_, _>>()?;
        let med = npmath::median(&nat.iter().map(|n| n.0.max(n.1)).collect::<Vec<_>>());
        let scale = sizes[pi] * short / pyfloat::max(med, 1e-9);
        for (pc, n_) in pieces.iter().zip(&nat) {
            let mut k = scale;
            let (a_, b_) = (n_.0 * k, n_.1 * k);
            if a_.max(b_) > 0.98 * pyfloat::max(ww, hh) || a_.min(b_) > 0.98 * short {
                k = pyfloat::min(0.98 * ww / n_.0, 0.98 * hh / n_.1);
            }
            let sz = (n_.0 * k).max(n_.1 * k);
            pending.push((sz, pi, at_native(pc, k, (0.0, 0.0))?));
        }
    }
    pending.sort_by(|x, y| y.0.partial_cmp(&x.0).unwrap_or(std::cmp::Ordering::Equal));
    let big = pending.first().map(|t| t.0).unwrap_or(1.0);
    let npend = pending.len();
    let mut placed: Vec<[f64; 4]> = Vec::new();
    let mut units: Vec<Unit> = Vec::new();
    for (uid, (sz, pi, marks)) in pending.into_iter().enumerate() {
        let turn = match rot { "voice" => voice_turn[pi], "quarter" => rng.integers(4) as i64, _ => 0 };
        let marks = rotate(&marks, turn, false);
        let (lo, hi) = bbox(&marks);
        let (w, h) = (hi.0 - lo.0, hi.1 - lo.1);
        let bleeder = rng.random() < bleed && (uid > 0 || npend == 1);
        let marginal = pull == "edges" && sz < 0.6 * big;
        let mut best: Option<[f64; 4]> = None;
        let mut best_cost: Option<f64> = None;
        for _ in 0..240 {
            let (cx, cy);
            if bleeder {
                let e = rng.integers(4);
                let d = rng.uniform(0.15, 0.5);
                match e {
                    0 => { cx = x0 - w / 2.0 + d * w; cy = rng.uniform(y0, y0 + hh); }
                    1 => { cx = x0 + ww + w / 2.0 - d * w; cy = rng.uniform(y0, y0 + hh); }
                    2 => { cx = rng.uniform(x0, x0 + ww); cy = y0 - h / 2.0 + d * h; }
                    _ => { cx = rng.uniform(x0, x0 + ww); cy = y0 + hh + h / 2.0 - d * h; }
                }
            } else {
                cx = if w < ww { rng.uniform(x0 + w / 2.0, x0 + ww - w / 2.0) } else { x0 + ww / 2.0 };
                cy = if h < hh { rng.uniform(y0 + h / 2.0, y0 + hh - h / 2.0) } else { y0 + hh / 2.0 };
            }
            let bx = [cx - w / 2.0, cy - h / 2.0, w, h];
            let mut ov = 0.0;
            for (j, b) in placed.iter().enumerate() {
                let o = overlap(bx, *b, gap);
                if j == 0 || o > ov {
                    ov = o;
                }
            }
            let mut cost = pyfloat::max(ov - overlap_tol, 0.0);
            if marginal {
                let edge_d = pyfloat::min(pyfloat::min(pyfloat::min(bx[0] - x0, x0 + ww - bx[0] - w), bx[1] - y0), y0 + hh - bx[1] - h);
                cost += 0.02 * pyfloat::max(edge_d, 0.0) / short;
            }
            if best_cost.is_none_or(|bc| cost < bc - 1e-12) {
                best = Some(bx);
                best_cost = Some(cost);
            }
            if cost <= 0.0 && !marginal {
                break;
            }
        }
        let bx = best.unwrap();
        let moved: Vec<Mark> = marks.iter().map(|m| m.transformed(1.0, (bx[0] - lo.0, bx[1] - lo.1))).collect();
        placed.push(bx);
        let moved = clip_marks(moved, ctx.box_);
        if !moved.is_empty() {
            units.push(Unit::new(uid, pi, moved, false));
        }
    }
    let mut out = Vec::new();
    for u in &units {
        out.extend(parts[u.part].modulate(u.marks.clone(), u.box_())?);
    }
    if let Some(ai) = a_idx {
        out.extend(annotate_units(ctx, parts, &units, ai, annotate, i(a, "n_annot"), f(a, "annot_amp"), None, None)?);
    }
    Ok(out)
}

// ---------------------------------------------------------------------------
// poly_page
// ---------------------------------------------------------------------------

/// `_word_stream(part, n_words, box, rng)`: words cut from successive growths (restated seeds).
struct WordStream<'p, 'a> {
    part: &'p Part<'a>,
    n_words: usize,
    box_: [f64; 4],
    rng: Rng,
    k: i64,
    buf: std::collections::VecDeque<Vec<Mark>>,
}

impl WordStream<'_, '_> {
    fn next(&mut self) -> Result<Vec<Mark>, String> {
        while self.buf.is_empty() {
            if self.k >= 80 {
                return Err("StopIteration: the word stream ran dry".into());
            }
            let marks = grow(self.part, self.box_, self.k)?;
            self.k += 1;
            let total = pyfloat::sum(marks.iter().map(|m| kitnib::length(&m.points)));
            let w: Vec<f64> = (0..self.n_words).map(|_| self.rng.gamma(3.0, 1.0)).collect();
            let ws = npmath::sum(&w);
            let cs = npmath::cumsum(&w.iter().map(|x| x / ws).collect::<Vec<_>>());
            let cuts: Vec<f64> = cs[..cs.len() - 1].iter().map(|c| c * total).collect();
            self.buf.extend(cut_marks(&marks, &cuts));
        }
        Ok(self.buf.pop_front().unwrap())
    }
}

fn group(units: &[Unit], members: Vec<usize>, mode: &'static str) -> Target {
    let mut lo = units[members[0]].lo;
    let mut hi = units[members[0]].hi;
    for &j in &members[1..] {
        lo = (lo.0.min(units[j].lo.0), lo.1.min(units[j].lo.1));
        hi = (hi.0.max(units[j].hi.0), hi.1.max(units[j].hi.1));
    }
    Target { lo, hi, members, mode: Some(mode) }
}

/// `_page_targets(units, row_units, mode, n, rng)`.
fn page_targets(units: &[Unit], row_units: &[Vec<usize>], mode: &'static str, n: i64, rng: &mut Rng) -> Result<Vec<Target>, String> {
    let rows: Vec<&Vec<usize>> = row_units.iter().filter(|r| !r.is_empty()).collect();
    let glosses: Vec<usize> = (0..units.len()).filter(|&j| units[j].gloss).collect();
    let mut out = Vec::new();
    for _ in 0..n.max(0) {
        let mut md = mode;
        if md == "mixed" {
            md = MIXABLE[rng.integers(MIXABLE.len() as u64) as usize];
        }
        if md == "bracket" && !rows.is_empty() {
            let k = rng.integers_range(2, 5) as usize;
            let a = rng.integers((rows.len().saturating_sub(k) + 1) as u64) as usize;
            let mem: Vec<usize> = rows[a..(a + k).min(rows.len())].iter().flat_map(|r| r.iter().copied()).collect();
            if mem.is_empty() {
                return Err("zero-size array to reduction operation minimum".into());
            }
            out.push(group(units, mem, md));
        } else if md == "tether" && !glosses.is_empty() {
            let g = glosses[rng.integers(glosses.len() as u64) as usize];
            out.push(group(units, vec![g], md));
        } else if (md == "underline" || md == "encircle") && !rows.is_empty() {
            let r = rows[rng.integers(rows.len() as u64) as usize];
            let k = rng.integers_range(1, 4) as usize;
            let a = rng.integers((r.len().saturating_sub(k) + 1) as u64) as usize;
            let mem: Vec<usize> = r[a..(a + k).min(r.len())].to_vec();
            out.push(group(units, mem, md));
        } else if !units.is_empty() {
            let u = rng.integers(units.len() as u64) as usize;
            out.push(group(units, vec![u], if md != "tether" { md } else { "echo" }));
        }
    }
    Ok(out)
}

fn fill<'s>(lst: &[&'s str], n: usize, default: &'s str) -> Vec<&'s str> {
    let l: Vec<&str> = if lst.is_empty() { vec![default] } else { lst.to_vec() };
    (0..n).map(|j| l[j % l.len()]).collect()
}

/// The `poly_page` arranger.
pub fn poly_page(ctx: &Ctx, parts: &[Part], a: &Map<String, Value>) -> Result<Vec<Mark>, String> {
    let annotate: &'static str = match st(a, "annotate") {
        "none" => "none", "underline" => "underline", "bracket" => "bracket", "encircle" => "encircle",
        "tether" => "tether", "point" => "point", "echo" => "echo", _ => "mixed",
    };
    let a_idx = annotator_index(parts.len(), i(a, "annotator"), annotate)?;
    let roles = st(a, "roles");
    let rl0: Vec<&str> = roles.split_whitespace().collect();
    let bad: Vec<&&str> = rl0.iter().filter(|r| !["body", "gloss", "annot"].contains(r)).collect();
    if !bad.is_empty() {
        return Err(format!("poly_page roles: unknown {bad:?} (body | gloss)"));
    }
    let np_ = parts.len();
    let rl0: Vec<&str> = if rl0.is_empty() {
        let mut v = vec!["body"];
        if np_ > 1 {
            v.push("gloss");
        }
        v.extend(std::iter::repeat_n("body", np_.saturating_sub(2)));
        v
    } else {
        rl0
    };
    let rl = fill(&rl0, np_, "body");
    let body: Vec<usize> = (0..np_).filter(|&j| rl[j] == "body" && Some(j) != a_idx).collect();
    let gloss: Vec<usize> = (0..np_).filter(|&j| rl[j] == "gloss" && Some(j) != a_idx).collect();
    if body.is_empty() {
        return Err("poly_page needs at least one body part".into());
    }
    let mut rng = ctx.rng(&[Tag::Str("page")]);
    let [x0, y0, ww, hh] = ctx.box_;
    let (columns, rows, words) = (i(a, "columns"), i(a, "rows"), i(a, "words") as usize);
    let ltr = st(a, "direction") == "ltr";
    let justify = a["justify"].as_bool().unwrap();
    let interlinear = a["interlinear"].as_bool().unwrap();
    let (x_height, word_gap, gloss_width, gloss_size, gloss_share, bleed) =
        (f(a, "x_height"), f(a, "word_gap"), f(a, "gloss_width"), f(a, "gloss_size"), f(a, "gloss_share"), f(a, "bleed"));
    let side: i64 = if gloss.is_empty() {
        0
    } else {
        match st(a, "margin") {
            "left" => -1,
            "right" => 1,
            _ => if ltr { 1 } else { -1 },
        }
    };
    let gw = if gloss.is_empty() { 0.0 } else { gloss_width * ww };
    let bx0 = x0 + if side < 0 { gw } else { 0.0 };
    let bw = ww - gw;
    let col_gap = if columns > 1 { 0.05 * bw } else { 0.0 };
    let cw = (bw - col_gap * (columns - 1) as f64) / columns as f64;
    let pitch = hh / rows as f64;
    let xh = x_height * pitch;
    let order: Vec<usize> = body.iter().chain(&gloss).copied().collect();
    let mut streams: std::collections::HashMap<usize, WordStream> = order.iter().map(|&j| (j, WordStream {
        part: &parts[j], n_words: words, box_: ctx.box_, rng: ctx.rng(&[Tag::Str("words"), Tag::Int(j as u64)]), k: 0,
        buf: Default::default(),
    })).collect();
    let mut scales: std::collections::HashMap<usize, f64> = Default::default();
    let mut peek: std::collections::HashMap<usize, std::collections::VecDeque<Vec<Mark>>> = Default::default();
    for &j in &order {
        let mut q = std::collections::VecDeque::new();
        for _ in 0..words.min(12) {
            q.push_back(streams.get_mut(&j).unwrap().next()?);
        }
        peek.insert(j, q);
    }
    let scale_for = |scales: &mut std::collections::HashMap<usize, f64>, peek: &std::collections::HashMap<usize, std::collections::VecDeque<Vec<Mark>>>,
                     j: usize, target_h: f64| -> Result<f64, String> {
        if let Some(s) = scales.get(&j) {
            return Ok(*s);
        }
        let hs = peek[&j].iter().map(|pc| native_size(pc).map(|n| n.1)).collect::<Result<Vec<_>, _>>()?;
        let s = target_h / pyfloat::max(npmath::median(&hs), 1e-9);
        scales.insert(j, s);
        Ok(s)
    };
    let mut units: Vec<Unit> = Vec::new();
    let mut row_units: Vec<Vec<usize>> = Vec::new();
    let rows_total = columns * rows;
    for r in 0..rows_total {
        let (col, rr) = (r / rows, r % rows);
        let vi = if interlinear {
            body[r as usize % body.len()]
        } else {
            body[((r as usize * body.len()) / rows_total as usize).min(body.len() - 1)]
        };
        let s = scale_for(&mut scales, &peek, vi, xh)?;
        let base_y = y0 + (rr as f64 + 0.5) * pitch;
        let cx0 = bx0 + col as f64 * (cw + col_gap);
        let runs_off = rng.random() < bleed && if ltr { col == columns - 1 } else { col == 0 };
        let limit = cw + if runs_off { 2.0 * ww } else { 0.0 };
        let mut line: Vec<(Vec<Mark>, f64, f64, f64)> = Vec::new();
        let mut width = 0.0;
        loop {
            let pc = match peek.get_mut(&vi).unwrap().pop_front() {
                Some(p) => p,
                None => streams.get_mut(&vi).unwrap().next()?,
            };
            let n_ = native_size(&pc)?;
            let mut k = s;
            if n_.1 * k > 1.25 * pitch {
                k = 1.25 * pitch / n_.1;
            }
            if n_.0 * k > 0.6 * cw {
                k = pyfloat::min(k, 0.6 * cw / n_.0);
            }
            let wd = n_.0 * k;
            let g = word_gap * pitch * rng.uniform(0.6, 1.4);
            if !line.is_empty() && width + g + wd > limit {
                break;
            }
            let gg = if line.is_empty() { 0.0 } else { g };
            line.push((pc, k, wd, gg));
            width += (if line.len() > 1 { g } else { 0.0 }) + wd;
            if width > cw + 2.0 * ww {
                break;
            }
        }
        let extra = if justify && !runs_off && width < cw {
            (cw - width) / (line.len() as i64 - 1).max(1) as f64
        } else {
            0.0
        };
        let mut x = 0.0;
        let mut this_row = Vec::new();
        for (j, (pc, k, wd, g)) in line.iter().enumerate() {
            x += g + if j > 0 { extra } else { 0.0 };
            let cxw = x + wd / 2.0;
            let cx = if ltr { cx0 + cxw } else { cx0 + cw - cxw };
            let placed = clip_marks(at_native(pc, *k, (cx, base_y))?, ctx.box_);
            x += wd;
            if !placed.is_empty() {
                this_row.push(units.len());
                units.push(Unit::new(units.len(), vi, placed, false));
            }
        }
        row_units.push(this_row);
    }
    if !gloss.is_empty() {
        let gx0 = if side < 0 { x0 } else { x0 + ww - gw };
        for r in 0..rows_total {
            if rng.random() >= gloss_share || row_units[r as usize].is_empty() {
                continue;
            }
            let rr = r % rows;
            let gi = gloss[rng.integers(gloss.len() as u64) as usize];
            let s = scale_for(&mut scales, &peek, gi, gloss_size * xh)?;
            let pc = match peek.get_mut(&gi).unwrap().pop_front() {
                Some(p) => p,
                None => streams.get_mut(&gi).unwrap().next()?,
            };
            let n_ = native_size(&pc)?;
            let k = pyfloat::min(pyfloat::min(s, 0.9 * gw / n_.0), 1.6 * pitch / n_.1);
            let jitter = rng.uniform(-0.25, 0.25) * pitch;
            let cx = gx0 + gw / 2.0 + rng.uniform(-0.2, 0.2) * (gw - n_.0 * k);
            let placed = clip_marks(at_native(&pc, k, (cx, y0 + (rr as f64 + 0.5) * pitch + jitter))?, ctx.box_);
            if !placed.is_empty() {
                units.push(Unit::new(units.len(), gi, placed, true));
            }
        }
    }
    let mut out = Vec::new();
    for u in &units {
        out.extend(parts[u.part].modulate(u.marks.clone(), u.box_())?);
    }
    if let Some(ai) = a_idx {
        let n_annot = i(a, "n_annot");
        let targets = page_targets(&units, &row_units, annotate, n_annot, &mut rng)?;
        out.extend(annotate_units(ctx, parts, &units, ai, annotate, n_annot, f(a, "annot_amp"), Some(targets),
                                  Some(0.18 * pitch))?);
    }
    Ok(out)
}
