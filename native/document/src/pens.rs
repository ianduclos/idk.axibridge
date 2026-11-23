//! Pens (native/DOCUMENT.md B1): the machine pen library merged over the document's `pens_used`, a pen copied into
//! `pens_used` when a layer starts using it, and the library file the Python app shares.
//!
//! * [`Document::assign_pen`]: one pen (or none) on several layers, one undo step, the pen snapshotted into
//!   `pens_used` as `update_layer` does (`session.py` `_snapshot_pen`).
//! * [`Document::set_library`]: the library this document resolves and plots with, replaced when the machine's
//!   `pens.json` changed. As the engine's `POST /api/pens` does for its open project (`api.py` `upsert_pen`), a pen
//!   the document already carries in `pens_used` gets its snapshot refreshed, outside the undo history. A pen gone
//!   from the library stays in `pens_used`: the document still draws and plots with it.
//! * [`write_change`]: one pen added, changed or removed in `CONFIG_DIR/pens.json` without the engine, by re-reading
//!   the file just before, changing only that pen, and replacing the file atomically (a temporary file in the same
//!   folder, flushed, then renamed over it), so a write the Python app made since is kept and a crash never leaves a
//!   half-written library. This is the path for when no engine answers; while one runs, the app goes through the
//!   engine's own routes instead, because the engine keeps the library in memory and rewrites the whole file on each
//!   change (`stores.py` `PenLibrary`), which would undo a write made beside it.
//!
//! A child module of `ops`, so it reaches the document's state and history as the other operations do.

use super::{Applied, Document};
use crate::model::{Obj, complete_pen};
use serde_json::{Value, json};
use std::path::Path as FsPath;
use std::sync::Arc;

/// The pen's id in a completed pen, or "".
pub fn id(pen: &Value) -> &str {
    pen.get("id").and_then(Value::as_str).unwrap_or("")
}

/// The library's pens completed as `Pen.model_dump()` (bounds checked); an id is required.
pub fn completed(pen: &Value) -> Result<Value, String> {
    let done = complete_pen(pen)?;
    if id(&done).is_empty() {
        return Err("a pen needs an id".into());
    }
    let color = done.get("color").and_then(Value::as_str).unwrap_or("");
    if !is_hex(color) {
        return Err(format!("color: '{color}' is not #rrggbb"));
    }
    Ok(done)
}

/// `#rrggbb`, as the web app's colour input writes it.
pub fn is_hex(color: &str) -> bool {
    color.len() == 7 && color.starts_with('#') && color[1..].chars().all(|c| c.is_ascii_hexdigit())
}

impl Document {
    /// The pen `id` as this document draws and plots it: the library's, else its own snapshot in `pens_used`.
    pub fn pen(&self, id: &str) -> Option<Value> {
        self.pens.iter().find(|p| self::id(p) == id).cloned().or_else(|| self.state.meta.get("pens_used").and_then(|u| u.get(id)).cloned())
    }

    /// `pen` (or none, for `None` or "") on every layer of `ids`: one undo step, one revision. The pen must be in
    /// the library or already in `pens_used`; a library pen is copied into `pens_used`.
    pub fn assign_pen(&mut self, ids: &[String], pen: Option<&str>) -> Result<Applied, String> {
        if ids.is_empty() {
            return Err("no layers to give a pen".into());
        }
        let pen = pen.filter(|p| !p.is_empty());
        if let Some(p) = pen.filter(|p| self.pen(p).is_none()) {
            return Err(format!("unknown pen: '{p}' (not in the pen library nor in the document's pens)"));
        }
        let mut candidate = self.state.clone();
        for layer in ids {
            let at = candidate.layer_index(layer).ok_or_else(|| format!("unknown layer: '{layer}'"))?;
            candidate.layer_mut(at).insert("pen_id".into(), pen.map_or(Value::Null, |p| json!(p)));
        }
        self.snapshot_pen(&mut candidate, pen);
        self.commit(candidate, None);
        Ok(Applied { what: "pen", select: None, answer: json!({ "ids": ids, "pen_id": pen }) })
    }

    /// Replaces the machine library this document resolves and plots with (`pens`, completed). Returns false when
    /// nothing changed. Otherwise the revision moves on (the drawing depends on the pens' line widths) and every pen
    /// in `pens_used` that the library also has takes the library's values, outside history, as `upsert_pen` keeps
    /// the open project's snapshot fresh.
    pub fn set_library(&mut self, pens: Vec<Value>) -> bool {
        if pens == self.pens {
            return false;
        }
        self.pens = pens;
        let used = self.state.meta.get("pens_used").and_then(Value::as_object).cloned().unwrap_or_default();
        let mut fresh: Option<Obj> = None;
        for (id, snapshot) in &used {
            if let Some(found) = self.pens.iter().find(|p| self::id(p) == id && *p != snapshot) {
                fresh.get_or_insert_with(|| used.clone()).insert(id.clone(), found.clone());
            }
        }
        if let Some(fresh) = fresh {
            Arc::make_mut(&mut self.state.meta).insert("pens_used".into(), Value::Object(fresh));
        }
        self.rev += 1;
        true
    }
}

/// One change to the library file.
#[derive(Clone, Debug)]
pub enum Change {
    /// Adds the pen, or replaces the one with its id where it stands.
    Upsert(Value),
    Delete(String),
}

/// The library file's pens, raw (`{"pens": [...]}`; a bare list is read too). Missing: none. Unreadable or not JSON:
/// an error, so a file this build cannot read is never written over.
pub fn read_raw(path: &FsPath) -> Result<Vec<Value>, String> {
    let text = match std::fs::read_to_string(path) {
        Ok(text) => text,
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(Vec::new()),
        Err(e) => return Err(format!("{}: {e}", path.display())),
    };
    let v: Value = serde_json::from_str(&text).map_err(|e| format!("{}: {e}", path.display()))?;
    match v.get("pens").and_then(Value::as_array).or_else(|| v.as_array()) {
        Some(list) => Ok(list.clone()),
        None => Err(format!("{}: no `pens` list", path.display())),
    }
}

/// The file's text for `pens`, as `_PenFile(pens).model_dump_json(indent=2)` lays it out.
pub fn file_text(pens: &[Value]) -> String {
    serde_json::to_string_pretty(&json!({ "pens": pens })).unwrap_or_else(|_| "{\"pens\": []}".into())
}

/// `change` applied to `list`: an upsert keeps its pen's place (Python's dict order), a new pen goes last.
pub fn applied(mut list: Vec<Value>, change: &Change) -> Vec<Value> {
    match change {
        Change::Upsert(pen) => match list.iter().position(|p| id(p) == id(pen)) {
            Some(at) => list[at] = pen.clone(),
            None => list.push(pen.clone()),
        },
        Change::Delete(gone) => list.retain(|p| id(p) != gone),
    }
    list
}

/// Applies `change` to the library file at `path`: re-read, changed, written atomically. Returns the library as
/// written (completed pens). An upsert's pen is validated first; nothing is written when it is out of bounds.
pub fn write_change(path: &FsPath, change: &Change) -> Result<Vec<Value>, String> {
    if let Change::Upsert(pen) = change {
        completed(pen)?;
    }
    let list = applied(read_raw(path)?, change);
    write_atomic(path, file_text(&list).as_bytes())?;
    Ok(list.iter().filter_map(|p| complete_pen(p).ok()).collect())
}

/// `bytes` at `path` by a temporary file beside it (flushed to disk) renamed over it. The temporary name is this
/// process's own, never the Python store's (`pens.tmp`).
pub fn write_atomic(path: &FsPath, bytes: &[u8]) -> Result<(), String> {
    use std::io::Write as _;
    let dir = path.parent().ok_or_else(|| format!("{}: no folder", path.display()))?;
    std::fs::create_dir_all(dir).map_err(|e| format!("{}: {e}", dir.display()))?;
    let name = path.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_else(|| "pens.json".into());
    // Two threads of this process may save the same file at once: each gets its own temporary name.
    static NEXT: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
    let serial = NEXT.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
    let tmp = dir.join(format!(".{name}.native-{}-{serial}.tmp", std::process::id()));
    let written = (|| -> std::io::Result<()> {
        let mut file = std::fs::File::create(&tmp)?;
        file.write_all(bytes)?;
        file.sync_all()?;
        std::fs::rename(&tmp, path)
    })();
    if let Err(e) = written {
        let _ = std::fs::remove_file(&tmp);
        return Err(format!("{}: {e}", path.display()));
    }
    Ok(())
}

/// A pen's offset under the holder calibration (`stores.py` `HolderCalibration.offset_for`): the nib's displacement
/// `(dx, dy)` per mm of barrel times the barrel's diameter. Compensation moves the pass by the negative of it.
pub fn nib_offset(dx_per_mm: f64, dy_per_mm: f64, barrel_mm: f64) -> (f64, f64) {
    (dx_per_mm * barrel_mm, dy_per_mm * barrel_mm)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::model::State;

    fn pen(id: &str, color: &str, line: f64) -> Value {
        complete_pen(&json!({ "id": id, "name": id, "color": color, "line_diameter_mm": line })).unwrap()
    }

    fn doc_with(layers: usize, library: Vec<Value>) -> Document {
        let layers: Vec<Value> = (0..layers)
            .map(|i| json!({ "id": format!("L{i}"), "name": format!("layer {i}"), "source": { "type": "svg" } }))
            .collect();
        let mut doc = Document::new(State::from_python_json(&json!({ "name": "t", "layers": layers })).unwrap());
        doc.pens = library;
        doc
    }

    fn pen_of(doc: &Document, layer: &str) -> Value {
        doc.state().layer(layer).unwrap().get("pen_id").cloned().unwrap_or(Value::Null)
    }

    #[test]
    fn a_pen_on_two_layers_is_one_undo_step_and_travels_with_the_document() {
        let mut doc = doc_with(3, vec![pen("red", "#c03030", 0.5)]);
        let rev = doc.rev();
        doc.assign_pen(&["L0".into(), "L2".into()], Some("red")).unwrap();
        assert_eq!(doc.rev(), rev + 1);
        assert_eq!(pen_of(&doc, "L0"), json!("red"));
        assert_eq!(pen_of(&doc, "L1"), Value::Null);
        assert_eq!(pen_of(&doc, "L2"), json!("red"));
        assert_eq!(doc.state().meta["pens_used"]["red"]["color"], json!("#c03030"));
        doc.undo().unwrap();
        assert_eq!(pen_of(&doc, "L0"), Value::Null);
        assert_eq!(pen_of(&doc, "L2"), Value::Null);
        assert!(!doc.can_undo());
        doc.redo().unwrap();
        assert_eq!(pen_of(&doc, "L2"), json!("red"));
    }

    #[test]
    fn an_unknown_pen_or_layer_changes_nothing() {
        let mut doc = doc_with(2, vec![pen("red", "#c03030", 0.5)]);
        assert!(doc.assign_pen(&["L0".into()], Some("nope")).is_err());
        assert!(doc.assign_pen(&["L0".into(), "L9".into()], Some("red")).is_err());
        assert!(doc.assign_pen(&[], Some("red")).is_err());
        assert_eq!(pen_of(&doc, "L0"), Value::Null);
        assert!(!doc.can_undo());
        // None takes the pen off, and a pen the library lost but the document carries can still be given.
        doc.assign_pen(&["L0".into()], Some("red")).unwrap();
        doc.set_library(Vec::new());
        doc.assign_pen(&["L1".into()], Some("red")).unwrap();
        doc.assign_pen(&["L0".into()], None).unwrap();
        assert_eq!(pen_of(&doc, "L0"), Value::Null);
        assert_eq!(pen_of(&doc, "L1"), json!("red"));
    }

    #[test]
    fn a_library_change_refreshes_the_snapshot_and_a_deleted_pen_stays() {
        let mut doc = doc_with(1, vec![pen("red", "#c03030", 0.5), pen("blue", "#3030c0", 0.3)]);
        doc.assign_pen(&["L0".into()], Some("red")).unwrap();
        let undo_depth_before = doc.stacks().0.len();
        let rev = doc.rev();
        assert!(!doc.set_library(doc.pens.clone()));
        assert_eq!(doc.rev(), rev);
        // Edited in the library: the snapshot follows, outside history.
        assert!(doc.set_library(vec![pen("red", "#ff0000", 1.2), pen("blue", "#3030c0", 0.3)]));
        assert_eq!(doc.rev(), rev + 1);
        assert_eq!(doc.stacks().0.len(), undo_depth_before);
        assert_eq!(doc.state().meta["pens_used"]["red"]["color"], json!("#ff0000"));
        assert_eq!(doc.diameters()["red"], 1.2);
        // Gone from the library: the document keeps drawing with its snapshot.
        assert!(doc.set_library(vec![pen("blue", "#3030c0", 0.3)]));
        assert_eq!(doc.state().meta["pens_used"]["red"]["line_diameter_mm"], json!(1.2));
        assert_eq!(doc.diameters()["red"], 1.2);
        assert_eq!(doc.pen("red").unwrap()["color"], json!("#ff0000"));
        assert!(doc.state().meta["pens_used"].get("blue").is_none());
    }

    #[test]
    fn the_host_takes_a_new_library_and_says_so() {
        use crate::host::{Event, Handle};
        let doc = doc_with(1, vec![pen("red", "#c03030", 0.5)]);
        let mut handle = Handle::start(doc, || {});
        let remote = handle.remote();
        remote.apply(json!({ "op": "assign_pen", "ids": ["L0"], "pen_id": "red" })).unwrap();
        let wait_for = |handle: &mut Handle, what: &str, seconds: u64| -> Option<State> {
            let deadline = std::time::Instant::now() + std::time::Duration::from_secs(seconds);
            while std::time::Instant::now() < deadline {
                for e in handle.poll() {
                    if let Event::Changed { what: w, state, .. } = e {
                        if w == what {
                            return Some(state);
                        }
                    }
                }
                std::thread::sleep(std::time::Duration::from_millis(10));
            }
            None
        };
        remote.set_pens(vec![pen("red", "#00aa00", 2.0)]);
        let state = wait_for(&mut handle, "pens", 10).expect("a Changed (pens)");
        assert_eq!(state.meta["pens_used"]["red"]["color"], json!("#00aa00"));
        assert_eq!(remote.published().state.meta["pens_used"]["red"]["line_diameter_mm"], json!(2.0));
        // The same library again: nothing to say.
        remote.set_pens(vec![pen("red", "#00aa00", 2.0)]);
        assert!(wait_for(&mut handle, "pens", 1).is_none());
    }

    fn temp_dir(name: &str) -> std::path::PathBuf {
        let dir = std::env::temp_dir().join(format!("axdoc-pens-{name}-{}-{}", std::process::id(), crate::ops::random_id()));
        std::fs::create_dir_all(&dir).unwrap();
        dir
    }

    #[test]
    fn the_file_is_reread_before_each_write_so_a_change_made_beside_it_is_kept() {
        let dir = temp_dir("merge");
        let path = dir.join("pens.json");
        // Written by Python first (its own layout and key order).
        std::fs::write(&path, r##"{"pens": [{"id": "a1", "name": "fine liner", "color": "#26241f", "barrel_diameter_mm": 10.0, "line_diameter_mm": 0.3, "opacity": 1.0, "pen_pos_down": null, "pen_pos_up": null}]}"##).unwrap();
        let written = write_change(&path, &Change::Upsert(pen("b2", "#2050c0", 0.8))).unwrap();
        assert_eq!(written.iter().map(|p| id(p)).collect::<Vec<_>>(), ["a1", "b2"]);
        // The Python app adds a pen behind this app's back; the next write here keeps it.
        let mut list = read_raw(&path).unwrap();
        list.push(pen("c3", "#c02050", 0.5));
        std::fs::write(&path, file_text(&list)).unwrap();
        let written = write_change(&path, &Change::Upsert(pen("b2", "#00ff00", 0.8))).unwrap();
        assert_eq!(written.iter().map(|p| id(p)).collect::<Vec<_>>(), ["a1", "b2", "c3"]);
        assert_eq!(written[1]["color"], json!("#00ff00"));
        let written = write_change(&path, &Change::Delete("a1".into())).unwrap();
        assert_eq!(written.iter().map(|p| id(p)).collect::<Vec<_>>(), ["b2", "c3"]);
        // What is on disk is what the Python store reads: `{"pens": [...]}`, every field there.
        let back = crate::import::read_pen_library(&path);
        assert_eq!(back, written);
        // No temporary file left beside it.
        let names: Vec<String> = std::fs::read_dir(&dir).unwrap().map(|e| e.unwrap().file_name().to_string_lossy().into_owned()).collect();
        assert_eq!(names, ["pens.json"]);
        std::fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn a_bad_pen_or_an_unreadable_file_writes_nothing() {
        let dir = temp_dir("refuse");
        let path = dir.join("pens.json");
        assert!(write_change(&path, &Change::Upsert(json!({ "id": "x", "line_diameter_mm": 20.0 }))).is_err());
        assert!(write_change(&path, &Change::Upsert(json!({ "id": "x", "opacity": 0.0 }))).is_err());
        assert!(write_change(&path, &Change::Upsert(json!({ "id": "x", "color": "red" }))).is_err());
        assert!(write_change(&path, &Change::Upsert(json!({ "name": "no id" }))).is_err());
        assert!(!path.exists());
        std::fs::write(&path, "{ not json").unwrap();
        assert!(write_change(&path, &Change::Upsert(pen("ok", "#000000", 0.4))).is_err());
        assert_eq!(std::fs::read_to_string(&path).unwrap(), "{ not json");
        // A missing file is an empty library: the first write creates it.
        std::fs::remove_file(&path).unwrap();
        assert_eq!(write_change(&path, &Change::Upsert(pen("ok", "#000000", 0.4))).unwrap().len(), 1);
        std::fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn bounds_are_the_python_pens() {
        for (field, bad, good) in [("barrel_diameter_mm", 0.5, 1.0), ("barrel_diameter_mm", 31.0, 30.0), ("line_diameter_mm", 0.02, 0.03),
                                   ("line_diameter_mm", 10.5, 10.0), ("opacity", 0.04, 0.05), ("opacity", 1.01, 1.0),
                                   ("pen_pos_down", -1.0, 0.0), ("pen_pos_up", 101.0, 100.0)] {
            assert!(completed(&json!({ "id": "p", field: bad })).is_err(), "{field} = {bad}");
            assert!(completed(&json!({ "id": "p", field: good })).is_ok(), "{field} = {good}");
        }
        assert_eq!(nib_offset(0.01, -0.02, 10.0), (0.1, -0.2));
    }
}
