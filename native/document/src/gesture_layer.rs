//! Gesture Studies and Hand Drift layers made by the Rust engine (`gesture_route`), decided per request: a study
//! the engine draws is added and regenerated here, exactly as `Session.add_generated_layer` and `regenerate_layer`
//! make it (the seed roll, `complete_params` pinning the library, the placement frame fitted onto the bed), its
//! geometry frozen with `made_with.engine = "rust"`, one undo step. Anything the engine does not draw answers `None`
//! and the caller goes on to the Python door (`door_layer.rs`), so the layer is the same whichever engine drew it.
//!
//! A child module of `ops`, like `door_layer`.

use super::*;
use crate::gesture_route::{self, Route};

impl Document {
    /// `params` completed as Python's `_completed` completes them, or `None` when only Python can.
    fn gesture_completed(module: &str, params: Obj) -> Option<Obj> {
        match module {
            "gesture_studies" => gesture_route::complete_gesture_params(&params).ok(),
            // `SynthesisSource.complete_params` pins the library from a play: Python's (the door's) for now.
            "synthesis" => None,
            // `HandDriftSource` keeps the default `complete_params` (the identity).
            _ => Some(params),
        }
    }

    /// `add_generated_layer(module, params)` for a gesture generator: the Rust engine when it draws the study, else
    /// the door (with the seed already rolled, so the document's seed sequence is rolled once, as Python's is).
    pub(super) fn add_gesture_layer(&mut self, module: &str, params: &Obj) -> Result<Applied, String> {
        let info = SourceInfo::get(module).ok_or_else(|| format!("unknown source module: '{module}'"))?;
        let mut params = params.clone();
        if let Some(top) = info.seed_top().filter(|_| !params.contains_key("seed")) {
            let s = (self.seeds)(0, top);
            params.insert("seed".into(), json!(s));
        }
        let Some(completed) = Self::gesture_completed(module, params.clone()) else { return self.add_door_layer(module, &params) };
        let cv = Value::Object(completed);
        let doc = match gesture_route::draw(module, &cv) {
            Route::Drawn(doc, _) => doc,
            Route::Door(_) => return self.add_door_layer(module, &params),
        };
        let (Some(w), Some(h)) = (doc.width, doc.height) else { return self.add_door_layer(module, &params) };
        let placement = super::door_layer::fit_frame_placement((w, h), self.state.view(), self.state.bed());
        let paths = Self::flatten(doc);
        let id = self.new_id();
        let layer = complete_layer(
            &json!({
                "id": id,
                "name": info.label(),
                "source": {"type": "generator", "generator": module, "params": cv},
                "transform": placement.to_json(),
                "frame_follow": false,
            }),
            None,
        )?;
        let mut p = self.state.clone();
        p.layers.push(Arc::new(layer.clone()));
        p.geometry.insert(id.clone(), Block::generated(paths, module));
        self.commit(p, None);
        Ok(Applied { what: "layer added", select: Some(vec![id]), answer: Value::Object(layer) })
    }

    /// `regenerate_layer(id, params, coalesce)` for a gesture layer: the Rust engine when it draws the study, else the
    /// door. Generated against the candidate first, so a refusal changes nothing.
    pub(super) fn regenerate_gesture(&mut self, id: &str, params: Option<Obj>, coalesce: Coalesce) -> Result<Applied, String> {
        let idx = self.state.layer_index(id).ok_or_else(|| format!("unknown layer: '{id}'"))?;
        let layer = self.state.layers[idx].clone();
        let gen = crate::model::generator(&layer).map(String::from).ok_or("layer was not generated; nothing to regenerate")?;
        // A frame offset folds into a time axis; neither gesture generator has one, so Python decides what it means.
        if layer.get("frame_offset").and_then(Value::as_f64).unwrap_or(0.0) != 0.0 {
            return self.regenerate_door(id, params, coalesce);
        }
        let keep = params.is_some();
        let given = match &params {
            Some(p) => match Self::gesture_completed(&gen, p.clone()) {
                Some(done) => done,
                None => return self.regenerate_door(id, params, coalesce),
            },
            None => source(&layer).get("params").and_then(Value::as_object).cloned().unwrap_or_default(),
        };
        let gv = Value::Object(given);
        let doc = match gesture_route::draw(&gen, &gv) {
            Route::Drawn(doc, _) => doc,
            Route::Door(_) => return self.regenerate_door(id, params, coalesce),
        };
        let mut p = self.state.clone();
        {
            let l = p.layer_mut(idx);
            let src = l.get_mut("source").and_then(Value::as_object_mut).ok_or("source")?;
            if keep {
                src.insert("params".into(), gv);
            }
            src.insert("type".into(), json!("generator"));
            src.insert("file".into(), Value::Null);
        }
        p.geometry.insert(id.to_string(), Block::generated(Self::flatten(doc), &gen));
        let answer = Value::Object((*p.layers[idx]).clone());
        self.commit(p, coalesce.key(id));
        Ok(Applied { what: "regenerated", select: None, answer })
    }
}
