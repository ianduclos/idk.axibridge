//! A project folder, loaded the way `project_io.load_project` loads it, and
//! resolved the way `Session.resolved()` resolves it, with no Python.
//!
//! * `project.json` is normalised to what `Project.model_validate_json` then
//!   `model_dump(mode="json")` would give the compositor: the paper guide's
//!   default (A4 at the origin) when the file has none, the legacy
//!   `occlusion_group` migration (in [`compose::Project::from_json`]), and
//!   `Project._animation_families`: old Animate families adopted by their
//!   tween (keys named `"<owner> ▸ A"`, hidden, referenced once, no explicit
//!   owner field), every owned key forced invisible, and
//!   `normalize_animation_order` (owned keys placed under their owner, in
//!   reverse key order). Validation-only checks (`validate_hierarchy`) are
//!   not repeated: a project Python refuses to load is out of scope.
//! * geometry per layer is `_load_layer_geometry`: the layer's `source.file`
//!   (every generator / baked / tween layer has its `sources/gen-<id>.svg`
//!   snapshot; svg layers their upload) read with [`crate::svg::read_svg`],
//!   `svg_layer` selecting one layer of it. Python's load does NOT re-run
//!   generators: the snapshot is the geometry ("loading prefers the
//!   snapshot"), so neither does this.
//! * pens: `Session.pens()` with an empty machine pen library is the
//!   project's `pens_used`; a library can be merged over it.
//! * assets: the folder's `assets/` (every file, as the store loads them).

use std::collections::HashMap;
use std::path::{Path as FsPath, PathBuf};

use serde_json::Value;

use crate::compose::{self, Resolve};
use crate::geom::Path;

pub struct LoadedProject {
    /// the normalised project JSON (the compositor's input)
    pub json: Value,
    pub project: compose::Project,
    /// source geometry per layer id, as `load_project` returns it
    pub geometry: HashMap<String, Vec<Path>>,
    /// layers whose source file this reader refused: (layer id, why)
    pub unreadable: Vec<(String, String)>,
    /// pen id -> line diameter (mm)
    pub diameters: HashMap<String, f64>,
    pub assets_dir: Option<PathBuf>,
}

/// `name[:-4]` on a Python str (code points, not bytes).
fn py_strip_last4(s: &str) -> String {
    let n = s.chars().count();
    s.chars().take(n.saturating_sub(4)).collect()
}

/// `re.search(r" ▸ [A-Z]$", name)`
fn family_suffix(s: &str) -> bool {
    let c: Vec<char> = s.chars().collect();
    let n = c.len();
    n >= 4 && c[n - 4] == ' ' && c[n - 3] == '▸' && c[n - 2] == ' ' && c[n - 1].is_ascii_uppercase()
}

fn tween_refs(l: &Value) -> Vec<Value> {
    let p = &l["source"]["params"];
    match p.get("keys") {
        Some(Value::Array(k)) if !k.is_empty() => k.clone(),
        _ => vec![p.get("a").cloned().unwrap_or(Value::Null), p.get("b").cloned().unwrap_or(Value::Null)],
    }
}

fn layer_visible(l: &Value) -> bool {
    l.get("visible").and_then(Value::as_bool).unwrap_or(true)
}

/// `Project._animation_families` + `normalize_animation_order`, on the JSON.
pub fn normalize(pj: &mut Value) -> Result<(), String> {
    if pj.get("guide").map_or(true, Value::is_null) {
        let g: Value = serde_json::from_str(r#"{"x": 0.0, "y": 0.0, "width": 297.0, "height": 210.0}"#).unwrap();
        pj.as_object_mut().ok_or("project: object")?.insert("guide".into(), g);
    }
    let layers = pj.get_mut("layers").and_then(Value::as_array_mut).ok_or("project.layers")?;
    let ids: Vec<String> = layers.iter().map(|l| l["id"].as_str().unwrap_or("").to_string()).collect();
    let idx = |id: &str| ids.iter().position(|x| x == id);
    let is_tween = |l: &Value| l["source"]["type"].as_str() == Some("tween");
    // refs: owner id -> keys (dict order = layer order)
    let refs: Vec<(String, Vec<Value>)> = layers.iter().filter(|l| is_tween(l))
        .map(|l| (l["id"].as_str().unwrap_or("").to_string(), tween_refs(l))).collect();
    let count_in = |kid: &str| refs.iter().filter(|(_, rs)| rs.iter().any(|r| r.as_str() == Some(kid))).count();
    let mut adopt: Vec<(usize, String)> = Vec::new();
    for (owner, keys) in &refs {
        let key_ids: Vec<Option<&str>> = keys.iter().map(Value::as_str).collect();
        let mut uniq = key_ids.clone();
        uniq.sort();
        uniq.dedup();
        if keys.len() < 2 || uniq.len() != keys.len() {
            continue;
        }
        let owner_name = layers[idx(owner).unwrap()]["name"].as_str().unwrap_or("layer").to_string();
        let kids: Vec<Option<usize>> = key_ids.iter().map(|k| k.and_then(idx)).collect();
        let ok = kids.iter().all(|k| match k {
            None => false,
            Some(i) => {
                let k = &layers[*i];
                let name = k["name"].as_str().unwrap_or("layer");
                !is_tween(k) && k.get("animation_owner_id").is_none() && !layer_visible(k) && family_suffix(name)
                    && py_strip_last4(name) == owner_name && count_in(&ids[*i]) == 1
            }
        });
        if ok {
            for k in kids.into_iter().flatten() {
                adopt.push((k, owner.clone()));
            }
        }
    }
    for (i, owner) in adopt {
        layers[i].as_object_mut().unwrap().insert("animation_owner_id".into(), Value::String(owner));
    }
    for l in layers.iter_mut() {
        if l.get("animation_owner_id").map_or(false, |v| !v.is_null()) {
            l.as_object_mut().unwrap().insert("visible".into(), Value::Bool(false));
        }
    }
    // normalize_animation_order
    let owner_of = |l: &Value| l.get("animation_owner_id").and_then(Value::as_str).map(String::from);
    let mut ordered: Vec<Value> = Vec::with_capacity(layers.len());
    for l in layers.iter() {
        if owner_of(l).is_some() {
            continue;
        }
        if is_tween(l) {
            let me = l["id"].as_str().unwrap_or("");
            for k in tween_refs(l).iter().rev() {
                if let Some(i) = k.as_str().and_then(idx) {
                    if owner_of(&layers[i]).as_deref() == Some(me) {
                        ordered.push(layers[i].clone());
                    }
                }
            }
        }
        ordered.push(l.clone());
    }
    *layers = ordered;
    Ok(())
}

/// `project_io._load_layer_geometry`
fn layer_geometry(l: &Value, dir: &FsPath) -> Result<Vec<Path>, String> {
    let Some(file) = l["source"].get("file").and_then(Value::as_str) else { return Ok(Vec::new()) };
    let text = std::fs::read_to_string(dir.join(file)).map_err(|e| format!("{file}: {e}"))?;
    let doc = crate::svg::read_svg(&text).map_err(|e| format!("{file}: {e}"))?;
    match l["source"].get("svg_layer").and_then(Value::as_i64) {
        Some(want) => Ok(doc.into_iter().find(|(id, _)| *id == want).map(|(_, p)| p).unwrap_or_default()),
        None => Ok(doc.into_iter().flat_map(|(_, p)| p).collect()),
    }
}

/// Load a project folder (read-only).
pub fn load(dir: &FsPath) -> Result<LoadedProject, String> {
    let text = std::fs::read_to_string(dir.join("project.json")).map_err(|e| format!("project.json: {e}"))?;
    let mut json: Value = serde_json::from_str(&text).map_err(|e| format!("project.json: {e}"))?;
    normalize(&mut json)?;
    let project = compose::Project::from_json(&json)?;
    let mut geometry = HashMap::new();
    let mut unreadable = Vec::new();
    for l in json["layers"].as_array().into_iter().flatten() {
        let id = l["id"].as_str().unwrap_or("").to_string();
        match layer_geometry(l, dir) {
            Ok(g) => {
                geometry.insert(id, g);
            }
            Err(e) => unreadable.push((id, e)),
        }
    }
    let mut diameters = HashMap::new();
    for (k, p) in json.get("pens_used").and_then(Value::as_object).into_iter().flatten() {
        diameters.insert(k.clone(), p.get("line_diameter_mm").and_then(Value::as_f64).unwrap_or(0.4));
    }
    let assets = dir.join("assets");
    Ok(LoadedProject {
        json,
        project,
        geometry,
        unreadable,
        diameters,
        assets_dir: if assets.is_dir() { Some(assets) } else { None },
    })
}

impl LoadedProject {
    /// Merge a machine pen library (`pens.json`: `{"pens": [{id, line_diameter_mm}, ...]}`)
    /// over the project's pens, as `Session.pens()` does.
    pub fn merge_pen_library(&mut self, pens_json: &Value) {
        for p in pens_json.get("pens").and_then(Value::as_array).into_iter().flatten() {
            if let Some(id) = p.get("id").and_then(Value::as_str) {
                self.diameters.insert(id.to_string(), p.get("line_diameter_mm").and_then(Value::as_f64).unwrap_or(0.4));
            }
        }
    }

    /// Layer ids whose geometry the default resolve reads: visible layers
    /// (after group visibility) and, transitively, every layer a visible
    /// tween references.
    fn needed(&self) -> Result<Vec<String>, String> {
        let placed = self.project.placed()?;
        let mut out: Vec<String> = Vec::new();
        let mut stack: Vec<String> = Vec::new();
        for (l, &(_, vis)) in self.project.layers.iter().zip(&placed) {
            if vis && l.animation_owner_id.is_none() {
                stack.push(l.id.clone());
            }
        }
        while let Some(id) = stack.pop() {
            if out.contains(&id) {
                continue;
            }
            if let Some(l) = self.json["layers"].as_array().unwrap().iter().find(|l| l["id"].as_str() == Some(&id)) {
                if l["source"]["type"].as_str() == Some("tween") {
                    stack.extend(tween_refs(l).iter().filter_map(|v| v.as_str().map(String::from)));
                }
            }
            out.push(id);
        }
        Ok(out)
    }

    /// `Session.resolved()` (master t None): the compositor on the loaded
    /// geometry. `Unsupported` lists unported effects, "tween", and
    /// `svg:<layer id>` for a needed layer whose file the reader refused.
    pub fn resolve(&self) -> Result<Resolve, String> {
        self.resolve_master(None, None)
    }

    /// [`LoadedProject::resolve`] / [`LoadedProject::resolve_at`] through a
    /// [`compose::Resolver`]: its mode, threads and caches.
    pub fn resolve_with(&self, r: &mut compose::Resolver, master_t: Option<f64>) -> Result<Resolve, String> {
        self.resolve_master(master_t, Some(r))
    }

    /// The resolve with tweens materialised at `master_t` (None = default).
    fn resolve_master(&self, master_t: Option<f64>, mut r: Option<&mut compose::Resolver>) -> Result<Resolve, String> {
        let needed = self.needed()?;
        let mut missing: Vec<String> = self.unreadable.iter().filter(|(id, _)| needed.contains(id))
            .map(|(id, _)| format!("svg:{id}")).collect();
        let foreign = r.as_ref().is_some_and(|r| r.opts.foreign.is_some());
        missing.extend(compose::unsupported_with(&self.project, true, foreign)?);
        let mut geo = self.geometry.clone();
        if let Some(mt) = master_t {
            for (id, what) in self.clip_overrides(mt, &mut geo) {
                if needed.contains(&id) {
                    missing.push(what);
                }
            }
        }
        let sc = crate::tween::Scene { json: &self.json, project: &self.project };
        let t0 = std::time::Instant::now();
        for (id, what) in crate::tween::materialize_all_memo(&sc, &mut geo, master_t, &self.diameters, r.as_deref_mut()) {
            if needed.contains(&id) {
                missing.push(what);
            }
        }
        if crate::geom::rpoly::prof_on() {
            eprintln!("prof    tweens {:8.1} ms", t0.elapsed().as_secs_f64() * 1e3);
        }
        if !missing.is_empty() {
            missing.sort();
            missing.dedup();
            return Ok(Resolve::Unsupported(missing));
        }
        match r {
            Some(r) => r.resolve(&self.project, &geo, &self.diameters, true),
            None => compose::resolve_project(&self.project, &geo, &self.diameters, true),
        }
    }
}

impl LoadedProject {
    /// The source geometry a resolve at `master_t` starts from, as `Session.gallery_capture` reads it: clip-follow
    /// generators regenerated at `master_t` (when given), then every tween materialised at it (at its stored `t`
    /// with none). Also (layer id, what is not ported) for each layer that could not be made; its stored geometry
    /// stays (a tween's is left empty). Additive, for the gallery's capture of an animation frame.
    pub fn geometry_at(&self, master_t: Option<f64>) -> (HashMap<String, Vec<Path>>, Vec<(String, String)>) {
        let mut geo = self.geometry.clone();
        let mut missing = Vec::new();
        if let Some(mt) = master_t {
            missing.extend(self.clip_overrides(mt, &mut geo));
        }
        let sc = crate::tween::Scene { json: &self.json, project: &self.project };
        missing.extend(crate::tween::materialize_all(&sc, &mut geo, master_t, &self.diameters));
        (geo, missing)
    }

    /// `Session.resolved(master_t)`: clip-follow generators regenerated at
    /// `master_t`, then tweens (`follow_master`) materialised at it.
    pub fn resolve_at(&self, master_t: f64) -> Result<Resolve, String> {
        self.resolve_master(Some(master_t), None)
    }

    /// `Session._clip_overrides(master_t)`: every layer that is visible (its
    /// own flag), `frame_follow`, a generator with a `frame` field whose
    /// `image` is a frame sequence is regenerated with `master_t` (plus its
    /// `frame_offset`) folded into its time axis (`_effective_gen_params`).
    /// A generation error keeps the stored geometry, as Python does. Returns
    /// (layer id, generator) for each such layer whose generator is not ported.
    fn clip_overrides(&self, master_t: f64, geo: &mut HashMap<String, Vec<Path>>) -> Vec<(String, String)> {
        let store = crate::image::assets::store();
        let mut blocked = Vec::new();
        for l in self.json["layers"].as_array().into_iter().flatten() {
            if !layer_visible(l) || !l.get("frame_follow").and_then(Value::as_bool).unwrap_or(false) {
                continue;
            }
            let src = &l["source"];
            let Some(gen) = src.get("generator").and_then(Value::as_str).filter(|g| !g.is_empty()) else { continue };
            if src["type"].as_str() != Some("generator") {
                continue;
            }
            let id = l["id"].as_str().unwrap_or("").to_string();
            let Some(m) = crate::registry::get_source(gen) else {
                blocked.push((id, format!("clip-follow:{gen}")));
                continue;
            };
            if !(m.fields)().iter().any(|f| f.name == "frame") {
                continue;
            }
            let params = match src.get("params") {
                None | Some(Value::Null) => Value::Object(Default::default()),
                Some(p) => p.clone(),
            };
            match params.get("image").and_then(Value::as_str) {
                Some(img) if store.is_sequence(img) => {}
                _ => continue,
            }
            let shift = l.get("frame_offset").and_then(Value::as_f64).unwrap_or(0.0) + master_t;
            let Ok(folded) = crate::registry::fold_time_axis(gen, &params, shift) else { continue };
            if let Ok(doc) = crate::registry::run_source(gen, &folded) {
                geo.insert(id, doc.layers.into_iter().flat_map(|l| l.paths).collect());
            }
        }
        blocked
    }
}
