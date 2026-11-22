//! Layer operations: add a generator layer, delete, duplicate, reorder, rename, group and ungroup. Each is one
//! request to the engine and one undo step there; the app keeps no geometry of its own. The endpoints are the web
//! app's: a selection of layers and groups goes to `/api/compose/selection/*` as typed targets (`main.js`
//! `duplicateSelection`, the Backspace handler), a lone animation keyframe to its own layer endpoint, and a drag in
//! a project without groups to `/api/layers/order` (`compose.js` `dropLayer`); with groups, to the reparent endpoint
//! (`group_ui.js`).

use crate::Scene;
use crate::form;
use crate::server::{Change, Group, Pick, ProjectLayer};
use craft::layers::ui::panel::{LayerMove, LayerPosition};
use serde_json::{Value, json};
use std::collections::HashSet;

/// The groups of `group_id`'s chain, outermost first.
pub fn chain(groups: &[Group], group_id: Option<&str>) -> Vec<String> {
    let mut out: Vec<String> = Vec::new();
    let mut at = group_id.map(str::to_owned);
    while let Some(id) = at {
        if out.contains(&id) {
            break;
        }
        at = groups.iter().find(|group| group.id == id).and_then(|group| group.parent_id.clone());
        out.push(id);
    }
    out.reverse();
    out
}

/// The rows directly under `parent` (`None`: the top level), topmost first: groups and layers.
pub fn children(layers: &[ProjectLayer], groups: &[Group], parent: Option<&str>) -> Vec<String> {
    let mut seen = HashSet::new();
    let mut out = Vec::new();
    // The project lists layers bottom first; a group stands where its layers are.
    for layer in layers {
        let path = chain(groups, layer.group_id.as_deref());
        let child = match parent {
            None => path.first().cloned().unwrap_or_else(|| layer.id.clone()),
            Some(group) => match path.iter().position(|held| held == group) {
                Some(at) => path.get(at + 1).cloned().unwrap_or_else(|| layer.id.clone()),
                None => continue,
            },
        };
        if seen.insert(child.clone()) {
            out.push(child);
        }
    }
    out.reverse();
    out
}

/// Whether a layer is drawn: its own eye and every group above it.
pub fn shown(layer: &ProjectLayer, groups: &[Group]) -> bool {
    layer.visible && layer.inherited_visible && group_shown(groups, layer.group_id.as_deref())
}

/// Whether the group `id` and every group above it are on.
pub fn group_shown(groups: &[Group], id: Option<&str>) -> bool {
    chain(groups, id).iter().all(|id| groups.iter().find(|group| group.id == *id).is_none_or(|group| group.visible && group.inherited_visible))
}

impl Scene {
    pub fn group(&self, id: &str) -> Option<&Group> {
        self.groups.iter().find(|group| group.id == id)
    }

    pub fn layer_at(&self, id: &str) -> Option<usize> {
        self.layers.iter().position(|layer| layer.id == id)
    }

    /// The selected rows, layers then groups; the lead is last.
    pub fn selection_ids(&self) -> Vec<String> {
        let layers = self.selected.iter().filter_map(|at| self.layers.get(*at)).map(|layer| layer.id.clone());
        let groups = self.groups_selected.iter().cloned();
        if self.group_lead { layers.chain(groups).collect() } else { groups.chain(layers).collect() }
    }

    /// Selects `ids`, layers and groups; the last is the lead.
    pub fn select_ids(&mut self, ids: &[String]) {
        self.selected = ids.iter().filter_map(|id| self.layer_at(id)).collect();
        self.groups_selected = ids.iter().filter(|id| self.group(id).is_some()).cloned().collect();
        self.group_lead = ids.last().is_some_and(|id| self.group(id).is_some());
    }

    /// Adds or removes one row from the selection; an added row becomes the lead.
    pub fn toggle_selected(&mut self, id: &str) {
        if self.group(id).is_some() {
            match self.groups_selected.iter().position(|held| held == id) {
                Some(at) => {
                    self.groups_selected.remove(at);
                    self.group_lead = self.selected.is_empty() && !self.groups_selected.is_empty();
                }
                None => {
                    self.groups_selected.push(id.to_owned());
                    self.group_lead = true;
                }
            }
        } else if let Some(layer) = self.layer_at(id) {
            match self.selected.iter().position(|held| *held == layer) {
                Some(at) => {
                    self.selected.remove(at);
                    self.group_lead = self.selected.is_empty() && !self.groups_selected.is_empty();
                }
                None => {
                    self.selected.push(layer);
                    self.group_lead = false;
                }
            }
        }
    }

    pub fn clear_selection(&mut self) {
        self.selected.clear();
        self.groups_selected.clear();
        self.group_lead = false;
    }

    /// The parent group of a row.
    pub fn parent_of(&self, id: &str) -> Option<String> {
        match self.group(id) {
            Some(group) => group.parent_id.clone(),
            None => self.layer_at(id).and_then(|at| self.layers[at].group_id.clone()),
        }
    }

    /// The editing unit a row stands for: an animation keyframe stands for its master.
    pub(crate) fn owner(&self, id: &str) -> String {
        self.layer_at(id).and_then(|at| self.layers[at].animation_owner_id.clone()).filter(|owner| self.layer_at(owner).is_some()).unwrap_or_else(|| id.to_owned())
    }

    /// `ids` as the engine's typed targets (`{"kind", "id"}`), keyframes standing for their master.
    fn targets(&self, ids: &[String]) -> Vec<Value> {
        let mut seen = HashSet::new();
        let mut out = Vec::new();
        for id in ids {
            let (kind, id) = if self.group(id).is_some() { ("group", id.clone()) } else { ("layer", self.owner(id)) };
            if seen.insert(id.clone()) {
                out.push(json!({ "kind": kind, "id": id }));
            }
        }
        out
    }

    /// The one animation keyframe `ids` names, when it names exactly that: it has endpoints of its own.
    fn lone_key(&self, ids: &[String]) -> Option<String> {
        let [id] = ids else { return None };
        self.layer_at(id).filter(|at| self.layers[*at].animation_owner_id.is_some()).map(|_| id.clone())
    }

    /// The layers `ids` stand for: a group's layers, a master's keyframes.
    pub(crate) fn members(&self, ids: &[String]) -> HashSet<String> {
        if let Some(key) = self.lone_key(ids) {
            return HashSet::from([key]);
        }
        let groups: HashSet<&String> = ids.iter().filter(|id| self.group(id).is_some()).collect();
        let owners: HashSet<String> = ids.iter().filter(|id| self.group(id).is_none()).map(|id| self.owner(id)).collect();
        self.layers
            .iter()
            .filter(|layer| {
                let in_group = chain(&self.groups, layer.group_id.as_deref()).iter().any(|g| groups.contains(g));
                in_group || owners.contains(&layer.id) || layer.animation_owner_id.as_ref().is_some_and(|owner| owners.contains(owner))
            })
            .map(|layer| layer.id.clone())
            .collect()
    }

    pub(crate) fn call(&mut self, method: &'static str, path: impl Into<String>, body: Value, what: &'static str, pick: Pick) {
        // An inspector edit still waiting is stored first, so it lands on the layer it was made on.
        self.send_unsaved();
        self.worker.change(Change::Call { method, path: path.into(), body, what, pick });
    }

    /// A new layer from the generator `module` with its defaults: a fresh seed, and in a portrait project the
    /// view-tagged defaults remapped, as the web's generator form does. The new layer is selected and its
    /// Generator row opens.
    pub fn add_generator(&mut self, module: &str) {
        let Some(found) = self.modules.sources.get(module) else { return };
        let mut params = found.defaults.clone();
        form::roll_seed(&found.schema, &mut params, &mut self.inspector.seed);
        form::apply_view_defaults(&found.schema, &mut params, self.portrait);
        // An image-driven generator starts on the project's first image, where it has one: the engine refuses one
        // with no image, and the browser has no image picker.
        if let (Some(first), Some(properties)) = (self.catalog.assets.first(), found.schema.get("properties").and_then(Value::as_object)) {
            let asset = |spec: &Value| {
                spec.get("format").and_then(Value::as_str) == Some("asset")
                    || spec.get("anyOf").and_then(Value::as_array).is_some_and(|options| options.iter().any(|o| o.get("format").and_then(Value::as_str) == Some("asset")))
            };
            for (key, spec) in properties {
                let empty = params.get(key).is_none_or(|value| value.is_null() || value.as_str() == Some(""));
                if asset(spec) && empty {
                    params.insert(key.clone(), json!(first.name));
                }
            }
        }
        self.call("POST", "/api/layers/generate", json!({ "module": module, "params": params }), "layer added", Pick::Layer);
    }

    /// Deletes `ids` (layers and groups) as one undo step; the layer below them takes the selection.
    pub fn delete_ids(&mut self, ids: &[String]) {
        if ids.is_empty() {
            return;
        }
        let doomed = self.members(ids);
        let at: Vec<usize> = self.layers.iter().enumerate().filter(|(_, layer)| doomed.contains(&layer.id)).map(|(at, _)| at).collect();
        let below = at.first().and_then(|first| self.layers[..*first].iter().rev().find(|layer| !doomed.contains(&layer.id)));
        let above = at.last().and_then(|last| self.layers[last + 1..].iter().find(|layer| !doomed.contains(&layer.id)));
        let next = below.or(above).map(|layer| vec![layer.id.clone()]).unwrap_or_default();
        match self.lone_key(ids) {
            Some(key) => self.call("POST", "/api/layers/delete", json!({ "ids": [key] }), "deleted", Pick::Ids(next)),
            None => {
                let targets = self.targets(ids);
                self.call("POST", "/api/compose/selection/delete", json!({ "targets": targets }), "deleted", Pick::Ids(next));
            }
        }
    }

    /// Duplicates `ids` as one undo step; the copies are selected.
    pub fn duplicate_ids(&mut self, ids: &[String]) {
        if ids.is_empty() {
            return;
        }
        match self.lone_key(ids) {
            Some(key) => self.call("POST", format!("/api/layers/{key}/duplicate"), json!({}), "duplicated", Pick::Layer),
            None => {
                let targets = self.targets(ids);
                self.call("POST", "/api/compose/selection/duplicate", json!({ "targets": targets }), "duplicated", Pick::Targets);
            }
        }
    }

    /// Wraps `ids` (consecutive siblings) in a new group, which is selected.
    pub fn group_ids(&mut self, ids: &[String]) {
        if ids.is_empty() {
            self.status = "select the layers to group".to_owned();
            return;
        }
        let targets = self.targets(ids);
        self.call("POST", "/api/compose/groups", json!({ "targets": targets }), "grouped", Pick::Group);
    }

    /// Dissolves the selected groups; what they held is selected.
    pub fn ungroup_selection(&mut self) {
        let groups = self.groups_selected.clone();
        if groups.is_empty() {
            self.status = "select a group to ungroup".to_owned();
            return;
        }
        let targets = self.targets(&groups);
        self.call("POST", "/api/compose/selection/ungroup", json!({ "targets": targets }), "ungrouped", Pick::Targets);
    }

    /// Places `ids` by `delta` (a placement in millimetres, as `{a..f}` in `body`) as one undo step: the selection's
    /// transform endpoint, or a lone animation keyframe's own placement, as the web app's `transformSelection` does.
    pub fn place_ids(&mut self, ids: &[String], delta: &craft_behavior::kurbo::Affine, body: Value, what: &'static str) {
        if ids.is_empty() {
            return;
        }
        match self.lone_key(ids) {
            Some(key) => {
                let Some(at) = self.layer_at(&key) else { return };
                let t = self.layers[at].transform;
                let [a, b, c, d, e, f] = (*delta * craft_behavior::kurbo::Affine::new([t.a, t.b, t.c, t.d, t.e, t.f])).as_coeffs();
                self.call("PATCH", format!("/api/layers/{key}"), json!({ "transform": { "a": a, "b": b, "c": c, "d": d, "e": e, "f": f } }), what, Pick::Keep);
            }
            None => {
                let targets = self.targets(ids);
                self.call("POST", "/api/compose/selection/transform", json!({ "targets": targets, "delta": body }), what, Pick::Keep);
            }
        }
    }

    /// Renames a layer or a group.
    pub fn rename(&mut self, id: &str, name: &str) {
        if self.group(id).is_some() {
            self.call("PATCH", format!("/api/compose/groups/{id}"), json!({ "name": name }), "renamed", Pick::Keep);
        } else if let Some(at) = self.layer_at(id) {
            self.layers[at].name = name.to_owned();
            self.send_unsaved();
            self.worker.change(Change::Patch { layer: id.to_owned(), patch: json!({ "name": name }), what: "renamed" });
        }
    }

    /// Sets a layer's or a group's eye; `store` sends it (a sweep shows as it goes and is stored when it ends).
    pub fn set_visible(&mut self, id: &str, on: bool, store: bool) {
        if let Some(at) = self.layer_at(id) {
            self.layers[at].visible = on;
            if store {
                self.send_unsaved();
                self.worker.change(Change::Patch { layer: id.to_owned(), patch: json!({ "visible": on }), what: "visibility" });
            }
        } else if let Some(group) = self.groups.iter_mut().find(|group| group.id == id) {
            group.visible = on;
            if store {
                self.call("PATCH", format!("/api/compose/groups/{id}"), json!({ "visible": on }), "visibility", Pick::Keep);
            }
        }
    }

    /// Moves the dragged rows where the panel dropped them; with Alt held, duplicates them instead (the copies land
    /// beside the originals, not at the drop).
    pub fn drop_rows(&mut self, mv: &LayerMove<String>) {
        let moved = mv.layers.clone();
        if moved.is_empty() {
            return;
        }
        if mv.copy {
            self.duplicate_ids(&moved);
            return;
        }
        let flat = self.groups.is_empty() && moved.iter().all(|id| self.layer_at(id).is_some());
        if flat && matches!(mv.position, LayerPosition::Before | LayerPosition::After) {
            // The panel lists the topmost first; the project, the bottom first.
            let mut shown: Vec<String> = self.layers.iter().rev().map(|layer| layer.id.clone()).filter(|id| !moved.contains(id)).collect();
            let Some(at) = shown.iter().position(|id| *id == mv.target) else { return };
            let at = if mv.position == LayerPosition::After { at + 1 } else { at };
            shown.splice(at..at, moved.iter().cloned());
            shown.reverse();
            self.call("POST", "/api/layers/order", json!({ "ids": shown }), "reordered", Pick::Ids(moved));
            return;
        }
        let target = if self.group(&mv.target).is_some() { mv.target.clone() } else { self.owner(&mv.target) };
        let units: HashSet<String> = moved.iter().map(|id| if self.group(id).is_some() { id.clone() } else { self.owner(id) }).collect();
        let (parent, before) = match mv.position {
            LayerPosition::Into => (Some(target), None),
            // Below the target in the panel: in the drawing order, just before it.
            LayerPosition::After => (self.parent_of(&target), Some(target)),
            // Above the target: before the sibling above it, or at the top of the parent.
            _ => {
                let parent = self.parent_of(&target);
                let siblings: Vec<String> = children(&self.layers, &self.groups, parent.as_deref())
                    .into_iter()
                    .filter(|id| !units.contains(id) && self.layer_at(id).is_none_or(|at| self.layers[at].animation_owner_id.is_none()))
                    .collect();
                let at = siblings.iter().position(|id| *id == target);
                (parent, at.and_then(|at| at.checked_sub(1)).map(|above| siblings[above].clone()))
            }
        };
        let targets = self.targets(&moved);
        self.call("POST", "/api/compose/selection/reparent", json!({ "targets": targets, "parent_id": parent, "before_id": before }), "moved", Pick::Ids(moved));
    }
}
