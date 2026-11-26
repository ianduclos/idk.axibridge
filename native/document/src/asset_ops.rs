//! The document's images (DOCUMENT.md D6, `axibridge/assets.py`, the asset routes of `api.py`): list them with what
//! uses each, add one or several, replace one's pixels, rename, delete, drop the unused, and import a frame sequence
//! (`<prefix>#NNNN.jpg`, from several images or one video, through the Python door so the frames are the bytes the
//! web app would store). The table is outside history, as in Python; an edit of the layers that follows from an
//! asset change is one ordinary undo step:
//!
//! - **Replace** (and an upload or import over an existing name) redraws every generator layer whose source reads
//!   that image, in one undo step. Python leaves those layers on their old drawing until each is regenerated; here
//!   the drawing follows the pixels, which is what replacing an image means to a person.
//! - **Rename** points every layer and effect that names the image at the new name, one undo step. The old name's
//!   bytes stay while an undo step still names them (an undo then still draws); `remove_unused_assets` drops them.
//! - **Delete** refuses an image the document uses (it names the layers); `remove_unused_assets` is Python's
//!   `DELETE /api/assets` (a sequence is kept whole when it is used).
//!
//! A child module of `ops`, so it reaches the document's private parts without widening them.

use super::*;

/// Every operation this module adds to `replay::apply`.
pub const OPS: [&str; 8] =
    ["assets", "put_assets", "replace_asset", "rename_asset", "delete_asset", "remove_unused_assets", "import_sequence", "separate"];

/// `api._VIDEO_EXTS`
pub const VIDEO_EXTS: [&str; 6] = [".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v"];
/// `api._MAX_SEQUENCE_FRAMES`
pub const MAX_SEQUENCE_FRAMES: i64 = 240;

/// `replay::apply`'s hook: `Some` when `name` is one of these operations.
pub fn apply(doc: &mut Document, name: &str, op: &Value) -> Option<Result<Applied, String>> {
    let s = |k: &str| op.get(k).and_then(Value::as_str).ok_or_else(|| format!("`{k}`: a string is required"));
    let paths = || -> Result<Vec<std::path::PathBuf>, String> {
        let a = op.get("paths").and_then(Value::as_array).ok_or("`paths`: a list of files is required")?;
        a.iter().map(|p| p.as_str().map(std::path::PathBuf::from).ok_or_else(|| "`paths`: file paths are strings".to_string())).collect()
    };
    Some(match name {
        "assets" => Ok(Applied { what: "assets", select: None, answer: doc.assets_info() }),
        "put_assets" => paths().and_then(|p| doc.put_asset_files(&p)),
        "replace_asset" => s("name").and_then(|n| {
            let path = s("path")?;
            let bytes = std::fs::read(path).map_err(|e| format!("{path}: {e}"))?;
            doc.replace_asset(n, bytes)
        }),
        "rename_asset" => s("name").and_then(|n| s("to").and_then(|t| doc.rename_asset(n, t))),
        "delete_asset" => s("name").and_then(|n| doc.delete_asset(n)),
        "remove_unused_assets" => doc.remove_unused_assets(),
        "import_sequence" => paths().and_then(|p| {
            let int = |k: &str| op.get(k).and_then(Value::as_i64);
            match op.get("encoded").and_then(Value::as_bool).unwrap_or(false) {
                // Frames the caller already had made by the door (the app's dialog, so its Cancel can stop Python).
                true => doc.put_sequence(&p, op.get("stem").and_then(Value::as_str).unwrap_or("clip")),
                false => doc.import_sequence(&p, int("frames"), int("start").unwrap_or(0), int("every")),
            }
        }),
        "separate" => {
            let module = match s("module") {
                Ok(m) => m.to_string(),
                Err(e) => return Some(Err(e)),
            };
            let params = op.get("params").and_then(Value::as_object).cloned().unwrap_or_default();
            let plates = match (op.get("plates").and_then(Value::as_array), op.get("mode").and_then(Value::as_str)) {
                (Some(p), _) => p.clone(),
                (None, Some(mode)) => match super::separation::mode_plates(mode) {
                    Some(list) => list.into_iter().map(|(n, p)| json!({"name": n, "params": p})).collect(),
                    None => return Some(Err(format!("unknown separation mode: '{mode}' (cmyk, cmy, rgb, hsl, tone)"))),
                },
                (None, None) => return Some(Err("`plates`: a list of {name, params, generator?, pen_id?} (or `mode`) is required".into())),
            };
            let slop = op.get("misregistration_mm").and_then(Value::as_f64).unwrap_or(0.0);
            let seed = op.get("seed").and_then(Value::as_i64).unwrap_or(0);
            doc.add_separation_stack(&module, &params, &plates, slop, seed)
        }
        _ => return None,
    })
}

/// Operations that change the engine's process-wide asset store: the host lets a running resolve finish first.
pub fn touches_store(op: &Value) -> bool {
    matches!(
        op.get("op").and_then(Value::as_str),
        Some("put_assets" | "replace_asset" | "rename_asset" | "delete_asset" | "remove_unused_assets" | "import_sequence")
    )
}

/// The assets `params` names (a still, or every frame of a named sequence), as files the door's worker reads: what a
/// generation through the door outside the document needs (a bench's try). Held bytes are written once, by hash.
pub fn door_files(params: &Value) -> Result<Map<String, Value>, String> {
    let store = axibridge_engine::image::assets::store();
    let names = store.names();
    let mut wanted = Vec::new();
    for v in params.as_object().into_iter().flat_map(|o| o.values()) {
        if let Some(s) = v.as_str().filter(|s| !s.is_empty()) {
            wanted.extend(names.iter().filter(|n| *n == s || axibridge_engine::image::assets::sequence_prefix(n) == Some(s)).cloned());
        }
    }
    let mut out = Map::new();
    for name in wanted {
        let Some(bytes) = store.bytes(&name)? else { continue };
        let dir = std::env::temp_dir().join(format!("axibridge-door-assets-{}", std::process::id()));
        let path = dir.join(crate::pieces::hex(&crate::pieces::hash(&bytes)));
        if !path.is_file() {
            std::fs::create_dir_all(&dir).map_err(|e| format!("{}: {e}", dir.display()))?;
            let tmp = path.with_extension("tmp");
            std::fs::write(&tmp, bytes.as_slice()).and_then(|_| std::fs::rename(&tmp, &path)).map_err(|e| format!("{}: {e}", path.display()))?;
        }
        out.insert(name, json!(path));
    }
    Ok(out)
}

/// `safe_asset_name(filename)`.
pub fn safe_name(filename: &str) -> String {
    let mut out = String::new();
    let mut run = false;
    for c in filename.chars() {
        if c.is_ascii_alphanumeric() || matches!(c, '.' | '_' | '#' | '-') {
            out.push(c);
            run = false;
        } else if !run {
            out.push('_');
            run = true;
        }
    }
    let t = out.trim_matches(|c| c == '.' || c == '_');
    if t.is_empty() { "asset".into() } else { t.into() }
}

/// The JSON Schema properties of a module that name an asset (`_asset_param_fields`: `format` asset or font, also
/// inside an `anyOf`).
pub fn asset_fields(module: &Value) -> Vec<String> {
    let mut out = Vec::new();
    for (name, spec) in module.get("schema").and_then(|s| s.get("properties")).and_then(Value::as_object).into_iter().flatten() {
        let fmt = spec.get("format").and_then(Value::as_str).or_else(|| {
            spec.get("anyOf").and_then(Value::as_array).and_then(|a| a.iter().find_map(|x| x.get("format").and_then(Value::as_str)))
        });
        if matches!(fmt, Some("asset" | "font")) {
            out.push(name.clone());
        }
    }
    out
}

/// `upload_sequence`'s name: the first file's stem without a trailing frame number ("frame_0001" -> "frame"),
/// whole when stripping would empty it, made safe; "clip" when nothing is left.
pub fn sequence_stem(first: &std::path::Path) -> String {
    let name = file_name(first);
    let name = if name.is_empty() { "clip".to_string() } else { name };
    let stem = std::path::Path::new(&name).file_stem().map(|s| s.to_string_lossy().into_owned()).unwrap_or_default();
    let base = stem.trim_end_matches(|c: char| c.is_ascii_digit()).trim_end_matches(['-', '_', '.', ' ']);
    let base = if base.is_empty() { stem.as_str() } else { base };
    match safe_name(base) {
        s if s.is_empty() => "clip".to_string(),
        s => s,
    }
}

/// What names an asset in one layer: (where, field, value) for its source and each effect step.
fn references(l: &Obj) -> Vec<(String, String, String)> {
    let cat = crate::catalog::catalog();
    let mut out = Vec::new();
    let mut look = |module: Option<&Value>, params: Option<&Value>, at: String| {
        let (Some(m), Some(Value::Object(p))) = (module, params) else { return };
        for f in asset_fields(m) {
            if let Some(v) = p.get(&f).and_then(Value::as_str).filter(|v| !v.is_empty()) {
                out.push((at.clone(), f, v.to_string()));
            }
        }
    };
    let src = source(l);
    if let Some(g) = src.get("generator").and_then(Value::as_str) {
        look(cat.source(g), src.get("params"), "source".into());
    }
    for (i, step) in l.get("effects").and_then(Value::as_array).into_iter().flatten().enumerate() {
        if let Some(e) = step.get("effect").and_then(Value::as_str) {
            look(cat.effect(e), step.get("params"), format!("effect {i}"));
        }
    }
    out
}

/// The names a state reads (sequence prefixes as named).
fn named_by(state: &State) -> HashSet<String> {
    state.layers.iter().flat_map(|l| references(l)).map(|(_, _, v)| v).collect()
}

/// The stored names an entry covers: a sequence prefix covers its frames.
fn covered(table: &AssetTable, name: &str) -> Vec<String> {
    if name.ends_with('#') {
        table.keys().filter(|k| axibridge_engine::image::assets::sequence_prefix(k) == Some(name)).cloned().collect()
    } else if table.contains_key(name) {
        vec![name.to_string()]
    } else {
        Vec::new()
    }
}

/// The entry a stored name belongs to: its sequence prefix, or itself.
fn entry_of(name: &str) -> String {
    axibridge_engine::image::assets::sequence_prefix(name).map(String::from).unwrap_or_else(|| name.to_string())
}

fn file_name(path: &std::path::Path) -> String {
    path.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default()
}

/// Decodes as an image the engine (and Pillow) reads: the upload probe (`probe.grayscale(name)`).
fn probe_image(name: &str, bytes: &[u8]) -> Result<(), String> {
    axibridge_engine::image::decode::open(bytes).map(|_| ()).map_err(|e| format!("{name}: not an image this app reads (PNG or JPEG): {e}"))
}

impl Document {
    /// The engine's store made equal to the table (after a removal or a rename).
    fn sync_store(&self) -> Result<(), String> {
        let mut all = Vec::new();
        for (name, a) in &self.assets {
            all.push((name.clone(), (*a.bytes()?).clone()));
        }
        axibridge_engine::image::assets::store().replace_all(all);
        Ok(())
    }

    /// `asset_store.info()` plus what the Assets dialog shows: bytes, the layers that use each, and whether only
    /// an undo step still names it. Answer: `{assets: [{name, width, height, frames, bytes, image, used_by:
    /// [{id, name, at, field}], in_history}]}`.
    pub fn assets_info(&self) -> Value {
        let store = axibridge_engine::image::assets::store();
        let mut entries: Vec<(String, Vec<String>)> = Vec::new();
        for name in self.assets.keys() {
            let e = entry_of(name);
            match entries.iter_mut().find(|(n, _)| *n == e) {
                Some((_, v)) => v.push(name.clone()),
                None => entries.push((e, vec![name.clone()])),
            }
        }
        entries.sort_by(|a, b| a.0.cmp(&b.0));
        let (undo, redo) = self.stacks();
        let history: HashSet<String> = undo.iter().chain(redo.iter()).flat_map(|s| named_by(s)).collect();
        let mut out = Vec::new();
        for (name, mut frames) in entries {
            frames.sort();
            let size: u64 = frames.iter().filter_map(|f| self.assets.get(f)).filter_map(|a| a.len().ok()).sum();
            let plane = store.grayscale(&frames[0], 0.0, 0, None).ok().flatten();
            let mut used = Vec::new();
            for l in &self.state.layers {
                for (at, field, v) in references(l) {
                    if v == name {
                        used.push(json!({"id": id_of(l), "name": l.get("name").cloned().unwrap_or(Value::Null), "at": at, "field": field}));
                    }
                }
            }
            out.push(json!({
                "name": name,
                "width": plane.as_ref().map_or(0, |p| p.w),
                "height": plane.as_ref().map_or(0, |p| p.h),
                "frames": if name.ends_with('#') { frames.len() } else { 1 },
                "bytes": size,
                "image": plane.is_some(),
                "used_by": used,
                "in_history": used.is_empty() && history.contains(&name),
            }));
        }
        json!({ "assets": out })
    }

    /// Every generator layer whose source reads `entry` drawn again from the current pixels: one undo step (none
    /// when no layer reads it). Returns the ids redrawn.
    fn redraw_users(&mut self, entry: &str) -> Result<Vec<String>, String> {
        let users: Vec<String> = self
            .state
            .layers
            .iter()
            .filter(|l| source_type(l) == "generator" && references(l).iter().any(|(at, _, v)| at == "source" && v == entry))
            .map(|l| id_of(l).to_string())
            .collect();
        if users.is_empty() {
            return Ok(users);
        }
        let mut p = self.state.clone();
        for id in &users {
            let idx = p.layer_index(id).ok_or("layer")?;
            let l = p.layers[idx].clone();
            let gen = crate::model::generator(&l).unwrap_or("").to_string();
            let label = SourceInfo::get(&gen).map(|i| i.label().to_string()).unwrap_or_else(|| gen.clone());
            let block = if source_ported(&gen) {
                let params = Self::effective_gen_params(&l)?;
                Block::generated(Self::flatten(Self::generate(&gen, &params, self.state.bed())?), &gen)
            } else {
                let params = Value::Object(source(&l).get("params").and_then(Value::as_object).cloned().unwrap_or_default());
                let shift = l.get("frame_offset").and_then(Value::as_f64).unwrap_or(0.0);
                let options = crate::door::GenOptions { frame_offset: shift, assets: Some(self.door_assets()?), ..Default::default() };
                let g = crate::door::generate(&gen, &params, &options).map_err(|e| super::door_layer::refused(&label, e))?;
                Block::made(Self::flatten(g.doc), Some(made_with_python(&gen, g.rev)))
            };
            p.geometry.insert(id.clone(), block);
        }
        self.commit(p, None);
        Ok(users)
    }

    /// Bytes put under `name` in the table and the engine's store, outside history.
    fn store_bytes(&mut self, name: &str, bytes: Vec<u8>) {
        let bytes = Arc::new(bytes);
        self.assets.insert(name.to_string(), Asset::held(bytes.clone()));
        axibridge_engine::image::assets::store().put(name, (*bytes).clone());
    }

    /// `POST /api/assets` for each file, in order: named by the file (`safe_asset_name`), probed as an image before
    /// anything is stored; one that names an existing asset replaces it (and redraws what reads it).
    pub fn put_asset_files(&mut self, paths: &[std::path::PathBuf]) -> Result<Applied, String> {
        if paths.is_empty() {
            return Err("no files".into());
        }
        let mut files = Vec::new();
        for path in paths {
            let bytes = std::fs::read(path).map_err(|e| format!("{}: {e}", path.display()))?;
            if bytes.is_empty() {
                return Err(format!("{}: empty file", path.display()));
            }
            let raw = file_name(path);
            let name = safe_name(if raw.is_empty() { "asset.png" } else { &raw });
            probe_image(&name, &bytes)?;
            files.push((name, bytes));
        }
        let mut names = Vec::new();
        let mut redrawn = Vec::new();
        for (name, bytes) in files {
            let existed = self.assets.contains_key(&name);
            self.store_bytes(&name, bytes);
            if existed {
                redrawn.extend(self.redraw_users(&name)?);
            }
            names.push(name);
        }
        Ok(Applied { what: "assets added", select: None, answer: json!({"names": names, "redrawn": redrawn}) })
    }

    /// New pixels for an existing still, its name kept; every generator layer that reads it is drawn again (one undo
    /// step). A sequence is replaced by importing it again.
    pub fn replace_asset(&mut self, name: &str, bytes: Vec<u8>) -> Result<Applied, String> {
        if name.ends_with('#') {
            return Err(format!("{name} is a frame sequence: import the new frames under the same name instead"));
        }
        if !self.assets.contains_key(name) {
            return Err(format!("no asset named '{name}'"));
        }
        if bytes.is_empty() {
            return Err("empty file".into());
        }
        probe_image(name, &bytes)?;
        self.store_bytes(name, bytes);
        let redrawn = self.redraw_users(name)?;
        Ok(Applied { what: "asset replaced", select: None, answer: json!({"name": name, "redrawn": redrawn}) })
    }

    /// The asset (a still, or a sequence's every frame) under a new name, and every layer and effect step that names
    /// it pointed at the new one: one undo step. The old name stays while an undo step names it.
    pub fn rename_asset(&mut self, name: &str, to: &str) -> Result<Applied, String> {
        let old = covered(&self.assets, name);
        if old.is_empty() {
            return Err(format!("no asset named '{name}'"));
        }
        let seq = name.ends_with('#');
        let mut to = safe_name(to.trim().trim_end_matches('#'));
        if seq {
            to.push('#');
        } else if to.contains('#') {
            return Err("a still's name cannot hold '#' (it marks a frame sequence)".into());
        }
        if to == name {
            return Err("that is already its name".into());
        }
        if !covered(&self.assets, &to).is_empty() || (!seq && self.assets.keys().any(|k| entry_of(k) == to)) {
            return Err(format!("an asset named '{to}' already exists"));
        }
        for k in &old {
            let a = self.assets.get(k).cloned().ok_or("asset")?;
            let new = if seq { format!("{to}{}", &k[name.len()..]) } else { to.clone() };
            self.assets.insert(new, a);
        }
        // The layers that name it, one step.
        let mut p = self.state.clone();
        let mut moved = Vec::new();
        for i in 0..p.layers.len() {
            let refs: Vec<_> = references(&p.layers[i]).into_iter().filter(|(_, _, v)| v == name).collect();
            if refs.is_empty() {
                continue;
            }
            let l = p.layer_mut(i);
            for (at, field, _) in refs {
                let params = if at == "source" {
                    l.get_mut("source").and_then(|s| s.get_mut("params"))
                } else {
                    let n: usize = at["effect ".len()..].parse().unwrap_or(0);
                    l.get_mut("effects").and_then(|e| e.get_mut(n)).and_then(|s| s.get_mut("params"))
                };
                if let Some(Value::Object(m)) = params {
                    m.insert(field, json!(to));
                }
            }
            moved.push(id_of(&p.layers[i]).to_string());
        }
        if !moved.is_empty() {
            self.commit(p, None);
        }
        // Dropped unless an undo step still names it.
        let (undo, redo) = self.stacks();
        let history: HashSet<String> = undo.iter().chain(redo.iter()).flat_map(|s| named_by(s)).collect();
        let kept = history.contains(name);
        if !kept {
            for k in &old {
                self.assets.remove(k);
            }
        }
        self.sync_store()?;
        Ok(Applied { what: "asset renamed", select: None, answer: json!({"name": to, "layers": moved, "old_kept_for_undo": kept}) })
    }

    /// The asset removed from the document; refused while a layer uses it.
    pub fn delete_asset(&mut self, name: &str) -> Result<Applied, String> {
        let keys = covered(&self.assets, name);
        if keys.is_empty() {
            return Err(format!("no asset named '{name}'"));
        }
        let users: Vec<String> = self
            .state
            .layers
            .iter()
            .filter(|l| references(l).iter().any(|(_, _, v)| v == name))
            .map(|l| get_str(l, "name").unwrap_or("").to_string())
            .collect();
        if !users.is_empty() {
            return Err(format!("{name} is used by {}: point those at another image first", users.join(", ")));
        }
        for k in &keys {
            self.assets.remove(k);
        }
        self.sync_store()?;
        Ok(Applied { what: "asset deleted", select: None, answer: json!({"removed": keys}) })
    }

    /// `DELETE /api/assets` (not forced): every asset no layer names, a sequence kept whole when any layer names it.
    pub fn remove_unused_assets(&mut self) -> Result<Applied, String> {
        let named = named_by(&self.state);
        let mut keep = HashSet::new();
        for n in &named {
            keep.extend(covered(&self.assets, n));
        }
        let removed: Vec<String> = self.assets.keys().filter(|k| !keep.contains(*k)).cloned().collect();
        for k in &removed {
            self.assets.remove(k);
        }
        self.sync_store()?;
        let kept: Vec<String> = self.assets.keys().cloned().collect();
        Ok(Applied { what: "unused assets removed", select: None, answer: json!({"removed": removed, "kept": kept}) })
    }

    /// `POST /api/assets/sequence`: several images (in file-name order) or one video, the frames chosen by `frames`
    /// (at most, spread evenly), `start` (first frames dropped) and `every` (every Nth), each re-encoded by Python as
    /// the web app stores them, as `<stem>#NNNN.jpg`. A re-import under the same name replaces the sequence whole,
    /// and the layers that read it are drawn again (one undo step).
    pub fn import_sequence(&mut self, paths: &[std::path::PathBuf], frames: Option<i64>, start: i64, every: Option<i64>) -> Result<Applied, String> {
        if paths.is_empty() {
            return Err("no files".into());
        }
        if let Some(f) = frames.filter(|f| !(1..=MAX_SEQUENCE_FRAMES).contains(f)) {
            return Err(format!("frames: between 1 and {MAX_SEQUENCE_FRAMES} (got {f})"));
        }
        if !(0..=100_000).contains(&start) {
            return Err("start: between 0 and 100000".into());
        }
        if let Some(e) = every.filter(|e| !(1..=1000).contains(e)) {
            return Err(format!("every: between 1 and 1000 (got {e})"));
        }
        let mut sorted = paths.to_vec();
        if sorted.len() > 1 {
            sorted.sort_by_key(|p| file_name(p));
        }
        let jpegs = crate::door::frames(&sorted, frames, start, every)?;
        self.store_sequence(&sequence_stem(&paths[0]), jpegs)
    }

    /// Frames already encoded (`frames` files, in order) stored as the sequence `<stem>#`, as `import_sequence` does.
    pub fn put_sequence(&mut self, frames: &[std::path::PathBuf], stem: &str) -> Result<Applied, String> {
        let mut jpegs = Vec::new();
        for f in frames {
            jpegs.push(std::fs::read(f).map_err(|e| format!("{}: {e}", f.display()))?);
        }
        let stem = safe_name(stem.trim_end_matches('#'));
        self.store_sequence(&stem, jpegs)
    }

    fn store_sequence(&mut self, stem: &str, jpegs: Vec<Vec<u8>>) -> Result<Applied, String> {
        if jpegs.is_empty() {
            return Err("no frames decoded".into());
        }
        let prefix = format!("{stem}#");
        probe_image(&format!("{prefix}0000.jpg"), &jpegs[0])?;
        let old = covered(&self.assets, &prefix);
        for k in &old {
            self.assets.remove(k);
        }
        let n = jpegs.len();
        for (i, jpg) in jpegs.into_iter().enumerate() {
            self.assets.insert(format!("{prefix}{i:04}.jpg"), Asset::held(Arc::new(jpg)));
        }
        self.sync_store()?;
        let redrawn = if old.is_empty() { Vec::new() } else { self.redraw_users(&prefix)? };
        Ok(Applied { what: "sequence imported", select: None, answer: json!({"name": prefix, "frames": n, "redrawn": redrawn}) })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn safe_names_as_python() {
        assert_eq!(safe_name("my photo (1).png"), "my_photo_1_.png");
        assert_eq!(safe_name("..hidden"), "hidden");
        assert_eq!(safe_name("clip#0003.jpg"), "clip#0003.jpg");
        assert_eq!(safe_name("???"), "asset");
        assert_eq!(safe_name("é.png"), "png");
    }
}
