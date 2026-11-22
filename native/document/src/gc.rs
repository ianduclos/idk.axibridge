//! Garbage collection of a package's pieces (DOCUMENT.md D4, D5 step 5, L task 4): mark from
//! the roots, sweep what nothing reaches. The first code in this project that deletes stored
//! drawing data, so its rule (L) is kept literally:
//!
//! * a sweep runs only after a commit (the caller's: `Document::save`, `axdoc save --gc`, or
//!   `axdoc gc` on a committed package), on the caller's one thread, and only with the
//!   package's lock held ([`gc`] takes the [`Lock`] as proof);
//! * it runs only after the mark phase read every root and every manifest without an error.
//!   Any doubt cancels the whole sweep and leaves every piece in place: a root that is missing,
//!   does not parse or has a newer format; a manifest or the versions index that cannot be
//!   read, does not match its name or does not parse; a reference of an unexpected shape; a
//!   reference to a piece that is not there.
//!
//! The mark phase is written so that a mistake can only keep too much. Besides the references
//! it knows (`state_refs`, the index, the recovery point), it marks every piece whose name
//! appears as any string or key anywhere in a root or in a JSON piece reached, and follows JSON
//! pieces reached that way too. A key a later build adds (a door memo, say) therefore keeps its
//! pieces even in a build that does not know it.
//!
//! Only files that are pieces are ever deleted: `pieces/<hh>/<64 hex>.<ext>` in the folder of
//! their first two digits. Anything else in `pieces/` is left alone, and so are folders. Stray
//! temporary files (`pieces/tmp-*`, left by a killed write) go when they are older than the
//! committed description. Just before the sweep the roots are read again; if one changed (a
//! writer that ignored the lock), the sweep is cancelled. A crash during the sweep leaves
//! extra pieces for the next one, never a missing one: only unreached pieces are deleted.

use std::collections::{BTreeMap, HashSet, VecDeque};
use std::fs;
use std::path::{Path as FsPath, PathBuf};
use std::time::{Instant, SystemTime};

use serde_json::{json, Value};

use crate::package::{check_format, Lock, FORMAT, RECOVERY, RECOVERY_FORMAT, STATE_FORMAT, VERSIONS_FORMAT};
use crate::pieces::{ext_of, json_of, parse_hex, Store};

/// What one [`gc`] did.
#[derive(Clone, Debug, Default)]
pub struct GcReport {
    pub dry_run: bool,
    /// Why nothing was swept, when the mark phase had a doubt.
    pub cancelled: Option<String>,
    /// Pieces in the package, and those marked reachable.
    pub pieces: usize,
    pub marked: usize,
    /// Pieces deleted (or, dry, that would be), with their bytes.
    pub swept: usize,
    pub swept_bytes: u64,
    pub swept_names: Vec<String>,
    /// Stray temporary files deleted (or that would be).
    pub tmp_swept: usize,
    /// Deletions that failed (the sweep stops at the first).
    pub errors: Vec<String>,
    pub seconds: f64,
}

impl GcReport {
    pub fn to_json(&self) -> Value {
        json!({"dry_run": self.dry_run, "cancelled": self.cancelled, "pieces": self.pieces, "marked": self.marked,
               "swept": self.swept, "swept_bytes": self.swept_bytes, "tmp_swept": self.tmp_swept,
               "errors": self.errors, "seconds": self.seconds})
    }
}

/// A piece file: (hex, ext) -> (path, bytes).
type Inventory = BTreeMap<(String, String), (PathBuf, u64)>;

/// Collects garbage in the package `dir`, whose lock `lock` is. Never fails: a doubt is a
/// cancelled sweep (`cancelled`), a deletion that fails stops the sweep (`errors`).
pub fn gc(dir: &FsPath, lock: &Lock, dry_run: bool) -> GcReport {
    let t0 = Instant::now();
    let mut report = GcReport { dry_run, ..Default::default() };
    let result = run(dir, lock, dry_run, &mut report);
    if let Err(why) = result {
        report.cancelled = Some(why);
        report.swept = 0;
        report.swept_bytes = 0;
        report.swept_names.clear();
        report.tmp_swept = 0;
    }
    report.seconds = t0.elapsed().as_secs_f64();
    report
}

fn run(dir: &FsPath, lock: &Lock, dry_run: bool, report: &mut GcReport) -> Result<(), String> {
    let own = |p: &FsPath| fs::canonicalize(p).map_err(|e| format!("{}: {e}", p.display()));
    if lock.path.parent().map(own).transpose()? != Some(own(dir)?) {
        return Err("the lock held is not this package's".into());
    }
    let (inventory, tmp) = inventory(dir)?;
    report.pieces = inventory.len();
    let marked = mark(dir, &inventory)?;
    report.marked = inventory.keys().filter(|k| marked.keys.contains(*k)).count();

    // Stray temporary files older than the committed description (its rename's file is the
    // newest thing the commit wrote).
    let commit = commit_time(dir)?;
    let stray: Vec<&PathBuf> = tmp.iter().filter(|(_, t)| *t < commit).map(|(p, _)| p).collect();

    // The roots once more: a change since the mark means another writer, and nothing goes.
    for (path, bytes) in &marked.roots {
        let now = read_root(path)?;
        if now.as_ref() != Some(bytes) {
            return Err(format!("{} changed during the mark", path.display()));
        }
    }
    let doomed: Vec<(&(String, String), &(PathBuf, u64))> = inventory.iter().filter(|(k, _)| !marked.keys.contains(*k)).collect();
    for (k, (path, len)) in doomed {
        if !dry_run {
            if let Err(e) = fs::remove_file(path) {
                report.errors.push(format!("{}: {e}", path.display()));
                return Ok(());
            }
        }
        report.swept += 1;
        report.swept_bytes += len;
        report.swept_names.push(format!("{}.{}", k.0, k.1));
    }
    for p in stray {
        if !dry_run {
            if let Err(e) = fs::remove_file(p) {
                report.errors.push(format!("{}: {e}", p.display()));
                return Ok(());
            }
        }
        report.tmp_swept += 1;
    }
    Ok(())
}

/// Every piece file of the package, and its stray temporary files with their times. A folder
/// that cannot be listed is a doubt; files that are not pieces are left out (never deleted).
fn inventory(dir: &FsPath) -> Result<(Inventory, Vec<(PathBuf, SystemTime)>), String> {
    let mut pieces = Inventory::new();
    let mut tmp = Vec::new();
    let top = dir.join("pieces");
    let entries = match fs::read_dir(&top) {
        Ok(e) => e,
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok((pieces, tmp)),
        Err(e) => return Err(format!("{}: {e}", top.display())),
    };
    for e in entries {
        let e = e.map_err(|e| format!("{}: {e}", top.display()))?;
        let name = e.file_name().to_string_lossy().into_owned();
        let kind = e.file_type().map_err(|err| format!("{}: {err}", e.path().display()))?;
        if name.starts_with("tmp-") && kind.is_file() {
            let t = e.metadata().and_then(|m| m.modified()).map_err(|err| format!("{}: {err}", e.path().display()))?;
            tmp.push((e.path(), t));
            continue;
        }
        if !kind.is_dir() || name.len() != 2 {
            continue;
        }
        for f in fs::read_dir(e.path()).map_err(|err| format!("{}: {err}", e.path().display()))? {
            let f = f.map_err(|err| format!("{}: {err}", e.path().display()))?;
            let fname = f.file_name().to_string_lossy().into_owned();
            let Some((h, ext)) = fname.split_once('.') else { continue };
            if parse_hex(h).is_err() || h[..2] != name || ext.is_empty() || ext.contains('.') {
                continue;
            }
            let meta = f.metadata().map_err(|err| format!("{}: {err}", f.path().display()))?;
            if meta.is_file() {
                pieces.insert((h.to_string(), ext.to_string()), (f.path(), meta.len()));
            }
        }
    }
    Ok((pieces, tmp))
}

/// What the mark phase found reachable, and the roots' bytes as read.
struct Marked {
    keys: HashSet<(String, String)>,
    roots: Vec<(PathBuf, Vec<u8>)>,
}

/// A root's bytes, `None` when it does not exist; any other error is a doubt.
fn read_root(path: &FsPath) -> Result<Option<Vec<u8>>, String> {
    match fs::read(path) {
        Ok(b) => Ok(Some(b)),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(None),
        Err(e) => Err(format!("{}: {e}", path.display())),
    }
}

fn commit_time(dir: &FsPath) -> Result<SystemTime, String> {
    for name in ["document.json", RECOVERY] {
        match fs::metadata(dir.join(name)) {
            Ok(m) => return m.modified().map_err(|e| format!("{name}: {e}")),
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => continue,
            Err(e) => return Err(format!("{name}: {e}")),
        }
    }
    Err("no document.json and no recovery.json".into())
}

fn hex_str<'a>(v: Option<&'a Value>, what: &str) -> Result<&'a str, String> {
    let s = v.and_then(Value::as_str).ok_or_else(|| format!("{what}: not a piece name"))?;
    parse_hex(s).map_err(|e| format!("{what}: {e}"))?;
    Ok(s)
}

/// A map of name -> piece name, strictly: absent is empty, anything but an object of piece
/// names is a doubt.
fn named(m: &Value, field: &str, what: &str, ext: impl Fn(&str) -> String, out: &mut Vec<(String, String)>) -> Result<(), String> {
    match m.get(field) {
        None | Some(Value::Null) => Ok(()),
        Some(Value::Object(o)) => {
            for (name, h) in o {
                out.push((hex_str(Some(h), &format!("{what}.{name}"))?.to_string(), ext(name)));
            }
            Ok(())
        }
        Some(_) => Err(format!("{what}: not an object")),
    }
}

/// The references a state (a manifest or `document.json`) makes, strictly.
fn state_refs_strict(m: &Value, out: &mut Vec<(String, String)>) -> Result<(), String> {
    match m.get("geometry") {
        None | Some(Value::Null) => {}
        Some(Value::Object(o)) => {
            for (id, e) in o {
                out.push((hex_str(e.get("piece"), &format!("geometry.{id}"))?.to_string(), "geom".into()));
            }
        }
        Some(_) => return Err("geometry: not an object".into()),
    }
    named(m, "svg_files", "svg_files", ext_of, out)?;
    named(m, "assets", "assets", ext_of, out)?;
    match m.get("staging") {
        None | Some(Value::Null) => {}
        Some(s @ Value::Object(_)) => {
            named(s, "snapshots", "staging.snapshots", |_| "json".into(), out)?;
            named(s, "documents", "staging.documents", ext_of, out)?;
        }
        Some(_) => return Err("staging: not an object".into()),
    }
    Ok(())
}

/// The strings of a list of piece names (`undo`, `redo`), strictly.
fn names(v: &Value, k: &str, what: &str, out: &mut Vec<String>) -> Result<(), String> {
    match v.get(k) {
        None | Some(Value::Null) => Ok(()),
        Some(Value::Array(a)) => {
            for (i, h) in a.iter().enumerate() {
                out.push(hex_str(Some(h), &format!("{what}.{k}[{i}]"))?.to_string());
            }
            Ok(())
        }
        Some(_) => Err(format!("{what}.{k}: not a list")),
    }
}

/// The `state` of every entry of a list of versions (`saves`, `snapshots`), strictly.
fn entries(v: &Value, k: &str, what: &str, out: &mut Vec<String>) -> Result<(), String> {
    match v.get(k) {
        None | Some(Value::Null) => Ok(()),
        Some(Value::Array(a)) => {
            for (i, e) in a.iter().enumerate() {
                out.push(hex_str(e.get("state"), &format!("{what}.{k}[{i}]"))?.to_string());
            }
            Ok(())
        }
        Some(_) => Err(format!("{what}.{k}: not a list")),
    }
}

/// Every string and key of `v` that is a piece name.
fn scan(v: &Value, out: &mut Vec<String>) {
    match v {
        Value::String(s) => {
            if parse_hex(s).is_ok() {
                out.push(s.clone());
            }
        }
        Value::Array(a) => a.iter().for_each(|x| scan(x, out)),
        Value::Object(o) => {
            for (k, x) in o {
                if parse_hex(k).is_ok() {
                    out.push(k.clone());
                }
                scan(x, out);
            }
        }
        _ => {}
    }
}

/// The mark phase. `Err` is a doubt: the caller sweeps nothing.
fn mark(dir: &FsPath, inv: &Inventory) -> Result<Marked, String> {
    let store = Store::new(dir);
    let doc_path = dir.join("document.json");
    let rec_path = dir.join(RECOVERY);
    let doc_bytes = read_root(&doc_path)?;
    let rec_bytes = read_root(&rec_path)?;
    if doc_bytes.is_none() && rec_bytes.is_none() {
        return Err("no document.json and no recovery.json: nothing says what to keep".into());
    }
    let mut roots = Vec::new();
    let mut required: Vec<(String, String)> = Vec::new();
    let mut manifests: Vec<String> = Vec::new();
    let mut found: Vec<String> = Vec::new();
    let mut parsed: HashSet<String> = HashSet::new();
    let piece_json = |h: &str| -> Result<Value, String> {
        if !inv.contains_key(&(h.to_string(), "json".to_string())) {
            return Err(format!("a reference to a missing piece {h}.json"));
        }
        let bytes = store.get(&parse_hex(h)?, "json")?;
        json_of(&bytes, &format!("piece {h}.json"))
    };

    if let Some(bytes) = doc_bytes {
        let d: Value = serde_json::from_slice(&bytes).map_err(|e| format!("document.json does not parse: {e}"))?;
        check_format(&d, FORMAT, "document.json")?;
        // Keys this build does not know are not a doubt in themselves: the scan below keeps
        // whatever pieces they name.
        state_refs_strict(&d, &mut required)?;
        match d.get("resolved") {
            None | Some(Value::Null) => {}
            Some(r @ Value::Object(_)) => named(r, "layers", "resolved.layers", |_| "geom".into(), &mut required)?,
            Some(_) => return Err("resolved: not an object".into()),
        }
        let index_name = hex_str(d.get("versions"), "versions")?.to_string();
        required.push((index_name.clone(), "json".into()));
        let index = piece_json(&index_name)?;
        check_format(&index, VERSIONS_FORMAT, "the versions index")?;
        names(&index, "undo", "versions", &mut manifests)?;
        names(&index, "redo", "versions", &mut manifests)?;
        entries(&index, "saves", "versions", &mut manifests)?;
        entries(&index, "snapshots", "versions", &mut manifests)?;
        scan(&d, &mut found);
        scan(&index, &mut found);
        parsed.insert(index_name);
        roots.push((doc_path, bytes));
    }
    if let Some(bytes) = rec_bytes {
        let r: Value = serde_json::from_slice(&bytes).map_err(|e| format!("recovery.json does not parse: {e}"))?;
        check_format(&r, RECOVERY_FORMAT, "recovery.json")?;
        manifests.push(hex_str(r.get("state"), "recovery.state")?.to_string());
        names(&r, "undo", "recovery", &mut manifests)?;
        names(&r, "redo", "recovery", &mut manifests)?;
        entries(&r, "snapshots", "recovery", &mut manifests)?;
        scan(&r, &mut found);
        roots.push((rec_path, bytes));
    }
    for m in manifests {
        if parsed.contains(&m) {
            continue;
        }
        let v = piece_json(&m)?;
        check_format(&v, STATE_FORMAT, &format!("manifest {m}"))?;
        state_refs_strict(&v, &mut required)?;
        required.push((m.clone(), "json".into()));
        scan(&v, &mut found);
        parsed.insert(m);
    }
    let mut keys: HashSet<(String, String)> = HashSet::new();
    for k in required {
        if !inv.contains_key(&k) {
            return Err(format!("a reference to a missing piece {}.{}", k.0, k.1));
        }
        keys.insert(k);
    }
    // The conservative closure: every piece whose name appears anywhere, whatever its
    // extension, and every JSON piece reached that way, followed in turn.
    let mut by_hex: BTreeMap<&str, Vec<&(String, String)>> = BTreeMap::new();
    for k in inv.keys() {
        by_hex.entry(k.0.as_str()).or_default().push(k);
    }
    let mut queue: VecDeque<String> = found.into();
    let mut done: HashSet<String> = HashSet::new();
    while let Some(h) = queue.pop_front() {
        if !done.insert(h.clone()) {
            continue;
        }
        for k in by_hex.get(h.as_str()).into_iter().flatten() {
            keys.insert((*k).clone());
            if k.1 == "json" && !parsed.contains(&h) {
                let v = piece_json(&h)?;
                let mut more = Vec::new();
                scan(&v, &mut more);
                queue.extend(more);
                parsed.insert(h.clone());
            }
        }
    }
    Ok(Marked { keys, roots })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::package::{self, lock};
    use crate::pieces::{hex, random_name, Hash};
    use std::collections::BTreeSet;
    use std::fs::File;

    const FIXTURE: &str = concat!(env!("CARGO_MANIFEST_DIR"), "/tests/fixtures/stage2-t1.axibridge");

    fn copy_dir(from: &FsPath, to: &FsPath) {
        fs::create_dir_all(to).unwrap();
        for e in fs::read_dir(from).unwrap() {
            let e = e.unwrap();
            let target = to.join(e.file_name());
            if e.file_type().unwrap().is_dir() {
                copy_dir(&e.path(), &target);
            } else {
                fs::copy(e.path(), &target).unwrap();
            }
        }
    }

    /// A scratch copy of the stage-2 fixture (one unreferenced piece: its first save's index).
    fn fixture(n: &str) -> PathBuf {
        let d = std::env::temp_dir().join(format!("axdoc-gc-test-{n}-{}", random_name()));
        copy_dir(FsPath::new(FIXTURE), &d);
        d
    }

    /// Every file under `pieces/`, with its bytes' hash: what a cancelled sweep must leave.
    fn files(dir: &FsPath) -> BTreeSet<(PathBuf, Hash)> {
        let mut out = BTreeSet::new();
        let mut stack = vec![dir.join("pieces")];
        while let Some(d) = stack.pop() {
            for e in fs::read_dir(&d).unwrap() {
                let e = e.unwrap();
                if e.file_type().unwrap().is_dir() {
                    stack.push(e.path());
                } else {
                    out.insert((e.path(), crate::pieces::hash(&fs::read(e.path()).unwrap())));
                }
            }
        }
        out
    }

    fn doc_json(dir: &FsPath) -> Value {
        serde_json::from_str(&fs::read_to_string(dir.join("document.json")).unwrap()).unwrap()
    }

    fn index(dir: &FsPath) -> Value {
        let d = doc_json(dir);
        let h = parse_hex(d["versions"].as_str().unwrap()).unwrap();
        json_of(&Store::new(dir).get(&h, "json").unwrap(), "index").unwrap()
    }

    fn cancelled(dir: &FsPath, what: &str) {
        let before = files(dir);
        let l = lock(dir).unwrap().unwrap();
        let r = gc(dir, &l, false);
        assert!(r.cancelled.is_some(), "{what}: not cancelled: {r:?}");
        assert_eq!(r.swept, 0, "{what}");
        assert_eq!(files(dir), before, "{what}: a cancelled sweep touched pieces/");
    }

    #[test]
    fn sweeps_only_what_nothing_reaches() {
        let dir = fixture("sweep");
        let v = package::verify(&dir).unwrap();
        assert!(v.problems.is_empty() && v.unreferenced == 1, "{v:?}");
        let before = package::export_state(&package::read(&dir).unwrap(), None).unwrap();
        let all = files(&dir);
        let l = lock(&dir).unwrap().unwrap();
        let dry = gc(&dir, &l, true);
        assert_eq!((dry.cancelled.as_deref(), dry.swept), (None, 1), "{dry:?}");
        assert_eq!(files(&dir), all, "a dry run deletes nothing");
        let r = gc(&dir, &l, false);
        assert_eq!((r.cancelled.as_deref(), r.swept, r.marked, r.pieces), (None, 1, all.len() - 1, all.len()), "{r:?}");
        let v = package::verify(&dir).unwrap();
        assert!(v.problems.is_empty() && v.unreferenced == 0, "{v:?}");
        assert_eq!(package::export_state(&package::read(&dir).unwrap(), None).unwrap(), before);
        // Twice is once.
        assert_eq!(gc(&dir, &l, false).swept, 0);
        fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn a_damaged_manifest_cancels_the_sweep() {
        let dir = fixture("damaged");
        let undo = index(&dir)["undo"][0].as_str().unwrap().to_string();
        let p = Store::new(&dir).path(&parse_hex(&undo).unwrap(), "json");
        let mut b = fs::read(&p).unwrap();
        b[10] ^= 1;
        fs::write(&p, &b).unwrap();
        cancelled(&dir, "damaged manifest");
        // Truncated to nothing, likewise.
        fs::write(&p, b"").unwrap();
        cancelled(&dir, "empty manifest");
        fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn a_missing_piece_cancels_the_sweep() {
        let dir = fixture("missing");
        let d = doc_json(&dir);
        // A geometry piece of the current state, then a resolved layer's, then a manifest.
        let geom = d["geometry"].as_object().unwrap().values().next().unwrap()["piece"].as_str().unwrap().to_string();
        let store = Store::new(&dir);
        let gp = store.path(&parse_hex(&geom).unwrap(), "geom");
        let keep = fs::read(&gp).unwrap();
        fs::remove_file(&gp).unwrap();
        cancelled(&dir, "missing geometry piece");
        fs::write(&gp, keep).unwrap();
        let undo = index(&dir)["redo"][0].as_str().unwrap().to_string();
        let mp = store.path(&parse_hex(&undo).unwrap(), "json");
        fs::remove_file(&mp).unwrap();
        cancelled(&dir, "missing manifest");
        fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn an_unreadable_root_cancels_the_sweep() {
        let dir = fixture("root");
        let good = fs::read(dir.join("document.json")).unwrap();
        fs::write(dir.join("document.json"), b"{\"format\": \"axibridge-document\", ").unwrap();
        cancelled(&dir, "document.json cut short");
        let mut v: Value = serde_json::from_slice(&good).unwrap();
        v["format_version"] = json!(2);
        fs::write(dir.join("document.json"), package::pretty(&v)).unwrap();
        cancelled(&dir, "document.json from a newer build");
        let mut v: Value = serde_json::from_slice(&good).unwrap();
        v["geometry"] = json!([1, 2]);
        fs::write(dir.join("document.json"), package::pretty(&v)).unwrap();
        cancelled(&dir, "geometry of an unexpected shape");
        let mut v: Value = serde_json::from_slice(&good).unwrap();
        v["versions"] = json!("not a hash");
        fs::write(dir.join("document.json"), package::pretty(&v)).unwrap();
        cancelled(&dir, "versions not a piece name");
        fs::write(dir.join("document.json"), &good).unwrap();
        fs::write(dir.join(RECOVERY), b"not json").unwrap();
        cancelled(&dir, "recovery.json that does not parse");
        fs::write(dir.join(RECOVERY), b"{\"format\": \"axibridge-recovery\", \"format_version\": 9, \"state\": \"x\"}").unwrap();
        cancelled(&dir, "recovery.json from a newer build");
        fs::remove_file(dir.join(RECOVERY)).unwrap();
        fs::remove_file(dir.join("document.json")).unwrap();
        cancelled(&dir, "no roots at all");
        fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn unknown_keys_and_the_pieces_they_name_are_kept() {
        let dir = fixture("unknown");
        let l = lock(&dir).unwrap().unwrap();
        let dry = gc(&dir, &l, true);
        let orphan = dry.swept_names[0].split('.').next().unwrap().to_string();
        // A JSON piece nothing knows, naming the orphan, named itself only under an unknown key
        // of document.json (as a later build's door memo would be).
        let memo = Store::new(&dir).put(&crate::pieces::json_bytes(&json!({"memo": {orphan.clone(): {"note": "kept"}}})), "json").unwrap();
        let mut v = doc_json(&dir);
        v["from_a_later_build"] = json!({"memo": hex(&memo)});
        fs::write(dir.join("document.json"), package::pretty(&v)).unwrap();
        let r = gc(&dir, &l, false);
        assert_eq!((r.cancelled.as_deref(), r.swept), (None, 0), "{r:?}");
        assert!(Store::new(&dir).has(&memo, "json"));
        assert!(Store::new(&dir).has(&parse_hex(&orphan).unwrap(), "json"));
        fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn only_pieces_and_old_temporary_files_are_ever_deleted() {
        let dir = fixture("strays");
        let pieces = dir.join("pieces");
        let old = pieces.join("tmp-old");
        let young = pieces.join("tmp-young");
        fs::write(&old, b"half a piece").unwrap();
        fs::write(&young, b"a write in flight").unwrap();
        let commit = fs::metadata(dir.join("document.json")).unwrap().modified().unwrap();
        File::options().write(true).open(&old).unwrap().set_modified(commit - std::time::Duration::from_secs(60)).unwrap();
        File::options().write(true).open(&young).unwrap().set_modified(commit + std::time::Duration::from_secs(60)).unwrap();
        // Not pieces: a note, a misnamed file, a piece in the wrong folder, a folder.
        let sub = fs::read_dir(&pieces).unwrap().flatten().find(|e| e.file_type().unwrap().is_dir()).unwrap().path();
        let wrong = format!("{}.json", "ab".repeat(32));
        let strays = [pieces.join("README"), sub.join("notes.txt"), sub.join(&wrong), pieces.join("xyz").join("a.json")];
        fs::create_dir_all(pieces.join("xyz")).unwrap();
        for s in &strays {
            fs::write(s, b"x").unwrap();
        }
        let l = lock(&dir).unwrap().unwrap();
        let r = gc(&dir, &l, false);
        assert_eq!((r.cancelled.as_deref(), r.swept, r.tmp_swept), (None, 1, 1), "{r:?}");
        assert!(!old.exists() && young.exists());
        for s in &strays {
            assert!(s.exists(), "{} was deleted", s.display());
        }
        fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn another_packages_lock_is_no_proof() {
        let dir = fixture("lock");
        let other = fixture("lock-other");
        let l = lock(&other).unwrap().unwrap();
        let before = files(&dir);
        let r = gc(&dir, &l, false);
        assert!(r.cancelled.as_deref().is_some_and(|c| c.contains("lock")), "{r:?}");
        assert_eq!(files(&dir), before);
        fs::remove_dir_all(&dir).unwrap();
        fs::remove_dir_all(&other).unwrap();
    }
}
