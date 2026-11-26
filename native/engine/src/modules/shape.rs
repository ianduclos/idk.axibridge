//! `shape` <- axibridge/sources/shape.py
//!
//! One ink mass folded from chronological ops: a brush op is brush.py's
//! stroke stamp, a pen op the pen subpath's flattened silhouette (always
//! closed; even-odd core via `buffer(0)` when self-intersecting). `add` =
//! union, `subtract` = difference, in order; then brush.py's grow and rings.

use serde_json::{json, Value};

use crate::geom::poly::{Buffer, Geom, GeomLike, GeomOps};
use crate::geom::{Layer, Path, PathDocument};
use crate::modules::brush::{self, BrushStroke, BED_HEIGHT, BED_WIDTH};
use crate::modules::pen::{clamp_xy, flatten_subpath, read_anchor, PenAnchor, PenSubpath, MAX_ANCHORS};
use crate::params::{as_list, ge_le, FromParams, Params};
use crate::registry::SourceModule;

pub enum ShapeOp {
    Brush { subtract: bool, stroke: BrushStroke },
    Pen { subtract: bool, anchors: Vec<PenAnchor> },
}

pub struct ShapeParams {
    pub ops: Vec<ShapeOp>,
    pub grow: f64,
    pub simplify: f64,
    pub smooth: i64,
    pub flatten_tol: f64,
    pub bed_width: f64,
    pub bed_height: f64,
}

fn read_op(v: &Value) -> Result<ShapeOp, String> {
    let m = v.as_object().ok_or("ShapeOp: not an object")?;
    // a discriminated union: the tag must be present
    let kind = m.get("kind").and_then(Value::as_str)
        .ok_or("ops: Unable to extract tag using discriminator 'kind'")?;
    let subtract = match m.get("mode") {
        None => false,
        Some(Value::String(s)) if s == "add" => false,
        Some(Value::String(s)) if s == "subtract" => true,
        Some(other) => return Err(format!("ShapeOp.mode: bad value {other}")),
    };
    match kind {
        "brush" => Ok(ShapeOp::Brush { subtract, stroke: BrushStroke {
            points: brush::read_points(m.get("points"))?, erase: false, radius: brush::read_radius(m.get("radius"))?,
        } }),
        "pen" => {
            let anchors = match m.get("anchors") {
                None => Vec::new(),
                Some(a) => as_list("anchors", a)?.iter().map(read_anchor).collect::<Result<_, _>>()?,
            };
            if let Some(c) = m.get("closed") {
                Params::coerce_bool("closed", c)?; // validated, unused: the silhouette always closes
            }
            Ok(ShapeOp::Pen { subtract, anchors })
        }
        other => Err(format!("ops: Input tag '{other}' found using 'kind' does not match any of the expected tags")),
    }
}

impl FromParams for ShapeParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        let ops = match r.raw("ops", "list", json!([])) {
            None => Vec::new(),
            Some(v) => as_list("ops", v)?.iter().map(read_op).collect::<Result<_, _>>()?,
        };
        Ok(ShapeParams {
            ops,
            grow: r.float("grow", 0.0, ge_le(-10.0, 10.0))?,
            simplify: r.float("simplify", 0.02, ge_le(0.0, 1.0))?,
            smooth: r.int("smooth", 8, ge_le(2.0, 16.0))?,
            flatten_tol: r.float("flatten_tol", 0.05, ge_le(0.05, 2.0))?,
            bed_width: r.float("bed_width", BED_WIDTH, ge_le(10.0, 1200.0))?,
            bed_height: r.float("bed_height", BED_HEIGHT, ge_le(10.0, 1200.0))?,
        })
    }
}

/// `_op_geometry`
fn op_geometry(op: &ShapeOp, p: &ShapeParams) -> Result<Option<Geom>, String> {
    match op {
        ShapeOp::Brush { stroke, .. } => {
            let prepared = brush::prepare_strokes(std::slice::from_ref(stroke), (p.bed_width, p.bed_height))?;
            match prepared.first() {
                None => Ok(None),
                Some(s) => Ok(Some(brush::stamp(s, p.smooth)?)),
            }
        }
        ShapeOp::Pen { anchors, .. } => {
            if anchors.len() > MAX_ANCHORS {
                return Err(format!("ValueError: pen path too dense: {} anchors (max {MAX_ANCHORS})", anchors.len()));
            }
            let sp = PenSubpath {
                anchors: anchors.iter().map(|a| {
                    let (x, y) = clamp_xy(a.x, a.y, (p.bed_width, p.bed_height));
                    PenAnchor { x, y, ..a.clone() }
                }).collect(),
                closed: true,
                filled: None,
            };
            let pts = flatten_subpath(&sp, p.flatten_tol);
            if pts.len() < 3 {
                return Ok(None);
            }
            let mut g = Geom::polygon(&pts)?;
            if !g.is_valid()? {
                g = g.buffer(0.0, &Buffer::METHOD)?;
            }
            Ok(if g.is_empty() { None } else { Some(g) })
        }
    }
}

pub struct Shape;

impl SourceModule for Shape {
    type P = ShapeParams;
    const ID: &'static str = "shape";

    fn generate(p: &ShapeParams) -> PathDocument {
        Self::try_generate(p).expect("shape")
    }

    fn try_generate(p: &ShapeParams) -> Result<PathDocument, String> {
        if p.ops.is_empty() {
            return Ok(PathDocument { layers: vec![], width: Some(p.bed_width), height: Some(p.bed_height),
                                     source: "shape (empty)".into() });
        }
        let mut acc: Option<Geom> = None;
        for op in &p.ops {
            let Some(g) = op_geometry(op, p)? else { continue };
            if g.is_empty() {
                continue;
            }
            let subtract = match op { ShapeOp::Brush { subtract, .. } | ShapeOp::Pen { subtract, .. } => *subtract };
            if !subtract {
                acc = Some(match acc {
                    None => g,
                    Some(a) => a.union(&g)?,
                });
            } else if let Some(a) = acc.take() {
                acc = Some(a.difference(&g)?);
            }
        }
        let region = brush::grow(acc, p.grow, p.smooth)?;
        let paths = brush::rings(region.as_ref(), p.simplify)?.into_iter().map(|r| Path::new(r, true)).collect();
        Ok(PathDocument {
            layers: vec![Layer::new(1, "shape", "#0066cc", paths)],
            width: Some(p.bed_width),
            height: Some(p.bed_height),
            source: format!("shape {} op(s)", p.ops.len()),
        })
    }
}
