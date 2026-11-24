//! The captured-geometry morph of `axibridge/tween.py`: `_blend_geometry`, and the JSON-mode dumps
//! (`model(**p).model_dump(mode="json")[field]`) of the hidden fields it blends, for the Rust ports
//! whose `_geometry_param_fields` holds a structure: pen `subpaths`, drawing `strokes`, brush
//! `strokes`, shape `ops`.
//!
//! The dumps are written from the Python models (`sources/pen.py` `PenAnchor`/`PenSubpath`,
//! `sources/drawing.py` `StrokePoint`, `sources/brush.py` `BrushStroke`, `sources/shape.py`
//! `BrushOp`/`PenOp`): every declared key, its default when missing, floats as floats, undeclared
//! keys dropped. That is what makes the key sets of A and B comparable the way Python compares
//! them (an editing-intent key such as pen `join` present on one side only is `None` on the
//! other, never a mismatch). The values were validated by the module's own reader before they get
//! here; a dump error is a Python exception all the same (the tween resolves empty).
//!
//! mosca2 has hidden geometry too (`parts`, `history`, `settings`); its dump is not written here, so its tweens are
//! refused as `tween-geometry:mosca2` ([`NOT_DUMPED`]), never guessed.

/// Ported sources whose hidden captured geometry this file does not dump: a tween of them is not resolvable here.
pub const NOT_DUMPED: &[&str] = &["mosca2"];

use serde_json::{Map, Value, json};

use crate::params::{Params, as_list, coerce_float, float_tuple};

/// `_geometry_param_fields(src)` for the ports this file dumps: the one hidden structured field.
pub fn hidden_field(gen: &str) -> Option<&'static str> {
    match gen {
        "pen" => Some("subpaths"),
        "drawing" => Some("strokes"),
        "brush" => Some("strokes"),
        "shape" => Some("ops"),
        _ => None,
    }
}

/// The JSON-mode dump of `gen`'s hidden field as given (`None`: missing, its default `[]`).
pub fn dump(gen: &str, v: Option<&Value>) -> Result<Value, String> {
    let Some(v) = v else { return Ok(json!([])) };
    let list = as_list(gen, v)?;
    let items: Result<Vec<Value>, String> = match gen {
        "pen" => list.iter().map(subpath).collect(),
        "drawing" => list.iter().map(|s| points3(Some(s))).collect(),
        "brush" => list.iter().map(brush_stroke).collect(),
        "shape" => list.iter().map(shape_op).collect(),
        _ => return Err(format!("{gen}: no captured geometry")),
    };
    Ok(Value::Array(items?))
}

fn f(name: &str, v: &Value) -> Result<Value, String> {
    Ok(Value::from(coerce_float(name, v)?))
}

fn obj<'v>(what: &str, v: &'v Value) -> Result<&'v Map<String, Value>, String> {
    v.as_object().ok_or_else(|| format!("{what}: not an object"))
}

/// A string field (a Literal, validated by the reader), its default when missing.
fn word(m: &Map<String, Value>, key: &str, default: Option<&str>) -> Value {
    match m.get(key) {
        Some(v) => v.clone(),
        None => default.map_or(Value::Null, Value::from),
    }
}

fn boolean(m: &Map<String, Value>, key: &str, default: bool) -> Result<Value, String> {
    Ok(Value::Bool(match m.get(key) {
        None => default,
        Some(v) => Params::coerce_bool(key, v)?,
    }))
}

/// `tuple[float, float] | None`
fn handle(name: &str, v: Option<&Value>) -> Result<Value, String> {
    match v {
        None | Some(Value::Null) => Ok(Value::Null),
        Some(v) => {
            let [a, b] = float_tuple::<2>(name, v)?;
            Ok(json!([a, b]))
        }
    }
}

/// `PenAnchor`: x, y, in_handle, out_handle, join
fn anchor(v: &Value) -> Result<Value, String> {
    let m = obj("PenAnchor", v)?;
    let need = |k: &str| m.get(k).ok_or_else(|| format!("PenAnchor.{k}: field required"));
    let mut o = Map::new();
    o.insert("x".into(), f("x", need("x")?)?);
    o.insert("y".into(), f("y", need("y")?)?);
    o.insert("in_handle".into(), handle("in_handle", m.get("in_handle"))?);
    o.insert("out_handle".into(), handle("out_handle", m.get("out_handle"))?);
    o.insert("join".into(), word(m, "join", None));
    Ok(Value::Object(o))
}

fn anchors(v: Option<&Value>) -> Result<Value, String> {
    match v {
        None => Ok(json!([])),
        Some(v) => Ok(Value::Array(as_list("anchors", v)?.iter().map(anchor).collect::<Result<_, _>>()?)),
    }
}

/// `PenSubpath`: anchors, closed, filled, kind
fn subpath(v: &Value) -> Result<Value, String> {
    let m = obj("PenSubpath", v)?;
    let mut o = Map::new();
    o.insert("anchors".into(), anchors(m.get("anchors"))?);
    o.insert("closed".into(), boolean(m, "closed", false)?);
    let filled = match m.get("filled") {
        None | Some(Value::Null) => Value::Null,
        Some(x) => Value::Bool(Params::coerce_bool("filled", x)?),
    };
    o.insert("filled".into(), filled);
    o.insert("kind".into(), word(m, "kind", Some("bezier")));
    Ok(Value::Object(o))
}

/// `list[tuple[float, float, float]]`
fn points3(v: Option<&Value>) -> Result<Value, String> {
    let Some(v) = v else { return Ok(json!([])) };
    let pts = as_list("points", v)?
        .iter()
        .map(|p| float_tuple::<3>("points", p).map(|[x, y, t]| json!([x, y, t])))
        .collect::<Result<_, _>>()?;
    Ok(Value::Array(pts))
}

fn radius(m: &Map<String, Value>) -> Result<Value, String> {
    match m.get("radius") {
        None => Ok(Value::from(5.0)),
        Some(v) => f("radius", v),
    }
}

/// `BrushStroke`: points, mode, radius
fn brush_stroke(v: &Value) -> Result<Value, String> {
    let m = obj("BrushStroke", v)?;
    let mut o = Map::new();
    o.insert("points".into(), points3(m.get("points"))?);
    o.insert("mode".into(), word(m, "mode", Some("paint")));
    o.insert("radius".into(), radius(m)?);
    Ok(Value::Object(o))
}

/// `ShapeOp`, by its `kind`: `BrushOp` (kind, mode, points, radius) or `PenOp` (kind, mode, anchors, closed)
fn shape_op(v: &Value) -> Result<Value, String> {
    let m = obj("ShapeOp", v)?;
    let mut o = Map::new();
    let kind = m.get("kind").and_then(Value::as_str).ok_or("ops: no kind")?;
    o.insert("kind".into(), Value::from(kind));
    o.insert("mode".into(), word(m, "mode", Some("add")));
    match kind {
        "brush" => {
            o.insert("points".into(), points3(m.get("points"))?);
            o.insert("radius".into(), radius(m)?);
        }
        "pen" => {
            o.insert("anchors".into(), anchors(m.get("anchors"))?);
            o.insert("closed".into(), boolean(m, "closed", false)?);
        }
        other => return Err(format!("ops: unknown kind {other}")),
    }
    Ok(Value::Object(o))
}

// --- _blend_geometry ---------------------------------------------------------------------------------

#[derive(Clone, Copy)]
enum Num {
    I(i64),
    F(f64),
}

/// `_is_number`: an int or a float, never a bool.
fn num(v: &Value) -> Option<Num> {
    match v {
        Value::Number(n) if n.is_i64() => n.as_i64().map(Num::I),
        Value::Number(n) if n.is_f64() => n.as_f64().map(Num::F),
        _ => None,
    }
}

fn numf(n: Num) -> f64 {
    match n {
        Num::I(i) => i as f64,
        Num::F(x) => x,
    }
}

/// `_is_handle`: `None`, or a list of two numbers.
fn is_handle(v: &Value) -> bool {
    match v {
        Value::Null => true,
        Value::Array(a) => a.len() == 2 && num(&a[0]).is_some() && num(&a[1]).is_some(),
        _ => false,
    }
}

/// `_blend_geometry(a, b, t)`: `None` is `_NO_BLEND` (the structures differ; the caller keeps the stepped value).
pub fn blend(a: &Value, b: &Value, t: f64) -> Option<Value> {
    let step = || Some(if t < 0.5 { a.clone() } else { b.clone() });
    if let (Some(x), Some(y)) = (num(a), num(b)) {
        // a + (b - a) * t; int(round(out)) when both are ints
        return Some(match (x, y) {
            (Num::I(p), Num::I(q)) => Value::from(crate::pyfloat::round(p as f64 + (q - p) as f64 * t)),
            _ => Value::from(numf(x) + (numf(y) - numf(x)) * t),
        });
    }
    if a.is_boolean() || b.is_boolean() {
        return step();
    }
    match (a, b) {
        (Value::String(_), Value::String(_)) => return step(),
        (Value::Null, Value::Null) => return Some(Value::Null),
        (Value::Null, Value::String(_)) | (Value::String(_), Value::Null) => return step(),
        _ => {}
    }
    if is_handle(a) && is_handle(b) {
        let pair = |v: &Value| match v {
            Value::Array(h) => (numf(num(&h[0]).unwrap()), numf(num(&h[1]).unwrap())),
            _ => (0.0, 0.0),
        };
        let (va, vb) = (pair(a), pair(b));
        return Some(json!([va.0 + (vb.0 - va.0) * t, va.1 + (vb.1 - va.1) * t]));
    }
    match (a, b) {
        (Value::Array(xs), Value::Array(ys)) if xs.len() == ys.len() => {
            xs.iter().zip(ys).map(|(x, y)| blend(x, y, t)).collect::<Option<Vec<_>>>().map(Value::Array)
        }
        (Value::Object(xs), Value::Object(ys)) if xs.len() == ys.len() && xs.keys().all(|k| ys.contains_key(k)) => {
            let mut out = Map::new();
            for (k, x) in xs {
                out.insert(k.clone(), blend(x, &ys[k], t)?);
            }
            Some(Value::Object(out))
        }
        _ => None,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn numbers_handles_and_mismatches() {
        assert_eq!(blend(&json!(1.0), &json!(3.0), 0.25), Some(json!(1.5)));
        assert_eq!(blend(&json!(1), &json!(4), 0.5), Some(json!(2))); // round half to even
        assert_eq!(blend(&json!(null), &json!([2.0, 4.0]), 0.5), Some(json!([1.0, 2.0])));
        assert_eq!(blend(&json!(true), &json!(false), 0.5), Some(json!(false)));
        assert_eq!(blend(&json!(null), &json!("smooth"), 0.2), Some(json!(null)));
        assert_eq!(blend(&json!([1.0]), &json!([1.0, 2.0, 3.0]), 0.5), None);
        // a bool against None steps (the bool test comes first in `_blend_geometry`)
        assert_eq!(blend(&json!({"filled": null}), &json!({"filled": true}), 0.5), Some(json!({"filled": true})));
        assert_eq!(blend(&json!(1.0), &json!(null), 0.5), None);
        assert_eq!(blend(&json!({"a": 1.0}), &json!({"b": 1.0}), 0.5), None);
    }

    #[test]
    fn dumps_fill_defaults() {
        let d = dump("pen", Some(&json!([{"anchors": [{"x": 1, "y": 2, "out_handle": [1, 0]}]}]))).unwrap();
        assert_eq!(d, json!([{"anchors": [{"x": 1.0, "y": 2.0, "in_handle": null, "out_handle": [1.0, 0.0], "join": null}],
                              "closed": false, "filled": null, "kind": "bezier"}]));
        let s = dump("shape", Some(&json!([{"kind": "brush", "points": [[0, 0, 0]]}]))).unwrap();
        assert_eq!(s, json!([{"kind": "brush", "mode": "add", "points": [[0.0, 0.0, 0.0]], "radius": 5.0}]));
    }
}

