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

/// `_level(region, depth)`
fn level(region: &impl GeomOps, depth: f64, p: &P) -> Result<Vec<Geom>, String> {
    if p.round_center <= 0.0 {
        return Ok(polygons(&erode_any(region, depth, p)?));
    }
    let mut r = p.round_center * depth;
    while r > MIN_ROUND_R {
        let eroded = erode_any(region, depth + r, p)?;
        if !eroded.is_empty() {
            if p.engine == Engine::Arc {
                return Ok(polygons(&arc_erode(&eroded, -r, p)?));
            }
            let open = Buffer { quad_segs: quad_segs(r, p.tolerance)?, join: Join::Round, ..Buffer::METHOD };
            return Ok(polygons(&eroded.buffer(r, &open)?));
        }
        r /= 2.0;
    }
    Ok(polygons(&erode_any(region, depth, p)?))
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
    let nt = rayon::current_num_threads().max(1) as i64;
    let region_ro = region.read_only();
    let mut pending: std::collections::VecDeque<Result<Vec<Geom>, String>> = Default::default();
    let mut next_k = 1i64;
    for _k in 1..=p.max_rings {
        if pending.is_empty() {
            let k1 = (next_k + nt - 1).min(p.max_rings);
            let batch: Vec<Result<Vec<Geom>, String>> = (next_k..=k1).into_par_iter()
                .map(|k| level(&region_ro.get(), k as f64 * p.spacing, p)).collect();
            pending.extend(batch);
            next_k = k1 + 1;
        }
        let deeper = pending.pop_front().unwrap()?;
        let above = levels.last().unwrap().clone();
        let deeper = monotone(deeper, &above, &nodes, p)?;
        let start = nodes.len();
        for g in deeper {
            nodes.push(Node { poly: g, children: Vec::new() });
        }
        let new: Vec<usize> = (start..nodes.len()).collect();
        for &parent in &above {
            let mut ch = Vec::new();
            for &n in &new {
                // `n.poly.intersects(parent.poly)`: neither is prepared
                if nodes[n].poly.intersects(&nodes[parent].poly)? {
                    ch.push(n);
                }
            }
            nodes[parent].children = ch;
        }
        if new.is_empty() {
            break;
        }
        levels.push(new);
    }
    Ok((nodes, levels))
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
            for i in 1..=n {
                let u = extra_from + step * i as f64;
                let q = ring.interpolate(pyfloat::fmod(origin + u, length))?;
                out.push((u, xy(&q)));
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
    for &(u, src) in &easing {
        let w = blend * (u - start_at) / (length - start_at);
        let d = nxt.project(&Geom::point(src.0, src.1))?;
        let dst = xy(&nxt.interpolate(d)?);
        moved.push((src.0 + (dst.0 - src.0) * w, src.1 + (dst.1 - src.1) * w));
        info.push((src, dst, w));
    }
    // `~shapely.covers(poly, points(moved))` (plain), then `prep(poly)` for
    // the scalar back-off of the points that failed
    let mut outside = Vec::new();
    for (i, m) in moved.iter().enumerate() {
        if !pg.covers_plain(&Geom::point(m.0, m.1))? {
            outside.push(i);
        }
    }
    if !outside.is_empty() {
        let cover = pg.prepared_ref();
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
    let mut pts = Vec::new();
    for (k, ring) in rings.iter().enumerate() {
        let nxt = rings.get(k + 1);
        pts.extend(turn(ring, starts[k], nxt, polys[k], p, steps[k])?);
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
        let (nodes, levels) = forest(&poly::unary_union(&lvl)?, p)?;
        if p.spiral {
            emit_spirals(&nodes, &levels, p, &mut out)?;
        } else {
            emit_rings(&nodes, &levels, p, &mut out)?;
        }
        Ok(out)
    }
}
