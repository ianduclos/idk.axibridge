//! The app's view of the axibridge engine: what it reads at start, and a worker thread that
//! sends previews, edits, undo and redo and fetches the result, so the UI thread never waits.
//!
//! It follows the web frontend's contract for an effect drag: while a control moves, the
//! candidate stack goes to the read-only preview endpoint; when the drag ends, one PATCH stores
//! it, which is one undo step on the server.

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
    pub paths: Vec<ResolvedPath>,
}

#[derive(Deserialize)]
pub struct ResolvedPath {
    pub points: Vec<[f64; 2]>,
}

/// One step of a layer's effect stack, as the project stores it. Unknown keys are kept so a
/// patch sends back exactly what it received apart from the edited params.
#[derive(Clone, Deserialize, serde::Serialize)]
pub struct EffectStep {
    pub effect: String,
    pub params: serde_json::Map<String, Value>,
    #[serde(flatten)]
    pub rest: serde_json::Map<String, Value>,
}

#[derive(Clone, Deserialize)]
pub struct ProjectLayer {
    pub id: String,
    pub name: String,
    pub visible: bool,
    #[serde(default)]
    pub effects: Vec<EffectStep>,
}

/// The parts of the project the app reads.
#[derive(Deserialize)]
pub struct Project {
    pub name: String,
    pub layers: Vec<ProjectLayer>,
    /// "portrait" or "landscape": a display-only choice, the geometry stays in the machine frame.
    #[serde(default)]
    pub view: Option<String>,
}

/// An effect module as `/api/state` describes it: its label and the JSON Schema of its params.
#[derive(Clone, Deserialize)]
pub struct EffectModule {
    pub id: String,
    pub label: String,
    pub schema: Value,
}

pub struct Loaded {
    pub project: Project,
    /// The saved projects the engine can open, by name.
    pub projects: Vec<String>,
    pub effects: HashMap<String, EffectModule>,
    pub resolved: Resolved,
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
    let body = response.into_string().map_err(|e| e.to_string())?;
    serde_json::from_str(&body).map_err(|e| format!("{url}: {e}"))
}

fn get(url: &str) -> Result<Value, String> {
    parse(url, ureq::get(url).call())
}

fn send(method: &str, url: &str, body: Value) -> Result<Value, String> {
    parse(url, ureq::request(method, url).send_json(body))
}

fn resolved(base: &str) -> Result<Resolved, String> {
    let value = get(&format!("{base}/api/compose/resolved?stats=false"))?;
    serde_json::from_value(value).map_err(|e| format!("resolved: {e}"))
}

fn project(base: &str) -> Result<Project, String> {
    let value = get(&format!("{base}/api/project"))?;
    serde_json::from_value(value).map_err(|e| format!("project: {e}"))
}

pub fn load(base: &str) -> Result<Loaded, String> {
    let state = get(&format!("{base}/api/state"))?;
    let modules: Vec<EffectModule> =
        serde_json::from_value(state["modules"]["effects"].clone()).map_err(|e| format!("effect modules: {e}"))?;
    let projects = get(&format!("{base}/api/projects")).ok().and_then(|names| serde_json::from_value(names).ok()).unwrap_or_default();
    Ok(Loaded {
        project: project(base)?,
        projects,
        effects: modules.into_iter().map(|module| (module.id.clone(), module)).collect(),
        resolved: resolved(base)?,
    })
}

/// A change the server stores, each one undo step there.
pub enum Change {
    /// A layer patch: `{"effects": [...]}` or `{"visible": bool}`.
    Patch { layer: String, patch: Value },
    Undo,
    Redo,
    /// Opens a saved project by name. The engine refuses while there is unkept work.
    Open(String),
    /// No change: read the project again.
    Reload,
}

/// A candidate effect stack to preview, read-only.
pub struct Preview {
    pub layer: String,
    pub effects: Vec<EffectStep>,
}

pub enum Outcome {
    /// One layer's lines under a candidate stack, in paper space before occlusion.
    Preview { layer: String, lines: Vec<Vec<[f64; 2]>>, seconds: f64 },
    /// The project and its resolved geometry after a change.
    Project { project: Project, resolved: Resolved, what: &'static str, seconds: f64 },
    Failed(String),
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
                let outcome = if let Some(change) = change {
                    let (sent, what) = match change {
                        Change::Patch { layer, patch } => (send("PATCH", &format!("{base}/api/layers/{layer}"), patch).map(drop), "saved"),
                        Change::Undo => (send("POST", &format!("{base}/api/undo"), json!({})).map(drop), "undo"),
                        Change::Redo => (send("POST", &format!("{base}/api/redo"), json!({})).map(drop), "redo"),
                        Change::Open(name) => (send("POST", &format!("{base}/api/project/load"), json!({ "name": name })).map(drop), "opened"),
                        Change::Reload => (Ok(()), "reloaded"),
                    };
                    let read = sent.and_then(|()| Ok((project(&base)?, resolved(&base)?)));
                    match read {
                        Ok((project, resolved)) => Outcome::Project { project, resolved, what, seconds: start.elapsed().as_secs_f64() },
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
