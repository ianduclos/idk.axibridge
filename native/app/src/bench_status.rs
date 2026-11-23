//! The bench status line's stage progress (docs/MODULES.md "Bench status bar"): what Python's `report_progress` said
//! last of the request a bench is waiting for, read from the door's progress frames (`door::progress`), shown in the
//! badge over the paper (the stage message and a bar when the fraction is known) and in the status bar beside the
//! elapsed seconds. A request that reports nothing stays as before: its name, its seconds and Cancel.

use axibridge_document::door::{self, Progress};
use egui::{Color32, Painter, Rect, Stroke, vec2};
use std::thread::ThreadId;

/// The newest progress of the first of `threads` that has a request on the wire with progress.
pub fn of(threads: &[Option<ThreadId>]) -> Option<Progress> {
    threads.iter().flatten().filter_map(|t| door::progress(*t)).max_by_key(|p| p.at)
}

/// "Tracing magnetic field · 42 %", the message alone, or the share alone.
pub fn line(p: &Progress) -> String {
    match (p.msg.trim(), p.frac) {
        ("", Some(f)) => format!("{:.0} %", f * 100.0),
        (m, Some(f)) => format!("{m} · {:.0} %", f * 100.0),
        (m, None) => m.to_owned(),
    }
}

/// The badge's progress: the line, and a bar under it when the share is known.
pub fn paint(painter: &Painter, badge: Rect, p: &Progress) {
    let small = egui::FontId::proportional(12.0);
    painter.text(badge.center_top() + vec2(0.0, 58.0), egui::Align2::CENTER_TOP, line(p), small, Color32::from_gray(225));
    if let Some(f) = p.frac {
        let bar = Rect::from_min_size(badge.left_top() + vec2(20.0, 76.0), vec2(badge.width() - 40.0, 3.0));
        painter.rect_filled(bar, 1.5, Color32::from_gray(70));
        let done = Rect::from_min_size(bar.min, vec2(bar.width() * f.clamp(0.0, 1.0) as f32, bar.height()));
        painter.rect_filled(done, 1.5, Color32::from_rgb(0x43, 0x85, 0xBE));
        painter.rect_stroke(bar, 1.5, Stroke::NONE, egui::StrokeKind::Inside);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_line_names_the_stage_and_its_share() {
        let p = |frac, msg: &str| Progress { frac, msg: msg.into(), at: std::time::Instant::now() };
        assert_eq!(line(&p(Some(0.424), "Tracing magnetic field")), "Tracing magnetic field · 42 %");
        assert_eq!(line(&p(None, "Playing layer L2")), "Playing layer L2");
        assert_eq!(line(&p(Some(1.0), "")), "100 %");
    }
}
