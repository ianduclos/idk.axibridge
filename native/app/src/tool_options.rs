//! The options bar: a solid bar under the title bar that is always there, whatever the tool (Q8, Q11; Ian: "maybe a
//! horizontal bar appears with the relevant options for the current tool, like in photoshop", "perhaps we make it
//! more solid"). It shows the current tool's options: the Fill tool's controls (`fill.rs`), the Pen's mode and Draw's
//! brush (`pen_modes.rs`), the shape kinds as words with the Shape tool (Q10 B), and the two switches that are not
//! tools (Q9 B): Repeat with Pen, Freehand, Shapes and Knife, Subtract only with Shapes. Being always there, it never
//! makes the canvas jump when the tool changes and never covers the paper, which the strip that floated over the
//! canvas's top edge did. While a takeover has the canvas, the bar says so and how to leave.

use crate::Scene;
use crate::pen::{ShapeKind, Tool};
use craft::ui::bars::{Bar, BarKind};
use craft::ui::buttons::ToggleButton;
use craft::ui::contract::{Bind, Entry, Props as _, Show as _, ShowContainer as _};
use craft::ui::display::{Divider, Shade, Text};
use egui::Ui;

/// The bar in the shell's options slot.
pub fn bar(ui: &mut Ui, scene: &mut Scene) {
    scene.window.rects.options = Some(ui.max_rect());
    let _ = Bar::new("Tool options", BarKind::Options).show(ui, |ui, _| show(ui, scene));
}

/// The tool's name, quiet, at the bar's start: the bar is never empty and says which tool it serves.
fn name(ui: &mut Ui, text: &str) {
    Text::new(text.to_owned()).shade(Shade::Muted).show(ui);
}

pub fn show(ui: &mut Ui, scene: &mut Scene) {
    if let Some(bench) = scene.bench_ws.as_ref() {
        name(ui, &format!("{} bench", bench.title()));
        Text::new("Click a layer to go back to the document".to_owned()).shade(Shade::Faint).show(ui);
        return;
    }
    if scene.plot_dialog.is_some() {
        name(ui, "Plot");
        Text::new("Plots what the canvas showed; Close at the column's foot goes back".to_owned()).shade(Shade::Faint).show(ui);
        return;
    }
    if scene.sheets_front && scene.sheets.ws.is_some() {
        name(ui, "Sheets");
        Text::new("The canvas shows the sheet; the Layers tab shows the drawing again".to_owned()).shade(Shade::Faint).show(ui);
        return;
    }
    match scene.tool {
        Tool::Select => {
            name(ui, "Select");
            Text::new("Click a layer to select it, drag to move it; Shift adds".to_owned()).shade(Shade::Faint).show(ui);
        }
        // The Fill tool's controls start with their own "Fill".
        Tool::Fill => {
            crate::fill::options(ui, scene);
        }
        Tool::Pen => {
            name(ui, "Pen");
            pen(ui, scene);
            repeat(ui, scene);
        }
        Tool::Draw => {
            name(ui, "Freehand");
            draw(ui, scene);
            repeat(ui, scene);
        }
        Tool::Shape(kind) => {
            name(ui, "Shapes");
            shapes(ui, scene, kind);
            Divider::vertical().show(ui);
            let mut on = scene.subtract;
            let out = ToggleButton::new("Subtract", Bind::bound(&mut on)).id_salt("options-subtract").tooltip("The shape cuts into the selected layer instead of adding (E)").show(ui);
            if out.value().is_some() && on != scene.subtract {
                scene.flip_subtract();
            }
            repeat(ui, scene);
        }
        Tool::Knife => {
            name(ui, "Knife");
            Text::new("Drag across the selected pen layer to cut it".to_owned()).shade(Shade::Faint).show(ui);
            repeat(ui, scene);
        }
    }
}

/// Repeat: the tool stays after a path or a shape instead of going back to Select (Q7 A, Q9 B).
fn repeat(ui: &mut Ui, scene: &mut Scene) {
    Divider::vertical().show(ui);
    let mut on = scene.repeat;
    let out = ToggleButton::new("Repeat", Bind::bound(&mut on)).id_salt("options-repeat").tooltip("Keep the tool after each path or shape, instead of going back to Select").show(ui);
    if out.value().is_some() && on != scene.repeat {
        scene.repeat = on;
        scene.status = if on { "the tool stays after a path".to_owned() } else { "back to Select after a path".to_owned() };
    }
}

/// The shape kinds as a row of words (Q10 B).
fn shapes(ui: &mut Ui, scene: &mut Scene, kind: ShapeKind) {
    let kinds = [ShapeKind::Rect, ShapeKind::Ellipse, ShapeKind::Line];
    let entries = [Entry::new(0u8, "Rectangle"), Entry::new(1, "Ellipse"), Entry::new(2, "Line")];
    let now = kinds.iter().position(|k| *k == kind).unwrap_or(0) as u8;
    let picked = craft::ui::choice::Segmented::new("Shape", Bind::given(now), &entries).id_salt("options-shape").show(ui);
    if let Some(&i) = picked.value()
        && i != now
    {
        scene.set_tool(Tool::Shape(kinds[usize::from(i)]));
    }
}

fn pen(ui: &mut Ui, scene: &mut Scene) {
    // 0 Bézier, 1 Curvature, 2 Sketch (`pen_sketch.rs`).
    let entries = [Entry::new(0u8, "Bézier"), Entry::new(1, "Curvature"), Entry::new(2, "Sketch")];
    let now = if scene.modes.sketch.on { 2 } else { u8::from(scene.modes.curvature) };
    Text::new("Mode".to_owned()).show(ui);
    let picked = craft::ui::choice::Segmented::new("Pen mode", Bind::given(now), &entries).show(ui);
    if let Some(&c) = picked.value()
        && c != now
    {
        if c == 2 { scene.set_sketch(true) } else { scene.set_pen_mode(c == 1) }
    }
    if scene.modes.sketch.on {
        Divider::vertical().show(ui);
        // One centred group: the bar centres its own members, an egui label would sit at its top.
        ui.horizontal(|ui| {
            ui.label("Detail").on_hover_text("How closely the fitted path follows the stroke: left fewer points, right closer. Moving it refits the sketch just drawn.");
            ui.add(egui::Slider::new(&mut scene.modes.sketch.detail, 0.0..=1.0).max_decimals(2));
        });
    }
    // The Pen still subtracts with E (its behaviour is the pen's); the switch itself is the Shape tool's (Q9 B), so
    // here it is only said while it is on.
    if scene.subtract {
        Divider::vertical().show(ui);
        Text::new("Subtracting (E)".to_owned()).shade(Shade::Muted).show(ui);
    }
}

fn draw(ui: &mut Ui, scene: &mut Scene) {
    let entries: Vec<Entry<usize>> = crate::pen_modes::BRUSHES.iter().enumerate().map(|(i, b)| Entry::new(i, b.label)).collect();
    let now = scene.modes.brush;
    Text::new("Brush".to_owned()).show(ui);
    let picked = craft::ui::pickers::Select::new("Brush", Bind::given(now), &entries).show(ui);
    if let Some(&i) = picked.value()
        && i != now
    {
        scene.modes.brush = i;
        scene.apply_brush();
    }
    // The brush merged into a layer that kept effects of its own: the old replace is one click away.
    let lead = scene.selected.last().and_then(|&i| scene.layers.get(i)).map(|l| l.id.clone());
    if let Some((id, kept)) = scene.modes.replace_offer.clone() {
        if lead.as_deref() != Some(id.as_str()) {
            scene.modes.replace_offer = None;
        } else {
            Divider::vertical().show(ui);
            Text::new(format!("kept {kept} effect{} of the layer", if kept == 1 { "" } else { "s" })).show(ui);
            if craft::ui::buttons::Button::new("Replace all effects")
                .id_salt("options-replace-effects")
                .tooltip("Apply the brush as the web app does: its effects replace the layer's whole list (one undo step)")
                .show(ui)
                .clicked()
            {
                scene.apply_brush_as(true);
            }
        }
    }
}
