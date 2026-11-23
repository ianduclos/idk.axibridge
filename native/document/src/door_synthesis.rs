//! `keep_synthesis_group(params, replace)`: a Synthesis score kept as a group, as the web bench's Keep makes it
//! (`Session.keep_synthesis`, `axibridge/synthesis_session.py`), one undo step. Python makes the members through the
//! door (`keep_synthesis`, in a throwaway session); the document mints its own ids in Python's order and, with
//! `replace`, swaps the members of a kept synthesis group in place: the same group (renamed to the score's label),
//! the members where the old ones stood, on the old members' transform, as the session's `replace` does.

use super::door_layer::refused;
use super::*;
use crate::door;

impl Document {
    pub fn keep_synthesis_group(&mut self, params: &Obj, replace: Option<&str>) -> Result<Applied, String> {
        const SOURCE: &str = "synthesis";
        let label = SourceInfo::get(SOURCE).map(|i| i.label().to_string()).unwrap_or_else(|| "Synthesis".into());
        // What `replace` names is checked before Python is asked (the session checks it before it mints anything).
        let old: Vec<usize> = match replace {
            None => Vec::new(),
            Some(gid) => {
                if !self.state.groups.iter().any(|g| g.get("id").and_then(Value::as_str) == Some(gid)) {
                    return Err(format!("group {gid} not found"));
                }
                let old: Vec<usize> = (0..self.state.layers.len()).filter(|&i| self.state.layers[i].get("group_id").and_then(Value::as_str) == Some(gid)).collect();
                let synthesis = |i: &usize| {
                    let l = &self.state.layers[*i];
                    source(l).get("type").and_then(Value::as_str) == Some("generator") && crate::model::generator(l) == Some(SOURCE)
                };
                if old.is_empty() || !old.iter().all(synthesis) {
                    return Err("only a kept synthesis group (its members, no other layers) can be replaced".into());
                }
                let gone: HashSet<String> = old.iter().map(|i| id_of(&self.state.layers[*i]).to_string()).collect();
                let used = self.state.layers.iter().filter(|l| !gone.contains(id_of(l))).any(|l| {
                    l.get("animation_owner_id").and_then(Value::as_str).is_some_and(|o| gone.contains(o))
                        || (source(l).get("type").and_then(Value::as_str) == Some("tween") && crate::model::tween_ref_ids(l).iter().any(|r| gone.contains(r)))
                });
                if used {
                    return Err("an interpolation or animation uses a member of this group: keep as a new group".into());
                }
                old
            }
        };
        let assets = self.door_assets()?;
        let kept = door::keep_synthesis(&Value::Object(params.clone()), self.state.view(), Some(&assets)).map_err(|e| refused(&label, e))?;
        let mut p = self.state.clone();
        // Python minted the ids of the pens it added before anything else.
        for _ in 0..kept.pens_minted {
            let _ = self.new_id();
        }
        let name = kept.group.get("name").cloned().unwrap_or_else(|| json!("Synthesis"));
        let (gid, group, transform) = match replace {
            Some(gid) => {
                let at = p.groups.iter().position(|g| g.get("id").and_then(Value::as_str) == Some(gid)).ok_or("group vanished")?;
                let mut g = (*p.groups[at]).clone();
                g.insert("name".into(), name);
                p.groups[at] = Arc::new(g.clone());
                (gid.to_string(), g, Some(self.state.layers[old[0]].get("transform").cloned().unwrap_or(Value::Null)))
            }
            None => {
                let gid = self.new_id();
                let mut g = kept.group.as_object().cloned().ok_or("the Python door gave no group")?;
                g.insert("id".into(), json!(gid));
                let g = crate::model::complete_group(&Value::Object(g), None)?;
                p.groups.push(Arc::new(g.clone()));
                (gid, g, None)
            }
        };
        let mut ids: HashMap<String, String> = HashMap::new();
        for minted in &kept.minted {
            let new = loop {
                let id = self.new_id();
                if !ids.values().any(|v| *v == id) && id != gid {
                    break id;
                }
            };
            ids.insert(minted.clone(), new);
        }
        let mut members = Vec::new();
        let mut made = Vec::new();
        for (layer, paths) in kept.layers {
            let mut layer = layer.as_object().cloned().ok_or("the Python door gave a layer that is not an object")?;
            let was = layer.get("id").and_then(Value::as_str).unwrap_or("").to_string();
            let id = ids.get(&was).cloned().ok_or("the Python door's layer ids and minting order differ")?;
            layer.insert("id".into(), json!(id));
            layer.insert("group_id".into(), json!(gid));
            if let Some(t) = &transform {
                layer.insert("transform".into(), t.clone());
            }
            let layer = crate::model::complete_layer(&Value::Object(layer), None)?;
            p.geometry.insert(id.clone(), Block::made(paths, Some(made_with_python(SOURCE, kept.rev))));
            members.push(Value::Object(layer.clone()));
            made.push(Arc::new(layer));
        }
        if old.is_empty() {
            p.layers.extend(made);
        } else {
            let at = old[0];
            let gone: HashSet<String> = old.iter().map(|i| id_of(&self.state.layers[*i]).to_string()).collect();
            for id in &gone {
                p.geometry.remove(id);
            }
            let rest: Vec<Arc<Obj>> = p.layers.iter().filter(|l| !gone.contains(id_of(l))).cloned().collect();
            let mut layers: Vec<Arc<Obj>> = rest[..at].to_vec();
            layers.extend(made);
            layers.extend(rest[at..].iter().cloned());
            p.layers = layers;
        }
        if !kept.pens_used.is_empty() {
            let meta = Arc::make_mut(&mut p.meta);
            let mut pens = meta.get("pens_used").and_then(Value::as_object).cloned().unwrap_or_default();
            for (id, pen) in &kept.pens_used {
                pens.insert(id.clone(), crate::model::complete_pen(pen)?);
            }
            meta.insert("pens_used".into(), Value::Object(pens));
        }
        self.commit_hierarchy(p)?;
        let ids: Vec<String> = members.iter().filter_map(|l| l.get("id").and_then(Value::as_str).map(String::from)).collect();
        let what = if replace.is_some() { "replaced the kept group" } else { "kept as a group" };
        Ok(Applied { what, select: Some(ids), answer: json!({"group": Value::Object(group), "layers": members, "pens_new": kept.pens_new}) })
    }
}
