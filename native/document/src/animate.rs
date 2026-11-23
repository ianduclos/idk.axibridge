//! Animation families and keyframe chains (DOCUMENT.md B3, "tween and keyframe editing, animate"): the
//! `Session` methods the timeline's editing needs, ported line for line, each one undo step.
//!
//! - `animate_layer(id)`: the layer becomes keyframe A (renamed `NAME ▸ A`, hidden), a duplicate becomes B
//!   (sharing its geometry and its effect seed, so A and B start identical), and a tween master named as the layer
//!   was, following the master timeline, owns both. A generator driven by a frame sequence gets `frame = 1.0` on B
//!   (`_auto_frame_keyframe_b`), so scrubbing plays the clip.
//! - `unanimate_layer(id)`: keeps keyframe A, restored in the master's evaluated placement, and removes the rest.
//! - `add_chain_keyframe(id)`: a new last key duplicating the last one (the appended segment starts static).
//! - `remove_chain_keyframe(id, key)`: an owned key goes through `delete_layers` (the family rules); a manual
//!   chain's key is unlinked, and deleted only when hidden and no other tween references it.
//! - `reorder_chain_keyframes(id, ids)`: the same keys, a new order.
//! - `set_tween_params(id, values)`: merged over the stored params and validated as `TweenParams`.
//!
//! Every operation builds its candidate first and commits only a valid one (B2). Python's
//! `remove_chain_keyframe` on an owned key calls `delete_layers`, which checkpoints itself: one step there too.

use std::sync::Arc;

use serde_json::{json, Value};

use super::{chain_keys, delete_layers_in, restore_animation_key, set_chain_keys, Applied, Document, MASTER_OCCLUSION, MAX_CHAIN_KEYS};
use crate::groups::{layer_effect_seed, normalize_animation_order, prune_empty_groups};
use crate::model::{complete_layer, complete_tween_params, get_str, id_of, source, source_type, tween_refs, Block, Obj, State};

/// `re.sub(r" ▸ [A-Z]$", "", name)`
fn strip_key_suffix(name: &str) -> String {
    let c: Vec<char> = name.chars().collect();
    let n = c.len();
    if n >= 4 && c[n - 4] == ' ' && c[n - 3] == '▸' && c[n - 2] == ' ' && c[n - 1].is_ascii_uppercase() {
        c[..n - 4].iter().collect()
    } else {
        name.to_string()
    }
}

/// `CanvasLayer(**data)` with `id` first, as the model dumps it.
fn with_id_first(id: &str, data: Obj) -> Result<Obj, String> {
    let mut data = data;
    data.shift_remove("id");
    let mut v = Obj::new();
    v.insert("id".into(), json!(id));
    for (k, x) in data {
        v.insert(k, x);
    }
    complete_layer(&Value::Object(v), None)
}

fn set_source_file_none(l: &mut Obj) {
    if let Some(src) = l.get_mut("source").and_then(Value::as_object_mut) {
        src.insert("file".into(), Value::Null);
    }
}

/// `_auto_frame_keyframe_b(source_layer, b)`: a generator with a `frame` field reading a frame sequence sends B to
/// the clip's last frame.
fn auto_frame_keyframe_b(source_layer: &Obj, b: &mut Obj) {
    let src = source(source_layer);
    if get_str(src, "type") != Some("generator") {
        return;
    }
    let Some(gen) = get_str(src, "generator").filter(|g| !g.is_empty()) else { return };
    let Some(m) = axibridge_engine::registry::get_source(gen) else { return };
    if !(m.fields)().iter().any(|f| f.name == "frame") {
        return;
    }
    let params = src.get("params").and_then(Value::as_object).cloned().unwrap_or_default();
    let sequence = params.get("image").and_then(Value::as_str).is_some_and(|img| axibridge_engine::image::assets::store().is_sequence(img));
    if sequence {
        let mut params = params;
        params.insert("frame".into(), json!(1.0));
        if let Some(s) = b.get_mut("source").and_then(Value::as_object_mut) {
            s.insert("params".into(), Value::Object(params));
        }
    }
}

fn index(p: &State, id: &str) -> Result<usize, String> {
    p.layer_index(id).ok_or_else(|| format!("'{id}'"))
}

impl Document {
    /// `animate_layer(id)`: one undo step; selects the new master.
    pub fn animate_layer(&mut self, id: &str) -> Result<Applied, String> {
        let layer = self.state.layer(id)?.clone();
        if source_type(&layer) == "tween" || get_str(&layer, "animation_owner_id").is_some() {
            return Err("layer already belongs to an animation".into());
        }
        let mut p = self.state.clone();
        let original_name = get_str(&layer, "name").unwrap_or("layer").to_string();
        // -- B: duplicate_layer's logic, inlined
        let b_id = self.new_id();
        let mut data = layer.clone();
        data.insert("effect_seed".into(), json!(layer_effect_seed(&layer)));
        data.insert("name".into(), json!(format!("{original_name} ▸ B")));
        data.insert("visible".into(), json!(false));
        let mut b = with_id_first(&b_id, data)?;
        set_source_file_none(&mut b);
        auto_frame_keyframe_b(&layer, &mut b);
        let idx = index(&p, id)?;
        let geo = p.geometry.get(id).cloned().unwrap_or_else(|| Block::new(Vec::new()));
        p.geometry.insert(b_id.clone(), geo);
        // -- the tween master
        let tw_id = self.new_id();
        let params = complete_tween_params(&json!({"a": id, "b": b_id, "follow_master": true}).as_object().unwrap().clone())?;
        let mut tw = Obj::new();
        tw.insert("id".into(), json!(tw_id));
        tw.insert("group_id".into(), layer.get("group_id").cloned().unwrap_or(Value::Null));
        tw.insert("inherited_visible".into(), layer.get("inherited_visible").cloned().unwrap_or(json!(true)));
        tw.insert("name".into(), json!(original_name));
        tw.insert("source".into(), json!({"type": "tween", "params": params}));
        tw.insert("pen_id".into(), layer.get("pen_id").cloned().unwrap_or(Value::Null));
        tw.insert("visible".into(), json!(true));
        for k in MASTER_OCCLUSION {
            if let Some(v) = layer.get(k) {
                tw.insert(k.into(), v.clone());
            }
        }
        let tw = complete_layer(&Value::Object(tw), None)?;
        b.insert("animation_owner_id".into(), json!(tw_id));
        {
            // -- A: the original renamed and hidden in place
            let a = p.layer_mut(idx);
            a.insert("name".into(), json!(format!("{original_name} ▸ A")));
            a.insert("visible".into(), json!(false));
            a.insert("animation_owner_id".into(), json!(tw_id));
        }
        p.layers.insert(idx, Arc::new(b));
        let idx_a = index(&p, id)?;
        p.layers.insert(idx_a + 1, Arc::new(tw.clone()));
        p.geometry.insert(tw_id.clone(), Block::new(Vec::new()));
        self.commit(p, None);
        Ok(Applied { what: "animated", select: Some(vec![tw_id]), answer: Value::Object(tw) })
    }

    /// `unanimate_layer(id)`: keyframe A stays, in the master's place; selects it.
    pub fn unanimate_layer(&mut self, id: &str) -> Result<Applied, String> {
        let master = self.state.layer(id)?.clone();
        let keys = super::animation_keyframes_for(&self.state, &master);
        if keys.is_empty() {
            return Err("not an owned animation".into());
        }
        let mut p = self.state.clone();
        restore_animation_key(&mut p, id, &keys[0])?;
        let mut doomed: Vec<String> = vec![id.to_string()];
        doomed.extend(keys[1..].iter().cloned());
        p.layers.retain(|l| !doomed.iter().any(|d| d == id_of(l)));
        for d in &doomed {
            p.geometry.remove(d);
        }
        normalize_animation_order(&mut p);
        prune_empty_groups(&mut p)?;
        let answer = Value::Object(p.layer(&keys[0])?.clone());
        self.commit(p, None);
        Ok(Applied { what: "un-animated", select: Some(vec![keys[0].clone()]), answer })
    }

    /// `add_chain_keyframe(id)`: a copy of the last key appended; selects it.
    pub fn add_chain_keyframe(&mut self, id: &str) -> Result<Applied, String> {
        let layer = self.state.layer(id)?.clone();
        let keys = chain_keys(&layer)?;
        if keys.len() >= MAX_CHAIN_KEYS {
            return Err(format!("a keyframe chain holds at most {MAX_CHAIN_KEYS} keyframes"));
        }
        let last = self.state.layer(&keys[keys.len() - 1])?.clone();
        let owned = !super::animation_keyframes_for(&self.state, &layer).is_empty();
        let mut p = self.state.clone();
        let new_id = self.new_id();
        let mut data = last.clone();
        data.insert("effect_seed".into(), json!(layer_effect_seed(&last)));
        let base = strip_key_suffix(get_str(&last, "name").unwrap_or("layer"));
        let letter = char::from_u32('A' as u32 + keys.len() as u32).unwrap_or('?');
        data.insert("name".into(), json!(format!("{base} ▸ {letter}")));
        data.insert("visible".into(), json!(false));
        data.insert("animation_owner_id".into(), if owned { json!(id) } else { Value::Null });
        let mut key = with_id_first(&new_id, data)?;
        set_source_file_none(&mut key);
        let idx = keys.iter().map(|k| index(&p, k)).collect::<Result<Vec<_>, _>>()?.into_iter().min().unwrap_or(0);
        p.layers.insert(idx, Arc::new(key.clone()));
        let geo = p.geometry.get(id_of(&last)).cloned().unwrap_or_else(|| Block::new(Vec::new()));
        p.geometry.insert(new_id.clone(), geo);
        let mut all = keys.clone();
        all.push(new_id.clone());
        let ti = index(&p, id)?;
        set_chain_keys(&mut p, ti, &all)?;
        normalize_animation_order(&mut p);
        self.commit(p, None);
        Ok(Applied { what: "keyframe added", select: Some(vec![new_id]), answer: Value::Object(key) })
    }

    /// `remove_chain_keyframe(id, key)`; selects what is left (the tween, or the layer a family fell back to).
    pub fn remove_chain_keyframe(&mut self, id: &str, key: &str) -> Result<Applied, String> {
        let layer = self.state.layer(id)?.clone();
        let keys = chain_keys(&layer)?;
        if !keys.iter().any(|k| k == key) {
            return Err(format!("not a keyframe of this interpolation layer: {key}"));
        }
        let remaining: Vec<String> = keys.iter().filter(|k| *k != key).cloned().collect();
        let mut p = self.state.clone();
        if !super::animation_keyframes_for(&self.state, &layer).is_empty() {
            let removed = delete_layers_in(&mut p, &[key.to_string()], true)?;
            let lead = if remaining.len() >= 2 { id.to_string() } else { remaining[0].clone() };
            self.commit(p, None);
            return Ok(Applied { what: "keyframe removed", select: Some(vec![lead]), answer: json!({ "deleted": removed }) });
        }
        if keys.len() <= 2 {
            return Err("an interpolation layer needs two keyframes — delete the layer itself to un-animate".into());
        }
        let ti = index(&p, id)?;
        set_chain_keys(&mut p, ti, &remaining)?;
        if let Some(oi) = p.layer_index(key) {
            let still = p.layers.iter().any(|tw| source_type(tw) == "tween" && tween_refs(tw).iter().any(|r| r.as_str() == Some(key)));
            let visible = p.layers[oi].get("visible").and_then(Value::as_bool).unwrap_or(true);
            if !visible && !still {
                p.layers.remove(oi);
                p.geometry.remove(key);
            }
        }
        let answer = Value::Object(p.layer(id)?.clone());
        self.commit(p, None);
        Ok(Applied { what: "keyframe removed", select: Some(vec![id.to_string()]), answer })
    }

    /// `reorder_chain_keyframes(id, ordered)`.
    pub fn reorder_chain_keyframes(&mut self, id: &str, ordered: &[String]) -> Result<Applied, String> {
        let layer = self.state.layer(id)?.clone();
        let keys = chain_keys(&layer)?;
        let (mut a, mut b) = (ordered.to_vec(), keys.clone());
        a.sort();
        b.sort();
        if a != b {
            return Err("order must contain exactly this interpolation layer's keyframes".into());
        }
        let mut p = self.state.clone();
        let ti = index(&p, id)?;
        set_chain_keys(&mut p, ti, ordered)?;
        normalize_animation_order(&mut p);
        let answer = Value::Object(p.layer(id)?.clone());
        self.commit(p, None);
        Ok(Applied { what: "keyframes reordered", select: None, answer })
    }

    /// `set_tween_params(id, values)`.
    pub fn set_tween_params(&mut self, id: &str, values: &Obj) -> Result<Applied, String> {
        let layer = self.state.layer(id)?.clone();
        if source_type(&layer) != "tween" {
            return Err("not an interpolation layer".into());
        }
        let mut merged = source(&layer).get("params").and_then(Value::as_object).cloned().unwrap_or_default();
        for (k, v) in values {
            merged.insert(k.clone(), v.clone());
        }
        let params = complete_tween_params(&merged)?;
        if ["keys", "a", "b"].iter().any(|k| values.contains_key(*k)) {
            let keys: Vec<String> = match params["keys"].as_array() {
                Some(k) if !k.is_empty() => k.iter().filter_map(|x| x.as_str().map(String::from)).collect(),
                _ => vec![params["a"].as_str().unwrap_or("").to_string(), params["b"].as_str().unwrap_or("").to_string()],
            };
            self.validate_chain_keys(&layer, &keys)?;
        }
        let mut p = self.state.clone();
        let ti = index(&p, id)?;
        if let Some(src) = p.layer_mut(ti).get_mut("source").and_then(Value::as_object_mut) {
            src.insert("params".into(), params);
        }
        normalize_animation_order(&mut p);
        let answer = Value::Object(p.layer(id)?.clone());
        self.commit(p, None);
        Ok(Applied { what: "animation", select: None, answer })
    }

    /// `_validate_chain_keys(tween_layer, keys)`
    fn validate_chain_keys(&self, tween: &Obj, keys: &[String]) -> Result<(), String> {
        let owned = super::animation_keyframes_for(&self.state, tween);
        for kid in keys {
            let candidate = self.state.layer(kid)?;
            match get_str(candidate, "animation_owner_id") {
                None => {}
                Some(o) if o == id_of(tween) => {}
                Some(_) => return Err("keyframe belongs to another animation".into()),
            }
            if kid == id_of(tween) {
                return Err("an interpolation layer cannot be its own keyframe".into());
            }
        }
        if !owned.is_empty() {
            let mut a: Vec<&String> = keys.iter().collect();
            let mut b: Vec<&String> = owned.iter().collect();
            a.sort();
            a.dedup();
            b.sort();
            if a != b {
                return Err("use keyframe actions to change animation membership".into());
            }
        }
        Ok(())
    }
}
