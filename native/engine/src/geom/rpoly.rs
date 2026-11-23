//! Pure-Rust polygon routes that replace GEOS in Exactness::Fast hot paths
//! (RESULTS-rsperf.md). Never used in Exact mode, which stays GEOS's and
//! bit-identical to Python. `AXENGINE_GEOS=1` in the environment turns every
//! route here off, so Fast takes GEOS again (read once per process).
//!
//! * [`scan_rows`]: horizontal scanlines against a polygon (hatch_fill's
//!   `flat.intersection(scan)` per row, as one edge-bucketed sweep).
//! * [`Region`] helpers over i_overlay 9.2: stroke bands, polygon offsets,
//!   even-odd assembly (offset_fill, fat_tube, build_mask).

use crate::context::Exactness;
use crate::geom::Pt;
use std::sync::OnceLock;

/// `AXENGINE_GEOS`: unset, "" or "0" = every pure-Rust route on; "1" or
/// "all" = every route off (Fast takes GEOS again); otherwise a comma list
/// of the routes to turn off: `offset_fill`, `hatch_fill`, `occlusion`, ...
fn geos_list() -> &'static Option<Vec<String>> {
    static F: OnceLock<Option<Vec<String>>> = OnceLock::new();
    F.get_or_init(|| match std::env::var("AXENGINE_GEOS") {
        Ok(v) if !v.is_empty() && v != "0" => Some(v.split(',').map(|x| x.trim().to_string()).collect()),
        _ => None,
    })
}

/// Whether `route` was turned back to GEOS (`AXENGINE_GEOS`).
pub fn geos_forced(route: &str) -> bool {
    match geos_list() {
        None => false,
        Some(l) => l.iter().any(|x| x == "1" || x == "all" || x == route),
    }
}

/// `AXENGINE_PROF=1`: phase timings on stderr (the compositor's).
pub fn prof_on() -> bool {
    static F: OnceLock<bool> = OnceLock::new();
    *F.get_or_init(|| std::env::var("AXENGINE_PROF").map(|v| !v.is_empty() && v != "0").unwrap_or(false))
}

/// Whether a Fast-mode caller takes the pure-Rust route named `route`.
pub fn rust_route(ex: Exactness, route: &str) -> bool {
    ex.is_fast() && !geos_forced(route)
}

/// The scanline rows `y = miny + spacing / 2, + spacing, ... while y < maxy`
/// (the same float accumulation as the module's loop).
pub fn row_ys(miny: f64, maxy: f64, spacing: f64) -> Vec<f64> {
    let mut ys = Vec::new();
    let mut y = miny + spacing / 2.0;
    while y < maxy {
        ys.push(y);
        y += spacing;
    }
    ys
}

/// What one scanline gives: the inside intervals `(x0, x1)` in increasing x,
/// or `None` when a vertex lies exactly on the row (a degenerate row: the
/// caller asks GEOS, whose boundary rule keeps linework lying on an edge).
pub type Row = Option<Vec<(f64, f64)>>;

/// Every row of `ys` against the polygon `rings` (closed rings, first ==
/// last; shell and holes alike: even-odd). Each edge is bucketed into the
/// rows its y-span crosses (half-open on both ends, so a row through a vertex
/// is flagged degenerate instead), then each row's crossings are sorted and
/// paired.
pub fn scan_rows(rings: &[Vec<Pt>], ys: &[f64]) -> Vec<Row> {
    let n = ys.len();
    let mut xs: Vec<Vec<f64>> = vec![Vec::new(); n];
    let mut degenerate = vec![false; n];
    if n == 0 {
        return Vec::new();
    }
    // first row index with ys[k] >= v (ys strictly increasing)
    let lower = |v: f64| ys.partition_point(|&y| y < v);
    for ring in rings {
        for w in ring.windows(2) {
            let ((x0, y0), (x1, y1)) = (w[0], w[1]);
            // a vertex exactly on a row: flag that row
            let k = lower(y0);
            if k < n && ys[k] == y0 {
                degenerate[k] = true;
            }
            if y0 == y1 {
                continue;
            }
            let (lo, hi) = if y0 < y1 { (y0, y1) } else { (y1, y0) };
            // rows strictly inside (lo, hi)
            let mut k = lower(lo);
            if k < n && ys[k] == lo {
                k += 1;
            }
            let dx = x1 - x0;
            let dy = y1 - y0;
            while k < n && ys[k] < hi {
                let y = ys[k];
                xs[k].push(x0 + (y - y0) * dx / dy);
                k += 1;
            }
        }
    }
    xs.into_iter().zip(degenerate).map(|(mut x, deg)| {
        if deg || x.len() % 2 == 1 {
            return None;
        }
        x.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
        Some(x.chunks(2).map(|c| (c[0], c[1])).collect())
    }).collect()
}

/// `shapely.affinity.rotate(.., angle_deg, origin=(x0, y0))`'s matrix, as
/// `poly::GeomOps::rotate_deg` builds it: `[a, b, d, e, xoff, yoff]`.
pub fn rotation(angle_deg: f64, x0: f64, y0: f64) -> [f64; 6] {
    let angle = angle_deg * std::f64::consts::PI / 180.0;
    let mut cosp = crate::pyfloat::cos(angle);
    let mut sinp = crate::pyfloat::sin(angle);
    if cosp.abs() < 2.5e-16 {
        cosp = 0.0;
    }
    if sinp.abs() < 2.5e-16 {
        sinp = 0.0;
    }
    [cosp, -sinp, sinp, cosp, x0 - x0 * cosp + y0 * sinp, y0 - x0 * sinp - y0 * cosp]
}

/// One point through an affine `[a, b, d, e, xoff, yoff]` (as `poly`'s `affine`).
#[inline]
pub fn apply(m: &[f64; 6], (x, y): Pt) -> Pt {
    (m[0] * x + m[1] * y + m[4], m[2] * x + m[3] * y + m[5])
}

// ---------------------------------------------------------------- regions (i_overlay)

use i_overlay::core::fill_rule::FillRule;
use i_overlay::core::overlay_rule::OverlayRule;
use i_overlay::float::single::SingleFloatOverlay;
use i_overlay::mesh::float::outline::offset::OutlineOffset;
use i_overlay::mesh::float::stroke::offset::StrokeOffset;
use i_overlay::mesh::float::style::{LineCap, LineJoin, OutlineStyle, StrokeStyle};

/// One contour, open form (no repeated closing point).
pub type C = Vec<[f64; 2]>;
/// One polygon: outer contour (positive signed area, y up), then holes (negative).
pub type Shape = Vec<C>;

pub fn signed_area(c: &[[f64; 2]]) -> f64 {
    let n = c.len();
    let mut a = 0.0;
    for i in 0..n {
        let (p, q) = (c[i], c[(i + 1) % n]);
        a += p[0] * q[1] - q[0] * p[1];
    }
    a / 2.0
}

/// A closed engine ring (first == last) as an open contour.
pub fn contour(r: &[Pt]) -> C {
    let mut c: C = r.iter().map(|p| [p.0, p.1]).collect();
    while c.len() > 1 && c[0] == c[c.len() - 1] {
        c.pop();
    }
    c
}

/// Back to an engine ring, closed (first == last).
pub fn ring(c: &[[f64; 2]]) -> Vec<Pt> {
    let mut v: Vec<Pt> = c.iter().map(|p| (p[0], p[1])).collect();
    if let Some(&f) = v.first() {
        v.push(f);
    }
    v
}

/// Rings `[shell, holes..]` (closed) as a [`Shape`] oriented for i_overlay.
pub fn shape_of(rings: &[Vec<Pt>]) -> Shape {
    rings.iter().enumerate().filter_map(|(i, r)| {
        let mut c = contour(r);
        if c.len() < 3 {
            return None;
        }
        if (signed_area(&c) > 0.0) != (i == 0) {
            c.reverse();
        }
        Some(c)
    }).collect()
}

/// GEOS `quad_segs` as i_overlay's round-join parameter (segment length over
/// radius, i.e. the step angle): a quarter circle in `quad_segs` steps.
pub fn round_step(quad_segs: i32) -> f64 {
    std::f64::consts::FRAC_PI_2 / quad_segs.max(1) as f64
}

/// GEOS's mitre limit (mitre length / distance) as i_overlay's minimum
/// interior angle: the mitre of a corner of interior angle `a` reaches
/// `d / sin(a / 2)`, so the limit `l` cuts below `2 asin(1 / l)`.
pub fn mitre_angle(limit: f64) -> f64 {
    2.0 * (1.0 / limit.max(1.0)).asin()
}

#[derive(Clone, Copy, Debug)]
pub enum JoinKind {
    Round(i32),
    Mitre(f64),
    Bevel,
}

fn join(j: JoinKind) -> LineJoin<f64> {
    match j {
        JoinKind::Round(q) => LineJoin::Round(round_step(q)),
        JoinKind::Mitre(l) => LineJoin::Miter(mitre_angle(l)),
        JoinKind::Bevel => LineJoin::Bevel,
    }
}

/// Polygon offset of a region (d < 0 erodes), as grouped shapes. An empty or
/// degenerate result is an empty list.
pub fn offset(region: &[Shape], d: f64, j: JoinKind) -> Vec<Shape> {
    if region.is_empty() {
        return Vec::new();
    }
    let style = OutlineStyle::new(d).line_join(join(j));
    let src: Vec<Shape> = region.to_vec();
    clean(src.outline_as::<i64>(&style))
}

/// Round-capped, round-joined bands of radius `r` around open paths (a path
/// of one distinct point is a disc), NOT unioned across paths.
pub fn stroke_one(pts: &[Pt], r: f64, quad_segs: i32) -> Vec<Shape> {
    if pts.is_empty() {
        return Vec::new();
    }
    if pts.len() == 1 || pts.iter().all(|q| *q == pts[0]) {
        return vec![vec![disc(pts[0], r, quad_segs)]];
    }
    let a = round_step(quad_segs);
    let style = StrokeStyle::new(2.0 * r).line_join(LineJoin::Round(a)).start_cap(LineCap::Round(a))
        .end_cap(LineCap::Round(a));
    let c: C = pts.iter().map(|p| [p.0, p.1]).collect();
    clean(c.stroke_as::<i64>(style, false))
}

/// A disc as GEOS draws `Point.buffer(r, quad_segs)`: 4 * quad_segs vertices
/// from angle 0, counter-clockwise (y up).
pub fn disc(c: Pt, r: f64, quad_segs: i32) -> C {
    let n = 4 * quad_segs.max(1) as usize;
    (0..n).map(|i| {
        let a = 2.0 * std::f64::consts::PI * i as f64 / n as f64;
        [c.0 + r * a.cos(), c.1 + r * a.sin()]
    }).collect()
}

fn clean(s: Vec<Vec<C>>) -> Vec<Shape> {
    s.into_iter().map(|sh| sh.into_iter().filter(|c| c.len() >= 3).collect::<Shape>())
        .filter(|sh: &Shape| !sh.is_empty()).collect()
}

/// The union of many shapes (each valid alone, overlapping each other):
/// non-zero over chunks, then a pairwise tree, chunks in parallel.
pub fn union_all(shapes: Vec<Shape>) -> Vec<Shape> {
    use rayon::prelude::*;
    const CHUNK: usize = 64;
    if shapes.is_empty() {
        return Vec::new();
    }
    let empty: Vec<C> = Vec::new();
    let mut parts: Vec<Vec<Shape>> = shapes.par_chunks(CHUNK).map(|c| {
        let flat: Vec<C> = c.iter().flatten().cloned().collect();
        clean(flat.overlay(&empty, OverlayRule::Subject, FillRule::NonZero))
    }).collect();
    while parts.len() > 1 {
        parts = parts.par_chunks(2).map(|p| if p.len() == 2 { boolean(&p[0], &p[1], OverlayRule::Union) }
                                        else { p[0].clone() }).collect();
    }
    parts.pop().unwrap_or_default()
}

/// a OP b, each operand a valid region (non-zero == even-odd on it).
pub fn boolean(a: &[Shape], b: &[Shape], rule: OverlayRule) -> Vec<Shape> {
    let fa: Vec<C> = a.iter().flatten().cloned().collect();
    let fb: Vec<C> = b.iter().flatten().cloned().collect();
    clean(fa.overlay(&fb, rule, FillRule::NonZero))
}

/// Even-odd assembly of rings that may overlap (a symmetric-difference fold
/// over valid polygons is the even-odd fill of all their rings).
///
/// On a 64-bit grid, keeping collinear vertices (GEOS keeps every input
/// vertex, and hatch_fill's connectors walk the rings), OGC-valid output.
pub fn even_odd(rings: &[C]) -> Vec<Shape> {
    use i_overlay::core::solver::Solver;
    use i_overlay::float::overlay::{FloatOverlay, OverlayOptions};
    let mut o = OverlayOptions::<f64, i64>::default();
    o.preserve_input_collinear = true;
    o.preserve_output_collinear = true;
    o.ogc = true;
    let src: Vec<C> = rings.to_vec();
    clean(FloatOverlay::<[f64; 2], i64>::from_subj_custom(&src, o, Solver::default())
        .overlay(OverlayRule::Subject, FillRule::EvenOdd))
}

/// The effects' even-odd region (`offset_fill`, `hatch_fill`): every filled
/// closed path as a polygon (an invalid one repaired by GEOS `buffer(0)`, as
/// the GEOS route does), and instead of folding them with one
/// `symmetric_difference` after another, one even-odd overlay of all their
/// rings (the same set: the xor of valid polygons is the even-odd fill of
/// their rings). Returns None when no polygon survives.
pub fn even_odd_region(paths: &[crate::geom::Path]) -> Result<Option<Vec<Shape>>, String> {
    use crate::geom::poly::{Buffer, Geom, GeomLike, GeomOps};
    use rayon::prelude::*;
    let each: Vec<Result<Vec<C>, String>> = paths.par_iter().with_min_len(8).map(|path| {
        if !(path.filled && crate::geom::is_closed(&path.points)) {
            return Ok(Vec::new());
        }
        let g = Geom::polygon(&path.points)?;
        if g.is_valid()? {
            let c = contour(&path.points);
            return Ok(if c.len() >= 3 && signed_area(&c) != 0.0 { vec![c] } else { Vec::new() });
        }
        let g = g.buffer(0.0, &Buffer::METHOD)?;
        Ok(crate::geom::fast::shapes_of(&g).iter().flat_map(|s| s.iter().map(|r| contour(r))).collect())
    }).collect();
    let mut rings: Vec<C> = Vec::new();
    for r in each {
        rings.extend(r?.into_iter().filter(|c| c.len() >= 3));
    }
    if rings.is_empty() {
        return Ok(None);
    }
    let region = even_odd(&rings);
    Ok(if region.is_empty() { None } else { Some(region) })
}

/// Whether the filled closed paths CROSS each other a lot: more pairs whose
/// boxes partly overlap (neither box holding the other) than max(64, count).
/// That is when folding them with one GEOS `symmetric_difference` after
/// another goes quadratic; nested or disjoint shapes (image contours, glyphs)
/// fold cheaply. Counting stops at the threshold.
pub fn crossing_heavy(paths: &[crate::geom::Path]) -> bool {
    let mut bx: Vec<(f64, f64, f64, f64)> = paths.iter().filter(|p| p.filled && crate::geom::is_closed(&p.points))
        .map(|p| {
            let (mut a, mut b, mut c, mut d) = (f64::INFINITY, f64::INFINITY, f64::NEG_INFINITY, f64::NEG_INFINITY);
            for &(x, y) in &p.points {
                a = a.min(x);
                b = b.min(y);
                c = c.max(x);
                d = d.max(y);
            }
            (a, b, c, d)
        }).collect();
    let limit = bx.len().max(64);
    if bx.len() < 2 {
        return false;
    }
    bx.sort_by(|p, q| p.0.partial_cmp(&q.0).unwrap_or(std::cmp::Ordering::Equal));
    let mut count = 0usize;
    for i in 0..bx.len() {
        let a = bx[i];
        for b in &bx[i + 1..] {
            if b.0 > a.2 {
                break;
            }
            if b.3 < a.1 || a.3 < b.1 {
                continue;
            }
            let holds = |p: &(f64, f64, f64, f64), q: &(f64, f64, f64, f64)| p.0 <= q.0 && p.1 <= q.1 && p.2 >= q.2 && p.3 >= q.3;
            if !holds(&a, b) && !holds(b, &a) {
                count += 1;
                if count > limit {
                    return true;
                }
            }
        }
    }
    false
}

/// A polygon's centroid (area-weighted, shell minus holes), as GEOS computes
/// it up to the last bits; a degenerate shape gives its first vertex.
pub fn centroid(s: &Shape) -> Pt {
    let (mut a, mut cx, mut cy) = (0.0, 0.0, 0.0);
    let o = s[0][0];
    for c in s {
        let n = c.len();
        for i in 0..n {
            let (p, q) = (c[i], c[(i + 1) % n]);
            let (px, py, qx, qy) = (p[0] - o[0], p[1] - o[1], q[0] - o[0], q[1] - o[1]);
            let cr = px * qy - qx * py;
            a += cr;
            cx += (px + qx) * cr;
            cy += (py + qy) * cr;
        }
    }
    if a == 0.0 {
        return (o[0], o[1]);
    }
    (o[0] + cx / (3.0 * a), o[1] + cy / (3.0 * a))
}

pub fn shape_area(s: &Shape) -> f64 {
    s.iter().map(|c| signed_area(c)).sum::<f64>().abs()
}

pub fn bbox(s: &Shape) -> (f64, f64, f64, f64) {
    let (mut a, mut b, mut c, mut d) = (f64::INFINITY, f64::INFINITY, f64::NEG_INFINITY, f64::NEG_INFINITY);
    for p in s.first().into_iter().flatten() {
        a = a.min(p[0]);
        b = b.min(p[1]);
        c = c.max(p[0]);
        d = d.max(p[1]);
    }
    (a, b, c, d)
}

/// Even-odd point in polygon over every contour of a shape.
pub fn contains_pt(s: &Shape, p: [f64; 2]) -> bool {
    let mut inside = false;
    for c in s {
        let n = c.len();
        let mut j = n - 1;
        for i in 0..n {
            let (a, b) = (c[i], c[j]);
            if (a[1] > p[1]) != (b[1] > p[1]) && p[0] < (b[0] - a[0]) * (p[1] - a[1]) / (b[1] - a[1]) + a[0] {
                inside = !inside;
            }
            j = i;
        }
    }
    inside
}

/// Douglas-Peucker on a closed ring (first == last kept fixed), as GEOS
/// simplifies a ring's line; returns the closed ring.
pub fn simplify_ring(r: &[Pt], tol: f64) -> Vec<Pt> {
    if r.len() <= 3 || tol <= 0.0 {
        return r.to_vec();
    }
    let mut keep = vec![false; r.len()];
    keep[0] = true;
    keep[r.len() - 1] = true;
    let mut stack = vec![(0usize, r.len() - 1)];
    while let Some((i, j)) = stack.pop() {
        if j <= i + 1 {
            continue;
        }
        let (a, b) = (r[i], r[j]);
        let (dx, dy) = (b.0 - a.0, b.1 - a.1);
        let l2 = dx * dx + dy * dy;
        let mut best = (0.0, i);
        for k in i + 1..j {
            let p = r[k];
            let d = if l2 == 0.0 { ((p.0 - a.0).powi(2) + (p.1 - a.1).powi(2)).sqrt() } else {
                let t = (((p.0 - a.0) * dx + (p.1 - a.1) * dy) / l2).clamp(0.0, 1.0);
                ((p.0 - a.0 - t * dx).powi(2) + (p.1 - a.1 - t * dy).powi(2)).sqrt()
            };
            if d > best.0 {
                best = (d, k);
            }
        }
        if best.0 > tol {
            keep[best.1] = true;
            stack.push((i, best.1));
            stack.push((best.1, j));
        }
    }
    r.iter().zip(keep).filter(|(_, k)| *k).map(|(p, _)| *p).collect()
}

pub fn ring_len(r: &[Pt]) -> f64 {
    r.windows(2).map(|w| ((w[1].0 - w[0].0).powi(2) + (w[1].1 - w[0].1).powi(2)).sqrt()).sum()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn square_with_hole() {
        let sq = vec![(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0), (0.0, 0.0)];
        let hole = vec![(3.0, 3.0), (7.0, 3.0), (7.0, 7.0), (3.0, 7.0), (3.0, 3.0)];
        let ys = row_ys(0.0, 10.0, 2.0); // 1, 3 (degenerate), 5, 7 (degenerate), 9
        let rows = scan_rows(&[sq, hole], &ys);
        assert_eq!(rows[0], Some(vec![(0.0, 10.0)]));
        assert_eq!(rows[1], None);
        assert_eq!(rows[2], Some(vec![(0.0, 3.0), (7.0, 10.0)]));
        assert_eq!(rows[3], None);
        assert_eq!(rows[4], Some(vec![(0.0, 10.0)]));
    }
}
