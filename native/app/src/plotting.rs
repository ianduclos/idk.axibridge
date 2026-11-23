//! Plot (document mode, native/DOCUMENT.md stage 5): one plain dialog that hands the drawing the canvas shows to
//! the Python engine and runs it there, through the one plotting path the web app's ▶ Plot uses
//! (`POST /api/plan/document`, `POST /api/plot/document`; wire format in
//! `docs/reviews/plot-handoff-2026-11-22.md`, the request built by `axibridge_document::plot`).
//!
//! A first plain form for Ian to judge, not the plot workspace: the machine's state (backend, connected, job), the
//! estimate and its warnings, the pass list (one per pen, in pass order), Start, and while a job runs its progress
//! from the engine's event stream with Pause, Resume and Stop. A drawing with several pens runs as the guided queue:
//! pass 1, wait for the machine to go idle, ask for the pen swap, and the next pass only on another click.
//!
//! Motion starts in one place only: [`PlotDialog::start`], called from a click on the Start button inside the
//! dialog (or Enter on that button while it holds the focus, the button's own activation). Opening the dialog,
//! estimating, a key elsewhere and the control channel never start one. Before a pass is sent the document's
//! revision is compared with the one estimated: a drawing that changed since is estimated again and not sent. A
//! stopped or failed pass ends the queue; "Estimate again" starts it over from pass 1. The dialog does not close
//! while a job runs, so Stop stays on screen.
//!
//! The engine is the one the app attaches to or starts (`engine::start` on the app's port), never chosen here.
//! Every request runs on a thread of its own; the UI thread only reads what they report.

use crate::Scene;
use axibridge_document::host::Remote;
use craft::ui::buttons::Button;
use craft::ui::contract::{Bind, Props as _, Show as _, ShowContainer as _};
use craft::ui::runtime::focus::Initial;
use craft::ui::dialog::Dialog;
use craft::ui::display::{Shade, Text};
use craft::ui::sections::{DialogRole, FooterButton};
use egui::Ui;
use serde_json::{Value, json};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::mpsc::{Receiver, Sender, channel};
use std::sync::Arc;
use std::time::{Duration, Instant};

/// How long the estimate waits for the exact drawing of the open document.
const EXACT_WAIT: Duration = Duration::from_secs(120);

/// How often the machine's status is read while a pass this dialog sent is plotting: the queue does not depend on
/// seeing the pass's end on the event stream.
const POLL_EVERY: Duration = Duration::from_secs(3);

/// Idle reports in a row (a status read after a reconnect, or the timer's) that settle a pass whose end event was
/// never seen. Two, so an end event still on its way over the stream wins over the poll.
const IDLE_READS: u32 = 2;

/// One pass of the guided queue: the pen it draws with and the request that plots it.
#[derive(Clone)]
pub struct Pass {
    pub pen_id: String,
    pub name: String,
    pub color: String,
    pub target: String,
    /// The `POST /api/plot/document` body for this pass, built at estimate time from the exact drawing.
    body: Value,
    /// This pass's own estimate.
    pub job: Summary,
    /// The pen's barrel diameter (mm), as the engine will plot it (its library over the document's `pens_used`).
    pub barrel: Option<f64>,
    /// The nib offset the holder calibration gives that barrel (`pens::nib_offset`); the pass is moved by its
    /// negative. None when calibration is off or the pass has no pen.
    pub offset: Option<(f64, f64)>,
}

/// What the dialog plots when it is not the canvas's drawing: a sheet or a tray sheet the Sheets workspace shows
/// (`sheets.rs`). `label` says which, `request(target)` builds the handover body for it with the revision it was made
/// from, and `precompensated` marks geometry that already carries pen registration (the web app's tray captures).
#[derive(Clone)]
pub struct Shown {
    pub label: String,
    pub precompensated: bool,
    pub request: Arc<dyn Fn(&str) -> Result<(u64, Value), String> + Send + Sync>,
}

/// What an estimate says, without its move list.
#[derive(Clone, Default)]
pub struct Summary {
    pub total: f64,
    pub pen_down: f64,
    pub travel: f64,
    pub drawn_mm: f64,
    pub lifts: u64,
}

impl Summary {
    fn of(job: &Value) -> Summary {
        let f = |k: &str| job.get(k).and_then(Value::as_f64).unwrap_or(0.0);
        Summary { total: f("total_duration"), pen_down: f("pen_down_duration"), travel: f("travel_duration"), drawn_mm: f("pen_down_distance"), lifts: job.get("pen_lifts").and_then(Value::as_u64).unwrap_or(0) }
    }
}

/// The estimate of the whole drawing and its passes, for one revision of the document.
#[derive(Clone)]
pub struct Plan {
    pub rev: u64,
    pub all: Summary,
    pub warnings: Vec<String>,
    pub note: String,
    pub plotted: Value,
    pub passes: Vec<Pass>,
    /// The engine's holder calibration `(dx, dy)` per mm of barrel (zero: pen registration off); None when its
    /// settings could not be read.
    pub calibration: Option<(f64, f64)>,
}

/// What the dialog's threads report.
enum Msg {
    /// The engine's URL, and whether this window started it.
    Engine(Result<(String, bool), String>),
    /// The machine's state (`manager.status()`), from an SSE `status` event.
    Machine(Value),
    /// The machine's state read from `/api/state`: after each (re)connect of the event stream, and on the slow
    /// timer while a pass runs. Fresher than anything before it.
    Polled(Value),
    /// What the estimate is doing now.
    Note(String),
    Planned(Result<Plan, String>),
    /// An SSE `job` event.
    Job(Value),
    /// The answer to `POST /api/plot/document` for pass `pass`.
    Posted { pass: usize, result: Result<Value, String> },
    /// The answer to Pause, Resume or Stop.
    Control { what: &'static str, result: Result<Value, String> },
}

/// Where the queue stands.
#[derive(Clone, Debug, PartialEq)]
pub enum Queue {
    /// Waiting for the estimate.
    Estimating,
    /// Ready to start pass `0` (index), the first or the next after a pen swap.
    Ready(usize),
    /// Pass `0` was sent and has not finished.
    Running(usize),
    /// Every pass finished.
    Done,
    /// The queue ended early: a pass stopped or failed, or the estimate failed.
    Halted(String),
}

/// The Plot dialog while it is open.
pub struct PlotDialog {
    open: bool,
    messages: Receiver<Msg>,
    send: Sender<Msg>,
    /// Set when the dialog goes: its threads stop.
    gone: Arc<AtomicBool>,
    wake: Arc<dyn Fn() + Send + Sync>,
    remote: Remote,
    port: u16,
    /// A sheet or tray sheet to plot instead of the canvas's drawing.
    shown: Option<Shown>,
    pub base: Option<String>,
    pub started_engine: bool,
    pub machine: Option<Value>,
    pub plan: Option<Plan>,
    pub queue: Queue,
    note: String,
    /// What the engine and the machine said, newest last: refusals as they come, job messages.
    pub log: Vec<String>,
    /// The job of the pass running now: the last progress event, and whether its end (finished, stopped,
    /// error) has been seen, and how.
    progress: Option<Value>,
    ended: Option<String>,
    /// The pass's POST has been answered (accepted).
    accepted: bool,
    /// An idle machine was reported after the pass's end.
    idle_after_end: bool,
    /// Idle status reads in a row while the pass's end was not seen (`IDLE_READS` settle it).
    idle_reads: u32,
    /// Stop was clicked in this dialog during the pass running.
    stop_sent: bool,
    /// Whether the slow status poll runs: a pass this dialog sent is plotting.
    polling: Arc<AtomicBool>,
    poll_every: Duration,
}

fn http_error(url: &str, error: ureq::Error) -> String {
    match error {
        ureq::Error::Status(code, response) => {
            let body = response.into_string().unwrap_or_default();
            let detail = serde_json::from_str::<Value>(&body).ok().and_then(|v| v.get("detail").cloned());
            match detail {
                Some(Value::String(text)) => text,
                // FastAPI's validation list (422)
                Some(other) => format!("{code}: {other}"),
                None => format!("{url}: status {code}"),
            }
        }
        other => format!("{url}: {other}"),
    }
}

fn agent(timeout: Duration) -> ureq::Agent {
    ureq::AgentBuilder::new().timeout_connect(Duration::from_secs(5)).timeout(timeout).build()
}

fn get(url: &str) -> Result<Value, String> {
    match agent(Duration::from_secs(30)).get(url).call() {
        Ok(r) => serde_json::from_reader(std::io::BufReader::new(r.into_reader())).map_err(|e| format!("{url}: {e}")),
        Err(e) => Err(http_error(url, e)),
    }
}

fn post(url: &str, body: &Value, timeout: Duration) -> Result<Value, String> {
    match agent(timeout).post(url).set("X-Axb-Client", crate::server::client()).send_json(body) {
        Ok(r) => serde_json::from_reader(std::io::BufReader::new(r.into_reader())).map_err(|e| format!("{url}: {e}")),
        Err(e) => Err(http_error(url, e)),
    }
}

/// The exact drawing of the document's newest revision, waited for (`timeout`): its revision and the request body
/// for `target`. Never the fast drawing.
pub fn exact_request(remote: &Remote, target: &str, timeout: Duration, gone: Option<&AtomicBool>) -> Result<(u64, Value), String> {
    let deadline = Instant::now() + timeout;
    loop {
        let p = remote.published();
        if let Some(drawing) = p.exact_current() {
            return Ok((p.rev, axibridge_document::plot::request(&p.state, drawing, target)));
        }
        if let Some((rev, what)) = &p.unsupported
            && *rev == p.rev
        {
            return Err(format!("the drawing cannot be resolved here ({}): nothing to plot", what.join(", ")));
        }
        if gone.is_some_and(|g| g.load(Ordering::SeqCst)) {
            return Err("closed".into());
        }
        if Instant::now() >= deadline {
            return Err(format!("the exact drawing was not ready within {} s", timeout.as_secs()));
        }
        std::thread::sleep(Duration::from_millis(100));
    }
}

/// `POST /api/plan/document` with `body`, the engine's answer without the planned move list (read-only).
pub fn plan_request(base: &str, body: &Value) -> Result<Value, String> {
    let mut answer = post(&format!("{base}/api/plan/document"), body, Duration::from_secs(300))?;
    if let Some(job) = answer.get_mut("job").and_then(Value::as_object_mut) {
        job.remove("moves");
    }
    Ok(answer)
}

/// `POST /api/plan/document` for the document's exact drawing: the whole drawing, then each of its passes. Read-only
/// on the engine (no machine, no session).
pub fn estimate(base: &str, remote: &Remote, shown: Option<&Shown>, gone: Option<&AtomicBool>, note: &dyn Fn(String)) -> Result<Plan, String> {
    note("waiting for the exact drawing…".into());
    let (rev, body) = match shown {
        Some(s) => (s.request)("all")?,
        None => exact_request(remote, "all", EXACT_WAIT, gone)?,
    };
    note("estimating…".into());
    let url = format!("{base}/api/plan/document");
    let answer = post(&url, &body, Duration::from_secs(300))?;
    // Pen registration: the engine's holder calibration and its pens (its library wins over the document's).
    let calibration = get(&format!("{base}/api/settings")).ok().map(|s| crate::pens::calibration(&s));
    if shown.is_some_and(|s| s.precompensated) && calibration.is_none_or(|(dx, dy)| dx != 0.0 || dy != 0.0) {
        return Err("this tray sheet was captured by the web app with pen registration already in it; with holder calibration on (or unknown) it would shift twice. Re-bake it in Sheets, or plot it from the web app".into());
    }
    let mut pens: std::collections::HashMap<String, Value> =
        body["pens_used"].as_object().map(|m| m.iter().map(|(k, v)| (k.clone(), v.clone())).collect()).unwrap_or_default();
    for p in get(&format!("{base}/api/pens")).ok().and_then(|v| v.as_array().cloned()).unwrap_or_default() {
        if let Some(id) = p.get("id").and_then(Value::as_str) {
            pens.insert(id.to_owned(), p.clone());
        }
    }
    let warnings: Vec<String> = answer.get("warnings").and_then(Value::as_array).into_iter().flatten().filter_map(|w| w.as_str().map(str::to_owned)).collect();
    let mut passes = Vec::new();
    for p in answer.get("passes").and_then(Value::as_array).into_iter().flatten() {
        let target = p.get("target").and_then(Value::as_str).unwrap_or("all").to_owned();
        let mut pass_body = body.clone();
        pass_body["target"] = json!(target);
        // The whole drawing's warnings already cover every point of every pass.
        let pass_answer = post(&url, &pass_body, Duration::from_secs(300))?;
        let pen_id = p.get("pen_id").and_then(Value::as_str).unwrap_or("").to_owned();
        let (barrel, offset) = crate::pens::pass_registration(calibration, pens.get(&pen_id));
        passes.push(Pass {
            barrel,
            offset,
            pen_id,
            name: p.get("name").and_then(Value::as_str).unwrap_or("").to_owned(),
            color: p.get("color").and_then(Value::as_str).unwrap_or("").to_owned(),
            target,
            body: pass_body,
            job: Summary::of(&pass_answer["job"]),
        });
    }
    Ok(Plan {
        rev,
        all: Summary::of(&answer["job"]),
        warnings,
        note: answer.get("estimator_note").and_then(Value::as_str).unwrap_or("").to_owned(),
        plotted: answer.get("plotted").cloned().unwrap_or(Value::Null),
        passes,
        calibration,
    })
}

/// Follows the engine's event stream until `gone`: `job` and `status` events, and on each (re)connect the machine's
/// state from `/api/state`. The stream's heartbeat comes every 15 s, so a 20 s silence means it dropped.
fn follow(base: String, send: Sender<Msg>, gone: Arc<AtomicBool>, wake: Arc<dyn Fn() + Send + Sync>) {
    use std::io::BufRead as _;
    let _ = std::thread::Builder::new().name("plot-events".into()).spawn(move || {
        let stream = ureq::AgentBuilder::new().timeout_connect(Duration::from_secs(5)).timeout_read(Duration::from_secs(20)).build();
        while !gone.load(Ordering::SeqCst) {
            if let Ok(response) = stream.get(&format!("{base}/api/events")).call() {
                if let Ok(state) = get(&format!("{base}/api/state")) {
                    let _ = send.send(Msg::Polled(state["machine"].clone()));
                    wake();
                }
                for line in std::io::BufReader::new(response.into_reader()).lines() {
                    if gone.load(Ordering::SeqCst) {
                        return;
                    }
                    let Ok(line) = line else { break };
                    let Some(event) = line.strip_prefix("data: ").and_then(|data| serde_json::from_str::<Value>(data).ok()) else { continue };
                    let msg = match event["type"].as_str() {
                        Some("job") => Msg::Job(event),
                        Some("status") => Msg::Machine(event),
                        _ => continue,
                    };
                    if send.send(msg).is_err() {
                        return;
                    }
                    wake();
                }
            }
            if gone.load(Ordering::SeqCst) {
                return;
            }
            std::thread::sleep(Duration::from_millis(500));
        }
    });
}

/// Reads the machine's status every `every` while `polling` holds, until `gone`: the queue settles a pass from it
/// when the pass's end never came over the event stream. Read-only (`GET /api/state`).
fn poll(base: String, send: Sender<Msg>, gone: Arc<AtomicBool>, polling: Arc<AtomicBool>, every: Duration, wake: Arc<dyn Fn() + Send + Sync>) {
    let _ = std::thread::Builder::new().name("plot-poll".into()).spawn(move || {
        while !gone.load(Ordering::SeqCst) {
            std::thread::sleep(every);
            if gone.load(Ordering::SeqCst) {
                return;
            }
            if !polling.load(Ordering::SeqCst) {
                continue;
            }
            if let Ok(state) = get(&format!("{base}/api/state")) {
                if send.send(Msg::Polled(state["machine"].clone())).is_err() {
                    return;
                }
                wake();
            }
        }
    });
}

impl PlotDialog {
    /// Opens the dialog: finds or starts the engine on `port`, follows its events and estimates the document's exact
    /// drawing. Sends nothing that moves the machine.
    pub fn open(remote: Remote, port: u16, wake: Arc<dyn Fn() + Send + Sync>) -> PlotDialog {
        let dialog = PlotDialog::new(remote, port, wake);
        let (send, wake) = (dialog.send.clone(), dialog.wake.clone());
        let _ = std::thread::Builder::new().name("plot-engine".into()).spawn(move || {
            let owned_before = crate::engine::owns();
            let found = crate::engine::start(port).map(|base| (base, !owned_before && crate::engine::owns()));
            let _ = send.send(Msg::Engine(found));
            wake();
        });
        dialog
    }

    /// The dialog with no thread started yet.
    fn new(remote: Remote, port: u16, wake: Arc<dyn Fn() + Send + Sync>) -> PlotDialog {
        let (send, messages) = channel();
        PlotDialog {
            open: true,
            messages,
            send,
            gone: Arc::new(AtomicBool::new(false)),
            wake,
            remote,
            port,
            shown: None,
            base: None,
            started_engine: false,
            machine: None,
            plan: None,
            queue: Queue::Estimating,
            note: "finding the engine…".into(),
            log: Vec::new(),
            progress: None,
            ended: None,
            accepted: false,
            idle_after_end: false,
            idle_reads: 0,
            stop_sent: false,
            polling: Arc::new(AtomicBool::new(false)),
            poll_every: POLL_EVERY,
        }
    }

    /// Follows the engine at `base`: its event stream and the slow status poll.
    fn watch(&self, base: String) {
        follow(base.clone(), self.send.clone(), self.gone.clone(), self.wake.clone());
        poll(base, self.send.clone(), self.gone.clone(), self.polling.clone(), self.poll_every, self.wake.clone());
    }

    fn estimate_again(&mut self) {
        let Some(base) = self.base.clone() else { return };
        self.queue = Queue::Estimating;
        self.plan = None;
        self.progress = None;
        let (send, wake, remote, gone, shown) = (self.send.clone(), self.wake.clone(), self.remote.clone(), self.gone.clone(), self.shown.clone());
        let _ = std::thread::Builder::new().name("plot-estimate".into()).spawn(move || {
            let tell = |text: String| {
                let _ = send.send(Msg::Note(text));
                wake();
            };
            let plan = estimate(&base, &remote, shown.as_ref(), Some(&gone), &tell);
            let _ = send.send(Msg::Planned(plan));
            wake();
        });
    }

    fn job_state(&self) -> &str {
        self.machine.as_ref().and_then(|m| m.get("job_state")).and_then(Value::as_str).unwrap_or("unknown")
    }

    /// A job is running on the machine (this dialog's or anyone's), or a pass was just sent.
    pub fn busy(&self) -> bool {
        matches!(self.queue, Queue::Running(_)) || !matches!(self.job_state(), "idle" | "unknown")
    }

    fn say(&mut self, line: impl Into<String>) {
        self.log.push(line.into());
        if self.log.len() > 50 {
            self.log.remove(0);
        }
    }

    /// Takes what the threads reported.
    pub fn receive(&mut self) {
        while let Ok(msg) = self.messages.try_recv() {
            match msg {
                Msg::Engine(Ok((base, started))) => {
                    self.started_engine = started;
                    self.base = Some(base.clone());
                    self.watch(base);
                    self.estimate_again();
                }
                Msg::Engine(Err(error)) => {
                    self.note = String::new();
                    self.queue = Queue::Halted(format!("no engine: {error}"));
                }
                Msg::Machine(status) => {
                    let mut status = status;
                    if let Some(o) = status.as_object_mut() {
                        o.remove("type");
                    }
                    let idle = status.get("job_state").and_then(Value::as_str) == Some("idle");
                    if idle && self.ended.is_some() {
                        self.idle_after_end = true;
                    }
                    self.machine = Some(status);
                }
                Msg::Polled(status) => {
                    let idle = status.get("job_state").and_then(Value::as_str) == Some("idle");
                    self.machine = Some(status);
                    if matches!(self.queue, Queue::Running(_)) && self.accepted {
                        if self.ended.is_some() {
                            self.idle_after_end |= idle;
                        } else if idle {
                            self.idle_reads += 1;
                            if self.idle_reads >= IDLE_READS {
                                // The pass's end never came over the stream: the engine says the machine is idle.
                                self.ended = Some("missed".into());
                                self.idle_after_end = true;
                            }
                        } else {
                            self.idle_reads = 0;
                        }
                    }
                }
                Msg::Note(text) => self.note = text,
                Msg::Planned(Ok(plan)) => {
                    self.note = String::new();
                    self.queue = if plan.passes.is_empty() { Queue::Halted("nothing to plot: no layer has geometry".into()) } else { Queue::Ready(0) };
                    self.plan = Some(plan);
                }
                Msg::Planned(Err(error)) => {
                    self.note = String::new();
                    if error != "closed" {
                        self.say(format!("Estimate refused: {error}"));
                        self.queue = Queue::Halted(error);
                    }
                }
                Msg::Job(event) => self.job(event),
                Msg::Posted { pass, result } => match result {
                    Ok(answer) => {
                        self.accepted = true;
                        // The reply's status is older than any event the stream already brought for this pass.
                        if self.ended.is_none() {
                            let mut status = answer.clone();
                            if let Some(o) = status.as_object_mut() {
                                for k in ["target", "plotted", "passes"] {
                                    o.remove(k);
                                }
                            }
                            self.machine = Some(status);
                        }
                        let plotted = &answer["plotted"];
                        self.say(format!("Pass {} sent: {} paths, {} points", pass + 1, plotted["paths"], plotted["points"]));
                    }
                    Err(error) => {
                        self.say(format!("Refused: {error}"));
                        // Nothing was sent to the machine: the same pass may be started again by another click.
                        if self.queue == Queue::Running(pass) {
                            self.queue = Queue::Ready(pass);
                        }
                        self.accepted = false;
                    }
                },
                Msg::Control { what, result } => match result {
                    Ok(status) => {
                        self.say(format!("{what}: done"));
                        self.machine = Some(status);
                    }
                    Err(error) => self.say(format!("{what} refused: {error}")),
                },
            }
        }
        self.settle_pass();
        self.polling.store(matches!(self.queue, Queue::Running(_)) && self.accepted, Ordering::SeqCst);
    }

    fn job(&mut self, event: Value) {
        let kind = event["kind"].as_str().unwrap_or("").to_owned();
        let ours = matches!(self.queue, Queue::Running(_));
        match kind.as_str() {
            "started" | "progress" | "position" if ours => {
                // A position event carries the progress and the time left; keep the fields the last one had.
                let mut merged = self.progress.take().unwrap_or_else(|| json!({}));
                if let (Some(into), Some(from)) = (merged.as_object_mut(), event.as_object()) {
                    for (k, v) in from {
                        into.insert(k.clone(), v.clone());
                    }
                }
                self.progress = Some(merged);
            }
            "finished" | "stopped" | "error" if ours => {
                if kind == "error" {
                    self.say(format!("Machine error: {}", event["message"].as_str().unwrap_or("?")));
                }
                self.ended = Some(kind);
            }
            "message" | "error" => self.say(format!("Machine: {}", event["message"].as_str().unwrap_or("?"))),
            _ => {}
        }
    }

    /// A pass is over once its POST was accepted, its end was seen on the stream and the machine reported idle
    /// after it: the next pass waits for a pen swap and a click; a stopped or failed one ends the queue.
    fn settle_pass(&mut self) {
        let Queue::Running(at) = self.queue else { return };
        if !(self.accepted && self.idle_after_end) {
            return;
        }
        let mut ended = self.ended.take().unwrap_or_default();
        self.accepted = false;
        self.idle_after_end = false;
        self.idle_reads = 0;
        if ended == "missed" {
            // How the pass ended is not known; the engine only says idle. Taken as done unless Stop was clicked
            // here, and in either case the next pass still waits for a click.
            self.say(format!("The end of pass {} was not seen on the event stream; the engine reports the machine idle. Check the paper.", at + 1));
            ended = if self.stop_sent { "stopped".into() } else { "finished".into() };
        }
        let count = self.plan.as_ref().map_or(0, |p| p.passes.len());
        self.queue = match ended.as_str() {
            "finished" if at + 1 < count => {
                self.say(format!("Pass {} finished.", at + 1));
                Queue::Ready(at + 1)
            }
            "finished" => {
                self.say(format!("Pass {} finished. All passes done.", at + 1));
                Queue::Done
            }
            "stopped" => Queue::Halted(format!("pass {} was stopped", at + 1)),
            other => Queue::Halted(format!("pass {} ended: {other}", at + 1)),
        };
    }

    /// Sends pass `at`. Only ever called from a click on Start (or Enter on that focused button).
    fn start(&mut self, at: usize) {
        let (Some(base), Some(plan)) = (self.base.clone(), self.plan.clone()) else { return };
        if self.queue != Queue::Ready(at) || self.busy() {
            return;
        }
        let Some(pass) = plan.passes.get(at) else { return };
        // The drawing must be the one estimated: an edit since (an agent's, say) is estimated again, not sent.
        if self.remote.published().rev != plan.rev {
            self.say("The drawing changed since the estimate: estimated again. Nothing was sent.");
            self.estimate_again();
            return;
        }
        self.queue = Queue::Running(at);
        self.progress = None;
        self.ended = None;
        self.accepted = false;
        self.idle_after_end = false;
        self.idle_reads = 0;
        self.stop_sent = false;
        let (send, wake, body) = (self.send.clone(), self.wake.clone(), pass.body.clone());
        let _ = std::thread::Builder::new().name("plot-start".into()).spawn(move || {
            let result = post(&format!("{base}/api/plot/document"), &body, Duration::from_secs(120));
            let _ = send.send(Msg::Posted { pass: at, result });
            wake();
        });
    }

    fn control(&self, what: &'static str, path: &'static str) {
        let Some(base) = self.base.clone() else { return };
        let (send, wake) = (self.send.clone(), self.wake.clone());
        let _ = std::thread::spawn(move || {
            let result = post(&format!("{base}{path}"), &json!({}), Duration::from_secs(30));
            let _ = send.send(Msg::Control { what, result });
            wake();
        });
    }

    /// What `ui.inspect`'s `plot` reports.
    pub fn report(&self) -> Value {
        json!({
            "shows": self.shown.as_ref().map_or_else(|| "the drawing".to_string(), |s| s.label.clone()),
            "engine": self.base, "started_engine": self.started_engine, "port": self.port, "machine": self.machine,
            "queue": format!("{:?}", self.queue), "note": self.note, "log": self.log,
            "plan": self.plan.as_ref().map(|p| json!({"rev": p.rev, "total": p.all.total, "warnings": p.warnings, "plotted": p.plotted,
                "passes": p.passes.iter().map(|x| json!({"pen_id": x.pen_id, "name": x.name, "color": x.color, "target": x.target, "total": x.job.total,
                    "barrel": x.barrel, "offset": x.offset.map(|(dx, dy)| [dx, dy])})).collect::<Vec<_>>(),
                "calibration": p.calibration.map(|(dx, dy)| json!({"dx_per_mm": dx, "dy_per_mm": dy, "on": dx != 0.0 || dy != 0.0}))})),
            "progress": self.progress,
        })
    }
}

impl Drop for PlotDialog {
    fn drop(&mut self) {
        self.gone.store(true, Ordering::SeqCst);
    }
}

fn duration(seconds: f64) -> String {
    let s = seconds.max(0.0).round() as u64;
    match (s / 3600, (s / 60) % 60, s % 60) {
        (0, 0, sec) => format!("{sec} s"),
        (0, m, sec) => format!("{m} min {sec} s"),
        (h, m, _) => format!("{h} h {m} min"),
    }
}

fn line(ui: &mut Ui, text: impl Into<String>) {
    Text::new(text.into()).show(ui);
}

fn muted(ui: &mut Ui, text: impl Into<String>) {
    Text::new(text.into()).shade(Shade::Muted).show(ui);
}

impl Scene {
    /// Plot…: opens the dialog (document mode). Starts nothing on the machine.
    pub fn open_plot(&mut self, ctx: &egui::Context) {
        if self.plot_dialog.is_some() {
            return;
        }
        let Some(remote) = self.worker.remote() else {
            self.status = "Plot… is for documents; in engine mode the web app plots".into();
            return;
        };
        let woken = ctx.clone();
        let wake: Arc<dyn Fn() + Send + Sync> = Arc::new(move || {
            woken.request_repaint();
            woken.send_viewport_cmd(egui::ViewportCommand::RequestPaintWhileHidden);
        });
        self.plot_dialog = Some(PlotDialog::open(remote, crate::engine::port(), wake));
        // Plot plots what the canvas shows: the Sheets workspace's sheet when it is open.
        if let (Some(d), Some(shown)) = (self.plot_dialog.as_mut(), self.plot_shows.take()) {
            d.shown = Some(shown);
        }
    }
}

/// Shows the Plot dialog while it is open.
pub fn show(ui: &mut Ui, scene: &mut Scene) {
    if std::mem::take(&mut scene.plot_wanted) {
        match scene.sheet_plot_source() {
            Some(Err(why)) => scene.status = why,
            shown => {
                scene.plot_shows = shown.and_then(Result::ok);
                scene.open_plot(ui.ctx());
                scene.plot_shows = None;
            }
        }
    }
    // The canvas's frame or position, when the drawing is what is plotted (timeline.rs).
    let canvas_label = crate::timeline::plot_label(ui.ctx(), scene);
    let Some(dialog) = scene.plot_dialog.as_mut() else { return };
    dialog.receive();
    let mut clicked: Option<&'static str> = None;
    let mut open = dialog.open;
    let shown = Dialog::new("Plot")
        .opened(Bind::bound(&mut open))
        .close_on_enter(false)
        .initial_focus(Initial::Keep)
        .buttons([FooterButton::new("Close", DialogRole::Cancel)])
        .show(ui, |ui, _| {
            let d = &*dialog;
            // What is plotted: the label is the contract.
            line(ui, format!("Plotting: {}", d.shown.as_ref().map_or(canvas_label.as_str(), |s| s.label.as_str())));
            // The machine.
            match (&d.base, &d.machine) {
                (None, _) => line(ui, "Engine: finding it…"),
                (Some(base), None) => line(ui, format!("Engine: {base}")),
                (Some(base), Some(m)) => {
                    let connected = if m["connected"].as_bool() == Some(true) { "connected" } else { "not connected" };
                    line(ui, format!("Machine: {} · {connected} · {}", m["backend"].as_str().unwrap_or("?"), m["job_state"].as_str().unwrap_or("?")));
                    let owner = if d.started_engine { "started by this window" } else { "attached" };
                    muted(ui, format!("Engine: {base} ({owner})"));
                    if m["connected"].as_bool() != Some(true) {
                        muted(ui, "Connect the machine in the web app's Machine panel; this window does not connect it.");
                    }
                }
            }
            ui.add_space(6.0);
            // The estimate.
            match &d.plan {
                None => line(ui, if d.note.is_empty() { "Estimate: none".to_owned() } else { format!("Estimate: {}", d.note) }),
                Some(plan) => {
                    let a = &plan.all;
                    line(ui, format!("Estimate: {} · drawing {} · travel {} · {:.0} mm drawn · {} pen lifts", duration(a.total), duration(a.pen_down), duration(a.travel), a.drawn_mm, a.lifts));
                    muted(ui, format!("{} layers, {} paths, {} points (document revision {})", plan.plotted["layers"], plan.plotted["paths"], plan.plotted["points"], plan.rev));
                    if !plan.note.is_empty() {
                        muted(ui, plan.note.clone());
                    }
                    for warning in &plan.warnings {
                        line(ui, format!("Warning: {warning}"));
                    }
                    ui.add_space(6.0);
                    line(ui, crate::pens::registration_line(plan.calibration));
                    line(ui, format!("Passes ({})", plan.passes.len()));
                    for (i, pass) in plan.passes.iter().enumerate() {
                        let mark = match d.queue {
                            Queue::Running(at) if at == i => " · plotting",
                            Queue::Ready(at) if at == i => " · next",
                            Queue::Ready(at) | Queue::Running(at) if at > i => " · done",
                            Queue::Done => " · done",
                            _ => "",
                        };
                        let pen = if pass.pen_id.is_empty() { "no pen".to_owned() } else { format!("{} ({})", pass.name, pass.color) };
                        let shift = crate::pens::shift_text(plan.calibration, pass.barrel, pass.offset);
                        line(ui, format!("{}. {pen} · {}{shift}{mark}", i + 1, duration(pass.job.total)));
                    }
                }
            }
            ui.add_space(6.0);
            // Where the queue stands, and the progress of the pass running.
            let count = d.plan.as_ref().map_or(0, |p| p.passes.len());
            match &d.queue {
                Queue::Estimating => {}
                Queue::Ready(0) => line(ui, "Ready. Nothing moves until you click Start."),
                Queue::Ready(at) => {
                    let pass = &d.plan.as_ref().unwrap().passes[*at];
                    line(ui, format!("Swap the pen: load {} ({}) for pass {} of {count}, then click Start.", pass.name, pass.color, at + 1));
                }
                Queue::Running(at) => {
                    let p = d.progress.clone().unwrap_or(Value::Null);
                    let pct = p["progress"].as_f64().map(|f| format!("{:.0} %", f * 100.0)).unwrap_or_else(|| "starting".into());
                    let left = p["remaining"].as_f64().map(|s| format!(" · {} left", duration(s))).unwrap_or_default();
                    let paths = match (p["paths_done"].as_u64(), p["paths_total"].as_u64()) {
                        (Some(done), Some(total)) => format!(" · paths {done}/{total}"),
                        (None, Some(total)) => format!(" · paths 0/{total}"),
                        _ => String::new(),
                    };
                    line(ui, format!("Pass {} of {count}: {} {pct}{left}{paths}", at + 1, d.job_state()));
                    if let Some(at) = p["position"].as_array() {
                        muted(ui, format!("Pen at {:.1}, {:.1} mm", at[0].as_f64().unwrap_or(0.0), at.get(1).and_then(Value::as_f64).unwrap_or(0.0)));
                    }
                }
                Queue::Done => line(ui, "All passes done."),
                Queue::Halted(why) => line(ui, format!("Stopped: {why}.")),
            }
            ui.add_space(6.0);
            // The buttons. Start is the only one that moves the machine, and only by a click.
            let state = d.job_state().to_owned();
            ui.horizontal(|ui| {
                let next = match d.queue {
                    Queue::Ready(at) => Some(at),
                    _ => None,
                };
                let label = match next {
                    Some(at) if count > 1 => format!("Start pass {}", at + 1),
                    _ => "Start".to_owned(),
                };
                if Button::new(label).id_salt("plot-start").enabled(next.is_some() && !d.busy()).show(ui).clicked() {
                    clicked = Some("start");
                }
                if Button::new("Pause").id_salt("plot-pause").enabled(state == "plotting").show(ui).clicked() {
                    clicked = Some("pause");
                }
                if Button::new("Resume").id_salt("plot-resume").enabled(state == "paused").show(ui).clicked() {
                    clicked = Some("resume");
                }
                if Button::new("Stop").id_salt("plot-stop").enabled(!matches!(state.as_str(), "idle" | "unknown")).show(ui).clicked() {
                    clicked = Some("stop");
                }
                let again = d.base.is_some() && !d.busy() && !matches!(d.queue, Queue::Estimating);
                if Button::new("Estimate again").id_salt("plot-estimate").enabled(again).show(ui).clicked() {
                    clicked = Some("estimate");
                }
            });
            if !d.log.is_empty() {
                ui.add_space(6.0);
                for entry in d.log.iter().rev().take(6).collect::<Vec<_>>().into_iter().rev() {
                    muted(ui, entry.clone());
                }
            }
        });
    dialog.open = open;
    match clicked {
        Some("start") => {
            if let Queue::Ready(at) = dialog.queue {
                dialog.start(at);
            }
        }
        Some("pause") => dialog.control("Pause", "/api/plot/pause"),
        Some("resume") => dialog.control("Resume", "/api/plot/resume"),
        Some("stop") => {
            dialog.stop_sent = matches!(dialog.queue, Queue::Running(_));
            dialog.control("Stop", "/api/plot/stop");
        }
        Some("estimate") => {
            dialog.log.clear();
            dialog.estimate_again();
        }
        _ => {}
    }
    // The dialog stays while a job runs, so Stop stays on screen.
    if (!dialog.open || shown.closed.is_some()) && dialog.busy() {
        dialog.open = true;
        dialog.say("A job is running: stop it before closing this dialog.");
    }
    if !dialog.open {
        scene.plot_dialog = None;
    }
}

#[cfg(test)]
mod queue_tests {
    use super::*;

    fn dialog(passes: usize) -> PlotDialog {
        let doc = axibridge_document::Document::new(axibridge_document::model::State::default());
        let handle = axibridge_document::host::Handle::start(doc, || {});
        let mut d = PlotDialog::new(handle.remote(), 1, Arc::new(|| {}));
        std::mem::forget(handle);
        let pass = |i: usize| Pass { pen_id: format!("p{i}"), name: format!("P{i}"), color: String::new(), target: format!("pen:p{i}"), body: Value::Null, job: Summary::default(), barrel: None, offset: None };
        d.plan = Some(Plan { rev: 0, all: Summary::default(), warnings: Vec::new(), note: String::new(), plotted: Value::Null, passes: (0..passes).map(pass).collect(), calibration: None });
        d.machine = Some(json!({"job_state": "idle"}));
        d
    }

    /// What `start` does before its POST, without the POST.
    fn sent(d: &mut PlotDialog, at: usize) {
        d.queue = Queue::Running(at);
        d.progress = None;
        d.ended = None;
        d.accepted = false;
        d.idle_after_end = false;
        d.idle_reads = 0;
        d.stop_sent = false;
    }

    fn feed(d: &mut PlotDialog, msgs: Vec<Msg>) {
        for m in msgs {
            d.send.send(m).unwrap();
        }
        d.receive();
    }

    fn status(state: &str) -> Msg {
        Msg::Machine(json!({"type": "status", "job_state": state}))
    }

    fn job(kind: &str) -> Msg {
        Msg::Job(json!({"type": "job", "kind": kind}))
    }

    fn posted(at: usize) -> Msg {
        Msg::Posted { pass: at, result: Ok(json!({"job_state": "plotting", "plotted": {"paths": 1, "points": 5}})) }
    }

    #[test]
    fn a_pass_ends_after_its_post_its_end_and_an_idle_machine_then_waits_for_the_swap() {
        let mut d = dialog(2);
        sent(&mut d, 0);
        feed(&mut d, vec![status("plotting"), posted(0), job("started"), job("progress")]);
        assert_eq!(d.queue, Queue::Running(0));
        assert!(d.busy());
        feed(&mut d, vec![job("finished")]);
        assert_eq!(d.queue, Queue::Running(0), "not idle yet");
        feed(&mut d, vec![status("idle")]);
        assert_eq!(d.queue, Queue::Ready(1), "the next pass waits for a click");
        sent(&mut d, 1);
        feed(&mut d, vec![posted(1), job("started"), job("finished"), status("idle")]);
        assert_eq!(d.queue, Queue::Done);
    }

    #[test]
    fn a_fast_pass_whose_events_come_before_its_reply_still_ends() {
        let mut d = dialog(2);
        sent(&mut d, 0);
        feed(&mut d, vec![status("plotting"), job("started"), job("finished"), status("idle")]);
        assert_eq!(d.queue, Queue::Running(0), "the reply is not in yet");
        feed(&mut d, vec![posted(0)]);
        assert_eq!(d.queue, Queue::Ready(1));
        assert_eq!(d.job_state(), "idle", "the older reply does not undo the idle state");
    }

    #[test]
    fn an_idle_state_from_before_the_pass_does_not_end_it() {
        let mut d = dialog(1);
        sent(&mut d, 0);
        feed(&mut d, vec![status("idle"), posted(0)]);
        assert_eq!(d.queue, Queue::Running(0));
    }

    #[test]
    fn a_stopped_pass_ends_the_queue_and_a_refusal_leaves_the_pass_ready() {
        let mut d = dialog(2);
        sent(&mut d, 0);
        feed(&mut d, vec![posted(0), job("started"), job("stopped"), status("idle")]);
        assert!(matches!(&d.queue, Queue::Halted(why) if why.contains("stopped")));
        let mut d = dialog(2);
        sent(&mut d, 0);
        feed(&mut d, vec![Msg::Posted { pass: 0, result: Err("3 point(s) outside the bed".into()) }]);
        assert_eq!(d.queue, Queue::Ready(0));
        assert!(d.log.last().unwrap().starts_with("Refused: 3 point(s) outside the bed"));
    }

    fn polled(state: &str) -> Msg {
        Msg::Polled(json!({"job_state": state}))
    }

    #[test]
    fn a_missed_end_is_settled_from_two_idle_reads_and_still_waits_for_a_click() {
        let mut d = dialog(2);
        sent(&mut d, 0);
        feed(&mut d, vec![posted(0), job("started"), job("progress")]);
        assert!(d.polling.load(Ordering::SeqCst), "the poll runs while the pass plots");
        feed(&mut d, vec![polled("plotting"), polled("idle")]);
        assert_eq!(d.queue, Queue::Running(0), "one idle read is not enough");
        feed(&mut d, vec![polled("plotting"), polled("idle")]);
        assert_eq!(d.queue, Queue::Running(0), "a non-idle read starts the count again");
        feed(&mut d, vec![polled("idle")]);
        assert_eq!(d.queue, Queue::Ready(1), "pass done, swap the pen: the next pass is not started");
        assert!(!d.polling.load(Ordering::SeqCst));
        assert!(d.log.iter().any(|l| l.contains("was not seen on the event stream")));
    }

    #[test]
    fn a_missed_end_after_stop_ends_the_queue_and_a_late_event_still_wins() {
        let mut d = dialog(2);
        sent(&mut d, 0);
        feed(&mut d, vec![posted(0), job("started")]);
        d.stop_sent = true;
        feed(&mut d, vec![polled("idle"), polled("idle")]);
        assert!(matches!(&d.queue, Queue::Halted(why) if why.contains("stopped")));
        // An end event that arrives between two idle reads is the one that counts.
        let mut d = dialog(2);
        sent(&mut d, 0);
        feed(&mut d, vec![posted(0), job("started"), polled("idle"), job("error"), status("idle")]);
        assert!(matches!(&d.queue, Queue::Halted(why) if why.contains("error")), "{:?}", d.queue);
        // A read on the last pass ends the queue as done.
        let mut d = dialog(1);
        sent(&mut d, 0);
        feed(&mut d, vec![posted(0), polled("idle"), polled("idle")]);
        assert_eq!(d.queue, Queue::Done);
    }

    /// A fake engine whose event stream sends a pass's start and progress, then drops; every later stream stays
    /// silent; `/api/state` says plotting until `idle` is set.
    fn fake_engine(idle: Arc<AtomicBool>) -> String {
        use std::io::{BufRead as _, BufReader, Write as _};
        let listener = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let base = format!("http://{}", listener.local_addr().unwrap());
        let streams = Arc::new(std::sync::atomic::AtomicUsize::new(0));
        std::thread::spawn(move || {
            for conn in listener.incoming() {
                let Ok(mut conn) = conn else { continue };
                let (idle, streams) = (idle.clone(), streams.clone());
                std::thread::spawn(move || {
                    let mut reader = BufReader::new(conn.try_clone().unwrap());
                    let mut first = String::new();
                    reader.read_line(&mut first).unwrap();
                    loop {
                        let mut line = String::new();
                        if reader.read_line(&mut line).unwrap_or(0) == 0 || line == "\r\n" {
                            break;
                        }
                    }
                    if first.contains("/api/events") {
                        let _ = conn.write_all(b"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nConnection: close\r\n\r\n");
                        if streams.fetch_add(1, Ordering::SeqCst) == 0 {
                            let _ = conn.write_all(b"data: {\"type\": \"job\", \"kind\": \"started\", \"paths_total\": 1}\n\n");
                            let _ = conn.write_all(b"data: {\"type\": \"job\", \"kind\": \"position\", \"progress\": 0.4}\n\n");
                            let _ = conn.flush();
                            // dropped mid-pass
                        } else {
                            std::thread::sleep(Duration::from_secs(60));
                        }
                    } else {
                        let job = if idle.load(Ordering::SeqCst) { "idle" } else { "plotting" };
                        let body = format!("{{\"machine\": {{\"backend\": \"simulator\", \"connected\": true, \"job_state\": \"{job}\"}}}}");
                        let _ = write!(conn, "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}", body.len());
                    }
                });
            }
        });
        base
    }

    /// The event stream drops mid-pass and the end event never comes: the reconnect's status read and the slow
    /// poll settle the pass once the engine says idle, at "swap the pen", and nothing is sent.
    #[test]
    fn a_dropped_stream_mid_pass_is_settled_by_the_status_poll() {
        let idle = Arc::new(AtomicBool::new(false));
        let base = fake_engine(idle.clone());
        let mut d = dialog(2);
        d.poll_every = Duration::from_millis(150);
        d.base = Some(base.clone());
        sent(&mut d, 0);
        feed(&mut d, vec![posted(0)]);
        d.watch(base);
        let deadline = Instant::now() + Duration::from_secs(10);
        while d.progress.as_ref().and_then(|p| p["progress"].as_f64()).is_none() {
            assert!(Instant::now() < deadline, "no progress from the stream");
            std::thread::sleep(Duration::from_millis(20));
            d.receive();
        }
        // Still plotting: the reads keep the pass running.
        std::thread::sleep(Duration::from_millis(800));
        d.receive();
        assert_eq!(d.queue, Queue::Running(0));
        idle.store(true, Ordering::SeqCst);
        while d.queue == Queue::Running(0) {
            assert!(Instant::now() < deadline, "the pass was not settled from the status");
            std::thread::sleep(Duration::from_millis(20));
            d.receive();
        }
        assert_eq!(d.queue, Queue::Ready(1), "pass done, swap the pen; pass 2 waits for a click");
        assert!(d.log.iter().any(|l| l.contains("was not seen on the event stream")));
    }

    #[test]
    fn durations_read_plainly() {
        assert_eq!(duration(42.4), "42 s");
        assert_eq!(duration(125.0), "2 min 5 s");
        assert_eq!(duration(3725.0), "1 h 2 min");
    }
}
