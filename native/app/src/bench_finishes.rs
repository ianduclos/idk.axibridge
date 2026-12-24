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
//! - There are three finishes (docs/design/2026-12-24-finishes-mould-worn.md), each with its starting points, dials and
//!   inks. Two are also worked on the drawing itself ([`Finishes::stage`]): Mould's starting spots are handles, and Worn
//!   surface is dragged about under the shapes.

use super::dial;
use crate::canvas::{Line, PAPER, inked};
use crate::lines::{Frame, Geometry};
use axibridge_document::finish_ops::{self, Kept, Shapes};
use axibridge_engine::finish::{self, DIALS, Finish, INKS, PRESETS, Params, Spot, mould, worn};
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
    /// The pens chosen for the ink rows, by row: another finish takes them over, one with fewer inks keeps the rest here.
    chosen: [Option<finish::Ink>; INKS],
    /// The starting spot taken last (Delete takes it away).
    spot: Option<usize>,
    drag: Option<Drag>,
    /// The handles on the screen, for `ui.inspect`: the spots, or the surface's middle.
    on_screen: Vec<[f32; 2]>,
}

/// What the pointer holds: a spot, or the surface; where it was when taken, and where the pointer took it (mm).
#[derive(Clone, Copy)]
struct Drag {
    spot: Option<usize>,
    was: Pt,
    from: Pt,
}

/// A finish's drawing as the bench shows and reports it.
pub struct Made {
    pub strokes: Vec<Vec<[f64; 2]>>,
    pub inks: Vec<Color32>,
    pub geometry: Arc<Geometry>,
    /// `{"minutes", "metres": [4], "marks": [4]}`.
    pub report: Value,
}

/// The handles' colour on the paper (Flexoki's blue, 600).
const HANDLE: Color32 = Color32::from_rgb(0x20, 0x5E, 0xA6);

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
    made.report = json!({"minutes": minutes(&made.strokes, area, p.inks.len()), "metres": metres, "marks": marks});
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
fn minutes(strokes: &[Vec<[f64; 2]>], area: f64, inks: usize) -> f64 {
    const ACCEL: f64 = 3000.0;
    let (down, up) = (0.25 * 279.4, 0.75 * 279.4);
    let run = |len: f64, v: f64| if len > v * v / ACCEL { len / v + v / ACCEL } else { 2.0 * (len / ACCEL).sqrt() };
    let servo = 0.15 * 0.2 * (100.0 / 75.0 + 100.0 / 50.0);
    let n = strokes.len().max(1) as f64;
    // One pass for each ink: a mark's neighbour is one of its own ink.
    let gap = (area * inks as f64 / n).sqrt();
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

/// The corners of what the shapes cover on the bed, mm.
fn covered(outlines: &[Vec<Pt>], bed: (f64, f64)) -> (f64, f64, f64, f64) {
    let b = outlines.iter().flatten().fold((f64::INFINITY, f64::INFINITY, f64::NEG_INFINITY, f64::NEG_INFINITY), |b, q| (b.0.min(q.0), b.1.min(q.1), b.2.max(q.0), b.3.max(q.1)));
    let c = (b.0.max(0.0), b.1.max(0.0), b.2.min(bed.0), b.3.min(bed.1));
    if c.2 > c.0 && c.3 > c.1 { c } else { (0.0, 0.0, bed.0, bed.1) }
}

/// The middle of the largest shape on the bed, mm.
fn largest(outlines: &[Vec<Pt>], bed: (f64, f64)) -> Pt {
    let on = |r: &Vec<Pt>| covered(std::slice::from_ref(r), bed);
    let size = |b: &(f64, f64, f64, f64)| (b.2 - b.0) * (b.3 - b.1);
    // (A ring wholly off the bed counts as the whole bed in `covered`: left out.)
    let here = outlines.iter().filter(|r| r.iter().any(|q| q.0 > 0.0 && q.1 > 0.0 && q.0 < bed.0 && q.1 < bed.1)).map(on);
    let (x0, y0, x1, y1) = here.max_by(|a, b| size(a).total_cmp(&size(b))).unwrap_or((0.0, 0.0, bed.0, bed.1));
    ((x0 + x1) / 2.0, (y0 + y1) / 2.0)
}

/// How large the worn surface's patches start: as on the A2 sheet when the shapes cover as much of the paper.
fn patches_for(ground: &Ground) -> f64 {
    let (x0, y0, x1, y1) = covered(&ground.outlines, ground.bed);
    (((x1 - x0).hypot(y1 - y0) / 550.0).clamp(0.3, 1.0) * 20.0).round() / 20.0
}

/// A preset as a recipe on this ground: no deeper than the shapes go (a depth past the middle draws the same, and its
/// dial would seem dead), its faster side where it was on the sheet as one looks at it. A mould starts in every shape and
/// leaves some of the largest clean; a worn surface lies so that its scrape runs through the
/// largest one.
fn start(id: &str, mark: f64, ground: &Ground) -> Value {
    let mut p = finish::preset(id).unwrap_or(&PRESETS[0]).params();
    let shown = if ground.portrait { 90.0 } else { 0.0 };
    match p.finish {
        Finish::Grown => {
            p.depth = p.depth.min((0.55 * wide_of(&ground.outlines)).round().max(DIALS[0].lo));
            p.angle = (p.angle - shown).rem_euclid(360.0);
        }
        Finish::Mould => {
            p.spread = mould::fitting(&ground.outlines, ground.bed, id, p.spread);
            p.spots = Some(mould::places(&ground.outlines, ground.bed, p.seed));
        }
        Finish::Worn => {
            p.patches = patches_for(ground);
            p.turn = (p.turn - shown).rem_euclid(360.0);
            p.slide = worn::through(largest(&ground.outlines, ground.bed), &p);
        }
    }
    let mut r = p.to_json();
    r["preset"] = json!(id);
    r["mark"] = json!(mark);
    r
}

impl Finishes {
    /// A bench on the closed shapes of some layers, and its first recipe.
    pub fn on(shapes: Shapes, bed: (f64, f64), portrait: bool, seen: u64) -> (Finishes, Value) {
        let mark = mark_for(&shapes.outlines);
        let mut f = Finishes { ground: Arc::default(), sources: shapes.sources.clone(), shapes: 0, open: 0, group: None, hide: true, said: None, seen, pens: crate::local::pen_library(), chosen: Default::default(), spot: None, drag: None, on_screen: Vec::new() };
        f.take(shapes, bed, portrait);
        let recipe = start(PRESETS[0].id, mark, &f.ground);
        (f, recipe)
    }

    /// A kept finish opened again: on its shapes as they are now, or on the outlines stored when they are gone.
    pub fn again(kept: Kept, now: Shapes, bed: (f64, f64), portrait: bool, seen: u64, pen: &dyn Fn(&str) -> Option<Value>) -> (Finishes, Value) {
        let mut recipe = finish_ops::on_pens(&kept.recipe, pen).to_json();
        // (Without a preset of its own, the one it was read as.)
        if let Some(preset) = kept.recipe.get("preset") {
            recipe["preset"] = preset.clone();
        }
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
        let mut f = Finishes { ground: Arc::default(), sources: kept.sources, shapes: 0, open: 0, group: kept.group, hide: true, said, seen, pens: crate::local::pen_library(), chosen: Default::default(), spot: None, drag: None, on_screen: Vec::new() };
        f.take(shapes, bed, portrait);
        // A mould kept without a word about its spots (an agent's) shows the ones it drew itself.
        if Finish::of(&recipe) == Some(Finish::Mould) && recipe.get("spots").is_none() {
            let seed = recipe["seed"].as_i64().unwrap_or(0);
            recipe["spots"] = finish::spots_json(&mould::places(&f.ground.outlines, bed, seed));
        }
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
        for d in p.finish.dials() {
            let v = p.get(d.key);
            if d.key == "angle" || d.key == "turn" {
                f.set(d.key, FieldValue::Number((v + self.turn()).rem_euclid(360.0)));
                rows.push(angle_row(d.key, d.label, d.note));
                continue;
            }
            f.set(d.key, FieldValue::Number(v));
            let row = Param::new(d.key, Label::from(d.label), ParamKind::range(d.lo, d.hi, v, SliderScale::Linear)).decimals(d.places);
            rows.push(dial::locked(row, Some(d.places), Some(Label::from(d.note))));
        }
        let names = p.ink_names();
        for (k, ink) in p.inks.iter().enumerate() {
            f.set(format!("ink:{k}").as_str(), FieldValue::Text(ink.pen_id.clone().unwrap_or_default()));
            rows.push(self.ink_row(k, names[k], &ink.color, ink.width, recipe));
        }
        (rows, f)
    }

    /// The starting point a recipe came from.
    fn preset_of(recipe: &Value) -> &'static finish::Preset {
        finish::preset(Params::from_json(recipe).preset).unwrap_or(&PRESETS[0])
    }

    /// What an ink row says of a colour and a width.
    fn ink_row(&self, k: usize, name: &'static str, hex: &str, width: f64, recipe: &Value) -> Param {
        let own = Self::preset_of(recipe).params().inks[k].clone();
        let mm = |w: f64| format!("{} mm", crate::layer_form::short(w, 2));
        let mut entries: Vec<Entry<String>> = vec![Entry::new(String::new(), format!("Preset · {}", mm(own.width))).swatch(crate::layer_form::hex(Some(&own.color)))];
        entries.extend(self.pens.iter().map(|p| {
            let pen = p.get("name").and_then(Value::as_str).unwrap_or("pen");
            let w = p.get("line_diameter_mm").and_then(Value::as_f64).unwrap_or(0.4);
            Entry::new(axibridge_document::pens::id(p).to_owned(), format!("{pen} · {}", mm(w))).swatch(crate::layer_form::hex(p.get("color").and_then(Value::as_str)))
        }));
        // A pen the document knows and the library does not (one another Keep made): listed so the row can show it.
        if let Some(id) = recipe["inks"][k]["pen_id"].as_str().filter(|id| !self.pens.iter().any(|p| axibridge_document::pens::id(p) == *id)) {
            entries.push(Entry::new(id.to_owned(), format!("{hex} · {}", mm(width))).swatch(crate::layer_form::hex(Some(hex))));
        }
        let key = format!("ink:{k}");
        let draw = move |ui: &mut Ui, fields: &mut DialogFields, _: &mut craft::ui::patterns::form_dialogs::CustomContext| -> egui::Response {
            Row::new().fill_width().show(ui, |ui, _| {
                let now = fields.text(&key).map(str::to_owned).unwrap_or_default();
                if let Some(v) = Select::new(name, Bind::given(now), &entries).sizing(Sizing::FillWidth).id_salt(("finish-ink", k)).show(ui).value().cloned() {
                    fields.set(key.as_str(), FieldValue::Text(v));
                }
            }).output
        };
        Param::custom(format!("ink:{k}"), Label::from(name), draw).tooltip(Label::from("The preset's ink, or a pen of your library; its real width is what the fill counts with"))
    }

    /// The recipe the rows show.
    pub fn read(&self, recipe: &Value, f: &DialogFields) -> Value {
        let mut r = recipe.clone();
        let mut p = Params::from_json(recipe);
        for d in p.finish.dials() {
            if let Some(v) = super::num(f.get(d.key)) {
                p.set(d.key, if d.key == "angle" || d.key == "turn" { (v - self.turn()).rem_euclid(360.0) } else { v });
                r[d.key] = json!(p.get(d.key));
            }
        }
        let own = Self::preset_of(recipe).params();
        for k in 0..p.inks.len() {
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
        let mut p = Params::from_json(recipe);
        let mut r = recipe.clone();
        let fit = mould::fitting(&self.ground.outlines, self.ground.bed, p.preset, 120.0);
        let patches = patches_for(&self.ground);
        let ranges: &[(&str, f64, f64)] = match p.finish {
            Finish::Grown => &[("depth", 10.0, 60.0), ("bands", 0.36, 0.62), ("rim", 0.08, 0.22), ("angle", 0.0, 360.0), ("lean", 0.0, 0.9), ("uneven", 0.4, 1.7)],
            // Crossing says what belongs together and the frayed edge what the shapes are: those stay his.
            Finish::Mould => &[("spread", 0.6 * fit, 1.5 * fit), ("rings", 0.3, 1.7), ("ragged", 0.4, 1.7)],
            Finish::Worn => &[("turn", 0.0, 360.0), ("scrape", 0.3, 1.3), ("patches", 0.6 * patches, 1.5 * patches)],
        };
        for (key, lo, hi) in ranges {
            let v = lo + (hi - lo) * roll();
            if !locked(key) {
                let k = 10f64.powi(p.finish.dials().iter().find(|d| d.key == *key).map_or(2, |d| d.places as i32));
                p.set(key, (v * k).round() / k);
                r[*key] = json!(p.get(key));
            }
        }
        let seed = 1.0 + (roll() * 9999.0).floor();
        if !locked("seed") {
            r["seed"] = json!(seed as i64);
            // Spots nobody touched are thrown again with the seed; ones he placed stay where they are.
            let thrown = |seed: i64| finish::spots_json(&mould::places(&self.ground.outlines, self.ground.bed, seed));
            if p.finish == Finish::Mould && recipe.get("spots").is_none_or(|s| *s == thrown(p.seed)) {
                r["spots"] = thrown(seed as i64);
            }
        }
        r
    }

    /// The column's own part, above the dials: the starting points, and what the bench draws on. A recipe when a
    /// starting point was picked (a new try).
    pub fn head(&mut self, ui: &mut Ui, recipe: &Value, report: Option<&Value>) -> Option<Value> {
        let finish = Finish::of(recipe).unwrap_or(Finish::Grown);
        let kind = Finish::ALL.iter().position(|f| *f == finish).unwrap_or(0) as u8;
        let entries: Vec<Entry<u8>> = Finish::ALL.iter().enumerate().map(|(i, f)| Entry::new(i as u8, f.name())).collect();
        let other = Segmented::new("Finish", Bind::given(kind), &entries).id_salt("finish-kind").show(ui).value().copied().filter(|i| *i != kind);
        ui.add_space(4.0);
        let now = Self::preset_of(recipe).id;
        let presets = finish.presets();
        let at = presets.iter().position(|p| p.id == now).unwrap_or(0) as u8;
        let entries: Vec<Entry<u8>> = presets.iter().enumerate().map(|(i, p)| Entry::new(i as u8, p.name)).collect();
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
        if report.is_some_and(|r| r["marks"].as_array().into_iter().flatten().filter_map(Value::as_u64).any(|n| n as usize >= finish::marks::MOST_MARKS)) {
            Text::new("An ink reached its most marks and stays thin: take a wider pen or larger marks").shade(Shade::Muted).show(ui);
        }
        if let Some(said) = &self.said {
            Text::new(said.clone()).shade(Shade::Muted).show(ui);
        }
        match finish {
            Finish::Grown => {}
            Finish::Mould => {
                Text::new("Drag a starting spot on the drawing; double-click in a shape adds one, Delete takes the chosen one away").shade(Shade::Faint).show(ui);
            }
            Finish::Worn => {
                Text::new("Drag on the drawing to slide the surface under the shapes").shade(Shade::Faint).show(ui);
            }
        }
        let _ = craft::ui::choice::Checkbox::new(Bind::bound(&mut self.hide)).label("Hide my shapes").tooltip("Keep hides the shape layers in the same step; they stay in the document").id_salt("finish-hide").show(ui);
        ui.add_space(6.0);
        // The shapes stay the same, so the mark size that suits them does too.
        let mark = recipe.get("mark").and_then(Value::as_f64).unwrap_or(1.0);
        if let Some(f) = other.and_then(|i| Finish::ALL.get(usize::from(i))) {
            return Some(self.change(recipe, *f, mark));
        }
        picked.and_then(|i| presets.get(usize::from(i))).map(|p| start(p.id, mark, &self.ground))
    }

    /// Another finish on the same shapes: its first starting point, with the seed and the pens chosen by hand.
    fn change(&mut self, recipe: &Value, to: Finish, mark: f64) -> Value {
        let was = Params::from_json(recipe);
        for (k, ink) in was.inks.iter().enumerate() {
            self.chosen[k] = Some(ink.clone()).filter(|i| i.pen_id.is_some());
        }
        (self.spot, self.drag) = (None, None);
        let mut r = start(to.presets()[0].id, mark, &self.ground);
        r["seed"] = json!(was.seed);
        if to == Finish::Mould {
            r["spots"] = finish::spots_json(&mould::places(&self.ground.outlines, self.ground.bed, was.seed));
        }
        let mut p = Params::from_json(&r);
        for (ink, chosen) in p.inks.iter_mut().zip(&self.chosen) {
            if let Some(c) = chosen {
                *ink = c.clone();
            }
        }
        r["inks"] = p.to_json()["inks"].clone();
        r
    }

    /// The starting spots of a mould as they are drawn (inside the shapes).
    fn spots(&self, recipe: &Value) -> Vec<Spot> {
        mould::settle(&Params::from_json(recipe).spots.unwrap_or_default(), &self.ground.outlines)
    }

    /// The drawing worked by hand: Mould's starting spots (drag, double-click in a shape, Delete: [`Finishes::delete`]),
    /// Worn surface dragged about under the shapes. The changed recipe, while something moves.
    pub fn stage(&mut self, ui: &mut Ui, paper: Rect, recipe: &Value) -> Option<Value> {
        const REACH: f32 = 11.0;
        let finish = Finish::of(recipe).unwrap_or(Finish::Grown);
        self.on_screen.clear();
        if finish == Finish::Grown {
            return None;
        }
        let m = self.to_screen(paper);
        let back = m.inverse();
        let place = |p: Pos2| {
            let q = back * Point::new(f64::from(p.x), f64::from(p.y));
            (q.x, q.y)
        };
        let shown = |q: Pt| {
            let p = m * Point::new(q.0, q.1);
            Pos2::new(p.x as f32, p.y as f32)
        };
        let tenth = |v: f64| (v * 10.0).round() / 10.0;
        let resp = ui.interact(paper, ui.make_persistent_id("finish-stage"), Sense::click_and_drag());
        let pointer = resp.interact_pointer_pos();
        let painter = ui.painter_at(paper.expand(REACH));
        // Where the button went down: by the time a drag is one, the pointer has left it.
        let pressed = ui.input(|i| i.pointer.press_origin()).or(pointer);
        if finish == Finish::Worn {
            let mut out = None;
            let at = Params::from_json(recipe).slide;
            if resp.drag_started()
                && let Some(p) = pressed
            {
                self.drag = Some(Drag { spot: None, was: at, from: place(p) });
            }
            if let (Some(d), Some(p), true) = (self.drag, pointer, resp.dragged()) {
                let q = place(p);
                let far = |v: f64| tenth(v.clamp(-finish::FAR, finish::FAR));
                let to = (far(d.was.0 + q.0 - d.from.0), far(d.was.1 + q.1 - d.from.1));
                if to != at {
                    let mut r = recipe.clone();
                    r["slide"] = json!([to.0, to.1]);
                    out = Some(r);
                }
            }
            if resp.hovered() || resp.dragged() {
                ui.ctx().set_cursor_icon(if resp.dragged() { egui::CursorIcon::Grabbing } else { egui::CursorIcon::Grab });
            }
            // Its middle, which Turn turns it about.
            let c = shown(at);
            self.on_screen.push([c.x, c.y]);
            for (r, ink) in [(3.0, Color32::from_white_alpha(230)), (1.2, HANDLE)] {
                painter.line_segment([c - vec2(8.0, 0.0), c + vec2(8.0, 0.0)], Stroke::new(r, ink));
                painter.line_segment([c - vec2(0.0, 8.0), c + vec2(0.0, 8.0)], Stroke::new(r, ink));
            }
            if resp.drag_stopped() {
                self.drag = None;
            }
            out
        } else {
            let mut out = None;
            let mut spots = self.spots(recipe);
            let hit = |p: Pos2, spots: &[Spot]| spots.iter().enumerate().map(|(i, s)| (shown(s.at).distance(p), i)).filter(|(d, _)| *d <= REACH).min_by(|a, b| a.0.total_cmp(&b.0)).map(|(_, i)| i);
            if resp.double_clicked()
                && let Some(p) = pointer.filter(|p| hit(*p, &spots).is_none() && spots.len() < finish::MOST_SPOTS)
            {
                let q = place(p);
                let new = Spot { at: (tenth(q.0), tenth(q.1)), lag: 0.0, turn: (spots.len() as f64 * 2.4).rem_euclid(std::f64::consts::TAU) - std::f64::consts::PI };
                // Only in a shape: a place that would have to move is none.
                if mould::settle(&[new], &self.ground.outlines)[0] == new {
                    self.spot = Some(spots.len());
                    spots.push(new);
                    out = Some(());
                }
            } else if resp.drag_started() || resp.clicked() {
                let taken = pressed.and_then(|p| hit(p, &spots).map(|i| (i, p)));
                self.spot = taken.map(|t| t.0);
                self.drag = taken.filter(|_| resp.drag_started()).map(|(i, p)| Drag { spot: Some(i), was: spots[i].at, from: place(p) });
            }
            if let (Some(Drag { spot: Some(i), was, from }), Some(p), true) = (self.drag, pointer, resp.dragged())
                && i < spots.len()
            {
                let q = place(p);
                let moved = Spot { at: (tenth(was.0 + q.0 - from.0), tenth(was.1 + q.1 - from.1)), ..spots[i] };
                let moved = mould::settle(&[moved], &self.ground.outlines)[0];
                if moved != spots[i] {
                    spots[i] = moved;
                    out = Some(());
                }
            }
            if resp.hover_pos().and_then(|p| hit(p, &spots)).is_some() {
                ui.ctx().set_cursor_icon(if self.drag.is_some() { egui::CursorIcon::Grabbing } else { egui::CursorIcon::Grab });
            }
            for (i, s) in spots.iter().enumerate() {
                let c = shown(s.at);
                self.on_screen.push([c.x, c.y]);
                let on = self.spot == Some(i);
                painter.circle(c, 6.0, if on { HANDLE } else { Color32::from_white_alpha(235) }, Stroke::new(3.5, Color32::from_white_alpha(230)));
                painter.circle_stroke(c, 6.0, Stroke::new(1.6, HANDLE));
            }
            if resp.drag_stopped() {
                self.drag = None;
            }
            out.map(|()| {
                let mut r = recipe.clone();
                r["spots"] = finish::spots_json(&spots);
                r
            })
        }
    }

    /// Edit > Delete while a mould is open: the chosen spot goes. `None` leaves the key to the document; with no spot
    /// chosen a mould takes it all the same, since the shape layers are still selected behind the bench.
    pub fn delete(&mut self, recipe: &Value) -> Option<Value> {
        if Finish::of(recipe) != Some(Finish::Mould) {
            return None;
        }
        let mut spots = self.spots(recipe);
        let mut r = recipe.clone();
        if let Some(i) = self.spot.take().filter(|i| *i < spots.len()) {
            spots.remove(i);
            r["spots"] = finish::spots_json(&spots);
        }
        Some(r)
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
        json!({"shapes": self.shapes, "open": self.open, "sources": self.sources, "group": self.group, "hide": self.hide, "said": self.said, "handles": self.on_screen, "spot": self.spot, "portrait": self.ground.portrait})
    }
}

/// A direction's dial (the faster side, the surface's turn): a ring with a hand that points to it on the screen, and the angle as a number. Without
/// "How much" the side makes no difference, so the hand is dim.
fn angle_row(key: &'static str, label: &'static str, note: &'static str) -> Param {
    let draw = move |ui: &mut Ui, fields: &mut DialogFields, _: &mut craft::ui::patterns::form_dialogs::CustomContext| -> egui::Response {
        Row::new().fill_width().show(ui, |ui, _| {
            dial::lock_toggle(ui, key, &Label::from(label), &dial::lock_key(key), fields);
            let mut now = fields.number(key).unwrap_or(0.0);
            let acts = key != "angle" || fields.number("lean").unwrap_or(0.0) > 0.0;
            let (rect, resp) = ui.allocate_exact_size(vec2(26.0, 26.0), Sense::click_and_drag());
            if let Some(at) = resp.interact_pointer_pos().filter(|_| resp.dragged() || resp.clicked()) {
                let d = at - rect.center();
                if d.length() > 2.0 {
                    // Five degrees at a time; Shift turns freely.
                    let free = ui.input(|i| i.modifiers.shift);
                    let a = f64::from(d.y.atan2(d.x)).to_degrees().rem_euclid(360.0);
                    now = if free { a.round() } else { (a / 5.0).round() * 5.0 } % 360.0;
                    fields.set(key, FieldValue::Number(now));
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
            ui.ctx().data_mut(|d| d.insert_temp(egui::Id::unique("finish-dial-at"), (key, rect)));
            let typed = NumberField::new(label, Bind::given(Some(now))).range(0.0..=360.0).step(1.0).snap_typed(true).id_salt(("finish-angle", key)).show(ui);
            if let Some(v) = typed.edit.value().cloned().flatten().filter(|v| (v - now).abs() > 1e-9) {
                fields.set(key, FieldValue::Number(v % 360.0));
            }
        }).output
    };
    Param::custom(key, Label::from(label), draw).companions(std::iter::once(dial::lock_key(key))).tooltip(Label::from(note))
}

/// Which direction's dial was drawn, and where (`ui.inspect`'s `workbench.controls`).
pub fn dial_at(ctx: &egui::Context) -> Option<(&'static str, Rect)> {
    ctx.data(|d| d.get_temp::<(&'static str, Rect)>(egui::Id::unique("finish-dial-at")))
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

    #[test]
    fn every_finish_reads_its_rows_back_in_both_views() {
        for portrait in [false, true] {
            let (mut f, first) = Finishes::on(square(20.0, 60.0), (300.0, 218.0), portrait, 0);
            for finish in Finish::ALL {
                for preset in finish.presets() {
                    let recipe = start(preset.id, 0.5, &f.ground);
                    let (rows, fields) = f.rows(&recipe);
                    assert_eq!(rows.len(), finish.dials().len() + preset.inks.len());
                    assert_eq!(f.read(&recipe, &fields), recipe, "{}", preset.id);
                    assert!(!draw(&recipe, &f.ground).unwrap().strokes.is_empty());
                }
                assert_eq!(f.change(&first, finish, 0.5)["finish"], finish.id());
            }
        }
    }

    #[test]
    fn another_finish_keeps_the_seed_and_the_pens_chosen_by_hand() {
        let (mut f, mut recipe) = Finishes::on(square(20.0, 60.0), (300.0, 218.0), false, 0);
        f.pens = vec![json!({"id": "fine", "name": "Fine", "color": "#205ea6", "line_diameter_mm": 0.3})];
        recipe["seed"] = json!(77);
        let (_, mut fields) = f.rows(&recipe);
        fields.set("ink:3", FieldValue::Text("fine".into()));
        recipe = f.read(&recipe, &fields);
        let damp = f.change(&recipe, Finish::Mould, 0.5);
        assert_eq!((damp["seed"].as_i64(), damp["inks"][3]["pen_id"].as_str(), damp["inks"][0]["color"].as_str()), (Some(77), Some("fine"), Some("#E2DDC6")));
        // The seed also threw the spots, so Surprise may throw them again.
        let thrown = f.surprise(&damp, &|_| false, &mut || 0.5);
        assert_ne!(thrown["spots"], damp["spots"]);
        let mut by_hand = damp.clone();
        by_hand["spots"] = json!([[40.0, 40.0, 0.0, 0.0]]);
        assert_eq!(f.surprise(&by_hand, &|_| false, &mut || 0.5)["spots"], by_hand["spots"]);
        // A finish of three inks has no row for the fourth; the next one gets the pen back.
        let drop = json!({"finish": "mould", "preset": "drop", "seed": 77, "mark": 0.5});
        let worn = f.change(&drop, Finish::Worn, 0.5);
        assert_eq!(worn["inks"][3]["pen_id"], "fine");
        assert_eq!(f.change(&worn, Finish::Grown, 0.5)["inks"][3]["width"], 0.3);
    }

    #[test]
    fn delete_takes_the_chosen_spot_and_never_reaches_the_layers_from_a_mould() {
        let (mut f, grown) = Finishes::on(square(20.0, 60.0), (300.0, 218.0), false, 0);
        assert_eq!(f.delete(&grown), None);
        let damp = f.change(&grown, Finish::Mould, 0.5);
        assert_eq!(f.delete(&damp), Some(damp.clone()));
        f.spot = Some(0);
        assert_eq!(f.delete(&damp).unwrap()["spots"], json!([]));
        assert_eq!(f.spot, None);
    }

    #[test]
    fn a_scrape_starts_through_the_largest_shape() {
        let sq = |x: f64, s: f64| vec![(x, 20.0), (x + s, 20.0), (x + s, 20.0 + s), (x, 20.0 + s), (x, 20.0)];
        let two = [sq(200.0, 20.0), sq(20.0, 100.0), sq(-900.0, 500.0)];
        assert_eq!(largest(&two, (300.0, 218.0)), (70.0, 70.0));
        let ground = Ground { outlines: two.to_vec(), bed: (300.0, 218.0), ..Ground::default() };
        assert_eq!(start("pelt", 0.5, &ground)["slide"], json!([70.0, 70.0]));
    }
}
