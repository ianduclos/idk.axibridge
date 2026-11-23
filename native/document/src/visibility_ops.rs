//! Several layers' eyes set in one undo step (`set_visibility`): the Layers panel's Show only this layer (Photoshop's
//! Alt-click on an eye) and its way back. Python's `Session` has no such method: the web app sends one
//! `update_layer(id, {visible})` per layer, one undo step each (BACKLOG "Known gaps"). Each layer is changed exactly
//! as `update_layer`'s `visible` changes it (`inherited_visible` set true with it), validated before anything
//! changes, under one checkpoint. The parity harness's reference is that: one `_checkpoint()` and `update_layer`'s
//! field writes per layer (`parity/docops.py` `set_visibility`).

use super::*;

impl Document {
    /// `{id: visible, ...}` in one undo step. Refused, with nothing changed: an unknown id, an animation keyframe
    /// shown (its visibility is its master's, as `update_layer` refuses), or nothing that would change.
    pub fn set_visibility(&mut self, wanted: &Obj) -> Result<Applied, String> {
        let mut p = self.state.clone();
        let mut changed = Vec::new();
        for (id, v) in wanted {
            let on = v.as_bool().ok_or_else(|| format!("`visible.{id}`: true or false"))?;
            let idx = self.state.layer_index(id).ok_or_else(|| format!("unknown layer: '{id}'"))?;
            let layer = &self.state.layers[idx];
            if on && get_str(layer, "animation_owner_id").is_some() {
                return Err("visibility and occlusion belong to the animation master".into());
            }
            let same = get_bool(layer, "visible", true) == on && get_bool(layer, "inherited_visible", true);
            if same {
                continue;
            }
            let mut data = (**layer).clone();
            data.insert("visible".into(), json!(on));
            data.insert("inherited_visible".into(), json!(true));
            *p.layer_mut(idx) = complete_layer(&Value::Object(data), None)?;
            changed.push(id.clone());
        }
        if changed.is_empty() {
            return Err("those layers are already shown that way".into());
        }
        self.commit(p, None);
        Ok(Applied { what: "visibility", select: None, answer: json!({ "changed": changed }) })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn show_only_is_one_step_and_a_refusal_changes_nothing() {
        let mut doc = Document::new(State::from_python_json(&json!({"name": "eyes"})).unwrap());
        for _ in 0..3 {
            doc.add_generator_layer("rectangle", &Obj::new()).unwrap();
        }
        let ids: Vec<String> = doc.state().layers.iter().map(|l| id_of(l).to_owned()).collect();
        let rev = doc.rev();
        let mut only = Obj::new();
        only.insert(ids[0].clone(), json!(true));
        assert!(doc.set_visibility(&only).is_err(), "nothing to change");
        only.insert("nope".into(), json!(false));
        assert!(doc.set_visibility(&only).is_err());
        assert_eq!(doc.rev(), rev);
        let mut only = Obj::new();
        for (i, id) in ids.iter().enumerate() {
            only.insert(id.clone(), json!(i == 1));
        }
        doc.set_visibility(&only).unwrap();
        assert_eq!(doc.rev(), rev + 1);
        let shown: Vec<bool> = doc.state().layers.iter().map(|l| get_bool(l, "visible", true)).collect();
        assert_eq!(shown, [false, true, false]);
        doc.undo().unwrap();
        assert!(doc.state().layers.iter().all(|l| get_bool(l, "visible", true)));
    }
}
