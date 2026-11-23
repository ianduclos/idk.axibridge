//! The module library (docs/MODULE-LIBRARY.md): named starting-settings presets and per-module preferences (star,
//! tags, rating, use count, last use), in the machine-level file `CONFIG_DIR/module-library/library.json` that the
//! Python app's `axibridge/module_library.py` owns too.
//!
//! **Two writers, one file.** Python's `ModuleLibraryStore` keeps nothing in memory: every operation re-reads the
//! file under its own (in-process) lock, changes one record, and replaces the file atomically (temporary file,
//! fsync, rename). This module does exactly the same from the other process: [`change`] re-reads the file, applies
//! one change to the freshly read records, validates what Python's Pydantic models would refuse (so a write from
//! here can never make the web app's library unreadable), and renames a temporary file of its own over the file. So
//! neither app overwrites the other's earlier change; the only loss possible is two changes landing within the same
//! few milliseconds (neither side holds a cross-process lock), and that loses one of the two changes, never the file.
//! A file this build cannot read is never written over.
//!
//! **Presets** keep a module's starting parameters (`portable_params`): unknown keys refused, the module's defaults
//! filled in, the module's declared preset exclusions and every image-asset field left out. Resolving one (to Use or
//! Apply it) merges the module's current defaults under the saved values, re-sanitizes them, and keeps the current
//! image inputs (`_preserve_asset_leaves`). Schemas, defaults and exclusions come from the compiled catalog
//! (`catalog.rs`, generated from the Python registry), so this works without Python.

use crate::catalog::catalog;
use crate::model::Obj;
use serde_json::{Map, Value, json};
use std::collections::HashSet;
use std::path::{Path as FsPath, PathBuf};

pub type Kind = &'static str;
pub const SOURCE: Kind = "source";
pub const EFFECT: Kind = "effect";

/// `CONFIG_DIR/module-library/library.json`.
pub fn file_in(config_dir: &FsPath) -> PathBuf {
    config_dir.join("module-library").join("library.json")
}

/// The library as read: presets and preferences as Python dumps them (`Preset`, `Preference`, JSON mode).
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Library {
    pub presets: Vec<Value>,
    pub preferences: Vec<Value>,
}

pub fn kind_of(s: &str) -> Result<Kind, String> {
    match s {
        "source" => Ok(SOURCE),
        "effect" => Ok(EFFECT),
        _ => Err(format!("kind: '{s}' is not 'source' or 'effect'")),
    }
}

fn s<'a>(v: &'a Value, k: &str) -> &'a str {
    v.get(k).and_then(Value::as_str).unwrap_or("")
}

/// The catalog entry of a module, or why there is none.
pub fn module(kind: Kind, id: &str) -> Result<&'static Value, String> {
    let c = catalog();
    let found = if kind == SOURCE { c.source(id) } else { c.effect(id) };
    found.ok_or_else(|| format!("unknown {} module: '{id}'", if kind == SOURCE { "source" } else { "effect" }))
}

/// Reads the library file. Missing: empty. Unreadable, not JSON or not Python's shape: an error, so it is never
/// written over.
pub fn read(path: &FsPath) -> Result<Library, String> {
    let text = match std::fs::read_to_string(path) {
        Ok(t) => t,
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(Library::default()),
        Err(e) => return Err(format!("{}: {e}", path.display())),
    };
    let v: Value = serde_json::from_str(&text).map_err(|e| format!("{}: {e}", path.display()))?;
    let list = |k: &str| -> Result<Vec<Value>, String> {
        match v.get(k) {
            None => Ok(Vec::new()),
            Some(Value::Array(a)) => Ok(a.clone()),
            Some(_) => Err(format!("{}: `{k}` is not a list", path.display())),
        }
    };
    if v.get("version").and_then(Value::as_i64).is_some_and(|n| n != 1) {
        return Err(format!("{}: a library version this build does not know", path.display()));
    }
    let lib = Library { presets: list("presets")?, preferences: list("preferences")? };
    for p in &lib.presets {
        check_preset(p).map_err(|e| format!("{}: {e}", path.display()))?;
    }
    for p in &lib.preferences {
        check_preference(p).map_err(|e| format!("{}: {e}", path.display()))?;
    }
    Ok(lib)
}

/// The file's text, as `LibraryFile.model_dump_json()` lays it out (compact, `version` first).
pub fn file_text(lib: &Library) -> String {
    let mut m = Map::new();
    m.insert("version".into(), json!(1));
    m.insert("presets".into(), Value::Array(lib.presets.clone()));
    m.insert("preferences".into(), Value::Array(lib.preferences.clone()));
    serde_json::to_string(&Value::Object(m)).unwrap_or_else(|_| "{\"version\":1,\"presets\":[],\"preferences\":[]}".into())
}

/// One change to the library.
#[derive(Clone, Debug)]
pub enum Change {
    /// A new preset (`ModuleLibraryStore.create`); `id` is minted by the caller (32 hex), so a retry is idempotent.
    CreatePreset { id: String, kind: Kind, module: String, name: String, params: Obj },
    /// `update(preset_id, name=?, params=?)`.
    UpdatePreset { id: String, name: Option<String>, params: Option<Obj> },
    DeletePreset { id: String },
    /// `preference(kind, module, starred=?, tags=?, rating=?)`: `rating: Some(None)` clears it.
    Preference { kind: Kind, module: String, starred: Option<bool>, tags: Option<Vec<String>>, rating: Option<Option<u8>> },
    /// `record_use(kind, module)`.
    RecordUse { kind: Kind, module: String },
}

/// Applies `change` to the library file at `path`: re-read, changed, validated, written atomically. Returns the
/// library as written and the record the change made (a preset or a preference; `null` for a delete).
pub fn change(path: &FsPath, change: &Change) -> Result<(Library, Value), String> {
    let mut lib = read(path)?;
    let made = applied(&mut lib, change, &now_iso())?;
    crate::ops::pens::write_atomic(path, file_text(&lib).as_bytes())?;
    Ok((lib, made))
}

/// `change` applied to `lib` in memory, at time `now`.
pub fn applied(lib: &mut Library, change: &Change, now: &str) -> Result<Value, String> {
    match change {
        Change::CreatePreset { id, kind, module: m, name, params } => {
            if let Some(existing) = lib.presets.iter().find(|p| s(p, "id") == id) {
                return Ok(existing.clone());
            }
            let params = portable_params(kind, m, params)?;
            let record = json!({ "id": id, "kind": kind, "module": m, "name": clean_name(name)?, "created_at": now, "updated_at": now, "params": params });
            check_preset(&record)?;
            lib.presets.push(record.clone());
            Ok(record)
        }
        Change::UpdatePreset { id, name, params } => {
            let at = lib.presets.iter().position(|p| s(p, "id") == id).ok_or("Preset not found")?;
            let mut record = lib.presets[at].clone();
            record["updated_at"] = json!(now);
            if let Some(name) = name {
                record["name"] = json!(clean_name(name)?);
            }
            if let Some(params) = params {
                let kind = kind_of(s(&record, "kind"))?;
                record["params"] = Value::Object(portable_params(kind, s(&record, "module"), params)?);
            }
            check_preset(&record)?;
            lib.presets[at] = record.clone();
            Ok(record)
        }
        Change::DeletePreset { id } => {
            let before = lib.presets.len();
            lib.presets.retain(|p| s(p, "id") != id);
            if lib.presets.len() == before {
                return Err("Preset not found".into());
            }
            Ok(Value::Null)
        }
        Change::Preference { kind, module: m, starred, tags, rating } => {
            module(kind, m)?;
            let mut item = preference_of(lib, kind, m);
            if let Some(v) = starred {
                item["starred"] = json!(v);
            }
            if let Some(t) = tags {
                item["tags"] = json!(clean_tags(t)?);
            }
            if let Some(r) = rating {
                item["rating"] = r.map_or(Value::Null, |r| json!(r));
            }
            check_preference(&item)?;
            put_preference(lib, item.clone());
            Ok(item)
        }
        Change::RecordUse { kind, module: m } => {
            module(kind, m)?;
            let mut item = preference_of(lib, kind, m);
            item["use_count"] = json!(item["use_count"].as_u64().unwrap_or(0) + 1);
            item["last_used_at"] = json!(now);
            put_preference(lib, item.clone());
            Ok(item)
        }
    }
}

/// A module's preference record, a fresh default one when it has none.
pub fn preference_of(lib: &Library, kind: &str, m: &str) -> Value {
    lib.preferences
        .iter()
        .find(|p| s(p, "kind") == kind && s(p, "module") == m)
        .cloned()
        .unwrap_or_else(|| json!({ "kind": kind, "module": m, "starred": false, "tags": [], "rating": null, "use_count": 0, "last_used_at": null }))
}

/// Python removes the old record and appends the new one (`data.preferences = [...]; append(item)`).
fn put_preference(lib: &mut Library, item: Value) {
    let (k, m) = (s(&item, "kind").to_owned(), s(&item, "module").to_owned());
    lib.preferences.retain(|p| !(s(p, "kind") == k && s(p, "module") == m));
    lib.preferences.push(item);
}

/// The presets of one module, in file order.
pub fn presets_for<'a>(lib: &'a Library, kind: &str, m: &str) -> Vec<&'a Value> {
    lib.presets.iter().filter(|p| s(p, "kind") == kind && s(p, "module") == m).collect()
}

/// Presets naming a module this build does not know (`ModuleLibraryStore.list`'s warnings).
pub fn warnings(lib: &Library) -> Vec<String> {
    let c = catalog();
    lib.presets
        .iter()
        .filter(|p| {
            let (k, m) = (s(p, "kind"), s(p, "module"));
            if k == "source" { c.source(m).is_none() } else { c.effect(m).is_none() }
        })
        .map(|p| format!("Preset {} references missing {} module {}", s(p, "id"), s(p, "kind"), s(p, "module")))
        .collect()
}

// -- validation, as Python's models -----------------------------------------------------------------------------

fn clean_name(name: &str) -> Result<String, String> {
    let name = name.trim();
    if name.is_empty() {
        return Err("Give this preset a name".into());
    }
    if name.chars().count() > 200 {
        return Err("A preset name has at most 200 characters".into());
    }
    Ok(name.to_owned())
}

/// `Preference.clean_tags`: trimmed, empty ones dropped, case-folded duplicates dropped, at most 60 characters each,
/// at most 32.
pub fn clean_tags(values: &[String]) -> Result<Vec<String>, String> {
    let mut out: Vec<String> = Vec::new();
    let mut seen = HashSet::new();
    for raw in values {
        let v = raw.trim();
        if v.chars().count() > 60 {
            return Err("Tags must be 60 characters or fewer".into());
        }
        if !v.is_empty() && seen.insert(v.to_lowercase()) {
            out.push(v.to_owned());
        }
    }
    if out.len() > 32 {
        return Err("At most 32 tags".into());
    }
    Ok(out)
}

pub fn is_hex32(id: &str) -> bool {
    id.len() == 32 && id.chars().all(|c| matches!(c, '0'..='9' | 'a'..='f'))
}

fn check_preset(p: &Value) -> Result<(), String> {
    let m = p.as_object().ok_or("a preset is not an object")?;
    let allowed = ["id", "kind", "module", "name", "created_at", "updated_at", "params"];
    if let Some(extra) = m.keys().find(|k| !allowed.contains(&k.as_str())) {
        return Err(format!("a preset has an unknown field `{extra}`"));
    }
    if !is_hex32(s(p, "id")) {
        return Err("a preset id is not 32 hex characters".into());
    }
    kind_of(s(p, "kind"))?;
    if s(p, "module").is_empty() || !p["params"].is_object() || s(p, "created_at").is_empty() || s(p, "updated_at").is_empty() {
        return Err(format!("preset {} is incomplete", s(p, "id")));
    }
    clean_name(s(p, "name")).map(|_| ())
}

fn check_preference(p: &Value) -> Result<(), String> {
    let m = p.as_object().ok_or("a preference is not an object")?;
    let allowed = ["kind", "module", "starred", "tags", "rating", "use_count", "last_used_at"];
    if let Some(extra) = m.keys().find(|k| !allowed.contains(&k.as_str())) {
        return Err(format!("a preference has an unknown field `{extra}`"));
    }
    kind_of(s(p, "kind"))?;
    if let Some(r) = p.get("rating").filter(|r| !r.is_null()) {
        if !r.as_i64().is_some_and(|r| (1..=5).contains(&r)) {
            return Err("a rating is 1 to 5".into());
        }
    }
    if p.get("use_count").is_some_and(|n| n.as_u64().is_none()) {
        return Err("use_count is a count".into());
    }
    if let Some(tags) = p.get("tags") {
        let tags: Vec<String> = tags.as_array().ok_or("tags is a list")?.iter().map(|t| t.as_str().unwrap_or("").to_owned()).collect();
        if tags.len() > 32 || tags.iter().any(|t| t.chars().count() > 60) {
            return Err("too many or too long tags".into());
        }
    }
    Ok(())
}

// -- params: what a preset keeps, and what applying one gives -------------------------------------------------------

fn schema_of(entry: &Value) -> &Value {
    entry.get("schema").unwrap_or(&Value::Null)
}

fn defs(schema: &Value) -> &Value {
    schema.get("$defs").unwrap_or(&Value::Null)
}

fn deref<'a>(schema: &'a Value, node: &'a Value) -> Option<(&'a Value, String)> {
    let r = node.get("$ref")?.as_str()?;
    let key = r.strip_prefix("#/$defs/")?;
    Some((defs(schema).get(key).unwrap_or(&Value::Null), key.to_owned()))
}

fn contains_asset(schema: &Value, node: &Value, seen: &HashSet<String>) -> bool {
    match node {
        Value::Array(a) => a.iter().any(|n| contains_asset(schema, n, seen)),
        Value::Object(m) => {
            if m.get("format").and_then(Value::as_str) == Some("asset") {
                return true;
            }
            if let Some((target, key)) = deref(schema, node) {
                if seen.contains(&key) {
                    return false;
                }
                let mut more = seen.clone();
                more.insert(key);
                return contains_asset(schema, target, &more);
            }
            m.values().any(|n| contains_asset(schema, n, seen))
        }
        _ => false,
    }
}

/// `_asset_fields`: the top-level fields that carry an image asset somewhere below them.
pub fn asset_fields(schema: &Value) -> HashSet<String> {
    let none = HashSet::new();
    schema
        .get("properties")
        .and_then(Value::as_object)
        .map(|props| props.iter().filter(|(_, n)| contains_asset(schema, n, &none)).map(|(k, _)| k.clone()).collect())
        .unwrap_or_default()
}

fn unknown_error(keys: Vec<&String>, path: &str) -> String {
    let mut keys = keys;
    keys.sort();
    let names: Vec<String> = keys.iter().map(|k| format!("{path}{k}")).collect();
    format!("Unknown saved parameter(s): {}", names.join(", "))
}

/// One step of `_validate_keys`'s walk.
fn walk_keys(schema: &Value, node: &Value, value: &Value, path: &str, seen: &HashSet<String>) -> Result<(), String> {
    if !node.is_object() {
        return Ok(());
    }
    if let Some((target, key)) = deref(schema, node) {
        if !seen.contains(&key) {
            let mut more = seen.clone();
            more.insert(key);
            walk_keys(schema, target, value, path, &more)?;
        }
        return Ok(());
    }
    if let Some(branches) = node.get("anyOf").or_else(|| node.get("oneOf")).and_then(Value::as_array) {
        if let Some(v) = value.as_object() {
            let mut candidates = Vec::new();
            let mut allowed: HashSet<String> = HashSet::new();
            let mut any_object = false;
            for b in branches {
                let resolved = deref(schema, b).map(|(t, _)| t).unwrap_or(b);
                if let Some(props) = resolved.get("properties").and_then(Value::as_object).filter(|p| !p.is_empty()) {
                    any_object = true;
                    allowed.extend(props.keys().cloned());
                    if v.keys().all(|k| props.contains_key(k)) {
                        candidates.push(b);
                    }
                }
            }
            if let Some(first) = candidates.first() {
                walk_keys(schema, first, value, path, seen)?;
            } else if any_object {
                return Err(unknown_error(v.keys().filter(|k| !allowed.contains(*k)).collect(), path));
            }
        }
        return Ok(());
    }
    if let (Some(v), Some(props)) = (value.as_object(), node.get("properties").and_then(Value::as_object)) {
        let unknown: Vec<&String> = v.keys().filter(|k| !props.contains_key(*k)).collect();
        if !unknown.is_empty() {
            return Err(unknown_error(unknown, path));
        }
        for (field, child) in props.iter() {
            if let Some(cv) = v.get(field) {
                walk_keys(schema, child, cv, &format!("{path}{field}."), seen)?;
            }
        }
    }
    if let (Some(items), Some(list)) = (node.get("items").filter(|i| i.is_object()), value.as_array()) {
        for (i, item) in list.iter().enumerate() {
            walk_keys(schema, items, item, &format!("{path}{i}."), seen)?;
        }
    }
    Ok(())
}

/// An integer where the schema says "number" becomes a float, as Pydantic's `model_dump` gives it (top level).
fn coerce_numbers(schema: &Value, params: &mut Obj) {
    let Some(props) = schema.get("properties").and_then(Value::as_object) else { return };
    let typed = |x: &Value, t: &str| x.get("type").and_then(Value::as_str) == Some(t);
    for (field, node) in props.iter() {
        let number = typed(node, "number")
            || node.get("anyOf").and_then(Value::as_array).is_some_and(|b| b.iter().any(|x| typed(x, "number")) && !b.iter().any(|x| typed(x, "integer")));
        if !number {
            continue;
        }
        if let Some(v) = params.get_mut(field) {
            if v.is_i64() || v.is_u64() {
                let f = v.as_f64().unwrap_or(0.0);
                *v = json!(f);
            }
        }
    }
}

/// `portable_params(kind, module, params)`: unknown keys refused, the module's defaults under the given values,
/// preset exclusions and image-asset fields left out.
pub fn portable_params(kind: Kind, m: &str, params: &Obj) -> Result<Obj, String> {
    let entry = module(kind, m)?;
    let schema = schema_of(entry);
    walk_keys(schema, schema, &Value::Object(params.clone()), "", &HashSet::new())?;
    let mut full = entry.get("defaults").and_then(Value::as_object).cloned().unwrap_or_default();
    for (k, v) in params {
        full.insert(k.clone(), v.clone());
    }
    coerce_numbers(schema, &mut full);
    let mut excluded = asset_fields(schema);
    if let Some(list) = entry.get("preset_exclusions").and_then(Value::as_array) {
        excluded.extend(list.iter().filter_map(Value::as_str).map(str::to_owned));
    }
    full.retain(|k, _| !excluded.contains(k));
    Ok(full)
}

/// `ModuleLibraryStore.resolve`: the module's defaults, the preset's saved values over them (re-sanitized), the
/// current image inputs kept. `preset` `None` is "Defaults".
pub fn resolve(kind: Kind, m: &str, preset: Option<&Value>, current: &Obj) -> Result<Obj, String> {
    let entry = module(kind, m)?;
    let mut merged = entry.get("defaults").and_then(Value::as_object).cloned().unwrap_or_default();
    if let Some(p) = preset {
        if s(p, "kind") != kind || s(p, "module") != m {
            return Err("Preset belongs to a different module".into());
        }
        let saved = p.get("params").and_then(Value::as_object).cloned().unwrap_or_default();
        for (k, v) in portable_params(kind, m, &saved)? {
            merged.insert(k, v);
        }
    }
    let schema = schema_of(entry);
    let kept = keep_assets(schema, schema, Some(&Value::Object(current.clone())), Value::Object(merged), &HashSet::new()).0;
    let mut out = kept.as_object().cloned().unwrap_or_default();
    coerce_numbers(schema, &mut out);
    Ok(out)
}

/// `_preserve_asset_leaves`: every asset leaf of `new` takes the current (`old`) value where there is one. The
/// flag says whether anything was taken (Python's `candidate is not new`).
fn keep_assets(schema: &Value, node: &Value, old: Option<&Value>, new: Value, seen: &HashSet<String>) -> (Value, bool) {
    if !node.is_object() {
        return (new, false);
    }
    if node.get("format").and_then(Value::as_str) == Some("asset") {
        return match old {
            Some(o) => (o.clone(), true),
            None => (new, false),
        };
    }
    if let Some((t, key)) = deref(schema, node) {
        if seen.contains(&key) {
            return (new, false);
        }
        let mut more = seen.clone();
        more.insert(key);
        return keep_assets(schema, t, old, new, &more);
    }
    let branches: Vec<&Value> = ["anyOf", "oneOf"].iter().filter_map(|k| node.get(*k).and_then(Value::as_array)).flatten().collect();
    for b in branches {
        let (candidate, taken) = keep_assets(schema, b, old, new.clone(), seen);
        if taken {
            return (candidate, true);
        }
    }
    if let (Some(props), Value::Object(mut result)) = (node.get("properties").and_then(Value::as_object), new.clone()) {
        let old_map = old.and_then(Value::as_object);
        let mut taken = false;
        for (field, child) in props.iter() {
            if let Some(v) = result.get(field).cloned() {
                let (nv, t) = keep_assets(schema, child, old_map.and_then(|o| o.get(field)), v, seen);
                taken |= t;
                result.insert(field.clone(), nv);
            }
        }
        return (Value::Object(result), taken);
    }
    if let (Some(items), Value::Array(list), Some(Value::Array(olds))) = (node.get("items").filter(|i| i.is_object()), new.clone(), old) {
        let mut taken = false;
        let mut out = Vec::with_capacity(list.len());
        for (i, v) in list.into_iter().enumerate() {
            let (nv, t) = keep_assets(schema, items, olds.get(i), v, seen);
            taken |= t;
            out.push(nv);
        }
        return (Value::Array(out), taken);
    }
    (new, false)
}

// -- time and ids ------------------------------------------------------------------------------------------------

/// Now in UTC as Pydantic writes an aware datetime: `2026-11-22T10:04:05.123456Z`.
pub fn now_iso() -> String {
    let d = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap_or_default();
    iso_of(d.as_secs() as i64, d.subsec_micros())
}

pub fn iso_of(secs: i64, micros: u32) -> String {
    let days = secs.div_euclid(86_400);
    let rest = secs.rem_euclid(86_400);
    // Howard Hinnant's civil_from_days.
    let z = days + 719_468;
    let era = z.div_euclid(146_097);
    let doe = z - era * 146_097;
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
    let y = yoe + era * 400;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let day = doy - (153 * mp + 2) / 5 + 1;
    let month = if mp < 10 { mp + 3 } else { mp - 9 };
    let year = if month <= 2 { y + 1 } else { y };
    format!("{year:04}-{month:02}-{day:02}T{:02}:{:02}:{:02}.{micros:06}Z", rest / 3600, rest % 3600 / 60, rest % 60)
}

/// A fresh preset or gallery id: 32 lowercase hex characters (`uuid4().hex`'s shape).
pub fn new_id32() -> String {
    (0..4).map(|_| crate::ops::random_id()).collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    fn temp(name: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!("axdoc-lib-{name}-{}-{}", std::process::id(), crate::ops::random_id()));
        std::fs::create_dir_all(&dir).unwrap();
        file_in(&dir)
    }

    #[test]
    fn time_is_pydantic_shaped() {
        assert_eq!(iso_of(0, 0), "1970-01-01T00:00:00.000000Z");
        assert_eq!(iso_of(1_795_000_000, 42), "2026-11-18T11:06:40.000042Z");
        assert!(is_hex32(&new_id32()));
    }

    #[test]
    fn a_preset_keeps_starting_values_only() {
        // pen: `subpaths` is a preset exclusion; the defaults are filled in.
        let mut params = Obj::new();
        params.insert("subpaths".into(), json!([{ "anchors": [] }]));
        params.insert("flatten_tol".into(), json!(0.2));
        let kept = portable_params(SOURCE, "pen", &params).unwrap();
        assert!(!kept.contains_key("subpaths"));
        assert_eq!(kept["flatten_tol"], json!(0.2));
        // An unknown key is refused.
        params.insert("nope".into(), json!(1));
        assert!(portable_params(SOURCE, "pen", &params).unwrap_err().contains("nope"));
        // An image generator's asset field is left out, and kept from the current params on resolve.
        let entry = module(SOURCE, "dots").unwrap();
        let assets = asset_fields(schema_of(entry));
        assert!(!assets.is_empty(), "dots has an image field");
        let field = assets.iter().next().unwrap().clone();
        let mut current = Obj::new();
        current.insert(field.clone(), json!("photo.png"));
        let kept = portable_params(SOURCE, "dots", &current).unwrap();
        assert!(!kept.contains_key(&field));
        let preset = json!({ "id": new_id32(), "kind": "source", "module": "dots", "name": "x", "created_at": "a", "updated_at": "a", "params": kept });
        let resolved = resolve(SOURCE, "dots", Some(&preset), &current).unwrap();
        assert_eq!(resolved[&field], json!("photo.png"));
        assert!(resolve(SOURCE, "pen", Some(&preset), &current).unwrap_err().contains("different module"));
    }

    #[test]
    fn the_file_is_reread_before_each_change_and_python_shaped() {
        let path = temp("merge");
        let mut params = Obj::new();
        params.insert("flatten_tol".into(), json!(0.3));
        let id = new_id32();
        let (_, made) = change(&path, &Change::CreatePreset { id: id.clone(), kind: SOURCE, module: "pen".into(), name: "  fine ".into(), params }).unwrap();
        assert_eq!(made["name"], json!("fine"));
        // The Python app adds a preference behind this app's back: the next change here keeps it.
        let mut lib = read(&path).unwrap();
        lib.preferences.push(json!({ "kind": "effect", "module": "jitter", "starred": true, "tags": ["a"], "rating": 4, "use_count": 2, "last_used_at": null }));
        std::fs::write(&path, file_text(&lib)).unwrap();
        let tags = vec!["Ink".to_owned(), "ink ".to_owned(), String::new()];
        change(&path, &Change::Preference { kind: SOURCE, module: "pen".into(), starred: Some(true), tags: Some(tags), rating: Some(Some(5)) }).unwrap();
        change(&path, &Change::RecordUse { kind: SOURCE, module: "pen".into() }).unwrap();
        let (lib, _) = change(&path, &Change::RecordUse { kind: SOURCE, module: "pen".into() }).unwrap();
        assert_eq!(lib.preferences.len(), 2);
        let pen = preference_of(&lib, "source", "pen");
        assert_eq!(pen["tags"], json!(["Ink"]));
        assert_eq!(pen["use_count"], json!(2));
        assert_eq!(pen["rating"], json!(5));
        assert_eq!(preference_of(&lib, "effect", "jitter")["rating"], json!(4));
        // Rename, clear the rating, delete.
        change(&path, &Change::UpdatePreset { id: id.clone(), name: Some("finer".into()), params: None }).unwrap();
        change(&path, &Change::Preference { kind: SOURCE, module: "pen".into(), starred: None, tags: None, rating: Some(None) }).unwrap();
        let lib = read(&path).unwrap();
        assert_eq!(lib.presets[0]["name"], json!("finer"));
        assert_eq!(preference_of(&lib, "source", "pen")["rating"], Value::Null);
        assert!(change(&path, &Change::UpdatePreset { id: id.clone(), name: Some("   ".into()), params: None }).is_err());
        change(&path, &Change::DeletePreset { id: id.clone() }).unwrap();
        assert!(change(&path, &Change::DeletePreset { id }).is_err());
        // An unknown module and a bad rating write nothing; an unreadable file is never written over.
        assert!(change(&path, &Change::RecordUse { kind: SOURCE, module: "no-such".into() }).is_err());
        assert!(change(&path, &Change::Preference { kind: SOURCE, module: "pen".into(), starred: None, tags: None, rating: Some(Some(9)) }).is_err());
        std::fs::write(&path, "{ not json").unwrap();
        assert!(change(&path, &Change::RecordUse { kind: SOURCE, module: "pen".into() }).is_err());
        assert_eq!(std::fs::read_to_string(&path).unwrap(), "{ not json");
        let names: Vec<String> = std::fs::read_dir(path.parent().unwrap()).unwrap().map(|e| e.unwrap().file_name().to_string_lossy().into_owned()).collect();
        assert_eq!(names, ["library.json"]);
    }
}
