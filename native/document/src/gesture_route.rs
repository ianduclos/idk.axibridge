//! Gesture Studies and Hand Drift on the Rust engine, decided per request (native/engine/GESTURE-PORT.md).
//!
//! The engine's Gesture Studies port answers [`gesture::Outcome::Drawn`] for what its slices cover and
//! [`gesture::Outcome::NotPorted`] for the rest. [`draw`] asks it first and says [`Route::Door`] when it cannot, so
//! every caller (the document's add and regenerate, the bench's preview) falls back to the Python door for that one
//! request and nothing else changes. A request Rust refuses also goes to the door: Python is the reference, and a
//! refusal it shares is then Python's own words.
//!
//! The engine is reached only through its public entry, `gesture::generate`, and the frozen library's reader (for
//! `complete_params`'s pins). Nothing here edits or reaches into `native/engine/src/gesture/`.
//!
//! - `gesture_studies`: the params as the source takes them (`{study, values, library?, pins?, ...}`).
//! - `synthesis`: the source's params (`{score, show, layer, library, pins}`); a kept group's member (`show: layer`)
//!   draws in Rust (`gesture::synth`, bit for bit, `native/engine/RESULTS-rssyn.md`); the bench's preview
//!   (`show: all`) and anything the port does not cover (relations no writer uses, provenance of a sealed listen /
//!   arch composer) go to the door.
//! - `hand_drift`: the standalone generator is the Hand Drift study's engine with its own params as the recipe
//!   (Python's `HandDriftSource` and the study draw the same lines: `studies/hand_drift/study.json` says so, and the
//!   parity check proves it). Its params become a one-control study whose recipe is the layer's params; hands and
//!   tempos outside the generator's own sets (which the study would take from the library) go to the door, which
//!   refuses them as Python does.

use axibridge_engine::PathDocument;
use axibridge_engine::gesture::{self, Data, Outcome};
use serde_json::{Map, Value, json};
use std::sync::OnceLock;
use std::time::Instant;

/// The generators this module routes.
pub const MODULES: [&str; 3] = ["gesture_studies", "hand_drift", "synthesis"];

/// Whether `module` is one this module routes.
pub fn handles(module: &str) -> bool {
    MODULES.contains(&module)
}

/// What one request comes to.
pub enum Route {
    /// Rust drew it, in this many milliseconds.
    Drawn(PathDocument, f64),
    /// Rust does not draw this (the reason): ask the Python door.
    Door(String),
}

fn data() -> &'static Data {
    static D: OnceLock<Data> = OnceLock::new();
    D.get_or_init(Data::locate)
}

const HD_HANDS: [&str; 8] = ["matisse", "hokusai", "ingres", "shikasta", "nastaliq", "marden", "lichtenberg", "bubble"];
const HD_TEMPI: [&str; 6] = ["staccato", "levitation", "fluidity", "particles", "cmu_49_10", "cmu_55_mantis"];

/// `hand_drift`'s params as the Gesture Studies params that draw the same lines, or why not.
fn hand_drift_params(params: &Value) -> Result<Value, String> {
    let p = match params {
        Value::Object(m) => m.clone(),
        Value::Null => Map::new(),
        _ => return Err("params are not an object".into()),
    };
    // The generator's own hands and tempos only: the study would also take the library's, the generator refuses them.
    for (k, none) in [("hand_1", false), ("hand_2", false), ("hand_3", true), ("hand_4", true)] {
        if let Some(v) = p.get(k) {
            let ok = v.as_str().is_some_and(|h| HD_HANDS.contains(&h) || (none && h == "none"));
            if !ok {
                return Err(format!("{k} is not one of the generator's hands"));
            }
        }
    }
    if p.get("timing").is_some_and(|v| !v.as_str().is_some_and(|t| HD_TEMPI.contains(&t))) {
        return Err("timing is not one of the generator's tempos".into());
    }
    let study = json!({
        "id": "hand_drift_generator",
        "label": "Hand drift",
        "version": 1,
        "engine": "hand_drift",
        "recipe": Value::Object(p),
        "controls": [{"path": "seed", "label": "Seed", "type": "int", "min": 0, "max": 2_147_483_647}],
    });
    Ok(json!({"study": study, "values": {}}))
}

/// A kit study the engine draws but whose measurement roles (which the bench keeps on layers of their own) it does not
/// report yet: such a study goes to the door, so the bench's Keep as group stays right.
fn draws_its_own_measure(params: &Value) -> bool {
    // The kit modules that draw a measurement (`measure_pair`, `measure_next`, ..., `handover`, `annotate`), named by
    // their `id` anywhere in the recipe (a mode's recipe included).
    fn walk(v: &Value) -> bool {
        match v {
            Value::Object(m) => {
                m.get("id").and_then(Value::as_str).is_some_and(|id| id.starts_with("measure") || id == "handover" || id == "annotate")
                    || m.values().any(walk)
            }
            Value::Array(a) => a.iter().any(walk),
            _ => false,
        }
    }
    params.get("study").is_some_and(walk)
}

/// The drawing of `module` at `params` by the Rust engine, or [`Route::Door`] with the reason it cannot.
pub fn draw(module: &str, params: &Value) -> Route {
    let t0 = Instant::now();
    let p = match module {
        "gesture_studies" => {
            if draws_its_own_measure(params) {
                return Route::Door("a study that draws its own measurement".into());
            }
            params.clone()
        }
        "hand_drift" => match hand_drift_params(params) {
            Ok(p) => p,
            Err(why) => return Route::Door(why),
        },
        "synthesis" => {
            // The bench's preview (`show: all`) carries the played relations and the layer rows beside the drawing
            // (`preview_extra`): it stays on the door until the bench reads them from `synthesis_preview`. A kept
            // group's members (`show: layer`) are drawn here.
            if params.get("show").and_then(Value::as_str).unwrap_or("all") == "all" {
                return Route::Door("a Synthesis preview's extra comes from the door".into());
            }
            return match synthesis_preview(params) {
                Ok(d) => Route::Drawn(d.doc, t0.elapsed().as_secs_f64() * 1000.0),
                Err(why) => Route::Door(why),
            };
        }
        other => return Route::Door(format!("{other} is not a gesture generator")),
    };
    match gesture::generate(&p, data()) {
        Ok(Outcome::Drawn(doc)) => Route::Drawn(doc, t0.elapsed().as_secs_f64() * 1000.0),
        Ok(Outcome::NotPorted(why)) => Route::Door(format!("not in Rust yet: {why}")),
        Err(e) => Route::Door(format!("Rust refused ({e})")),
    }
}

/// Synthesis drawn by the Rust engine (`gesture::synth`, `AXENGINE_RSSYN=0` turns it off): the document with the
/// preview's style runs and extra (`SynthesisSource.preview_styles` / `preview_extra`, the bench's layer rows and played
/// relations), or the reason to ask the door (what the port does not cover: `relations_dig`, `mdoc_outcomes`, the
/// rivers' voices, `mdoc_provenance` on a sealed listen / arch composer; every measuring device draws here).
pub fn synthesis_preview(params: &Value) -> Result<gesture::synth::Drawn, String> {
    if !gesture::synth::enabled() {
        return Err("AXENGINE_RSSYN=0".into());
    }
    match gesture::synth::generate(params, data()) {
        Ok(gesture::synth::Outcome::Drawn(d)) => Ok(*d),
        Ok(gesture::synth::Outcome::NotPorted(why)) => Err(format!("not in Rust yet: {why}")),
        Err(e) => Err(format!("Rust refused ({e})")),
    }
}

/// The built-in default study (`studies/index.json`'s first).
fn default_study() -> Result<Value, String> {
    let dir = data().sources.join("_gesture_studies").join("studies");
    let read = |p: std::path::PathBuf| -> Result<Value, String> {
        serde_json::from_str(&std::fs::read_to_string(&p).map_err(|e| format!("{}: {e}", p.display()))?).map_err(|e| e.to_string())
    };
    let index = read(dir.join("index.json"))?;
    let first = index["order"][0].as_str().ok_or("studies index: empty")?;
    read(dir.join(first).join("study.json"))
}

/// The layer's placement frame (`placement_frame(params)`, which `set_view` refits), when Rust knows it: Hand Drift's
/// own width and height, the magnetic field's and Second Reading's (when the engine draws them: `AXENGINE_RSMAG`,
/// `AXENGINE_RS2R`), or the frame of a study
/// the engine draws. `None`: ask the door.
pub fn placement_frame(module: &str, params: &Value) -> Option<(f64, f64)> {
    match module {
        // `MagneticFieldSource.placement_frame`: `float(params.get("width", 240.0))`, the height likewise
        "magnetic_field" if crate::catalog::source_ported(module) => {
            let f = |k: &str, d: f64| params.get(k).map_or(Some(d), |v| axibridge_engine::params::coerce_float(k, v).ok());
            Some((f("width", 240.0)?, f("height", 170.0)?))
        }
        // `SecondReading.placement_frame`: `float(params.get("width", 280))`, the height likewise (198), when the engine
        // draws it (`AXENGINE_RS2R`)
        "second_reading" if crate::catalog::source_ported(module) => {
            let f = |k: &str, d: f64| params.get(k).map_or(Some(d), |v| axibridge_engine::params::coerce_float(k, v).ok());
            Some((f("width", 280.0)?, f("height", 198.0)?))
        }
        "hand_drift" => {
            let f = |k: &str, d: f64| params.get(k).map_or(Some(d), Value::as_f64);
            Some((f("width", 267.0)?, f("height", 180.0)?))
        }
        "gesture_studies" if params.get("devices").and_then(Value::as_array).is_none_or(|d| d.is_empty()) => match draw(module, params) {
            Route::Drawn(doc, _) => Some((doc.width?, doc.height?)),
            Route::Door(_) => None,
        },
        _ => None,
    }
}

/// `GestureStudiesSource.complete_params(params)` for a study Rust draws (no modes, no Sampler, no devices: those go
/// to the door): the library pinned at Keep, the snapshot the layer resolves against and the version and content hash
/// of every library entry its controls name. A layer that already carries a snapshot keeps it and the hashes it
/// pinned; pins of entries no control names any more are dropped. `Err` means the door should complete it.
pub fn complete_gesture_params(params: &Map<String, Value>) -> Result<Map<String, Value>, String> {
    // No study: the source's default (the first built-in), which Python does not write into the params either.
    let default;
    let study = match params.get("study") {
        Some(s) => s,
        None => {
            default = default_study()?;
            &default
        }
    };
    if study.get("modes").is_some_and(|m| !m.is_null()) || study.get("engine").and_then(Value::as_str) == Some("sampler") {
        return Err("modes and the Sampler complete in Python".into());
    }
    if params.get("devices").and_then(Value::as_array).is_some_and(|d| !d.is_empty()) {
        return Err("measuring devices complete in Python".into());
    }
    let snapshot = params.get("library").and_then(Value::as_str);
    let mut given: Vec<(String, String, String)> = Vec::new();
    let mut have: Vec<((String, String), Value)> = Vec::new();
    for p in params.get("pins").and_then(Value::as_array).into_iter().flatten() {
        let s = |k: &str| p.get(k).and_then(Value::as_str).map(String::from);
        let (Some(kind), Some(id), Some(hash)) = (s("kind"), s("id"), s("hash")) else { return Err("a malformed pin".into()) };
        let version = p.get("version").and_then(|v| v.as_i64().or_else(|| v.as_f64().filter(|f| f.fract() == 0.0).map(|f| f as i64))).ok_or("a malformed pin")?;
        given.push((kind.clone(), id.clone(), hash.clone()));
        have.push(((kind.clone(), id.clone()), json!({"kind": kind, "id": id, "version": version, "hash": hash})));
    }
    let lib = gesture::library::FrozenLibrary::open(data(), snapshot, &given)?;
    let recipe = study.get("recipe").cloned().unwrap_or(Value::Null);
    let values = params.get("values").and_then(Value::as_object).cloned().unwrap_or_default();
    let mut named: Vec<(String, String)> = Vec::new();
    for c in study.get("controls").and_then(Value::as_array).into_iter().flatten() {
        let ty = c.get("type").and_then(Value::as_str).unwrap_or("");
        let kind = match ty {
            "hand" | "hands" => "hand",
            "tempo" => "tempo",
            "trail" => "dance_trail",
            _ => continue,
        };
        let targets: Vec<String> = match c.get("path").and_then(Value::as_str) {
            Some(p) => vec![p.to_string()],
            None => c.get("paths").and_then(Value::as_array).into_iter().flatten().filter_map(|x| x.as_str().map(String::from)).collect(),
        };
        let Some(first) = targets.first() else { continue };
        let key = c.get("key").and_then(Value::as_str).map(String::from).unwrap_or_else(|| first.clone());
        let v = match values.get(&key) {
            Some(v) => v.clone(),
            None => get_at(&recipe, first).ok_or_else(|| format!("path {first:?} does not exist in the recipe"))?,
        };
        let joined = c.get("join").is_some_and(|j| !j.is_null());
        let items: Vec<Value> = if ty == "hands" {
            match &v {
                Value::String(s) if joined => s.split_whitespace().map(|x| json!(x)).collect(),
                Value::String(s) => s.chars().map(|x| json!(x.to_string())).collect(),
                Value::Array(a) => a.clone(),
                Value::Null => Vec::new(),
                _ => return Err("a hands control's value is not a list".into()),
            }
        } else {
            vec![v.clone()]
        };
        let allow_none = c.get("allow_none").and_then(Value::as_bool).unwrap_or(false);
        let none_value = c.get("none_value").cloned().unwrap_or(Value::Null);
        let ids = lib.ids(kind);
        for x in items {
            let Some(s) = x.as_str() else { continue };
            if allow_none && x == none_value {
                continue;
            }
            if ids.iter().any(|i| i == s) {
                named.push((kind.to_string(), s.to_string()));
            }
        }
    }
    named.sort();
    named.dedup();
    let mut pins = Vec::new();
    for (kind, id) in named {
        if let Some((_, pin)) = have.iter().find(|(k, _)| k.0 == kind && k.1 == id) {
            pins.push(pin.clone());
            continue;
        }
        let e = lib.entry(&kind, &id)?;
        let version = e.get("version").and_then(|v| v.as_i64().or_else(|| v.as_f64().map(|f| f as i64))).unwrap_or(1);
        let hash = lib.hash_of(&kind, &id).ok_or_else(|| format!("no hash for {kind} {id}"))?;
        pins.push(json!({"kind": kind, "id": id, "version": version, "hash": hash}));
    }
    let mut out = params.clone();
    out.insert("library".into(), json!(lib.snapshot_id));
    out.insert("pins".into(), Value::Array(pins));
    Ok(out)
}

/// `studies.get_at(recipe, path)`: dotted steps, a number indexing a list.
fn get_at(v: &Value, path: &str) -> Option<Value> {
    let mut cur = v;
    for step in path.split('.') {
        cur = match cur {
            Value::Array(a) => a.get(step.parse::<usize>().ok()?)?,
            Value::Object(m) => m.get(step)?,
            _ => return None,
        };
    }
    Some(cur.clone())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn builtin(id: &str) -> Value {
        let p = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join(format!("../../axibridge/sources/_gesture_studies/studies/{id}/study.json"));
        serde_json::from_str(&std::fs::read_to_string(p).expect("study")).expect("json")
    }

    #[test]
    fn hand_drift_draws_in_rust() {
        let study = builtin("hand_drift");
        match draw("gesture_studies", &json!({"study": study, "values": {"seed": 12}})) {
            Route::Drawn(doc, _) => assert!(!doc.layers.is_empty()),
            Route::Door(why) => panic!("went to the door: {why}"),
        }
        match draw("hand_drift", &json!({"seed": 12, "lines": 2})) {
            Route::Drawn(doc, _) => assert!(!doc.layers.is_empty()),
            Route::Door(why) => panic!("went to the door: {why}"),
        }
        assert!(matches!(draw("hand_drift", &json!({"hand_1": "fly_fru"})), Route::Door(_)));
        assert!(matches!(draw("hand_drift", &json!({"seed": -1})), Route::Door(_)));
    }

    /// Second Reading's frame is its own width and height (Python's `placement_frame`), while the engine draws it.
    #[test]
    fn second_reading_frame_is_its_sheet() {
        if !crate::catalog::source_ported("second_reading") {
            return; // AXENGINE_RS2R=0: the door answers
        }
        assert_eq!(placement_frame("second_reading", &serde_json::json!({})), Some((280.0, 198.0)));
        assert_eq!(placement_frame("second_reading", &serde_json::json!({"width": 120, "height": "90"})), Some((120.0, 90.0)));
    }

    /// Synthesis: a kept group's member draws in Rust, with any measuring device; the bench's preview (`show: all`)
    /// and a switched-off port go to the door; the preview entry carries the bench's extra.
    #[test]
    fn synthesis_members_draw_in_rust() {
        let score = json!({"version": 2, "seed": 7, "layers": [
            {"id": "A", "role": "speaker", "pen": "black", "part": {"voice": {"id": "hand", "hand": "matisse"}}},
            {"id": "B", "role": "listener", "pen": "red", "part": {"voice": {"id": "hand", "hand": "hokusai"}}}],
            "relations": [{"id": "X", "kind": "crossing"}]});
        assert!(matches!(draw("synthesis", &json!({"score": score})), Route::Door(_)));
        if !gesture::synth::enabled() {
            return; // AXENGINE_RSSYN=0
        }
        match draw("synthesis", &json!({"score": score, "show": "layer", "layer": "B"})) {
            Route::Drawn(doc, _) => assert_eq!(doc.layers.len(), 1),
            Route::Door(why) => panic!("went to the door: {why}"),
        }
        let d = synthesis_preview(&json!({"score": score})).expect("the preview");
        assert_eq!(d.doc.layers.len(), 2);
        assert!(d.extra["synthesis"]["relations"]["X"]["applied"].as_u64().is_some_and(|n| n > 0));
        let mut dev = score.clone();
        // a process device (slice D2) draws in Rust too
        dev["devices"] = json!([{"id": "meas_arcs", "place": "beside"}]);
        match draw("synthesis", &json!({"score": dev, "show": "layer", "layer": "A"})) {
            Route::Drawn(doc, _) => assert_eq!(doc.layers.len(), 1),
            Route::Door(why) => panic!("went to the door: {why}"),
        }
        // a general device (slice D) draws in Rust: the Measure layer alone, in the frame its panel grew
        dev["devices"] = json!([{"id": "heading_rose", "place": "beside", "side": "right", "size": 60.0}]);
        match draw("synthesis", &json!({"score": dev, "show": "measure"})) {
            Route::Drawn(doc, _) => {
                assert_eq!(doc.layers.len(), 1);
                assert_eq!(doc.layers[0].name, "Measure");
                assert_eq!(doc.width, d.doc.width.map(|w| w + 60.0));
            }
            Route::Door(why) => panic!("went to the door: {why}"),
        }
    }

    /// What the engine still does not draw goes to the door, with the reason: measuring devices (the engine's
    /// `NotPorted`, slice 7) and a study that draws its own measurement (this router's gate, so the bench's Keep as
    /// group keeps its roles). Every built-in study is ported (GESTURE-PORT.md), so the devices case is the one
    /// engine-side refusal a built-in study can still reach.
    #[test]
    fn unported_studies_go_to_the_door() {
        let study = builtin("drawing_and_measure");
        match draw("gesture_studies", &json!({"study": study, "values": {}})) {
            Route::Door(why) => assert!(why.contains("measurement"), "{why}"),
            Route::Drawn(..) => panic!("drawing_and_measure should go to the door"),
        }
        let study = builtin("hand_drift");
        match draw("gesture_studies", &json!({"study": study, "values": {"seed": 3}, "devices": [{"id": "ruler"}]})) {
            Route::Door(why) => assert!(why.contains("not in Rust yet") && why.contains("measuring devices"), "{why}"),
            Route::Drawn(..) => panic!("a study with measuring devices should go to the door"),
        }
    }

    /// Every built-in study at its defaults: which engine draws it (printed with `--nocapture`). Every study is in
    /// Rust (GESTURE-PORT.md, slices 1 to 6), so each one draws there unless it draws its own measurement (this
    /// router's gate, `draws_its_own_measure`), and none goes to the door for any other reason.
    #[test]
    fn builtin_studies_route() {
        let dir = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../../axibridge/sources/_gesture_studies/studies");
        let index: Value = serde_json::from_str(&std::fs::read_to_string(dir.join("index.json")).unwrap()).unwrap();
        let mut rust = Vec::new();
        let mut door: Vec<(String, String)> = Vec::new();
        for id in index["order"].as_array().unwrap().iter().filter_map(Value::as_str) {
            let route = draw("gesture_studies", &json!({"study": builtin(id), "values": {}}));
            match route {
                Route::Drawn(doc, ms) => {
                    let n: usize = doc.layers.iter().map(|l| l.paths.len()).sum();
                    println!("{id:28} rust   {ms:8.1} ms  {} layer(s), {n} paths", doc.layers.len());
                    rust.push(id.to_string());
                }
                Route::Door(why) => {
                    println!("{id:28} door   {why}");
                    door.push((id.to_string(), why));
                }
            }
        }
        for (id, why) in &door {
            assert!(why == "a study that draws its own measurement", "{id} went to the door: {why}");
            assert!(draws_its_own_measure(&json!({"study": builtin(id)})), "{id}");
        }
        for id in ["hand_drift", "danced_chain", "two_voices", "shape_atlas", "conversation", "three_voices", "chorus", "sampler", "leaf_miner", "brood_gallery", "morphing_belt", "arch", "listen", "river_zoom"] {
            assert!(rust.iter().any(|r| r == id), "{id} should draw in Rust");
        }
    }

    #[test]
    fn complete_params_pins_named_hands() {
        let study = builtin("danced_chain");
        let p = json!({"study": study, "values": {}});
        let done = complete_gesture_params(p.as_object().unwrap()).expect("completes");
        assert!(done["library"].as_str().is_some_and(|s| s.len() == 12));
        let pins = done["pins"].as_array().unwrap();
        assert!(!pins.is_empty());
        assert!(pins.iter().all(|x| x["hash"].as_str().is_some_and(|h| h.len() == 12) && x["version"].is_i64()));
        // A completed layer completes to itself.
        let again = complete_gesture_params(&done).expect("again");
        assert_eq!(again, done);
    }
}
