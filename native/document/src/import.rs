//! Importing an old project folder (DOCUMENT.md E1): the engine's loader reads it exactly as
//! Python's `project_io.load_project` does, and the document takes its normalised JSON,
//! completed with Python's defaults, its snapshot geometry and its assets. Nothing is ever
//! written into the folder.
//!
//! Stage 1 does not bring the folder's persisted undo history (`history/undo_*.json`, up to
//! four steps that Python restores on load): the document starts with an empty history.

use std::path::Path as FsPath;

use axibridge_engine::project;
use serde_json::Value;

use crate::model::{Block, State};
use crate::ops::Document;

/// Reads `dir` into a new document. `pens` is the machine pen library (completed `Pen`
/// dumps); the folder's `assets/` become the engine's asset store.
pub fn import_folder(dir: &FsPath, pens: Vec<Value>) -> Result<Document, String> {
    let loaded = project::load(dir)?;
    let mut json = loaded.json.clone();
    // Externalised capture snapshots (`staging/snapshot-<id>.json`), as load_project reads them.
    if let Some(groups) = json.get_mut("staging").and_then(Value::as_array_mut) {
        for g in groups.iter_mut() {
            if !g.get("snapshot").is_none_or(Value::is_null) {
                continue;
            }
            let Some(id) = g.get("id").and_then(Value::as_str).map(String::from) else { continue };
            let file = dir.join("staging").join(format!("snapshot-{id}.json"));
            if let Ok(text) = std::fs::read_to_string(&file) {
                let snap: Value = serde_json::from_str(&text).map_err(|e| format!("{}: {e}", file.display()))?;
                if let Some(o) = g.as_object_mut() {
                    o.insert("snapshot".into(), snap);
                }
            }
        }
    }
    let mut state = State::from_python_json(&json)?;
    for (id, paths) in loaded.geometry {
        state.geometry.insert(id, Block::new(paths));
    }
    let store = axibridge_engine::image::assets::store();
    match &loaded.assets_dir {
        Some(assets) => store.load_dir(assets)?,
        None => store.replace_all(Vec::new()),
    }
    let mut doc = Document::new(state);
    doc.pens = pens;
    doc.unreadable = loaded.unreadable;
    doc.imported_from = Some(dir.to_path_buf());
    Ok(doc)
}

/// The machine pen library from `CONFIG_DIR/pens.json` (`{"pens": [...]}`), each pen
/// completed as `Pen.model_dump()`; empty when the file is missing or unreadable.
pub fn read_pen_library(path: &FsPath) -> Vec<Value> {
    let Ok(text) = std::fs::read_to_string(path) else { return Vec::new() };
    let Ok(v) = serde_json::from_str::<Value>(&text) else { return Vec::new() };
    let list = v.get("pens").and_then(Value::as_array).cloned().or_else(|| v.as_array().cloned()).unwrap_or_default();
    list.iter().filter_map(|p| crate::model::complete_pen(p).ok()).collect()
}
