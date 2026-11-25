//! The main canvas's zoom as a person reads it: 100 % is the bed at its real size on this screen (a millimetre on the
//! paper is a millimetre on the glass), and **Fit** while the view is fitted (View › Fit on Screen, a double click on
//! empty paper, a new window). Craft's own field reads device pixels per document unit (536 % was about fit here), and
//! its Print Size used a 72 ppi screen; View › Print Size now shows the real size. The screen's size comes from
//! CoreGraphics (the main display's points and its physical width); where it cannot be read, Craft's 72 ppi.

use craft::ui::canvas::{ViewCommands, ViewTarget};
use craft_behavior::CanvasView;
use egui::Ui;
use std::sync::OnceLock;

/// The canvas's Fit on Screen ceiling (as `canvas.rs` always set it).
const FIT_CEILING: f64 = 64.0;

/// Screen points per millimetre at real size, on the main display.
pub fn points_per_mm() -> f64 {
    static PPMM: OnceLock<f64> = OnceLock::new();
    *PPMM.get_or_init(|| measured().unwrap_or(72.0 / 25.4))
}

#[cfg(target_os = "macos")]
fn measured() -> Option<f64> {
    #[repr(C)]
    struct CGSize {
        width: f64,
        height: f64,
    }
    #[link(name = "CoreGraphics", kind = "framework")]
    unsafe extern "C" {
        fn CGMainDisplayID() -> u32;
        fn CGDisplayScreenSize(display: u32) -> CGSize;
        fn CGDisplayPixelsWide(display: u32) -> usize;
    }
    // SAFETY: plain CoreGraphics queries on the main display id; no pointers are passed.
    let (mm, points) = unsafe {
        let d = CGMainDisplayID();
        let size = CGDisplayScreenSize(d);
        let _ = size.height;
        (size.width, CGDisplayPixelsWide(d) as f64)
    };
    // `CGDisplayPixelsWide` is the current mode's width in points (1728 for a scaled Retina mode), the width egui lays
    // out in; `CGDisplayScreenSize` the panel's physical width in millimetres (0 when unknown).
    (mm > 10.0 && points > 100.0).then(|| points / mm).filter(|v| v.is_finite() && (0.5..20.0).contains(v))
}

#[cfg(not(target_os = "macos"))]
fn measured() -> Option<f64> {
    None
}

/// The canvas's view target over the bed: millimetres at 25.4 ppi (one unit a millimetre), and the screen's real
/// resolution in device pixels per inch, so View › Print Size is the real size.
pub fn target(bed: craft_behavior::kurbo::Size, pixels_per_point: f32) -> ViewTarget {
    ViewTarget::new(bed).fit_ceiling(FIT_CEILING).ppi(25.4).screen_ppi(points_per_mm() * 25.4 * f64::from(pixels_per_point))
}

/// The zoom in percent of real size.
pub fn percent(view: &CanvasView) -> f64 {
    view.zoom / points_per_mm() * 100.0
}

/// Whether `view` is the fitted view of the bed.
pub fn fitted(view: &CanvasView, bed: craft_behavior::kurbo::Size, pixels_per_point: f32) -> bool {
    let mut fit = *view;
    let _ = ViewCommands::FitOnScreen.apply(&mut fit, &target(bed, pixels_per_point), None, pixels_per_point);
    (fit.zoom - view.zoom).abs() <= view.zoom.abs() * 1e-3 && (fit.center - view.center).hypot() * view.zoom < 1.0
}

/// What the field reads: "Fit", or the percentage.
pub fn label(view: &CanvasView, bed: craft_behavior::kurbo::Size, pixels_per_point: f32) -> String {
    if fitted(view, bed, pixels_per_point) { "Fit".to_owned() } else { format!("{:.0} %", percent(view)) }
}

/// The status bar's zoom field: it reads Fit or a percentage of real size; a number typed (and Enter) zooms to it about
/// the view's centre, "fit" fits.
pub fn zoom_field(ui: &mut Ui, view: &mut CanvasView, bed: craft_behavior::kurbo::Size) {
    let ppp = ui.ctx().pixels_per_point();
    let id = ui.make_persistent_id("axibridge-real-zoom");
    let shown = label(view, bed, ppp);
    let mut text: String = ui.data_mut(|d| d.get_temp::<String>(id)).unwrap_or_else(|| shown.clone());
    // A reading like the bed's size beside it, not a black box (Ian, 2026-11-24: "looks a bit off and cheap"): no
    // frame at rest, the text in the middle, and a quiet plate behind it only under the pointer or while typing.
    let plate = ui.painter().add(egui::Shape::Noop);
    let response = ui.add(egui::TextEdit::singleline(&mut text).frame(egui::Frame::NONE).align(egui::Align2::CENTER_CENTER).text_color(ui.visuals().text_color()).min_size(egui::vec2(48.0, ui.spacing().interact_size.y)).desired_width(48.0).id(id.with("edit")));
    if response.hovered() || response.has_focus() {
        let fill = ui.visuals().widgets.hovered.weak_bg_fill;
        ui.painter().set(plate, egui::Shape::rect_filled(response.rect.expand2(egui::vec2(2.0, 1.0)), crate::look::BUTTON_RADIUS, fill));
    }
    let response = response.on_hover_text(
        "Zoom: 100 % is the real size on this screen; Fit is the bed fitted. Type a percentage, or fit, then Enter.",
    );
    if response.has_focus() {
        ui.data_mut(|d| d.insert_temp(id, text.clone()));
    } else {
        ui.data_mut(|d| d.remove::<String>(id));
    }
    if response.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter)) {
        let typed = text.trim().trim_end_matches('%').trim().to_lowercase();
        if typed == "fit" {
            let _ = ViewCommands::FitOnScreen.apply(view, &target(bed, ppp), None, ppp);
        } else if let Ok(p) = typed.parse::<f64>()
            && p.is_finite()
            && p > 0.0
        {
            view.zoom = (p.clamp(1.0, 6400.0) / 100.0) * points_per_mm();
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_screen_has_a_real_size() {
        let p = points_per_mm();
        eprintln!("points per mm on the main display: {p:.3} ({:.1} points per inch)", p * 25.4);
        assert!((0.5..20.0).contains(&p));
    }
}
