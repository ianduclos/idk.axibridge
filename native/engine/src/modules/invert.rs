//! `invert` <- axibridge/effects/invert.py
//!
//! The page negative: the paper guide rect (inset by `margin`) minus
//! everything the layer would ink (filled paths even-odd, strokes as round
//! bands), emitted as filled rings. Same GEOS calls, same order.

use crate::compose::{BED_HEIGHT, BED_WIDTH};
use crate::context::EffectContext;
use rayon::prelude::*;

use crate::geom::poly::{self, Buffer, Cap, Geom, GeomLike, GeomOps, Join, POLYGON};
use crate::geom::{fast, Path, Pt};
use crate::params::{ge_le, FromParams, Params};
use crate::registry::EffectModule;

const MIN_RING_LEN: f64 = 0.05;

pub struct InvertParams {
    pub margin: f64,
    pub stroke_width: f64,
}

impl FromParams for InvertParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        Ok(InvertParams {
            margin: r.float("margin", 0.0, ge_le(0.0, 50.0))?,
            stroke_width: r.float("stroke_width", 0.5, ge_le(0.05, 5.0))?,
        })
    }
}

/// `_fill_mass`: even-odd by containment depth (plain `contains`).
fn fill_mass(polys: &[Geom]) -> Result<Option<Geom>, String> {
    if polys.is_empty() {
        return Ok(None);
    }
    let mut even: Vec<&Geom> = Vec::new();
    let mut odd: Vec<&Geom> = Vec::new();
    for (i, p) in polys.iter().enumerate() {
        let mut depth = 0usize;
        for (j, o) in polys.iter().enumerate() {
            if i != j && o.contains(p)? {
                depth += 1;
            }
        }
        if depth % 2 == 1 { odd.push(p) } else { even.push(p) }
    }
    let mut mass = if even.is_empty() { None } else { Some(poly::unary_union(even)?) };
    if !odd.is_empty() {
        if let Some(m) = mass {
            mass = Some(m.difference(&poly::unary_union(odd)?)?);
        }
    }
    Ok(mass)
}

fn ink_mass(paths: &[Path], stroke_width: f64, fast: bool) -> Result<Option<Geom>, String> {
    let mut fill: Vec<Geom> = Vec::new();
    let mut strokes: Vec<Geom> = Vec::new();
    for p in paths {
        if p.points.len() < 2 {
            continue;
        }
        if p.filled && p.points.len() >= 4 {
            let mut g = Geom::polygon(&p.points)?;
            if !g.is_valid()? {
                g = g.buffer(0.0, &Buffer::METHOD)?;
            }
            if !g.is_empty() {
                fill.push(g);
            }
        } else {
            strokes.push(Geom::line_string(&p.points)?);
        }
    }
    let mut mass = fill_mass(&fill)?;
    if !strokes.is_empty() {
        // s.buffer(w / 2, quad_segs=8, cap_style="round", join_style="round")
        let style = Buffer { quad_segs: 8, cap: Cap::Round, join: Join::Round, ..Buffer::METHOD };
        // one buffer per stroke, in parallel, taken in order (both modes)
        let bands: Vec<Result<Geom, String>> = strokes.into_par_iter().map(|s| s.buffer(stroke_width / 2.0, &style))
            .collect();
        let bands = bands.into_iter().collect::<Result<Vec<_>, _>>()?;
        let band = if fast {
            // Exactness::Fast (I5): the bands' union through i_overlay
            let shapes: Vec<Vec<Vec<Pt>>> = bands.iter().flat_map(|b| fast::shapes_of(b)).collect();
            match fast::to_geom(&fast::union_many(&shapes))? {
                Some(g) => g,
                None => return Ok(mass),
            }
        } else {
            poly::unary_union(&bands)?
        };
        mass = Some(match mass {
            None => band,
            Some(m) => m.union(&band)?,
        });
    }
    Ok(mass)
}

fn rings(g: &Geom) -> Vec<Vec<Pt>> {
    let mut out = Vec::new();
    if g.is_empty() {
        return out;
    }
    // `geom.geoms if hasattr(geom, "geoms") else [geom]`
    for part in g.parts() {
        if part.type_id() != POLYGON || part.is_empty() {
            continue;
        }
        let mut all = vec![part.exterior()];
        all.extend(part.interiors());
        for ring in all {
            let pts = ring.coords();
            if pts.len() < 4 || ring.length() < MIN_RING_LEN {
                continue;
            }
            out.push(pts);
        }
    }
    out
}

pub struct Invert;

impl EffectModule for Invert {
    type P = InvertParams;
    const ID: &'static str = "invert";

    fn apply(paths: &[Path], p: &InvertParams, ctx: &EffectContext) -> Vec<Path> {
        Self::try_apply(paths, p, ctx).expect("invert")
    }

    fn try_apply(paths: &[Path], p: &InvertParams, ctx: &EffectContext) -> Result<Vec<Path>, String> {
        let (px, py, pw, ph) = ctx.page.unwrap_or((0.0, 0.0, BED_WIDTH, BED_HEIGHT));
        if pw - 2.0 * p.margin <= 0.0 || ph - 2.0 * p.margin <= 0.0 {
            return Ok(Vec::new());
        }
        let boundary = Geom::rect(px + p.margin, py + p.margin, px + pw - p.margin, py + ph - p.margin);
        let region = match ink_mass(paths, p.stroke_width, ctx.exactness.is_fast())? {
            None => boundary,
            Some(m) => boundary.difference(&m)?,
        };
        Ok(rings(&region).into_iter().map(|r| Path::new(r, true)).collect())
    }
}
