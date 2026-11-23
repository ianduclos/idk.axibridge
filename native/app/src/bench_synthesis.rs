//! The Synthesis bench's instrument (docs/SYNTHESIS.md): the score is the generator's param, a layer of the score
//! is a sealed part. Start from the gallery (a writer composes, a study opens as one sealed layer); one row per score
//! layer with its lock, its hand and its pen; editing a hand ripples as the bench's Ripple setting says (all: every
//! layer follows; direct: only the edited layer and its direct listeners move; none: only the edited layer moves);
//! Recompose asks the writer for a new structure around the locked layers; Measure turns the score's devices on and
//! off; Keep as group keeps one layer per score layer, and Replace group swaps a kept group's members in place.
//!
//! The score operations are Python's (`/api/synthesis/*` through the door's `synthesis` command). Each runs on a
//! thread of its own and shows in the bench's badge with its seconds and Cancel, as a drawing does. The drawing itself
//! goes through `bench_engine::generate("synthesis", ...)`.

use axibridge_document::door;
use craft::ui::contract::{Bind, Props as _, Show as _, ShowContainer as _};
use craft::ui::display::{Shade, Text};
use craft::ui::patterns::form_dialogs::{DialogFields, FieldValue, Param, ParamKind, ParamRows};
use craft::ui::runtime::env::Label;
use serde_json::{Value, json};
use std::sync::mpsc::{Receiver, channel};
use std::thread::ThreadId;
use std::time::Instant;

pub const RIPPLES: [(&str, &str); 3] = [("all", "Follow: every layer moves"), ("direct", "Direct listeners only"), ("none", "Only the edited layer")];

/// What a finished score operation does with its answer.
#[derive(Clone, Debug)]
pub enum Then {
    /// The answer's score is a new try (Start, Recompose).
    Jump,
    /// The answer's score replaces the current try's (a lock, an unlock).
    Edit,
    /// A hold before an edit: the edit is laid on the held score (layer id, field, value).
    Hold(String, String, Value),
    /// The catalogue arrived.
    Catalogue,
}

/// A score operation in flight.
pub struct Task {
    pub label: String,
    pub since: Instant,
    pub thread: ThreadId,
    then: Then,
    rx: Receiver<Result<Value, String>>,
}

/// What the column asked for this pass.
pub enum Asked {
    Nothing,
    /// The score changed in place.
    Edited(Value),
    /// A new try.
    Jump(Value),
}

pub struct Synthesis {
    pub catalogue: Option<Value>,
    pub task: Option<Task>,
    pub ripple: String,
    gallery: String,
    fields: DialogFields,
    rows: Vec<(String, Vec<Param>)>,
    top: Vec<Param>,
    top_fields: DialogFields,
    pub error: Option<String>,
    /// The kept group this bench was opened from (Replace group swaps it).
    pub group: Option<String>,
    pub measure_open: bool,
}

/// A score operation on a thread of its own (the door serialises it with the drawings).
fn spawn(ctx: &egui::Context, op: &'static str, body: Value) -> (Receiver<Result<Value, String>>, ThreadId) {
    let (tx, rx) = channel();
    let ctx = ctx.clone();
    let handle = std::thread::Builder::new()
        .name(format!("axibridge-synthesis-{op}"))
        .spawn(move || {
            let _ = tx.send(door::synthesis(op, &body));
            ctx.request_repaint();
            ctx.send_viewport_cmd(egui::ViewportCommand::RequestPaintWhileHidden);
        })
        .expect("synthesis thread");
    let id = handle.thread().id();
    (rx, id)
}

fn score_of(recipe: &Value) -> &Value {
    recipe.get("score").unwrap_or(&Value::Null)
}

/// The body every score operation takes besides its own fields: a resumed layer's library and pins.
fn lib(recipe: &Value) -> serde_json::Map<String, Value> {
    let mut m = serde_json::Map::new();
    if let Some(l) = recipe.get("library").filter(|v| v.is_string()) {
        m.insert("library".into(), l.clone());
    }
    if let Some(p) = recipe.get("pins").filter(|v| v.as_array().is_some_and(|a| !a.is_empty())) {
        m.insert("pins".into(), p.clone());
    }
    m
}

impl Synthesis {
    pub fn new(group: Option<String>) -> Synthesis {
        door::start();
        Synthesis {
            catalogue: None,
            task: None,
            ripple: "all".into(),
            gallery: String::new(),
            fields: DialogFields::new(),
            rows: Vec::new(),
            top: Vec::new(),
            top_fields: DialogFields::new(),
            error: None,
            group,
            measure_open: false,
        }
    }

    /// The recipe of a new bench (the module's default score) or a kept layer's, shown whole.
    pub fn recipe(params: Option<&Value>) -> Value {
        let defaults = axibridge_document::catalog::SourceInfo::get("synthesis").and_then(|i| i.entry.get("defaults").cloned()).unwrap_or(json!({}));
        let mut r = params.cloned().unwrap_or(defaults);
        if let Some(o) = r.as_object_mut() {
            o.insert("show".into(), json!("all"));
            o.insert("layer".into(), Value::Null);
        }
        r
    }

    /// Starts a score operation; its answer lands through [`Synthesis::poll`].
    pub fn run(&mut self, ctx: &egui::Context, label: &str, op: &'static str, body: Value, then: Then) {
        let (rx, thread) = spawn(ctx, op, body);
        self.error = None;
        self.task = Some(Task { label: label.to_owned(), since: Instant::now(), thread, then, rx });
    }

    /// Cancel: stops the operation in flight (its Python request is interrupted).
    pub fn cancel(&mut self) -> bool {
        let Some(t) = self.task.take() else { return false };
        door::interrupt(t.thread);
        self.error = Some(format!("{} cancelled", t.label));
        true
    }

    /// The catalogue, asked once.
    pub fn want_catalogue(&mut self, ctx: &egui::Context) {
        if self.catalogue.is_none() && self.task.is_none() && self.error.is_none() {
            self.run(ctx, "Reading the Synthesis catalogue", "catalogue", json!({}), Then::Catalogue);
        }
    }

    /// An operation's answer, as what the bench should do with the recipe.
    pub fn poll(&mut self, recipe: &Value) -> Asked {
        let Some(t) = &self.task else { return Asked::Nothing };
        let Ok(answer) = t.rx.try_recv() else { return Asked::Nothing };
        let t = self.task.take().expect("a task");
        let answer = match answer {
            Ok(a) => a,
            Err(e) => {
                if e != door::INTERRUPTED {
                    self.error = Some(format!("{}: {e}", t.label));
                }
                return Asked::Nothing;
            }
        };
        if let Then::Catalogue = t.then {
            self.catalogue = Some(answer);
            return Asked::Nothing;
        }
        let Some(score) = answer.get("score").cloned() else {
            self.error = Some(format!("{}: no score in the answer", t.label));
            return Asked::Nothing;
        };
        let mut r = recipe.clone();
        r["score"] = score;
        match t.then {
            Then::Jump => {
                // A new score: a resumed layer's pins belong to the old one.
                if let Some(o) = r.as_object_mut() {
                    o.remove("pins");
                }
                Asked::Jump(r)
            }
            Then::Edit => Asked::Edited(r),
            Then::Hold(id, field, value) => {
                set_layer(&mut r, &id, &field, value);
                Asked::Edited(r)
            }
            Then::Catalogue => Asked::Nothing,
        }
    }

    /// The column's rows over the score.
    pub fn rebuild(&mut self, recipe: &Value) {
        self.top.clear();
        self.top_fields = DialogFields::new();
        let gallery: Vec<(String, Label)> = self
            .catalogue
            .as_ref()
            .and_then(|c| c.get("gallery"))
            .and_then(Value::as_array)
            .into_iter()
            .flatten()
            .filter_map(|g| Some((g.get("id")?.as_str()?.to_owned(), Label::from(g.get("label").and_then(Value::as_str).unwrap_or("?").to_owned()))))
            .collect();
        if !gallery.is_empty() {
            // The score shown came from no card until one is picked (a new bench's default score, a kept layer's).
            let mut gallery = gallery;
            if self.gallery.is_empty() {
                gallery.insert(0, (String::new(), Label::from("this score")));
            }
            self.top.push(Param::new("gallery", Label::from("Start from"), ParamKind::choice(gallery, None)));
            self.top_fields.set("gallery", FieldValue::Text(self.gallery.clone()));
        }
        let ripples = RIPPLES.iter().map(|(id, l)| ((*id).to_owned(), Label::from(*l))).collect();
        self.top.push(Param::new("ripple", Label::from("Ripple"), ParamKind::choice(ripples, None)).tooltip(Label::from("What moves when a layer's hand changes")));
        self.top_fields.set("ripple", FieldValue::Text(self.ripple.clone()));
        self.rows.clear();
        self.fields = DialogFields::new();
        let score = score_of(recipe);
        let held: Vec<String> = score.pointer("/decisions/bench/held").and_then(Value::as_array).into_iter().flatten().filter_map(|v| v.as_str().map(String::from)).collect();
        let hands: Vec<(String, Label)> = self
            .catalogue
            .as_ref()
            .and_then(|c| c.pointer("/library/hand"))
            .and_then(Value::as_array)
            .into_iter()
            .flatten()
            .filter_map(|h| {
                let id = h.get("id")?.as_str()?.to_owned();
                let label = h.get("label").and_then(Value::as_str).filter(|l| !l.is_empty()).unwrap_or(&id).to_owned();
                Some((id, Label::from(label)))
            })
            .collect();
        let inks: Vec<(String, Label)> = self.catalogue.as_ref().and_then(|c| c.get("inks")).and_then(Value::as_object).map(|m| m.keys().map(|k| (k.clone(), Label::from(k.clone()))).collect()).unwrap_or_default();
        for layer in score.get("layers").and_then(Value::as_array).into_iter().flatten() {
            let Some(id) = layer.get("id").and_then(Value::as_str) else { continue };
            let mut rows = Vec::new();
            let lock = format!("syn:{id}:lock");
            let title = if held.iter().any(|h| h == id) { "Locked (held by Ripple)" } else { "Locked" };
            rows.push(Param::new(lock.clone(), Label::from(title), ParamKind::bool(false)));
            self.fields.set(lock.as_str(), FieldValue::Bool(layer.get("lock").is_some_and(|v| !v.is_null() && v != &json!(false))));
            if let Some(hand) = layer.pointer("/part/voice/hand").and_then(Value::as_str) {
                let mut opts = hands.clone();
                if !opts.iter().any(|(h, _)| h == hand) {
                    opts.insert(0, (hand.to_owned(), Label::from(hand.to_owned())));
                }
                let k = format!("syn:{id}:hand");
                rows.push(Param::new(k.clone(), Label::from("Hand"), ParamKind::choice(opts, None)));
                self.fields.set(k.as_str(), FieldValue::Text(hand.to_owned()));
            }
            if let Some(pen) = layer.get("pen").and_then(Value::as_str) {
                let mut opts = inks.clone();
                if !opts.iter().any(|(p, _)| p == pen) {
                    opts.insert(0, (pen.to_owned(), Label::from(pen.to_owned())));
                }
                let k = format!("syn:{id}:pen");
                rows.push(Param::new(k.clone(), Label::from("Pen"), ParamKind::choice(opts, None)));
                self.fields.set(k.as_str(), FieldValue::Text(pen.to_owned()));
            }
            self.rows.push((id.to_owned(), rows));
        }
    }

    /// The column: the gallery, Ripple, Recompose, a row per score layer, the relations as played, Measure. What the
    /// user asked is started here (score operations) or answered (edits laid on the score directly).
    pub fn show(&mut self, ui: &mut egui::Ui, recipe: &Value, played: Option<&Value>, dice: &mut u64) -> Asked {
        let ctx = ui.ctx().clone();
        let mut asked = Asked::Nothing;
        if self.catalogue.is_none() {
            Text::new("Reading the catalogue through Python…").shade(Shade::Faint).show(ui);
        }
        let busy = self.task.is_some();
        let before = self.top_fields.clone();
        if ParamRows::new(Label::from("Synthesis"), &self.top, Bind::bound(&mut self.top_fields)).show(ui).changed {
            if let Some(FieldValue::Text(r)) = self.top_fields.get("ripple").cloned() {
                self.ripple = r;
            }
            if let Some(FieldValue::Text(g)) = self.top_fields.get("gallery").cloned()
                && before.get("gallery") != self.top_fields.get("gallery")
                && !g.is_empty()
                && !busy
            {
                self.gallery = g.clone();
                let seed = crate::form::random_below(dice, 99_999) + 1;
                let mut body = lib(recipe);
                body.insert("gallery".into(), json!(g));
                body.insert("seed".into(), json!(seed));
                body.remove("pins");
                self.run(&ctx, "Starting from the gallery", "start", Value::Object(body), Then::Jump);
            }
        }
        let score = score_of(recipe);
        let writers = score.pointer("/decisions/writers").and_then(Value::as_array).is_some_and(|w| !w.is_empty());
        ui.horizontal(|ui| {
            let b = craft::ui::buttons::Button::new("Recompose").id_salt("bench-recompose").enabled(writers && !busy);
            if b.show(ui).clicked() {
                let mut body = lib(recipe);
                body.insert("score".into(), score.clone());
                let seed = crate::form::random_below(dice, 99_999) + 1;
                body.insert("seed".into(), json!(seed));
                body.insert("locked".into(), json!(locked_ids(score)));
                self.run(&ctx, "Recomposing around the locks", "recompose", Value::Object(body), Then::Jump);
            }
        });
        if !writers {
            Text::new("A sealed study has no writer: Recompose works on a written score.").shade(Shade::Faint).show(ui);
        }
        if let Some(e) = &self.error {
            Text::new(e.clone()).shade(Shade::Muted).show(ui);
        }
        ui.add_space(6.0);
        let names = layer_lines(score, played);
        let all = self.rows.clone();
        for ((id, rows), name) in all.iter().zip(names) {
            Text::new(name).shade(Shade::Muted).show(ui);
            let was = self.fields.clone();
            if ParamRows::new(Label::from(format!("Score layer {id}")), rows, Bind::bound(&mut self.fields)).show(ui).changed && !busy {
                let lock = format!("syn:{id}:lock");
                if was.get(&lock) != self.fields.get(&lock) {
                    let on = self.fields.bool(&lock).unwrap_or(false);
                    let mut body = lib(recipe);
                    body.insert("score".into(), score.clone());
                    body.insert("ids".into(), json!([id]));
                    let (label, op) = if on { (format!("Locking {id}"), "lock") } else { (format!("Unlocking {id}"), "unlock") };
                    self.run(&ctx, &label, op, Value::Object(body), Then::Edit);
                }
                for field in ["hand", "pen"] {
                    let k = format!("syn:{id}:{field}");
                    if let (true, Some(FieldValue::Text(v))) = (was.get(&k) != self.fields.get(&k), self.fields.get(&k).cloned()) {
                        if field == "hand" && self.ripple != "all" {
                            // Hold first (Python decides which layers the ripple setting locks), then the edit.
                            let mut body = lib(recipe);
                            body.insert("score".into(), score.clone());
                            body.insert("edited".into(), json!(id));
                            body.insert("ripple".into(), json!(self.ripple));
                            self.run(&ctx, &format!("Holding the other layers ({})", self.ripple), "hold", Value::Object(body), Then::Hold(id.clone(), field.into(), json!(v)));
                        } else {
                            let mut r = recipe.clone();
                            set_layer(&mut r, id, field, json!(v));
                            asked = Asked::Edited(r);
                        }
                    }
                }
            }
        }
        for line in relation_lines(played) {
            Text::new(line).shade(Shade::Faint).show(ui);
        }
        asked
    }

    /// Measure: the catalogue's devices as boxes; a box on adds the device to the score (in place).
    pub fn show_measure(&mut self, ui: &mut egui::Ui, recipe: &Value) -> Asked {
        let Some(devices) = self.catalogue.as_ref().and_then(|c| c.get("devices")).and_then(Value::as_array).cloned() else { return Asked::Nothing };
        let on: Vec<Value> = score_of(recipe).get("devices").and_then(Value::as_array).cloned().unwrap_or_default();
        let mut rows = Vec::new();
        let mut fields = DialogFields::new();
        for d in &devices {
            let Some(id) = d.get("id").and_then(Value::as_str) else { continue };
            let k = format!("dev:{id}");
            rows.push(Param::new(k.clone(), Label::from(d.get("label").and_then(Value::as_str).unwrap_or(id).to_owned()), ParamKind::bool(false)));
            fields.set(k.as_str(), FieldValue::Bool(on.iter().any(|x| x.get("id").and_then(Value::as_str) == Some(id))));
        }
        let mut asked = Asked::Nothing;
        let n = on.len();
        let Synthesis { measure_open, .. } = self;
        let _ = craft::ui::sections::Section::new(Label::from("Measure"))
            .id_salt("bench-syn-measure")
            .open(Bind::bound(measure_open))
            .controls(|ui, _| {
                Text::new(format!("{n} on")).shade(Shade::Muted).show(ui);
            })
            .show(ui, |ui, _| {
                Text::new("Measuring devices read the played sheet; Keep puts them on a Measure layer.").shade(Shade::Faint).show(ui);
                if ParamRows::new(Label::from("Synthesis devices"), &rows, Bind::bound(&mut fields)).show(ui).changed {
                    let mut list = Vec::new();
                    for d in &devices {
                        let Some(id) = d.get("id").and_then(Value::as_str) else { continue };
                        if fields.bool(&format!("dev:{id}")).unwrap_or(false) {
                            list.push(on.iter().find(|x| x.get("id").and_then(Value::as_str) == Some(id)).cloned().or_else(|| d.get("default").cloned()).unwrap_or_else(|| json!({"id": id})));
                        }
                    }
                    let mut r = recipe.clone();
                    r["score"]["devices"] = Value::Array(list);
                    asked = Asked::Edited(r);
                }
            });
        asked
    }
}

/// The locked score layers' ids.
pub fn locked_ids(score: &Value) -> Vec<String> {
    score
        .get("layers")
        .and_then(Value::as_array)
        .into_iter()
        .flatten()
        .filter(|l| l.get("lock").is_some_and(|v| !v.is_null() && v != &json!(false)))
        .filter_map(|l| l.get("id").and_then(Value::as_str).map(String::from))
        .collect()
}

/// A score layer's field: `hand` is its voice's hand, `pen` its ink.
fn set_layer(recipe: &mut Value, id: &str, field: &str, value: Value) {
    let Some(layers) = recipe.pointer_mut("/score/layers").and_then(Value::as_array_mut) else { return };
    let Some(l) = layers.iter_mut().find(|l| l.get("id").and_then(Value::as_str) == Some(id)) else { return };
    match field {
        "hand" => {
            if let Some(v) = l.pointer_mut("/part/voice") {
                v["hand"] = value;
            }
        }
        _ => l[field] = value,
    }
}

/// A line per score layer: its id, label (or role) and what it drew in the played sheet.
fn layer_lines(score: &Value, played: Option<&Value>) -> Vec<String> {
    let drew: Vec<Value> = played.and_then(|p| p.get("layers")).and_then(Value::as_array).cloned().unwrap_or_default();
    score
        .get("layers")
        .and_then(Value::as_array)
        .into_iter()
        .flatten()
        .map(|l| {
            let id = l.get("id").and_then(Value::as_str).unwrap_or("?");
            let what = l.get("label").and_then(Value::as_str).or_else(|| l.get("role").and_then(Value::as_str)).unwrap_or("");
            let paths = drew.iter().find(|d| d.get("id").and_then(Value::as_str) == Some(id)).and_then(|d| d.get("paths")).and_then(Value::as_u64);
            match paths {
                Some(1) => format!("{id} · {what} · 1 line"),
                Some(n) => format!("{id} · {what} · {n} lines"),
                None if played.is_some() => format!("{id} · {what} · drew nothing"),
                None => format!("{id} · {what}"),
            }
        })
        .collect()
}

/// The relations as the sheet played them: which fired, which never did.
fn relation_lines(played: Option<&Value>) -> Vec<String> {
    let Some(rel) = played.and_then(|p| p.get("relations")).and_then(Value::as_object) else { return Vec::new() };
    let mut out = vec![format!("Relations ({})", rel.len())];
    for (id, r) in rel {
        let fired = r.get("fired").and_then(Value::as_u64).unwrap_or(0);
        let outcomes: Vec<String> = r.get("outcomes").and_then(Value::as_object).into_iter().flatten().map(|(k, v)| format!("{k} {v}")).collect();
        let pairs: Vec<String> = r.get("pairs").and_then(Value::as_array).into_iter().flatten().filter_map(|p| Some(format!("{}→{}", p.get(0)?.as_str()?, p.get(1)?.as_str()?))).collect();
        out.push(if fired == 0 { format!("{id} never fired") } else { format!("{id} · {} · {}", outcomes.join(", "), pairs.join(" ")) });
    }
    out
}
