//! The layers panel: the framework's `LayersPanel` over the project's flat layer list. An eye
//! changes the layer's visibility on the server; selection drives the inspector.

use crate::Scene;
use crate::server::{Change, Module, ProjectLayer};
use craft::behavior::{EditEvent, SelectionChange};
use craft::layers::ui::panel::{LayerColumn, LayersEvent, LayersPanel};
use craft::layers::ui::tree::{
    LayerInfo, LayerKind, LayerPart, LayerProperties, LayerRowKey, LayerSelection, LayerTree, LayersFooterState, SubRow, SubRowGroup, SubRows,
};
use craft::theme::Srgba;
use craft::ui::choice::Swatch;
use craft::ui::contract::Entry;
use egui::{Color32, Ui};
use std::collections::{HashMap, HashSet};

/// The project's layers as the panel reads them. Ids are the server's layer ids.
struct Tree<'a> {
    layers: &'a [ProjectLayer],
    selected: &'a [usize],
    modules: &'a HashMap<String, Module>,
    fx_open: &'a HashSet<String>,
}

impl Tree<'_> {
    fn get(&self, id: &str) -> Option<&ProjectLayer> {
        self.layers.iter().find(|layer| layer.id == id)
    }
}

impl LayerTree for Tree<'_> {
    type Id = String;

    fn children(&self, parent: Option<&String>) -> Vec<String> {
        if parent.is_some() {
            return Vec::new();
        }
        // The project lists layers bottom first; the panel wants the topmost first.
        self.layers.iter().rev().map(|layer| layer.id.clone()).collect()
    }

    fn parent(&self, _: &String) -> Option<String> {
        None
    }

    fn is_open(&self, _: &String) -> bool {
        false
    }

    fn effects_open(&self, id: &String) -> bool {
        self.fx_open.contains(id)
    }

    fn info(&self, id: &String) -> LayerInfo {
        let Some(layer) = self.get(id) else { return LayerInfo::new(String::new(), LayerKind::Pixel) };
        let mut info = LayerInfo::new(layer.name.clone(), LayerKind::Pixel);
        info.visible = layer.visible;
        info.dimmed = !layer.visible;
        info.has_effects = !layer.effects.is_empty();
        info.renamable = false;
        info
    }

    fn selection(&self) -> LayerSelection<String> {
        let ids: Vec<String> = self.selected.iter().filter_map(|at| self.layers.get(*at)).map(|layer| layer.id.clone()).collect();
        let active = ids.last().cloned();
        LayerSelection::new(ids, active, LayerPart::Pixels)
    }

    fn sub_rows(&self, id: &String, group: SubRowGroup) -> Option<SubRows> {
        let layer = self.get(id)?;
        if group != SubRowGroup::Effects || layer.effects.is_empty() {
            return None;
        }
        let label = |effect: &str| self.modules.get(effect).map_or_else(|| effect.to_owned(), |module| module.label.clone());
        let items = layer.effects.iter().map(|step| SubRow::new(label(&step.effect))).collect();
        Some(SubRows::new(SubRow::new("Effects"), items))
    }

    fn properties(&self) -> Option<LayerProperties> {
        None
    }

    fn blend_modes(&self, _: bool, _: &str) -> Vec<Entry<String>> {
        Vec::new()
    }

    fn footer(&self) -> LayersFooterState {
        LayersFooterState::new("Delete Layer")
    }
}

fn srgba(color: Color32) -> Srgba {
    Srgba::rgb(f32::from(color.r()) / 255.0, f32::from(color.g()) / 255.0, f32::from(color.b()) / 255.0)
}

pub fn show(ui: &mut Ui, scene: &mut Scene) {
    let events = {
        let tree = Tree { layers: &scene.layers, selected: &scene.selected, modules: &scene.modules.effects, fx_open: &scene.fx_open };
        let (layers, pens) = (&scene.layers, &scene.pens);
        // Each row ends with its pen colour.
        let pen = |id: &String, _: &LayerInfo| {
            let at = layers.iter().position(|layer| layer.id == *id);
            Swatch::new("Pen", srgba(at.and_then(|at| pens.get(at)).map_or(Color32::GRAY, |pen| pen.0)))
        };
        LayersPanel::new(&tree).settings(&scene.layers_settings).blend_rows(false).filter_bar(false).trailing(pen, |_, _| {}).show(ui).events
    };
    let index: HashMap<String, usize> = scene.layers.iter().enumerate().map(|(at, layer)| (layer.id.clone(), at)).collect();
    let at = |id: &String| index.get(id).copied();
    for event in events {
        match event {
            LayersEvent::Select(select) => match select.change {
                SelectionChange::Set(ids) => scene.selected = ids.iter().filter_map(at).collect(),
                SelectionChange::Toggle(id) => {
                    if let Some(layer) = at(&id) {
                        match scene.selected.iter().position(|held| *held == layer) {
                            Some(held) => drop(scene.selected.remove(held)),
                            None => scene.selected.push(layer),
                        }
                    }
                }
                SelectionChange::Clear => scene.selected.clear(),
                _ => {}
            },
            LayersEvent::Toggle(toggle) if toggle.column == LayerColumn::Visibility => {
                let Some(&on) = toggle.edit.landed() else { continue };
                // A sweep down the column updates as it goes and is stored when it ends.
                let stored = matches!(toggle.edit, EditEvent::Set { .. } | EditEvent::Commit { .. });
                for row in &toggle.rows {
                    if let LayerRowKey::Layer(id) = row
                        && let Some(layer) = at(id)
                    {
                        scene.layers[layer].visible = on;
                        if stored {
                            scene.worker.change(Change::Patch { layer: id.clone(), patch: serde_json::json!({ "visible": on }), what: "visibility" });
                        }
                    }
                }
            }
            LayersEvent::FxOpen { layer, open, all, .. } => {
                let ids: Vec<String> = scene.layers.iter().filter(|held| all || held.id == layer).map(|held| held.id.clone()).collect();
                for id in ids {
                    if open {
                        scene.fx_open.insert(id);
                    } else {
                        scene.fx_open.remove(&id);
                    }
                }
            }
            _ => {}
        }
    }
}
