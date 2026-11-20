//! `fat_tube` <- axibridge/effects/fat_tube.py
//!
//! Every stroke becomes a round-capped pipe `width` wide (GEOS buffer with
//! `quad_segs=smooth`), emitted as filled rings: each polygon's exterior,
//! then its holes. `solid` unions all pipes first.

use crate::context::EffectContext;
use rayon::prelude::*;

use crate::geom::poly::{self, Buffer, Cap, Geom, GeomLike, GeomOps, Join, MULTIPOLYGON, POLYGON};
use crate::geom::Path;
use crate::params::{ge_le, FromParams, Params};
use crate::registry::EffectModule;

pub struct FatTubeParams {
    pub width: f64,
    pub solid: bool,
    pub smooth: i64,
}

impl FromParams for FatTubeParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        Ok(FatTubeParams {
            width: r.float("width", 5.0, ge_le(0.5, 40.0))?,
            solid: r.bool("solid", false)?,
            smooth: r.int("smooth", 8, ge_le(2.0, 16.0))?,
        })
    }
}

pub struct FatTube;

impl EffectModule for FatTube {
    type P = FatTubeParams;
    const ID: &'static str = "fat_tube";

    fn apply(paths: &[Path], p: &FatTubeParams, ctx: &EffectContext) -> Vec<Path> {
        Self::try_apply(paths, p, ctx).expect("fat_tube")
    }

    fn try_apply(paths: &[Path], p: &FatTubeParams, _ctx: &EffectContext) -> Result<Vec<Path>, String> {
        let r = p.width / 2.0;
        // ShPoint(..).buffer(r, quad_segs=smooth) and LineString(..).buffer(r,
        // quad_segs=smooth, cap_style="round", join_style="round"): the same
        // style either way (method defaults for the rest)
        let style = Buffer { quad_segs: p.smooth as i32, cap: Cap::Round, join: Join::Round, ..Buffer::METHOD };
        // one buffer per path, in parallel (T1), taken in path order: the
        // same calls, the same shapes, the same first error
        let each: Vec<Option<Result<Geom, String>>> = paths.par_iter().map(|path| {
            let pts = &path.points;
            if pts.is_empty() {
                return None;
            }
            Some(if pts.len() == 1 || pts.iter().all(|q| *q == pts[0]) {
                Geom::point(pts[0].0, pts[0].1).buffer(r, &style)
            } else {
                Geom::line_string(pts).and_then(|l| l.buffer(r, &style))
            })
        }).collect();
        let mut shapes: Vec<Geom> = Vec::new();
        for shape in each.into_iter().flatten() {
            let shape = shape?;
            if !shape.is_empty() {
                shapes.push(shape);
            }
        }
        if p.solid && !shapes.is_empty() {
            shapes = vec![poly::unary_union(&shapes)?];
        }
        let mut out = Vec::new();
        for shape in &shapes {
            let parts = if shape.type_id() == MULTIPOLYGON { shape.parts() } else { vec![shape.view()] };
            for g in parts {
                if g.type_id() != POLYGON || g.is_empty() {
                    continue; // union can spill stray lines/points at zero width
                }
                out.push(Path::new(g.exterior().coords(), true));
                for ring in g.interiors() {
                    out.push(Path::new(ring.coords(), true));
                }
            }
        }
        Ok(out)
    }
}
