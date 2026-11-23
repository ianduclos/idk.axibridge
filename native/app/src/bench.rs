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
//! makes older ones stale. A drawing being made shows at once and cannot be mistaken for the one
//! before it: the old drawing fades under a veil, a badge names what is being drawn and counts the
//! seconds, and Cancel (or Escape) stops it. A Python request that a newer one has made stale is
//! stopped after a second (`door::interrupt`), so picking again never waits for a slow study.
//!
//! The strip of tries: moving a dial, typing a value or changing a choice edits the current try in
//! place (its thumbnail follows); only a jump makes a new try: Surprise, Seed − / +, a typed seed,
//! another study, opening or reopening. Back and a click on a thumbnail go to that try as it was
//! last left. While the bench is open it replaces the canvas, its tool rail and the
//! side panels (`main.rs`'s body); the title and status bars stay. Close (or Escape) goes back
//! to the document as it was, the tool included.

#[path = "bench_engine.rs"]
pub mod engine;
#[path = "bench_generic.rs"]
pub mod generic;
#[path = "bench_synthesis.rs"]
pub mod synthesis;
#[path = "bench_magnetic.rs"]
pub mod magnetic;
#[path = "bench_instrument.rs"]
pub mod instrument;
#[path = "bench_mosca.rs"]
pub mod mosca;
#[path = "bench_second_reading.rs"]
pub mod second_reading;
#[path = "bench_status.rs"]
pub mod status;
#[path = "bench_trace.rs"]
pub mod trace;

use crate::Scene;
use crate::server::Pick;
use axibridge_engine::territory::{self, DIALS, Recipe};
use craft::ui::buttons::Button;
use craft::ui::contract::{Bind, Props as _, Show as _, ShowContainer as _};
use craft::ui::display::{Shade, Text};
use craft::ui::patterns::form_dialogs::{DialogFields, FieldValue, Param, ParamKind, ParamRows};
use craft::ui::runtime::env::Label;
use craft::ui::form::SliderFieldLayout;
use craft::ui::sections::Section;
use craft::ui::value_drag::SliderScale;
use egui::{Color32, Pos2, Rect, Stroke, Ui, vec2};
use serde_json::{Map, Value, json};
use std::collections::VecDeque;
use std::sync::Arc;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::mpsc::{Receiver, Sender, channel};
use std::thread::ThreadId;
use std::time::{Duration, Instant};

type P2 = [f64; 2];
type Strokes = Arc<Vec<Vec<P2>>>;

/// Whether New Layer lists `module` under Benches: an instrument of this app, or a bench of the web app's module
/// library (each opens here, in its own instrument or the generic bench).
/// Presets offered in the bench (`bench_presets.rs`), a child module so it reaches the bench's own state.
#[path = "bench_presets.rs"]
mod presets;

pub fn listed_as_bench(module: &str) -> bool {
    Kind::of(module).is_some()
        || axibridge_document::catalog::SourceInfo::get(module)
            .and_then(|i| i.entry.get("library_categories").and_then(Value::as_array).cloned())
            .is_some_and(|c| c.iter().any(|x| x.as_str() == Some("bench")))
}

/// Which bench.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Kind {
    Territory,
    Gesture,
    /// Any other generator, from its schema (`bench_generic.rs`).
    Generic,
    /// The score of layers and relations (`bench_synthesis.rs`).
    Synthesis,
}

impl Bench {
    /// The module and recipe of the drawing the bench shows (the gallery saves it at full precision).
    pub fn shown_recipe(&self) -> Option<(&'static str, Value)> {
        self.shown.as_ref().map(|d| (self.kind.module(), d.recipe.clone()))
    }
}

impl Kind {
    pub fn module(self) -> &'static str {
        match self {
            Kind::Territory => "territory",
            Kind::Gesture => "gesture_studies",
            Kind::Generic => "",
            Kind::Synthesis => "synthesis",
        }
    }

    /// The bench of a generator: its own instrument where it has one, else the generic bench; `None` for the drawn
    /// sources (pen, freehand, shape, brush), which have nothing to try.
    pub fn bench_for(module: &str) -> Option<Kind> {
        if generic::DRAWN.contains(&module) || module.is_empty() {
            return None;
        }
        Some(Kind::of(module).unwrap_or(Kind::Generic))
    }

    /// A generator with an instrument of its own here (not the generic bench).
    pub fn of(module: &str) -> Option<Kind> {
        match module {
            "territory" => Some(Kind::Territory),
            "gesture_studies" => Some(Kind::Gesture),
            "synthesis" => Some(Kind::Synthesis),
            _ => None,
        }
    }

    fn title(self) -> &'static str {
        match self {
            Kind::Territory => "Territory",
            Kind::Gesture => "Gesture Studies",
            Kind::Generic => "Bench",
            Kind::Synthesis => "Synthesis",
        }
    }
}

/// A drawing asked of the bench's thread.
struct Job {
    id: u64,
    kind: Kind,
    module: String,
    recipe: Value,
}

/// A drawing as the thread makes it: its strokes, each stroke's ink where the source says (Gesture Studies' runs),
/// what else the source reports (each measuring device's run, the measurement roles) and how many layers its document
/// has (a voices study has one per voice).
#[derive(Clone)]
struct Made {
    strokes: Strokes,
    inks: Option<Arc<Vec<Color32>>>,
    extra: Option<Value>,
    layers: usize,
    process: Option<Value>,
}

/// What the thread answers.
struct Done {
    id: u64,
    recipe: Value,
    result: Result<Made, String>,
    ms: f64,
}

/// A drawing made: its recipe and strokes.
#[derive(Clone)]
struct Drawn {
    recipe: Value,
    strokes: Strokes,
    inks: Option<Arc<Vec<Color32>>>,
    extra: Option<Value>,
    layers: usize,
    process: Option<Value>,
    ms: f64,
}

/// One try of the strip: the recipe as it was last left, and the last drawing made of it.
#[derive(Clone)]
struct Try {
    recipe: Value,
    drawn: Option<Drawn>,
}

const TRIES: usize = 8;
/// Measuring devices' placements and the sides each takes (`_gesture_studies/devices.py`).
const PLACES: [&str; 4] = ["over", "under", "margin", "beside"];

fn sides(place: &str) -> Option<&'static [&'static str]> {
    match place {
        "margin" => Some(&["bottom", "top", "left", "right"]),
        "beside" => Some(&["right", "bottom"]),
        _ => None,
    }
}

#[allow(non_snake_case)]
fn DEFAULT_SIZE(place: &str) -> f64 {
    if place == "margin" { 22.0 } else { 60.0 }
}
/// Drawings kept by recipe, so going back to values already drawn shows at once.
const CACHE: usize = 24;
/// How long a stale Python request may run before a newer one stops it.
const STALE_AFTER: Duration = Duration::from_millis(1000);
const PAPER: Color32 = Color32::from_rgb(0xFF, 0xFC, 0xF0);
const INK: Color32 = Color32::from_rgb(0x10, 0x0F, 0x0F);
const BED: (f64, f64) = (300.0, 218.0);

pub struct Bench {
    kind: Kind,
    /// The generator this bench draws (its kind's module, or the generic bench's).
    module: String,
    /// The generic bench's instrument, and what its rows' pickers choose from.
    generic: Option<generic::Generic>,
    /// The Synthesis bench's instrument.
    pub syn: Option<synthesis::Synthesis>,
    /// The Magnetic field's magnets and corners (the generic bench's rows do its other params).
    mag: Option<magnetic::Magnetic>,
    /// An instrument of its own inside the generic bench (Mosca, Second Reading: `bench_instrument.rs`).
    inst: Option<Box<dyn instrument::Instrument>>,
    catalog: crate::server::Catalog,
    /// The recipe the controls show now.
    recipe: Value,
    /// The controls' rows and values (rebuilt when the recipe changes from outside the rows).
    rows: Vec<Param>,
    fields: DialogFields,
    locks: Vec<Param>,
    lock_fields: DialogFields,
    /// The drawing shown (the controls' recipe unless one is being drawn).
    shown: Option<Drawn>,
    /// The strip, newest first, and the try the controls edit.
    tries: VecDeque<Try>,
    cur: usize,
    cache: VecDeque<Drawn>,
    /// The newest request sent, whether its answer is still out, and since when.
    sent: u64,
    waiting: bool,
    since: Option<Instant>,
    /// The drawing thread, started on the first pass (it needs the window's context to wake it): its id (to stop its
    /// Python request), the request it is drawing now (0: none) and the oldest one still worth drawing.
    jobs: Option<Sender<Job>>,
    done: Option<Receiver<Done>>,
    thread: Option<ThreadId>,
    running: Arc<AtomicU64>,
    latest: Arc<AtomicU64>,
    /// The running request as last seen and since when; the last one stopped.
    watched: (u64, Instant),
    stopped: u64,
    /// The last drawing asked for was cancelled (the status says so until the next request).
    cancelled: bool,
    /// A request made before the thread started.
    queued: bool,
    /// A kept layer this bench was opened from (Keep still makes a new layer).
    pub origin: Option<String>,
    /// Gesture Studies: every study of the door's catalog and the library entries for the pickers.
    studies: Vec<Value>,
    library: Value,
    /// Gesture Studies' measuring devices (the door's catalogue, in its order), their rows and values, and each
    /// device's last spec while it is off (turned on again, it comes back as it was).
    devices: Vec<Value>,
    dev_rows: Vec<(String, Vec<Param>)>,
    dev_fields: DialogFields,
    dev_memory: std::collections::HashMap<String, Value>,
    /// The Measure and Locks sections, open or closed.
    measure_open: bool,
    locks_open: bool,
    dice: u64,
    pub note: String,
    /// The readout last written to the status bar: it is written again only when it changes, so a refusal the
    /// document answers (a Keep Python refuses) stays readable.
    said: String,
    error: Option<String>,
    kept: u32,
}

/// The thread that draws: Territory in Rust, Gesture Studies through the door. Newest request wins: requests older
/// than `latest` are skipped, and `running` names the one being drawn.
fn worker(ctx: egui::Context, running: Arc<AtomicU64>, latest: Arc<AtomicU64>) -> (Sender<Job>, Receiver<Done>, ThreadId) {
    let (jobs, inbox) = channel::<Job>();
    let (report, done) = channel::<Done>();
    let handle = std::thread::Builder::new()
        .name("axibridge-bench".into())
        .spawn(move || {
            while let Ok(mut job) = inbox.recv() {
                while let Ok(newer) = inbox.try_recv() {
                    job = newer;
                }
                if job.id < latest.load(Ordering::SeqCst) {
                    continue;
                }
                running.store(job.id, Ordering::SeqCst);
                let start = std::time::Instant::now();
                let result = match job.kind {
                    Kind::Territory => Ok(Made { strokes: Arc::new(territory::run(&Recipe::from_json(&job.recipe))), inks: None, extra: None, layers: 1, process: None }),
                    Kind::Gesture => gesture_strokes(&job.recipe),
                    Kind::Generic | Kind::Synthesis => engine::generate(&job.module, &job.recipe).map(made),
                };
                running.store(0, Ordering::SeqCst);
                let ms = start.elapsed().as_secs_f64() * 1000.0;
                if report.send(Done { id: job.id, recipe: job.recipe, result, ms }).is_err() {
                    return;
                }
                ctx.request_repaint();
                ctx.send_viewport_cmd(egui::ViewportCommand::RequestPaintWhileHidden);
            }
        })
        .expect("bench thread");
    let id = handle.thread().id();
    (jobs, done, id)
}

/// A study through the door, as strokes in the bed's millimetres: the study's frame fitted onto
/// the bed the way a kept layer is placed (landscape). Each stroke takes the ink the source's
/// preview runs give it (the study's own inks, the devices' measure inks).
fn gesture_strokes(recipe: &Value) -> Result<Made, String> {
    engine::generate("gesture_studies", &gesture_params(recipe)).map(made)
}

/// The engine's drawing as the bench keeps it.
fn made(d: engine::Drawing) -> Made {
    Made { strokes: d.strokes, inks: d.inks, extra: d.extra, layers: d.layers, process: d.process }
}

/// The gesture bench's recipe as the source's params: the study (the whole snapshot) and the values.
fn gesture_params(recipe: &Value) -> Value {
    let mut p = Map::new();
    p.insert("study".into(), recipe.get("study").cloned().unwrap_or(Value::Null));
    p.insert("values".into(), recipe.get("values").cloned().unwrap_or_else(|| json!({})));
    for k in ["library", "pins", "devices"] {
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
    pub fn open(kind: Kind, module: &str, params: Option<&Value>, origin: Option<String>, modules: &crate::server::Modules, catalog: &crate::server::Catalog) -> Bench {
        let mut b = Bench {
            kind,
            module: if kind == Kind::Generic { module.to_owned() } else { kind.module().to_owned() },
            generic: None,
            syn: None,
            mag: None,
            inst: None,
            catalog: catalog.clone(),
            recipe: Value::Null,
            rows: Vec::new(),
            fields: DialogFields::new(),
            locks: Vec::new(),
            lock_fields: DialogFields::new(),
            shown: None,
            tries: VecDeque::new(),
            cur: 0,
            cache: VecDeque::new(),
            sent: 0,
            waiting: false,
            since: None,
            jobs: None,
            done: None,
            thread: None,
            running: Arc::new(AtomicU64::new(0)),
            latest: Arc::new(AtomicU64::new(0)),
            watched: (0, Instant::now()),
            stopped: 0,
            cancelled: false,
            queued: false,
            origin,
            studies: Vec::new(),
            library: Value::Null,
            devices: Vec::new(),
            dev_rows: Vec::new(),
            dev_fields: DialogFields::new(),
            dev_memory: std::collections::HashMap::new(),
            measure_open: false,
            locks_open: false,
            dice: std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(7, |d| d.as_nanos() as u64) | 1,
            note: String::new(),
            said: String::new(),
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
            Kind::Synthesis => {
                b.recipe = synthesis::Synthesis::recipe(params);
                b.syn = Some(synthesis::Synthesis::new(None));
            }
            Kind::Generic => {
                if engine::engine_of(module) == "python" {
                    axibridge_document::door::start();
                }
                let (mut g, mut recipe) = generic::Generic::new(module, modules, params);
                if module == "magnetic_field" {
                    // The magnets and corners have their own instrument; the form shows the field's other params.
                    b.mag = Some(magnetic::Magnetic::default());
                    g.quiet = true;
                }
                if params.is_none()
                    && let (Some(m), Some(o)) = (modules.sources.get(module), recipe.as_object_mut())
                {
                    // A new bench starts on a fresh seed, as a new layer does.
                    crate::form::roll_seed(&m.schema, o, &mut b.dice);
                }
                b.inst = instrument::for_module(module, params, &recipe);
                if b.inst.as_ref().is_some_and(|i| !i.rows()) {
                    g.quiet = true;
                }
                b.recipe = recipe;
                b.generic = Some(g);
            }
        }
        let keeps = if kind == Kind::Synthesis { "Keep makes a new group" } else { "Keep makes a new layer" };
        b.note = if b.origin.is_some() { format!("Reopened from a kept layer · {keeps}") } else { keeps.into() };
        b.rebuild();
        b.begin();
        b
    }

    /// The first try, once there is a recipe (Gesture Studies has one when the door's catalog arrives).
    fn begin(&mut self) {
        if self.tries.is_empty() && !self.recipe.is_null() {
            self.tries.push_front(Try { recipe: self.recipe.clone(), drawn: None });
            self.cur = 0;
        }
        self.send();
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
        self.devices = gs.get("devices").and_then(Value::as_array).cloned().unwrap_or_default();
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
            Kind::Synthesis => {
                if let Some(y) = self.syn.as_mut() {
                    y.rebuild(&self.recipe);
                }
            }
            Kind::Generic => {
                if let Some(g) = self.generic.as_mut() {
                    g.rebuild(&self.recipe, &self.catalog);
                    for (key, param, default) in g.lock_rows() {
                        lock_fields.set(key.as_str(), FieldValue::Bool(self.lock_fields.bool(&key).unwrap_or(default)));
                        self.locks.push(param);
                    }
                }
            }
        }
        self.lock_fields = lock_fields;
        self.rebuild_devices();
    }

    /// The Measure section's rows from the recipe's `devices`: per device a box, and while it is on its placement,
    /// its side (margin and beside) and the controls the catalogue shows for it.
    fn rebuild_devices(&mut self) {
        self.dev_rows.clear();
        self.dev_fields = DialogFields::new();
        if self.kind != Kind::Gesture {
            return;
        }
        let on = self.recipe.get("devices").and_then(Value::as_array).cloned().unwrap_or_default();
        for entry in &self.devices {
            let Some(id) = entry.get("id").and_then(Value::as_str) else { continue };
            let label = entry.get("label").and_then(Value::as_str).unwrap_or(id).to_owned();
            let slow = entry.get("slow").and_then(Value::as_str).filter(|s| !s.is_empty());
            let spec = on.iter().find(|d| d.get("id").and_then(Value::as_str) == Some(id));
            let mut rows = Vec::new();
            let key = format!("dev:{id}");
            let mut toggle = Param::new(key.clone(), Label::from(if slow.is_some() { format!("{label} (slow)") } else { label.clone() }), ParamKind::bool(false));
            if let Some(doc) = entry.get("doc").and_then(Value::as_str) {
                toggle = toggle.tooltip(Label::from(slow.map_or_else(|| doc.to_owned(), |s| format!("{doc} ({s})"))));
            }
            rows.push(toggle);
            self.dev_fields.set(key.as_str(), FieldValue::Bool(spec.is_some()));
            if let Some(spec) = spec {
                let place = spec.get("place").and_then(Value::as_str).unwrap_or("over").to_owned();
                let places = PLACES.iter().map(|p| ((*p).to_owned(), Label::from(*p))).collect();
                rows.push(Param::new(format!("dev:{id}:place"), Label::from("Placement"), ParamKind::choice(places, None)));
                self.dev_fields.set(format!("dev:{id}:place").as_str(), FieldValue::Text(place.clone()));
                if let Some(sides) = sides(&place) {
                    let side = spec.get("side").and_then(Value::as_str).unwrap_or(sides[0]).to_owned();
                    let opts = sides.iter().map(|x| ((*x).to_owned(), Label::from(format!("{place}, {x}")))).collect();
                    rows.push(Param::new(format!("dev:{id}:side"), Label::from("Side"), ParamKind::choice(opts, None)));
                    self.dev_fields.set(format!("dev:{id}:side").as_str(), FieldValue::Text(side));
                }
                for p in entry.get("shown").and_then(Value::as_array).into_iter().flatten() {
                    let Some(name) = p.get("name").and_then(Value::as_str) else { continue };
                    let lab = Label::from(p.get("label").and_then(Value::as_str).unwrap_or(name).to_owned());
                    let k = format!("dev:{id}:{name}");
                    let v = spec.get(name).or_else(|| entry.get("default").and_then(|d| d.get(name))).or_else(|| p.get("default")).cloned().unwrap_or(Value::Null);
                    let row = match p.get("type").and_then(Value::as_str).unwrap_or("") {
                        ty @ ("int" | "float") => {
                            let lo = p.get("min").and_then(Value::as_f64).unwrap_or(0.0);
                            let hi = p.get("max").and_then(Value::as_f64).unwrap_or(lo + 1.0);
                            let x = v.as_f64().unwrap_or(lo).clamp(lo, hi);
                            self.dev_fields.set(k.as_str(), FieldValue::Number(x));
                            Param::new(k, lab, ParamKind::range(lo, hi, x, SliderScale::Linear)).decimals(if ty == "int" { 0 } else { 2 })
                        }
                        "bool" => {
                            self.dev_fields.set(k.as_str(), FieldValue::Bool(v.as_bool().unwrap_or(false)));
                            Param::new(k, lab, ParamKind::bool(false))
                        }
                        "choice" => {
                            let opts = p.get("choices").and_then(Value::as_array).into_iter().flatten().filter_map(Value::as_str).map(|c| (c.to_owned(), Label::from(c.to_owned()))).collect();
                            self.dev_fields.set(k.as_str(), FieldValue::Text(v.as_str().unwrap_or("").to_owned()));
                            Param::new(k, lab, ParamKind::choice(opts, None))
                        }
                        _ => {
                            // `drawn_by`: straight rules, or a hand of the library.
                            let mut opts = vec![(String::new(), Label::from("straight (machine)"))];
                            for h in self.library.get("hand").and_then(Value::as_array).into_iter().flatten() {
                                let Some(hid) = h.get("id").and_then(Value::as_str) else { continue };
                                let hl = h.get("label").and_then(Value::as_str).filter(|l| !l.is_empty()).unwrap_or(hid);
                                opts.push((hid.to_owned(), Label::from(hl.to_owned())));
                            }
                            self.dev_fields.set(k.as_str(), FieldValue::Text(v.as_str().unwrap_or("").to_owned()));
                            Param::new(k, lab, ParamKind::choice(opts, None))
                        }
                    };
                    rows.push(row);
                }
            }
            self.dev_rows.push((id.to_owned(), rows));
        }
    }

    /// The devices the Measure rows show now, in the catalogue's order (`None`: unchanged).
    fn read_devices(&mut self) -> Option<Value> {
        let on = self.recipe.get("devices").and_then(Value::as_array).cloned().unwrap_or_default();
        let mut out = Vec::new();
        for entry in &self.devices {
            let Some(id) = entry.get("id").and_then(Value::as_str) else { continue };
            let current = on.iter().find(|d| d.get("id").and_then(Value::as_str) == Some(id)).cloned();
            if !self.dev_fields.bool(&format!("dev:{id}")).unwrap_or(false) {
                if let Some(c) = current {
                    self.dev_memory.insert(id.to_owned(), c);
                }
                continue;
            }
            let Some(mut spec) = current.clone() else {
                out.push(self.dev_memory.get(id).cloned().or_else(|| entry.get("default").cloned()).unwrap_or_else(|| json!({"id": id})));
                continue;
            };
            let default = entry.get("default").cloned().unwrap_or(Value::Null);
            if let Some(FieldValue::Text(place)) = self.dev_fields.get(&format!("dev:{id}:place")).cloned()
                && Some(place.as_str()) != spec.get("place").and_then(Value::as_str)
            {
                // A new placement: the catalogue's side and size where it is the device's own, else the first side.
                let o = spec.as_object_mut().expect("a spec is an object");
                o.insert("place".into(), json!(place));
                o.remove("side");
                o.remove("size");
                if let Some(sides) = sides(&place) {
                    let own = default.get("place").and_then(Value::as_str) == Some(place.as_str());
                    o.insert("side".into(), if own { default.get("side").cloned().unwrap_or(json!(sides[0])) } else { json!(sides[0]) });
                    o.insert("size".into(), if own { default.get("size").cloned().unwrap_or(json!(DEFAULT_SIZE(&place))) } else { json!(DEFAULT_SIZE(&place)) });
                }
                out.push(spec);
                continue;
            }
            if let Some(FieldValue::Text(side)) = self.dev_fields.get(&format!("dev:{id}:side")) {
                spec["side"] = json!(side);
            }
            for p in entry.get("shown").and_then(Value::as_array).into_iter().flatten() {
                let Some(name) = p.get("name").and_then(Value::as_str) else { continue };
                let ty = p.get("type").and_then(Value::as_str).unwrap_or("");
                match (ty, self.dev_fields.get(&format!("dev:{id}:{name}"))) {
                    ("int", Some(f)) => {
                        if let Some(v) = num(Some(f)) {
                            spec[name] = json!(v.round() as i64);
                        }
                    }
                    ("float", Some(f)) => {
                        if let Some(v) = num(Some(f)) {
                            spec[name] = json!((v * 1000.0).round() / 1000.0);
                        }
                    }
                    ("bool", Some(FieldValue::Bool(b))) => spec[name] = json!(b),
                    (_, Some(FieldValue::Text(t))) => spec[name] = json!(t),
                    _ => {}
                }
            }
            out.push(spec);
        }
        let now = if out.is_empty() { Value::Null } else { Value::Array(out) };
        let was = self.recipe.get("devices").cloned().filter(|v| v.as_array().is_some_and(|a| !a.is_empty())).unwrap_or(Value::Null);
        (now != was).then_some(now)
    }

    /// A device's line under its rows: why it drew nothing, from the drawing shown (when it is this recipe's).
    fn device_note(&self, id: &str) -> Option<String> {
        let d = self.shown.as_ref().filter(|d| d.recipe == self.recipe && !self.waiting)?;
        let note = d.extra.as_ref()?.get("devices")?.as_array()?.iter().find(|n| n.get("id").and_then(Value::as_str) == Some(id))?;
        if let Some(e) = note.get("error").and_then(Value::as_str) {
            return Some(format!("Could not draw here: {e}"));
        }
        if note.get("inks").and_then(Value::as_u64) == Some(0) {
            let entry = self.devices.iter().find(|e| e.get("id").and_then(Value::as_str) == Some(id))?;
            return entry.get("empty").and_then(Value::as_str).map(String::from);
        }
        let secs = note.get("seconds").and_then(Value::as_f64).unwrap_or(0.0);
        (secs >= 2.0).then(|| format!("took {secs:.0} s on this drawing"))
    }

    /// Whether Keep makes a group: measuring devices on, measurements the study draws itself, or a voices study (one
    /// document layer per voice), as the web bench decides.
    fn keeps_group(&self, d: &Drawn) -> bool {
        let devices = d.recipe.get("devices").and_then(Value::as_array).is_some_and(|a| !a.is_empty());
        let roles = d.extra.as_ref().and_then(|e| e.get("measure_roles")).and_then(Value::as_array).is_some_and(|a| !a.is_empty());
        self.kind == Kind::Synthesis || (self.kind == Kind::Gesture && (devices || roles || d.layers > 1))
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
            Kind::Generic => self.generic.as_ref().map_or_else(|| self.recipe.clone(), |g| g.read(&self.recipe)),
            Kind::Synthesis => self.recipe.clone(),
        }
    }

    /// Asks the thread for the recipe's drawing (the newest request wins); the current try takes the recipe.
    fn send(&mut self) {
        if self.recipe.is_null() {
            return;
        }
        if let Some(t) = self.tries.get_mut(self.cur) {
            t.recipe = self.recipe.clone();
        }
        if self.inst.as_ref().is_some_and(|i| !i.ready(&self.recipe)) {
            // Nothing to draw yet (Mosca before a recording is chosen).
            self.waiting = false;
            self.since = None;
            return;
        }
        // Anything still out is stale now.
        self.sent += 1;
        self.latest.store(self.sent, Ordering::SeqCst);
        self.error = None;
        self.cancelled = false;
        let known = self.cache.iter().find(|d| d.recipe == self.recipe).cloned().or_else(|| {
            self.tries.iter().filter_map(|t| t.drawn.clone()).find(|d| d.recipe == self.recipe)
        });
        if let Some(d) = known {
            // A recipe already drawn shows at once.
            self.land(d);
            self.waiting = false;
            self.since = None;
            return;
        }
        self.waiting = true;
        self.since = Some(Instant::now());
        match &self.jobs {
            Some(jobs) => {
                let _ = jobs.send(Job { id: self.sent, kind: self.kind, module: self.module.clone(), recipe: self.recipe.clone() });
            }
            None => self.queued = true,
        }
    }

    /// The drawing `d` lands: shown, and the current try's thumbnail when it is that try's recipe.
    fn land(&mut self, d: Drawn) {
        if let Some(t) = self.tries.get_mut(self.cur).filter(|t| t.recipe == d.recipe) {
            t.drawn = Some(d.clone());
        }
        self.shown = Some(d);
    }

    fn receive(&mut self, ctx: &egui::Context) {
        if self.jobs.is_none() {
            let (jobs, done, thread) = worker(ctx.clone(), self.running.clone(), self.latest.clone());
            self.jobs = Some(jobs);
            self.done = Some(done);
            self.thread = Some(thread);
            if std::mem::take(&mut self.queued) {
                self.send();
            }
        }
        let Some(rx) = self.done.as_ref() else { return };
        let got: Vec<Done> = rx.try_iter().collect();
        for d in got {
            match d.result {
                Ok(made) => {
                    let drawn = Drawn { recipe: d.recipe, strokes: made.strokes, inks: made.inks, extra: made.extra, layers: made.layers, process: made.process, ms: d.ms };
                    self.cache.retain(|x| x.recipe != drawn.recipe);
                    self.cache.push_front(drawn.clone());
                    self.cache.truncate(CACHE);
                    if d.id == self.sent {
                        self.land(drawn);
                        self.waiting = false;
                        self.since = None;
                    }
                }
                Err(e) => {
                    if d.id == self.sent && e != axibridge_document::door::INTERRUPTED {
                        self.waiting = false;
                        self.since = None;
                        self.error = Some(e);
                    }
                }
            }
        }
        // A Python request a newer one made stale is stopped once it has run a while, so the newer one does not wait
        // for it (never mid-drag: a dial's run of requests would restart Python again and again).
        let now = self.running.load(Ordering::SeqCst);
        if now != self.watched.0 {
            self.watched = (now, Instant::now());
        }
        let held = ctx.input(|i| i.pointer.any_down());
        if self.uses_door() && self.waiting && now != 0 && now < self.sent && now != self.stopped && !held && self.watched.1.elapsed() > STALE_AFTER {
            if let Some(thread) = self.thread {
                axibridge_document::door::interrupt(thread);
            }
            self.stopped = now;
        }
    }

    /// A jump (dice, seed steps, a typed seed, another study): a new try at the front of the strip, or the try that
    /// already has this recipe.
    fn jump(&mut self, recipe: Value) {
        // A try left before it ever drew (a slow study picked and passed over) leaves no empty thumbnail.
        if self.tries.len() > 1 && self.tries.get(self.cur).is_some_and(|t| t.drawn.is_none() && t.recipe != recipe) {
            self.tries.remove(self.cur);
            self.cur = 0;
        }
        match self.tries.iter().position(|t| t.recipe == recipe) {
            Some(at) => self.cur = at,
            None => {
                self.tries.push_front(Try { recipe: recipe.clone(), drawn: None });
                self.tries.truncate(TRIES);
                self.cur = 0;
            }
        }
        self.recipe = recipe;
        self.rebuild();
        self.send();
    }

    /// Goes to try `at` as it was last left (Back, a thumbnail).
    fn select(&mut self, at: usize) {
        let Some(t) = self.tries.get(at) else { return };
        self.cur = at;
        self.recipe = t.recipe.clone();
        self.rebuild();
        self.send();
    }

    /// An edit from the rows: the current try changes in place, unless the edit is a jump (a typed seed, another
    /// study).
    fn edited(&mut self, r: Value) {
        if self.is_jump(&r) {
            self.jump(r);
            return;
        }
        let rebuild = r.get("study") != self.recipe.get("study") || r.get("fill") != self.recipe.get("fill") || self.kind == Kind::Synthesis;
        self.recipe = r;
        if rebuild {
            self.rebuild();
        }
        self.send();
    }

    fn is_jump(&self, r: &Value) -> bool {
        // A study's seed that its values leave out is its default (the first edit from the rows writes it in).
        let default_seed = |v: &Value| {
            let id = v.get("study").and_then(|s| s.get("id"));
            self.studies.iter().find(|s| s.get("id") == id).and_then(|s| s.get("defaults")).and_then(|d| d.get("seed")).and_then(Value::as_f64)
        };
        let seed = |v: &Value| match self.kind {
            Kind::Territory => v.get("seed").and_then(Value::as_f64),
            Kind::Gesture => v.get("values").and_then(|x| x.get("seed")).and_then(Value::as_f64).or_else(|| default_seed(v)),
            Kind::Generic => v.get("seed").and_then(Value::as_f64),
            Kind::Synthesis => v.pointer("/score/seed").and_then(Value::as_f64),
        };
        let study = |v: &Value| v.get("study").and_then(|s| s.get("id")).cloned();
        study(r) != study(&self.recipe) || (seed(r).is_some() && seed(r) != seed(&self.recipe))
    }

    /// Cancel: stops the drawing being made. The current try goes back to its last drawing; a try that never drew
    /// is dropped, and the controls go back to the drawing shown.
    fn cancel(&mut self) {
        if !self.waiting {
            return;
        }
        if self.uses_door()
            && let Some(thread) = self.thread
        {
            axibridge_document::door::interrupt(thread);
        }
        self.sent += 1;
        self.latest.store(self.sent, Ordering::SeqCst);
        self.waiting = false;
        self.since = None;
        let back = match self.tries.get(self.cur).and_then(|t| t.drawn.clone()) {
            Some(d) => Some(d),
            None if self.tries.len() > 1 => {
                self.tries.remove(self.cur);
                let shown = self.shown.as_ref().map(|d| d.recipe.clone());
                self.cur = self.tries.iter().position(|t| Some(&t.recipe) == shown.as_ref()).unwrap_or(0);
                self.tries.get(self.cur).and_then(|t| t.drawn.clone()).or_else(|| self.shown.clone())
            }
            None => None,
        };
        match back {
            Some(d) => {
                if let Some(t) = self.tries.get_mut(self.cur) {
                    t.recipe = d.recipe.clone();
                }
                self.recipe = d.recipe.clone();
                self.shown = Some(d);
                self.cancelled = true;
            }
            None => self.error = Some("cancelled; change a control to draw again".into()),
        }
        self.rebuild();
    }

    /// What is being drawn, for the badge: the study's name, or the seed.
    fn pending_name(&self) -> String {
        match self.kind {
            Kind::Gesture => self.recipe.get("study").and_then(|s| s.get("label")).and_then(Value::as_str).unwrap_or("the study").to_owned(),
            Kind::Territory => format!("seed {}", self.recipe.get("seed").and_then(Value::as_i64).unwrap_or(0)),
            Kind::Synthesis => self.recipe.pointer("/score/label").and_then(Value::as_str).unwrap_or("the score").to_owned(),
            Kind::Generic => {
                let g = self.generic.as_ref();
                match g.and_then(|g| Some((g.axis.as_ref()?.key.clone(), g.axis_value(&self.recipe)?))) {
                    Some((key, v)) => format!("{} at {key} {}", self.title(), crate::layer_form::short(v, 2)),
                    None => match self.recipe.get("seed").and_then(Value::as_i64) {
                        Some(seed) => format!("{} seed {seed}", self.title()),
                        None => self.title(),
                    },
                }
            }
        }
    }

    /// What an instrument reads of the bench now.
    fn at(&self) -> instrument::At<'_> {
        let shown = self.shown.as_ref();
        instrument::At {
            recipe: &self.recipe,
            landed: shown.is_some_and(|d| d.recipe == self.recipe) && !self.waiting,
            waiting: self.waiting,
            strokes: shown.filter(|d| d.recipe == self.recipe).map(|d| d.strokes.as_slice()),
        }
    }

    /// Python's last progress report of what the bench waits for: a score operation, an instrument's task, the drawing.
    fn progress(&self) -> Option<axibridge_document::door::Progress> {
        let syn = self.syn.as_ref().and_then(|y| y.task.as_ref()).map(|t| t.thread);
        let inst = self.inst.as_ref().and_then(|i| i.task()).and_then(|t| t.2);
        let drawing = if self.waiting { self.thread } else { None };
        status::of(&[syn, inst, drawing])
    }

    /// An instrument's answer, as the bench's own controls answer.
    fn asked(&mut self, asked: instrument::Asked) {
        match asked {
            instrument::Asked::Edited(r) if r != self.recipe => self.edited(r),
            instrument::Asked::Jump(r) => self.jump(r),
            _ => {}
        }
    }

    /// The bench's name: its instrument's, or the generator's for the generic bench.
    pub fn title(&self) -> String {
        match &self.generic {
            Some(g) => g.label.clone(),
            None => self.kind.title().to_owned(),
        }
    }

    /// Whether this bench draws through the Python door (its stale requests are stopped there).
    fn uses_door(&self) -> bool {
        match self.kind {
            Kind::Gesture | Kind::Synthesis => true,
            Kind::Generic => engine::engine_of(&self.module) == "python",
            Kind::Territory => false,
        }
    }

    /// Play: the next step of the time axis once the step shown has landed; stops at the axis's end.
    fn tick_play(&mut self) {
        let Some(g) = self.generic.as_ref().filter(|g| g.playing) else { return };
        if self.waiting || self.error.is_some() {
            if self.error.is_some() {
                self.generic.as_mut().expect("generic").playing = false;
            }
            return;
        }
        let (Some(a), Some(v)) = (g.axis.clone(), g.axis_value(&self.recipe)) else { return };
        if v >= a.hi {
            self.generic.as_mut().expect("generic").playing = false;
            return;
        }
        let r = g.with_axis(&self.recipe, v + a.step());
        self.recipe = r;
        self.send();
    }

    /// The transport moved the axis to `v` (the current try changes in place).
    fn scrub(&mut self, v: f64) {
        let Some(g) = self.generic.as_ref() else { return };
        let r = g.with_axis(&self.recipe, v);
        if r != self.recipe {
            self.recipe = r;
            self.send();
        }
    }

    fn elapsed(&self) -> f64 {
        self.since.map_or(0.0, |t| t.elapsed().as_secs_f64())
    }

    /// The bench for `ui.inspect` (`workbench`).
    pub fn report(&self) -> Value {
        json!({
            "kind": if self.kind == Kind::Generic { "generic" } else { self.kind.module() },
            "module": self.module,
            "engine": engine::engine_of(&self.module),
            "axis": self.generic.as_ref().and_then(|g| g.axis.as_ref()).map(|a| json!({"key": a.key, "lo": a.lo, "hi": a.hi})),
            "step": self.generic.as_ref().and_then(|g| g.axis_value(&self.recipe)),
            "playing": self.generic.as_ref().is_some_and(|g| g.playing),
            "seed": match self.kind { Kind::Generic | Kind::Territory => self.recipe.get("seed").cloned(), Kind::Gesture => self.recipe.get("values").and_then(|v| v.get("seed")).cloned(), Kind::Synthesis => self.recipe.pointer("/score/seed").cloned() },
            "synthesis": self.syn.as_ref().map(|y| json!({
                "catalogue": y.catalogue.is_some(),
                "task": y.task.as_ref().map(|t| json!({"label": t.label, "elapsed": t.since.elapsed().as_secs_f64()})),
                "error": y.error,
                "ripple": y.ripple,
                "group": y.group,
                "layers": self.recipe.pointer("/score/layers").and_then(Value::as_array).map(|l| l.iter().filter_map(|x| x.get("id").cloned()).collect::<Vec<_>>()),
                "locked": synthesis::locked_ids(self.recipe.get("score").unwrap_or(&Value::Null)),
                "held": self.recipe.pointer("/score/decisions/bench/held").cloned(),
                "devices": self.recipe.pointer("/score/devices").and_then(Value::as_array).map_or(0, Vec::len),
                "label": self.recipe.pointer("/score/label"),
            })),
            "process": self.shown.as_ref().and_then(|d| d.process.clone()),
            "magnetic": self.mag.as_ref().map(|m| json!({
                "selected": m.selected,
                "on_screen": m.on_screen,
                "magnets": self.recipe.get("magnets"),
                "stored": self.recipe.get("presets").and_then(Value::as_array).map_or(0, |a| a.iter().filter(|c| !c.is_null()).count()),
                "mix_active": self.recipe.get("mix_active"),
            })),
            "instrument": self.inst.as_ref().map(|i| i.report(&self.at())),
            "progress": self.progress().map(|p| json!({"frac": p.frac, "msg": p.msg, "line": status::line(&p)})),
            "waiting": self.waiting,
            "elapsed": self.elapsed(),
            "drawing": self.waiting.then(|| self.pending_name()),
            "study": self.recipe.get("study").and_then(|s| s.get("id")),
            "tries": self.tries.len(),
            "devices": self.recipe.get("devices").and_then(Value::as_array).map_or(0, Vec::len),
            "keeps_group": self.shown.as_ref().is_some_and(|d| self.keeps_group(d)),
            "current": self.cur,
            "drawn": self.tries.iter().map(|t| t.drawn.is_some()).collect::<Vec<_>>(),
            "error": self.error,
        })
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
                self.jump(r.to_json());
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
                self.jump(r);
            }
            Kind::Synthesis => {
                // A new sheet seed: the same structure played again; locked layers keep their lines.
                let mut r = self.recipe.clone();
                r["score"]["seed"] = json!(1 + crate::form::random_below(&mut self.dice, 99_999));
                self.jump(r);
            }
            Kind::Generic => {
                let Some(g) = self.generic.as_ref() else { return };
                let locks = self.lock_fields.clone();
                let mut dice = self.dice;
                let r = g.surprise(&self.read(), &|k| locks.bool(&format!("lock:{k}")).unwrap_or(false), &mut || crate::form::random_below(&mut dice, 1_000_000) as f64 / 1_000_000.0);
                self.dice = dice;
                self.jump(r);
            }
        }
    }

    /// Whether the controls have a seed (a Gesture Studies study may have none: Seed − / + are then off).
    fn has_seed(&self) -> bool {
        match self.kind {
            Kind::Territory => true,
            Kind::Gesture => self
                .recipe
                .get("study")
                .and_then(|s| s.get("controls"))
                .and_then(Value::as_array)
                .is_some_and(|cs| cs.iter().any(|c| c.get("key").or_else(|| c.get("path")).and_then(Value::as_str) == Some("seed"))),
            Kind::Generic => self.inst.as_ref().and_then(|i| i.seeded()).unwrap_or_else(|| self.generic.as_ref().is_some_and(generic::Generic::has_seed)),
            Kind::Synthesis => true,
        }
    }

    fn step_seed(&mut self, by: f64) {
        if !self.has_seed() {
            return;
        }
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
            Kind::Generic => {
                if let Some(g) = self.generic.as_ref() {
                    r = g.step_seed(&r, by as i64);
                }
            }
            Kind::Synthesis => {
                let s = r.pointer("/score/seed").and_then(Value::as_i64).unwrap_or(0);
                r["score"]["seed"] = json!((s + by as i64).max(0));
            }
        }
        self.jump(r);
    }

    /// Back: the try before the current one, as it was last left.
    fn back(&mut self) {
        self.select(self.cur + 1);
    }

    /// The shown drawing is the controls' recipe and can be kept.
    fn keepable(&self) -> bool {
        self.shown.as_ref().is_some_and(|t| t.recipe == self.recipe)
            && !self.waiting
            && !self.syn.as_ref().is_some_and(|y| y.task.is_some())
            && self.inst.as_ref().is_none_or(|i| i.task().is_none() && i.keep_blocked(&self.at()).is_none())
    }

    /// The badge's title and seconds while something is pending: a score operation first, else the drawing.
    fn pending(&self) -> Option<(String, f64)> {
        if let Some(t) = self.syn.as_ref().and_then(|y| y.task.as_ref()) {
            return Some((format!("{}…", t.label), t.since.elapsed().as_secs_f64()));
        }
        if let Some((label, secs, _)) = self.inst.as_ref().and_then(|i| i.task()) {
            return Some((label, secs));
        }
        self.waiting.then(|| (format!("Drawing {}…", self.pending_name()), self.elapsed()))
    }

    /// Keep: the request and its body. One stored change through the document (or the engine), one undo step: a new
    /// layer, or a group (Gesture Studies with devices, its own measurements or voices: `/api/gesture-studies/keep`).
    fn keep_request(&self) -> Option<(&'static str, Value, bool)> {
        let t = self.shown.as_ref()?;
        if self.kind == Kind::Synthesis {
            return Some(("/api/synthesis/keep", json!({"params": t.recipe}), true));
        }
        if self.keeps_group(t) {
            let mut p = gesture_params(&t.recipe);
            if let Some(o) = p.as_object_mut() {
                o.remove("library");
                o.remove("pins");
            }
            return Some(("/api/gesture-studies/keep", json!({"params": p}), true));
        }
        Some(("/api/layers/generate", self.keep_body()?, false))
    }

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
            Kind::Generic | Kind::Synthesis => t.recipe.clone(),
        };
        if let Some(body) = self.inst.as_ref().and_then(|i| i.keep_body(&self.module, &params)) {
            return Some(body);
        }
        Some(json!({"module": self.module, "params": params}))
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
        if self.uses_door()
            && self.shown.is_none()
            && let axibridge_document::door::Status::Down(why) = axibridge_document::door::status()
        {
            return format!("{} waits for Python: {why}", self.title());
        }
        let what = match &self.shown {
            Some(t) => {
                let seed = match self.kind {
                    Kind::Territory => t.recipe.get("seed").and_then(Value::as_i64).unwrap_or(0),
                    Kind::Gesture => t.recipe.get("values").and_then(|v| v.get("seed")).and_then(Value::as_i64).unwrap_or(0),
                    Kind::Generic => t.recipe.get("seed").and_then(Value::as_i64).unwrap_or(0),
                    Kind::Synthesis => t.recipe.pointer("/score/seed").and_then(Value::as_i64).unwrap_or(0),
                };
                let step = match self.generic.as_ref().and_then(|g| Some((g.axis.clone()?, g.axis_value(&t.recipe)?))) {
                    Some((a, v)) => format!("{} {} · ", a.key, crate::layer_form::short(v, 2)),
                    None => String::new(),
                };
                let by = if self.kind == Kind::Generic { if engine::engine_of(&self.module) == "rust" { " · Rust" } else { " · Python" } } else { "" };
                format!("{step}seed {seed} · {:.1} m ink · {} strokes · {:.0} ms{by}", ink_mm(&t.strokes) / 1000.0, t.strokes.len(), t.ms)
            }
            None => String::new(),
        };
        if let Some(t) = self.syn.as_ref().and_then(|y| y.task.as_ref()) {
            let stage = status::of(&[Some(t.thread)]).map(|p| format!(" · {}", status::line(&p))).unwrap_or_default();
            return format!("{}… {:.0} s{stage} · Cancel or Escape stops it", t.label, t.since.elapsed().as_secs_f64());
        }
        if let Some(e) = self.syn.as_ref().and_then(|y| y.error.as_ref()) {
            return e.clone();
        }
        if let Some((label, secs, thread)) = self.inst.as_ref().and_then(|i| i.task()) {
            let stage = status::of(&[thread]).map(|p| format!(" · {}", status::line(&p))).unwrap_or_default();
            return format!("{label} {secs:.0} s{stage} · Cancel or Escape stops it");
        }
        if self.waiting {
            let stage = self.progress().map(|p| format!(" · {}", status::line(&p))).unwrap_or_default();
            return format!("drawing {}… {:.0} s{stage} · Cancel or Escape stops it", self.pending_name(), self.elapsed());
        }
        let what = self.inst.as_ref().and_then(|i| i.readout(&self.at(), &what)).unwrap_or(what);
        if self.cancelled {
            return format!("drawing cancelled · {what}");
        }
        what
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
    /// Opens a bench: on the lead selected layer when it is a generator's (its own bench, or the generic one), else
    /// a new `kind` (Territory when none is named).
    pub fn open_bench(&mut self, kind: Option<Kind>) {
        // The lead layer; with a group selected instead (as after a group keep), its first member.
        let lead = self.selected.last().and_then(|at| self.layers.get(*at)).or_else(|| {
            let gid = self.groups_selected.last()?;
            self.layers.iter().find(|l| l.group_id.as_deref() == Some(gid.as_str()))
        });
        let had_lead = lead.is_some();
        let from_layer = lead.and_then(|l| {
            let generator = l.source.generator.as_deref()?;
            let k = Kind::bench_for(generator)?;
            (kind.is_none() || kind == Some(k)).then(|| (k, generator.to_owned(), l.source.params.clone().unwrap_or_default(), l.id.clone(), l.group_id.clone()))
        });
        let bench = match (from_layer, kind) {
            (Some((k, module, params, id, group)), _) => {
                let mut b = Bench::open(k, &module, Some(&Value::Object(params)), Some(id), &self.modules, &self.catalog);
                // A member of a kept synthesis group: Replace group swaps that group.
                if let Some(y) = b.syn.as_mut() {
                    y.group = group;
                }
                b
            }
            (None, Some(k)) => Bench::open(k, k.module(), None, None, &self.modules, &self.catalog),
            (None, None) => Bench::open(Kind::Territory, "territory", None, None, &self.modules, &self.catalog),
        };
        self.status = match (&bench.origin, had_lead) {
            (Some(_), _) => format!("{} bench, reopened from the selected layer", bench.title()),
            (None, true) => format!("{} bench (the selected layer was not made by a generator)", bench.title()),
            (None, false) => format!("{} bench", bench.title()),
        };
        self.bench_ws = Some(Box::new(bench));
    }

    /// A new bench of `kind`, whatever is selected: New Layer's choice of a generator that has a bench.
    pub fn open_new_bench(&mut self, kind: Kind) {
        self.open_module_bench(kind.module());
    }

    /// A new bench for the generator `module`: its own instrument, else the generic bench.
    pub fn open_module_bench(&mut self, module: &str) {
        let Some(kind) = Kind::bench_for(module) else {
            self.status = format!("{module} is drawn on the canvas; it has no bench");
            return;
        };
        let bench = Bench::open(kind, module, None, None, &self.modules, &self.catalog);
        self.status = format!("{} bench", bench.title());
        self.bench_ws = Some(Box::new(bench));
    }
}

/// Shows the bench in the window's body: the stage (drawing, strip) and the controls' column.
pub fn show(ui: &mut Ui, scene: &mut Scene) {
    let Some(bench) = scene.bench_ws.as_mut() else { return };
    bench.receive(ui.ctx());
    bench.tick_play();
    if let Some(mut inst) = bench.inst.take() {
        let asked = inst.tick(ui.ctx(), &bench.at());
        bench.inst = Some(inst);
        bench.asked(asked);
    }
    if let Some(y) = bench.syn.as_mut() {
        let had = y.catalogue.is_some();
        y.want_catalogue(ui.ctx());
        let asked = y.poll(&bench.recipe);
        let arrived = !had && y.catalogue.is_some();
        match asked {
            synthesis::Asked::Edited(r) => bench.edited(r),
            synthesis::Asked::Jump(r) => bench.jump(r),
            synthesis::Asked::Nothing if arrived => bench.rebuild(),
            synthesis::Asked::Nothing => {}
        }
    }
    if bench.kind == Kind::Gesture && bench.studies.is_empty() && bench.gesture_catalog() {
        bench.rebuild();
        bench.begin();
    }
    let playing = bench.generic.as_ref().is_some_and(|g| g.playing);
    if bench.pending().is_some() || playing || (bench.kind == Kind::Gesture && bench.studies.is_empty()) {
        ui.ctx().request_repaint_after(std::time::Duration::from_millis(120));
    }
    let full = ui.max_rect();
    ui.painter().rect_filled(full, 0.0, ui.visuals().extreme_bg_color);
    let column = 320.0;
    let stage = Rect::from_min_max(full.min, egui::pos2(full.max.x - column, full.max.y));
    let side = Rect::from_min_max(egui::pos2(full.max.x - column, full.min.y), full.max);
    ui.painter().rect_filled(side, 0.0, ui.visuals().panel_fill);
    let mut keep = false;
    let mut replace: Option<String> = None;
    let mut close = false;
    let mut pick: Option<usize> = None;
    let mut cancel = false;
    // ---- the stage: the drawing, the strip of tries under it
    // The paper and the strip of tries under it are one block, centred in the stage with even margins; the strip
    // takes the paper's width and left edge.
    let strip_h = 118.0;
    let gap = 16.0;
    let margin = 24.0;
    // A time axis has its transport between the drawing and the strip.
    let axis = bench.generic.as_ref().and_then(|g| g.axis.clone());
    let band_h = bench.inst.as_ref().map_or(0.0, |i| i.band_height());
    let axis = if band_h > 0.0 { None } else { axis };
    let transport_h = if band_h > 0.0 { band_h } else if axis.is_some() { 40.0 } else { 0.0 };
    let room = Rect::from_min_max(stage.min + vec2(margin, margin), stage.max - vec2(margin, margin + strip_h + gap + transport_h));
    let fitted = fit(room, BED.0 / BED.1);
    let block_h = fitted.height() + gap + strip_h + transport_h;
    let top = stage.min.y + ((stage.height() - block_h) / 2.0).max(margin);
    let paper = Rect::from_min_size(egui::pos2(stage.center().x - fitted.width() / 2.0, top), fitted.size());
    let painter = ui.painter_at(stage);
    painter.rect_filled(paper, 0.0, PAPER);
    let shown = bench.shown.clone();
    if let Some(t) = &shown {
        paint(&painter, paper, &t.strokes, t.inks.as_deref().map(Vec::as_slice), if t.recipe == bench.recipe && !bench.waiting { 1.0 } else { 0.45 }, 1);
    }
    let stage = bench.progress();
    if let Some((title, secs)) = bench.pending() {
        // The drawing below is the last one: a veil fades it, and a badge says what is being drawn and for how long.
        painter.rect_filled(paper, 0.0, PAPER.gamma_multiply(0.72));
        let elapsed = format!("{secs:.0} s");
        let under = if shown.is_some() { "the faded drawing is the previous one" } else { "" };
        let font = egui::FontId::proportional(17.0);
        let small = egui::FontId::proportional(12.0);
        let galley = ui.painter().layout_no_wrap(title.clone(), font.clone(), Color32::WHITE);
        let w = (galley.size().x + 40.0).max(260.0).min(paper.width() - 20.0);
        let badge = Rect::from_center_size(paper.center(), vec2(w, if stage.is_some() { 136.0 } else { 112.0 }));
        painter.rect_filled(badge, 8.0, Color32::from_rgba_unmultiplied(0x10, 0x0F, 0x0F, 235));
        painter.text(badge.center_top() + vec2(0.0, 14.0), egui::Align2::CENTER_TOP, title, font, Color32::WHITE);
        painter.text(badge.center_top() + vec2(0.0, 40.0), egui::Align2::CENTER_TOP, format!("{elapsed} · {under}").trim_end_matches(" · ").to_owned(), small, Color32::from_gray(200));
        if let Some(p) = &stage {
            status::paint(&painter, badge, p);
        }
        let mut inner = ui.new_child(egui::UiBuilder::new().max_rect(Rect::from_center_size(badge.center_bottom() - vec2(0.0, 26.0), vec2(96.0, 30.0))));
        inner.vertical_centered(|ui| {
            if Button::new("Cancel").id_salt("bench-cancel").show(ui).clicked() {
                cancel = true;
            }
        });
    }
    // The magnets on the sheet, placed and edited there (the Magnetic field).
    if let Some(m) = bench.mag.as_mut()
        && let Some(r) = m.stage(ui, paper, &bench.recipe)
    {
        bench.edited(r);
    }
    if let Some(mut inst) = bench.inst.take() {
        let at = bench.at();
        let mut asked = inst.stage(ui, paper, &at);
        if band_h > 0.0 && matches!(asked, instrument::Asked::Nothing) {
            asked = inst.band(ui, Rect::from_min_size(egui::pos2(paper.min.x, paper.max.y + 8.0), vec2(paper.width(), transport_h - 8.0)), &at);
        }
        bench.inst = Some(inst);
        bench.asked(asked);
    }
    if let Some(a) = &axis {
        transport(ui, bench, a, Rect::from_min_size(egui::pos2(paper.min.x, paper.max.y + 8.0), vec2(paper.width(), transport_h - 8.0)));
    }
    let strip = Rect::from_min_max(egui::pos2(paper.min.x, paper.max.y + gap + transport_h), egui::pos2(paper.max.x, paper.max.y + gap + transport_h + strip_h - 6.0));
    painter.text(strip.left_top(), egui::Align2::LEFT_TOP, "Recent tries", egui::FontId::proportional(12.0), ui.visuals().weak_text_color());
    let tw = 128.0;
    for (i, t) in bench.tries.iter().enumerate() {
        let cell = Rect::from_min_size(strip.min + vec2(i as f32 * (tw + 10.0), 18.0), vec2(tw, strip_h - 30.0));
        if cell.max.x > strip.max.x {
            break;
        }
        let p = fit(cell, BED.0 / BED.1);
        painter.rect_filled(p, 0.0, PAPER);
        match &t.drawn {
            Some(d) => paint(&painter, p, &d.strokes, d.inks.as_deref().map(Vec::as_slice), 0.8, 3),
            None => {
                painter.text(p.center(), egui::Align2::CENTER_CENTER, "…", egui::FontId::proportional(16.0), Color32::from_gray(120));
            }
        }
        let current = i == bench.cur;
        if current {
            painter.rect_stroke(p.expand(2.0), 0.0, Stroke::new(2.0, ui.visuals().selection.bg_fill), egui::StrokeKind::Outside);
        }
        let resp = ui.interact(p, ui.make_persistent_id(("bench-try", i)), egui::Sense::click());
        if resp.clicked() && !current {
            pick = Some(i);
        }
    }
    // ---- the column: title, seed and dice, the controls, locks, Keep
    scene.modlib.watch();
    let presets_lib = scene.modlib.lib.clone();
    let mut ui_side = ui.new_child(egui::UiBuilder::new().max_rect(side.shrink2(vec2(12.0, 10.0))));
    egui::ScrollArea::vertical().id_salt("bench-column").show(&mut ui_side, |ui| {
        ui.label(egui::RichText::new(bench.title()).strong().size(16.0));
        Text::new(bench.note.clone()).shade(Shade::Faint).show(ui);
        ui.add_space(6.0);
        ui.horizontal(|ui| {
            let can = bench.keepable();
            let group = bench.shown.as_ref().is_some_and(|d| bench.keeps_group(d));
            if Button::new(if group { "Keep as group" } else { "Keep as layer" }).id_salt("bench-keep").enabled(can).show(ui).clicked() {
                keep = true;
            }
            if Button::new("Close").id_salt("bench-close").show(ui).clicked() {
                close = true;
            }
        });
        if let Some(gid) = bench.syn.as_ref().and_then(|y| y.group.clone())
            && Button::new("Replace group").id_salt("bench-replace").enabled(bench.keepable()).show(ui).clicked()
        {
            replace = Some(gid);
        }
        if bench.kept > 0 {
            Text::new(format!("kept {} layer(s) from this bench", bench.kept)).shade(Shade::Faint).show(ui);
        }
        ui.add_space(6.0);
        let seeded = bench.has_seed();
        ui.horizontal(|ui| {
            if Button::new("Seed −").id_salt("bench-prev").enabled(seeded).show(ui).clicked() {
                bench.step_seed(-1.0);
            }
            if Button::new("Seed +").id_salt("bench-next").enabled(seeded).show(ui).clicked() {
                bench.step_seed(1.0);
            }
            if Button::new("Surprise").id_salt("bench-surprise").enabled(bench.inst.as_ref().and_then(|i| i.seeded()) != Some(false)).show(ui).clicked() {
                bench.surprise();
            }
            if Button::new("Back").id_salt("bench-back").show(ui).clicked() {
                bench.back();
            }
        });
        ui.add_space(4.0);
        presets::row(ui, bench, &presets_lib);
        if bench.kind == Kind::Synthesis {
            let played = bench.shown.as_ref().filter(|d| d.recipe == bench.recipe).and_then(|d| d.extra.as_ref()).and_then(|e| e.get("synthesis")).cloned();
            let recipe = bench.recipe.clone();
            let Bench { syn, dice, .. } = &mut **bench;
            let mut asked = syn.as_mut().map_or(synthesis::Asked::Nothing, |y| y.show(ui, &recipe, played.as_ref(), dice));
            ui.add_space(8.0);
            if let (synthesis::Asked::Nothing, Some(y)) = (&asked, syn.as_mut()) {
                asked = y.show_measure(ui, &recipe);
            }
            match asked {
                synthesis::Asked::Edited(r) => bench.edited(r),
                synthesis::Asked::Jump(r) => bench.jump(r),
                synthesis::Asked::Nothing => {}
            }
        } else if bench.kind == Kind::Generic {
            // An instrument of its own first (the Magnetic field's magnets and corners), then the schema's rows.
            if let Some(mut inst) = bench.inst.take() {
                let asked = inst.column(ui, &bench.at());
                let rows = inst.rows();
                bench.inst = Some(inst);
                bench.asked(asked);
                ui.add_space(8.0);
                if !rows {
                    return;
                }
            }
            if let Some(m) = bench.mag.as_mut() {
                let recipe = bench.recipe.clone();
                if let Some(r) = m.column(ui, &recipe) {
                    bench.edited(r);
                    bench.rebuild();
                }
                ui.add_space(8.0);
            }
            let Bench { generic, dice, .. } = &mut **bench;
            let changed = generic.as_mut().is_some_and(|g| g.show_rows(ui, dice));
            if changed {
                let r = bench.read();
                if r != bench.recipe {
                    bench.edited(r);
                }
            }
            if let Some(process) = bench.shown.as_ref().filter(|d| d.recipe == bench.recipe).and_then(|d| d.process.clone()) {
                ui.add_space(6.0);
                Text::new("This step").shade(Shade::Muted).show(ui);
                for line in generic::Generic::process_lines(&process) {
                    Text::new(line).shade(Shade::Faint).show(ui);
                }
                if let Some(g) = bench.generic.as_mut() {
                    ui.add_space(4.0);
                    trace::show(ui, &process, &mut g.trace_metric);
                }
            }
        } else if !bench.rows.is_empty() {
            // One layout for every slider, whatever its label's length: the label and the value on one line, the
            // slider across the column under them.
            let changed = ParamRows::new(Label::from("Bench"), &bench.rows, Bind::bound(&mut bench.fields))
                .seed(Bind::bound(&mut bench.dice))
                .sliders(SliderFieldLayout::Stacked)
                .show(ui)
                .changed;
            if changed {
                let r = bench.read();
                if r != bench.recipe {
                    bench.edited(r);
                }
            }
        } else {
            Text::new(bench.readout()).shade(Shade::Faint).show(ui);
        }
        if bench.kind == Kind::Gesture && !bench.devices.is_empty() {
            ui.add_space(8.0);
            let n = bench.recipe.get("devices").and_then(Value::as_array).map_or(0, Vec::len);
            let mut changed = false;
            let rows = bench.dev_rows.clone();
            let notes: Vec<Option<String>> = rows.iter().map(|(id, r)| if r.len() > 1 { bench.device_note(id) } else { None }).collect();
            let Bench { measure_open, dev_fields, .. } = &mut **bench;
            let _ = Section::new(Label::from("Measure")).id_salt("bench-measure").open(Bind::bound(measure_open)).controls(|ui, _| {
                Text::new(format!("{n} on")).shade(Shade::Muted).show(ui);
            }).show(ui, |ui, _| {
                Text::new("Measuring devices drawn on the sheet; Keep puts each on a layer of its own.").shade(Shade::Faint).show(ui);
                for ((id, rows), note) in rows.iter().zip(&notes) {
                    // The device's box alone, so every box lines up; then its placement and controls while it is on.
                    changed |= ParamRows::new(Label::from(format!("Measure {id}")), &rows[..1], Bind::bound(&mut *dev_fields)).show(ui).changed;
                    if rows.len() > 1 {
                        changed |= ParamRows::new(Label::from(format!("Measure {id} settings")), &rows[1..], Bind::bound(&mut *dev_fields))
                            .sliders(SliderFieldLayout::Stacked)
                            .show(ui)
                            .changed;
                    }
                    if let Some(note) = note {
                        Text::new(note.clone()).shade(Shade::Muted).show(ui);
                    }
                }
            });
            if changed && let Some(devices) = bench.read_devices() {
                let mut r = bench.recipe.clone();
                if let Some(o) = r.as_object_mut() {
                    if devices.is_null() {
                        o.remove("devices");
                    } else {
                        o.insert("devices".into(), devices);
                    }
                }
                bench.edited(r);
                bench.rebuild_devices();
            }
        }
        if !bench.locks.is_empty() {
            ui.add_space(8.0);
            let n = bench.locks.iter().filter(|p| bench.lock_fields.bool(&p.key).unwrap_or(false)).count();
            let Bench { locks_open, locks, lock_fields, .. } = &mut **bench;
            let _ = Section::new(Label::from("Locks")).id_salt("bench-locks").open(Bind::bound(locks_open)).controls(|ui, _| {
                Text::new(format!("{n} locked")).shade(Shade::Muted).show(ui);
            }).show(ui, |ui, _| {
                Text::new("Surprise leaves these as they are.").shade(Shade::Faint).show(ui);
                let _ = ParamRows::new(Label::from("Bench locks"), locks, Bind::bound(lock_fields)).show(ui);
            });
        }
    });
    if let Some(at) = pick {
        bench.select(at);
    }
    let escape = ui.input(|i| i.key_pressed(egui::Key::Escape)) && !craft::ui::runtime::windows::WindowHost::of(ui.ctx()).typing();
    // Escape stops a drawing being made, or what an instrument has pending (a stroke being drawn, play); with none,
    // it closes the bench.
    let escape = if escape && bench.pending().is_none() && bench.inst.as_mut().is_some_and(|i| i.cancel()) {
        false
    } else if escape && bench.pending().is_some() {
        cancel = true;
        false
    } else {
        escape
    };
    if cancel && !bench.syn.as_mut().is_some_and(|y| y.cancel()) && !bench.inst.as_mut().is_some_and(|i| i.task().is_some() && i.cancel()) {
        bench.cancel();
    }
    let readout = bench.readout();
    let mut request = if keep && bench.keepable() { bench.keep_request() } else { None };
    if let (Some(gid), true) = (replace, bench.keepable())
        && let Some(("/api/synthesis/keep", mut body, _)) = bench.keep_request()
    {
        body["replace"] = json!(gid);
        request = Some(("/api/synthesis/keep", body, true));
    }
    if let Some((path, body, group)) = request {
        bench.kept += 1;
        if group {
            // The answer's own word replaces this: "kept as a group", or Python's reason for refusing.
            scene.call("POST", path, body, "kept as a group", Pick::Group);
            scene.status = "keeping as a group…".into();
        } else {
            scene.call("POST", path, body, "layer added", Pick::Layer);
            scene.status = "kept as a new layer".into();
        }
    } else if close || escape {
        scene.bench_ws = None;
        scene.status = "bench closed".into();
    } else if !readout.is_empty() && readout != bench.said {
        scene.status = readout.clone();
        bench.said = readout;
    }
}

/// The time axis's transport under the drawing: Play or Pause, a step back and on, and the scrub. Moving it edits the
/// current try in place (the step is part of what Keep keeps).
fn transport(ui: &mut Ui, bench: &mut Bench, axis: &generic::Axis, rect: Rect) {
    let now = bench.generic.as_ref().and_then(|g| g.axis_value(&bench.recipe)).unwrap_or(axis.lo);
    let playing = bench.generic.as_ref().is_some_and(|g| g.playing);
    let mut child = ui.new_child(egui::UiBuilder::new().max_rect(rect));
    let mut to: Option<f64> = None;
    let mut toggle = false;
    child.horizontal(|ui| {
        if Button::new(if playing { "Pause" } else { "Play" }).id_salt("bench-play").show(ui).clicked() {
            toggle = true;
        }
        if Button::new("Step −").id_salt("bench-step-back").show(ui).clicked() {
            to = Some(now - axis.step());
        }
        if Button::new("Step +").id_salt("bench-step-on").show(ui).clicked() {
            to = Some(now + axis.step());
        }
        let row = Param::new("axis", Label::from(axis.key.replace('_', " ")), ParamKind::range(axis.lo, axis.hi, now, SliderScale::Linear)).decimals(if axis.integer { 0 } else { 2 });
        let mut fields = DialogFields::new();
        fields.set("axis", FieldValue::Number(now));
        let rows = [row];
        if ParamRows::new(Label::from("Bench transport"), &rows, Bind::bound(&mut fields)).show(ui).changed
            && let Some(v) = num(fields.get("axis"))
        {
            to = Some(if axis.integer { v.round() } else { v });
        }
    });
    if let Some(g) = bench.generic.as_mut() {
        if toggle {
            g.playing = !g.playing;
            // Playing from the end starts again from the start.
            if g.playing && now >= axis.hi {
                to = Some(axis.lo);
            }
        }
        if to.is_some() && !toggle {
            g.playing = false;
        }
    }
    if let Some(v) = to {
        bench.scrub(v);
    }
}

/// The largest rect of aspect `a` (width / height) centred in `r`.
fn fit(r: Rect, a: f64) -> Rect {
    let a = a as f32;
    let (w, h) = if r.width() / r.height() > a { (r.height() * a, r.height()) } else { (r.width(), r.width() / a) };
    Rect::from_center_size(r.center(), vec2(w, h))
}

/// The strokes on `paper` (the bed's millimetres), every `every`-th point, each in its ink where `inks` names one.
fn paint(painter: &egui::Painter, paper: Rect, strokes: &[Vec<P2>], inks: Option<&[Color32]>, alpha: f32, every: usize) {
    let k = paper.width() / BED.0 as f32;
    let width = (0.3 * k).clamp(0.6, 1.6);
    for (at, s) in strokes.iter().enumerate() {
        let color = inks.and_then(|c| c.get(at)).copied().unwrap_or(INK).gamma_multiply(alpha);
        let n = s.len();
        let pts: Vec<Pos2> = s.iter().enumerate().filter(|(i, _)| i % every == 0 || *i == n - 1).map(|(_, p)| paper.min + vec2(p[0] as f32 * k, p[1] as f32 * k)).collect();
        if pts.len() > 1 {
            painter.add(egui::Shape::line(pts, Stroke::new(width, color)));
        }
    }
}
