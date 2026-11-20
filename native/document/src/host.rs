//! The document host and the resolver (DOCUMENT.md B6): one thread owns the [`Document`] and
//! runs operations in order (generation included, so a failed generation changes nothing);
//! one resolver thread resolves the newest state only, through the engine's caching
//! `Resolver`. The UI thread sends commands and polls events, the way it talks to the HTTP
//! worker today, and never waits on geometry.
//!
//! Latest wins: every new state (an edit, an undo, a drag's candidate) replaces the one
//! waiting, and a resolve that finishes after a newer state was posted is dropped unseen.
//! Interactive resolves run `Fast`; once nothing has changed for [`EXACT_AFTER`] the
//! resolver runs `Exact` on the same state and that drawing replaces the fast one
//! (decision 8: the two differ by under 0.05 mm on polygon work only).

use std::collections::VecDeque;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::mpsc::{channel, Receiver, Sender};
use std::sync::{Arc, Condvar, Mutex, PoisonError};
use std::time::{Duration, Instant};

use axibridge_engine::compose::{ResolveOptions, Resolver};
use axibridge_engine::context::Exactness;
use serde_json::{json, Value};

use crate::model::State;
use crate::ops::Document;
use crate::resolve::{resolve, Drawing};

/// How long the document must stay unchanged before the exact resolve runs.
pub const EXACT_AFTER: Duration = Duration::from_millis(900);

pub enum Command {
    /// One operation as JSON (`replay::apply`'s vocabulary); `tag` comes back on its event.
    Apply { op: Value, tag: u64 },
    /// A candidate the UI is dragging: the state with this layer patch, resolved but not
    /// committed (no undo step, no revision). The release sends the same patch as `Apply`.
    Preview { layer: String, patch: Value },
    /// Ends a drag without storing it: the resolver goes back to the committed state.
    EndPreview,
    /// An asset upload, outside history; waits for the resolver to be idle (risk H4).
    PutAsset { name: String, bytes: Vec<u8>, tag: u64 },
    /// Replaces the open document (an import).
    Replace { doc: Box<Document>, tag: u64 },
    /// Asks for a `Changed` of the current state (a reload).
    Reload { tag: u64 },
    /// One operation from another client (an agent on the control channel): applied in order
    /// with the app's own, answered on `reply`; its `Changed` carries `external: true`.
    Remote { op: Value, reply: Sender<Result<Value, String>> },
}

pub enum Event {
    /// The document changed (or was re-read): its newest state.
    Changed {
        rev: u64,
        state: State,
        what: &'static str,
        select: Option<Vec<String>>,
        answer: Value,
        can_undo: bool,
        can_redo: bool,
        dirty: bool,
        tag: u64,
        /// Made by another client (an agent), not by this window.
        external: bool,
    },
    /// A resolved drawing of `rev` (or of a drag's candidate when `preview`).
    Resolved { rev: u64, drawing: Drawing, exact: bool, preview: bool, seconds: f64 },
    /// `rev` needs modules the Rust engine lacks.
    Unsupported { rev: u64, what: Vec<String> },
    Uploaded { name: String, tag: u64 },
    Failed { error: String, tag: u64 },
}

/// The newest state waiting to be resolved.
#[derive(Default)]
struct Job {
    next: Option<(u64, State, bool)>,
    /// When the last state was posted, for the idle exact pass.
    posted: Option<Instant>,
    /// The committed state last resolved fast and not yet exactly.
    exact_due: Option<(u64, State)>,
    busy: bool,
}

pub struct Handle {
    commands: Sender<Command>,
    events: Receiver<Event>,
    /// Commands sent and not yet answered by an event.
    pub pending: usize,
    next_tag: u64,
    shared: Arc<Shared>,
}

/// What the host last published, for readers on other threads (the control channel).
#[derive(Clone, Default)]
pub struct Published {
    pub rev: u64,
    pub state: State,
    pub can_undo: bool,
    pub can_redo: bool,
    pub dirty: bool,
    /// The newest drawing that is not stale: its revision and exactness.
    pub drawing: Option<(u64, bool, Drawing)>,
    /// What the newest revision cannot resolve (modules the Rust engine lacks).
    pub unsupported: Option<(u64, Vec<String>)>,
    /// Every operation committed since the import, as applied (ids bound), in order.
    pub log: Vec<Value>,
}

/// A handle for another thread: reads what the host published, sends operations and waits
/// for their answer.
#[derive(Clone)]
pub struct Remote {
    commands: Sender<Command>,
    shared: Arc<Shared>,
}

impl Remote {
    pub fn published(&self) -> Published {
        self.shared.published.lock().unwrap_or_else(PoisonError::into_inner).clone()
    }

    /// Applies `op` after everything queued before it; blocks until the host answers.
    pub fn apply(&self, op: Value) -> Result<Value, String> {
        let (reply, answer) = channel();
        self.commands.send(Command::Remote { op, reply }).map_err(|_| "the document host has stopped".to_string())?;
        answer.recv_timeout(Duration::from_secs(120)).map_err(|_| "the document host did not answer".to_string())?
    }
}

struct Shared {
    job: Mutex<Job>,
    ready: Condvar,
    /// The newest revision posted; a resolve of an older one is stale.
    wanted: AtomicU64,
    /// A drag's candidates count above every committed revision.
    preview_serial: AtomicU64,
    context: Mutex<(Vec<Value>, Vec<(String, String)>)>,
    published: Mutex<Published>,
}

impl Handle {
    /// Starts the host and resolver threads over `doc`; `wake` is called after every event.
    pub fn start(doc: Document, wake: impl Fn() + Send + Sync + 'static) -> Handle {
        let (commands, inbox) = channel::<Command>();
        let (report, events) = channel::<Event>();
        let shared = Arc::new(Shared {
            job: Mutex::new(Job::default()),
            ready: Condvar::new(),
            wanted: AtomicU64::new(0),
            preview_serial: AtomicU64::new(0),
            context: Mutex::new((doc.pens.clone(), doc.unreadable.clone())),
            published: Mutex::new(Published::default()),
        });
        let wake = Arc::new(wake);
        // The resolver.
        {
            let shared = Arc::clone(&shared);
            let report = report.clone();
            let wake = Arc::clone(&wake);
            std::thread::Builder::new().name("axdoc-resolver".into()).spawn(move || resolver_loop(shared, report, wake)).expect("resolver thread");
        }
        // The host.
        {
            let shared = Arc::clone(&shared);
            std::thread::Builder::new().name("axdoc-host".into()).spawn(move || host_loop(doc, inbox, report, shared, wake)).expect("host thread");
        }
        Handle { commands, events, pending: 0, next_tag: 1, shared }
    }

    pub fn remote(&self) -> Remote {
        Remote { commands: self.commands.clone(), shared: Arc::clone(&self.shared) }
    }

    pub fn published(&self) -> Published {
        self.shared.published.lock().unwrap_or_else(PoisonError::into_inner).clone()
    }

    /// Sends a command; returns its tag (echoed on the event that answers it).
    pub fn send(&mut self, command: Command) -> u64 {
        let tag = self.next_tag;
        self.next_tag += 1;
        let command = match command {
            Command::Apply { op, .. } => Command::Apply { op, tag },
            Command::PutAsset { name, bytes, .. } => Command::PutAsset { name, bytes, tag },
            Command::Replace { doc, .. } => Command::Replace { doc, tag },
            Command::Reload { .. } => Command::Reload { tag },
            other => other,
        };
        if matches!(command, Command::Apply { .. } | Command::PutAsset { .. } | Command::Replace { .. } | Command::Reload { .. }) {
            self.pending += 1;
        }
        let _ = self.commands.send(command);
        tag
    }

    pub fn apply(&mut self, op: Value) -> u64 {
        self.send(Command::Apply { op, tag: 0 })
    }

    /// The events since the last call, in order.
    pub fn poll(&mut self) -> Vec<Event> {
        let events: Vec<Event> = self.events.try_iter().collect();
        for e in &events {
            let tag = match e {
                Event::Changed { tag, .. } | Event::Failed { tag, .. } | Event::Uploaded { tag, .. } => *tag,
                _ => 0,
            };
            if tag != 0 {
                self.pending = self.pending.saturating_sub(1);
            }
        }
        events
    }
}

fn post(shared: &Shared, rev: u64, state: State, preview: bool) {
    let mut job = shared.job.lock().unwrap_or_else(PoisonError::into_inner);
    shared.wanted.store(rev, Ordering::SeqCst);
    job.next = Some((rev, state, preview));
    job.posted = Some(Instant::now());
    job.exact_due = None;
    shared.ready.notify_all();
}

/// Preview revisions sit above every committed one, so a committed state after a drag is
/// always "newer" than the drag's last candidate only through `wanted` (set on each post).
fn preview_rev(shared: &Shared) -> u64 {
    (1u64 << 62) + shared.preview_serial.fetch_add(1, Ordering::SeqCst)
}

/// The state the document was opened in, to tell whether it has changed since (undoing back
/// to it makes it clean again, as Python's fingerprint does).
struct Clean {
    json: Value,
    geometry: Vec<(String, usize)>,
}

impl Clean {
    fn of(doc: &Document) -> Clean {
        let st = doc.state();
        let mut geometry: Vec<(String, usize)> = st.geometry.iter().map(|(k, g)| (k.clone(), Arc::as_ptr(g) as usize)).collect();
        geometry.sort();
        Clean { json: st.to_python_json(), geometry }
    }

    fn dirty(&self, doc: &Document) -> bool {
        let now = Clean::of(doc);
        now.geometry != self.geometry || now.json != self.json
    }
}

/// Every layer id, then every group id, in their lists' order.
fn ids_of(state: &State) -> Vec<String> {
    state.layers.iter().chain(state.groups.iter()).map(|o| crate::model::id_of(o).to_string()).collect()
}

/// A committed operation as the log keeps it: as applied, with the ids it created (`_new`, in
/// list order), so a replay elsewhere can pair them with the ids it creates.
fn logged(mut op: Value, before: &[String], after: &State) -> Value {
    let new: Vec<String> = ids_of(after).into_iter().filter(|i| !before.contains(i)).collect();
    if let Some(o) = op.as_object_mut() {
        o.insert("_new".into(), json!(new));
    }
    op
}

fn publish(shared: &Shared, doc: &Document, clean: &Clean, logged: Option<Value>) -> bool {
    let dirty = clean.dirty(doc);
    let mut p = shared.published.lock().unwrap_or_else(PoisonError::into_inner);
    p.rev = doc.rev();
    p.state = doc.state().clone();
    p.can_undo = doc.can_undo();
    p.can_redo = doc.can_redo();
    p.dirty = dirty;
    if let Some(op) = logged {
        p.log.push(op);
    }
    dirty
}

fn host_loop(mut doc: Document, inbox: Receiver<Command>, report: Sender<Event>, shared: Arc<Shared>, wake: Arc<dyn Fn() + Send + Sync>) {
    let mut clean = Clean::of(&doc);
    let changed = |doc: &Document, dirty: bool, what, select, answer, tag, external| Event::Changed {
        rev: doc.rev(),
        state: doc.state().clone(),
        what,
        select,
        answer,
        can_undo: doc.can_undo(),
        can_redo: doc.can_redo(),
        dirty,
        tag,
        external,
    };
    let dirty = publish(&shared, &doc, &clean, None);
    post(&shared, doc.rev(), doc.state().clone(), false);
    let _ = report.send(changed(&doc, dirty, "opened", None, Value::Null, 0, false));
    wake();
    let mut pending: VecDeque<Command> = VecDeque::new();
    loop {
        let command = match pending.pop_front() {
            Some(c) => c,
            None => match inbox.recv() {
                Ok(c) => c,
                Err(_) => return,
            },
        };
        let event = match command {
            Command::Apply { op, tag } => {
                let bound = crate::replay::bind(&doc, &op);
                let before = ids_of(doc.state());
                match crate::replay::apply(&mut doc, &bound) {
                    Ok(applied) => {
                        let dirty = publish(&shared, &doc, &clean, Some(logged(bound, &before, doc.state())));
                        post(&shared, doc.rev(), doc.state().clone(), false);
                        Some(changed(&doc, dirty, applied.what, applied.select, applied.answer, tag, false))
                    }
                    Err(error) => {
                        // A drag's candidate may be showing: go back to the committed drawing.
                        post(&shared, doc.rev(), doc.state().clone(), false);
                        Some(Event::Failed { error, tag })
                    }
                }
            }
            Command::Remote { op, reply } => {
                let bound = crate::replay::bind(&doc, &op);
                let before = ids_of(doc.state());
                match crate::replay::apply(&mut doc, &bound) {
                    Ok(applied) => {
                        let dirty = publish(&shared, &doc, &clean, Some(logged(bound, &before, doc.state())));
                        post(&shared, doc.rev(), doc.state().clone(), false);
                        let _ = reply.send(Ok(json!({ "what": applied.what, "rev": doc.rev(), "answer": applied.answer })));
                        Some(changed(&doc, dirty, applied.what, None, Value::Null, 0, true))
                    }
                    Err(error) => {
                        let _ = reply.send(Err(error));
                        None
                    }
                }
            }
            Command::Preview { layer, patch } => {
                // Only the newest candidate matters: skip to the last preview queued behind it.
                let mut latest = (layer, patch);
                let mut rest = VecDeque::new();
                while let Ok(c) = inbox.try_recv() {
                    match c {
                        Command::Preview { layer, patch } if rest.is_empty() => latest = (layer, patch),
                        other => rest.push_back(other),
                    }
                }
                pending.extend(rest);
                match candidate(&doc, &latest.0, &latest.1) {
                    Ok(state) => {
                        let rev = preview_rev(&shared);
                        post(&shared, rev, state, true);
                        None
                    }
                    Err(error) => Some(Event::Failed { error, tag: 0 }),
                }
            }
            Command::EndPreview => {
                post(&shared, doc.rev(), doc.state().clone(), false);
                None
            }
            Command::PutAsset { name, bytes, tag } => {
                // The engine's asset store is process-wide: wait for the resolver to be idle.
                let mut job = shared.job.lock().unwrap_or_else(PoisonError::into_inner);
                while job.busy {
                    job = shared.ready.wait(job).unwrap_or_else(PoisonError::into_inner);
                }
                doc.put_asset(&name, bytes);
                drop(job);
                publish(&shared, &doc, &clean, Some(json!({ "op": "put_asset", "name": name })));
                post(&shared, doc.rev(), doc.state().clone(), false);
                Some(Event::Uploaded { name, tag })
            }
            Command::Replace { doc: new, tag } => {
                doc = *new;
                clean = Clean::of(&doc);
                *shared.context.lock().unwrap_or_else(PoisonError::into_inner) = (doc.pens.clone(), doc.unreadable.clone());
                shared.published.lock().unwrap_or_else(PoisonError::into_inner).log.clear();
                let dirty = publish(&shared, &doc, &clean, None);
                post(&shared, doc.rev(), doc.state().clone(), false);
                Some(changed(&doc, dirty, "opened", None, Value::Null, tag, false))
            }
            Command::Reload { tag } => {
                let dirty = clean.dirty(&doc);
                Some(changed(&doc, dirty, "reloaded", None, Value::Null, tag, false))
            }
        };
        if let Some(event) = event {
            if report.send(event).is_err() {
                return;
            }
            wake();
        }
    }
}

/// The committed state with one layer patched, uncommitted: a drag's candidate. Only the
/// fields a drag moves are taken (effects, transform, occlusion margin and the like); the
/// layer is completed as `patch_layer` would.
fn candidate(doc: &Document, layer: &str, patch: &Value) -> Result<State, String> {
    let mut state = doc.state().clone();
    let i = state.layer_index(layer).ok_or_else(|| format!("unknown layer: '{layer}'"))?;
    let mut data = (*state.layers[i]).clone();
    for (k, v) in patch.as_object().ok_or("preview: a patch object")? {
        if k == "group_id" || k == "id" || k == "source" {
            return Err("preview: that field is not previewed".into());
        }
        data.insert(k.clone(), v.clone());
    }
    *state.layer_mut(i) = crate::model::complete_layer(&Value::Object(data), None)?;
    Ok(state)
}

fn resolver_loop(shared: Arc<Shared>, report: Sender<Event>, wake: Arc<dyn Fn() + Send + Sync>) {
    let mut resolver = match Resolver::new(ResolveOptions::fast()) {
        Ok(r) => r,
        Err(error) => {
            let _ = report.send(Event::Failed { error, tag: 0 });
            return;
        }
    };
    loop {
        let (rev, state, preview, exact) = {
            let mut job = shared.job.lock().unwrap_or_else(PoisonError::into_inner);
            job.busy = false;
            shared.ready.notify_all();
            loop {
                if let Some((rev, state, preview)) = job.next.take() {
                    if !preview {
                        job.exact_due = Some((rev, state.clone()));
                    }
                    break (rev, state, preview, false);
                }
                if let Some(posted) = job.posted {
                    let idle = posted.elapsed();
                    if let Some((rev, state)) = job.exact_due.clone() {
                        if idle >= EXACT_AFTER {
                            job.exact_due = None;
                            break (rev, state, false, true);
                        }
                        let (j, _) = shared.ready.wait_timeout(job, EXACT_AFTER - idle).unwrap_or_else(PoisonError::into_inner);
                        job = j;
                        continue;
                    }
                }
                job = shared.ready.wait(job).unwrap_or_else(PoisonError::into_inner);
            }
        };
        shared.job.lock().unwrap_or_else(PoisonError::into_inner).busy = true;
        resolver.opts.exactness = if exact { Exactness::Exact } else { Exactness::Fast };
        let (pens, unreadable) = shared.context.lock().unwrap_or_else(PoisonError::into_inner).clone();
        let start = Instant::now();
        let result = resolve(&state, &pens, &unreadable, &mut resolver, None);
        // A newer state was posted meanwhile: this drawing is stale, nobody sees it.
        if shared.wanted.load(Ordering::SeqCst) != rev {
            continue;
        }
        if !preview {
            let mut p = shared.published.lock().unwrap_or_else(PoisonError::into_inner);
            match &result {
                Ok(Ok(drawing)) => {
                    p.drawing = Some((rev, exact, drawing.clone()));
                    p.unsupported = None;
                }
                Ok(Err(what)) => p.unsupported = Some((rev, what.clone())),
                Err(_) => {}
            }
        }
        let event = match result {
            Ok(Ok(drawing)) => Event::Resolved { rev, drawing, exact, preview, seconds: start.elapsed().as_secs_f64() },
            Ok(Err(what)) => Event::Unsupported { rev, what },
            Err(error) => Event::Failed { error: format!("resolve: {error}"), tag: 0 },
        };
        if report.send(event).is_err() {
            return;
        }
        wake();
    }
}

/// A short JSON summary of an event, for logs and the control channel.
pub fn describe(e: &Event) -> Value {
    match e {
        Event::Changed { rev, what, .. } => json!({"event": "changed", "rev": rev, "what": what}),
        Event::Resolved { rev, exact, preview, seconds, drawing } => {
            json!({"event": "resolved", "rev": rev, "exact": exact, "preview": preview, "ms": seconds * 1000.0, "layers": drawing.layers.len()})
        }
        Event::Unsupported { rev, what } => json!({"event": "unsupported", "rev": rev, "what": what}),
        Event::Uploaded { name, .. } => json!({"event": "uploaded", "name": name}),
        Event::Failed { error, .. } => json!({"event": "failed", "error": error}),
    }
}
