//! Importing an old project folder (DOCUMENT.md E1): the engine's loader reads it exactly as
//! Python's `project_io.load_project` does, and the document takes its normalised JSON,
//! completed with Python's defaults, its snapshot geometry and its assets. Nothing is ever
//! written into the folder.
//!
//! Every imported block records `made_with = {engine: "python", module, rev: 0,
//! imported_from: <folder name>}` (C2); svg layers' uploads are carried verbatim
//! (`State::svg_files`); assets are listed by file and read when a package is written.
//!
//! Stage 1 does not bring the folder's persisted undo history (`history/undo_*.json`, up to
//! four steps that Python restores on load): the document starts with an empty history.

use std::collections::{BTreeMap, HashMap};
use std::path::Path as FsPath;
use std::sync::Arc;

use axibridge_engine::project;
use serde_json::Value;

use crate::model::{generator, get_str, id_of, made_with_imported, source, Block, State};
use crate::ops::{Asset, AssetTable, Document};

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
    let folder = dir.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default();
    let mut svg_files = BTreeMap::new();
    for l in &state.layers {
        let src = source(l);
        if get_str(src, "type") == Some("svg") {
            if let Some(file) = get_str(src, "file") {
                // An unreadable upload is already in `loaded.unreadable` through its geometry.
                if let Ok(bytes) = std::fs::read(dir.join(file)) {
                    svg_files.insert(file.to_string(), Arc::new(bytes));
                }
            }
        }
    }
    state.svg_files = Arc::new(svg_files);
    let modules: HashMap<String, Option<String>> =
        state.layers.iter().map(|l| (id_of(l).to_string(), generator(l).map(String::from))).collect();
    for (id, paths) in loaded.geometry {
        let module = modules.get(&id).cloned().flatten();
        state.geometry.insert(id, Block::made(paths, Some(made_with_imported(module.as_deref(), &folder))));
    }
    let store = axibridge_engine::image::assets::store();
    let mut assets = AssetTable::new();
    match &loaded.assets_dir {
        Some(dir) => {
            store.load_dir(dir)?;
            // The same files the store took, by the same names (`load_dir`).
            for e in std::fs::read_dir(dir).map_err(|e| format!("{}: {e}", dir.display()))? {
                let e = e.map_err(|e| e.to_string())?;
                if e.file_type().map_err(|e| e.to_string())?.is_file() {
                    assets.insert(e.file_name().to_string_lossy().into_owned(), Asset::File(e.path()));
                }
            }
        }
        None => store.replace_all(Vec::new()),
    }
    let mut doc = Document::new(state);
    doc.assets = assets;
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
