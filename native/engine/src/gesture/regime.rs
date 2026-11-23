//! `_hand_drift/regime.py`: a line whose regime r(s) runs from wire (0) to nib (1) to mass (2),
//! its footprint, the hull union of its nib and mass, the outline rings and the fill rings.

use crate::geom::poly::{self, Buffer, Geom, GeomLike, GeomOps};
use crate::geom::Pt;
use rayon::prelude::*;

use super::npmath;
use super::scipy::{self, Mode};

const K_ARC: usize = 12;
pub const MASS_W: f64 = 2.6;

/// `RegimeStroke` (r clipped to [0, 2], fill to [0, 1] on construction).
#[derive(Clone, Debug)]
pub struct Stroke {
    pub points: Vec<Pt>,
    pub r: Vec<f64>,
    pub phi: Vec<f64>,
    pub w: Vec<f64>,
    pub mass: Vec<f64>,
    pub w_min: f64,
    pub closed: bool,
    pub fill: Option<Vec<f64>>,
}

fn clip(x: f64, lo: f64, hi: f64) -> f64 {
    let m = if x >= lo || x.is_nan() { x } else { lo };
    if m <= hi || m.is_nan() { m } else { hi }
}

/// `np.maximum(a, b)` for two floats (NaN propagates; ties keep a).
#[inline]
pub fn maximum(a: f64, b: f64) -> f64 {
    if a >= b || a.is_nan() { a } else { b }
}

#[inline]
pub fn minimum(a: f64, b: f64) -> f64 {
    if a <= b || a.is_nan() { a } else { b }
}

impl Stroke {
    pub fn new(points: Vec<Pt>, r: Vec<f64>, phi: Vec<f64>, w: Vec<f64>, mass: Vec<f64>, w_min: f64, closed: bool,
               fill: Option<Vec<f64>>) -> Stroke {
        let r = r.into_iter().map(|v| clip(v, 0.0, 2.0)).collect();
        let fill = fill.map(|f| f.into_iter().map(|v| clip(v, 0.0, 1.0)).collect());
        Stroke { points, r, phi, w, mass, w_min, closed, fill }
    }

    pub fn len(&self) -> usize {
        self.points.len()
    }

    pub fn is_empty(&self) -> bool {
        self.points.is_empty()
    }

    /// `fill_weight()`.
    pub fn fill_weight(&self) -> Vec<f64> {
        match &self.fill {
            Some(f) => f.clone(),
            None => self.r.iter().map(|&r| smoothstep((r - 1.1) / 0.4)).collect(),
        }
    }

    pub fn length(&self) -> f64 {
        *arclength(&self.points, self.closed).last().unwrap_or(&0.0)
    }
}

/// `make(points, r, phi=, W=, mass=, w_min=, closed=, fill=)` with per-point or scalar values.
pub fn make(points: Vec<Pt>, r: Vec<f64>, phi: Vec<f64>, w: Vec<f64>, mass: Option<Vec<f64>>) -> Stroke {
    let mass = mass.unwrap_or_else(|| w.iter().map(|v| MASS_W * v).collect());
    Stroke::new(points, r, phi, w, mass, 0.0, false, None)
}

pub fn smoothstep(x: f64) -> f64 {
    let x = clip(x, 0.0, 1.0);
    x * x * (3.0 - 2.0 * x)
}

/// `np.linalg.norm(np.diff(p, axis=0), axis=1)`.
pub fn seg_lengths(p: &[Pt]) -> Vec<f64> {
    p.windows(2).map(|w| {
        let (dx, dy) = (w[1].0 - w[0].0, w[1].1 - w[0].1);
        (dx * dx + dy * dy).sqrt()
    }).collect()
}

/// `arclength(points, closed)`.
pub fn arclength(p: &[Pt], closed: bool) -> Vec<f64> {
    let mut q = p.to_vec();
    if closed && q.len() > 1 {
        q.push(q[0]);
    }
    if q.len() < 2 {
        return vec![0.0; q.len()];
    }
    let mut out = vec![0.0];
    out.extend(npmath::cumsum(&seg_lengths(&q)));
    out
}

/// `_plen(p)`.
pub fn plen(p: &[Pt]) -> f64 {
    if p.len() > 1 { npmath::sum(&seg_lengths(p)) } else { 0.0 }
}

/// `resample(st, step)`.
pub fn resample(st: &Stroke, step: f64) -> Stroke {
    let s = arclength(&st.points, st.closed);
    let l = s[s.len() - 1];
    if l <= 0.0 || st.len() < 2 {
        return st.clone();
    }
    let mut pts = st.points.clone();
    if st.closed {
        pts.push(pts[0]);
    }
    let n = ((l / step).ceil() as i64).max(1) as usize;
    let mut t = npmath::linspace(0.0, l, n + 1);
    if st.closed {
        t.pop();
    }
    let xs: Vec<f64> = pts.iter().map(|p| p.0).collect();
    let ys: Vec<f64> = pts.iter().map(|p| p.1).collect();
    let qx = npmath::interp(&t, &s, &xs);
    let qy = npmath::interp(&t, &s, &ys);
    let f = |v: &[f64]| {
        let mut vv = v.to_vec();
        if st.closed {
            vv.push(v[0]);
        }
        npmath::interp(&t, &s, &vv)
    };
    let pc: Vec<f64> = st.phi.iter().map(|p| libm_cos(2.0 * p)).collect();
    let ps: Vec<f64> = st.phi.iter().map(|p| libm_sin(2.0 * p)).collect();
    let r = f(&st.r);
    let fc = f(&pc);
    let fs = f(&ps);
    let w = f(&st.w);
    let mass = f(&st.mass);
    let fill = st.fill.as_ref().map(|v| f(v));
    let phi = fs.iter().zip(&fc).map(|(&s, &c)| 0.5 * libm_atan2(s, c)).collect();
    Stroke::new(qx.into_iter().zip(qy).collect(), r, phi, w, mass, st.w_min, st.closed, fill)
}

/// `footprint(st, pen)` -> (a, rho).
pub fn footprint(st: &Stroke, pen: f64) -> (Vec<f64>, Vec<f64>) {
    let rho0 = 0.5 * pen;
    let rho1 = 0.5 * crate::pyfloat::max(pen, st.w_min);
    let wmp = crate::pyfloat::max(st.w_min, pen);
    let mut a = Vec::with_capacity(st.len());
    let mut rho = Vec::with_capacity(st.len());
    for i in 0..st.len() {
        let t = smoothstep(st.r[i]);
        let u = smoothstep(st.r[i] - 1.0);
        a.push(0.5 * t * st.w[i]);
        let line_nib = 0.5 * maximum(pen, pen + t * (wmp - pen));
        let r = line_nib + u * maximum(0.5 * st.mass[i] - rho1, 0.0);
        rho.push(maximum(r, rho0));
    }
    (a, rho)
}

/// `_prep(st, pen, step)` -> (q, a, rr, uvec, pairs).
pub struct Prep {
    pub q: Stroke,
    pub a: Vec<f64>,
    pub rr: Vec<f64>,
    pub u: Vec<Pt>,
    pub pairs: Vec<(usize, usize)>,
}

pub fn prep(st: &Stroke, pen: f64) -> Prep {
    let mut step = 0.5 * pen;
    let l = st.length();
    if l / step > 4000.0 {
        step = l / 4000.0;
    }
    let q = if st.len() >= 2 { resample(st, step) } else { st.clone() };
    let (a, rho) = footprint(&q, pen);
    let rr: Vec<f64> = rho.iter().map(|r| maximum(r - 0.5 * pen, 0.0)).collect();
    let u: Vec<Pt> = q.phi.iter().map(|&p| (libm_cos(p), -libm_sin(p))).collect();
    let n = q.len();
    let mut pairs: Vec<(usize, usize)> = if n < 2 { Vec::new() } else { (0..n - 1).map(|i| (i, i + 1)).collect() };
    if n >= 2 && q.closed {
        pairs.push((n - 1, 0));
    }
    Prep { q, a, rr, u, pairs }
}

/// `_hulls(c, uvec, a, rr, pairs, pen)`: one convex hull per pair of stadium ends.
fn hulls(c: &[Pt], u: &[Pt], a: &[f64], rr: &[f64], pairs: &[(usize, usize)], pen: f64) -> Result<Vec<Geom>, String> {
    let rmax = rr.iter().fold(0.0f64, |m, &v| maximum(m, v));
    let kk = clip((2.0 * std::f64::consts::PI * rmax / (0.3 * pen)).ceil(), K_ARC as f64, 160.0) as usize;
    if super::gfast::on() {
        return super::gfast::hulls(c, u, a, rr, pairs, kk);
    }
    let ang = npmath::linspace_open(0.0, 2.0 * std::f64::consts::PI, kk);
    let circ: Vec<Pt> = ang.iter().map(|&t| (libm_cos(t), libm_sin(t))).collect();
    let ends = |i: usize| -> Vec<Pt> {
        let e1 = (c[i].0 + a[i] * u[i].0, c[i].1 + a[i] * u[i].1);
        let e2 = (c[i].0 - a[i] * u[i].0, c[i].1 - a[i] * u[i].1);
        let mut p = Vec::with_capacity(2 * kk);
        for e in [e1, e2] {
            for &(cx, cy) in &circ {
                p.push((e.0 + rr[i] * cx, e.1 + rr[i] * cy));
            }
        }
        p
    };
    pairs.iter().map(|&(i, j)| {
        let pts: Vec<Geom> = ends(i).into_iter().chain(ends(j)).map(|(x, y)| Geom::point(x, y)).collect();
        Geom::multi(poly::MULTIPOINT, pts)?.convex_hull()
    }).collect()
}

/// `_polygonal(g)`.
fn polygonal(g: Geom) -> Result<Option<Geom>, String> {
    if g.is_empty() {
        return Ok(None);
    }
    let t = g.type_id();
    if t == poly::POLYGON || t == poly::MULTIPOLYGON {
        return Ok(Some(if g.is_valid()? { g } else { g.buffer(0.0, &Buffer::METHOD)? }));
    }
    let ps: Vec<Geom> = if t == poly::GEOMETRYCOLLECTION {
        g.parts().into_iter().filter(|p| p.type_id() == poly::POLYGON || p.type_id() == poly::MULTIPOLYGON)
            .map(|p| p.to_owned_geom()).collect()
    } else {
        Vec::new()
    };
    if ps.is_empty() {
        return Ok(None);
    }
    Ok(Some(poly::unary_union(ps.iter())?))
}

/// `_polys(g)`: every polygon, depth first.
pub fn polys(g: &impl GeomLike) -> Vec<Geom> {
    if g.is_empty() {
        return Vec::new();
    }
    if g.type_id() == poly::POLYGON {
        return vec![g.to_owned_geom()];
    }
    if g.type_id() == poly::MULTIPOLYGON || g.type_id() == poly::GEOMETRYCOLLECTION {
        return g.parts().iter().flat_map(polys).collect();
    }
    Vec::new()
}

/// `_lines(g)`: every line string / ring, depth first.
pub fn lines(g: &impl GeomLike) -> Vec<Vec<Pt>> {
    if g.is_empty() {
        return Vec::new();
    }
    let t = g.type_id();
    if t == poly::LINESTRING || t == poly::LINEARRING {
        return vec![g.coords()];
    }
    if t == poly::MULTILINESTRING || t == poly::GEOMETRYCOLLECTION || t == poly::MULTIPOLYGON || t == poly::MULTIPOINT {
        return g.parts().iter().flat_map(lines).collect();
    }
    Vec::new()
}

/// `np.allclose(a, b)` for two points.
pub fn allclose(a: Pt, b: Pt) -> bool {
    let c = |x: f64, y: f64| (x - y).abs() <= 1e-8 + 1e-5 * y.abs();
    c(a.0, b.0) && c(a.1, b.1)
}

/// `_ring(coords)`.
pub fn ring(c: Vec<Pt>) -> Vec<Pt> {
    let mut c = c;
    if !c.is_empty() && !allclose(c[0], c[c.len() - 1]) {
        c.push(c[0]);
    }
    c
}

pub struct Sample {
    pub p: Vec<Pt>,
    pub f: Vec<f64>,
    pub h: Vec<f64>,
}

/// `_geom_parts(strokes, pen, step=None)` -> (G, F, runs, samples).
fn geom_parts(strokes: &[Stroke], pen: f64) -> Result<(Option<Geom>, Option<Geom>, Vec<Vec<Pt>>, Vec<Sample>), String> {
    let eps = 0.05 * pen;
    let mut polys_: Vec<Geom> = Vec::new();
    let mut fills: Vec<Geom> = Vec::new();
    let mut runs: Vec<Vec<Pt>> = Vec::new();
    let mut samples = Vec::new();
    for st in strokes {
        let (a0, rho0) = footprint(st, pen);
        if a0.iter().zip(&rho0).all(|(a, r)| a + maximum(r - 0.5 * pen, 0.0) < eps) {
            let mut p = st.points.clone();
            if st.closed {
                p.push(p[0]);
            }
            runs.push(p);
            continue;
        }
        let pr = prep(st, pen);
        let ext: Vec<f64> = pr.a.iter().zip(&pr.rr).map(|(a, r)| a + r).collect();
        let is_line: Vec<bool> = ext.iter().map(|e| *e < eps).collect();
        samples.push(Sample { p: pr.q.points.clone(), f: pr.q.fill_weight(), h: ext.clone() });
        if pr.pairs.is_empty() {
            if !pr.q.is_empty() {
                runs.push(pr.q.points.clone());
            }
            continue;
        }
        let line_pair: Vec<bool> = pr.pairs.iter().map(|&(i, j)| is_line[i] && is_line[j]).collect();
        let hp: Vec<(usize, usize)> = pr.pairs.iter().zip(&line_pair).filter(|(_, &l)| !l).map(|(p, _)| *p).collect();
        if !hp.is_empty() {
            let hs = hulls(&pr.q.points, &pr.u, &pr.a, &pr.rr, &hp, pen)?;
            let fw = pr.q.fill_weight();
            for (h, &(i, j)) in hs.iter().zip(&hp) {
                if fw[i] > 0.02 || fw[j] > 0.02 {
                    fills.push(h.clone());
                }
            }
            polys_.extend(hs);
        }
        let idx: Vec<usize> = (0..line_pair.len()).filter(|&k| line_pair[k]).collect();
        if !idx.is_empty() {
            for seg in split_runs(&idx) {
                let mut ids: Vec<usize> = seg.iter().map(|&k| pr.pairs[k].0).collect();
                ids.push(pr.pairs[seg[seg.len() - 1]].1);
                runs.push(ids.iter().map(|&i| pr.q.points[i]).collect());
            }
            if pr.q.closed && line_pair.iter().all(|&l| l) {
                runs.pop();
                let mut p = pr.q.points.clone();
                p.push(p[0]);
                runs.push(p);
            }
        }
    }
    let g = if polys_.is_empty() { None } else { polygonal(super::gfast::unary_union(&polys_)?)? };
    let f = if !fills.is_empty() && g.is_some() { polygonal(super::gfast::unary_union(&fills)?)? } else { None };
    if let Some(gg) = g.as_ref().filter(|g| !g.is_empty()) {
        let gi = gg.buffer(-1e-6, &Buffer::METHOD)?;
        let mut out = Vec::new();
        for rp in runs {
            if rp.len() < 2 {
                out.push(rp);
                continue;
            }
            let ls = Geom::line_string(&rp)?;
            if !ls.intersects_plain(&gi)? {
                out.push(rp);
                continue;
            }
            for c in lines(&ls.difference(&gi)?) {
                if c.len() >= 2 && plen(&c) > 1e-6 {
                    out.push(c);
                }
            }
        }
        runs = out;
    }
    Ok((g, f, runs, samples))
}

/// Consecutive runs of indices (`np.split(idx, flatnonzero(diff(idx) > 1) + 1)`).
pub fn split_runs(idx: &[usize]) -> Vec<Vec<usize>> {
    let mut out: Vec<Vec<usize>> = Vec::new();
    for &i in idx {
        match out.last_mut() {
            Some(last) if i == last[last.len() - 1] + 1 => last.push(i),
            _ => out.push(vec![i]),
        }
    }
    out
}

/// Exact k nearest neighbours by cKDTree's metric (`sqrt(fma(dy, dy, dx * dx))`, the wheel's
/// FMA-contracted squared distance), nearest first, ties by lower index. A k-d tree over the
/// points; a subtree is skipped only when its box is farther than the current k-th distance by
/// more than a rounding margin, so every point at the k-th distance is still seen.
pub struct Knn {
    pts: Vec<Pt>,
    idx: Vec<u32>,
    nodes: Vec<Node>,
}

struct Node {
    lo: Pt,
    hi: Pt,
    start: usize,
    end: usize,
    left: usize,
    right: usize,
}

const LEAF: usize = 16;
const NONE: usize = usize::MAX;

impl Knn {
    pub fn new(pts: Vec<Pt>, _cell: f64) -> Knn {
        let mut k = Knn { idx: (0..pts.len() as u32).collect(), pts, nodes: Vec::new() };
        if !k.pts.is_empty() {
            k.build(0, k.pts.len());
        }
        k
    }

    fn build(&mut self, start: usize, end: usize) -> usize {
        let (mut lo, mut hi) = ((f64::INFINITY, f64::INFINITY), (f64::NEG_INFINITY, f64::NEG_INFINITY));
        for &i in &self.idx[start..end] {
            let p = self.pts[i as usize];
            lo = (lo.0.min(p.0), lo.1.min(p.1));
            hi = (hi.0.max(p.0), hi.1.max(p.1));
        }
        let id = self.nodes.len();
        self.nodes.push(Node { lo, hi, start, end, left: NONE, right: NONE });
        if end - start > LEAF {
            let axis_x = hi.0 - lo.0 >= hi.1 - lo.1;
            let mid = (start + end) / 2;
            let pts = &self.pts;
            self.idx[start..end].select_nth_unstable_by(mid - start, |&a, &b| {
                let (pa, pb) = (pts[a as usize], pts[b as usize]);
                if axis_x { pa.0.total_cmp(&pb.0) } else { pa.1.total_cmp(&pb.1) }
            });
            let l = self.build(start, mid);
            let r = self.build(mid, end);
            self.nodes[id].left = l;
            self.nodes[id].right = r;
        }
        id
    }

    pub fn n(&self) -> usize {
        self.pts.len()
    }

    pub fn dist(&self, q: Pt, i: usize) -> f64 {
        let p = self.pts[i];
        let (dx, dy) = (q.0 - p.0, q.1 - p.1);
        dy.mul_add(dy, dx * dx).sqrt()
    }

    fn box_dist(n: &Node, q: Pt) -> f64 {
        let dx = (n.lo.0 - q.0).max(q.0 - n.hi.0).max(0.0);
        let dy = (n.lo.1 - q.1).max(q.1 - n.hi.1).max(0.0);
        (dx * dx + dy * dy).sqrt()
    }

    /// (distance, index) of the k nearest, nearest first (ties: lower index first).
    pub fn query(&self, q: Pt, k: usize) -> Vec<(f64, usize)> {
        let k = k.min(self.pts.len());
        if k == 0 {
            return Vec::new();
        }
        let by = |a: &(f64, usize), b: &(f64, usize)| a.0.total_cmp(&b.0).then(a.1.cmp(&b.1));
        // best: a sorted list of at most k (distance, index)
        let mut best: Vec<(f64, usize)> = Vec::with_capacity(k + 1);
        let mut stack = vec![0usize];
        while let Some(id) = stack.pop() {
            let n = &self.nodes[id];
            if best.len() == k {
                let kth = best[k - 1].0;
                if Self::box_dist(n, q) > kth * (1.0 + 1e-12) + 1e-12 {
                    continue;
                }
            }
            if n.left == NONE {
                for &i in &self.idx[n.start..n.end] {
                    let c = (self.dist(q, i as usize), i as usize);
                    if best.len() < k || by(&c, &best[k - 1]).is_lt() {
                        let pos = best.partition_point(|b| by(b, &c).is_lt());
                        best.insert(pos, c);
                        best.truncate(k);
                    }
                }
                continue;
            }
            // nearer child last, so it is popped first
            let (l, r) = (n.left, n.right);
            let (dl, dr) = (Self::box_dist(&self.nodes[l], q), Self::box_dist(&self.nodes[r], q));
            if dl <= dr {
                stack.push(r);
                stack.push(l);
            } else {
                stack.push(l);
                stack.push(r);
            }
        }
        best
    }
}

/// `_attribute(tree, H, pts, k=64)`: per point, the sample with the largest `H - d`.
fn attribute(tree: &Knn, h: &[f64], pts: &[Pt]) -> Vec<usize> {
    let k = 64usize.min(tree.n());
    // each point's answer is its own: in parallel, collected in order
    pts.par_iter().map(|&q| {
        let nb = tree.query(q, k);
        if k == 1 {
            return nb[0].1;
        }
        let mut best = 0;
        let mut bv = f64::NEG_INFINITY;
        for (n, &(d, j)) in nb.iter().enumerate() {
            let v = h[j] - d;
            if n == 0 || v > bv {
                best = j;
                bv = v;
            }
        }
        best
    }).collect()
}

/// `_outline_rings(G, pen, min_area)`.
fn outline_rings(g: &Geom, pen: f64, min_area: f64) -> Result<Vec<Vec<Pt>>, String> {
    let mut out = Vec::new();
    for p in polys(g) {
        if p.area() < min_area {
            continue;
        }
        out.push(ring(p.exterior().coords()));
        for h in p.interiors() {
            if Geom::polygon(&h.coords())?.buffer(-0.5 * pen, &Buffer::METHOD)?.is_empty() {
                continue;
            }
            out.push(ring(h.coords()));
        }
    }
    Ok(out)
}

/// `_densify(c, step)`.
pub fn densify(c: &[Pt], step: f64) -> Vec<Pt> {
    let d = seg_lengths(c);
    let mut out = Vec::new();
    for (s, &dl) in d.iter().enumerate() {
        let k = ((dl / step).ceil() as i64).max(1);
        for m in 0..k {
            let f = m as f64 / k as f64;
            out.push((c[s].0 + f * (c[s + 1].0 - c[s].0), c[s].1 + f * (c[s + 1].1 - c[s].1)));
        }
    }
    out.push(c[c.len() - 1]);
    out
}

/// `_fill_paths(G, F, pen, samples)`.
fn fill_paths(g: &Geom, f: &Geom, pen: f64, samples: &[Sample]) -> Result<Vec<Vec<Pt>>, String> {
    if super::gfast::on() {
        return super::gfast::fill_paths(g, f, pen, samples);
    }
    let p: Vec<Pt> = samples.iter().flat_map(|s| s.p.iter().copied()).collect();
    let fw: Vec<f64> = samples.iter().flat_map(|s| s.f.iter().copied()).collect();
    let hh: Vec<f64> = samples.iter().flat_map(|s| s.h.iter().copied()).collect();
    let tree = Knn::new(p, (4.0 * pen).max(0.2));
    let fb = f.buffer(pen, &Buffer::METHOD)?;
    let round = Buffer::METHOD;
    let mut out = Vec::new();
    let mut gg = Some(g.buffer(-pen, &round)?);
    let mut depth = pen;
    let mut k = 0;
    let mut last = false;
    while let Some(cur) = gg.as_ref().filter(|x| !x.is_empty()) {
        if k >= 400 {
            break;
        }
        for pl in polys(cur) {
            let mut rings_: Vec<Vec<Pt>> = vec![pl.exterior().coords()];
            rings_.extend(pl.interiors().iter().map(|r| r.coords()));
            for rc in rings_ {
                if !Geom::line_string(&rc)?.intersects_plain(&fb)? {
                    continue;
                }
                let c = densify(&rc, 0.5 * pen);
                let j = attribute(&tree, &hh, &c);
                let keep: Vec<bool> = j.iter().map(|&jj| depth >= (1.0 - fw[jj]) * hh[jj] - 1e-9).collect();
                if keep.iter().all(|&x| x) {
                    out.push(ring(c));
                    continue;
                }
                let idx: Vec<usize> = (0..keep.len()).filter(|&i| keep[i]).collect();
                if idx.is_empty() {
                    continue;
                }
                let mut pieces: Vec<Vec<Pt>> = split_runs(&idx).iter().map(|s| s.iter().map(|&i| c[i]).collect()).collect();
                if keep[0] && keep[keep.len() - 1] && pieces.len() > 1 {
                    let mut first = pieces.pop().unwrap();
                    first.extend_from_slice(&pieces[0][1..]);
                    let mut np = vec![first];
                    np.extend(pieces.drain(1..));
                    pieces = np;
                }
                out.extend(pieces.into_iter().filter(|pc| plen(pc) > 2.0 * pen));
            }
        }
        let mut nxt = cur.buffer(-pen, &round)?;
        let mut step = pen;
        if nxt.is_empty() && !last {
            nxt = cur.buffer(-0.5 * pen, &round)?;
            step = 0.5 * pen;
            last = true;
        } else if last {
            break;
        }
        gg = Some(nxt);
        depth += step;
        k += 1;
    }
    Ok(out)
}

/// `render_parts(strokes, pen)` -> (G, runs, rings, fill).
pub struct Parts {
    pub g: Option<Geom>,
    pub runs: Vec<Vec<Pt>>,
    pub rings: Vec<Vec<Pt>>,
    pub fill: Vec<Vec<Pt>>,
}

pub fn render_parts(strokes: &[Stroke], pen: f64) -> Result<Parts, String> {
    let sts: Vec<Stroke> = strokes.iter().filter(|s| !s.is_empty()).cloned().collect();
    if sts.is_empty() {
        return Ok(Parts { g: None, runs: vec![], rings: vec![], fill: vec![] });
    }
    let (g, f, runs, samples) = geom_parts(&sts, pen)?;
    let ma = 0.02 * pen * pen;
    let rings = match &g {
        Some(gg) => outline_rings(gg, pen, ma)?,
        None => vec![],
    };
    let fill = match (&g, &f) {
        (Some(gg), Some(ff)) if !samples.is_empty() => fill_paths(gg, ff, pen, &samples)?,
        _ => vec![],
    };
    let clean = |ps: Vec<Vec<Pt>>| ps.into_iter().filter(|p| p.len() >= 2).collect::<Vec<_>>();
    Ok(Parts { g, runs: clean(runs), rings: clean(rings), fill: clean(fill) })
}

/// The kit's `regime.render` pieces before cleaning: G, F, line runs, outline rings, fill contours.
pub struct RawParts {
    pub g: Option<Geom>,
    pub f: Option<Geom>,
    pub runs: Vec<Vec<Pt>>,
    pub rings: Vec<Vec<Pt>>,
    pub fill: Vec<Vec<Pt>>,
}

/// `_geom_parts`, `_outline_rings` and `_fill_paths` as the kit's `render` calls them (no edge
/// process: no stroke here carries wet / edge meta).
pub fn raw_parts(sts: &[Stroke], pen: f64) -> Result<RawParts, String> {
    let (g, f, runs, samples) = geom_parts(sts, pen)?;
    let rings = match &g {
        Some(gg) => outline_rings(gg, pen, 0.02 * pen * pen)?,
        None => vec![],
    };
    let fill = match (&g, &f) {
        (Some(gg), Some(ff)) if !samples.is_empty() => fill_paths(gg, ff, pen, &samples)?,
        _ => vec![],
    };
    Ok(RawParts { g, f, runs, rings, fill })
}

/// `int(np.argmin(np.linalg.norm(ps - pt, axis=1)))` and that distance (the first minimum).
pub fn argmin_dist(ps: &[Pt], pt: Pt) -> (usize, f64) {
    let mut j = 0;
    let mut dj = norm2(ps[0], pt);
    for (v, &q) in ps.iter().enumerate().skip(1) {
        let d = norm2(q, pt);
        if d < dj {
            dj = d;
            j = v;
        }
    }
    (j, dj)
}

pub fn norm2(a: Pt, b: Pt) -> f64 {
    let (dx, dy) = (a.0 - b.0, a.1 - b.1);
    (dx * dx + dy * dy).sqrt()
}

/// `_merge_open(paths, tol)`: closed paths first, then the open ones joined end to start.
pub fn merge_open(paths: Vec<Vec<Pt>>, tol: f64) -> Vec<Vec<Pt>> {
    let is_closed = |p: &Vec<Pt>| p.len() > 2 && allclose(p[0], p[p.len() - 1]);
    let (mut closed, mut opn): (Vec<Vec<Pt>>, Vec<Vec<Pt>>) = paths.into_iter().partition(is_closed);
    let mut changed = true;
    while changed && opn.len() > 1 {
        changed = false;
        'outer: for i in 0..opn.len() {
            for j in 0..opn.len() {
                if i == j {
                    continue;
                }
                if norm2(opn[i][opn[i].len() - 1], opn[j][0]) <= tol {
                    let b = opn[j][1..].to_vec();
                    opn[i].extend(b);
                    opn.remove(j);
                    changed = true;
                    break 'outer;
                }
            }
        }
    }
    closed.append(&mut opn);
    closed
}

/// `_splice(runs, rings, tol)`: a line run whose end touches a ring continues round it.
pub fn splice(runs: &[Vec<Pt>], rings: &[Vec<Pt>], tol: f64) -> Vec<Vec<Pt>> {
    let mut used = vec![false; rings.len()];
    let mut out = Vec::new();
    for rp in runs {
        let mut path = rp.clone();
        for end_last in [true, false] {
            let pt = if end_last { path[path.len() - 1] } else { path[0] };
            let (mut best, mut bi, mut bj) = (tol, usize::MAX, 0usize);
            for (k, rg) in rings.iter().enumerate() {
                if used[k] {
                    continue;
                }
                // np.argmin: the first minimum
                let (j, dj) = argmin_dist(&rg[..rg.len() - 1], pt);
                if dj <= best {
                    best = dj;
                    bi = k;
                    bj = j;
                }
            }
            if bi != usize::MAX {
                let rg = &rings[bi][..rings[bi].len() - 1];
                let mut lp: Vec<Pt> = rg[bj..].to_vec();
                lp.extend_from_slice(&rg[..bj]);
                lp.push(rg[bj]);
                if end_last {
                    path.extend(lp);
                } else {
                    lp.extend(path);
                    path = lp;
                }
                used[bi] = true;
            }
        }
        out.push(path);
    }
    let mut out = merge_open(out, tol);
    out.extend(rings.iter().zip(&used).filter(|(_, u)| !**u).map(|(r, _)| r.clone()));
    out
}

/// The kit's `regime.render(strokes, pen)` (fill, splice, concentric): the polylines and the
/// raw parts its `nib_renderer` hook receives.
pub fn render_kit(strokes: &[Stroke], pen: f64) -> Result<(Vec<Vec<Pt>>, Option<RawParts>), String> {
    let sts: Vec<Stroke> = strokes.iter().filter(|s| !s.is_empty()).cloned().collect();
    if sts.is_empty() {
        return Ok((vec![], None));
    }
    let parts = raw_parts(&sts, pen)?;
    let mut paths = splice(&parts.runs, &parts.rings, 0.05 * pen + 1e-9);
    paths.extend(parts.fill.iter().cloned());
    paths.retain(|p| p.len() >= 2);
    Ok((paths, Some(parts)))
}

/// `ink_width(st, pen, sigma=)`: the full ink width across the path at every sample.
pub fn ink_width(st: &Stroke, pen: f64, sigma: Option<f64>) -> Vec<f64> {
    let (a, rho) = footprint(st, pen);
    let p = &st.points;
    if p.len() < 2 {
        return rho.iter().map(|r| 2.0 * r).collect();
    }
    let grad = |q: &[Pt]| -> (Vec<f64>, Vec<f64>) {
        let xs: Vec<f64> = q.iter().map(|v| v.0).collect();
        let ys: Vec<f64> = q.iter().map(|v| v.1).collect();
        (npmath::gradient(&xs), npmath::gradient(&ys))
    };
    let (mut gx, mut gy) = if st.closed {
        let mut ext = vec![p[p.len() - 1]];
        ext.extend_from_slice(p);
        ext.push(p[0]);
        let (x, y) = grad(&ext);
        (x[1..x.len() - 1].to_vec(), y[1..y.len() - 1].to_vec())
    } else {
        grad(p)
    };
    if let Some(s) = sigma.filter(|&s| s != 0.0) {
        gx = super::scipy::gaussian_filter1d(&gx, s, super::scipy::Mode::Reflect);
        gy = super::scipy::gaussian_filter1d(&gy, s, super::scipy::Mode::Reflect);
    }
    (0..p.len()).map(|i| {
        let theta = libm_atan2(-gy[i], gx[i]);
        2.0 * a[i] * libm_sin(theta - st.phi[i]).abs() + 2.0 * rho[i]
    }).collect()
}

/// `from_field(points, field_fn, phi=, W=, mass=)` with scalar phi, W, mass.
pub fn from_field(p: &[Pt], field: &dyn Fn(&[f64], &[f64]) -> Vec<f64>, phi: f64, w: f64, mass: f64) -> Stroke {
    let step = crate::pyfloat::max(w / 4.0, 0.05);
    let n = p.len();
    let q = if n > 1 {
        let base = Stroke::new(p.to_vec(), vec![0.0; n], vec![phi; n], vec![1.0; n], vec![MASS_W; n], 0.0, false, None);
        resample(&base, step).points
    } else {
        p.to_vec()
    };
    let xs: Vec<f64> = q.iter().map(|v| v.0).collect();
    let ys: Vec<f64> = q.iter().map(|v| v.1).collect();
    let mut r: Vec<f64> = field(&xs, &ys).into_iter().map(|v| clip(v, 0.0, 2.0)).collect();
    if w > 0.0 && r.len() > 2 {
        r = scipy::gaussian_filter1d(&r, w / step, Mode::Nearest);
    }
    let m = q.len();
    make(q, r, vec![phi; m], vec![w; m], Some(vec![mass; m]))
}

extern "C" {
    #[link_name = "cos"]
    fn c_cos(x: f64) -> f64;
    #[link_name = "sin"]
    fn c_sin(x: f64) -> f64;
    #[link_name = "atan2"]
    fn c_atan2(y: f64, x: f64) -> f64;
}

#[inline(never)]
pub fn libm_cos(x: f64) -> f64 {
    unsafe { c_cos(x) }
}

#[inline(never)]
pub fn libm_sin(x: f64) -> f64 {
    unsafe { c_sin(x) }
}

#[inline(never)]
pub fn libm_atan2(y: f64, x: f64) -> f64 {
    unsafe { c_atan2(y, x) }
}
