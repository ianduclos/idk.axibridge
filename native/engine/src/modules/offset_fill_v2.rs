//! `offset_fill_v2` <- axibridge/effects/offset_fill_v2.py (+ `_arcpoly.py`,
//! see [`super::arcpoly`])
//!
//! `offset_fill` with a tolerance-derived segment count, a level forest
//! (each component linked to the deeper components it intersects), and the
//! spiral: chains of single-child hole-free components joined into one stroke,
//! each lap easing toward its nearest point on the next ring. Same GEOS calls
//! in the same order; the shapely ufunc loops (`line_interpolate_point`,
//! `line_locate_point`, `covers` over point arrays) are one call per element.

use crate::context::EffectContext;
use rayon::prelude::*;

use super::arcpoly;
use super::offset_anchor;
use crate::geom::poly::{self, Buffer, Cap, Geom, GeomLike, GeomOps, Join, ReadOnly, POLYGON};
use crate::geom::{is_closed, Path, Pt};
use crate::params::{ge_le, FromParams, Params};
use crate::pyfloat;
use crate::registry::EffectModule;

const MITRE_LIMIT: f64 = 3.0;
const TAIL_STEPS: usize = 6;
const MIN_RING_LEN: f64 = 0.05;
const MIN_ROUND_R: f64 = 0.05;
const MIN_TAIL_GAP: f64 = 0.5;
const MAX_SPIRAL_POINTS: i64 = 20_000;
const BLEND_BACKOFF: usize = 4;
const EPS_U: f64 = 1e-9;
const MAX_QUAD_SEGS: i64 = 64;

#[derive(Clone, Copy, PartialEq)]
pub enum Engine {
    Shapely,
    Arc,
}

pub struct OffsetFillV2Params {
    pub spacing: f64,
    pub max_rings: i64,
    pub engine: Engine,
    pub join: Join,
    pub round_center: f64,
    pub outline: bool,
    pub medial_tail: bool,
    pub spiral: bool,
    pub blend: f64,
    pub simplify: f64,
    pub tolerance: f64,
    pub pos_eq_eps: f64,
    pub offset_dist_eps: f64,
    pub slice_join_eps: f64,
}

impl FromParams for OffsetFillV2Params {
    fn read(r: &mut Params) -> Result<Self, String> {
        Ok(OffsetFillV2Params {
            spacing: r.float("spacing", 2.0, ge_le(0.2, 20.0))?,
            max_rings: r.int("max_rings", 24, ge_le(1.0, 200.0))?,
            engine: match r.choice("engine", "shapely", &["shapely", "arc"])?.as_str() {
                "arc" => Engine::Arc,
                _ => Engine::Shapely,
            },
            join: match r.choice("join_style", "mitre", &["mitre", "round", "bevel"])?.as_str() {
                "round" => Join::Round,
                "bevel" => Join::Bevel,
                _ => Join::Mitre,
            },
            round_center: r.float("round_center", 0.0, ge_le(0.0, 1.0))?,
            outline: r.bool("outline", true)?,
            medial_tail: r.bool("medial_tail", true)?,
            spiral: r.bool("spiral", true)?,
            blend: r.float("blend", 0.5, ge_le(0.0, 1.0))?,
            simplify: r.float("simplify", 0.05, ge_le(0.0, 1.0))?,
            tolerance: r.float("tolerance", 0.05, ge_le(0.005, 1.0))?,
            pos_eq_eps: r.float("pos_eq_eps", 1e-5, ge_le(1e-9, 1e-2))?,
            offset_dist_eps: r.float("offset_dist_eps", 1e-4, ge_le(1e-9, 1e-2))?,
            slice_join_eps: r.float("slice_join_eps", 1e-4, ge_le(1e-9, 1e-2))?,
        })
    }
}

type P = OffsetFillV2Params;

/// `_quad_segs(radius, tol)`
fn quad_segs(radius: f64, tol: f64) -> Result<i32, String> {
    if radius <= tol {
        return Ok(1);
    }
    let a = 2.0 * (1.0 - tol / radius).acos();
    if a == 0.0 {
        return Err("ZeroDivisionError: float division by zero".into());
    }
    let c = ((std::f64::consts::PI / 2.0) / a).ceil();
    // max(1, min(64, ceil(...))): an int compare in Python
    let c = if c > MAX_QUAD_SEGS as f64 { MAX_QUAD_SEGS } else { c as i64 };
    Ok(c.max(1) as i32)
}

/// `_erode(poly, d)`: `poly.buffer(-d, quad_segs=_quad_segs(d), join_style, mitre_limit=3)`
fn erode(g: &impl GeomOps, d: f64, p: &P) -> Result<Geom, String> {
    g.buffer(-d, &Buffer { quad_segs: quad_segs(d, p.tolerance)?, cap: Cap::Round, join: p.join,
                           mitre_limit: MITRE_LIMIT, single_sided: false })
}

/// `_polygons`: the non-empty polygons of a result, as owned clones.
fn polygons(g: &impl GeomLike) -> Vec<Geom> {
    if g.is_empty() {
        return Vec::new();
    }
    g.parts().into_iter().filter(|q| q.type_id() == POLYGON && !q.is_empty()).map(|q| q.to_owned_geom()).collect()
}

/// `_arc_rings(ring, distance)`
fn arc_rings(ring: &impl GeomLike, distance: f64, p: &P) -> Result<Vec<Geom>, String> {
    if distance == 0.0 {
        return Ok(vec![Geom::polygon(&ring.coords())?]);
    }
    let fitted = arcpoly::fit_contour(&ring.coords(), p.tolerance, true);
    let mut out = Vec::new();
    for lp in arcpoly::offset_contour(&fitted, distance, p.tolerance, p.offset_dist_eps)? {
        let mut g = Geom::polygon(&arcpoly::flatten(&lp, p.tolerance)?)?;
        if !g.is_valid()? {
            g = g.buffer(0.0, &Buffer::METHOD)?;
        }
        out.extend(polygons(&g));
    }
    Ok(out)
}

/// `_arc_erode(geom, distance)`
fn arc_erode(geom: &impl GeomLike, distance: f64, p: &P) -> Result<Geom, String> {
    let mut out = Vec::new();
    for pg in polygons(geom) {
        let pg = pg.orient_polygons(false)?;
        let parts = arc_rings(&pg.exterior(), distance, p)?;
        if parts.is_empty() {
            continue;
        }
        let mut shape = poly::unary_union(&parts)?;
        let mut holes = Vec::new();
        for ring in pg.interiors() {
            holes.extend(arc_rings(&ring, distance, p)?);
        }
        if !holes.is_empty() {
            shape = shape.difference(&poly::unary_union(&holes)?)?;
        }
        out.extend(polygons(&shape));
    }
    if out.is_empty() {
        // `Polygon()`
        Geom::polygon_from_rings(&[], &[])
    } else {
        poly::unary_union(&out)
    }
}

fn erode_any(g: &impl GeomOps, d: f64, p: &P) -> Result<Geom, String> {
    if p.engine == Engine::Arc { arc_erode(g, d, p) } else { erode(g, d, p) }
}

/// `_level(region, depth)`, with the region's erosion `er(x)` given
/// (`erode_any(region, x)` on the reference route, an anchor's erosion on
/// the anchored one)
fn level(er: &dyn Fn(f64) -> Result<Geom, String>, depth: f64, p: &P) -> Result<Vec<Geom>, String> {
    if p.round_center <= 0.0 {
        return Ok(polygons(&er(depth)?));
    }
    let mut r = p.round_center * depth;
    while r > MIN_ROUND_R {
        let eroded = er(depth + r)?;
        if !eroded.is_empty() {
            if p.engine == Engine::Arc {
                return Ok(polygons(&arc_erode(&eroded, -r, p)?));
            }
            let open = Buffer { quad_segs: quad_segs(r, p.tolerance)?, join: Join::Round, ..Buffer::METHOD };
            return Ok(polygons(&eroded.buffer(r, &open)?));
        }
        r /= 2.0;
    }
    Ok(polygons(&er(depth)?))
}

/// `_rings(poly)`
fn rings(pg: &impl GeomOps, p: &P) -> Result<Vec<Vec<Pt>>, String> {
    let mut out = Vec::new();
    let mut all = vec![pg.exterior()];
    all.extend(pg.interiors());
    for ring in all {
        let (mut pts, len) = if p.simplify > 0.0 {
            let line = ring.simplify(p.simplify)?;
            (line.coords(), line.length())
        } else {
            (ring.coords(), ring.length())
        };
        if pts.len() < 4 || len < MIN_RING_LEN {
            continue;
        }
        if pts[0] != pts[pts.len() - 1] {
            pts.push(pts[0]);
        }
        out.push(pts);
    }
    Ok(out)
}

/// `_medial_poly(poly)` (always the shapely erosion, as in Python)
fn medial_poly(pg: &impl GeomOps, p: &P) -> Result<Option<Geom>, String> {
    let (mut lo, mut hi) = (0.0f64, p.spacing);
    let mut best: Option<Geom> = None;
    for _ in 0..TAIL_STEPS {
        let mid = (lo + hi) / 2.0;
        let found = polygons(&erode(pg, mid, p)?);
        if found.is_empty() {
            hi = mid;
        } else {
            let mut bi = 0;
            let mut ba = found[0].area();
            for (i, g) in found.iter().enumerate().skip(1) {
                let a = g.area();
                if a > ba {
                    ba = a;
                    bi = i;
                }
            }
            best = Some(found.into_iter().nth(bi).unwrap());
            lo = mid;
        }
    }
    Ok(match best {
        Some(b) if lo >= MIN_TAIL_GAP * p.spacing => Some(b),
        _ => None,
    })
}

fn medial_tail(pg: &impl GeomOps, p: &P) -> Result<Vec<Vec<Pt>>, String> {
    match medial_poly(pg, p)? {
        Some(b) => rings(&b, p),
        None => Ok(Vec::new()),
    }
}

// -- the level forest ----------------------------------------------------------

struct Node {
    poly: Geom,
    children: Vec<usize>,
}

/// `_monotone(deeper, above)`
fn monotone(deeper: Vec<Geom>, above: &[usize], nodes: &[Node], p: &P) -> Result<Vec<Geom>, String> {
    if p.engine != Engine::Arc || p.round_center > 0.0 || deeper.is_empty() {
        return Ok(deeper);
    }
    if above.is_empty() {
        return Ok(Vec::new());
    }
    let ceiling = poly::unary_union(above.iter().map(|&i| &nodes[i].poly))?;
    let floor = pyfloat::pow(p.tolerance, 2.0);
    let mut out = Vec::new();
    for g in &deeper {
        let clipped = g.intersection(&ceiling)?;
        out.extend(polygons(&clipped).into_iter().filter(|q| q.area() > floor));
    }
    Ok(out)
}

/// `_forest(region)`: (node arena, levels of node indices)
fn forest(region: &Geom, p: &P) -> Result<(Vec<Node>, Vec<Vec<usize>>), String> {
    let mut nodes: Vec<Node> = Vec::new();
    let mut levels: Vec<Vec<usize>> = Vec::new();
    let first: Vec<usize> = polygons(region).into_iter().map(|g| {
        nodes.push(Node { poly: g, children: Vec::new() });
        nodes.len() - 1
    }).collect();
    levels.push(first);
    // every level is an erosion of the same region, independent of the
    // others: batches of levels run in parallel (as offset_fill's O1), and
    // are consumed in order; levels past the first empty one are discarded
    // with their errors. `_monotone` stays sequential (it reads the level
    // above).
    //
    // rsoff: the shapely engine erodes from anchors unless
    // `AXENGINE_OFFSET=geos` (`offset_anchor`); the arc engine keeps its own
    // offsetter from the region.
    let nt = rayon::current_num_threads().max(1) as i64;
    let region_ro = region.read_only();
    let anchors = if p.engine == Engine::Shapely && offset_anchor::anchored_on()
        && offset_anchor::composes(p.join, offset_anchor::ROUND_MIN_SEGS) {
        let max_depth = p.max_rings as f64 * p.spacing * (1.0 + p.round_center);
        let eps = offset_anchor::ANCHOR_EPS_MM.min(p.tolerance / 4.0);
        let tag = format!("offset_fill_v2/{}/{:?}/{}", p.tolerance.to_bits(), p.join as i32, MITRE_LIMIT);
        Some(offset_anchor::anchors_for(&tag, region, max_depth, eps, |g, d| erode(g, d, p))?)
    } else {
        None
    };
    let er = |x: f64| -> Result<Geom, String> {
        match &anchors {
            Some(a) => a.erode_at(x, |g, d| erode(g, d, p)),
            None => erode_any(&region_ro.get(), x, p),
        }
    };
    let mut pending: std::collections::VecDeque<Result<Vec<Geom>, String>> = Default::default();
    let mut next_k = 1i64;
    // rsoff (both routes, identical): unless `_monotone` reads the links'
    // level (the arc engine, sharp), linking does not feed back into the
    // levels, so the links are made after the loop, in parallel
    let defer = p.engine != Engine::Arc || p.round_center > 0.0;
    let mut jobs: Vec<(usize, usize, usize)> = Vec::new();
    for _k in 1..=p.max_rings {
        if pending.is_empty() {
            let k1 = (next_k + nt - 1).min(p.max_rings);
            let batch: Vec<Result<Vec<Geom>, String>> = (next_k..=k1).into_par_iter()
                .map(|k| level(&er, k as f64 * p.spacing, p)).collect();
            pending.extend(batch);
            next_k = k1 + 1;
        }
        let deeper = match pending.pop_front().unwrap() {
            Ok(d) => d,
            Err(e) => {
                // the sequential order: the links of the levels above first
                link(&mut nodes, &jobs)?;
                return Err(e);
            }
        };
        let above = levels.last().unwrap().clone();
        let deeper = monotone(deeper, &above, &nodes, p)?;
        let start = nodes.len();
        for g in deeper {
            nodes.push(Node { poly: g, children: Vec::new() });
        }
        let new: Vec<usize> = (start..nodes.len()).collect();
        for &parent in &above {
            jobs.push((parent, start, nodes.len()));
        }
        if !defer {
            link(&mut nodes, &jobs)?;
            jobs.clear();
        }
        if new.is_empty() {
            break;
        }
        levels.push(new);
    }
    link(&mut nodes, &jobs)?;
    Ok((nodes, levels))
}

/// The parent -> children links (`n.poly.intersects(parent.poly)`, neither
/// prepared: the plain call) of `jobs` = (parent, first new node, end), in
/// parallel, assigned in job order (the first error is the sequential one).
fn link(nodes: &mut [Node], jobs: &[(usize, usize, usize)]) -> Result<(), String> {
    if jobs.is_empty() {
        return Ok(());
    }
    let ro: Vec<ReadOnly> = nodes.iter().map(|n| n.poly.read_only()).collect();
    let res: Vec<Result<Vec<usize>, String>> = jobs.par_iter().map(|&(parent, a, b)| {
        let mut ch = Vec::new();
        for n in a..b {
            if ro[n].get().intersects_plain(&ro[parent].get())? {
                ch.push(n);
            }
        }
        Ok(ch)
    }).collect();
    drop(ro);
    for (&(parent, _, _), r) in jobs.iter().zip(res) {
        nodes[parent].children = r?;
    }
    Ok(())
}

fn chain(node: usize, nodes: &[Node]) -> Vec<usize> {
    if !nodes[node].poly.interiors().is_empty() {
        return vec![node];
    }
    let mut c = vec![node];
    while nodes[*c.last().unwrap()].children.len() == 1 {
        let nxt = nodes[*c.last().unwrap()].children[0];
        if !nodes[nxt].poly.interiors().is_empty() {
            break;
        }
        c.push(nxt);
    }
    c
}

// -- the spiral ----------------------------------------------------------------

fn xy(g: &Geom) -> Pt {
    let c = g.coords();
    if c.is_empty() { (f64::NAN, f64::NAN) } else { c[0] }
}

/// `_nearest(ring, pt)`
fn nearest(ring: &impl GeomOps, pt: Pt) -> Result<Pt, String> {
    let d = ring.project(&Geom::point(pt.0, pt.1))?;
    Ok(xy(&ring.interpolate(d)?))
}

/// GEOS 3.13.1's `GEOSProject` (`LengthIndexOfPoint::indexOfFromStart(pt,
/// -1)`) on one ring, operation for operation: the FIRST segment at the
/// strictly smallest `Distance::pointToSegment` wins, and its measure is the
/// running sum of segment lengths (accumulated in order) plus the clamped
/// `projectionFactor` times the length. rsoff: the spiral's easing projects
/// every sample onto the next ring, which was most of offset_fill_v2's time
/// once the erosions were cheap; GEOS walks the whole ring per call through
/// its `LinearIterator`. Here the segments are bucketed in a grid: a query
/// visits cells outward until no unvisited segment can be as near as the
/// best found (with a relative margin far above the formula's rounding), then
/// takes the minimum over every visited segment with GEOS's tie rule (lowest
/// index), so the answer is GEOS's.
struct Projector {
    pts: Vec<Pt>,
    /// segment i's start measure (GEOS's running `segmentStartMeasure`)
    start: Vec<f64>,
    len: Vec<f64>,
    x0: f64,
    y0: f64,
    cw: f64,
    ch: f64,
    nx: usize,
    ny: usize,
    cells: Vec<Vec<u32>>,
}

#[inline]
fn pdist(a: Pt, b: Pt) -> f64 {
    let (dx, dy) = (a.0 - b.0, a.1 - b.1);
    (dx * dx + dy * dy).sqrt()
}

/// `Distance::pointToSegment(p, A, B)`
#[inline]
fn seg_dist(q: Pt, a: Pt, b: Pt) -> f64 {
    let (px, py) = q;
    if a == b {
        return pdist(q, a);
    }
    let r = ((px - a.0) * (b.0 - a.0) + (py - a.1) * (b.1 - a.1))
        / ((b.0 - a.0) * (b.0 - a.0) + (b.1 - a.1) * (b.1 - a.1));
    if r <= 0.0 {
        pdist(q, a)
    } else if r >= 1.0 {
        pdist(q, b)
    } else {
        let s = ((a.1 - py) * (b.0 - a.0) - (a.0 - px) * (b.1 - a.1))
            / ((b.0 - a.0) * (b.0 - a.0) + (b.1 - a.1) * (b.1 - a.1));
        s.abs() * ((b.0 - a.0) * (b.0 - a.0) + (b.1 - a.1) * (b.1 - a.1)).sqrt()
    }
}

impl Projector {
    fn new(pts: Vec<Pt>) -> Projector {
        let n = pts.len().saturating_sub(1);
        let mut start = Vec::with_capacity(n);
        let mut len = Vec::with_capacity(n);
        let mut acc = 0.0f64;
        let (mut x0, mut y0, mut x1, mut y1) = (f64::INFINITY, f64::INFINITY, f64::NEG_INFINITY, f64::NEG_INFINITY);
        for w in pts.windows(2) {
            let l = pdist(w[0], w[1]); // LineSegment::getLength: p0.distance(p1)
            start.push(acc);
            len.push(l);
            acc += l;
        }
        for &(x, y) in &pts {
            x0 = x0.min(x);
            y0 = y0.min(y);
            x1 = x1.max(x);
            y1 = y1.max(y);
        }
        let finite = x0.is_finite() && y0.is_finite() && x1.is_finite() && y1.is_finite();
        let side = if finite && n >= 64 { ((n as f64).sqrt() as usize).clamp(1, 256) } else { 1 };
        let cw = if x1 > x0 { (x1 - x0) / side as f64 } else { 1.0 };
        let ch = if y1 > y0 { (y1 - y0) / side as f64 } else { 1.0 };
        let mut pr = Projector { pts, start, len, x0, y0, cw, ch, nx: side, ny: side, cells: vec![Vec::new(); side * side] };
        if side > 1 {
            for i in 0..n {
                let (a, b) = (pr.pts[i], pr.pts[i + 1]);
                let (ca, ra) = pr.cell(a.0.min(b.0), a.1.min(b.1));
                let (cb, rb) = pr.cell(a.0.max(b.0), a.1.max(b.1));
                for r in ra..=rb {
                    for c in ca..=cb {
                        pr.cells[r * pr.nx + c].push(i as u32);
                    }
                }
            }
        }
        pr
    }

    fn cell(&self, x: f64, y: f64) -> (usize, usize) {
        let c = (((x - self.x0) / self.cw) as isize).clamp(0, self.nx as isize - 1) as usize;
        let r = (((y - self.y0) / self.ch) as isize).clamp(0, self.ny as isize - 1) as usize;
        (c, r)
    }

    /// GEOS's measure of segment `i` for `q` (`segmentNearestMeasure`).
    fn measure(&self, i: usize, q: Pt) -> f64 {
        let (a, b) = (self.pts[i], self.pts[i + 1]);
        let pf = if q == a {
            0.0
        } else if q == b {
            1.0
        } else if a == b {
            0.0
        } else {
            let (dx, dy) = (b.0 - a.0, b.1 - a.1);
            ((q.0 - a.0) * dx + (q.1 - a.1) * dy) / (dx * dx + dy * dy)
        };
        let (st, l) = (self.start[i], self.len[i]);
        if pf <= 0.0 { st } else if pf <= 1.0 { st + pf * l } else { st + l }
    }

    /// The linear scan, as GEOS runs it.
    fn project_scan(&self, q: Pt) -> f64 {
        let mut min_distance = f64::INFINITY;
        let mut pt_measure = -1.0f64;
        for i in 0..self.len.len() {
            let d = seg_dist(q, self.pts[i], self.pts[i + 1]);
            if d < min_distance {
                let m = self.measure(i, q);
                if m > -1.0 {
                    pt_measure = m;
                    min_distance = d;
                }
            }
        }
        pt_measure
    }

    fn project(&self, q: Pt) -> f64 {
        if self.nx == 1 || !(q.0.is_finite() && q.1.is_finite()) {
            return self.project_scan(q);
        }
        let (qc, qr) = self.cell(q.0, q.1);
        let mut seen: Vec<u32> = Vec::new();
        let mut best = f64::INFINITY;
        let mut rad = 0usize;
        loop {
            let (c0, c1) = (qc.saturating_sub(rad), (qc + rad).min(self.nx - 1));
            let (r0, r1) = (qr.saturating_sub(rad), (qr + rad).min(self.ny - 1));
            for r in r0..=r1 {
                for c in c0..=c1 {
                    // only the new ring of cells (at a clamped edge an old
                    // row may come round again: `seen` is deduplicated)
                    if rad > 0 && !(r == qr.saturating_sub(rad) || r == qr + rad || c == qc.saturating_sub(rad) || c == qc + rad) {
                        continue;
                    }
                    for &i in &self.cells[r * self.nx + c] {
                        seen.push(i);
                        let i = i as usize;
                        let d = seg_dist(q, self.pts[i], self.pts[i + 1]);
                        if d < best {
                            best = d;
                        }
                    }
                }
            }
            let whole = c0 == 0 && r0 == 0 && c1 == self.nx - 1 && r1 == self.ny - 1;
            if whole {
                break;
            }
            // nearest the unvisited cells can be: every one lies beyond an
            // open side of the block, so the least distance from q to the
            // half-planes past those sides (q may lie outside the grid)
            let (bx0, by0) = (self.x0 + c0 as f64 * self.cw, self.y0 + r0 as f64 * self.ch);
            let (bx1, by1) = (self.x0 + (c1 + 1) as f64 * self.cw, self.y0 + (r1 + 1) as f64 * self.ch);
            let mut lb = f64::INFINITY;
            if c0 > 0 { lb = lb.min((q.0 - bx0).max(0.0)); }
            if c1 < self.nx - 1 { lb = lb.min((bx1 - q.0).max(0.0)); }
            if r0 > 0 { lb = lb.min((q.1 - by0).max(0.0)); }
            if r1 < self.ny - 1 { lb = lb.min((by1 - q.1).max(0.0)); }
            if best < lb * (1.0 - 1e-9) - 1e-9 {
                break;
            }
            rad += 1;
        }
        // GEOS's rule over the candidates: lowest index at the smallest distance
        // (`AXENGINE_PROJECT_CHECK=1`: also run the full scan and panic on a
        // difference; a test switch)
        seen.sort_unstable();
        seen.dedup();
        let mut min_distance = f64::INFINITY;
        let mut pt_measure = -1.0f64;
        for &i in &seen {
            let i = i as usize;
            let d = seg_dist(q, self.pts[i], self.pts[i + 1]);
            if d < min_distance {
                let m = self.measure(i, q);
                if m > -1.0 {
                    pt_measure = m;
                    min_distance = d;
                }
            }
        }
        if project_check() {
            let full = self.project_scan(q);
            assert!(full.to_bits() == pt_measure.to_bits(), "Projector: {} != scan {} at {:?}", pt_measure, full, q);
        }
        pt_measure
    }
}

impl Projector {
    /// GEOS 3.13.1's `GEOSInterpolate` (`LengthLocationMap::getLocation`,
    /// then `LinearLocation::getCoordinate`) on this ring: the first segment
    /// whose running end `total + segLen` passes the length, at fraction
    /// `(length - total) / segLen` (`pointAlongSegmentByFraction`); a
    /// negative length counts back from the end (`getLength() + length`);
    /// none passing gives the last point. The running ends only grow, so the
    /// first one is found by bisection.
    fn interpolate(&self, d: f64) -> Pt {
        let n = self.len.len();
        let length = if d < 0.0 {
            // Geometry::getLength (Length::ofLine): the same running sum
            let total = if n == 0 { 0.0 } else { self.start[n - 1] + self.len[n - 1] };
            total + d
        } else {
            d
        };
        if !(length > 0.0) {
            // `length <= 0.0`: LinearLocation() is the first point (a NaN
            // length is not <= 0 and falls through to the end below)
            if length <= 0.0 {
                return self.pts[0];
            }
        }
        let (mut lo, mut hi) = (0usize, n);
        while lo < hi {
            let mid = (lo + hi) / 2;
            if self.start[mid] + self.len[mid] > length {
                hi = mid;
            } else {
                lo = mid + 1;
            }
        }
        let i = lo;
        if i >= n {
            return *self.pts.last().unwrap();
        }
        let frac = (length - self.start[i]) / self.len[i];
        let (p0, p1) = (self.pts[i], self.pts[i + 1]);
        if frac <= 0.0 {
            return p0;
        }
        if frac >= 1.0 {
            return p1;
        }
        ((p1.0 - p0.0) * frac + p0.0, (p1.1 - p0.1) * frac + p0.1)
    }
}

impl Projector {
    /// `interpolate`, cross-checked against GEOS under `AXENGINE_PROJECT_CHECK=1`.
    fn interpolate_checked(&self, d: f64, line: &Geom) -> Result<Pt, String> {
        let q = self.interpolate(d);
        if project_check() {
            let g = xy(&line.interpolate(d)?);
            assert!(g.0.to_bits() == q.0.to_bits() && g.1.to_bits() == q.1.to_bits(),
                    "Projector::interpolate {:?} != GEOS {:?} at {}", q, g, d);
        }
        Ok(q)
    }
}

fn project_check() -> bool {
    static F: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *F.get_or_init(|| std::env::var("AXENGINE_PROJECT_CHECK").map(|v| v == "1").unwrap_or(false))
}

/// `_blend_steps(rings)`
fn blend_steps(rings: &[Geom], p: &P) -> Vec<f64> {
    if p.blend <= 0.0 {
        return vec![0.0; rings.len()];
    }
    let two_pi = 2.0 * std::f64::consts::PI;
    let mut steps: Vec<f64> = rings.iter()
        .map(|r| (8.0 * p.tolerance * pyfloat::max(r.length() / two_pi, p.tolerance)).sqrt()).collect();
    let ncoords: i64 = rings.iter().map(|r| r.coords().len() as i64).sum();
    let budget = 1i64.max(MAX_SPIRAL_POINTS - ncoords);
    let k = rings.len().saturating_sub(1);
    let est = pyfloat::sum(rings[..k].iter().zip(&steps[..k]).map(|(r, s)| r.length() * p.blend / s));
    if est > budget as f64 {
        let f = est / budget as f64;
        steps = steps.into_iter().map(|s| s * f).collect();
    }
    steps
}

/// `_ring_samples(ring, start, extra_from, step)`
fn ring_samples(ring: &Geom, start: Pt, extra_from: f64, step: f64) -> Result<Vec<(f64, Pt)>, String> {
    let mut coords = ring.coords();
    if coords[0] != coords[coords.len() - 1] {
        coords.push(coords[0]);
    }
    let length = ring.length();
    let origin = ring.project(&Geom::point(start.0, start.1))?;
    let mut out: Vec<(f64, Pt)> = vec![(0.0, start), (length, start)];
    let mut run = 0.0;
    for w in coords.windows(2) {
        let (a, b) = (w[0], w[1]);
        let u = pyfloat::fmod(run - origin, length);
        if EPS_U < u && u < length - EPS_U {
            out.push((u, a));
        }
        run += pyfloat::dist(a, b);
    }
    if step > 0.0 {
        let n = pyfloat::int((length - EPS_U - extra_from) / step);
        if n > 0 {
            // GEOS's interpolate, bisected (`Projector::interpolate`)
            let pj = if coords.len() >= 2 && ring.coords().len() >= 2 { Some(Projector::new(ring.coords())) } else { None };
            for i in 1..=n {
                let u = extra_from + step * i as f64;
                let at = pyfloat::fmod(origin + u, length);
                let q = match &pj { Some(pj) => pj.interpolate_checked(at, ring)?, None => xy(&ring.interpolate(at)?) };
                out.push((u, q));
            }
        }
    }
    // list.sort(key=u): stable
    out.sort_by(|a, b| a.0.partial_cmp(&b.0).unwrap_or(std::cmp::Ordering::Equal));
    Ok(out)
}

/// `_turn(ring, start, nxt, poly, step)`
fn turn(ring: &Geom, start: Pt, nxt: Option<&Geom>, pg: &Geom, p: &P, step: f64) -> Result<Vec<Pt>, String> {
    let length = ring.length();
    if length <= 0.0 {
        return Ok(Vec::new());
    }
    let blend = if nxt.is_some() { p.blend } else { 0.0 };
    let start_at = length * (1.0 - blend);
    let samples = ring_samples(ring, start, start_at, if blend > 0.0 { step } else { 0.0 })?;
    if blend <= 0.0 {
        return Ok(samples.into_iter().map(|(_, q)| q).collect());
    }
    let nxt = nxt.unwrap();
    let mut head: Vec<Pt> = samples.iter().filter(|(u, _)| *u <= start_at).map(|(_, q)| *q).collect();
    let easing: Vec<(f64, Pt)> = samples.into_iter().filter(|(u, _)| *u > start_at).collect();
    if easing.is_empty() {
        return Ok(head);
    }
    let mut moved = Vec::with_capacity(easing.len());
    let mut info = Vec::with_capacity(easing.len());
    let nxt_pts = nxt.coords();
    let proj = if nxt_pts.len() >= 2 { Some(Projector::new(nxt_pts)) } else { None };
    for &(u, src) in &easing {
        let w = blend * (u - start_at) / (length - start_at);
        let d = match &proj {
            Some(pj) => {
                let d = pj.project(src);
                if project_check() {
                    let g = nxt.project(&Geom::point(src.0, src.1))?;
                    assert!(g.to_bits() == d.to_bits(), "Projector::project {} != GEOS {} at {:?}", d, g, src);
                }
                d
            }
            None => nxt.project(&Geom::point(src.0, src.1))?,
        };
        let dst = match &proj { Some(pj) => pj.interpolate_checked(d, nxt)?, None => xy(&nxt.interpolate(d)?) };
        moved.push((src.0 + (dst.0 - src.0) * w, src.1 + (dst.1 - src.1) * w));
        info.push((src, dst, w));
    }
    // `~shapely.covers(poly, points(moved))` (plain), then `prep(poly)` for
    // the scalar back-off of the points that failed
    // (rsoff: one prepared form for both; GEOS's plain and prepared point
    // covers decide with the same RayCrossingCounter)
    let cover = pg.prepared_ref();
    let mut outside = Vec::new();
    for (i, m) in moved.iter().enumerate() {
        if !cover.covers(&Geom::point(m.0, m.1))? {
            outside.push(i);
        }
    }
    if !outside.is_empty() {
        for i in outside {
            let (src, dst, w0) = info[i];
            let mut w = w0;
            let mut r = src;
            for _ in 0..BLEND_BACKOFF {
                let m = (src.0 + (dst.0 - src.0) * w, src.1 + (dst.1 - src.1) * w);
                if cover.covers(&Geom::point(m.0, m.1))? {
                    r = m;
                    break;
                }
                w /= 2.0;
            }
            moved[i] = r;
        }
    }
    head.extend(moved);
    Ok(head)
}

/// `_clean(pts)`
fn clean(pts: Vec<Pt>, p: &P) -> Result<Vec<Pt>, String> {
    let eps = p.pos_eq_eps;
    let mut out: Vec<Pt> = Vec::new();
    for q in pts {
        match out.last() {
            Some(l) if !((q.0 - l.0).abs() > eps || (q.1 - l.1).abs() > eps) => {}
            _ => out.push(q),
        }
    }
    if out.len() < 2 {
        return Ok(Vec::new());
    }
    if p.simplify > 0.0 {
        out = Geom::line_string(&out)?.simplify(p.simplify)?.coords();
    }
    Ok(out)
}

/// `_spiral(polys)`
fn spiral(polys: &[&Geom], p: &P) -> Result<Vec<Pt>, String> {
    let rings: Vec<Geom> = polys.iter().map(|g| g.orient_polygons(false).map(|o| o.exterior().to_owned_geom()))
        .collect::<Result<_, _>>()?;
    let c0 = rings[0].coords();
    // min(coords[:-1], key=(y, x)): the first minimum
    let mut seed = c0[0];
    for &c in &c0[1..c0.len() - 1] {
        if (c.1, c.0) < (seed.1, seed.0) {
            seed = c;
        }
    }
    let mut starts: Vec<Pt> = vec![seed];
    for ring in &rings[1..] {
        let s = nearest(ring, *starts.last().unwrap())?;
        starts.push(s);
    }
    let steps = blend_steps(&rings, p);
    // rsoff (both routes, identical): once the starts are fixed every lap's
    // turn is independent of the others, so the laps run in parallel (each
    // on its own copies of its ring, the next ring and its polygon) and are
    // joined in lap order; the first error is the sequential one.
    let ro_r: Vec<ReadOnly> = rings.iter().map(|g| g.read_only()).collect();
    let ro_p: Vec<ReadOnly> = polys.iter().map(|g| g.read_only()).collect();
    let laps: Vec<Result<Vec<Pt>, String>> = (0..rings.len()).into_par_iter().map(|k| {
        let ring = ro_r[k].get().to_owned_geom();
        let nxt = ro_r.get(k + 1).map(|g| g.get().to_owned_geom());
        let pg = ro_p[k].get().to_owned_geom();
        turn(&ring, starts[k], nxt.as_ref(), &pg, p, steps[k])
    }).collect();
    let mut pts = Vec::new();
    for lap in laps {
        pts.extend(lap?);
    }
    clean(pts, p)
}

// -- emission ------------------------------------------------------------------

fn emit_rings(nodes: &[Node], levels: &[Vec<usize>], p: &P, out: &mut Vec<Path>) -> Result<(), String> {
    for k in 1..=p.max_rings as usize {
        if k - 1 >= levels.len() {
            break;
        }
        if p.medial_tail {
            let dying: Vec<ReadOnly> = levels[k - 1].iter().filter(|&&n| nodes[n].children.is_empty())
                .map(|&n| nodes[n].poly.read_only()).collect();
            let tails: Vec<Result<Vec<Vec<Pt>>, String>> = dying.par_iter().map(|g| medial_tail(&g.get(), p)).collect();
            for t in tails {
                for ring in t? {
                    out.push(Path::open(ring));
                }
            }
        }
        if k >= levels.len() {
            break;
        }
        let ro: Vec<ReadOnly> = levels[k].iter().map(|&n| nodes[n].poly.read_only()).collect();
        let rs: Vec<Result<Vec<Vec<Pt>>, String>> = ro.par_iter().map(|g| rings(&g.get(), p)).collect();
        for r in rs {
            for ring in r? {
                out.push(Path::open(ring));
            }
        }
    }
    Ok(())
}

fn emit_component(node: usize, nodes: &[Node], p: &P, out: &mut Vec<Path>, claimed: &mut [bool])
                  -> Result<(), String> {
    if claimed[node] {
        return Ok(());
    }
    let ch = chain(node, nodes);
    for &n in &ch {
        claimed[n] = true;
    }
    let terminus = *ch.last().unwrap();
    let mut tail: Option<Geom> = None;
    let mut tail_rings: Vec<Vec<Pt>> = Vec::new();
    let mut tail_in_spiral = false;
    if p.medial_tail && nodes[terminus].children.is_empty() {
        if let Some(t) = medial_poly(&nodes[terminus].poly, p)? {
            if t.interiors().is_empty() {
                tail_in_spiral = true;
            } else {
                tail_rings = rings(&t, p)?;
            }
            tail = Some(t);
        }
    }
    let mut polys: Vec<&Geom> = ch.iter().map(|&n| &nodes[n].poly).collect();
    if tail_in_spiral {
        polys.push(tail.as_ref().unwrap());
    }
    if polys.len() >= 2 {
        let pts = spiral(&polys, p)?;
        if !pts.is_empty() {
            out.push(Path::open(pts));
        }
    } else {
        for ring in rings(polys[0], p)? {
            out.push(Path::open(ring));
        }
    }
    for ring in tail_rings {
        out.push(Path::open(ring));
    }
    for &c in &nodes[terminus].children {
        emit_component(c, nodes, p, out, claimed)?;
    }
    Ok(())
}

fn emit_spirals(nodes: &[Node], levels: &[Vec<usize>], p: &P, out: &mut Vec<Path>) -> Result<(), String> {
    let mut claimed = vec![false; nodes.len()];
    for &root in &levels[0] {
        if p.medial_tail && nodes[root].children.is_empty() {
            for ring in medial_tail(&nodes[root].poly, p)? {
                out.push(Path::open(ring));
            }
        }
        for &c in &nodes[root].children {
            emit_component(c, nodes, p, out, &mut claimed)?;
        }
    }
    Ok(())
}

pub struct OffsetFillV2;

impl EffectModule for OffsetFillV2 {
    type P = OffsetFillV2Params;
    const ID: &'static str = "offset_fill_v2";

    fn apply(paths: &[Path], p: &P, ctx: &EffectContext) -> Vec<Path> {
        Self::try_apply(paths, p, ctx).expect("offset_fill_v2")
    }

    fn try_apply(paths: &[Path], p: &P, _ctx: &EffectContext) -> Result<Vec<Path>, String> {
        let mut out = Vec::new();
        // rsoff: contours that never touch give their even-odd region by
        // containment (`offset_anchor::nested_region`), shapely engine only
        if p.engine == Engine::Shapely && offset_anchor::anchored_on()
            && offset_anchor::composes(p.join, offset_anchor::ROUND_MIN_SEGS) {
            let rings: Vec<&[Pt]> = paths.iter().filter(|q| q.filled && is_closed(&q.points))
                .map(|q| q.points.as_slice()).collect();
            if let Some(lvl) = offset_anchor::nested_region(&rings)? {
                for path in paths {
                    if !(path.filled && is_closed(&path.points)) || p.outline {
                        out.push(path.clone());
                    }
                }
                let t0 = std::time::Instant::now();
                let (nodes, levels) = forest(&poly::unary_union(&lvl)?, p)?;
                let t1 = t0.elapsed().as_secs_f64() * 1e3;
                if p.spiral {
                    emit_spirals(&nodes, &levels, p, &mut out)?;
                } else {
                    emit_rings(&nodes, &levels, p, &mut out)?;
                }
                if crate::geom::rpoly::prof_on() {
                    eprintln!("offset_fill_v2: forest {:.1} emit {:.1} ms", t1, t0.elapsed().as_secs_f64() * 1e3 - t1);
                }
                return Ok(out);
            }
        }
        let mut shapes: Vec<Geom> = Vec::new();
        for path in paths {
            let pts = &path.points;
            if !(path.filled && is_closed(pts)) {
                out.push(path.clone());
                continue;
            }
            if p.outline {
                out.push(path.clone());
            }
            let mut g = Geom::polygon(pts)?;
            if !g.is_valid()? {
                g = g.buffer(0.0, &Buffer::METHOD)?;
            }
            if !g.is_empty() {
                shapes.push(g);
            }
        }
        if shapes.is_empty() {
            return Ok(out);
        }
        let mut it = shapes.into_iter();
        let mut region = it.next().unwrap();
        for g in it {
            region = region.symmetric_difference(&g)?;
        }
        let lvl = polygons(&region);
        if lvl.is_empty() {
            return Ok(out);
        }
        let t0 = std::time::Instant::now();
        let (nodes, levels) = forest(&poly::unary_union(&lvl)?, p)?;
        let t1 = t0.elapsed().as_secs_f64() * 1e3;
        if p.spiral {
            emit_spirals(&nodes, &levels, p, &mut out)?;
        } else {
            emit_rings(&nodes, &levels, p, &mut out)?;
        }
        if crate::geom::rpoly::prof_on() {
            eprintln!("offset_fill_v2: forest {:.1} emit {:.1} ms", t1, t0.elapsed().as_secs_f64() * 1e3 - t1);
        }
        Ok(out)
    }
}
