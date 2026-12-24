//! The Python engine's HTTP edit endpoints, as document operations: the app's existing
//! requests (`server::Change::Call`) and an agent's `call_api`-shaped requests reach the
//! document through this one table, so neither needs a second vocabulary. Answers keep the
//! endpoint's shape where the app or the MCP reads it (`{"id"}` of a new layer, `{"targets"}`,
//! `{"group": {"id"}}`, `{"deleted"}`).

use serde_json::{json, Value};

/// The operation a request stands for, or why it has none in this build.
pub fn op_of(method: &str, path: &str, body: &Value) -> Result<Value, String> {
    let path = path.split('?').next().unwrap_or(path);
    let parts: Vec<&str> = path.trim_start_matches('/').trim_start_matches("api/").split('/').collect();
    let get = |k: &str| body.get(k).cloned().unwrap_or(Value::Null);
    let op = match (method, parts.as_slice()) {
        ("PATCH", ["layers", id]) => json!({ "op": "patch_layer", "id": id, "patch": body }),
        ("POST", ["gesture-studies", "keep"]) => json!({ "op": "keep_gesture_study_group", "params": get("params") }),
        ("POST", ["synthesis", "keep"]) => json!({ "op": "keep_synthesis_group", "params": get("params"), "replace": get("replace") }),
        // Document mode only: a finish on the shapes of some layers (the engine has none).
        ("POST", ["finishes", "keep"]) => {
            json!({ "op": "keep_finish_group", "recipe": get("recipe"), "sources": get("sources"), "outlines": get("outlines"), "hide": get("hide"), "replace": get("replace") })
        }
        ("POST", ["layers", "generate"]) if !get("assets").is_null() => json!({ "op": "add_generator_layer", "module": get("module"), "params": get("params"), "assets": get("assets") }),
        ("POST", ["layers", "generate"]) => json!({ "op": "add_generator_layer", "module": get("module"), "params": get("params") }),
        ("POST", ["layers", "delete"]) => json!({ "op": "delete_layers", "ids": get("ids"), "cascade": body.get("cascade").cloned().unwrap_or(json!(true)) }),
        // Document mode only: the engine has no route that gives several layers one pen in one step.
        ("POST", ["layers", "pen"]) => json!({ "op": "assign_pen", "ids": get("ids"), "pen_id": get("pen_id") }),
        // Document mode only: the gallery's asset as a layer, its paths in the body (the app reads the record).
        ("POST", ["gallery", "insert"]) => json!({ "op": "insert_gallery_asset", "name": get("name"), "paths": get("paths") }),
        // Document mode only: several layers' eyes in one undo step (Show only this layer; the engine has no route).
        ("POST", ["layers", "visibility"]) => json!({ "op": "set_visibility", "visible": get("visible") }),
        ("POST", ["layers", "order"]) => json!({ "op": "reorder_layers", "ids": get("ids") }),
        // The Fill tool (the engine's route, its body as is) and versions (the native document's own routes).
        ("POST", ["layers", "fill"]) => {
            let mut op = body.as_object().cloned().unwrap_or_default();
            op.insert("op".into(), json!("add_fill_layer"));
            Value::Object(op)
        }
        ("POST", ["versions"]) => json!({ "op": "keep_version", "name": get("name") }),
        ("POST", ["versions", "list"]) => json!({ "op": "versions" }),
        ("POST", ["versions", id, "restore"]) => json!({ "op": "restore_version", "id": id }),
        ("DELETE", ["versions", id]) => json!({ "op": "delete_version", "id": id }),
        ("POST", ["layers", id, "regenerate"]) => json!({ "op": "regenerate", "id": id, "params": get("params"), "coalesce": get("coalesce") }),
        ("POST", ["layers", id, "shape_op"]) => json!({ "op": "append_shape_op", "id": id, "shape": get("op") }),
        ("POST", ["layers", id, "duplicate"]) => json!({ "op": "duplicate_layer", "id": id }),
        // Animation (animate.rs): the web app's routes.
        ("POST", ["layers", id, "animate"]) => json!({ "op": "animate_layer", "id": id }),
        ("POST", ["layers", id, "unanimate"]) => json!({ "op": "unanimate_layer", "id": id }),
        ("POST", ["layers", id, "chain", "keyframe"]) => json!({ "op": "add_chain_keyframe", "id": id }),
        ("DELETE", ["layers", id, "chain", "keyframe", key]) => json!({ "op": "remove_chain_keyframe", "id": id, "key": key }),
        ("PUT", ["layers", id, "chain", "order"]) => json!({ "op": "reorder_chain_keyframes", "id": id, "ids": get("order") }),
        ("PUT", ["layers", id, "tween"]) => json!({ "op": "set_tween_params", "id": id, "values": body }),
        // Manual tweens (tween_ops.rs).
        ("POST", ["layers", "tween"]) => json!({ "op": "create_tween_layer", "a": get("a"), "b": get("b") }),
        ("POST", ["layers", id, "explode"]) => json!({ "op": "explode_tween", "id": id }),
        ("POST", ["compose", "groups"]) => {
            json!({ "op": "group_targets", "targets": get("targets"), "name": body.get("name").cloned().unwrap_or(json!("Group")) })
        }
        ("PATCH", ["compose", "groups", id]) => json!({ "op": "patch_group", "id": id, "patch": body }),
        ("POST", ["compose", "groups", id, "ungroup"]) => json!({ "op": "ungroup_targets", "targets": [{ "kind": "group", "id": id }] }),
        ("POST", ["compose", "selection", "transform"]) => json!({ "op": "transform_targets", "targets": get("targets"), "delta": get("delta") }),
        ("POST", ["compose", "selection", "reparent"]) => {
            json!({ "op": "reparent_targets", "targets": get("targets"), "parent_id": get("parent_id"), "before_id": get("before_id") })
        }
        ("POST", ["compose", "selection", "duplicate"]) => json!({ "op": "duplicate_targets", "targets": get("targets") }),
        ("POST", ["compose", "selection", "delete"]) => json!({ "op": "delete_targets", "targets": get("targets") }),
        ("POST", ["compose", "selection", "ungroup"]) => json!({ "op": "ungroup_targets", "targets": get("targets") }),
        ("PUT", ["project"]) => json!({ "op": "update_project", "patch": body }),
        ("POST", ["project", "bed"]) => json!({ "op": "set_bed", "width": get("width"), "height": get("height") }),
        // The tray (ops::staging), as the web app's staging routes.
        ("POST", ["staging", "capture"]) => json!({ "op": "capture_to_staging", "params": body }),
        ("PATCH", ["staging", "groups", id]) => json!({ "op": "rename_capture_group", "group_id": id, "name": get("name") }),
        ("DELETE", ["staging", "groups", id]) => json!({ "op": "delete_capture_group", "group_id": id }),
        ("POST", ["staging", "groups", id, "duplicate"]) => json!({ "op": "duplicate_capture_group", "group_id": id }),
        ("POST", ["staging", "groups", id, "rebake"]) => json!({ "op": "rebake_capture_group", "group_id": id }),
        ("POST", ["staging", "groups", id, "sheets", sid, "insert"]) => json!({ "op": "insert_staged_sheet", "group_id": id, "sheet_id": sid }),
        ("POST", ["staging", "reorder"]) => json!({ "op": "reorder_capture_groups", "ids": get("ids") }),
        // Images (asset_ops.rs): the separation stack, the asset table.
        ("POST", ["layers", "separate"]) => {
            json!({ "op": "separate", "module": get("module"), "params": get("params"), "plates": get("plates"), "misregistration_mm": get("misregistration_mm"), "seed": get("seed") })
        }
        ("GET", ["assets"]) => json!({ "op": "assets" }),
        ("DELETE", ["assets"]) => json!({ "op": "remove_unused_assets" }),
        ("DELETE", ["assets", name]) => json!({ "op": "delete_asset", "name": name }),
        ("POST", ["assets", "rename"]) => json!({ "op": "rename_asset", "name": get("name"), "to": get("to") }),
        ("POST", ["undo"]) => json!({ "op": "undo" }),
        ("POST", ["redo"]) => json!({ "op": "redo" }),
        ("POST", ["project", "save"]) | ("POST", ["project", "new"]) | ("POST", ["recovery", ..]) => {
            return Err("this build does not save; use engine mode (--engine) to keep work".into())
        }
        _ => return Err(format!("{method} {path} is not a document operation in this build")),
    };
    Ok(op)
}
