//! The app's view of the axibridge engine: what it reads at start, and a worker thread that
//! sends previews, edits, undo and redo and fetches the result, so the UI thread never waits.
//!
//! It follows the web frontend's contract for an effect drag: while a control moves, the
//! candidate stack goes to the read-only preview endpoint; when the drag ends, one PATCH stores
//! it, which is one undo step on the server.

use crate::canvas::{Plot, plot_of};
use serde::Deserialize;
use serde_json::{Value, json};
use std::collections::{HashMap, VecDeque};
use std::sync::mpsc::{Receiver, Sender, channel};
use std::sync::{Arc, Condvar, Mutex, PoisonError};
use std::time::Instant;

#[derive(Deserialize)]
pub struct Resolved {
    pub layers: Vec<ResolvedLayer>,
    pub bed: Bed,
}

#[derive(Deserialize)]
pub struct Bed {
    pub width: f64,
    pub height: f64,
}

#[derive(Deserialize)]
pub struct ResolvedLayer {
    pub id: String,
    pub color: Option<String>,
    pub line_diameter_mm: Option<f64>,
    /// The pen's opacity (`/api/compose/resolved` sends it); none: opaque.
    #[serde(default)]
    pub opacity: Option<f64>,
    pub paths: Vec<ResolvedPath>,
}

#[derive(Deserialize)]
pub struct ResolvedPath {
    pub points: Vec<[f64; 2]>,
    /// A closed path that occludes as a solid: what the fill effects fill. The engine's resolved JSON carries it.
    #[serde(default)]
    pub filled: bool,
}

/// One step of a layer's effect stack, as the project stores it. Unknown keys are kept so a
/// patch sends back exactly what it received apart from the edited params.
#[derive(Clone, Deserialize, serde::Serialize)]
pub struct EffectStep {
    pub effect: String,
    #[serde(default = "yes")]
    pub enabled: bool,
    #[serde(default)]
    pub params: serde_json::Map<String, Value>,
    #[serde(flatten)]
    pub rest: serde_json::Map<String, Value>,
}

fn yes() -> bool {
    true
}

/// A layer's placement: the affine `x' = a x + c y + e`, `y' = b x + d y + f`, in millimetres.
#[derive(Clone, Copy, Debug, Deserialize, serde::Serialize, PartialEq)]
pub struct Affine {
    pub a: f64,
    pub b: f64,
    pub c: f64,
    pub d: f64,
    pub e: f64,
    pub f: f64,
}

impl Default for Affine {
    fn default() -> Self {
        Affine { a: 1.0, b: 0.0, c: 0.0, d: 1.0, e: 0.0, f: 0.0 }
    }
}

/// Where a layer's geometry comes from: a generator and its params, an SVG file, a baked copy, or a
/// tween of two layers. Other keys are kept as they came.
#[derive(Clone, Deserialize)]
pub struct LayerSource {
    #[serde(rename = "type")]
    pub kind: String,
    #[serde(default)]
    pub generator: Option<String>,
    #[serde(default)]
    pub params: Option<serde_json::Map<String, Value>>,
    #[serde(default)]
    pub file: Option<String>,
}

#[derive(Clone, Deserialize)]
pub struct ProjectLayer {
    pub id: String,
    pub name: String,
    pub visible: bool,
    #[serde(default)]
    pub effects: Vec<EffectStep>,
    pub source: LayerSource,
    #[serde(default)]
    pub transform: Affine,
    #[serde(default)]
    pub pen_id: Option<String>,
    #[serde(default = "yes")]
    pub draw: bool,
    #[serde(default)]
    pub occluder: bool,
    #[serde(default = "yes")]
    pub receives_occlusion: bool,
    #[serde(default)]
    pub occlusion_margin_mm: f64,
    #[serde(default)]
    pub occlude_groups: Vec<String>,
    #[serde(default)]
    pub receives_groups: Vec<String>,
    #[serde(default)]
    pub region: bool,
    #[serde(default)]
    pub region_boundary: Option<String>,
    /// Set on the keyframes of an animation: visibility and occlusion belong to its master.
    #[serde(default)]
    pub animation_owner_id: Option<String>,
    /// The group the layer is in; `None` at the top level.
    #[serde(default)]
    pub group_id: Option<String>,
    /// A clip-backed generator's frame follows the master timeline, shifted by `frame_offset` (`timeline.rs`).
    #[serde(default)]
    pub frame_follow: bool,
    #[serde(default)]
    pub frame_offset: f64,
    /// False when an ungrouped hidden group left the layer hidden with it.
    #[serde(default = "yes")]
    pub inherited_visible: bool,
}

/// A layer group (`LayerGroup` in compose.py): a name, a parent and an eye over consecutive layers.
#[derive(Clone, Deserialize)]
pub struct Group {
    pub id: String,
    pub name: String,
    #[serde(default)]
    pub parent_id: Option<String>,
    #[serde(default = "yes")]
    pub visible: bool,
    #[serde(default = "yes")]
    pub inherited_visible: bool,
    /// The group's placement, applied to its layers after their own.
    #[serde(default)]
    pub transform: Affine,
}

/// The parts of the project the app reads.
#[derive(Deserialize)]
pub struct Project {
    pub name: String,
    pub layers: Vec<ProjectLayer>,
    /// The layer groups; the drawing order stays `layers`.
    #[serde(default)]
    pub groups: Vec<Group>,
    /// "portrait" or "landscape": a display-only choice, the geometry stays in the machine frame.
    #[serde(default)]
    pub view: Option<String>,
    /// The plot-pass options (`PlotOptions.model_dump()`): the Plot workspace's Optimisation section edits them.
    #[serde(default)]
    pub plot_options: Option<Value>,
    /// Changed since its last save (the engine's recovery status).
    #[serde(default)]
    pub dirty: bool,
}

/// A recovery the engine offers: a project kept from a session that ended with unsaved work.
#[derive(Clone, Deserialize)]
pub struct Recovery {
    pub id: String,
    #[serde(default)]
    pub name: Option<String>,
    #[serde(default)]
    pub created_at: Option<Value>,
}

/// A source or effect module as `/api/state` describes it: its label, the JSON Schema of its
/// params and their defaults.
#[derive(Clone, Deserialize)]
pub struct Module {
    pub id: String,
    pub label: String,
    pub schema: Value,
    #[serde(default)]
    pub defaults: serde_json::Map<String, Value>,
    #[serde(default = "yes")]
    pub available: bool,
    /// False for a superseded generator: its layers still resolve, but it is not offered for new ones.
    #[serde(default = "yes")]
    pub listed: bool,
    #[serde(default)]
    #[allow(dead_code)]
    pub description: String,
}

/// The engine's modules, by id, and the effects and generators in the engine's order for the Add menu and the
/// module browser.
#[derive(Clone, Default)]
pub struct Modules {
    pub sources: HashMap<String, Module>,
    pub effects: HashMap<String, Module>,
    pub effect_order: Vec<String>,
    pub source_order: Vec<String>,
}

/// A pen of the machine's pen library.
#[derive(Clone, Deserialize)]
pub struct Pen {
    pub id: String,
    pub name: String,
    #[serde(default)]
    pub color: Option<String>,
}

/// An image asset of the project: a still (`frames` 1) or a frame sequence, with its size in pixels.
#[derive(Clone, Deserialize)]
pub struct Asset {
    pub name: String,
    #[serde(default)]
    pub width: f64,
    #[serde(default)]
    pub height: f64,
    #[serde(default = "one")]
    pub frames: u32,
}

fn one() -> u32 {
    1
}

/// A font a `format: "font"` param can name: bundled, uploaded or found on the system.
#[derive(Clone, Deserialize)]
pub struct Font {
    pub id: String,
    pub label: String,
    #[serde(default)]
    pub source: String,
}

/// What the inspector's pickers choose from besides the modules.
#[derive(Clone, Default)]
pub struct Catalog {
    pub pens: Vec<Pen>,
    pub assets: Vec<Asset>,
    pub fonts: Vec<Font>,
    /// The frozen library's hands as (id, label); `None` when the engine did not list them.
    pub hands: Option<Vec<(String, String)>>,
}

pub struct Loaded {
    pub project: Project,
    /// The recoveries offered at start: empty unless this is the engine's first offer and it has some.
    pub recoveries: Vec<Recovery>,
    /// The saved projects the engine can open, by name.
    pub projects: Vec<String>,
    pub modules: Modules,
    pub catalog: Catalog,
    /// The resolved drawing, ready to show and to pick from, and each layer's pen.
    pub plot: (Plot, Vec<(egui::Color32, f64)>),
}

fn parse(url: &str, response: Result<ureq::Response, ureq::Error>) -> Result<Value, String> {
    let response = match response {
        Ok(response) => response,
        // The server explains a refusal in the body ("nothing to undo").
        Err(ureq::Error::Status(code, response)) => {
            let body = response.into_string().unwrap_or_default();
            let detail = serde_json::from_str::<Value>(&body).ok().and_then(|v| v.get("detail").and_then(Value::as_str).map(str::to_owned));
            return Err(detail.unwrap_or_else(|| format!("{url}: status {code}")));
        }
        Err(error) => return Err(format!("{url}: {error}")),
    };
    // Read whole: a large drawing's geometry is past `into_string`'s 10 MB cap.
    serde_json::from_reader(std::io::BufReader::new(response.into_reader())).map_err(|e| format!("{url}: {e}"))
}

fn get(url: &str) -> Result<Value, String> {
    parse(url, ureq::get(url).call())
}

/// This window's name in the engine's `project` events (`X-Axb-Client`, the web app's header): its own edits are
/// not news to it.
pub fn client() -> &'static str {
    static CLIENT: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    CLIENT.get_or_init(|| {
        let nanos = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |time| time.as_nanos());
        format!("native-{}-{nanos:x}", std::process::id())
    })
}

fn send(method: &str, url: &str, body: Value) -> Result<Value, String> {
    parse(url, ureq::request(method, url).set("X-Axb-Client", client()).send_json(body))
}

/// Follows the engine's event stream for good: `changed` is set whenever another client (the web app, an agent)
/// changed the project, and `wake` called. Reconnects after a second when the stream ends.
pub fn follow(base: String, changed: Arc<std::sync::atomic::AtomicBool>, wake: impl Fn() + Send + 'static) {
    use std::io::BufRead as _;
    std::thread::spawn(move || {
        loop {
            if let Ok(response) = ureq::get(&format!("{base}/api/events")).call() {
                for line in std::io::BufReader::new(response.into_reader()).lines() {
                    let Ok(line) = line else { break };
                    let Some(event) = line.strip_prefix("data: ").and_then(|data| serde_json::from_str::<Value>(data).ok()) else { continue };
                    if event["type"] == "project" && event["origin"].as_str() != Some(client()) {
                        changed.store(true, std::sync::atomic::Ordering::SeqCst);
                        wake();
                    }
                }
            }
            std::thread::sleep(std::time::Duration::from_secs(1));
        }
    });
}

fn resolved(base: &str) -> Result<Resolved, String> {
    let value = get(&format!("{base}/api/compose/resolved?stats=false"))?;
    serde_json::from_value(value).map_err(|e| format!("resolved: {e}"))
}

fn project(base: &str) -> Result<Project, String> {
    let value = get(&format!("{base}/api/project"))?;
    serde_json::from_value(value).map_err(|e| format!("project: {e}"))
}

fn assets_of(value: &Value) -> Vec<Asset> {
    serde_json::from_value(value.clone()).unwrap_or_default()
}

pub fn load(base: &str) -> Result<Loaded, String> {
    let state = get(&format!("{base}/api/state"))?;
    let list = |kind: &str| -> Result<Vec<Module>, String> {
        serde_json::from_value(state["modules"][kind].clone()).map_err(|e| format!("{kind} modules: {e}"))
    };
    let effects = list("effects")?;
    let effect_order = effects.iter().map(|module| module.id.clone()).collect();
    let sources = list("sources")?;
    let source_order = sources.iter().map(|module| module.id.clone()).collect();
    let modules = Modules {
        sources: sources.into_iter().map(|module| (module.id.clone(), module)).collect(),
        effects: effects.into_iter().map(|module| (module.id.clone(), module)).collect(),
        effect_order,
        source_order,
    };
    // The library's hands come from the Gesture Studies endpoint; without it a hand is a text field.
    let hands = get(&format!("{base}/api/gesture-studies")).ok().and_then(|studies| {
        let hands = studies["library"]["hand"].as_array()?.iter().filter_map(|hand| {
            let id = hand["id"].as_str()?.to_owned();
            let label = hand["label"].as_str().filter(|label| !label.is_empty()).unwrap_or(&id).to_owned();
            Some((id, label))
        });
        Some(hands.collect::<Vec<_>>()).filter(|hands| !hands.is_empty())
    });
    let catalog = Catalog {
        pens: serde_json::from_value(state["pens"].clone()).unwrap_or_default(),
        assets: assets_of(&state["assets"]),
        fonts: serde_json::from_value(state["fonts"].clone()).unwrap_or_default(),
        hands,
    };
    let projects = get(&format!("{base}/api/projects")).ok().and_then(|names| serde_json::from_value(names).ok()).unwrap_or_default();
    // The engine offers its recoveries once per run, to the first window that asks while nothing is unsaved.
    let recovery = get(&format!("{base}/api/recovery")).unwrap_or(Value::Null);
    let recoveries = if recovery["offered"].as_bool() == Some(true) { serde_json::from_value(recovery["entries"].clone()).unwrap_or_default() } else { Vec::new() };
    let project = project(base)?;
    let plot = plot_of(&resolved(base)?, &project.layers);
    Ok(Loaded { project, recoveries, projects, modules, catalog, plot })
}

/// The pen library and the project's assets, as `/api/state` lists them.
fn lists(base: &str) -> Option<(Vec<Pen>, Vec<Asset>)> {
    let state = get(&format!("{base}/api/state")).ok()?;
    Some((serde_json::from_value(state["pens"].clone()).unwrap_or_default(), assets_of(&state["assets"])))
}

/// Posts one image file to `/api/assets` as a multipart form; returns the stored name and the
/// project's assets after it.
fn upload(base: &str, path: &std::path::Path) -> Result<(String, Vec<Asset>), String> {
    let bytes = std::fs::read(path).map_err(|error| format!("{}: {error}", path.display()))?;
    let name = path.file_name().map(|name| name.to_string_lossy().replace(['"', '\r', '\n'], "_")).unwrap_or_else(|| "asset.png".to_owned());
    let lower = name.to_ascii_lowercase();
    let mime = if lower.ends_with(".jpg") || lower.ends_with(".jpeg") { "image/jpeg" } else { "image/png" };
    let nanos = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |time| time.as_nanos());
    let boundary = format!("axibridge-native-{nanos:x}");
    let mut body = format!("--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{name}\"\r\nContent-Type: {mime}\r\n\r\n").into_bytes();
    body.extend_from_slice(&bytes);
    body.extend_from_slice(format!("\r\n--{boundary}--\r\n").as_bytes());
    let url = format!("{base}/api/assets");
    let sent = ureq::post(&url).set("X-Axb-Client", client()).set("Content-Type", &format!("multipart/form-data; boundary={boundary}")).send_bytes(&body);
    let value = parse(&url, sent)?;
    let stored = value["name"].as_str().ok_or_else(|| format!("{url}: no name in the answer"))?.to_owned();
    Ok((stored, assets_of(&value["assets"])))
}

/// A change the server stores, each one undo step there.
pub enum Change {
    /// A layer patch: `{"effects": [...]}`, `{"visible": bool}`, `{"transform": {...}}`, ...; `what` names it for
    /// the status bar ("visibility", "renamed", "effect added").
    Patch { layer: String, patch: Value, what: &'static str },
    /// Runs a generator layer's module again, with new params or (`None`) the ones it has.
    Regenerate { layer: String, params: Option<serde_json::Map<String, Value>> },
    /// Stores an image file as a project asset. Not an undo step: assets are not part of the history.
    Upload(std::path::PathBuf),
    Undo,
    Redo,
    /// Opens a saved project by name. The engine refuses while there is unkept work.
    Open(String),
    /// No change: read the project again.
    Reload,
    /// No change here: another client changed the project; read it again.
    Sync,
    /// Any other stored change: one request (`method` on `path` with `body`), one undo step on the engine. `what`
    /// names it for the status bar; `pick` says what is selected once it is stored.
    Call { method: &'static str, path: String, body: Value, what: &'static str, pick: Pick },
    /// Document mode's file work (`native/DOCUMENT.md` stage 2), done on the document host. Engine mode keeps its
    /// HTTP calls (`Call` on `/api/project/...`) and refuses these.
    File(FileOp),
}

/// A document's file command.
#[derive(Clone, Debug)]
pub enum FileOp {
    New,
    /// A package, an old project folder (imported as a new untitled document) or an untitled package.
    Open(std::path::PathBuf),
    Save,
    SaveAs { path: std::path::PathBuf, replace: bool },
    /// The recovery offer's answers, and the unkept-work question's Discard (its recovery points go too).
    Restore,
    Discard,
    /// A recovery point now, when there is unkept work (Continue with recovery, the close).
    Checkpoint,
    /// Layers keeping their saved drawing (a module changed since) show today's (D6 (a)).
    Refresh,
}

/// What a [`Change::Call`] selects once it is stored, read from the engine's answer where it says which.
#[derive(Clone, Debug)]
pub enum Pick {
    /// The selection stays.
    Keep,
    /// The layer the answer is (`{"id"}`): a new or duplicated layer.
    Layer,
    /// The targets the answer lists (`{"targets": [{"kind", "id"}]}`).
    Targets,
    /// The group the answer holds (`{"group": {"id"}}`).
    Group,
    /// These ids, layers or groups, whatever the answer.
    Ids(Vec<String>),
}

impl Pick {
    /// The ids to select from the engine's `answer`; `None` keeps the selection.
    pub(crate) fn ids(&self, answer: &Value) -> Option<Vec<String>> {
        let text = |value: &Value| value.as_str().map(str::to_owned);
        match self {
            Pick::Keep => None,
            Pick::Layer => text(&answer["id"]).map(|id| vec![id]),
            Pick::Targets => Some(answer["targets"].as_array().map(|targets| targets.iter().filter_map(|t| text(&t["id"])).collect()).unwrap_or_default()),
            Pick::Group => text(&answer["group"]["id"]).map(|id| vec![id]),
            Pick::Ids(ids) => Some(ids.clone()),
        }
    }
}

/// A candidate effect stack to preview, read-only.
pub struct Preview {
    pub layer: String,
    pub effects: Vec<EffectStep>,
}

pub enum Outcome {
    /// One layer's lines under a candidate stack, in paper space before occlusion.
    Preview { layer: String, lines: Vec<Vec<[f64; 2]>>, seconds: f64 },
    /// The project and its resolved geometry after a change, as lines with their grid (built here, off the UI
    /// thread) and each layer's pen; `select`, the layers and groups to select now.
    Project {
        project: Project,
        plot: (Plot, Vec<(egui::Color32, f64)>),
        what: &'static str,
        seconds: f64,
        lists: Option<(Vec<Pen>, Vec<Asset>)>,
        select: Option<Vec<String>>,
        /// The saved projects, read again after a save or an open.
        projects: Option<Vec<String>>,
    },
    /// An asset was stored under `name`; `assets` is the project's list after it.
    Uploaded { name: String, assets: Vec<Asset> },
    Failed(String),
    /// Document mode: a new drawing of the layers already shown (a drag's candidate, the exact
    /// pass after a fast one), and what the status bar says about it.
    Drawing { plot: (Plot, Vec<(egui::Color32, f64)>), note: String },
    /// Document mode: an outcome, then a word for the status bar about it.
    Then(Box<Outcome>, String),
    /// A word for the status bar, nothing else.
    Status(String),
    /// A warning for the status bar (drawn in the warning colour), nothing else.
    Warning(String),
    /// Document mode: pens a change used that the machine's library lacks (a Gesture Studies group's measure pens),
    /// to store in the library as the Pens editor stores a pen.
    NewPens(Vec<Value>),
    /// Document mode: the project `0` cannot be opened as a document (`1` says why); open it in
    /// engine mode instead.
    Fallback(String, String),
    /// Document mode: the document's file facts (`Document::file_json`: path, title, dirty, read-only, untitled
    /// package, proposed path, recovery offer), after any change to them.
    File(Value),
    /// Document mode: a file command was done (`saved`, `recovery discarded`, ...).
    FileDone(&'static str, Value),
}

#[derive(Default)]
struct Queue {
    /// Changes in order; none is dropped.
    changes: VecDeque<Change>,
    /// Only the newest preview waits: a drag wants the latest value, not every one on the way.
    preview: Option<Preview>,
}

pub struct Worker {
    queue: Arc<(Mutex<Queue>, Condvar)>,
    done: Receiver<Outcome>,
    /// Requests sent and not yet answered.
    pub pending: usize,
}

impl Worker {
    pub fn start(base: String, wake: impl Fn() + Send + 'static) -> Self {
        let queue = Arc::new((Mutex::new(Queue::default()), Condvar::new()));
        let (report, done): (Sender<Outcome>, Receiver<Outcome>) = channel();
        let shared = Arc::clone(&queue);
        std::thread::spawn(move || {
            loop {
                let (change, preview) = {
                    let (lock, ready) = &*shared;
                    let mut queue = lock.lock().unwrap_or_else(PoisonError::into_inner);
                    while queue.changes.is_empty() && queue.preview.is_none() {
                        queue = ready.wait(queue).unwrap_or_else(PoisonError::into_inner);
                    }
                    // A stored change makes a waiting preview stale.
                    match queue.changes.pop_front() {
                        Some(change) => (Some(change), None),
                        None => (None, queue.preview.take()),
                    }
                };
                let start = Instant::now();
                let outcome = if let Some(Change::Upload(path)) = change {
                    match upload(&base, &path) {
                        Ok((name, assets)) => Outcome::Uploaded { name, assets },
                        Err(error) => Outcome::Failed(error),
                    }
                } else if let Some(change) = change {
                    let keep = |sent: Result<Value, String>| sent.map(|_| None);
                    let (sent, what) = match change {
                        Change::Patch { layer, patch, what } => (keep(send("PATCH", &format!("{base}/api/layers/{layer}"), patch)), what),
                        Change::Regenerate { layer, params } => {
                            let body = json!({ "params": params, "coalesce": false });
                            (keep(send("POST", &format!("{base}/api/layers/{layer}/regenerate"), body)), "regenerated")
                        }
                        Change::Upload(_) => (Ok(None), "uploaded"),
                        Change::Undo => (keep(send("POST", &format!("{base}/api/undo"), json!({}))), "undo"),
                        Change::Redo => (keep(send("POST", &format!("{base}/api/redo"), json!({}))), "redo"),
                        Change::Open(name) => (keep(send("POST", &format!("{base}/api/project/load"), json!({ "name": name }))), "opened"),
                        Change::Reload => (Ok(None), "reloaded"),
                        Change::Sync => (Ok(None), "synced"),
                        Change::Call { method, path, body, what, pick } => (send(method, &format!("{base}{path}"), body).map(|answer| pick.ids(&answer)), what),
                        Change::File(_) => (Err("engine mode keeps its own file commands".to_owned()), "file"),
                    };
                    let read = sent.and_then(|select| {
                        let project = project(&base)?;
                        let plot = plot_of(&resolved(&base)?, &project.layers);
                        Ok((project, plot, select))
                    });
                    // Reading or opening a project also reads the pens and assets again.
                    let lists = matches!(what, "reloaded" | "opened" | "new project" | "synced").then(|| lists(&base)).flatten();
                    let projects = matches!(what, "reloaded" | "opened" | "new project" | "saved")
                        .then(|| get(&format!("{base}/api/projects")).ok().and_then(|names| serde_json::from_value(names).ok()))
                        .flatten();
                    match read {
                        Ok((project, plot, select)) => {
                            Outcome::Project { project, plot, what, seconds: start.elapsed().as_secs_f64(), lists, select, projects }
                        }
                        Err(error) => Outcome::Failed(error),
                    }
                } else if let Some(preview) = preview {
                    let url = format!("{base}/api/layers/{}/effects/preview", preview.layer);
                    let lines = send("POST", &url, json!({ "effects": preview.effects }))
                        .and_then(|value| serde_json::from_value::<Vec<Vec<[f64; 2]>>>(value["lines"].clone()).map_err(|e| format!("preview: {e}")));
                    match lines {
                        Ok(lines) => Outcome::Preview { layer: preview.layer, lines, seconds: start.elapsed().as_secs_f64() },
                        Err(error) => Outcome::Failed(error),
                    }
                } else {
                    continue;
                };
                if report.send(outcome).is_err() {
                    return;
                }
                wake();
            }
        });
        Worker { queue, done, pending: 0 }
    }

    pub fn change(&mut self, change: Change) {
        let (lock, ready) = &*self.queue;
        let mut queue = lock.lock().unwrap_or_else(PoisonError::into_inner);
        if queue.preview.take().is_some() {
            self.pending -= 1;
        }
        queue.changes.push_back(change);
        self.pending += 1;
        ready.notify_one();
    }

    pub fn preview(&mut self, preview: Preview) {
        let (lock, ready) = &*self.queue;
        let mut queue = lock.lock().unwrap_or_else(PoisonError::into_inner);
        if queue.preview.replace(preview).is_none() {
            self.pending += 1;
        }
        ready.notify_one();
    }

    /// The outcomes that arrived since the last call, in order.
    pub fn poll(&mut self) -> Vec<Outcome> {
        let outcomes: Vec<Outcome> = self.done.try_iter().collect();
        self.pending = self.pending.saturating_sub(outcomes.len());
        outcomes
    }
}
