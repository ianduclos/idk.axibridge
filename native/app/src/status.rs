//! One line of text in a place of fixed width, for the status bar and the timeline's readouts: it starts at the
//! place's left edge, is cut at its right with an ellipsis (the whole text in a tooltip then), draws its digits in
//! tabular figures (every digit as wide as the widest, so a changing number never moves what follows), and an error
//! in the look's warning colour.
//!
//! egui lays text out without OpenType features, so `tnum` cannot be asked of the font: each digit gets the letter
//! spacing that makes its advance the widest digit's instead.

use egui::text::{LayoutJob, TextFormat, TextWrapping};
use egui::{FontId, Response, Sense, Ui, vec2};

/// How the line reads.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Look {
    Normal,
    Faint,
    Warning,
}

/// The font the line is set in.
pub fn font(ui: &Ui) -> FontId {
    egui::TextStyle::Body.resolve(ui.style())
}

/// `text` laid out for a place `width` points wide: one row, cut at its end with an ellipsis.
fn job(ui: &Ui, text: &str, width: f32, color: egui::Color32) -> LayoutJob {
    let font = font(ui);
    let widths: Vec<f32> = ui.fonts_mut(|f| ('0'..='9').map(|c| f.glyph_width(&font, c)).collect());
    let widest = widths.iter().copied().fold(0.0, f32::max);
    let mut job = LayoutJob::default();
    let plain = TextFormat::simple(font.clone(), color);
    let mut run = String::new();
    for c in text.chars() {
        if let Some(d) = c.to_digit(10) {
            if !run.is_empty() {
                job.append(&std::mem::take(&mut run), 0.0, plain.clone());
            }
            let format = TextFormat { extra_letter_spacing: widest - widths[d as usize], ..plain.clone() };
            job.append(c.encode_utf8(&mut [0; 4]), 0.0, format);
        } else {
            run.push(c);
        }
    }
    if !run.is_empty() {
        job.append(&run, 0.0, plain);
    }
    job.wrap = TextWrapping { max_width: width.max(1.0), max_rows: 1, break_anywhere: true, overflow_character: Some('…') };
    job
}

/// `text` in a place `width` points wide (its height the row's), from its left edge, cut at its right with an
/// ellipsis; hovering shows `tip`, or the whole text when it was cut.
pub fn line(ui: &mut Ui, text: &str, width: f32, look: Look, tip: Option<&str>) -> Response {
    let color = match look {
        Look::Normal => ui.visuals().text_color(),
        Look::Faint => ui.visuals().weak_text_color(),
        Look::Warning => ui.visuals().warn_fg_color,
    };
    let galley = ui.painter().layout_job(job(ui, text, width, color));
    let height = galley.size().y.max(ui.spacing().interact_size.y);
    let (rect, response) = ui.allocate_exact_size(vec2(width, height), Sense::hover());
    let at = egui::pos2(rect.left(), rect.center().y - galley.size().y / 2.0);
    let cut = galley.elided;
    ui.painter_at(rect).galley(at, galley, color);
    match (tip, cut) {
        (Some(tip), _) => response.on_hover_text(tip.to_owned()),
        (None, true) => response.on_hover_text(text.to_owned()),
        (None, false) => response,
    }
}

/// The width `text` takes in the line's font (digits tabular), uncut.
pub fn width_of(ui: &Ui, text: &str) -> f32 {
    ui.painter().layout_job(job(ui, text, f32::INFINITY, egui::Color32::WHITE)).size().x
}
