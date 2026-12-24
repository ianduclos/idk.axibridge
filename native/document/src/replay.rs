//! Operations as JSON (`{"op": "patch_layer", "id": ..., "patch": {...}}`): one dispatcher for
//! the parity harness's edit scripts (`axdoc replay`) and for agents on the app's control
//! channel (`doc.apply`), so both speak the same vocabulary. A string `"@N"` names the id of
//! the layer at position N (bottom first) in the current state, `"@gN"` the group at N, so a
//! script can address layers an earlier step created.

use serde_json::{json, Map, Value};

use crate::groups::Target;
use crate::model::id_of;
use crate::ops::{Applied, Coalesce, Document};

/// Every operation name `apply` accepts.
pub const OPS: [&str; 41] = [
    "add_fill_layer", "keep_gesture_study_group", "keep_synthesis_group", "patch_layer", "regenerate", "add_generator_layer", "delete_layers", "delete_targets",
    "duplicate_layer", "duplicate_targets", "group_targets", "ungroup_targets", "transform_targets", "patch_group", "reorder_layers",
    "reparent_targets", "update_project", "set_bed", "append_shape_op", "assign_pen", "insert_gallery_asset", "undo", "redo", "noop",
    "animate_layer", "unanimate_layer", "add_chain_keyframe", "remove_chain_keyframe", "reorder_chain_keyframes", "set_tween_params",
    "create_tween_layer", "explode_tween",
    // the tray (ops::staging)
    "capture_to_staging", "rename_capture_group", "delete_capture_group", "duplicate_capture_group", "reorder_capture_groups",
    "rebake_capture_group", "insert_staged_sheet",
    // a finish on drawn shapes (ops::finish_ops)
    "keep_finish_group",
    // several eyes in one step (ops::visibility_ops)
    "set_visibility",
];

/// `"@N"` / `"@gN"` references replaced by ids, everywhere in `v`.
pub fn bind(doc: &Document, v: &Value) -> Value {
    match v {
        Value::String(s) if s.starts_with('@') => {
            let st = doc.state();
            let (groups, n) = match s.strip_prefix("@g") {
                Some(n) => (true, n),
                None => (false, &s[1..]),
            };
            let Ok(i) = n.parse::<isize>() else { return v.clone() };
            let list = if groups { &st.groups } else { &st.layers };
            let i = if i < 0 { list.len() as isize + i } else { i };
            match list.get(i as usize) {
                Some(o) => json!(id_of(o)),
                None => v.clone(),
            }
        }
        Value::Array(a) => Value::Array(a.iter().map(|x| bind(doc, x)).collect()),
        Value::Object(m) => Value::Object(m.iter().map(|(k, x)| (k.clone(), bind(doc, x))).collect()),
        other => other.clone(),
    }
}

fn s<'a>(op: &'a Value, k: &str) -> Result<&'a str, String> {
    op.get(k).and_then(Value::as_str).ok_or_else(|| format!("`{k}`: a string is required"))
}

fn obj(op: &Value, k: &str) -> Result<Map<String, Value>, String> {
    op.get(k).and_then(Value::as_object).cloned().ok_or_else(|| format!("`{k}`: an object is required"))
}

fn strings(op: &Value, k: &str) -> Result<Vec<String>, String> {
    let a = op.get(k).and_then(Value::as_array).ok_or_else(|| format!("`{k}`: a list of ids is required"))?;
    a.iter().map(|x| x.as_str().map(String::from).ok_or_else(|| format!("`{k}`: ids are strings"))).collect()
}

fn targets(op: &Value) -> Result<Vec<Target>, String> {
    let a = op.get("targets").and_then(Value::as_array).ok_or("`targets`: a list of {kind, id} is required")?;
    a.iter().map(Target::from_json).collect()
}

/// Applies one operation (references already bound or not: they are bound here).
pub fn apply(doc: &mut Document, op: &Value) -> Result<Applied, String> {
    let op = bind(doc, op);
    let name = s(&op, "op")?;
    if let Some(done) = crate::version_ops::apply(doc, name, &op) {
        return done;
    }
    if let Some(done) = crate::ops::asset_ops::apply(doc, name, &op) {
        return done;
    }
    match name {
        "patch_layer" => doc.patch_layer(s(&op, "id")?, &obj(&op, "patch")?),
        "regenerate" => {
            let params = match op.get("params") {
                None | Some(Value::Null) => None,
                Some(Value::Object(m)) => Some(m.clone()),
                Some(_) => return Err("`params`: an object or null".into()),
            };
            doc.regenerate(s(&op, "id")?, params, Coalesce::from_json(op.get("coalesce")))
        }
        "keep_gesture_study_group" => doc.keep_gesture_study_group(&op.get("params").and_then(Value::as_object).cloned().ok_or("`params`: an object")?),
        "keep_synthesis_group" => doc.keep_synthesis_group(&op.get("params").and_then(Value::as_object).cloned().ok_or("`params`: an object")?, op.get("replace").and_then(Value::as_str)),
        "keep_finish_group" => {
            let outlines = op.get("outlines").filter(|v| !v.is_null()).map(crate::finish_ops::outlines_of).transpose()?;
            doc.keep_finish_group(op.get("recipe").unwrap_or(&Value::Null), &strings(&op, "sources")?, outlines, op.get("hide").and_then(Value::as_bool).unwrap_or(true), op.get("replace").and_then(Value::as_str))
        }
        "add_generator_layer" if op.get("assets").is_some_and(Value::is_object) && op.get("module").and_then(Value::as_str) == Some("mosca") => {
            doc.add_mosca_layer(&op.get("params").and_then(Value::as_object).cloned().unwrap_or_default(), op.get("assets").and_then(Value::as_object))
        }
        "add_generator_layer" => doc.add_generator_layer(s(&op, "module")?, &op.get("params").and_then(Value::as_object).cloned().unwrap_or_default()),
        "delete_layers" => doc.delete_layers(&strings(&op, "ids")?, op.get("cascade").and_then(Value::as_bool).unwrap_or(true)),
        "delete_targets" => doc.delete_targets(&targets(&op)?),
        "duplicate_layer" => doc.duplicate_layer(s(&op, "id")?),
        "duplicate_targets" => doc.duplicate_targets(&targets(&op)?),
        "group_targets" => doc.group_targets(&targets(&op)?, op.get("name").and_then(Value::as_str).unwrap_or("Group")),
        "ungroup_targets" => doc.ungroup_targets(&targets(&op)?),
        "transform_targets" => doc.transform_targets(&targets(&op)?, op.get("delta").ok_or("`delta`: {a..f} is required")?),
        "patch_group" => doc.patch_group(s(&op, "id")?, &obj(&op, "patch")?),
        "reorder_layers" => doc.reorder_layers(&strings(&op, "ids")?),
        "reparent_targets" => doc.reparent_targets(&targets(&op)?, op.get("parent_id").and_then(Value::as_str), op.get("before_id").and_then(Value::as_str)),
        "update_project" => doc.update_project(&obj(&op, "patch")?),
        "set_bed" => {
            let n = |k: &str| op.get(k).and_then(Value::as_f64).ok_or_else(|| format!("`{k}`: a number of mm is required"));
            doc.set_bed(n("width")?, n("height")?)
        }
        "append_shape_op" => doc.append_shape_op(s(&op, "id")?, op.get("shape").ok_or("`shape`: a shape op object is required")?),
        "add_fill_layer" => doc.add_fill_layer(&op),
        "assign_pen" => doc.assign_pen(&strings(&op, "ids")?, op.get("pen_id").and_then(Value::as_str)),
        "animate_layer" => doc.animate_layer(s(&op, "id")?),
        "unanimate_layer" => doc.unanimate_layer(s(&op, "id")?),
        "add_chain_keyframe" => doc.add_chain_keyframe(s(&op, "id")?),
        "remove_chain_keyframe" => doc.remove_chain_keyframe(s(&op, "id")?, s(&op, "key")?),
        "reorder_chain_keyframes" => doc.reorder_chain_keyframes(s(&op, "id")?, &strings(&op, "ids")?),
        "set_tween_params" => doc.set_tween_params(s(&op, "id")?, &obj(&op, "values")?),
        "create_tween_layer" => doc.create_tween_layer(s(&op, "a")?, s(&op, "b")?),
        "explode_tween" => doc.explode_tween(s(&op, "id")?),
        "insert_gallery_asset" => doc.insert_gallery_asset(s(&op, "name")?, crate::ops::gallery::paths_from_json(op.get("paths").unwrap_or(&Value::Null))?),
        "undo" => doc.undo(),
        "redo" => doc.redo(),
        "capture_to_staging" => doc.capture_to_staging(&op.get("params").and_then(Value::as_object).cloned().ok_or("`params`: an object")?),
        "rename_capture_group" => doc.rename_capture_group(s(&op, "group_id")?, op.get("name").and_then(Value::as_str).unwrap_or("")),
        "delete_capture_group" => doc.delete_capture_group(s(&op, "group_id")?),
        "duplicate_capture_group" => doc.duplicate_capture_group(s(&op, "group_id")?),
        "reorder_capture_groups" => doc.reorder_capture_groups(&strings(&op, "ids")?),
        "rebake_capture_group" => doc.rebake_capture_group(s(&op, "group_id")?),
        "insert_staged_sheet" => doc.insert_staged_sheet(s(&op, "group_id")?, op.get("sheet_id").and_then(Value::as_str)),
        "set_visibility" => {
            // The keys are layer ids, and may be "@N" references too.
            let keyed: Map<String, Value> = obj(&op, "visible")?
                .into_iter()
                .map(|(k, v)| (bind(doc, &json!(k)).as_str().map(str::to_owned).unwrap_or(k), v))
                .collect();
            doc.set_visibility(&keyed)
        }
        "noop" => Ok(Applied { what: "noop", select: None, answer: Value::Null }),
        other => Err(format!("unknown op `{other}` (ops: {}, keep_version, restore_version, delete_version, versions)", OPS.join(", "))),
    }
}

/// SHA-256 over a drawing's raw bits: per path a filled byte, its point count (u64 LE), then
/// x, y as f64 LE; hex. The harness computes the same on the Python side.
pub fn paths_sha(paths: &[axibridge_engine::Path]) -> String {
    let mut bytes = Vec::with_capacity(paths.iter().map(|p| 9 + 16 * p.points.len()).sum::<usize>() + 8);
    bytes.extend_from_slice(&(paths.len() as u64).to_le_bytes());
    for p in paths {
        bytes.push(p.filled as u8);
        bytes.extend_from_slice(&(p.points.len() as u64).to_le_bytes());
        for &(x, y) in &p.points {
            bytes.extend_from_slice(&x.to_le_bytes());
            bytes.extend_from_slice(&y.to_le_bytes());
        }
    }
    axibridge_engine::sha256::sha256(&bytes).iter().map(|b| format!("{b:02x}")).collect()
}
