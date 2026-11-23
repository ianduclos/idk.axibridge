//! The trace of a time-axis process in the generic bench (Homeostat's essential variables, Venation's attractors and
//! tips): one telemetry value from the first step to the step shown, as a small chart under "This step", the metric
//! chosen in a select beside it, the current step marked with its value, the range written at the chart's edge.
//! Python sends the whole series with each step (`extra.process.trace`, the run is already made), so the chart shows
//! the process's own history, not only the steps the bench visited (the web bench's `process.js` charts visited
//! samples only).
//!
//! Homeostat's own reading of a variable (a target with a tolerance band) is not drawn: no viability is inferred from
//! the telemetry here, as the web bench infers none.

use craft::ui::contract::{Bind, Show as _};
use craft::ui::display::{Shade, Text};
use craft::ui::patterns::form_dialogs::{DialogFields, FieldValue, Param, ParamKind, ParamRows};
use craft::ui::runtime::env::Label;
use egui::{Color32, Pos2, Rect, Stroke, Ui, vec2};
use serde_json::Value;

/// The metrics a step's trace holds, in its order.
pub fn metrics(process: &Value) -> Vec<String> {
    process.get("trace").and_then(Value::as_object).map(|o| o.keys().cloned().collect()).unwrap_or_default()
}

/// The series of `metric` (missing values skipped) as (step, value).
pub fn series(process: &Value, metric: &str) -> Vec<(f64, f64)> {
    process
        .get("trace")
        .and_then(|t| t.get(metric))
        .and_then(Value::as_array)
        .map(|a| a.iter().enumerate().filter_map(|(i, v)| v.as_f64().filter(|x| x.is_finite()).map(|x| (i as f64, x))).collect())
        .unwrap_or_default()
}

/// The chart and its select; `metric` is the bench's choice (kept across steps and tries).
pub fn show(ui: &mut Ui, process: &Value, metric: &mut String) {
    let names = metrics(process);
    if names.is_empty() {
        return;
    }
    if !names.contains(metric) {
        *metric = names[0].clone();
    }
    let opts: Vec<(String, Label)> = names.iter().map(|n| (n.clone(), Label::from(n.replace('_', " ")))).collect();
    let rows = [Param::new("metric", Label::from("Trace"), ParamKind::choice(opts, None))];
    let mut fields = DialogFields::new();
    fields.set("metric", FieldValue::Text(metric.clone()));
    if ParamRows::new(Label::from("Bench trace"), &rows, Bind::bound(&mut fields)).show(ui).changed
        && let Some(FieldValue::Text(m)) = fields.get("metric").cloned()
    {
        *metric = m;
    }
    let pts = series(process, metric);
    let (rect, _) = ui.allocate_exact_size(vec2(ui.available_width(), 84.0), egui::Sense::hover());
    let painter = ui.painter_at(rect);
    painter.rect_filled(rect, 3.0, ui.visuals().extreme_bg_color);
    if pts.len() < 2 {
        Text::new("one step: nothing to chart yet").shade(Shade::Faint).show(ui);
        return;
    }
    let (lo, hi) = pts.iter().fold((f64::INFINITY, f64::NEG_INFINITY), |(a, b), p| (a.min(p.1), b.max(p.1)));
    let span = if hi - lo > 1e-12 { hi - lo } else { 1.0 };
    let last = pts.last().map_or(1.0, |p| p.0).max(1.0);
    let inner = rect.shrink2(vec2(6.0, 10.0));
    let at = |p: (f64, f64)| Pos2::new(inner.min.x + (p.0 / last) as f32 * inner.width(), inner.max.y - ((p.1 - lo) / span) as f32 * inner.height());
    // At most one point per screen column: a long run stays cheap to draw.
    let every = (pts.len() / (inner.width().max(1.0) as usize)).max(1);
    let line: Vec<Pos2> = pts.iter().enumerate().filter(|(i, _)| i % every == 0 || *i == pts.len() - 1).map(|(_, p)| at(*p)).collect();
    let ink = Color32::from_rgb(0x43, 0x85, 0xBE);
    painter.add(egui::Shape::line(line, Stroke::new(1.4, ink)));
    let now = *pts.last().expect("two points");
    painter.circle_filled(at(now), 3.0, ink);
    let small = egui::FontId::proportional(10.0);
    let weak = ui.visuals().weak_text_color();
    painter.text(rect.right_top() + vec2(-4.0, 2.0), egui::Align2::RIGHT_TOP, crate::layer_form::short(hi, 3), small.clone(), weak);
    painter.text(rect.right_bottom() + vec2(-4.0, -2.0), egui::Align2::RIGHT_BOTTOM, crate::layer_form::short(lo, 3), small.clone(), weak);
    painter.text(Rect::from_min_size(rect.min, vec2(1.0, 1.0)).min + vec2(4.0, 2.0), egui::Align2::LEFT_TOP, format!("step {} · {}", now.0 as i64, crate::layer_form::short(now.1, 3)), small, weak);
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn a_series_skips_missing_values() {
        let p = json!({"turn": 3, "trace": {"variable": [0.1, null, 0.3, 0.2], "rerolls": [0, 0, 1, 1]}});
        assert_eq!(metrics(&p), vec!["variable".to_owned(), "rerolls".to_owned()]);
        assert_eq!(series(&p, "variable"), vec![(0.0, 0.1), (2.0, 0.3), (3.0, 0.2)]);
        assert!(series(&p, "nothing").is_empty());
    }
}
