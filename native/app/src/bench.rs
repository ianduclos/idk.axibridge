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
#[path = "bench_linedraw.rs"]
pub mod linedraw;
#[path = "bench_status.rs"]
pub mod status;
#[path = "bench_trace.rs"]
pub mod trace;
#[path = "bench_gesture.rs"]
pub mod gesture;
#[path = "bench_hand_drift.rs"]
pub mod hand_drift;
#[path = "bench_dial.rs"]
pub mod dial;
#[path = "bench_finishes.rs"]
pub mod finishes;

use crate::Scene;
use generic::Generic;
use crate::server::Pick;
use axibridge_engine::territory::{self, DIALS, Recipe};
use craft::behavior::IconId;
use craft::ui::buttons::{Button, IconButton, ToggleButton};
use craft::ui::choice::Checkbox;
use craft::ui::primitives::IconSpec;
use craft::ui::sections::{HeaderStrength, TitleRow};
use craft::ui::text::NumberField;
use craft::ui::contract::{Bind, Props as _, Show as _, ShowContainer as _};
use craft::ui::display::{Shade, Text};
use craft::ui::pickers::Select;
use craft::ui::patterns::form_dialogs::{DialogFields, FieldValue, Param, ParamKind, ParamRows};
use craft::ui::runtime::env::Label;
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

/// Whether a generator is a bench (the web's bench category, and every instrument of this app's own). The old New
/// Layer browser listed these under Benches; the catalogue (`library.rs`) lists the Module Library's Bench category.
#[allow(dead_code)]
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
    /// A surface on the selected layers' closed shapes (`bench_finishes.rs`).
    Finishes,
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
            Kind::Finishes => axibridge_engine::finish::MODULE,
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
            axibridge_engine::finish::MODULE => Some(Kind::Finishes),
            _ => None,
        }
    }

    fn title(self) -> &'static str {
        match self {
            Kind::Territory => "Territory",
            Kind::Gesture => "Gesture Studies",
            Kind::Generic => "Bench",
            Kind::Synthesis => "Synthesis",
            Kind::Finishes => "Finishes",
        }
    }
}

/// A drawing asked of the bench's thread.
struct Job {
    id: u64,
    kind: Kind,
    module: String,
    recipe: Value,
    /// What a finish is drawn on.
    ground: Option<Arc<finishes::Ground>>,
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
    /// Which engine drew it ("rust" or "python") and, for a voices study, each voice's name and ink.
    engine: &'static str,
    voices: Vec<(String, Color32)>,
    /// The drawing as the canvas's renderer takes it (Finishes, whose pens' real widths matter).
    gpu: Option<Arc<crate::lines::Geometry>>,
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
    engine: &'static str,
    voices: Vec<(String, Color32)>,
    /// The drawing as the canvas's renderer takes it (Finishes, whose pens' real widths matter).
    gpu: Option<Arc<crate::lines::Geometry>>,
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
/// The most strokes the kept drawings hold together (the newest always stays).
const CACHE_STROKES: usize = 400_000;
/// How long a stale Python request may run before a newer one stops it.
const STALE_AFTER: Duration = Duration::from_millis(1000);
/// The ink of a stroke with none of its own: the document canvas's (`canvas.rs`).
const INK: Color32 = Color32::from_rgb(0x26, 0x24, 0x1f);
const BED: (f64, f64) = (300.0, 218.0);

pub struct Bench {
    kind: Kind,
    /// The generator this bench draws (its kind's module, or the generic bench's).
    module: String,
    /// The generic bench's instrument, and what its rows' pickers choose from.
    generic: Option<generic::Generic>,
    /// The Finishes bench's shapes, inks and stage.
    pub fin: Option<finishes::Finishes>,
    /// The Synthesis bench's instrument.
    pub syn: Option<synthesis::Synthesis>,
    /// The Magnetic field's magnets and corners (the generic bench's rows do its other params).
    mag: Option<magnetic::Magnetic>,
    /// An instrument of its own inside the generic bench (Mosca, Second Reading: `bench_instrument.rs`).
    inst: Option<Box<dyn instrument::Instrument>>,
    /// Hand Drift's route, line and regimes (in place of the generic bench's form).
    hd: Option<hand_drift::HandDrift>,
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
    /// Gesture Studies: the instrument's rows (`bench_gesture.rs`), every study of the door's catalog and the library
    /// entries for the pickers.
    gs: gesture::Rows,
    studies: Vec<Value>,
    library: Value,
    /// Gesture Studies' measuring devices (the door's catalogue, in its order), their rows and values, and each
    /// device's last spec while it is off (turned on again, it comes back as it was).
    devices: Vec<Value>,
    dev_rows: Vec<(String, Vec<Param>)>,
    dev_fields: DialogFields,
    dev_memory: std::collections::HashMap<String, Value>,
    /// The Measure section, open or closed.
    measure_open: bool,
    /// The tries column beside the paper, open or folded (J10 B, J5).
    tries_open: bool,
    /// The document drawn faintly under the try (J11 B).
    ghost: bool,
    /// The dial groups open or folded, by group (Territory's Drawing and Density).
    groups_open: std::collections::HashMap<String, bool>,
    /// Where the shell's icon controls were drawn on the last pass (`ui.inspect`'s `workbench.controls`), and each
    /// row's lock drawn on it (`workbench.locks`).
    drawn: std::collections::BTreeMap<&'static str, Rect>,
    lock_at: Vec<(String, Rect)>,
    dice: u64,
    pub note: String,
    /// The readout last written to the status bar: it is written again only when it changes, so a refusal the
    /// document answers (a Keep Python refuses) stays readable.
    said: String,
    error: Option<String>,
    kept: u32,
    /// The next send draws even what the instrument holds back (`Asked::Redraw`).
    forced: bool,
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
                    Kind::Territory => Ok(Made { strokes: Arc::new(territory::run(&Recipe::from_json(&job.recipe))), inks: None, extra: None, layers: 1, process: None, engine: "rust", voices: Vec::new(), gpu: None }),
                    Kind::Gesture => gesture_strokes(&job.recipe),
                    Kind::Finishes => job.ground.as_deref().ok_or_else(|| "no shapes to draw on".to_owned()).and_then(|g| finishes::draw(&job.recipe, g)).map(|d| Made {
                        strokes: Arc::new(d.strokes),
                        inks: Some(Arc::new(d.inks)),
                        extra: Some(d.report),
                        layers: axibridge_engine::finish::INKS,
                        process: None,
                        engine: "rust",
                        voices: Vec::new(),
                        gpu: Some(d.geometry),
                    }),
                    Kind::Generic | Kind::Synthesis => {
                        let stale = || job.id < latest.load(Ordering::SeqCst);
                        engine::generate_until(&job.module, &job.recipe, &stale).map(made)
                    }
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
    Made { strokes: d.strokes, inks: d.inks, extra: d.extra, layers: d.layers, process: d.process, engine: d.engine, voices: d.voices, gpu: None }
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
            fin: None,
            syn: None,
            mag: None,
            inst: None,
            hd: None,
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
            gs: gesture::Rows::default(),
            studies: Vec::new(),
            library: Value::Null,
            devices: Vec::new(),
            dev_rows: Vec::new(),
            dev_fields: DialogFields::new(),
            dev_memory: std::collections::HashMap::new(),
            measure_open: false,
            tries_open: true,
            ghost: false,
            groups_open: std::collections::HashMap::new(),
            drawn: std::collections::BTreeMap::new(),
            lock_at: Vec::new(),
            dice: std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(7, |d| d.as_nanos() as u64) | 1,
            note: String::new(),
            said: String::new(),
            error: None,
            kept: 0,
            forced: false,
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
            // Its shapes and first recipe come with it (`Bench::finish`).
            Kind::Finishes => {}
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
                if module == "hand_drift" {
                    b.hd = Some(hand_drift::HandDrift::default());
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
        let keeps = if matches!(kind, Kind::Synthesis | Kind::Finishes) { "Keep makes a new group" } else { "Keep makes a new layer" };
        b.note = keeps.into();
        b.rebuild();
        b.begin();
        b
    }

    /// A Finishes bench on its shapes, starting from `recipe`.
    fn finish(fin: finishes::Finishes, recipe: Value, origin: Option<String>, modules: &crate::server::Modules, catalog: &crate::server::Catalog) -> Bench {
        let mut b = Bench::open(Kind::Finishes, Kind::Finishes.module(), None, origin, modules, catalog);
        b.fin = Some(fin);
        b.recipe = recipe;
        // The mark size suits the shapes: Surprise leaves it unless it is unlocked.
        b.lock_fields.set(dial::lock_key("mark").as_str(), FieldValue::Bool(true));
        b.rebuild();
        b.begin();
        b
    }

    /// Width over height of what the stage shows.
    fn aspect(&self) -> f64 {
        self.fin.as_ref().map_or(BED.0 / BED.1, finishes::Finishes::aspect)
    }

    /// The kept group a bench was reopened from (Synthesis, Finishes).
    fn kept_group(&self) -> Option<String> {
        self.syn.as_ref().and_then(|y| y.group.clone()).or_else(|| self.fin.as_ref().and_then(|f| f.group.clone()))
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
                // The web bench's two groups (J7 B): Drawing, then Density with its fill style and the dials that only
                // act once Density is up. Each dial has its lock on its line (J9 B); the seed is the seed row's.
                let r = Recipe::from_json(&self.recipe);
                for (group, density) in [("Drawing", false), ("Density", true)] {
                    let open = *self.groups_open.entry(group.to_owned()).or_insert(true);
                    let gk = crate::form::group_key(group);
                    self.fields.set(gk.as_str(), FieldValue::Bool(open));
                    self.rows.push(crate::form::group_header(group));
                    for d in DIALS.iter().filter(|d| (d.sub || d.key == "density") == density) {
                        if r.v8 && matches!(d.key, "planes" | "mutate") {
                            continue;
                        }
                        let v = r.get(d.key).clamp(d.lo, d.hi);
                        let places = if d.key == "ink" { 0 } else { 2 };
                        let row = Param::new(d.key, Label::from(d.label), ParamKind::range(d.lo, d.hi, v, SliderScale::Linear)).decimals(places);
                        self.rows.push(dial::locked(row, Some(places), Some(Label::from(d.note))).visible_when(gk.clone(), true));
                        self.fields.set(d.key, FieldValue::Number(v));
                        if d.key == "density" {
                            // The fill style on its own line, aligned with the dials (Ian's note on J7).
                            let fills = vec![("grown".to_owned(), Label::from("Grown fields (Version 10)")), ("v8".to_owned(), Label::from("Version 8 planes"))];
                            self.rows.push(Param::new("fill", Label::from("Fill"), ParamKind::choice(fills, None)).visible_when(gk.clone(), true));
                            self.fields.set("fill", FieldValue::Text(if r.v8 { "v8" } else { "grown" }.into()));
                        }
                    }
                }
                for (key, label) in std::iter::once(("seed", "Seed")).chain(DIALS.iter().map(|d| (d.key, d.label))) {
                    let key = dial::lock_key(key);
                    self.locks.push(Param::new(key.clone(), Label::from(label), ParamKind::bool(false)));
                    lock_fields.set(key.as_str(), FieldValue::Bool(self.lock_fields.bool(&key).unwrap_or(false)));
                }
            }
            Kind::Gesture => {
                if !self.gesture_catalog() {
                    self.lock_fields = lock_fields;
                    return;
                }
                let (fields, locks) = self.gs.rebuild(&self.recipe, &self.studies, &self.library);
                self.fields = fields;
                for (lk, label) in locks {
                    self.locks.push(Param::new(lk.clone(), Label::from(label), ParamKind::bool(false)));
                    lock_fields.set(lk.as_str(), FieldValue::Bool(self.lock_fields.bool(&lk).unwrap_or(false)));
                }
            }
            Kind::Synthesis => {
                if let Some(y) = self.syn.as_mut() {
                    y.rebuild(&self.recipe);
                }
            }
            Kind::Finishes => {
                if let Some(f) = self.fin.as_ref() {
                    (self.rows, self.fields) = f.rows(&self.recipe);
                    for (key, label) in std::iter::once(("seed", "Seed")).chain(axibridge_engine::finish::Finish::of(&self.recipe).unwrap_or(axibridge_engine::finish::Finish::Grown).dials().iter().map(|d| (d.key, d.label))) {
                        let key = dial::lock_key(key);
                        self.locks.push(Param::new(key.clone(), Label::from(label), ParamKind::bool(false)));
                        lock_fields.set(key.as_str(), FieldValue::Bool(self.lock_fields.bool(&key).unwrap_or(false)));
                    }
                }
            }
            Kind::Generic => {
                if let Some(g) = self.generic.as_mut() {
                    for (key, param, default) in g.lock_rows() {
                        lock_fields.set(key.as_str(), FieldValue::Bool(self.lock_fields.bool(&key).unwrap_or(default)));
                        self.locks.push(param);
                    }
                    let held = lock_fields.clone();
                    g.rebuild(&self.recipe, &self.catalog, &|k| held.bool(&dial::lock_key(k)));
                }
            }
        }
        // The locks the rows draw start as the bench holds them.
        for p in &self.locks {
            if let Some(on) = lock_fields.bool(&p.key) {
                self.fields.set(p.key.as_str(), FieldValue::Bool(on));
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
        matches!(self.kind, Kind::Synthesis | Kind::Finishes) || (self.kind == Kind::Gesture && (devices || roles || d.layers > 1))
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
            Kind::Gesture => self.gs.read(&self.recipe, &self.fields, &self.studies),
            Kind::Generic => self.generic.as_ref().map_or_else(|| self.recipe.clone(), |g| g.read(&self.recipe)),
            Kind::Synthesis => self.recipe.clone(),
            Kind::Finishes => self.fin.as_ref().map_or_else(|| self.recipe.clone(), |f| f.read(&self.recipe, &self.fields)),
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
        if !self.forced && self.inst.as_ref().is_some_and(|i| !i.ready(&self.recipe)) {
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
                let _ = jobs.send(Job { id: self.sent, kind: self.kind, module: self.module.clone(), recipe: self.recipe.clone(), ground: self.fin.as_ref().map(|f| f.ground.clone()) });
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
                    let drawn = Drawn { recipe: d.recipe, strokes: made.strokes, inks: made.inks, extra: made.extra, layers: made.layers, process: made.process, ms: d.ms, engine: made.engine, voices: made.voices, gpu: made.gpu };
                    self.cache.retain(|x| x.recipe != drawn.recipe);
                    self.cache.push_front(drawn.clone());
                    self.cache.truncate(CACHE);
                    // Dense drawings (a finish with fine pens) are kept by what they weigh, not by their number.
                    let mut weight = 0;
                    let fits = self.cache.iter().take_while(|d| {
                        weight += d.strokes.len();
                        weight <= CACHE_STROKES
                    });
                    let fits = fits.count().max(1);
                    self.cache.truncate(fits);
                    if d.id == self.sent {
                        self.land(drawn);
                        self.waiting = false;
                        self.since = None;
                    } else if self.kind == Kind::Finishes && self.waiting {
                        // On the way of a drag: the hand is ahead by a drawing or two, and still sees it follow. (Keep
                        // waits for the recipe's own.)
                        self.shown = Some(drawn);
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
        let shown = |v: &Value| gesture::active(v.get("study").unwrap_or(&Value::Null), v.get("values").and_then(Value::as_object).unwrap_or(&Map::new()));
        let rebuild = r.get("study") != self.recipe.get("study") || r.get("fill") != self.recipe.get("fill") || self.kind == Kind::Synthesis
            // An ink row shows its pen's colour and width.
            || (self.kind == Kind::Finishes && r.get("inks") != self.recipe.get("inks"))
            || (self.kind == Kind::Gesture && shown(&r) != shown(&self.recipe));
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
            Kind::Generic | Kind::Finishes => v.get("seed").and_then(Value::as_f64),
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
            Kind::Territory | Kind::Finishes => format!("seed {}", self.recipe.get("seed").and_then(Value::as_i64).unwrap_or(0)),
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
        // Linedraw v3 draws and analyses in jobs the bench polls (no progress frames): the job's own stage.
        let jobs = self.module == "linedraw_v3" && (self.waiting || self.inst.as_ref().is_some_and(|i| i.task().is_some()));
        if jobs && let Some((frac, msg)) = engine::linedraw_progress() {
            return Some(axibridge_document::door::Progress { frac: Some(frac), msg, at: Instant::now() });
        }
        status::of(&[syn, inst, drawing])
    }

    /// An instrument's answer, as the bench's own controls answer.
    fn asked(&mut self, asked: instrument::Asked) {
        match asked {
            instrument::Asked::Edited(r) if r != self.recipe => self.edited(r),
            instrument::Asked::Jump(r) => self.jump(r),
            instrument::Asked::Redraw => self.send_now(),
            _ => {}
        }
    }

    /// Draws the recipe even though the instrument holds it back (Linedraw's Redraw).
    fn send_now(&mut self) {
        self.forced = true;
        self.send();
        self.forced = false;
    }

    /// Edit › Undo, Redo and Delete while the bench is open: the instrument's own, when it keeps a history (Linedraw's
    /// guides); false leaves them to the document.
    pub fn edit(&mut self, what: &str) -> bool {
        if what == "delete"
            && let Some(r) = self.fin.as_mut().and_then(|f| f.delete(&self.recipe))
        {
            if r != self.recipe {
                self.edited(r);
            }
            return true;
        }
        let Some(mut inst) = self.inst.take() else { return false };
        let at = self.at();
        let asked = match what {
            "undo" => inst.undo(&at),
            "redo" => inst.redo(&at),
            _ => inst.delete(&at),
        };
        self.inst = Some(inst);
        match asked {
            Some(a) => {
                self.asked(a);
                true
            }
            None => false,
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
            // Linedraw v3 draws in a job the bench cancels itself (`bench_engine::linedraw_job`): never end the worker.
            Kind::Generic => engine::engine_of(&self.module) == "python" && self.module != "linedraw_v3",
            Kind::Territory | Kind::Finishes => false,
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
            "finishes": self.fin.as_ref().map(|f| {
                let mut r = f.report();
                r["recipe"] = self.recipe.clone();
                r["drawing"] = self.shown.as_ref().and_then(|d| d.extra.clone()).unwrap_or(Value::Null);
                r
            }),
            "seed": match self.kind { Kind::Generic | Kind::Territory | Kind::Finishes => self.recipe.get("seed").cloned(), Kind::Gesture => self.recipe.get("values").and_then(|v| v.get("seed")).cloned(), Kind::Synthesis => self.recipe.pointer("/score/seed").cloned() },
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
            "veiled": self.veiled(),
            "dimmed": if self.kind == Kind::Gesture { json!(self.gs.dimmed(&self.recipe)) } else { Value::Null },
            "drawn_by": self.shown.as_ref().map(|d| d.engine),
            "drawn_ms": self.shown.as_ref().map(|d| d.ms),
            "voices": self.shown.as_ref().filter(|d| d.recipe == self.recipe).map(|d| d.voices.iter().map(|(n, _)| n.clone()).collect::<Vec<_>>()),
            "elapsed": self.elapsed(),
            "drawing": self.waiting.then(|| self.pending_name()),
            "study": self.recipe.get("study").and_then(|s| s.get("id")),
            "tries": self.tries.len(),
            "devices": self.recipe.get("devices").and_then(Value::as_array).map_or(0, Vec::len),
            "keeps_group": self.shown.as_ref().is_some_and(|d| self.keeps_group(d)),
            "current": self.cur,
            "drawn": self.tries.iter().map(|t| t.drawn.is_some()).collect::<Vec<_>>(),
            "error": self.error,
            "note": self.note,
            // The shell (2026-11-23): where its icon controls and each row's lock were drawn on the last pass, the tries
            // column, the document switch, and whether this bench updates the layer it was reopened from.
            "controls": self.drawn.iter().map(|(k, r)| (k.to_string(), json!([r.min.x, r.min.y, r.width(), r.height()]))).collect::<Map<String, Value>>(),
            "locks": self.lock_at.iter().map(|(k, r)| json!({"key": k, "on": self.lock_fields.bool(k).unwrap_or(false), "at": [r.min.x, r.min.y, r.width(), r.height()]})).collect::<Vec<_>>(),
            "tries_open": self.tries_open,
            "ghost": self.ghost,
            "reopened": self.origin.is_some(),
            "update": self.update_request().is_some() || self.kept_group().is_some(),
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
                let locks = self.lock_fields.clone();
                let mut dice = self.dice;
                let r = self.gs.surprise(&self.recipe, &self.library, &|k| locks.bool(&format!("lock:{k}")).unwrap_or(false), &mut || crate::form::random_below(&mut dice, 1_000_000) as f64 / 1_000_000.0);
                self.dice = dice;
                self.jump(r);
            }
            Kind::Finishes => {
                let Some(f) = self.fin.as_ref() else { return };
                let locks = self.lock_fields.clone();
                let mut dice = self.dice;
                let r = f.surprise(&self.recipe, &|k| locks.bool(&format!("lock:{k}")).unwrap_or(false), &mut || crate::form::random_below(&mut dice, 1_000_000) as f64 / 1_000_000.0);
                self.dice = dice;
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
            Kind::Territory | Kind::Finishes => true,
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

    /// The seed the controls show: the recipe's, or a study's default when its values leave it out.
    fn seed_now(&self) -> Option<i64> {
        match self.kind {
            Kind::Territory => self.recipe.get("seed").and_then(Value::as_f64).map(|s| s as i64),
            Kind::Gesture => self.recipe.get("values").and_then(|v| v.get("seed")).and_then(Value::as_i64).or_else(|| {
                let id = self.recipe.get("study").and_then(|s| s.get("id"));
                self.studies.iter().find(|s| s.get("id") == id).and_then(|s| s.pointer("/defaults/seed")).and_then(Value::as_i64)
            }),
            Kind::Generic | Kind::Finishes => self.recipe.get("seed").and_then(Value::as_i64),
            Kind::Synthesis => self.recipe.pointer("/score/seed").and_then(Value::as_i64),
        }
    }

    fn step_seed(&mut self, by: f64) {
        let now = self.seed_now().unwrap_or(if self.kind == Kind::Territory { 22 } else { 0 });
        self.set_seed(now + by as i64);
    }

    /// The seed row's value (stepped or typed): a jump, a new try.
    fn set_seed(&mut self, to: i64) {
        if !self.has_seed() {
            return;
        }
        let mut r = self.read();
        match self.kind {
            Kind::Territory => r["seed"] = json!(to.clamp(1, 999_999)),
            Kind::Gesture => {
                if let Some(v) = r.get_mut("values").and_then(Value::as_object_mut) {
                    v.insert("seed".into(), json!(to.max(0)));
                }
            }
            Kind::Generic => {
                if let Some(g) = self.generic.as_ref() {
                    let now = Generic::seed_of(&r).unwrap_or(0);
                    r = g.step_seed(&r, to - now);
                }
            }
            Kind::Synthesis => r["score"]["seed"] = json!(to.max(0)),
            Kind::Finishes => r["seed"] = json!(to.clamp(0, axibridge_engine::finish::SEED_TOP)),
        }
        self.jump(r);
    }

    /// The rows' locks into the bench's own (the rows draw them; Surprise reads them here), and the groups' open state.
    fn sync_rows(&mut self) {
        let from: Vec<(String, bool)> = match self.kind {
            Kind::Generic => self.generic.as_ref().map(generic::Generic::locks).unwrap_or_default(),
            _ => self.locks.iter().filter(|p| p.key != "lock:seed").filter_map(|p| self.fields.bool(&p.key).map(|b| (p.key.clone(), b))).collect(),
        };
        for (k, on) in from {
            self.lock_fields.set(k.as_str(), FieldValue::Bool(on));
        }
        for (group, open) in self.groups_open.iter_mut() {
            if let Some(on) = self.fields.bool(&crate::form::group_key(group)) {
                *open = on;
            }
        }
    }

    /// Update (J12 B): on a bench reopened from a kept layer, the request that changes that layer to the drawing shown
    /// (its params replaced, one undo step), when Keep would make one plain layer of the same generator. `None` keeps
    /// Keep as the only way (a group, an instrument's own assets).
    fn update_request(&self) -> Option<(String, Value)> {
        let origin = self.origin.as_ref()?;
        let (path, body, group) = self.keep_request()?;
        if group || path != "/api/layers/generate" {
            return None;
        }
        let o = body.as_object()?;
        if o.len() != 2 || o.get("module").and_then(Value::as_str) != Some(self.module.as_str()) {
            return None;
        }
        Some((format!("/api/layers/{origin}/regenerate"), json!({"params": o.get("params")?})))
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
            && !(self.kind == Kind::Finishes && self.shown.as_ref().is_some_and(|t| t.strokes.is_empty()))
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

    /// Whether the drawing being made is shown as pending (the veil and the badge): at once when it is expected to be
    /// slow (Python), after a grace when the Rust engine is expected to draw it, so dials redraw under the hand with
    /// no veil (`gesture_route`, Territory). Anything still out after the grace is shown, whoever draws it.
    fn veiled(&self) -> bool {
        if self.syn.as_ref().is_some_and(|y| y.task.is_some()) || self.inst.as_ref().is_some_and(|i| i.task().is_some()) {
            return true;
        }
        if !self.waiting {
            return false;
        }
        let study = |v: &Value| v.get("study").and_then(|s| s.get("id")).cloned();
        let fast = match self.kind {
            Kind::Territory | Kind::Finishes => true,
            Kind::Generic => engine::engine_of(&self.module) == "rust",
            Kind::Gesture => self.shown.as_ref().is_some_and(|d| d.engine == "rust" && study(&d.recipe) == study(&self.recipe)),
            Kind::Synthesis => false,
        };
        self.elapsed() > if fast { 0.6 } else { 0.15 }
    }

    /// Keep: the request and its body. One stored change through the document (or the engine), one undo step: a new
    /// layer, or a group (Gesture Studies with devices, its own measurements or voices: `/api/gesture-studies/keep`).
    fn keep_request(&self) -> Option<(&'static str, Value, bool)> {
        let t = self.shown.as_ref()?;
        if self.kind == Kind::Synthesis {
            return Some(("/api/synthesis/keep", json!({"params": t.recipe}), true));
        }
        if let Some(f) = self.fin.as_ref() {
            return Some(("/api/finishes/keep", f.keep(&t.recipe), true));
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
            Kind::Generic | Kind::Synthesis | Kind::Finishes => t.recipe.clone(),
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
                    Kind::Generic | Kind::Finishes => t.recipe.get("seed").and_then(Value::as_i64).unwrap_or(0),
                    Kind::Synthesis => t.recipe.pointer("/score/seed").and_then(Value::as_i64).unwrap_or(0),
                };
                let step = match self.generic.as_ref().and_then(|g| Some((g.axis.clone()?, g.axis_value(&t.recipe)?))) {
                    Some((a, v)) => format!("{} {} · ", a.key, crate::layer_form::short(v, 2)),
                    None => String::new(),
                };
                let who = if t.engine == "rust" { "Rust" } else { "Python" };
                format!("{step}seed {seed} · {:.1} m ink · {} strokes · {:.0} ms · {who}", ink_mm(&t.strokes) / 1000.0, t.strokes.len(), t.ms)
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
        if let Some((label, secs, _)) = self.inst.as_ref().and_then(|i| i.task()) {
            let stage = self.progress().map(|p| format!(" · {}", status::line(&p))).unwrap_or_default();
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

/// Which engine drew `d` and how long it took, as the bench's column says it: "Rust in 23 ms", "Python in 1.4 s".
fn drawn_by(d: &Drawn) -> String {
    let who = if d.engine == "rust" { "Rust" } else { "Python" };
    if d.ms >= 1000.0 { format!("{who} in {:.1} s", d.ms / 1000.0) } else { format!("{who} in {:.0} ms", d.ms) }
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

/// Counts the benches shown, for the picker's id (`show`).
static PICKER_EPOCH: AtomicU64 = AtomicU64::new(0);

impl Bench {
    /// The shapes changed: no drawing made on the old ones counts any more; the current try is drawn again.
    fn redraw_all(&mut self) {
        self.cache.clear();
        for t in &mut self.tries {
            t.drawn = None;
        }
        self.rebuild();
        self.send();
    }

    /// Stops what the bench is drawing or computing, as Cancel does, before it is parked (`Scene::park_bench`).
    fn stop_work(&mut self) {
        if self.pending().is_none() {
            return;
        }
        if !self.syn.as_mut().is_some_and(|y| y.cancel()) && !self.inst.as_mut().is_some_and(|i| i.task().is_some() && i.cancel()) {
            self.cancel();
        }
    }
}

impl Scene {
    /// The lead selected layer, or with a group selected instead (as after a group keep) its first member.
    fn bench_lead(&self) -> Option<&crate::server::ProjectLayer> {
        self.selected.last().and_then(|at| self.layers.get(*at)).or_else(|| {
            let gid = self.groups_selected.last()?;
            self.layers.iter().find(|l| l.group_id.as_deref() == Some(gid.as_str()))
        })
    }

    /// Opens a bench: on the lead selected layer when it is a generator's (its own bench, or the generic one), else
    /// a new `kind` (Territory when none is named).
    pub fn open_bench(&mut self, kind: Option<Kind>) {
        // A finish opens on shapes, or from the kept group the selection is in.
        if kind == Some(Kind::Finishes) || (kind.is_none() && self.bench_lead().is_some_and(|l| l.source.generator.as_deref() == Some(Kind::Finishes.module()))) {
            return self.open_finishes();
        }
        let lead = self.bench_lead();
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
        self.put_bench(bench);
    }

    /// A new bench of `kind`, whatever is selected: New Layer's choice of a generator that has a bench.
    pub fn open_new_bench(&mut self, kind: Kind) {
        self.open_module_bench(kind.module());
    }

    /// A new bench for the generator `module`: its own instrument, else the generic bench.
    pub fn open_module_bench(&mut self, module: &str) {
        self.open_module_bench_with(module, None);
    }

    /// A new bench for `module` starting on `params` (a preset's), or on a fresh seed with none.
    pub fn open_module_bench_with(&mut self, module: &str, params: Option<&Value>) {
        if module == Kind::Finishes.module() {
            return self.open_finishes();
        }
        let Some(kind) = Kind::bench_for(module) else {
            self.status = format!("{module} is drawn on the canvas; it has no bench");
            return;
        };
        let bench = Bench::open(kind, module, params, None, &self.modules, &self.catalog);
        self.status = format!("{} bench", bench.title());
        self.put_bench(bench);
    }

    /// Layer › Finishes: the kept finish the selection is in, opened again on its shapes as they are now; else a new
    /// bench on the closed shapes of the selected layers and groups (the bench left on the same layers comes back with
    /// its tries). Says why when there is nothing to finish.
    pub fn open_finishes(&mut self) {
        use axibridge_document::finish_ops;
        let Some(remote) = self.worker.remote() else {
            self.status = "Finishes needs a document (engine mode has none)".into();
            return;
        };
        let state = remote.published().state;
        let pens = crate::local::pen_library();
        let (bed, portrait) = (state.bed(), state.view() == "portrait");
        let read = |ids: &[String]| finish_ops::shapes(&state, &pens, ids);
        let lead = self.bench_lead().map(|l| l.id.clone());
        if let Some(kept) = lead.as_ref().and_then(|id| finish_ops::kept(&state, id)) {
            let now = read(&kept.sources).unwrap_or_default();
            let used = state.meta.get("pens_used").cloned().unwrap_or(Value::Null);
            let pen = |id: &str| pens.iter().find(|p| axibridge_document::pens::id(p) == id).or_else(|| used.get(id)).cloned();
            let (fin, recipe) = finishes::Finishes::again(kept, now, bed, portrait, self.generation, &pen);
            self.status = "Finishes, opened from the kept group".into();
            let bench = Bench::finish(fin, recipe, lead, &self.modules, &self.catalog);
            return self.put_bench(bench);
        }
        // The selected layers in drawing order, with those of the selected groups.
        let ids: Vec<String> = (0..state.layers.len())
            .filter(|at| {
                let l = &state.layers[*at];
                let id = axibridge_document::model::id_of(l);
                let under = axibridge_document::groups::chain(&state, axibridge_document::groups::group_id(l)).unwrap_or_default();
                self.selected.iter().any(|s| self.layers.get(*s).is_some_and(|x| x.id == id)) || self.groups_selected.iter().any(|g| under.contains(g))
            })
            .map(|at| axibridge_document::model::id_of(&state.layers[at]).to_owned())
            .collect();
        let shapes = match read(&ids) {
            Ok(s) => s,
            Err(e) => {
                self.status = format!("Finishes: {e}");
                return;
            }
        };
        if shapes.outlines.is_empty() {
            // Nothing (closed) selected: the bench left earlier this session, if there is one.
            if ids.is_empty()
                && let Some(mut bench) = self.bench_parked.remove(Kind::Finishes.module())
            {
                if let Some(f) = bench.fin.as_mut() {
                    f.follow(u64::MAX, |ids| read(ids).ok().map(|s| (s, bed, portrait)));
                }
                bench.redraw_all();
                self.status = "Finishes, as you left it".into();
                return self.put_bench(*bench);
            }
            self.status = match (ids.is_empty(), shapes.open) {
                (true, _) => "Finishes: select one or more layers with closed shapes first".into(),
                (false, 0) => "Finishes: the selected layers draw no shapes".into(),
                (false, n) => format!("Finishes: the selected layers have no closed shape ({n} open {})", if n == 1 { "line" } else { "lines" }),
            };
            return;
        }
        if self.bench_parked.get(Kind::Finishes.module()).and_then(|b| b.fin.as_ref()).is_some_and(|f| f.sources == shapes.sources) {
            let mut bench = self.bench_parked.remove(Kind::Finishes.module()).expect("just seen");
            if bench.fin.as_mut().is_some_and(|f| f.follow(u64::MAX, |_| Some((shapes, bed, portrait)))) {
                bench.redraw_all();
            }
            self.status = "Finishes, with its tries from before".into();
            return self.put_bench(*bench);
        }
        let (fin, recipe) = finishes::Finishes::on(shapes, bed, portrait, self.generation);
        self.status = "Finishes bench".into();
        let bench = Bench::finish(fin, recipe, None, &self.modules, &self.catalog);
        self.put_bench(bench);
    }

    /// Shows `bench`, parking the one it replaces.
    fn put_bench(&mut self, bench: Bench) {
        PICKER_EPOCH.fetch_add(1, Ordering::Relaxed);
        self.park_bench();
        self.bench_last = Some(bench.module.clone()).filter(|m| !m.is_empty());
        self.bench_ws = Some(Box::new(bench));
    }

    /// Takes the open bench away (Close, Escape, a click on a layer, Compose, another generator picked). A bench of a
    /// new drawing is kept for the session with its tries, by generator, so coming back to that generator shows them;
    /// a bench reopened from a kept layer is dropped (its edit is abandoned, as Close abandons it: Update was never
    /// pressed, so the layer is as it was). Returns whether a bench was open.
    pub fn park_bench(&mut self) -> bool {
        let Some(mut bench) = self.bench_ws.take() else { return false };
        if !bench.module.is_empty() {
            self.bench_last = Some(bench.module.clone());
        }
        if bench.origin.is_none() && !bench.module.is_empty() {
            bench.stop_work();
            self.bench_parked.insert(bench.module.clone(), bench);
        }
        true
    }

    /// The bench of `module` in place of the open one (the picker at the top of the bench's column): the one left
    /// earlier this session with its tries, else a new one.
    pub fn switch_bench(&mut self, module: &str) {
        if self.bench_ws.as_ref().is_some_and(|b| b.module == module && b.origin.is_none()) {
            return;
        }
        if module == Kind::Finishes.module() {
            return self.open_finishes();
        }
        let abandoned = self.bench_ws.as_ref().filter(|b| b.origin.is_some()).map(|b| b.title());
        match self.bench_parked.remove(module) {
            Some(bench) => {
                PICKER_EPOCH.fetch_add(1, Ordering::Relaxed);
                self.park_bench();
                self.bench_last = Some(module.to_owned());
                let tries = bench.tries.len();
                self.status = format!("{} bench, its {tries} {} from before", bench.title(), if tries == 1 { "try" } else { "tries" });
                self.bench_ws = Some(bench);
            }
            None => self.open_module_bench(module),
        }
        // Said on the bench's own note line too: the readout soon takes the status bar.
        if let (Some(left), Some(bench)) = (abandoned, self.bench_ws.as_mut()) {
            bench.note = format!("Left the {left} edit: its layer is unchanged");
            self.status = format!("{}; {}", self.status, bench.note);
        }
    }

    /// The title bar's Bench: the selected layer's bench when it was kept from one (one click, as before); else the
    /// generator benched last this session; else the catalogue narrowed to generators, to pick one.
    pub fn bench_from_switcher(&mut self) {
        let lead_benched = self.bench_lead().and_then(|l| l.source.generator.as_deref()).and_then(Kind::bench_for).is_some();
        if lead_benched {
            self.open_bench(None);
        } else if let Some(module) = self.bench_last.clone() {
            self.switch_bench(&module);
        } else if self.worker.remote().is_none() {
            // Engine mode has no catalogue here (the web app's browsers edit the library).
            self.open_bench(None);
        } else {
            self.open_bench_catalogue();
        }
    }

    /// The catalogue as "Open a Bench": the generators only (no drawn kinds), and picking one opens its bench.
    pub fn open_bench_catalogue(&mut self) {
        self.open_browser();
        self.modlib.bench_wanted = true;
        self.status = "pick a generator to open its bench".into();
    }
}

/// Shows the bench in the window's body: the stage (drawing, strip) and the controls' column.
pub fn show(ui: &mut Ui, scene: &mut Scene) {
    // The document changed under a finish (an undo, a layer deleted in the panel): its shapes are read again.
    let generation = scene.generation;
    let remote = scene.worker.remote();
    if let Some(bench) = scene.bench_ws.as_mut()
        && let Some(f) = bench.fin.as_mut()
    {
        let read = |ids: &[String]| {
            let state = remote?.published().state;
            let shapes = axibridge_document::finish_ops::shapes(&state, &crate::local::pen_library(), ids).ok()?;
            Some((shapes, state.bed(), state.view() == "portrait"))
        };
        if f.follow(generation, read) {
            bench.redraw_all();
        }
    }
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
    // The main window's colours and paper (J14): a bench is the same window with other contents, not a second theme.
    let look = crate::look::Surfaces::of(ui.ctx());
    ui.painter().rect_filled(full, 0.0, look.canvas);
    let column = 320.0;
    // The tries sit in a column between the paper and the controls (J10 B), folded to a narrow strip on demand (J5).
    let tries_w = if bench.tries_open { 150.0 } else { 30.0 };
    // The controls' column is the Inspector's place; under the Inspector, Layers keeps its foot (`window.rs`).
    let (_, side) = crate::window::takeover_split(ui.ctx(), full, column);
    let tries_rect = Rect::from_min_max(egui::pos2(side.min.x - tries_w, full.min.y), egui::pos2(side.min.x, full.max.y));
    let stage = Rect::from_min_max(full.min, egui::pos2(tries_rect.min.x, full.max.y));
    ui.painter().rect_filled(side, 0.0, look.panel);
    ui.painter().vline(side.min.x, full.y_range(), Stroke::new(1.0, look.rule));
    ui.painter().vline(tries_rect.min.x, tries_rect.y_range(), Stroke::new(1.0, look.rule));
    let mut keep = false;
    let mut update: Option<(String, Value)> = None;
    let mut replace: Option<String> = None;
    let mut close = false;
    let mut pick: Option<usize> = None;
    let mut cancel = false;
    bench.drawn.clear();
    // ---- the stage: the drawing, centred with even margins; a time axis has its transport under it.
    let margin = 24.0;
    let axis = bench.generic.as_ref().and_then(|g| g.axis.clone());
    let band_h = bench.inst.as_ref().map_or(0.0, |i| i.band_height());
    let axis = if band_h > 0.0 { None } else { axis };
    let transport_h = if band_h > 0.0 { band_h } else if axis.is_some() { 40.0 } else { 0.0 };
    let room = Rect::from_min_max(stage.min + vec2(margin, margin), stage.max - vec2(margin, margin + transport_h));
    // A finish shows its shapes large; every other bench the whole bed.
    let fitted = fit(room, bench.fin.as_ref().map_or(BED.0 / BED.1, finishes::Finishes::aspect));
    let block_h = fitted.height() + transport_h;
    let top = stage.min.y + ((stage.height() - block_h) / 2.0).max(margin);
    let paper = Rect::from_min_size(egui::pos2(stage.center().x - fitted.width() / 2.0, top), fitted.size());
    let painter = ui.painter_at(stage);
    match &bench.fin {
        Some(f) => f.sheet(&painter, paper, true),
        None => {
            painter.rect_filled(paper, 0.0, crate::canvas::PAPER);
        }
    }
    bench.drawn.insert("paper", paper);
    // The document, faint, under the try (J11 B): the kept layers where Keep would put the try beside them; a layer the
    // bench was reopened from is left out, since Update replaces it.
    if bench.ghost {
        let origin = bench.origin.as_ref().and_then(|id| scene.layers.iter().position(|l| l.id == *id));
        match &bench.fin {
            // The kept group is left out as a whole: Update group replaces it.
            Some(f) => {
                let group = f.group.clone();
                let hidden = |at: usize| scene.layers.get(at).is_none_or(|l| !l.visible || (group.is_some() && l.group_id == group));
                f.document(&painter, paper, &scene.plot.lines, &hidden);
            }
            None => paint_document(&painter, paper, &scene.plot.lines, origin),
        }
    }
    if let Some(mut inst) = bench.inst.take() {
        inst.underlay(ui, paper, &bench.at());
        bench.inst = Some(inst);
    }
    let shown = bench.shown.clone();
    if let Some(f) = &bench.fin {
        // The stage and the tries in one frame: the line renderer keeps one set of looks a pass.
        let ppp = f64::from(ui.ctx().pixels_per_point());
        let mut frame = crate::lines::Frame::new();
        if let Some(g) = shown.as_ref().and_then(|t| t.gpu.as_ref()) {
            f.add(&mut frame, g, paper, ppp, 1.0);
        }
        if bench.tries_open {
            let clip = ui.painter_at(tries_rect);
            for (cell, t) in try_cells(tries_rect, bench.aspect()).zip(&bench.tries) {
                f.sheet(&clip, cell, false);
                if let Some(g) = t.drawn.as_ref().and_then(|d| d.gpu.as_ref()) {
                    f.add(&mut frame, g, cell, ppp, 0.7);
                }
            }
        }
        if crate::lines::available() {
            if !frame.is_empty() {
                ui.painter().add(frame.callback(full));
            }
        } else if let Some(t) = &shown {
            f.shapes(&painter, paper, &t.strokes, t.inks.as_deref().map(Vec::as_slice));
        }
    } else if let Some(t) = &shown {
        paint(&painter, paper, &t.strokes, t.inks.as_deref().map(Vec::as_slice), if t.recipe == bench.recipe && !bench.waiting || !bench.veiled() { 1.0 } else { 0.45 }, 1);
    }
    let stage_progress = bench.progress();
    if let Some((title, secs)) = bench.pending().filter(|_| bench.veiled()) {
        // The drawing below is the last one: a veil fades it, and a badge says what is being drawn and for how long.
        painter.rect_filled(paper, 0.0, crate::canvas::PAPER.gamma_multiply(0.72));
        let elapsed = format!("{secs:.0} s");
        let under = if shown.is_some() { "the faded drawing is the previous one" } else { "" };
        let font = egui::FontId::proportional(17.0);
        let small = egui::FontId::proportional(12.0);
        let galley = ui.painter().layout_no_wrap(title.clone(), font.clone(), Color32::WHITE);
        let w = (galley.size().x + 40.0).max(260.0).min(paper.width() - 20.0);
        let badge = Rect::from_center_size(paper.center(), vec2(w, if stage_progress.is_some() { 136.0 } else { 112.0 }));
        painter.rect_filled(badge, 4.0, look.panel.gamma_multiply(0.96));
        painter.text(badge.center_top() + vec2(0.0, 14.0), egui::Align2::CENTER_TOP, title, font, Color32::WHITE);
        painter.text(badge.center_top() + vec2(0.0, 40.0), egui::Align2::CENTER_TOP, format!("{elapsed} · {under}").trim_end_matches(" · ").to_owned(), small, Color32::from_gray(200));
        if let Some(p) = &stage_progress {
            status::paint(&painter, badge, p);
        }
        let mut inner = ui.new_child(egui::UiBuilder::new().max_rect(Rect::from_center_size(badge.center_bottom() - vec2(0.0, 26.0), vec2(96.0, 30.0))));
        inner.vertical_centered(|ui| {
            if Button::new("Cancel").id_salt("bench-cancel").show(ui).clicked() {
                cancel = true;
            }
        });
    }
    // A mould's starting spots and the worn surface, worked on the drawing.
    let recipe = bench.recipe.clone();
    if let Some(r) = bench.fin.as_mut().and_then(|f| f.stage(ui, paper, &recipe)) {
        bench.edited(r);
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
    // ---- the tries column: its header (the count, fold), then the tries, newest first.
    tries_column(ui, bench, tries_rect, &look, &mut pick);
    // ---- the controls' column: title and close, the seed row and Surprise, Keep (the main action) and Back, the
    // document switch, presets, then the dials in their groups, each with its lock. Labels beside their controls.
    scene.modlib.watch();
    let presets_lib = scene.modlib.lib.clone();
    // The picker's generators: every one with a bench, starred first, in the catalogue's groups.
    let generators = crate::library::bench_entries(&presets_lib);
    let mut switch: Option<String> = None;
    let mut ui_side = ui.new_child(egui::UiBuilder::new().max_rect(side.shrink2(vec2(12.0, 10.0))));
    // A solid scroll bar beside the rows, never over their value fields (W10).
    ui_side.spacing_mut().scroll = egui::style::ScrollStyle::solid();
    egui::ScrollArea::vertical().id_salt("bench-column").show(&mut ui_side, |ui| crate::look::beside(ui, |ui| {
        let mut close_at = None;
        ui.horizontal(|ui| {
            // The generator's name is a picker (a closed field with a chevron): another generator's bench in place of
            // this one, its tries kept for the session (`Scene::switch_bench`). Typing filters the list.
            let picker = Select::new("Bench", Bind::given(bench.module.clone()), &generators)
                .searchable()
                .placeholder(bench.title())
                // A fresh id at each bench shown: the framework's select keeps its typed filter, and coming back the
                // list should open whole.
                .id_salt(("bench-picker", PICKER_EPOCH.load(Ordering::Relaxed)))
                .show(ui);
            bench.drawn.insert("picker", picker.response.rect);
            if let Some(m) = picker.value().filter(|m| **m != bench.module) {
                switch = Some(m.clone());
            }
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                let shut = IconButton::new(IconSpec::svg(IconId::new("close"))).label("Close the bench").tooltip("Close the bench (Escape)").id_salt("bench-close").show(ui);
                close_at = Some(shut.rect);
                if shut.clicked() {
                    close = true;
                }
            });
        });
        if let Some(r) = close_at {
            bench.drawn.insert("close", r);
        }
        let reopened = bench.origin.is_some();
        let updatable = bench.update_request();
        let replaces = bench.kept_group();
        // What Keep does here; then the bench's last word when it said one (a preset loaded), on a line of its own.
        let said = !bench.note.starts_with("Keep makes");
        let keeps = if matches!(bench.kind, Kind::Synthesis | Kind::Finishes) { "Keep makes a new group" } else { "Keep makes a new layer" };
        let note = match (&updatable, &replaces) {
            (Some(_), _) => "Reopened from a kept layer · Update changes it".to_owned(),
            (None, Some(_)) => "Reopened from a kept group · Update group swaps its layers".to_owned(),
            (None, None) if reopened => format!("Reopened from a kept layer · {keeps}"),
            _ => keeps.to_owned(),
        };
        // Which engine drew the drawing shown, and in how long, is the status bar's last words and this line's tooltip
        // (the picker carries none: it would lie over its own open list).
        let line = Text::new(note).shade(Shade::Faint).show(ui);
        if let Some(d) = bench.shown.as_ref() {
            let _ = line.on_hover_text(format!("drawn by {}", drawn_by(d)));
        }
        if said {
            Text::new(bench.note.clone()).shade(Shade::Faint).show(ui);
        }
        ui.add_space(6.0);
        // The seed in one row: step, type, roll (J8 B); Surprise beside it.
        let seeded = bench.has_seed();
        ui.horizontal(|ui| {
            if seeded {
                let down = IconButton::new(IconSpec::svg(IconId::new("minus"))).label("Seed −").tooltip("The seed before (a new try)").id_salt("bench-prev").show(ui);
                bench.drawn.insert("seed_down", down.rect);
                if down.clicked() {
                    bench.step_seed(-1.0);
                }
                let now = bench.seed_now().unwrap_or(0);
                // A typed seed is a jump, as a step is; the field commits on Enter or when it loses focus.
                let typed = ui
                    // Wide enough for a ten-digit seed (the Magnetic field's run to 2^31).
                    .allocate_ui(vec2(100.0, ui.spacing().interact_size.y), |ui| {
                        NumberField::new("Seed", Bind::given(Some(now as f64))).range(0.0..=999_999.0).step(1.0).snap_typed(true).id_salt("bench-seed").show(ui)
                    })
                    .inner;
                if let Some(v) = typed.edit.value().cloned().flatten()
                    && v.round() as i64 != now
                {
                    bench.set_seed(v.round() as i64);
                }
                let up = IconButton::new(IconSpec::svg(IconId::new("plus"))).label("Seed +").tooltip("The seed after (a new try)").id_salt("bench-next").show(ui);
                bench.drawn.insert("seed_up", up.rect);
                if up.clicked() {
                    bench.step_seed(1.0);
                }
                if bench.locks.iter().any(|p| p.key == "lock:seed") {
                    let was = bench.lock_fields.bool("lock:seed").unwrap_or(false);
                    let mut on = was;
                    let lock = ToggleButton::new("Lock the seed", Bind::bound(&mut on))
                        .icon(IconSpec::svg(IconId::new("lock_open")))
                        .on_icon(IconSpec::svg(IconId::new("lock")))
                        .icon_only()
                        .tooltip("Lock: Surprise keeps the seed")
                        .id_salt("bench-seed-lock")
                        .show(ui);
                    bench.drawn.insert("seed_lock", lock.response.rect);
                    if on != was {
                        bench.lock_fields.set("lock:seed", FieldValue::Bool(on));
                        bench.fields.set("lock:seed", FieldValue::Bool(on));
                    }
                }
            }
            if Button::new("Surprise").id_salt("bench-surprise").tooltip("A new seed and new dials; locked ones stay").enabled(bench.inst.as_ref().and_then(|i| i.seeded()) != Some(false)).show(ui).clicked() {
                bench.surprise();
            }
        });
        ui.add_space(6.0);
        // Keep is the main action (J8 B); on a reopened layer, Update is, with Keep as new beside it (J12 B).
        let can = bench.keepable();
        let group = bench.shown.as_ref().is_some_and(|d| bench.keeps_group(d));
        ui.horizontal(|ui| {
            let main = if let Some(req) = updatable.clone() {
                let main = crate::look::main_button("Update").id_salt("bench-update").tooltip("Change the layer this bench was opened from: one undo step").enabled(can).show(ui);
                if main.clicked() {
                    update = Some(req);
                }
                if Button::new("Keep as new").id_salt("bench-keep").tooltip("Keep the drawing as a new layer; the one it was opened from stays").enabled(can).show(ui).clicked() {
                    keep = true;
                }
                main
            } else if let Some(gid) = replaces.clone() {
                let main = crate::look::main_button("Update group").id_salt("bench-replace").tooltip("Swap the kept group's layers in place: one undo step").enabled(can).show(ui);
                if main.clicked() {
                    replace = Some(gid);
                }
                if Button::new("Keep as new group").id_salt("bench-keep").enabled(can).show(ui).clicked() {
                    keep = true;
                }
                main
            } else {
                let main = crate::look::main_button(if group { "Keep as group" } else { "Keep as layer" }).id_salt("bench-keep").enabled(can).show(ui);
                if main.clicked() {
                    keep = true;
                }
                main
            };
            bench.drawn.insert("main", main.rect);
            let back = Button::new("Back").id_salt("bench-back").tooltip("The try before this one").enabled(bench.cur + 1 < bench.tries.len()).show(ui);
            bench.drawn.insert("back", back.rect);
            if back.clicked() {
                bench.back();
            }
        });
        if bench.kept > 0 {
            Text::new(format!("kept {} layer(s) from this bench", bench.kept)).shade(Shade::Faint).show(ui);
        }
        let ghost = Checkbox::new(Bind::bound(&mut bench.ghost)).label("Show the document").tooltip("Draw the document faintly under the try, where Keep would put it").id_salt("bench-ghost").show(ui);
        bench.drawn.insert("ghost", ghost.response.rect);
        ui.add_space(4.0);
        presets::row(ui, bench, &presets_lib);
        ui.add_space(4.0);
        if bench.kind == Kind::Finishes {
            let report = bench.shown.as_ref().filter(|d| d.recipe == bench.recipe).and_then(|d| d.extra.clone());
            let recipe = bench.recipe.clone();
            if let Some(r) = bench.fin.as_mut().and_then(|f| f.head(ui, &recipe, report.as_ref())) {
                bench.jump(r);
            }
        }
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
            let recipe = bench.recipe.clone();
            let Bench { generic, dice, hd, .. } = &mut **bench;
            let mut changed = false;
            let mut by_hand: Option<Value> = None;
            match hd.as_mut() {
                // Hand Drift's own instrument takes the place of the form.
                Some(h) => by_hand = h.column(ui, &recipe, dice),
                None => changed = generic.as_mut().is_some_and(|g| g.show_rows(ui, dice)),
            }
            if let Some(r) = by_hand {
                bench.edited(r);
                bench.rebuild();
            }
            if changed {
                let r = bench.read();
                if r != bench.recipe {
                    bench.edited(r);
                }
            }
            if let Some(mut inst) = bench.inst.take() {
                let asked = inst.column_after(ui, &bench.at());
                bench.inst = Some(inst);
                bench.asked(asked);
            }
            if let Some(process) = bench.shown.as_ref().filter(|d| d.recipe == bench.recipe).and_then(|d| d.process.clone()) {
                ui.add_space(6.0);
                let _ = TitleRow::new(Label::from("This step")).strength(HeaderStrength::Caption).show(ui);
                for line in generic::Generic::process_lines(&process) {
                    Text::new(line).shade(Shade::Faint).show(ui);
                }
                if let Some(g) = bench.generic.as_mut() {
                    ui.add_space(4.0);
                    trace::show(ui, &process, &mut g.trace_metric);
                }
            }
        } else if bench.kind == Kind::Gesture && bench.gs.ready {
            let voices = bench.shown.as_ref().filter(|d| d.recipe == bench.recipe).map(|d| d.voices.clone()).unwrap_or_default();
            let recipe = bench.recipe.clone();
            let Bench { gs, fields, dice, .. } = &mut **bench;
            if gs.show(ui, &recipe, fields, dice, &voices) {
                let r = bench.read();
                if r != bench.recipe {
                    bench.edited(r);
                }
            }
        } else if !bench.rows.is_empty() {
            // Territory's dials in their groups, each on one line with its lock; a finish's dials and inks.
            let changed = ParamRows::new(Label::from("Bench"), &bench.rows, Bind::bound(&mut bench.fields)).sliders(crate::look::SLIDERS).show(ui).changed;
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
                            .sliders(crate::look::SLIDERS)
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
    }));
    bench.sync_rows();
    let pass = ui.ctx().cumulative_pass_nr();
    bench.lock_at = bench.locks.iter().filter_map(|p| dial::drawn_at(ui.ctx(), &p.key).filter(|(_, at)| *at == pass).map(|(r, _)| (p.key.clone(), r))).collect();
    if bench.fin.is_some()
        && let Some((key, r)) = finishes::dial_at(ui.ctx())
    {
        bench.drawn.insert(key, r);
    }
    if let Some(r) = bench.drawn.get("seed_lock").copied() {
        bench.lock_at.retain(|(k, _)| k != "lock:seed");
        bench.lock_at.push(("lock:seed".into(), r));
    }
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
    let can = bench.keepable();
    let mut request = if keep && can { bench.keep_request() } else { None };
    if let (Some(gid), true) = (replace, can)
        && let Some((path @ ("/api/synthesis/keep" | "/api/finishes/keep"), mut body, _)) = bench.keep_request()
    {
        body["replace"] = json!(gid);
        request = Some((path, body, true));
    }
    if let (Some((path, body)), true) = (update, can) {
        // Update: the layer the bench was reopened from takes the drawing shown, one undo step; the bench stays.
        bench.kept += 1;
        scene.call("POST", path, body, "layer updated", Pick::Keep);
        scene.status = "updating the layer…".into();
    } else if let Some((path, body, group)) = request {
        bench.kept += 1;
        if group {
            // The answer's own word replaces this: "kept as a group", or Python's reason for refusing.
            scene.call("POST", path, body, "kept as a group", Pick::Group);
            scene.status = "keeping as a group…".into();
        } else {
            scene.call("POST", path, body, "layer added", Pick::Layer);
            scene.status = "kept as a new layer".into();
        }
    } else if let Some(module) = switch {
        scene.switch_bench(&module);
    } else if close || escape {
        scene.park_bench();
        scene.status = "bench closed".into();
    } else if !readout.is_empty() && readout != bench.said {
        scene.status = readout.clone();
        bench.said = readout;
    }
}

/// The tries column beside the paper (J10 B): a header with the count and a fold (J5), then a thumbnail per try,
/// newest first; a click goes to that try as it was last left. Folded, a narrow strip keeps the count and the unfold.
fn tries_column(ui: &mut Ui, bench: &mut Bench, rect: Rect, look: &crate::look::Surfaces, pick: &mut Option<usize>) {
    let painter = ui.painter_at(rect);
    let head = Rect::from_min_size(rect.min + vec2(0.0, 6.0), vec2(rect.width(), 26.0));
    let mut child = ui.new_child(egui::UiBuilder::new().max_rect(head.shrink2(vec2(4.0, 0.0))));
    let n = bench.tries.len();
    let fold = if bench.tries_open {
        child.horizontal(|ui| {
            Text::new(format!("Tries · {n}")).shade(Shade::Muted).show(ui);
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                IconButton::new(IconSpec::svg(IconId::new("chevron_right"))).label("Fold the tries").tooltip("Fold the tries away; the paper keeps its size").id_salt("bench-tries-fold").show(ui)
            })
            .inner
        })
        .inner
    } else {
        child.vertical_centered(|ui| IconButton::new(IconSpec::svg(IconId::new("chevron_left"))).label("Show the tries").tooltip(format!("Show the tries ({n})")).id_salt("bench-tries-fold").show(ui)).inner
    };
    bench.drawn.insert("tries_fold", fold.rect);
    if fold.clicked() {
        bench.tries_open = !bench.tries_open;
    }
    if !bench.tries_open {
        painter.text(egui::pos2(rect.center().x, head.max.y + 12.0), egui::Align2::CENTER_TOP, n.to_string(), egui::FontId::proportional(12.0), ui.visuals().weak_text_color());
        return;
    }
    for (i, (cell, t)) in try_cells(rect, bench.aspect()).zip(&bench.tries).enumerate() {
        if bench.fin.is_none() {
            painter.rect_filled(cell, 0.0, crate::canvas::PAPER);
        }
        match &t.drawn {
            // A finish's tries are in the stage's frame of lines (`show`).
            Some(_) if bench.fin.is_some() => {}
            Some(d) => paint(&painter, cell, &d.strokes, d.inks.as_deref().map(Vec::as_slice), 0.8, 3),
            None => {
                painter.text(cell.center(), egui::Align2::CENTER_CENTER, "…", egui::FontId::proportional(16.0), Color32::from_gray(120));
            }
        }
        let current = i == bench.cur;
        if current {
            painter.rect_stroke(cell.expand(2.0), 0.0, Stroke::new(2.0, look.accent), egui::StrokeKind::Outside);
        }
        let resp = ui.interact(cell, ui.make_persistent_id(("bench-try", i)), egui::Sense::click());
        if resp.clicked() && !current {
            *pick = Some(i);
        }
    }
}

/// Where the tries' thumbnails go in the tries column `rect`, as many as fit; each as wide as the column, a tall one
/// no taller than it is wide.
fn try_cells(rect: Rect, aspect: f64) -> impl Iterator<Item = Rect> {
    let room = rect.width() - 20.0;
    let (w, h) = if aspect >= 1.0 { (room, room / aspect as f32) } else { (room * aspect as f32, room) };
    let top = rect.min.y + 6.0 + 26.0 + 8.0;
    (0..TRIES).map(move |i| Rect::from_min_size(egui::pos2(rect.min.x + 10.0 + (room - w) / 2.0, top + i as f32 * (h + 10.0)), vec2(w, h))).take_while(move |c| c.max.y <= rect.max.y - 4.0)
}

/// The document's resolved lines, faint, on `paper` (the bed's millimetres); `skip` is a layer left out (by position).
fn paint_document(painter: &egui::Painter, paper: Rect, lines: &[crate::canvas::Line], skip: Option<usize>) {
    let k = paper.width() / BED.0 as f32;
    let width = (0.3 * k).clamp(0.6, 1.4);
    let total: usize = lines.iter().map(|l| l.points.len()).sum();
    // A large drawing is thinned for the faint view: it stays a reference, never the try's cost.
    let every = (total / 60_000).max(1);
    for line in lines.iter().filter(|l| Some(l.layer) != skip) {
        let n = line.points.len();
        let pts: Vec<Pos2> = line.points.iter().enumerate().filter(|(i, _)| i % every == 0 || *i == n - 1).map(|(_, p)| paper.min + vec2(p.x as f32 * k, p.y as f32 * k)).collect();
        if pts.len() > 1 {
            painter.add(egui::Shape::line(pts, Stroke::new(width, crate::canvas::inked(line.color, 0.28))));
        }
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
