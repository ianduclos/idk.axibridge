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
//!
//! File work runs here too, never on the UI thread (DOCUMENT.md K task 10): Open, New, Save,
//! Save As, the recovery offer's Restore and Discard, a recovery point every
//! [`HostOptions::recovery_every`] while dirty (and on request: [`Remote::checkpoint`], for a
//! signal handler). Opening a package publishes its stored drawing at once, then resolves it
//! exactly in the background: identical is silent; layers that come out different keep their
//! saved geometry and are marked (D6 (a), `Event::File { what: "held" }`) until they are
//! edited or [`Command::Refresh`] asks. A save writes the newest exact drawing the resolver
//! has; when that is of an earlier state the package records it as stale and the host
//! rewrites it once the exact drawing of the saved state lands (H6). An old folder's stored
//! undo history is parsed on its own thread after the document is shown, then put below the
//! document's undo steps.

use std::collections::{BTreeSet, HashMap, VecDeque};
use std::path::PathBuf;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::mpsc::{channel, Receiver, Sender};
use std::sync::{Arc, Condvar, Mutex, PoisonError};
use std::time::{Duration, Instant};

use axibridge_engine::compose::{Cancel, ResolveOptions, Resolver, CANCELLED};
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
    /// The master timeline's position (`timeline.rs`): `None` is at rest. Outside the document: no revision, no undo
    /// step, never dirty; the resolver draws the current state at it.
    SetMasterT { t: Option<f64> },
    /// The machine pen library changed (`pens.json` re-read): the document resolves and plots with these pens
    /// from now on (`Document::set_library`); a `Changed` ("pens") follows when anything changed.
    SetPens { pens: Vec<Value> },
    /// One operation from another client (an agent on the control channel): applied in order
    /// with the app's own, answered on `reply`; its `Changed` carries `external: true`.
    Remote { op: Value, reply: Sender<Result<Value, String>> },
    /// Opens a package, an old project folder (a new untitled document named after it) or an
    /// untitled package; answered by `Changed { what: "opened" }` or `Failed`.
    Open { path: PathBuf, tag: u64 },
    /// A new empty document.
    New { tag: u64 },
    /// Saves over the document's package; answered by `File { what: "saved" }` or `Failed`.
    Save { tag: u64 },
    /// Saves as the package `path` (replacing an existing document only with `replace`).
    SaveAs { path: PathBuf, replace: bool, tag: u64 },
    /// The recovery offer's answers (D7).
    RestoreRecovery { tag: u64 },
    DiscardRecovery { tag: u64 },
    /// Lets held layers (D6 (a)) show today's drawing: those named, or all.
    Refresh { layers: Option<Vec<String>>, tag: u64 },
    /// Writes a recovery point now if there is unkept work (a signal handler's call);
    /// answered on `reply` when given.
    Checkpoint { reply: Option<Sender<Result<Value, String>>> },
    /// Runs `command` and answers on `reply` with what it produced: the `Failed` event's error,
    /// else a summary of its event (or of the file facts when it sent its events itself, as
    /// Open does). For callers on other threads that must wait (the control channel).
    Then { command: Box<Command>, reply: Sender<Result<Value, String>> },
    /// From the resolver: an exact drawing of `rev` is published.
    #[doc(hidden)]
    Landed { rev: u64 },
    /// From the history reader: an old folder's stored undo states, for the document opened
    /// as `serial`.
    #[doc(hidden)]
    History { serial: u64, result: Result<Vec<State>, String> },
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
        /// The document's file facts (`Document::file_json`): path, title, dirty, read-only,
        /// untitled package, proposed path, recovery offer.
        file: Value,
    },
    /// File work done: `what` is `saved`, `drawing` (a stale save's drawing rewritten),
    /// `recovery point`, `recovery discarded`, `history` (an old folder's undo states
    /// attached), `held` (layers keeping their saved geometry); `info` says more and carries
    /// the file facts. `tag` answers the command that asked, 0 for the host's own.
    File { what: &'static str, info: Value, tag: u64 },
    /// A resolved drawing of `rev` (or of a drag's candidate when `preview`).
    Resolved { rev: u64, drawing: Drawing, exact: bool, preview: bool, seconds: f64 },
    /// `rev` needs modules the Rust engine lacks.
    Unsupported { rev: u64, what: Vec<String> },
    Uploaded { name: String, tag: u64 },
    Failed { error: String, tag: u64 },
}

/// One state to resolve: committed or a drag's candidate (`preview`), exact at once
/// (`exact_first`: an opened package's check, D6 (a)), and the layer a drag moves, which a
/// hold never covers.
struct Next {
    rev: u64,
    state: State,
    preview: bool,
    exact_first: bool,
    unheld: Option<String>,
}

/// The newest state waiting to be resolved.
#[derive(Default)]
struct Job {
    next: Option<Next>,
    /// When the last state was posted, for the idle exact pass.
    posted: Option<Instant>,
    /// The committed state last resolved fast and not yet exactly.
    exact_due: Option<(u64, State)>,
    busy: bool,
    /// The revision of the Exact pass running now, if one is: a post of another revision
    /// cancels it (its drawing would be thrown away as stale anyway), so it never delays
    /// the next preview. The new state's own Exact pass follows once edits stop.
    exact_running: Option<u64>,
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
    /// The document's file facts (`Document::file_json`).
    pub file: Value,
    /// Layers showing their saved geometry instead of today's (D6 (a)).
    pub held: Vec<String>,
    /// The state `drawing` was resolved from.
    pub drawn: Option<State>,
    /// The newest exact drawing (a newer fast one may be in `drawing`), its revision and the
    /// state it was resolved from: what a save writes (H6).
    pub exact: Option<(u64, Drawing, State)>,
    /// The master timeline as last set (`Command::SetMasterT`), and the position `drawing` and `exact` were resolved
    /// at (`timeline::effective`: `None` at rest, and always for a state nothing in which follows the timeline).
    pub master_t: Option<f64>,
    pub drawn_t: Option<f64>,
    pub exact_t: Option<f64>,
    /// The newest full resolve that ended without a drawing (unsupported, failed): `drawn_t` does not move then, so a
    /// reader waiting for a position learns here that the wait is over, and why.
    pub undrawn: Option<Undrawn>,
    /// An opened package's revision whose saved drawing is still being checked against today's exact
    /// resolve (D6 (a)): its stored drawing is published at once (exact), so this says whether that
    /// check has landed. Cleared only after the check's events (`held`, `waits`) are sent.
    pub checking: Option<u64>,
}

/// A resolve that ended without a drawing ([`Published::undrawn`]).
#[derive(Clone, Debug, PartialEq)]
pub struct Undrawn {
    pub rev: u64,
    /// The position it was resolved at (`timeline::effective`).
    pub t: Option<f64>,
    /// What the Rust engine lacks (`Event::Unsupported`'s list), or empty for a failure.
    pub unsupported: Vec<String>,
    /// The failure (`Event::Failed`'s error), when it failed.
    pub error: Option<String>,
}

impl Published {
    /// The exact drawing of the newest revision (or of an earlier state that draws the same, such
    /// as the one before a Save As renamed the project), once the resolver has published it: the
    /// drawing a plot hands over (stage 5). `None` while only a fast drawing is there.
    pub fn exact_current(&self) -> Option<&Drawing> {
        let (rev, drawing, drawn) = self.exact.as_ref()?;
        (*rev == self.rev || same_drawing(drawn, &self.state)).then_some(drawing)
    }
}

/// How the host runs.
#[derive(Clone, Debug)]
pub struct HostOptions {
    /// A recovery point is written this often while the document is dirty (D7: 30 s); `None`
    /// writes them only on request ([`Remote::checkpoint`]).
    pub recovery_every: Option<Duration>,
}

impl Default for HostOptions {
    fn default() -> Self {
        HostOptions { recovery_every: Some(Duration::from_secs(30)) }
    }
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

    /// A file command (Open, New, Save, Save As, the recovery answers) after everything
    /// queued before it; blocks until the host has done it (`Command::Then`).
    pub fn file(&self, command: Command, timeout: Duration) -> Result<Value, String> {
        let (reply, answer) = channel();
        self.commands.send(Command::Then { command: Box::new(command), reply }).map_err(|_| "the document host has stopped".to_string())?;
        answer.recv_timeout(timeout).map_err(|_| "the document host did not answer".to_string())?
    }

    /// The master timeline moved (`Command::SetMasterT`); does not wait. Never edits the document.
    pub fn set_master_t(&self, t: Option<f64>) {
        let _ = self.commands.send(Command::SetMasterT { t });
    }

    /// The master timeline as set, and the position the newest drawing was resolved at (a cheap read, for a bar
    /// drawn every frame): `(set, drawn)`.
    pub fn master_t(&self) -> (Option<f64>, Option<f64>) {
        let p = self.shared.published.lock().unwrap_or_else(PoisonError::into_inner);
        (p.master_t, p.drawn_t)
    }

    /// The newest revision's resolve at the position `master_t` reports as set, when it ended without a drawing
    /// (unsupported or failed): the wait for that position is over.
    pub fn undrawn(&self) -> Option<Undrawn> {
        let p = self.shared.published.lock().unwrap_or_else(PoisonError::into_inner);
        let at = crate::timeline::effective(&p.state, p.master_t);
        p.undrawn.as_ref().filter(|u| u.rev == p.rev && u.t == at).cloned()
    }

    /// The machine pen library changed: the document takes it (`Command::SetPens`); does not wait.
    pub fn set_pens(&self, pens: Vec<Value>) {
        let _ = self.commands.send(Command::SetPens { pens });
    }

    /// A recovery point now, if there is unkept work; blocks until it is on disk (a signal
    /// handler calls this before the process ends).
    pub fn checkpoint(&self, timeout: Duration) -> Result<Value, String> {
        let (reply, answer) = channel();
        self.commands.send(Command::Checkpoint { reply: Some(reply) }).map_err(|_| "the document host has stopped".to_string())?;
        answer.recv_timeout(timeout).map_err(|_| "the document host did not answer".to_string())?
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
    hold: Mutex<Hold>,
    /// The host's own inbox, for the resolver's `Landed`.
    to_host: Mutex<Sender<Command>>,
    /// The master timeline's position (`Command::SetMasterT`).
    master_t: Mutex<Option<f64>>,
    /// Stops the running Exact pass (`Job::exact_running`).
    cancel: Cancel,
    /// Tests only: an Exact pass first waits this long (stopping early when cancelled), so a
    /// test can post during one.
    slow_exact: Mutex<Option<Duration>>,
}

/// D6 (a): the saved drawing of the package last opened, the revision whose exact resolve
/// is compared with it, and the layers that came out different and keep their saved geometry.
#[derive(Default)]
struct Hold {
    saved: HashMap<String, Arc<Vec<axibridge_engine::Path>>>,
    checking: Option<u64>,
    held: BTreeSet<String>,
}

impl Handle {
    /// Starts the host and resolver threads over `doc`; `wake` is called after every event.
    /// The host as stage 1's app runs it: no recovery-point timer (the app wires recovery in
    /// stage 2 phase C, through [`Handle::start_with`] and `HostOptions::default()`).
    pub fn start(doc: Document, wake: impl Fn() + Send + Sync + 'static) -> Handle {
        Handle::start_with(doc, wake, HostOptions { recovery_every: None })
    }

    pub fn start_with(doc: Document, wake: impl Fn() + Send + Sync + 'static, options: HostOptions) -> Handle {
        let (commands, inbox) = channel::<Command>();
        let (report, events) = channel::<Event>();
        let shared = Arc::new(Shared {
            job: Mutex::new(Job::default()),
            ready: Condvar::new(),
            wanted: AtomicU64::new(0),
            preview_serial: AtomicU64::new(0),
            context: Mutex::new((doc.pens.clone(), doc.unreadable.clone())),
            published: Mutex::new(Published::default()),
            hold: Mutex::new(Hold::default()),
            to_host: Mutex::new(commands.clone()),
            master_t: Mutex::new(None),
            cancel: Cancel::default(),
            slow_exact: Mutex::new(None),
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
            std::thread::Builder::new().name("axdoc-host".into()).spawn(move || host_loop(doc, inbox, report, shared, wake, options)).expect("host thread");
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
        let (command, answered) = match command {
            Command::Apply { op, .. } => (Command::Apply { op, tag }, true),
            Command::PutAsset { name, bytes, .. } => (Command::PutAsset { name, bytes, tag }, true),
            Command::Replace { doc, .. } => (Command::Replace { doc, tag }, true),
            Command::Reload { .. } => (Command::Reload { tag }, true),
            Command::Open { path, .. } => (Command::Open { path, tag }, true),
            Command::New { .. } => (Command::New { tag }, true),
            Command::Save { .. } => (Command::Save { tag }, true),
            Command::SaveAs { path, replace, .. } => (Command::SaveAs { path, replace, tag }, true),
            Command::RestoreRecovery { .. } => (Command::RestoreRecovery { tag }, true),
            Command::DiscardRecovery { .. } => (Command::DiscardRecovery { tag }, true),
            Command::Refresh { layers, .. } => (Command::Refresh { layers, tag }, true),
            other => (other, false),
        };
        if answered {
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
                Event::Changed { tag, .. } | Event::Failed { tag, .. } | Event::Uploaded { tag, .. } | Event::File { tag, .. } => *tag,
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
    post_job(shared, Next { rev, state, preview, exact_first: false, unheld: None });
}

fn post_job(shared: &Shared, next: Next) {
    let mut job = shared.job.lock().unwrap_or_else(PoisonError::into_inner);
    shared.wanted.store(next.rev, Ordering::SeqCst);
    if job.exact_running.is_some_and(|r| r != next.rev) {
        shared.cancel.set(true);
    }
    job.next = Some(next);
    job.posted = Some(Instant::now());
    job.exact_due = None;
    shared.ready.notify_all();
}

/// Preview revisions sit above every committed one, so a committed state after a drag is
/// always "newer" than the drag's last candidate only through `wanted` (set on each post).
fn preview_rev(shared: &Shared) -> u64 {
    (1u64 << 62) + shared.preview_serial.fetch_add(1, Ordering::SeqCst)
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

/// Layers an edit touched: their layer or their geometry is another object (or gone).
fn touched(before: &State, after: &State) -> BTreeSet<String> {
    let mut out = BTreeSet::new();
    for l in &before.layers {
        let id = crate::model::id_of(l);
        let now = after.layer_index(id).map(|i| &after.layers[i]);
        let same_layer = now.is_some_and(|n| Arc::ptr_eq(n, l));
        let same_geo = match (before.geometry.get(id), after.geometry.get(id)) {
            (Some(a), Some(b)) => Arc::ptr_eq(a, b),
            (None, None) => true,
            _ => false,
        };
        if !(same_layer && same_geo) {
            out.insert(id.to_string());
        }
    }
    out
}

/// Two states that resolve to the same drawing for certain: the same layers, groups and
/// geometry objects, and the same project fields apart from its name (Save As renames).
fn same_drawing(a: &State, b: &State) -> bool {
    let ptrs = |x: &[Arc<crate::model::Obj>], y: &[Arc<crate::model::Obj>]| x.len() == y.len() && x.iter().zip(y).all(|(p, q)| Arc::ptr_eq(p, q) || p == q);
    let geo = a.geometry.len() == b.geometry.len() && a.geometry.iter().all(|(k, g)| b.geometry.get(k).is_some_and(|h| Arc::ptr_eq(g, h)));
    let meta = a.meta.len() == b.meta.len() && a.meta.iter().all(|(k, v)| k == "name" || b.meta.get(k) == Some(v));
    ptrs(&a.layers, &b.layers) && ptrs(&a.groups, &b.groups) && geo && meta
}

fn file_info(doc: &Document) -> Value {
    doc.file_json()
}

fn publish(shared: &Shared, doc: &Document, logged: Option<Value>) -> (bool, Value) {
    let file = file_info(doc);
    let dirty = file.get("dirty").and_then(Value::as_bool).unwrap_or(true);
    let mut p = shared.published.lock().unwrap_or_else(PoisonError::into_inner);
    p.rev = doc.rev();
    p.state = doc.state().clone();
    p.can_undo = doc.can_undo();
    p.can_redo = doc.can_redo();
    p.dirty = dirty;
    p.file = file.clone();
    p.held = shared.hold.lock().unwrap_or_else(PoisonError::into_inner).held.iter().cloned().collect();
    if let Some(op) = logged {
        p.log.push(op);
    }
    (dirty, file)
}

/// The drawing a save writes (H6): the newest exact one the resolver published, current when
/// it is of this state (or of one that draws the same), else stale; none when there is none.
fn drawing_to_save(shared: &Shared, doc: &Document) -> (Option<(Drawing, bool, Vec<String>)>, bool) {
    let p = shared.published.lock().unwrap_or_else(PoisonError::into_inner);
    match &p.exact {
        Some((rev, d, drawn)) => {
            // A frame away from rest is not the document's drawing: saved as stale, rewritten once at rest.
            let current = (*rev == doc.rev() || same_drawing(drawn, doc.state())) && p.exact_t.is_none();
            (Some((d.clone(), current, p.held.clone())), current)
        }
        None => (None, false),
    }
}

/// Where a stale save's drawing is to be rewritten: the package, the saved manifest.
struct Rewrite {
    path: PathBuf,
    state: String,
}

struct Host {
    doc: Document,
    report: Sender<Event>,
    shared: Arc<Shared>,
    wake: Arc<dyn Fn() + Send + Sync>,
    /// Bumped whenever another document is installed: a history read for an earlier one is
    /// dropped.
    serial: u64,
    rewrite: Option<Rewrite>,
}

impl Host {
    fn send(&self, event: Event) -> bool {
        if self.report.send(event).is_err() {
            return false;
        }
        (self.wake)();
        true
    }

    fn changed(&self, what: &'static str, select: Option<Vec<String>>, answer: Value, tag: u64, external: bool, logged: Option<Value>) -> Event {
        let (dirty, file) = publish(&self.shared, &self.doc, logged);
        Event::Changed {
            rev: self.doc.rev(),
            state: self.doc.state().clone(),
            what,
            select,
            answer,
            can_undo: self.doc.can_undo(),
            can_redo: self.doc.can_redo(),
            dirty,
            tag,
            external,
            file,
        }
    }

    fn file_event(&self, what: &'static str, mut info: Value, tag: u64) -> Event {
        let (_, file) = publish(&self.shared, &self.doc, None);
        if let Some(o) = info.as_object_mut() {
            o.insert("file".into(), file);
        }
        Event::File { what, info, tag }
    }

    /// Edits after which held layers that the edit touched show today's drawing again.
    fn release_touched(&self, before: &State) -> Option<Event> {
        let t = touched(before, self.doc.state());
        let mut hold = self.shared.hold.lock().unwrap_or_else(PoisonError::into_inner);
        let n = hold.held.len();
        hold.held.retain(|id| !t.contains(id));
        if hold.held.len() == n {
            return None;
        }
        let left: Vec<String> = hold.held.iter().cloned().collect();
        drop(hold);
        Some(self.file_event("held", json!({"rev": self.doc.rev(), "layers": left}), 0))
    }

    /// Makes `doc` the open document: baseline, context, log and hold reset, then `Changed`,
    /// its stored drawing at once (a package), the background resolve, and for an old folder
    /// the read of its stored history.
    fn install(&mut self, mut doc: Document, what: &'static str, tag: u64, attach_history: bool) {
        let pens = self.doc.pens.clone();
        if doc.pens.is_empty() {
            doc.pens = pens;
        }
        if doc.disk.saved.is_none() && doc.disk.untitled.is_none() {
            // A document handed over without a baseline (an import): clean as it is.
            doc.disk.saved = crate::package::content_id(&doc).ok();
        }
        self.doc = doc;
        self.serial += 1;
        self.rewrite = None;
        *self.shared.context.lock().unwrap_or_else(PoisonError::into_inner) = (self.doc.pens.clone(), self.doc.unreadable.clone());
        {
            let mut p = self.shared.published.lock().unwrap_or_else(PoisonError::into_inner);
            p.log.clear();
            p.drawing = None;
            p.drawn = None;
            p.exact = None;
            p.unsupported = None;
            p.master_t = None;
            p.drawn_t = None;
            p.exact_t = None;
            p.undrawn = None;
            p.checking = None;
        }
        *self.shared.master_t.lock().unwrap_or_else(PoisonError::into_inner) = None;
        *self.shared.hold.lock().unwrap_or_else(PoisonError::into_inner) = Hold::default();
        let rev = self.doc.rev();
        let stored = self.doc.last_resolved.clone();
        let event = self.changed(what, None, Value::Null, tag, false, None);
        self.send(event);
        match stored {
            Some(saved) => {
                let exact = saved.exactness == "exact";
                {
                    let mut p = self.shared.published.lock().unwrap_or_else(PoisonError::into_inner);
                    p.drawing = Some((rev, exact, saved.drawing.clone()));
                    p.drawn = Some(self.doc.state().clone());
                    if exact && !saved.stale {
                        p.exact = Some((rev, saved.drawing.clone(), self.doc.state().clone()));
                    }
                    p.checking = (!saved.stale).then_some(rev);
                }
                self.send(Event::Resolved { rev, drawing: saved.drawing.clone(), exact, preview: false, seconds: 0.0 });
                if !saved.stale {
                    let mut hold = self.shared.hold.lock().unwrap_or_else(PoisonError::into_inner);
                    hold.saved = saved.drawing.layers.iter().cloned().collect();
                    hold.checking = Some(rev);
                }
                post_job(&self.shared, Next { rev, state: self.doc.state().clone(), preview: false, exact_first: !saved.stale, unheld: None });
            }
            None => post(&self.shared, rev, self.doc.state().clone(), false),
        }
        let attach = (attach_history || std::mem::take(&mut self.doc.disk.history_pending)) && self.doc.path().is_none() && self.doc.disk.untitled.is_none();
        if let (Some(dir), true) = (self.doc.imported_from.clone(), attach) {
            if dir.join("history").is_dir() {
                let serial = self.serial;
                let current = self.doc.state().clone();
                let to_host = self.shared.to_host.lock().unwrap_or_else(PoisonError::into_inner).clone();
                std::thread::Builder::new()
                    .name("axdoc-history".into())
                    .spawn(move || {
                        let result = crate::import::folder_history(&dir, &current);
                        let _ = to_host.send(Command::History { serial, result });
                    })
                    .expect("history thread");
            }
        }
    }

    fn save(&mut self, path: Option<PathBuf>, replace: bool, tag: u64) -> Event {
        let rev_before = self.doc.rev();
        let (chosen, current) = drawing_to_save(&self.shared, &self.doc);
        let resolved = chosen.as_ref().map(|(d, current, held)| crate::package::Resolved {
            drawing: d,
            exactness: Exactness::Exact,
            current: *current,
            held: held.clone(),
        });
        let result = match path {
            None => self.doc.save(resolved),
            Some(p) => self.doc.save_as(&p, replace, resolved),
        };
        match result {
            Ok(report) => {
                if self.doc.rev() != rev_before {
                    // Save As renamed the project: one undo step, shown as any edit, under the save's word (the
                    // window shows it after the save is done).
                    let event = self.changed("saved", None, Value::Null, 0, false, Some(json!({"op": "update_project", "patch": {"name": self.doc.title()}})));
                    self.send(event);
                    post(&self.shared, self.doc.rev(), self.doc.state().clone(), false);
                }
                let path = self.doc.path().map(PathBuf::from).unwrap_or_default();
                self.rewrite = if current { None } else { Some(Rewrite { path: path.clone(), state: report.state.clone() }) };
                self.file_event(
                    "saved",
                    json!({"path": path, "written": report.written, "skipped": report.skipped, "seconds": report.total_s,
                           "state": report.state, "drawing": if chosen.is_none() { "none" } else if current { "current" } else { "stale" },
                           "thinned": report.thinned, "cap": report.cap, "copied": report.copied,
                           "missing_versions": report.missing_versions, "gc": report.gc}),
                    tag,
                )
            }
            Err(error) => Event::Failed { error, tag },
        }
    }

    /// An exact drawing landed: a stale save of this very state gets it (H6).
    fn landed(&mut self, rev: u64) -> Option<Event> {
        let rw = self.rewrite.as_ref()?;
        if rev != self.doc.rev() || self.doc.path() != Some(rw.path.as_path()) || self.doc.dirty() {
            if self.doc.dirty() {
                // Edited since: the next save writes a newer drawing.
                self.rewrite = None;
            }
            return None;
        }
        let (chosen, current) = drawing_to_save(&self.shared, &self.doc);
        let (drawing, _, held) = chosen.filter(|_| current)?;
        let rw = self.rewrite.take()?;
        let r = crate::package::Resolved { drawing: &drawing, exactness: Exactness::Exact, current: true, held };
        Some(match crate::package::rewrite_resolved(&rw.path, &rw.state, &self.doc, r) {
            Ok(()) => self.file_event("drawing", json!({"path": rw.path, "rev": rev}), 0),
            Err(error) => Event::Failed { error, tag: 0 },
        })
    }

    fn checkpoint(&mut self) -> Result<Value, String> {
        match self.doc.write_recovery_point()? {
            Some(dir) => {
                let event = self.file_event("recovery point", json!({"path": dir}), 0);
                self.send(event);
                Ok(json!({"written": true, "path": dir}))
            }
            None => Ok(json!({"written": false})),
        }
    }
}

fn host_loop(doc: Document, inbox: Receiver<Command>, report: Sender<Event>, shared: Arc<Shared>, wake: Arc<dyn Fn() + Send + Sync>, options: HostOptions) {
    let mut host = Host { doc: Document::new(State::default()), report, shared, wake, serial: 0, rewrite: None };
    host.install(doc, "opened", 0, false);
    let mut pending: VecDeque<Command> = VecDeque::new();
    let every = options.recovery_every.unwrap_or(Duration::from_secs(365 * 86_400));
    let mut next_point = Instant::now() + every;
    loop {
        let command = match pending.pop_front() {
            Some(c) => c,
            None => {
                let wait = next_point.saturating_duration_since(Instant::now());
                match inbox.recv_timeout(wait) {
                    Ok(c) => c,
                    Err(std::sync::mpsc::RecvTimeoutError::Timeout) => {
                        next_point = Instant::now() + every;
                        if let Err(error) = host.checkpoint() {
                            if !host.send(Event::Failed { error: format!("recovery point: {error}"), tag: 0 }) {
                                return;
                            }
                        }
                        continue;
                    }
                    Err(std::sync::mpsc::RecvTimeoutError::Disconnected) => return,
                }
            }
        };
        let shared = Arc::clone(&host.shared);
        let (command, then) = match command {
            Command::Then { command, reply } => (*command, Some(reply)),
            other => (other, None),
        };
        let event = match command {
            Command::Apply { op, tag } => {
                let bound = crate::replay::bind(&host.doc, &op);
                wait_idle_for(&shared, &bound);
                let before_state = host.doc.state().clone();
                let before = ids_of(&before_state);
                match crate::replay::apply(&mut host.doc, &bound) {
                    Ok(applied) => {
                        let logged = logged(bound, &before, host.doc.state());
                        let held = host.release_touched(&before_state);
                        let event = host.changed(applied.what, applied.select, applied.answer, tag, false, Some(logged));
                        post(&shared, host.doc.rev(), host.doc.state().clone(), false);
                        // The release of held layers follows the change that caused it.
                        if !host.send(event) {
                            return;
                        }
                        held
                    }
                    Err(error) => {
                        // A drag's candidate may be showing: go back to the committed drawing.
                        post(&shared, host.doc.rev(), host.doc.state().clone(), false);
                        Some(Event::Failed { error, tag })
                    }
                }
            }
            Command::Remote { op, reply } => {
                let bound = crate::replay::bind(&host.doc, &op);
                wait_idle_for(&shared, &bound);
                let before_state = host.doc.state().clone();
                let before = ids_of(&before_state);
                match crate::replay::apply(&mut host.doc, &bound) {
                    Ok(applied) => {
                        let logged = logged(bound, &before, host.doc.state());
                        let held = host.release_touched(&before_state);
                        let event = host.changed(applied.what, None, Value::Null, 0, true, Some(logged));
                        post(&shared, host.doc.rev(), host.doc.state().clone(), false);
                        let _ = reply.send(Ok(json!({ "what": applied.what, "rev": host.doc.rev(), "answer": applied.answer })));
                        if !host.send(event) {
                            return;
                        }
                        held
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
                match candidate(&host.doc, &latest.0, &latest.1) {
                    Ok(state) => {
                        let rev = preview_rev(&shared);
                        post_job(&shared, Next { rev, state, preview: true, exact_first: false, unheld: Some(latest.0.clone()) });
                        None
                    }
                    Err(error) => Some(Event::Failed { error, tag: 0 }),
                }
            }
            Command::EndPreview => {
                post(&shared, host.doc.rev(), host.doc.state().clone(), false);
                None
            }
            Command::PutAsset { name, bytes, tag } => {
                // The engine's asset store is process-wide: wait for the resolver to be idle.
                let mut job = shared.job.lock().unwrap_or_else(PoisonError::into_inner);
                while job.busy {
                    job = shared.ready.wait(job).unwrap_or_else(PoisonError::into_inner);
                }
                host.doc.put_asset(&name, bytes);
                drop(job);
                publish(&shared, &host.doc, Some(json!({ "op": "put_asset", "name": name })));
                post(&shared, host.doc.rev(), host.doc.state().clone(), false);
                Some(Event::Uploaded { name, tag })
            }
            Command::Replace { doc: new, tag } => {
                // As stage 1: the app's own import, without the folder's stored history.
                host.install(*new, "opened", tag, false);
                None
            }
            Command::Reload { tag } => Some(host.changed("reloaded", None, Value::Null, tag, false, None)),
            Command::SetMasterT { t } => {
                let t = t.filter(|t| t.is_finite()).map(|t| t.clamp(0.0, 1.0));
                let before = crate::timeline::effective(host.doc.state(), *shared.master_t.lock().unwrap_or_else(PoisonError::into_inner));
                *shared.master_t.lock().unwrap_or_else(PoisonError::into_inner) = t;
                shared.published.lock().unwrap_or_else(PoisonError::into_inner).master_t = t;
                if crate::timeline::effective(host.doc.state(), t) != before {
                    post(&shared, host.doc.rev(), host.doc.state().clone(), false);
                }
                None
            }
            Command::SetPens { pens } => {
                if host.doc.set_library(pens) {
                    *shared.context.lock().unwrap_or_else(PoisonError::into_inner) = (host.doc.pens.clone(), host.doc.unreadable.clone());
                    let event = host.changed("pens", None, Value::Null, 0, false, None);
                    post(&shared, host.doc.rev(), host.doc.state().clone(), false);
                    Some(event)
                } else {
                    None
                }
            }
            Command::Open { path, tag } => {
                let pens = host.doc.pens.clone();
                match Document::open(&path, pens) {
                    Ok(new) => {
                        host.install(new, "opened", tag, true);
                        next_point = Instant::now() + every;
                        None
                    }
                    Err(error) => Some(Event::Failed { error, tag }),
                }
            }
            Command::New { tag } => match Document::untitled(host.doc.pens.clone()) {
                Ok(new) => {
                    host.install(new, "opened", tag, false);
                    None
                }
                Err(error) => Some(Event::Failed { error, tag }),
            },
            Command::Save { tag } => Some(host.save(None, false, tag)),
            Command::SaveAs { path, replace, tag } => Some(host.save(Some(path), replace, tag)),
            Command::RestoreRecovery { tag } => match host.doc.restore_recovery() {
                Ok(()) => {
                    *shared.context.lock().unwrap_or_else(PoisonError::into_inner) = (host.doc.pens.clone(), host.doc.unreadable.clone());
                    *shared.hold.lock().unwrap_or_else(PoisonError::into_inner) = Hold::default();
                    host.rewrite = None;
                    let event = host.changed("recovered", None, Value::Null, tag, false, None);
                    post(&shared, host.doc.rev(), host.doc.state().clone(), false);
                    Some(event)
                }
                Err(error) => Some(Event::Failed { error, tag }),
            },
            Command::DiscardRecovery { tag } => match host.doc.discard_recovery() {
                Ok(()) => Some(host.file_event("recovery discarded", json!({}), tag)),
                Err(error) => Some(Event::Failed { error, tag }),
            },
            Command::Refresh { layers, tag } => {
                {
                    let mut hold = shared.hold.lock().unwrap_or_else(PoisonError::into_inner);
                    match &layers {
                        Some(ids) => hold.held.retain(|id| !ids.contains(id)),
                        None => hold.held.clear(),
                    }
                }
                post(&shared, host.doc.rev(), host.doc.state().clone(), false);
                let left: Vec<String> = shared.hold.lock().unwrap_or_else(PoisonError::into_inner).held.iter().cloned().collect();
                Some(host.file_event("held", json!({"rev": host.doc.rev(), "layers": left}), tag))
            }
            Command::Checkpoint { reply } => {
                let r = host.checkpoint();
                next_point = Instant::now() + every;
                match reply {
                    Some(reply) => {
                        let _ = reply.send(r);
                        None
                    }
                    None => r.err().map(|error| Event::Failed { error: format!("recovery point: {error}"), tag: 0 }),
                }
            }
            Command::Then { reply, .. } => {
                let _ = reply.send(Err("a Then inside a Then".into()));
                None
            }
            Command::Landed { rev } => host.landed(rev),
            Command::History { serial, result } => {
                if serial != host.serial {
                    None
                } else {
                    match result {
                        Ok(states) => {
                            let n = states.len();
                            host.doc.prepend_history(states);
                            Some(host.file_event("history", json!({"entries": n, "can_undo": host.doc.can_undo()}), 0))
                        }
                        Err(error) => Some(Event::Failed { error: format!("stored history: {error}"), tag: 0 }),
                    }
                }
            }
        };
        if let Some(reply) = then {
            let answer = match &event {
                Some(Event::Failed { error, .. }) => Err(error.clone()),
                Some(e) => {
                    let mut d = describe(e);
                    d["file"] = file_info(&host.doc);
                    Ok(d)
                }
                None => Ok(json!({"rev": host.doc.rev(), "file": file_info(&host.doc)})),
            };
            let _ = reply.send(answer);
        }
        if let Some(event) = event {
            if !host.send(event) {
                return;
            }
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

/// D6 (a) on one resolved drawing: held layers keep their saved geometry (a drag's own layer
/// excepted).
/// An operation that changes the engine's process-wide asset store (`asset_ops::touches_store`) waits, as an upload
/// does, for a running resolve to finish (risk H4).
fn wait_idle_for(shared: &Shared, op: &Value) {
    if crate::ops::asset_ops::touches_store(op) {
        let mut job = shared.job.lock().unwrap_or_else(PoisonError::into_inner);
        while job.busy {
            job = shared.ready.wait(job).unwrap_or_else(PoisonError::into_inner);
        }
    }
}

fn apply_hold(hold: &Hold, drawing: Drawing, unheld: Option<&str>) -> Drawing {
    if hold.held.is_empty() {
        return drawing;
    }
    Drawing {
        layers: drawing
            .layers
            .into_iter()
            .map(|(id, paths)| match hold.saved.get(&id) {
                Some(saved) if hold.held.contains(&id) && unheld != Some(id.as_str()) => (id, saved.clone()),
                _ => (id, paths),
            })
            .collect(),
    }
}

/// The drawing with the `waits` layers' geometry taken from the last published drawing (a
/// layer with a Python effect that cannot run now: DOCUMENT.md F4).
fn keep_last(shared: &Shared, drawing: Drawing, waits: &[String]) -> Drawing {
    let p = shared.published.lock().unwrap_or_else(PoisonError::into_inner);
    let Some((_, _, last)) = p.drawing.as_ref() else { return drawing };
    Drawing {
        layers: drawing
            .layers
            .into_iter()
            .map(|(id, paths)| match last.layers.iter().find(|(l, _)| *l == id) {
                Some((_, kept)) if waits.contains(&id) => (id, kept.clone()),
                _ => (id, paths),
            })
            .collect(),
    }
}

fn resolver_loop(shared: Arc<Shared>, report: Sender<Event>, wake: Arc<dyn Fn() + Send + Sync>) {
    let mut resolver = match Resolver::new(ResolveOptions { cancel: Some(shared.cancel.clone()), ..ResolveOptions::fast() }) {
        Ok(r) => r,
        Err(error) => {
            let _ = report.send(Event::Failed { error, tag: 0 });
            return;
        }
    };
    loop {
        let (next, exact) = {
            let mut job = shared.job.lock().unwrap_or_else(PoisonError::into_inner);
            job.busy = false;
            job.exact_running = None;
            shared.ready.notify_all();
            let picked = loop {
                if let Some(next) = job.next.take() {
                    if !next.preview && !next.exact_first {
                        job.exact_due = Some((next.rev, next.state.clone()));
                    }
                    let exact = next.exact_first;
                    break (next, exact);
                }
                if let Some(posted) = job.posted {
                    let idle = posted.elapsed();
                    if let Some((rev, state)) = job.exact_due.clone() {
                        if idle >= EXACT_AFTER {
                            job.exact_due = None;
                            break (Next { rev, state, preview: false, exact_first: true, unheld: None }, true);
                        }
                        let (j, _) = shared.ready.wait_timeout(job, EXACT_AFTER - idle).unwrap_or_else(PoisonError::into_inner);
                        job = j;
                        continue;
                    }
                }
                job = shared.ready.wait(job).unwrap_or_else(PoisonError::into_inner);
            };
            // under the same lock a post takes: a post from here on sees this pass running
            job.busy = true;
            job.exact_running = picked.1.then_some(picked.0.rev);
            shared.cancel.set(false);
            picked
        };
        let Next { rev, state, preview, unheld, .. } = next;
        resolver.opts.exactness = if exact { Exactness::Exact } else { Exactness::Fast };
        let (pens, unreadable) = shared.context.lock().unwrap_or_else(PoisonError::into_inner).clone();
        let start = Instant::now();
        let at = |shared: &Shared| crate::timeline::effective(&state, *shared.master_t.lock().unwrap_or_else(PoisonError::into_inner));
        let t = at(&shared);
        let slow = if exact { *shared.slow_exact.lock().unwrap_or_else(PoisonError::into_inner) } else { None };
        if let Some(d) = slow {
            let until = Instant::now() + d;
            while Instant::now() < until && !shared.cancel.is_set() {
                std::thread::sleep(Duration::from_millis(2));
            }
        }
        let result = if exact && shared.cancel.is_set() { Err(CANCELLED.to_string()) }
                     else { resolve(&state, &pens, &unreadable, &mut resolver, t) };
        // Cancelled (a newer revision was posted meanwhile): nothing to show; the newer state's
        // own passes follow, its Exact one once edits stop.
        if matches!(&result, Err(e) if e == CANCELLED) {
            continue;
        }
        // A newer state was posted meanwhile, or the timeline moved: this drawing is stale, nobody sees it.
        if shared.wanted.load(Ordering::SeqCst) != rev || at(&shared) != t {
            continue;
        }
        let mut events = Vec::new();
        let mut checked = None;
        match result {
            Ok(Ok(drawing)) => {
                // Layers whose Python effect waits (no worker, no memo hit) keep their last drawing.
                let waits = crate::resolve::waiting();
                let drawing = if waits.is_empty() { drawing } else { keep_last(&shared, drawing, &waits) };
                if !waits.is_empty() && !preview {
                    events.push(Event::File { what: "waits", info: json!({"rev": rev, "layers": waits}), tag: 0 });
                }
                let mut hold = shared.hold.lock().unwrap_or_else(PoisonError::into_inner);
                let mut silent = false;
                if !preview && exact && t.is_none() && hold.checking == Some(rev) {
                    // The opened package's saved drawing against today's exact one (D6 (a)).
                    hold.checking = None;
                    checked = Some(rev);
                    let differ: BTreeSet<String> = drawing
                        .layers
                        .iter()
                        .filter(|(id, paths)| hold.saved.get(id).is_some_and(|s| **s != **paths))
                        .map(|(id, _)| id.clone())
                        .collect();
                    hold.held = differ;
                    let same_layers = drawing.layers.len() == hold.saved.len() && drawing.layers.iter().all(|(id, _)| hold.saved.contains_key(id));
                    silent = same_layers;
                    if !hold.held.is_empty() {
                        events.push(Event::File {
                            what: "held",
                            info: json!({"rev": rev, "layers": hold.held.iter().collect::<Vec<_>>()}),
                            tag: 0,
                        });
                    }
                }
                let drawing = apply_hold(&hold, drawing, unheld.as_deref());
                let held: Vec<String> = hold.held.iter().cloned().collect();
                drop(hold);
                if !preview {
                    let mut p = shared.published.lock().unwrap_or_else(PoisonError::into_inner);
                    p.drawing = Some((rev, exact, drawing.clone()));
                    p.drawn = Some(state.clone());
                    p.drawn_t = t;
                    if exact {
                        p.exact = Some((rev, drawing.clone(), state.clone()));
                        p.exact_t = t;
                    }
                    p.unsupported = None;
                    p.undrawn = None;
                    p.held = held;
                }
                if !silent {
                    events.insert(0, Event::Resolved { rev, drawing, exact, preview, seconds: start.elapsed().as_secs_f64() });
                }
                if exact && !preview {
                    let _ = shared.to_host.lock().unwrap_or_else(PoisonError::into_inner).send(Command::Landed { rev });
                }
            }
            Ok(Err(what)) => {
                if !preview {
                    let mut p = shared.published.lock().unwrap_or_else(PoisonError::into_inner);
                    p.unsupported = Some((rev, what.clone()));
                    p.undrawn = Some(Undrawn { rev, t, unsupported: what.clone(), error: None });
                }
                events.push(Event::Unsupported { rev, what });
            }
            Err(error) => {
                let error = format!("resolve: {error}");
                if !preview {
                    let undrawn = Undrawn { rev, t, unsupported: Vec::new(), error: Some(error.clone()) };
                    shared.published.lock().unwrap_or_else(PoisonError::into_inner).undrawn = Some(undrawn);
                }
                events.push(Event::Failed { error, tag: 0 });
            }
        }
        // A check that ended without a drawing (unsupported, failed) has ended all the same.
        if checked.is_none() && exact && !preview && t.is_none() {
            let mut hold = shared.hold.lock().unwrap_or_else(PoisonError::into_inner);
            if hold.checking == Some(rev) {
                hold.checking = None;
                checked = Some(rev);
            }
        }
        for event in events {
            if report.send(event).is_err() {
                return;
            }
        }
        // The open's check has landed, and its events are out: readers that wait on it see them first.
        if let Some(rev) = checked {
            let mut p = shared.published.lock().unwrap_or_else(PoisonError::into_inner);
            if p.checking == Some(rev) {
                p.checking = None;
            }
        }
        wake();
    }
}

/// A short JSON summary of an event, for logs and the control channel.
pub fn describe(e: &Event) -> Value {
    match e {
        Event::Changed { rev, what, dirty, can_undo, can_redo, .. } => {
            json!({"event": "changed", "rev": rev, "what": what, "dirty": dirty, "can_undo": can_undo, "can_redo": can_redo})
        }
        Event::Resolved { rev, exact, preview, seconds, drawing } => {
            json!({"event": "resolved", "rev": rev, "exact": exact, "preview": preview, "ms": seconds * 1000.0, "layers": drawing.layers.len()})
        }
        Event::Unsupported { rev, what } => json!({"event": "unsupported", "rev": rev, "what": what}),
        Event::Uploaded { name, .. } => json!({"event": "uploaded", "name": name}),
        Event::Failed { error, .. } => json!({"event": "failed", "error": error}),
        Event::File { what, info, .. } => json!({"event": "file", "what": what, "info": info}),
    }
}

#[cfg(test)]
mod cancel_tests {
    use super::*;

    fn doc() -> Document {
        let pen = |id: &str| json!({ "id": id, "name": id, "color": "#000000", "line_diameter_mm": 0.5 });
        let state = State::from_python_json(&json!({ "name": "t", "layers": [{ "id": "L0", "name": "a", "source": { "type": "svg" } }] })).unwrap();
        let mut doc = Document::new(state);
        doc.pens = vec![crate::model::complete_pen(&pen("red")).unwrap(), crate::model::complete_pen(&pen("blue")).unwrap()];
        doc
    }

    /// An edit while an Exact pass runs cancels it: the edit's preview does not wait for it,
    /// the old revision's exact drawing never lands, and the new revision's does, once edits
    /// stop, as the drawing a plot takes (`exact_current`).
    #[test]
    fn an_edit_cancels_the_running_exact_pass_and_the_new_exact_still_lands() {
        let mut handle = Handle::start(doc(), || {});
        let slow = Duration::from_millis(3000);
        *handle.shared.slow_exact.lock().unwrap() = Some(slow);
        handle.apply(json!({ "op": "assign_pen", "ids": ["L0"], "pen_id": "red" }));
        // wait until the Exact pass of that revision runs
        let deadline = Instant::now() + Duration::from_secs(20);
        let first = loop {
            assert!(Instant::now() < deadline, "no exact pass started");
            if let Some(r) = handle.shared.job.lock().unwrap().exact_running {
                break r;
            }
            std::thread::sleep(Duration::from_millis(5));
        };
        let posted = Instant::now();
        handle.apply(json!({ "op": "assign_pen", "ids": ["L0"], "pen_id": "blue" }));
        let mut fast_after = None;
        let mut exact_revs = Vec::new();
        let deadline = Instant::now() + Duration::from_secs(30);
        while Instant::now() < deadline && exact_revs.iter().all(|&r| r == first) {
            for e in handle.poll() {
                if let Event::Resolved { rev, exact, preview: false, .. } = e {
                    if exact {
                        exact_revs.push(rev);
                    } else if rev != first && fast_after.is_none() {
                        fast_after = Some(posted.elapsed());
                    }
                }
            }
            std::thread::sleep(Duration::from_millis(5));
        }
        let fast_after = fast_after.expect("the new revision's preview");
        assert!(fast_after < slow / 2, "the preview waited for the old exact pass: {fast_after:?}");
        assert!(!exact_revs.contains(&first), "the cancelled revision's exact drawing landed");
        let p = handle.published();
        assert_eq!(exact_revs.last().copied(), Some(p.rev), "the newest revision's exact drawing");
        assert!(p.exact_current().is_some());
    }

    /// A position whose resolve comes back unsupported ends the wait for it: `drawn_t` does not move, `undrawn`
    /// says why, at the position set, and not at another one.
    #[test]
    fn an_unsupported_position_is_undrawn_not_pending() {
        let key = |id: &str| json!({ "id": id, "name": id, "visible": false,
                                     "source": { "type": "generator", "generator": "no_such_generator", "params": {} } });
        let state = State::from_python_json(&json!({ "name": "t", "layers": [
            { "id": "T", "name": "tw", "source": { "type": "tween", "params": { "a": "A", "b": "B", "follow_master": true } } },
            key("A"), key("B"),
        ] })).unwrap();
        let mut handle = Handle::start(Document::new(state), || {});
        let remote = handle.remote();
        remote.set_master_t(Some(0.5));
        let deadline = Instant::now() + Duration::from_secs(20);
        let undrawn = loop {
            assert!(Instant::now() < deadline, "the position never ended");
            let _ = handle.poll();
            if let Some(u) = remote.undrawn() {
                break u;
            }
            std::thread::sleep(Duration::from_millis(5));
        };
        assert_eq!(undrawn.t, Some(0.5));
        assert!(!undrawn.unsupported.is_empty(), "{undrawn:?}");
        assert_eq!(remote.master_t(), (Some(0.5), None));
        remote.set_master_t(Some(0.25));
        std::thread::sleep(Duration::from_millis(1));
        let at_new = remote.undrawn();
        assert!(at_new.is_none() || at_new.as_ref().is_some_and(|u| u.t == Some(0.25)), "{at_new:?}");
    }
}
