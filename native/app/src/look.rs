//! The app's one look (docs/design/2026-11-23-native-ui-ideas.md, "The look, everywhere"). Ian, 2026-11-23: "hate
//! those circle buttons btw. too rounded and empty"; the bench "looks cheaper than the other view. colors too
//! exaggeratedly different"; labels with colons go; number fields must not be clipped at a panel's edge.
//!
//! What every surface takes from here, so a surface built later inherits it:
//!
//! * **Buttons**: low radius, set once for the whole window in the root's sizes ([`sizes`]), so every Craft button,
//!   the dialogs' footers included, loses its pill. One action per surface is the main one and is drawn filled
//!   ([`main_button`]); the others stay outlined.
//! * **Labels beside their controls, no colon** ([`beside`]): Craft's inspector label scheme, under which a row's label
//!   sits at the row's start and its control fills the rest of the row, so a number field is never pushed past the
//!   panel's edge. Sliders sit on their label's line ([`SLIDERS`]).
//! * **A workspace that takes over the window uses the main window's colours** ([`Surfaces`]): the canvas surround
//!   around the paper, the panel colour under the controls, the document's paper.

use craft::theme::{AppSizes, Variant};
use craft::ui::buttons::Button;
use craft::ui::contract::{LabelScheme, Props as _};
use craft::ui::form::SliderFieldLayout;
use craft::ui::runtime::env::{Label, with_env};
use craft::ui::style::StyleCx;
use egui::{Color32, Ui};
use std::sync::Arc;

/// The corner radius of every push button, in points: a low radius in both densities, never a pill.
pub const BUTTON_RADIUS: f32 = 3.0;

/// How a row of parameters lays out its sliders: on the label's line (the slider, then its value).
pub const SLIDERS: SliderFieldLayout = SliderFieldLayout::Inline;

/// The least length of a slider's track and the width of a number cell, in points. A row puts its label beside its
/// control only while the label, the track's least length and the number cell fit; the presets' 128 and 72 stacked
/// every label of the inspector above its slider (W10, J2). A slider still stretches over the room its row leaves.
pub const TRACK_LEAST: f32 = 56.0;
pub const NUMBER_CELL: f32 = 60.0;

/// A tool rail button's side and the rail's width, in points. The presets' 40-point rail leaves its buttons 28 points
/// between the slot's padding, less than the button drawn, which was cut at the rail's end edge (Ian, 2026-11-24:
/// "buttons cut off in the right"). The width is the button and that padding on both sides.
pub const RAIL_BUTTON: f32 = 32.0;
pub const RAIL_WIDTH: f32 = 44.0;

/// The root's size overrides: the button radius (the presets' is "full", a pill), the slider track's least length and
/// the number cell (see [`TRACK_LEAST`]).
pub fn sizes() -> Arc<AppSizes> {
    let text = format!(
        r#"{{"all": {{"radius.button": {BUTTON_RADIUS}, "size.length.track": {TRACK_LEAST}, "size.length.number.md": {NUMBER_CELL}, "size.length.number.sm": {NUMBER_CELL}, "size.rail.button": {RAIL_BUTTON}, "size.rail.width": {RAIL_WIDTH}}}}}"#
    );
    Arc::new(AppSizes::parse_or_default(text.as_bytes()))
}

/// The surface's main action, drawn filled. One per surface.
pub fn main_button<'a>(label: impl Into<Label>) -> Button<'a> {
    Button::new(label).variant(Variant::PRIMARY)
}

/// Runs `body` with labels beside their controls and no colon (Craft's inspector label scheme): the parameter rows of
/// the inspector, the benches and the panels.
pub fn beside<R>(ui: &mut Ui, body: impl FnOnce(&mut Ui) -> R) -> R {
    with_env(
        ui,
        |o| {
            o.values.set(LabelScheme::Inspector);
        },
        body,
    )
}

/// The main window's colours, as the theme gives them, for a surface drawn by hand.
#[derive(Clone, Copy, Debug)]
pub struct Surfaces {
    /// Around the paper (the canvas surround).
    pub canvas: Color32,
    /// Under a panel's controls.
    pub panel: Color32,
    /// A line between two surfaces.
    pub rule: Color32,
    /// The accent (selection, the current try).
    pub accent: Color32,
}

impl Surfaces {
    pub fn of(ctx: &egui::Context) -> Surfaces {
        StyleCx::with_root(ctx, |s| {
            let c = &s.tokens.color;
            let color = |rgba| s.color(rgba).egui();
            Surfaces { canvas: color(c.surface.canvas), panel: color(c.surface.panel), rule: color(c.surface.sunken), accent: s.accent_fill().off.rest.egui() }
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_button_radius_is_read_back() {
        let sizes = sizes();
        assert!(!sizes.is_empty(), "the sizes block was rejected");
        assert_eq!(sizes.all.get("radius.button"), Some(&craft::theme::SizeValue::Number(BUTTON_RADIUS)));
        assert_eq!(sizes.all.get("size.length.track"), Some(&craft::theme::SizeValue::Number(TRACK_LEAST)));
        assert_eq!(sizes.all.get("size.rail.button"), Some(&craft::theme::SizeValue::Number(RAIL_BUTTON)));
        assert_eq!(sizes.all.get("size.rail.width"), Some(&craft::theme::SizeValue::Number(RAIL_WIDTH)));
        assert_eq!(sizes.all.len(), 6);
    }
}
