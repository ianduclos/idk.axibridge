//! The fast mode of Gesture Studies, the default since Ian's ruling of 2026-11-23 (RESULTS-gspeed.md);
//! `AXENGINE_GFAST=0` restores the exact path.
//!
//! The exact path reproduces numpy, scipy, Accelerate and GEOS step for step, so its drawings are
//! Python's bit for bit. The fast mode drops that where it costs most and keeps what a drawing is:
//! the same study, controls and random streams, so a seed gives a sibling of the exact drawing,
//! moved by the last bits of a distance or a vertex of an arc, and wherever such a bit decides a
//! branch, by a different branch taken. `parity/gspeed_check.py` fails when a study drifts further
//! from the exact path than the contact sheets Ian approved (95th-percentile point distance about
//! 0.11 mm). The parity harnesses pin the exact path (`parity/common.py` sets `AXENGINE_GFAST=0`), and
//! so do the crate's unit tests.
//!
//! Each fast variant lives here (or in another `*fast*` file) and is chosen by one `if on()` line at
//! the top of the exact function it replaces; with the switch off nothing here runs. Within the fast
//! mode the output does not depend on the thread count: parallel work is collected in input order
//! and every parallel fold has a fixed shape (chunks of a fixed size, folded pairwise).

use std::sync::atomic::{AtomicU8, Ordering};

use rayon::prelude::*;

use crate::geom::fast as gf;
use crate::geom::poly::{self, Geom, GeomLike};
use crate::geom::Pt;

static MODE: AtomicU8 = AtomicU8::new(0); // 0 unread, 1 off, 2 on

/// Is the fast mode on? Yes unless `AXENGINE_GFAST=0` (read once; any other value, or none, is
/// fast). Unit tests default to the exact path. [`set`] overrides both.
pub fn on() -> bool {
    match MODE.load(Ordering::Relaxed) {
        1 => false,
        2 => true,
        _ => {
            let v = match std::env::var("AXENGINE_GFAST") {
                Ok(v) => v != "0",
                Err(_) => !cfg!(test),
            };
            MODE.store(if v { 2 } else { 1 }, Ordering::Relaxed);
            v
        }
    }
}

/// Force the mode (tests, a harness drawing both modes in one process).
pub fn set(fast: bool) {
    MODE.store(if fast { 2 } else { 1 }, Ordering::Relaxed);
}

// ---------------------------------------------------------------------------
// unions: i_overlay instead of GEOS's unary_union
// ---------------------------------------------------------------------------

/// `shapely.union_all(geoms)` of polygonal pieces. Fast: i_overlay's union over a fixed tree of
/// chunks (`geom::fast::union_many`, within ~1e-7 mm of GEOS's ring, other vertex order).
/// Off: GEOS, as Python.
pub fn unary_union(geoms: &[Geom]) -> Result<Geom, String> {
    if !on() {
        return poly::unary_union(geoms.iter());
    }
    let shapes: Vec<Vec<Vec<Pt>>> = geoms.iter().flat_map(gf::shapes_of).collect();
    let u = gf::union_many(&shapes);
    match gf::to_geom(&u)? {
        Some(g) => Ok(g),
        None => poly::unary_union(std::iter::empty::<&Geom>()),
    }
}

// ---------------------------------------------------------------------------
// convex hulls
// ---------------------------------------------------------------------------

fn cross(o: Pt, a: Pt, b: Pt) -> f64 {
    (a.0 - o.0) * (b.1 - o.1) - (a.1 - o.1) * (b.0 - o.0)
}

/// Andrew's monotone chain: the hull as a closed ring (counter-clockwise in y-up terms), or None
/// when the points are collinear.
pub fn hull_ring(mut p: Vec<Pt>) -> Option<Vec<Pt>> {
    p.sort_by(|a, b| a.0.total_cmp(&b.0).then(a.1.total_cmp(&b.1)));
    p.dedup();
    if p.len() < 3 {
        return None;
    }
    let mut h: Vec<Pt> = Vec::with_capacity(2 * p.len());
    for &q in &p {
        while h.len() >= 2 && cross(h[h.len() - 2], h[h.len() - 1], q) <= 0.0 {
            h.pop();
        }
        h.push(q);
    }
    let lower = h.len() + 1;
    for &q in p.iter().rev().skip(1) {
        while h.len() >= lower && cross(h[h.len() - 2], h[h.len() - 1], q) <= 0.0 {
            h.pop();
        }
        h.push(q);
    }
    if h.len() < 4 {
        return None;
    }
    Some(h)
}

/// `regime._hulls` in Rust: one hull per pair of stadium ends (no GEOS MultiPoint), in parallel.
pub fn hulls(c: &[Pt], u: &[Pt], a: &[f64], rr: &[f64], pairs: &[(usize, usize)], kk: usize) -> Result<Vec<Geom>, String> {
    let circ: Vec<Pt> = (0..kk).map(|i| {
        let t = 2.0 * std::f64::consts::PI * i as f64 / kk as f64;
        (t.cos(), t.sin())
    }).collect();
    let ends = |i: usize, out: &mut Vec<Pt>| {
        for s in [1.0, -1.0] {
            let e = (c[i].0 + s * a[i] * u[i].0, c[i].1 + s * a[i] * u[i].1);
            out.extend(circ.iter().map(|&(cx, cy)| (e.0 + rr[i] * cx, e.1 + rr[i] * cy)));
        }
    };
    let rings: Vec<Option<Vec<Pt>>> = pairs.par_iter().map(|&(i, j)| {
        let mut p = Vec::with_capacity(4 * kk);
        ends(i, &mut p);
        ends(j, &mut p);
        hull_ring(p)
    }).collect();
    // GEOS's hull of collinear points is a line; it adds nothing to a union of areas
    rings.into_iter().flatten().map(|r| Geom::polygon(&r)).collect()
}

// ---------------------------------------------------------------------------
// k nearest neighbours
// ---------------------------------------------------------------------------

const LEAF: usize = 12;

struct Node {
    lo: Pt,
    hi: Pt,
    start: u32,
    end: u32,
    left: u32,
    right: u32,
}

/// A k-d tree for k-nearest queries by plain squared distance (no fma, ties in any order). Points
/// are stored in leaf order with their original indices.
pub struct Tree {
    pts: Vec<Pt>,
    ids: Vec<u32>,
    nodes: Vec<Node>,
}

const NONE: u32 = u32::MAX;

impl Tree {
    pub fn new(points: &[Pt]) -> Tree {
        let mut ids: Vec<u32> = (0..points.len() as u32).collect();
        let mut nodes = Vec::with_capacity(2 * points.len() / LEAF + 2);
        if !points.is_empty() {
            Self::build(points, &mut ids, &mut nodes, 0, points.len());
        }
        let pts = ids.iter().map(|&i| points[i as usize]).collect();
        Tree { pts, ids, nodes }
    }

    fn build(p: &[Pt], ids: &mut [u32], nodes: &mut Vec<Node>, start: usize, end: usize) -> u32 {
        let (mut lo, mut hi) = ((f64::INFINITY, f64::INFINITY), (f64::NEG_INFINITY, f64::NEG_INFINITY));
        for &i in &ids[start..end] {
            let q = p[i as usize];
            lo = (lo.0.min(q.0), lo.1.min(q.1));
            hi = (hi.0.max(q.0), hi.1.max(q.1));
        }
        let id = nodes.len() as u32;
        nodes.push(Node { lo, hi, start: start as u32, end: end as u32, left: NONE, right: NONE });
        if end - start > LEAF {
            let ax = hi.0 - lo.0 >= hi.1 - lo.1;
            let mid = (start + end) / 2;
            ids[start..end].select_nth_unstable_by(mid - start, |&a, &b| {
                let (pa, pb) = (p[a as usize], p[b as usize]);
                if ax { pa.0.total_cmp(&pb.0) } else { pa.1.total_cmp(&pb.1) }
            });
            let l = Self::build(p, ids, nodes, start, mid);
            let r = Self::build(p, ids, nodes, mid, end);
            nodes[id as usize].left = l;
            nodes[id as usize].right = r;
        }
        id
    }

    pub fn len(&self) -> usize {
        self.pts.len()
    }

    pub fn is_empty(&self) -> bool {
        self.pts.is_empty()
    }

    fn box_d2(n: &Node, q: Pt) -> f64 {
        let dx = (n.lo.0 - q.0).max(q.0 - n.hi.0).max(0.0);
        let dy = (n.lo.1 - q.1).max(q.1 - n.hi.1).max(0.0);
        dx * dx + dy * dy
    }

    /// The k nearest into `heap` (a max-heap on squared distance, as (d2, slot)); `heap` is cleared.
    fn knn(&self, q: Pt, k: usize, heap: &mut Vec<(f64, u32)>) {
        heap.clear();
        let mut stack = [0u32; 96];
        let mut sp = 1;
        while sp > 0 {
            sp -= 1;
            let n = &self.nodes[stack[sp] as usize];
            if heap.len() == k && Self::box_d2(n, q) >= heap[0].0 {
                continue;
            }
            if n.left == NONE {
                for s in n.start..n.end {
                    let p = self.pts[s as usize];
                    let (dx, dy) = (q.0 - p.0, q.1 - p.1);
                    let d2 = dx * dx + dy * dy;
                    if heap.len() < k {
                        heap.push((d2, s));
                        sift_up(heap);
                    } else if d2 < heap[0].0 {
                        heap[0] = (d2, s);
                        sift_down(heap);
                    }
                }
                continue;
            }
            let (l, r) = (n.left, n.right);
            let (dl, dr) = (Self::box_d2(&self.nodes[l as usize], q), Self::box_d2(&self.nodes[r as usize], q));
            let (far, near) = if dl <= dr { (r, l) } else { (l, r) };
            stack[sp] = far;
            stack[sp + 1] = near;
            sp += 2;
        }
    }

    /// `regime._attribute(tree, H, pts, k=64)` without numpy's order: per point, among its k
    /// nearest, the original index with the largest `H - d`. In parallel, collected in order.
    pub fn attribute(&self, h: &[f64], pts: &[Pt], k: usize) -> Vec<usize> {
        let k = k.min(self.len());
        if k == 0 {
            return vec![0; pts.len()];
        }
        pts.par_iter().map_init(|| Vec::with_capacity(k), |heap, &q| {
            self.knn(q, k, heap);
            let mut best = (f64::NEG_INFINITY, usize::MAX);
            for &(d2, s) in heap.iter() {
                let j = self.ids[s as usize] as usize;
                let v = h[j] - d2.sqrt();
                if v > best.0 || (v == best.0 && j < best.1) {
                    best = (v, j);
                }
            }
            best.1
        }).collect()
    }
}

fn sift_up(h: &mut [(f64, u32)]) {
    let mut i = h.len() - 1;
    while i > 0 {
        let p = (i - 1) / 2;
        if h[p].0 >= h[i].0 {
            break;
        }
        h.swap(p, i);
        i = p;
    }
}

fn sift_down(h: &mut [(f64, u32)]) {
    let n = h.len();
    let mut i = 0;
    loop {
        let (l, r) = (2 * i + 1, 2 * i + 2);
        let mut m = i;
        if l < n && h[l].0 > h[m].0 {
            m = l;
        }
        if r < n && h[r].0 > h[m].0 {
            m = r;
        }
        if m == i {
            break;
        }
        h.swap(i, m);
        i = m;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn knn_matches_brute_force() {
        let mut r = crate::gesture::nprandom::Rng::from_int(7);
        let pts: Vec<Pt> = (0..3000).map(|_| (r.random() * 50.0, r.random() * 30.0)).collect();
        let t = Tree::new(&pts);
        let mut heap = Vec::new();
        for i in 0..200 {
            let q = (i as f64 * 0.25, (i % 30) as f64);
            t.knn(q, 64, &mut heap);
            let mut got: Vec<f64> = heap.iter().map(|x| x.0).collect();
            got.sort_by(f64::total_cmp);
            let mut all: Vec<f64> = pts.iter().map(|p| (q.0 - p.0).powi(2) + (q.1 - p.1).powi(2)).collect();
            all.sort_by(f64::total_cmp);
            assert_eq!(got, all[..64].to_vec());
        }
    }

    #[test]
    fn hull_of_a_square_with_inner_points() {
        let r = hull_ring(vec![(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0), (0.5, 0.5), (0.5, 0.0)]).unwrap();
        assert_eq!(r.len(), 5);
        assert_eq!(r[0], r[4]);
    }
}

// ---------------------------------------------------------------------------
// the nib renderer (`regime.py`)
// ---------------------------------------------------------------------------


/// `regime._fill_paths(G, F, pen, samples)`, fast: every inset level is eroded from G itself
/// (`G.buffer(-depth)`, the same region as the exact path's chain of `-pen` erosions, up to the
/// arcs' vertices), in parallel batches; the rings of all levels are attributed in parallel by
/// [`Tree::attribute`], and everything is collected in the exact path's order.
pub fn fill_paths(g: &Geom, f: &Geom, pen: f64, samples: &[super::regime::Sample]) -> Result<Vec<Vec<Pt>>, String> {
    use super::regime::{densify, plen, polys, ring, split_runs};
    use crate::geom::poly::{Buffer, GeomOps};
    let p: Vec<Pt> = samples.iter().flat_map(|s| s.p.iter().copied()).collect();
    let fw: Vec<f64> = samples.iter().flat_map(|s| s.f.iter().copied()).collect();
    let hh: Vec<f64> = samples.iter().flat_map(|s| s.h.iter().copied()).collect();
    let tree = Tree::new(&p);
    let fb = f.buffer(pen, &Buffer::METHOD)?;
    let round = Buffer::METHOD;
    // the levels: depth (k + 1) pen for k = 0.., up to the first empty one, then one half step;
    // at most 400 (the exact loop's cap)
    const BATCH: usize = 8;
    let gro = g.read_only();
    let mut levels: Vec<(f64, Geom)> = Vec::new();
    let mut k0 = 0;
    'outer: while k0 < 400 {
        let ks: Vec<usize> = (k0..(k0 + BATCH).min(400)).collect();
        let got: Vec<Result<Geom, String>> = ks.par_iter().map(|&k| gro.get().buffer(-((k + 1) as f64) * pen, &round)).collect();
        for (k, r) in ks.iter().zip(got) {
            let lv = r?;
            if lv.is_empty() {
                if *k > 0 {
                    let half = g.buffer(-(*k as f64 + 0.5) * pen, &round)?;
                    if !half.is_empty() && levels.len() < 400 {
                        levels.push((*k as f64 * pen + 0.5 * pen, half));
                    }
                }
                break 'outer;
            }
            levels.push(((*k + 1) as f64 * pen, lv));
        }
        k0 += BATCH;
    }
    // every ring of every level, in order
    let mut rings: Vec<(f64, Vec<Pt>)> = Vec::new();
    for (depth, cur) in &levels {
        for pl in polys(cur) {
            rings.push((*depth, pl.exterior().coords()));
            rings.extend(pl.interiors().iter().map(|r| (*depth, r.coords())));
        }
    }
    let fbr = fb.read_only();
    let per: Vec<Result<Vec<Vec<Pt>>, String>> = rings.par_iter().map(|(depth, rc)| {
        if !Geom::line_string(rc)?.intersects_plain(&fbr.get())? {
            return Ok(vec![]);
        }
        let c = densify(rc, 0.5 * pen);
        let j = tree.attribute(&hh, &c, 64);
        let keep: Vec<bool> = j.iter().map(|&jj| *depth >= (1.0 - fw[jj]) * hh[jj] - 1e-9).collect();
        if keep.iter().all(|&x| x) {
            return Ok(vec![ring(c)]);
        }
        let idx: Vec<usize> = (0..keep.len()).filter(|&i| keep[i]).collect();
        if idx.is_empty() {
            return Ok(vec![]);
        }
        let mut pieces: Vec<Vec<Pt>> = split_runs(&idx).iter().map(|s| s.iter().map(|&i| c[i]).collect()).collect();
        if keep[0] && keep[keep.len() - 1] && pieces.len() > 1 {
            let mut first = pieces.pop().unwrap();
            first.extend_from_slice(&pieces[0][1..]);
            let mut np = vec![first];
            np.extend(pieces.drain(1..));
            pieces = np;
        }
        Ok(pieces.into_iter().filter(|pc| plen(pc) > 2.0 * pen).collect())
    }).collect();
    let mut out = Vec::new();
    for r in per {
        out.extend(r?);
    }
    Ok(out)
}

// ---------------------------------------------------------------------------
// hand-drawn charts (`grammar.restyle`)
// ---------------------------------------------------------------------------

/// Before `kitdrawn::hand_drawn`'s loop: fit every stroke it will restyle, in parallel, into
/// `clothoid::fit_stroke`'s memo. A fit draws no random number and depends on its stroke alone, so
/// the loop then runs as before, its random stream untouched, and finds each fit made.
pub fn prefetch_fits(polys: &[Vec<Pt>], lo: Pt, k: f64, keep: f64) {
    let qs: Vec<Vec<Pt>> = polys.iter().filter_map(|p| {
        let l: f64 = p.windows(2).map(|w| ((w[1].0 - w[0].0).powi(2) + (w[1].1 - w[0].1).powi(2)).sqrt()).sum();
        if l < 1.5 {
            return None;
        }
        let q: Vec<Pt> = p.iter().map(|v| ((v.0 - lo.0) * k, (v.1 - lo.1) * k)).collect();
        let q = super::kitmachine::resample(&q, 1.0);
        (q.len() >= 6).then_some(q)
    }).collect();
    qs.par_iter().for_each(|q| {
        let _ = super::clothoid::fit_stroke(q, super::clothoid::restyle_sigma(q, keep));
    });
}

// ---------------------------------------------------------------------------
// GEOS work per piece, in parallel; discs without GEOS
// ---------------------------------------------------------------------------

/// `[g.buffer(d) for g in geoms]`: in parallel when fast (read-only views, collected in order),
/// one by one otherwise.
pub fn buffer_each(geoms: &[Geom], d: f64, b: &poly::Buffer) -> Result<Vec<Geom>, String> {
    use crate::geom::poly::GeomOps;
    if !on() {
        return geoms.iter().map(|g| g.buffer(d, b)).collect();
    }
    let ro: Vec<poly::ReadOnly> = geoms.iter().map(|g| g.read_only()).collect();
    let got: Vec<Result<Geom, String>> = ro.par_iter().map(|r| r.get().buffer(d, b)).collect();
    got.into_iter().collect()
}

/// `[LineString(p).buffer(d) for p in paths if len(p) >= 2]`, in parallel when fast.
pub fn buffer_lines(paths: &[Vec<Pt>], d: f64, b: &poly::Buffer) -> Result<Vec<Geom>, String> {
    use crate::geom::poly::GeomOps;
    let one = |p: &Vec<Pt>| Geom::line_string(p)?.buffer(d, b);
    let live: Vec<&Vec<Pt>> = paths.iter().filter(|p| p.len() >= 2).collect();
    if !on() {
        return live.into_iter().map(one).collect();
    }
    let got: Vec<Result<Geom, String>> = live.par_iter().map(|p| one(p)).collect();
    got.into_iter().collect()
}

/// The union of discs (centre, radius), each a regular polygon of `4 * quad_segs` sides as GEOS
/// buffers a point, made in Rust and joined by i_overlay (fast mode only).
pub fn disc_union(cx: &[f64], cy: &[f64], r: &[f64], quad_segs: usize) -> Result<Geom, String> {
    let n = 4 * quad_segs;
    let unit: Vec<Pt> = (0..n).map(|i| {
        let t = -2.0 * std::f64::consts::PI * i as f64 / n as f64;
        (t.cos(), t.sin())
    }).collect();
    let shapes: Vec<Vec<Vec<Pt>>> = (0..cx.len()).filter(|&i| r[i] > 0.0).map(|i| {
        let mut ring: Vec<Pt> = unit.iter().map(|&(c, s)| (cx[i] + r[i] * c, cy[i] + r[i] * s)).collect();
        ring.push(ring[0]);
        vec![ring]
    }).collect();
    match gf::to_geom(&gf::union_many(&shapes))? {
        Some(g) => Ok(g),
        None => poly::unary_union(std::iter::empty::<&Geom>()),
    }
}

/// `kitswell.sweep(C, r)`, fast: the discs (`4 * 12` sides, as GEOS buffers a point at quad_segs
/// 12) and the hulls of consecutive pairs made in Rust, in parallel; one i_overlay union.
pub fn sweep(c: &[Pt], r: &[f64]) -> Result<Geom, String> {
    let n = 48;
    let unit: Vec<Pt> = (0..n).map(|i| {
        let t = -2.0 * std::f64::consts::PI * i as f64 / n as f64;
        (t.cos(), t.sin())
    }).collect();
    let disc = |i: usize| -> Vec<Pt> { unit.iter().map(|&(x, y)| (c[i].0 + r[i] * x, c[i].1 + r[i] * y)).collect() };
    let shapes: Vec<Option<Vec<Vec<Pt>>>> = (0..c.len() - 1).into_par_iter().map(|i| {
        let mut p = disc(i);
        p.extend(disc(i + 1));
        hull_ring(p).map(|h| vec![h])
    }).collect();
    let shapes: Vec<Vec<Vec<Pt>>> = shapes.into_iter().flatten().collect();
    match gf::to_geom(&gf::union_many(&shapes))? {
        Some(g) => Ok(g),
        None => poly::unary_union(std::iter::empty::<&Geom>()),
    }
}

/// The lanes of `penrender.touch_up` after its hole is known: each hole's inward lanes are its own
/// (the same GEOS calls), so the holes run in parallel and are collected in order.
pub fn touch_up_lanes(hole: &Geom, pen: f64, min_area: f64) -> Result<Vec<Vec<Pt>>, String> {
    use super::penrender::LANE_SPACING;
    use super::regime::{polys, ring};
    use crate::geom::poly::{Buffer, GeomOps};
    let hs: Vec<Geom> = polys(hole).into_iter().filter(|h| h.area() >= min_area).collect();
    let per: Vec<Result<Vec<Vec<Pt>>, String>> = hs.into_par_iter().map(|h| {
        let mut out = Vec::new();
        let mut g = h.buffer(-0.3 * pen, &Buffer::METHOD)?;
        if g.is_empty() {
            g = h.buffer(-0.1 * pen, &Buffer::METHOD)?;
        }
        let mut k = 0;
        while !g.is_empty() && k < 100 {
            for p in polys(&g) {
                out.push(ring(p.exterior().coords()));
                out.extend(p.interiors().iter().map(|i| ring(i.coords())));
            }
            g = g.buffer(-LANE_SPACING * pen, &Buffer::METHOD)?;
            k += 1;
        }
        Ok(out)
    }).collect();
    let mut out = Vec::new();
    for r in per {
        out.extend(r?);
    }
    Ok(out.into_iter().filter(|o| o.len() >= 3).collect())
}

// ---------------------------------------------------------------------------
// a memo of rendered marks, for dial edits
// ---------------------------------------------------------------------------

/// A 128-bit content key: two FxHash streams over the same words.
pub struct Key(crate::fasthash::FxHasher, crate::fasthash::FxHasher);

impl Key {
    pub fn new(tag: &str) -> Key {
        use std::hash::Hasher;
        let mut k = Key(Default::default(), Default::default());
        k.1.write_u64(0x9E37_79B9_7F4A_7C15);
        k.str(tag);
        k
    }
    pub fn u(&mut self, v: u64) {
        use std::hash::Hasher;
        self.0.write_u64(v);
        self.1.write_u64(v.rotate_left(29) ^ 0xD6E8_FEB8_6659_FD93);
    }
    pub fn f(&mut self, v: f64) {
        self.u(v.to_bits());
    }
    pub fn fs(&mut self, v: &[f64]) {
        self.u(v.len() as u64);
        for &x in v {
            self.f(x);
        }
    }
    pub fn pts(&mut self, v: &[Pt]) {
        self.u(v.len() as u64);
        for &(x, y) in v {
            self.f(x);
            self.f(y);
        }
    }
    pub fn str(&mut self, s: &str) {
        self.u(s.len() as u64);
        for b in s.bytes() {
            self.u(b as u64);
        }
    }
    pub fn finish(&self) -> u128 {
        use std::hash::Hasher;
        (self.0.finish() as u128) << 64 | self.1.finish() as u128
    }
}

type Inks = std::sync::Arc<Vec<super::kit::Ink>>;

fn render_memo() -> &'static std::sync::Mutex<(crate::fasthash::FxHashMap<u128, Inks>, usize)> {
    static M: std::sync::OnceLock<std::sync::Mutex<(crate::fasthash::FxHashMap<u128, Inks>, usize)>> = std::sync::OnceLock::new();
    M.get_or_init(Default::default)
}

/// Inks a renderer made for exactly this mark before (fast mode only; the key covers every input
/// the renderer reads).
pub fn memo_get(key: u128) -> Option<Vec<super::kit::Ink>> {
    render_memo().lock().unwrap().0.get(&key).map(|v| (**v).clone())
}

/// Keep a mark's inks; the memo is emptied when it passes 4 million points (about 64 MB).
pub fn memo_put(key: u128, inks: &[super::kit::Ink]) {
    let pts: usize = inks.iter().map(|i| i.points.len()).sum();
    let mut g = render_memo().lock().unwrap();
    if g.1 + pts > 4_000_000 {
        g.0.clear();
        g.1 = 0;
    }
    g.1 += pts;
    g.0.insert(key, std::sync::Arc::new(inks.to_vec()));
}

/// The memo key of one mark under the `nib` renderer: every channel it reads, the style, the pen
/// and the voice role the inks carry.
pub fn nib_key(style: &str, pen: f64, m: &super::kit::Mark) -> u128 {
    let mut k = Key::new("nib");
    k.str(style);
    k.f(pen);
    k.str(m.meta.vrole.unwrap_or("-"));
    k.pts(&m.points);
    for c in ["r", "phi", "W", "M"] {
        k.fs(&m.chan(c));
    }
    k.finish()
}

/// Empty the render memo (a harness timing cold draws).
pub fn memo_clear() {
    let mut g = render_memo().lock().unwrap();
    g.0.clear();
    g.1 = 0;
}
