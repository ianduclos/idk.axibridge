//! The document's file (DOCUMENT.md D1-D7, stage 2 phase A): a package folder
//!
//! ```text
//! NAME.axibridge/
//!   document.json      the current state, readable; written last, it is the commit point
//!   pieces/<hh>/<hash>.<ext>   geometry (.geom), state manifests and the versions index (.json),
//!                      assets and uploaded SVGs verbatim with their own extension
//!   window.json        zoom and pan; never versioned, never makes the document dirty
//!   .lock              advisory lock of the app that has it open
//! ```
//!
//! `document.json` holds the current state (the project as Python's `model_dump` shape, with
//! capture snapshots moved into pieces), a map of each layer's geometry piece with its
//! `made_with`, the asset and upload tables, the last resolved drawing and the name of the
//! versions index. A **state manifest** is a JSON piece with the same state fields; the
//! **versions index** lists the manifests of the undo and redo stacks and one per save. Every
//! piece is named by its content (`pieces.rs`), so what two states share is stored once.
//!
//! [`write`] follows D5: pieces (temporary file, `fsync`, rename), then the manifests and the
//! versions index the same way, one full flush of the drive, then `document.json.tmp`, full
//! flush, rename over `document.json` (the commit), `fsync` of the folder. A crash before the
//! rename leaves the previous `document.json` and some pieces nothing names; a crash after it
//! leaves the new one. Nothing is deleted here: garbage collection is stage 3.
//!
//! Unknown keys of `document.json` and of the versions index are kept and written back. A
//! `format_version` higher than this build knows is refused with a plain message.

use std::collections::{BTreeMap, HashMap, HashSet};
use std::fs::{self, File, OpenOptions};
use std::io::Write;
use std::path::{Path as FsPath, PathBuf};
use std::sync::Arc;
use std::time::Instant;

use axibridge_engine::context::Exactness;
use axibridge_engine::Path;
use serde_json::{json, Map, Value};

use crate::model::{get_str, id_of, Block, Geo, Obj, State};
use crate::ops::{Asset, AssetTable, Document};
use crate::pieces::{self, ext_of, full_sync, hex, json_bytes, json_of, parse_hex, sync_dir, Hash, Store};
use crate::resolve::Drawing;

pub const FORMAT: &str = "axibridge-document";
/// The newest `format_version` this build reads and the one it writes.
pub const FORMAT_VERSION: u64 = 1;
const STATE_FORMAT: &str = "axibridge-state";
const VERSIONS_FORMAT: &str = "axibridge-versions";
/// The compositor's REV (C2): 1 until revisions are recorded (stage 3).
pub const COMPOSITOR_REV: u64 = 1;

/// `document.json` keys this build writes; any other key is carried in [`FileMeta::extra`].
const DOCUMENT_KEYS: [&str; 13] = [
    "format", "format_version", "written_by", "saved_at", "note", "project", "geometry", "svg_files", "assets", "staging",
    "unreadable", "resolved", "versions",
];
const VERSIONS_KEYS: [&str; 6] = ["format", "format_version", "undo", "redo", "saves", "snapshots"];

/// What a package holds beyond the state and its stacks.
#[derive(Clone, Debug, Default)]
pub struct FileMeta {
    /// The versions index's `saves`, oldest first: `{state: <manifest>, at: <time>}`.
    pub saves: Vec<Value>,
    /// Named snapshots (stage 3), carried unchanged.
    pub snapshots: Vec<Value>,
    /// The free-text note (decision 5).
    pub note: String,
    /// `document.json` keys this build does not know.
    pub extra: Obj,
    /// Versions-index keys this build does not know.
    pub versions_extra: Obj,
}

/// The last resolved drawing as a package keeps it (C3).
#[derive(Clone)]
pub struct SavedDrawing {
    pub drawing: Drawing,
    /// `"exact"` or `"fast"`.
    pub exactness: String,
    /// Fingerprint of what it was resolved from: the state manifest's name and the pens'
    /// line diameters, hashed.
    pub inputs: String,
    pub compositor: u64,
    /// Effect module -> REV it ran with.
    pub modules: Obj,
    /// The drawing is of an earlier state than the one saved (H6).
    pub stale: bool,
    /// Layers whose saved geometry was kept over today's when it was saved (D6 (a)).
    pub held: Vec<String>,
}

fn exactness_word(e: Exactness) -> &'static str {
    match e {
        Exactness::Exact => "exact",
        Exactness::Fast => "fast",
    }
}

pub fn exactness_of(word: &str) -> Result<Exactness, String> {
    match word {
        "exact" => Ok(Exactness::Exact),
        "fast" => Ok(Exactness::Fast),
        other => Err(format!("exactness: 'exact' or 'fast', not '{other}'")),
    }
}

// -- document.json text -------------------------------------------------------------------

/// Pretty JSON with one rule (D2): an array whose elements are all numbers stays on one line,
/// so geometry kept in params (`brush` strokes) reads as rows of numbers, not a column.
pub fn pretty(v: &Value) -> String {
    let mut out = String::new();
    pretty_into(&mut out, v, 0);
    out.push('\n');
    out
}

fn pretty_into(out: &mut String, v: &Value, depth: usize) {
    let pad = |out: &mut String, d: usize| {
        for _ in 0..d {
            out.push_str("  ");
        }
    };
    match v {
        Value::Array(a) if a.is_empty() => out.push_str("[]"),
        Value::Array(a) if a.iter().all(Value::is_number) => {
            out.push('[');
            for (i, x) in a.iter().enumerate() {
                if i > 0 {
                    out.push_str(", ");
                }
                out.push_str(&serde_json::to_string(x).expect("a number serialises"));
            }
            out.push(']');
        }
        Value::Array(a) => {
            out.push_str("[\n");
            for (i, x) in a.iter().enumerate() {
                pad(out, depth + 1);
                pretty_into(out, x, depth + 1);
                out.push_str(if i + 1 < a.len() { ",\n" } else { "\n" });
            }
            pad(out, depth);
            out.push(']');
        }
        Value::Object(m) if m.is_empty() => out.push_str("{}"),
        Value::Object(m) => {
            out.push_str("{\n");
            for (i, (k, x)) in m.iter().enumerate() {
                pad(out, depth + 1);
                out.push_str(&serde_json::to_string(k).expect("a key serialises"));
                out.push_str(": ");
                pretty_into(out, x, depth + 1);
                out.push_str(if i + 1 < m.len() { ",\n" } else { "\n" });
            }
            pad(out, depth);
            out.push('}');
        }
        scalar => out.push_str(&serde_json::to_string(scalar).expect("a scalar serialises")),
    }
}

/// `YYYY-MM-DDTHH:MM:SSZ` for now (UTC).
pub fn now_utc() -> String {
    let secs = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |d| d.as_secs()) as i64;
    let (days, rem) = (secs.div_euclid(86_400), secs.rem_euclid(86_400));
    // Howard Hinnant's civil_from_days.
    let z = days + 719_468;
    let era = z.div_euclid(146_097);
    let doe = z - era * 146_097;
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    let y = yoe + era * 400 + if m <= 2 { 1 } else { 0 };
    format!("{y:04}-{m:02}-{d:02}T{:02}:{:02}:{:02}Z", rem / 3600, rem % 3600 / 60, rem % 60)
}

/// A JSON piece's `format` and `format_version`, checked: another format is refused, a newer
/// version is refused with a plain message.
fn check_format(v: &Value, want: &str, what: &str) -> Result<(), String> {
    let f = v.get("format").and_then(Value::as_str);
    if f != Some(want) {
        return Err(format!("{what} is not an AxiBridge {want} (format: {})", f.unwrap_or("none")));
    }
    let n = v.get("format_version").and_then(Value::as_u64).ok_or_else(|| format!("{what}: no format_version"))?;
    if n > FORMAT_VERSION {
        return Err(format!(
            "{what} was written in format {n} by a newer AxiBridge; this build reads format {FORMAT_VERSION}. Open it with a newer build."
        ));
    }
    if n < 1 {
        return Err(format!("{what}: unknown format_version {n}"));
    }
    Ok(())
}

// -- writing -----------------------------------------------------------------------------

/// What one [`write`] did.
#[derive(Clone, Debug, Default)]
pub struct WriteReport {
    pub written: usize,
    pub skipped: usize,
    pub bytes: u64,
    /// `document.json`'s size.
    pub document_bytes: u64,
    /// Seconds spent encoding and hashing, writing pieces, and committing (flush, the
    /// description, rename, folder sync).
    pub hash_s: f64,
    pub pieces_s: f64,
    pub commit_s: f64,
    pub total_s: f64,
    /// The versions index's `saves` after this save (the caller keeps it in `FileMeta`).
    pub saves: Vec<Value>,
    pub saved_at: String,
    /// The current state's manifest.
    pub state: String,
}

/// Writes pieces into a package's store, or only names them (`store: None`): the content id
/// of a state is the name its manifest would have, computed the same way without writing.
struct Writer {
    store: Option<Store>,
    done: HashSet<(Hash, &'static str)>,
    hash_s: f64,
}

impl Writer {
    fn new(dir: &FsPath) -> Writer {
        Writer { store: Some(Store::new(dir)), done: HashSet::new(), hash_s: 0.0 }
    }

    fn dry() -> Writer {
        Writer { store: None, done: HashSet::new(), hash_s: 0.0 }
    }

    fn store(&mut self) -> &mut Store {
        self.store.as_mut().expect("a writing Writer")
    }

    fn put(&mut self, bytes: &[u8], ext: &str) -> Result<Hash, String> {
        let t = Instant::now();
        let h = pieces::hash(bytes);
        self.hash_s += t.elapsed().as_secs_f64();
        if let Some(store) = self.store.as_mut() {
            store.put_hashed(&h, bytes, ext)?;
        }
        Ok(h)
    }

    fn put_json(&mut self, v: &Value) -> Result<Hash, String> {
        self.put(&json_bytes(v), "json")
    }

    /// An asset: hashed once (`Asset::hash`), its bytes read only when the package lacks it.
    fn put_asset(&mut self, a: &Asset, ext: &str) -> Result<Hash, String> {
        let t = Instant::now();
        let h = a.hash()?;
        self.hash_s += t.elapsed().as_secs_f64();
        if let Some(store) = self.store.as_mut() {
            let bytes = a.bytes()?;
            if store.has_len(&h, ext, bytes.len() as u64) {
                store.skipped += 1;
            } else {
                store.put_hashed(&h, &bytes, ext)?;
            }
        }
        Ok(h)
    }

    /// A block's geometry piece: hashed once per block, written when this package lacks it.
    fn put_block(&mut self, g: &Geo) -> Result<Hash, String> {
        let t = Instant::now();
        let (h, bytes) = g.piece()?;
        self.hash_s += t.elapsed().as_secs_f64();
        if self.done.contains(&(h, "geom")) {
            return Ok(h);
        }
        if let Some(store) = self.store.as_mut() {
            // The encoded length is known without encoding: header, counts, bitset, padding, xy.
            if store.has_len(&h, "geom", pieces::encoded_len(&g.paths) as u64) {
                store.skipped += 1;
            } else {
                let bytes = match bytes {
                    Some(b) => b,
                    None => pieces::encode(&g.paths)?,
                };
                store.put_hashed(&h, &bytes, "geom")?;
            }
        }
        self.done.insert((h, "geom"));
        Ok(h)
    }

    fn put_paths(&mut self, paths: &[Path]) -> Result<Hash, String> {
        let t = Instant::now();
        let bytes = pieces::encode(paths)?;
        let h = pieces::hash(&bytes);
        self.hash_s += t.elapsed().as_secs_f64();
        if self.done.insert((h, "geom")) {
            if let Some(store) = self.store.as_mut() {
                store.put_hashed(&h, &bytes, "geom")?;
            }
        }
        Ok(h)
    }

    /// The state fields of a manifest (and of `document.json`): the project with capture
    /// snapshots moved into pieces, geometry, uploads, assets, staging (snapshots and staged
    /// documents), unreadable layers.
    fn state_fields(&mut self, st: &State, assets: &Value, unreadable: &Value) -> Result<Obj, String> {
        let mut project = st.to_python_json();
        let mut snapshots = Map::new();
        if let Some(groups) = project.get_mut("staging").and_then(Value::as_array_mut) {
            let ids: Vec<Option<String>> = groups.iter().map(|g| g.get("id").and_then(Value::as_str).map(String::from)).collect();
            for (i, g) in groups.iter_mut().enumerate() {
                let Some(id) = ids[i].clone() else { continue };
                // A snapshot moves into a piece only when its group id is unique, so it comes
                // back to the right group; otherwise it stays inline.
                if ids.iter().filter(|x| x.as_deref() == Some(id.as_str())).count() != 1 {
                    continue;
                }
                let Some(o) = g.as_object_mut() else { continue };
                match o.get("snapshot") {
                    None | Some(Value::Null) => continue,
                    Some(snap) => {
                        let snap = snap.clone();
                        let h = self.put_json(&snap)?;
                        snapshots.insert(id, json!(hex(&h)));
                        o.insert("snapshot".into(), Value::Null);
                    }
                }
            }
        }
        let mut geometry = Map::new();
        let mut ids: Vec<&String> = Vec::new();
        let mut listed: HashSet<&String> = HashSet::new();
        for l in &st.layers {
            if let Some((k, _)) = st.geometry.get_key_value(id_of(l)) {
                if listed.insert(k) {
                    ids.push(k);
                }
            }
        }
        let mut rest: Vec<&String> = st.geometry.keys().filter(|k| !listed.contains(k)).collect();
        rest.sort();
        ids.extend(rest);
        for id in ids {
            let g = &st.geometry[id];
            let h = self.put_block(g)?;
            geometry.insert(
                id.clone(),
                json!({"piece": hex(&h), "paths": g.paths.len(), "points": g.points, "made_with": g.made_with.clone().unwrap_or(Value::Null)}),
            );
        }
        let mut svg = Map::new();
        for (name, bytes) in st.svg_files.iter() {
            let h = self.put(bytes, &ext_of(name))?;
            svg.insert(name.clone(), json!(hex(&h)));
        }
        let mut documents = Map::new();
        for (name, bytes) in st.staged.iter() {
            let h = self.put(bytes, &ext_of(name))?;
            documents.insert(name.clone(), json!(hex(&h)));
        }
        let mut out = Obj::new();
        out.insert("project".into(), project);
        out.insert("geometry".into(), Value::Object(geometry));
        out.insert("svg_files".into(), Value::Object(svg));
        out.insert("assets".into(), assets.clone());
        out.insert("staging".into(), json!({"snapshots": snapshots, "documents": documents}));
        out.insert("unreadable".into(), unreadable.clone());
        Ok(out)
    }

    fn manifest(&mut self, st: &State, assets: &Value, unreadable: &Value) -> Result<Hash, String> {
        let mut m = Obj::new();
        m.insert("format".into(), json!(STATE_FORMAT));
        m.insert("format_version".into(), json!(FORMAT_VERSION));
        m.extend(self.state_fields(st, assets, unreadable)?);
        self.put_json(&Value::Object(m))
    }

    /// The asset table and the unreadable layers as every manifest records them.
    fn tables(&mut self, doc: &Document) -> Result<(Value, Value), String> {
        let mut assets = Map::new();
        for (name, a) in &doc.assets {
            let h = self.put_asset(a, &ext_of(name))?;
            assets.insert(name.clone(), json!(hex(&h)));
        }
        let mut unreadable = Map::new();
        for (id, why) in &doc.unreadable {
            unreadable.insert(id.clone(), json!(why));
        }
        Ok((Value::Object(assets), Value::Object(unreadable)))
    }

    /// Manifests of both stacks (oldest first) and of the current state.
    fn all_states(&mut self, doc: &Document, assets: &Value, unreadable: &Value) -> Result<(Vec<Value>, Vec<Value>, Hash), String> {
        let (undo, redo) = doc.stacks();
        let mut undo_names = Vec::new();
        for st in undo {
            undo_names.push(json!(hex(&self.manifest(st, assets, unreadable)?)));
        }
        let mut redo_names = Vec::new();
        for st in redo {
            redo_names.push(json!(hex(&self.manifest(st, assets, unreadable)?)));
        }
        let current = self.manifest(doc.state(), assets, unreadable)?;
        Ok((undo_names, redo_names, current))
    }

    /// The `resolved` object of `document.json` (C3), its pieces written.
    fn resolved(&mut self, r: &Resolved, state: &Hash, doc: &Document) -> Result<Value, String> {
        let mut layers = Map::new();
        for (id, paths) in &r.drawing.layers {
            layers.insert(id.clone(), json!(hex(&self.put_paths(paths)?)));
        }
        let diameters: BTreeMap<String, f64> = doc.diameters().into_iter().collect();
        let inputs = pieces::hash(&json_bytes(&json!({"state": hex(state), "diameters": diameters})));
        let mut modules = BTreeMap::new();
        for l in &doc.state().layers {
            for step in l.get("effects").and_then(Value::as_array).into_iter().flatten() {
                if step.get("enabled").and_then(Value::as_bool).unwrap_or(true) {
                    if let Some(e) = step.get("effect").and_then(Value::as_str) {
                        modules.insert(e.to_string(), json!(1));
                    }
                }
            }
        }
        let mut out = Obj::new();
        out.insert("exactness".into(), json!(exactness_word(r.exactness)));
        // A drawing of an earlier state (H6): kept, marked, and rewritten when the exact
        // resolve of the saved state lands (`rewrite_resolved`).
        out.insert("inputs".into(), if r.current { json!(hex(&inputs)) } else { Value::Null });
        if !r.current {
            out.insert("stale".into(), json!(true));
        }
        if !r.held.is_empty() {
            out.insert("held".into(), json!(r.held));
        }
        out.insert("compositor".into(), json!(COMPOSITOR_REV));
        out.insert("modules".into(), json!(modules));
        out.insert("layers".into(), Value::Object(layers));
        Ok(Value::Object(out))
    }
}

/// The drawing a save keeps as the last resolved one (C3).
pub struct Resolved<'a> {
    pub drawing: &'a Drawing,
    pub exactness: Exactness,
    /// The drawing is of the state being saved; false records it as stale (H6).
    pub current: bool,
    /// Layers whose saved geometry is kept over today's (D6 (a)).
    pub held: Vec<String>,
}

/// The content id of the document's current state: the name its state manifest has in a
/// package (assets and unreadable layers included, as Python's fingerprint includes its
/// asset store). Equal ids, equal states; nothing is written.
pub fn content_id(doc: &Document) -> Result<Hash, String> {
    let mut w = Writer::dry();
    let (assets, unreadable) = w.tables(doc)?;
    w.manifest(doc.state(), &assets, &unreadable)
}

/// The description's text, written as D5 step 4: a temporary file, full flush, rename over
/// `name`, folder sync.
fn commit_file(dir: &FsPath, name: &str, text: &str) -> Result<(), String> {
    let tmp = dir.join(format!("{name}.tmp"));
    {
        let mut f = File::create(&tmp).map_err(|e| format!("{}: {e}", tmp.display()))?;
        f.write_all(text.as_bytes()).map_err(|e| format!("{}: {e}", tmp.display()))?;
        full_sync(&f)?;
    }
    fs::rename(&tmp, dir.join(name)).map_err(|e| format!("{}: {e}", dir.display()))?;
    sync_dir(dir)
}

fn create_package(dir: &FsPath) -> Result<(), String> {
    let fresh = !dir.exists();
    fs::create_dir_all(dir.join("pieces")).map_err(|e| format!("{}: {e}", dir.display()))?;
    if fresh {
        if let Some(parent) = dir.parent().filter(|p| !p.as_os_str().is_empty()) {
            sync_dir(parent)?;
        }
    }
    Ok(())
}

/// Writes `doc` as the package `dir` (created when missing), in the order of D5. `resolved`
/// is the drawing to keep as the last resolved one (C3) and how exactly it was resolved;
/// without it the package keeps none. Pieces already in the package are not written again.
pub fn write(dir: &FsPath, doc: &Document, resolved: Option<(&Drawing, Exactness)>) -> Result<WriteReport, String> {
    write_saved(dir, doc, resolved.map(|(drawing, exactness)| Resolved { drawing, exactness, current: true, held: Vec::new() }))
}

/// [`write`] with a drawing that may be of an earlier state, or hold saved layers.
pub fn write_saved(dir: &FsPath, doc: &Document, resolved: Option<Resolved>) -> Result<WriteReport, String> {
    let t0 = Instant::now();
    create_package(dir)?;
    let mut w = Writer::new(dir);

    // 1. Assets and uploads, then every state's pieces and its manifest (2).
    let (assets, unreadable) = w.tables(doc)?;
    let (undo_names, redo_names, current) = w.all_states(doc, &assets, &unreadable)?;
    let fields = w.state_fields(doc.state(), &assets, &unreadable)?;
    let resolved_json = match &resolved {
        None => Value::Null,
        Some(r) => w.resolved(r, &current, doc)?,
    };

    let saved_at = now_utc();
    let mut saves = doc.file.saves.clone();
    saves.push(json!({"state": hex(&current), "at": saved_at}));
    let mut versions = Obj::new();
    versions.insert("format".into(), json!(VERSIONS_FORMAT));
    versions.insert("format_version".into(), json!(FORMAT_VERSION));
    versions.insert("undo".into(), Value::Array(undo_names));
    versions.insert("redo".into(), Value::Array(redo_names));
    versions.insert("saves".into(), Value::Array(saves.clone()));
    versions.insert("snapshots".into(), Value::Array(doc.file.snapshots.clone()));
    for (k, v) in &doc.file.versions_extra {
        if !VERSIONS_KEYS.contains(&k.as_str()) {
            versions.insert(k.clone(), v.clone());
        }
    }
    let versions = w.put_json(&Value::Object(versions))?;
    let pieces_s = t0.elapsed().as_secs_f64();

    // 3. One full flush: the commit must not reach the disk before the pieces it names.
    let t1 = Instant::now();
    w.store().flush()?;

    // 4. The description, then the rename that commits it.
    let mut d = Obj::new();
    d.insert("format".into(), json!(FORMAT));
    d.insert("format_version".into(), json!(FORMAT_VERSION));
    d.insert(
        "written_by".into(),
        json!({"app": concat!("axibridge-document ", env!("CARGO_PKG_VERSION")), "engine": "axibridge-engine"}),
    );
    d.insert("saved_at".into(), json!(saved_at));
    d.insert("note".into(), json!(doc.file.note));
    d.extend(fields);
    d.insert("resolved".into(), resolved_json);
    d.insert("versions".into(), json!(hex(&versions)));
    for (k, v) in &doc.file.extra {
        if !DOCUMENT_KEYS.contains(&k.as_str()) {
            d.insert(k.clone(), v.clone());
        }
    }
    let text = pretty(&Value::Object(d));
    commit_file(dir, "document.json", &text)?;
    let commit_s = t1.elapsed().as_secs_f64();
    let store = w.store();
    Ok(WriteReport {
        written: store.written,
        skipped: store.skipped,
        bytes: store.bytes,
        document_bytes: text.len() as u64,
        hash_s: w.hash_s,
        pieces_s,
        commit_s,
        total_s: t0.elapsed().as_secs_f64(),
        saves,
        saved_at,
        state: hex(&current),
    })
}

/// The state manifest `document.json` describes: the last `saves` entry of its versions index.
fn saved_state_of(dir: &FsPath, d: &Value) -> Result<String, String> {
    let store = Store::new(dir);
    let index = json_of(&store.get(&hash_field(d.get("versions"), "versions")?, "json")?, "versions index")?;
    let saves = index.get("saves").and_then(Value::as_array).ok_or("versions index: no saves")?;
    let last = saves.last().and_then(|s| s.get("state")).and_then(Value::as_str).ok_or("versions index: no saves")?;
    Ok(last.to_string())
}

/// Replaces only the last resolved drawing of the package `dir` (H6: a save that wrote an
/// older drawing gets the exact one when it lands). Refused when the package no longer
/// describes `state` (saved again since, by this app or another). Atomic as a save: pieces,
/// flush, then the description by rename.
pub fn rewrite_resolved(dir: &FsPath, state: &str, doc: &Document, resolved: Resolved) -> Result<(), String> {
    let path = dir.join("document.json");
    let text = fs::read_to_string(&path).map_err(|e| format!("{}: {e}", path.display()))?;
    let mut d: Value = serde_json::from_str(&text).map_err(|e| format!("{}: {e}", path.display()))?;
    check_format(&d, FORMAT, &format!("{}", dir.display()))?;
    if saved_state_of(dir, &d)? != state {
        return Err("the package was saved again since; its drawing is left as it is".into());
    }
    let mut w = Writer::new(dir);
    let state = parse_hex(state)?;
    let r = w.resolved(&resolved, &state, doc)?;
    w.store().flush()?;
    d.as_object_mut().ok_or("document.json: an object")?.insert("resolved".into(), r);
    commit_file(dir, "document.json", &pretty(&d))
}

// -- recovery points (D7) ---------------------------------------------------------------------

pub const RECOVERY: &str = "recovery.json";
const RECOVERY_FORMAT: &str = "axibridge-recovery";

/// What `recovery.json` says, without reading the states it names.
#[derive(Clone, Debug)]
pub struct RecoveryInfo {
    /// The recovered state's manifest.
    pub state: String,
    pub at: String,
    /// The content id of the saved state the work started from, if it was ever saved.
    pub base: Option<String>,
    pub name: String,
    pub imported_from: Option<String>,
    pub undo: usize,
    pub redo: usize,
}

impl RecoveryInfo {
    pub fn to_json(&self) -> Value {
        json!({"state": self.state, "at": self.at, "base": self.base, "name": self.name,
               "imported_from": self.imported_from, "undo": self.undo, "redo": self.redo})
    }
}

/// Writes a recovery point into the package `dir` (created when missing: an untitled
/// document's package holds only recovery points): the current state's and both stacks'
/// pieces and manifests, a full flush, then `recovery.json` by rename. `document.json` is not
/// touched, so what opens as saved does not change.
pub fn write_recovery(dir: &FsPath, doc: &Document, base: Option<&Hash>) -> Result<RecoveryInfo, String> {
    create_package(dir)?;
    let mut w = Writer::new(dir);
    let (assets, unreadable) = w.tables(doc)?;
    let (undo, redo, current) = w.all_states(doc, &assets, &unreadable)?;
    w.store().flush()?;
    let info = RecoveryInfo {
        state: hex(&current),
        at: now_utc(),
        base: base.map(hex),
        name: doc.state().meta.get("name").and_then(Value::as_str).unwrap_or("untitled").to_string(),
        imported_from: doc.imported_from.as_ref().map(|p| p.display().to_string()),
        undo: undo.len(),
        redo: redo.len(),
    };
    let mut v = info.to_json();
    let o = v.as_object_mut().expect("an object");
    o.insert("format".into(), json!(RECOVERY_FORMAT));
    o.insert("format_version".into(), json!(FORMAT_VERSION));
    o.insert("undo".into(), Value::Array(undo));
    o.insert("redo".into(), Value::Array(redo));
    o.insert("note".into(), json!(doc.file.note));
    commit_file(dir, RECOVERY, &pretty(&v))?;
    Ok(info)
}

/// `recovery.json`, if the package has a readable one.
pub fn recovery_info(dir: &FsPath) -> Option<RecoveryInfo> {
    let v: Value = serde_json::from_str(&fs::read_to_string(dir.join(RECOVERY)).ok()?).ok()?;
    check_format(&v, RECOVERY_FORMAT, "recovery.json").ok()?;
    let s = |k: &str| v.get(k).and_then(Value::as_str).map(String::from);
    let n = |k: &str| v.get(k).and_then(Value::as_array).map_or(0, Vec::len);
    Some(RecoveryInfo {
        state: s("state")?,
        at: s("at").unwrap_or_default(),
        base: s("base"),
        name: s("name").unwrap_or_else(|| "untitled".into()),
        imported_from: s("imported_from"),
        undo: n("undo"),
        redo: n("redo"),
    })
}

/// What a recovery point restores: the state, both stacks, the asset table (also put into
/// the engine's store), unreadable layers, the note.
pub struct Recovered {
    pub state: State,
    pub undo: Vec<State>,
    pub redo: Vec<State>,
    pub assets: AssetTable,
    pub unreadable: Vec<(String, String)>,
    pub note: String,
}

pub fn read_recovery(dir: &FsPath) -> Result<Recovered, String> {
    let path = dir.join(RECOVERY);
    let v: Value = serde_json::from_str(&fs::read_to_string(&path).map_err(|e| format!("{}: {e}", path.display()))?)
        .map_err(|e| format!("{}: {e}", path.display()))?;
    check_format(&v, RECOVERY_FORMAT, "recovery.json")?;
    let mut r = Reader::new(dir);
    let m = r.json(&hash_field(v.get("state"), "recovery.state")?)?;
    check_format(&m, STATE_FORMAT, "a state manifest")?;
    let state = r.state(&m)?;
    let (assets, store_assets) = r.assets(&m)?;
    let unreadable = unreadable_of(&m);
    let undo = r.stack(&v, "undo")?;
    let redo = r.stack(&v, "redo")?;
    axibridge_engine::image::assets::store().replace_all(store_assets);
    Ok(Recovered { state, undo, redo, assets, unreadable, note: v.get("note").and_then(Value::as_str).unwrap_or("").to_string() })
}

/// Removes `recovery.json` (its pieces stay for the GC of stage 3).
pub fn remove_recovery(dir: &FsPath) -> Result<(), String> {
    match fs::remove_file(dir.join(RECOVERY)) {
        Ok(()) => sync_dir(dir),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(()),
        Err(e) => Err(format!("{}: {e}", dir.display())),
    }
}

fn unreadable_of(m: &Value) -> Vec<(String, String)> {
    m.get("unreadable")
        .and_then(Value::as_object)
        .into_iter()
        .flatten()
        .map(|(k, why)| (k.clone(), why.as_str().unwrap_or("").to_string()))
        .collect()
}

// -- reading -----------------------------------------------------------------------------

/// Seconds from the start of [`read_timed`] to: the last resolved drawing decoded (what open
/// shows first), the current state ready, the stacks ready.
#[derive(Clone, Debug, Default)]
pub struct ReadTimes {
    pub drawing_s: f64,
    pub state_s: f64,
    pub history_s: f64,
}

struct Reader {
    store: Store,
    /// Blocks by (piece, made_with): states read back share one block per content again.
    blocks: HashMap<(Hash, String), Geo>,
    json: HashMap<Hash, Value>,
    bytes: HashMap<(Hash, String), Arc<Vec<u8>>>,
}

fn hash_field(v: Option<&Value>, what: &str) -> Result<Hash, String> {
    parse_hex(v.and_then(Value::as_str).ok_or_else(|| format!("{what}: a piece name is required"))?)
}

impl Reader {
    fn new(dir: &FsPath) -> Reader {
        Reader { store: Store::new(dir), blocks: HashMap::new(), json: HashMap::new(), bytes: HashMap::new() }
    }

    fn json(&mut self, h: &Hash) -> Result<Value, String> {
        if let Some(v) = self.json.get(h) {
            return Ok(v.clone());
        }
        let v = json_of(&self.store.get(h, "json")?, &format!("piece {}", hex(h)))?;
        self.json.insert(*h, v.clone());
        Ok(v)
    }

    fn bytes(&mut self, h: &Hash, ext: &str) -> Result<Arc<Vec<u8>>, String> {
        let key = (*h, ext.to_string());
        if let Some(b) = self.bytes.get(&key) {
            return Ok(b.clone());
        }
        let b = Arc::new(self.store.get(h, ext)?);
        self.bytes.insert(key, b.clone());
        Ok(b)
    }

    fn paths(&mut self, h: &Hash) -> Result<Vec<Path>, String> {
        pieces::decode(&self.store.get(h, "geom")?).map_err(|e| format!("piece {}: {e}", hex(h)))
    }

    fn block(&mut self, entry: &Value, id: &str) -> Result<Geo, String> {
        let h = hash_field(entry.get("piece"), &format!("geometry.{id}"))?;
        let made_with = entry.get("made_with").cloned().filter(|v| !v.is_null());
        let key = (h, made_with.as_ref().map(|v| v.to_string()).unwrap_or_default());
        if let Some(g) = self.blocks.get(&key) {
            return Ok(g.clone());
        }
        let paths = self.paths(&h)?;
        let g = Block::stored(paths, made_with, h);
        if entry.get("points").and_then(Value::as_u64).is_some_and(|n| n as usize != g.points)
            || entry.get("paths").and_then(Value::as_u64).is_some_and(|n| n as usize != g.paths.len())
        {
            return Err(format!("geometry.{id}: its counts do not match piece {}", hex(&h)));
        }
        self.blocks.insert(key, g.clone());
        Ok(g)
    }

    fn named_bytes(&mut self, m: &Value, field: &str) -> Result<BTreeMap<String, Arc<Vec<u8>>>, String> {
        let mut out = BTreeMap::new();
        let table = match field {
            "documents" => m.get("staging").and_then(|s| s.get("documents")),
            other => m.get(other),
        };
        for (name, h) in table.and_then(Value::as_object).into_iter().flatten() {
            let h = hash_field(Some(h), &format!("{field}.{name}"))?;
            out.insert(name.clone(), self.bytes(&h, &ext_of(name))?);
        }
        Ok(out)
    }

    /// A state from a manifest or from `document.json` (the same fields).
    fn state(&mut self, m: &Value) -> Result<State, String> {
        let mut project = m.get("project").cloned().ok_or("project: missing")?;
        if let Some(snaps) = m.get("staging").and_then(|s| s.get("snapshots")).and_then(Value::as_object) {
            let mut back = Vec::new();
            for (gid, h) in snaps {
                back.push((gid.clone(), self.json(&hash_field(Some(h), &format!("staging.snapshots.{gid}"))?)?));
            }
            if let Some(groups) = project.get_mut("staging").and_then(Value::as_array_mut) {
                for (gid, snap) in back {
                    let g = groups.iter_mut().find(|g| g.get("id").and_then(Value::as_str) == Some(gid.as_str()));
                    let o = g.and_then(Value::as_object_mut).ok_or_else(|| format!("staging.snapshots: no group '{gid}'"))?;
                    o.insert("snapshot".into(), snap);
                }
            }
        }
        let mut st = State::from_stored(&project)?;
        for (id, entry) in m.get("geometry").and_then(Value::as_object).into_iter().flatten() {
            let g = self.block(entry, id)?;
            st.geometry.insert(id.clone(), g);
        }
        st.svg_files = Arc::new(self.named_bytes(m, "svg_files")?);
        st.staged = Arc::new(self.named_bytes(m, "documents")?);
        Ok(st)
    }

    /// The asset table a manifest records, and the same as (name, bytes) for the engine.
    fn assets(&mut self, m: &Value) -> Result<(AssetTable, Vec<(String, Vec<u8>)>), String> {
        let mut assets = AssetTable::new();
        let mut store_assets = Vec::new();
        for (name, h) in m.get("assets").and_then(Value::as_object).into_iter().flatten() {
            let h = hash_field(Some(h), &format!("assets.{name}"))?;
            let b = self.bytes(&h, &ext_of(name))?;
            store_assets.push((name.clone(), (*b).clone()));
            assets.insert(name.clone(), Asset::stored(b, h));
        }
        Ok((assets, store_assets))
    }

    /// The states a list of manifest names (`k` of `v`) names, oldest first.
    fn stack(&mut self, v: &Value, k: &str) -> Result<Vec<State>, String> {
        let mut out = Vec::new();
        for h in v.get(k).and_then(Value::as_array).into_iter().flatten() {
            let m = self.json(&hash_field(Some(h), &format!("{k}"))?)?;
            check_format(&m, STATE_FORMAT, "a state manifest")?;
            out.push(self.state(&m)?);
        }
        Ok(out)
    }
}

/// Reads the package `dir`: the current state, both stacks, the asset table (also put into
/// the engine's asset store, as an import does), the last resolved drawing, `made_with` on
/// every block, and what [`FileMeta`] carries. Every piece read is checked against its name.
pub fn read(dir: &FsPath) -> Result<Document, String> {
    read_timed(dir).map(|(d, _)| d)
}

pub fn read_timed(dir: &FsPath) -> Result<(Document, ReadTimes), String> {
    let t0 = Instant::now();
    let path = dir.join("document.json");
    let text = fs::read_to_string(&path).map_err(|e| format!("{}: {e}", path.display()))?;
    let v: Value = serde_json::from_str(&text).map_err(|e| format!("{}: {e}", path.display()))?;
    check_format(&v, FORMAT, &format!("{}", dir.display()))?;
    let mut r = Reader::new(dir);
    let mut times = ReadTimes::default();

    let last_resolved = match v.get("resolved") {
        None | Some(Value::Null) => None,
        Some(res) => {
            let mut layers = Vec::new();
            for (id, h) in res.get("layers").and_then(Value::as_object).into_iter().flatten() {
                let h = hash_field(Some(h), &format!("resolved.layers.{id}"))?;
                layers.push((id.clone(), Arc::new(r.paths(&h)?)));
            }
            Some(SavedDrawing {
                drawing: Drawing { layers },
                exactness: get_str(res.as_object().ok_or("resolved: an object")?, "exactness").unwrap_or("exact").to_string(),
                inputs: res.get("inputs").and_then(Value::as_str).unwrap_or("").to_string(),
                compositor: res.get("compositor").and_then(Value::as_u64).unwrap_or(0),
                modules: res.get("modules").and_then(Value::as_object).cloned().unwrap_or_default(),
                stale: res.get("stale").and_then(Value::as_bool).unwrap_or(false),
                held: res.get("held").and_then(Value::as_array).map(|a| a.iter().filter_map(|x| x.as_str().map(String::from)).collect()).unwrap_or_default(),
            })
        }
    };
    times.drawing_s = t0.elapsed().as_secs_f64();

    let (assets, store_assets) = r.assets(&v)?;
    let state = r.state(&v)?;
    let unreadable = unreadable_of(&v);
    times.state_s = t0.elapsed().as_secs_f64();

    let versions = r.json(&hash_field(v.get("versions"), "versions")?)?;
    check_format(&versions, VERSIONS_FORMAT, "the versions index")?;
    let undo = r.stack(&versions, "undo")?;
    let redo = r.stack(&versions, "redo")?;
    times.history_s = t0.elapsed().as_secs_f64();

    let mut doc = Document::restored(state, undo, redo);
    axibridge_engine::image::assets::store().replace_all(store_assets);
    doc.assets = assets;
    doc.unreadable = unreadable;
    doc.last_resolved = last_resolved;
    let list = |k: &str| versions.get(k).and_then(Value::as_array).cloned().unwrap_or_default();
    doc.file = FileMeta {
        saves: list("saves"),
        snapshots: list("snapshots"),
        note: v.get("note").and_then(Value::as_str).unwrap_or("").to_string(),
        extra: v.as_object().map(|m| m.iter().filter(|(k, _)| !DOCUMENT_KEYS.contains(&k.as_str())).map(|(k, x)| (k.clone(), x.clone())).collect()).unwrap_or_default(),
        versions_extra: versions
            .as_object()
            .map(|m| m.iter().filter(|(k, _)| !VERSIONS_KEYS.contains(&k.as_str())).map(|(k, x)| (k.clone(), x.clone())).collect())
            .unwrap_or_default(),
    };
    Ok((doc, times))
}

// -- lock and window -----------------------------------------------------------------------

/// The advisory lock of the app that has a package open (`.lock`, `flock`). Held while this
/// value lives; the kernel releases it when the process ends, however it ends.
pub struct Lock {
    _file: File,
    pub path: PathBuf,
}

/// Takes the package's lock: `None` when another app holds it (open the package read-only).
pub fn lock(dir: &FsPath) -> Result<Option<Lock>, String> {
    let path = dir.join(".lock");
    let mut f = OpenOptions::new().read(true).write(true).create(true).truncate(false).open(&path).map_err(|e| format!("{}: {e}", path.display()))?;
    if !pieces::try_lock(&f)? {
        return Ok(None);
    }
    // Informational: who holds it.
    let _ = f.set_len(0);
    let _ = writeln!(f, "{}", std::process::id());
    Ok(Some(Lock { _file: f, path }))
}

/// Whether another app holds the package's lock; touches nothing (no `.lock` is made).
pub fn held_by_another(dir: &FsPath) -> bool {
    match OpenOptions::new().read(true).write(true).open(dir.join(".lock")) {
        Ok(f) => !pieces::try_lock(&f).unwrap_or(true),
        Err(_) => false,
    }
}

/// `window.json` (zoom and pan), if any; never versioned.
pub fn read_window(dir: &FsPath) -> Option<Value> {
    serde_json::from_str(&fs::read_to_string(dir.join("window.json")).ok()?).ok()
}

/// Writes `window.json` by rename, without syncing: it is never versioned and losing it
/// loses a view, not work.
pub fn write_window(dir: &FsPath, v: &Value) -> Result<(), String> {
    let tmp = dir.join(format!("window.json.tmp-{}", pieces::random_name()));
    fs::write(&tmp, pretty(v)).map_err(|e| format!("{}: {e}", tmp.display()))?;
    fs::rename(&tmp, dir.join("window.json")).map_err(|e| format!("{}: {e}", dir.display()))
}

// -- verify and info -----------------------------------------------------------------------

/// What [`verify`] found. `problems` empty means every piece hashes to its name, decodes, and
/// every reference names a piece that is there.
#[derive(Debug, Default)]
pub struct Verify {
    pub pieces: usize,
    pub bytes: u64,
    pub referenced: usize,
    pub unreferenced: usize,
    /// Temporary files an interrupted save left (`pieces/tmp-*`, `document.json.tmp`).
    pub stray: usize,
    pub problems: Vec<String>,
}

/// Every reference a state (manifest or `document.json`) makes: (piece, ext, counts).
fn state_refs(m: &Value, out: &mut Vec<(String, String, Option<(u64, u64)>)>) {
    for (_, e) in m.get("geometry").and_then(Value::as_object).into_iter().flatten() {
        let counts = e.get("paths").and_then(Value::as_u64).zip(e.get("points").and_then(Value::as_u64));
        out.push((e.get("piece").and_then(Value::as_str).unwrap_or("").to_string(), "geom".into(), counts));
    }
    for k in ["svg_files", "assets"] {
        for (name, h) in m.get(k).and_then(Value::as_object).into_iter().flatten() {
            out.push((h.as_str().unwrap_or("").to_string(), ext_of(name), None));
        }
    }
    for (_, h) in m.get("staging").and_then(|s| s.get("snapshots")).and_then(Value::as_object).into_iter().flatten() {
        out.push((h.as_str().unwrap_or("").to_string(), "json".into(), None));
    }
    for (name, h) in m.get("staging").and_then(|s| s.get("documents")).and_then(Value::as_object).into_iter().flatten() {
        out.push((h.as_str().unwrap_or("").to_string(), ext_of(name), None));
    }
}

/// Checks the package in full: every file in `pieces/` against its name (and geometry
/// decodes, JSON parses), every reference from `document.json`, the versions index and every
/// manifest it lists.
pub fn verify(dir: &FsPath) -> Result<Verify, String> {
    let mut out = Verify::default();
    let pieces_dir = dir.join("pieces");
    // (hex, ext) -> geometry counts (paths, points) when a geometry piece.
    let mut on_disk: HashMap<(String, String), Option<(u64, u64)>> = HashMap::new();
    let mut json_pieces: HashMap<String, Value> = HashMap::new();
    if dir.join("document.json.tmp").exists() {
        out.stray += 1;
    }
    let top = fs::read_dir(&pieces_dir).map_err(|e| format!("{}: {e}", pieces_dir.display()))?;
    for e in top {
        let e = e.map_err(|e| e.to_string())?;
        let name = e.file_name().to_string_lossy().into_owned();
        if name.starts_with("tmp-") {
            out.stray += 1;
            continue;
        }
        if !e.file_type().map_err(|e| e.to_string())?.is_dir() {
            out.problems.push(format!("unexpected file pieces/{name}"));
            continue;
        }
        for f in fs::read_dir(e.path()).map_err(|e| e.to_string())? {
            let f = f.map_err(|e| e.to_string())?;
            let fname = f.file_name().to_string_lossy().into_owned();
            let Some((h, ext)) = fname.split_once('.') else {
                out.problems.push(format!("unexpected file pieces/{name}/{fname}"));
                continue;
            };
            let Ok(hash) = parse_hex(h) else {
                out.problems.push(format!("unexpected file pieces/{name}/{fname}"));
                continue;
            };
            if &h[..2] != name {
                out.problems.push(format!("piece {fname} is in the wrong folder ({name})"));
            }
            let bytes = fs::read(f.path()).map_err(|e| format!("pieces/{name}/{fname}: {e}"))?;
            out.pieces += 1;
            out.bytes += bytes.len() as u64;
            if pieces::hash(&bytes) != hash {
                out.problems.push(format!("piece {fname} is damaged: its bytes do not match its name"));
                continue;
            }
            let mut counts = None;
            if ext == "geom" {
                match pieces::decode(&bytes) {
                    Ok(p) => counts = Some((p.len() as u64, p.iter().map(|x| x.points.len() as u64).sum())),
                    Err(e) => out.problems.push(format!("piece {fname}: {e}")),
                }
            } else if ext == "json" {
                match json_of(&bytes, &fname) {
                    Ok(v) => {
                        json_pieces.insert(h.to_string(), v);
                    }
                    Err(e) => out.problems.push(format!("piece {e}")),
                }
            }
            on_disk.insert((h.to_string(), ext.to_string()), counts);
        }
    }

    let text = fs::read_to_string(dir.join("document.json")).map_err(|e| format!("document.json: {e}"))?;
    let doc: Value = serde_json::from_str(&text).map_err(|e| format!("document.json: {e}"))?;
    check_format(&doc, FORMAT, "document.json")?;
    let mut refs = Vec::new();
    state_refs(&doc, &mut refs);
    for (_, h) in doc.get("resolved").and_then(|r| r.get("layers")).and_then(Value::as_object).into_iter().flatten() {
        refs.push((h.as_str().unwrap_or("").to_string(), "geom".into(), None));
    }
    let versions = doc.get("versions").and_then(Value::as_str).unwrap_or("").to_string();
    refs.push((versions.clone(), "json".into(), None));
    if let Some(index) = json_pieces.get(&versions).cloned() {
        if let Err(e) = check_format(&index, VERSIONS_FORMAT, "the versions index") {
            out.problems.push(e);
        }
        let mut manifests: Vec<String> = Vec::new();
        for k in ["undo", "redo"] {
            for h in index.get(k).and_then(Value::as_array).into_iter().flatten() {
                manifests.push(h.as_str().unwrap_or("").to_string());
            }
        }
        for k in ["saves", "snapshots"] {
            for e in index.get(k).and_then(Value::as_array).into_iter().flatten() {
                manifests.push(e.get("state").and_then(Value::as_str).unwrap_or("").to_string());
            }
        }
        for m in manifests {
            refs.push((m.clone(), "json".into(), None));
            if let Some(mv) = json_pieces.get(&m) {
                if let Err(e) = check_format(mv, STATE_FORMAT, &format!("manifest {m}")) {
                    out.problems.push(e);
                }
                state_refs(mv, &mut refs);
            }
        }
    }
    // A recovery point's manifests (D7) are references too.
    if let Ok(text) = fs::read_to_string(dir.join(RECOVERY)) {
        match serde_json::from_str::<Value>(&text) {
            Ok(rv) => {
                let mut names: Vec<String> = vec![rv.get("state").and_then(Value::as_str).unwrap_or("").to_string()];
                for k in ["undo", "redo"] {
                    for h in rv.get(k).and_then(Value::as_array).into_iter().flatten() {
                        names.push(h.as_str().unwrap_or("").to_string());
                    }
                }
                for m in names {
                    refs.push((m.clone(), "json".into(), None));
                    if let Some(mv) = json_pieces.get(&m) {
                        state_refs(mv, &mut refs);
                    }
                }
            }
            Err(e) => out.problems.push(format!("recovery.json: {e}")),
        }
    }
    if dir.join(format!("{RECOVERY}.tmp")).exists() {
        out.stray += 1;
    }
    let mut seen = HashSet::new();
    for (h, ext, counts) in refs {
        let key = (h.clone(), ext.clone());
        match on_disk.get(&key) {
            None => out.problems.push(format!("missing piece {h}.{ext}")),
            Some(have) => {
                if let (Some(want), Some(have)) = (counts, have) {
                    if want != *have {
                        out.problems.push(format!("piece {h}.geom holds {have:?} (paths, points), the reference says {want:?}"));
                    }
                }
            }
        }
        seen.insert(key);
    }
    out.referenced = seen.len();
    out.unreferenced = on_disk.keys().filter(|k| !seen.contains(*k)).count();
    Ok(out)
}

/// A summary of the package for a person: layers, sizes, versions.
pub fn info(dir: &FsPath) -> Result<Value, String> {
    let text = fs::read_to_string(dir.join("document.json")).map_err(|e| format!("document.json: {e}"))?;
    let doc: Value = serde_json::from_str(&text).map_err(|e| format!("document.json: {e}"))?;
    check_format(&doc, FORMAT, "document.json")?;
    let mut layers = Vec::new();
    for l in doc.get("project").and_then(|p| p.get("layers")).and_then(Value::as_array).into_iter().flatten() {
        let id = l.get("id").and_then(Value::as_str).unwrap_or("");
        let g = doc.get("geometry").and_then(|g| g.get(id));
        layers.push(json!({
            "id": id, "name": l.get("name"), "type": l.get("source").and_then(|s| s.get("type")),
            "generator": l.get("source").and_then(|s| s.get("generator")),
            "points": g.and_then(|g| g.get("points")), "made_with": g.and_then(|g| g.get("made_with")),
        }));
    }
    let mut count = 0usize;
    let mut bytes = 0u64;
    for e in fs::read_dir(dir.join("pieces")).map_err(|e| e.to_string())?.flatten() {
        if e.path().is_dir() {
            for f in fs::read_dir(e.path()).map_err(|e| e.to_string())?.flatten() {
                count += 1;
                bytes += f.metadata().map(|m| m.len()).unwrap_or(0);
            }
        }
    }
    let store = Store::new(dir);
    let versions = hash_field(doc.get("versions"), "versions").and_then(|h| json_of(&store.get(&h, "json")?, "versions index"));
    let len = |k: &str| versions.as_ref().ok().and_then(|v| v.get(k)).and_then(Value::as_array).map_or(0, Vec::len);
    let held = held_by_another(dir);
    Ok(json!({
        "name": doc.get("project").and_then(|p| p.get("name")),
        "format_version": doc.get("format_version"), "written_by": doc.get("written_by"), "saved_at": doc.get("saved_at"),
        "layers": layers, "groups": doc.get("project").and_then(|p| p.get("groups")).and_then(Value::as_array).map_or(0, Vec::len),
        "assets": doc.get("assets").and_then(Value::as_object).map_or(0, Map::len),
        "pieces": count, "pieces_bytes": bytes, "document_bytes": text.len(),
        "undo": len("undo"), "redo": len("redo"), "saves": len("saves"), "snapshots": len("snapshots"),
        "resolved": doc.get("resolved").filter(|r| !r.is_null()).map(|r| json!({
            "exactness": r.get("exactness"), "layers": r.get("layers").and_then(Value::as_object).map_or(0, Map::len)})),
        "locked_by_another": held,
    }))
}

// -- the state as the tests compare it -------------------------------------------------------

fn export_one(st: &State) -> Value {
    let mut ids: Vec<&String> = st.geometry.keys().collect();
    ids.sort();
    let mut geometry = Map::new();
    for id in ids {
        let g = &st.geometry[id];
        geometry.insert(id.clone(), json!({"sha": crate::replay::paths_sha(&g.paths), "points": g.points, "made_with": g.made_with}));
    }
    let svg: Map<String, Value> = st.svg_files.iter().map(|(k, b)| (k.clone(), json!(hex(&pieces::hash(b))))).collect();
    let staged: Map<String, Value> = st.staged.iter().map(|(k, b)| (k.clone(), json!(hex(&pieces::hash(b))))).collect();
    json!({"project": st.to_python_json(), "geometry": geometry, "svg_files": svg, "staged": staged})
}

/// The document as the round trip and the kill loop compare it: the current state and both
/// stacks (Python-shaped project, each block's coordinates hashed as raw bits with its
/// `made_with`, uploads hashed), the asset table hashed, unreadable layers, and the given
/// resolved drawing per layer. Times and saves are left out: they differ between two saves
/// of the same state.
pub fn export_state(doc: &Document, resolved: Option<(&Drawing, &str)>) -> Result<Value, String> {
    let (undo, redo) = doc.stacks();
    let mut assets = Map::new();
    for (name, a) in &doc.assets {
        assets.insert(name.clone(), json!(hex(&a.hash()?)));
    }
    let resolved = resolved.map(|(d, exactness)| {
        json!({"exactness": exactness, "layers": d.layers.iter().map(|(id, p)| json!([id, crate::replay::paths_sha(p), p.iter().map(|x| x.points.len()).sum::<usize>()])).collect::<Vec<_>>()})
    });
    Ok(json!({
        "current": export_one(doc.state()),
        "undo": undo.into_iter().map(export_one).collect::<Vec<_>>(),
        "redo": redo.into_iter().map(export_one).collect::<Vec<_>>(),
        "assets": assets,
        "unreadable": doc.unreadable.iter().map(|(a, b)| json!([a, b])).collect::<Vec<_>>(),
        "resolved": resolved,
        "note": doc.file.note,
    }))
}

#[cfg(test)]
mod tests {
    use super::*;
    use axibridge_engine::Path as P;

    fn scratch(name: &str) -> PathBuf {
        let d = std::env::temp_dir().join(format!("axdoc-package-test-{name}-{}", pieces::random_name()));
        d
    }

    fn sample_doc() -> Document {
        let project = json!({
            "name": "t", "layers": [
                {"id": "aaaaaaaa", "name": "one", "source": {"type": "baked", "generator": "lissajous", "params": {"n": 3, "x": 3.0, "pts": [1, 2.5, -0.0]}}},
                {"id": "bbbbbbbb", "name": "two", "source": {"type": "baked"}, "unknown_field": {"kept": true}}
            ],
            "staging": [{"id": "g1", "snapshot": {"layers": [1, 2]}}, {"id": "g2", "snapshot": null}],
            "something_new": [1, 2, 3]
        });
        let mut st = State::from_python_json(&project).unwrap();
        st.geometry.insert("aaaaaaaa".into(), Block::made(vec![P { points: vec![(0.1, 0.2), (1.0, 3.0), (0.1, 0.2)], filled: true }], Some(json!({"engine": "python", "rev": 0}))));
        st.geometry.insert("bbbbbbbb".into(), Block::new(vec![P { points: vec![(5.0, 5.0)], filled: false }]));
        let mut doc = Document::new(st);
        doc.assets.insert("clip#0000.png".into(), Asset::held(Arc::new(vec![1, 2, 3])));
        doc
    }

    #[test]
    fn round_trip_keeps_state_stacks_and_drawing() {
        let mut doc = sample_doc();
        let patch: Obj = serde_json::from_value(json!({"name": "renamed"})).unwrap();
        doc.patch_layer("aaaaaaaa", &patch).unwrap();
        let patch: Obj = serde_json::from_value(json!({"visible": false})).unwrap();
        doc.patch_layer("bbbbbbbb", &patch).unwrap();
        doc.undo().unwrap();
        let drawing = Drawing { layers: vec![("aaaaaaaa".into(), Arc::new(vec![P { points: vec![(9.0, 9.5)], filled: false }]))] };
        let dir = scratch("rt");
        let before = export_state(&doc, Some((&drawing, "exact"))).unwrap();
        let rep = write(&dir, &doc, Some((&drawing, Exactness::Exact))).unwrap();
        assert!(rep.written > 0);
        let back = read(&dir).unwrap();
        let saved = back.last_resolved.clone().unwrap();
        let after = export_state(&back, Some((&saved.drawing, &saved.exactness))).unwrap();
        assert_eq!(before, after);
        assert_eq!(back.stacks().0.len(), 1);
        assert_eq!(back.stacks().1.len(), 1);
        // The second save of the same state writes only the versions index and its manifest
        // entry (`saves` grew) and passes verify.
        let rep2 = write(&dir, &back, Some((&saved.drawing, Exactness::Exact))).unwrap();
        assert!(rep2.written <= 1, "written {}", rep2.written);
        let v = verify(&dir).unwrap();
        assert!(v.problems.is_empty(), "{:?}", v.problems);
        assert_eq!(v.stray, 0);
        assert_eq!(read(&dir).unwrap().file.saves.len(), 2);
        fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn unknown_keys_survive_and_newer_formats_are_refused() {
        let doc = sample_doc();
        let dir = scratch("keys");
        write(&dir, &doc, None).unwrap();
        let p = dir.join("document.json");
        let mut v: Value = serde_json::from_str(&fs::read_to_string(&p).unwrap()).unwrap();
        v.as_object_mut().unwrap().insert("from_the_future".into(), json!({"x": 1}));
        fs::write(&p, pretty(&v)).unwrap();
        let back = read(&dir).unwrap();
        assert_eq!(back.file.extra.get("from_the_future"), Some(&json!({"x": 1})));
        write(&dir, &back, None).unwrap();
        let v2: Value = serde_json::from_str(&fs::read_to_string(&p).unwrap()).unwrap();
        assert_eq!(v2.get("from_the_future"), Some(&json!({"x": 1})));
        // The project's own unknown fields survive too.
        assert_eq!(v2["project"]["something_new"], json!([1, 2, 3]));
        assert_eq!(v2["project"]["layers"][1]["unknown_field"], json!({"kept": true}));
        // The snapshot went into a piece and comes back.
        assert!(v2["project"]["staging"][0]["snapshot"].is_null());
        assert_eq!(back.state().to_python_json()["staging"][0]["snapshot"], json!({"layers": [1, 2]}));
        let mut v3 = v2.clone();
        v3["format_version"] = json!(2);
        fs::write(&p, pretty(&v3)).unwrap();
        let e = read(&dir).err().unwrap();
        assert!(e.contains("format 2") && e.contains("newer"), "{e}");
        fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn verify_finds_damage_and_missing_pieces() {
        let doc = sample_doc();
        let dir = scratch("verify");
        write(&dir, &doc, None).unwrap();
        let v: Value = serde_json::from_str(&fs::read_to_string(dir.join("document.json")).unwrap()).unwrap();
        let h = parse_hex(v["geometry"]["aaaaaaaa"]["piece"].as_str().unwrap()).unwrap();
        let p = Store::new(&dir).path(&h, "geom");
        let mut bytes = fs::read(&p).unwrap();
        let n = bytes.len();
        bytes[n - 1] ^= 1;
        fs::write(&p, &bytes).unwrap();
        let r = verify(&dir).unwrap();
        assert!(r.problems.iter().any(|x| x.contains("damaged")), "{:?}", r.problems);
        assert!(read(&dir).err().unwrap().contains("damaged"));
        fs::remove_file(&p).unwrap();
        let r = verify(&dir).unwrap();
        assert!(r.problems.iter().any(|x| x.contains("missing")), "{:?}", r.problems);
        fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn pretty_keeps_number_arrays_on_one_line() {
        let s = pretty(&json!({"a": [1, 2.5, -3], "b": [[1, 2], [3, 4]], "c": [], "d": {}, "e": ["x", 1]}));
        assert!(s.contains("\"a\": [1, 2.5, -3]"));
        assert!(s.contains("    [1, 2],\n    [3, 4]\n"));
        assert!(s.contains("\"e\": [\n    \"x\",\n    1\n  ]"));
        let back: Value = serde_json::from_str(&s).unwrap();
        assert_eq!(back["a"][1], json!(2.5));
        assert_eq!(serde_json::to_string(&back["a"][0]).unwrap(), "1");
    }

    #[test]
    fn a_held_lock_opens_read_only() {
        let dir = scratch("lock");
        fs::create_dir_all(&dir).unwrap();
        let first = lock(&dir).unwrap();
        assert!(first.is_some());
        assert!(lock(&dir).unwrap().is_none());
        drop(first);
        assert!(lock(&dir).unwrap().is_some());
        write_window(&dir, &json!({"zoom": 2.0})).unwrap();
        assert_eq!(read_window(&dir), Some(json!({"zoom": 2.0})));
        fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn a_recovery_point_leaves_the_description_and_restores_exactly() {
        let mut doc = sample_doc();
        let dir = scratch("recovery");
        write(&dir, &doc, None).unwrap();
        let saved_text = fs::read(dir.join("document.json")).unwrap();
        let saved_id = content_id(&doc).unwrap();
        let patch: Obj = serde_json::from_value(json!({"name": "unkept"})).unwrap();
        doc.patch_layer("aaaaaaaa", &patch).unwrap();
        assert_ne!(content_id(&doc).unwrap(), saved_id);
        let info = write_recovery(&dir, &doc, Some(&saved_id)).unwrap();
        assert_eq!(fs::read(dir.join("document.json")).unwrap(), saved_text);
        assert_eq!(info.state, hex(&content_id(&doc).unwrap()));
        assert_eq!(recovery_info(&dir).unwrap().base.as_deref(), Some(hex(&saved_id).as_str()));
        let r = read_recovery(&dir).unwrap();
        let back = Document::restored(r.state, r.undo, r.redo);
        let mut back = back;
        back.assets = r.assets;
        assert_eq!(export_state(&back, None).unwrap(), export_state(&doc, None).unwrap());
        let v = verify(&dir).unwrap();
        assert!(v.problems.is_empty(), "{:?}", v.problems);
        remove_recovery(&dir).unwrap();
        assert!(recovery_info(&dir).is_none());
        fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn a_stale_drawing_is_rewritten_only_while_the_package_still_holds_that_state() {
        let mut doc = sample_doc();
        let dir = scratch("rewrite");
        let old = Drawing { layers: vec![("aaaaaaaa".into(), Arc::new(vec![P { points: vec![(1.0, 1.0)], filled: false }]))] };
        let rep = write_saved(&dir, &doc, Some(Resolved { drawing: &old, exactness: Exactness::Exact, current: false, held: vec![] })).unwrap();
        assert_eq!(read(&dir).unwrap().last_resolved.unwrap().stale, true);
        let new = Drawing { layers: vec![("aaaaaaaa".into(), Arc::new(vec![P { points: vec![(2.0, 2.0)], filled: false }]))] };
        rewrite_resolved(&dir, &rep.state, &doc, Resolved { drawing: &new, exactness: Exactness::Exact, current: true, held: vec![] }).unwrap();
        let back = read(&dir).unwrap().last_resolved.unwrap();
        assert!(!back.stale && !back.inputs.is_empty());
        assert_eq!(back.drawing.layers[0].1[0].points, vec![(2.0, 2.0)]);
        // Saved again with another state: a late rewrite for the first one is refused.
        let patch: Obj = serde_json::from_value(json!({"name": "again"})).unwrap();
        doc.patch_layer("aaaaaaaa", &patch).unwrap();
        write(&dir, &doc, None).unwrap();
        assert!(rewrite_resolved(&dir, &rep.state, &doc, Resolved { drawing: &new, exactness: Exactness::Exact, current: true, held: vec![] }).is_err());
        fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn content_id_follows_content_and_assets() {
        let mut doc = sample_doc();
        let a = content_id(&doc).unwrap();
        let patch: Obj = serde_json::from_value(json!({"name": "x"})).unwrap();
        doc.patch_layer("aaaaaaaa", &patch).unwrap();
        let b = content_id(&doc).unwrap();
        assert_ne!(a, b);
        doc.undo().unwrap();
        assert_eq!(content_id(&doc).unwrap(), a);
        doc.assets.insert("new.png".into(), Asset::held(Arc::new(vec![9])));
        assert_ne!(content_id(&doc).unwrap(), a);
        // The content id is the manifest a save writes.
        let dir = scratch("cid");
        let rep = write(&dir, &doc, None).unwrap();
        assert_eq!(rep.state, hex(&content_id(&doc).unwrap()));
        fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn time_stamp_shape() {
        let t = now_utc();
        assert_eq!(t.len(), 20);
        assert!(t.ends_with('Z') && &t[4..5] == "-" && &t[10..11] == "T");
    }
}
