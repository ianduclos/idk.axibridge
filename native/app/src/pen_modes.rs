//! The Pen's modes and Draw's brushes, set in the options bar (`tool_options.rs`).
//!
//! - **Pen mode**: Bézier (Craft's Pen) or Curvature (Craft's Curvature Pen, `PenMode::Curvature`: clicks add smooth
//!   anchors the curve flows through). The draft and the anchor overlay both follow the mode; what is stored is the
//!   same pen layer either way.
//! - **Brush** (Draw): the web app's presets (`draw.js` `BRUSHES`): plain, sketchy, tube, wobble and response. A new
//!   drawing layer starts with the brush's source params and then takes its effects (the web app's two steps); picking
//!   a brush while a drawing layer is the target restyles that layer: the brush's steps replace the steps any brush
//!   set, and the layer's own effects stay (`merged_effects`); Replace all effects in the strip is the web app's
//!   replace, one click away.

use crate::Scene;
use crate::server::{Change, Pick};
use craft::draw::ui::pen::{PathTool, PenMode};
use serde_json::{Map, Value, json};
use std::collections::HashSet;

/// One brush: its id, label, the drawing source's params it sets, and its effect steps (params over the defaults).
pub struct Brush {
    pub id: &'static str,
    pub label: &'static str,
    source: fn() -> Value,
    effects: fn() -> Value,
}

pub const BRUSHES: [Brush; 5] = [
    Brush { id: "plain", label: "plain", source: || json!({}), effects: || json!([]) },
    Brush { id: "sketchy", label: "sketchy", source: || json!({}), effects: || json!([{"effect": "freehand", "enabled": true, "params": {}}]) },
    Brush { id: "tube", label: "tube", source: || json!({}), effects: || json!([{"effect": "fat_tube", "enabled": true, "params": {"width": 5}}]) },
    Brush { id: "wobble", label: "wobble", source: || json!({}), effects: || json!([{"effect": "coherent_jitter", "enabled": true, "params": {"amplitude": 2}}]) },
    // Eyelets before parasite_line, both on the open centerline only (the web app's reasons, `draw.js`).
    Brush {
        id: "response",
        label: "response",
        source: || json!({"render": "velocity_tube", "keep_centerline": true}),
        effects: || {
            json!([
                {"effect": "eyelets", "enabled": true, "params": {"on_closed": false, "sensitivity": 0.7, "spacing": 18}},
                {"effect": "parasite_line", "enabled": true, "params": {"on_closed": false}},
            ])
        },
    },
];

/// The Pen's mode and Draw's brush, and a new drawing layer waiting for its brush's effects.
#[derive(Default)]
pub struct Modes {
    pub curvature: bool,
    /// The Pen's Sketch mode (`pen_sketch.rs`); while on, `curvature` waits for the mode picked after it.
    pub sketch: crate::pen::sketch::Sketch,
    pub brush: usize,
    landing: Option<HashSet<String>>,
    /// The drawing layer a brush was just merged into while it kept effects of its own, and how many: the strip
    /// offers Replace all effects (the old behaviour) for it.
    pub replace_offer: Option<(String, usize)>,
}

/// Whether an effect is one a brush preset sets (any brush's step).
fn brush_owned(effect: &str) -> bool {
    BRUSHES.iter().any(|b| (b.effects)().as_array().into_iter().flatten().any(|s| s["effect"].as_str() == Some(effect)))
}

/// A brush merged into a layer's effects: the steps any brush sets are replaced by this brush's `brush` steps, placed
/// where the first of them was (at the start when there was none); every other step stays as it is, in its order.
/// Returns the list and how many of the layer's own steps were kept.
pub fn merged_effects(existing: &[Value], brush: &[Value]) -> (Vec<Value>, usize) {
    let at = existing.iter().position(|s| brush_owned(s["effect"].as_str().unwrap_or(""))).unwrap_or(0);
    let mut out: Vec<Value> = Vec::new();
    let mut kept = 0;
    for (i, s) in existing.iter().enumerate() {
        if i == at {
            out.extend(brush.iter().cloned());
        }
        if !brush_owned(s["effect"].as_str().unwrap_or("")) {
            out.push(s.clone());
            kept += 1;
        }
    }
    if at >= existing.len() {
        out.extend(brush.iter().cloned());
    }
    (out, kept)
}

/// `resolveEffects`: each step's params over the effect's defaults.
fn resolved_effects(steps: &Value) -> Value {
    let catalog = axibridge_document::catalog::catalog();
    let out: Vec<Value> = steps
        .as_array()
        .into_iter()
        .flatten()
        .map(|s| {
            let id = s["effect"].as_str().unwrap_or("");
            let mut params: Map<String, Value> = catalog.effect(id).and_then(|m| m.get("defaults")).and_then(Value::as_object).cloned().unwrap_or_default();
            for (k, v) in s["params"].as_object().into_iter().flatten() {
                params.insert(k.clone(), v.clone());
            }
            json!({"effect": id, "enabled": s.get("enabled").and_then(Value::as_bool).unwrap_or(true), "params": params})
        })
        .collect();
    Value::Array(out)
}

impl Scene {
    /// The overlay's path tool for the Pen's mode (Photoshop's table, `PathMode::resolve`).
    pub fn pen_path_tool(&self) -> PathTool {
        if self.modes.curvature { PathTool::Curvature } else { PathTool::Pen }
    }

    /// The draft pen follows the mode.
    pub fn set_pen_mode(&mut self, curvature: bool) {
        self.set_sketch(false);
        self.modes.curvature = curvature;
        self.pen.tool.mode(if curvature { PenMode::Curvature } else { PenMode::Pen });
        self.status = if curvature { "pen: curvature".into() } else { "pen: bézier".into() };
    }

    fn brush(&self) -> &'static Brush {
        &BRUSHES[self.modes.brush.min(BRUSHES.len() - 1)]
    }

    /// A new drawing layer's params: the stroke, with the brush's source params.
    pub fn brush_params(&mut self, mut params: Value) -> Value {
        if let (Some(p), Some(src)) = (params.as_object_mut(), (self.brush().source)().as_object()) {
            for (k, v) in src {
                p.insert(k.clone(), v.clone());
            }
        }
        if !(self.brush().effects)().as_array().is_some_and(Vec::is_empty) {
            self.modes.landing = Some(self.layers.iter().map(|l| l.id.clone()).collect());
        }
        params
    }

    /// Each pass: the new drawing layer, once selected, takes the brush's effects.
    pub fn brush_tick(&mut self) {
        let Some(before) = &self.modes.landing else { return };
        let lead = self.selected.last().and_then(|&i| self.layers.get(i));
        if let Some(layer) = lead.filter(|l| !before.contains(&l.id) && l.source.generator.as_deref() == Some("drawing")) {
            let id = layer.id.clone();
            self.modes.landing = None;
            let effects = resolved_effects(&(self.brush().effects)());
            self.worker.change(Change::Patch { layer: id, patch: json!({"effects": effects}), what: "brush" });
        }
    }

    /// A brush picked while a drawing layer is the target: its effects merged into the layer's (`merged_effects`: the
    /// layer's own steps stay), then (when the brush sets any) its source. `replace` is the old behaviour: the brush's
    /// effects replace the whole list (the strip's Replace all effects).
    pub fn apply_brush(&mut self) {
        self.apply_brush_as(false);
    }

    pub fn apply_brush_as(&mut self, replace: bool) {
        self.modes.replace_offer = None;
        let Some(layer) = self.selected.last().and_then(|&i| self.layers.get(i)).filter(|l| l.source.generator.as_deref() == Some("drawing")) else {
            self.status = format!("brush {} ({}) for the next drawing layer", self.brush().label, self.brush().id);
            return;
        };
        let id = layer.id.clone();
        let mut params = layer.source.params.clone().unwrap_or_default();
        let brush = resolved_effects(&(self.brush().effects)());
        let brush = brush.as_array().cloned().unwrap_or_default();
        let existing: Vec<Value> = layer.effects.iter().map(|s| serde_json::to_value(s).unwrap_or(Value::Null)).collect();
        let effects = if replace {
            Value::Array(brush)
        } else {
            let (merged, kept) = merged_effects(&existing, &brush);
            if kept > 0 {
                self.modes.replace_offer = Some((id.clone(), kept));
            }
            Value::Array(merged)
        };
        self.worker.change(Change::Patch { layer: id.clone(), patch: json!({"effects": effects}), what: if replace { "brush, effects replaced" } else { "brush" } });
        let src = (self.brush().source)();
        if let Some(src) = src.as_object().filter(|s| !s.is_empty()) {
            for (k, v) in src {
                params.insert(k.clone(), v.clone());
            }
            self.worker.change(Change::Call { method: "POST", path: format!("/api/layers/{id}/regenerate"), body: json!({"params": params}), what: "brush", pick: Pick::Keep });
        }
    }
}

#[cfg(test)]
mod merge_tests {
    use super::*;

    fn step(e: &str) -> Value {
        json!({"effect": e, "enabled": true, "params": {}})
    }

    #[test]
    fn a_brush_merges_into_the_layers_own_effects() {
        let tube = resolved_effects(&(BRUSHES[2].effects)());
        let tube = tube.as_array().expect("steps");
        // No brush before: the brush goes first, the layer's own steps stay in their order.
        let (out, kept) = merged_effects(&[step("hatch_fill"), step("offset")], tube);
        assert_eq!(kept, 2);
        let ids: Vec<&str> = out.iter().map(|s| s["effect"].as_str().unwrap_or("")).collect();
        assert_eq!(ids, ["fat_tube", "hatch_fill", "offset"]);
        // Another brush's steps are replaced where they were.
        let (out, kept) = merged_effects(&[step("offset"), step("freehand"), step("hatch_fill")], tube);
        let ids: Vec<&str> = out.iter().map(|s| s["effect"].as_str().unwrap_or("")).collect();
        assert_eq!((ids, kept), (vec!["offset", "fat_tube", "hatch_fill"], 2));
        // Plain takes the brush steps away and keeps the rest.
        let (out, kept) = merged_effects(&[step("eyelets"), step("parasite_line"), step("offset")], &[]);
        assert_eq!((out.len(), kept), (1, 1));
        // An empty layer takes the brush alone.
        assert_eq!(merged_effects(&[], tube).0.len(), 1);
    }
}
