//! What occludes what, on the canvas: while the Select tool is the tool and one layer is the lead selection, its
//! occlusion and region relations are drawn over the drawing. The layers it masks (an occluder) or reshapes (a
//! region) are outlined in the accent, dashed; the layers that mask it are outlined in the warning colour, dashed;
//! a short legend in the canvas's corner names them. The inspector's "Pen & occlusion" row holds the controls
//! (`layer_form.rs`: occluder, receives occlusion, region and its boundary, margin, the A to D groups).
//!
//! The relations follow the compositor's rules (`compose.py`, step 1 regions and step 2 occlusion): an occluder masks
//! every visible receiving layer below it, all of them when its "occludes into" groups are empty, else those that
//! receive from one of its groups; a region applies its effects to every visible non-region layer below it; regions
//! never occlude, and animation keys are left out as the compositor leaves them out.

use crate::Scene;
use crate::server::ProjectLayer;
use craft_behavior::kurbo::Point;
use egui::{Color32, Pos2, Stroke, Ui};
use serde_json::{Value, json};

#[derive(Default)]
pub struct Relations {
    /// The lead layer's role: "occluder", "region (cut)", "region (continuous)" or "".
    pub role: String,
    /// Positions (in `scene.layers`) of the layers the lead masks or reshapes, and of those that mask it.
    pub affects: Vec<usize>,
    pub masked_by: Vec<usize>,
    pub regions_over: Vec<usize>,
}

fn live(l: &ProjectLayer) -> bool {
    l.visible && l.animation_owner_id.is_none()
}

/// Whether the occluder `o` masks the layer `r` below it.
fn masks(o: &ProjectLayer, r: &ProjectLayer) -> bool {
    live(o) && o.occluder && !o.region && live(r) && !r.region && r.receives_occlusion
        && (o.occlude_groups.is_empty() || o.occlude_groups.iter().any(|g| r.receives_groups.contains(g)))
}

pub fn relations(layers: &[ProjectLayer], lead: usize) -> Relations {
    let Some(l) = layers.get(lead) else { return Relations::default() };
    let mut out = Relations::default();
    if l.region && live(l) {
        out.role = format!("region ({})", l.region_boundary.as_deref().unwrap_or("cut"));
        out.affects = (0..lead).filter(|&i| live(&layers[i]) && !layers[i].region).collect();
    } else if l.occluder && live(l) {
        out.role = "occluder".into();
        out.affects = (0..lead).filter(|&i| masks(l, &layers[i])).collect();
    }
    out.masked_by = (lead + 1..layers.len()).filter(|&i| masks(&layers[i], l)).collect();
    if live(l) && !l.region {
        out.regions_over = (lead + 1..layers.len()).filter(|&i| layers[i].region && live(&layers[i])).collect();
    }
    out
}

impl Scene {
    fn lead_relations(&self) -> Option<(usize, Relations)> {
        let lead = *self.selected.last()?;
        if self.group_lead || self.selected.len() != 1 {
            return None;
        }
        let r = relations(&self.layers, lead);
        let any = !r.role.is_empty() || !r.masked_by.is_empty() || !r.regions_over.is_empty();
        any.then_some((lead, r))
    }

    /// For `ui.inspect`'s `canvas.occlusion`: the lead layer's relations by layer id.
    pub fn occlusion_report(&self) -> Value {
        let Some((lead, r)) = self.lead_relations() else { return Value::Null };
        let ids = |v: &[usize]| v.iter().map(|&i| self.layers[i].id.clone()).collect::<Vec<_>>();
        json!({"layer": self.layers[lead].id, "role": r.role, "affects": ids(&r.affects), "masked_by": ids(&r.masked_by), "regions_over": ids(&r.regions_over)})
    }
}

fn names(scene: &Scene, at: &[usize]) -> String {
    let mut n: Vec<&str> = at.iter().rev().take(4).map(|&i| scene.layers[i].name.as_str()).collect();
    if at.len() > 4 {
        n.push("…");
    }
    n.join(", ")
}

fn dashed_rect(ui: &Ui, scene: &Scene, at: usize, color: Color32) {
    let (Some(view), Some(Some(b))) = (scene.edit.shown, scene.plot.layer_bounds.get(at)) else { return };
    // The layer's bounds on screen, widened by a few points so the dashes frame its lines instead of covering them.
    let corners = [Point::new(b.x0, b.y0), Point::new(b.x1, b.y0), Point::new(b.x1, b.y1), Point::new(b.x0, b.y1)];
    let screen = egui::Rect::from_points(&corners.iter().map(|p| view.to_screen(*p)).collect::<Vec<Pos2>>()).expand(6.0);
    let pts = [screen.left_top(), screen.right_top(), screen.right_bottom(), screen.left_bottom(), screen.left_top()];
    ui.painter().extend(egui::Shape::dashed_line(&pts, Stroke::new(1.5, color), 6.0, 4.0));
}

/// The overlay, over the drawing inside the canvas body `rect`.
pub fn paint(ui: &Ui, scene: &Scene, rect: egui::Rect) {
    let Some((_, r)) = scene.lead_relations() else { return };
    let accent = ui.visuals().selection.stroke.color;
    let warn = ui.visuals().warn_fg_color;
    for &i in &r.affects {
        dashed_rect(ui, scene, i, accent);
    }
    for &i in r.masked_by.iter().chain(r.regions_over.iter()) {
        dashed_rect(ui, scene, i, warn);
    }
    let mut lines: Vec<(String, Color32)> = Vec::new();
    if !r.role.is_empty() {
        let verb = if r.role == "occluder" { "masks" } else { "applies its effects to" };
        let what = if r.affects.is_empty() { "nothing below it".to_owned() } else { format!("{} ({} below)", names(scene, &r.affects), r.affects.len()) };
        lines.push((format!("{}: {verb} {what}", r.role), accent));
    }
    if !r.masked_by.is_empty() {
        lines.push((format!("masked by {}", names(scene, &r.masked_by)), warn));
    }
    if !r.regions_over.is_empty() {
        lines.push((format!("under the region {}", names(scene, &r.regions_over)), warn));
    }
    let font = egui::FontId::proportional(12.0);
    let mut y = rect.min.y + 8.0;
    for (text, color) in lines {
        let galley = ui.painter().layout_no_wrap(text, font.clone(), color);
        let at = Pos2::new(rect.min.x + 44.0, y);
        let bg = egui::Rect::from_min_size(at, galley.size()).expand(4.0);
        ui.painter().rect_filled(bg, 3.0, ui.visuals().extreme_bg_color.gamma_multiply(0.85));
        y += galley.size().y + 10.0;
        ui.painter().galley(at, galley, color);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn layer(id: &str, v: Value) -> ProjectLayer {
        let mut base = json!({"id": id, "name": id, "visible": true, "source": {"type": "generator"}, "effects": [], "transform": {"a":1,"b":0,"c":0,"d":1,"e":0,"f":0}});
        for (k, x) in v.as_object().unwrap() {
            base[k] = x.clone();
        }
        serde_json::from_value(base).unwrap()
    }

    #[test]
    fn groups_decide_who_is_masked_and_regions_reach_everything_below() {
        let layers = vec![
            layer("a", json!({"receives_groups": ["B"]})),
            layer("b", json!({"receives_occlusion": false})),
            layer("c", json!({})),
            layer("o", json!({"occluder": true, "occlude_groups": ["B"]})),
            layer("r", json!({"region": true, "region_boundary": "continuous"})),
        ];
        let o = relations(&layers, 3);
        assert_eq!((o.role.as_str(), o.affects.clone()), ("occluder", vec![0]));
        let r = relations(&layers, 4);
        assert_eq!((r.role.as_str(), r.affects.clone()), ("region (continuous)", vec![0, 1, 2, 3]));
        let a = relations(&layers, 0);
        assert_eq!((a.masked_by.clone(), a.regions_over.clone()), (vec![3], vec![4]));
        assert!(relations(&layers, 2).masked_by.is_empty());
    }
}
