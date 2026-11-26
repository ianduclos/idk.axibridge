//! The Fill tool's operation (`Session.add_fill_layer`): one found face frozen as a "Found face" pen layer, already
//! styled with the chosen fill effect and outline, in one undo step. Validated before anything changes: a stale
//! revision, an unknown fill, both Fill and Outline off, a click outside every face, or a fit the checks refuse leave
//! no step and no revision.
//!
//! The face comes from the drawing in one of two ways. The app found it itself on the drawing of `revision` (the
//! canvas's hover preview, off the UI thread) and sends its `subpaths`: they are checked again here (the click is
//! inside, the pen draws exactly them). Without `subpaths` (agents, the parity harness) the current state is resolved
//! exactly, as `Session.preview_fill_face` resolves it, and the face is found here.

use super::*;
use axibridge_engine::compose::{ResolveOptions, Resolver};
use axibridge_engine::context::Exactness;
use axibridge_engine::face;

/// The fill effects the Fill tool offers (`api.FILL_EFFECTS`); each has an `outline` param.
pub const FILL_EFFECTS: [&str; 4] = ["hatch_fill", "offset_fill", "offset_fill_v2", "eigen_fill"];

fn point_of(v: Option<&Value>) -> Result<(f64, f64), String> {
    let a = v.and_then(Value::as_array).filter(|a| a.len() == 2).ok_or("`point`: [x, y] is required")?;
    match (a[0].as_f64(), a[1].as_f64()) {
        (Some(x), Some(y)) => Ok((x, y)),
        _ => Err("`point`: [x, y] numbers are required".into()),
    }
}

impl Document {
    /// The paths a face is found among: every layer of the exact drawing of the current state at `master_t`.
    pub fn fill_paths(&self, master_t: Option<f64>) -> Result<Vec<Path>, String> {
        let mut resolver = Resolver::new(ResolveOptions::fast())?;
        resolver.opts.exactness = Exactness::Exact;
        match crate::resolve::resolve(self.state(), &self.pens, &self.unreadable, &mut resolver, master_t)? {
            Ok(drawing) => Ok(drawing.layers.iter().flat_map(|(_, p)| p.iter().cloned()).collect()),
            Err(what) => Err(format!("the drawing needs modules the Rust engine lacks: {}", what.join(", "))),
        }
    }

    /// `add_fill_layer(point, revision, gap_mm, detail, master_t, fill_effect, outline)`, with the app's own
    /// `subpaths` when it found the face itself.
    pub fn add_fill_layer(&mut self, op: &Value) -> Result<Applied, String> {
        let point = point_of(op.get("point"))?;
        let gap = op.get("gap_mm").and_then(Value::as_f64).unwrap_or(0.0);
        let detail = op.get("detail").and_then(Value::as_f64).unwrap_or(1.0);
        let master_t = op.get("master_t").and_then(Value::as_f64);
        let fill_effect = match op.get("fill_effect") {
            None | Some(Value::Null) => None,
            Some(Value::String(e)) if FILL_EFFECTS.contains(&e.as_str()) => Some(e.clone()),
            Some(other) => return Err(format!("`fill_effect`: one of {} or null, not {other}", FILL_EFFECTS.join(", "))),
        };
        let outline = op.get("outline").and_then(Value::as_bool).unwrap_or(true);
        if fill_effect.is_none() && !outline {
            return Err("Fill and Outline can't both be off".into());
        }
        if let Some(rev) = op.get("revision").filter(|v| !v.is_null()) {
            if rev.as_u64() != Some(self.rev()) {
                return Err("Drawing changed; preview the face again".into());
            }
        }
        if !(0.0..=5.0).contains(&gap) || !(0.0..=1.0).contains(&detail) {
            return Err("Gap must be between 0 and 5 mm and Detail between 0 and 1".into());
        }
        let subpaths = match op.get("subpaths") {
            Some(Value::Array(subs)) => {
                face::check_capture(subs, point, self.state.bed())?;
                subs.clone()
            }
            _ => face::capture_face(&self.fill_paths(master_t)?, point, gap, detail, self.state.bed())?.1,
        };
        let params = json!({"subpaths": subpaths, "flatten_tol": 0.05});
        let paths = Self::flatten(Self::generate("pen", &params, self.state.bed())?);
        let mut effects = Vec::new();
        if let Some(e) = &fill_effect {
            let mut defaults = crate::catalog::catalog()
                .effect(e)
                .and_then(|m| m.get("defaults"))
                .and_then(Value::as_object)
                .cloned()
                .ok_or_else(|| format!("unknown effect module: '{e}'"))?;
            defaults.insert("outline".into(), json!(outline));
            effects.push(json!({"effect": e, "enabled": true, "params": defaults}));
        }
        let effects = door_layer::completed_effects(&Value::Array(effects), &json!([]))?;
        let id = self.new_id();
        let layer = complete_layer(
            &json!({
                "id": id,
                "name": "Found face",
                "source": {"type": "generator", "generator": "pen", "params": params},
                "transform": Affine::IDENTITY.to_json(),
                "effects": effects,
            }),
            None,
        )?;
        let mut p = self.state.clone();
        p.layers.push(Arc::new(layer.clone()));
        p.geometry.insert(id.clone(), Block::generated(paths, "pen"));
        self.commit(p, None);
        Ok(Applied { what: "face filled", select: Some(vec![id]), answer: Value::Object(layer) })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn square_layer(doc: &mut Document) {
        let subs = json!([{"anchors": [
            {"x": 10.0, "y": 10.0, "in_handle": null, "out_handle": null},
            {"x": 50.0, "y": 10.0, "in_handle": null, "out_handle": null},
            {"x": 50.0, "y": 50.0, "in_handle": null, "out_handle": null},
            {"x": 10.0, "y": 50.0, "in_handle": null, "out_handle": null}], "closed": true}]);
        let params = json!({"subpaths": subs, "flatten_tol": 0.05});
        doc.add_generator_layer("pen", params.as_object().unwrap()).unwrap();
    }

    #[test]
    fn a_click_inside_makes_one_styled_layer_in_one_step_and_refusals_change_nothing() {
        let mut doc = Document::new(State::from_python_json(&json!({"name": "fill"})).unwrap());
        square_layer(&mut doc);
        let rev = doc.rev();
        let layers = doc.state().layers.len();
        // refusals: outside, both off, stale revision, unknown fill
        for op in [
            json!({"point": [5.0, 5.0]}),
            json!({"point": [20.0, 20.0], "fill_effect": null, "outline": false}),
            json!({"point": [20.0, 20.0], "revision": rev + 7}),
            json!({"point": [20.0, 20.0], "fill_effect": "jitter"}),
        ] {
            assert!(doc.add_fill_layer(&op).is_err(), "{op}");
            assert_eq!((doc.rev(), doc.state().layers.len()), (rev, layers));
        }
        let applied = doc.add_fill_layer(&json!({"point": [20.0, 20.0], "revision": rev, "fill_effect": "hatch_fill", "outline": false})).unwrap();
        assert_eq!(doc.rev(), rev + 1);
        let layer = &applied.answer;
        assert_eq!(layer["name"], "Found face");
        assert_eq!(layer["effects"][0]["effect"], "hatch_fill");
        assert_eq!(layer["effects"][0]["params"]["outline"], false);
        assert_eq!(layer["source"]["params"]["subpaths"][0]["anchors"].as_array().unwrap().len(), 4);
        doc.undo().unwrap();
        assert_eq!(doc.state().layers.len(), layers);
    }
}
