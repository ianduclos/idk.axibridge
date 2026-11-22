//! Effects the Rust engine lacks, run through the Python door during a resolve
//! (DOCUMENT.md F3, "Effects"), and the door memo that lets a document resolve them again
//! without Python.
//!
//! The engine's compositor runs a stack step by step; a step whose effect is not in Rust goes
//! to [`foreign`]'s hook with the step's full `EffectContext` (layer id, translation, seed,
//! page, pen width), so the result is the one a Python resolve gives. Each result is kept in
//! the memo, keyed by the SHA-256 of (the input paths' content key, the effect id, the
//! canonical params, the context, the hashes of the assets the params name, the effect's REV).
//!
//! The memo is process-wide (its keys are content, so documents can share it). A save writes
//! the entries the last exact resolve used as `geom` pieces of the package, named from
//! `document.json`'s `door_memo` (`{key: piece}`, an additive key: the cleanup keeps every
//! piece `document.json` names). Opening a package registers those entries; they are read on
//! their first use. With no Python and no memo hit the hook answers
//! [`axibridge_engine::compose::WAITS`]: the compositor leaves that layer out of the resolve
//! and the document host keeps its last drawing for it.

use std::collections::{BTreeSet, HashMap, HashSet};
use std::path::{Path as FsPath, PathBuf};
use std::sync::{Arc, Mutex, OnceLock, PoisonError};

use axibridge_engine::compose::{ForeignEffects, WAITS};
use axibridge_engine::{EffectContext, Path};
use serde_json::{json, Value};

use crate::pieces::{self, Hash};

/// The REV recorded for a Python effect until modules declare `output_rev` (C2): the door's
/// `hello` reports 1 for every module today, and a key must not depend on whether Python is up.
const PYTHON_REV: u64 = 1;

#[derive(Default)]
struct Memo {
    entries: HashMap<String, Arc<Vec<Path>>>,
    /// Entries a package holds and nobody has read yet: key -> (package, piece).
    on_disk: HashMap<String, (PathBuf, Hash)>,
    /// Keys the resolve in progress used, and those the last exact resolve used (what a save
    /// writes).
    current: BTreeSet<String>,
    last_exact: BTreeSet<String>,
    /// Counts, for the tests and the report.
    hits: u64,
    misses: u64,
}

fn memo() -> &'static Mutex<Memo> {
    static M: OnceLock<Mutex<Memo>> = OnceLock::new();
    M.get_or_init(|| Mutex::new(Memo::default()))
}

fn lock() -> std::sync::MutexGuard<'static, Memo> {
    memo().lock().unwrap_or_else(PoisonError::into_inner)
}

/// The context as the door's `EffectContext(**ctx)` takes it.
pub fn ctx_json(ctx: &EffectContext) -> Value {
    json!({
        "layer_id": ctx.layer_id,
        "translation": [ctx.translation.0, ctx.translation.1],
        "seed": ctx.seed,
        "page": ctx.page.map(|p| json!([p.0, p.1, p.2, p.3])),
        "line_diameter_mm": ctx.line_diameter_mm,
    })
}

/// The asset names a step's params mention that the store holds.
fn named_assets(params: &Value, out: &mut BTreeSet<String>) {
    match params {
        Value::String(s) if !s.is_empty() => {
            let store = axibridge_engine::image::assets::store();
            if store.names().iter().any(|n| n == s) {
                out.insert(s.clone());
            }
        }
        Value::Array(a) => a.iter().for_each(|x| named_assets(x, out)),
        Value::Object(o) => o.values().for_each(|x| named_assets(x, out)),
        _ => {}
    }
}

fn key_of(effect: &str, params: &Value, paths: &[Path], ctx: &Value, assets: &[(String, Hash)]) -> String {
    let input = axibridge_engine::cache::hash_paths(paths);
    let mut text = format!("door-effect\n{:032x}\n{effect}\n{}\n{}\n{PYTHON_REV}\n", input.0, axibridge_engine::params::canonical_json(params), ctx);
    for (name, h) in assets {
        text.push_str(&format!("{name}={}\n", pieces::hex(h)));
    }
    pieces::hex(&pieces::hash(text.as_bytes()))
}

fn lookup(key: &str) -> Option<Arc<Vec<Path>>> {
    let m = lock();
    if let Some(p) = m.entries.get(key) {
        return Some(p.clone());
    }
    let (dir, h) = m.on_disk.get(key).cloned()?;
    drop(m);
    let bytes = pieces::Store::new(&dir).get(&h, "geom").ok()?;
    let paths = Arc::new(pieces::decode(&bytes).ok()?);
    let mut m = lock();
    m.on_disk.remove(key);
    m.entries.insert(key.to_string(), paths.clone());
    Some(paths)
}

/// The assets a step needs, as files the worker reads: an asset read from a file is that
/// file; held bytes are written once into a temporary folder named by their hash.
fn asset_files(names: &BTreeSet<String>) -> Result<(serde_json::Map<String, Value>, Vec<(String, Hash)>), String> {
    let store = axibridge_engine::image::assets::store();
    let mut files = serde_json::Map::new();
    let mut hashes = Vec::new();
    for name in names {
        let Some(bytes) = store.bytes(name)? else { continue };
        let h = pieces::hash(&bytes);
        let dir = std::env::temp_dir().join(format!("axibridge-door-assets-{}", std::process::id()));
        let path = dir.join(pieces::hex(&h));
        if !path.is_file() {
            std::fs::create_dir_all(&dir).map_err(|e| format!("{}: {e}", dir.display()))?;
            let tmp = path.with_extension("tmp");
            std::fs::write(&tmp, bytes.as_slice()).and_then(|_| std::fs::rename(&tmp, &path)).map_err(|e| format!("{}: {e}", path.display()))?;
        }
        files.insert(name.clone(), json!(path));
        hashes.push((name.clone(), h));
    }
    Ok((files, hashes))
}

/// One step through the memo, else the door.
fn apply(effect: &str, params: &Value, paths: &[Path], ctx: &EffectContext) -> Result<Vec<Path>, String> {
    let cj = ctx_json(ctx);
    let mut names = BTreeSet::new();
    named_assets(params, &mut names);
    let (files, hashes) = asset_files(&names)?;
    let key = key_of(effect, params, paths, &cj, &hashes);
    if let Some(p) = lookup(&key) {
        let mut m = lock();
        m.hits += 1;
        m.current.insert(key);
        return Ok((*p).clone());
    }
    match crate::door::apply(effect, params, &cj, paths, (!files.is_empty()).then_some(&files)) {
        Ok(out) => {
            let mut m = lock();
            m.misses += 1;
            m.entries.insert(key.clone(), Arc::new(out.clone()));
            m.current.insert(key);
            Ok(out)
        }
        Err(e) if crate::door::up() => Err(e),
        Err(e) => Err(format!("{WAITS}: {effect}: {e}")),
    }
}

/// The hook every document resolve installs (one per process).
pub fn foreign() -> ForeignEffects {
    static F: OnceLock<ForeignEffects> = OnceLock::new();
    F.get_or_init(|| ForeignEffects { apply: Arc::new(apply), waiting: Arc::new(Mutex::new(BTreeSet::new())) }).clone()
}

/// A resolve starts: what it uses is collected from here.
pub fn begin() {
    lock().current.clear();
}

/// A resolve ended; an exact one's keys are what the next save writes.
pub fn end(exact: bool) {
    let mut m = lock();
    if exact {
        m.last_exact = std::mem::take(&mut m.current);
    }
}

/// The layers the last resolve left out because a step waits for Python.
pub fn waiting() -> Vec<String> {
    foreign().waiting.lock().unwrap_or_else(PoisonError::into_inner).iter().cloned().collect()
}

/// The entries a save writes: those the last exact resolve used.
pub fn to_save() -> Vec<(String, Arc<Vec<Path>>)> {
    let keys: Vec<String> = lock().last_exact.iter().cloned().collect();
    keys.into_iter().filter_map(|k| lookup(&k).map(|p| (k, p))).collect()
}

/// A package's `door_memo` (`{key: piece}`): its entries become readable on their first use.
pub fn register(dir: &FsPath, v: Option<&Value>) {
    let Some(map) = v.and_then(Value::as_object) else { return };
    let mut m = lock();
    let have: HashSet<String> = m.entries.keys().cloned().collect();
    for (k, x) in map {
        if have.contains(k) {
            continue;
        }
        if let Some(h) = x.as_str().and_then(|s| crate::pieces::parse_hex(s).ok()) {
            m.on_disk.insert(k.clone(), (dir.to_path_buf(), h));
        }
    }
}

/// Hits and misses since the process started.
pub fn counts() -> (u64, u64) {
    let m = lock();
    (m.hits, m.misses)
}

/// Forgets every entry held in memory (a test's "new process").
pub fn forget() {
    let mut m = lock();
    m.entries.clear();
    m.on_disk.clear();
    m.current.clear();
    m.last_exact.clear();
}
