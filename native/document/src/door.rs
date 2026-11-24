//! The Python door (DOCUMENT.md section F): the worker `python -m axibridge.door`, started from
//! the repo's `.venv` the first time something needs a module the Rust engine lacks, and the
//! requests the document sends it. One worker per process, shared by everything in it; its
//! requests run one at a time, on the caller's thread (the document host, a bench's thread),
//! never on the UI thread, which only reads [`status`].
//!
//! The wire format is `axibridge/door.py`'s: `u64 length` + body each way; a request is
//! `str command | str header JSON | payload`, a reply `u8 status | str header JSON | payload`,
//! and the payload of `generate` and `apply` is the parity harness's `AXEN0001` request
//! (`axibridge_engine::io`), their reply's a doc in that same encoding: coordinates cross as raw
//! f64 bits.
//!
//! The worker is a child of this process and goes with it: it exits when its stdin closes
//! (this process ended, however) and when its parent changes. `AXIBRIDGE_NO_DOOR=1` keeps it
//! off (the check's "no Python" run); `AXIBRIDGE_REPO` names the checkout whose `.venv` and
//! `axibridge` package it runs from (default: the checkout this crate was built in).

use std::io::{BufReader, Read, Write};
use std::path::PathBuf;
use std::process::{Child, ChildStdin, ChildStdout, Command, Stdio};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Condvar, Mutex, OnceLock, PoisonError};
use std::thread::ThreadId;
use std::time::{Duration, Instant};

use axibridge_engine::io::{write_doc, Reader, MAGIC};
use axibridge_engine::geom::PathDocument;
use axibridge_engine::Path;
use serde_json::{json, Value};

/// Where the worker stands.
#[derive(Clone, Debug, PartialEq)]
pub enum Status {
    /// Never asked for.
    Off,
    /// Started, `hello` not answered yet.
    Starting,
    /// Answered `hello` and `catalog`.
    Up,
    /// Could not start, or stopped: why. Turned off and missing interpreters stay down;
    /// a worker that died is started again by the next request.
    Down(String),
}

struct Io {
    child: Child,
    stdin: ChildStdin,
    stdout: BufReader<ChildStdout>,
}

struct Door {
    status: Mutex<(Status, Option<Value>, Option<Value>)>,
    changed: Condvar,
    io: Mutex<Option<Io>>,
    /// The request on the wire: the thread that sent it and the worker's pid ([`interrupt`]).
    running: Mutex<Option<(ThreadId, u32)>>,
    /// The running request was interrupted on purpose: its broken pipe is no failure.
    interrupted: AtomicBool,
    /// The last progress frame of the request each thread has on the wire ([`progress`]).
    progress: Mutex<Vec<(ThreadId, Progress)>>,
}

/// A progress frame: what Python's `report_progress` said last of the request on the wire (`frac` none: a stage whose
/// share of the whole is unknown), and when it came.
#[derive(Clone, Debug, PartialEq)]
pub struct Progress {
    pub frac: Option<f64>,
    pub msg: String,
    pub at: Instant,
}

/// The last progress frame of the request `thread` has on the wire now, if Python has reported any (the web app's
/// bench status bar reads the same reports through `X-Axb-Task`). None once that request has answered.
pub fn progress(thread: ThreadId) -> Option<Progress> {
    let d = door();
    let all = d.progress.lock().unwrap_or_else(PoisonError::into_inner);
    all.iter().find(|(t, _)| *t == thread).map(|(_, p)| p.clone())
}

fn set_progress(thread: ThreadId, value: Option<Progress>) {
    let mut all = door().progress.lock().unwrap_or_else(PoisonError::into_inner);
    all.retain(|(t, _)| *t != thread);
    if let Some(p) = value {
        all.push((thread, p));
    }
}

fn door() -> &'static Door {
    static DOOR: OnceLock<Door> = OnceLock::new();
    DOOR.get_or_init(|| Door {
        status: Mutex::new((Status::Off, None, None)),
        changed: Condvar::new(),
        io: Mutex::new(None),
        running: Mutex::new(None),
        interrupted: AtomicBool::new(false),
        progress: Mutex::new(Vec::new()),
    })
}

/// What a request that [`interrupt`] stopped answers.
pub const INTERRUPTED: &str = "interrupted";

/// Stops the request `thread` has on the wire now, if any, by ending the worker: a request runs to its end inside
/// Python, so there is no gentler way. Only that thread's request is stopped (the worker is shared, and a document
/// resolve's request is never cut short); that request answers [`INTERRUPTED`], the door goes back to `Off`, and the
/// next request starts the worker again (about a second). Returns whether a request was stopped.
pub fn interrupt(thread: ThreadId) -> bool {
    let d = door();
    // Held until the kill is sent: `exchange` takes the request off the wire under the same lock (see there).
    let running = d.running.lock().unwrap_or_else(PoisonError::into_inner);
    let Some((owner, pid)) = *running else { return false };
    if owner != thread {
        return false;
    }
    d.interrupted.store(true, Ordering::SeqCst);
    Command::new("/bin/kill").args(["-KILL", &pid.to_string()]).stdout(Stdio::null()).stderr(Stdio::null()).status().is_ok_and(|s| s.success())
}

fn set_status(status: Status, hello: Option<Value>, catalog: Option<Value>) {
    let d = door();
    let mut s = d.status.lock().unwrap_or_else(PoisonError::into_inner);
    s.0 = status;
    if hello.is_some() {
        s.1 = hello;
    }
    if catalog.is_some() {
        s.2 = catalog;
    }
    d.changed.notify_all();
}

/// Where the worker stands now; never blocks on a request.
pub fn status() -> Status {
    door().status.lock().unwrap_or_else(PoisonError::into_inner).0.clone()
}

pub fn up() -> bool {
    status() == Status::Up
}

/// The worker's `hello` (Python build, `output_rev` of every module) and the seconds from
/// starting the process to its answer (`start_seconds`), once it is up.
pub fn hello() -> Option<Value> {
    door().status.lock().unwrap_or_else(PoisonError::into_inner).1.clone()
}

/// The worker's `catalog` (`/api/state`'s modules, fonts, the Gesture Studies library), once up.
pub fn catalog() -> Option<Value> {
    door().status.lock().unwrap_or_else(PoisonError::into_inner).2.clone()
}

/// Whether the worker has the source module `id` (false until it is up).
pub fn has_source(id: &str) -> bool {
    hello().and_then(|h| h.get("sources").and_then(Value::as_array).map(|a| a.iter().any(|x| x.as_str() == Some(id)))).unwrap_or(false)
}

/// A short phrase for a layer whose module only Python has, by the worker's state: what the
/// inspector and the status bar say.
pub fn waiting_note() -> String {
    match status() {
        Status::Up => "made in Python".into(),
        Status::Starting => "made in Python; Python is starting".into(),
        Status::Off => "waits for Python".into(),
        Status::Down(why) => format!("waits for Python ({why})"),
    }
}

fn disabled() -> bool {
    std::env::var_os("AXIBRIDGE_NO_DOOR").is_some_and(|v| !v.is_empty() && v != "0")
}

/// The checkout the worker runs from.
pub fn repo() -> PathBuf {
    match std::env::var_os("AXIBRIDGE_REPO") {
        Some(path) => PathBuf::from(path),
        None => PathBuf::from(concat!(env!("CARGO_MANIFEST_DIR"), "/../..")),
    }
}

/// Starts the worker in the background if it is not up or starting: returns at once.
pub fn start() {
    {
        let d = door();
        let mut s = d.status.lock().unwrap_or_else(PoisonError::into_inner);
        match &s.0 {
            Status::Starting | Status::Up => return,
            Status::Down(_) if disabled() => return,
            _ => {}
        }
        s.0 = Status::Starting;
    }
    let _ = std::thread::Builder::new().name("axdoc-door-start".into()).spawn(|| {
        let _ = launch();
    });
}

/// Starts the worker on this thread (under the request lock) and asks `hello` and `catalog`.
fn launch() -> Result<(), String> {
    let mut io = door().io.lock().unwrap_or_else(PoisonError::into_inner);
    if io.is_some() && up() {
        return Ok(());
    }
    set_status(Status::Starting, None, None);
    let result = launch_into(&mut io);
    if let Err(why) = &result {
        *io = None;
        set_status(down_or_off(why), None, None);
    }
    result
}

fn launch_into(io: &mut Option<Io>) -> Result<(), String> {
    if disabled() {
        return Err("Python is turned off (AXIBRIDGE_NO_DOOR)".into());
    }
    let repo = repo();
    let python = repo.join(".venv/bin/python");
    if !python.is_file() {
        return Err(format!("no Python at {}", python.display()));
    }
    if !repo.join("axibridge/door.py").is_file() {
        return Err(format!("no axibridge/door.py in {}", repo.display()));
    }
    let started = Instant::now();
    let mut child = Command::new(&python)
        .args(["-m", "axibridge.door"])
        .current_dir(&repo)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::inherit())
        .spawn()
        .map_err(|e| format!("{}: {e}", python.display()))?;
    let stdin = child.stdin.take().ok_or("no stdin")?;
    let stdout = BufReader::new(child.stdout.take().ok_or("no stdout")?);
    *io = Some(Io { child, stdin, stdout });
    let (mut hello, _) = exchange(io, "hello", &json!({}), &[])?;
    let seconds = started.elapsed().as_secs_f64();
    hello["start_seconds"] = json!(seconds);
    let (catalog, _) = exchange(io, "catalog", &json!({}), &[])?;
    eprintln!("axibridge: the Python door answered in {seconds:.2} s (pid {})", hello.get("pid").and_then(Value::as_u64).unwrap_or(0));
    set_status(Status::Up, Some(hello), Some(catalog));
    Ok(())
}

fn put_str(out: &mut Vec<u8>, s: &str) {
    out.extend_from_slice(&(s.len() as u32).to_le_bytes());
    out.extend_from_slice(s.as_bytes());
}

/// One request and its reply over `io`; a broken pipe drops the worker.
fn exchange(io: &mut Option<Io>, command: &str, header: &Value, payload: &[u8]) -> Result<(Value, Vec<u8>), String> {
    let Some(pipe) = io.as_mut() else { return Err("the Python door is not running".into()) };
    let d = door();
    let me = std::thread::current().id();
    *d.running.lock().unwrap_or_else(PoisonError::into_inner) = Some((me, pipe.child.id()));
    set_progress(me, None);
    // Every request asks for progress frames (status 2), interleaved before its reply; they land in [`progress`].
    let mut header = header.clone();
    if let Some(o) = header.as_object_mut() {
        o.insert("progress".into(), Value::Bool(true));
    }
    let mut body = Vec::with_capacity(payload.len() + 64);
    put_str(&mut body, command);
    put_str(&mut body, &header.to_string());
    body.extend_from_slice(payload);
    let sent = pipe.stdin.write_all(&(body.len() as u64).to_le_bytes()).and_then(|_| pipe.stdin.write_all(&body)).and_then(|_| pipe.stdin.flush());
    let reply = sent.and_then(|_| {
        loop {
            let mut n = [0u8; 8];
            pipe.stdout.read_exact(&mut n)?;
            let mut buf = vec![0u8; u64::from_le_bytes(n) as usize];
            pipe.stdout.read_exact(&mut buf)?;
            match progress_frame(&buf) {
                Some(p) => set_progress(me, Some(p)),
                None => return Ok(buf),
            }
        }
    });
    set_progress(me, None);
    // Off the wire, and whether [`interrupt`] ended the worker meanwhile: one step under the lock `interrupt` kills
    // under, so a kill is either seen here or never sent. A kill can land after the reply was read (a slow machine:
    // the request ended just as it was stopped). The worker is dead all the same: it is dropped now and the request
    // answers INTERRUPTED, as stopped. Kept, the dead worker failed the NEXT request ("the Python door stopped").
    let killed = {
        let mut running = d.running.lock().unwrap_or_else(PoisonError::into_inner);
        *running = None;
        d.interrupted.swap(false, Ordering::SeqCst)
    };
    let buf = match reply {
        Ok(buf) if !killed => buf,
        reply => {
            if let Some(mut gone) = io.take() {
                let _ = gone.child.kill();
                let _ = gone.child.wait();
            }
            if killed {
                set_status(Status::Off, None, None);
                return Err(INTERRUPTED.into());
            }
            let e = reply.err().map(|e| e.to_string()).unwrap_or_default();
            let why = format!("the Python door stopped ({e})");
            set_status(Status::Down(why.clone()), None, None);
            return Err(why);
        }
    };
    if buf.len() < 5 {
        return Err("door reply: truncated".into());
    }
    let status = buf[0];
    let n = u32::from_le_bytes(buf[1..5].try_into().unwrap()) as usize;
    let text = buf.get(5..5 + n).ok_or("door reply: truncated")?;
    let head: Value = serde_json::from_slice(text).map_err(|e| format!("door reply: {e}"))?;
    let rest = buf[5 + n..].to_vec();
    if status != 0 {
        return Err(head.get("error").and_then(Value::as_str).unwrap_or("the Python door refused the request").to_string());
    }
    Ok((head, rest))
}

/// A reply body that is a progress frame (status 2: `{frac, msg}`), read as one.
fn progress_frame(buf: &[u8]) -> Option<Progress> {
    if buf.first() != Some(&2) || buf.len() < 5 {
        return None;
    }
    let n = u32::from_le_bytes(buf[1..5].try_into().ok()?) as usize;
    let head: Value = serde_json::from_slice(buf.get(5..5 + n)?).ok()?;
    Some(Progress { frac: head.get("frac").and_then(Value::as_f64), msg: head.get("msg").and_then(Value::as_str).unwrap_or("").to_owned(), at: Instant::now() })
}

/// A request, starting the worker first when it is off or died (waiting for it when another
/// thread is starting it, up to `wait`).
fn call(command: &str, header: &Value, payload: &[u8], wait: Duration) -> Result<(Value, Vec<u8>), String> {
    let d = door();
    {
        let deadline = Instant::now() + wait;
        let mut s = d.status.lock().unwrap_or_else(PoisonError::into_inner);
        while s.0 == Status::Starting {
            let left = deadline.saturating_duration_since(Instant::now());
            if left.is_zero() {
                return Err("Python is still starting".into());
            }
            s = d.changed.wait_timeout(s, left).unwrap_or_else(PoisonError::into_inner).0;
        }
    }
    let mut io = d.io.lock().unwrap_or_else(PoisonError::into_inner);
    if io.is_none() {
        if disabled() {
            let why = "Python is turned off (AXIBRIDGE_NO_DOOR)".to_string();
            set_status(Status::Down(why.clone()), None, None);
            return Err(why);
        }
        set_status(Status::Starting, None, None);
        if let Err(why) = launch_into(&mut io) {
            *io = None;
            // An interrupt that lands while the worker is still starting (its hello) is a stopped request, not a
            // broken door: back to Off, so the next request simply starts Python again.
            set_status(down_or_off(&why), None, None);
            return Err(why);
        }
    }
    exchange(&mut io, command, header, payload)
}

/// The door after a start that failed: a start [`interrupt`] stopped (Cancel while Python was still starting) leaves
/// it `Off`, so the next request starts it again; anything else is `Down` with the reason.
fn down_or_off(why: &str) -> Status {
    if why == INTERRUPTED { Status::Off } else { Status::Down(why.to_owned()) }
}

/// How long a request waits for a worker another thread is starting.
const START_WAIT: Duration = Duration::from_secs(60);

/// What `generate` returns.
#[derive(Clone, Debug)]
pub struct Generated {
    /// The params as stored (with `keep`: seed rolled, `complete_params` applied).
    pub params: Value,
    pub doc: PathDocument,
    pub rev: i64,
    /// With `keep`: the new layer's opening transform (`Session._placement_transform`) and
    /// `frame_follow`.
    pub transform: Option<Value>,
    pub frame_follow: Option<bool>,
    /// Without `keep`, the source's preview report, where it has one: `styles` (runs of paths and their ink) and
    /// `extra` (Gesture Studies: each measuring device's run, the measurement roles).
    pub styles: Option<Value>,
    pub extra: Option<Value>,
}

/// What a generation asks besides module and params.
#[derive(Clone, Debug, Default)]
pub struct GenOptions {
    /// As a kept layer: `complete_params`, and unless `no_roll` / `no_placement` the seed roll
    /// and the opening placement (a regenerate completes only).
    pub keep: bool,
    pub no_roll: bool,
    pub no_placement: bool,
    /// The project's view, for the placement.
    pub view: String,
    /// The layer's `frame_offset`, folded into the time axis.
    pub frame_offset: f64,
    /// Asset name -> file path.
    pub assets: Option<serde_json::Map<String, Value>>,
}

fn source_request(module: &str, params: &Value) -> Vec<u8> {
    let mut out = Vec::new();
    out.extend_from_slice(MAGIC);
    out.push(0);
    put_str(&mut out, module);
    put_str(&mut out, &params.to_string());
    put_str(&mut out, "");
    write_doc(&mut out, &PathDocument { layers: Vec::new(), width: None, height: None, source: String::new() });
    out
}

/// `generate {module, params, keep, ...}` through the worker.
pub fn generate(module: &str, params: &Value, options: &GenOptions) -> Result<Generated, String> {
    let mut header = json!({"keep": options.keep, "roll": options.keep && !options.no_roll, "placement": options.keep && !options.no_placement,
                            "view": options.view, "frame_offset": options.frame_offset});
    if let Some(assets) = &options.assets {
        header["assets"] = Value::Object(assets.clone());
    }
    let (head, rest) = call("generate", &header, &source_request(module, params), START_WAIT)?;
    let doc = axibridge_engine::io::read_doc(&mut Reader::new(&rest))?;
    Ok(Generated {
        params: head.get("params").cloned().unwrap_or_else(|| params.clone()),
        doc,
        rev: head.get("rev").and_then(Value::as_i64).unwrap_or(1),
        transform: head.get("transform").cloned(),
        frame_follow: head.get("frame_follow").and_then(Value::as_bool),
        styles: head.get("styles").cloned(),
        extra: head.get("extra").cloned(),
    })
}

/// What `keep_group` returns: Python's group, its layers in drawing order with their source geometry, the layers' ids
/// in the order Python made them, and the pens they use.
#[derive(Clone, Debug, Default)]
pub struct KeptGroup {
    pub group: Value,
    pub layers: Vec<(Value, Vec<Path>)>,
    pub minted: Vec<String>,
    /// Pens the keep added to the machine's library: their ids were minted before the group's.
    pub pens_minted: usize,
    /// The pens the group uses that the machine's library lacks (the door stores nothing): the app stores them as its
    /// Pens editor does.
    pub pens_new: Vec<Value>,
    pub pens_used: serde_json::Map<String, Value>,
    pub rev: i64,
}

/// `keep_group {params, view, assets}`: `Session.keep_gesture_study_group` through the worker.
pub fn keep_group(params: &Value, view: &str, assets: Option<&serde_json::Map<String, Value>>) -> Result<KeptGroup, String> {
    kept_group("keep_group", params, view, assets)
}

/// `keep_synthesis {params, view, assets}`: `Session.keep_synthesis` (a new group) through the worker.
pub fn keep_synthesis(params: &Value, view: &str, assets: Option<&serde_json::Map<String, Value>>) -> Result<KeptGroup, String> {
    kept_group("keep_synthesis", params, view, assets)
}

/// `synthesis {op, body}`: one of the Synthesis bench's score operations (`/api/synthesis/*`: `catalogue`, `start`,
/// `compose`, `recompose`, `lock`, `unlock`, `hold`, `validate`), its answer as that route answers.
pub fn synthesis(op: &str, body: &Value) -> Result<Value, String> {
    let (head, _) = call("synthesis", &json!({"op": op, "body": body}), &[], START_WAIT)?;
    Ok(head)
}

/// `mosca {op, ...}`: the Mosca recording bench's reads (`recordings`, `prepare {id}`, `info {recording}`), answered as
/// `/api/mosca/*` answers them. `assets` (name -> file) lets the worker read a recording it has not prepared itself.
pub fn mosca(op: &str, args: &Value, assets: Option<&serde_json::Map<String, Value>>) -> Result<Value, String> {
    let mut header = args.clone();
    if !header.is_object() {
        header = json!({});
    }
    header["op"] = json!(op);
    if let Some(a) = assets {
        header["assets"] = Value::Object(a.clone());
    }
    let (head, _) = call("mosca", &header, &[], START_WAIT)?;
    Ok(head)
}

/// `linedraw {op, ...args, assets}`: the Linedraw v3 bench's jobs, as `/api/linedraw/*` answers them: `status`,
/// `start {params, operation, revision}`, `get {id}`, `cancel {id}`. A job runs on its own thread inside the worker,
/// so each request answers at once; `cancel` stops one cooperatively (its model process group ends with it), which a
/// [`interrupt`] of the worker could not do.
pub fn linedraw(op: &str, args: &Value, assets: Option<&serde_json::Map<String, Value>>) -> Result<Value, String> {
    let mut header = json!({"op": op});
    if let (Some(h), Some(a)) = (header.as_object_mut(), args.as_object()) {
        for (k, v) in a {
            h.insert(k.clone(), v.clone());
        }
    }
    if let Some(a) = assets {
        header["assets"] = Value::Object(a.clone());
    }
    let (head, _) = call("linedraw", &header, &[], START_WAIT)?;
    Ok(head)
}

/// `mosca {op: "bytes", recording}`: a recording the worker has prepared (or holds as an asset), as its compact NPZ
/// bytes: what a kept Mosca layer stores beside it.
pub fn mosca_bytes(recording: &str, assets: Option<&serde_json::Map<String, Value>>) -> Result<Vec<u8>, String> {
    let mut header = json!({"op": "bytes", "recording": recording});
    if let Some(a) = assets {
        header["assets"] = Value::Object(a.clone());
    }
    let (_, rest) = call("mosca", &header, &[], START_WAIT)?;
    Ok(rest)
}

fn kept_group(command: &str, params: &Value, view: &str, assets: Option<&serde_json::Map<String, Value>>) -> Result<KeptGroup, String> {
    let mut header = json!({"params": params, "view": view});
    if let Some(a) = assets {
        header["assets"] = Value::Object(a.clone());
    }
    let (head, rest) = call(command, &header, &[], START_WAIT)?;
    let doc = axibridge_engine::io::read_doc(&mut Reader::new(&rest))?;
    let layers: Vec<Value> = head.get("layers").and_then(Value::as_array).cloned().unwrap_or_default();
    if layers.len() != doc.layers.len() {
        return Err("door reply: the group's layers and geometry differ in number".into());
    }
    Ok(KeptGroup {
        group: head.get("group").cloned().unwrap_or(Value::Null),
        layers: layers.into_iter().zip(doc.layers.into_iter().map(|l| l.paths)).collect(),
        minted: head.get("minted").and_then(Value::as_array).map(|a| a.iter().filter_map(|v| v.as_str().map(String::from)).collect()).unwrap_or_default(),
        pens_minted: head.get("pens_minted").and_then(Value::as_u64).unwrap_or(0) as usize,
        pens_new: head.get("pens_new").and_then(Value::as_array).cloned().unwrap_or_default(),
        pens_used: head.get("pens_used").and_then(Value::as_object).cloned().unwrap_or_default(),
        rev: head.get("rev").and_then(Value::as_i64).unwrap_or(1),
    })
}

/// `apply {effect, params, ctx, paths}`: one effect step through the worker.
pub fn apply(effect: &str, params: &Value, ctx: &Value, paths: &[Path], assets: Option<&serde_json::Map<String, Value>>) -> Result<Vec<Path>, String> {
    let mut out = Vec::new();
    out.extend_from_slice(MAGIC);
    out.push(1);
    put_str(&mut out, effect);
    put_str(&mut out, &params.to_string());
    put_str(&mut out, &ctx.to_string());
    let input = PathDocument { layers: vec![axibridge_engine::geom::Layer::new(0, "", "", paths.to_vec())], width: None, height: None, source: String::new() };
    write_doc(&mut out, &input);
    let header = match assets {
        Some(a) => json!({"assets": a}),
        None => json!({}),
    };
    let (_, rest) = call("apply", &header, &out, START_WAIT)?;
    let doc = axibridge_engine::io::read_doc(&mut Reader::new(&rest))?;
    Ok(doc.layers.into_iter().flat_map(|l| l.paths).collect())
}

/// `placement_frame {module, params}`: the source's declared physical frame (width, height) in
/// mm, or none.
pub fn placement_frame(module: &str, params: &Value) -> Result<Option<(f64, f64)>, String> {
    let (head, _) = call("placement_frame", &json!({"module": module, "params": params}), &[], START_WAIT)?;
    Ok(head.get("frame").and_then(Value::as_array).and_then(|a| Some((a.first()?.as_f64()?, a.get(1)?.as_f64()?))))
}

/// `frames {paths, frames, start, every}`: a frame sequence's frames as `POST /api/assets/sequence` makes them (one
/// video decoded, or several images, the frames chosen, each re-encoded as JPEG), read from files; returns the bytes.
pub fn frames(paths: &[std::path::PathBuf], frames: Option<i64>, start: i64, every: Option<i64>) -> Result<Vec<Vec<u8>>, String> {
    let header = json!({"paths": paths, "frames": frames, "start": start, "every": every});
    let (head, data) = call("frames", &header, &[], START_WAIT)?;
    let sizes = head.get("sizes").and_then(Value::as_array).ok_or("the Python door gave no frame sizes")?;
    let mut out = Vec::new();
    let mut at = 0usize;
    for s in sizes {
        let n = s.as_u64().ok_or("a frame size")? as usize;
        out.push(data.get(at..at + n).ok_or("the Python door's frames are shorter than it said")?.to_vec());
        at += n;
    }
    Ok(out)
}

/// `complete_effect {effect, params, previous}`: a kept effect step's params as Python completes them.
pub fn complete_effect(effect: &str, params: &Value, previous: &Value) -> Result<Value, String> {
    let (head, _) = call("complete_effect", &json!({"effect": effect, "params": params, "previous": previous}), &[], START_WAIT)?;
    Ok(head.get("params").cloned().unwrap_or(Value::Null))
}

/// Asks the worker to go and waits a moment for it; kills it if it does not.
pub fn stop() {
    let d = door();
    let mut io = match d.io.try_lock() {
        Ok(io) => io,
        // A request is running: closing our end of its pipes ends it once it answers.
        Err(_) => return,
    };
    if let Some(mut gone) = io.take() {
        drop(gone.stdin);
        let deadline = Instant::now() + Duration::from_secs(2);
        while Instant::now() < deadline {
            if let Ok(Some(_)) = gone.child.try_wait() {
                set_status(Status::Off, None, None);
                return;
            }
            std::thread::sleep(Duration::from_millis(20));
        }
        let _ = gone.child.kill();
        let _ = gone.child.wait();
    }
    set_status(Status::Off, None, None);
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The worker is one per process: its tests take turns.
    static SERIAL: Mutex<()> = Mutex::new(());

    /// The worker answers, generates a module the Rust engine lacks and refuses a bad one.
    /// Skipped when the checkout has no `.venv`.
    #[test]
    fn door_round_trip() {
        let _turn = SERIAL.lock().unwrap_or_else(PoisonError::into_inner);
        if !repo().join(".venv/bin/python").is_file() || disabled() {
            eprintln!("no .venv: skipped");
            return;
        }
        std::env::set_var("AXIBRIDGE_CONFIG_DIR", std::env::temp_dir().join(format!("axdoc-door-test-{}", std::process::id())));
        let g = generate("magnetic_field", &json!({"seed": 7}), &GenOptions { keep: true, view: "landscape".into(), ..Default::default() }).expect("generate");
        assert!(g.doc.layers.iter().map(|l| l.paths.len()).sum::<usize>() > 0);
        assert!(g.transform.is_some());
        assert_eq!(status(), Status::Up);
        assert!(hello().unwrap()["start_seconds"].as_f64().unwrap() > 0.0);
        assert!(generate("no_such_module", &json!({}), &GenOptions::default()).unwrap_err().contains("no_such_module"));
        // One effect step: Python's smoothen on a square.
        let square = vec![Path { points: vec![(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0), (0.0, 0.0)], filled: false }];
        let out = apply("smoothen", &json!({}), &json!({"layer_id": "x"}), &square, None).expect("apply");
        assert!(!out.is_empty());
        stop();
        assert_eq!(status(), Status::Off);
    }

    /// The Linedraw v3 bench's jobs answer through the door: the models' readiness (none configured in an isolated
    /// config), a job refused without an image, an unknown job expired. Skipped without `.venv`.
    #[test]
    fn linedraw_jobs_answer_through_the_door() {
        let _turn = SERIAL.lock().unwrap_or_else(PoisonError::into_inner);
        if !repo().join(".venv/bin/python").is_file() || disabled() {
            eprintln!("no .venv: skipped");
            return;
        }
        std::env::set_var("AXIBRIDGE_CONFIG_DIR", std::env::temp_dir().join(format!("axdoc-door-linedraw-{}", std::process::id())));
        let s = linedraw("status", &json!({}), None).expect("status");
        assert_eq!(s["available"], json!(false));
        assert!(s["detail"].as_str().unwrap().contains("not configured"), "{s}");
        let e = linedraw("start", &json!({"params": {"image": ""}, "operation": "render"}), None).unwrap_err();
        assert!(e.contains("Select an uploaded image first"), "{e}");
        assert_eq!(linedraw("get", &json!({"id": "nope"}), None).unwrap_err(), "Drawing job expired");
        assert!(linedraw("dance", &json!({}), None).unwrap_err().contains("unknown linedraw op"));
        stop();
    }

    /// A request that Python reports progress for (the Magnetic field traces its field) shows its frames in
    /// `progress` while it runs, from its own thread only, and none once it has answered. Skipped without `.venv`.
    #[test]
    fn progress_frames_reach_the_caller() {
        let _turn = SERIAL.lock().unwrap_or_else(PoisonError::into_inner);
        if !repo().join(".venv/bin/python").is_file() || disabled() {
            eprintln!("no .venv: skipped");
            return;
        }
        std::env::set_var("AXIBRIDGE_CONFIG_DIR", std::env::temp_dir().join(format!("axdoc-door-progress-{}", std::process::id())));
        let _ = generate("magnetic_field", &json!({"seed": 2}), &GenOptions::default());
        let worker = std::thread::spawn(|| generate("magnetic_field", &json!({"seed": 31}), &GenOptions::default()).map(|_| ()));
        let id = worker.thread().id();
        let mut seen: Vec<Progress> = Vec::new();
        while !worker.is_finished() {
            if let Some(p) = progress(id) {
                if seen.last() != Some(&p) {
                    seen.push(p);
                }
            }
            std::thread::sleep(Duration::from_millis(5));
        }
        worker.join().unwrap().expect("the field draws");
        assert!(!seen.is_empty(), "no progress frame reached the caller");
        assert!(seen.iter().any(|p| !p.msg.is_empty()), "frames without a message: {seen:?}");
        assert!(progress(std::thread::current().id()).is_none(), "another thread's progress leaked");
        assert!(progress(id).is_none(), "progress kept after the reply");
        stop();
    }

    /// `interrupt` stops a long request of the thread named, at once, and only that thread's: the request answers
    /// `INTERRUPTED`, the door goes back to `Off`, and the next request starts Python again. Skipped without `.venv`.
    #[test]
    fn interrupt_stops_a_long_request() {
        let _turn = SERIAL.lock().unwrap_or_else(PoisonError::into_inner);
        if !repo().join(".venv/bin/python").is_file() || disabled() {
            eprintln!("no .venv: skipped");
            return;
        }
        std::env::set_var("AXIBRIDGE_CONFIG_DIR", std::env::temp_dir().join(format!("axdoc-door-interrupt-{}", std::process::id())));
        let studies = crate::door::catalog().or_else(|| {
            let _ = generate("magnetic_field", &json!({"seed": 1}), &GenOptions::default());
            crate::door::catalog()
        });
        let shape = studies.unwrap()["gesture_studies"]["studies"].as_array().unwrap().iter().find(|s| s["id"] == "shape_atlas").cloned().unwrap();
        let mut shape = shape;
        for extra in ["builtin", "defaults"] {
            shape.as_object_mut().unwrap().remove(extra);
        }
        let worker = std::thread::spawn(move || {
            let t = Instant::now();
            let got = generate("gesture_studies", &json!({"study": shape, "values": {}}), &GenOptions::default());
            (got.map(|_| ()), t.elapsed())
        });
        std::thread::sleep(Duration::from_millis(1500));
        assert!(!interrupt(std::thread::current().id()), "another thread's request was stopped");
        // The request is in flight only once the worker process is up, which takes seconds on a loaded machine:
        // ask until the interrupt lands, rather than trusting a fixed pause.
        let asked = Instant::now();
        let mut stopped = interrupt(worker.thread().id());
        while !stopped && asked.elapsed() < Duration::from_secs(30) && !worker.is_finished() {
            std::thread::sleep(Duration::from_millis(100));
            stopped = interrupt(worker.thread().id());
        }
        assert!(stopped, "the running request was not stopped");
        let (got, took) = worker.join().unwrap();
        assert_eq!(got.unwrap_err(), INTERRUPTED);
        assert!(took < Duration::from_secs(40), "the stopped request took {took:?}");
        // Off, unless another test's request (the worker is one per process) has started it again since: never Down.
        assert!(!matches!(status(), Status::Down(_)), "an interrupt left the door down: {:?}", status());
        let again = generate("magnetic_field", &json!({"seed": 7}), &GenOptions::default()).expect("the door starts again");
        assert!(again.doc.layers.iter().map(|l| l.paths.len()).sum::<usize>() > 0);
        stop();
    }
}
