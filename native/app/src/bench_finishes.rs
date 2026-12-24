//! The Finishes bench (docs/design/2026-12-23-finishes-bench.md): the closed shapes of the selected layers, large,
//! filled with a surface of Matter's, drawn by the Rust engine (`axibridge_engine::finish`) under the hand.
//!
//! What is special about it, beside the bench shell (`bench.rs`: tries, seed, Surprise, locks, Keep):
//!
//! - It draws on shapes, not on an empty sheet. [`Ground`] holds their outlines as they stand on the paper; the stage
//!   shows the part of the paper they are on, turned as the document's view is. The shapes are read again whenever the
//!   document changes while the bench is open (an undo), and the drawing follows.
//! - Its lines are the canvas's (`lines.rs`): each ink in its colour, as wide as its pen.
//! - Keep makes a group, one layer per ink, and hides the shape layers when "Hide my shapes" is on. A kept group opened
//!   again takes its shapes as they are now, or the outlines stored at Keep when they are gone, and says which.
//! - An ink is the preset's colour and width, or a pen of the library, whose real width then counts. The library itself
//!   is only read here.

use super::dial;
use crate::canvas::{Line, PAPER, inked};
use crate::lines::{Frame, Geometry};
use axibridge_document::finish_ops::{self, INK_NAMES, Kept, Shapes};
use axibridge_engine::finish::{self, DIALS, INKS, PRESETS, Params};
use axibridge_engine::geom::Pt;
use craft::ui::choice::Segmented;
use craft::ui::contract::{Bind, Entry, Props as _, Show as _, ShowContainer as _, Sizing};
use craft::ui::display::{Shade, Text};
use craft::ui::layout_components::Row;
use craft::ui::patterns::form_dialogs::{DialogFields, FieldValue, Param, ParamKind};
use craft::ui::pickers::Select;
use craft::ui::runtime::env::Label;
use craft::ui::text::NumberField;
use craft::ui::value_drag::SliderScale;
use craft_behavior::kurbo::{Affine, Point, Rect as DocRect};
use egui::{Color32, Pos2, Rect, Sense, Stroke, Ui, vec2};
use serde_json::{Value, json};
use std::sync::Arc;

/// What a drawing is made on: the outlines, the bed, how the document is shown, and each pen's opacity.
#[derive(Clone, Default, PartialEq)]
pub struct Ground {
    pub outlines: Vec<Vec<Pt>>,
    pub bed: (f64, f64),
    pub portrait: bool,
    tints: Vec<(String, f64)>,
}

pub struct Finishes {
    pub ground: Arc<Ground>,
    pub sources: Vec<String>,
    shapes: usize,
    open: usize,
    /// The kept group this bench was opened from.
    pub group: Option<String>,
    /// Whether Keep hides the shape layers.
    pub hide: bool,
    /// What there is to say about the shapes (they changed, they are gone).
    said: Option<String>,
    /// The document state the outlines were read from (`Scene::generation`).
    seen: u64,
    pens: Vec<Value>,
}

/// A finish's drawing as the bench shows and reports it.
pub struct Made {
    pub strokes: Vec<Vec<[f64; 2]>>,
    pub inks: Vec<Color32>,
    pub geometry: Arc<Geometry>,
    /// `{"minutes", "metres": [4], "marks": [4]}`.
    pub report: Value,
}

fn color(hex: &str) -> Color32 {
    Color32::from_hex(hex).unwrap_or(Color32::BLACK)
}

/// Draws `recipe` on `ground` (the bench's thread).
pub fn draw(recipe: &Value, ground: &Ground) -> Result<Made, String> {
    let p = Params::from_json(recipe);
    let drawn = finish::run(&ground.outlines, ground.bed, 0.0, recipe)?;
    let mut made = Made { strokes: Vec::new(), inks: Vec::new(), geometry: Geometry::build(&[]), report: Value::Null };
    let mut lines: Vec<Line> = Vec::new();
    let mut metres = Vec::new();
    for (k, (marks, ink)) in drawn.inks.iter().zip(&p.inks).enumerate() {
        let tint = ink.pen_id.as_ref().and_then(|id| ground.tints.iter().find(|(t, _)| t == id)).map_or(1.0, |t| t.1);
        let shown = inked(color(&ink.color), tint);
        for m in marks {
            lines.push(crate::canvas::line(k, m.iter().map(|q| Point::new(q.0, q.1)).collect(), shown, ink.width));
            made.strokes.push(m.iter().map(|q| [q.0, q.1]).collect());
            made.inks.push(shown);
        }
        metres.push(super::ink_mm(&made.strokes[made.strokes.len() - marks.len()..]) / 1000.0);
    }
    made.geometry = Geometry::build(&lines);
    let marks: Vec<usize> = drawn.inks.iter().map(Vec::len).collect();
    let area = outline_area(&ground.outlines);
    made.report = json!({"minutes": minutes(&made.strokes, area), "metres": metres, "marks": marks});
    Ok(made)
}

fn outline_area(outlines: &[Vec<Pt>]) -> f64 {
    // Holes run the other way round than the outlines they are in (GEOS), so the signed areas add up.
    outlines.iter().map(|r| (0..r.len()).map(|k| (r[k], r[(k + 1) % r.len()])).map(|(a, b)| a.0 * b.1 - b.0 * a.1).sum::<f64>() / 2.0).sum::<f64>().abs()
}

/// About how long the marks take on an AxiDraw at its usual speeds: the app's own model (`axibridge/estimate.py`:
/// trapezoidal speed at 25 % down and 75 % up of 279.4 mm/s, 75 % of 4000 mm/s2, the pen's servo), with the way from
/// mark to mark taken as the marks' mean spacing, since the plot sorts them. The Plot workspace estimates the kept
/// drawing exactly.
fn minutes(strokes: &[Vec<[f64; 2]>], area: f64) -> f64 {
    const ACCEL: f64 = 3000.0;
    let (down, up) = (0.25 * 279.4, 0.75 * 279.4);
    let run = |len: f64, v: f64| if len > v * v / ACCEL { len / v + v / ACCEL } else { 2.0 * (len / ACCEL).sqrt() };
    let servo = 0.15 * 0.2 * (100.0 / 75.0 + 100.0 / 50.0);
    let n = strokes.len().max(1) as f64;
    // Four inks, one pass each: a mark's neighbour is one of its own ink.
    let gap = (area * INKS as f64 / n).sqrt();
    strokes.iter().map(|s| run(super::ink_mm(std::slice::from_ref(s)), down) + servo + run(gap, up)).sum::<f64>() / 60.0
}

/// "about 25 min", "about 2 h 10 min".
pub fn time_words(minutes: f64) -> String {
    let m = minutes.round().max(1.0) as i64;
    if m < 60 { format!("about {m} min") } else { format!("about {} h {} min", m / 60, m % 60) }
}

/// How wide the shapes are, roughly, mm (the side of a square, the diameter of a circle).
fn wide_of(outlines: &[Vec<Pt>]) -> f64 {
    let round: f64 = outlines.iter().map(|r| r.windows(2).map(|w| (w[1].0 - w[0].0).hypot(w[1].1 - w[0].1)).sum::<f64>()).sum();
    4.0 * outline_area(outlines) / round.max(1e-6)
}

/// The mark size a new bench starts with: 1 on shapes as wide as an A2 sheet's, smaller on smaller ones.
fn mark_for(outlines: &[Vec<Pt>]) -> f64 {
    ((wide_of(outlines) / 120.0).clamp(0.4, 1.0) * 20.0).round() / 20.0
}

/// A preset as a recipe on this ground: no deeper than the shapes go (a depth past the middle draws the same, and its
/// dial would seem dead), its faster side where it was on the sheet as one looks at it.
fn start(id: &str, mark: f64, ground: &Ground) -> Value {
    let p = finish::preset(id).unwrap_or(&PRESETS[0]).params();
    let mut r = p.to_json();
    r["preset"] = json!(id);
    r["mark"] = json!(mark);
    r["depth"] = json!(p.depth.min((0.55 * wide_of(&ground.outlines)).round().max(DIALS[0].lo)));
    r["angle"] = json!((p.angle - if ground.portrait { 90.0 } else { 0.0 }).rem_euclid(360.0));
    r
}

impl Finishes {
    /// A bench on the closed shapes of some layers, and its first recipe.
    pub fn on(shapes: Shapes, bed: (f64, f64), portrait: bool, seen: u64) -> (Finishes, Value) {
        let mark = mark_for(&shapes.outlines);
        let mut f = Finishes { ground: Arc::default(), sources: shapes.sources.clone(), shapes: 0, open: 0, group: None, hide: true, said: None, seen, pens: crate::local::pen_library() };
        f.take(shapes, bed, portrait);
        let recipe = start(PRESETS[0].id, mark, &f.ground);
        (f, recipe)
    }

    /// A kept finish opened again: on its shapes as they are now, or on the outlines stored when they are gone.
    pub fn again(kept: Kept, now: Shapes, bed: (f64, f64), portrait: bool, seen: u64, pen: &dyn Fn(&str) -> Option<Value>) -> (Finishes, Value) {
        let mut recipe = finish_ops::on_pens(&kept.recipe, pen).to_json();
        recipe["preset"] = kept.recipe.get("preset").cloned().unwrap_or_else(|| json!(PRESETS[0].id));
        let (had, left) = (kept.sources.len(), now.sources.len());
        let gone = now.outlines.is_empty();
        let said = if gone {
            Some("The shape layers are gone: drawn on the outlines stored at Keep".to_owned())
        } else if left < had {
            Some(format!("{} of the {had} shape layers gone or no longer closed: drawn on the others", had - left))
        } else if now.outlines != kept.outlines {
            Some("Your shapes changed since Keep: drawn on them as they are now".to_owned())
        } else {
            None
        };
        let shapes = if gone { Shapes { shapes: 0, open: now.open, outlines: kept.outlines, sources: Vec::new() } } else { now };
        let mut f = Finishes { ground: Arc::default(), sources: kept.sources, shapes: 0, open: 0, group: kept.group, hide: true, said, seen, pens: crate::local::pen_library() };
        f.take(shapes, bed, portrait);
        (f, recipe)
    }

    fn take(&mut self, shapes: Shapes, bed: (f64, f64), portrait: bool) {
        let tints = self.pens.iter().map(|p| (axibridge_document::pens::id(p).to_owned(), p.get("opacity").and_then(Value::as_f64).unwrap_or(1.0))).collect();
        (self.shapes, self.open) = (shapes.shapes, shapes.open);
        self.ground = Arc::new(Ground { outlines: shapes.outlines, bed, portrait, tints });
    }

    /// The document changed while the bench is open: whether the shapes did too (they are then taken anew).
    pub fn follow(&mut self, generation: u64, read: impl FnOnce(&[String]) -> Option<(Shapes, (f64, f64), bool)>) -> bool {
        if self.seen == generation {
            return false;
        }
        self.seen = generation;
        self.pens = crate::local::pen_library();
        let Some((now, bed, portrait)) = read(&self.sources) else { return false };
        if now.outlines.is_empty() {
            return false;
        }
        let was = self.ground.clone();
        self.take(now, bed, portrait);
        *was != *self.ground
    }

    /// The angle a direction of the machine's frame has on the screen, and back.
    fn turn(&self) -> f64 {
        if self.ground.portrait { 90.0 } else { 0.0 }
    }

    /// The controls' rows and their values from the recipe.
    pub fn rows(&self, recipe: &Value) -> (Vec<Param>, DialogFields) {
        let p = Params::from_json(recipe);
        let mut rows = Vec::new();
        let mut f = DialogFields::new();
        for d in &DIALS {
            let v = p.get(d.key);
            if d.key == "angle" {
                f.set("angle", FieldValue::Number((v + self.turn()).rem_euclid(360.0)));
                rows.push(angle_row(d.label, d.note));
                continue;
            }
            f.set(d.key, FieldValue::Number(v));
            let row = Param::new(d.key, Label::from(d.label), ParamKind::range(d.lo, d.hi, v, SliderScale::Linear)).decimals(d.places);
            rows.push(dial::locked(row, Some(d.places), Some(Label::from(d.note))));
        }
        for (k, ink) in p.inks.iter().enumerate() {
            f.set(format!("ink:{k}").as_str(), FieldValue::Text(ink.pen_id.clone().unwrap_or_default()));
            rows.push(self.ink_row(k, &ink.color, ink.width, recipe));
        }
        (rows, f)
    }

    /// What an ink row says of a colour and a width.
    fn ink_row(&self, k: usize, hex: &str, width: f64, recipe: &Value) -> Param {
        let own = finish::preset(recipe.get("preset").and_then(Value::as_str).unwrap_or("")).unwrap_or(&PRESETS[0]).params().inks[k].clone();
        let mm = |w: f64| format!("{} mm", crate::layer_form::short(w, 2));
        let mut entries: Vec<Entry<String>> = vec![Entry::new(String::new(), format!("Preset · {}", mm(own.width))).swatch(crate::layer_form::hex(Some(&own.color)))];
        entries.extend(self.pens.iter().map(|p| {
            let name = p.get("name").and_then(Value::as_str).unwrap_or("pen");
            let w = p.get("line_diameter_mm").and_then(Value::as_f64).unwrap_or(0.4);
            Entry::new(axibridge_document::pens::id(p).to_owned(), format!("{name} · {}", mm(w))).swatch(crate::layer_form::hex(p.get("color").and_then(Value::as_str)))
        }));
        // A pen the document knows and the library does not (one another Keep made): listed so the row can show it.
        if let Some(id) = recipe["inks"][k]["pen_id"].as_str().filter(|id| !self.pens.iter().any(|p| axibridge_document::pens::id(p) == *id)) {
            entries.push(Entry::new(id.to_owned(), format!("{hex} · {}", mm(width))).swatch(crate::layer_form::hex(Some(hex))));
        }
        let key = format!("ink:{k}");
        let draw = move |ui: &mut Ui, fields: &mut DialogFields, _: &mut craft::ui::patterns::form_dialogs::CustomContext| -> egui::Response {
            Row::new().fill_width().show(ui, |ui, _| {
                let now = fields.text(&key).map(str::to_owned).unwrap_or_default();
                if let Some(v) = Select::new(INK_NAMES[k], Bind::given(now), &entries).sizing(Sizing::FillWidth).id_salt(("finish-ink", k)).show(ui).value().cloned() {
                    fields.set(key.as_str(), FieldValue::Text(v));
                }
            }).output
        };
        Param::custom(format!("ink:{k}"), Label::from(INK_NAMES[k]), draw).tooltip(Label::from("The preset's ink, or a pen of your library; its real width is what the fill counts with"))
    }

    /// The recipe the rows show.
    pub fn read(&self, recipe: &Value, f: &DialogFields) -> Value {
        let mut r = recipe.clone();
        let mut p = Params::from_json(recipe);
        for d in &DIALS {
            if let Some(v) = super::num(f.get(d.key)) {
                p.set(d.key, if d.key == "angle" { (v - self.turn()).rem_euclid(360.0) } else { v });
                r[d.key] = json!(p.get(d.key));
            }
        }
        let own = finish::preset(recipe.get("preset").and_then(Value::as_str).unwrap_or("")).unwrap_or(&PRESETS[0]).params();
        for k in 0..INKS {
            let Some(id) = f.text(&format!("ink:{k}")) else { continue };
            if Some(id) == p.inks[k].pen_id.as_deref().or(Some("")) {
                continue;
            }
            let pen = self.pens.iter().find(|q| !id.is_empty() && axibridge_document::pens::id(q) == id);
            let mut ink = own.inks[k].clone();
            if pen.is_some() {
                ink.pen_id = Some(id.to_owned());
            }
            p.inks[k] = ink;
            r["inks"] = finish_ops::on_pens(&p.to_json(), &|id| self.pens.iter().find(|q| axibridge_document::pens::id(q) == id).cloned()).to_json()["inks"].clone();
        }
        r
    }

    /// A new seed and new dials within what looks like something; `locked` ones stay. Inks and pens stay.
    pub fn surprise(&self, recipe: &Value, locked: &dyn Fn(&str) -> bool, roll: &mut dyn FnMut() -> f64) -> Value {
        const RANGES: [(&str, f64, f64); 6] = [("depth", 10.0, 60.0), ("bands", 0.36, 0.62), ("rim", 0.08, 0.22), ("angle", 0.0, 360.0), ("lean", 0.0, 0.9), ("uneven", 0.4, 1.7)];
        let mut p = Params::from_json(recipe);
        let mut r = recipe.clone();
        for (key, lo, hi) in RANGES {
            let v = lo + (hi - lo) * roll();
            if !locked(key) {
                let k = 10f64.powi(DIALS.iter().find(|d| d.key == key).map_or(2, |d| d.places as i32));
                p.set(key, (v * k).round() / k);
                r[key] = json!(p.get(key));
            }
        }
        let seed = 1.0 + (roll() * 9999.0).floor();
        if !locked("seed") {
            r["seed"] = json!(seed as i64);
        }
        r
    }

    /// The column's own part, above the dials: the starting points, and what the bench draws on. A recipe when a
    /// starting point was picked (a new try).
    pub fn head(&mut self, ui: &mut Ui, recipe: &Value, report: Option<&Value>) -> Option<Value> {
        let now = recipe.get("preset").and_then(Value::as_str).unwrap_or("");
        let at = PRESETS.iter().position(|p| p.id == now).unwrap_or(0) as u8;
        let entries: Vec<Entry<u8>> = PRESETS.iter().enumerate().map(|(i, p)| Entry::new(i as u8, p.name)).collect();
        let picked = Segmented::new("Start from", Bind::given(at), &entries).id_salt("finish-preset").show(ui).value().copied().filter(|i| *i != at);
        ui.add_space(4.0);
        let n = |n: usize, one: &str| format!("{n} {one}{}", if n == 1 { "" } else { "s" });
        let mut on = if self.shapes > 0 { n(self.shapes, "shape") } else { "Stored outlines".to_owned() };
        if self.open > 0 {
            on += &format!(" · {} left out", n(self.open, "open line"));
        }
        if let Some(r) = report {
            let sum = |k: &str| r[k].as_array().into_iter().flatten().filter_map(Value::as_f64).sum::<f64>();
            on += &format!(" · {:.1} m · {} marks · {}", sum("metres"), sum("marks") as usize, time_words(r["minutes"].as_f64().unwrap_or(0.0)));
        }
        Text::new(on).shade(Shade::Muted).show(ui);
        if report.is_some_and(|r| r["marks"].as_array().into_iter().flatten().filter_map(Value::as_u64).any(|n| n as usize >= finish::grown::MOST_MARKS)) {
            Text::new("An ink reached its most marks and stays thin: take a wider pen or larger marks").shade(Shade::Muted).show(ui);
        }
        if let Some(said) = &self.said {
            Text::new(said.clone()).shade(Shade::Muted).show(ui);
        }
        let _ = craft::ui::choice::Checkbox::new(Bind::bound(&mut self.hide)).label("Hide my shapes").tooltip("Keep hides the shape layers in the same step; they stay in the document").id_salt("finish-hide").show(ui);
        ui.add_space(6.0);
        picked.and_then(|i| PRESETS.get(usize::from(i))).map(|p| {
            // The shapes stay the same, so the mark size that suits them does too.
            start(p.id, recipe.get("mark").and_then(Value::as_f64).unwrap_or(1.0), &self.ground)
        })
    }

    /// The part of the paper the bench shows (mm): the shapes on the bed with some air.
    pub fn region(&self) -> (f64, f64, f64, f64) {
        let bed = self.ground.bed;
        let mut b = (f64::INFINITY, f64::INFINITY, f64::NEG_INFINITY, f64::NEG_INFINITY);
        for q in self.ground.outlines.iter().flatten() {
            b = (b.0.min(q.0), b.1.min(q.1), b.2.max(q.0), b.3.max(q.1));
        }
        let (x0, y0, x1, y1) = (b.0.max(0.0), b.1.max(0.0), b.2.min(bed.0), b.3.min(bed.1));
        if !(x1 > x0 && y1 > y0) {
            return (0.0, 0.0, bed.0, bed.1);
        }
        let air = 0.05 * (x1 - x0).max(y1 - y0) + 2.0;
        (x0 - air, y0 - air, x1 + air, y1 + air)
    }

    /// Width over height of that part as it is shown.
    pub fn aspect(&self) -> f64 {
        let (x0, y0, x1, y1) = self.region();
        let a = (x1 - x0) / (y1 - y0);
        if self.ground.portrait { 1.0 / a } else { a }
    }

    /// Millimetres on the paper to points in `rect`, which has [`Finishes::aspect`].
    fn to_screen(&self, rect: Rect) -> Affine {
        let (x0, y0, x1, y1) = self.region();
        let (l, t) = (f64::from(rect.min.x), f64::from(rect.min.y));
        if self.ground.portrait {
            let k = f64::from(rect.width()) / (y1 - y0);
            Affine::new([0.0, k, -k, 0.0, l + k * y1, t - k * x0])
        } else {
            let k = f64::from(rect.width()) / (x1 - x0);
            Affine::new([k, 0.0, 0.0, k, l - k * x0, t - k * y0])
        }
    }

    fn quad(m: Affine, (x0, y0, x1, y1): (f64, f64, f64, f64)) -> Rect {
        let at = |x: f64, y: f64| m * Point::new(x, y);
        let (a, b) = (at(x0, y0), at(x1, y1));
        Rect::from_two_pos(Pos2::new(a.x as f32, a.y as f32), Pos2::new(b.x as f32, b.y as f32))
    }

    /// The paper in `rect` with the shapes' outlines on it, faint: what shows where a finish leaves a shape bare.
    pub fn sheet(&self, painter: &egui::Painter, rect: Rect, outline: bool) {
        let m = self.to_screen(rect);
        let bed = Self::quad(m, (0.0, 0.0, self.ground.bed.0, self.ground.bed.1)).intersect(rect);
        painter.rect_filled(bed, 0.0, PAPER);
        if outline {
            for r in &self.ground.outlines {
                let pts = r.iter().map(|q| m * Point::new(q.0, q.1)).map(|p| Pos2::new(p.x as f32, p.y as f32)).collect();
                painter.with_clip_rect(rect).add(egui::Shape::closed_line(pts, Stroke::new(1.0, inked(Color32::from_rgb(0x87, 0x85, 0x80), 0.45))));
            }
        }
    }

    /// Adds a drawing to the pass's one frame of lines (`lines.rs` keeps one set of looks a pass), shown in `rect`.
    pub fn add(&self, frame: &mut Frame, geometry: &Arc<Geometry>, rect: Rect, ppp: f64, least: f64) {
        let m = Affine::scale(ppp) * self.to_screen(rect);
        let zoom = m.determinant().abs().sqrt();
        let (x0, y0, x1, y1) = self.region();
        for run in &geometry.runs {
            frame.add(geometry, run, m, (run.width_mm() * zoom).max(least), None, DocRect::new(x0, y0, x1, y1));
        }
    }

    /// The document's lines, faint, where they fall in `rect`.
    pub fn document(&self, painter: &egui::Painter, rect: Rect, lines: &[Line], hidden: &dyn Fn(usize) -> bool) {
        let m = self.to_screen(rect);
        let painter = painter.with_clip_rect(rect);
        let every = (lines.iter().map(|l| l.points.len()).sum::<usize>() / 60_000).max(1);
        for l in lines.iter().filter(|l| !hidden(l.layer)) {
            let n = l.points.len();
            let pts: Vec<Pos2> = l.points.iter().enumerate().filter(|(i, _)| i % every == 0 || *i == n - 1).map(|(_, p)| m * *p).map(|p| Pos2::new(p.x as f32, p.y as f32)).collect();
            if pts.len() > 1 {
                painter.add(egui::Shape::line(pts, Stroke::new(1.0, inked(l.color, 0.28))));
            }
        }
    }

    /// The strokes as egui shapes, for a window without the line renderer.
    pub fn shapes(&self, painter: &egui::Painter, rect: Rect, strokes: &[Vec<[f64; 2]>], inks: Option<&[Color32]>) {
        let m = self.to_screen(rect);
        for (at, s) in strokes.iter().enumerate() {
            let pts = s.iter().map(|q| m * Point::new(q[0], q[1])).map(|p| Pos2::new(p.x as f32, p.y as f32)).collect();
            painter.add(egui::Shape::line(pts, Stroke::new(1.5, inks.and_then(|c| c.get(at)).copied().unwrap_or(Color32::BLACK))));
        }
    }

    /// Keep's request (`replace`: the kept group this bench was opened from).
    pub fn keep(&self, recipe: &Value) -> Value {
        json!({"recipe": recipe, "sources": self.sources, "outlines": finish_ops::outlines_json(&self.ground.outlines), "hide": self.hide})
    }

    pub fn report(&self) -> Value {
        json!({"shapes": self.shapes, "open": self.open, "sources": self.sources, "group": self.group, "hide": self.hide, "said": self.said, "portrait": self.ground.portrait})
    }
}

/// The faster side's dial: a ring with a hand that points to it on the screen, and the angle as a number. Without
/// "How much" the side makes no difference, so the hand is dim.
fn angle_row(label: &'static str, note: &'static str) -> Param {
    let draw = move |ui: &mut Ui, fields: &mut DialogFields, _: &mut craft::ui::patterns::form_dialogs::CustomContext| -> egui::Response {
        Row::new().fill_width().show(ui, |ui, _| {
            dial::lock_toggle(ui, "angle", &Label::from(label), &dial::lock_key("angle"), fields);
            let mut now = fields.number("angle").unwrap_or(0.0);
            let acts = fields.number("lean").unwrap_or(0.0) > 0.0;
            let (rect, resp) = ui.allocate_exact_size(vec2(26.0, 26.0), Sense::click_and_drag());
            if let Some(at) = resp.interact_pointer_pos().filter(|_| resp.dragged() || resp.clicked()) {
                let d = at - rect.center();
                if d.length() > 2.0 {
                    // Five degrees at a time; Shift turns freely.
                    let free = ui.input(|i| i.modifiers.shift);
                    let a = f64::from(d.y.atan2(d.x)).to_degrees().rem_euclid(360.0);
                    now = if free { a.round() } else { (a / 5.0).round() * 5.0 } % 360.0;
                    fields.set("angle", FieldValue::Number(now));
                }
            }
            let v = ui.visuals();
            let (ink, faint) = (v.text_color(), v.weak_text_color());
            let hand = if !acts { faint.gamma_multiply(0.6) } else { ink };
            let (c, r) = (rect.center(), 12.0);
            let dir = vec2((now.to_radians().cos()) as f32, (now.to_radians().sin()) as f32);
            ui.painter().circle_stroke(c, r, Stroke::new(1.0, faint));
            ui.painter().line_segment([c, c + dir * (r - 2.5)], Stroke::new(2.0, hand));
            ui.painter().circle_filled(c + dir * (r - 2.5), 2.5, hand);
            ui.ctx().data_mut(|d| d.insert_temp(egui::Id::unique("finish-dial-at"), rect));
            let typed = NumberField::new(label, Bind::given(Some(now))).range(0.0..=360.0).step(1.0).snap_typed(true).id_salt("finish-angle").show(ui);
            if let Some(v) = typed.edit.value().cloned().flatten().filter(|v| (v - now).abs() > 1e-9) {
                fields.set("angle", FieldValue::Number(v % 360.0));
            }
        }).output
    };
    Param::custom("angle", Label::from(label), draw).companions(std::iter::once(dial::lock_key("angle"))).tooltip(Label::from(note))
}

/// Where the angle's dial was drawn (`ui.inspect`'s `workbench.controls`).
pub fn dial_at(ctx: &egui::Context) -> Option<Rect> {
    ctx.data(|d| d.get_temp::<Rect>(egui::Id::unique("finish-dial-at")))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn square(x: f64, s: f64) -> Shapes {
        Shapes { outlines: vec![vec![(x, x), (x + s, x), (x + s, x + s), (x, x + s), (x, x)]], shapes: 1, open: 0, sources: vec!["a".into()] }
    }

    #[test]
    fn rows_read_back_what_they_were_built_from_in_both_views() {
        for portrait in [false, true] {
            let (f, mut recipe) = Finishes::on(square(20.0, 60.0), (300.0, 218.0), portrait, 0);
            recipe["angle"] = json!(300.0);
            let (_, fields) = f.rows(&recipe);
            assert_eq!(fields.number("angle"), Some(if portrait { 30.0 } else { 300.0 }));
            assert_eq!(Params::from_json(&f.read(&recipe, &fields)), Params::from_json(&recipe));
        }
    }

    #[test]
    fn an_ink_takes_a_pen_with_its_width_and_goes_back_to_the_preset() {
        let (mut f, recipe) = Finishes::on(square(20.0, 60.0), (300.0, 218.0), false, 0);
        f.pens = vec![json!({"id": "fine", "name": "Fine", "color": "#205ea6", "line_diameter_mm": 0.3})];
        let (_, mut fields) = f.rows(&recipe);
        fields.set("ink:2", FieldValue::Text("fine".into()));
        let with = f.read(&recipe, &fields);
        assert_eq!((with["inks"][2]["pen_id"].as_str(), with["inks"][2]["width"].as_f64(), with["inks"][2]["color"].as_str()), (Some("fine"), Some(0.3), Some("#205EA6")));
        assert_eq!(with["inks"][1], recipe["inks"][1]);
        fields.set("ink:2", FieldValue::Text(String::new()));
        assert_eq!(f.read(&with, &fields)["inks"], recipe["inks"]);
    }

    #[test]
    fn a_drawing_reports_its_metres_and_time_and_marks_fit_the_shapes() {
        let (f, recipe) = Finishes::on(square(20.0, 60.0), (300.0, 218.0), false, 0);
        assert_eq!(recipe["mark"], json!(0.5));
        let d = draw(&recipe, &f.ground).unwrap();
        assert_eq!(d.strokes.len(), d.inks.len());
        assert_eq!(d.geometry.runs.len(), 4);
        assert!(d.report["minutes"].as_f64().unwrap() > 1.0, "{}", d.report);
        assert_eq!(time_words(130.2), "about 2 h 10 min");
        let (x0, y0, x1, y1) = f.region();
        assert!(x0 < 20.0 && y0 < 20.0 && x1 > 80.0 && y1 > 80.0);
    }

    #[test]
    fn a_kept_finish_says_what_became_of_its_shapes() {
        let s = square(20.0, 60.0);
        let kept = || Kept { group: Some("g".into()), recipe: start("e12", 0.5, &Ground::default()), sources: vec!["a".into()], outlines: s.outlines.clone() };
        let again = |now: Shapes| Finishes::again(kept(), now, (300.0, 218.0), false, 0, &|_| None);
        assert_eq!(again(s.clone()).0.said, None);
        assert!(again(square(30.0, 60.0)).0.said.unwrap().contains("changed since Keep"));
        let (gone, recipe) = again(Shapes::default());
        assert!(gone.said.unwrap().contains("stored at Keep"));
        assert_eq!(gone.ground.outlines, s.outlines);
        assert_eq!((recipe["preset"].as_str(), recipe["mark"].as_f64()), (Some("e12"), Some(0.5)));
    }
}
