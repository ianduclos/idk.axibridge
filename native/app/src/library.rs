//! The module library (document mode): the generator and effect browsers of the web app (docs/MODULE-LIBRARY.md),
//! with search, the filter (all, starred, tagged), category chips, sort (name, rating, most used, least used,
//! recently used), stars, personal ratings, tags, a small identifier picture of each module, and named
//! starting-settings presets.
//!
//! **Placement, a first one:** its own dialog (Layer > Module Library…, Cmd+L), not a panel: the main window is
//! Ian's to arrange. Alternatives for him: a tab beside Layers in the side panel; the web's preset row inside each
//! inspector row; the New Layer browser growing these columns.
//!
//! **What Use and Apply do** (one undo step each, through the operations the window already sends):
//! * a generator: **Add as layer** makes a new layer with the chosen settings (Defaults is exactly New Layer's
//!   choice, a bench generator opens its bench); **Apply to selected** regenerates the selected layer of that
//!   generator with them (`regenerate`; a baked layer asks for a second click first, as the web asks to confirm).
//! * an effect: **Add to selected** appends a step with the chosen settings to the selected layer; **Apply to step**
//!   replaces the settings of the selected layer's step of that effect (`patch_layer` with its stack).
//! Presets are saved from the selected layer's generator or its step of the effect, updated only on Update selected,
//! renamed and deleted (twice) in the detail pane. Applying never changes a preset.
//!
//! **The file** is the machine's `CONFIG_DIR/module-library/library.json`, shared with the Python app: every change
//! re-reads it and replaces it atomically (`axibridge_document::library`), and the dialog re-reads it when it changes
//! on disk, so the web app's stars and presets show here. Usage is counted as the web app counts it (a generator
//! made or regenerated, an effect step added or given new settings, never a preview, an undo or a browse).
//!
//! **Identifier pictures** are rendered from the real module by the Python app's own one-shot renderer
//! (`python -m axibridge.module_thumbnail_worker`, an isolated process that writes nothing but its answer), two at a
//! time, only for rows shown, and cached as SVG in `CONFIG_DIR/module-library/native-thumbnails/` keyed by the
//! module's catalog entry (schema, defaults, representative settings). Without Python a module keeps its name only.

use crate::Scene;
use axibridge_document::catalog::catalog;
use axibridge_document::library::{self as lib, Change, EFFECT, Kind, Library, SOURCE};
use craft::ui::buttons::{Button, ToggleButton};
use craft::ui::choice::Rating;
use craft::ui::contract::{Bind, Entry, Props as _, Show as _, ShowContainer as _};
use craft::ui::dialog::Dialog;
use craft::ui::display::{Shade, Text};
use craft::ui::pickers::Select;
use craft::ui::runtime::focus::Initial;
use craft::ui::sections::{DialogRole, FooterButton};
use craft::ui::text::{ChipField, TextField};
use egui::{Color32, Pos2, Rect, Sense, Stroke, Ui, Vec2};
use serde_json::{Map, Value, json};
use std::collections::{HashMap, VecDeque};
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant, SystemTime};

/// How often the library file's size and time are looked at while the dialog is open.
const WATCH_EVERY: Duration = Duration::from_millis(700);
/// The longest an identifier picture may take (the web's is 12 s).
const PICTURE_TIMEOUT: Duration = Duration::from_secs(20);

// -- identifier pictures ------------------------------------------------------------------------------------------

/// A picture as polylines in its own view box (x, y, w, h).
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Picture {
    pub view: (f64, f64, f64, f64),
    pub lines: Vec<Vec<(f64, f64)>>,
}

impl Picture {
    /// The picture of `gallery.thumbnail`'s SVG: its `viewBox` and every `<polyline points="x,y ...">`.
    pub fn from_svg(svg: &str) -> Option<Picture> {
        let attr = |from: &str, name: &str| -> Option<String> {
            let at = from.find(&format!("{name}=\""))? + name.len() + 2;
            let end = from[at..].find('"')? + at;
            Some(from[at..end].to_owned())
        };
        let view: Vec<f64> = attr(svg, "viewBox")?.split_whitespace().filter_map(|v| v.parse().ok()).collect();
        let [x, y, w, h] = view[..] else { return None };
        let mut lines = Vec::new();
        for piece in svg.split("<polyline").skip(1) {
            let Some(points) = attr(piece, "points") else { continue };
            let line: Vec<(f64, f64)> = points
                .split_whitespace()
                .filter_map(|pair| {
                    let (a, b) = pair.split_once(',')?;
                    Some((a.parse().ok()?, b.parse().ok()?))
                })
                .collect();
            if line.len() > 1 {
                lines.push(line);
            }
        }
        Some(Picture { view: (x, y, w, h), lines })
    }

    /// A picture of these lines with `gallery.thumbnail_bounds`' padding.
    pub fn of_lines(lines: &[Vec<(f64, f64)>]) -> Picture {
        let pts = lines.iter().flatten();
        let (mut x0, mut y0, mut x1, mut y1) = (f64::INFINITY, f64::INFINITY, f64::NEG_INFINITY, f64::NEG_INFINITY);
        for &(x, y) in pts {
            x0 = x0.min(x);
            y0 = y0.min(y);
            x1 = x1.max(x);
            y1 = y1.max(y);
        }
        if !x0.is_finite() {
            return Picture::default();
        }
        let span = (x1 - x0).max(y1 - y0).max(1.0);
        let pad = span * 0.06;
        Picture { view: (x0 - pad, y0 - pad, x1 - x0 + 2.0 * pad, y1 - y0 + 2.0 * pad), lines: lines.to_vec() }
    }

    /// Draws the picture fitted into `rect` on a paper tile, lines in `ink`.
    pub fn paint(&self, ui: &Ui, rect: Rect, ink: Color32) {
        let painter = ui.painter_at(rect);
        painter.rect_filled(rect, 3.0, Color32::from_rgb(0xf2, 0xf0, 0xe5));
        let (vx, vy, vw, vh) = self.view;
        if vw <= 0.0 || vh <= 0.0 {
            return;
        }
        let inner = rect.shrink(3.0);
        let scale = (f64::from(inner.width()) / vw).min(f64::from(inner.height()) / vh);
        let off = Vec2::new((inner.width() - (vw * scale) as f32) / 2.0, (inner.height() - (vh * scale) as f32) / 2.0);
        let to = |&(x, y): &(f64, f64)| Pos2::new(inner.left() + ((x - vx) * scale) as f32, inner.top() + ((y - vy) * scale) as f32) + off;
        for line in &self.lines {
            painter.add(egui::Shape::line(line.iter().map(to).collect(), Stroke::new(1.0, ink)));
        }
    }
}

/// Where one module's identifier picture stands.
#[derive(Clone)]
pub enum Pic {
    Waiting(Instant),
    Ready(Arc<Picture>),
    /// Rendering failed or Python is not here: the name identifies the module.
    None(String),
}

/// The identifier pictures: asked for lazily, rendered two at a time on worker threads, cached on disk.
pub struct Pictures {
    cache_dir: PathBuf,
    shared: Arc<Mutex<PicShared>>,
    workers: usize,
}

#[derive(Default)]
struct PicShared {
    known: HashMap<(String, String), Pic>,
    queue: VecDeque<(String, String)>,
    wake: Option<egui::Context>,
}

/// A stable key for a module's picture: its kind, id and catalog entry (schema, defaults, representative params).
fn picture_key(kind: &str, id: &str) -> String {
    let entry = lib::module(if kind == SOURCE { SOURCE } else { EFFECT }, id).map(|e| e.to_string()).unwrap_or_default();
    let digest = axibridge_engine::sha256::sha256(format!("{kind}\0{id}\0{entry}").as_bytes());
    digest.iter().take(12).map(|b| format!("{b:02x}")).collect()
}

/// Renders one picture with the Python app's renderer: the module's representative params on stdin, the SVG out.
fn render_with_python(kind: &str, id: &str) -> Result<String, String> {
    use std::io::{Read as _, Write as _};
    if std::env::var_os("AXIBRIDGE_NO_DOOR").is_some_and(|v| !v.is_empty() && v != "0") {
        return Err("Python is off".into());
    }
    let repo = axibridge_document::door::repo();
    let python = repo.join(".venv/bin/python");
    if !python.is_file() {
        return Err(format!("no Python at {}", python.display()));
    }
    let entry = lib::module(if kind == SOURCE { SOURCE } else { EFFECT }, id)?;
    let params = entry.get("representative_params").cloned().unwrap_or_else(|| json!({}));
    let request = json!({ "kind": kind, "module": id, "params": params }).to_string();
    let mut child = std::process::Command::new(python)
        .args(["-m", "axibridge.module_thumbnail_worker"])
        .current_dir(&repo)
        .stdin(std::process::Stdio::piped())
        .stdout(std::process::Stdio::piped())
        .stderr(std::process::Stdio::null())
        .spawn()
        .map_err(|e| e.to_string())?;
    if let Some(mut stdin) = child.stdin.take() {
        let _ = stdin.write_all(request.as_bytes());
    }
    let mut stdout = child.stdout.take().ok_or("no output")?;
    let reader = std::thread::spawn(move || {
        let mut out = String::new();
        let _ = stdout.read_to_string(&mut out);
        out
    });
    let started = Instant::now();
    loop {
        if let Some(status) = child.try_wait().map_err(|e| e.to_string())? {
            let out = reader.join().unwrap_or_default();
            return if status.success() && !out.is_empty() { Ok(out) } else { Err("no picture".into()) };
        }
        if started.elapsed() > PICTURE_TIMEOUT {
            let _ = child.kill();
            let _ = child.wait();
            return Err("the picture took too long".into());
        }
        std::thread::sleep(Duration::from_millis(30));
    }
}

impl Pictures {
    pub fn new(cache_dir: PathBuf) -> Pictures {
        Pictures { cache_dir, shared: Arc::new(Mutex::new(PicShared::default())), workers: 0 }
    }

    /// The picture of a module, asked for when it is not known yet (rendered behind, the window repainted when it
    /// lands).
    pub fn get(&mut self, ctx: &egui::Context, kind: &str, id: &str) -> Pic {
        let key = (kind.to_owned(), id.to_owned());
        let mut shared = self.shared.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
        if let Some(found) = shared.known.get(&key) {
            return found.clone();
        }
        let file = self.cache_dir.join(format!("{kind}-{id}-{}.svg", picture_key(kind, id)));
        if let Some(picture) = std::fs::read_to_string(&file).ok().as_deref().and_then(Picture::from_svg) {
            let pic = Pic::Ready(Arc::new(picture));
            shared.known.insert(key, pic.clone());
            return pic;
        }
        let pic = Pic::Waiting(Instant::now());
        shared.known.insert(key.clone(), pic.clone());
        shared.queue.push_back(key);
        shared.wake = Some(ctx.clone());
        drop(shared);
        while self.workers < 2 {
            self.workers += 1;
            let shared = self.shared.clone();
            let dir = self.cache_dir.clone();
            std::thread::spawn(move || picture_worker(shared, dir));
        }
        pic
    }

    /// How many pictures are being rendered or wait for it.
    pub fn pending(&self) -> usize {
        let shared = self.shared.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
        shared.known.values().filter(|p| matches!(p, Pic::Waiting(_))).count()
    }

    pub fn ready(&self) -> usize {
        let shared = self.shared.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
        shared.known.values().filter(|p| matches!(p, Pic::Ready(_))).count()
    }
}

/// A picture worker: takes the next module asked for, renders it, caches the SVG (temporary file, then rename).
fn picture_worker(shared: Arc<Mutex<PicShared>>, dir: PathBuf) {
    loop {
        let next = shared.lock().unwrap_or_else(std::sync::PoisonError::into_inner).queue.pop_front();
        let Some((kind, id)) = next else {
            std::thread::sleep(Duration::from_millis(120));
            continue;
        };
        let result = render_with_python(&kind, &id).and_then(|svg| {
            let picture = Picture::from_svg(&svg).ok_or("an unreadable picture")?;
            let file = dir.join(format!("{kind}-{id}-{}.svg", picture_key(&kind, &id)));
            let _ = axibridge_document::ops::pens::write_atomic(&file, svg.as_bytes());
            Ok(picture)
        });
        let mut guard = shared.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
        let pic = match result {
            Ok(p) => Pic::Ready(Arc::new(p)),
            Err(why) => Pic::None(why.to_string()),
        };
        guard.known.insert((kind, id), pic);
        if let Some(ctx) = &guard.wake {
            ctx.request_repaint();
        }
    }
}

// -- the store, as the window holds it ----------------------------------------------------------------------------

/// Which modules a browser shows.
#[derive(Clone, Copy, PartialEq, Eq, Debug, Default, Hash)]
pub enum Filter {
    #[default]
    All,
    Starred,
    Tagged,
}

#[derive(Clone, Copy, PartialEq, Eq, Debug, Default, Hash)]
pub enum Sort {
    #[default]
    Name,
    Rating,
    MostUsed,
    LeastUsed,
    Recent,
}

/// One browser's state, kept while the window runs (the web keeps search, filters and scroll per page).
#[derive(Clone, Default)]
pub struct BrowserState {
    pub query: String,
    pub filter: Filter,
    pub category: String,
    pub sort: Sort,
    pub selected: Option<String>,
    /// The preset chosen for each module ("" is Defaults).
    pub preset: HashMap<String, String>,
    /// The tags being edited, for the module they were edited on.
    pub tags: Option<(String, Vec<String>)>,
}

/// A name being typed: for a new preset or a rename.
pub struct NamePrompt {
    pub rename: Option<String>,
    pub text: String,
    /// Enter was pressed: the name is taken at the next pass, once the field has committed what was typed.
    pub submit: bool,
}

/// The library as the window knows it, and its dialog.
pub struct LibraryUi {
    pub path: PathBuf,
    pub lib: Library,
    stamp: Option<(SystemTime, u64)>,
    looked: Option<Instant>,
    /// The last read or write problem, shown in the dialog (a file this build cannot read is never written over).
    pub problem: String,
    pub pictures: Pictures,
    /// Open on this kind at the next pass (the command).
    pub wanted: Option<Kind>,
    pub open: bool,
    pub kind: Kind,
    pub states: [BrowserState; 2],
    pub prompt: Option<NamePrompt>,
    /// A second click confirms: a preset's Delete, a baked layer's Apply.
    pub confirm: Option<&'static str>,
    /// What the last action did or why it did not, for the dialog and `ui.inspect`.
    pub last: String,
    /// The list scrolls to the selected module at the next pass (the dialog opened on the selected layer's).
    scroll: bool,
    /// Opened as New Layer (the catalogue, Z3): the search field takes the focus, so typing and Enter add a layer.
    pub as_new_layer: bool,
    /// Opened as Open a Bench (the title bar's Bench with no bench to go back to): the catalogue narrowed to
    /// generators, and picking one opens its bench instead of adding a layer. `bench_wanted` asks for it at the next
    /// opening.
    pub for_bench: bool,
    pub bench_wanted: bool,
    /// The rows shown last pass (id, label), for `ui.inspect`.
    shown: Vec<(String, String)>,
    /// The search field had the focus at the end of the last pass (Enter there adds the lead row).
    search_focused: bool,
}

fn stamp_of(path: &Path) -> Option<(SystemTime, u64)> {
    let md = std::fs::metadata(path).ok()?;
    Some((md.modified().ok()?, md.len()))
}

impl LibraryUi {
    pub fn new(config_dir: &Path) -> LibraryUi {
        let path = lib::file_in(config_dir);
        let pictures = Pictures::new(config_dir.join("module-library").join("native-thumbnails"));
        let mut ui = LibraryUi {
            path,
            lib: Library::default(),
            stamp: None,
            looked: None,
            problem: String::new(),
            pictures,
            wanted: None,
            open: false,
            kind: SOURCE,
            states: [BrowserState::default(), BrowserState::default()],
            prompt: None,
            confirm: None,
            last: String::new(),
            scroll: false,
            as_new_layer: false,
            for_bench: false,
            bench_wanted: false,
            shown: Vec::new(),
            search_focused: false,
        };
        ui.reread();
        ui
    }

    fn reread(&mut self) {
        self.stamp = stamp_of(&self.path);
        match lib::read(&self.path) {
            Ok(read) => {
                self.lib = read;
                self.problem.clear();
            }
            Err(why) => self.problem = format!("the library file cannot be read, so nothing is written to it: {why}"),
        }
    }

    /// Re-reads the file when it changed on disk (the web app's edits), at most every `WATCH_EVERY`.
    pub fn watch(&mut self) {
        if self.looked.is_some_and(|t| t.elapsed() < WATCH_EVERY) {
            return;
        }
        self.looked = Some(Instant::now());
        if stamp_of(&self.path) != self.stamp {
            self.reread();
        }
    }

    /// One change to the file: re-read, changed, written. The library shown is what was written.
    pub fn write(&mut self, change: Change) -> Result<Value, String> {
        match lib::change(&self.path, &change) {
            Ok((written, made)) => {
                self.lib = written;
                self.stamp = stamp_of(&self.path);
                self.problem.clear();
                Ok(made)
            }
            Err(why) => {
                self.last = format!("not saved: {why}");
                Err(why)
            }
        }
    }

    pub fn state(&mut self) -> &mut BrowserState {
        &mut self.states[usize::from(self.kind == EFFECT)]
    }

    /// For `ui.inspect`: the dialog, the library's counts and the pictures.
    pub fn report(&self) -> Value {
        let st = &self.states[usize::from(self.kind == EFFECT)];
        json!({
            "open": self.open,
            "kind": self.kind,
            "query": st.query,
            "selected": st.selected,
            "presets": self.lib.presets.len(),
            "preferences": self.lib.preferences.len(),
            "path": self.path,
            "problem": self.problem,
            "last": self.last,
            "pictures": { "ready": self.pictures.ready(), "pending": self.pictures.pending() },
            "as_new_layer": self.as_new_layer, "for_bench": self.for_bench, "filter": format!("{:?}", st.filter), "category": st.category,
            "rows": self.shown.iter().map(|(id, label)| json!({"id": id, "label": label})).collect::<Vec<_>>(),
        })
    }
}

/// Records one use of a module in the library file, best effort (a failure is logged, never refuses the edit), on
/// a thread of its own so the window never waits on the disk for it.
pub fn record_use(config_dir: &Path, kind: Kind, module: &str) {
    if lib::module(kind, module).is_err() {
        return;
    }
    let path = lib::file_in(config_dir);
    let change = Change::RecordUse { kind, module: module.to_owned() };
    std::thread::spawn(move || {
        if let Err(why) = lib::change(&path, &change) {
            eprintln!("axibridge-native: could not record the use of {module}: {why}", module = match &change {
                Change::RecordUse { module, .. } => module.as_str(),
                _ => "",
            });
        }
    });
}

/// The uses an operation makes, judged against the layer before it as `api.py` judges them: a generator layer
/// made or regenerated (a coalesced run once: only its first step counts), a shape op, and an effect whose
/// (module, settings) pair is new to the layer's stack.
pub fn uses_of(op: &Value, before: Option<&axibridge_document::model::State>) -> Vec<(Kind, String)> {
    let s = |v: &Value, k: &str| v.get(k).and_then(Value::as_str).unwrap_or("").to_owned();
    let layer = |id: &str| before.and_then(|st| st.layer(id).ok().cloned());
    let generator_of = |id: &str| layer(id).and_then(|l| l.get("source").and_then(|src| src.get("generator")).and_then(Value::as_str).map(str::to_owned));
    match s(op, "op").as_str() {
        "add_generator_layer" => vec![(SOURCE, s(op, "module"))],
        "regenerate" => generator_of(&s(op, "id")).map(|m| vec![(SOURCE, m)]).unwrap_or_default(),
        // `api.py` records the layer's generator after the op: a pen or brush layer has become a shape layer.
        "append_shape_op" => generator_of(&s(op, "id")).map(|_| vec![(SOURCE, "shape".to_owned())]).unwrap_or_default(),
        "patch_layer" => {
            let Some(new) = op.get("patch").and_then(|p| p.get("effects")).and_then(Value::as_array) else { return Vec::new() };
            let old = layer(&s(op, "id")).and_then(|l| l.get("effects").and_then(Value::as_array).cloned()).unwrap_or_default();
            let sig = |step: &Value| (s(step, "effect"), axibridge_engine::params::canonical_json(step.get("params").unwrap_or(&Value::Null)));
            let mut left: Vec<(String, String)> = old.iter().map(sig).collect();
            let mut used = Vec::new();
            for step in new {
                let key = sig(step);
                match left.iter().position(|k| *k == key) {
                    Some(at) => {
                        left.remove(at);
                    }
                    None => {
                        if !used.iter().any(|(_, m): &(Kind, String)| *m == key.0) {
                            used.push((EFFECT, key.0));
                        }
                    }
                }
            }
            used
        }
        _ => Vec::new(),
    }
}

// -- the dialog ---------------------------------------------------------------------------------------------------

/// One row of a browser: a module of the catalog with what the library says about it.
struct Row {
    id: String,
    label: String,
    description: String,
    categories: Vec<String>,
    available: bool,
    pref: Value,
    presets: Vec<(String, String)>,
}

/// The catalogue's first entries (New Layer > Pen, Freehand, Shape): an empty layer of a drawn kind, its tool taken.
/// Id, label, what it is.
pub const DRAW_ROWS: [(&str, &str, &str); 3] = [
    ("draw:pen", "Pen", "An empty pen layer: the Pen is taken, so the next click on the paper places an anchor."),
    ("draw:freehand", "Freehand", "An empty drawing layer: Draw is taken, so the next stroke on the paper draws into it."),
    ("draw:shape", "Shape", "An empty shape layer: the Shape tool is taken, so the next drag on the paper makes a rectangle."),
];

/// A small picture of a drawn kind, for its row and its detail: a curve, a scribble, a rectangle.
fn draw_glyph(ui: &Ui, rect: Rect, id: &str) {
    let ink = Stroke::new(1.5, Color32::from_rgb(0x10, 0x0f, 0x0f));
    ui.painter().rect_filled(rect, 3.0, Color32::from_rgb(0xe6, 0xe4, 0xd9));
    let at = |x: f32, y: f32| Pos2::new(rect.left() + x * rect.width(), rect.top() + y * rect.height());
    let points: Vec<Pos2> = match id {
        "draw:pen" => (0..=24).map(|i| {
            let t = i as f32 / 24.0;
            at(0.15 + 0.7 * t, 0.7 - 0.45 * (std::f32::consts::PI * t).sin())
        }).collect(),
        "draw:freehand" => (0..=40).map(|i| {
            let t = i as f32 / 40.0;
            at(0.15 + 0.7 * t, 0.5 + 0.18 * (t * 19.0).sin() * (1.0 - 0.5 * t))
        }).collect(),
        _ => vec![at(0.25, 0.25), at(0.75, 0.25), at(0.75, 0.75), at(0.25, 0.75), at(0.25, 0.25)],
    };
    ui.painter().add(egui::Shape::line(points, ink));
}

fn category_label(c: &str) -> &str {
    match c {
        "procedural" => "Procedural",
        "image" => "Image",
        "bench" => "Bench",
        "line" => "Line",
        "shape" => "Shape",
        "agnostic" => "Agnostic",
        other => other,
    }
}

fn categories_of(kind: Kind) -> &'static [&'static str] {
    if kind == SOURCE { &["procedural", "image", "bench"] } else { &["line", "shape", "agnostic"] }
}

fn str_of<'a>(v: &'a Value, k: &str) -> &'a str {
    v.get(k).and_then(Value::as_str).unwrap_or("")
}

/// The rows a browser shows, filtered, searched and sorted as the web's `render()` does.
fn rows(library: &Library, kind: Kind, st: &BrowserState, catalogue: bool, drawn_kinds: bool) -> Vec<Row> {
    let c = catalog();
    let all = if kind == SOURCE { &c.sources } else { &c.effects };
    let query = st.query.trim().to_lowercase();
    let mut out: Vec<Row> = all
        .iter()
        .filter(|m| kind == EFFECT || m.get("listed").and_then(Value::as_bool).unwrap_or(true))
        .map(|m| {
            let id = str_of(m, "id").to_owned();
            let cats = m.get("library_categories").and_then(Value::as_array).map(|a| a.iter().filter_map(Value::as_str).map(str::to_owned).collect()).unwrap_or_default();
            Row {
                label: if str_of(m, "label").is_empty() { id.clone() } else { str_of(m, "label").to_owned() },
                description: str_of(m, "description").to_owned(),
                categories: cats,
                available: m.get("available").and_then(Value::as_bool).unwrap_or(true),
                pref: lib::preference_of(library, kind, &id),
                presets: lib::presets_for(library, kind, &id).iter().map(|p| (str_of(p, "id").to_owned(), str_of(p, "name").to_owned())).collect(),
                id,
            }
        })
        // Open a Bench lists only the generators that have a bench (not the drawn sources).
        .filter(|r| drawn_kinds || kind != SOURCE || crate::bench::Kind::bench_for(&r.id).is_some())
        .filter(|r| {
            let tags: Vec<&str> = r.pref["tags"].as_array().map(|t| t.iter().filter_map(Value::as_str).collect()).unwrap_or_default();
            // The catalogue (New Layer): a typed search looks through every generator; stars narrow only what is
            // browsed, never what is asked for by name (as New Layer's quick list did).
            let filter = if catalogue && !query.is_empty() { Filter::All } else { st.filter };
            let passes = match filter {
                Filter::All => true,
                Filter::Starred => r.pref["starred"].as_bool().unwrap_or(false),
                Filter::Tagged => !tags.is_empty(),
            };
            let in_category = st.category.is_empty() || r.categories.iter().any(|c| *c == st.category);
            let words = [r.label.as_str(), r.id.as_str(), r.description.as_str()].into_iter().chain(tags).chain(r.presets.iter().map(|(_, n)| n.as_str()));
            let found = query.is_empty() || words.collect::<Vec<_>>().join(" ").to_lowercase().contains(&query);
            passes && in_category && found
        })
        .collect();
    // The catalogue: a match by name hides the matches found only in a description or a tag.
    if catalogue && !query.is_empty() {
        let named = |r: &Row| r.label.to_lowercase().contains(&query) || r.id.to_lowercase().contains(&query);
        if out.iter().any(named) {
            out.retain(named);
        }
    }
    let num = |r: &Row, k: &str| r.pref[k].as_i64().unwrap_or(-1);
    out.sort_by(|a, b| {
        let by_name = a.label.to_lowercase().cmp(&b.label.to_lowercase());
        let first = match st.sort {
            Sort::Name => std::cmp::Ordering::Equal,
            Sort::Rating => num(b, "rating").cmp(&num(a, "rating")),
            Sort::MostUsed => num(b, "use_count").cmp(&num(a, "use_count")),
            Sort::LeastUsed => num(a, "use_count").max(0).cmp(&num(b, "use_count").max(0)),
            Sort::Recent => str_of(&b.pref, "last_used_at").cmp(str_of(&a.pref, "last_used_at")),
        };
        first.then(by_name)
    });
    // The catalogue (Z3): New Layer's drawn kinds first, while nothing narrows the generators to a kind of module.
    if drawn_kinds && kind == SOURCE && st.filter != Filter::Tagged && st.category.is_empty() {
        let drawn = DRAW_ROWS.iter().filter(|(_, label, _)| query.is_empty() || label.to_lowercase().contains(&query));
        let drawn: Vec<Row> = drawn
            .map(|(id, label, what)| Row { id: (*id).to_owned(), label: (*label).to_owned(), description: (*what).to_owned(), categories: Vec::new(), available: true, pref: Value::Null, presets: Vec::new() })
            .collect();
        out.splice(0..0, drawn);
    }
    out
}

/// The generators that open in a bench, for the picker at the top of the bench's column: the starred ones first, then
/// by the catalogue's groups (procedural, image, bench, then any other), each by name; every generator once. Unlisted
/// generators are left out, as the catalogue leaves them out.
pub fn bench_entries(library: &Library) -> Vec<Entry<String>> {
    let c = catalog();
    let stars = crate::quick::starred(library, "source");
    let mut all: Vec<(String, String, Vec<String>, bool)> = c
        .sources
        .iter()
        .filter(|m| m.get("listed").and_then(Value::as_bool).unwrap_or(true))
        .map(|m| {
            let id = str_of(m, "id").to_owned();
            let label = if str_of(m, "label").is_empty() { id.clone() } else { str_of(m, "label").to_owned() };
            let cats = m.get("library_categories").and_then(Value::as_array).map(|a| a.iter().filter_map(Value::as_str).map(str::to_owned).collect()).unwrap_or_default();
            (id, label, cats, m.get("available").and_then(Value::as_bool).unwrap_or(true))
        })
        .filter(|(id, ..)| crate::bench::Kind::bench_for(id).is_some())
        .collect();
    // Finishes draws on the selected shapes: a bench of this app's own, with no generator in the catalogue.
    all.push((axibridge_engine::finish::MODULE.into(), "Finishes".into(), vec!["bench".into()], true));
    all.sort_by(|a, b| a.1.to_lowercase().cmp(&b.1.to_lowercase()));
    let item = |(id, label, _, available): &(String, String, Vec<String>, bool)| {
        let e = Entry::new(id.clone(), label.clone());
        if *available { e } else { e.disabled_reason("Not available on this machine") }
    };
    let mut out = Vec::new();
    let (starred, rest): (Vec<_>, Vec<_>) = all.into_iter().partition(|r| stars.contains(&r.0));
    if !starred.is_empty() {
        out.push(Entry::heading("Starred"));
        out.extend(starred.iter().map(item));
    }
    let groups = categories_of(SOURCE);
    let group_of = |cats: &[String]| groups.iter().position(|g| cats.iter().any(|c| c == g)).unwrap_or(groups.len());
    for at in 0..=groups.len() {
        let members: Vec<_> = rest.iter().filter(|r| group_of(&r.2) == at).collect();
        if members.is_empty() {
            continue;
        }
        out.push(Entry::heading(groups.get(at).map_or("Other", |g| category_label(g))));
        out.extend(members.into_iter().map(item));
    }
    out
}

/// What a click in the dialog asks for, done once the dialog is drawn.
enum Act {
    Kind(Kind),
    /// Open in Bench: the generator in its bench (its own, else the generic one).
    Bench(String),
    Select(String),
    Star(String, bool),
    Rate(String, Option<u8>),
    SaveTags(String, Vec<String>),
    Use(String, String),
    Apply(String, String),
    SaveAs(String, String),
    Update(String, String),
    Rename(String, String),
    Delete(String),
}

/// The lead layer as the library sees it: its id, name, generator and the index of its first step of `effect`.
struct Lead {
    id: String,
    name: String,
    generator: Option<String>,
    baked: bool,
    step: Option<usize>,
}

fn lead_of(scene: &Scene, kind: Kind, module: &str) -> Option<Lead> {
    let layer = scene.selected.last().and_then(|at| scene.layers.get(*at))?;
    Some(Lead {
        id: layer.id.clone(),
        name: layer.name.clone(),
        generator: layer.source.generator.clone(),
        baked: layer.source.kind == "baked",
        step: if kind == EFFECT { layer.effects.iter().position(|s| s.effect == module) } else { None },
    })
}

/// Shows the Module Library while it is open.
pub fn show(ui: &mut Ui, scene: &mut Scene) {
    // The inspector's Add effect picked "All effects…" (`quick.rs`).
    if crate::quick::take_all_effects() {
        scene.modlib.wanted = Some(EFFECT);
    }
    if let Some(kind) = scene.modlib.wanted.take() {
        scene.modlib.as_new_layer = std::mem::take(&mut scene.modlib_new_layer);
        scene.modlib.for_bench = std::mem::take(&mut scene.modlib.bench_wanted) && scene.modlib.as_new_layer;
        if scene.worker.remote().is_none() {
            scene.status = "the module library is for documents; in engine mode the web app's browsers edit it".into();
        } else {
            scene.modlib.open = true;
            scene.modlib.kind = kind;
            // The catalogue starts afresh: no search, no category, the first row; stars narrow it while any
            // generator is starred, as New Layer's quick list did (`quick.rs`).
            if scene.modlib.as_new_layer {
                let stars = crate::quick::starred(&scene.modlib.lib, "source");
                let any = scene.modules.source_order.iter().any(|id| stars.contains(id));
                let st = scene.modlib.state();
                st.query.clear();
                st.category.clear();
                st.selected = None;
                st.filter = if any { Filter::Starred } else { Filter::All };
            }
            // The selected layer's generator is the module shown first, as the web's browser keeps the current one.
            let own = scene.selected.last().and_then(|at| scene.layers.get(*at)).and_then(|l| l.source.generator.clone());
            if let Some(own) = own.filter(|_| kind == SOURCE && !scene.modlib.as_new_layer) {
                scene.modlib.states[0].selected = Some(own);
                scene.modlib.scroll = true;
            }
        }
    }
    if !scene.modlib.open {
        return;
    }
    scene.modlib.watch();
    let ctx = ui.ctx().clone();
    ctx.request_repaint_after(WATCH_EVERY);
    let kind = scene.modlib.kind;
    let st = scene.modlib.state().clone();
    let list = rows(&scene.modlib.lib, kind, &st, scene.modlib.as_new_layer, !scene.modlib.for_bench);
    let mut selected = st.selected.clone().filter(|id| list.iter().any(|r| r.id == *id)).or_else(|| list.first().map(|r| r.id.clone()));
    let keyed = crate::library_keys::step(ui, &list.iter().map(|r| r.id.as_str()).collect::<Vec<_>>(), &mut selected);
    let lead = selected.as_deref().and_then(|m| lead_of(scene, kind, m));
    let mut acts: Vec<Act> = Vec::new();
    let mut open = scene.modlib.open;
    let mut state = st.clone();
    let mut prompt = scene.modlib.prompt.take();
    let confirm = scene.modlib.confirm;
    let tag_counts = {
        let mut counts: HashMap<String, usize> = HashMap::new();
        for p in &scene.modlib.lib.preferences {
            for t in p["tags"].as_array().into_iter().flatten().filter_map(Value::as_str) {
                *counts.entry(t.to_owned()).or_default() += 1;
            }
        }
        let mut v: Vec<(String, usize)> = counts.into_iter().collect();
        v.sort_by(|a, b| b.1.cmp(&a.1).then_with(|| a.0.cmp(&b.0)));
        v
    };
    let modlib = &mut scene.modlib;
    let scroll = std::mem::take(&mut modlib.scroll) || keyed;
    // Enter in the search field (a single-line field gives the focus up on Enter, so the last pass's focus says where
    // it was pressed), or with nothing focused.
    let enter = ui.input(|i| i.key_pressed(egui::Key::Enter));
    let nothing_focused = ctx.memory(|m| m.focused().is_none());
    let mut submitted = enter && (modlib.search_focused || nothing_focused);
    // New Layer opens it with the search field focused (Z3's fast keyboard route: type, arrows, Enter adds).
    let focus = if modlib.as_new_layer { Initial::FirstField } else { Initial::Keep };
    let title = match (modlib.as_new_layer, modlib.for_bench) {
        (true, true) => "Open a Bench",
        (true, false) => "New Layer",
        _ => "Module Library",
    };
    let _ = Dialog::new(title)
        .opened(Bind::bound(&mut open))
        .close_on_enter(false)
        .initial_focus(focus)
        .buttons([FooterButton::new("Close", DialogRole::Cancel)])
        .show(ui, |ui, _| {
            ui.horizontal(|ui| {
                for (k, label) in [(SOURCE, "Generators"), (EFFECT, "Effects")] {
                    if ToggleButton::new(label, Bind::given(kind == k)).id_salt(("lib-kind", label)).show(ui).value().is_some() && kind != k {
                        acts.push(Act::Kind(k));
                    }
                }
            });
            let search = if kind == SOURCE { "Search generators, tags and presets" } else { "Search effects, tags and presets" };
            let typed = TextField::search(search, Bind::bound(&mut state.query)).id_salt(("lib-search", kind)).show(ui);
            submitted |= typed.submitted;
            // The field's own response is its frame; the focus is on the text inside it.
            let frame = typed.response.rect;
            modlib.search_focused = ui.ctx().memory(|m| m.focused()).and_then(|id| ui.ctx().read_response(id)).is_some_and(|r| frame.expand(1.0).contains_rect(r.rect));
            ui.horizontal(|ui| {
                let filters = [Entry::new(Filter::All, "All"), Entry::new(Filter::Starred, "Starred"), Entry::new(Filter::Tagged, "Tagged")];
                if let Some(f) = Select::new("Show", Bind::given(state.filter), &filters).id_salt("lib-filter").show(ui).value() {
                    state.filter = *f;
                }
                let sorts = [
                    Entry::new(Sort::Name, "Name"),
                    Entry::new(Sort::Rating, "Rating"),
                    Entry::new(Sort::MostUsed, "Most used"),
                    Entry::new(Sort::LeastUsed, "Least used"),
                    Entry::new(Sort::Recent, "Recently used"),
                ];
                if let Some(s) = Select::new("Sort", Bind::given(state.sort), &sorts).id_salt("lib-sort").show(ui).value() {
                    state.sort = *s;
                }
            });
            ui.horizontal(|ui| {
                let chips = std::iter::once(("", "All")).chain(categories_of(kind).iter().map(|c| (*c, category_label(c))));
                for (value, label) in chips {
                    let on = state.category == value;
                    if ToggleButton::new(label, Bind::given(on)).id_salt(("lib-cat", label)).show(ui).value().is_some() {
                        state.category = if on { String::new() } else { value.to_owned() };
                    }
                }
            });
            ui.add_space(4.0);
            ui.horizontal_top(|ui| {
                ui.vertical(|ui| {
                    ui.set_width(300.0);
                    egui::ScrollArea::vertical().id_salt(("lib-list", kind)).max_height(430.0).auto_shrink([false, false]).show(ui, |ui| {
                        if list.is_empty() {
                            Text::new("No modules match these filters.").shade(Shade::Muted).show(ui);
                        }
                        for row in &list {
                            let on = selected.as_deref() == Some(row.id.as_str());
                            let (clicked, double) = module_row(ui, &mut modlib.pictures, kind, row, on, scroll && on);
                            if clicked {
                                acts.push(Act::Select(row.id.clone()));
                            }
                            // A double click uses it with its chosen settings, as Add as layer (Add to selected) does.
                            if double {
                                let preset = state.preset.get(&row.id).cloned().unwrap_or_default();
                                acts.push(Act::Use(row.id.clone(), preset));
                            }
                        }
                    });
                });
                ui.separator();
                ui.vertical(|ui| {
                    ui.set_width(360.0);
                    if let Some(row) = selected.as_deref().and_then(|id| list.iter().find(|r| r.id == id)) {
                        detail(ui, modlib, kind, row, &mut state, lead.as_ref(), &mut prompt, confirm, &tag_counts, &mut acts);
                    } else {
                        Text::new("No modules match these filters.").shade(Shade::Muted).show(ui);
                    }
                });
            });
            let noun = if kind == SOURCE { "generator" } else { "effect" };
            let mut foot = format!("{} {noun}{}", list.len(), if list.len() == 1 { "" } else { "s" });
            for w in lib::warnings(&modlib.lib) {
                foot.push_str(&format!(" · {w}"));
            }
            let pending = modlib.pictures.pending();
            if pending > 0 {
                foot.push_str(&format!(" · drawing {pending} identifier picture{}", if pending == 1 { "" } else { "s" }));
            }
            Text::new(foot).shade(Shade::Muted).show(ui);
            if !modlib.problem.is_empty() {
                Text::new(modlib.problem.clone()).show(ui);
            }
            if !modlib.last.is_empty() {
                Text::new(modlib.last.clone()).shade(Shade::Muted).show(ui);
            }
        });
    // Enter in the search field adds the module the list leads with, with its chosen settings: a layer (or a drawn
    // kind with its tool, or a bench) for a generator, a step on the selected layer for an effect.
    if submitted
        && prompt.is_none()
        && acts.is_empty()
        && let Some(id) = selected.clone()
    {
        let preset = state.preset.get(&id).cloned().unwrap_or_default();
        acts.push(Act::Use(id, preset));
    }
    state.selected = selected.clone();
    scene.modlib.shown = list.iter().map(|r| (r.id.clone(), r.label.clone())).collect();
    *scene.modlib.state() = state;
    scene.modlib.open = open;
    scene.modlib.prompt = prompt;
    if !acts.is_empty() {
        scene.modlib.confirm = None;
    }
    for act in acts {
        perform(scene, kind, act);
    }
}

/// One browser row: the identifier picture, the name, and a line of stars, rating, use and presets. Whether it was
/// clicked, and double clicked.
fn module_row(ui: &mut Ui, pictures: &mut Pictures, kind: Kind, row: &Row, on: bool, scroll: bool) -> (bool, bool) {
    let (rect, response) = ui.allocate_exact_size(Vec2::new(290.0, 46.0), Sense::click());
    if scroll {
        response.scroll_to_me(Some(egui::Align::Center));
    }
    // A second click on the same row within half a second is a double click, however its presses fell into passes
    // (two in one pass, a scripted pair, or egui's own double click).
    let presses = ui.input(|i| i.events.iter().filter(|e| matches!(e, egui::Event::PointerButton { pressed: true, button: egui::PointerButton::Primary, pos, .. } if rect.contains(*pos))).count());
    let mut double = response.double_clicked() || presses >= 2;
    if response.clicked() && !double {
        let key = egui::Id::new("library-last-row-click");
        let now = ui.input(|i| i.time);
        let last: Option<(String, f64)> = ui.ctx().data(|d| d.get_temp(key));
        double = last.is_some_and(|(id, at)| id == row.id && now - at < 0.5);
        ui.ctx().data_mut(|d| d.insert_temp(key, (row.id.clone(), if double { f64::NEG_INFINITY } else { now })));
    }
    if !ui.is_rect_visible(rect) {
        return (response.clicked(), double);
    }
    let visuals = ui.visuals();
    if on {
        ui.painter().rect_filled(rect, 4.0, visuals.selection.bg_fill);
    } else if response.hovered() {
        ui.painter().rect_filled(rect, 4.0, visuals.widgets.hovered.weak_bg_fill);
    }
    let pic_rect = Rect::from_min_size(rect.min + Vec2::new(4.0, 3.0), Vec2::new(64.0, 40.0));
    if row.id.starts_with("draw:") {
        draw_glyph(ui, pic_rect, &row.id);
    } else { match pictures.get(ui.ctx(), kind, &row.id) {
        Pic::Ready(p) => p.paint(ui, pic_rect, Color32::from_rgb(0x10, 0x0f, 0x0f)),
        Pic::Waiting(_) => {
            ui.painter().rect_filled(pic_rect, 3.0, Color32::from_rgb(0xe6, 0xe4, 0xd9));
            ui.painter().text(pic_rect.center(), egui::Align2::CENTER_CENTER, "drawing…", egui::FontId::proportional(9.0), Color32::from_gray(120));
        }
        Pic::None(_) => {
            ui.painter().rect_stroke(pic_rect, 3.0, Stroke::new(1.0, visuals.widgets.noninteractive.bg_stroke.color), egui::StrokeKind::Inside);
        }
    } }
    let text = visuals.text_color();
    let x = pic_rect.right() + 8.0;
    let label = if row.available { row.label.clone() } else { format!("{} (unavailable)", row.label) };
    ui.painter().text(Pos2::new(x, rect.top() + 6.0), egui::Align2::LEFT_TOP, label, egui::FontId::proportional(13.0), text);
    let mut meta = Vec::new();
    if row.pref["starred"].as_bool().unwrap_or(false) {
        meta.push("starred".to_owned());
    }
    if let Some(r) = row.pref["rating"].as_u64() {
        meta.push(format!("{}{}", "★".repeat(r as usize), "☆".repeat(5 - r as usize)));
    }
    if let Some(n) = row.pref["use_count"].as_u64().filter(|n| *n > 0) {
        meta.push(format!("used {n}"));
    }
    if !row.presets.is_empty() {
        meta.push(format!("{} preset{}", row.presets.len(), if row.presets.len() == 1 { "" } else { "s" }));
    }
    if !meta.is_empty() {
        ui.painter().text(Pos2::new(x, rect.top() + 25.0), egui::Align2::LEFT_TOP, meta.join(" · "), egui::FontId::proportional(11.0), visuals.weak_text_color());
    }
    (response.clicked(), double)
}

/// The detail pane of the selected module.
#[allow(clippy::too_many_arguments)]
fn detail(
    ui: &mut Ui,
    modlib: &mut LibraryUi,
    kind: Kind,
    row: &Row,
    state: &mut BrowserState,
    lead: Option<&Lead>,
    prompt: &mut Option<NamePrompt>,
    confirm: Option<&'static str>,
    tag_counts: &[(String, usize)],
    acts: &mut Vec<Act>,
) {
    if row.id.starts_with("draw:") {
        ui.heading(row.label.clone());
        let (pic_rect, _) = ui.allocate_exact_size(Vec2::new(340.0, 120.0), Sense::hover());
        draw_glyph(ui, pic_rect, &row.id);
        Text::new(row.description.clone()).shade(Shade::Muted).show(ui);
        ui.add_space(6.0);
        if crate::look::main_button("Add as layer").id_salt("lib-use").tooltip("A new empty layer, selected, with its tool: one undo step").show(ui).clicked() {
            acts.push(Act::Use(row.id.clone(), String::new()));
        }
        return;
    }
    let starred = row.pref["starred"].as_bool().unwrap_or(false);
    ui.horizontal(|ui| {
        ui.heading(row.label.clone());
        let label = if starred { "Starred" } else { "Star" };
        if ToggleButton::new(label, Bind::given(starred)).id_salt("lib-star").tooltip("Stars narrow the quick lists").show(ui).value().is_some() {
            acts.push(Act::Star(row.id.clone(), !starred));
        }
    });
    let (pic_rect, _) = ui.allocate_exact_size(Vec2::new(340.0, 120.0), Sense::hover());
    match modlib.pictures.get(ui.ctx(), kind, &row.id) {
        Pic::Ready(p) => p.paint(ui, pic_rect, Color32::from_rgb(0x10, 0x0f, 0x0f)),
        Pic::Waiting(since) => {
            ui.painter().rect_filled(pic_rect, 3.0, Color32::from_rgb(0xe6, 0xe4, 0xd9));
            let note = format!("drawing its picture with Python… {:.0} s", since.elapsed().as_secs_f64());
            ui.painter().text(pic_rect.center(), egui::Align2::CENTER_CENTER, note, egui::FontId::proportional(11.0), Color32::from_gray(110));
            ui.ctx().request_repaint_after(Duration::from_millis(250));
        }
        Pic::None(why) => {
            ui.painter().rect_stroke(pic_rect, 3.0, Stroke::new(1.0, ui.visuals().widgets.noninteractive.bg_stroke.color), egui::StrokeKind::Inside);
            ui.painter().text(pic_rect.center(), egui::Align2::CENTER_CENTER, format!("no picture: {why}"), egui::FontId::proportional(11.0), Color32::from_gray(110));
        }
    }
    if !row.description.is_empty() {
        Text::new(row.description.clone()).shade(Shade::Muted).show(ui);
    }
    ui.add_space(6.0);
    // Presets: Defaults or a named one, then what to do with it.
    let chosen = state.preset.get(&row.id).cloned().filter(|id| row.presets.iter().any(|(p, _)| p == id)).unwrap_or_default();
    let mut entries = vec![Entry::new(String::new(), "Defaults")];
    entries.extend(row.presets.iter().map(|(id, name)| Entry::new(id.clone(), name.clone())));
    if let Some(pick) = Select::new("Preset", Bind::given(chosen.clone()), &entries).id_salt(("lib-preset", row.id.as_str())).show(ui).value() {
        state.preset.insert(row.id.clone(), pick.clone());
    }
    let chosen = state.preset.get(&row.id).cloned().unwrap_or_default();
    let named = !chosen.is_empty();
    let matching = lead.filter(|l| if kind == SOURCE { l.generator.as_deref() == Some(row.id.as_str()) } else { l.step.is_some() });
    ui.horizontal_wrapped(|ui| {
        let (use_label, use_tip) = if kind == SOURCE && modlib.for_bench {
            ("Open in Bench", "Try it in its bench with the chosen settings before keeping a layer")
        } else if kind == SOURCE {
            ("Add as layer", "A new layer of this generator with the chosen settings: one undo step")
        } else {
            ("Add to selected", "A new step of this effect on the selected layer, with the chosen settings: one undo step")
        };
        let can_use = row.available && (kind == SOURCE || lead.is_some());
        if crate::look::main_button(use_label).id_salt("lib-use").enabled(can_use).tooltip(use_tip).show(ui).clicked() {
            acts.push(Act::Use(row.id.clone(), chosen.clone()));
        }
        if kind == SOURCE && !modlib.for_bench && Button::new("Open in Bench").id_salt("lib-bench").enabled(row.available).tooltip("Try it in its bench before keeping a layer (its own bench, else the generic one)").show(ui).clicked() {
            acts.push(Act::Bench(row.id.clone()));
        }
        let apply_label = match (kind, confirm) {
            (SOURCE, Some("apply")) => "Replace the bake: click again",
            (SOURCE, _) => "Apply to selected",
            _ => "Apply to step",
        };
        if Button::new(apply_label).id_salt("lib-apply").enabled(row.available && matching.is_some()).tooltip("The selected layer's settings become the chosen ones: one undo step").show(ui).clicked() {
            acts.push(Act::Apply(row.id.clone(), chosen.clone()));
        }
    });
    let hint = match (lead, matching) {
        (_, Some(l)) if kind == SOURCE => format!("Selected: {} ({} layer{})", l.name, row.label, if l.baked { ", baked" } else { "" }),
        (_, Some(l)) => format!("Selected: {}, its first {} step", l.name, row.label),
        (Some(l), None) if kind == SOURCE => format!("Selected: {} is not a {} layer: Apply and Save need one", l.name, row.label),
        (Some(l), None) => format!("Selected: {} has no {} step: Add to selected first", l.name, row.label),
        (None, _) => "Select a layer to apply settings to it or save its settings".to_owned(),
    };
    Text::new(hint).shade(Shade::Muted).show(ui);
    ui.horizontal_wrapped(|ui| {
        if Button::new("Save as preset…").id_salt("lib-save-as").enabled(matching.is_some()).tooltip("A new named preset from the selected layer's settings").show(ui).clicked() {
            *prompt = Some(NamePrompt { rename: None, text: format!("{} preset", row.label), submit: false });
        }
        if Button::new("Update selected").id_salt("lib-update").enabled(named && matching.is_some()).tooltip("Replace this preset's settings with the selected layer's").show(ui).clicked() {
            acts.push(Act::Update(row.id.clone(), chosen.clone()));
        }
        if Button::new("Rename…").id_salt("lib-rename").enabled(named).show(ui).clicked() {
            let name = row.presets.iter().find(|(p, _)| *p == chosen).map(|(_, n)| n.clone()).unwrap_or_default();
            *prompt = Some(NamePrompt { rename: Some(chosen.clone()), text: name, submit: false });
        }
        let delete = if confirm == Some("delete") { "Delete: click again" } else { "Delete" };
        if Button::new(delete).id_salt("lib-delete").enabled(named).show(ui).clicked() {
            acts.push(Act::Delete(chosen.clone()));
        }
    });
    if let Some(p) = prompt.as_mut() {
        let title = if p.rename.is_some() { "New name" } else { "Preset name" };
        let _ = TextField::new(title, Bind::bound(&mut p.text)).id_salt("lib-name").show(ui);
        let enter = ui.input(|i| i.key_pressed(egui::Key::Enter));
        let mut done = p.submit.then_some(true);
        if enter && !p.submit {
            p.submit = true;
            ui.ctx().request_repaint();
        }
        ui.horizontal(|ui| {
            if Button::new(if p.rename.is_some() { "Rename" } else { "Save preset" }).id_salt("lib-name-ok").show(ui).clicked() {
                done = Some(true);
            }
            if Button::new("Cancel").id_salt("lib-name-cancel").show(ui).clicked() {
                done = Some(false);
            }
        });
        match done {
            Some(true) => {
                let text = p.text.clone();
                match p.rename.clone() {
                    Some(id) => acts.push(Act::Rename(id, text)),
                    None => acts.push(Act::SaveAs(row.id.clone(), text)),
                }
                *prompt = None;
            }
            Some(false) => *prompt = None,
            None => {}
        }
    }
    ui.add_space(6.0);
    // Rating, from one to five, and cleared.
    let rating = row.pref["rating"].as_u64().unwrap_or(0) as u8;
    ui.horizontal(|ui| {
        Text::new("Rating").show(ui);
        if let Some(r) = Rating::new(Bind::given(rating), 5).id_salt("lib-rating").show(ui).value() {
            acts.push(Act::Rate(row.id.clone(), (*r > 0).then_some(*r)));
        }
        if Button::new("Clear rating").id_salt("lib-clear-rating").enabled(rating > 0).show(ui).clicked() {
            acts.push(Act::Rate(row.id.clone(), None));
        }
    });
    // Tags: chips, the most used ones offered, Save tags.
    let saved: Vec<String> = row.pref["tags"].as_array().map(|t| t.iter().filter_map(Value::as_str).map(str::to_owned).collect()).unwrap_or_default();
    let mut draft = match &state.tags {
        Some((m, d)) if *m == row.id => d.clone(),
        _ => saved.clone(),
    };
    let out = ChipField::new("Tags", Bind::bound(&mut draft)).placeholder("Add a tag, then Enter").id_salt(("lib-tags", row.id.as_str())).show(ui);
    let _ = out;
    ui.horizontal_wrapped(|ui| {
        let offered: Vec<String> = tag_counts.iter().filter(|(t, _)| !draft.iter().any(|d| d.eq_ignore_ascii_case(t))).take(6).map(|(t, _)| t.clone()).collect();
        for tag in &offered {
            if Button::new(format!("+ {tag}")).id_salt(("lib-suggest", tag.as_str())).show(ui).clicked() {
                draft.push(tag.clone());
            }
        }
    });
    if Button::new("Save tags").id_salt("lib-save-tags").enabled(draft != saved).show(ui).clicked() {
        acts.push(Act::SaveTags(row.id.clone(), draft.clone()));
    }
    state.tags = Some((row.id.clone(), draft));
    let used = row.pref["use_count"].as_u64().unwrap_or(0);
    let when = str_of(&row.pref, "last_used_at");
    let usage = if used == 0 { "Not used yet".to_owned() } else { format!("Used {used} time{}, last {}", if used == 1 { "" } else { "s" }, when.get(..16).unwrap_or(when).replace('T', " ")) };
    Text::new(usage).shade(Shade::Muted).show(ui);
}

/// The params a layer of `module` has now: a generator's source params, or its first step of the effect.
fn current_params(scene: &Scene, kind: Kind, module: &str) -> Option<(String, Option<usize>, Map<String, Value>)> {
    let lead = lead_of(scene, kind, module)?;
    let layer = scene.layers.iter().find(|l| l.id == lead.id)?;
    if kind == SOURCE {
        (lead.generator.as_deref() == Some(module)).then(|| (lead.id.clone(), None, layer.source.params.clone().unwrap_or_default()))
    } else {
        let at = lead.step?;
        Some((lead.id.clone(), Some(at), layer.effects[at].params.clone()))
    }
}

/// The document's own copy of a layer's effect stack (JSON as stored), to patch.
fn stored_effects(scene: &Scene, id: &str) -> Option<Vec<Value>> {
    let state = scene.worker.remote()?.published().state.clone();
    state.layer(id).ok()?.get("effects").and_then(Value::as_array).cloned()
}

fn preset_record(scene: &Scene, id: &str) -> Option<Value> {
    scene.modlib.lib.presets.iter().find(|p| str_of(p, "id") == id).cloned()
}

/// Defaults, or the preset `preset` resolved over them, with the current image inputs kept.
fn resolved(scene: &mut Scene, kind: Kind, module: &str, preset: &str, current: &Map<String, Value>) -> Result<Map<String, Value>, String> {
    if preset.is_empty() {
        return lib::resolve(kind, module, None, current);
    }
    let record = preset_record(scene, preset).ok_or("Preset not found")?;
    lib::resolve(kind, module, Some(&record), current)
}

fn perform(scene: &mut Scene, kind: Kind, act: Act) {
    use crate::server::Pick;
    let said = |scene: &mut Scene, what: String| {
        scene.modlib.last = what.clone();
        scene.status = what;
    };
    match act {
        Act::Kind(k) => {
            scene.modlib.kind = k;
            scene.modlib.prompt = None;
        }
        Act::Select(id) => {
            scene.modlib.state().selected = Some(id);
            scene.modlib.prompt = None;
        }
        Act::Star(m, on) => {
            if scene.modlib.write(Change::Preference { kind, module: m.clone(), starred: Some(on), tags: None, rating: None }).is_ok() {
                said(scene, format!("{} {m}", if on { "starred" } else { "unstarred" }));
            }
        }
        Act::Rate(m, r) => {
            if scene.modlib.write(Change::Preference { kind, module: m.clone(), starred: None, tags: None, rating: Some(r) }).is_ok() {
                said(scene, r.map_or_else(|| format!("rating of {m} cleared"), |r| format!("{m} rated {r}")));
            }
        }
        Act::SaveTags(m, tags) => {
            if scene.modlib.write(Change::Preference { kind, module: m.clone(), starred: None, tags: Some(tags), rating: None }).is_ok() {
                scene.modlib.state().tags = None;
                said(scene, format!("tags of {m} saved"));
            }
        }
        Act::Bench(m) => {
            scene.modlib.open = false;
            scene.open_module_bench(&m);
        }
        Act::Use(m, _) if kind == SOURCE && m.starts_with("draw:") => {
            scene.modlib.open = false;
            if let Some((_, label, _)) = DRAW_ROWS.iter().find(|(id, _, _)| *id == m) {
                scene.new_drawn_layer(label);
            }
        }
        // Open a Bench: the generator's bench, on the chosen preset's settings when one is chosen.
        Act::Use(m, preset) if kind == SOURCE && scene.modlib.for_bench => {
            let params = if preset.is_empty() {
                None
            } else {
                match resolved(scene, kind, &m, &preset, &Map::new()) {
                    Ok(p) => Some(Value::Object(p)),
                    Err(why) => return said(scene, format!("not opened: {why}")),
                }
            };
            scene.modlib.open = false;
            scene.open_module_bench_with(&m, params.as_ref());
        }
        Act::Use(m, preset) if kind == SOURCE => {
            if preset.is_empty() {
                // Exactly New Layer's choice: a bench generator opens its bench, another gets a fresh seed.
                scene.modlib.open = false;
                match crate::bench::Kind::of(&m) {
                    Some(bench) => scene.open_new_bench(bench),
                    None => scene.add_generator(&m),
                }
                return;
            }
            let mut params = match resolved(scene, kind, &m, &preset, &Map::new()) {
                Ok(p) => p,
                Err(why) => return said(scene, format!("not applied: {why}")),
            };
            // An image-driven generator starts on the project's first image, as New Layer does.
            if let (Some(first), Ok(entry)) = (scene.catalog.assets.first(), lib::module(kind, &m)) {
                for field in lib::asset_fields(entry.get("schema").unwrap_or(&Value::Null)) {
                    if params.get(&field).is_none_or(|v| v.is_null() || v.as_str() == Some("")) {
                        params.insert(field, json!(first.name));
                    }
                }
            }
            scene.modlib.open = false;
            scene.call("POST", "/api/layers/generate", json!({ "module": m, "params": params }), "layer added", Pick::Layer);
        }
        Act::Use(m, preset) => {
            let Some(lead) = lead_of(scene, kind, &m) else { return said(scene, "select a layer to add the effect to".into()) };
            let params = if preset.is_empty() {
                let Some(module) = scene.modules.effects.get(&m) else { return said(scene, format!("unknown effect {m}")) };
                let (schema, mut params) = (module.schema.clone(), module.defaults.clone());
                crate::form::roll_seed(&schema, &mut params, &mut scene.inspector.seed);
                crate::form::apply_view_defaults(&schema, &mut params, scene.portrait);
                params
            } else {
                match resolved(scene, kind, &m, &preset, &Map::new()) {
                    Ok(p) => p,
                    Err(why) => return said(scene, format!("not applied: {why}")),
                }
            };
            let Some(mut effects) = stored_effects(scene, &lead.id) else { return said(scene, "the layer is gone".into()) };
            effects.push(json!({ "effect": m, "enabled": true, "params": params }));
            scene.call("PATCH", format!("/api/layers/{}", lead.id), json!({ "effects": effects }), "effect added", Pick::Keep);
            said(scene, format!("{m} added to {}", lead.name));
        }
        Act::Apply(m, preset) => {
            let Some((layer, step, current)) = current_params(scene, kind, &m) else { return said(scene, "select a layer of this module first".into()) };
            let params = match resolved(scene, kind, &m, &preset, &current) {
                Ok(p) => p,
                Err(why) => return said(scene, format!("not applied: {why}")),
            };
            let baked = lead_of(scene, kind, &m).is_some_and(|l| l.baked);
            if kind == SOURCE && baked && scene.modlib.confirm != Some("apply") {
                scene.modlib.confirm = Some("apply");
                return said(scene, "the layer is baked: applying regenerates it and replaces the bake (click again)".into());
            }
            match step {
                None => scene.call("POST", format!("/api/layers/{layer}/regenerate"), json!({ "params": params }), "preset applied", Pick::Keep),
                Some(at) => {
                    let Some(mut effects) = stored_effects(scene, &layer) else { return };
                    if let Some(step) = effects.get_mut(at) {
                        step["params"] = Value::Object(params);
                    }
                    scene.call("PATCH", format!("/api/layers/{layer}"), json!({ "effects": effects }), "preset applied", Pick::Keep);
                }
            }
            let name = if preset.is_empty() { "Defaults".to_owned() } else { preset_record(scene, &preset).map(|p| str_of(&p, "name").to_owned()).unwrap_or_default() };
            said(scene, format!("{name} applied to the selected layer: one undo step"));
        }
        Act::SaveAs(m, name) => {
            let Some((_, _, current)) = current_params(scene, kind, &m) else { return said(scene, "select a layer of this module first".into()) };
            let change = Change::CreatePreset { id: lib::new_id32(), kind, module: m.clone(), name, params: current };
            if let Ok(made) = scene.modlib.write(change) {
                let id = str_of(&made, "id").to_owned();
                scene.modlib.state().preset.insert(m, id);
                said(scene, format!("preset {} saved", str_of(&made, "name")));
            }
        }
        Act::Update(m, preset) => {
            let Some((_, _, current)) = current_params(scene, kind, &m) else { return said(scene, "select a layer of this module first".into()) };
            if let Ok(made) = scene.modlib.write(Change::UpdatePreset { id: preset, name: None, params: Some(current) }) {
                said(scene, format!("preset {} updated", str_of(&made, "name")));
            }
        }
        Act::Rename(preset, name) => {
            if let Ok(made) = scene.modlib.write(Change::UpdatePreset { id: preset, name: Some(name), params: None }) {
                said(scene, format!("preset renamed {}", str_of(&made, "name")));
            }
        }
        Act::Delete(preset) => {
            if scene.modlib.confirm != Some("delete") {
                scene.modlib.confirm = Some("delete");
                return said(scene, "click Delete again to delete the preset (applied settings stay)".into());
            }
            if scene.modlib.write(Change::DeletePreset { id: preset }).is_ok() {
                said(scene, "preset deleted".into());
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_bench_picker_lists_each_benched_generator_once_starred_first() {
        let ids = |entries: &[Entry<String>]| entries.iter().filter_map(|e| e.value().cloned()).collect::<Vec<_>>();
        let heads = |entries: &[Entry<String>]| entries.iter().filter(|e| e.is_heading()).map(|e| e.label().as_str().to_owned()).collect::<Vec<_>>();
        let plain = bench_entries(&Library::default());
        let all = ids(&plain);
        assert!(all.contains(&"territory".to_owned()) && all.contains(&"polygon".to_owned()), "{all:?}");
        for drawn in crate::bench::generic::DRAWN {
            assert!(!all.iter().any(|id| id == drawn), "{drawn} has no bench");
        }
        let unique: std::collections::HashSet<&String> = all.iter().collect();
        assert_eq!(unique.len(), all.len());
        assert_eq!(heads(&plain).first().map(String::as_str), Some("Procedural"));
        let mut lib = Library::default();
        lib.preferences.push(json!({"kind": "source", "module": "territory", "starred": true}));
        let starred = bench_entries(&lib);
        assert_eq!(heads(&starred).first().map(String::as_str), Some("Starred"));
        assert_eq!(ids(&starred).first().map(String::as_str), Some("territory"));
        assert_eq!(ids(&starred).iter().filter(|id| *id == "territory").count(), 1);
        assert_eq!(ids(&starred).len(), all.len());
    }

    #[test]
    fn pictures_read_the_python_svg() {
        let svg = r##"<svg xmlns="http://www.w3.org/2000/svg" viewBox="-1.5 -2 30 20"><g fill="none" stroke="#100F0F" stroke-width="0.1"><polyline points="0,0 10,5 20,0"/><polyline points="1,1"/></g></svg>"##;
        let p = Picture::from_svg(svg).unwrap();
        assert_eq!(p.view, (-1.5, -2.0, 30.0, 20.0));
        assert_eq!(p.lines, vec![vec![(0.0, 0.0), (10.0, 5.0), (20.0, 0.0)]]);
        assert!(Picture::from_svg("<svg></svg>").is_none());
    }

    #[test]
    fn uses_follow_the_web_rules() {
        use axibridge_document::model::State;
        let state = State::from_python_json(&json!({ "name": "t", "layers": [
            { "id": "L0", "name": "a", "source": { "type": "generator", "generator": "grid", "params": {} },
              "effects": [{ "effect": "jitter", "enabled": true, "params": { "amount": 1.0 } }] }
        ] }))
        .unwrap();
        assert_eq!(uses_of(&json!({ "op": "add_generator_layer", "module": "grid" }), Some(&state)), vec![(SOURCE, "grid".to_owned())]);
        assert_eq!(uses_of(&json!({ "op": "regenerate", "id": "L0" }), Some(&state)), vec![(SOURCE, "grid".to_owned())]);
        // A reorder or an enable toggle of the same settings is no use; new settings or a new step are.
        let same = json!({ "op": "patch_layer", "id": "L0", "patch": { "effects": [{ "effect": "jitter", "enabled": false, "params": { "amount": 1.0 } }] } });
        assert!(uses_of(&same, Some(&state)).is_empty());
        let changed = json!({ "op": "patch_layer", "id": "L0", "patch": { "effects": [{ "effect": "jitter", "params": { "amount": 2.0 } }] } });
        assert_eq!(uses_of(&changed, Some(&state)), vec![(EFFECT, "jitter".to_owned())]);
        assert!(uses_of(&json!({ "op": "patch_layer", "id": "L0", "patch": { "name": "b" } }), Some(&state)).is_empty());
        assert!(uses_of(&json!({ "op": "undo" }), Some(&state)).is_empty());
    }
}

// -- the control channel ------------------------------------------------------------------------------------------

/// The control channel's `library.*` and `gallery.*` methods, for agents and the scripted check. The stores are
/// files, so these work beside the window (its dialogs re-read them); edits of the document go through `doc`, one
/// undo step each, as the window's own.
///
/// * `library.list` -> `{presets, preferences, warnings, path}`
/// * `library.change {change: "preference", kind, module, starred?, tags?, rating?}` (`rating: null` clears),
///   `{change: "create", kind, module, name, params}`, `{change: "update", id, name?, params?}`, `{change: "delete",
///   id}`, `{change: "use", kind, module}` -> the record made
/// * `library.resolve {kind, module, preset_id?, current_params?}` -> `{params}`
/// * `gallery.list {q?, tag?, generator?, geometry_type?}` -> `{items, tag_counts, generators, warnings, dir}`
/// * `gallery.save {layer_id | group_id, master_t?, name?, tags?, note?}` -> the new asset's metadata (a capture and a
///   save in one; `master_t` captures that frame of an animation, `group_id` a group's visible layers as one asset)
/// * `gallery.update {id, name, tags, note}`, `gallery.delete {id}`, `gallery.insert {id}` -> the new layer
pub fn control(method: &str, params: &Value, doc: Option<&axibridge_document::host::Remote>) -> Result<Value, String> {
    use axibridge_document::ops::gallery as store;
    let config = crate::local::config_dir();
    let path = lib::file_in(&config);
    let dir = store::dir_in(&config);
    let text = |k: &str| params.get(k).and_then(Value::as_str).map(str::to_owned);
    let need = |k: &str| text(k).ok_or_else(|| format!("`{k}`: a string is required"));
    let kind = || lib::kind_of(params.get("kind").and_then(Value::as_str).unwrap_or(""));
    let strings = |k: &str| params.get(k).and_then(Value::as_array).map(|a| a.iter().filter_map(Value::as_str).map(str::to_owned).collect::<Vec<_>>());
    let obj = |k: &str| params.get(k).and_then(Value::as_object).cloned();
    match method {
        "library.list" => {
            let l = lib::read(&path)?;
            Ok(json!({ "presets": l.presets, "preferences": l.preferences, "warnings": lib::warnings(&l), "path": path }))
        }
        "library.change" => {
            let change = match params.get("change").and_then(Value::as_str).unwrap_or("") {
                "preference" => Change::Preference {
                    kind: kind()?,
                    module: need("module")?,
                    starred: params.get("starred").and_then(Value::as_bool),
                    tags: strings("tags"),
                    rating: params.get("rating").map(|r| r.as_u64().map(|r| r.min(255) as u8)),
                },
                "create" => Change::CreatePreset { id: lib::new_id32(), kind: kind()?, module: need("module")?, name: need("name")?, params: obj("params").unwrap_or_default() },
                "update" => Change::UpdatePreset { id: need("id")?, name: text("name"), params: obj("params") },
                "delete" => Change::DeletePreset { id: need("id")? },
                "use" => Change::RecordUse { kind: kind()?, module: need("module")? },
                other => return Err(format!("`change`: '{other}' is not preference, create, update, delete or use")),
            };
            lib::change(&path, &change).map(|(_, made)| made)
        }
        "library.resolve" => {
            let (k, m) = (kind()?, need("module")?);
            let l = lib::read(&path)?;
            let preset = match text("preset_id") {
                Some(id) => Some(l.presets.iter().find(|p| str_of(p, "id") == id).cloned().ok_or("Preset not found")?),
                None => None,
            };
            Ok(json!({ "params": lib::resolve(k, &m, preset.as_ref(), &obj("current_params").unwrap_or_default())? }))
        }
        "gallery.list" => {
            let mut index = store::Index::default();
            index.refresh(&dir);
            let q = text("q").unwrap_or_default().to_lowercase();
            let (tag, generator, geometry) = (text("tag").unwrap_or_default(), text("generator").unwrap_or_default(), text("geometry_type").unwrap_or_default());
            let items: Vec<Value> = index
                .items()
                .into_iter()
                .filter(|e| tag.is_empty() || e.tags().iter().any(|t| t.eq_ignore_ascii_case(&tag)))
                .filter(|e| generator.is_empty() || e.meta["origin"]["module"].as_str() == Some(generator.as_str()))
                .filter(|e| geometry.is_empty() || e.meta["geometry_type"].as_str() == Some(geometry.as_str()))
                .filter(|e| q.is_empty() || e.haystack().contains(&q))
                .map(|e| e.meta.clone())
                .collect();
            let counts: Vec<Value> = index.tag_counts().into_iter().map(|(t, n)| json!({ "tag": t, "count": n })).collect();
            let gens: Vec<Value> = index.generators().into_iter().map(|(m, l)| json!({ "id": m, "label": l })).collect();
            Ok(json!({ "items": items, "tag_counts": counts, "generators": gens, "warnings": index.warnings, "dir": dir }))
        }
        "gallery.save" => {
            let doc = doc.ok_or("the gallery saves a document's layer: the window is in engine mode")?;
            let state = doc.published().state.clone();
            let pens = axibridge_document::import::read_pen_library(&config.join("pens.json"));
            // `master_t`: the frame of an animation (`Session.gallery_capture`); `group_id`: a kept group as one asset.
            let master_t = params.get("master_t").and_then(Value::as_f64);
            let (paths, name, origin) = match text("group_id") {
                Some(group) => store::capture_group(&state, &pens, &group, master_t)?,
                None => store::capture_at(&state, &pens, &need("layer_id")?, master_t)?,
            };
            let name = text("name").unwrap_or(name);
            let record = store::new_record(&lib::new_id32(), &name, &strings("tags").unwrap_or_default(), &text("note").unwrap_or_default(), &origin, &paths, &lib::now_iso())?;
            store::save(&dir, &record)
        }
        "gallery.update" => store::update(&dir, &need("id")?, &need("name")?, &strings("tags").unwrap_or_default(), &text("note").unwrap_or_default()),
        "gallery.delete" => store::delete(&dir, &need("id")?).map(|()| json!({ "ok": true })),
        "gallery.insert" => {
            let doc = doc.ok_or("the gallery inserts into a document: the window is in engine mode")?;
            let (record, paths) = store::read(&dir, &need("id")?)?;
            doc.apply(json!({ "op": "insert_gallery_asset", "name": record["name"], "paths": store::paths_to_json(&paths) }))
        }
        other => Err(format!("unknown method `{other}` (library.list, library.change, library.resolve, gallery.list, gallery.save, gallery.update, gallery.delete, gallery.insert)")),
    }
}

/// Uses an operation sent by the window will make, by its tag, until the host answers (`local.rs`).
static USES: Mutex<Vec<(u64, Vec<(Kind, String)>)>> = Mutex::new(Vec::new());

pub fn note_uses(tag: u64, uses: Vec<(Kind, String)>) {
    if !uses.is_empty() {
        USES.lock().unwrap_or_else(std::sync::PoisonError::into_inner).push((tag, uses));
    }
}

/// The host answered `tag`: a stored change records its uses; a refusal (`dropped`) records none.
pub fn uses_landed(tag: u64, dropped: bool) {
    let found = {
        let mut list = USES.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
        list.iter().position(|(t, _)| *t == tag).map(|at| list.remove(at).1)
    };
    if dropped {
        return;
    }
    let config = crate::local::config_dir();
    let found: Vec<(Kind, String)> = found.unwrap_or_default();
    for (kind, module) in found {
        record_use(&config, kind, module.as_str());
    }
}
