//! The Python engine this window talks to, under the same contract as `launch/axibridge_app.py`:
//!
//! * a server already listening on the port is attached to and left running on close;
//! * otherwise the pinned interpreter's server is started, bound to 127.0.0.1, and stopped when
//!   the window closes;
//! * an owned server is never stopped while a plot is running.
//!
//! An owned server also goes when this process goes some other way. SIGTERM, SIGINT and SIGHUP stop it
//! ([`stop_on_signals`]). And it watches a pipe from this process on its stdin: when this process ends however it
//! ends (a SIGKILL included), the kernel closes the pipe and the server stops itself with SIGTERM, its own clean way
//! out, once no plot is running ([`GUARD`]). Only a server this process started is ever stopped.

use serde_json::Value;
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::{Mutex, PoisonError};
use std::sync::atomic::{AtomicI32, Ordering};
use std::time::{Duration, Instant};

/// The user's port. Test runs pass `--port` and an isolated `AXIBRIDGE_CONFIG_DIR` instead.
pub const PORT: u16 = 2942;

/// The server this process started, if any. Global so every way out of the process can stop it.
static OWNED: Mutex<Option<Child>> = Mutex::new(None);
/// The URL of the server this process started.
static OWNED_BASE: Mutex<Option<String>> = Mutex::new(None);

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

/// What the pinned interpreter runs in place of `-m axibridge`: the same module as `__main__`, after a thread that
/// waits for its stdin to close (this process ending), then for any plot to finish (the server's own `job_state`;
/// unknown counts as idle, as in `plot_running`), and then sends the server SIGTERM. The command line keeps `--host`
/// and `--port`, so `ps` still shows which server it is.
const GUARD: &str = "# axibridge engine started by the native app: stops when the app's pipe closes, once no plot runs
import json, os, runpy, signal, sys, threading, time, urllib.request
def _plotting(port):
    try:
        with urllib.request.urlopen(f'http://127.0.0.1:{port}/api/state', timeout=2) as answer:
            job = (json.load(answer).get('machine') or {}).get('job_state')
    except Exception:
        return False
    return job is not None and job != 'idle'
def _watch(port):
    try:
        sys.stdin.buffer.read()
    finally:
        while _plotting(port):
            time.sleep(2)
        os.kill(os.getpid(), signal.SIGTERM)
_port = sys.argv[sys.argv.index('--port') + 1]
threading.Thread(target=_watch, args=(_port,), name='parent-watch', daemon=True).start()
sys.argv = ['axibridge'] + sys.argv[1:]
runpy.run_module('axibridge', run_name='__main__', alter_sys=True)
";

/// Attaches to the server on `port`, or starts one and waits until it answers. Returns its URL. A server started
/// here connects an AxiDraw it finds on USB by itself, as AxiBridge.app's does (engine mode).
pub fn start(port: u16) -> Result<String, String> {
    start_with(port, true)
}

/// The Plot workspace's Start the engine (Z11 B): as [`start`], but a server started here does not connect anything
/// by itself (`AXIBRIDGE_NO_AUTOCONNECT=1`): connecting is a second, visible step on the plot surface.
pub fn start_quiet(port: u16) -> Result<String, String> {
    start_with(port, false)
}

/// The pinned interpreter running the guarded server on `port`; without `autoconnect` it connects nothing by itself.
fn command(python: &std::path::Path, repo: &std::path::Path, port: u16, autoconnect: bool) -> Command {
    let mut command = Command::new(python);
    if !autoconnect {
        command.env("AXIBRIDGE_NO_AUTOCONNECT", "1");
    }
    command.args(["-c", GUARD, "--host", "127.0.0.1", "--port", &port.to_string()]).current_dir(repo);
    command
}

fn start_with(port: u16, autoconnect: bool) -> Result<String, String> {
    let base = format!("http://127.0.0.1:{port}");
    if probe(&base, Duration::from_secs(1)).is_some() {
        return Ok(base);
    }
    let repo = repo();
    let python = repo.join(".venv/bin/python");
    if !python.exists() {
        return Err(format!("pinned interpreter not found: {}", python.display()));
    }
    let child = command(&python, &repo, port, autoconnect)
        // The write end stays in the `Child` this process keeps until it stops the server, or dies.
        .stdin(Stdio::piped())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .map_err(|error| format!("could not start the engine: {error}"))?;
    *owned() = Some(child);
    *OWNED_BASE.lock().unwrap_or_else(PoisonError::into_inner) = Some(base.clone());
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

/// The port the engine is found or started on (`--port`, else the user port), for the Plot dialog.
static APP_PORT: std::sync::atomic::AtomicU16 = std::sync::atomic::AtomicU16::new(PORT);

pub fn set_port(port: u16) {
    APP_PORT.store(port, Ordering::SeqCst);
}

pub fn port() -> u16 {
    APP_PORT.load(Ordering::SeqCst)
}

/// The URL of the engine on `port` if one answers now; never starts one.
pub fn attached(port: u16) -> Option<String> {
    let base = format!("http://127.0.0.1:{port}");
    probe(&base, Duration::from_secs(2)).map(|_| base)
}

/// The URL of the server this process started, while it runs.
pub fn owned_base() -> Option<String> {
    if !owns() {
        return None;
    }
    OWNED_BASE.lock().unwrap_or_else(PoisonError::into_inner).clone()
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
    checkpoint_within(base, Duration::from_secs(30))
}

fn checkpoint_within(base: &str, timeout: Duration) -> Result<(), String> {
    let url = format!("{base}/api/recovery/checkpoint");
    request("POST", &url, timeout).map(drop).ok_or_else(|| "the engine did not confirm a recovery checkpoint".to_owned())
}

/// The write end of the pipe the signal handler wakes the signal thread through.
static SIGNALLED: AtomicI32 = AtomicI32::new(-1);

/// Document mode: the open document's host, for the signal thread's recovery point.
static DOCUMENT: Mutex<Option<axibridge_document::host::Remote>> = Mutex::new(None);

/// Names the document host a signal writes a recovery point through (`None` in engine mode).
pub fn set_document(remote: Option<axibridge_document::host::Remote>) {
    *DOCUMENT.lock().unwrap_or_else(PoisonError::into_inner) = remote;
}

extern "C" fn on_signal(signal: libc::c_int) {
    let byte = signal as u8;
    // SAFETY: write(2) is async-signal-safe; the descriptor is the pipe's write end, open for the process's life.
    unsafe {
        libc::write(SIGNALLED.load(Ordering::Relaxed), (&raw const byte).cast(), 1);
    }
}

/// SIGTERM, SIGINT and SIGHUP end the process the way a close does, without asking: in document mode the document's
/// unkept work gets a recovery point (`Remote::checkpoint`); an owned server is checkpointed for recovery and stopped
/// (left running while a plot is, as a close would refuse); then the process exits with the signal's status. The
/// handler only writes to a pipe; a thread does the rest. Call once, early in `main`.
pub fn stop_on_signals() {
    let mut ends = [0 as libc::c_int; 2];
    // SAFETY: plain pipe and fcntl calls on descriptors this function owns.
    unsafe {
        if libc::pipe(ends.as_mut_ptr()) != 0 {
            return;
        }
        for end in ends {
            libc::fcntl(end, libc::F_SETFD, libc::FD_CLOEXEC);
        }
    }
    SIGNALLED.store(ends[1], Ordering::Relaxed);
    let reader = ends[0];
    let spawned = std::thread::Builder::new().name("signals".into()).spawn(move || {
        let mut byte = 0u8;
        loop {
            // SAFETY: reading one byte into a local from the pipe's read end.
            let read = unsafe { libc::read(reader, (&raw mut byte).cast(), 1) };
            if read == 1 {
                break;
            }
            if read < 0 && std::io::Error::last_os_error().kind() == std::io::ErrorKind::Interrupted {
                continue;
            }
            return;
        }
        let document = DOCUMENT.lock().unwrap_or_else(PoisonError::into_inner).clone();
        if let Some(remote) = document {
            if let Err(error) = remote.checkpoint(Duration::from_secs(10)) {
                eprintln!("axibridge-native: signal {byte}: no recovery point: {error}");
            }
        }
        if owns() {
            let base = OWNED_BASE.lock().unwrap_or_else(PoisonError::into_inner).clone();
            match base {
                // The server sees its pipe close and stops itself once the plot is done.
                Some(base) if plot_running(&base) => eprintln!("axibridge-native: signal {byte}: a plot is running; the engine on {base} stops when it ends"),
                Some(base) => {
                    let _ = checkpoint_within(&base, Duration::from_secs(3));
                    stop();
                }
                None => stop(),
            }
        }
        std::process::exit(128 + i32::from(byte));
    });
    if spawned.is_err() {
        return;
    }
    for signal in [libc::SIGTERM, libc::SIGINT, libc::SIGHUP] {
        // SAFETY: installs a handler that only calls write(2); SA_RESTART keeps other threads' calls going.
        unsafe {
            let mut action: libc::sigaction = std::mem::zeroed();
            action.sa_sigaction = on_signal as *const () as usize;
            action.sa_flags = libc::SA_RESTART;
            libc::sigemptyset(&mut action.sa_mask);
            libc::sigaction(signal, &action, std::ptr::null_mut());
        }
    }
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

#[cfg(test)]
mod tests {
    use super::command;
    use std::ffi::OsStr;
    use std::path::Path;

    /// Z11 B: the Plot workspace's Start the engine starts one that connects nothing by itself; engine mode's start
    /// keeps AxiBridge.app's auto-connect.
    #[test]
    fn a_quiet_start_turns_the_autoconnect_off() {
        let no = |autoconnect| command(Path::new("python"), Path::new("."), 1, autoconnect).get_envs().any(|(k, v)| k == OsStr::new("AXIBRIDGE_NO_AUTOCONNECT") && v == Some(OsStr::new("1")));
        assert!(no(false));
        assert!(!no(true));
    }
}
