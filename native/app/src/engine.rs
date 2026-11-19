//! The Python engine this window talks to, under the same contract as `launch/axibridge_app.py`:
//!
//! * a server already listening on the port is attached to and left running on close;
//! * otherwise the pinned interpreter's server is started, bound to 127.0.0.1, and stopped when
//!   the window closes;
//! * an owned server is never stopped while a plot is running.

use serde_json::Value;
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::{Mutex, PoisonError};
use std::time::{Duration, Instant};

/// The user's port. Test runs pass `--port` and an isolated `AXIBRIDGE_CONFIG_DIR` instead.
pub const PORT: u16 = 2942;

/// The server this process started, if any. Global so every way out of the process can stop it.
static OWNED: Mutex<Option<Child>> = Mutex::new(None);

fn owned() -> std::sync::MutexGuard<'static, Option<Child>> {
    OWNED.lock().unwrap_or_else(PoisonError::into_inner)
}

/// The repository whose `.venv` and `axibridge` package the engine runs from: `AXIBRIDGE_REPO`,
/// else the checkout this binary was built in.
fn repo() -> PathBuf {
    match std::env::var_os("AXIBRIDGE_REPO") {
        Some(path) => PathBuf::from(path),
        None => PathBuf::from(concat!(env!("CARGO_MANIFEST_DIR"), "/../..")),
    }
}

fn request(method: &str, url: &str, timeout: Duration) -> Option<Value> {
    let agent = ureq::AgentBuilder::new().timeout(timeout).build();
    let request = agent.request(method, url);
    let response = if method == "GET" { request.call() } else { request.send_json(serde_json::json!({})) };
    response.ok()?.into_json().ok()
}

/// The server's `/api/state`, or `None` if nothing answers.
fn probe(base: &str, timeout: Duration) -> Option<Value> {
    request("GET", &format!("{base}/api/state"), timeout)
}

/// Attaches to the server on `port`, or starts one and waits until it answers. Returns its URL.
pub fn start(port: u16) -> Result<String, String> {
    let base = format!("http://127.0.0.1:{port}");
    if probe(&base, Duration::from_secs(1)).is_some() {
        return Ok(base);
    }
    let repo = repo();
    let python = repo.join(".venv/bin/python");
    if !python.exists() {
        return Err(format!("pinned interpreter not found: {}", python.display()));
    }
    let child = Command::new(&python)
        .args(["-m", "axibridge", "--host", "127.0.0.1", "--port", &port.to_string()])
        .current_dir(&repo)
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .map_err(|error| format!("could not start the engine: {error}"))?;
    *owned() = Some(child);
    let deadline = Instant::now() + Duration::from_secs(60);
    while Instant::now() < deadline {
        if let Some(child) = owned().as_mut()
            && let Ok(Some(status)) = child.try_wait()
        {
            *owned() = None;
            return Err(format!("the engine exited during startup ({status})"));
        }
        if probe(&base, Duration::from_millis(500)).is_some() {
            return Ok(base);
        }
        std::thread::sleep(Duration::from_millis(200));
    }
    stop();
    Err(format!("the engine did not come up on {base} within 60 s"))
}

/// Whether this process started the server it talks to.
pub fn owns() -> bool {
    owned().is_some()
}

/// Whether the machine is busy with a job. Unknown counts as idle, as in the web shell.
pub fn plot_running(base: &str) -> bool {
    let state = probe(base, Duration::from_secs(1));
    let job = state.as_ref().and_then(|state| state.get("machine")).and_then(|machine| machine.get("job_state"));
    job.is_some_and(|job| !job.is_null() && job.as_str() != Some("idle"))
}

/// Asks the server to make the latest kept project recoverable before the window goes.
pub fn checkpoint(base: &str) -> Result<(), String> {
    let url = format!("{base}/api/recovery/checkpoint");
    request("POST", &url, Duration::from_secs(30)).map(drop).ok_or_else(|| "the engine did not confirm a recovery checkpoint".to_owned())
}

/// Stops the owned server, if there is one: SIGTERM so it lifts the pen and frees the port, then
/// a kill if it has not gone in five seconds. Safe to call more than once.
pub fn stop() {
    let Some(mut child) = owned().take() else { return };
    // SAFETY: `kill` with a pid this process spawned and has not yet waited on.
    unsafe {
        libc::kill(child.id() as libc::pid_t, libc::SIGTERM);
    }
    let deadline = Instant::now() + Duration::from_secs(5);
    while Instant::now() < deadline {
        if matches!(child.try_wait(), Ok(Some(_))) {
            return;
        }
        std::thread::sleep(Duration::from_millis(50));
    }
    let _ = child.kill();
    let _ = child.wait();
}
