//! `brush` <- axibridge/sources/brush.py
//!
//! Painted / erased circle-brush strokes folded IN ORDER into one region
//! (each stroke a GEOS buffer: a disc for a dab, a round-capped sausage for
//! a drag; paint = union, erase = difference), optionally grown, emitted as
//! filled rings (simplified per ring). Same GEOS calls, same order.

use serde_json::{json, Value};

use crate::geom::poly::{Buffer, Cap, Geom, GeomLike, GeomOps, Join, POLYGON};
use crate::geom::{Layer, Path, PathDocument, Pt};
use crate::params::{as_list, float_tuple, ge_le, FromParams, Params};
use crate::pyfloat;
use crate::registry::SourceModule;

/// The default bed; a layer generates on its params' `bed_width`/`bed_height`, which the
/// document fills in from the project (`registry::with_bed`).
pub const BED_WIDTH: f64 = 300.0;
pub const BED_HEIGHT: f64 = 218.0;
const MAX_POINTS: usize = 30_000;
const MIN_RING_LEN: f64 = 0.05;

#[derive(Clone, Debug)]
pub struct BrushStroke {
    pub points: Vec<(f64, f64, f64)>,
    pub erase: bool,
    pub radius: f64,
}

pub struct BrushParams {
    pub strokes: Vec<BrushStroke>,
    pub grow: f64,
    pub simplify: f64,
    pub smooth: i64,
    pub bed_width: f64,
    pub bed_height: f64,
}

/// `list[StrokePoint]` (`tuple[float, float, float]`)
pub fn read_points(v: Option<&Value>) -> Result<Vec<(f64, f64, f64)>, String> {
    match v {
        None => Ok(Vec::new()),
        Some(v) => as_list("points", v)?.iter()
            .map(|p| float_tuple::<3>("points", p).map(|[x, y, t]| (x, y, t))).collect(),
    }
}

/// `radius: float = Field(5.0, ge=0.3, le=50.0)`
pub fn read_radius(v: Option<&Value>) -> Result<f64, String> {
    match v {
        None => Ok(5.0),
        Some(v) => crate::params::float_bounded("radius", v, ge_le(0.3, 50.0)),
    }
}

fn read_stroke(v: &Value) -> Result<BrushStroke, String> {
    let m = v.as_object().ok_or("BrushStroke: not an object")?;
    let erase = match m.get("mode") {
        None => false,
        Some(Value::String(s)) if s == "paint" => false,
        Some(Value::String(s)) if s == "erase" => true,
        Some(other) => return Err(format!("BrushStroke.mode: bad value {other}")),
    };
    Ok(BrushStroke { points: read_points(m.get("points"))?, erase, radius: read_radius(m.get("radius"))? })
}

impl FromParams for BrushParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        let strokes = match r.raw("strokes", "list", json!([])) {
            None => Vec::new(),
            Some(v) => as_list("strokes", v)?.iter().map(read_stroke).collect::<Result<_, _>>()?,
        };
        Ok(BrushParams {
            strokes,
            grow: r.float("grow", 0.0, ge_le(-10.0, 10.0))?,
            simplify: r.float("simplify", 0.02, ge_le(0.0, 1.0))?,
            smooth: r.int("smooth", 8, ge_le(2.0, 16.0))?,
            bed_width: r.float("bed_width", BED_WIDTH, ge_le(10.0, 1200.0))?,
            bed_height: r.float("bed_height", BED_HEIGHT, ge_le(10.0, 1200.0))?,
        })
    }
}

/// `_prepare_strokes`: density cap (raises), clamp into the bed (`bed`: width, height), drop
/// empties.
pub fn prepare_strokes(strokes: &[BrushStroke], bed: (f64, f64)) -> Result<Vec<BrushStroke>, String> {
    let total: usize = strokes.iter().map(|s| s.points.len()).sum();
    if total > MAX_POINTS {
        return Err(format!("ValueError: brush too dense: {total} points (max {MAX_POINTS})"));
    }
    Ok(strokes.iter().filter(|s| !s.points.is_empty()).map(|s| BrushStroke {
        erase: s.erase,
        radius: s.radius,
        points: s.points.iter().map(|&(x, y, t)| (pyfloat::min(bed.0, pyfloat::max(0.0, x)),
                                                  pyfloat::min(bed.1, pyfloat::max(0.0, y)),
                                                  pyfloat::max(0.0, t))).collect(),
    }).collect())
}

/// `_stamp`: `Point.buffer(r, quad_segs=smooth)` for a dab, else
/// `LineString.buffer(r, quad_segs=smooth, cap_style="round", join_style="round")`.
pub fn stamp(stroke: &BrushStroke, smooth: i64) -> Result<Geom, String> {
    let style = Buffer { quad_segs: smooth as i32, cap: Cap::Round, join: Join::Round, ..Buffer::METHOD };
    if stroke.points.len() == 1 {
        let (x, y, _) = stroke.points[0];
        return Geom::point(x, y).buffer(stroke.radius, &style);
    }
    let xy: Vec<Pt> = stroke.points.iter().map(|&(x, y, _)| (x, y)).collect();
    Geom::line_string(&xy)?.buffer(stroke.radius, &style)
}

/// `_rings`: every ring (exteriors and holes) of the polygons in `geom`,
/// simplified per ring (topology-preserving), crumbs dropped, re-closed.
pub fn rings(geom: Option<&Geom>, simplify: f64) -> Result<Vec<Vec<Pt>>, String> {
    let mut out = Vec::new();
    let Some(geom) = geom else { return Ok(out) };
    if geom.is_empty() {
        return Ok(out);
    }
    for part in geom.parts() {
        if part.type_id() != POLYGON || part.is_empty() {
            continue;
        }
        let mut all = vec![part.exterior()];
        all.extend(part.interiors());
        for ring in all {
            let (mut pts, len) = if simplify > 0.0 {
                let line = ring.simplify(simplify)?;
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
    }
    Ok(out)
}

/// `region.buffer(grow, quad_segs=smooth, join_style="round")` when growing.
pub fn grow(region: Option<Geom>, grow: f64, smooth: i64) -> Result<Option<Geom>, String> {
    match region {
        Some(r) if !r.is_empty() && grow != 0.0 => {
            let style = Buffer { quad_segs: smooth as i32, join: Join::Round, ..Buffer::METHOD };
            Ok(Some(r.buffer(grow, &style)?))
        }
        other => Ok(other),
    }
}

pub struct Brush;

impl SourceModule for Brush {
    type P = BrushParams;
    const ID: &'static str = "brush";

    fn generate(p: &BrushParams) -> PathDocument {
        Self::try_generate(p).expect("brush")
    }

    fn try_generate(p: &BrushParams) -> Result<PathDocument, String> {
        let strokes = prepare_strokes(&p.strokes, (p.bed_width, p.bed_height))?;
        if strokes.is_empty() {
            return Ok(PathDocument { layers: vec![], width: Some(p.bed_width), height: Some(p.bed_height),
                                     source: "brush (empty)".into() });
        }
        let mut acc: Option<Geom> = None;
        for s in &strokes {
            let st = stamp(s, p.smooth)?;
            if !s.erase {
                acc = Some(match acc {
                    None => st,
                    Some(a) => a.union(&st)?,
                });
            } else if let Some(a) = acc.take() {
                acc = Some(a.difference(&st)?);
            }
        }
        let region = grow(acc, p.grow, p.smooth)?;
        let paths = rings(region.as_ref(), p.simplify)?.into_iter().map(|r| Path::new(r, true)).collect();
        Ok(PathDocument {
            layers: vec![Layer::new(1, "brush", "#0066cc", paths)],
            width: Some(p.bed_width),
            height: Some(p.bed_height),
            source: format!("brush {} stroke(s)", strokes.len()),
        })
    }
}
