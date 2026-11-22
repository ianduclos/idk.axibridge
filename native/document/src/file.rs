//! The document's file life (DOCUMENT.md K phase B, D5-D8): which package it belongs to,
//! whether it is dirty, saving, the lock, recovery points and the untitled store.
//!
//! * **Dirty** is the current state's content id (its state manifest's name,
//!   [`package::content_id`]) against the id of the state last saved, opened or started from,
//!   as Python's fingerprint works (`recovery_state.py`): undoing back to the saved state makes
//!   the document clean again. Assets count, as Python's fingerprint counts its asset store.
//! * **The lock** (`.lock`, `flock`) is taken when a package is opened or saved; a package
//!   another app holds opens read-only and refuses Save (Save As still works).
//! * **Recovery points** (D7) go into the document's own package as `recovery.json`, leaving
//!   `document.json` alone. A document never saved, or open read-only, keeps them in
//!   `CONFIG_DIR/untitled/<id>.axibridge` (machine-level, as today's recovery folder); that
//!   package is offered at the next start and moves to its place on the first Save As.
//! * **Old projects** (D8) open as a new untitled document named after the folder; the first
//!   Save proposes `<folder>.axibridge` beside it. The folder is never written.
//!
//! `CONFIG_DIR` is `AXIBRIDGE_CONFIG_DIR` when set, else `~/.axibridge`, as Python's is.

use std::fs;
use std::path::{Path as FsPath, PathBuf};

use serde_json::{json, Value};

use crate::model::State;
use crate::ops::Document;
use crate::package::{self, Lock, RecoveryInfo, Resolved, WriteReport};
use crate::pieces::{hex, random_name, Hash};

/// The extension of a document package (D1 (a)).
pub const EXTENSION: &str = "axibridge";

/// `CONFIG_DIR`: `AXIBRIDGE_CONFIG_DIR`, else `~/.axibridge`.
pub fn config_dir() -> PathBuf {
    match std::env::var_os("AXIBRIDGE_CONFIG_DIR") {
        Some(d) if !d.is_empty() => PathBuf::from(d),
        _ => PathBuf::from(std::env::var_os("HOME").unwrap_or_else(|| "/".into())).join(".axibridge"),
    }
}

/// Where never-saved documents keep their recovery points.
pub fn untitled_dir() -> PathBuf {
    config_dir().join("untitled")
}

/// Which package a document belongs to, and what it was when last saved.
#[derive(Default)]
pub struct FileState {
    /// The package, once opened from or saved to one.
    pub path: Option<PathBuf>,
    /// The content id of the state last saved, opened or started from; `None` for work that
    /// was never kept (a restored untitled document), which is always dirty.
    pub saved: Option<Hash>,
    /// Another app holds the package's lock: Save is refused.
    pub read_only: bool,
    /// This document's package in the untitled store (never saved, or read-only).
    pub untitled: Option<PathBuf>,
    /// A recovery point found on open whose state differs from the saved one (D7).
    pub recovery: Option<RecoveryInfo>,
    /// Content id of the last recovery point written, so a timer writes only new work.
    pub last_point: Option<Hash>,
    /// Opened from an old folder whose stored history the host is still to read and attach
    /// (`import::folder_history`, after the drawing is shown).
    pub history_pending: bool,
    /// The named snapshots as last saved or opened: a snapshot kept since is unkept work.
    pub saved_snapshots: Vec<Value>,
    lock: Option<Lock>,
    untitled_lock: Option<Lock>,
}

/// A never-saved document found in the untitled store.
#[derive(Clone, Debug)]
pub struct UntitledOffer {
    pub path: PathBuf,
    pub info: RecoveryInfo,
}

impl UntitledOffer {
    pub fn to_json(&self) -> Value {
        json!({"path": self.path, "recovery": self.info.to_json()})
    }
}

/// Removes an untitled package without opening it (the start offer's Start fresh). Refused
/// for anything outside the untitled store and for a package another app holds.
pub fn discard_untitled(path: &FsPath) -> Result<(), String> {
    if !path.starts_with(untitled_dir()) || path.extension().is_none_or(|x| x != EXTENSION) {
        return Err(format!("{} is not in the untitled store", path.display()));
    }
    let _lock = package::lock(path)?.ok_or("another app has that untitled document open")?;
    fs::remove_dir_all(path).map_err(|e| format!("{}: {e}", path.display()))
}

/// What a projects folder offers to open: every document package (`NAME.axibridge`) and
/// every old project folder (`NAME/project.json`), sorted by name; (name, path, is_document).
pub fn openable(root: &FsPath) -> Vec<(String, PathBuf, bool)> {
    let mut out: Vec<(String, PathBuf, bool)> = fs::read_dir(root)
        .into_iter()
        .flatten()
        .flatten()
        .filter_map(|e| {
            let p = e.path();
            let name = p.file_name()?.to_string_lossy().into_owned();
            if is_package(&p) && p.extension().is_some_and(|x| x == EXTENSION) {
                Some((p.file_stem()?.to_string_lossy().into_owned(), p, true))
            } else if is_old_folder(&p) {
                Some((name, p, false))
            } else {
                None
            }
        })
        .collect();
    out.sort_by(|a, b| a.0.cmp(&b.0).then(b.2.cmp(&a.2)));
    out
}

/// The path a name opens in a projects folder: `NAME.axibridge` when that document exists
/// (it is the newer of the two), else the old folder `NAME`; an absolute path as it is.
pub fn path_for(root: &FsPath, name: &str) -> Option<PathBuf> {
    let p = FsPath::new(name);
    if p.is_absolute() {
        return p.exists().then(|| p.to_path_buf());
    }
    let doc = root.join(format!("{name}.{EXTENSION}"));
    if is_package(&doc) {
        return Some(doc);
    }
    let folder = root.join(name);
    if is_old_folder(&folder) || is_package(&folder) {
        return Some(folder);
    }
    None
}

/// Every untitled document with a recovery point that no running app holds, newest first.
pub fn untitled_offers() -> Vec<UntitledOffer> {
    let mut out: Vec<UntitledOffer> = fs::read_dir(untitled_dir())
        .into_iter()
        .flatten()
        .flatten()
        .map(|e| e.path())
        .filter(|p| p.extension().is_some_and(|x| x == EXTENSION) && !package::held_by_another(p))
        .filter_map(|path| package::recovery_info(&path).map(|info| UntitledOffer { path, info }))
        .collect();
    out.sort_by(|a, b| b.info.at.cmp(&a.info.at));
    out
}

/// Whether a recovery point holds snapshots the package does not list.
fn new_snapshots(point: &[Value], known: &[Value]) -> bool {
    point.iter().any(|e| !known.iter().any(|k| k.get("id") == e.get("id")))
}

fn is_package(p: &FsPath) -> bool {
    p.join("document.json").is_file()
}

fn is_old_folder(p: &FsPath) -> bool {
    p.join("project.json").is_file()
}

impl Document {
    /// An empty untitled document, clean (Python's New sets its baseline there).
    pub fn untitled(pens: Vec<Value>) -> Result<Document, String> {
        let mut doc = Document::new(State::from_python_json(&json!({}))?);
        doc.pens = pens;
        axibridge_engine::image::assets::store().replace_all(Vec::new());
        doc.disk.saved = Some(package::content_id(&doc)?);
        Ok(doc)
    }

    /// Opens `path`: a package (locked, or read-only when another app holds it, with the
    /// recovery offer when its `recovery.json` differs from the saved state), an old project
    /// folder (D8: a new untitled document named after it; its stored history is attached
    /// later by [`crate::import::folder_history`]), or a package of the untitled store (its
    /// recovery point becomes the document, never saved, dirty).
    pub fn open(path: &FsPath, pens: Vec<Value>) -> Result<Document, String> {
        if is_old_folder(path) {
            let mut doc = crate::import::import_folder(path, pens)?;
            doc.disk.saved = Some(package::content_id(&doc)?);
            doc.disk.history_pending = path.join("history").is_dir();
            return Ok(doc);
        }
        if !is_package(path) && path.starts_with(untitled_dir()) && path.join(package::RECOVERY).is_file() {
            return Document::open_untitled(path, pens);
        }
        if !is_package(path) {
            return Err(format!("{} is neither an AxiBridge document nor an old project folder", path.display()));
        }
        let lock = package::lock(path)?;
        let mut doc = package::read(path)?;
        doc.pens = pens;
        doc.disk.path = Some(path.to_path_buf());
        doc.disk.read_only = lock.is_none();
        doc.disk.lock = lock;
        let saved = package::content_id(&doc)?;
        doc.disk.saved = Some(saved);
        doc.disk.saved_snapshots = doc.file.snapshots.clone();
        let known = doc.file.snapshots.clone();
        doc.disk.recovery = package::recovery_info(path).filter(|r| r.state != hex(&saved) || new_snapshots(&r.snapshots, &known));
        Ok(doc)
    }

    /// A never-saved document from the untitled store: its recovery point, as it was.
    pub fn open_untitled(dir: &FsPath, pens: Vec<Value>) -> Result<Document, String> {
        let lock = package::lock(dir)?.ok_or("another app has that untitled document open")?;
        let info = package::recovery_info(dir).ok_or("no recovery point in that untitled document")?;
        let r = package::read_recovery(dir)?;
        let mut doc = Document::restored(r.state, r.undo, r.redo);
        doc.assets = r.assets;
        doc.unreadable = r.unreadable;
        doc.file.note = r.note;
        doc.file.snapshots = r.snapshots;
        doc.file.sources = vec![dir.to_path_buf()];
        doc.file.pending.push(json!({"state": info.state, "at": info.at, "kind": "recovery"}));
        doc.pens = pens;
        doc.imported_from = info.imported_from.as_ref().map(PathBuf::from);
        doc.disk.untitled = Some(dir.to_path_buf());
        doc.disk.untitled_lock = Some(lock);
        doc.disk.saved = None;
        doc.disk.last_point = crate::pieces::parse_hex(&info.state).ok();
        Ok(doc)
    }

    pub fn path(&self) -> Option<&FsPath> {
        self.disk.path.as_deref()
    }

    /// Changed since it was last saved, opened or started (by content), or a version kept
    /// since then.
    pub fn dirty(&self) -> bool {
        match (self.disk.saved, self.point_id()) {
            (Some(saved), Ok(now)) => saved != now,
            _ => true,
        }
    }

    /// What a recovery point would hold: the content id, or, with snapshots kept since the
    /// last save, a hash of it and of the snapshots.
    fn point_id(&self) -> Result<Hash, String> {
        let id = package::content_id(self)?;
        if self.file.snapshots == self.disk.saved_snapshots {
            return Ok(id);
        }
        let v = json!({"state": hex(&id), "snapshots": self.file.snapshots});
        Ok(crate::pieces::hash(&crate::pieces::json_bytes(&v)))
    }

    /// Where the first Save proposes to put a document that has no package yet: beside the
    /// old folder it was imported from, as `<folder>.axibridge` (D8).
    pub fn proposed_path(&self) -> Option<PathBuf> {
        if let Some(p) = &self.disk.path {
            return Some(p.clone());
        }
        let from = self.imported_from.as_ref()?;
        let name = from.file_name()?.to_string_lossy().into_owned();
        Some(from.with_file_name(format!("{name}.{EXTENSION}")))
    }

    /// The name a title bar shows: the package's, else the project's.
    pub fn title(&self) -> String {
        match &self.disk.path {
            Some(p) => p.file_stem().map(|s| s.to_string_lossy().into_owned()).unwrap_or_default(),
            None => self.state().meta.get("name").and_then(Value::as_str).unwrap_or("untitled").to_string(),
        }
    }

    /// Saves over its own package. Refused without one (Save As), or read-only.
    pub fn save(&mut self, resolved: Option<Resolved>) -> Result<WriteReport, String> {
        let path = self.disk.path.clone().ok_or("this document has no file yet: use Save As")?;
        if self.disk.read_only {
            return Err("another app has this document open, so it opened read-only: use Save As".into());
        }
        let mut report = package::write_saved(&path, self, resolved)?;
        self.after_save(&report)?;
        if !report.recovery_unreadable {
            package::remove_recovery(&path)?;
        }
        report.gc = Some(self.collect(&path));
        Ok(report)
    }

    /// Garbage collection after a commit (D5 step 5), under this document's lock.
    fn collect(&self, path: &FsPath) -> Value {
        match &self.disk.lock {
            Some(lock) => crate::gc::gc(path, lock, false).to_json(),
            None => json!({"cancelled": "the package's lock is not held"}),
        }
    }

    /// Saves as the package `path` (`.axibridge` added when missing). When the name differs
    /// from the project's, the project is renamed first, one undo step, as Python's Save with
    /// a new name does (B3 row 20). An existing path is replaced only with `replace` and only
    /// when it is a document no other app holds. A never-saved document's untitled package
    /// moves there (its recovery points with it).
    pub fn save_as(&mut self, path: &FsPath, replace: bool, resolved: Option<Resolved>) -> Result<WriteReport, String> {
        let path = if path.extension().is_some_and(|x| x == EXTENSION) { path.to_path_buf() } else { path.with_extension(EXTENSION) };
        if self.disk.path.as_deref() == Some(path.as_path()) && !self.disk.read_only {
            return self.save(resolved);
        }
        let exists = path.exists();
        let mut lock = None;
        if exists {
            if !replace {
                return Err(format!("{} already exists", path.display()));
            }
            if !is_package(&path) {
                return Err(format!("{} exists and is not an AxiBridge document; it was not replaced", path.display()));
            }
            lock = Some(package::lock(&path)?.ok_or_else(|| format!("another app has {} open", path.display()))?);
        }
        let stem = path.file_stem().map(|s| s.to_string_lossy().into_owned()).unwrap_or_default();
        if self.state().meta.get("name").and_then(Value::as_str) != Some(stem.as_str()) {
            let mut patch = serde_json::Map::new();
            patch.insert("name".into(), json!(stem));
            self.update_project(&patch)?;
        }
        let mut moved = false;
        if !exists {
            if let Some(untitled) = self.disk.untitled.clone() {
                // The untitled package becomes the document's: a rename on the same volume.
                if let Some(parent) = path.parent() {
                    fs::create_dir_all(parent).map_err(|e| format!("{}: {e}", parent.display()))?;
                }
                self.disk.untitled_lock = None;
                moved = fs::rename(&untitled, &path).is_ok();
                if moved {
                    if let Some(parent) = path.parent() {
                        crate::pieces::sync_dir(parent)?;
                    }
                }
            }
            if !moved {
                fs::create_dir_all(&path).map_err(|e| format!("{}: {e}", path.display()))?;
            }
            lock = Some(package::lock(&path)?.ok_or_else(|| format!("another app has {} open", path.display()))?);
        }
        let mut report = package::write_saved(&path, self, resolved)?;
        self.disk.path = Some(path.clone());
        self.disk.read_only = false;
        self.disk.lock = lock;
        self.after_save(&report)?;
        if !report.recovery_unreadable {
            package::remove_recovery(&path)?;
        }
        if !moved {
            // Its recovery points are now kept work; the untitled package goes (D7: "Saving
            // moves it to its chosen place").
            if let Some(untitled) = self.disk.untitled.take() {
                self.disk.untitled_lock = None;
                let _ = fs::remove_dir_all(&untitled);
            }
        }
        self.disk.untitled = None;
        report.gc = Some(self.collect(&path));
        Ok(report)
    }

    fn after_save(&mut self, report: &WriteReport) -> Result<(), String> {
        self.file.saves = report.saves.clone();
        self.file.snapshots = report.snapshots.clone();
        self.file.pending.clear();
        self.file.held.0.clear();
        if let Some(p) = &self.disk.path {
            self.file.sources = vec![p.clone()];
        }
        self.disk.saved_snapshots = report.snapshots.clone();
        let id = crate::pieces::parse_hex(&report.state)?;
        self.disk.saved = Some(id);
        self.disk.last_point = Some(id);
        self.disk.recovery = None;
        Ok(())
    }

    /// Writes a recovery point when there is work no save or earlier point holds (D7). Into
    /// the document's own package, or, never saved or read-only, into its untitled package
    /// (made on the first point, locked while this document is open). Returns where.
    ///
    /// Clean again (the work undone or toggled back to the saved state) with a point this session
    /// wrote still in the package: that point holds work nobody has any more, and would be offered
    /// on the next open; it is removed. A point an earlier session left is never touched here.
    pub fn write_recovery_point(&mut self) -> Result<Option<PathBuf>, String> {
        let now = self.point_id()?;
        if self.disk.saved == Some(now) {
            let stale = self.disk.last_point.is_some_and(|p| Some(p) != self.disk.saved);
            if let (true, Some(path), false) = (stale, &self.disk.path, self.disk.read_only) {
                package::remove_recovery(path)?;
                self.disk.last_point = self.disk.saved;
            }
            return Ok(None);
        }
        if self.disk.last_point == Some(now) {
            return Ok(None);
        }
        let dir = match (&self.disk.path, self.disk.read_only) {
            (Some(p), false) => p.clone(),
            _ => match &self.disk.untitled {
                Some(u) => u.clone(),
                None => {
                    let u = untitled_dir().join(format!("{}.{EXTENSION}", &random_name()[..12]));
                    fs::create_dir_all(&u).map_err(|e| format!("{}: {e}", u.display()))?;
                    self.disk.untitled_lock = package::lock(&u)?;
                    self.disk.untitled = Some(u.clone());
                    u
                }
            },
        };
        package::write_recovery(&dir, self, self.disk.saved.as_ref())?;
        self.disk.last_point = Some(now);
        Ok(Some(dir))
    }

    /// Restore of the recovery offer: the recovered state becomes current, with its stacks and
    /// assets; the document stays the package's, and dirty. `recovery.json` stays until Save.
    pub fn restore_recovery(&mut self) -> Result<(), String> {
        let path = self.disk.path.clone().ok_or("no recovery to restore")?;
        let offer = self.disk.recovery.take().ok_or("no recovery to restore")?;
        let r = match package::read_recovery(&path) {
            Ok(r) => r,
            Err(e) => {
                self.disk.recovery = Some(offer);
                return Err(e);
            }
        };
        self.replace_contents(r.state, r.undo, r.redo, r.assets, r.unreadable);
        self.file.note = r.note;
        for e in r.snapshots {
            if !self.file.snapshots.iter().any(|s| s.get("id") == e.get("id")) {
                self.file.snapshots.push(e);
            }
        }
        // A restored point joins the dated list at the next save.
        self.file.pending.push(json!({"state": offer.state, "at": offer.at, "kind": "recovery"}));
        self.disk.last_point = self.point_id().ok();
        Ok(())
    }

    /// Discard of the recovery offer, or of the unkept work (the unkept-work question's
    /// Discard): the package's `recovery.json` is removed (its pieces stay until stage 3's GC)
    /// unless the package is open read-only (another app's point); a never-saved document's
    /// untitled package is removed whole, the one deletion stage 2 makes.
    pub fn discard_recovery(&mut self) -> Result<(), String> {
        self.disk.recovery = None;
        if let (Some(path), false) = (&self.disk.path, self.disk.read_only) {
            package::remove_recovery(path)?;
        }
        if let Some(u) = self.disk.untitled.take() {
            self.disk.untitled_lock = None;
            fs::remove_dir_all(&u).map_err(|e| format!("{}: {e}", u.display()))?;
        }
        self.disk.last_point = None;
        Ok(())
    }

    /// The document's file facts as the host publishes them.
    pub fn file_json(&self) -> Value {
        json!({
            "path": self.disk.path, "title": self.title(), "dirty": self.dirty(), "read_only": self.disk.read_only,
            "untitled": self.disk.untitled, "proposed": self.proposed_path(),
            "imported_from": self.imported_from,
            "recovery": self.disk.recovery.as_ref().map(RecoveryInfo::to_json),
            "saved": self.disk.saved.as_ref().map(hex),
            "saves": self.file.saves.len(),
            "snapshots": self.file.snapshots.len(),
        })
    }

    /// `content_id` of the current state, hex (for the tests and the control channel).
    pub fn content_hex(&self) -> Result<String, String> {
        package::content_id(self).map(|h| hex(&h))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::model::{Block, Obj};
    use axibridge_engine::Path as P;

    fn doc() -> Document {
        let mut st = State::from_python_json(&json!({"name": "f", "layers": [
            {"id": "aaaaaaaa", "name": "one", "source": {"type": "baked"}}]})).unwrap();
        st.geometry.insert("aaaaaaaa".into(), Block::new(vec![P { points: vec![(1.0, 2.0)], filled: false }]));
        let mut d = Document::new(st);
        d.disk.saved = Some(package::content_id(&d).unwrap());
        d
    }

    fn scratch(n: &str) -> PathBuf {
        std::env::temp_dir().join(format!("axdoc-file-test-{n}-{}", random_name()))
    }

    #[test]
    fn save_as_renames_once_saves_and_dirty_follows_content() {
        let mut d = doc();
        assert!(!d.dirty());
        assert!(d.save(None).is_err(), "no file yet");
        let dir = scratch("saveas");
        let target = dir.join("Named");
        d.save_as(&target, false, None).unwrap();
        let path = d.path().unwrap().to_path_buf();
        assert_eq!(path.extension().unwrap(), EXTENSION);
        assert_eq!(d.state().meta.get("name").and_then(Value::as_str), Some("Named"));
        assert!(d.can_undo(), "the rename is an undo step");
        assert!(!d.dirty());
        let patch: Obj = serde_json::from_value(json!({"name": "edited"})).unwrap();
        d.patch_layer("aaaaaaaa", &patch).unwrap();
        assert!(d.dirty());
        d.undo().unwrap();
        assert!(!d.dirty(), "undo back to the saved state is clean");
        // The same path again without replace is refused; with it, saved over.
        let mut e = doc();
        assert!(e.save_as(&path, false, None).is_err());
        assert!(e.save_as(&path, true, None).is_err(), "held by d");
        drop(d);
        e.save_as(&path, true, None).unwrap();
        // A folder that is not a document is never replaced.
        let plain = dir.join("plain.axibridge");
        fs::create_dir_all(&plain).unwrap();
        fs::write(plain.join("x"), b"x").unwrap();
        let mut f = doc();
        assert!(f.save_as(&plain, true, None).unwrap_err().contains("not an AxiBridge document"));
        fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn a_held_package_opens_read_only_and_refuses_save() {
        let mut d = doc();
        let dir = scratch("ro");
        d.save_as(&dir.join("held.axibridge"), false, None).unwrap();
        let path = d.path().unwrap().to_path_buf();
        let mut other = Document::open(&path, Vec::new()).unwrap();
        assert!(other.disk.read_only);
        assert!(other.save(None).unwrap_err().contains("read-only"));
        drop(d);
        let again = Document::open(&path, Vec::new()).unwrap();
        assert!(!again.disk.read_only);
        drop(other);
        fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn the_recovery_offer_and_its_answers() {
        let mut d = doc();
        let dir = scratch("offer");
        d.save_as(&dir.join("r.axibridge"), false, None).unwrap();
        let path = d.path().unwrap().to_path_buf();
        assert_eq!(d.write_recovery_point().unwrap(), None, "nothing unkept");
        let patch: Obj = serde_json::from_value(json!({"name": "unkept"})).unwrap();
        d.patch_layer("aaaaaaaa", &patch).unwrap();
        assert_eq!(d.write_recovery_point().unwrap(), Some(path.clone()));
        assert_eq!(d.write_recovery_point().unwrap(), None, "no new work since the last point");
        let unkept = d.content_hex().unwrap();
        drop(d);
        let mut o = Document::open(&path, Vec::new()).unwrap();
        assert!(o.disk.recovery.is_some() && !o.dirty());
        o.restore_recovery().unwrap();
        assert!(o.dirty());
        assert_eq!(o.content_hex().unwrap(), unkept);
        o.save(None).unwrap();
        assert!(!path.join(package::RECOVERY).exists());
        drop(o);
        let o = Document::open(&path, Vec::new()).unwrap();
        assert!(o.disk.recovery.is_none());
        drop(o);
        // Work written as a point, then undone back to the saved state: the point goes with it.
        let mut d = Document::open(&path, Vec::new()).unwrap();
        let patch: Obj = serde_json::from_value(json!({"name": "brief"})).unwrap();
        d.patch_layer("aaaaaaaa", &patch).unwrap();
        assert!(d.write_recovery_point().unwrap().is_some());
        assert!(path.join(package::RECOVERY).exists());
        d.undo().unwrap();
        assert_eq!(d.write_recovery_point().unwrap(), None);
        assert!(!path.join(package::RECOVERY).exists(), "a point of undone work stayed");
        drop(d);
        // A point an earlier session left (not taken yet) is kept while this one stays clean.
        let mut e = Document::open(&path, Vec::new()).unwrap();
        e.patch_layer("aaaaaaaa", &patch).unwrap();
        e.write_recovery_point().unwrap();
        drop(e);
        let mut f = Document::open(&path, Vec::new()).unwrap();
        assert!(f.disk.recovery.is_some());
        assert_eq!(f.write_recovery_point().unwrap(), None);
        assert!(path.join(package::RECOVERY).exists(), "an earlier session's point was removed");
        fs::remove_dir_all(&dir).unwrap();
    }
}
