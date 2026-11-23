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
            let entries = [Entry::new(false, "Bézier"), Entry::new(true, "Curvature")];
            let now = scene.modes.curvature;
            ui.horizontal(|ui| {
                ui.label("Mode");
                let picked = craft::ui::choice::Segmented::new("Pen mode", Bind::given(now), &entries).show(ui);
                if let Some(&c) = picked.value() {
                    if c != now {
                        scene.set_pen_mode(c);
                    }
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
            });
        }
        _ => {}
    }
}
