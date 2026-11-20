//! Document mode (native/DOCUMENT.md stage 1): the open project lives in this process as an
//! `axibridge_document::Document`, edited and resolved in-process by the document host's
//! threads, with no engine. This worker speaks the HTTP worker's language (`Change`, `Preview`,
//! `Outcome`), so the window's code stays as it was: every `Change` becomes a document
//! operation (`axibridge_document::http::op_of` for the requests the app sends), and every
//! host event becomes the `Outcome` the window already handles.
//!
//! A change is shown once its drawing is resolved, as in engine mode (the drawing the canvas
//! shows always belongs to the layers it lists). While a slider drags, the inspector's
//! previews resolve the whole candidate drawing live (occlusion included) and arrive as
//! `Outcome::Drawing`; the release stores one operation, one undo step. Interactive resolves
//! are Fast; about a second after the last change the Exact drawing replaces it.
//!
//! Not in this build: saving (the app says so), plotting, recoveries, and editing a layer
//! whose generator or effects the Rust engine lacks (the operation is refused with the reason).

use crate::canvas::{Plot, plot_of};
use crate::server::{Asset, Bed, Catalog, Change, Module, Modules, Outcome, Pen, Pick, Preview, Project, Resolved, ResolvedLayer, ResolvedPath};
use axibridge_document::host::{Command, Event, Handle, Remote};
use axibridge_document::model::{State, get_str, id_of, source_type};
use axibridge_document::resolve::Drawing;
use axibridge_document::{Document, import};
use serde_json::{Value, json};
use std::collections::HashMap;
use std::path::{Path, PathBuf};
use std::sync::mpsc::{Receiver, channel};
use std::time::Instant;

/// `CONFIG_DIR` as the engine reads it.
pub fn config_dir() -> PathBuf {
    match std::env::var_os("AXIBRIDGE_CONFIG_DIR") {
        Some(dir) => PathBuf::from(dir),
        None => home().join(".axibridge"),
    }
}

fn home() -> PathBuf {
    std::env::var_os("HOME").map(PathBuf::from).unwrap_or_else(|| PathBuf::from("/"))
}

/// The projects folder, as the machine settings say (`settings.json`'s `projects_root`).
pub fn projects_root() -> PathBuf {
    let set = std::fs::read_to_string(config_dir().join("settings.json")).ok().and_then(|text| serde_json::from_str::<Value>(&text).ok());
    let root = set.as_ref().and_then(|s| s.get("projects_root")).and_then(Value::as_str).unwrap_or("~/AxidrawProjects").to_owned();
    match root.strip_prefix("~/") {
        Some(rest) => home().join(rest),
        None => PathBuf::from(root),
    }
}

/// The saved projects, by name: folders of the projects folder with a `project.json`.
pub fn project_names() -> Vec<String> {
    let mut out: Vec<String> = std::fs::read_dir(projects_root())
        .into_iter()
        .flatten()
        .flatten()
        .filter(|entry| entry.path().join("project.json").is_file())
        .map(|entry| entry.file_name().to_string_lossy().into_owned())
        .collect();
    out.sort();
    out
}

/// The machine pen library (`CONFIG_DIR/pens.json`), as `Pen.model_dump()`s.
pub fn pen_library() -> Vec<Value> {
    import::read_pen_library(&config_dir().join("pens.json"))
}

/// The modules from the compiled catalog, in the registry's order.
pub fn modules() -> Modules {
    let catalog = axibridge_document::catalog::catalog();
    let list = |entries: &[Value]| -> Vec<Module> { entries.iter().filter_map(|m| serde_json::from_value(m.clone()).ok()).collect() };
    let sources = list(&catalog.sources);
    let effects = list(&catalog.effects);
    Modules {
        source_order: sources.iter().map(|m| m.id.clone()).collect(),
        effect_order: effects.iter().map(|m| m.id.clone()).collect(),
        sources: sources.into_iter().map(|m| (m.id.clone(), m)).collect(),
        effects: effects.into_iter().map(|m| (m.id.clone(), m)).collect(),
    }
}

/// `asset_store.info()`: one entry per still and per frame sequence, with its size in pixels.
pub fn assets() -> Vec<Asset> {
    use axibridge_engine::image::assets::{sequence_prefix, store};
    let names = store().names();
    let mut seqs: Vec<(String, Vec<String>)> = Vec::new();
    let mut plain = Vec::new();
    for name in names {
        match sequence_prefix(&name) {
            Some(prefix) => match seqs.iter_mut().find(|(p, _)| p == prefix) {
                Some((_, frames)) => frames.push(name.clone()),
                None => seqs.push((prefix.to_owned(), vec![name.clone()])),
            },
            None => plain.push(name),
        }
    }
    let mut entries: Vec<(String, String, u32)> = plain.into_iter().map(|n| (n.clone(), n, 1)).collect();
    for (prefix, mut frames) in seqs {
        frames.sort();
        entries.push((prefix, frames[0].clone(), frames.len() as u32));
    }
    entries.sort_by(|a, b| a.0.cmp(&b.0));
    entries
        .into_iter()
        .filter_map(|(name, rep, frames)| {
            let plane = store().grayscale(&rep, 0.0, 0, None).ok().flatten()?;
            Some(Asset { name, width: plane.w as f64, height: plane.h as f64, frames })
        })
        .collect()
}

/// What the window needs to show a project folder in document mode.
pub struct Opened {
    pub document: Document,
    pub name: String,
    /// Its first (Fast) drawing.
    pub drawing: Drawing,
}

/// Imports `<projects folder>/<name>` and resolves it once: a project the Rust engine cannot
/// resolve is refused with the reason, for the caller to open in engine mode instead.
pub fn open(name: &str) -> Result<Opened, String> {
    let dir = projects_root().join(crate::file::folder_of(name));
    open_dir(&dir).map(|(document, drawing)| Opened { name: name.to_owned(), document, drawing })
}

pub fn open_dir(dir: &Path) -> Result<(Document, Drawing), String> {
    if !dir.join("project.json").is_file() {
        return Err(format!("no project at {}", dir.display()));
    }
    let document = import::import_folder(dir, pen_library())?;
    let mut resolver = axibridge_engine::compose::Resolver::new(axibridge_engine::compose::ResolveOptions::fast())?;
    match axibridge_document::resolve::resolve(document.state(), &document.pens, &document.unreadable, &mut resolver, None)? {
        Ok(drawing) => Ok((document, drawing)),
        Err(what) => Err(format!("needs the Python engine: {}", what.join(", "))),
    }
}

/// An empty, untitled document (File > New in document mode).
pub fn empty() -> Document {
    let mut document = Document::new(State::from_python_json(&json!({})).expect("an empty project"));
    document.pens = pen_library();
    axibridge_engine::image::assets::store().replace_all(Vec::new());
    document
}

/// A change shown once its drawing arrives.
struct Waiting {
    rev: u64,
    state: State,
    what: &'static str,
    select: Option<Vec<String>>,
    dirty: bool,
    started: Instant,
    lists: bool,
}

pub struct Worker {
    handle: Handle,
    /// What each sent change selects once stored, and the window's word for it, by tag.
    picks: HashMap<u64, (Pick, Option<&'static str>)>,
    /// The uploads in flight, by tag.
    uploads: HashMap<u64, ()>,
    waiting: Option<Waiting>,
    /// The newest committed state the window was given, and its revision.
    shown: Option<(u64, State)>,
    /// The newest drawing of each layer, to keep showing what cannot be resolved now.
    last: Option<Drawing>,
    /// Imports running in the background: their answer arrives here.
    opening: Option<(Receiver<Result<Opened, (String, String)>>, Instant)>,
    /// When the last change was sent, for the status bar's timing.
    sent: Option<Instant>,
    /// Outcomes decided when a change was sent (a refusal), given out at the next poll.
    queued: Vec<Outcome>,
}

impl Worker {
    pub fn start(document: Document, wake: impl Fn() + Send + Sync + Clone + 'static) -> Worker {
        let handle = Handle::start(document, wake);
        Worker { handle, picks: HashMap::new(), uploads: HashMap::new(), waiting: None, shown: None, last: None, opening: None, sent: None, queued: Vec::new() }
    }

    /// The handle an agent on the control channel uses.
    pub fn remote(&self) -> Remote {
        self.handle.remote()
    }

    /// Changes sent and not yet shown.
    pub fn pending(&self) -> usize {
        self.handle.pending + usize::from(self.waiting.is_some()) + usize::from(self.opening.is_some())
    }

    fn apply(&mut self, op: Value, pick: Pick, what: Option<&'static str>) {
        self.sent = Some(Instant::now());
        let tag = self.handle.apply(op);
        self.picks.insert(tag, (pick, what));
    }

    pub fn change(&mut self, change: Change) {
        if let Some(outcome) = self.change_now(change) {
            self.queued.push(outcome);
        }
    }

    fn change_now(&mut self, change: Change) -> Option<Outcome> {
        // A drag that ends in a stored change: the resolver goes back to committed states.
        self.handle.send(Command::EndPreview);
        match change {
            Change::Patch { layer, patch, what } => self.apply(json!({ "op": "patch_layer", "id": layer, "patch": patch }), Pick::Keep, Some(what)),
            Change::Regenerate { layer, params } => self.apply(json!({ "op": "regenerate", "id": layer, "params": params, "coalesce": false }), Pick::Keep, None),
            Change::Upload(path) => {
                let bytes = match std::fs::read(&path) {
                    Ok(bytes) => bytes,
                    Err(error) => return Some(Outcome::Failed(format!("{}: {error}", path.display()))),
                };
                let name = path.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_else(|| "asset.png".to_owned());
                let tag = self.handle.send(Command::PutAsset { name, bytes, tag: 0 });
                self.uploads.insert(tag, ());
            }
            Change::Undo => self.apply(json!({ "op": "undo" }), Pick::Keep, None),
            Change::Redo => self.apply(json!({ "op": "redo" }), Pick::Keep, None),
            Change::Open(name) => self.open(name),
            Change::Reload | Change::Sync => {
                self.sent = Some(Instant::now());
                self.handle.send(Command::Reload { tag: 0 });
            }
            Change::Call { method, path, body, pick, what } => {
                let action = body.get("recovery_action").and_then(Value::as_str);
                let replacing = path.starts_with("/api/project/load") || path.starts_with("/api/project/new");
                if replacing && matches!(action, Some("save" | "recover")) {
                    return Some(Outcome::Failed("this build does not save or keep recoveries; the document was not replaced (Discard to replace it)".into()));
                }
                if path.starts_with("/api/project/load") {
                    let name = body.get("name").and_then(Value::as_str).unwrap_or("").to_owned();
                    self.open(name);
                } else if path.starts_with("/api/project/new") {
                    self.sent = Some(Instant::now());
                    self.handle.send(Command::Replace { doc: Box::new(empty()), tag: 0 });
                } else {
                    match axibridge_document::http::op_of(method, &path, &body) {
                        Ok(op) => self.apply(op, pick, Some(what)),
                        Err(why) => return Some(Outcome::Failed(why)),
                    }
                }
            }
        }
        None
    }

    /// Imports a saved project in the background.
    fn open(&mut self, name: String) {
        let (report, answer) = channel();
        std::thread::spawn(move || {
            let _ = report.send(open(&name).map_err(|why| (name.clone(), why)));
        });
        self.opening = Some((answer, Instant::now()));
    }

    pub fn preview(&mut self, preview: Preview) {
        let effects = serde_json::to_value(&preview.effects).unwrap_or(Value::Null);
        self.handle.send(Command::Preview { layer: preview.layer, patch: json!({ "effects": effects }) });
    }

    /// The outcomes since the last call, in order.
    pub fn poll(&mut self) -> Vec<Outcome> {
        let mut out: Vec<Outcome> = std::mem::take(&mut self.queued);
        if let Some((answer, _)) = &self.opening {
            if let Ok(result) = answer.try_recv() {
                self.opening = None;
                match result {
                    Ok(opened) => {
                        self.sent = Some(Instant::now());
                        self.handle.send(Command::Replace { doc: Box::new(opened.document), tag: 0 });
                    }
                    Err((name, why)) => out.push(Outcome::Fallback(name, why)),
                }
            }
        }
        for event in self.handle.poll() {
            match event {
                Event::Changed { rev, state, what, answer, dirty, tag, external, .. } => {
                    let (pick, word) = self.picks.remove(&tag).map_or((None, None), |(p, w)| (Some(p), w));
                    let select = pick.and_then(|pick| pick.ids(&answer));
                    let (what, select) = if external { ("synced", None) } else { (word.unwrap_or(what), select) };
                    let lists = matches!(what, "opened" | "reloaded");
                    let started = self.sent.take().unwrap_or_else(Instant::now);
                    // A newer change replaces one still waiting; what it selected stays.
                    let select = select.or_else(|| self.waiting.as_mut().and_then(|w| w.select.take()));
                    let lists = lists || self.waiting.as_ref().is_some_and(|w| w.lists);
                    self.waiting = Some(Waiting { rev, state, what, select, dirty, started, lists });
                }
                Event::Resolved { rev, drawing, preview, exact, seconds } => {
                    if preview {
                        if self.waiting.is_none()
                            && let Some((_, state)) = &self.shown
                        {
                            let plot = plot_for(state, &drawing, None);
                            out.push(Outcome::Drawing { plot, note: format!("preview {:.0} ms", seconds * 1000.0) });
                        }
                        continue;
                    }
                    match self.waiting.take() {
                        Some(w) if w.rev == rev => {
                            out.push(self.show(w, &drawing, None));
                            self.last = Some(drawing);
                        }
                        Some(w) => self.waiting = Some(w),
                        None => {
                            if let Some((shown, state)) = &self.shown
                                && *shown == rev
                            {
                                let plot = plot_for(state, &drawing, None);
                                // A redraw of what is shown (the exact pass): the status bar keeps what it says.
                                let _ = (exact, seconds);
                                out.push(Outcome::Drawing { plot, note: String::new() });
                                self.last = Some(drawing);
                            }
                        }
                    }
                }
                Event::Unsupported { rev, what } => {
                    let note = format!("not resolvable in this build ({}): the last drawing stays", what.join(", "));
                    match self.waiting.take() {
                        Some(w) if w.rev == rev => {
                            let last = self.last.clone().unwrap_or(Drawing { layers: Vec::new() });
                            out.push(self.show(w, &last, Some(note)));
                        }
                        Some(w) => self.waiting = Some(w),
                        None => out.push(Outcome::Failed(note)),
                    }
                }
                Event::Uploaded { name, tag } => {
                    self.uploads.remove(&tag);
                    out.push(Outcome::Uploaded { name, assets: assets() });
                }
                Event::Failed { error, tag } => {
                    self.picks.remove(&tag);
                    out.push(Outcome::Failed(error));
                }
                // File work (stage 2): this build sends no file commands yet.
                Event::File { .. } => {}
            }
        }
        out
    }

    /// The `Outcome::Project` of a change, with the drawing it resolved to.
    fn show(&mut self, w: Waiting, drawing: &Drawing, note: Option<String>) -> Outcome {
        let mut project: Project = match serde_json::from_value(w.state.to_python_json()) {
            Ok(project) => project,
            Err(error) => return Outcome::Failed(format!("project: {error}")),
        };
        project.dirty = w.dirty;
        let plot = plot_for(&w.state, drawing, Some(&project));
        let lists = w.lists.then(|| (pens_of(&w.state), assets()));
        let projects = matches!(w.what, "opened" | "reloaded" | "new project").then(project_names);
        self.shown = Some((w.rev, w.state));
        let mut seconds = w.started.elapsed().as_secs_f64();
        if note.is_some() {
            seconds = 0.0;
        }
        let what = w.what;
        let note = note.or_else(|| (what == "opened").then(|| format!("opened as a document ({:.0} ms); this build does not save", seconds * 1000.0)));
        let outcome = Outcome::Project { project, plot, what, seconds, lists, select: w.select, projects };
        match note {
            Some(note) => Outcome::Then(Box::new(outcome), note),
            None => outcome,
        }
    }
}

/// The pens the inspector offers: the machine library, with the project's own pens after it.
fn pens_of(state: &State) -> Vec<Pen> {
    let mut out: Vec<Pen> = pen_library().into_iter().filter_map(|p| serde_json::from_value(p).ok()).collect();
    for (id, p) in state.meta.get("pens_used").and_then(Value::as_object).into_iter().flatten() {
        if !out.iter().any(|known| known.id == *id)
            && let Ok(pen) = serde_json::from_value::<Pen>(p.clone())
        {
            out.push(pen);
        }
    }
    out
}

/// The canvas's drawing of `state` from a resolved `drawing`, the way `/api/compose/resolved`
/// lists it: every layer with its pen's colour and width, a hidden layer empty, a region
/// shown as its placed silhouette.
pub fn plot_for(state: &State, drawing: &Drawing, project: Option<&Project>) -> (Plot, Vec<(egui::Color32, f64)>) {
    let owned;
    let project = match project {
        Some(project) => project,
        None => {
            owned = serde_json::from_value::<Project>(state.to_python_json()).unwrap_or(Project { name: String::new(), layers: Vec::new(), groups: Vec::new(), view: None, dirty: false });
            &owned
        }
    };
    let resolved = resolved_of(state, drawing, &pen_library());
    plot_of(&resolved, &project.layers)
}

/// `/api/compose/resolved`'s shape from a drawing.
pub fn resolved_of(state: &State, drawing: &Drawing, library: &[Value]) -> Resolved {
    let mut pens: HashMap<String, Value> = HashMap::new();
    for (id, p) in state.meta.get("pens_used").and_then(Value::as_object).into_iter().flatten() {
        pens.insert(id.clone(), p.clone());
    }
    for p in library {
        if let Some(id) = p.get("id").and_then(Value::as_str) {
            pens.insert(id.to_owned(), p.clone());
        }
    }
    let by_id: HashMap<&str, &std::sync::Arc<Vec<axibridge_engine::Path>>> = drawing.layers.iter().map(|(id, p)| (id.as_str(), p)).collect();
    let mut layers = Vec::new();
    for l in &state.layers {
        let id = id_of(l);
        let shown = axibridge_document::groups::visible(state, l).unwrap_or(false);
        let pen = get_str(l, "pen_id").and_then(|p| pens.get(p));
        let color = Some(pen.and_then(|p| p.get("color")).and_then(Value::as_str).unwrap_or("#26241f").to_owned());
        let line_diameter_mm = Some(pen.and_then(|p| p.get("line_diameter_mm")).and_then(Value::as_f64).unwrap_or(0.2));
        let to_points = |paths: &[axibridge_engine::Path]| -> Vec<ResolvedPath> {
            paths.iter().map(|p| ResolvedPath { points: p.points.iter().map(|&(x, y)| [x, y]).collect() }).collect()
        };
        let paths = if !shown {
            Vec::new()
        } else if axibridge_document::model::get_bool(l, "region", false) {
            // A region is never drawn; its placed silhouette is what the canvas selects and drags.
            let placed = if source_type(l) == "tween" {
                axibridge_document::model::transform(l)
            } else {
                let world = axibridge_document::groups::world(state, axibridge_document::groups::group_id(l)).unwrap_or_default();
                axibridge_document::affine::mul(&world, &axibridge_document::model::transform(l))
            };
            let t = axibridge_engine::compose::Affine { a: placed.a, b: placed.b, c: placed.c, d: placed.d, e: placed.e, f: placed.f };
            state.geometry.get(id).map(|g| to_points(&axibridge_engine::compose::transform_paths(&g.paths, &t))).unwrap_or_default()
        } else {
            by_id.get(id).map(|p| to_points(p)).unwrap_or_default()
        };
        layers.push(ResolvedLayer { id: id.to_owned(), color, line_diameter_mm, paths });
    }
    Resolved { layers, bed: Bed { width: axibridge_document::ops::BED.0, height: axibridge_document::ops::BED.1 } }
}

/// The catalog the inspector's pickers read in document mode.
pub fn catalog(state: &State) -> Catalog {
    Catalog { pens: pens_of(state), assets: assets(), fonts: Vec::new(), hands: None }
}
