//! `offset_fill` <- axibridge/effects/offset_fill.py
//!
//! Filled closed shapes become concentric inward offsets of their outline
//! (GEOS negative buffers, even-odd assembled with `symmetric_difference`),
//! with an optional medial tail (bisected erosion) where a limb dies and an
//! optional opening (`round_center`) per level. Same GEOS calls, same order.

use crate::context::EffectContext;
use rayon::prelude::*;

use crate::geom::poly::{self, Buffer, Cap, Geom, GeomLike, GeomOps, Join, ReadOnly, POLYGON};
use crate::geom::{is_closed, Path, Pt};
use crate::params::{ge_le, FromParams, Params};
use crate::registry::EffectModule;

const MITRE_LIMIT: f64 = 3.0;
const TAIL_STEPS: usize = 6;
const MIN_RING_LEN: f64 = 0.05;
const MIN_ROUND_R: f64 = 0.05;
const MIN_TAIL_GAP: f64 = 0.5;

pub struct OffsetFillParams {
    pub spacing: f64,
    pub max_rings: i64,
    pub join: Join,
    pub round_center: f64,
    pub outline: bool,
    pub medial_tail: bool,
    pub simplify: f64,
    pub smooth: i64,
}

impl FromParams for OffsetFillParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        Ok(OffsetFillParams {
            spacing: r.float("spacing", 2.0, ge_le(0.2, 20.0))?,
            max_rings: r.int("max_rings", 24, ge_le(1.0, 200.0))?,
            join: match r.choice("join_style", "mitre", &["mitre", "round", "bevel"])?.as_str() {
                "round" => Join::Round,
                "bevel" => Join::Bevel,
                _ => Join::Mitre,
            },
            round_center: r.float("round_center", 0.0, ge_le(0.0, 1.0))?,
            outline: r.bool("outline", true)?,
            medial_tail: r.bool("medial_tail", true)?,
            simplify: r.float("simplify", 0.05, ge_le(0.0, 1.0))?,
            smooth: r.int("smooth", 8, ge_le(2.0, 16.0))?,
        })
    }
}

/// `poly.buffer(-d, quad_segs=smooth, join_style=..., mitre_limit=3)`
fn erode(g: &impl GeomOps, d: f64, p: &OffsetFillParams) -> Result<Geom, String> {
    g.buffer(-d, &Buffer { quad_segs: p.smooth as i32, cap: Cap::Round, join: p.join, mitre_limit: MITRE_LIMIT,
                           single_sided: false })
}

/// `_polygons`: the non-empty polygons of a result, as owned clones.
fn polygons(g: &Geom) -> Vec<Geom> {
    if g.is_empty() {
        return Vec::new();
    }
    g.parts().into_iter().filter(|p| p.type_id() == POLYGON && !p.is_empty()).map(|p| p.to_owned_geom()).collect()
}

fn level(region: &impl GeomOps, depth: f64, p: &OffsetFillParams) -> Result<Vec<Geom>, String> {
    if p.round_center <= 0.0 {
        return Ok(polygons(&erode(region, depth, p)?));
    }
    let mut r = p.round_center * depth;
    while r > MIN_ROUND_R {
        let eroded = erode(region, depth + r, p)?;
        if !eroded.is_empty() {
            let open = Buffer { quad_segs: p.smooth as i32, join: Join::Round, ..Buffer::METHOD };
            return Ok(polygons(&eroded.buffer(r, &open)?));
        }
        r /= 2.0;
    }
    Ok(polygons(&erode(region, depth, p)?))
}

fn rings(poly: &impl GeomOps, p: &OffsetFillParams) -> Result<Vec<Vec<Pt>>, String> {
    let mut out = Vec::new();
    let mut all = vec![poly.exterior()];
    all.extend(poly.interiors());
    for ring in all {
        let (pts, len) = if p.simplify > 0.0 {
            let line = ring.simplify(p.simplify)?;
            (line.coords(), line.length())
        } else {
            (ring.coords(), ring.length())
        };
        if pts.len() < 4 || len < MIN_RING_LEN {
            continue;
        }
        let mut pts = pts;
        if pts[0] != pts[pts.len() - 1] {
            pts.push(pts[0]);
        }
        out.push(pts);
    }
    Ok(out)
}

fn medial_tail(poly: &impl GeomOps, p: &OffsetFillParams) -> Result<Vec<Vec<Pt>>, String> {
    let (mut lo, mut hi) = (0.0f64, p.spacing);
    let mut best: Option<Geom> = None;
    for _ in 0..TAIL_STEPS {
        let mid = (lo + hi) / 2.0;
        let found = polygons(&erode(poly, mid, p)?);
        if found.is_empty() {
            hi = mid;
        } else {
            // max(found, key=area): the first maximum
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
    match best {
        Some(b) if lo >= MIN_TAIL_GAP * p.spacing => rings(&b, p),
        _ => Ok(Vec::new()),
    }
}

pub struct OffsetFill;

impl EffectModule for OffsetFill {
    type P = OffsetFillParams;
    const ID: &'static str = "offset_fill";

    fn apply(paths: &[Path], p: &OffsetFillParams, ctx: &EffectContext) -> Vec<Path> {
        Self::try_apply(paths, p, ctx).expect("offset_fill")
    }

    fn try_apply(paths: &[Path], p: &OffsetFillParams, ctx: &EffectContext) -> Result<Vec<Path>, String> {
        let mut out = Vec::new();
        // Fast (rsperf): when the filled shapes cross each other a lot
        // (`rpoly::crossing_heavy`), the even-odd region in one i_overlay
        // overlay instead of the symmetric_difference fold, which goes
        // quadratic there. Otherwise the fold is cheap and kept: i_overlay
        // starts rings elsewhere, and ring simplification (so the rings and
        // the medial tails' tips) depends on the start: up to 0.56 mm on
        // `stone`, for no time saved. The erosions stay GEOS's (i_overlay's
        // offset measured 3-40x slower than GEOS's buffer).
        let many = crate::geom::rpoly::crossing_heavy(paths);
        let lvl0 = if many && crate::geom::rpoly::rust_route(ctx.exactness, "offset_fill") {
            for path in paths {
                if !(path.filled && is_closed(&path.points)) || p.outline {
                    out.push(path.clone());
                }
            }
            let Some(region) = crate::geom::rpoly::even_odd_region(paths)? else { return Ok(out) };
            let mut polys = Vec::with_capacity(region.len());
            for s in &region {
                let rings: Vec<Vec<Pt>> = s.iter().map(|c| crate::geom::rpoly::ring(c)).collect();
                polys.push(Geom::polygon_with_holes(&rings[0], &rings[1..])?);
            }
            Some(polys)
        } else {
            None
        };
        let mut lvl = match lvl0 {
            Some(l) => l,
            None => match Self::exact_region(paths, p, &mut out)? {
                Some(l) => l,
                None => return Ok(out),
            },
        };
        if lvl.is_empty() {
            return Ok(out);
        }
        Self::levels(lvl.split_off(0), p, out)
    }
}

impl OffsetFill {
    /// The GEOS route's region: every filled closed path, `symmetric_difference`
    /// folded in input order; its polygons (None when nothing is filled).
    fn exact_region(paths: &[Path], p: &OffsetFillParams, out: &mut Vec<Path>) -> Result<Option<Vec<Geom>>, String> {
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
            return Ok(None);
        }
        let mut it = shapes.into_iter();
        let mut region = it.next().unwrap();
        for g in it {
            region = region.symmetric_difference(&g)?;
        }
        Ok(Some(polygons(&region)))
    }

    /// Rings, level by level, from the region's polygons.
    fn levels(mut lvl: Vec<Geom>, p: &OffsetFillParams, mut out: Vec<Path>) -> Result<Vec<Path>, String> {
        let region = poly::unary_union(&lvl)?;
        // O1 (both modes, identical): every level is an erosion of the same
        // region, independent of the others, so a batch of levels runs in
        // parallel (as many as there are threads), and the medial tails and
        // ring simplifications of one level run per polygon in parallel. Each
        // result is consumed in the module's order, so the output and the
        // first error are the sequential ones; levels past the first empty
        // one are computed and discarded (their errors too).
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
            if p.medial_tail {
                let lro: Vec<ReadOnly> = lvl.iter().map(|g| g.read_only()).collect();
                let dro: Vec<ReadOnly> = deeper.iter().map(|g| g.read_only()).collect();
                let tails: Vec<Result<Vec<Vec<Pt>>, String>> = lro.par_iter().map(|g| {
                    let g = g.get();
                    for d in &dro {
                        // `d.intersects(g)`: neither is prepared, the plain call
                        if d.get().intersects_plain(&g)? {
                            return Ok(Vec::new());
                        }
                    }
                    medial_tail(&g, p)
                }).collect();
                for t in tails {
                    for ring in t? {
                        out.push(Path::open(ring));
                    }
                }
            }
            if deeper.is_empty() {
                break;
            }
            let dro: Vec<ReadOnly> = deeper.iter().map(|g| g.read_only()).collect();
            let rs: Vec<Result<Vec<Vec<Pt>>, String>> = dro.par_iter().map(|g| rings(&g.get(), p)).collect();
            for r in rs {
                for ring in r? {
                    out.push(Path::open(ring));
                }
            }
            lvl = deeper;
        }
        Ok(out)
    }
}
