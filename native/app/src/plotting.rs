//! Plot (document mode, native/DOCUMENT.md stage 5): the Plot workspace, which takes over the body while it is open
//! (Z7 B in docs/design/2026-11-23-native-ui-ideas.md), hands the drawing the canvas shows to the Python engine and
//! runs it there, through the one plotting path the web app's ▶ Plot uses (`POST /api/plan/document`,
//! `POST /api/plot/document`; wire format in `docs/reviews/plot-handoff-2026-11-22.md`, the request built by
//! `axibridge_document::plot`).
//!
//! The stage shows the drawing pass by pass in the pens' colours, what is drawn inked, the pen a ring at its position.
//! The column holds the machine (the backend choice and Connect, Z10 B), the line that matters now in large type (Z6),
//! the passes and the choice of one pass or all in order (Z8), Start, Pause and Resume, and Stop set apart. Opening it
//! never starts an engine: with none on the port it says so and offers Start the engine, which starts one that
//! connects nothing (Z11 B). Stop moves nothing; after a stop Return home brings the carriage to 0, 0 on a click
//! (Z12 B). Every pass goes with its pen, a one-pen drawing too, so its heights apply (Z9). A drawing with several
//! pens runs as the guided queue: a pass, wait for the machine to go idle, ask for the pen swap, the next pass only
//! on another click.
//!
//! Motion starts from a click only: [`PlotDialog::start`] from the Start button (or Enter on that button while it
//! holds the focus, the button's own activation), and Return home after a stop. Opening the dialog,
//! estimating, a key elsewhere and the control channel never start one. Before a pass is sent the document's
//! revision is compared with the one estimated: a drawing that changed since is estimated again and not sent. A
//! stopped or failed pass ends the queue; "Estimate again" starts it over from pass 1. The dialog does not close
//! while a job runs, so Stop stays on screen.
//!
//! The engine is the one on the app's port (`engine::port()`), found by a probe, or started by Start the engine.
//! Every request runs on a thread of its own; the UI thread only reads what they report.

use crate::Scene;
use axibridge_document::host::Remote;
use craft::ui::buttons::Button;
use craft::ui::choice::Checkbox;
use craft::ui::contract::{Bind, Entry, Props as _, Show as _};
use craft::ui::display::{Shade, Text};
use craft::ui::pickers::Select;
use egui::{Color32, Pos2, Rect, Stroke, Ui, vec2};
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
    /// The pass's pen-down moves as its estimate plans them, in the order the machine draws them (after the plot-pass
    /// optimiser): what the workspace's drawing inks as `paths_done` counts up.
    pub strokes: Arc<Vec<Vec<(f64, f64)>>>,
}

/// The pen-down moves of a planned job (`/api/plan/document`'s `job.moves`), as polylines in millimetres.
fn strokes_of(job: &Value) -> Vec<Vec<(f64, f64)>> {
    let moves = job.get("moves").and_then(Value::as_array);
    moves
        .into_iter()
        .flatten()
        .filter(|m| m.get("pen_down").and_then(Value::as_bool) == Some(true))
        .map(|m| {
            let points = m.get("points").and_then(Value::as_array);
            points.into_iter().flatten().filter_map(|p| Some((p.get(0)?.as_f64()?, p.get(1)?.as_f64()?))).collect()
        })
        .collect()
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
    /// Opening Plot looked for an engine on the app's port: its URL, or none answering (Z11: nothing is started).
    Probed(Option<String>),
    /// The engine's URL, and whether this window started it.
    Engine(Result<(String, bool), String>),
    /// The engine's backends (`/api/state`'s `backends`): the choice of this Mac, the Pi, the simulator (Z10).
    Backends(Vec<Backend>),
    /// The machine's state (`manager.status()`), from an SSE `status` event, and when the stream brought it.
    Machine(Value, Instant),
    /// The machine's state read from `/api/state`: after each (re)connect of the event stream, on the slow timer
    /// while a pass runs, and after a machine call; with when it was asked. A read asked before the newest stream
    /// status can answer after it (a slow engine): it is older, and dropped.
    Polled(Value, Instant),
    /// What the estimate is doing now.
    Note(String),
    Planned(Result<Plan, String>),
    /// An SSE `job` event.
    Job(Value),
    /// The answer to `POST /api/plot/document` for pass `pass`.
    Posted { pass: usize, result: Result<Value, String> },
    /// The answer to Pause, Resume or Stop.
    Control { what: &'static str, result: Result<Value, String> },
    /// The answer to a machine call of the plot surface (pick a backend, Connect, Disconnect, Return home), then the
    /// machine's state read again.
    Machine2 { what: &'static str, result: Result<Value, String> },
}

/// One of the engine's backends, as the backend choice lists it.
#[derive(Clone, Debug, PartialEq)]
pub struct Backend {
    pub id: String,
    pub label: String,
    pub available: bool,
    pub reason: String,
}

impl Backend {
    fn all(state: &Value) -> Vec<Backend> {
        let list = state.get("backends").and_then(Value::as_array);
        list.into_iter()
            .flatten()
            .map(|b| {
                let id = b.get("id").and_then(Value::as_str).unwrap_or("").to_owned();
                Backend {
                    label: backend_label(&id, b.get("label").and_then(Value::as_str).unwrap_or("")),
                    id,
                    available: b.get("available").and_then(Value::as_bool).unwrap_or(true),
                    reason: b.get("unavailable_reason").and_then(Value::as_str).unwrap_or("").to_owned(),
                }
            })
            .collect()
    }
}

/// Ian's words for the backends (Z10: "this Mac, the Pi, the simulator"); the engine's own label for any other.
fn backend_label(id: &str, engine: &str) -> String {
    match id {
        "native" => "AxiDraw on this Mac".to_owned(),
        "pi_ssh" => "AxiDraw through the Pi".to_owned(),
        "simulator" => "Simulator".to_owned(),
        _ => engine.to_owned(),
    }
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
    /// When the event stream's newest `status` came: a state read asked before it is older (`Msg::Polled`).
    status_at: Option<Instant>,
    /// Whether the slow status poll runs: a pass this dialog sent is plotting.
    polling: Arc<AtomicBool>,
    poll_every: Duration,
    /// Opening Plot found no engine on the port (Z11): the workspace says so and offers Start the engine.
    pub no_engine: bool,
    /// Start the engine was clicked and the engine is on its way.
    pub starting: bool,
    /// The engine's backends.
    pub backends: Vec<Backend>,
    /// A machine call on its way (pick, Connect, Disconnect, Return home).
    pub machine_busy: Option<&'static str>,
    /// Which passes to plot (Z8): `None` every pass in order, `Some(i)` pass `i` alone.
    pub choice: Option<usize>,
    /// The passes finished since the estimate, for the drawing's ink.
    pub finished: Vec<bool>,
    /// A pass was stopped: Return home is offered (Z12 B), until the carriage is home or another pass starts.
    pub homeable: bool,
    /// The document's bed or plot options were changed here: estimated again once the change has landed.
    pub settings_changed: bool,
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
            strokes: Arc::new(strokes_of(&pass_answer["job"])),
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
                let asked = Instant::now();
                if let Ok(state) = get(&format!("{base}/api/state")) {
                    let _ = send.send(Msg::Backends(Backend::all(&state)));
                    let _ = send.send(Msg::Polled(state["machine"].clone(), asked));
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
                        Some("status") => Msg::Machine(event, Instant::now()),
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
            let asked = Instant::now();
            if let Ok(state) = get(&format!("{base}/api/state")) {
                if send.send(Msg::Polled(state["machine"].clone(), asked)).is_err() {
                    return;
                }
                wake();
            }
        }
    });
}

impl PlotDialog {
    /// Opens the workspace: looks for the engine on `port`, and when one answers follows its events and estimates the
    /// document's exact drawing. Never starts an engine (Z11 B: the workspace says none is running and offers to start
    /// one) and sends nothing that moves the machine.
    pub fn open(remote: Remote, port: u16, wake: Arc<dyn Fn() + Send + Sync>) -> PlotDialog {
        let dialog = PlotDialog::new(remote, port, wake);
        let (send, wake) = (dialog.send.clone(), dialog.wake.clone());
        let _ = std::thread::Builder::new().name("plot-engine".into()).spawn(move || {
            let _ = send.send(Msg::Probed(crate::engine::attached(port)));
            wake();
        });
        dialog
    }

    /// Start the engine, a click (Z11 B): an engine on the app's port that connects nothing by itself.
    fn start_engine(&mut self) {
        if self.base.is_some() || self.starting {
            return;
        }
        self.starting = true;
        self.note = "starting the engine…".into();
        let (send, wake, port) = (self.send.clone(), self.wake.clone(), self.port);
        let _ = std::thread::Builder::new().name("plot-engine".into()).spawn(move || {
            let owned_before = crate::engine::owns();
            let found = crate::engine::start_quiet(port).map(|base| (base, !owned_before && crate::engine::owns()));
            let _ = send.send(Msg::Engine(found));
            wake();
        });
    }

    /// A machine call of the plot surface, then the machine's state and backends read again. `goto` is the only one
    /// that moves anything (Return home), and only from its button.
    fn machine_call(&mut self, what: &'static str, path: &'static str, body: Value) {
        let Some(base) = self.base.clone() else { return };
        if self.machine_busy.is_some() {
            return;
        }
        self.machine_busy = Some(what);
        let (send, wake) = (self.send.clone(), self.wake.clone());
        let _ = std::thread::Builder::new().name("plot-machine".into()).spawn(move || {
            let result = post(&format!("{base}{path}"), &body, Duration::from_secs(60));
            let _ = send.send(Msg::Machine2 { what, result });
            let asked = Instant::now();
            if let Ok(state) = get(&format!("{base}/api/state")) {
                let _ = send.send(Msg::Backends(Backend::all(&state)));
                let _ = send.send(Msg::Polled(state["machine"].clone(), asked));
            }
            wake();
        });
    }

    /// The passes plotted, in order: every pass, or the one chosen.
    pub fn order(&self) -> Vec<usize> {
        let count = self.plan.as_ref().map_or(0, |p| p.passes.len());
        match self.choice {
            Some(at) if at < count => vec![at],
            _ => (0..count).collect(),
        }
    }

    /// The pass choice changed (Z8): a queue that is not running starts again at the first pass of the new order.
    fn choose(&mut self, choice: Option<usize>) {
        self.choice = choice;
        let order = self.order();
        if !matches!(self.queue, Queue::Running(_) | Queue::Estimating)
            && let Some(first) = order.first()
        {
            if matches!(self.queue, Queue::Halted(_)) && self.plan.is_none() {
                return;
            }
            self.queue = Queue::Ready(*first);
        }
    }

    /// The dialog with no thread started yet.
    fn new(remote: Remote, port: u16, wake: Arc<dyn Fn() + Send + Sync>) -> PlotDialog {
        let (send, messages) = channel();
        PlotDialog {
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
            status_at: None,
            polling: Arc::new(AtomicBool::new(false)),
            poll_every: POLL_EVERY,
            no_engine: false,
            starting: false,
            backends: Vec::new(),
            machine_busy: None,
            choice: None,
            finished: Vec::new(),
            homeable: false,
            settings_changed: false,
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
        self.finished.clear();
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

    pub(crate) fn say(&mut self, line: impl Into<String>) {
        self.log.push(line.into());
        if self.log.len() > 50 {
            self.log.remove(0);
        }
    }

    /// Takes what the threads reported.
    pub fn receive(&mut self) {
        while let Ok(msg) = self.messages.try_recv() {
            match msg {
                Msg::Probed(Some(base)) => {
                    self.no_engine = false;
                    self.base = Some(base.clone());
                    self.watch(base);
                    self.estimate_again();
                }
                Msg::Probed(None) => {
                    self.no_engine = true;
                    self.note = String::new();
                }
                Msg::Engine(Ok((base, started))) => {
                    self.starting = false;
                    self.no_engine = false;
                    self.started_engine = started;
                    self.base = Some(base.clone());
                    self.say(if started { "Engine started. Nothing is connected: pick the machine and click Connect." } else { "Found an engine on the port." });
                    self.watch(base);
                    self.estimate_again();
                }
                Msg::Engine(Err(error)) => {
                    self.starting = false;
                    self.note = String::new();
                    self.say(format!("The engine did not start: {error}"));
                }
                Msg::Backends(list) => self.backends = list,
                Msg::Machine2 { what, result } => {
                    self.machine_busy = None;
                    match result {
                        Ok(_) if what == "Return home" => {
                            self.homeable = false;
                            self.say("The carriage is home.");
                        }
                        Ok(_) => self.say(format!("{what}: done")),
                        Err(error) => self.say(format!("{what} refused: {error}")),
                    }
                }
                Msg::Machine(status, at) => {
                    self.status_at = Some(self.status_at.map_or(at, |t| t.max(at)));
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
                // Older than the stream's newest status: the stream already said what came after.
                Msg::Polled(_, asked) if self.status_at.is_some_and(|t| asked < t) => {}
                Msg::Polled(status, _) => {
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
                    self.finished = vec![false; plan.passes.len()];
                    if self.choice.is_some_and(|at| at >= plan.passes.len()) {
                        self.choice = None;
                    }
                    self.plan = Some(plan);
                    self.queue = match self.order().first() {
                        Some(first) => Queue::Ready(*first),
                        None => Queue::Halted("nothing to plot: no layer has geometry".into()),
                    };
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
        let order = self.order();
        let next = order.iter().position(|&i| i == at).and_then(|k| order.get(k + 1)).copied();
        if ended == "finished"
            && let Some(done) = self.finished.get_mut(at)
        {
            *done = true;
        }
        self.queue = match (ended.as_str(), next) {
            ("finished", Some(next)) => {
                self.say(format!("Pass {} finished.", at + 1));
                Queue::Ready(next)
            }
            ("finished", None) => {
                self.say(format!("Pass {} finished. {}", at + 1, if order.len() > 1 { "All passes done." } else { "Done." }));
                Queue::Done
            }
            ("stopped", _) => {
                self.homeable = true;
                Queue::Halted(format!("pass {} was stopped", at + 1))
            }
            (other, _) => Queue::Halted(format!("pass {} ended: {other}", at + 1)),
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
        self.homeable = false;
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
            "no_engine": self.no_engine, "starting": self.starting,
            "backends": self.backends.iter().map(|b| json!({"id": b.id, "label": b.label, "available": b.available})).collect::<Vec<_>>(),
            "machine_busy": self.machine_busy, "choice": self.choice, "order": self.order(), "homeable": self.homeable,
            "finished": self.finished,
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

/// The width of the workspace's column.
const COLUMN: f32 = 320.0;
/// The paper, as the canvas paints it (the main window's colours, `look.rs`).
const PAPER: Color32 = crate::canvas::PAPER;

/// The line that matters at this moment, large (Z6).
fn big(ui: &mut Ui, text: impl Into<String>) {
    ui.add(egui::Label::new(egui::RichText::new(text.into()).size(30.0).strong()).wrap());
}

fn heading(ui: &mut Ui, text: impl Into<String>) {
    ui.label(egui::RichText::new(text.into()).size(16.0).strong());
}

/// A label at the start of the line and its value at the end.
fn pair(ui: &mut Ui, label: &str, value: impl Into<String>) {
    let value = value.into();
    ui.horizontal(|ui| {
        Text::new(label.to_owned()).shade(Shade::Muted).show(ui);
        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
            Text::new(value).show(ui);
        });
    });
}

/// A pen's colour as a swatch of `size` points, in line with text.
fn swatch(ui: &mut Ui, hex: &str, size: f32) {
    let (rect, _) = ui.allocate_exact_size(vec2(size, size), egui::Sense::hover());
    ui.painter().rect_filled(rect, 2.0, colour(hex));
    ui.painter().rect_stroke(rect, 2.0, Stroke::new(1.0, Color32::from_black_alpha(90)), egui::StrokeKind::Inside);
}

fn colour(hex: &str) -> Color32 {
    let h = hex.trim_start_matches('#');
    let full: String = if h.len() == 3 { h.chars().flat_map(|c| [c, c]).collect() } else { h.to_string() };
    let b = |i: usize| full.get(i..i + 2).and_then(|s| u8::from_str_radix(s, 16).ok()).unwrap_or(0x26);
    Color32::from_rgb(b(0), b(2), b(4))
}

impl Scene {
    /// Plot…: opens the Plot workspace (document mode). Starts nothing on the machine, and no engine either.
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
        // Plot plots what the canvas shows: the Sheets tab's sheet while it is in front.
        if let (Some(d), Some(shown)) = (self.plot_dialog.as_mut(), self.plot_shows.take()) {
            d.shown = Some(shown);
        }
    }
}

/// Every frame: Plot… asked for, and what the workspace's threads reported.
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
    if let Some(dialog) = scene.plot_dialog.as_mut() {
        dialog.receive();
    }
}

/// The machine frame onto the stage's paper: a portrait document is shown a quarter turn clockwise, as on the canvas.
fn to_screen(paper: Rect, bed: (f64, f64), portrait: bool, (x, y): (f64, f64)) -> Pos2 {
    let k = paper.width() as f64 / if portrait { bed.1 } else { bed.0 };
    let (sx, sy) = if portrait { ((bed.1 - y) * k, x * k) } else { (x * k, y * k) };
    paper.min + vec2(sx as f32, sy as f32)
}

fn fit(r: Rect, aspect: f32) -> Rect {
    let (w, h) = if r.width() / r.height() > aspect { (r.height() * aspect, r.height()) } else { (r.width(), r.width() / aspect) };
    Rect::from_center_size(r.center(), vec2(w, h))
}

/// The point of `stroke` nearest `at`, as an index: how far along the pass's current stroke the pen is.
fn reached(stroke: &[(f64, f64)], at: (f64, f64)) -> usize {
    let d = |p: &(f64, f64)| (p.0 - at.0).powi(2) + (p.1 - at.1).powi(2);
    stroke.iter().enumerate().min_by(|a, b| d(a.1).total_cmp(&d(b.1))).map_or(0, |(i, _)| i)
}

/// The stage: the paper and the drawing that is plotted, pass by pass in the pens' colours. What is drawn is inked,
/// what is to come is faint, the pen is a ring at its position (Z7 B).
fn stage(ui: &mut Ui, rect: Rect, d: &PlotDialog, bed: (f64, f64), portrait: bool, label: &str) {
    let painter = ui.painter_at(rect);
    painter.rect_filled(rect, 0.0, crate::look::Surfaces::of(ui.ctx()).canvas);
    painter.text(rect.left_top() + vec2(24.0, 14.0), egui::Align2::LEFT_TOP, format!("Plotting: {label}"), egui::FontId::proportional(14.0), ui.visuals().strong_text_color());
    let room = Rect::from_min_max(rect.min + vec2(24.0, 44.0), rect.max - vec2(24.0, 24.0));
    let aspect = (if portrait { bed.1 / bed.0 } else { bed.0 / bed.1 }) as f32;
    let paper = fit(room, aspect);
    painter.rect_filled(paper, 0.0, PAPER);
    let at = |p: (f64, f64)| to_screen(paper, bed, portrait, p);
    let Some(plan) = &d.plan else {
        let text = if d.base.is_none() { "No engine yet: nothing estimated" } else { "Estimating…" };
        painter.text(paper.center(), egui::Align2::CENTER_CENTER, text, egui::FontId::proportional(14.0), Color32::from_gray(110));
        return;
    };
    let running = match d.queue {
        Queue::Running(at) => Some(at),
        _ => None,
    };
    let progress = d.progress.clone().unwrap_or(Value::Null);
    let position = progress["position"].as_array().and_then(|p| Some((p.first()?.as_f64()?, p.get(1)?.as_f64()?)));
    let done_paths = progress["paths_done"].as_u64().unwrap_or(0) as usize;
    let order = d.order();
    for (i, pass) in plan.passes.iter().enumerate() {
        let pen = colour(&pass.color);
        let chosen = order.contains(&i);
        let faint = Stroke::new(1.0, pen.gamma_multiply(if chosen { 0.28 } else { 0.1 }));
        let ink = Stroke::new(1.6, pen);
        for (k, stroke) in pass.strokes.iter().enumerate() {
            let points: Vec<Pos2> = stroke.iter().map(|&p| at(p)).collect();
            if points.len() < 2 {
                continue;
            }
            let inked = d.finished.get(i).copied().unwrap_or(false) || (running == Some(i) && k < done_paths);
            if inked {
                painter.add(egui::Shape::line(points, ink));
                continue;
            }
            painter.add(egui::Shape::line(points.clone(), faint));
            // The stroke being drawn now: inked up to the pen.
            if running == Some(i) && k == done_paths && progress["pen_down"].as_bool() == Some(true)
                && let Some(pos) = position
            {
                let upto = reached(stroke, pos) + 1;
                let mut part: Vec<Pos2> = points[..upto.min(points.len())].to_vec();
                part.push(at(pos));
                painter.add(egui::Shape::line(part, ink));
            }
        }
    }
    // The pen: where the progress last put it, else where the machine says it is.
    let idle_at = d.machine.as_ref().and_then(|m| m["position"].as_array().and_then(|p| Some((p.first()?.as_f64()?, p.get(1)?.as_f64()?))));
    if let Some(pos) = position.filter(|_| running.is_some()).or(idle_at) {
        let c = at(pos);
        let accent = ui.visuals().selection.stroke.color;
        painter.circle_filled(c, 6.0, accent.gamma_multiply(0.25));
        painter.circle_stroke(c, 6.0, Stroke::new(2.0, accent));
        painter.circle_filled(c, 2.0, accent);
    }
}

/// What a click in the column asked for.
enum Click {
    StartEngine,
    Pick(String),
    Connect,
    Disconnect,
    Choose(Option<usize>),
    Start,
    Pause,
    Resume,
    Stop,
    Home,
    Estimate,
    Close,
    /// The document's bed (`set_bed`): width, height in mm.
    Bed(f64, f64),
    /// Plot options changed: the whole `plot_options`, the change merged in (`update_project`).
    Options(Value),
}

/// The document's settings the column shows and edits (document-level, beside the plot they shape).
pub struct DocSettings {
    pub bed: (f64, f64),
    pub plot_options: Value,
}

/// Bed presets: AxiDraw V3 and the UUNA TEK's A3 and A2 travels (mm).
const BEDS: [(&str, &str, f64, f64); 3] = [
    ("axidraw", "AxiDraw V3 · 300 × 218", 300.0, 218.0),
    ("a3", "UUNA TEK A3 · 420 × 297", 420.0, 297.0),
    ("a2", "UUNA TEK A2 · 594 × 420", 594.0, 420.0),
];

/// Python's `PlotOptions` defaults, for a key the document does not hold.
fn option_bool(o: &Value, k: &str, default: bool) -> bool {
    o.get(k).and_then(Value::as_bool).unwrap_or(default)
}

fn option_num(o: &Value, k: &str, default: f64) -> f64 {
    o.get(k).and_then(Value::as_f64).unwrap_or(default)
}

/// A number row of the column: `label`, typed or scrubbed within `range`; Some when a value was committed.
fn number_row(ui: &mut Ui, label: &str, value: f64, range: (f64, f64), step: f64, salt: &str) -> Option<f64> {
    let units = craft::ui::runtime::env::Env::of(ui).units();
    // The label beside the field, as the column's other rows read (the field alone shows no label here).
    ui.horizontal(|ui| {
        Text::new(label.to_owned()).show(ui);
        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
            // clear of the column's scroll bar (W10: a number field is never clipped at the panel's edge)
            ui.add_space(10.0);
            let edited = craft::ui::text::NumberField::new(label.to_owned(), Bind::given(Some(value)))
                .codec(craft::behavior::NumberCodec::new(units.reader(None), 2))
                .range(range.0..=range.1)
                .step(step)
                .id_salt(("plot-doc", salt.to_owned()))
                .show(ui);
            edited.edit.value().cloned().flatten().filter(|v| v.is_finite() && *v != value)
        })
        .inner
    })
    .inner
}

/// The Document section: the bed the drawing is made for, and the plot-pass optimisation. Every change is one undo
/// step of the document (`set_bed`, `update_project`); nothing changes while a pass runs.
fn document_section(ui: &mut Ui, d: &PlotDialog, doc: &DocSettings) -> Option<Click> {
    let mut click = None;
    let free = !d.busy() && !matches!(d.queue, Queue::Running(_));
    heading(ui, "Document");
    ui.add_enabled_ui(free, |ui| {
        // ---- the bed
        let (w, h) = doc.bed;
        let preset = BEDS.iter().find(|b| b.2 == w && b.3 == h).map_or("custom", |b| b.0);
        let mut entries: Vec<Entry<String>> = BEDS.iter().map(|b| Entry::new(b.0.to_owned(), b.1.to_owned())).collect();
        entries.push(Entry::new("custom".to_owned(), format!("Custom · {} × {}", fmt_mm(w), fmt_mm(h))));
        if let Some(picked) = Select::new("Bed", Bind::given(preset.to_owned()), &entries).id_salt("plot-bed").show(ui).value()
            && picked != preset
            && let Some(b) = BEDS.iter().find(|b| b.0 == picked)
        {
            click = Some(Click::Bed(b.2, b.3));
        }
        if let Some(v) = number_row(ui, "Bed width (mm)", w, (10.0, 1200.0), 1.0, "bed-w") {
            click = Some(Click::Bed(v, h));
        }
        if let Some(v) = number_row(ui, "Bed height (mm)", h, (10.0, 1200.0), 1.0, "bed-h") {
            click = Some(Click::Bed(w, v));
        }
        let machine = d.machine.as_ref().and_then(|m| Some((m["bed"]["width"].as_f64()?, m["bed"]["height"].as_f64()?)));
        if let Some((mw, mh)) = machine
            && (w > mw || h > mh)
        {
            ui.label(egui::RichText::new(format!("This machine's bed is {} × {} mm: Plot refuses a drawing that leaves it.", fmt_mm(mw), fmt_mm(mh)))
                .color(Color32::from_rgb(0xD0, 0xA2, 0x15)));
        }
        muted(ui, "The bed changes nothing that is drawn: layers keep their places.");
        ui.add_space(10.0);
        // ---- the optimisation of every pass
        Text::new("Optimisation").shade(Shade::Muted).show(ui);
        let o = &doc.plot_options;
        let mut set = |key: &str, v: Value| {
            let mut next = o.as_object().cloned().unwrap_or_default();
            next.insert(key.to_owned(), v);
            click = Some(Click::Options(Value::Object(next)));
        };
        let checks: [(&str, &str, bool); 6] = [
            ("sort", "Sort paths (less travel)", true),
            ("two_opt", "Improve the order (2-opt)", true),
            ("sort_across_layers", "Sort across layers", false),
            ("merge", "Merge near ends", true),
            ("simplify", "Coarser simplification", false),
            ("reloop", "Reloop closed paths", false),
        ];
        for (key, label, default) in checks {
            let on = option_bool(o, key, default);
            if let Some(v) = Checkbox::new(Bind::given(on)).label(label).id_salt(("plot-opt", key)).show(ui).value().cloned()
                && v != on
            {
                set(key, json!(v));
            }
            if key == "merge" && on {
                if let Some(v) = number_row(ui, "Merge tolerance (mm)", option_num(o, "merge_tolerance_mm", 0.05), (0.0, 10.0), 0.01, "merge-tol") {
                    set("merge_tolerance_mm", json!(v));
                }
            }
            if key == "simplify" && on {
                if let Some(v) = number_row(ui, "Simplify tolerance (mm)", option_num(o, "simplify_tolerance_mm", 0.05), (0.001, 2.0), 0.01, "simplify-tol") {
                    set("simplify_tolerance_mm", json!(v));
                }
            }
        }
        let crop = o.get("crop").and_then(Value::as_str).unwrap_or("off").to_owned();
        let crops: Vec<Entry<String>> = [("off", "No crop"), ("guide", "Paper guide"), ("bed", "Whole bed"), ("custom", "Custom rectangle")]
            .iter()
            .map(|(k, l)| Entry::new((*k).to_owned(), (*l).to_owned()))
            .collect();
        if let Some(picked) = Select::new("Crop to", Bind::given(crop.clone()), &crops).id_salt("plot-crop").show(ui).value()
            && *picked != crop
        {
            set("crop", json!(picked));
        }
        if crop != "off" {
            if let Some(v) = number_row(ui, "Crop margin (mm)", option_num(o, "crop_margin_mm", 0.0), (0.0, 100.0), 0.5, "crop-margin") {
                set("crop_margin_mm", json!(v));
            }
        }
        if crop == "custom" {
            let fields = [("crop_x", "Crop x (mm)", 1.5, 0.0), ("crop_y", "Crop y (mm)", 4.0, 0.0), ("crop_w", "Crop width (mm)", 297.0, 1.0), ("crop_h", "Crop height (mm)", 210.0, 1.0)];
            for (key, label, default, lo) in fields {
                if let Some(v) = number_row(ui, label, option_num(o, key, default), (lo, 1200.0), 1.0, key) {
                    set(key, json!(v));
                }
            }
        }
    });
    if !free {
        muted(ui, "Settings wait while a pass runs.");
    }
    click
}

/// Millimetres without a needless ".0".
fn fmt_mm(v: f64) -> String {
    if v.fract() == 0.0 { format!("{v:.0}") } else { format!("{v}") }
}

/// The column: the machine, the line that matters now, the passes, the actions. Stop is set apart.
fn column(ui: &mut Ui, d: &PlotDialog, label: &str, doc: &DocSettings) -> Option<Click> {
    use craft::theme::Variant as ButtonVariant;
    let mut click = None;
    let state = d.job_state().to_owned();
    let connected = d.machine.as_ref().and_then(|m| m["connected"].as_bool()) == Some(true);
    let plan = d.plan.as_ref();
    let count = plan.map_or(0, |p| p.passes.len());
    let order = d.order();
    let step_of = |at: usize| order.iter().position(|&i| i == at).map_or(1, |k| k + 1);
    let pass_name = |at: usize| plan.and_then(|p| p.passes.get(at)).map_or_else(String::new, |p| if p.pen_id.is_empty() { "no pen".to_owned() } else { p.name.clone() });
    // ---- what is plotted, and the line that matters now
    match &d.queue {
        Queue::Running(at) => heading(ui, format!("Pass {} of {} · {}", step_of(*at), order.len(), pass_name(*at))),
        Queue::Ready(at) if order.first() != Some(at) => heading(ui, "Swap the pen"),
        Queue::Done => heading(ui, "Done"),
        Queue::Halted(_) if d.homeable => heading(ui, "Stopped"),
        _ => heading(ui, "Plot"),
    }
    Text::new(label.to_owned()).shade(Shade::Faint).show(ui);
    ui.add_space(10.0);
    // ---- the machine (Z10, Z11)
    match (&d.base, d.no_engine, d.starting) {
        (None, _, true) => muted(ui, "Starting the engine…"),
        (None, true, false) => {
            line(ui, "No engine is running.");
            muted(ui, format!("Plotting goes through the AxiBridge engine on port {}. Starting it connects nothing.", d.port));
            ui.add_space(4.0);
            if crate::look::main_button("Start the engine").id_salt("plot-start-engine").show(ui).clicked() {
                click = Some(Click::StartEngine);
            }
        }
        (None, false, false) => muted(ui, "Looking for the engine…"),
        (Some(_), _, _) => {
            let current = d.machine.as_ref().and_then(|m| m["backend"].as_str()).unwrap_or("").to_owned();
            let entries: Vec<Entry<String>> = d.backends.iter().map(|b| Entry::new(b.id.clone(), if b.available { b.label.clone() } else { format!("{} (unavailable)", b.label) })).collect();
            let idle = matches!(state.as_str(), "idle" | "unknown");
            let free = idle && d.machine_busy.is_none() && !d.busy();
            if !entries.is_empty() {
                ui.add_enabled_ui(free, |ui| {
                    if let Some(picked) = Select::new("Machine", Bind::given(current.clone()), &entries).id_salt("plot-backend").show(ui).value()
                        && *picked != current
                    {
                        click = Some(Click::Pick(picked.clone()));
                    }
                });
            }
            ui.horizontal(|ui| {
                let info = d.machine.as_ref().map(|m| m["connect_info"].clone()).unwrap_or(Value::Null);
                let at = info.get("port").and_then(Value::as_str).map(|p| format!(" · {p}")).unwrap_or_default();
                match d.machine_busy {
                    Some(what) => muted(ui, format!("{what}…")),
                    None if connected => line(ui, format!("Connected{at}")),
                    None => muted(ui, "Not connected"),
                }
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    if connected {
                        if Button::new("Disconnect").id_salt("plot-disconnect").enabled(free).show(ui).clicked() {
                            click = Some(Click::Disconnect);
                        }
                    } else if crate::look::main_button("Connect").id_salt("plot-connect").enabled(free).show(ui).clicked() {
                        click = Some(Click::Connect);
                    }
                });
            });
            if let Some(b) = d.backends.iter().find(|b| b.id == current && !b.available && !b.reason.is_empty()) {
                muted(ui, b.reason.clone());
            }
        }
    }
    ui.add_space(10.0);
    ui.separator();
    ui.add_space(6.0);
    // ---- the line that matters, large (Z6)
    match &d.queue {
        Queue::Estimating if d.base.is_some() => muted(ui, if d.note.is_empty() { "estimating…".to_owned() } else { d.note.clone() }),
        Queue::Estimating => {}
        Queue::Running(at) => {
            let p = d.progress.clone().unwrap_or(Value::Null);
            let fraction = p["progress"].as_f64().unwrap_or(0.0);
            match p["remaining"].as_f64() {
                Some(left) => big(ui, format!("{} left", duration(left))),
                None => big(ui, if d.job_state() == "paused" { "Paused".to_owned() } else { "Starting…".to_owned() }),
            }
            ui.add(egui::ProgressBar::new(fraction as f32).desired_height(6.0));
            ui.add_space(4.0);
            pair(ui, "State", format!("{} · {:.0} %", d.job_state(), fraction * 100.0));
            let next = order.iter().position(|&i| i == *at).and_then(|k| order.get(k + 1)).copied();
            let next_pen = match (next, p["remaining"].as_f64()) {
                (Some(n), Some(left)) => format!("{}, in {}", pass_name(n), duration(left)),
                (Some(n), None) => pass_name(n),
                (None, _) => "none, this is the last pass".to_owned(),
            };
            pair(ui, "Next pen", next_pen);
            if let (Some(done), Some(total)) = (p["paths_done"].as_u64().or(Some(0)), p["paths_total"].as_u64()) {
                pair(ui, "Paths", format!("{done} / {total}"));
            }
        }
        Queue::Ready(at) if order.first() != Some(at) => {
            let pass = &plan.expect("a plan while ready").passes[*at];
            ui.horizontal(|ui| {
                swatch(ui, &pass.color, 26.0);
                ui.add_space(4.0);
                ui.add(egui::Label::new(egui::RichText::new(format!("Load {}", pass_name(*at))).size(24.0).strong()).wrap());
            });
            pair(ui, &format!("Pass {} of {}", step_of(*at), order.len()), duration(pass.job.total));
            muted(ui, format!("Swap the pen: load {} ({}) for pass {} of {count}, then click Start.", pass.name, pass.color, at + 1));
        }
        Queue::Done => big(ui, if order.len() > 1 { "All passes done" } else { "Plotted" }),
        Queue::Halted(why) => {
            line(ui, format!("Stopped: {why}."));
            if d.homeable {
                muted(ui, "The carriage stayed where it stopped.");
            }
        }
        Queue::Ready(_) => {
            let total: f64 = plan.map_or(0.0, |p| order.iter().filter_map(|&i| p.passes.get(i)).map(|x| x.job.total).sum());
            big(ui, duration(total));
            if let Some(p) = plan {
                muted(ui, format!("drawing {} · travel {} · {} pen lifts", duration(p.all.pen_down), duration(p.all.travel), p.all.lifts));
                muted(ui, format!("{:.0} mm drawn · {} pass{}", p.all.drawn_mm, order.len(), if order.len() == 1 { "" } else { "es" }));
                if !p.note.is_empty() {
                    Text::new(p.note.clone()).shade(Shade::Faint).show(ui);
                }
            }
        }
    }
    if let Some(p) = plan {
        for warning in &p.warnings {
            ui.add_space(2.0);
            ui.label(egui::RichText::new(format!("Warning: {warning}")).color(Color32::from_rgb(0xD0, 0xA2, 0x15)));
        }
    }
    ui.add_space(10.0);
    // ---- the passes, and which to plot (Z8)
    if let Some(p) = plan {
        Text::new(format!("Passes ({})", p.passes.len())).shade(Shade::Muted).show(ui);
        for (i, pass) in p.passes.iter().enumerate() {
            let mark = match d.queue {
                Queue::Running(at) if at == i => "plotting",
                _ if d.finished.get(i).copied().unwrap_or(false) => "done",
                Queue::Ready(at) if at == i => "next",
                _ if !order.contains(&i) => "skipped",
                _ => "",
            };
            ui.horizontal(|ui| {
                swatch(ui, &pass.color, 12.0);
                let pen = if pass.pen_id.is_empty() { "no pen".to_owned() } else { pass.name.clone() };
                let text = Text::new(format!("{} · {pen}", i + 1));
                if order.contains(&i) { text.show(ui) } else { text.shade(Shade::Faint).show(ui) };
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    Text::new(if mark.is_empty() { duration(pass.job.total) } else { format!("{} · {mark}", duration(pass.job.total)) }).shade(Shade::Muted).show(ui);
                });
            });
            // Pen registration: the pass is moved against its nib's offset (holder calibration on).
            if pass.offset.is_some() {
                Text::new(format!("{}{}", pass.name, crate::pens::shift_text(p.calibration, pass.barrel, pass.offset))).shade(Shade::Faint).show(ui);
            }
        }
        if p.passes.len() > 1 {
            ui.add_space(4.0);
            let mut entries = vec![Entry::new("all".to_owned(), "All pens in order".to_owned())];
            entries.extend(p.passes.iter().enumerate().map(|(i, pass)| Entry::new(i.to_string(), format!("Only {} · {}", i + 1, pass.name))));
            let current = d.choice.map_or_else(|| "all".to_owned(), |i| i.to_string());
            let free = !matches!(d.queue, Queue::Running(_)) && !d.busy();
            ui.add_enabled_ui(free, |ui| {
                if let Some(picked) = Select::new("Plot", Bind::given(current.clone()), &entries).id_salt("plot-choice").show(ui).value()
                    && *picked != current
                {
                    click = Some(Click::Choose(picked.parse().ok()));
                }
            });
        }
        ui.add_space(4.0);
        line(ui, crate::pens::registration_line(p.calibration));
    }
    ui.add_space(12.0);
    // Without an engine nothing below can act: only Close.
    if d.base.is_none() {
        ui.separator();
        ui.add_space(6.0);
        if Button::new("Close").id_salt("plot-close").show(ui).clicked() {
            click = Some(Click::Close);
        }
        return click;
    }
    // ---- the actions: Start (the main one), Pause and Resume
    let next = match d.queue {
        Queue::Ready(at) => Some(at),
        _ => None,
    };
    let start_label = match next {
        Some(at) if order.len() > 1 || count > 1 => format!("Start pass {}", at + 1),
        _ => "Start".to_owned(),
    };
    let can_start = next.is_some() && !d.busy() && connected && d.machine_busy.is_none();
    ui.horizontal(|ui| {
        // Start is the main action whenever the machine is connected and nothing runs (`look::main_button`).
        let start = if can_start || (!d.busy() && d.base.is_some() && connected) { crate::look::main_button(start_label) } else { Button::new(start_label) };
        if start.id_salt("plot-start").enabled(can_start).show(ui).clicked() {
            click = Some(Click::Start);
        }
        if state == "paused" {
            if Button::new("Resume").id_salt("plot-resume").show(ui).clicked() {
                click = Some(Click::Resume);
            }
        } else if Button::new("Pause").id_salt("plot-pause").enabled(state == "plotting").show(ui).clicked() {
            click = Some(Click::Pause);
        }
    });
    if next.is_some() && d.base.is_some() && !connected && !d.busy() {
        muted(ui, "Connect the machine to start.");
    }
    if d.homeable {
        ui.add_space(6.0);
        let free = matches!(state.as_str(), "idle" | "unknown") && connected && d.machine_busy.is_none();
        if Button::new("Return home").id_salt("plot-home").enabled(free).show(ui).clicked() {
            click = Some(Click::Home);
        }
    }
    // ---- Stop, set apart
    ui.add_space(18.0);
    ui.separator();
    ui.add_space(6.0);
    let running = !matches!(state.as_str(), "idle" | "unknown");
    if Button::new("Stop").id_salt("plot-stop").variant(if running { ButtonVariant::DANGER } else { ButtonVariant::SECONDARY }).enabled(running).show(ui).clicked() {
        click = Some(Click::Stop);
    }
    muted(ui, "Stop moves nothing: the carriage stays where it stops.");
    ui.add_space(14.0);
    ui.horizontal(|ui| {
        let again = d.base.is_some() && !d.busy() && !matches!(d.queue, Queue::Estimating);
        if Button::new("Estimate again").id_salt("plot-estimate").enabled(again).show(ui).clicked() {
            click = Some(Click::Estimate);
        }
        if Button::new("Close").id_salt("plot-close").show(ui).clicked() {
            click = Some(Click::Close);
        }
    });
    if !d.log.is_empty() {
        ui.add_space(10.0);
        for entry in d.log.iter().rev().take(5).collect::<Vec<_>>().into_iter().rev() {
            Text::new(entry.clone()).shade(Shade::Muted).show(ui);
        }
    }
    // ---- the document's own settings, below the plot they shape
    ui.add_space(18.0);
    ui.separator();
    ui.add_space(6.0);
    if let Some(c) = document_section(ui, d, doc) {
        click = Some(c);
    }
    click
}

/// The Plot workspace over the whole body (Z7 B): the drawing with the pen on the stage, the column beside it.
/// Editing controls are gone until it is closed; it does not close while a job runs, so Stop stays on screen.
pub fn workspace(ui: &mut Ui, scene: &mut Scene) {
    let canvas_label = crate::timeline::plot_label(ui.ctx(), scene);
    let bed = (scene.plot.bed.width, scene.plot.bed.height);
    let portrait = scene.portrait;
    let doc = DocSettings { bed, plot_options: scene.plot_options.clone() };
    let pending = scene.worker.pending();
    let Some(dialog) = scene.plot_dialog.as_mut() else { return };
    dialog.receive();
    // A bed or option changed here: estimated again once the document has it (the request in flight answered).
    if dialog.settings_changed && pending == 0 && !dialog.busy() && !matches!(dialog.queue, Queue::Running(_)) {
        dialog.settings_changed = false;
        dialog.estimate_again();
    }
    let label = dialog.shown.as_ref().map_or(canvas_label, |s| s.label.clone());
    let full = ui.max_rect();
    let stage_rect = Rect::from_min_max(full.min, egui::pos2(full.max.x - COLUMN, full.max.y));
    let side = Rect::from_min_max(egui::pos2(full.max.x - COLUMN, full.min.y), full.max);
    stage(ui, stage_rect, dialog, bed, portrait, &label);
    ui.painter().rect_filled(side, 0.0, crate::look::Surfaces::of(ui.ctx()).panel);
    let mut inner = ui.new_child(egui::UiBuilder::new().max_rect(side.shrink2(vec2(16.0, 14.0))));
    let mut click = None;
    egui::ScrollArea::vertical().id_salt("plot-column").show(&mut inner, |ui| {
        ui.set_max_width(COLUMN - 32.0);
        click = column(ui, dialog, &label, &doc);
    });
    if ui.input(|i| i.key_pressed(egui::Key::Escape)) {
        click = click.or(Some(Click::Close));
    }
    let mut close = false;
    match click {
        Some(Click::StartEngine) => dialog.start_engine(),
        Some(Click::Pick(ref id)) => dialog.machine_call("Machine", "/api/backend/select", json!({"backend": id, "connect": false})),
        Some(Click::Connect) => dialog.machine_call("Connect", "/api/connect", json!({})),
        Some(Click::Disconnect) => dialog.machine_call("Disconnect", "/api/disconnect", json!({})),
        Some(Click::Choose(choice)) => dialog.choose(choice),
        Some(Click::Start) => {
            if let Queue::Ready(at) = dialog.queue {
                dialog.start(at);
            }
        }
        Some(Click::Pause) => dialog.control("Pause", "/api/plot/pause"),
        Some(Click::Resume) => dialog.control("Resume", "/api/plot/resume"),
        Some(Click::Stop) => {
            dialog.stop_sent = matches!(dialog.queue, Queue::Running(_));
            dialog.control("Stop", "/api/plot/stop");
        }
        Some(Click::Home) => dialog.machine_call("Return home", "/api/machine/goto", json!({"x": 0.0, "y": 0.0})),
        Some(Click::Estimate) => {
            dialog.log.clear();
            dialog.estimate_again();
        }
        Some(Click::Close) if dialog.busy() => dialog.say("A job is running: stop it before closing Plot."),
        Some(Click::Close) => close = true,
        Some(Click::Bed(..) | Click::Options(_)) => {}
        None => {}
    }
    match click {
        Some(Click::Bed(w, h)) => {
            dialog.settings_changed = true;
            scene.call("POST", "/api/project/bed", json!({"width": w, "height": h}), "bed", crate::server::Pick::Keep);
        }
        Some(Click::Options(options)) => {
            dialog.settings_changed = true;
            scene.call("PUT", "/api/project", json!({"plot_options": options}), "plot options", crate::server::Pick::Keep);
        }
        _ => {}
    }
    if close {
        scene.plot_dialog = None;
        scene.status = "Plot closed".into();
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
        let pass = |i: usize| Pass { pen_id: format!("p{i}"), name: format!("P{i}"), color: String::new(), target: format!("pen:p{i}"), body: Value::Null, job: Summary::default(), barrel: None, offset: None, strokes: Arc::new(Vec::new()) };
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
        Msg::Machine(json!({"type": "status", "job_state": state}), Instant::now())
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

    /// A state read asked while the pass ran can answer after the stream's idle (a slow engine: the poll, or the
    /// read after Stop). It must not bring "plotting" back: nothing would correct it once the queue halts and the poll
    /// stops, and Return home would stay disabled. A read asked after the idle is taken.
    #[test]
    fn a_state_read_older_than_the_streams_status_is_dropped() {
        let mut d = dialog(2);
        sent(&mut d, 0);
        let asked_before = Instant::now();
        feed(&mut d, vec![posted(0), job("started"), job("stopped"), status("idle")]);
        assert!(matches!(&d.queue, Queue::Halted(why) if why.contains("stopped")));
        assert!(d.homeable && !d.busy());
        feed(&mut d, vec![Msg::Polled(json!({"job_state": "plotting"}), asked_before)]);
        assert_eq!(d.job_state(), "idle", "an older read undid the stream's idle");
        assert!(!d.busy());
        feed(&mut d, vec![polled("plotting")]);
        assert_eq!(d.job_state(), "plotting", "a newer read is taken");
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
        Msg::Polled(json!({"job_state": state}), Instant::now())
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
