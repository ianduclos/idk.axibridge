//! Clip-follow layers whose generator only Python has (DOCUMENT.md F3: "tweens and clip-follow over unported
//! generators call `generate` per frame, memoised by params; slow, but correct"). `Session._clip_overrides` for those
//! layers, done before the engine sees the project: each visible `frame_follow` layer of such a generator whose image
//! is a frame sequence is generated through the door with `master_t` plus its `frame_offset` folded into its time
//! axis, its geometry replaced for this resolve, and its `frame_follow` cleared in the engine's copy so the engine's
//! own clip pass (Rust generators only) leaves it alone instead of refusing the position. A generation that fails
//! (no worker) keeps the stored drawing, as Python keeps it when a generation raises.
//!
//! A child module of `resolve`.

use std::collections::HashMap;
use std::sync::{Arc, Mutex, OnceLock, PoisonError};

use axibridge_engine::Path;
use serde_json::{json, Value};

use crate::catalog::{source_ported, SourceInfo};

/// (generator, canonical params, shift bits, asset store version) -> geometry.
fn memo() -> &'static Mutex<HashMap<String, Arc<Vec<Path>>>> {
    static M: OnceLock<Mutex<HashMap<String, Arc<Vec<Path>>>>> = OnceLock::new();
    M.get_or_init(Default::default)
}

/// The frames of `prefix` as files the worker reads (held bytes written once, named by their hash).
fn frame_files(prefix: &str) -> Result<serde_json::Map<String, Value>, String> {
    let store = axibridge_engine::image::assets::store();
    let mut out = serde_json::Map::new();
    for name in store.names().into_iter().filter(|n| axibridge_engine::image::assets::sequence_prefix(n) == Some(prefix)) {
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

/// Replaces the geometry of the door clip-follow layers at `master_t` and clears their `frame_follow` in `json`.
pub fn overrides(json: &mut Value, geometry: &mut HashMap<String, Vec<Path>>, master_t: f64) {
    let store = axibridge_engine::image::assets::store();
    let Some(layers) = json.get_mut("layers").and_then(Value::as_array_mut) else { return };
    for l in layers {
        if !l.get("frame_follow").and_then(Value::as_bool).unwrap_or(false) || !l.get("visible").and_then(Value::as_bool).unwrap_or(true) {
            continue;
        }
        let src = &l["source"];
        let Some(gen) = src.get("generator").and_then(Value::as_str).filter(|g| !g.is_empty()).map(String::from) else { continue };
        if src.get("type").and_then(Value::as_str) != Some("generator") || source_ported(&gen) {
            continue;
        }
        if !SourceInfo::get(&gen).is_some_and(|i| i.has_field("frame")) {
            continue;
        }
        let params = match src.get("params") {
            Some(Value::Object(p)) => Value::Object(p.clone()),
            _ => Value::Object(Default::default()),
        };
        let Some(image) = params.get("image").and_then(Value::as_str).filter(|i| store.is_sequence(i)).map(String::from) else { continue };
        let id = l.get("id").and_then(Value::as_str).unwrap_or("").to_string();
        let shift = l.get("frame_offset").and_then(Value::as_f64).unwrap_or(0.0) + master_t;
        let key = format!("{gen}\n{}\n{:x}\n{}", axibridge_engine::params::canonical_json(&params), shift.to_bits(), store.version());
        let hit = memo().lock().unwrap_or_else(PoisonError::into_inner).get(&key).cloned();
        let paths = match hit {
            Some(p) => Some(p),
            None => frame_files(&image).ok().and_then(|files| {
                let options = crate::door::GenOptions { frame_offset: shift, assets: Some(files), ..Default::default() };
                let g = crate::door::generate(&gen, &params, &options).ok()?;
                let p = Arc::new(g.doc.layers.into_iter().flat_map(|l| l.paths).collect::<Vec<_>>());
                let mut m = memo().lock().unwrap_or_else(PoisonError::into_inner);
                if m.len() > 512 {
                    m.clear();
                }
                m.insert(key, p.clone());
                Some(p)
            }),
        };
        if let Some(p) = paths {
            geometry.insert(id, (*p).clone());
        }
        l["frame_follow"] = json!(false);
    }
}
