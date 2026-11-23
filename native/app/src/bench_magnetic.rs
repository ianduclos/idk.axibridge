//! The Magnetic field bench's instrument: the magnets on the sheet, placed and edited there, and four stored corner
//! arrangements blended by an X and a Y slider. Behaviour reference: `static/js/magnetic_bench.js` and
//! `magnetic_arrangement.js` (fit, interpolated: ported here line for line). The field's other params are the generic
//! bench's rows; the drawing goes through `bench_engine::generate` like every other.
//!
//! On the sheet: a press on a magnet selects it, a drag moves it (the current try changes in place, the drawing follows
//! as it is made), a press on empty paper clears the selection. Moving a magnet by hand leaves the blend (`mix_active`
//! off), as the web bench does. While corners are stored the magnets' count and kinds are fixed (Clear presets to
//! change them).

use crate::bench::engine::BED;
use craft::ui::buttons::Button;
use craft::ui::contract::{Bind, Props as _, Show as _};
use craft::ui::display::{Shade, Text};
use craft::ui::patterns::form_dialogs::{DialogFields, FieldValue, Param, ParamKind, ParamRows};
use craft::ui::runtime::env::Label;
use craft::ui::value_drag::SliderScale;
use egui::{Color32, Pos2, Rect, Stroke};
use serde_json::{Value, json};

const CORNERS: [&str; 4] = ["A · top left", "B · top right", "C · bottom left", "D · bottom right"];
const ACCENT: Color32 = Color32::from_rgb(0x37, 0x8e, 0xf0);

#[derive(Default)]
pub struct Magnetic {
    /// The magnet selected on the sheet, by index.
    pub selected: Option<usize>,
    /// A drag in progress: the magnet and where the press landed relative to its centre (mm).
    drag: Option<(usize, [f64; 2])>,
    /// Each magnet's centre on screen as last drawn (points), for `ui.inspect`.
    pub on_screen: Vec<[f32; 2]>,
    /// Scatter's own settings (the web bench's count and type; not part of the recipe): 0 is the default 4.
    scatter_count: i64,
    scatter_type: String,
}

/// `magnetic_arrangement.js` `scattered(p, count, type)`, line for line: `count` magnets at random over the frame from
/// the field's seed (a linear congruential stream, so the same settings and seed repeat the distribution), locked
/// magnets kept as they are; with presets stored, each magnet keeps its kind, polarity and canonical size.
pub fn scattered(p: &Value, count: usize, kind: &str) -> Vec<Value> {
    let mut state = (p.get("seed").and_then(Value::as_f64).unwrap_or(0.0) as i64 as u64 & 0xFFFF_FFFF) as u32;
    let mut random = || {
        state = state.wrapping_mul(1_664_525).wrapping_add(1_013_904_223);
        state as f64 / 4_294_967_296.0
    };
    let fixed = has_presets(p);
    let (w, h) = frame(p);
    let previous = magnets(p);
    let n = if fixed { previous.len() } else { count };
    let (lo, hi) = (f(p, "scatter_strength_min"), f(p, "scatter_strength_max"));
    (0..n)
        .map(|i| {
            let (x, y, rotation) = (w * random(), h * random(), random() * 360.0 - 180.0);
            let flipped = random() > 0.5;
            let strength = lo + random() * (hi - lo);
            let before = previous.get(i);
            if before.and_then(|m| m.get("locked")).and_then(Value::as_bool) == Some(true) {
                return before.cloned().expect("a locked magnet");
            }
            let k = match kind {
                "bars" => "bar",
                "poles" => if i % 2 == 1 { "south" } else { "north" },
                _ => ["bar", "north", "south"][i % 3],
            };
            let mut m = if fixed {
                let mut m = before.cloned().unwrap_or_else(|| json!({}));
                m["x"] = json!(x);
                m["y"] = json!(y);
                m["rotation"] = json!(rotation);
                m["strength"] = json!(strength);
                with_preset_size(&m, p, i)
            } else {
                json!({"kind": k, "x": x, "y": y, "rotation": rotation, "strength": strength, "flipped": flipped,
                       "length": 48f64.min(w * 0.3), "thickness": 12.0, "locked": false})
            };
            fit(&mut m, p);
            m
        })
        .collect()
}

fn clamp(v: f64, lo: f64, hi: f64) -> f64 {
    v.max(lo).min(hi)
}

fn wrap(a: f64) -> f64 {
    ((a + 180.0) % 360.0 + 360.0) % 360.0 - 180.0
}

fn near(a: f64, reference: f64) -> f64 {
    reference + wrap(a - reference)
}

fn f(m: &Value, k: &str) -> f64 {
    m.get(k).and_then(Value::as_f64).unwrap_or(0.0)
}

/// The frame's size (the field's `width` and `height`).
fn frame(p: &Value) -> (f64, f64) {
    (p.get("width").and_then(Value::as_f64).unwrap_or(240.0), p.get("height").and_then(Value::as_f64).unwrap_or(170.0))
}

/// `magnetic_arrangement.js` `fit`: a magnet's body inside the frame (a bar shrinks to fit, then its centre is held in).
pub fn fit(m: &mut Value, p: &Value) {
    let (w, h) = frame(p);
    if m.get("kind").and_then(Value::as_str).unwrap_or("bar") == "bar" {
        let a = f(m, "rotation").to_radians();
        let extent = |m: &Value| {
            let (l, t) = (f(m, "length"), f(m, "thickness"));
            ((a.cos().abs() * l + a.sin().abs() * t) / 2.0, (a.sin().abs() * l + a.cos().abs() * t) / 2.0)
        };
        let (ex, ey) = extent(m);
        let scale = 1f64.min((w - 1.0) / (2.0 * ex)).min((h - 1.0) / (2.0 * ey));
        m["length"] = json!(8f64.max(f(m, "length") * scale));
        m["thickness"] = json!(4f64.max(f(m, "thickness") * scale));
        let (ex, ey) = extent(m);
        m["x"] = json!(clamp(f(m, "x"), ex + 0.05, w - ex - 0.05));
        m["y"] = json!(clamp(f(m, "y"), ey + 0.05, h - ey - 0.05));
    } else {
        m["x"] = json!(clamp(f(m, "x"), 4.05, w - 4.05));
        m["y"] = json!(clamp(f(m, "y"), 4.05, h - 4.05));
    }
}

fn presets(p: &Value) -> Vec<Option<Vec<Value>>> {
    let mut out: Vec<Option<Vec<Value>>> = p.get("presets").and_then(Value::as_array).map(|a| a.iter().map(|c| c.as_array().cloned()).collect()).unwrap_or_default();
    out.resize(4, None);
    out
}

pub fn has_presets(p: &Value) -> bool {
    presets(p).iter().any(Option::is_some)
}

pub fn complete(p: &Value) -> bool {
    presets(p).iter().all(Option::is_some)
}

/// `withPresetSize`: the magnet with its canonical body size.
fn with_preset_size(m: &Value, p: &Value, i: usize) -> Value {
    let size = p.get("preset_sizes").and_then(|s| s.get(i)).cloned().or_else(|| presets(p).into_iter().flatten().next().and_then(|c| c.get(i).cloned()));
    let mut m = m.clone();
    if let Some(s) = size {
        m["length"] = s.get("length").cloned().unwrap_or(json!(48.0));
        m["thickness"] = s.get("thickness").cloned().unwrap_or(json!(12.0));
    }
    m
}

fn magnets(p: &Value) -> Vec<Value> {
    p.get("magnets").and_then(Value::as_array).cloned().unwrap_or_default()
}

/// `interpolated(p, x, y)`: the four corners blended (position and strength bilinearly, the angle unwrapped once
/// for the whole square), each body fitted.
pub fn interpolated(p: &Value, x: f64, y: f64) -> Vec<Value> {
    let weights = [(1.0 - x) * (1.0 - y), x * (1.0 - y), (1.0 - x) * y, x * y];
    let cs = presets(p);
    let Some(cs) = cs.into_iter().collect::<Option<Vec<Vec<Value>>>>() else { return magnets(p) };
    magnets(p)
        .iter()
        .enumerate()
        .map(|(i, current)| {
            let corners: Vec<Value> = cs.iter().map(|c| c.get(i).cloned().unwrap_or(Value::Null)).collect();
            let locked = current.get("locked").and_then(Value::as_bool).unwrap_or(false);
            if let Some(exact) = weights.iter().position(|w| *w == 1.0) {
                let mut m = corners[exact].clone();
                m["locked"] = json!(locked);
                let mut m = with_preset_size(&m, p, i);
                fit(&mut m, p);
                return m;
            }
            let mut first = corners[0].clone();
            first["locked"] = json!(locked);
            let mut r = with_preset_size(&first, p, i);
            for field in ["x", "y", "strength"] {
                r[field] = json!(corners.iter().zip(weights).map(|(m, w)| w * f(m, field)).sum::<f64>());
            }
            let a = f(&corners[0], "rotation");
            let b = near(f(&corners[1], "rotation"), a);
            let c = near(f(&corners[2], "rotation"), a);
            let d = near(f(&corners[3], "rotation"), (b + c) / 2.0);
            r["rotation"] = json!(wrap(weights[0] * a + weights[1] * b + weights[2] * c + weights[3] * d));
            r["strength"] = json!(clamp(f(&r, "strength"), 0.1, 3.0));
            r["length"] = json!(clamp(f(&r, "length"), 8.0, 80.0));
            r["thickness"] = json!(clamp(f(&r, "thickness"), 4.0, 24.0));
            fit(&mut r, p);
            r
        })
        .collect()
}

/// Where the frame sits on the bed (its placement: fitted and centred, as a kept layer opens).
fn placement(p: &Value) -> (f64, f64, f64) {
    let (w, h) = frame(p);
    let s = (BED.0 / w).min(BED.1 / h).min(1.0);
    (s, (BED.0 - s * w) / 2.0, (BED.1 - s * h) / 2.0)
}

/// A magnet's outline in frame millimetres: a bar's four corners, or a pole's circle as 16 points.
fn outline(m: &Value) -> Vec<[f64; 2]> {
    let (x, y) = (f(m, "x"), f(m, "y"));
    if m.get("kind").and_then(Value::as_str).unwrap_or("bar") == "bar" {
        let a = f(m, "rotation").to_radians();
        let (hl, ht) = (f(m, "length") / 2.0, f(m, "thickness") / 2.0);
        let (c, s) = (a.cos(), a.sin());
        [(-hl, -ht), (hl, -ht), (hl, ht), (-hl, ht), (-hl, -ht)].iter().map(|(u, v)| [x + u * c - v * s, y + u * s + v * c]).collect()
    } else {
        (0..=16).map(|i| {
            let t = i as f64 / 16.0 * std::f64::consts::TAU;
            [x + 4.0 * t.cos(), y + 4.0 * t.sin()]
        })
        .collect()
    }
}

/// Whether frame point `q` is on magnet `m` (its body, or within 5 mm of a pole).
fn hits(m: &Value, q: [f64; 2]) -> bool {
    let (dx, dy) = (q[0] - f(m, "x"), q[1] - f(m, "y"));
    if m.get("kind").and_then(Value::as_str).unwrap_or("bar") == "bar" {
        let a = f(m, "rotation").to_radians();
        let (u, v) = (dx * a.cos() + dy * a.sin(), -dx * a.sin() + dy * a.cos());
        u.abs() <= f(m, "length") / 2.0 + 1.5 && v.abs() <= f(m, "thickness") / 2.0 + 1.5
    } else {
        dx.hypot(dy) <= 5.0
    }
}

fn round2(v: f64) -> f64 {
    (v * 100.0).round() / 100.0
}

impl Magnetic {
    /// The Scatter section: how many magnets of which kinds, Scatter (from the field's seed), Reshuffle (the next
    /// seed), Clear. Locked magnets stay; with corners stored the count and kinds are fixed (`scattered`).
    fn scatter(&mut self, ui: &mut egui::Ui, recipe: &Value) -> Option<Value> {
        let fixed = has_presets(recipe);
        let ms = magnets(recipe);
        if self.scatter_count == 0 {
            self.scatter_count = 4;
        }
        if self.scatter_type.is_empty() {
            self.scatter_type = "bars".into();
        }
        Text::new("Scatter magnets").shade(Shade::Muted).show(ui);
        let types = vec![("bars".to_owned(), Label::from("Bars")), ("poles".to_owned(), Label::from("Poles")), ("both".to_owned(), Label::from("Both"))];
        let rows = [
            Param::new("count", Label::from("Count"), ParamKind::int(Some(1), Some(16), self.scatter_count)),
            Param::new("type", Label::from("Type"), ParamKind::choice(types, None)),
        ];
        let mut fields = DialogFields::new();
        fields.set("count", FieldValue::Int(self.scatter_count));
        fields.set("type", FieldValue::Text(self.scatter_type.clone()));
        if !fixed && ParamRows::new(Label::from("Scatter"), &rows, Bind::bound(&mut fields)).show(ui).changed {
            if let Some(FieldValue::Int(n)) = fields.get("count") {
                self.scatter_count = (*n).clamp(1, 16);
            }
            if let Some(FieldValue::Text(t)) = fields.get("type") {
                self.scatter_type = t.clone();
            }
        }
        let mut out = None;
        ui.horizontal(|ui| {
            for (label, reshuffle) in [("Scatter", false), ("Reshuffle", true)] {
                if Button::new(label).id_salt(("bench-mag-scatter", reshuffle)).show(ui).clicked() {
                    let mut r = recipe.clone();
                    if reshuffle {
                        r["seed"] = json!((f(recipe, "seed") as i64 + 1) % 2_147_483_648);
                    }
                    let last_locked = ms.iter().rposition(|m| m.get("locked").and_then(Value::as_bool) == Some(true)).map_or(0, |i| i + 1);
                    self.scatter_count = self.scatter_count.max(last_locked as i64);
                    r["magnets"] = Value::Array(scattered(&r, self.scatter_count as usize, &self.scatter_type));
                    r["mix_active"] = json!(false);
                    self.selected = Some(0);
                    out = Some(r);
                }
            }
            if Button::new("Clear").id_salt("bench-mag-clear").enabled(!fixed).show(ui).clicked() {
                let mut r = recipe.clone();
                r["magnets"] = json!([]);
                self.selected = None;
                out = Some(r);
            }
        });
        Text::new("Scatter keeps locked magnets; with corners stored it also keeps each magnet's type and polarity. The same settings and seed repeat the distribution.").shade(Shade::Faint).show(ui);
        out
    }

    /// The magnets on the sheet and their handling. `paper` is the bed on screen. Returns the recipe a drag changed,
    /// and whether a magnet is being dragged.
    pub fn stage(&mut self, ui: &mut egui::Ui, paper: Rect, recipe: &Value) -> Option<Value> {
        let (s, dx, dy) = placement(recipe);
        let k = paper.width() as f64 / BED.0;
        let to_screen = |q: [f64; 2]| Pos2::new(paper.min.x + ((dx + s * q[0]) * k) as f32, paper.min.y + ((dy + s * q[1]) * k) as f32);
        let to_frame = |p: Pos2| [((p.x - paper.min.x) as f64 / k - dx) / s, ((p.y - paper.min.y) as f64 / k - dy) / s];
        let painter = ui.painter_at(paper);
        let (w, h) = frame(recipe);
        painter.rect_stroke(Rect::from_two_pos(to_screen([0.0, 0.0]), to_screen([w, h])), 0.0, Stroke::new(1.0, Color32::from_gray(200)), egui::StrokeKind::Inside);
        let ms = magnets(recipe);
        self.on_screen = ms.iter().map(|m| {
            let c = to_screen([f(m, "x"), f(m, "y")]);
            [c.x, c.y]
        }).collect();
        for (i, m) in ms.iter().enumerate() {
            let pts: Vec<Pos2> = outline(m).into_iter().map(to_screen).collect();
            let on = self.selected == Some(i);
            let stroke = Stroke::new(if on { 2.0 } else { 1.0 }, if on { ACCENT } else { ACCENT.gamma_multiply(0.6) });
            painter.add(egui::Shape::line(pts, stroke));
            let c = to_screen([f(m, "x"), f(m, "y")]);
            let mark = match (m.get("kind").and_then(Value::as_str).unwrap_or("bar"), m.get("flipped").and_then(Value::as_bool).unwrap_or(false)) {
                ("north", _) => "N",
                ("south", _) => "S",
                (_, false) => "N→",
                (_, true) => "←N",
            };
            painter.text(c, egui::Align2::CENTER_CENTER, mark, egui::FontId::proportional(10.0), stroke.color);
        }
        let resp = ui.interact(paper, ui.make_persistent_id("bench-magnets"), egui::Sense::click_and_drag());
        let mut out = None;
        if resp.drag_started() || resp.clicked() {
            if let Some(pos) = resp.interact_pointer_pos() {
                let q = to_frame(pos);
                let hit = ms.iter().enumerate().rev().find(|(_, m)| hits(m, q)).map(|(i, _)| i);
                self.selected = hit;
                self.drag = hit.filter(|_| resp.drag_started()).map(|i| (i, [q[0] - f(&ms[i], "x"), q[1] - f(&ms[i], "y")]));
            }
        }
        if let (Some((i, off)), Some(pos)) = (self.drag, resp.interact_pointer_pos())
            && resp.dragged()
        {
            let q = to_frame(pos);
            let mut r = recipe.clone();
            if let Some(m) = r.get_mut("magnets").and_then(|a| a.get_mut(i)) {
                m["x"] = json!(round2(q[0] - off[0]));
                m["y"] = json!(round2(q[1] - off[1]));
                fit(m, recipe);
            }
            r["mix_active"] = json!(false);
            if r != *recipe {
                out = Some(r);
            }
        }
        if resp.drag_stopped() {
            self.drag = None;
        }
        out
    }

    /// The column's Magnets section: the selected magnet's fields, Add and Delete, the four corners and the blend.
    pub fn column(&mut self, ui: &mut egui::Ui, recipe: &Value) -> Option<Value> {
        let ms = magnets(recipe);
        let fixed = has_presets(recipe);
        let mut out: Option<Value> = None;
        Text::new(format!("Magnets ({}) · drag them on the sheet", ms.len())).shade(Shade::Muted).show(ui);
        ui.horizontal(|ui| {
            for (label, kind) in [("Add bar", "bar"), ("Add north", "north"), ("Add south", "south")] {
                if Button::new(label).id_salt(("bench-mag-add", kind)).enabled(!fixed && ms.len() < 16).show(ui).clicked() {
                    let (w, h) = frame(recipe);
                    let mut m = json!({"kind": kind, "x": round2(w / 2.0), "y": round2(h / 2.0), "rotation": 0.0, "length": 48.0, "thickness": 12.0,
                                       "strength": 1.0, "flipped": false, "locked": false});
                    fit(&mut m, recipe);
                    let mut r = recipe.clone();
                    r["magnets"].as_array_mut().map(|a| a.push(m));
                    self.selected = Some(ms.len());
                    out = Some(r);
                }
            }
        });
        if let Some(i) = self.selected.filter(|i| *i < ms.len()) {
            let m = &ms[i];
            let kinds = ["bar", "north", "south"].iter().map(|k| ((*k).to_owned(), Label::from(*k))).collect();
            let rows = vec![
                Param::new("kind", Label::from("Kind"), ParamKind::choice(kinds, None)),
                Param::new("rotation", Label::from("Rotation (°)"), ParamKind::range(-180.0, 180.0, f(m, "rotation"), SliderScale::Linear)).decimals(0),
                Param::new("length", Label::from("Length (mm)"), ParamKind::range(8.0, 80.0, f(m, "length"), SliderScale::Linear)).decimals(1),
                Param::new("thickness", Label::from("Thickness (mm)"), ParamKind::range(4.0, 24.0, f(m, "thickness"), SliderScale::Linear)).decimals(1),
                Param::new("strength", Label::from("Strength"), ParamKind::range(0.1, 3.0, f(m, "strength"), SliderScale::Linear)).decimals(2),
                Param::new("flipped", Label::from("Flipped"), ParamKind::bool(false)),
                Param::new("locked", Label::from("Locked (Scatter keeps it)"), ParamKind::bool(false)),
            ];
            let mut fields = DialogFields::new();
            fields.set("kind", FieldValue::Text(m.get("kind").and_then(Value::as_str).unwrap_or("bar").to_owned()));
            for k in ["rotation", "length", "thickness", "strength"] {
                fields.set(k, FieldValue::Number(f(m, k)));
            }
            for k in ["flipped", "locked"] {
                fields.set(k, FieldValue::Bool(m.get(k).and_then(Value::as_bool).unwrap_or(false)));
            }
            Text::new(format!("Magnet {} selected", i + 1)).shade(Shade::Faint).show(ui);
            if ParamRows::new(Label::from("Magnet"), &rows, Bind::bound(&mut fields)).sliders(craft::ui::form::SliderFieldLayout::Stacked).show(ui).changed {
                let mut n = m.clone();
                if let Some(FieldValue::Text(k)) = fields.get("kind").filter(|_| !fixed) {
                    n["kind"] = json!(k);
                }
                for k in ["rotation", "length", "thickness", "strength"] {
                    if let Some(FieldValue::Number(v)) = fields.get(k) {
                        n[k] = json!(round2(*v));
                    }
                }
                for k in ["flipped", "locked"] {
                    if let Some(FieldValue::Bool(v)) = fields.get(k) {
                        n[k] = json!(v);
                    }
                }
                fit(&mut n, recipe);
                let mut r = recipe.clone();
                r["magnets"][i] = n;
                r["mix_active"] = json!(false);
                out = Some(r);
            }
            if Button::new("Delete magnet").id_salt("bench-mag-delete").enabled(!fixed && ms.len() > 1).show(ui).clicked() {
                let mut r = recipe.clone();
                r["magnets"].as_array_mut().map(|a| a.remove(i));
                self.selected = None;
                out = Some(r);
            }
        } else {
            Text::new("Click a magnet on the sheet to edit it.").shade(Shade::Faint).show(ui);
        }
        ui.add_space(8.0);
        Text::new("Four corners").shade(Shade::Muted).show(ui);
        let ps = presets(recipe);
        for (i, label) in CORNERS.iter().enumerate() {
            ui.horizontal(|ui| {
                ui.label(*label);
                if Button::new(if ps[i].is_some() { "Replace" } else { "Store" }).id_salt(("bench-mag-store", i)).show(ui).clicked() {
                    let mut r = recipe.clone();
                    if !has_presets(recipe) {
                        r["preset_sizes"] = json!(ms.iter().map(|m| json!({"length": f(m, "length"), "thickness": f(m, "thickness")})).collect::<Vec<_>>());
                    }
                    let mut all: Vec<Value> = ps.iter().map(|c| c.clone().map_or(Value::Null, Value::Array)).collect();
                    all[i] = Value::Array(ms.clone());
                    r["presets"] = Value::Array(all);
                    r["mix_active"] = json!(false);
                    out = Some(r);
                }
                if Button::new("Recall").id_salt(("bench-mag-recall", i)).enabled(ps[i].is_some()).show(ui).clicked()
                    && let Some(c) = &ps[i]
                {
                    let mut r = recipe.clone();
                    let recalled: Vec<Value> = c
                        .iter()
                        .enumerate()
                        .map(|(j, m)| {
                            let mut m = m.clone();
                            m["locked"] = json!(ms.get(j).and_then(|x| x.get("locked")).and_then(Value::as_bool).unwrap_or(false));
                            let mut m = with_preset_size(&m, recipe, j);
                            fit(&mut m, recipe);
                            m
                        })
                        .collect();
                    r["magnets"] = Value::Array(recalled);
                    r["mix_x"] = json!((i % 2) as f64);
                    r["mix_y"] = json!((i / 2) as f64);
                    r["mix_active"] = json!(complete(recipe));
                    out = Some(r);
                }
            });
        }
        ui.add_space(8.0);
        if let Some(r) = self.scatter(ui, recipe) {
            out = Some(r);
        }
        let stored = ps.iter().filter(|c| c.is_some()).count();
        if complete(recipe) {
            let rows = vec![
                Param::new("mix_x", Label::from("Mix X (A·C to B·D)"), ParamKind::range(0.0, 1.0, f(recipe, "mix_x"), SliderScale::Linear)).decimals(2),
                Param::new("mix_y", Label::from("Mix Y (A·B to C·D)"), ParamKind::range(0.0, 1.0, f(recipe, "mix_y"), SliderScale::Linear)).decimals(2),
            ];
            let mut fields = DialogFields::new();
            fields.set("mix_x", FieldValue::Number(f(recipe, "mix_x")));
            fields.set("mix_y", FieldValue::Number(f(recipe, "mix_y")));
            if ParamRows::new(Label::from("Blend"), &rows, Bind::bound(&mut fields)).sliders(craft::ui::form::SliderFieldLayout::Stacked).show(ui).changed {
                let mut r = recipe.clone();
                for k in ["mix_x", "mix_y"] {
                    if let Some(FieldValue::Number(v)) = fields.get(k) {
                        r[k] = json!(round2(clamp(*v, 0.0, 1.0)));
                    }
                }
                let (x, y) = (f(&r, "mix_x"), f(&r, "mix_y"));
                r["magnets"] = Value::Array(interpolated(&r, x, y));
                r["mix_active"] = json!(true);
                out = Some(r);
            }
            Text::new(if recipe.get("mix_active").and_then(Value::as_bool) == Some(true) { "Blended arrangement" } else { "Manual arrangement · move either slider to blend" }).shade(Shade::Faint).show(ui);
        } else {
            Text::new(format!("{stored}/4 corners stored · store all four to blend")).shade(Shade::Faint).show(ui);
        }
        if Button::new("Clear presets").id_salt("bench-mag-clear").enabled(stored > 0).show(ui).clicked() {
            let mut r = recipe.clone();
            r["presets"] = json!([null, null, null, null]);
            r["preset_sizes"] = Value::Null;
            r["mix_active"] = json!(false);
            out = Some(r);
        }
        out
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn scatter_repeats_from_its_seed_and_keeps_locked_magnets() {
        let mut locked = json!({"kind": "north", "x": 10.0, "y": 10.0, "rotation": 0.0, "length": 48.0, "thickness": 12.0, "strength": 1.0, "flipped": false, "locked": true});
        fit(&mut locked, &json!({}));
        let p = json!({"seed": 7, "width": 240.0, "height": 170.0, "scatter_strength_min": 0.5, "scatter_strength_max": 2.0, "magnets": [locked.clone()]});
        let a = scattered(&p, 5, "both");
        assert_eq!(a, scattered(&p, 5, "both"), "the same seed repeats the distribution");
        assert_eq!(a.len(), 5);
        assert_eq!(a[0], locked, "a locked magnet stays");
        assert_eq!(a.iter().map(|m| m["kind"].as_str().unwrap()).collect::<Vec<_>>()[1..], ["north", "south", "bar", "north"]);
        for m in &a[1..] {
            let s = m["strength"].as_f64().unwrap();
            assert!((0.5..=2.0).contains(&s) && m["x"].as_f64().unwrap() <= 240.0);
        }
        let mut q = p.clone();
        q["seed"] = json!(8);
        assert_ne!(scattered(&q, 5, "both")[1], a[1], "another seed, another distribution");
    }

    fn bar(x: f64, y: f64, rot: f64) -> Value {
        json!({"kind": "bar", "x": x, "y": y, "rotation": rot, "length": 48.0, "thickness": 12.0, "strength": 1.0, "flipped": false, "locked": false})
    }

    #[test]
    fn corners_blend_like_the_web_bench() {
        let corners = [vec![bar(60.0, 60.0, 170.0)], vec![bar(180.0, 60.0, -170.0)], vec![bar(60.0, 120.0, 0.0)], vec![bar(180.0, 120.0, 10.0)]];
        let p = json!({"width": 240.0, "height": 170.0, "magnets": [bar(1.0, 1.0, 0.0)], "presets": corners, "preset_sizes": null});
        let a = interpolated(&p, 0.0, 0.0);
        assert_eq!(f(&a[0], "x"), 60.0);
        let mid = interpolated(&p, 0.5, 0.0);
        assert!((f(&mid[0], "x") - 120.0).abs() < 1e-9);
        // 170 and -170 meet across 180, not through 0
        assert!(f(&mid[0], "rotation").abs() > 179.0);
        // a bar too long for a small frame shrinks and stays inside
        let mut m = bar(5.0, 5.0, 0.0);
        fit(&mut m, &json!({"width": 30.0, "height": 30.0}));
        assert!(f(&m, "length") <= 29.0 && f(&m, "x") - f(&m, "length") / 2.0 > 0.0);
    }
}
