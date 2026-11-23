//! `arrangers_oehlen_found`: the `oehlen_found` arranger (found parts pasted and cut to their
//! tilted boxes, made / late lines that negotiate them, cover cuts), the `oehlen_found_river`
//! voice and the `oehlen_found_ink` renderer.
//!
//! Numbers as the kit computes them:
//! - `np.linalg.norm(v)` of one vector is `sqrt(0 + ddot)` ([`accel::norm`]); with `axis=1` it is
//!   `sqrt(dx * dx + dy * dy)`; `np.einsum("ij,ij->i")` of 2 columns is `a0 * b0 + a1 * b1`
//!   (measured: 0 of 200,000 differ, the fused forms differ in 2 %).
//! - `(1 - t) ** 3` and Python `u ** 3` are libm `pow`; `** 2` of an array is `x * x`.
//! - shapely: every GEOS call in the kit's order. `intersects_xy(g, ...)` is a prepared
//!   intersects of a point; `intersects(segs, boundary)` is plain (only a prepared FIRST argument
//!   is used). `get_coordinates` walks parts depth first.
//! - `cKDTree.query_ball_point(p, r)` for one point returns its hits in tree order, reproduced
//!   exactly (`kdtree::KdOrder`, the build's permutation).

use serde_json::{Map, Value};

use crate::geom::poly::{self, Geom, GeomLike, GeomOps};
use crate::geom::Pt;
use crate::pyfloat;

use super::accel;
use super::kit::{self, Ctx, Ink, Mark, Part, Tag};
use super::kitmeasure::mean0;
use super::kitrzoom;
use super::nprandom::Rng;
use super::npmath;

/// `arrangers_oehlen_found.FLEXOKI`: dev_chorus's 600 accents and black, plus the 400 accents.
pub const FLEXOKI: [(&str, &str); 17] = [("black", "#100F0F"), ("red", "#AF3029"), ("orange", "#BC5215"),
    ("yellow", "#AD8301"), ("green", "#66800B"), ("cyan", "#24837B"), ("blue", "#205EA6"), ("purple", "#5E409D"),
    ("magenta", "#A02F6F"), ("blue-400", "#4385BE"), ("cyan-400", "#3AA99F"), ("green-400", "#879A39"),
    ("red-400", "#D14D41"), ("orange-400", "#DA702C"), ("purple-400", "#8B7EC8"), ("magenta-400", "#CE5D97"),
    ("yellow-400", "#D0A215")];

/// The hex of a Flexoki pen (black for a name the table lacks).
pub fn flexoki(name: &str) -> &'static str {
    FLEXOKI.iter().find(|(k, _)| *k == name).map(|(_, v)| *v).unwrap_or("#100F0F")
}

fn ink_static(name: &str) -> Option<&'static str> {
    FLEXOKI.iter().find(|(k, _)| *k == name).map(|(k, _)| *k)
}

// ---------------------------------------------------------------------------
// polyline helpers
// ---------------------------------------------------------------------------

#[inline]
fn seg_len(a: Pt, b: Pt) -> f64 {
    let (dx, dy) = (b.0 - a.0, b.1 - a.1);
    (dx * dx + dy * dy).sqrt()
}

/// `np.linalg.norm(a - b)` of one 2-vector.
#[inline]
fn vnorm(a: Pt, b: Pt) -> f64 {
    accel::norm(&[a.0 - b.0, a.1 - b.1])
}

#[inline]
fn vdot(a: Pt, b: Pt) -> f64 {
    accel::dot(&[a.0, a.1], &[b.0, b.1])
}

pub fn arclen(p: &[Pt]) -> Vec<f64> {
    if p.len() < 2 {
        return vec![0.0; p.len()];
    }
    let mut s = Vec::with_capacity(p.len());
    s.push(0.0);
    let mut acc = 0.0;
    for w in p.windows(2) {
        acc += seg_len(w[0], w[1]);
        s.push(acc);
    }
    s
}

pub(crate) fn total(p: &[Pt]) -> f64 {
    *arclen(p).last().unwrap_or(&0.0)
}

pub fn resample(p: &[Pt], step: f64) -> Vec<Pt> {
    let s = arclen(p);
    if p.len() < 2 || s[s.len() - 1] <= 0.0 {
        return p.to_vec();
    }
    let n = pyfloat::round(s[s.len() - 1] / step).max(1) as usize;
    let t = npmath::linspace(0.0, s[s.len() - 1], n + 1);
    let xs: Vec<f64> = p.iter().map(|q| q.0).collect();
    let ys: Vec<f64> = p.iter().map(|q| q.1).collect();
    let x = npmath::interp(&t, &s, &xs);
    let y = npmath::interp(&t, &s, &ys);
    x.into_iter().zip(y).collect()
}

/// Unit tangents from a +-k-point chord.
pub fn tangents(p: &[Pt], k: usize) -> Vec<Pt> {
    let n = p.len();
    if n < 2 {
        return vec![(1.0, 0.0); n];
    }
    (0..n).map(|i| {
        let a = p[(i + k).min(n - 1)];
        let b = p[i.saturating_sub(k)];
        let d = (a.0 - b.0, a.1 - b.1);
        let l = (d.0 * d.0 + d.1 * d.1).sqrt();
        let l = if l > 1e-9 || l.is_nan() { l } else { 1e-9 };
        (d.0 / l, d.1 / l)
    }).collect()
}

fn tan_k(step: f64) -> usize {
    (pyfloat::int(2.0 / step)).max(2) as usize
}

/// Cubic Bezier from a_end (heading ta) to b_start (heading tb), its inner points.
pub(crate) fn bridge(a: Pt, ta: Pt, b: Pt, tb: Pt, step: f64) -> Vec<Pt> {
    let d = vnorm(b, a);
    if d < 1e-6 {
        return Vec::new();
    }
    let h = d / 2.6;
    let c1 = (a.0 + ta.0 * h, a.1 + ta.1 * h);
    let c2 = (b.0 - tb.0 * h, b.1 - tb.1 * h);
    let n = (pyfloat::int(d / step) + 2).max(3) as usize;
    let t = npmath::linspace(0.0, 1.0, n);
    t[1..n - 1].iter().map(|&t| {
        let u = 1.0 - t;
        let p3 = pyfloat::pow(u, 3.0);
        let b1 = 3.0 * (u * u) * t;
        let b2 = 3.0 * u * t * t;
        let t3 = pyfloat::pow(t, 3.0);
        (p3 * a.0 + b1 * c1.0 + b2 * c2.0 + t3 * b.0, p3 * a.1 + b1 * c1.1 + b2 * c2.1 + t3 * b.1)
    }).collect()
}

/// `join(pieces, ramp, step)`: (points, per-point tag).
pub(crate) fn join(pieces: Vec<(Vec<Pt>, i64)>, ramp: f64, step: f64) -> (Vec<Pt>, Vec<f64>) {
    let pieces: Vec<(Vec<Pt>, i64)> = pieces.into_iter().filter(|(p, _)| p.len() >= 2).collect();
    if pieces.is_empty() {
        return (Vec::new(), Vec::new());
    }
    let k = pyfloat::round(ramp / step).max(0) as usize;
    let np_ = pieces.len();
    let mut trimmed: Vec<(Vec<Pt>, i64)> = Vec::with_capacity(np_);
    for (i, (p, t)) in pieces.into_iter().enumerate() {
        let mut a = if i > 0 { k } else { 0 };
        let mut b = p.len() as i64 - if i < np_ - 1 { k as i64 } else { 0 };
        if b - (a as i64) < 2 {
            let m = p.len() / 2;
            a = m.saturating_sub(1);
            b = (m + 1).min(p.len()) as i64;
        }
        let b = b.max(a as i64) as usize;
        trimmed.push((p[a.min(p.len())..b.min(p.len())].to_vec(), t));
    }
    let mut pts: Vec<Pt> = trimmed[0].0.clone();
    let mut tags: Vec<f64> = vec![trimmed[0].1 as f64; trimmed[0].0.len()];
    for w in 0..trimmed.len() - 1 {
        let (pa, ta) = (&trimmed[w].0, trimmed[w].1);
        let (pb, tb) = (&trimmed[w + 1].0, trimmed[w + 1].1);
        let ha = *tangents(pa, 3).last().unwrap();
        let hb = tangents(pb, 3)[0];
        let br = bridge(pa[pa.len() - 1], ha, pb[0], hb, step);
        tags.extend(std::iter::repeat_n(ta.min(tb) as f64, br.len()));
        pts.extend(br);
        tags.extend(std::iter::repeat_n(tb as f64, pb.len()));
        pts.extend(pb.iter().copied());
    }
    (pts, tags)
}

// ---------------------------------------------------------------------------
// negotiation
// ---------------------------------------------------------------------------

/// Points within r of a query (cKDTree's metric, `fma(dy, dy, dx * dx) <= r * r`), through a
/// uniform grid; hits in index order.
struct Ball {
    cell: f64,
    x0: f64,
    y0: f64,
    nx: i64,
    ny: i64,
    cells: Vec<Vec<usize>>,
}

impl Ball {
    fn new(p: &[Pt], r: f64) -> Ball {
        let cell = if r > 1e-6 { r } else { 1e-6 };
        if p.is_empty() {
            return Ball { cell, x0: 0.0, y0: 0.0, nx: 0, ny: 0, cells: Vec::new() };
        }
        let (mut x0, mut y0, mut x1, mut y1) = (p[0].0, p[0].1, p[0].0, p[0].1);
        for q in p {
            x0 = x0.min(q.0);
            y0 = y0.min(q.1);
            x1 = x1.max(q.0);
            y1 = y1.max(q.1);
        }
        let nx = ((x1 - x0) / cell).floor() as i64 + 1;
        let ny = ((y1 - y0) / cell).floor() as i64 + 1;
        let mut cells = vec![Vec::new(); (nx * ny) as usize];
        for (i, q) in p.iter().enumerate() {
            let cx = (((q.0 - x0) / cell).floor() as i64).clamp(0, nx - 1);
            let cy = (((q.1 - y0) / cell).floor() as i64).clamp(0, ny - 1);
            cells[(cy * nx + cx) as usize].push(i);
        }
        Ball { cell, x0, y0, nx, ny, cells }
    }

    fn within(&self, q: Pt, p: &[Pt], r: f64) -> Vec<usize> {
        let mut out = Vec::new();
        if self.nx == 0 {
            return out;
        }
        let r2 = r * r;
        let span = |v: f64, o: f64, n: i64| -> (i64, i64) {
            let a = ((v - r - o) / self.cell).floor() as i64 - 1;
            let b = ((v + r - o) / self.cell).floor() as i64 + 1;
            (a.max(0), b.min(n - 1))
        };
        let (gx0, gx1) = span(q.0, self.x0, self.nx);
        let (gy0, gy1) = span(q.1, self.y0, self.ny);
        for gy in gy0..=gy1 {
            for gx in gx0..=gx1 {
                for &i in &self.cells[(gy * self.nx + gx) as usize] {
                    let (dx, dy) = (p[i].0 - q.0, p[i].1 - q.1);
                    if dy.mul_add(dy, dx * dx) <= r2 {
                        out.push(i);
                    }
                }
            }
        }
        out.sort_unstable();
        out
    }
}

/// `Ground`: found contours as one point set (resampled at step).
pub(crate) struct Ground {
    pub lines: Vec<Vec<Pt>>,
    pub tan: Vec<Vec<Pt>>,
    pub tag: i64,
    pub pts: Vec<Pt>,
    pub ids: Vec<(usize, usize)>,
    /// each point's position in cKDTree's `tree.indices` (its `query_ball_point` order)
    rank: Vec<usize>,
    /// one ball grid per query radius in use
    balls: std::cell::RefCell<Vec<(f64, Ball)>>,
}

impl Ground {
    pub fn new(lines: &[Vec<Pt>], step: f64, tag: i64) -> Ground {
        let lines: Vec<Vec<Pt>> = lines.iter().filter(|l| l.len() >= 2 && total(l) > 4.0 * step).map(|l| resample(l, step)).collect();
        let k = tan_k(step);
        let tan = lines.iter().map(|l| tangents(l, k)).collect();
        let mut pts = Vec::new();
        let mut ids = Vec::new();
        for (j, l) in lines.iter().enumerate() {
            for (i, &p) in l.iter().enumerate() {
                pts.push(p);
                ids.push((j, i));
            }
        }
        let mut rank = vec![0usize; pts.len()];
        for (k, &i) in super::kdtree::KdOrder::new(pts.clone()).idx.iter().enumerate() {
            rank[i] = k;
        }
        Ground { lines, tan, tag, pts, ids, rank, balls: Default::default() }
    }

    pub fn is_empty(&self) -> bool {
        self.lines.is_empty()
    }

    /// `tree.query_ball_point(p, r)`: the hits in cKDTree's order.
    pub fn near(&self, p: Pt, r: f64) -> Vec<usize> {
        if self.lines.is_empty() {
            return Vec::new();
        }
        let mut b = self.balls.borrow_mut();
        if !b.iter().any(|(rr, _)| *rr == r) {
            b.push((r, Ball::new(&self.pts, r)));
        }
        let ball = &b.iter().find(|(rr, _)| *rr == r).unwrap().1;
        let mut hits = ball.within(p, &self.pts, r);
        hits.sort_unstable_by_key(|&i| self.rank[i]);
        hits
    }
}

/// The negotiation's parameters.
struct Neg {
    step: f64,
    capture: f64,
    align: f64,
    ride: f64,
    ride_sd: f64,
    min_ride: f64,
    listen: f64,
    ignore: f64,
    return_mm: f64,
    ramp: f64,
    grow: bool,
    grow_reach: f64,
    max_rides: i64,
    max_offset: f64,
    ride_gap: f64,
    bounds: [f64; 4],
    grow_flip: bool,
}

struct Contact {
    g: usize,
    j: usize,
    i0: usize,
    dir: i64,
}

fn sub(a: Pt, b: Pt) -> Pt {
    (a.0 - b.0, a.1 - b.1)
}

/// `negotiate(M, grounds, rng, ...)`: the made line re-walked against found contours: (points, neg tags).
fn negotiate(m_in: &[Pt], grounds: &[&Ground], rng: &mut Rng, q: &Neg) -> (Vec<Pt>, Vec<f64>) {
    let step = q.step;
    let mut m = resample(m_in, step);
    let kt = tan_k(step);
    let mut tm = tangents(&m, kt);
    let mut n = m.len();
    let mut pieces: Vec<(Vec<Pt>, i64)> = Vec::new();
    let mut d0: Pt = (0.0, 0.0);
    let mut i_leave: usize = 0;
    let mut i: usize = 0;
    let mut cur: Vec<Pt> = Vec::new();
    let mut rides: i64 = 0;

    let disp = |ii: usize, d0: Pt, i_leave: usize| -> Option<Pt> {
        if d0.0 == 0.0 && d0.1 == 0.0 {
            return None;
        }
        let u = (ii as i64 - i_leave as i64) as f64 * step / pyfloat::max(q.return_mm, 1e-6);
        if u >= 1.0 {
            return None;
        }
        let w = 1.0 - (3.0 * u * u - 2.0 * pyfloat::pow(u, 3.0));
        Some((d0.0 * w, d0.1 * w))
    };
    let lognorm = |rng: &mut Rng, mean: f64| -> f64 {
        mean * (rng.normal(0.0, q.ride_sd) - pyfloat::pow(q.ride_sd, 2.0) / 2.0).exp()
    };

    // windows: alternate ignore / listen
    let mut windows: Vec<(f64, f64, bool)> = Vec::new();
    let s_tot = (n as f64 - 1.0) * step;
    let mut s = 0.0;
    let mut listen_mode = rng.random() >= 0.5;
    while s < s_tot {
        let l = lognorm(rng, if listen_mode { q.listen } else { q.ignore });
        windows.push((s, s + l, listen_mode));
        s += l;
        listen_mode = !listen_mode;
    }
    let listening = |ii: usize| -> bool {
        let si = ii as f64 * step;
        for &(a, b, lm) in &windows {
            if a <= si && si < b {
                return lm;
            }
        }
        false
    };

    if q.grow {
        let k0 = pyfloat::round(5.0 / step).max(2) as usize;
        let h0 = sub(m[k0.min(n - 1)], m[0]);
        let a_own = h0.1.atan2(h0.0);
        let [x0, y0, x1, y1] = q.bounds;
        let min_len = pyfloat::max(2.0 * q.min_ride, 30.0);
        // (score, ground, line, end, rot, e, sc)
        let mut best: Option<(f64, usize, usize, bool, f64, Pt, f64)> = None;
        for (gi, g) in grounds.iter().enumerate() {
            if g.tag != 1 {
                continue;
            }
            for (j, line) in g.lines.iter().enumerate() {
                let lj = (line.len() as f64 - 1.0) * step;
                if lj < min_len {
                    continue;
                }
                for end in [false, true] {
                    let ln = line.len();
                    let e = if end { line[ln - 1] } else { line[0] };
                    let t_out = if end { sub(line[ln - 1], line[ln - 1 - k0]) } else { sub(line[0], line[k0]) };
                    let rot = pyfloat::degrees(t_out.1.atan2(t_out.0) - a_own);
                    let mv = vnorm(e, m[0]);
                    if mv > q.grow_reach {
                        continue;
                    }
                    for sc in [1.0, 0.9, 0.8] {
                        let mt: Vec<Pt> = kitrzoom::rotate(&m, m[0], rot).into_iter()
                            .map(|p| ((p.0 - m[0].0) * sc + e.0, (p.1 - m[0].1) * sc + e.1)).collect();
                        let (mut lo, mut hi) = (mt[0], mt[0]);
                        for p in &mt[1..] {
                            lo = (lo.0.min(p.0), lo.1.min(p.1));
                            hi = (hi.0.max(p.0), hi.1.max(p.1));
                        }
                        if lo.0 < x0 || lo.1 < y0 || hi.0 > x1 || hi.1 > y1 {
                            continue;
                        }
                        let score = mv + 0.15 * (pyfloat::fmod(rot + 180.0, 360.0) - 180.0).abs() + 60.0 * (1.0 - sc);
                        if best.is_none_or(|b| score < b.0) {
                            best = Some((score, gi, j, end, rot, e, sc));
                        }
                        break;
                    }
                }
            }
        }
        if best.is_none() {
            // no rigid move fits: begin from the nearest found contour end, bridged
            let mut fb: Option<(f64, usize, usize, bool, bool)> = None;
            for (gi, g) in grounds.iter().enumerate() {
                if g.tag != 1 {
                    continue;
                }
                for (j, line) in g.lines.iter().enumerate() {
                    if (line.len() as f64 - 1.0) * step < min_len {
                        continue;
                    }
                    for end in [false, true] {
                        let e = if end { line[line.len() - 1] } else { line[0] };
                        let flips: &[bool] = if q.grow_flip { &[false, true] } else { &[false] };
                        for &flip in flips {
                            let mv = vnorm(e, if flip { m[n - 1] } else { m[0] });
                            if mv <= q.grow_reach && fb.is_none_or(|b| mv < b.0) {
                                fb = Some((mv, gi, j, end, flip));
                            }
                        }
                    }
                }
            }
            if let Some((_, gi, j, end, flip)) = fb {
                if flip {
                    m.reverse();
                    tm = tangents(&m, kt);
                }
                let g = grounds[gi];
                let line = &g.lines[j];
                let k = pyfloat::round(pyfloat::min(lognorm(rng, q.ride), (line.len() as f64 - 1.0) * step) / step) as usize;
                let tail: Vec<Pt> = if end {
                    line[line.len().saturating_sub(k + 1)..].to_vec()
                } else {
                    line[..(k + 1).min(line.len())].iter().rev().copied().collect()
                };
                pieces.push((tail, g.tag));
                rides += 1;
            }
        } else if let Some((_, gi, j, end, rot, e, sc)) = best {
            let m0 = m[0];
            let moved: Vec<Pt> = kitrzoom::rotate(&m, m0, rot).into_iter()
                .map(|p| ((p.0 - m0.0) * sc + e.0, (p.1 - m0.1) * sc + e.1)).collect();
            m = resample(&moved, step);
            n = m.len();
            tm = tangents(&m, kt);
            let g = grounds[gi];
            let line = &g.lines[j];
            let k = pyfloat::round(pyfloat::min(lognorm(rng, q.ride), (line.len() as f64 - 1.0) * step) / step) as usize;
            let mut tail: Vec<Pt> = if end {
                line[line.len().saturating_sub(k + 1)..].to_vec()
            } else {
                line[..(k + 1).min(line.len())].iter().rev().copied().collect()
            };
            if q.ride_gap > 0.0 && tail.len() >= 3 {
                let t = tangents(&tail, 3);
                tail = tail.iter().zip(&t).map(|(p, t)| (p.0 + q.ride_gap * -t.1, p.1 + q.ride_gap * t.0)).collect();
            }
            pieces.push((tail, g.tag));
            rides += 1;
        }
    }

    let best_contact = |p: Pt, t: Pt, r: f64| -> Option<Contact> {
        let mut best: Option<(f64, Contact)> = None;
        for (gi, g) in grounds.iter().enumerate() {
            for k in g.near(p, r) {
                let (j, ii) = g.ids[k];
                let c = vdot(g.tan[j][ii], t);
                if c.abs() < q.align {
                    continue;
                }
                let dist = vnorm(g.pts[k], p);
                let score = dist - 2.0 * c.abs();
                if best.as_ref().is_none_or(|b| score < b.0) {
                    best = Some((score, Contact { g: gi, j, i0: ii, dir: if c > 0.0 { 1 } else { -1 } }));
                }
            }
        }
        best.map(|b| b.1)
    };

    let mut cool: i64 = 0;
    let cool_n = pyfloat::round(pyfloat::max(q.listen, 2.0 * q.ramp) / step);
    while i < n {
        let p = match disp(i, d0, i_leave) {
            Some(d) => (m[i].0 + d.0, m[i].1 + d.1),
            None => (m[i].0 + 0.0, m[i].1 + 0.0),
        };
        cur.push(p);
        if cool > 0 {
            cool -= 1;
        } else if rides < q.max_rides && listening(i) {
            if let Some(c) = best_contact(p, tm[i], q.capture) {
                // start_ride
                let g = grounds[c.g];
                let line = &g.lines[c.j];
                let avail = if c.dir > 0 { line.len() - 1 - c.i0 } else { c.i0 };
                let l = pyfloat::min(lognorm(rng, q.ride), avail as f64 * step);
                let mut started = None;
                if l >= q.min_ride {
                    let nn = pyfloat::round(l / step) as usize;
                    let mut seg: Vec<Pt> = if c.dir > 0 {
                        line[c.i0..(c.i0 + nn + 1).min(line.len())].to_vec()
                    } else {
                        line[c.i0.saturating_sub(nn)..c.i0 + 1].iter().rev().copied().collect()
                    };
                    let off: Vec<f64> = seg.iter().enumerate().map(|(a, s)| seg_len(m[(i + a).min(n - 1)], *s)).collect();
                    let k_min = pyfloat::round(q.min_ride / step) as usize;
                    let last_ok = (k_min..off.len()).rev().find(|&a| off[a] <= q.max_offset);
                    if let Some(lo) = last_ok {
                        seg.truncate(lo + 1);
                        if q.ride_gap > 0.0 && seg.len() >= 3 {
                            let t = tangents(&seg, 3);
                            let nrm: Vec<Pt> = t.iter().map(|t| (-t.1, t.0)).collect();
                            let base = m[i.min(n - 1)];
                            let rf = match disp(i, d0, i_leave) { Some(d) => (base.0 + d.0, base.1 + d.1), None => (base.0 + 0.0, base.1 + 0.0) };
                            let side = if vdot(sub(rf, seg[0]), nrm[0]) >= 0.0 { 1.0 } else { -1.0 };
                            let k = side * q.ride_gap;
                            seg = seg.iter().zip(&nrm).map(|(s, v)| (s.0 + k * v.0, s.1 + k * v.1)).collect();
                        }
                        if !cur.is_empty() {
                            pieces.push((std::mem::take(&mut cur), 0));
                        }
                        let i_new = (i + seg.len()).min(n - 1);
                        d0 = sub(seg[seg.len() - 1], m[i_new]);
                        i_leave = i_new;
                        pieces.push((seg, g.tag));
                        rides += 1;
                        started = Some(i_new);
                    }
                }
                if let Some(r) = started {
                    i = r + 1;
                    cool = cool_n;
                    continue;
                }
            }
        }
        i += 1;
    }
    if !cur.is_empty() {
        pieces.push((cur, 0));
    }
    join(pieces, q.ramp, step)
}

// ---------------------------------------------------------------------------
// covers
// ---------------------------------------------------------------------------

/// `cover_polygon(rng, c, w, h, shape, tilt, edge, angle)`, closed.
pub(crate) fn cover_polygon(rng: &mut Rng, c: Pt, w: f64, h: f64, shape: &str, tilt: f64, edge: Option<i64>, angle: Option<f64>) -> Vec<Pt> {
    let ang = match angle { Some(a) => a, None => rng.uniform(-tilt, tilt) };
    let poly: Vec<Pt> = if shape == "sheet" {
        let r = 0.12 * pyfloat::min(w, h);
        let mut pts = Vec::with_capacity(40);
        for (cx, cy, a0) in [(w / 2.0 - r, -h / 2.0 + r, -90.0), (w / 2.0 - r, h / 2.0 - r, 0.0),
                             (-w / 2.0 + r, h / 2.0 - r, 90.0), (-w / 2.0 + r, -h / 2.0 + r, 180.0)] {
            for a in npmath::linspace(a0, a0 + 90.0, 10) {
                let a = pyfloat::radians(a);
                pts.push((cx + r * pyfloat::cos(a), cy + r * pyfloat::sin(a)));
            }
        }
        pts
    } else {
        let mut jit = [(0.0, 0.0); 4];
        for j in jit.iter_mut() {
            let a = rng.normal(0.0, 0.035);
            let b = rng.normal(0.0, 0.035);
            *j = (a * w, b * h);
        }
        let base = [(-w / 2.0, -h / 2.0), (w / 2.0, -h / 2.0), (w / 2.0, h / 2.0), (-w / 2.0, h / 2.0)];
        let qd: Vec<Pt> = base.iter().zip(&jit).map(|(b, j)| (b.0 + j.0, b.1 + j.1)).collect();
        if shape == "torn" {
            let e = match edge { None => rng.integers(4) as usize, Some(x) => x.rem_euclid(4) as usize };
            let (a, b) = (qd[e], qd[(e + 1) % 4]);
            let ba = sub(b, a);
            let l = vnorm(b, a);
            let mm = (pyfloat::int(l / 0.8)).max(8) as usize;
            let t = npmath::linspace(0.0, 1.0, mm);
            let den = pyfloat::max(l, 1e-9);
            let nrm = (-ba.1 / den, ba.0 / den);
            let draws: Vec<f64> = (0..mm).map(|_| rng.normal(0.0, 0.35)).collect();
            let mut walk = npmath::cumsum(&draws);
            let lin = npmath::linspace(walk[0], walk[mm - 1], mm);
            for (w_, l_) in walk.iter_mut().zip(&lin) {
                *w_ -= l_;
            }
            let fine: Vec<f64> = (0..mm).map(|_| rng.normal(0.0, 0.25)).collect();
            let edge_pts: Vec<Pt> = (0..mm).map(|k| {
                let o = walk[k] + fine[k];
                (a.0 + t[k] * ba.0 + o * nrm.0, a.1 + t[k] * ba.1 + o * nrm.1)
            }).collect();
            let inner = &edge_pts[1..mm - 1];
            let mut v = Vec::new();
            if e < 3 {
                v.extend_from_slice(&qd[..e + 1]);
                v.extend_from_slice(inner);
                v.extend_from_slice(&qd[e + 1..]);
            } else {
                v.extend_from_slice(&qd);
                v.extend_from_slice(inner);
            }
            v
        } else {
            qd
        }
    };
    let mut p: Vec<Pt> = kitrzoom::rotate(&poly, (0.0, 0.0), ang).into_iter().map(|q| (q.0 + c.0, q.1 + c.1)).collect();
    p.push(p[0]);
    p
}

/// `shapely.get_coordinates(g)` of one geometry, parts depth first.
fn all_coords(g: &impl GeomLike, out: &mut Vec<Pt>) {
    if g.is_empty() {
        return;
    }
    match g.type_id() {
        poly::POINT | poly::LINESTRING | poly::LINEARRING => out.extend(g.coords()),
        poly::POLYGON => {
            out.extend(g.exterior().coords());
            for r in g.interiors() {
                out.extend(r.coords());
            }
        }
        _ => {
            for p in g.parts() {
                all_coords(&p, out);
            }
        }
    }
}

/// `shapely.intersects_xy(g, x, y)` for each probe (g prepared).
pub(crate) fn intersects_xy(g: &Geom, xy: &[Pt]) -> Result<Vec<bool>, String> {
    xy.iter().map(|&(x, y)| g.intersects(&Geom::point(x, y))).collect()
}

/// `boundary_runs(l, boundary, classify)`: (run, class) cut only where l meets boundary.
pub(crate) fn boundary_runs(p: &[Pt], boundary: &Geom, classify: &dyn Fn(&[Pt]) -> Result<Vec<i64>, String>)
                 -> Result<Vec<(Vec<Pt>, i64)>, String> {
    let n = p.len();
    if n < 2 {
        return Ok(Vec::new());
    }
    let mut vcut = vec![false; n];
    // (key i + t, point) of the inner crossings, in the kit's order
    let mut ins: Vec<(f64, Pt)> = Vec::new();
    let eps = 1e-9;
    for i in 0..n - 1 {
        let (a, b) = (p[i], p[i + 1]);
        let seg = Geom::line_string(&[a, b])?;
        if !seg.intersects_plain(boundary)? {
            continue;
        }
        let x = seg.intersection(boundary)?;
        let mut xy = Vec::new();
        all_coords(&x, &mut xy);
        let d = sub(b, a);
        let dd = d.0 * d.0 + d.1 * d.1;
        for c in xy {
            let v = sub(c, a);
            let t = (v.0 * d.0 + v.1 * d.1) / pyfloat::max(dd, 1e-300);
            let t = if t.is_nan() { t } else { t.clamp(0.0, 1.0) };
            if t <= eps {
                vcut[i] = true;
            }
            if t >= 1.0 - eps {
                vcut[i + 1] = true;
            }
            if t > eps && t < 1.0 - eps {
                ins.push((i as f64 + t, (a.0 + d.0 * t, a.1 + d.1 * t)));
            }
        }
    }
    // np.unique(..., return_index=True): sorted, the first occurrence of each value
    let mut order: Vec<usize> = (0..ins.len()).collect();
    order.sort_by(|&x, &y| ins[x].0.total_cmp(&ins[y].0));
    let mut uniq: Vec<(f64, Pt)> = Vec::new();
    for k in order {
        if uniq.last().is_none_or(|u| u.0 != ins[k].0) {
            uniq.push(ins[k]);
        }
    }
    // S = r_[arange(n), ins_s], stable argsort
    let mut all: Vec<(f64, Pt, bool)> = p.iter().enumerate().map(|(i, &q)| (i as f64, q, vcut[i])).collect();
    all.extend(uniq.iter().map(|&(s, q)| (s, q, true)));
    all.sort_by(|x, y| x.0.total_cmp(&y.0));
    let last = all.len() - 1;
    all[0].2 = true;
    all[last].2 = true;
    let ends: Vec<usize> = (0..all.len()).filter(|&k| all[k].2).collect();
    let runs: Vec<Vec<Pt>> = ends.windows(2).map(|w| all[w[0]..=w[1]].iter().map(|v| v.1).collect()).collect();
    let probe: Vec<Pt> = runs.iter().map(|r| {
        let mut j = 0;
        let mut bl = f64::NEG_INFINITY;
        for k in 0..r.len() - 1 {
            // np.argmax: the first maximum, or the first NaN
            let l = seg_len(r[k], r[k + 1]);
            if l.is_nan() {
                j = k;
                break;
            }
            if l > bl {
                bl = l;
                j = k;
            }
        }
        ((r[j].0 + r[j + 1].0) / 2.0, (r[j].1 + r[j + 1].1) / 2.0)
    }).collect();
    let cls = classify(&probe)?;
    let mut out: Vec<(Vec<Pt>, i64)> = Vec::new();
    for (r, c) in runs.into_iter().zip(cls) {
        if let Some(last) = out.last_mut().filter(|o| o.1 == c) {
            last.0.extend_from_slice(&r[1..]);
        } else {
            out.push((r, c));
        }
    }
    Ok(out)
}

/// The covers, as `split_by_covers` unions them.
pub(crate) struct Covers {
    u: Geom,
    up: Geom,
    utp: Option<Geom>,
    edge: Geom,
}

impl Covers {
    pub fn new(polys: &[Vec<Pt>], modes: &[&str]) -> Result<Covers, String> {
        let ps: Vec<Geom> = polys.iter().map(|p| Geom::polygon(p)).collect::<Result<_, _>>()?;
        let u = poly::unary_union(ps.iter())?;
        let tints: Vec<Geom> = polys.iter().zip(modes).filter(|(_, m)| **m == "tint").map(|(p, _)| Geom::polygon(p))
            .collect::<Result<_, _>>()?;
        let ut = if tints.is_empty() { None } else { Some(poly::unary_union(tints.iter())?) };
        let edge = match &ut {
            None => u.boundary()?,
            Some(t) => poly::unary_union([u.boundary()?, t.boundary()?].iter())?,
        };
        let mut up = u.clone();
        up.prepare();
        let utp = ut.map(|mut t| { t.prepare(); t });
        Ok(Covers { u, up, utp, edge })
    }

    /// `split_by_covers([l], ...)`: (piece, tinted).
    pub fn split(&self, l: &[Pt], min_stub: f64) -> Result<Vec<(Vec<Pt>, bool)>, String> {
        if l.len() < 2 {
            return Ok(Vec::new());
        }
        let l0 = total(l);
        if !Geom::line_string(l)?.intersects_plain(&self.u)? {
            return Ok(vec![(l.to_vec(), false)]);
        }
        let classify = |xy: &[Pt]| -> Result<Vec<i64>, String> {
            let mut c: Vec<i64> = intersects_xy(&self.up, xy)?.into_iter().map(i64::from).collect();
            if let Some(t) = &self.utp {
                for (ci, hit) in c.iter_mut().zip(intersects_xy(t, xy)?) {
                    if hit {
                        *ci = 2;
                    }
                }
            }
            Ok(c)
        };
        let runs = boundary_runs(l, &self.edge, &classify)?;
        let mut out = Vec::new();
        for (q, c) in &runs {
            let lq = total(q);
            if *c == 0 && (lq >= min_stub || lq >= l0 - 1e-6) {
                out.push((q.clone(), false));
            }
        }
        for (q, c) in runs {
            if c == 2 && total(&q) >= min_stub {
                out.push((q, true));
            }
        }
        Ok(out)
    }
}

/// `clip_rect(lines, rect, min_stub)` for one line.
pub(crate) fn clip_rect(l: &[Pt], rect: &[Pt], min_stub: f64) -> Result<Vec<Vec<Pt>>, String> {
    let r = Geom::polygon(rect)?;
    let mut rp = r.clone();
    rp.prepare();
    let inside = |xy: &[Pt]| -> Result<Vec<i64>, String> { Ok(intersects_xy(&rp, xy)?.into_iter().map(i64::from).collect()) };
    if l.len() < 2 {
        return Ok(Vec::new());
    }
    let l0 = total(l);
    let mut out = Vec::new();
    for (q, c) in boundary_runs(l, &r.boundary()?, &inside)? {
        let lq = total(&q);
        if c != 0 && (lq >= min_stub || lq >= l0 - 1e-6) {
            out.push(q);
        }
    }
    Ok(out)
}

pub(crate) fn rect_polygon(cx: f64, cy: f64, w: f64, h: f64, ang: f64) -> Vec<Pt> {
    let q = [(-w / 2.0, -h / 2.0), (w / 2.0, -h / 2.0), (w / 2.0, h / 2.0), (-w / 2.0, h / 2.0), (-w / 2.0, -h / 2.0)];
    let q: Vec<Pt> = q.iter().map(|p| (p.0 + cx, p.1 + cy)).collect();
    kitrzoom::rotate(&q, (cx, cy), ang)
}

// ---------------------------------------------------------------------------
// the found river
// ---------------------------------------------------------------------------

/// The `oehlen_found_river` voice.
pub fn oehlen_found_river(ctx: &Ctx, v: &Map<String, Value>) -> Result<Vec<Mark>, String> {
    let (tile, rank) = (v["tile"].as_str().unwrap(), v["rank"].as_i64().unwrap());
    let (_wm, q) = kitrzoom::stem(ctx, v.get("stems").and_then(Value::as_str), tile, rank)?;
    let span_w = v["span_w"].as_i64().unwrap();
    let n = ((4 * span_w).max(0) as usize).min(q.len());
    let a = pyfloat::int(v["start"].as_f64().unwrap() * (q.len().saturating_sub(n)) as f64) as usize;
    let p = &q[a..(a + n).min(q.len())];
    let c = mean0(p);
    let pc: Vec<Pt> = p.iter().map(|z| (z.0 - c.0, z.1 - c.1)).collect();
    let ev = kitrzoom::principal_axis(&pc)?;
    let p = kitrzoom::rotate(p, c, v["angle"].as_f64().unwrap() - pyfloat::degrees(ev.1.atan2(ev.0)));
    Ok(kit::fitted(vec![(p, None, None)], ctx.box_))
}

// ---------------------------------------------------------------------------
// the arranger
// ---------------------------------------------------------------------------

#[derive(Clone)]
struct Line {
    part: usize,
    pts: Vec<Pt>,
    plate_role: Option<&'static str>,
    mrole: Option<&'static str>,
}

impl Line {
    fn is_text(&self) -> bool {
        self.plate_role == Some("label") || self.mrole == Some("index")
    }
}

fn make_mark(points: Vec<Pt>, role: &'static str, ink: &'static str, pen: f64, part: usize, src: Option<&Line>,
             neg: Option<Vec<f64>>) -> Mark {
    let mut m = Mark::new(points);
    m.part = part;
    m.meta.of_role = Some(role);
    m.meta.ink = Some(ink);
    m.meta.pen = Some(pen);
    if let Some(s) = src {
        m.meta.plate_role = s.plate_role;
        m.meta.mrole = s.mrole;
    }
    if let Some(n) = neg {
        m.ch.insert("neg".into(), n);
    }
    m
}

/// The arranger `oehlen_found`.
pub fn oehlen_found(ctx: &Ctx, parts: &[Part], a: &Map<String, Value>) -> Result<Vec<Mark>, String> {
    let f = |k: &str| a[k].as_f64().unwrap();
    let s = |k: &str| a[k].as_str().unwrap();
    let i = |k: &str| a[k].as_i64().unwrap();
    let b = |k: &str| a[k].as_bool().unwrap();
    let fl = |k: &str| -> Vec<f64> { a[k].as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect() };
    let mut inks = Vec::new();
    for nm in ["found_ink", "made_ink", "late_ink", "tint_ink", "tint_found_ink"] {
        match ink_static(s(nm)) {
            Some(k) => inks.push(k),
            None => {
                let mut all: Vec<&str> = FLEXOKI.iter().map(|(k, _)| *k).collect();
                all.sort();
                return Err(format!("oehlen_found: unknown ink {:?}; choose from {all:?}", s(nm)));
            }
        }
    }
    let (found_ink, made_ink, late_ink, tint_ink, tint_found_ink) = (inks[0], inks[1], inks[2], inks[3], inks[4]);
    let [w_, h_] = ctx.frame;
    let n = parts.len();
    let found = (i("found").max(0) as usize).min(n);
    let late = (i("late").max(0) as usize).min(n - found);
    let mut f_parts: Vec<&Part> = parts[..found].iter().collect();
    let mut m_parts: Vec<&Part> = parts[found..n - late].iter().collect();
    let mut l_parts: Vec<&Part> = parts[n - late..].iter().collect();
    let roles = s("roles");
    if !roles.trim().is_empty() {
        let rl: Vec<&str> = roles.split(',').map(str::trim).collect();
        if rl.len() != n || rl.iter().any(|x| !["found", "made", "late"].contains(x)) {
            return Err(format!("oehlen_found: roles needs one of found/made/late per part ({n}), got {roles:?}"));
        }
        f_parts = parts.iter().zip(&rl).filter(|(_, x)| **x == "found").map(|(p, _)| p).collect();
        m_parts = parts.iter().zip(&rl).filter(|(_, x)| **x == "made").map(|(p, _)| p).collect();
        l_parts = parts.iter().zip(&rl).filter(|(_, x)| **x == "late").map(|(p, _)| p).collect();
    }
    let fb = fl("found_boxes");
    let boxes: Vec<&[f64]> = fb.chunks_exact(5).collect();
    let (step, min_stub, crop) = (f("step"), f("min_stub"), f("crop"));
    let found_on = s("found_on");

    // 1. found layers, pasted and cut to their rectangles
    let mut found_lines: Vec<Line> = Vec::new();
    for (k, p) in f_parts.iter().enumerate() {
        if found_on != "all" && k != (if found_on == "first" { 0 } else { 1 }) {
            continue;
        }
        let bx: [f64; 5] = if boxes.is_empty() { [0.5, 0.5, 0.9, 0.9, 0.0] } else {
            let v = boxes[k.min(boxes.len() - 1)];
            [v[0], v[1], v[2], v[3], v[4]]
        };
        let [cx, cy, bw, bh, ang] = bx;
        let (cx, cy, bw, bh) = (cx * w_, cy * h_, bw * w_, bh * h_);
        let inner = [cx - (bw * crop) / 2.0, cy - (bh * crop) / 2.0, bw * crop, bh * crop];
        let ms = p.run(inner)?;
        let rect = rect_polygon(cx, cy, bw, bh, ang);
        for m in ms {
            let q = kitrzoom::rotate(&m.points, (cx, cy), ang);
            for piece in clip_rect(&q, &rect, min_stub)? {
                found_lines.push(Line { part: p.index, pts: piece, plate_role: m.meta.plate_role, mrole: m.meta.mrole });
            }
        }
    }
    let sub_box = |v: &[f64]| -> [f64; 4] {
        if v.len() < 4 {
            return ctx.box_;
        }
        let (cx, cy, bw, bh) = (v[0], v[1], v[2], v[3]);
        [cx * w_ - bw * w_ / 2.0, cy * h_ - bh * h_ / 2.0, bw * w_, bh * h_]
    };
    let bounds = [ctx.box_[0], ctx.box_[1], ctx.box_[0] + ctx.box_[2], ctx.box_[1] + ctx.box_[3]];
    let neg = |capture: f64, grow: bool| Neg {
        step, capture, align: f("align"), ride: f("ride"), ride_sd: f("ride_sd"), min_ride: f("min_ride"), listen: f("listen"),
        ignore: f("ignore"), return_mm: f("return_mm"), ramp: f("ramp"), grow, grow_reach: f("grow_reach"),
        max_rides: i("max_rides"), max_offset: f("max_offset"), ride_gap: f("ride_gap"), bounds, grow_flip: b("grow_flip"),
    };

    // 2. made lines negotiate the found layer (text is printed matter, never ridden)
    let g_found = Ground::new(&found_lines.iter().filter(|l| !l.is_text()).map(|l| l.pts.clone()).collect::<Vec<_>>(), step, 1);
    let mut made_lines: Vec<(usize, Vec<Pt>, Vec<f64>)> = Vec::new();
    let made_box = fl("made_box");
    for p in &m_parts {
        let ms = p.run(sub_box(&made_box))?;
        let mut rng = ctx.rng(&[Tag::Str("made"), Tag::Int(p.index as u64)]);
        for m in ms {
            let (pts, tags) = if !found_lines.is_empty() {
                negotiate(&m.points, &[&g_found], &mut rng, &neg(f("capture"), b("grow")))
            } else {
                let r = resample(&m.points, step);
                let n = r.len();
                (r, vec![0.0; n])
            };
            made_lines.push((p.index, pts, tags));
        }
    }

    // 3. late lines (placed now, so the covers can sit on their path)
    let late_box = fl("late_box");
    let mut late_raw: Vec<(usize, Vec<Pt>)> = Vec::new();
    for p in &l_parts {
        for m in p.run(sub_box(&late_box))? {
            late_raw.push((p.index, resample(&m.points, step)));
        }
    }

    // 4. covers
    let mut polys: Vec<Vec<Pt>> = Vec::new();
    let mut modes: Vec<&str> = Vec::new();
    let cover_boxes = fl("cover_boxes");
    if !cover_boxes.is_empty() {
        let mut rng = ctx.rng(&[Tag::Str("covers"), Tag::Str("explicit")]);
        let mut k = 0;
        while cover_boxes.len() >= 7 && k < cover_boxes.len() - 6 {
            let v = &cover_boxes[k..k + 7];
            let (cx, cy, bw, bh, ang, code, md) = (v[0], v[1], v[2], v[3], v[4], pyfloat::round(v[5]), v[6]);
            modes.push(if md >= 0.5 { "tint" } else { "cut" });
            let shp = if code == 0 { "cut" } else if code == 5 { "sheet" } else { "torn" };
            polys.push(cover_polygon(&mut rng, (cx * w_, cy * h_), bw * w_, bh * h_, shp, 0.0,
                                     if shp == "torn" { Some(code - 1) } else { None }, Some(ang)));
            k += 7;
        }
        let use_ = s("cover_use");
        if use_ != "all" {
            let keep: Vec<bool> = modes.iter().map(|md| use_ == "all-cut" || use_ == "all-tint" || *md == use_).collect();
            polys = polys.into_iter().zip(&keep).filter(|(_, k)| **k).map(|(p, _)| p).collect();
            modes = modes.into_iter().zip(&keep).filter(|(_, k)| **k)
                .map(|(md, _)| if let Some(x) = use_.strip_prefix("all-") { if x == "cut" { "cut" } else { "tint" } } else { md })
                .collect();
        }
    } else if i("covers") > 0 && !late_raw.is_empty() {
        let mut rng = ctx.rng(&[Tag::Str("covers")]);
        let content: Vec<&Vec<Pt>> = found_lines.iter().map(|l| &l.pts).chain(made_lines.iter().map(|l| &l.1)).collect();
        let content_g: Vec<Geom> = content.iter().filter(|l| l.len() >= 2).map(|l| Geom::line_string(l)).collect::<Result<_, _>>()?;
        let late_g: Vec<Geom> = late_raw.iter().map(|(_, l)| Geom::line_string(l)).collect::<Result<_, _>>()?;
        let late_pts: Vec<Pt> = late_raw.iter().flat_map(|(_, l)| l.iter().copied()).collect();
        let short = pyfloat::min(w_, h_);
        let range = |v: Vec<f64>, d: [f64; 2]| -> (f64, Option<f64>) {
            let mut v: Vec<f64> = v.into_iter().take(2).collect();
            if v.is_empty() {
                v = d.to_vec();
            }
            v.sort_by(|x, y| x.partial_cmp(y).unwrap_or(std::cmp::Ordering::Equal));
            (v[0], v.get(1).copied())
        };
        let (cw0, cw1) = range(fl("cover_w"), [0.3, 0.4]);
        let (ca0, ca1) = range(fl("cover_aspect"), [0.6, 1.5]);
        let (shape, tilt, margin, mode) = (s("cover_shape"), f("cover_tilt"), f("cover_margin"), s("cover_mode"));
        let mode: &'static str = if mode == "tint" { "tint" } else { "cut" };
        for _c in 0..i("covers") {
            let mut best: Option<(f64, Vec<Pt>)> = None;
            for _ in 0..160 {
                let cw = short * rng.uniform(cw0, cw1.unwrap_or(1.0));
                let asp = rng.uniform(ca0, ca1.unwrap_or(1.0));
                let (wc, hc) = (cw, cw / asp);
                let at = late_pts[rng.integers(late_pts.len() as u64) as usize];
                let (j0, j1) = (rng.normal(0.0, 0.15), rng.normal(0.0, 0.15));
                let ctr = (at.0 + j0 * wc, at.1 + j1 * hc);
                let pl = cover_polygon(&mut rng, ctr, wc, hc, shape, tilt, None, None);
                let (mut lo, mut hi) = (pl[0], pl[0]);
                for p in &pl[1..] {
                    lo = (lo.0.min(p.0), lo.1.min(p.1));
                    hi = (hi.0.max(p.0), hi.1.max(p.1));
                }
                if lo.0 < margin || lo.1 < margin || hi.0 > w_ - margin || hi.1 > h_ - margin {
                    continue;
                }
                let pg = Geom::polygon(&pl)?;
                let mut clash = false;
                for q in &polys {
                    if pg.intersects_plain(&Geom::polygon(q)?)? {
                        clash = true;
                        break;
                    }
                }
                if clash {
                    continue;
                }
                let mut inside = 0.0;
                for g in &content_g {
                    inside += g.intersection(&pg)?.length();
                }
                let mut crossed = 0.0;
                for g in &late_g {
                    crossed += g.intersection(&pg)?.length();
                }
                if crossed < 0.5 * pyfloat::min(wc, hc) {
                    continue;
                }
                let edge = pg.exterior();
                let mut cuts_n = 0i64;
                for g in &content_g {
                    let x = g.intersection(&edge)?;
                    cuts_n += if x.is_empty() { 0 } else {
                        match x.type_id() {
                            poly::MULTIPOINT | poly::MULTILINESTRING | poly::MULTIPOLYGON | poly::GEOMETRYCOLLECTION => x.num_geometries() as i64,
                            _ => 1,
                        }
                    };
                }
                let score = cuts_n as f64 - 0.004 * inside;
                if best.as_ref().is_none_or(|b| score > b.0) {
                    best = Some((score, pl));
                }
            }
            if let Some((_, pl)) = best {
                polys.push(pl);
                modes.push(mode);
            }
        }
    }

    // 5. cut what is beneath
    let covers = if polys.is_empty() { None } else { Some(Covers::new(&polys, &modes)?) };
    let cover_cuts = s("cover_cuts");
    let (found_pen, made_pen, late_pen) = (f("found_pen"), f("made_pen"), f("late_pen"));
    let mut out: Vec<Mark> = Vec::new();
    let cut_found = cover_cuts == "all" || cover_cuts == "found";
    for l in found_lines.iter().filter(|l| !l.is_text()) {
        match (&covers, cut_found) {
            (Some(cv), true) => {
                for (q, tinted) in cv.split(&l.pts, min_stub)? {
                    out.push(make_mark(q, "found", if tinted { tint_found_ink } else { found_ink }, found_pen, l.part, Some(l), None));
                }
            }
            _ => out.push(make_mark(l.pts.clone(), "found", found_ink, found_pen, l.part, Some(l), None)),
        }
    }
    let text: Vec<&Line> = found_lines.iter().filter(|l| l.is_text()).collect();
    if !text.is_empty() && !polys.is_empty() && cut_found {
        // words: strokes within 1.2 mm; a word touching a cut cover goes, one centred under a tint is tinted
        let bxs: Vec<(Pt, Pt)> = text.iter().map(|l| {
            let (mut lo, mut hi) = (l.pts[0], l.pts[0]);
            for p in &l.pts[1..] {
                lo = (lo.0.min(p.0), lo.1.min(p.1));
                hi = (hi.0.max(p.0), hi.1.max(p.1));
            }
            ((lo.0 - 0.6, lo.1 - 0.6), (hi.0 + 0.6, hi.1 + 0.6))
        }).collect();
        let mut parent: Vec<usize> = (0..text.len()).collect();
        fn root(parent: &mut [usize], mut a: usize) -> usize {
            while parent[a] != a {
                parent[a] = parent[parent[a]];
                a = parent[a];
            }
            a
        }
        for x in 0..text.len() {
            for y in x + 1..text.len() {
                let (bx, by) = (bxs[x], bxs[y]);
                if bx.0 .0 <= by.1 .0 && bx.0 .1 <= by.1 .1 && by.0 .0 <= bx.1 .0 && by.0 .1 <= bx.1 .1 {
                    let ry = root(&mut parent, y);
                    let rx = root(&mut parent, x);
                    parent[rx] = ry;
                }
            }
        }
        let mut groups: Vec<(usize, Vec<usize>)> = Vec::new();
        for x in 0..text.len() {
            let r = root(&mut parent, x);
            match groups.iter_mut().find(|g| g.0 == r) {
                Some(g) => g.1.push(x),
                None => groups.push((r, vec![x])),
            }
        }
        let mut groups: Vec<Vec<usize>> = groups.into_iter().map(|g| g.1).collect();
        groups.sort();
        let cut_p: Vec<Geom> = polys.iter().zip(&modes).filter(|(_, m)| **m == "cut").map(|(p, _)| Geom::polygon(p)).collect::<Result<_, _>>()?;
        let tint_p: Vec<Geom> = polys.iter().zip(&modes).filter(|(_, m)| **m == "tint").map(|(p, _)| Geom::polygon(p)).collect::<Result<_, _>>()?;
        for g in groups {
            let geoms: Vec<Geom> = g.iter().filter(|&&x| text[x].pts.len() >= 2).map(|&x| Geom::line_string(&text[x].pts)).collect::<Result<_, _>>()?;
            let mut hit = false;
            'outer: for gg in &geoms {
                for p in &cut_p {
                    if gg.intersects_plain(p)? {
                        hit = true;
                        break 'outer;
                    }
                }
            }
            if hit {
                continue;
            }
            let all: Vec<Pt> = g.iter().flat_map(|&x| text[x].pts.iter().copied()).collect();
            let c = mean0(&all);
            let mut tinted = false;
            for p in &tint_p {
                if p.contains_plain(&Geom::point(c.0, c.1))? {
                    tinted = true;
                    break;
                }
            }
            for &x in &g {
                let l = text[x];
                out.push(make_mark(l.pts.clone(), "found", if tinted { tint_found_ink } else { found_ink }, found_pen, l.part, Some(l), None));
            }
        }
    } else {
        for l in &text {
            out.push(make_mark(l.pts.clone(), "found", found_ink, found_pen, l.part, Some(l), None));
        }
    }
    let cut_made = cover_cuts == "all" || cover_cuts == "made";
    for (pi, l, tags) in &made_lines {
        match (&covers, cut_made) {
            (Some(cv), true) => {
                let tree = super::regime::Knn::new(l.clone(), 1.0);
                for (q, tinted) in cv.split(l, min_stub)? {
                    let q = resample(&q, step);
                    let ng: Vec<f64> = q.iter().map(|&p| tags[tree.query(p, 1)[0].1]).collect();
                    out.push(make_mark(q, "made", if tinted { tint_ink } else { made_ink }, made_pen, *pi, None, Some(ng)));
                }
            }
            _ => out.push(make_mark(l.clone(), "made", made_ink, made_pen, *pi, None, Some(tags.clone()))),
        }
    }

    // 6. late lines: drawn over everything; may ride the covers' edges
    let borrow = s("late_borrow");
    let mut grounds: Vec<Ground> = Vec::new();
    if borrow == "all" {
        let fl_: Vec<Vec<Pt>> = out.iter().filter(|m| m.meta.of_role == Some("found") && m.meta.plate_role != Some("label")
                                                    && m.meta.mrole != Some("index")).map(|m| m.points.clone()).collect();
        grounds.push(Ground::new(&fl_, step, 1));
    }
    if (borrow == "edges" || borrow == "all") && !polys.is_empty() {
        let rs: Vec<Vec<Pt>> = polys.iter().map(|p| resample(p, step)).collect();
        grounds.push(Ground::new(&rs, step, 2));
    }
    let gr: Vec<&Ground> = grounds.iter().collect();
    for (pi, l) in late_raw {
        let mut rng = ctx.rng(&[Tag::Str("late"), Tag::Int(pi as u64)]);
        let (pts, tags) = if !gr.is_empty() {
            negotiate(&l, &gr, &mut rng, &neg(f("late_capture"), b("late_grow")))
        } else {
            let n = l.len();
            (l, vec![0.0; n])
        };
        out.push(make_mark(pts, "late", late_ink, late_pen, pi, None, Some(tags)));
    }
    if s("cover_edge") == "drawn" {
        let last = parts[parts.len() - 1].index;
        for p in &polys {
            out.push(make_mark(p.clone(), "edge", found_ink, f("edge_pen"), last, None, None));
        }
    }
    Ok(out)
}

/// The renderer `oehlen_found_ink`: one wire per mark at its pen, in its ink.
pub fn oehlen_found_ink(r: &Map<String, Value>, marks: &[&Mark]) -> Vec<Ink> {
    let pen = r["pen"].as_f64().unwrap();
    marks.iter().map(|m| Ink { points: m.points.clone(), closed: false, filled: false, pen: m.meta.pen.unwrap_or(pen), part: 0,
                               role: None, name: Some(m.meta.ink.unwrap_or("black")) }).collect()
}
