//! The tool's options, in a strip floating over the canvas's top edge while a tool with options is the tool: the Fill
//! tool's controls (`fill.rs`), the Pen's mode and Draw's brush (`pen_modes.rs`). A strip over the canvas, not Craft's
//! options bar (`AppShell::options_bar`): that bar is a layout slot, so the canvas jumped down whenever the tool
//! changed, and the main window's layout is Ian's to change.

use crate::Scene;
use crate::pen::Tool;
use craft::ui::contract::{Bind, Entry, Show as _};
use egui::Ui;

pub fn wanted(scene: &Scene) -> bool {
    matches!(scene.tool, Tool::Fill | Tool::Pen | Tool::Draw)
}

/// The strip over the canvas body `rect` (from the canvas's tool passes).
pub fn overlay(ui: &Ui, scene: &mut Scene, rect: egui::Rect) {
    if !wanted(scene) {
        return;
    }
    let at = rect.min + egui::vec2(56.0, 8.0);
    egui::Area::new(egui::Id::unique("axibridge-tool-options"))
        .fixed_pos(at)
        .order(egui::Order::Foreground)
        .show(ui.ctx(), |ui| {
            egui::Frame::popup(ui.style()).show(ui, |ui| show(ui, scene));
        });
}

pub fn show(ui: &mut Ui, scene: &mut Scene) {
    match scene.tool {
        Tool::Fill => crate::fill::options(ui, scene),
        Tool::Pen => {
            // 0 Bézier, 1 Curvature, 2 Sketch (`pen_sketch.rs`).
            let entries = [Entry::new(0u8, "Bézier"), Entry::new(1, "Curvature"), Entry::new(2, "Sketch")];
            let now = if scene.modes.sketch.on { 2 } else { u8::from(scene.modes.curvature) };
            ui.horizontal(|ui| {
                ui.label("Mode");
                let picked = craft::ui::choice::Segmented::new("Pen mode", Bind::given(now), &entries).show(ui);
                if let Some(&c) = picked.value() {
                    if c != now {
                        if c == 2 { scene.set_sketch(true) } else { scene.set_pen_mode(c == 1) }
                    }
                }
                if scene.modes.sketch.on {
                    ui.separator();
                    ui.label("Detail").on_hover_text("How closely the fitted path follows the stroke: left fewer points, right closer. Moving it refits the sketch just drawn.");
                    ui.add(egui::Slider::new(&mut scene.modes.sketch.detail, 0.0..=1.0).max_decimals(2));
                }
                if scene.subtract {
                    ui.separator();
                    ui.label("Subtract (E)");
                }
            });
        }
        Tool::Draw => {
            let entries: Vec<Entry<usize>> = crate::pen_modes::BRUSHES.iter().enumerate().map(|(i, b)| Entry::new(i, b.label)).collect();
            let now = scene.modes.brush;
            ui.horizontal(|ui| {
                ui.label("Brush");
                let picked = craft::ui::pickers::Select::new("Brush", Bind::given(now), &entries).show(ui);
                if let Some(&i) = picked.value() {
                    if i != now {
                        scene.modes.brush = i;
                        scene.apply_brush();
                    }
                }
                // The brush merged into a layer that kept effects of its own: the old replace is one click away.
                let lead = scene.selected.last().and_then(|&i| scene.layers.get(i)).map(|l| l.id.clone());
                if let Some((id, kept)) = scene.modes.replace_offer.clone() {
                    if lead.as_deref() != Some(id.as_str()) {
                        scene.modes.replace_offer = None;
                    } else {
                        ui.separator();
                        ui.label(format!("kept {kept} effect{} of the layer", if kept == 1 { "" } else { "s" }));
                        if ui.button("Replace all effects").on_hover_text("Apply the brush as the web app does: its effects replace the layer's whole list (one undo step)").clicked() {
                            scene.apply_brush_as(true);
                        }
                    }
                }
            });
        }
        _ => {}
    }
}
