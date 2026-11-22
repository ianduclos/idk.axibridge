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
use std::sync::{Condvar, Mutex, OnceLock, PoisonError};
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
}

fn door() -> &'static Door {
    static DOOR: OnceLock<Door> = OnceLock::new();
    DOOR.get_or_init(|| Door { status: Mutex::new((Status::Off, None, None)), changed: Condvar::new(), io: Mutex::new(None) })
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
        set_status(Status::Down(why.clone()), None, None);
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
    let mut body = Vec::with_capacity(payload.len() + 64);
    put_str(&mut body, command);
    put_str(&mut body, &header.to_string());
    body.extend_from_slice(payload);
    let sent = pipe.stdin.write_all(&(body.len() as u64).to_le_bytes()).and_then(|_| pipe.stdin.write_all(&body)).and_then(|_| pipe.stdin.flush());
    let reply = sent.and_then(|_| {
        let mut n = [0u8; 8];
        pipe.stdout.read_exact(&mut n)?;
        let mut buf = vec![0u8; u64::from_le_bytes(n) as usize];
        pipe.stdout.read_exact(&mut buf)?;
        Ok(buf)
    });
    let buf = match reply {
        Ok(buf) => buf,
        Err(e) => {
            if let Some(mut gone) = io.take() {
                let _ = gone.child.kill();
                let _ = gone.child.wait();
            }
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
            set_status(Status::Down(why.clone()), None, None);
            return Err(why);
        }
    }
    exchange(&mut io, command, header, payload)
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

    /// The worker answers, generates a module the Rust engine lacks and refuses a bad one.
    /// Skipped when the checkout has no `.venv`.
    #[test]
    fn door_round_trip() {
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
}
