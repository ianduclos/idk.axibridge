//! Pen colour swatches in the Layers panel's row menu: below the layer commands, "No pen" and every pen of the library
//! with its colour; a pick gives that pen to the selected layers (the row's, or the multi-selection it is in) in one
//! undo step (`assign_pen`, `POST /api/layers/pen`, document mode; engine mode patches each layer). The panel's rows
//! already end with their pen's swatch, and the inspector's pen picker shows them; the row menu did not.

use crate::Scene;
use crate::server::{Change, Pen, Pick};
use craft::ui::contract::Entry;
use serde_json::{Value, json};

const PREFIX: &str = "pen:";

/// The row menu's pen entries: a separator, No pen, then the library's pens with their swatches.
pub fn entries(pens: &[Pen]) -> Vec<Entry<String>> {
    let mut out = vec![Entry::separator(), Entry::new(PREFIX.to_owned(), "No pen".to_owned()).empty_swatch()];
    out.extend(pens.iter().map(|p| Entry::new(format!("{PREFIX}{}", p.id), format!("Pen: {}", p.name)).swatch(crate::layer_form::hex(p.color.as_deref()))));
    out
}

/// A pen picked in the row menu. False when `command` is not one.
pub fn run(scene: &mut Scene, command: &str) -> bool {
    let Some(pen) = command.strip_prefix(PREFIX) else { return false };
    let ids: Vec<String> = scene
        .selection_ids()
        .into_iter()
        .filter(|id| scene.layer_at(id).is_some_and(|at| scene.layers[at].animation_owner_id.is_none()))
        .collect();
    if ids.is_empty() {
        scene.status = "select a layer to give it a pen".into();
        return true;
    }
    let pen_id = if pen.is_empty() { Value::Null } else { json!(pen) };
    if scene.is_document() {
        scene.worker.change(Change::Call { method: "POST", path: "/api/layers/pen".into(), body: json!({ "ids": ids, "pen_id": pen_id }), what: "pen", pick: Pick::Keep });
    } else {
        for id in ids {
            scene.worker.change(Change::Patch { layer: id, patch: json!({ "pen_id": pen_id }), what: "pen" });
        }
    }
    true
}
