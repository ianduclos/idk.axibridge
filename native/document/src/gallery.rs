//! The local line-asset gallery (docs/ASSET-GALLERY.md): finished line shapes kept across projects, one JSON record
//! per asset in the machine-level folder `CONFIG_DIR/gallery/<id>.json` that the Python app's `axibridge/gallery.py`
//! owns too.
//!
//! **Two writers, one folder.** Each asset is its own file, written whole by a temporary file and a rename (as
//! Python's `GalleryStore._write` does), and Python's listing re-reads any file whose size or time changed. So the
//! two apps never overwrite each other's assets: a new asset is a new file; a metadata edit re-reads that one file
//! just before, changes only name, tags and note, and replaces it; the only overlap left is both apps editing the
//! same asset's metadata within the same moment, where the later write wins (as two tabs of the web app would).
//! Records are validated as `GalleryRecord` would before they are written, so a write from here can never make the
//! web app skip an asset.
//!
//! The document side ([`Document::gallery_capture`], [`Document::insert_gallery_asset`]) ports `Session`'s
//! `gallery_capture`, `gallery_asset_placement` and `insert_gallery_asset`: a capture is the layer through its own
//! transform and effects, before regions and occlusion; an insert is an independent baked layer, translated so the
//! asset's bounds centre on the paper guide, one undo step.
//!
//! A child module of `ops`, so it reaches the document's state and history as the other operations do.

use super::{Applied, Document};
use crate::model::{Block, Obj, complete_layer};
use axibridge_engine::Path;
use serde_json::{Map, Value, json};
use std::collections::{BTreeMap, HashMap};
use std::path::{Path as FsPath, PathBuf};
use std::sync::Arc;

/// `CONFIG_DIR/gallery`.
pub fn dir_in(config_dir: &FsPath) -> PathBuf {
    config_dir.join("gallery")
}

fn s<'a>(v: &'a Value, k: &str) -> &'a str {
    v.get(k).and_then(Value::as_str).unwrap_or("")
}

/// `gallery.bounds`: (x0, y0, x1, y1) of every point; refused without a drawable line or with a non-finite point.
pub fn bounds(paths: &[Path]) -> Result<(f64, f64, f64, f64), String> {
    let (mut x0, mut y0, mut x1, mut y1) = (f64::INFINITY, f64::INFINITY, f64::NEG_INFINITY, f64::NEG_INFINITY);
    let mut drawable = false;
    for p in paths {
        drawable |= p.points.len() >= 2;
        for &(x, y) in &p.points {
            if !x.is_finite() || !y.is_finite() {
                return Err("The drawing contains non-finite coordinates".into());
            }
            x0 = x0.min(x);
            y0 = y0.min(y);
            x1 = x1.max(x);
            y1 = y1.max(y);
        }
    }
    if !drawable {
        return Err("There are no lines to save".into());
    }
    Ok((x0, y0, x1, y1))
}

/// "shape" when every path is closed and filled, "line" when none is, else "mixed".
pub fn geometry_type(paths: &[Path]) -> &'static str {
    let shapes = paths.iter().filter(|p| p.filled && p.is_closed()).count();
    if shapes == paths.len() {
        "shape"
    } else if shapes > 0 {
        "mixed"
    } else {
        "line"
    }
}

/// Paths as `Path.model_dump(mode="json")`: `{"points": [[x, y], ...], "filled": bool}`.
pub fn paths_to_json(paths: &[Path]) -> Value {
    let one = |p: &Path| json!({ "points": p.points.iter().map(|&(x, y)| json!([x, y])).collect::<Vec<_>>(), "filled": p.filled });
    Value::Array(paths.iter().map(one).collect())
}

fn point_of(q: &Value) -> Result<(f64, f64), String> {
    let pair = q.as_array().filter(|a| a.len() == 2).ok_or("a point is not [x, y]")?;
    let num = |v: &Value| v.as_f64().ok_or_else(|| "a coordinate is not a number".to_owned());
    Ok((num(&pair[0])?, num(&pair[1])?))
}

pub fn paths_from_json(v: &Value) -> Result<Vec<Path>, String> {
    let list = v.as_array().ok_or("paths: a list")?;
    let mut out = Vec::with_capacity(list.len());
    for p in list {
        let pts = p.get("points").and_then(Value::as_array).ok_or("a path without points")?;
        let points = pts.iter().map(point_of).collect::<Result<Vec<_>, String>>()?;
        if points.is_empty() {
            return Err("a path has no points".into());
        }
        out.push(Path::new(points, p.get("filled").and_then(Value::as_bool).unwrap_or(false)));
    }
    Ok(out)
}

/// The translation that centres `paths` on the guide (`gallery_asset_placement`), in Python's operation order.
pub fn placement(guide: &Value, paths: &[Path]) -> Result<(f64, f64), String> {
    let (x0, y0, x1, y1) = bounds(paths)?;
    let g = |k: &str| guide.get(k).and_then(Value::as_f64).unwrap_or(0.0);
    Ok((g("x") + g("width") / 2.0 - (x0 + x1) / 2.0, g("y") + g("height") / 2.0 - (y0 + y1) / 2.0))
}

/// At most about `budget` points of `paths` for a picture (`gallery.thumbnail`'s sampling): every `stride`th point,
/// the last always kept, a closed path never thinned below a triangle. Display only: stored paths never change.
pub fn sampled(paths: &[Path], budget: usize) -> Vec<Vec<(f64, f64)>> {
    let total: usize = paths.iter().map(|p| p.points.len()).sum();
    let stride = total.div_ceil(budget.max(1)).max(1);
    let mut out = Vec::new();
    for p in paths.iter().filter(|p| p.points.len() >= 2) {
        let step = if p.is_closed() { stride.min(((p.points.len() - 1) / 3).max(1)) } else { stride };
        let mut line: Vec<(f64, f64)> = p.points.iter().step_by(step).copied().collect();
        if line.last() != p.points.last() {
            line.push(p.points[p.points.len() - 1]);
        }
        out.push(line);
    }
    out
}

/// A record's metadata (`GalleryRecord.metadata()`): every field but `paths`, plus `width_mm`, `height_mm` and
/// `geometry_type`.
pub fn metadata(record: &Value, paths: &[Path]) -> Result<Value, String> {
    let (x0, y0, x1, y1) = bounds(paths)?;
    let mut m = record.as_object().cloned().unwrap_or_default();
    m.remove("paths");
    m.insert("width_mm".into(), json!(x1 - x0));
    m.insert("height_mm".into(), json!(y1 - y0));
    m.insert("geometry_type".into(), json!(geometry_type(paths)));
    Ok(Value::Object(m))
}

/// `GalleryMetadata`'s rules: a name of 1 to 200 characters after trimming, at most 32 tags (trimmed, case-folded
/// duplicates and empty ones dropped, each at most 60), a note of at most 4000.
pub fn clean_metadata(name: &str, tags: &[String], note: &str) -> Result<(String, Vec<String>, String), String> {
    let name = name.trim();
    if name.is_empty() {
        return Err("Give this asset a name".into());
    }
    if name.chars().count() > 200 {
        return Err("An asset name has at most 200 characters".into());
    }
    if note.chars().count() > 4000 {
        return Err("A note has at most 4000 characters".into());
    }
    Ok((name.to_owned(), crate::library::clean_tags(tags)?, note.to_owned()))
}

/// A new record as `GalleryRecord(...).model_dump_json()` lays it out.
pub fn new_record(id: &str, name: &str, tags: &[String], note: &str, origin: &Value, paths: &[Path], created_at: &str) -> Result<Value, String> {
    if !crate::library::is_hex32(id) {
        return Err("an asset id is 32 hex characters".into());
    }
    let (name, tags, note) = clean_metadata(name, tags, note)?;
    bounds(paths)?;
    let kind = s(origin, "kind");
    if kind != "generator" && kind != "layer" {
        return Err("origin.kind is 'generator' or 'layer'".into());
    }
    let mut o = Map::new();
    o.insert("kind".into(), json!(kind));
    o.insert("module".into(), origin.get("module").cloned().unwrap_or(Value::Null));
    o.insert("label".into(), json!(s(origin, "label")));
    let mut m = Map::new();
    m.insert("name".into(), json!(name));
    m.insert("tags".into(), json!(tags));
    m.insert("note".into(), json!(note));
    m.insert("version".into(), json!(1));
    m.insert("id".into(), json!(id));
    m.insert("created_at".into(), json!(created_at));
    m.insert("origin".into(), Value::Object(o));
    m.insert("paths".into(), paths_to_json(paths));
    Ok(Value::Object(m))
}

fn file_of(dir: &FsPath, id: &str) -> Result<PathBuf, String> {
    if !crate::library::is_hex32(id) {
        return Err("Asset not found".into());
    }
    Ok(dir.join(format!("{id}.json")))
}

/// One record and its paths, read and checked (`GalleryStore._read`).
pub fn read(dir: &FsPath, id: &str) -> Result<(Value, Vec<Path>), String> {
    let path = file_of(dir, id)?;
    let text = match std::fs::read_to_string(&path) {
        Ok(t) => t,
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Err("Asset not found".into()),
        Err(e) => return Err(format!("{}: {e}", path.display())),
    };
    let record: Value = serde_json::from_str(&text).map_err(|e| format!("{}: {e}", path.display()))?;
    if s(&record, "id") != id {
        return Err("Asset identifier does not match its file".into());
    }
    let paths = paths_from_json(record.get("paths").unwrap_or(&Value::Null))?;
    bounds(&paths)?;
    Ok((record, paths))
}

/// Writes a record whole: a temporary file of this process's own beside it, flushed, renamed over it.
pub fn write(dir: &FsPath, record: &Value) -> Result<(), String> {
    let path = file_of(dir, s(record, "id"))?;
    let text = serde_json::to_string(record).map_err(|e| e.to_string())?;
    crate::ops::pens::write_atomic(&path, text.as_bytes())
}

/// Saves a new asset. The id is the capture's, so saving the same capture twice keeps the first (idempotent, as
/// Python's `save`).
pub fn save(dir: &FsPath, record: &Value) -> Result<Value, String> {
    let id = s(record, "id").to_owned();
    if file_of(dir, &id)?.exists() {
        let (old, paths) = read(dir, &id)?;
        return metadata(&old, &paths);
    }
    let paths = paths_from_json(record.get("paths").unwrap_or(&Value::Null))?;
    write(dir, record)?;
    metadata(record, &paths)
}

/// Name, tags and note of an asset changed: the file re-read just before (`GalleryStore.update`).
pub fn update(dir: &FsPath, id: &str, name: &str, tags: &[String], note: &str) -> Result<Value, String> {
    let (mut record, paths) = read(dir, id)?;
    let (name, tags, note) = clean_metadata(name, tags, note)?;
    record["name"] = json!(name);
    record["tags"] = json!(tags);
    record["note"] = json!(note);
    write(dir, &record)?;
    metadata(&record, &paths)
}

pub fn delete(dir: &FsPath, id: &str) -> Result<(), String> {
    read(dir, id)?;
    std::fs::remove_file(file_of(dir, id)?).map_err(|e| e.to_string())
}

/// The gallery's listing, newest first, with every asset's metadata; the files are re-read only when their size or
/// time changed (the index holds metadata and a few hundred points per asset for its picture, never full geometry).
#[derive(Default)]
pub struct Index {
    entries: BTreeMap<String, ((std::time::SystemTime, u64), Entry)>,
    pub warnings: Vec<String>,
}

/// One listed asset.
#[derive(Clone)]
pub struct Entry {
    pub meta: Value,
    /// About 600 points of it, for its tile.
    pub picture: Arc<Vec<Vec<(f64, f64)>>>,
}

impl Entry {
    pub fn id(&self) -> &str {
        s(&self.meta, "id")
    }
    pub fn name(&self) -> &str {
        s(&self.meta, "name")
    }
    pub fn tags(&self) -> Vec<String> {
        let list = self.meta.get("tags").and_then(Value::as_array);
        list.map(|t| t.iter().filter_map(Value::as_str).map(str::to_owned).collect()).unwrap_or_default()
    }
    pub fn created(&self) -> &str {
        s(&self.meta, "created_at")
    }
    /// Words search looks in: name, note, tags, origin label and module.
    pub fn haystack(&self) -> String {
        let o = &self.meta["origin"];
        let words = [self.name(), s(&self.meta, "note"), &self.tags().join(" "), s(o, "label"), s(o, "module")].join(" ");
        words.to_lowercase()
    }
}

impl Index {
    /// Re-reads the folder: new and changed files read, removed ones dropped. Returns whether anything changed.
    pub fn refresh(&mut self, dir: &FsPath) -> bool {
        let mut seen = std::collections::HashSet::new();
        let mut changed = false;
        let mut warnings = Vec::new();
        for e in std::fs::read_dir(dir).into_iter().flatten().flatten() {
            let file = e.file_name().to_string_lossy().into_owned();
            let Some(id) = file.strip_suffix(".json").filter(|_| !file.starts_with('.')) else { continue };
            seen.insert(id.to_owned());
            let Ok(md) = e.metadata() else { continue };
            let stamp = (md.modified().unwrap_or(std::time::UNIX_EPOCH), md.len());
            if self.entries.get(id).is_some_and(|(st, _)| *st == stamp) {
                continue;
            }
            let read_one = read(dir, id).and_then(|(r, p)| Ok((metadata(&r, &p)?, sampled(&p, 600))));
            match read_one {
                Ok((meta, picture)) => {
                    self.entries.insert(id.to_owned(), (stamp, Entry { meta, picture: Arc::new(picture) }));
                    changed = true;
                }
                Err(_) => {
                    warnings.push(format!("Could not read asset {id}"));
                    changed |= self.entries.remove(id).is_some();
                }
            }
        }
        let before = self.entries.len();
        self.entries.retain(|id, _| seen.contains(id));
        changed |= self.entries.len() != before;
        changed |= warnings != self.warnings;
        self.warnings = warnings;
        changed
    }

    /// Newest first (`created_at`, then id, descending).
    pub fn items(&self) -> Vec<&Entry> {
        let mut v: Vec<&Entry> = self.entries.values().map(|(_, e)| e).collect();
        v.sort_by(|a, b| (b.created(), b.id()).cmp(&(a.created(), a.id())));
        v
    }

    /// Every tag with the number of assets carrying it, most used first, ties alphabetical (case-folded).
    pub fn tag_counts(&self) -> Vec<(String, usize)> {
        let mut counts: BTreeMap<String, (String, usize)> = BTreeMap::new();
        for (_, e) in self.entries.values() {
            for t in e.tags() {
                let slot = counts.entry(t.to_lowercase()).or_insert((t.clone(), 0));
                slot.1 += 1;
            }
        }
        let mut v: Vec<(String, String, usize)> = counts.into_iter().map(|(k, (t, n))| (k, t, n)).collect();
        v.sort_by(|a, b| b.2.cmp(&a.2).then_with(|| a.0.cmp(&b.0)));
        v.into_iter().map(|(_, t, n)| (t, n)).collect()
    }

    /// The generators assets came from: (module, label), by module.
    pub fn generators(&self) -> Vec<(String, String)> {
        let mut m = BTreeMap::new();
        for (_, e) in self.entries.values() {
            let o = &e.meta["origin"];
            if let Some(module) = o.get("module").and_then(Value::as_str) {
                m.insert(module.to_owned(), s(o, "label").to_owned());
            }
        }
        m.into_iter().collect()
    }
}

impl Document {
    /// `Session.gallery_capture(layer_id)`: the layer through its own transform and effect stack, before regions,
    /// occlusion and plot passes (no undo step). Returns the paths, the layer's name and the origin.
    pub fn gallery_capture(&self, id: &str) -> Result<(Vec<Path>, String, Value), String> {
        capture(&self.state, &self.pens, id)
    }

    /// `Session.insert_gallery_asset(name, paths)`: an independent baked layer of a copy of the asset's paths,
    /// translated so their bounds centre on the paper guide; empty effects, default pen. One undo step.
    pub fn insert_gallery_asset(&mut self, name: &str, paths: Vec<Path>) -> Result<Applied, String> {
        let guide = self.state.meta.get("guide").cloned().unwrap_or(Value::Null);
        let (e, f) = placement(&guide, &paths)?;
        let id = self.new_id();
        let mut transform = Obj::new();
        for (k, v) in [("a", 1.0), ("b", 0.0), ("c", 0.0), ("d", 1.0), ("e", e), ("f", f)] {
            transform.insert(k.into(), json!(v));
        }
        let layer = complete_layer(&json!({ "id": id, "name": name, "source": { "type": "baked" }, "transform": transform }), None)?;
        let mut p = self.state.clone();
        p.layers.push(Arc::new(layer.clone()));
        p.geometry.insert(id.clone(), Block::new(paths));
        self.commit(p, None);
        Ok(Applied { what: "gallery asset added", select: Some(vec![id]), answer: Value::Object(layer) })
    }
}

/// The capture of [`Document::gallery_capture`] on any state (the window's published one, off its thread), with the
/// machine pen library `pens` for line widths.
pub fn capture(state: &crate::model::State, pens: &[Value], id: &str) -> Result<(Vec<Path>, String, Value), String> {
    capture_at(state, pens, id, None)
}

/// The source geometry of every layer at `master_t` (`Session.gallery_capture`'s `geo`: clip-follow layers at that
/// time, tweens materialised), or why a layer of `ids` cannot be made here.
fn geometry_at(state: &crate::model::State, pens: &[Value], ids: &[&str], master_t: Option<f64>) -> Result<HashMap<String, Vec<Path>>, String> {
    use axibridge_engine::compose;
    let json = state.to_python_json();
    let project = compose::Project::from_json(&json)?;
    let geometry: HashMap<String, Vec<Path>> = state.geometry.iter().map(|(k, g)| (k.clone(), g.paths.clone())).collect();
    let loaded = axibridge_engine::project::LoadedProject { json, project, geometry, unreadable: Vec::new(), diameters: state.diameters(pens), assets_dir: None };
    let (geo, missing) = loaded.geometry_at(master_t);
    if let Some((_, what)) = missing.iter().find(|(id, _)| ids.contains(&id.as_str())) {
        return Err(format!("this frame needs a module the Rust engine lacks: {what}"));
    }
    Ok(geo)
}

/// [`capture`] at the timeline's position `master_t` (`Session.gallery_capture(layer_id, master_t)`): an animation
/// layer (a tween) is materialised at it, a clip-follow layer regenerated at it; with `None` a tween is captured at its
/// stored `t` and every other layer from its stored geometry, as before.
pub fn capture_at(state: &crate::model::State, pens: &[Value], id: &str, master_t: Option<f64>) -> Result<(Vec<Path>, String, Value), String> {
    use axibridge_engine::compose;
    let layer = state.layer(id)?;
    if layer.get("region").and_then(Value::as_bool).unwrap_or(false) {
        return Err("Region layers do not contain drawable output to save".into());
    }
    let source = layer.get("source").cloned().unwrap_or(Value::Null);
    let tween = s(&source, "type") == "tween";
    let made;
    let geo: &Vec<Path> = if tween || master_t.is_some() {
        made = geometry_at(state, pens, &[id], master_t)?;
        made.get(id).ok_or("this layer has no geometry at this frame")?
    } else {
        &state.geometry.get(id).ok_or("this layer has no geometry of its own")?.paths
    };
    let project = compose::Project::from_json(&state.to_python_json())?;
    let l = project.layers.iter().find(|l| l.id == id).ok_or("unknown layer")?;
    let diameters = state.diameters(pens);
    let pen = l.pen_id.as_deref().unwrap_or("");
    let ctx = axibridge_engine::context::EffectContext {
        layer_id: l.id.clone(),
        translation: (l.transform.e, l.transform.f),
        seed: compose::layer_effect_seed(l),
        page: Some(project.page),
        line_diameter_mm: diameters.get(pen).copied().unwrap_or(compose::DEFAULT_LINE_DIAMETER_MM),
        exactness: axibridge_engine::context::Exactness::Exact,
    };
    let foreign = crate::door_memo::foreign();
    let placed = compose::transform_paths(geo, &l.transform);
    let paths = compose::apply_effect_stack_with(placed, &l.effects, &ctx, Some(&foreign))?;
    let module = source.get("generator").and_then(Value::as_str).map(str::to_owned);
    let label = match &module {
        Some(m) => crate::catalog::SourceInfo::get(m).map(|i| i.label().to_owned()).unwrap_or_else(|| m.clone()),
        None if tween => "Animation".into(),
        None => "Layer".into(),
    };
    let name = layer.get("name").and_then(Value::as_str).unwrap_or("Collected shape").to_owned();
    let mut origin = Map::new();
    origin.insert("kind".into(), json!("layer"));
    origin.insert("module".into(), json!(module));
    origin.insert("label".into(), json!(label));
    Ok((paths, name, Value::Object(origin)))
}

/// A kept group (a bench's group: a drawing and its measuring devices, a chorus of voices) as one asset: every
/// visible, drawable layer inside the group (nested groups included), each captured as [`capture_at`] captures it,
/// in drawing order, as one shape set named after the group. Python's gallery has no group capture; the origin is a
/// `layer` one (the only other kind is `generator`), its module the members' when they share one.
pub fn capture_group(state: &crate::model::State, pens: &[Value], group: &str, master_t: Option<f64>) -> Result<(Vec<Path>, String, Value), String> {
    let g = state.group_index(group).map(|i| state.groups[i].clone()).ok_or("unknown group")?;
    let parent_of: HashMap<String, Option<String>> = state
        .groups
        .iter()
        .map(|g| (crate::model::id_of(g).to_owned(), g.get("parent_id").and_then(Value::as_str).map(str::to_owned)))
        .collect();
    let inside = |mut at: Option<String>| {
        let mut hops = 0;
        while let Some(id) = at {
            if id == group {
                return true;
            }
            hops += 1;
            if hops > 64 {
                return false;
            }
            at = parent_of.get(&id).cloned().flatten();
        }
        false
    };
    let members: Vec<String> = state
        .layers
        .iter()
        .filter(|l| inside(l.get("group_id").and_then(Value::as_str).map(str::to_owned)))
        .filter(|l| l.get("visible").and_then(Value::as_bool).unwrap_or(true) && !l.get("region").and_then(Value::as_bool).unwrap_or(false))
        .map(|l| crate::model::id_of(l).to_owned())
        .collect();
    if members.is_empty() {
        return Err("this group has no visible layer to save".into());
    }
    let mut paths = Vec::new();
    let mut modules: Vec<Option<String>> = Vec::new();
    for id in &members {
        let (p, _, origin) = capture_at(state, pens, id, master_t)?;
        paths.extend(p);
        modules.push(origin.get("module").and_then(Value::as_str).map(str::to_owned));
    }
    let module = modules.first().cloned().flatten().filter(|m| modules.iter().all(|x| x.as_deref() == Some(m.as_str())));
    let label = match &module {
        Some(m) => crate::catalog::SourceInfo::get(m).map(|i| i.label().to_owned()).unwrap_or_else(|| m.clone()),
        None => "Group".into(),
    };
    let name = g.get("name").and_then(Value::as_str).unwrap_or("Collected group").to_owned();
    let mut origin = Map::new();
    origin.insert("kind".into(), json!("layer"));
    origin.insert("module".into(), json!(module));
    origin.insert("label".into(), json!(label));
    Ok((paths, name, Value::Object(origin)))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::library::new_id32;
    use crate::model::State;

    fn square(x: f64, y: f64, w: f64, filled: bool) -> Path {
        Path::new(vec![(x, y), (x + w, y), (x + w, y + w), (x, y + w), (x, y)], filled)
    }

    fn temp(name: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!("axdoc-gallery-{name}-{}-{}", std::process::id(), crate::ops::random_id()));
        std::fs::create_dir_all(&dir).unwrap();
        dir_in(&dir)
    }

    fn origin(kind: &str, module: Option<&str>, label: &str) -> Value {
        let mut o = Map::new();
        o.insert("kind".into(), json!(kind));
        o.insert("module".into(), json!(module));
        o.insert("label".into(), json!(label));
        Value::Object(o)
    }

    #[test]
    fn records_round_trip_and_list_newest_first() {
        let dir = temp("store");
        let grid = origin("layer", Some("grid"), "Grid");
        let pen = origin("generator", None, "Pen");
        let first = vec![square(0.0, 0.0, 10.0, true)];
        let second = vec![Path::new(vec![(0.0, 0.0), (5.0, 2.0)], false), square(1.0, 1.0, 2.0, true)];
        let tags_a = vec!["Ink".to_owned(), "ink".to_owned()];
        let a = new_record(&new_id32(), " first ", &tags_a, "", &grid, &first, "2026-11-22T10:00:00.000000Z").unwrap();
        let b = new_record(&new_id32(), "second", &["leaf".to_owned()], "a note", &pen, &second, "2026-11-22T11:00:00.000000Z").unwrap();
        let meta = save(&dir, &a).unwrap();
        assert_eq!(meta["geometry_type"], json!("shape"));
        assert_eq!(meta["name"], json!("first"));
        assert_eq!(meta["tags"], json!(["Ink"]));
        assert_eq!(meta["width_mm"], json!(10.0));
        // Saving the same capture again keeps the first.
        assert_eq!(save(&dir, &a).unwrap()["name"], json!("first"));
        save(&dir, &b).unwrap();
        let mut index = Index::default();
        assert!(index.refresh(&dir));
        assert!(!index.refresh(&dir));
        let items = index.items();
        assert_eq!(items.iter().map(|e| e.name()).collect::<Vec<_>>(), ["second", "first"]);
        assert_eq!(items[0].meta["geometry_type"], json!("mixed"));
        assert_eq!(index.generators(), vec![("grid".to_owned(), "Grid".to_owned())]);
        // A metadata edit keeps the geometry; a delete drops it from the listing.
        let id = s(&a, "id").to_owned();
        update(&dir, &id, "renamed", &["leaf".to_owned()], "n").unwrap();
        let (record, paths) = read(&dir, &id).unwrap();
        assert_eq!(record["name"], json!("renamed"));
        assert_eq!(paths, first);
        index.refresh(&dir);
        assert_eq!(index.tag_counts(), vec![("leaf".to_owned(), 2)]);
        delete(&dir, &id).unwrap();
        index.refresh(&dir);
        assert_eq!(index.items().len(), 1);
        // Nothing drawable, a bad name or a bad id write nothing.
        let dot = vec![Path::new(vec![(1.0, 1.0)], false)];
        assert!(new_record(&new_id32(), "dot", &[], "", &grid, &dot, "t").is_err());
        assert!(new_record(&new_id32(), "  ", &[], "", &grid, &first, "t").is_err());
        assert!(new_record("nope", "x", &[], "", &grid, &first, "t").is_err());
        // An unreadable file is listed as a warning, not an asset.
        std::fs::write(dir.join(format!("{}.json", new_id32())), "{").unwrap();
        index.refresh(&dir);
        assert_eq!(index.items().len(), 1);
        assert_eq!(index.warnings.len(), 1);
    }

    #[test]
    fn an_insert_is_a_single_undo_step_centred_on_the_guide() {
        let guide = json!({ "x": 10.0, "y": 20.0, "width": 100.0, "height": 50.0 });
        let state = State::from_python_json(&json!({ "name": "t", "layers": [], "guide": guide })).unwrap();
        let mut doc = Document::new(state);
        let applied = doc.insert_gallery_asset("leaf", vec![square(0.0, 0.0, 10.0, false)]).unwrap();
        let id = applied.select.unwrap()[0].clone();
        let layer = doc.state().layer(&id).unwrap();
        assert_eq!(layer["transform"]["e"], json!(55.0));
        assert_eq!(layer["transform"]["f"], json!(40.0));
        assert_eq!(layer["source"]["type"], json!("baked"));
        assert_eq!(layer["name"], json!("leaf"));
        assert!(doc.can_undo());
        // The capture of it is its paths moved there.
        let (paths, name, origin) = doc.gallery_capture(&id).unwrap();
        assert_eq!(name, "leaf");
        assert_eq!(origin["kind"], json!("layer"));
        assert_eq!(paths[0].points[0], (55.0, 40.0));
        doc.undo().unwrap();
        assert!(doc.state().layer(&id).is_err());
        assert!(doc.insert_gallery_asset("nothing", vec![]).is_err());
    }

    #[test]
    fn sampling_keeps_ends_and_closed_shapes() {
        let long = Path::new((0..1000).map(|i| (i as f64, 0.0)).collect(), false);
        let lines = sampled(&[long, square(0.0, 0.0, 1.0, true)], 100);
        assert!(lines[0].len() <= 101);
        assert_eq!(lines[0].last(), Some(&(999.0, 0.0)));
        assert_eq!(lines[1].len(), 5);
    }
}
