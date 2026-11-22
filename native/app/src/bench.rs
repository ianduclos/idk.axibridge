//! The bench: a workspace that takes over the window for one generator (native/BACKLOG.md
//! item 5). Its drawing large, its few controls, a seed with dice and locks, a strip of the
//! recent tries, Keep as a new layer (one undo step), and reopening a kept layer in it.
//!
//! Two benches today:
//! * **Territory** draws with the Rust port of the meander engine
//!   (`axibridge_engine::territory`, 34-109 ms a sheet), so the dials redraw while they move.
//!   Keep stores what the web bench stores: the strokes simplified at 0.05 mm and rounded to
//!   0.01 mm, with the recipe, in the `territory` source.
//! * **Gesture Studies** draws through the Python door (`gesture_studies`, preview params): a
//!   study, its controls, a seed. Slower dials are accepted; the newest request wins.
//!
//! The drawing is computed on the bench's own thread, never on the UI thread; a newer request
//! makes older ones stale. While the bench is open it replaces the canvas, its tool rail and the
//! side panels (`main.rs`'s body); the title and status bars stay. Close (or Escape) goes back
//! to the document as it was, the tool included.

use crate::Scene;
use crate::server::Pick;
use axibridge_engine::territory::{self, DIALS, Recipe};
use craft::ui::buttons::Button;
use craft::ui::contract::{Bind, Props as _, Show as _};
use craft::ui::display::{Shade, Text};
use craft::ui::patterns::form_dialogs::{DialogFields, FieldValue, Param, ParamKind, ParamRows};
use craft::ui::runtime::env::Label;
use craft::ui::value_drag::SliderScale;
use egui::{Color32, Pos2, Rect, Stroke, Ui, vec2};
use serde_json::{Map, Value, json};
use std::collections::VecDeque;
use std::sync::Arc;
use std::sync::mpsc::{Receiver, Sender, channel};

type P2 = [f64; 2];
type Strokes = Arc<Vec<Vec<P2>>>;

/// Which bench.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Kind {
    Territory,
    Gesture,
}

impl Kind {
    pub fn module(self) -> &'static str {
        match self {
            Kind::Territory => "territory",
            Kind::Gesture => "gesture_studies",
        }
    }

    pub fn of(module: &str) -> Option<Kind> {
        match module {
            "territory" => Some(Kind::Territory),
            "gesture_studies" => Some(Kind::Gesture),
            _ => None,
        }
    }

    fn title(self) -> &'static str {
        match self {
            Kind::Territory => "Territory",
            Kind::Gesture => "Gesture Studies",
        }
    }
}

/// A drawing asked of the bench's thread.
struct Job {
    id: u64,
    kind: Kind,
    recipe: Value,
}

/// What the thread answers.
struct Done {
    id: u64,
    recipe: Value,
    result: Result<Strokes, String>,
    ms: f64,
}

/// One drawing tried: its recipe and strokes (the strip and Back keep the last few).
#[derive(Clone)]
struct Try {
    recipe: Value,
    strokes: Strokes,
    ms: f64,
}

const TRIES: usize = 8;
const PAPER: Color32 = Color32::from_rgb(0xFF, 0xFC, 0xF0);
const INK: Color32 = Color32::from_rgb(0x10, 0x0F, 0x0F);
const BED: (f64, f64) = (300.0, 218.0);

pub struct Bench {
    kind: Kind,
    /// The recipe the controls show now.
    recipe: Value,
    /// The controls' rows and values (rebuilt when the recipe changes from outside the rows).
    rows: Vec<Param>,
    fields: DialogFields,
    locks: Vec<Param>,
    lock_fields: DialogFields,
    /// The drawing shown, and whether it is the controls' recipe.
    shown: Option<Try>,
    tries: VecDeque<Try>,
    /// The newest request sent and whether its answer is still out.
    sent: u64,
    waiting: bool,
    /// The drawing thread, started on the first pass (it needs the window's context to wake it).
    jobs: Option<Sender<Job>>,
    done: Option<Receiver<Done>>,
    /// A request made before the thread started.
    queued: bool,
    /// A kept layer this bench was opened from (Keep still makes a new layer).
    pub origin: Option<String>,
    /// Gesture Studies: every study of the door's catalog and the library entries for the pickers.
    studies: Vec<Value>,
    library: Value,
    dice: u64,
    pub note: String,
    error: Option<String>,
    kept: u32,
}

/// The thread that draws: Territory in Rust, Gesture Studies through the door. Newest request wins.
fn worker(ctx: egui::Context) -> (Sender<Job>, Receiver<Done>) {
    let (jobs, inbox) = channel::<Job>();
    let (report, done) = channel::<Done>();
    std::thread::Builder::new()
        .name("axibridge-bench".into())
        .spawn(move || {
            while let Ok(mut job) = inbox.recv() {
                while let Ok(newer) = inbox.try_recv() {
                    job = newer;
                }
                let start = std::time::Instant::now();
                let result = match job.kind {
                    Kind::Territory => Ok(Arc::new(territory::run(&Recipe::from_json(&job.recipe)))),
                    Kind::Gesture => gesture_strokes(&job.recipe),
                };
                let ms = start.elapsed().as_secs_f64() * 1000.0;
                if report.send(Done { id: job.id, recipe: job.recipe, result, ms }).is_err() {
                    return;
                }
                ctx.request_repaint();
                ctx.send_viewport_cmd(egui::ViewportCommand::RequestPaintWhileHidden);
            }
        })
        .expect("bench thread");
    (jobs, done)
}

/// A study through the door, as strokes in the bed's millimetres: the study's frame fitted onto
/// the bed the way a kept layer is placed (landscape).
fn gesture_strokes(recipe: &Value) -> Result<Strokes, String> {
    let options = axibridge_document::door::GenOptions { keep: false, ..Default::default() };
    let g = axibridge_document::door::generate("gesture_studies", &gesture_params(recipe), &options)?;
    let (w, h) = (g.doc.width.unwrap_or(BED.0), g.doc.height.unwrap_or(BED.1));
    let s = (BED.0 / w).min(BED.1 / h).min(1.0);
    let (ox, oy) = ((BED.0 - s * w) / 2.0, (BED.1 - s * h) / 2.0);
    let strokes = g.doc.layers.iter().flat_map(|l| l.paths.iter()).filter(|p| p.points.len() > 1).map(|p| p.points.iter().map(|&(x, y)| [ox + s * x, oy + s * y]).collect()).collect();
    Ok(Arc::new(strokes))
}

/// The gesture bench's recipe as the source's params: the study (the whole snapshot) and the values.
fn gesture_params(recipe: &Value) -> Value {
    let mut p = Map::new();
    p.insert("study".into(), recipe.get("study").cloned().unwrap_or(Value::Null));
    p.insert("values".into(), recipe.get("values").cloned().unwrap_or_else(|| json!({})));
    for k in ["library", "pins"] {
        if let Some(v) = recipe.get(k).filter(|v| !v.is_null()) {
            p.insert(k.into(), v.clone());
        }
    }
    Value::Object(p)
}

fn ink_mm(strokes: &[Vec<P2>]) -> f64 {
    strokes.iter().map(|s| s.windows(2).map(|w| ((w[1][0] - w[0][0]).powi(2) + (w[1][1] - w[0][1]).powi(2)).sqrt()).sum::<f64>()).sum()
}

fn num(v: Option<&FieldValue>) -> Option<f64> {
    match v? {
        FieldValue::Int(i) => Some(*i as f64),
        FieldValue::Number(n) => Some(*n),
        _ => None,
    }
}

impl Bench {
    /// A bench of `kind` on `recipe` (a kept layer's, or none for a new drawing).
    pub fn open(kind: Kind, params: Option<&Value>, origin: Option<String>) -> Bench {
        let mut b = Bench {
            kind,
            recipe: Value::Null,
            rows: Vec::new(),
            fields: DialogFields::new(),
            locks: Vec::new(),
            lock_fields: DialogFields::new(),
            shown: None,
            tries: VecDeque::new(),
            sent: 0,
            waiting: false,
            jobs: None,
            done: None,
            queued: false,
            origin,
            studies: Vec::new(),
            library: Value::Null,
            dice: std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(7, |d| d.as_nanos() as u64) | 1,
            note: String::new(),
            error: None,
            kept: 0,
        };
        match kind {
            Kind::Territory => {
                let recipe = params.and_then(|p| p.get("recipe")).map(Recipe::from_json).unwrap_or_default();
                b.recipe = recipe.to_json();
            }
            Kind::Gesture => {
                axibridge_document::door::start();
                b.recipe = match params {
                    Some(p) => json!({"study": p.get("study"), "values": p.get("values").cloned().unwrap_or_else(|| json!({})),
                                      "library": p.get("library"), "pins": p.get("pins")}),
                    None => Value::Null,
                };
            }
        }
        b.note = if b.origin.is_some() { "Reopened from a kept layer · Keep makes a new layer".into() } else { "Keep makes a new layer".into() };
        b.rebuild();
        b.send();
        b
    }

    /// Gesture Studies: the studies and library from the door's catalog, once the door is up.
    fn gesture_catalog(&mut self) -> bool {
        if !self.studies.is_empty() {
            return true;
        }
        let Some(c) = axibridge_document::door::catalog() else { return false };
        let gs = c.get("gesture_studies").cloned().unwrap_or(Value::Null);
        self.studies = gs.get("studies").and_then(Value::as_array).cloned().unwrap_or_default();
        self.library = gs.get("library").cloned().unwrap_or(Value::Null);
        if self.studies.is_empty() {
            return false;
        }
        if self.recipe.is_null() {
            let first = self.studies[0].clone();
            self.recipe = json!({"study": strip_study(&first), "values": {}});
        }
        true
    }

    /// The controls' rows from the recipe.
    fn rebuild(&mut self) {
        self.rows.clear();
        self.fields = DialogFields::new();
        self.locks.clear();
        let mut lock_fields = DialogFields::new();
        match self.kind {
            Kind::Territory => {
                let r = Recipe::from_json(&self.recipe);
                self.rows.push(Param::new("seed", Label::from("Seed"), ParamKind::int(Some(1), Some(999_999), r.seed as i64)));
                self.fields.set("seed", FieldValue::Int(r.seed as i64));
                for d in DIALS.iter() {
                    if r.v8 && matches!(d.key, "planes" | "mutate") {
                        continue;
                    }
                    let v = r.get(d.key).clamp(d.lo, d.hi);
                    let places = if d.key == "ink" { 0 } else { 2 };
                    self.rows.push(Param::new(d.key, Label::from(d.label), ParamKind::range(d.lo, d.hi, v, SliderScale::Linear)).decimals(places).tooltip(Label::from(d.note)));
                    self.fields.set(d.key, FieldValue::Number(v));
                }
                let fills = vec![("grown".to_owned(), Label::from("Grown fields (Version 10)")), ("v8".to_owned(), Label::from("Version 8 planes"))];
                self.rows.push(Param::new("fill", Label::from("Fill"), ParamKind::choice(fills, None)));
                self.fields.set("fill", FieldValue::Text(if r.v8 { "v8" } else { "grown" }.into()));
                for d in DIALS.iter() {
                    let key = format!("lock:{}", d.key);
                    self.locks.push(Param::new(key.clone(), Label::from(d.label), ParamKind::bool(false)));
                    lock_fields.set(key.as_str(), FieldValue::Bool(self.lock_fields.bool(&key).unwrap_or(false)));
                }
            }
            Kind::Gesture => {
                if !self.gesture_catalog() {
                    self.lock_fields = lock_fields;
                    return;
                }
                let study = self.recipe.get("study").cloned().unwrap_or(Value::Null);
                let sid = study.get("id").and_then(Value::as_str).unwrap_or("").to_owned();
                let mut choices: Vec<(String, Label)> = self
                    .studies
                    .iter()
                    .filter_map(|s| Some((s.get("id")?.as_str()?.to_owned(), Label::from(s.get("label").and_then(Value::as_str).unwrap_or("?").to_owned()))))
                    .collect();
                if !choices.iter().any(|(id, _)| *id == sid) {
                    choices.insert(0, (sid.clone(), Label::from(study.get("label").and_then(Value::as_str).unwrap_or(&sid).to_owned())));
                }
                self.rows.push(Param::new("study", Label::from("Study"), ParamKind::choice(choices, None)));
                self.fields.set("study", FieldValue::Text(sid));
                let values = self.recipe.get("values").and_then(Value::as_object).cloned().unwrap_or_default();
                let defaults = self.studies.iter().find(|s| s.get("id") == study.get("id")).and_then(|s| s.get("defaults")).and_then(Value::as_object).cloned().unwrap_or_default();
                for c in study.get("controls").and_then(Value::as_array).into_iter().flatten() {
                    let Some(key) = c.get("key").and_then(Value::as_str).or_else(|| c.get("path").and_then(Value::as_str)) else { continue };
                    let label = c.get("label").and_then(Value::as_str).unwrap_or(key).to_owned();
                    let v = values.get(key).or_else(|| defaults.get(key)).cloned().unwrap_or(Value::Null);
                    let ty = c.get("type").and_then(Value::as_str).unwrap_or("");
                    let row = match ty {
                        "int" | "float" => {
                            let lo = c.get("min").and_then(Value::as_f64).unwrap_or(0.0);
                            let hi = c.get("max").and_then(Value::as_f64).unwrap_or(1.0);
                            let x = v.as_f64().unwrap_or(lo).clamp(lo, hi);
                            if ty == "int" && (hi - lo > 1000.0 || key == "seed") {
                                self.fields.set(key, FieldValue::Int(x as i64));
                                Param::new(key, Label::from(label), ParamKind::int(Some(lo as i64), Some(hi as i64), x as i64))
                            } else {
                                self.fields.set(key, FieldValue::Number(x));
                                Param::new(key, Label::from(label), ParamKind::range(lo, hi, x, SliderScale::Linear)).decimals(if ty == "int" { 0 } else { 2 })
                            }
                        }
                        "bool" => {
                            self.fields.set(key, FieldValue::Bool(v.as_bool().unwrap_or(false)));
                            Param::new(key, Label::from(label), ParamKind::bool(false))
                        }
                        "choice" | "hand" | "tempo" | "trail" => {
                            let mut opts: Vec<(String, Label)> = Vec::new();
                            if ty == "choice" {
                                for o in c.get("choices").and_then(Value::as_array).into_iter().flatten() {
                                    opts.push((o.to_string(), Label::from(o.as_str().map_or_else(|| o.to_string(), String::from))));
                                }
                            } else {
                                if c.get("allow_none").and_then(Value::as_bool) == Some(true) {
                                    let nl = c.get("none_label").and_then(Value::as_str).unwrap_or("none").to_owned();
                                    opts.push((c.get("none_value").cloned().unwrap_or(Value::Null).to_string(), Label::from(nl)));
                                }
                                let kind = match ty {
                                    "hand" => "hand",
                                    "tempo" => "tempo",
                                    _ => "dance_trail",
                                };
                                for o in self.library.get(kind).and_then(Value::as_array).into_iter().flatten() {
                                    let Some(id) = o.get("id").and_then(Value::as_str) else { continue };
                                    let lab = o.get("label").and_then(Value::as_str).filter(|l| !l.is_empty()).unwrap_or(id);
                                    opts.push((Value::from(id).to_string(), Label::from(lab.to_owned())));
                                }
                            }
                            let cur = v.to_string();
                            if !opts.iter().any(|(id, _)| *id == cur) {
                                opts.insert(0, (cur.clone(), Label::from(v.as_str().map_or_else(|| cur.clone(), String::from))));
                            }
                            self.fields.set(key, FieldValue::Text(cur));
                            Param::new(key, Label::from(label), ParamKind::choice(opts, None))
                        }
                        _ => continue, // lists (several hands, toggles): the study's own value stays
                    };
                    self.rows.push(row);
                    let lk = format!("lock:{key}");
                    self.locks.push(Param::new(lk.clone(), Label::from(c.get("label").and_then(Value::as_str).unwrap_or(key).to_owned()), ParamKind::bool(false)));
                    lock_fields.set(lk.as_str(), FieldValue::Bool(self.lock_fields.bool(&lk).unwrap_or(false)));
                }
            }
        }
        self.lock_fields = lock_fields;
    }

    /// The recipe the controls show.
    fn read(&self) -> Value {
        match self.kind {
            Kind::Territory => {
                let mut r = Recipe::from_json(&self.recipe);
                if let Some(s) = num(self.fields.get("seed")) {
                    r.seed = s.round().clamp(1.0, 999_999.0);
                }
                for d in DIALS.iter() {
                    if let Some(v) = num(self.fields.get(d.key)) {
                        r.set(d.key, v);
                    }
                }
                if let Some(FieldValue::Text(f)) = self.fields.get("fill") {
                    r.v8 = f == "v8";
                }
                r.to_json()
            }
            Kind::Gesture => {
                let mut r = self.recipe.clone();
                if r.is_null() {
                    return r;
                }
                if let Some(FieldValue::Text(sid)) = self.fields.get("study") {
                    if r.get("study").and_then(|s| s.get("id")).and_then(Value::as_str) != Some(sid.as_str()) {
                        // Another study: its own controls, none of the old values.
                        if let Some(s) = self.studies.iter().find(|s| s.get("id").and_then(Value::as_str) == Some(sid.as_str())) {
                            return json!({"study": strip_study(s), "values": {}});
                        }
                    }
                }
                let mut values = r.get("values").and_then(Value::as_object).cloned().unwrap_or_default();
                let study = r.get("study").cloned().unwrap_or(Value::Null);
                for c in study.get("controls").and_then(Value::as_array).into_iter().flatten() {
                    let Some(key) = c.get("key").and_then(Value::as_str).or_else(|| c.get("path").and_then(Value::as_str)) else { continue };
                    match (c.get("type").and_then(Value::as_str).unwrap_or(""), self.fields.get(key)) {
                        ("int", Some(f)) => {
                            if let Some(v) = num(Some(f)) {
                                values.insert(key.into(), json!(v.round() as i64));
                            }
                        }
                        ("float", Some(f)) => {
                            if let Some(v) = num(Some(f)) {
                                values.insert(key.into(), json!(v));
                            }
                        }
                        ("bool", Some(FieldValue::Bool(b))) => {
                            values.insert(key.into(), json!(b));
                        }
                        (_, Some(FieldValue::Text(t))) => {
                            if let Ok(v) = serde_json::from_str::<Value>(t) {
                                values.insert(key.into(), v);
                            }
                        }
                        _ => {}
                    }
                }
                r["values"] = Value::Object(values);
                r
            }
        }
    }

    /// Asks the thread for the recipe's drawing (the newest request wins).
    fn send(&mut self) {
        if self.recipe.is_null() {
            return;
        }
        if let Some(t) = self.tries.iter().find(|t| t.recipe == self.recipe) {
            // A try already drawn shows at once.
            self.shown = Some(t.clone());
            self.waiting = false;
            return;
        }
        self.sent += 1;
        self.waiting = true;
        match &self.jobs {
            Some(jobs) => {
                let _ = jobs.send(Job { id: self.sent, kind: self.kind, recipe: self.recipe.clone() });
            }
            None => self.queued = true,
        }
    }

    fn receive(&mut self, ctx: &egui::Context) {
        // The drawing shown at the end of a drag joins the strip once the pointer is let go.
        if !ctx.input(|i| i.pointer.any_down()) {
            if let Some(t) = self.shown.clone().filter(|t| t.recipe == self.recipe && !self.tries.iter().any(|x| x.recipe == t.recipe)) {
                self.tries.push_front(t);
                self.tries.truncate(TRIES);
            }
        }
        if self.jobs.is_none() {
            let (jobs, done) = worker(ctx.clone());
            self.jobs = Some(jobs);
            self.done = Some(done);
            if std::mem::take(&mut self.queued) {
                self.sent -= 1;
                self.send();
            }
        }
        let Some(rx) = self.done.as_ref() else { return };
        let got: Vec<Done> = rx.try_iter().collect();
        // A drawing that lands while a dial is held is shown, not added to the strip: one drag is one try.
        let dragging = ctx.input(|i| i.pointer.any_down());
        for d in got {
            match d.result {
                Ok(strokes) => {
                    let t = Try { recipe: d.recipe, strokes, ms: d.ms };
                    if !dragging {
                        self.tries.retain(|x| x.recipe != t.recipe);
                        self.tries.push_front(t.clone());
                        self.tries.truncate(TRIES);
                    }
                    if d.id == self.sent {
                        self.shown = Some(t);
                        self.waiting = false;
                        self.error = None;
                    }
                }
                Err(e) => {
                    if d.id == self.sent {
                        self.waiting = false;
                        self.error = Some(e);
                    }
                }
            }
        }
    }

    /// A new recipe from outside the rows (dice, seed steps, a try, the study select).
    fn set_recipe(&mut self, recipe: Value) {
        self.recipe = recipe;
        self.rebuild();
        self.send();
    }

    fn locked(&self, key: &str) -> bool {
        self.lock_fields.bool(&format!("lock:{key}")).unwrap_or(false)
    }

    fn roll(&mut self) -> f64 {
        crate::form::random_below(&mut self.dice, 1_000_000) as f64 / 1_000_000.0
    }

    /// Surprise: a new seed and new dials, the locked ones left alone (the web bench's ranges).
    fn surprise(&mut self) {
        match self.kind {
            Kind::Territory => {
                let mut r = Recipe::from_json(&self.recipe);
                for d in DIALS.iter() {
                    if !self.locked(d.key) {
                        let u = self.roll();
                        let v = d.rand.0 + (d.rand.1 - d.rand.0) * u;
                        r.set(d.key, if d.key == "ink" { v.round() } else { (v * 100.0).round() / 100.0 });
                    }
                }
                if !self.locked("seed") {
                    r.seed = 1.0 + (self.roll() * 9999.0).floor();
                }
                self.set_recipe(r.to_json());
            }
            Kind::Gesture => {
                let mut r = self.recipe.clone();
                let study = r.get("study").cloned().unwrap_or(Value::Null);
                let mut values = r.get("values").and_then(Value::as_object).cloned().unwrap_or_default();
                for c in study.get("controls").and_then(Value::as_array).into_iter().flatten() {
                    let Some(key) = c.get("key").and_then(Value::as_str).or_else(|| c.get("path").and_then(Value::as_str)) else { continue };
                    if self.locked(key) {
                        continue;
                    }
                    let (lo, hi) = (c.get("min").and_then(Value::as_f64).unwrap_or(0.0), c.get("max").and_then(Value::as_f64).unwrap_or(1.0));
                    let u = self.roll();
                    match c.get("type").and_then(Value::as_str) {
                        Some("int") if key == "seed" || hi - lo > 1000.0 => {
                            values.insert(key.into(), json!((u * 99_999.0).floor() as i64));
                        }
                        Some("int") => {
                            values.insert(key.into(), json!((lo + (hi - lo) * u).round() as i64));
                        }
                        Some("float") => {
                            values.insert(key.into(), json!(((lo + (hi - lo) * u) * 100.0).round() / 100.0));
                        }
                        _ => {}
                    }
                }
                r["values"] = Value::Object(values);
                self.set_recipe(r);
            }
        }
    }

    fn step_seed(&mut self, by: f64) {
        let mut r = self.read();
        match self.kind {
            Kind::Territory => {
                let s = r.get("seed").and_then(Value::as_f64).unwrap_or(22.0);
                r["seed"] = json!((s + by).clamp(1.0, 999_999.0) as i64);
            }
            Kind::Gesture => {
                let s = r.get("values").and_then(|v| v.get("seed")).and_then(Value::as_i64).unwrap_or(0);
                if let Some(v) = r.get_mut("values").and_then(Value::as_object_mut) {
                    v.insert("seed".into(), json!((s + by as i64).max(0)));
                }
            }
        }
        self.set_recipe(r);
    }

    /// Back: the try before the one shown.
    fn back(&mut self) {
        let at = self.tries.iter().position(|t| t.recipe == self.recipe).map_or(0, |i| i + 1);
        if let Some(t) = self.tries.get(at).cloned() {
            self.set_recipe(t.recipe);
        }
    }

    /// The shown drawing is the controls' recipe and can be kept.
    fn keepable(&self) -> bool {
        self.shown.as_ref().is_some_and(|t| t.recipe == self.recipe) && !self.waiting
    }

    /// Keep as layer: one stored change through the document (or the engine), one undo step.
    fn keep_body(&self) -> Option<Value> {
        let t = self.shown.as_ref()?;
        let params = match self.kind {
            Kind::Territory => {
                let kept = territory::kept_strokes(&t.strokes, 0.05);
                json!({"recipe": t.recipe, "strokes": kept, "engine": "meander-v10-rust"})
            }
            Kind::Gesture => {
                let mut p = gesture_params(&t.recipe);
                // A new layer pins today's library (the source's complete_params).
                if let Some(o) = p.as_object_mut() {
                    o.remove("library");
                    o.remove("pins");
                }
                p
            }
        };
        Some(json!({"module": self.kind.module(), "params": params}))
    }

    /// One line for the status: the drawing shown, or what the bench waits for.
    fn readout(&self) -> String {
        if let Some(e) = &self.error {
            return format!("could not draw: {e}");
        }
        if self.kind == Kind::Gesture && self.studies.is_empty() {
            return match axibridge_document::door::status() {
                axibridge_document::door::Status::Down(why) => format!("Gesture Studies waits for Python: {why}"),
                _ => "starting Python…".into(),
            };
        }
        let what = match &self.shown {
            Some(t) => {
                let seed = match self.kind {
                    Kind::Territory => t.recipe.get("seed").and_then(Value::as_i64).unwrap_or(0),
                    Kind::Gesture => t.recipe.get("values").and_then(|v| v.get("seed")).and_then(Value::as_i64).unwrap_or(0),
                };
                format!("seed {seed} · {:.1} m ink · {} strokes · {:.0} ms", ink_mm(&t.strokes) / 1000.0, t.strokes.len(), t.ms)
            }
            None => String::new(),
        };
        if self.waiting { format!("drawing… {what}") } else { what }
    }
}

/// The study as a layer stores it: the study object without the catalog's extras.
fn strip_study(s: &Value) -> Value {
    let mut s = s.clone();
    if let Some(o) = s.as_object_mut() {
        o.remove("builtin");
        o.remove("defaults");
    }
    s
}

impl Scene {
    /// Opens a bench: on the lead selected layer when it was kept from one, else a new `kind`.
    pub fn open_bench(&mut self, kind: Option<Kind>) {
        let lead = self.selected.last().and_then(|at| self.layers.get(*at));
        let from_layer = lead.and_then(|l| {
            let generator = l.source.generator.as_deref()?;
            let k = Kind::of(generator)?;
            (kind.is_none() || kind == Some(k)).then(|| (k, l.source.params.clone().unwrap_or_default(), l.id.clone()))
        });
        let bench = match (from_layer, kind) {
            (Some((k, params, id)), _) => Bench::open(k, Some(&Value::Object(params)), Some(id)),
            (None, Some(k)) => Bench::open(k, None, None),
            (None, None) => Bench::open(Kind::Territory, None, None),
        };
        self.status = format!("{} bench", bench.kind.title());
        self.bench_ws = Some(Box::new(bench));
    }
}

/// Shows the bench in the window's body: the stage (drawing, strip) and the controls' column.
pub fn show(ui: &mut Ui, scene: &mut Scene) {
    let Some(bench) = scene.bench_ws.as_mut() else { return };
    bench.receive(ui.ctx());
    if bench.kind == Kind::Gesture && bench.studies.is_empty() && bench.gesture_catalog() {
        bench.rebuild();
        bench.send();
    }
    if bench.waiting || (bench.kind == Kind::Gesture && bench.studies.is_empty()) {
        ui.ctx().request_repaint_after(std::time::Duration::from_millis(120));
    }
    let full = ui.max_rect();
    ui.painter().rect_filled(full, 0.0, ui.visuals().extreme_bg_color);
    let column = 320.0;
    let stage = Rect::from_min_max(full.min, egui::pos2(full.max.x - column, full.max.y));
    let side = Rect::from_min_max(egui::pos2(full.max.x - column, full.min.y), full.max);
    ui.painter().rect_filled(side, 0.0, ui.visuals().panel_fill);
    let mut keep = false;
    let mut close = false;
    let mut pick: Option<Value> = None;
    // ---- the stage: the drawing, the strip of tries under it
    let strip_h = 118.0;
    let draw_area = Rect::from_min_max(stage.min + vec2(24.0, 24.0), egui::pos2(stage.max.x - 24.0, stage.max.y - strip_h - 16.0));
    let paper = fit(draw_area, BED.0 / BED.1);
    let painter = ui.painter_at(stage);
    painter.rect_filled(paper, 0.0, PAPER);
    let shown = bench.shown.clone();
    if let Some(t) = &shown {
        paint(&painter, paper, &t.strokes, if t.recipe == bench.recipe { 1.0 } else { 0.45 }, 1);
    }
    if bench.waiting {
        painter.text(paper.right_top() + vec2(-10.0, 10.0), egui::Align2::RIGHT_TOP, "drawing…", egui::FontId::proportional(13.0), Color32::from_gray(120));
    }
    let strip = Rect::from_min_max(egui::pos2(stage.min.x + 24.0, stage.max.y - strip_h), egui::pos2(stage.max.x - 24.0, stage.max.y - 10.0));
    painter.text(strip.left_top(), egui::Align2::LEFT_TOP, "Recent tries", egui::FontId::proportional(12.0), ui.visuals().weak_text_color());
    let tw = 128.0;
    for (i, t) in bench.tries.iter().enumerate() {
        let cell = Rect::from_min_size(strip.min + vec2(i as f32 * (tw + 10.0), 18.0), vec2(tw, strip_h - 30.0));
        if cell.max.x > strip.max.x {
            break;
        }
        let p = fit(cell, BED.0 / BED.1);
        painter.rect_filled(p, 0.0, PAPER);
        paint(&painter, p, &t.strokes, 0.8, 3);
        let current = t.recipe == bench.recipe;
        if current {
            painter.rect_stroke(p.expand(2.0), 0.0, Stroke::new(2.0, ui.visuals().selection.bg_fill), egui::StrokeKind::Outside);
        }
        let resp = ui.interact(p, ui.make_persistent_id(("bench-try", i)), egui::Sense::click());
        if resp.clicked() && !current {
            pick = Some(t.recipe.clone());
        }
    }
    // ---- the column: title, seed and dice, the controls, locks, Keep
    let mut ui_side = ui.new_child(egui::UiBuilder::new().max_rect(side.shrink2(vec2(12.0, 10.0))));
    egui::ScrollArea::vertical().id_salt("bench-column").show(&mut ui_side, |ui| {
        ui.label(egui::RichText::new(bench.kind.title()).strong().size(16.0));
        Text::new(bench.note.clone()).shade(Shade::Faint).show(ui);
        ui.add_space(6.0);
        ui.horizontal(|ui| {
            let can = bench.keepable();
            if Button::new("Keep as layer").id_salt("bench-keep").enabled(can).show(ui).clicked() {
                keep = true;
            }
            if Button::new("Close").id_salt("bench-close").show(ui).clicked() {
                close = true;
            }
        });
        if bench.kept > 0 {
            Text::new(format!("kept {} layer(s) from this bench", bench.kept)).shade(Shade::Faint).show(ui);
        }
        ui.add_space(6.0);
        ui.horizontal(|ui| {
            if Button::new("Seed −").id_salt("bench-prev").show(ui).clicked() {
                bench.step_seed(-1.0);
            }
            if Button::new("Seed +").id_salt("bench-next").show(ui).clicked() {
                bench.step_seed(1.0);
            }
            if Button::new("Surprise").id_salt("bench-surprise").show(ui).clicked() {
                bench.surprise();
            }
            if Button::new("Back").id_salt("bench-back").show(ui).clicked() {
                bench.back();
            }
        });
        ui.add_space(4.0);
        if !bench.rows.is_empty() {
            let changed = ParamRows::new(Label::from("Bench"), &bench.rows, Bind::bound(&mut bench.fields)).seed(Bind::bound(&mut bench.dice)).show(ui).changed;
            if changed {
                let r = bench.read();
                if r != bench.recipe {
                    let study_changed = r.get("study") != bench.recipe.get("study");
                    let fill_changed = r.get("fill") != bench.recipe.get("fill");
                    bench.recipe = r;
                    if study_changed || fill_changed {
                        bench.rebuild();
                    }
                    bench.send();
                }
            }
        } else {
            Text::new(bench.readout()).shade(Shade::Faint).show(ui);
        }
        if !bench.locks.is_empty() {
            ui.add_space(8.0);
            let n = bench.locks.iter().filter(|p| bench.lock_fields.bool(&p.key).unwrap_or(false)).count();
            egui::CollapsingHeader::new(format!("Locks ({n}): Surprise leaves these")).id_salt("bench-locks").default_open(false).show(ui, |ui| {
                let _ = ParamRows::new(Label::from("Bench locks"), &bench.locks, Bind::bound(&mut bench.lock_fields)).show(ui);
            });
        }
    });
    if let Some(r) = pick {
        bench.set_recipe(r);
    }
    let escape = ui.input(|i| i.key_pressed(egui::Key::Escape)) && !craft::ui::runtime::windows::WindowHost::of(ui.ctx()).typing();
    let readout = bench.readout();
    let body = if keep && bench.keepable() { bench.keep_body() } else { None };
    if let Some(body) = body {
        bench.kept += 1;
        scene.call("POST", "/api/layers/generate", body, "layer added", Pick::Layer);
        scene.status = "kept as a new layer".into();
    } else if close || escape {
        scene.bench_ws = None;
        scene.status = "bench closed".into();
    } else if !readout.is_empty() {
        scene.status = readout;
    }
}

/// The largest rect of aspect `a` (width / height) centred in `r`.
fn fit(r: Rect, a: f64) -> Rect {
    let a = a as f32;
    let (w, h) = if r.width() / r.height() > a { (r.height() * a, r.height()) } else { (r.width(), r.width() / a) };
    Rect::from_center_size(r.center(), vec2(w, h))
}

/// The strokes on `paper` (the bed's millimetres), every `every`-th point.
fn paint(painter: &egui::Painter, paper: Rect, strokes: &[Vec<P2>], alpha: f32, every: usize) {
    let k = paper.width() / BED.0 as f32;
    let color = INK.gamma_multiply(alpha);
    let width = (0.3 * k).clamp(0.6, 1.6);
    for s in strokes {
        let n = s.len();
        let pts: Vec<Pos2> = s.iter().enumerate().filter(|(i, _)| i % every == 0 || *i == n - 1).map(|(_, p)| paper.min + vec2(p[0] as f32 * k, p[1] as f32 * k)).collect();
        if pts.len() > 1 {
            painter.add(egui::Shape::line(pts, Stroke::new(width, color)));
        }
    }
}
