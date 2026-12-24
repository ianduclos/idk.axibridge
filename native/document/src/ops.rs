//! The open document and its edit operations (DOCUMENT.md B3 rows 1-16), each the Python
//! `Session` method it replaces, ported line for line, with one rule changed on purpose:
//! every operation builds the candidate state first and commits only a valid one (B2), so a
//! refused edit leaves no undo step and no revision (Python's `update_layer` checkpoints before
//! it checks the patch keys).
//!
//! Generation runs the Rust engine's port of the module. A module the engine lacks, or one
//! whose stored params Python completes (`complete_params`), is refused with a message naming
//! it: in stage 1 such a layer's source params are read-only (the app falls back to engine
//! mode to edit it).

use std::collections::{HashMap, HashSet};
use std::sync::Arc;

use axibridge_engine::{registry, Path};
use serde_json::{json, Map, Value};

use crate::affine::{inverse, invert, mul, Affine};
use crate::catalog::{effect_completes, source_ported, SourceInfo};
use crate::groups::{
    chain, descendants, frames_before, group, group_id, layer_effect_seed, normalize, normalize_animation_order, parent,
    preserve_frames, prune_empty_groups, siblings, target_layers, validate_hierarchy, world, Target,
};
use crate::history::{Budget, CoalesceKey, History};
use crate::model::{
    complete_group, complete_layer, complete_tween_params, get_bool, get_str, id_of, source, source_type, transform, tween_ref_ids,
    tween_refs, Block, Geo, Obj, State,
};

// Layers of generators only Python has, made through the door (DOCUMENT.md F3).
#[path = "door_layer.rs"]
mod door_layer;
#[path = "door_synthesis.rs"]
mod door_synthesis;
#[path = "door_mosca.rs"]
mod door_mosca;
// Gesture Studies and Hand Drift in Rust when the engine draws the study, else the door (gesture_route.rs).
#[path = "gesture_layer.rs"]
mod gesture_layer;
pub use door_layer::made_with_python;

// The Fill tool: a found face frozen as a styled pen layer (`add_fill_layer`).
#[path = "fill_ops.rs"]
pub mod fill_ops;

// Finishes: a surface kept on drawn shapes as a group, one layer per ink (finish_ops.rs).
#[path = "finish_ops.rs"]
pub mod finish_ops;

// Pens: several layers given one pen in one step, the machine library replaced, its file written (DOCUMENT.md B1).
#[path = "pens.rs"]
pub mod pens;

// Animation families and keyframe chains: Animate, Un-animate, keyframes added, removed, reordered, tween params.
#[path = "animate.rs"]
mod animate;
// Manual tweens: an interpolation layer between two layers, a tween exploded into baked layers (tween_ops.rs).
#[path = "tween_ops.rs"]
mod tween_ops;
// The tray: capture, rename, delete, duplicate, reorder, re-bake, insert as layers (staging.rs).
#[path = "staging.rs"]
pub mod staging;
// The line-asset gallery: its folder of records, a layer captured, an asset inserted as a layer (ASSET-GALLERY.md).
#[path = "gallery.rs"]
pub mod gallery;
// Images: the asset table's operations, frame sequences, and colour separation (RESULTS-images.md).
#[path = "asset_ops.rs"]
pub mod asset_ops;
#[path = "separation.rs"]
pub mod separation;
// Several layers' eyes in one undo step: Show only this layer, and back (`set_visibility`).
#[path = "visibility_ops.rs"]
mod visibility_ops;

/// `BED_WIDTH`, `BED_HEIGHT`.
/// The DEFAULT bed: a document carries its own (`State::bed`, `Project.bed`).
pub const BED: (f64, f64) = crate::model::DEFAULT_BED;
/// `tween.MAX_CHAIN_KEYS`
const MAX_CHAIN_KEYS: usize = 24;

const PATCHABLE: [&str; 17] = [
    "name", "visible", "inherited_visible", "draw", "transform", "effects", "pen_id", "occluder", "receives_occlusion",
    "occlusion_margin_mm", "occlude_groups", "receives_groups", "region", "region_boundary", "frame_offset", "frame_follow",
    "effect_seed",
];

/// `_MASTER_OCCLUSION_FIELDS`
const MASTER_OCCLUSION: [&str; 7] =
    ["occluder", "receives_occlusion", "occlusion_margin_mm", "occlude_groups", "receives_groups", "region", "region_boundary"];

/// What a committed operation reports: a word for the status bar, what to select now, and
/// the answer Python's endpoint gives (the layer, the targets, the removed ids).
#[derive(Clone, Debug)]
pub struct Applied {
    pub what: &'static str,
    pub select: Option<Vec<String>>,
    pub answer: Value,
}

/// How a regenerate folds into the undo run before it (`_regen_coalesce_key`).
#[derive(Clone, Debug, PartialEq)]
pub enum Coalesce {
    No,
    /// One run per layer (the bench's latched live edit).
    Layer,
    /// One run per (layer, token): a gesture.
    Token(String),
}

impl Coalesce {
    pub fn from_json(v: Option<&Value>) -> Coalesce {
        match v {
            Some(Value::Bool(true)) => Coalesce::Layer,
            Some(Value::String(s)) if !s.is_empty() => Coalesce::Token(s.clone()),
            _ => Coalesce::No,
        }
    }

    fn key(&self, layer: &str) -> Option<CoalesceKey> {
        match self {
            Coalesce::No => None,
            Coalesce::Layer => Some(vec!["regen".into(), layer.into()]),
            Coalesce::Token(t) => Some(vec!["regen".into(), layer.into(), t.clone()]),
        }
    }
}

pub type IdSource = Box<dyn FnMut() -> String + Send>;

/// One asset: its bytes, held or read from the imported folder's file when needed (a folder's
/// `assets/` can hold whole frame sequences), and its SHA-256, computed once.
#[derive(Clone, Debug)]
pub struct Asset {
    src: AssetSrc,
    hash: Arc<std::sync::OnceLock<crate::pieces::Hash>>,
}

#[derive(Clone, Debug)]
enum AssetSrc {
    Bytes(Arc<Vec<u8>>),
    File(std::path::PathBuf),
}

impl Asset {
    pub fn held(bytes: Arc<Vec<u8>>) -> Asset {
        Asset { src: AssetSrc::Bytes(bytes), hash: Default::default() }
    }

    /// Bytes read back from a package piece, whose name is their hash (already checked).
    pub fn stored(bytes: Arc<Vec<u8>>, hash: crate::pieces::Hash) -> Asset {
        let cell = std::sync::OnceLock::new();
        let _ = cell.set(hash);
        Asset { src: AssetSrc::Bytes(bytes), hash: Arc::new(cell) }
    }

    pub fn file(path: std::path::PathBuf) -> Asset {
        Asset { src: AssetSrc::File(path), hash: Default::default() }
    }

    pub fn bytes(&self) -> Result<Arc<Vec<u8>>, String> {
        match &self.src {
            AssetSrc::Bytes(b) => Ok(b.clone()),
            AssetSrc::File(p) => std::fs::read(p).map(Arc::new).map_err(|e| format!("{}: {e}", p.display())),
        }
    }

    /// Its size in bytes; a file's is read from its metadata, not its bytes.
    pub fn len(&self) -> Result<u64, String> {
        match &self.src {
            AssetSrc::Bytes(b) => Ok(b.len() as u64),
            AssetSrc::File(p) => std::fs::metadata(p).map(|m| m.len()).map_err(|e| format!("{}: {e}", p.display())),
        }
    }

    pub fn hash(&self) -> Result<crate::pieces::Hash, String> {
        if let Some(h) = self.hash.get() {
            return Ok(*h);
        }
        let h = crate::pieces::hash(&self.bytes()?);
        let _ = self.hash.set(h);
        Ok(h)
    }
}

/// Asset name -> bytes, sorted by name.
pub type AssetTable = std::collections::BTreeMap<String, Asset>;
/// `random.randint(a, b)` for the seed roll.
pub type SeedSource = Box<dyn FnMut(i64, i64) -> i64 + Send>;

/// A fresh id as `uuid.uuid4().hex[:8]` gives one.
pub fn random_id() -> String {
    format!("{:08x}", random_u64() as u32)
}

fn random_u64() -> u64 {
    use std::hash::{BuildHasher, Hasher};
    let mut h = std::collections::hash_map::RandomState::new().build_hasher();
    h.write_u128(std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |t| t.as_nanos()));
    h.finish()
}

/// The open document: the current state, its history, and what is outside history.
pub struct Document {
    state: State,
    history: History,
    rev: u64,
    /// The machine pen library (`CONFIG_DIR/pens.json`'s pens, completed); read only.
    pub pens: Vec<Value>,
    /// Layers whose imported geometry the reader refused: (layer id, why).
    pub unreadable: Vec<(String, String)>,
    /// The old project folder this document was imported from.
    pub imported_from: Option<std::path::PathBuf>,
    /// Asset name -> bytes (or the old folder's file they are read from): outside history,
    /// as in Python; every saved state records the table (D6). Mirrors what this document put
    /// into the engine's process-wide store.
    pub assets: AssetTable,
    /// The last resolved drawing read from a package (C3): shown first on open.
    pub last_resolved: Option<crate::package::SavedDrawing>,
    /// What the package this document was read from holds beyond the state: its saves, note
    /// and keys this build does not know (written back unchanged).
    pub file: crate::package::FileMeta,
    /// Its package, the saved state's id, the lock, recovery points (`file.rs`).
    pub disk: crate::file::FileState,
    ids: IdSource,
    seeds: SeedSource,
}

impl Document {
    pub fn new(state: State) -> Document {
        Document {
            state,
            history: History::new(Budget::default()),
            rev: 0,
            pens: Vec::new(),
            unreadable: Vec::new(),
            imported_from: None,
            assets: AssetTable::new(),
            last_resolved: None,
            file: Default::default(),
            disk: Default::default(),
            ids: Box::new(random_id),
            seeds: Box::new(|a, b| a + (random_u64() % ((b - a + 1).max(1) as u64)) as i64),
        }
    }

    /// Pins ids and seed rolls (the parity harness replays Python with the same sequences).
    pub fn pin(&mut self, ids: IdSource, seeds: SeedSource) {
        self.ids = ids;
        self.seeds = seeds;
    }

    pub fn set_budget(&mut self, budget: Budget) {
        self.history.budget = budget;
    }

    pub fn state(&self) -> &State {
        &self.state
    }

    pub fn rev(&self) -> u64 {
        self.rev
    }

    pub fn can_undo(&self) -> bool {
        self.history.can_undo()
    }

    pub fn can_redo(&self) -> bool {
        self.history.can_redo()
    }

    /// Both stacks, oldest first; the next undo is the last of `undo`, the next redo the
    /// last of `redo`.
    pub fn stacks(&self) -> (Vec<&State>, Vec<&State>) {
        self.history.stacks()
    }

    /// A document read from a package: `state` current, its stacks restored, no coalesced
    /// run open.
    pub fn restored(state: State, undo: Vec<State>, redo: Vec<State>) -> Document {
        let mut doc = Document::new(state);
        doc.history.restore(undo, redo);
        doc
    }

    /// `Session.pens()` diameters.
    pub fn diameters(&self) -> HashMap<String, f64> {
        self.state.diameters(&self.pens)
    }

    /// `_checkpoint(coalesce)` then the candidate becomes current: one undo step (or a
    /// continuation of the running coalesced one), one revision.
    pub(crate) fn commit(&mut self, candidate: State, coalesce: Option<CoalesceKey>) {
        self.history.checkpoint(&self.state, coalesce);
        self.state = candidate;
        self.rev += 1;
    }

    pub fn undo(&mut self) -> Result<Applied, String> {
        let back = self.history.undo(&self.state).ok_or("nothing to undo")?;
        self.state = back;
        self.rev += 1;
        Ok(Applied { what: "undo", select: None, answer: json!({"ok": true}) })
    }

    pub fn redo(&mut self) -> Result<Applied, String> {
        let forward = self.history.redo(&self.state).ok_or("nothing to redo")?;
        self.state = forward;
        self.rev += 1;
        Ok(Applied { what: "redo", select: None, answer: json!({"ok": true}) })
    }

    /// The whole contents replaced (a recovery point restored): one revision, the stacks
    /// given, no coalesced run open. The engine's asset store is the caller's to fill.
    pub fn replace_contents(&mut self, state: State, undo: Vec<State>, redo: Vec<State>, assets: AssetTable, unreadable: Vec<(String, String)>) {
        self.state = state;
        self.history.restore(undo, redo);
        self.assets = assets;
        self.unreadable = unreadable;
        self.rev += 1;
    }

    /// An old folder's stored history (`history/undo_*.json`, oldest first) put below the
    /// undo states this document already has, as Python's `restore_history` restores it on
    /// load; trimmed by count and budget. The revision does not change (the state did not).
    pub fn prepend_history(&mut self, older: Vec<State>) {
        self.history.prepend(older);
    }

    fn new_id(&mut self) -> String {
        loop {
            let id = (self.ids)();
            if self.state.layer_index(&id).is_none() && self.state.group_index(&id).is_none() {
                return id;
            }
        }
    }

    // -- generation -----------------------------------------------------------------------

    /// `gencache.generate_cached(src, params, bed=project's bed)` with the Rust port of `module`:
    /// a hand-drawn source generates on the document's `bed` (`registry::with_bed`).
    fn generate(module: &str, params: &Value, bed: (f64, f64)) -> Result<axibridge_engine::PathDocument, String> {
        if !source_ported(module) {
            return Err(format!("generator {module} is not in the Rust engine yet; edit this layer in engine mode"));
        }
        registry::run_source_on(module, params, Some(bed))
    }

    fn flatten(doc: axibridge_engine::PathDocument) -> Vec<Path> {
        doc.layers.into_iter().flat_map(|l| l.paths).collect()
    }

    /// `_completed(src, params)`: identity unless the module pins its params in Python.
    fn completed_source(module: &str, params: Obj) -> Result<Obj, String> {
        match SourceInfo::get(module) {
            Some(info) if info.completes() => Err(format!("{module} completes its params in Python; edit this layer in engine mode")),
            _ => Ok(params),
        }
    }

    /// `_effective_gen_params(layer)`: the stored params with `frame_offset` folded into the
    /// generator's time axis.
    fn effective_gen_params(l: &Obj) -> Result<Value, String> {
        let src = source(l);
        let params = Value::Object(src.get("params").and_then(Value::as_object).cloned().unwrap_or_default());
        let ty = source_type(l);
        let Some(gen) = get_str(src, "generator").filter(|g| !g.is_empty()) else { return Ok(params) };
        if ty != "generator" && ty != "baked" {
            return Ok(params);
        }
        let shift = l.get("frame_offset").and_then(Value::as_f64).unwrap_or(0.0);
        if shift == 0.0 {
            return Ok(params);
        }
        if !source_ported(gen) {
            return Err(format!("generator {gen} is not in the Rust engine yet"));
        }
        registry::fold_time_axis(gen, &params, shift)
    }

    // -- row 1, 11: patch_layer -----------------------------------------------------------

    /// `update_layer(id, patch)`.
    pub fn patch_layer(&mut self, id: &str, patch: &Obj) -> Result<Applied, String> {
        let mut patch = patch.clone();
        if patch.contains_key("visible") {
            patch.insert("inherited_visible".into(), json!(true));
        }
        if patch.contains_key("group_id") {
            return Err("use reparent for layer membership".into());
        }
        // Validated before anything changes (Python checks the keys after its checkpoint).
        if let Some(k) = patch.keys().find(|k| !PATCHABLE.contains(&k.as_str())) {
            return Err(format!("field not patchable: {k}"));
        }
        let idx = self.state.layer_index(id).ok_or_else(|| format!("unknown layer: '{id}'"))?;
        let layer = self.state.layers[idx].clone();
        let truthy = |v: Option<&Value>| match v {
            None | Some(Value::Null) | Some(Value::Bool(false)) => false,
            Some(Value::Number(n)) => n.as_f64() != Some(0.0),
            Some(Value::String(s)) => !s.is_empty(),
            Some(Value::Array(a)) => !a.is_empty(),
            Some(Value::Object(o)) => !o.is_empty(),
            _ => true,
        };
        if get_str(&layer, "animation_owner_id").is_some() && (truthy(patch.get("visible")) || MASTER_OCCLUSION.iter().any(|k| patch.contains_key(*k))) {
            return Err("visibility and occlusion belong to the animation master".into());
        }
        let mut p = self.state.clone();
        let mut effective = patch.clone();
        if effective.contains_key("transform") && source_type(&layer) == "tween" {
            let keyframes = self.animation_keyframes_for(&self.state, &layer);
            if !keyframes.is_empty() {
                let requested = Affine::from_json(&effective["transform"])?;
                let delta = mul(&requested, &invert(&transform(&layer))?);
                for k in keyframes {
                    let ki = p.layer_index(&k).unwrap();
                    let t = mul(&delta, &transform(&p.layers[ki]));
                    p.layer_mut(ki).insert("transform".into(), t.to_json());
                }
                effective.insert("transform".into(), transform(&layer).to_json());
            }
        }
        if let Some(steps) = effective.get("effects").cloned() {
            effective.insert("effects".into(), door_layer::completed_effects(&steps, layer.get("effects").unwrap_or(&Value::Null))?);
        }
        let mut data = (*layer).clone();
        for (k, v) in effective {
            data.insert(k, v);
        }
        let updated = complete_layer(&Value::Object(data), None)?;
        let pen = get_str(&updated, "pen_id").map(String::from);
        let regen = patch.contains_key("frame_offset")
            && updated.get("frame_offset") != layer.get("frame_offset")
            && source_type(&updated) == "generator"
            && crate::model::generator(&updated).and_then(|g| SourceInfo::get(g)).is_some_and(|info| info.time_axis().is_some());
        if regen {
            let gen = crate::model::generator(&updated).unwrap().to_string();
            let doc = Self::generate(&gen, &Self::effective_gen_params(&updated)?, self.state.bed())?;
            p.geometry.insert(id.to_string(), Block::generated(Self::flatten(doc), &gen));
        }
        *p.layer_mut(idx) = updated.clone();
        self.snapshot_pen(&mut p, pen.as_deref());
        self.commit(p, None);
        Ok(Applied { what: word_of_patch(&patch), select: None, answer: Value::Object(updated) })
    }

    /// `_snapshot_pen`: a library pen a layer starts using travels with the project.
    fn snapshot_pen(&self, p: &mut State, pen: Option<&str>) {
        let Some(pen) = pen.filter(|p| !p.is_empty()) else { return };
        let Some(found) = self.pens.iter().find(|x| x.get("id").and_then(Value::as_str) == Some(pen)) else { return };
        let meta = Arc::make_mut(&mut p.meta);
        let used = meta.entry("pens_used").or_insert_with(|| json!({}));
        if let Some(used) = used.as_object_mut() {
            used.insert(pen.to_string(), found.clone());
        }
    }

    // -- row 2: regenerate ----------------------------------------------------------------

    /// `regenerate_layer(id, params, coalesce)`: generates against the candidate first, so a
    /// failed generation changes nothing.
    pub fn regenerate(&mut self, id: &str, params: Option<Obj>, coalesce: Coalesce) -> Result<Applied, String> {
        let idx = self.state.layer_index(id).ok_or_else(|| format!("unknown layer: '{id}'"))?;
        let layer = self.state.layers[idx].clone();
        let ty = source_type(&layer);
        let Some(gen) = crate::model::generator(&layer).map(String::from).filter(|_| ty == "generator" || ty == "baked") else {
            return Err("layer was not generated; nothing to regenerate".into());
        };
        if gen == axibridge_engine::finish::MODULE {
            return self.regenerate_finish(id, params, coalesce);
        }
        if crate::gesture_route::handles(&gen) {
            return self.regenerate_gesture(id, params, coalesce);
        }
        if !source_ported(&gen) {
            return self.regenerate_door(id, params, coalesce);
        }
        let params = match params {
            Some(params) => Some(Self::completed_source(&gen, params)?),
            None => None,
        };
        let mut candidate = (*layer).clone();
        if let Some(params) = &params {
            let src = candidate.get_mut("source").and_then(Value::as_object_mut).ok_or("source")?;
            src.insert("params".into(), Value::Object(params.clone()));
        }
        let doc = Self::generate(&gen, &Self::effective_gen_params(&candidate)?, self.state.bed())?;
        let mut p = self.state.clone();
        {
            let l = p.layer_mut(idx);
            let src = l.get_mut("source").and_then(Value::as_object_mut).ok_or("source")?;
            if let Some(params) = params {
                src.insert("params".into(), Value::Object(params));
            }
            src.insert("type".into(), json!("generator"));
            src.insert("file".into(), Value::Null);
        }
        p.geometry.insert(id.to_string(), Block::generated(Self::flatten(doc), &gen));
        let answer = Value::Object((*p.layers[idx]).clone());
        self.commit(p, coalesce.key(id));
        Ok(Applied { what: "regenerated", select: None, answer })
    }

    // -- shape ops (`append_shape_op`) ---------------------------------------------------

    /// `append_shape_op(id, op)`: one add or subtract op appended to a shape layer, converting a plain pen or brush
    /// layer into one first (its content becomes the leading ops). One undo step for the conversion and the op; the
    /// new params are generated before anything changes, so a refused op changes nothing.
    pub fn append_shape_op(&mut self, id: &str, op: &Value) -> Result<Applied, String> {
        let idx = self.state.layer_index(id).ok_or_else(|| format!("unknown layer: '{id}'"))?;
        let layer = self.state.layers[idx].clone();
        let gen = if source_type(&layer) == "generator" { crate::model::generator(&layer).map(String::from) } else { None };
        let params = source(&layer).get("params").and_then(Value::as_object).cloned().unwrap_or_default();
        let list = |k: &str| params.get(k).and_then(Value::as_array).cloned().unwrap_or_default();
        let get = |o: &Value, k: &str, d: Value| o.get(k).cloned().unwrap_or(d);
        let new_params = match gen.as_deref() {
            Some("shape") => {
                let mut p = params.clone();
                let mut ops = list("ops");
                ops.push(op.clone());
                p.insert("ops".into(), Value::Array(ops));
                p
            }
            Some("pen") => {
                let mut ops: Vec<Value> = list("subpaths")
                    .iter()
                    .map(|sp| json!({"kind": "pen", "mode": "add", "anchors": get(sp, "anchors", json!([])), "closed": get(sp, "closed", json!(false))}))
                    .collect();
                ops.push(op.clone());
                let mut p = Obj::new();
                p.insert("ops".into(), Value::Array(ops));
                p
            }
            Some("brush") => {
                let mut ops: Vec<Value> = list("strokes")
                    .iter()
                    .map(|s| {
                        let mode = if s.get("mode").and_then(Value::as_str) == Some("erase") { "subtract" } else { "add" };
                        json!({"kind": "brush", "mode": mode, "points": get(s, "points", json!([])), "radius": get(s, "radius", json!(5.0))})
                    })
                    .collect();
                ops.push(op.clone());
                let mut p = Obj::new();
                p.insert("ops".into(), Value::Array(ops));
                p
            }
            other => {
                let what = other.map(String::from).unwrap_or_else(|| source_type(&layer).to_string());
                return Err(format!("only pen, brush and shape layers take shape ops (this layer is {what})"));
            }
        };
        let pv = Value::Object(new_params.clone());
        let doc = Self::generate("shape", &pv, self.state.bed())?;
        let mut p = self.state.clone();
        {
            let l = p.layer_mut(idx);
            let src = l.get_mut("source").and_then(Value::as_object_mut).ok_or("source")?;
            src.insert("type".into(), json!("generator"));
            src.insert("generator".into(), json!("shape"));
            src.insert("file".into(), Value::Null);
            src.insert("params".into(), pv);
            if gen.as_deref() != Some("shape") {
                let label = SourceInfo::get("shape").map(|i| i.label().to_string()).unwrap_or_else(|| "Shape (add/subtract)".into());
                l.insert("name".into(), json!(label));
            }
        }
        p.geometry.insert(id.to_string(), Block::generated(Self::flatten(doc), "shape"));
        let answer = Value::Object((*p.layers[idx]).clone());
        self.commit(p, None);
        Ok(Applied { what: "shape op", select: None, answer })
    }

    // -- row 4: add a generator layer -----------------------------------------------------

    /// `add_generated_layer(module, params)`.
    pub fn add_generator_layer(&mut self, module: &str, params: &Obj) -> Result<Applied, String> {
        if module == axibridge_engine::finish::MODULE {
            return Err("a finish is kept on shapes: select closed shapes and open Layer > Finishes".into());
        }
        if crate::gesture_route::handles(module) {
            return self.add_gesture_layer(module, params);
        }
        if !source_ported(module) {
            return self.add_door_layer(module, params);
        }
        let info = SourceInfo::get(module).ok_or_else(|| format!("unknown source module: '{module}'"))?;
        if module == "mosca"
            || (info.placement_frame() && crate::gesture_route::placement_frame(module, &Value::Object(params.clone())).is_none())
        {
            return Err(format!("{module} is placed by Python; add it in engine mode"));
        }
        let mut params = params.clone();
        if let Some(top) = info.seed_top() {
            if !params.contains_key("seed") {
                let s = (self.seeds)(0, top);
                params.insert("seed".into(), json!(s));
            }
        }
        let params = Self::completed_source(module, params)?;
        let pv = Value::Object(params.clone());
        let doc = Self::generate(module, &pv, self.state.bed())?;
        let (w, h) = (doc.width, doc.height);
        let paths = Self::flatten(doc);
        let placement = self.placement_transform(&info, &params, w, h, &paths);
        let id = self.new_id();
        let layer = complete_layer(
            &json!({
                "id": id,
                "name": info.label(),
                "source": {"type": "generator", "generator": module, "params": pv},
                "transform": placement.to_json(),
                "frame_follow": sequence_driven(&info, &params),
            }),
            None,
        )?;
        let mut p = self.state.clone();
        p.layers.push(Arc::new(layer.clone()));
        p.geometry.insert(id.clone(), Block::generated(paths, module));
        self.commit(p, None);
        Ok(Applied { what: "layer added", select: Some(vec![id]), answer: Value::Object(layer) })
    }

    /// `_placement_transform`: a declared placement frame Rust knows (`gesture_route::placement_frame`) fitted onto
    /// the bed, else centring plus portrait's quarter-turn.
    fn placement_transform(&self, info: &SourceInfo, params: &Obj, w: Option<f64>, h: Option<f64>, paths: &[Path]) -> Affine {
        if info.placement_frame() {
            if let Some(frame) = crate::gesture_route::placement_frame(info.entry.get("id").and_then(Value::as_str).unwrap_or(""), &Value::Object(params.clone())) {
                return door_layer::fit_frame_placement(frame, self.state.view(), self.state.bed());
            }
        }
        let base = match (w, h) {
            (Some(w), Some(h)) if info.has_field("image") && !sequence_driven(info, params) => {
                let bed = self.state.bed();
                Affine { e: (bed.0 - w) / 2.0, f: (bed.1 - h) / 2.0, ..Affine::IDENTITY }
            }
            _ => Affine::IDENTITY,
        };
        if self.state.view() != "portrait" || info.orientation() != Some("geometry") {
            return base;
        }
        let pts: Vec<(f64, f64)> = paths.iter().flat_map(|p| p.points.iter().copied()).collect();
        if pts.is_empty() {
            return base;
        }
        let bed = self.state.bed();
        let turn = Affine { a: 0.0, b: -1.0, c: 1.0, d: 0.0, e: 0.0, f: bed.1 };
        let turned = mul(&turn, &base);
        let pymin = |it: &mut dyn Iterator<Item = f64>| it.fold(f64::INFINITY, |m, v| if v < m { v } else { m });
        let pymax = |it: &mut dyn Iterator<Item = f64>| it.fold(f64::NEG_INFINITY, |m, v| if v > m { v } else { m });
        let xs = [pymin(&mut pts.iter().map(|p| p.0)), pymax(&mut pts.iter().map(|p| p.0))];
        let ys = [pymin(&mut pts.iter().map(|p| p.1)), pymax(&mut pts.iter().map(|p| p.1))];
        let mut corners = Vec::new();
        for x in xs {
            for y in ys {
                corners.push(turned.apply(x, y));
            }
        }
        let cx: Vec<f64> = corners.iter().map(|c| c.0).collect();
        let cy: Vec<f64> = corners.iter().map(|c| c.1).collect();
        Affine { e: turned.e + nudge_onto(&cx, bed.0), f: turned.f + nudge_onto(&cy, bed.1), ..turned }
    }

    // -- rows 5, 6: delete ----------------------------------------------------------------

    /// `_animation_keyframes_for(layer)`: the ids of the keys an animation master owns.
    fn animation_keyframes_for(&self, p: &State, l: &Obj) -> Vec<String> {
        animation_keyframes_for(p, l)
    }

    /// `delete_layers(ids, cascade)`.
    pub fn delete_layers(&mut self, ids: &[String], cascade: bool) -> Result<Applied, String> {
        let mut p = self.state.clone();
        let removed = delete_layers_in(&mut p, ids, cascade)?;
        self.commit(p, None);
        Ok(Applied { what: "deleted", select: None, answer: json!({ "deleted": removed }) })
    }

    /// `delete_selection(targets)`: the targets' layers through `delete_layers`, then the
    /// groups left empty, all one step.
    pub fn delete_targets(&mut self, targets: &[Target]) -> Result<Applied, String> {
        let ts = normalize(&self.state, targets)?;
        if ts.is_empty() {
            return Err("empty selection".into());
        }
        let mut ids: Vec<String> = Vec::new();
        for t in &ts {
            for i in target_layers(&self.state, t)? {
                let id = id_of(&self.state.layers[i]).to_string();
                if !ids.contains(&id) {
                    ids.push(id);
                }
            }
        }
        let mut p = self.state.clone();
        let removed = delete_layers_in(&mut p, &ids, true)?;
        prune_empty_groups(&mut p)?;
        self.commit(p, None);
        Ok(Applied { what: "deleted", select: None, answer: json!({ "removed": removed }) })
    }

    // -- rows 7, 8: duplicate -------------------------------------------------------------

    /// `duplicate_layer(id)`: a complete family, or an owned key copied into its own chain.
    pub fn duplicate_layer(&mut self, id: &str) -> Result<Applied, String> {
        let layer = self.state.layer(id)?.clone();
        let owner = match get_str(&layer, "animation_owner_id") {
            Some(o) => Some(self.state.layer(o)?.clone()),
            None => None,
        };
        if let Some(o) = &owner {
            if chain_keys(o)?.len() >= MAX_CHAIN_KEYS {
                return Err("animation has reached its keyframe limit".into());
            }
        }
        let mut p = self.state.clone();
        let kids = animation_keyframes_for(&p, &layer);
        let copy_id = self.clone_layer(&mut p, &layer, owner.is_none())?;
        let at = p.layer_index(id).unwrap();
        let copy = p.layers.pop().unwrap();
        p.layers.insert(at + 1, copy);
        if !kids.is_empty() {
            let mut dup_ids = Vec::new();
            for k in &kids {
                let kl = p.layer(k)?.clone();
                let kid = self.clone_layer(&mut p, &kl, false)?;
                let ki = p.layer_index(&kid).unwrap();
                p.layer_mut(ki).insert("animation_owner_id".into(), json!(copy_id));
                dup_ids.push(kid);
            }
            let ci = p.layer_index(&copy_id).unwrap();
            set_chain_keys(&mut p, ci, &dup_ids)?;
        } else if let Some(o) = &owner {
            let mut keys = chain_keys(o)?;
            let at = keys.iter().position(|k| k == id).ok_or("key not in its chain")?;
            keys.insert(at + 1, copy_id.clone());
            let oi = p.layer_index(id_of(o)).unwrap();
            set_chain_keys(&mut p, oi, &keys)?;
        }
        normalize_animation_order(&mut p);
        let answer = Value::Object((**p.layers.iter().find(|l| id_of(l) == copy_id).unwrap()).clone());
        self.commit(p, None);
        Ok(Applied { what: "duplicated", select: Some(vec![copy_id]), answer })
    }

    /// `clone(original, independent)` inside `duplicate_layer`: appended at the end of `p`.
    fn clone_layer(&mut self, p: &mut State, original: &Obj, independent: bool) -> Result<String, String> {
        let mut data = original.clone();
        data.shift_remove("id");
        let name = format!("{} copy", get_str(&data, "name").unwrap_or(""));
        data.insert("name".into(), json!(name));
        data.insert("effect_seed".into(), if independent { Value::Null } else { json!(layer_effect_seed(original)) });
        let id = self.new_id();
        data.insert("id".into(), json!(id));
        let mut copy = complete_layer(&Value::Object(data), None)?;
        // `id` was removed and re-added: Python's model puts it first.
        let mut ordered = Obj::new();
        ordered.insert("id".into(), json!(id));
        for (k, v) in std::mem::take(&mut copy) {
            if k != "id" {
                ordered.insert(k, v);
            }
        }
        if let Some(src) = ordered.get_mut("source").and_then(Value::as_object_mut) {
            src.insert("file".into(), Value::Null);
        }
        let geo = p.geometry.get(id_of(original)).cloned().unwrap_or_else(|| Block::new(Vec::new()));
        p.geometry.insert(id.clone(), geo);
        p.layers.push(Arc::new(ordered));
        Ok(id)
    }

    /// `duplicate_selection(targets)`: each selected block copied next to itself.
    pub fn duplicate_targets(&mut self, targets: &[Target]) -> Result<Applied, String> {
        let ts = normalize(&self.state, targets)?;
        if ts.is_empty() {
            return Err("empty selection".into());
        }
        let mut p = self.state.clone();
        let mut ids: HashSet<String> = HashSet::new();
        for t in &ts {
            for i in target_layers(&p, t)? {
                ids.insert(id_of(&p.layers[i]).to_string());
            }
        }
        let mut gids: Vec<String> = Vec::new();
        for g in &p.groups {
            let c = chain(&p, Some(id_of(g)))?;
            if ts.iter().any(|t| t.kind == "group" && c.contains(&t.id)) {
                gids.push(id_of(g).to_string());
            }
        }
        let mut remap: HashMap<String, String> = HashMap::new();
        let mut all: Vec<String> = p.layers.iter().map(|l| id_of(l).to_string()).filter(|i| ids.contains(i)).collect();
        all.extend(gids.iter().cloned());
        for i in all {
            let n = self.new_id();
            remap.insert(i, n);
        }
        let re = |id: Option<&str>| -> Value {
            match id {
                Some(i) => json!(remap.get(i).cloned().unwrap_or_else(|| i.to_string())),
                None => Value::Null,
            }
        };
        let mut newgroups = Vec::new();
        for g in &p.groups {
            if !gids.contains(&id_of(g).to_string()) {
                continue;
            }
            let mut copy = (**g).clone();
            copy.insert("id".into(), json!(remap[id_of(g)]));
            copy.insert("parent_id".into(), re(get_str(g, "parent_id")));
            copy.insert("name".into(), json!(format!("{} copy", get_str(g, "name").unwrap_or(""))));
            newgroups.push(Arc::new(copy));
        }
        p.groups.extend(newgroups);
        let mut copies: HashMap<String, Arc<Obj>> = HashMap::new();
        for l in p.layers.clone() {
            let lid = id_of(&l).to_string();
            if !ids.contains(&lid) {
                continue;
            }
            let mut copy = (*l).clone();
            copy.insert("id".into(), json!(remap[&lid]));
            copy.insert("name".into(), json!(format!("{} copy", get_str(&l, "name").unwrap_or(""))));
            copy.insert("effect_seed".into(), json!(layer_effect_seed(&l)));
            copy.insert("group_id".into(), re(get_str(&l, "group_id")));
            copy.insert("animation_owner_id".into(), re(get_str(&l, "animation_owner_id")));
            if source_type(&l) == "tween" {
                if let Some(Value::Object(params)) = copy.get_mut("source").and_then(|s| s.get_mut("params")) {
                    for k in ["a", "b"] {
                        let v = params.get(k).and_then(Value::as_str).map(String::from);
                        params.insert(k.into(), re(v.as_deref()));
                    }
                    let keys = params.get("keys").and_then(Value::as_array).filter(|k| !k.is_empty()).cloned();
                    if let Some(keys) = keys {
                        params.insert("keys".into(), Value::Array(keys.iter().map(|k| match k.as_str() { Some(s) => re(Some(s)), None => k.clone() }).collect()));
                    }
                }
                for field in ["tween_reference_transforms", "tween_reference_baselines"] {
                    if let Some(Value::Object(m)) = copy.get(field).cloned() {
                        let mut out = Map::new();
                        for (k, v) in m {
                            out.insert(remap.get(&k).cloned().unwrap_or(k), v);
                        }
                        copy.insert(field.into(), Value::Object(out));
                    }
                }
            }
            let geo = p.geometry.get(&lid).cloned().unwrap_or_else(|| Block::new(Vec::new()));
            p.geometry.insert(remap[&lid].clone(), geo);
            copies.insert(lid, Arc::new(copy));
        }
        let mut order: Vec<(usize, Target)> = Vec::new();
        for t in &ts {
            let first = *target_layers(&p, t)?.first().ok_or("empty target")?;
            order.push((first, t.clone()));
        }
        order.sort_by_key(|(i, _)| *i);
        for (_, t) in order.iter().rev() {
            let members = target_layers(&p, t)?;
            let idx = members.iter().max().copied().ok_or("empty target")? + 1;
            let block: Vec<Arc<Obj>> = members.iter().map(|&i| copies[id_of(&p.layers[i])].clone()).collect();
            p.layers.splice(idx..idx, block);
        }
        validate_hierarchy(&p)?;
        let out: Vec<Value> = ts.iter().map(|t| json!({"kind": t.kind, "id": remap[&t.id]})).collect();
        let select = ts.iter().map(|t| remap[&t.id].clone()).collect();
        self.commit(p, None);
        Ok(Applied { what: "duplicated", select: Some(select), answer: json!({ "targets": out }) })
    }

    // -- rows 9, 10, 12, 13, 15: groups ---------------------------------------------------

    /// `_commit_hierarchy`: the candidate is validated, then committed.
    fn commit_hierarchy(&mut self, p: State) -> Result<(), String> {
        validate_hierarchy(&p)?;
        self.commit(p, None);
        Ok(())
    }

    /// `create_group(targets, name)`.
    pub fn group_targets(&mut self, targets: &[Target], name: &str) -> Result<Applied, String> {
        let ts = normalize(&self.state, targets)?;
        if ts.is_empty() {
            return Err("select neighboring items to group".into());
        }
        let pid = parent(&self.state, &ts[0])?;
        for t in &ts {
            if parent(&self.state, t)? != pid {
                return Err("group only consecutive siblings".into());
            }
        }
        let order = siblings(&self.state, pid.as_deref())?;
        let mut indices = Vec::new();
        for t in &ts {
            indices.push(order.iter().position(|o| o == t).ok_or("group only consecutive siblings")?);
        }
        indices.sort();
        if indices.iter().enumerate().any(|(k, &i)| i != indices[0] + k) {
            return Err("group only consecutive siblings".into());
        }
        let mut p = self.state.clone();
        let gid = self.new_id();
        let g = complete_group(&json!({"id": gid, "name": name, "parent_id": pid}), None)?;
        // `LayerGroup(name=..., parent_id=...)`: the model's field order.
        p.groups.push(Arc::new(g.clone()));
        for t in &ts {
            if t.kind == "group" {
                let gi = p.group_index(&t.id).unwrap();
                Arc::make_mut(&mut p.groups[gi]).insert("parent_id".into(), json!(gid));
            } else {
                for i in target_layers(&p, t)? {
                    p.layer_mut(i).insert("group_id".into(), json!(gid));
                }
            }
        }
        self.commit_hierarchy(p)?;
        Ok(Applied { what: "grouped", select: Some(vec![gid]), answer: json!({ "group": Value::Object(g) }) })
    }

    /// `update_group(gid, patch)`.
    pub fn patch_group(&mut self, gid: &str, patch: &Obj) -> Result<Applied, String> {
        if patch.keys().any(|k| !["name", "visible", "transform"].contains(&k.as_str())) {
            return Err("use reparent for group membership".into());
        }
        let mut p = self.state.clone();
        let old = group(&p, gid)?.clone();
        let mut data = old.clone();
        for (k, v) in patch {
            data.insert(k.clone(), v.clone());
        }
        let mut updated = complete_group(&Value::Object(data), None)?;
        if patch.contains_key("visible") {
            updated.insert("inherited_visible".into(), json!(true));
        }
        let gi = p.group_index(gid).unwrap();
        p.groups[gi] = Arc::new(updated);
        self.commit_hierarchy(p)?;
        let what = if patch.len() == 1 && patch.contains_key("visible") { "visibility" } else if patch.len() == 1 && patch.contains_key("name") { "renamed" } else { "stored" };
        Ok(Applied { what, select: None, answer: json!({}) })
    }

    /// `ungroup_selection(targets)`.
    pub fn ungroup_targets(&mut self, targets: &[Target]) -> Result<Applied, String> {
        let ts = normalize(&self.state, targets)?;
        if ts.is_empty() || ts.iter().any(|t| t.kind != "group") {
            return Err("select groups to ungroup".into());
        }
        let frames = frames_before(&self.state)?;
        let mut p = self.state.clone();
        let mut result: Vec<Target> = Vec::new();
        for target in &ts {
            let g = group(&p, &target.id)?.clone();
            let gt = transform(&g);
            let gvis = get_bool(&g, "visible", true) && get_bool(&g, "inherited_visible", true);
            let gparent = g.get("parent_id").cloned().unwrap_or(Value::Null);
            let children = siblings(&p, Some(&target.id))?;
            result.extend(children.iter().cloned());
            for t in &children {
                if t.kind == "group" {
                    let ci = p.group_index(&t.id).unwrap();
                    let child = Arc::make_mut(&mut p.groups[ci]);
                    let ct = mul(&gt, &transform(child));
                    child.insert("transform".into(), ct.to_json());
                    let iv = get_bool(child, "inherited_visible", true) && gvis;
                    child.insert("inherited_visible".into(), json!(iv));
                    child.insert("parent_id".into(), gparent.clone());
                } else {
                    for i in target_layers(&p, t)? {
                        let l = p.layer_mut(i);
                        if source_type(l) != "tween" {
                            let lt = mul(&gt, &transform(l));
                            l.insert("transform".into(), lt.to_json());
                        }
                        let iv = get_bool(l, "inherited_visible", true) && gvis;
                        l.insert("inherited_visible".into(), json!(iv));
                        l.insert("group_id".into(), gparent.clone());
                    }
                }
            }
            let gi = p.group_index(&target.id).unwrap();
            p.groups.remove(gi);
        }
        preserve_frames(&mut p, &frames)?;
        self.commit_hierarchy(p)?;
        let select = result.iter().map(|t| t.id.clone()).collect();
        Ok(Applied { what: "ungrouped", select: Some(select), answer: json!({ "targets": result.iter().map(Target::to_json).collect::<Vec<_>>() }) })
    }

    /// `transform_selection(targets, delta)`.
    pub fn transform_targets(&mut self, targets: &[Target], delta: &Value) -> Result<Applied, String> {
        let delta = Affine::from_json(delta)?;
        inverse(&delta)?;
        let ts = normalize(&self.state, targets)?;
        if ts.is_empty() {
            return Err("empty selection".into());
        }
        let mut p = self.state.clone();
        for t in &ts {
            if t.kind == "group" {
                let gi = p.group_index(&t.id).ok_or_else(|| format!("unknown group: {}", t.id))?;
                let pw = world(&p, get_str(&p.groups[gi], "parent_id"))?;
                let gtf = mul(&mul(&mul(&inverse(&pw)?, &delta), &pw), &transform(&p.groups[gi]));
                Arc::make_mut(&mut p.groups[gi]).insert("transform".into(), gtf.to_json());
            } else {
                let i = p.layer_index(&t.id).ok_or_else(|| format!("unknown layer: '{}'", t.id))?;
                let l = p.layers[i].clone();
                let lt = transform(&l);
                if source_type(&l) == "tween" {
                    let base = mul(&inverse(&lt)?, &mul(&world(&p, group_id(&l))?, &lt));
                    let conjugated = mul(&inverse(&lt)?, &mul(&delta, &lt));
                    let tit = crate::model::affine_field(&l, "tween_input_transform");
                    let new = mul(&inverse(&base)?, &mul(&conjugated, &mul(&base, &tit)));
                    inverse(&new)?;
                    p.layer_mut(i).insert("tween_input_transform".into(), new.to_json());
                } else {
                    let pw = world(&p, group_id(&l))?;
                    let new = mul(&mul(&mul(&inverse(&pw)?, &delta), &pw), &lt);
                    inverse(&new)?;
                    p.layer_mut(i).insert("transform".into(), new.to_json());
                }
            }
        }
        self.commit_hierarchy(p)?;
        Ok(Applied { what: "placement", select: None, answer: json!({ "targets": ts.iter().map(Target::to_json).collect::<Vec<_>>() }) })
    }

    /// `reparent_selection(targets, parent_id, before_id)`.
    pub fn reparent_targets(&mut self, targets: &[Target], parent_id: Option<&str>, before_id: Option<&str>) -> Result<Applied, String> {
        let parent_id = parent_id.filter(|s| !s.is_empty());
        let before_id = before_id.filter(|s| !s.is_empty());
        let ts = normalize(&self.state, targets)?;
        if ts.is_empty() {
            return Err("empty selection".into());
        }
        if let Some(pid) = parent_id {
            group(&self.state, pid)?;
            let c = chain(&self.state, Some(pid))?;
            if ts.iter().any(|t| t.kind == "group" && c.contains(&t.id)) {
                return Err("group cycle".into());
            }
        }
        let frames = frames_before(&self.state)?;
        let mut p = self.state.clone();
        let dest = world(&p, parent_id)?;
        let mut moved: HashSet<String> = HashSet::new();
        for t in &ts {
            for i in target_layers(&p, t)? {
                moved.insert(id_of(&p.layers[i]).to_string());
            }
        }
        let block_ids: Vec<String> = p.layers.iter().map(|l| id_of(l).to_string()).filter(|i| moved.contains(i)).collect();
        let pid_value = parent_id.map(|s| json!(s)).unwrap_or(Value::Null);
        for t in &ts {
            if t.kind == "group" {
                let old_world = world(&p, Some(&t.id))?;
                let gi = p.group_index(&t.id).unwrap();
                let g = Arc::make_mut(&mut p.groups[gi]);
                g.insert("parent_id".into(), pid_value.clone());
                g.insert("transform".into(), mul(&inverse(&dest)?, &old_world).to_json());
            } else {
                for i in target_layers(&p, t)? {
                    let l = p.layers[i].clone();
                    let old_world = mul(&world(&p, group_id(&l))?, &transform(&l));
                    let lm = p.layer_mut(i);
                    if source_type(&l) != "tween" {
                        lm.insert("transform".into(), mul(&inverse(&dest)?, &old_world).to_json());
                    }
                    lm.insert("group_id".into(), pid_value.clone());
                }
            }
        }
        let block: Vec<Arc<Obj>> = block_ids.iter().map(|id| p.layers[p.layer_index(id).unwrap()].clone()).collect();
        let remaining: Vec<Arc<Obj>> = p.layers.iter().filter(|l| !moved.contains(id_of(l))).cloned().collect();
        let idx = if let Some(before) = before_id {
            let target = siblings(&p, parent_id)?.into_iter().find(|t| t.id == before);
            let Some(target) = target.filter(|_| !ts.iter().any(|t| t.id == before)) else {
                return Err("invalid reorder destination".into());
            };
            let first_i = *target_layers(&p, &target)?.first().ok_or("invalid reorder destination")?;
            let first = id_of(&p.layers[first_i]).to_string();
            remaining.iter().position(|l| id_of(l) == first).ok_or("invalid reorder destination")?
        } else if let Some(pid) = parent_id {
            let ids: HashSet<String> = descendants(&p, pid)?.into_iter().map(|i| id_of(&p.layers[i]).to_string()).filter(|i| !moved.contains(i)).collect();
            remaining.iter().enumerate().filter(|(_, l)| ids.contains(id_of(l))).map(|(i, _)| i + 1).max().unwrap_or(remaining.len())
        } else {
            remaining.len()
        };
        let mut layers = remaining[..idx].to_vec();
        layers.extend(block);
        layers.extend(remaining[idx..].iter().cloned());
        p.layers = layers;
        prune_empty_groups(&mut p)?;
        preserve_frames(&mut p, &frames)?;
        self.commit_hierarchy(p)?;
        let select = ts.iter().map(|t| t.id.clone()).collect();
        Ok(Applied { what: "moved", select: Some(select), answer: json!({ "targets": ts.iter().map(Target::to_json).collect::<Vec<_>>() }) })
    }

    // -- row 14: reorder ------------------------------------------------------------------

    /// `reorder_layers(ids)`.
    pub fn reorder_layers(&mut self, ordered: &[String]) -> Result<Applied, String> {
        let mut a: Vec<&str> = ordered.iter().map(String::as_str).collect();
        let mut b: Vec<&str> = self.state.layers.iter().map(|l| id_of(l)).collect();
        a.sort();
        b.sort();
        if a != b {
            return Err("order must contain exactly the current layer ids".into());
        }
        let mut p = self.state.clone();
        let by_id: HashMap<&str, Arc<Obj>> = self.state.layers.iter().map(|l| (id_of(l), l.clone())).collect();
        p.layers = ordered.iter().map(|i| by_id[i.as_str()].clone()).collect();
        normalize_animation_order(&mut p);
        validate_hierarchy(&p)?;
        self.commit(p, None);
        Ok(Applied { what: "reordered", select: None, answer: json!({ "ids": self.state.layers.iter().map(|l| id_of(l)).collect::<Vec<_>>() }) })
    }

    // -- project settings (`PUT /api/project`) -------------------------------------------

    /// `update_project(patch)` behind `ProjectPatch`: `name`, `guide`, `plot_options`, and
    /// `view`, which re-orients every live geometry-oriented generator layer (`set_view`).
    /// Nothing to change is no step, as in Python.
    pub fn update_project(&mut self, patch: &Obj) -> Result<Applied, String> {
        let mut values = Obj::new();
        for k in ["name", "guide", "plot_options"] {
            match patch.get(k) {
                None | Some(Value::Null) => {}
                Some(v) => {
                    let v = match k {
                        "name" => json!(v.as_str().ok_or("name: Input should be a valid string")?),
                        "guide" => crate::model::complete_guide(Some(v))?,
                        _ => crate::model::complete_plot_options(Some(v))?,
                    };
                    values.insert(k.into(), v);
                }
            }
        }
        let view = patch
            .get("view")
            .and_then(Value::as_str)
            .filter(|v| (*v == "portrait" || *v == "landscape") && *v != self.state.view())
            .map(String::from);
        if values.is_empty() && view.is_none() {
            return Ok(Applied { what: "project", select: None, answer: json!({}) });
        }
        let mut p = self.state.clone();
        {
            let meta = Arc::make_mut(&mut p.meta);
            for (k, v) in values {
                meta.insert(k, v);
            }
        }
        if let Some(view) = view {
            let old = p.view().to_string();
            let mut step = Affine { a: 0.0, b: -1.0, c: 1.0, d: 0.0, e: 0.0, f: p.bed().1 };
            if old == "portrait" {
                step = invert(&step)?;
            }
            for i in 0..p.layers.len() {
                let l = p.layers[i].clone();
                if source_type(&l) != "generator" {
                    continue;
                }
                let Some(info) = crate::model::generator(&l).and_then(SourceInfo::get) else { continue };
                if info.orientation() != Some("geometry") {
                    continue;
                }
                let delta = if info.placement_frame() { self.frame_view_delta(&l, &old, &view)? } else { step };
                let t = mul(&delta, &transform(&l));
                p.layer_mut(i).insert("transform".into(), t.to_json());
            }
            Arc::make_mut(&mut p.meta).insert("view".into(), json!(view));
        }
        self.commit(p, None);
        Ok(Applied { what: "project", select: None, answer: json!({}) })
    }

    /// `Session.set_bed(width, height)` behind `POST /api/project/bed`: the bed the document is
    /// made for, one undo step. It changes the bed only: no layer moves or scales, nothing
    /// regenerates (a hand-drawn source clamps to the new bed when it next generates). The same
    /// bed is no step; a side outside 10..1200 mm is refused before anything changes.
    pub fn set_bed(&mut self, width: f64, height: f64) -> Result<Applied, String> {
        let bed = crate::model::complete_bed(Some(&json!({"width": width, "height": height})))?;
        let (w, h) = (bed["width"].as_f64().unwrap_or(width), bed["height"].as_f64().unwrap_or(height));
        if (w, h) == self.state.bed() {
            return Ok(Applied { what: "bed", select: None, answer: json!({}) });
        }
        let mut p = self.state.clone();
        Arc::make_mut(&mut p.meta).insert("bed".into(), bed.clone());
        self.commit(p, None);
        Ok(Applied { what: "bed", select: None, answer: json!({"bed": bed}) })
    }

    // -- row 17: assets (outside history) -------------------------------------------------

    /// `asset_store.put(name, bytes)`: not an undo step, as in Python. The engine's store is
    /// process-wide (risk H4): callers serialise this against running resolves.
    pub fn put_asset(&mut self, name: &str, bytes: Vec<u8>) {
        let bytes = Arc::new(bytes);
        self.assets.insert(name.to_string(), Asset::held(bytes.clone()));
        axibridge_engine::image::assets::store().put(name, (*bytes).clone());
    }
}

/// `_sequence_driven(generator, params)`.
fn sequence_driven(info: &SourceInfo, params: &Obj) -> bool {
    if !info.has_field("frame") {
        return false;
    }
    match params.get("image").and_then(Value::as_str) {
        Some(image) => axibridge_engine::image::assets::store().is_sequence(image),
        None => false,
    }
}

/// `_nudge_onto(coords, extent)`.
fn nudge_onto(coords: &[f64], extent: f64) -> f64 {
    let lo = coords.iter().copied().fold(f64::INFINITY, |m, v| if v < m { v } else { m });
    let hi = coords.iter().copied().fold(f64::NEG_INFINITY, |m, v| if v > m { v } else { m });
    if hi - lo > extent {
        return (extent - (lo + hi)) / 2.0;
    }
    if lo < 0.0 {
        return -lo;
    }
    if hi > extent {
        return extent - hi;
    }
    0.0
}

/// The status word for a layer patch (`edits.rs` `word_of_patch`).
fn word_of_patch(patch: &Obj) -> &'static str {
    let only = |k: &str| patch.len() == 1 && patch.contains_key(k)
        || (patch.len() == 2 && k == "visible" && patch.contains_key("visible") && patch.contains_key("inherited_visible"));
    if only("name") {
        "renamed"
    } else if only("visible") {
        "visibility"
    } else if only("transform") {
        "placement"
    } else if only("pen_id") {
        "pen"
    } else if only("effects") {
        "effects"
    } else if patch.keys().all(|k| MASTER_OCCLUSION.contains(&k.as_str()) || k == "draw") {
        "occlusion"
    } else {
        "stored"
    }
}

/// `_animation_keyframes_for(layer)`: the keys a master owns, by id, or none.
pub fn animation_keyframes_for(p: &State, l: &Obj) -> Vec<String> {
    if source_type(l) != "tween" {
        return Vec::new();
    }
    let mut out = Vec::new();
    for r in tween_refs(l) {
        let Some(id) = r.as_str() else { return Vec::new() };
        let Some(k) = p.layer_index(id) else { return Vec::new() };
        if get_str(&p.layers[k], "animation_owner_id") != Some(id_of(l)) {
            return Vec::new();
        }
        out.push(id.to_string());
    }
    out
}

/// `_chain_keys(layer)`
fn chain_keys(l: &Obj) -> Result<Vec<String>, String> {
    if source_type(l) != "tween" {
        return Err("not an interpolation layer".into());
    }
    Ok(tween_ref_ids(l))
}

/// `_set_chain_keys(layer, keys)`: two keys are stored as a plain pair.
fn set_chain_keys(p: &mut State, i: usize, keys: &[String]) -> Result<(), String> {
    let l = p.layer_mut(i);
    let src = l.get_mut("source").and_then(Value::as_object_mut).ok_or("source")?;
    let mut params = src.get("params").and_then(Value::as_object).cloned().unwrap_or_default();
    params.insert("keys".into(), if keys.len() > 2 { json!(keys) } else { json!([]) });
    params.insert("a".into(), json!(keys[0]));
    params.insert("b".into(), json!(keys[keys.len() - 1]));
    src.insert("params".into(), complete_tween_params(&params)?);
    Ok(())
}

/// `_restore_animation_key(master, survivor)`.
fn restore_animation_key(p: &mut State, master_id: &str, survivor_id: &str) -> Result<(), String> {
    let master = p.layer(master_id)?.clone();
    let (input, refs) = crate::groups::tween_frames(p, &master)?;
    let si = p.layer_index(survivor_id).ok_or("survivor")?;
    let survivor = p.layers[si].clone();
    let rf = refs.iter().find(|(k, _)| k == survivor_id).map(|(_, a)| *a).ok_or_else(|| format!("'{survivor_id}'"))?;
    let t = mul(&inverse(&world(p, group_id(&survivor))?)?, &mul(&transform(&master), &mul(&input, &rf)));
    {
        let s = p.layer_mut(si);
        s.insert("transform".into(), t.to_json());
        for k in ["inherited_visible", "visible", "name", "draw"] {
            s.insert(k.into(), master.get(k).cloned().unwrap_or(Value::Null));
        }
        s.insert("animation_owner_id".into(), Value::Null);
        for k in MASTER_OCCLUSION {
            s.insert(k.into(), master.get(k).cloned().unwrap_or(Value::Null));
        }
    }
    let moved = p.layers.remove(si);
    let mi = p.layer_index(master_id).unwrap();
    p.layers.insert(mi, moved);
    for di in 0..p.layers.len() {
        let d = p.layers[di].clone();
        if source_type(&d) != "tween" || id_of(&d) == master_id {
            continue;
        }
        let refs = tween_refs(&d);
        if refs.iter().any(|r| r.as_str() == Some(master_id)) {
            let keys: Vec<String> = refs.iter().map(|r| if r.as_str() == Some(master_id) { survivor_id.to_string() } else { r.as_str().unwrap_or("").to_string() }).collect();
            set_chain_keys(p, di, &keys)?;
        }
    }
    Ok(())
}

/// `delete_layers(ids, cascade)` on a candidate; returns the removed ids in drawing order.
fn delete_layers_in(p: &mut State, ids: &[String], cascade: bool) -> Result<Vec<String>, String> {
    let mut direct: HashSet<String> = HashSet::new();
    for i in ids {
        direct.insert(id_of(p.layer(i)?).to_string());
    }
    let mut doomed = direct.clone();
    let tween_ids = |p: &State| -> Vec<String> { p.layers.iter().filter(|l| source_type(l) == "tween").map(|l| id_of(l).to_string()).collect() };
    let families: Vec<(String, Vec<String>)> =
        tween_ids(p).into_iter().map(|t| { let kids = animation_keyframes_for(p, p.layer(&t).unwrap()); (t, kids) }).collect();
    let family = |id: &str| families.iter().find(|(t, _)| t == id).map(|(_, k)| k.clone()).unwrap_or_default();
    if !cascade {
        for tw in tween_ids(p) {
            let l = p.layer(&tw)?;
            if !doomed.contains(&tw) && family(&tw).is_empty() && tween_ref_ids(l).iter().any(|k| doomed.contains(k)) {
                return Err("layer is referenced by interpolation layer".into());
            }
        }
    }
    for (mid, kids) in &families {
        if kids.is_empty() {
            continue;
        }
        if direct.contains(mid) {
            doomed.extend(kids.iter().cloned());
        } else if kids.iter().any(|k| direct.contains(k)) {
            let remaining: Vec<String> = kids.iter().filter(|k| !direct.contains(*k)).cloned().collect();
            if remaining.len() >= 2 {
                let mi = p.layer_index(mid).unwrap();
                set_chain_keys(p, mi, &remaining)?;
            } else {
                doomed.insert(mid.clone());
                if let Some(first) = remaining.first() {
                    restore_animation_key(p, mid, first)?;
                }
            }
        }
    }
    if cascade {
        loop {
            let before = doomed.clone();
            for tw in tween_ids(p) {
                let l = p.layer(&tw)?;
                if tween_refs(l).iter().any(|k| k.as_str().is_some_and(|k| doomed.contains(k))) {
                    doomed.insert(tw.clone());
                }
                if doomed.contains(&tw) {
                    for k in family(&tw) {
                        if p.layer(&k).ok().and_then(|kl| get_str(kl, "animation_owner_id")) == Some(tw.as_str()) {
                            doomed.insert(k);
                        }
                    }
                }
            }
            if before == doomed {
                break;
            }
        }
    }
    let removed: Vec<String> = p.layers.iter().map(|l| id_of(l).to_string()).filter(|i| doomed.contains(i)).collect();
    p.layers.retain(|l| !doomed.contains(id_of(l)));
    for id in &removed {
        p.geometry.remove(id);
    }
    normalize_animation_order(p);
    prune_empty_groups(p)?;
    Ok(removed)
}

/// Geometry handle for callers (the resolver, the app).
pub fn geometry_of(p: &State, id: &str) -> Option<Geo> {
    p.geometry.get(id).cloned()
}

/// The native pen tools' gestures as the app sends them (native/app/src/pen.rs): each is one of the operations
/// above, never one of its own, and each gesture is one undo step.
#[cfg(test)]
mod pen_tests {
    use super::*;

    fn obj(v: Value) -> Obj {
        v.as_object().cloned().unwrap()
    }

    fn corner(x: f64, y: f64) -> Value {
        json!({"x": x, "y": y, "in_handle": null, "out_handle": null, "join": "corner"})
    }

    fn sub(anchors: Vec<Value>, closed: bool) -> Value {
        json!({"anchors": anchors, "closed": closed})
    }

    fn empty() -> Document {
        Document::new(State::from_python_json(&json!({"name": "pen"})).unwrap())
    }

    fn points(d: &Document, id: &str) -> usize {
        d.state().geometry[id].paths.iter().map(|p| p.points.len()).sum()
    }

    #[test]
    fn a_path_a_bend_and_a_continued_line_are_one_undo_step_each() {
        let mut d = empty();
        let three = sub(vec![corner(20.0, 20.0), corner(80.0, 20.0), corner(80.0, 70.0)], false);
        // A finished path with nothing selected: a new pen layer, placed as drawn.
        let added = d.add_generator_layer("pen", &obj(json!({"subpaths": [three.clone()]}))).unwrap();
        let id = added.select.unwrap()[0].clone();
        assert_eq!(transform(&d.state().layers[0]), Affine::IDENTITY);
        let straight = points(&d, &id);
        assert_eq!(straight, 3, "three corners flatten to their three anchors");
        let rev = d.rev();
        // A bend: the coalesced run of one gesture, live on every move.
        for k in 1..=5 {
            let bent = json!({"x": 80.0, "y": 20.0, "in_handle": [-4.0 * k as f64, -6.0], "out_handle": [4.0 * k as f64, 6.0], "join": "symmetric"});
            let params = obj(json!({"subpaths": [sub(vec![corner(20.0, 20.0), bent, corner(80.0, 70.0)], false)], "flatten_tol": 0.05}));
            d.regenerate(&id, Some(params), Coalesce::Token("pen-1".into())).unwrap();
        }
        assert_eq!(d.rev(), rev + 5, "every move is a revision");
        assert!(points(&d, &id) > straight, "the bend is a curve");
        // A second gesture is a step of its own.
        let moved = obj(json!({"subpaths": [sub(vec![corner(25.0, 20.0), corner(80.0, 20.0), corner(80.0, 70.0)], false)]}));
        d.regenerate(&id, Some(moved), Coalesce::Token("pen-2".into())).unwrap();
        d.undo().unwrap();
        assert!(points(&d, &id) > straight, "undo takes back the move, not the bend");
        d.undo().unwrap();
        assert_eq!(points(&d, &id), straight, "one undo takes back the whole bend");
        d.undo().unwrap();
        assert!(d.state().layers.is_empty(), "undo to nothing");
        assert!(!d.can_undo());
        d.redo().unwrap();
        d.redo().unwrap();
        assert!(points(&d, &id) > straight, "redo brings the bend back whole");
        // Continuing the line (its subpath replaced, closed) and a path appended: one step each, no coalesce.
        let closed = sub(vec![corner(20.0, 20.0), corner(80.0, 20.0), corner(80.0, 70.0), corner(20.0, 70.0)], true);
        d.regenerate(&id, Some(obj(json!({"subpaths": [closed.clone()]}))), Coalesce::No).unwrap();
        assert!(d.state().geometry[&id].paths[0].filled, "a closed subpath is a filled path");
        let two = obj(json!({"subpaths": [closed, sub(vec![corner(100.0, 100.0), corner(150.0, 120.0)], false)]}));
        d.regenerate(&id, Some(two), Coalesce::No).unwrap();
        assert_eq!(d.state().geometry[&id].paths.len(), 2);
        d.undo().unwrap();
        assert_eq!(d.state().geometry[&id].paths.len(), 1);
    }

    #[test]
    fn a_stroke_appended_to_a_drawing_layer_is_one_undo_step() {
        let mut d = empty();
        let stroke = |y: f64| json!([[10.0, y, 0.0], [40.0, y + 5.0, 0.12], [70.0, y, 0.31]]);
        let added = d.add_generator_layer("drawing", &obj(json!({"strokes": [stroke(30.0)]}))).unwrap();
        let id = added.select.unwrap()[0].clone();
        assert_eq!(d.state().geometry[&id].paths.len(), 1);
        let mut params = obj(d.state().layers[0]["source"]["params"].clone());
        params.insert("strokes".into(), json!([stroke(30.0), stroke(60.0)]));
        d.regenerate(&id, Some(params), Coalesce::No).unwrap();
        assert_eq!(d.state().geometry[&id].paths.len(), 2);
        d.undo().unwrap();
        assert_eq!(d.state().geometry[&id].paths.len(), 1, "undo takes back one stroke");
    }

    #[test]
    fn a_refused_pen_edit_leaves_no_step() {
        let mut d = empty();
        let added = d.add_generator_layer("pen", &obj(json!({"subpaths": [sub(vec![corner(1.0, 1.0), corner(2.0, 2.0)], false)]}))).unwrap();
        let id = added.select.unwrap()[0].clone();
        let rev = d.rev();
        let bad = obj(json!({"subpaths": [{"anchors": [{"x": 1.0}], "closed": false}]}));
        assert!(d.regenerate(&id, Some(bad), Coalesce::Token("pen-9".into())).is_err());
        assert_eq!(d.rev(), rev);
        d.undo().unwrap();
        assert!(d.state().layers.is_empty(), "the refused edit made no step");
    }

    #[test]
    fn a_shape_op_converts_a_pen_layer_in_one_step_and_a_refused_one_changes_nothing() {
        let mut d = empty();
        let square = |x: f64, y: f64, w: f64| vec![corner(x, y), corner(x + w, y), corner(x + w, y + w), corner(x, y + w)];
        let added = d.add_generator_layer("pen", &obj(json!({"subpaths": [sub(square(10.0, 10.0, 40.0), true)]}))).unwrap();
        let id = added.select.unwrap()[0].clone();
        let bite = json!({"kind": "pen", "mode": "subtract", "anchors": square(20.0, 20.0, 10.0), "closed": true});
        d.append_shape_op(&id, &bite).unwrap();
        let l = &d.state().layers[0];
        assert_eq!(l["source"]["generator"], json!("shape"));
        assert_eq!(l["source"]["params"]["ops"].as_array().unwrap().len(), 2);
        assert_eq!(d.state().geometry[&id].paths.len(), 2, "the mass and its hole");
        d.undo().unwrap();
        assert_eq!(d.state().layers[0]["source"]["generator"], json!("pen"), "one undo takes back the conversion too");
        let rect = d.add_generator_layer("rectangle", &obj(json!({"width": 20, "height": 10}))).unwrap().select.unwrap()[0].clone();
        let rev = d.rev();
        assert!(d.append_shape_op(&rect, &bite).unwrap_err().contains("only pen, brush and shape layers"));
        assert!(d.append_shape_op(&id, &json!({"kind": "pen", "mode": "nibble", "anchors": []})).is_err());
        assert_eq!(d.rev(), rev);
    }
}

#[cfg(test)]
mod bed_tests {
    use super::*;

    fn obj(v: Value) -> Obj {
        v.as_object().cloned().unwrap()
    }

    fn stroke() -> Value {
        json!({"strokes": [[[10.0, 10.0, 0.0], [550.0, 400.0, 0.5]]], "smooth": 0})
    }

    fn last_point(d: &Document, id: &str) -> (f64, f64) {
        *d.state().geometry[id].paths[0].points.last().unwrap()
    }

    #[test]
    fn a_document_without_a_bed_is_on_the_default_bed_and_keeps_it_through_a_round_trip() {
        let old = State::from_stored(&json!({"name": "old", "layers": [], "groups": []})).unwrap();
        assert_eq!(old.bed(), (300.0, 218.0));
        assert_eq!(old.to_python_json()["bed"], json!({"width": 300.0, "height": 218.0}));
        let imported = State::from_python_json(&json!({"name": "imported"})).unwrap();
        assert_eq!(imported.to_python_json()["bed"], json!({"width": 300.0, "height": 218.0}));
        let a2 = State::from_python_json(&json!({"bed": {"width": 594, "height": 420}})).unwrap();
        assert_eq!(a2.bed(), (594.0, 420.0));
        let back = State::from_stored(&a2.to_python_json()).unwrap();
        assert_eq!(back.bed(), (594.0, 420.0));
        assert_eq!(back.to_python_json(), a2.to_python_json());
        assert!(State::from_python_json(&json!({"bed": {"width": 5000, "height": 420}})).is_err());
        let keys: Vec<String> = a2.to_python_json().as_object().unwrap().keys().cloned().collect();
        assert_eq!(keys.last().map(String::as_str), Some("bed"), "Python's field order: bed after staging");
    }

    #[test]
    fn set_bed_is_one_undo_step_and_moves_nothing() {
        let mut d = Document::new(State::from_python_json(&json!({"name": "bed"})).unwrap());
        let added = d.add_generator_layer("drawing", &obj(stroke())).unwrap();
        let id = added.select.unwrap()[0].clone();
        assert_eq!(last_point(&d, &id), (300.0, 218.0), "clamped to the default bed");
        let transform_before = transform(&d.state().layers[0]);
        let rev = d.rev();
        d.set_bed(594.0, 420.0).unwrap();
        assert_eq!(d.state().bed(), (594.0, 420.0));
        assert!(d.rev() > rev);
        assert_eq!(transform(&d.state().layers[0]), transform_before, "no layer moves");
        assert_eq!(last_point(&d, &id), (300.0, 218.0), "nothing regenerates");
        let rev = d.rev();
        d.set_bed(594.0, 420.0).unwrap();
        assert_eq!(d.rev(), rev, "the same bed is no step");
        assert!(d.set_bed(5.0, 420.0).is_err());
        assert_eq!(d.rev(), rev);
        d.regenerate(&id, Some(obj(stroke())), Coalesce::No).unwrap();
        assert_eq!(last_point(&d, &id), (550.0, 400.0), "a regenerate clamps to the new bed");
        assert!(!source(&d.state().layers[0]).get("params").unwrap().as_object().unwrap().contains_key("bed_width"),
                "the bed is never stored in the params");
        d.undo().unwrap();
        d.undo().unwrap();
        assert_eq!(d.state().bed(), (300.0, 218.0));
        d.redo().unwrap();
        assert_eq!(d.state().bed(), (594.0, 420.0));
    }

    #[test]
    fn set_bed_replays_from_the_op_vocabulary() {
        let mut d = Document::new(State::from_python_json(&json!({"name": "bed"})).unwrap());
        crate::replay::apply(&mut d, &json!({"op": "set_bed", "width": 420.0, "height": 297.0})).unwrap();
        assert_eq!(d.state().bed(), (420.0, 297.0));
        assert_eq!(crate::http::op_of("POST", "/api/project/bed", &json!({"width": 594, "height": 420})).unwrap()["op"], json!("set_bed"));
    }
}
