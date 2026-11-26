//! `pen` <- axibridge/sources/pen.py
//!
//! Captured Bezier anchors flattened by recursive de Casteljau subdivision.
//! Anchor models (`PenAnchor`, `PenSubpath`) are validated as Pydantic does:
//! `x`/`y` required, handles `[dx, dy]` or null, `join`/`kind` Literals.

use serde_json::{json, Value};

use crate::geom::{Layer, Path, PathDocument, Pt};
use crate::params::{as_list, coerce_float, float_tuple, ge_le, FromParams, Params};
use crate::pyfloat::{hypot, max, min};
use crate::registry::SourceModule;

/// The default bed; a layer generates on its params' `bed_width`/`bed_height`, which the
/// document fills in from the project (`registry::with_bed`).
pub const BED_WIDTH: f64 = 300.0;
pub const BED_HEIGHT: f64 = 218.0;
pub const MAX_ANCHORS: usize = 2000;
const MAX_FLATTEN_DEPTH: u32 = 16;

#[derive(Clone, Debug)]
pub struct PenAnchor {
    pub x: f64,
    pub y: f64,
    pub in_handle: Option<Pt>,
    pub out_handle: Option<Pt>,
}

#[derive(Clone, Debug)]
pub struct PenSubpath {
    pub anchors: Vec<PenAnchor>,
    pub closed: bool,
    /// A closed subpath is filled unless this is `Some(false)`; an open one never is.
    pub filled: Option<bool>,
}

pub struct PenParams {
    pub subpaths: Vec<PenSubpath>,
    pub flatten_tol: f64,
    pub bed_width: f64,
    pub bed_height: f64,
}

fn handle(name: &str, v: Option<&Value>) -> Result<Option<Pt>, String> {
    match v {
        None | Some(Value::Null) => Ok(None),
        Some(v) => {
            let [a, b] = float_tuple::<2>(name, v)?;
            Ok(Some((a, b)))
        }
    }
}

pub fn read_anchor(v: &Value) -> Result<PenAnchor, String> {
    let m = v.as_object().ok_or("PenAnchor: not an object")?;
    let x = coerce_float("x", m.get("x").ok_or("PenAnchor.x: field required")?)?;
    let y = coerce_float("y", m.get("y").ok_or("PenAnchor.y: field required")?)?;
    match m.get("join") {
        None | Some(Value::Null) => {}
        Some(Value::String(s)) if ["corner", "smooth", "symmetric"].contains(&s.as_str()) => {}
        Some(other) => return Err(format!("PenAnchor.join: bad value {other}")),
    }
    Ok(PenAnchor { x, y, in_handle: handle("in_handle", m.get("in_handle"))?,
                   out_handle: handle("out_handle", m.get("out_handle"))? })
}

fn read_subpath(v: &Value) -> Result<PenSubpath, String> {
    let m = v.as_object().ok_or("PenSubpath: not an object")?;
    let anchors = match m.get("anchors") {
        None => Vec::new(),
        Some(a) => as_list("anchors", a)?.iter().map(read_anchor).collect::<Result<_, _>>()?,
    };
    let closed = match m.get("closed") {
        None => false,
        Some(c) => Params::coerce_bool("closed", c)?,
    };
    let filled = match m.get("filled") {
        None | Some(Value::Null) => None,
        Some(f) => Some(Params::coerce_bool("filled", f)?),
    };
    match m.get("kind") {
        None => {}
        Some(Value::String(s)) if s == "bezier" || s == "curvature" => {}
        Some(other) => return Err(format!("PenSubpath.kind: bad value {other}")),
    }
    Ok(PenSubpath { anchors, closed, filled })
}

impl FromParams for PenParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        let subpaths = match r.raw("subpaths", "list", json!([])) {
            None => Vec::new(),
            Some(v) => as_list("subpaths", v)?.iter().map(read_subpath).collect::<Result<_, _>>()?,
        };
        Ok(PenParams {
            subpaths,
            flatten_tol: r.float("flatten_tol", 0.05, ge_le(0.05, 2.0))?,
            bed_width: r.float("bed_width", BED_WIDTH, ge_le(10.0, 1200.0))?,
            bed_height: r.float("bed_height", BED_HEIGHT, ge_le(10.0, 1200.0))?,
        })
    }
}

/// `_clamp_xy`: one bed-size of margin around the bed (`bed`: width, height)
pub fn clamp_xy(x: f64, y: f64, bed: (f64, f64)) -> Pt {
    (min(2.0 * bed.0, max(-bed.0, x)), min(2.0 * bed.1, max(-bed.1, y)))
}

#[inline]
fn lerp(a: Pt, b: Pt, t: f64) -> Pt {
    (a.0 + (b.0 - a.0) * t, a.1 + (b.1 - a.1) * t)
}

/// `_point_line_dist`
fn point_line_dist(p: Pt, a: Pt, b: Pt) -> f64 {
    let (dx, dy) = (b.0 - a.0, b.1 - a.1);
    let d = hypot(dx, dy);
    if d < 1e-12 {
        return hypot(p.0 - a.0, p.1 - a.1);
    }
    ((p.0 - a.0) * dy - (p.1 - a.1) * dx).abs() / d
}

/// `_flatten_cubic`: points after p0, ending at p3, appended to `out`
pub(crate) fn flatten_cubic(out: &mut Vec<Pt>, p0: Pt, p1: Pt, p2: Pt, p3: Pt, tol: f64, depth: u32) {
    let flat = max(point_line_dist(p1, p0, p3), point_line_dist(p2, p0, p3)) <= tol;
    if flat || depth >= MAX_FLATTEN_DEPTH {
        out.push(p3);
        return;
    }
    // _subdivide at t = 0.5
    let (p01, p12, p23) = (lerp(p0, p1, 0.5), lerp(p1, p2, 0.5), lerp(p2, p3, 0.5));
    let (p012, p123) = (lerp(p01, p12, 0.5), lerp(p12, p23, 0.5));
    let p0123 = lerp(p012, p123, 0.5);
    flatten_cubic(out, p0, p01, p012, p0123, tol, depth + 1);
    flatten_cubic(out, p0123, p123, p23, p3, tol, depth + 1);
}

/// `_flatten_subpath`
pub fn flatten_subpath(sp: &PenSubpath, tol: f64) -> Vec<Pt> {
    let a = &sp.anchors;
    let mut pairs: Vec<(&PenAnchor, &PenAnchor)> = a.iter().zip(a.iter().skip(1)).collect();
    if sp.closed && a.len() >= 2 {
        pairs.push((&a[a.len() - 1], &a[0]));
    }
    if pairs.is_empty() {
        return a.iter().map(|q| (q.x, q.y)).collect();
    }
    let mut points = vec![(a[0].x, a[0].y)];
    for (a, b) in pairs {
        let p0 = (a.x, a.y);
        let p1 = a.out_handle.map_or(p0, |h| (a.x + h.0, a.y + h.1));
        let p2 = b.in_handle.map_or((b.x, b.y), |h| (b.x + h.0, b.y + h.1));
        let p3 = (b.x, b.y);
        flatten_cubic(&mut points, p0, p1, p2, p3, tol, 0);
    }
    points
}

pub struct Pen;

impl SourceModule for Pen {
    type P = PenParams;
    const ID: &'static str = "pen";

    fn generate(p: &PenParams) -> PathDocument {
        Self::try_generate(p).expect("pen")
    }

    fn try_generate(p: &PenParams) -> Result<PathDocument, String> {
        // _prepare_subpaths
        let total: usize = p.subpaths.iter().map(|s| s.anchors.len()).sum();
        if total > MAX_ANCHORS {
            return Err(format!("pen path too dense: {total} anchors (max {MAX_ANCHORS})"));
        }
        let subpaths: Vec<PenSubpath> = p
            .subpaths
            .iter()
            .map(|sp| PenSubpath {
                anchors: sp.anchors.iter().map(|a| {
                    let (x, y) = clamp_xy(a.x, a.y, (p.bed_width, p.bed_height));
                    PenAnchor { x, y, ..a.clone() }
                }).collect(),
                closed: sp.closed,
                filled: sp.filled,
            })
            .collect();
        if subpaths.is_empty() {
            return Ok(PathDocument { layers: vec![], width: Some(p.bed_width), height: Some(p.bed_height),
                                     source: "pen (empty)".into() });
        }
        let mut paths = Vec::with_capacity(subpaths.len());
        for sp in &subpaths {
            let mut pts = flatten_subpath(sp, p.flatten_tol);
            if sp.closed && !pts.is_empty() {
                let n = pts.len();
                pts[n - 1] = pts[0]; // pts[:-1] + [pts[0]]
                paths.push(Path::new(pts, sp.filled != Some(false)));
            } else {
                paths.push(Path::new(pts, false));
            }
        }
        let n = paths.len();
        Ok(PathDocument {
            layers: vec![Layer::new(1, "pen", "#0066cc", paths)],
            width: Some(p.bed_width),
            height: Some(p.bed_height),
            source: format!("pen {n} subpath(s)"),
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn straight_cubic_is_one_segment() {
        let mut out = vec![];
        flatten_cubic(&mut out, (0.0, 0.0), (1.0, 0.0), (2.0, 0.0), (3.0, 0.0), 0.05, 0);
        assert_eq!(out, vec![(3.0, 0.0)]);
    }

    #[test]
    fn curve_subdivides_and_closes() {
        let p = PenParams::from_json(&json!({"subpaths": [{"closed": true, "anchors": [
            {"x": 0, "y": 0, "out_handle": [10, 0]}, {"x": 20, "y": 20, "in_handle": [0, -10]},
            {"x": 0, "y": 20}]}]})).unwrap();
        let d = Pen::try_generate(&p).unwrap();
        let path = &d.layers[0].paths[0];
        assert!(path.filled && path.is_closed() && path.points.len() > 4);
        // `filled: false` keeps a closed subpath an outline: closed, not filled.
        let p = PenParams::from_json(&json!({"subpaths": [{"closed": true, "filled": false, "anchors": [
            {"x": 0.0, "y": 0.0}, {"x": 10.0, "y": 0.0}, {"x": 10.0, "y": 10.0}]}]})).unwrap();
        let doc = Pen::generate(&p);
        let path = &doc.layers[0].paths[0];
        assert!(!path.filled && path.is_closed());
        assert!(PenParams::from_json(&json!({"subpaths": [{"anchors": [{"x": 1}]}]})).is_err());
    }

    #[test]
    fn clamp() {
        assert_eq!(clamp_xy(-1000.0, 1000.0, (BED_WIDTH, BED_HEIGHT)), (-300.0, 436.0));
        assert_eq!(clamp_xy(-1000.0, 1000.0, (594.0, 420.0)), (-594.0, 840.0));
    }
}
