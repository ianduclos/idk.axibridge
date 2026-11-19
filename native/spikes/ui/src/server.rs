//! The spike's view of an axibridge server: what it reads once at start, and a worker thread that
//! sends an effect edit and fetches the re-resolved geometry, so the UI thread never waits.

use serde::Deserialize;
use serde_json::{Value, json};
use std::collections::HashMap;
use std::sync::mpsc::{Receiver, Sender, channel};
use std::sync::{Arc, Condvar, Mutex};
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

#[derive(Deserialize)]
struct ProjectBody {
    name: String,
    layers: Vec<ProjectLayer>,
}

/// An effect module as `/api/state` describes it: its label and the JSON Schema of its params.
#[derive(Clone, Deserialize)]
pub struct EffectModule {
    pub id: String,
    pub label: String,
    pub schema: Value,
}

pub struct Loaded {
    pub name: String,
    pub layers: Vec<ProjectLayer>,
    pub effects: HashMap<String, EffectModule>,
    pub resolved: Resolved,
}

fn get(url: &str) -> Result<Value, String> {
    let body = ureq::get(url).call().map_err(|e| format!("GET {url}: {e}"))?.into_string().map_err(|e| e.to_string())?;
    serde_json::from_str(&body).map_err(|e| format!("GET {url}: {e}"))
}

pub fn resolved(base: &str) -> Result<Resolved, String> {
    let value = get(&format!("{base}/api/compose/resolved?stats=false"))?;
    serde_json::from_value(value).map_err(|e| format!("resolved: {e}"))
}

pub fn load(base: &str) -> Result<Loaded, String> {
    let project = get(&format!("{base}/api/project"))?;
    // Older payloads nest the project under "project"; this server returns it at the top level.
    let project = project.get("project").cloned().unwrap_or(project);
    let project: ProjectBody = serde_json::from_value(project).map_err(|e| format!("project: {e}"))?;
    let state = get(&format!("{base}/api/state"))?;
    let modules: Vec<EffectModule> =
        serde_json::from_value(state["modules"]["effects"].clone()).map_err(|e| format!("effect modules: {e}"))?;
    Ok(Loaded {
        name: project.name,
        layers: project.layers,
        effects: modules.into_iter().map(|module| (module.id.clone(), module)).collect(),
        resolved: resolved(base)?,
    })
}

/// An effect-stack edit of one layer.
pub struct Edit {
    pub layer: String,
    pub effects: Vec<EffectStep>,
}

/// What the worker reports after an edit: the new geometry, or why it failed, and how long the
/// round trip (patch, then resolve and download) took.
pub struct Outcome {
    pub result: Result<Resolved, String>,
    pub seconds: f64,
}

/// Sends edits to the server off the UI thread. Only the newest edit waits: an edit that arrives
/// while one is in flight replaces any other still waiting, as a slider drag wants.
pub struct Worker {
    slot: Arc<(Mutex<Option<Edit>>, Condvar)>,
    done: Receiver<Outcome>,
    pub busy: bool,
}

impl Worker {
    pub fn start(base: String, wake: impl Fn() + Send + 'static) -> Self {
        let slot = Arc::new((Mutex::new(None::<Edit>), Condvar::new()));
        let (send, done): (Sender<Outcome>, Receiver<Outcome>) = channel();
        let shared = Arc::clone(&slot);
        std::thread::spawn(move || {
            loop {
                let edit = {
                    let (lock, ready) = &*shared;
                    let mut waiting = lock.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
                    while waiting.is_none() {
                        waiting = ready.wait(waiting).unwrap_or_else(std::sync::PoisonError::into_inner);
                    }
                    waiting.take()
                };
                let Some(edit) = edit else { continue };
                let start = Instant::now();
                let url = format!("{base}/api/layers/{}", edit.layer);
                let patched = ureq::request("PATCH", &url).send_json(json!({ "effects": edit.effects })).map_err(|e| format!("PATCH {url}: {e}"));
                let result = patched.and_then(|_| resolved(&base));
                if send.send(Outcome { result, seconds: start.elapsed().as_secs_f64() }).is_err() {
                    return;
                }
                wake();
            }
        });
        Worker { slot, done, busy: false }
    }

    pub fn send(&mut self, edit: Edit) {
        let (lock, ready) = &*self.slot;
        *lock.lock().unwrap_or_else(std::sync::PoisonError::into_inner) = Some(edit);
        ready.notify_one();
        self.busy = true;
    }

    /// The newest finished round trip, if any finished since the last call.
    pub fn poll(&mut self) -> Option<Outcome> {
        let mut newest = None;
        while let Ok(outcome) = self.done.try_recv() {
            newest = Some(outcome);
        }
        if newest.is_some() {
            let (lock, _) = &*self.slot;
            self.busy = lock.lock().unwrap_or_else(std::sync::PoisonError::into_inner).is_some();
        }
        newest
    }
}
