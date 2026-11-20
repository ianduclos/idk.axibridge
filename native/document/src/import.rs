//! Importing an old project folder (DOCUMENT.md E1): the engine's loader reads it exactly as
//! Python's `project_io.load_project` does, and the document takes its normalised JSON,
//! completed with Python's defaults, its snapshot geometry and its assets. Nothing is ever
//! written into the folder.
//!
//! Every imported block records `made_with = {engine: "python", module, rev: 0,
//! imported_from: <folder name>}` (C2); svg layers' uploads are carried verbatim
//! (`State::svg_files`); assets are listed by file and read when a package is written.
//!
//! Staged documents (capture sheets' `staging/<id>.svg`) are carried verbatim
//! (`State::staged`). The folder's persisted undo history (`history/undo_*.json`, up to four
//! steps that Python restores on load) is read apart, by [`folder_history`], so a document
//! can be shown before `anand`'s 164 MB entry is parsed; the host attaches it below the
//! document's own undo steps.

use std::collections::{BTreeMap, HashMap};
use std::path::Path as FsPath;
use std::sync::Arc;

use axibridge_engine::{project, Path};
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
    state.staged = Arc::new(staged_documents(&state, dir));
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
                    assets.insert(e.file_name().to_string_lossy().into_owned(), Asset::file(e.path()));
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

/// The capture sheets' files the project names (`staging[].sheets[].file`), verbatim, as
/// `load_project` reads them into `staging_documents`; a missing file is left out, as there.
fn staged_documents(state: &State, dir: &FsPath) -> BTreeMap<String, Arc<Vec<u8>>> {
    let mut out = BTreeMap::new();
    for g in state.meta.get("staging").and_then(Value::as_array).into_iter().flatten() {
        for sheet in g.get("sheets").and_then(Value::as_array).into_iter().flatten() {
            if let Some(file) = sheet.get("file").and_then(Value::as_str).filter(|f| !f.is_empty()) {
                if let Ok(bytes) = std::fs::read(dir.join(file)) {
                    out.insert(file.to_string(), Arc::new(bytes));
                }
            }
        }
    }
    out
}

// -- an old folder's stored history -----------------------------------------------------------

/// One `history/undo_NN.json` (`project_io._history_payload`), read without a JSON tree of
/// its geometry: `project` as JSON, `source_geometry` straight into paths, `svg_files` as
/// text; `staging_documents` (parsed documents, not SVG text) is skipped.
struct Entry {
    project: Value,
    geometry: Vec<(String, Vec<Path>)>,
    svg_files: Vec<(String, String)>,
}

mod de {
    use super::{Entry, Path};
    use serde::de::{Deserialize, Deserializer, IgnoredAny, MapAccess, SeqAccess, Visitor};
    use std::fmt;

    impl<'de> Deserialize<'de> for Entry {
        fn deserialize<D: Deserializer<'de>>(d: D) -> Result<Entry, D::Error> {
            struct V;
            impl<'de> Visitor<'de> for V {
                type Value = Entry;
                fn expecting(&self, f: &mut fmt::Formatter) -> fmt::Result {
                    f.write_str("a history entry")
                }
                fn visit_map<A: MapAccess<'de>>(self, mut m: A) -> Result<Entry, A::Error> {
                    let mut e = Entry { project: serde_json::Value::Null, geometry: Vec::new(), svg_files: Vec::new() };
                    while let Some(k) = m.next_key::<String>()? {
                        match k.as_str() {
                            "project" => e.project = m.next_value()?,
                            "source_geometry" => e.geometry = m.next_value::<Geometry>()?.0,
                            "svg_files" => e.svg_files = m.next_value::<std::collections::BTreeMap<String, String>>()?.into_iter().collect(),
                            _ => {
                                m.next_value::<IgnoredAny>()?;
                            }
                        }
                    }
                    Ok(e)
                }
            }
            d.deserialize_map(V)
        }
    }

    /// `{layer id: [path, ...]}`, in file order.
    struct Geometry(Vec<(String, Vec<Path>)>);

    impl<'de> Deserialize<'de> for Geometry {
        fn deserialize<D: Deserializer<'de>>(d: D) -> Result<Geometry, D::Error> {
            struct V;
            impl<'de> Visitor<'de> for V {
                type Value = Geometry;
                fn expecting(&self, f: &mut fmt::Formatter) -> fmt::Result {
                    f.write_str("source geometry by layer")
                }
                fn visit_map<A: MapAccess<'de>>(self, mut m: A) -> Result<Geometry, A::Error> {
                    let mut out = Vec::new();
                    while let Some(k) = m.next_key::<String>()? {
                        out.push((k, m.next_value::<Paths>()?.0));
                    }
                    Ok(Geometry(out))
                }
            }
            d.deserialize_map(V)
        }
    }

    struct Paths(Vec<Path>);

    impl<'de> Deserialize<'de> for Paths {
        fn deserialize<D: Deserializer<'de>>(d: D) -> Result<Paths, D::Error> {
            struct V;
            impl<'de> Visitor<'de> for V {
                type Value = Paths;
                fn expecting(&self, f: &mut fmt::Formatter) -> fmt::Result {
                    f.write_str("a list of paths")
                }
                fn visit_seq<A: SeqAccess<'de>>(self, mut s: A) -> Result<Paths, A::Error> {
                    let mut out = Vec::new();
                    while let Some(p) = s.next_element::<OnePath>()? {
                        out.push(p.0);
                    }
                    Ok(Paths(out))
                }
            }
            d.deserialize_seq(V)
        }
    }

    /// `Path.model_dump()`: `{"points": [[x, y], ...], "filled": bool}`.
    struct OnePath(Path);

    impl<'de> Deserialize<'de> for OnePath {
        fn deserialize<D: Deserializer<'de>>(d: D) -> Result<OnePath, D::Error> {
            struct V;
            impl<'de> Visitor<'de> for V {
                type Value = OnePath;
                fn expecting(&self, f: &mut fmt::Formatter) -> fmt::Result {
                    f.write_str("a path")
                }
                fn visit_map<A: MapAccess<'de>>(self, mut m: A) -> Result<OnePath, A::Error> {
                    let mut p = Path { points: Vec::new(), filled: false };
                    while let Some(k) = m.next_key::<String>()? {
                        match k.as_str() {
                            "points" => p.points = m.next_value::<Vec<(f64, f64)>>()?,
                            "filled" => p.filled = m.next_value()?,
                            _ => {
                                m.next_value::<IgnoredAny>()?;
                            }
                        }
                    }
                    Ok(OnePath(p))
                }
            }
            d.deserialize_map(V)
        }
    }
}

/// The folder's stored undo history as states, oldest first (`undo_00` is the oldest:
/// `project_io._write_history` writes `history[-4:]` in order). Each project goes through the
/// loader's normalisation and Python's defaults, as the import's own; geometry equal to a
/// block of `current` or of an earlier entry shares that block (Python's in-session history
/// shares unchanged geometry by reference; the files hold copies). Uploads come from the
/// entry; staged documents are the current state's (the entries hold them parsed, not as SVG).
/// No file, no history: an empty list.
pub fn folder_history(dir: &FsPath, current: &State) -> Result<Vec<State>, String> {
    let hist = dir.join("history");
    let mut files: Vec<std::path::PathBuf> = match std::fs::read_dir(&hist) {
        Ok(rd) => rd
            .flatten()
            .map(|e| e.path())
            .filter(|p| {
                let n = p.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default();
                n.starts_with("undo_") && n.ends_with(".json")
            })
            .collect(),
        Err(_) => return Ok(Vec::new()),
    };
    files.sort();
    let folder = dir.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default();
    let mut known: Vec<crate::model::Geo> = current.geometry.values().cloned().collect();
    let mut out = Vec::new();
    for f in files {
        let bytes = std::fs::read(&f).map_err(|e| format!("{}: {e}", f.display()))?;
        let entry: Entry = serde_json::from_slice(&bytes).map_err(|e| format!("{}: {e}", f.display()))?;
        drop(bytes);
        let mut project = entry.project;
        project::normalize(&mut project).map_err(|e| format!("{}: {e}", f.display()))?;
        let mut st = State::from_python_json(&project).map_err(|e| format!("{}: {e}", f.display()))?;
        let modules: HashMap<String, Option<String>> =
            st.layers.iter().map(|l| (id_of(l).to_string(), generator(l).map(String::from))).collect();
        for (id, paths) in entry.geometry {
            let probe = Block::new(paths);
            let shared = known.iter().find(|g| g.points == probe.points && g.key() == probe.key() && g.paths == probe.paths).cloned();
            let g = match shared {
                Some(g) => g,
                None => {
                    let module = modules.get(&id).cloned().flatten();
                    let paths = Arc::try_unwrap(probe).map(|b| b.paths).unwrap_or_default();
                    let g = Block::made(paths, Some(made_with_imported(module.as_deref(), &folder)));
                    known.push(g.clone());
                    g
                }
            };
            st.geometry.insert(id, g);
        }
        let mut svg = BTreeMap::new();
        for (name, text) in entry.svg_files {
            let b = Arc::new(text.into_bytes());
            let b = match current.svg_files.get(&name) {
                Some(c) if **c == *b => c.clone(),
                _ => b,
            };
            svg.insert(name, b);
        }
        st.svg_files = Arc::new(svg);
        st.staged = current.staged.clone();
        out.push(st);
    }
    Ok(out)
}
