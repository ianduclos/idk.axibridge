//! The Synthesis kit's relation helpers (`_synthesis/kit/_relations.py`: `crossings`, `cut`, `gap_marks`) and
//! the relations every writer uses: `cross` and `yield` (`relations_base.py`), `crossing` and `sympathy`
//! (`relations_aware.py`), `hesitate`, `accompany` and `make_room` (`relations_aware_more.py`).
//!
//! numpy as the wheel computes it here: element-wise maths unfused (numpy's ufuncs never fuse), `np.interp`
//! fused (`npmath::interp`), `np.gradient` as numpy's (uniform spacing `(f[i+1] - f[i-1]) / 2`, a coordinate
//! array through its non-uniform weights), `gaussian_filter1d` scipy's (`scipy.rs`), cKDTree's distance
//! `sqrt(fma(dy, dy, dx * dx))`, `query(k=1, distance_upper_bound)` strict (`d < bound`, else inf), the
//! multi-point `query_ball_point` SORTED by index (scipy sorts multi-point queries), `(n, 2) @ (2,)` a
//! `dgemv` and `a @ b` of two vectors a `ddot` (`accel.rs`). Exact distance ties in a k = 1 query take the
//! lowest index (cKDTree's own tie order is not reproduced; GESTURE-PORT.md slice 2).

use std::collections::HashMap;
use std::sync::Arc;

use serde_json::{json, Map, Value};

use crate::geom::Pt;
use crate::pyfloat;

use super::kit::{Mark, Tag};
use super::kitnib::{arclength, length, remap, resampled};
use super::npmath::{gradient, interp, median, sum};
use super::scipy::{gaussian_filter1d, Mode};
use super::synth::{ev, mid_s0, sget, with_meta, RCtx, RelOut, M};

/// The relations this file runs.
pub const PORTED: &[&str] = &["cross", "yield", "crossing", "sympathy", "hesitate", "accompany", "make_room"];

pub fn call(kind: &str, rctx: &RCtx, src: &[M], dst: &[M], p: &Map<String, Value>) -> Result<RelOut, String> {
    match kind {
        "cross" => Ok(cross(src, dst, fp(p, "min_sep"))),
        "yield" => Ok(yield_(src, dst, fp(p, "gap"), fp(p, "pen"), fp(p, "min_sep"))),
        "crossing" => crossing(rctx, src, dst, p),
        "sympathy" => sympathy(rctx, src, dst, p),
        "hesitate" => hesitate(rctx, src, dst, p),
        "accompany" => accompany(rctx, src, dst, p),
        "make_room" => make_room(rctx, src, dst, p),
        other => Err(format!("{}relation {other:?}", super::synth::NOT_PORTED)),
    }
}

pub fn fp(p: &Map<String, Value>, k: &str) -> f64 {
    p[k].as_f64().unwrap()
}

fn sp<'a>(p: &'a Map<String, Value>, k: &str) -> &'a str {
    p[k].as_str().unwrap()
}

// ---------------------------------------------------------------------------
// _relations helpers
// ---------------------------------------------------------------------------

#[derive(Clone, Copy, Debug)]
pub struct Crossing {
    pub at: Pt,
    pub i_src: usize,
    pub s_src: f64,
    pub i_dst: usize,
    pub s_dst: f64,
}

/// `_seg_hits(p, q)`: (ip, tp, iq, tq), p's segments in order, then q's.
pub(crate) fn seg_hits(p: &[Pt], q: &[Pt]) -> Vec<(usize, f64, usize, f64)> {
    let (n, m) = (p.len().saturating_sub(1), q.len().saturating_sub(1));
    if n == 0 || m == 0 {
        return Vec::new();
    }
    let bb = |a: Pt, b: Pt| ((a.0.min(b.0), a.1.min(b.1)), (a.0.max(b.0), a.1.max(b.1)));
    let pa: Vec<(Pt, Pt)> = (0..n).map(|i| bb(p[i], p[i + 1])).collect();
    let qa: Vec<(Pt, Pt)> = (0..m).map(|j| bb(q[j], q[j + 1])).collect();
    let ext = |v: &[(Pt, Pt)]| {
        let (mut lo, mut hi) = (v[0].0, v[0].1);
        for (l, h) in v {
            lo = (lo.0.min(l.0), lo.1.min(l.1));
            hi = (hi.0.max(h.0), hi.1.max(h.1));
        }
        (lo, hi)
    };
    let (alo, ahi) = ext(&pa);
    let (blo, bhi) = ext(&qa);
    if alo.0 > bhi.0 || alo.1 > bhi.1 || blo.0 > ahi.0 || blo.1 > ahi.1 {
        return Vec::new();
    }
    // q's segments bucketed by x so each p segment visits only those it may overlap (the hits are then
    // in (i, j) order, as np.nonzero gives them)
    let mut order: Vec<usize> = (0..m).collect();
    order.sort_by(|&a, &b| qa[a].0 .0.total_cmp(&qa[b].0 .0));
    let mut out = Vec::new();
    let mut cand: Vec<usize> = Vec::new();
    for i in 0..n {
        let (lo, hi) = pa[i];
        cand.clear();
        // every q segment whose min x <= hi.x
        let end = order.partition_point(|&j| qa[j].0 .0 <= hi.0);
        for &j in &order[..end] {
            let (l2, h2) = qa[j];
            if lo.0 <= h2.0 && l2.0 <= hi.0 && lo.1 <= h2.1 && l2.1 <= hi.1 {
                cand.push(j);
            }
        }
        cand.sort_unstable();
        for &j in &cand {
            let (a0, a1, b0, b1) = (p[i], p[i + 1], q[j], q[j + 1]);
            let r = (a1.0 - a0.0, a1.1 - a0.1);
            let s = (b1.0 - b0.0, b1.1 - b0.1);
            let qp = (b0.0 - a0.0, b0.1 - a0.1);
            let den = r.0 * s.1 - r.1 * s.0;
            if !(den.abs() > 1e-12) {
                continue;
            }
            let t = (qp.0 * s.1 - qp.1 * s.0) / den;
            let u = (qp.0 * r.1 - qp.1 * r.0) / den;
            if t >= 0.0 && t < 1.0 && u >= 0.0 && u < 1.0 {
                out.push((i, t, j, u));
            }
        }
    }
    out
}

/// `crossings(src, dst, min_sep)`: ordered by (dst mark, arc length on it, src mark, arc length on it).
pub fn crossings(src: &[M], dst: &[M], min_sep: f64) -> Vec<Crossing> {
    let mut out = Vec::new();
    for (jd, md) in dst.iter().enumerate() {
        if md.points.len() < 2 {
            continue;
        }
        let sd = arclength(&md.points);
        for (js, ms) in src.iter().enumerate() {
            if ms.points.len() < 2 || Arc::ptr_eq(ms, md) {
                continue;
            }
            let ss = arclength(&ms.points);
            for (ip, tp, iq, tq) in seg_hits(&md.points, &ms.points) {
                let (a, b) = (md.points[ip], md.points[ip + 1]);
                let at = (a.0 + tp * (b.0 - a.0), a.1 + tp * (b.1 - a.1));
                out.push(Crossing { at, i_src: js, s_src: ss[iq] + tq * (ss[iq + 1] - ss[iq]), i_dst: jd, s_dst: sd[ip] + tp * (sd[ip + 1] - sd[ip]) });
            }
        }
    }
    out.sort_by(|a, b| a.i_dst.cmp(&b.i_dst).then(a.s_dst.total_cmp(&b.s_dst)).then(a.i_src.cmp(&b.i_src)).then(a.s_src.total_cmp(&b.s_src)));
    if min_sep > 0.0 && !out.is_empty() {
        let mut kept = vec![out[0]];
        for c in &out[1..] {
            let last = kept[kept.len() - 1];
            if c.i_dst != last.i_dst || c.s_dst - last.s_dst >= min_sep {
                kept.push(*c);
            }
        }
        out = kept;
    }
    out
}

/// `cut(mark, intervals, min_piece)`: the pieces left once the arc-length intervals are removed.
pub fn cut(mark: &M, intervals: &[(f64, f64)], min_piece: f64) -> Vec<M> {
    let s = arclength(&mark.points);
    let l = s.last().copied().unwrap_or(0.0);
    let mut iv: Vec<(f64, f64)> = intervals.iter().filter(|(a, b)| b > a).map(|&(a, b)| (pyfloat::max(0.0, a), pyfloat::min(l, b))).collect();
    iv.sort_by(|x, y| x.0.total_cmp(&y.0).then(x.1.total_cmp(&y.1)));
    let mut merged: Vec<[f64; 2]> = Vec::new();
    for (a, b) in iv {
        if let Some(last) = merged.last_mut() {
            if a <= last[1] {
                last[1] = pyfloat::max(last[1], b);
                continue;
            }
        }
        merged.push([a, b]);
    }
    let mut keep = Vec::new();
    let mut x = 0.0;
    for [a, b] in merged {
        if a > x {
            keep.push((x, a));
        }
        x = pyfloat::max(x, b);
    }
    if x < l {
        keep.push((x, l));
    }
    let mut out = Vec::new();
    let has_mid = sget(mark, "mid").is_some();
    for (a, b) in keep {
        if b - a < min_piece && a > 0.0 && b < l {
            continue;
        }
        if b - a <= 1e-9 {
            continue;
        }
        let mut sn = vec![a];
        sn.extend(s.iter().copied().filter(|&v| v > a && v < b));
        sn.push(b);
        let mut m = remap(mark, &sn);
        if has_mid {
            m = with_meta(m, &[("mid_s0", Some(Value::from(mid_s0(mark) + a)))]);
        }
        out.push(Arc::new(m));
    }
    out
}

/// `gap_marks(marks, cuts)`: `cut` per mark index; marks without cuts pass through (the same objects).
pub fn gap_marks(marks: &[M], cuts: &HashMap<usize, Vec<(f64, f64)>>, min_piece: f64) -> Vec<M> {
    let mut out = Vec::new();
    for (i, m) in marks.iter().enumerate() {
        match cuts.get(&i).filter(|c| !c.is_empty()) {
            Some(c) => out.extend(cut(m, c, min_piece)),
            None => out.push(m.clone()),
        }
    }
    out
}

fn pt(p: Pt) -> Value {
    json!([p.0, p.1])
}

fn pair(a: f64, b: f64) -> Value {
    json!([a, b])
}

// ---------------------------------------------------------------------------
// relations_base
// ---------------------------------------------------------------------------

fn cross(src: &[M], dst: &[M], min_sep: f64) -> RelOut {
    let xs = crossings(src, dst, min_sep);
    let events = xs.iter().map(|c| {
        let mut e = ev("cross");
        e.insert("at".into(), pt(c.at));
        e.insert("s".into(), pair(c.s_dst, c.s_dst));
        e.insert("mark".into(), Value::from(c.i_dst));
        e.insert("s_src".into(), pair(c.s_src, c.s_src));
        e
    }).collect();
    RelOut { events, ..Default::default() }
}

fn yield_(src: &[M], dst: &[M], gap: f64, pen: f64, min_sep: f64) -> RelOut {
    let xs = crossings(src, dst, min_sep);
    if xs.is_empty() {
        return RelOut::default();
    }
    let half = pen / 2.0 + gap;
    let mut cuts: HashMap<usize, Vec<(f64, f64)>> = HashMap::new();
    let mut events = Vec::new();
    for c in &xs {
        cuts.entry(c.i_dst).or_default().push((c.s_dst - half, c.s_dst + half));
        let mut e = ev("gap_under");
        e.insert("at".into(), pt(c.at));
        e.insert("s".into(), pair(c.s_dst - half, c.s_dst + half));
        e.insert("mark".into(), Value::from(c.i_dst));
        events.push(e);
    }
    RelOut { dst: Some(gap_marks(dst, &cuts, 1.0)), src: None, events }
}

// ---------------------------------------------------------------------------
// relations_aware: shared geometry
// ---------------------------------------------------------------------------

const OUTCOMES: [&str; 5] = ["cross", "gap_over", "gap_under", "stop", "sympathy"];
const STEP: f64 = 0.25;
const FINE: f64 = 0.5;
const JOIN_TOL: f64 = 0.75;

/// `np.maximum(a, b)`.
fn npmax(a: f64, b: f64) -> f64 {
    if a >= b || a.is_nan() { a } else { b }
}

fn diff(s: &[f64]) -> Vec<f64> {
    s.windows(2).map(|w| w[1] - w[0]).collect()
}

/// `max(float(np.median(np.diff(s))), 1e-6)`.
fn med_step(s: &[f64]) -> f64 {
    pyfloat::max(median(&diff(s)), 1e-6)
}

fn npmax_of(v: &[f64]) -> f64 {
    v.iter().copied().fold(f64::NEG_INFINITY, |a, b| if b > a || b.is_nan() { b } else { a })
}

/// `_frame(p)`: unit tangents and left normals.
pub fn frame(p: &[Pt]) -> (Vec<Pt>, Vec<Pt>) {
    let n = p.len();
    let d: Vec<Pt> = if n > 1 {
        let gx = gradient(&p.iter().map(|q| q.0).collect::<Vec<_>>());
        let gy = gradient(&p.iter().map(|q| q.1).collect::<Vec<_>>());
        gx.into_iter().zip(gy).collect()
    } else {
        vec![(0.0, 0.0); n]
    };
    let t: Vec<Pt> = d.iter().map(|&(x, y)| {
        let nn = npmax((x * x + y * y).sqrt(), 1e-9);
        (x / nn, y / nn)
    }).collect();
    let nr = t.iter().map(|&(x, y)| (-y, x)).collect();
    (t, nr)
}

fn col(p: &[Pt], c: usize) -> Vec<f64> {
    p.iter().map(|q| if c == 0 { q.0 } else { q.1 }).collect()
}

fn zip2(a: Vec<f64>, b: Vec<f64>) -> Vec<Pt> {
    a.into_iter().zip(b).collect()
}

/// `_lateral(p, s, sigma)`: the line's own wiggle.
fn lateral(p: &[Pt], s: &[f64], sigma: f64) -> Vec<Pt> {
    if p.len() < 4 {
        return vec![(0.0, 0.0); p.len()];
    }
    let stp = med_step(s);
    let sx = gaussian_filter1d(&col(p, 0), sigma / stp, Mode::Nearest);
    let sy = gaussian_filter1d(&col(p, 1), sigma / stp, Mode::Nearest);
    p.iter().zip(sx.into_iter().zip(sy)).map(|(q, (a, b))| (q.0 - a, q.1 - b)).collect()
}

/// `_fine(m, step)`: resampled when coarser than step (else the same mark).
fn fine(m: &M, step: f64) -> M {
    if m.points.len() < 2 {
        return m.clone();
    }
    let s = arclength(&m.points);
    if s[s.len() - 1] > 3.0 * step && npmax_of(&diff(&s)) > step * 1.01 {
        return Arc::new(resampled(m, step));
    }
    m.clone()
}

fn ends(marks: &[M]) -> Vec<Pt> {
    marks.iter().filter(|m| m.points.len() >= 2).flat_map(|m| [m.points[0], m.points[m.points.len() - 1]]).collect()
}

/// `_join_mask(m, other_ends, reach)`.
fn join_mask(p: &[Pt], other: &[Pt], reach: f64) -> Vec<bool> {
    let mut out = vec![false; p.len()];
    if other.is_empty() || p.len() < 2 {
        return out;
    }
    let s = arclength(p);
    let l = s[s.len() - 1];
    for (e, start) in [(p[0], true), (p[p.len() - 1], false)] {
        let dmin = other.iter().map(|o| ((o.0 - e.0) * (o.0 - e.0) + (o.1 - e.1) * (o.1 - e.1)).sqrt())
            .fold(f64::INFINITY, |a, b| if b < a || b.is_nan() { b } else { a });
        if dmin < JOIN_TOL {
            for (k, &sv) in s.iter().enumerate() {
                if (start && sv <= reach) || (!start && sv >= l - reach) {
                    out[k] = true;
                }
            }
        }
    }
    out
}

/// A grid over points for cKDTree's two queries this file needs.
pub struct Grid {
    pts: Vec<Pt>,
    cell: f64,
    lo: Pt,
    cells: HashMap<(i64, i64), Vec<usize>>,
    /// each point's position in cKDTree's `tree.indices`: `query`'s tie order (identical points always
    /// share a leaf, whose points it visits in that order, keeping the first at a strict `<`)
    rank: Vec<usize>,
}

impl Grid {
    pub fn new(pts: Vec<Pt>, cell: f64) -> Grid {
        let cell = cell.max(1e-3);
        let mut lo = (f64::INFINITY, f64::INFINITY);
        for p in &pts {
            lo = (lo.0.min(p.0), lo.1.min(p.1));
        }
        let mut cells: HashMap<(i64, i64), Vec<usize>> = HashMap::new();
        for (i, p) in pts.iter().enumerate() {
            cells.entry((((p.0 - lo.0) / cell).floor() as i64, ((p.1 - lo.1) / cell).floor() as i64)).or_default().push(i);
        }
        let mut rank = vec![0usize; pts.len()];
        for (k, &i) in super::kdtree::KdOrder::new(pts.clone()).idx.iter().enumerate() {
            rank[i] = k;
        }
        Grid { pts, cell, lo, cells, rank }
    }

    fn d2(&self, q: Pt, i: usize) -> f64 {
        let p = self.pts[i];
        let (dx, dy) = (q.0 - p.0, q.1 - p.1);
        dy.mul_add(dy, dx * dx)
    }

    fn visit(&self, q: Pt, r: f64, mut f: impl FnMut(usize)) {
        let c = self.cell;
        let (x0, x1) = ((((q.0 - r) - self.lo.0) / c).floor() as i64 - 1, (((q.0 + r) - self.lo.0) / c).floor() as i64 + 1);
        let (y0, y1) = ((((q.1 - r) - self.lo.1) / c).floor() as i64 - 1, (((q.1 + r) - self.lo.1) / c).floor() as i64 + 1);
        if (x1 - x0 + 1) * (y1 - y0 + 1) > 4 * self.cells.len() as i64 + 16 {
            for v in self.cells.values() {
                for &i in v {
                    f(i);
                }
            }
            return;
        }
        for ix in x0..=x1 {
            for iy in y0..=y1 {
                if let Some(v) = self.cells.get(&(ix, iy)) {
                    for &i in v {
                        f(i);
                    }
                }
            }
        }
    }

    /// `tree.query(q, distance_upper_bound=ub)`: (distance, index), or (inf, n) beyond the bound.
    pub fn nearest(&self, q: Pt, ub: f64) -> (f64, usize) {
        let mut best = (f64::INFINITY, self.pts.len());
        self.visit(q, ub, |i| {
            let d = self.d2(q, i).sqrt();
            if d < best.0 || (d == best.0 && best.1 < self.pts.len() && self.rank[i] < self.rank[best.1]) {
                best = (d, i);
            }
        });
        if best.0 < ub { best } else { (f64::INFINITY, self.pts.len()) }
    }

    /// `tree.query_ball_point(qs, r)` of a 2-D array: each list sorted by index.
    pub fn ball(&self, q: Pt, r: f64) -> Vec<usize> {
        let rr = r * r;
        let mut out = Vec::new();
        self.visit(q, r, |i| {
            if self.d2(q, i) <= rr {
                out.push(i);
            }
        });
        out.sort_unstable();
        out
    }
}

/// `Pool`: the hearing side resampled.
struct Pool {
    pts: Vec<Pt>,
    mark: Vec<usize>,
    s: Vec<f64>,
    tan: Vec<Pt>,
    nrm: Vec<Pt>,
    lat: Vec<Pt>,
    tree: Option<Grid>,
    step: f64,
}

/// `_pool(marks, other_ends, join, sigma, step)`.
fn pool(marks: &[M], other: &[Pt], join: f64, sigma: f64, step: f64, cell: f64) -> Pool {
    let mut pl = Pool { pts: vec![], mark: vec![], s: vec![], tan: vec![], nrm: vec![], lat: vec![], tree: None, step };
    for (i, m) in marks.iter().enumerate() {
        if m.points.len() < 2 || length(&m.points) <= 0.0 {
            continue;
        }
        let r = if length(&m.points) > 3.0 * step { resampled(m, step) } else { (**m).clone() };
        let p = &r.points;
        let s = arclength(p);
        let (t, n) = frame(p);
        let keep = join_mask(p, other, join);
        let lat = lateral(p, &s, sigma);
        for k in 0..p.len() {
            if keep[k] {
                continue;
            }
            pl.pts.push(p[k]);
            pl.mark.push(i);
            pl.s.push(s[k]);
            pl.tan.push(t[k]);
            pl.nrm.push(n[k]);
            pl.lat.push(lat[k]);
        }
    }
    if !pl.pts.is_empty() {
        pl.tree = Some(Grid::new(pl.pts.clone(), cell));
    }
    pl
}

/// `_runs(mask)`: [a, b) runs where mask is True.
fn runs(mask: &[bool]) -> Vec<(usize, usize)> {
    let mut out = Vec::new();
    let mut i = 0;
    while i < mask.len() {
        if mask[i] {
            let a = i;
            while i < mask.len() && mask[i] {
                i += 1;
            }
            out.push((a, i));
        } else {
            i += 1;
        }
    }
    out
}

/// `_clip(p, frame)`.
fn clip_frame(p: Pt, fr: [f64; 2]) -> Pt {
    let c = |v: f64, lo: f64, hi: f64| if v < lo { lo } else if v > hi { hi } else { v };
    (c(p.0, 0.5, fr[0] - 0.5), c(p.1, 0.5, fr[1] - 0.5))
}

/// `_moved(m, disp_vec, frame)`.
fn moved(m: &Mark, disp: &[Pt], fr: [f64; 2]) -> M {
    let mut out = m.clone();
    out.points = m.points.iter().zip(disp).map(|(p, d)| clip_frame((p.0 + d.0, p.1 + d.1), fr)).collect();
    Arc::new(out)
}

/// `_pieces(marks, min_piece)`.
fn pieces(marks: Vec<M>, min_piece: f64) -> Vec<M> {
    marks.into_iter().filter(|m| m.points.len() >= 2 && length(&m.points) >= min_piece).collect()
}

fn who_bends(rctx: &RCtx, src: &[M], dst: &[M], bends: &str) -> &'static str {
    match bends {
        "dst" => "dst",
        "src" => "src",
        "later" => match (rctx.ground.index(rctx.src), rctx.ground.index(rctx.dst)) {
            (Some(a), Some(b)) => if a > b { "src" } else { "dst" },
            _ => "dst",
        },
        _ => {
            let ls = pyfloat::sum(src.iter().map(|m| length(&m.points)));
            let ld = pyfloat::sum(dst.iter().map(|m| length(&m.points)));
            if ls < ld { "src" } else { "dst" }
        }
    }
}

fn dgemv_n2(rows: &[Pt], v: Pt) -> Vec<f64> {
    let flat: Vec<f64> = rows.iter().flat_map(|p| [p.0, p.1]).collect();
    super::accel::matvec(&flat, rows.len(), 2, &[v.0, v.1])
}

fn dot2(a: Pt, b: Pt) -> f64 {
    super::accel::dot(&[a.0, a.1], &[b.0, b.1])
}

// ---------------------------------------------------------------------------
// sympathy
// ---------------------------------------------------------------------------

/// `sympathy_disp(m, H, reach, excl)`.
fn sympathy_disp(p: &[Pt], h: &Pool, reach: f64, excl: Option<&[bool]>) -> Vec<f64> {
    let mut disp = vec![0.0; p.len()];
    let Some(tree) = &h.tree else { return disp };
    if p.len() < 6 {
        return disp;
    }
    let (t, n) = frame(p);
    for k in 0..p.len() {
        if !tree.nearest(p[k], reach).0.is_finite() || excl.is_some_and(|e| e[k]) {
            continue;
        }
        let js = tree.ball(p[k], reach);
        if js.is_empty() {
            continue;
        }
        let rel: Vec<Pt> = js.iter().map(|&j| (h.pts[j].0 - p[k].0, h.pts[j].1 - p[k].1)).collect();
        let along: Vec<f64> = dgemv_n2(&rel, t[k]).into_iter().map(f64::abs).collect();
        let mut jj = 0;
        for (i, &a) in along.iter().enumerate() {
            if a < along[jj] {
                jj = i;
            }
        }
        if along[jj] > 2.0 * h.step {
            continue;
        }
        let j = js[jj];
        let across = dot2(rel[jj], n[k]).abs();
        let w = 0.5 * (1.0 + pyfloat::cos(std::f64::consts::PI * pyfloat::min(across / reach, 1.0)));
        disp[k] = w * dot2(h.lat[j], n[k]);
    }
    disp
}

fn sympathy(rctx: &RCtx, src: &[M], dst: &[M], p: &Map<String, Value>) -> Result<RelOut, String> {
    let (reach, gain, sigma, smooth, join) = (fp(p, "reach"), fp(p, "gain"), fp(p, "sigma"), fp(p, "smooth"), fp(p, "join"));
    let who = who_bends(rctx, src, dst, sp(p, "bends"));
    let (bend, hear) = if who == "dst" { (dst, src) } else { (src, dst) };
    if bend.is_empty() || hear.is_empty() {
        return Ok(RelOut::default());
    }
    let h = pool(hear, &ends(bend), join, sigma, STEP, reach);
    if h.tree.is_none() {
        return Ok(RelOut::default());
    }
    let hear_ends = ends(hear);
    let mut out = Vec::new();
    let mut events = Vec::new();
    for (i, m0) in bend.iter().enumerate() {
        let m = fine(m0, FINE);
        if m.points.len() < 6 {
            out.push(m0.clone());
            continue;
        }
        let excl = join_mask(&m.points, &hear_ends, join);
        let disp = sympathy_disp(&m.points, &h, reach, Some(&excl));
        if !disp.iter().any(|&d| d != 0.0) {
            out.push(m0.clone());
            continue;
        }
        let s = arclength(&m.points);
        let stp = med_step(&s);
        let disp: Vec<f64> = gaussian_filter1d(&disp, smooth / stp, Mode::Nearest).into_iter().map(|d| d * gain).collect();
        if npmax_of(&disp.iter().map(|d| d.abs()).collect::<Vec<_>>()) < 0.02 {
            out.push(m0.clone());
            continue;
        }
        let (_, nrm) = frame(&m.points);
        let dv: Vec<Pt> = disp.iter().zip(&nrm).map(|(d, n)| (d * n.0, d * n.1)).collect();
        let mv = moved(&m, &dv, rctx.frame);
        for (a, b) in runs(&disp.iter().map(|d| d.abs() > 0.03).collect::<Vec<_>>()) {
            if s[b - 1] - s[a] < 0.5 {
                continue;
            }
            let mid = (a + b) / 2;
            let mut e = ev("sympathy");
            e.insert("at".into(), pt(m.points[mid]));
            e.insert("bends".into(), Value::from(who));
            e.insert("peak_mm".into(), Value::from(pyfloat::round_ndigits(npmax_of(&disp[a..b].iter().map(|d| d.abs()).collect::<Vec<_>>()), 3)));
            if who == "dst" {
                e.insert("s".into(), pair(s[a], s[b - 1]));
                e.insert("mark".into(), Value::from(i));
            } else {
                e.insert("s_src".into(), pair(s[a], s[b - 1]));
                e.insert("mark_src".into(), Value::from(i));
            }
            events.push(e);
        }
        out.push(mv);
    }
    if events.is_empty() {
        return Ok(RelOut::default());
    }
    Ok(if who == "dst" { RelOut { dst: Some(out), src: None, events } } else { RelOut { dst: None, src: Some(out), events } })
}

// ---------------------------------------------------------------------------
// crossing
// ---------------------------------------------------------------------------

/// `_draw(weights, u)`.
fn draw(weights: &[(&'static str, f64)], u: f64) -> &'static str {
    let keys: Vec<(&str, f64)> = OUTCOMES.iter().filter_map(|k| weights.iter().find(|(a, _)| a == k).filter(|(_, w)| *w > 0.0).map(|(a, w)| (*a, *w)))
        .collect();
    if keys.is_empty() {
        return "cross";
    }
    let tot = sum(&keys.iter().map(|k| k.1).collect::<Vec<_>>());
    let mut c = Vec::with_capacity(keys.len());
    let mut acc = 0.0;
    for k in &keys {
        acc += k.1 / tot;
        c.push(acc);
    }
    let i = c.partition_point(|&v| v <= u);
    keys[i.min(keys.len() - 1)].0
}

fn interp_vec(sq: &[f64], s: &[f64], v: &[Pt]) -> Vec<Pt> {
    zip2(interp(sq, s, &col(v, 0)), interp(sq, s, &col(v, 1)))
}

/// `_bend(c, ms, s0, td, nrm, reach, lean_mm)`.
fn bend(c: &Crossing, ms: &Mark, s0: &[f64], td: &[Pt], nrm: &[Pt], reach: f64, lean_mm: f64) -> Vec<Pt> {
    let ss = arclength(&ms.points);
    let (ts, _) = frame(&ms.points);
    let tv = interp_vec(&[c.s_src], &ss, &ts)[0];
    let tn = pyfloat::max(super::accel::norm(&[tv.0, tv.1]), 1e-9);
    let tv = (tv.0 / tn, tv.1 / tn);
    let t0 = interp_vec(&[c.s_dst], s0, td)[0];
    let t0n = pyfloat::max(super::accel::norm(&[t0.0, t0.1]), 1e-9);
    let cos = dot2(tv, (t0.0 / t0n, t0.1 / t0n));
    let w: Vec<f64> = s0.iter().map(|&s| if (s - c.s_dst).abs() < reach {
        0.5 * (1.0 + pyfloat::cos(std::f64::consts::PI * (s - c.s_dst) / reach))
    } else {
        0.0
    }).collect();
    let lat = lateral(&ms.points, &ss, 3.0);
    let l = ss[ss.len() - 1];
    let q: Vec<f64> = s0.iter().map(|&s| {
        let v = c.s_src + (s - c.s_dst) * cos;
        if v < 0.0 { 0.0 } else if v > l { l } else { v }
    }).collect();
    let lv = interp_vec(&q, &ss, &lat);
    lv.iter().zip(nrm).zip(&w).map(|((lv, n), &w)| {
        let tw = lv.0 * n.0 + lv.1 * n.1;
        (w * (lean_mm * tv.0 + tw * n.0), w * (lean_mm * tv.1 + tw * n.1))
    }).collect()
}

/// `_room(cuts, keep, s, h, min_dash)`.
fn room(cuts: &[(f64, f64)], keep: [f64; 2], s: f64, h: f64, min_dash: f64) -> bool {
    let [lo, hi] = keep;
    if s - h - lo < min_dash || hi - (s + h) < min_dash {
        return false;
    }
    cuts.iter().all(|&(a, b)| s + h + min_dash <= a || s - h - min_dash >= b)
}

fn crossing(rctx: &RCtx, src: &[M], dst: &[M], p: &Map<String, Value>) -> Result<RelOut, String> {
    let xs = crossings(src, dst, fp(p, "min_sep"));
    if xs.is_empty() {
        return Ok(RelOut::default());
    }
    let weights: Vec<(&'static str, f64)> = match p.get("weights").and_then(Value::as_object) {
        Some(w) => OUTCOMES.iter().map(|k| (*k, w.get(*k).and_then(Value::as_f64).unwrap_or(0.0))).collect(),
        None => vec![("gap_under", fp(p, "w_gap_under")), ("gap_over", fp(p, "w_gap_over")), ("cross", fp(p, "w_cross")),
                     ("stop", fp(p, "w_stop")), ("sympathy", fp(p, "w_sympathy"))],
    };
    let (streak, gap, pen, jitter) = (fp(p, "streak"), fp(p, "gap"), fp(p, "pen"), fp(p, "jitter"));
    let (stop_max, min_left, reach, lean) = (fp(p, "stop_max"), fp(p, "min_left"), fp(p, "reach"), fp(p, "lean"));
    let (min_piece, min_dash, tangle) = (fp(p, "min_piece"), fp(p, "min_dash"), fp(p, "tangle"));
    let marks_pen = p.get("pen_from").and_then(Value::as_str) == Some("marks");
    let mut left = rctx.remaining();
    let over_pen = |c: &Crossing, under: bool| -> f64 {
        if !marks_pen {
            return pen;
        }
        let m = if under { &src[c.i_src] } else { &dst[c.i_dst] };
        match sget(m, "pen_mm").and_then(Value::as_f64) {
            Some(v) if v > 0.0 => v,
            _ => pen,
        }
    };
    let mut on_dst: HashMap<usize, Vec<f64>> = HashMap::new();
    let mut on_src: HashMap<usize, Vec<f64>> = HashMap::new();
    for c in &xs {
        on_dst.entry(c.i_dst).or_default().push(c.s_dst);
        on_src.entry(c.i_src).or_default().push(c.s_src);
    }
    for v in on_dst.values_mut().chain(on_src.values_mut()) {
        v.sort_by(f64::total_cmp);
    }
    let ld: Vec<f64> = dst.iter().map(|m| length(&m.points)).collect();
    let ls: Vec<f64> = src.iter().map(|m| length(&m.points)).collect();
    let mut keep_d: HashMap<usize, [f64; 2]> = on_dst.keys().map(|&i| (i, [0.0, ld[i]])).collect();
    let mut keep_s: HashMap<usize, [f64; 2]> = on_src.keys().map(|&i| (i, [0.0, ls[i]])).collect();
    let mut cuts_d: HashMap<usize, Vec<(f64, f64)>> = HashMap::new();
    let mut cuts_s: HashMap<usize, Vec<(f64, f64)>> = HashMap::new();
    let mut bends: Vec<(usize, Crossing, f64)> = Vec::new();
    let mut rng = rctx.rng(&[Tag::Str("crossing")]);
    let mut events = Vec::new();
    let mut prev: Option<&'static str> = None;
    let mut last: Option<Crossing> = None;
    for c in &xs {
        if let Some(l) = last {
            if tangle > 0.0 && c.i_dst == l.i_dst && c.i_src == l.i_src && c.s_dst - l.s_dst < tangle {
                last = Some(*c);
                let mut e = ev("cross");
                e.insert("at".into(), pt(c.at));
                e.insert("mark".into(), Value::from(c.i_dst));
                e.insert("mark_src".into(), Value::from(c.i_src));
                e.insert("s".into(), pair(c.s_dst, c.s_dst));
                e.insert("s_src".into(), pair(c.s_src, c.s_src));
                e.insert("tangle".into(), Value::Bool(true));
                events.push(e);
                continue;
            }
        }
        last = Some(*c);
        let (u_streak, u_pick, u_size) = (rng.random(), rng.random(), rng.random());
        let mut elig: Vec<(&'static str, f64)> = weights.clone();
        let set = |e: &mut Vec<(&'static str, f64)>, k: &'static str, v: f64| {
            if let Some(x) = e.iter_mut().find(|(a, _)| *a == k) { x.1 = v } else { e.push((k, v)) }
        };
        // stop options: (tail, who, i, interval, side), sorted by (tail, who)
        let mut opts: Vec<(f64, &'static str, usize, (f64, f64), bool)> = Vec::new();
        for (who, i, s, lst, kp) in [("dst", c.i_dst, c.s_dst, &on_dst[&c.i_dst], keep_d[&c.i_dst]), ("src", c.i_src, c.s_src, &on_src[&c.i_src], keep_s[&c.i_src])] {
            let [lo, hi] = kp;
            if s == lst[0] && s - lo <= stop_max && hi - s >= min_left {
                opts.push((s - lo, who, i, (lo - 1.0, s), true));
            }
            if s == lst[lst.len() - 1] && hi - s <= stop_max && s - lo >= min_left {
                opts.push((hi - s, who, i, (s, hi + 1.0), false));
            }
        }
        opts.sort_by(|a, b| a.0.total_cmp(&b.0).then(a.1.cmp(b.1)));
        if opts.is_empty() {
            set(&mut elig, "stop", 0.0);
        }
        let h = pen * (0.5 + gap) * (1.0 + jitter * (2.0 * u_size - 1.0));
        let (mut h_u, mut h_o) = (h, h);
        if marks_pen {
            h_u = over_pen(c, true) * (0.5 + gap) * (1.0 + jitter * (2.0 * u_size - 1.0));
            h_o = over_pen(c, false) * (0.5 + gap) * (1.0 + jitter * (2.0 * u_size - 1.0));
        }
        if !room(cuts_d.get(&c.i_dst).map(Vec::as_slice).unwrap_or(&[]), keep_d[&c.i_dst], c.s_dst, h_u, min_dash) {
            set(&mut elig, "gap_under", 0.0);
        }
        if !room(cuts_s.get(&c.i_src).map(Vec::as_slice).unwrap_or(&[]), keep_s[&c.i_src], c.s_src, h_o, min_dash) {
            set(&mut elig, "gap_over", 0.0);
        }
        if left.is_some_and(|l| l <= 0) {
            elig = vec![("cross", 1.0)];
        }
        let near = on_dst[&c.i_dst].iter().any(|&s| s != c.s_dst && (s - c.s_dst).abs() < reach);
        if near || c.s_dst < reach * 0.5 || ld[c.i_dst] - c.s_dst < reach * 0.5 {
            set(&mut elig, "sympathy", 0.0);
        }
        let get = |e: &[(&str, f64)], k: &str| e.iter().find(|(a, _)| *a == k).map(|x| x.1).unwrap_or(0.0);
        let repeat = prev.is_some() && u_streak < streak && get(&elig, prev.unwrap()) > 0.0;
        let out = if repeat { prev.unwrap() } else { draw(&elig, u_pick) };
        let mut e = ev(out);
        e.insert("at".into(), pt(c.at));
        e.insert("mark".into(), Value::from(c.i_dst));
        e.insert("mark_src".into(), Value::from(c.i_src));
        e.insert("streak".into(), Value::Bool(repeat));
        if let Some(l) = left.as_mut() {
            if out != "cross" {
                *l -= 1;
            }
        }
        match out {
            "gap_under" => {
                cuts_d.entry(c.i_dst).or_default().push((c.s_dst - h_u, c.s_dst + h_u));
                e.insert("s".into(), pair(c.s_dst - h_u, c.s_dst + h_u));
                e.insert("s_src".into(), pair(c.s_src, c.s_src));
                e.insert("gap_mm".into(), Value::from(pyfloat::round_ndigits(2.0 * h_u, 3)));
            }
            "gap_over" => {
                cuts_s.entry(c.i_src).or_default().push((c.s_src - h_o, c.s_src + h_o));
                e.insert("s".into(), pair(c.s_dst, c.s_dst));
                e.insert("s_src".into(), pair(c.s_src - h_o, c.s_src + h_o));
                e.insert("gap_mm".into(), Value::from(pyfloat::round_ndigits(2.0 * h_o, 3)));
            }
            "stop" => {
                let (tail, who, i, iv, start) = opts[0];
                (if who == "dst" { &mut cuts_d } else { &mut cuts_s }).entry(i).or_default().push(iv);
                let kp = (if who == "dst" { &mut keep_d } else { &mut keep_s }).get_mut(&i).unwrap();
                if start {
                    kp[0] = iv.1;
                } else {
                    kp[1] = iv.0;
                }
                e.insert("s".into(), pair(c.s_dst, c.s_dst));
                e.insert("s_src".into(), pair(c.s_src, c.s_src));
                e.insert("who".into(), Value::from(who));
                e.insert("tail_mm".into(), Value::from(pyfloat::round_ndigits(tail, 2)));
            }
            "sympathy" => {
                let lean_mm = pyfloat::round_ndigits(lean * (0.75 + 0.5 * u_size), 3);
                bends.push((c.i_dst, *c, lean_mm));
                e.insert("s".into(), pair(c.s_dst - reach, c.s_dst + reach));
                e.insert("s_src".into(), pair(c.s_src, c.s_src));
                e.insert("lean_mm".into(), Value::from(lean_mm));
            }
            _ => {
                e.insert("s".into(), pair(c.s_dst, c.s_dst));
                e.insert("s_src".into(), pair(c.s_src, c.s_src));
            }
        }
        events.push(e);
        prev = Some(out);
    }
    let mut new_dst: Vec<Vec<M>> = dst.iter().map(|m| vec![m.clone()]).collect();
    let mut touched: Vec<usize> = cuts_d.keys().copied().chain(bends.iter().map(|b| b.0)).collect();
    touched.sort_unstable();
    touched.dedup();
    for i in touched {
        let m0 = &dst[i];
        let my_bends: Vec<&(usize, Crossing, f64)> = bends.iter().filter(|b| b.0 == i).collect();
        let (m, ivs): (M, Vec<(f64, f64)>) = if !my_bends.is_empty() {
            let m = fine(m0, FINE);
            let s0 = arclength(&m.points);
            let (td, nrm) = frame(&m.points);
            let mut disp = vec![(0.0, 0.0); m.points.len()];
            for (_, c, lean_mm) in my_bends {
                for (d, b) in disp.iter_mut().zip(bend(c, &src[c.i_src], &s0, &td, &nrm, reach, *lean_mm)) {
                    *d = (d.0 + b.0, d.1 + b.1);
                }
            }
            let mv = moved(&m, &disp, rctx.frame);
            let s1 = arclength(&mv.points);
            let ivs = cuts_d.get(&i).map(|v| v.iter().map(|&(a, b)| (interp(&[a], &s0, &s1)[0], interp(&[b], &s0, &s1)[0])).collect()).unwrap_or_default();
            (mv, ivs)
        } else {
            (m0.clone(), cuts_d[&i].clone())
        };
        new_dst[i] = if ivs.is_empty() { vec![m] } else { pieces(cut(&m, &ivs, min_piece), min_piece) };
    }
    let flat_d: Vec<M> = new_dst.into_iter().flatten().collect();
    let out_src = if cuts_s.is_empty() {
        None
    } else {
        let mut v = Vec::new();
        for (i, m) in src.iter().enumerate() {
            match cuts_s.get(&i).filter(|c| !c.is_empty()) {
                Some(c) => v.extend(pieces(cut(m, c, min_piece), min_piece)),
                None => v.push(m.clone()),
            }
        }
        Some(v)
    };
    Ok(RelOut { dst: Some(flat_d), src: out_src, events })
}

// ---------------------------------------------------------------------------
// relations_aware_more
// ---------------------------------------------------------------------------

fn smoothstep(x: f64) -> f64 {
    let x = if x < 0.0 { 0.0 } else if x > 1.0 { 1.0 } else { x };
    x * x * (3.0 - 2.0 * x)
}

/// `_envelope(near, s, before, after)`.
fn envelope(near: &[f64], s: &[f64], before: f64, after: f64) -> Vec<f64> {
    let n = near.len();
    let mut fw = near.to_vec();
    let mut bw = near.to_vec();
    for k in 1..n {
        let ds = s[k] - s[k - 1];
        let dec = if after > 0.0 { (-ds / after).exp() } else { 0.0 };
        fw[k] = pyfloat::max(fw[k], fw[k - 1] * dec);
    }
    for k in (0..n.saturating_sub(1)).rev() {
        let ds = s[k + 1] - s[k];
        let dec = if before > 0.0 { (-ds / before).exp() } else { 0.0 };
        bw[k] = pyfloat::max(bw[k], bw[k + 1] * dec);
    }
    fw.into_iter().zip(bw).map(|(a, b)| npmax(a, b)).collect()
}

/// `np.std(x)`.
fn std(x: &[f64]) -> f64 {
    let n = x.len() as f64;
    let m = sum(x) / n;
    let d: Vec<f64> = x.iter().map(|v| (v - m) * (v - m)).collect();
    (sum(&d) / n).sqrt()
}

/// `tremor(rng, s, wave)`.
fn tremor(rng: &mut super::nprandom::Rng, s: &[f64], wave: f64) -> Vec<f64> {
    let n = s.len();
    if n < 3 {
        return vec![0.0; n];
    }
    let stp = med_step(s);
    let z: Vec<f64> = (0..n).map(|_| rng.standard_normal()).collect();
    let drift = gaussian_filter1d(&z, 2.0 * wave / stp, Mode::Wrap);
    let sd = pyfloat::max(std(&drift), 1e-9);
    let drift: Vec<f64> = drift.iter().map(|d| d / sd * 1.2).collect();
    let z: Vec<f64> = (0..n).map(|_| rng.standard_normal()).collect();
    let size = gaussian_filter1d(&z, 3.0 * wave / stp, Mode::Wrap);
    let mx = pyfloat::max(npmax_of(&size.iter().map(|v| v.abs()).collect::<Vec<_>>()), 1e-9);
    let size: Vec<f64> = size.iter().map(|v| 0.75 + 0.25 * v / mx).collect();
    let ph = rng.random() * 2.0 * std::f64::consts::PI;
    s.iter().zip(drift).zip(size).map(|((&sv, d), z)| pyfloat::sin(2.0 * std::f64::consts::PI * sv / wave + ph + d) * z).collect()
}

/// `np.gradient(f, s)` (edge order 1) with a coordinate array.
fn gradient_x(f: &[f64], s: &[f64]) -> Vec<f64> {
    let n = f.len();
    let dx = diff(s);
    let mut g = vec![0.0; n];
    if dx.iter().all(|&d| d == dx[0]) {
        let h = dx[0];
        for i in 1..n - 1 {
            g[i] = (f[i + 1] - f[i - 1]) / (2.0 * h);
        }
    } else {
        for i in 1..n - 1 {
            let (d1, d2) = (dx[i - 1], dx[i]);
            let a = -d2 / (d1 * (d1 + d2));
            let b = (d2 - d1) / (d1 * d2);
            let c = d1 / (d2 * (d1 + d2));
            g[i] = a * f[i - 1] + b * f[i] + c * f[i + 1];
        }
    }
    g[0] = (f[1] - f[0]) / dx[0];
    g[n - 1] = (f[n - 1] - f[n - 2]) / dx[n - 2];
    g
}

fn clip01(v: f64) -> f64 {
    if v < 0.0 { 0.0 } else if v > 1.0 { 1.0 } else { v }
}

fn hesitate(rctx: &RCtx, src: &[M], dst: &[M], p: &Map<String, Value>) -> Result<RelOut, String> {
    let (reach, amp, wave, before, after, join) = (fp(p, "reach"), fp(p, "amp"), fp(p, "wave"), fp(p, "before"), fp(p, "after"), fp(p, "join"));
    let h = pool(src, &ends(dst), join, 3.0, STEP, reach);
    let Some(tree) = &h.tree else { return Ok(RelOut::default()) };
    if amp <= 0.0 {
        return Ok(RelOut::default());
    }
    let src_ends = ends(src);
    let mut out = Vec::new();
    let mut events = Vec::new();
    let mut any = false;
    for (i, m0) in dst.iter().enumerate() {
        if m0.points.len() < 4 {
            out.push(m0.clone());
            continue;
        }
        let m = fine(m0, pyfloat::min(0.5, wave / 5.0));
        let pts = &m.points;
        let s = arclength(pts);
        let dd: Vec<f64> = pts.iter().map(|&q| {
            let d = tree.nearest(q, reach).0;
            if d.is_finite() { d } else { reach }
        }).collect();
        let stp = med_step(&s);
        let g = gradient_x(&gaussian_filter1d(&dd, 0.5 / stp, Mode::Nearest), &s);
        let closing: Vec<f64> = g.iter().map(|v| clip01(-v)).collect();
        let closing = gaussian_filter1d(&closing, 1.0 / stp, Mode::Nearest);
        let jm = join_mask(pts, &src_ends, join);
        let near: Vec<f64> = dd.iter().zip(&closing).zip(&jm).map(|((d, c), j)| {
            if *j {
                0.0
            } else {
                let a = clip01(1.0 - d / reach);
                pyfloat::pow(a, 1.5) * clip01(c * 2.0)
            }
        }).collect();
        if npmax_of(&near) <= 0.0 {
            out.push(m0.clone());
            continue;
        }
        let env = envelope(&near, &s, before, after);
        let env: Vec<f64> = env.iter().map(|e| clip01((e - 0.03) / 0.97)).collect();
        let env = gaussian_filter1d(&env, 0.5 / stp, Mode::Nearest);
        let mut rng = rctx.rng(&[Tag::Str("hesitate"), Tag::Int(i as u64)]);
        let tr = tremor(&mut rng, &s, wave);
        let disp: Vec<f64> = env.iter().zip(&tr).map(|(e, t)| amp * e * t).collect();
        let disp = gaussian_filter1d(&disp, wave / 8.0 / stp, Mode::Nearest);
        let (_, nrm) = frame(pts);
        let dv: Vec<Pt> = disp.iter().zip(&nrm).map(|(d, n)| (d * n.0, d * n.1)).collect();
        out.push(moved(&m, &dv, rctx.frame));
        any = true;
        for (a, b) in runs(&env.iter().map(|e| *e > 0.25).collect::<Vec<_>>()) {
            if s[b - 1] - s[a] < 1.0 {
                continue;
            }
            let mut k = a;
            for j in a..b {
                if env[j] > env[k] {
                    k = j;
                }
            }
            let mut e = ev("hesitate");
            e.insert("at".into(), pt(pts[k]));
            e.insert("s".into(), pair(s[a], s[b - 1]));
            e.insert("mark".into(), Value::from(i));
            e.insert("peak_mm".into(), Value::from(pyfloat::round_ndigits(npmax_of(&disp[a..b].iter().map(|d| d.abs()).collect::<Vec<_>>()), 3)));
            events.push(e);
        }
    }
    Ok(if any { RelOut { dst: Some(out), src: None, events } } else { RelOut::default() })
}

fn accompany(rctx: &RCtx, src: &[M], dst: &[M], p: &Map<String, Value>) -> Result<RelOut, String> {
    let (reach, angle, hold, hold_var, ease, chance, join) = (fp(p, "reach"), fp(p, "angle"), fp(p, "hold"), fp(p, "hold_var"), fp(p, "ease"),
                                                              fp(p, "chance"), fp(p, "join"));
    let h = pool(src, &ends(dst), join, 3.0, STEP, reach);
    let Some(tree) = &h.tree else { return Ok(RelOut::default()) };
    let src_ends = ends(src);
    let cosmax = pyfloat::cos(pyfloat::radians(angle));
    let mut out = Vec::new();
    let mut events = Vec::new();
    let mut any = false;
    let mut rng = rctx.rng(&[Tag::Str("accompany")]);
    for (i, m0) in dst.iter().enumerate() {
        if m0.points.len() < 6 || length(&m0.points) < 2.0 * ease + 2.0 {
            out.push(m0.clone());
            continue;
        }
        let m = fine(m0, FINE);
        let pts = &m.points;
        let s = arclength(pts);
        let (t, _) = frame(pts);
        let q: Vec<(f64, usize)> = pts.iter().map(|&x| tree.nearest(x, reach)).collect();
        let jj: Vec<usize> = q.iter().map(|&(d, j)| if d.is_finite() { j } else { 0 }).collect();
        let jm = join_mask(pts, &src_ends, join);
        let n = pts.len();
        let mut ok: Vec<bool> = (0..n).map(|k| {
            q[k].0.is_finite() && (t[k].0 * h.tan[jj[k]].0 + t[k].1 * h.tan[jj[k]].1).abs() >= cosmax && !jm[k]
        }).collect();
        for k in 1..n {
            let hop = h.mark[jj[k]] != h.mark[jj[k - 1]] || (h.s[jj[k]] - h.s[jj[k - 1]]).abs() > 3.0;
            if hop {
                ok[k] = false;
            }
        }
        let mut disp = vec![(0.0, 0.0); n];
        for (a, b) in runs(&ok) {
            let l = s[b - 1] - s[a];
            let (u_take, u_hold) = (rng.random(), rng.random());
            if l < 2.0 * ease + 2.0 || u_take >= chance {
                continue;
            }
            let j0 = jj[a];
            let dist = dot2((pts[a].0 - h.pts[j0].0, pts[a].1 - h.pts[j0].1), h.nrm[j0]);
            let hold_mm = hold * (1.0 + hold_var * (2.0 * u_hold - 1.0));
            let s_go = pyfloat::min(s[a] + ease + hold_mm, s[b - 1] - ease);
            let mut w: Vec<f64> = s.iter().map(|&sv| smoothstep((sv - s[a]) / ease) * (1.0 - smoothstep((sv - s_go) / ease))).collect();
            for x in w.iter_mut().take(a) {
                *x = 0.0;
            }
            for x in w.iter_mut().skip(b) {
                *x = 0.0;
            }
            let qx: Vec<f64> = (a..b).map(|k| h.pts[jj[k]].0 + dist * h.nrm[jj[k]].0).collect();
            let qy: Vec<f64> = (a..b).map(|k| h.pts[jj[k]].1 + dist * h.nrm[jj[k]].1).collect();
            let stp = med_step(&s);
            let qx = gaussian_filter1d(&qx, 1.0 / stp, Mode::Nearest);
            let qy = gaussian_filter1d(&qy, 1.0 / stp, Mode::Nearest);
            for (o, k) in (a..b).enumerate() {
                disp[k] = (disp[k].0 + w[k] * (qx[o] - pts[k].0), disp[k].1 + w[k] * (qy[o] - pts[k].1));
            }
            let mut kmax = a;
            for k in a..b {
                if w[k] > w[kmax] {
                    kmax = k;
                }
            }
            let mut e = ev("accompany");
            e.insert("at".into(), pt(pts[kmax]));
            e.insert("s".into(), pair(s[a], s_go + ease));
            e.insert("mark".into(), Value::from(i));
            e.insert("dist_mm".into(), Value::from(pyfloat::round_ndigits(dist.abs(), 2)));
            e.insert("hold_mm".into(), Value::from(pyfloat::round_ndigits(hold_mm, 1)));
            events.push(e);
        }
        if !disp.iter().any(|d| d.0 != 0.0 || d.1 != 0.0) {
            out.push(m0.clone());
            continue;
        }
        let stp = med_step(&s);
        let dx = gaussian_filter1d(&col(&disp, 0), 0.6 / stp, Mode::Nearest);
        let dy = gaussian_filter1d(&col(&disp, 1), 0.6 / stp, Mode::Nearest);
        out.push(moved(&m, &zip2(dx, dy), rctx.frame));
        any = true;
    }
    Ok(if any { RelOut { dst: Some(out), src: None, events } } else { RelOut::default() })
}

fn make_room(rctx: &RCtx, src: &[M], dst: &[M], p: &Map<String, Value>) -> Result<RelOut, String> {
    let (rm, strength, clear, join) = (fp(p, "room"), fp(p, "strength"), fp(p, "clear"), fp(p, "join"));
    let h = pool(dst, &ends(src), join, 3.0, STEP, rm);
    let Some(tree) = &h.tree else { return Ok(RelOut::default()) };
    if strength <= 0.0 {
        return Ok(RelOut::default());
    }
    let dst_ends = ends(dst);
    let mut out = Vec::new();
    let mut events = Vec::new();
    let mut any = false;
    for (i, m0) in src.iter().enumerate() {
        if m0.points.len() < 6 {
            out.push(m0.clone());
            continue;
        }
        let m = fine(m0, FINE);
        let pts = &m.points;
        let s = arclength(pts);
        let q: Vec<(f64, usize)> = pts.iter().map(|&x| tree.nearest(x, rm)).collect();
        let jm = join_mask(pts, &dst_ends, join);
        let near: Vec<bool> = q.iter().zip(&jm).map(|(x, j)| x.0.is_finite() && !j).collect();
        if !near.iter().any(|&b| b) {
            out.push(m0.clone());
            continue;
        }
        let (_, nrm) = frame(pts);
        let l = s[s.len() - 1];
        let mut taper: Vec<f64> = s.iter().map(|&sv| smoothstep(sv / clear) * smoothstep((l - sv) / clear)).collect();
        for c in crossings(dst, std::slice::from_ref(&m), 0.0) {
            for (t, &sv) in taper.iter_mut().zip(&s) {
                *t *= smoothstep((sv - c.s_dst).abs() / clear);
            }
        }
        let push: Vec<f64> = (0..pts.len()).map(|k| {
            let j = if near[k] { q[k].1 } else { 0 };
            let away = (pts[k].0 - h.pts[j].0, pts[k].1 - h.pts[j].1);
            let an = npmax((away.0 * away.0 + away.1 * away.1).sqrt(), 1e-9);
            let away = (away.0 / an, away.1 / an);
            let base = if near[k] { (rm - q[k].0) * strength } else { 0.0 };
            let v = base * (away.0 * nrm[k].0 + away.1 * nrm[k].1);
            let lim = 0.6 * rm;
            if v < -lim { -lim } else if v > lim { lim } else { v }
        }).collect();
        let stp = med_step(&s);
        let pt_: Vec<f64> = push.iter().zip(&taper).map(|(a, b)| a * b).collect();
        let disp = gaussian_filter1d(&pt_, pyfloat::max(rm / 2.0, 0.5) / stp, Mode::Nearest);
        if npmax_of(&disp.iter().map(|d| d.abs()).collect::<Vec<_>>()) < 0.03 {
            out.push(m0.clone());
            continue;
        }
        let dv: Vec<Pt> = disp.iter().zip(&nrm).map(|(d, n)| (d * n.0, d * n.1)).collect();
        out.push(moved(&m, &dv, rctx.frame));
        any = true;
        for (a, b) in runs(&disp.iter().map(|d| d.abs() > 0.08).collect::<Vec<_>>()) {
            if s[b - 1] - s[a] < 1.0 {
                continue;
            }
            let mut k = a;
            for j in a..b {
                if disp[j].abs() > disp[k].abs() {
                    k = j;
                }
            }
            let mut e = ev("make_room");
            e.insert("at".into(), pt(pts[k]));
            e.insert("s_src".into(), pair(s[a], s[b - 1]));
            e.insert("mark_src".into(), Value::from(i));
            e.insert("push_mm".into(), Value::from(pyfloat::round_ndigits(npmax_of(&disp[a..b].iter().map(|d| d.abs()).collect::<Vec<_>>()), 3)));
            events.push(e);
        }
    }
    Ok(if any { RelOut { dst: None, src: Some(out), events } } else { RelOut::default() })
}
