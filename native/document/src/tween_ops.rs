//! Manual tweens (DOCUMENT.md B3, "tween and keyframe editing"): an interpolation layer between two existing layers,
//! and a tween split into baked layers. Ported line for line from `Session`, each one undo step, validated before
//! commit (B2); proved against Python by `parity/docops.py manual-tween`.
//!
//! - `create_tween_layer(a, b)`: `tween.check_compatible` with Python's reasons (the engine's
//!   `tween::check_compatible`), then a tween named `A ⇄ B` in the deepest group both share, inserted just below
//!   the upper reference without splitting a child group's block; its pen is A's.
//! - `explode_tween(id)`: one baked layer per sweep step (`i / (sweep + 1)`), or one at `t` with no sweep, each the
//!   tween's own transform and effects baked in (`compose.shape_layer`), named `NAME t=0.25`, inserted above the
//!   tween; the tween stays, hidden, so the morph can be re-tuned and exploded again.

use std::collections::HashMap;
use std::sync::Arc;

use axibridge_engine::compose as ec;
use axibridge_engine::context::{EffectContext, Exactness};
use axibridge_engine::Path;
use serde_json::{json, Value};

use super::{Applied, Document};
use crate::groups::{chain, descendants, normalize_animation_order};
use crate::model::{complete_layer, complete_tween_params, get_str, source, source_type, Block, Obj};

impl Document {
    /// `create_tween_layer(a_id, b_id)`; selects the new tween.
    pub fn create_tween_layer(&mut self, a: &str, b: &str) -> Result<Applied, String> {
        let la = self.state.layer(a)?.clone();
        let lb = self.state.layer(b)?.clone();
        if get_str(&la, "animation_owner_id").is_some() || get_str(&lb, "animation_owner_id").is_some() {
            return Err("owned keyframes cannot be shared with another animation".into());
        }
        let json = self.state.to_python_json();
        let project = ec::Project::from_json(&json)?;
        let geo = |id: &str| self.state.geometry.get(id).map(|g| g.paths.clone()).unwrap_or_default();
        if let Some(reason) = axibridge_engine::tween::check_compatible(&json, &project, a, b, &geo(a), &geo(b))? {
            return Err(reason);
        }
        let mut p = self.state.clone();
        let ca = chain(&p, get_str(&la, "group_id"))?;
        let cb = chain(&p, get_str(&lb, "group_id"))?;
        let shared: Vec<&String> = ca.iter().zip(&cb).filter(|(x, y)| x == y).map(|(x, _)| x).collect();
        let group_id = shared.last().map(|g| (*g).clone());
        let new_id = self.new_id();
        let mut params = Obj::new();
        params.insert("a".into(), json!(a));
        params.insert("b".into(), json!(b));
        let layer = complete_layer(
            &json!({
                "id": new_id,
                "group_id": group_id,
                "name": format!("{} ⇄ {}", get_str(&la, "name").unwrap_or(""), get_str(&lb, "name").unwrap_or("")),
                "source": { "type": "tween", "params": complete_tween_params(&params)? },
                "pen_id": la.get("pen_id").cloned().unwrap_or(Value::Null),
            }),
            None,
        )?;
        let ia = p.layer_index(a).ok_or_else(|| format!("'{a}'"))?;
        let ib = p.layer_index(b).ok_or_else(|| format!("'{b}'"))?;
        let mut idx = ia.max(ib);
        // Do not split an existing child-group block when the references have different parents.
        let child_chain = chain(&p, get_str(&p.layers[idx], "group_id"))?;
        let deeper: Vec<String> = match &group_id {
            Some(g) => match child_chain.iter().position(|x| x == g) {
                Some(at) => child_chain[at + 1..].to_vec(),
                None => return Err(format!("{g} is not in the list")),
            },
            None => child_chain,
        };
        if let Some(first) = deeper.first() {
            idx = descendants(&p, first)?.into_iter().max().map_or(idx, |m| m + 1);
        }
        p.layers.insert(idx, Arc::new(layer.clone()));
        p.geometry.insert(new_id.clone(), Block::new(Vec::new()));
        normalize_animation_order(&mut p);
        self.commit(p, None);
        Ok(Applied { what: "interpolation layer", select: Some(vec![new_id]), answer: Value::Object(layer) })
    }

    /// `explode_tween(layer_id)`: the baked layers come back as `{"layers": [...]}`.
    pub fn explode_tween(&mut self, id: &str) -> Result<Applied, String> {
        let layer = self.state.layer(id)?.clone();
        if source_type(&layer) != "tween" {
            return Err("not an interpolation layer".into());
        }
        let stored = source(&layer).get("params").and_then(Value::as_object).cloned().unwrap_or_default();
        let tp = complete_tween_params(&stored)?;
        let t0 = tp["t"].as_f64().unwrap_or(0.5);
        let sweep = tp["sweep"].as_i64().unwrap_or(1);
        let ts: Vec<f64> = if sweep <= 1 { vec![t0] } else { (1..=sweep).map(|i| i as f64 / (sweep + 1) as f64).collect() };
        let diameters = self.diameters();
        let diameter = get_str(&layer, "pen_id").and_then(|p| diameters.get(p)).copied().unwrap_or(ec::DEFAULT_LINE_DIAMETER_MM);
        let source_geo: HashMap<String, Vec<Path>> = self.state.geometry.iter().map(|(k, g)| (k.clone(), g.paths.clone())).collect();
        let base_json = self.state.to_python_json();
        let base = ec::Project::from_json(&base_json)?;
        let placed = base.layers.iter().find(|l| l.id == id).ok_or_else(|| format!("'{id}'"))?;
        let ctx = EffectContext {
            layer_id: id.to_string(),
            translation: (placed.transform.e, placed.transform.f),
            seed: ec::layer_effect_seed(placed),
            page: Some(base.page),
            line_diameter_mm: diameter,
            exactness: Exactness::Exact,
        };
        let foreign = crate::door_memo::foreign();
        let mut p = self.state.clone();
        let idx = p.layer_index(id).ok_or_else(|| format!("'{id}'"))?;
        let mut created = Vec::new();
        for (i, t) in ts.iter().enumerate() {
            // The step: the tween at `t`, one copy, materialised as Python's `tween.materialize(step, …)` does.
            let mut json = base_json.clone();
            if let Some(l) = json["layers"].as_array_mut().and_then(|ls| ls.iter_mut().find(|l| l["id"].as_str() == Some(id))) {
                let mut sp = stored.clone();
                sp.insert("t".into(), json!(t));
                sp.insert("sweep".into(), json!(1));
                l["source"]["params"] = Value::Object(sp);
            }
            let project = ec::Project::from_json(&json)?;
            let paths = axibridge_engine::tween::materialize_layer(&json, &project, id, &source_geo, &diameters)?;
            let moved = ec::transform_paths(&paths, &placed.transform);
            let shaped = ec::apply_effect_stack_with(moved, &placed.effects, &ctx, Some(&foreign))?;
            let mut data = layer.clone();
            data.shift_remove("id");
            data.insert("name".into(), json!(format!("{} t={t:.2}", get_str(&layer, "name").unwrap_or(""))));
            data.insert("visible".into(), json!(true));
            data.insert("transform".into(), json!({ "a": 1.0, "b": 0.0, "c": 0.0, "d": 1.0, "e": 0.0, "f": 0.0 }));
            data.insert("effects".into(), json!([]));
            data.insert("effect_seed".into(), Value::Null);
            data.insert("source".into(), json!({ "type": "baked" }));
            let new_id = self.new_id();
            let mut v = Obj::new();
            v.insert("id".into(), json!(new_id));
            v.extend(data);
            let nl = complete_layer(&Value::Object(v), None)?;
            p.layers.insert(idx + 1 + i, Arc::new(nl.clone()));
            p.geometry.insert(new_id, Block::new(shaped));
            created.push(Value::Object(nl));
        }
        let at = p.layer_index(id).ok_or_else(|| format!("'{id}'"))?;
        p.layer_mut(at).insert("visible".into(), json!(false));
        self.commit(p, None);
        Ok(Applied { what: "exploded", select: None, answer: json!({ "layers": created }) })
    }
}
