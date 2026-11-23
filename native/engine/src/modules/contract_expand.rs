//! `contract_expand` <- axibridge/effects/contract_expand.py
//!
//! Filled closed paths buffer as polygons (`make_valid` first when invalid;
//! round joins, `quad_segs=smooth`) and come back as filled rings, exterior
//! then holes, per polygon. Open strokes (and unfilled closed ones) become
//! GEOS offset curves; a curve that arrives as one piece from a closed path
//! is closed again. Dots pass through.

use crate::context::EffectContext;
use rayon::prelude::*;
use crate::geom::poly::{Buffer, Geom, GeomLike, GeomOps, Join, MULTILINESTRING, MULTIPOLYGON, POLYGON};
use crate::geom::Path;
use crate::params::{ge_le, FromParams, Params};
use crate::registry::EffectModule;

pub struct ContractExpandParams {
    pub offset: f64,
    pub smooth: i64,
}

impl FromParams for ContractExpandParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        Ok(ContractExpandParams {
            offset: r.float("offset", 3.0, ge_le(-20.0, 20.0))?,
            smooth: r.int("smooth", 8, ge_le(2.0, 16.0))?,
        })
    }
}

pub struct ContractExpand;

impl EffectModule for ContractExpand {
    type P = ContractExpandParams;
    const ID: &'static str = "contract_expand";

    fn apply(paths: &[Path], p: &ContractExpandParams, ctx: &EffectContext) -> Vec<Path> {
        Self::try_apply(paths, p, ctx).expect("contract_expand")
    }

    fn try_apply(paths: &[Path], p: &ContractExpandParams, _ctx: &EffectContext) -> Result<Vec<Path>, String> {
        if p.offset == 0.0 {
            return Ok(paths.to_vec());
        }
        let q = p.smooth as i32;
        // shape.buffer(offset, quad_segs=smooth, join_style="round"): the
        // method's defaults for the rest
        let style = Buffer { quad_segs: q, join: Join::Round, ..Buffer::METHOD };
        // one path at a time is independent (no cross-path union): run them in
        // parallel, consume in path order, first error first (rule 32)
        let each: Vec<Result<Vec<Path>, String>> = paths.par_iter().map(|path| one(path, p.offset, q, &style)).collect();
        let mut out = Vec::new();
        for r in each {
            out.extend(r?);
        }
        Ok(out)
    }
}

fn one(path: &Path, offset: f64, q: i32, style: &Buffer) -> Result<Vec<Path>, String> {
    let mut out = Vec::new();
    let pts = &path.points;
    let closed = path.is_closed();
    if path.filled && closed {
        let mut shape = Geom::polygon(pts)?;
        if !shape.is_valid()? {
            shape = shape.make_valid()?;
        }
        let shape = shape.buffer(offset, &style)?;
        if shape.is_empty() {
            return Ok(out);
        }
        let geoms = if shape.type_id() == MULTIPOLYGON { shape.parts() } else { vec![shape.view()] };
        for g in geoms {
            if g.type_id() != POLYGON {
                return Err("AttributeError: geometry has no exterior".into());
            }
            out.push(Path::new(g.exterior().coords(), true));
            for ring in g.interiors() {
                out.push(Path::new(ring.coords(), true));
            }
        }
        return Ok(out);
    }
    if pts.len() < 2 || pts.iter().all(|x| *x == pts[0]) {
        out.push(path.clone());
        return Ok(out);
    }
    let curve = Geom::line_string(pts)?.offset_curve(offset, q, Join::Round, 5.0)?;
    if curve.is_empty() {
        return Ok(out);
    }
    let parts = if curve.type_id() == MULTILINESTRING { curve.parts() } else { vec![curve.view()] };
    let single = parts.len() == 1;
    for part in parts {
        let mut c = part.coords();
        if c.len() < 2 {
            continue;
        }
        if closed && single && c[0] != c[c.len() - 1] {
            c.push(c[0]);
        }
        out.push(Path::new(c, path.filled));
    }
    Ok(out)
}
