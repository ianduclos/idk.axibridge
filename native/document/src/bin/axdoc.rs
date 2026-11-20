//! `axdoc`: the document crate's command line.
//!
//!   axdoc replay SCRIPT FOLDER [--pens PENS_JSON] [--resolve] [--pin] [--budget-points N] [--with-history]
//!       Imports the old project FOLDER (read only), replays the edit script SCRIPT (a JSON
//!       list of operations, `replay::apply`'s vocabulary), and prints one JSON line per step,
//!       step 0 being the import: `{step, op, ok, error, rev, can_undo, can_redo, project,
//!       geometry: {id: sha}, resolved: {id: sha} | {"unsupported": [...]} | null}`.
//!       `--pin` uses the parity harness's id and seed sequences; `--budget-points` measures the
//!       undo budget in points as Python does; `--with-history` puts the folder's stored
//!       `history/undo_*.json` below the undo stack first, as Python's load does. Driven by
//!       `parity/docops.py` and `parity/oldhistory.py`.
//!   axdoc resolve FOLDER [--fast] [--pens PENS_JSON]
//!       Imports and resolves once through the document: per layer, points and sha.
//!
//! The file (DOCUMENT.md D, stage 2):
//!
//!   axdoc save SRC PACKAGE [--script S] [--pens F] [--no-resolve] [--fast] [--keep-resolved]
//!              [--export-before FILE] [--announce] [--with-history]
//!       SRC is an old project folder (imported, read only) or a package (read). Applies the
//!       edit script S, resolves (exact unless --fast; --no-resolve keeps no drawing,
//!       --keep-resolved keeps the drawing SRC's package holds), writes PACKAGE (created or
//!       saved over). --export-before writes `export-state` of the document as it is before
//!       the write; --announce prints `writing` and flushes just before the write starts (the
//!       kill loop times its kill from that line); --with-history puts an old folder's stored
//!       history below the undo stack first. Prints one JSON line of timings.
//!   axdoc info PACKAGE         layers, sizes, versions
//!   axdoc verify PACKAGE       every piece against its name, every reference; exit 1 on a problem
//!   axdoc cat PIECE_FILE [--json|--svg] | axdoc cat PACKAGE HASH [--json|--svg]
//!       A piece: geometry as JSON or SVG, a JSON piece pretty, other pieces' size and kind.
//!   axdoc export-state PACKAGE  the state, both stacks, assets and the stored drawing, hashed
//!                               (`package::export_state`), for the tests
//!   axdoc open PACKAGE          reads it and prints the read's timings
//!   axdoc hash FILE             times the engine's SHA-256 on FILE (risk H9)
//!
//! The document's file life through the host (DOCUMENT.md K phase B):
//!
//!   axdoc session [--open PATH] [--pens F] [--recovery-every SECONDS]
//!       Runs the document host over an empty untitled document (or PATH opened) and takes one
//!       JSON command per stdin line: {"cmd": "open", "path"} | "new" | "save" |
//!       {"cmd": "save_as", "path", "replace"?} | "restore" | "discard" |
//!       {"cmd": "refresh", "layers"?} | {"cmd": "apply", "op"} | "checkpoint" | "state" |
//!       {"cmd": "wait", "exact"?: true, "timeout"?} | "untitled" | "quit". Prints one JSON
//!       line per host event (`{"event": ...}`) and per reply (`{"reply": cmd, ...}`).
//!       SIGTERM, SIGINT and SIGHUP write a recovery point (`Remote::checkpoint`), print
//!       `{"signal": n, ...}` and exit with 128 + n. `CONFIG_DIR` is `AXIBRIDGE_CONFIG_DIR`.

use std::path::Path;

use axibridge_document::history::Budget;
use axibridge_document::package;
use axibridge_document::pieces;
use axibridge_document::import::{import_folder, read_pen_library};
use axibridge_document::replay::{apply, paths_sha};
use axibridge_document::resolve::resolve;
use axibridge_document::Document;
use axibridge_engine::compose::{ResolveOptions, Resolver};
use serde_json::{json, Map, Value};

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let flag = |name: &str| args.iter().any(|a| a == name);
    let value = |name: &str| args.iter().position(|a| a == name).and_then(|i| args.get(i + 1)).cloned();
    let pens = value("--pens").map(|p| read_pens(Path::new(&p))).unwrap_or_default();
    let result = match args.get(1).map(String::as_str) {
        Some("replay") if args.len() >= 4 => {
            replay(&args[2], &args[3], pens, flag("--resolve"), flag("--pin"), value("--budget-points"), flag("--with-history"))
        }
        Some("session") => session::run(pens, value("--open"), value("--recovery-every")),
        Some("resolve") if args.len() >= 3 => resolve_once(&args[2], pens, flag("--fast")),
        Some("save") if args.len() >= 4 => save(&args[2], &args[3], pens, &flag, &value),
        Some("info") if args.len() >= 3 => package::info(Path::new(&args[2])).map(|v| println!("{}", package::pretty(&v).trim_end())),
        Some("verify") if args.len() >= 3 => verify(&args[2]),
        Some("cat") if args.len() >= 3 => cat(&args[2..], flag("--svg")),
        Some("export-state") if args.len() >= 3 => export(&args[2]),
        Some("open") if args.len() >= 3 => open_timed(&args[2]),
        Some("hash") if args.len() >= 3 => hash_speed(&args[2]),
        _ => Err("usage: axdoc replay SCRIPT FOLDER [--pens F] [--resolve] [--pin] [--budget-points N] | axdoc resolve FOLDER [--fast] \
                  | axdoc save SRC PACKAGE [--script S] [--no-resolve|--keep-resolved] [--fast] [--export-before F] [--announce] \
                  | axdoc info|verify|export-state|open PACKAGE | axdoc cat PIECE_FILE|PACKAGE HASH [--json|--svg]"
            .into()),
    };
    if let Err(e) = result {
        eprintln!("axdoc: {e}");
        std::process::exit(2);
    }
}

/// A pens file: `{"pens": [...]}` (the library's own file) or a plain list of pen dumps.
fn read_pens(path: &Path) -> Vec<Value> {
    read_pen_library(path)
}

/// The parity harness's pinned sequences: ids `f0000000`, `f0000001`, ...; seed rolls
/// `a + (n * 7919 + 13) % (b - a + 1)`.
fn pin(doc: &mut Document) {
    let mut n = 0u64;
    let mut k = 0i64;
    doc.pin(
        Box::new(move || {
            let id = format!("f{n:07x}");
            n += 1;
            id
        }),
        Box::new(move |a, b| {
            let v = a + (k * 7919 + 13) % (b - a + 1);
            k += 1;
            v
        }),
    );
}

fn step_json(doc: &Document, step: usize, op: &str, error: Option<String>, resolver: Option<&mut Resolver>) -> Result<Value, String> {
    let st = doc.state();
    let mut geometry = Map::new();
    for l in &st.layers {
        let id = axibridge_document::model::id_of(l);
        if let Some(g) = st.geometry.get(id) {
            geometry.insert(id.to_string(), json!(paths_sha(&g.paths)));
        }
    }
    let resolved = match resolver {
        None => Value::Null,
        Some(r) => match resolve(st, &doc.pens, &doc.unreadable, r, None)? {
            Ok(drawing) => {
                let mut m = Map::new();
                for (id, paths) in &drawing.layers {
                    m.insert(id.clone(), json!(paths_sha(paths)));
                }
                Value::Object(m)
            }
            Err(what) => json!({ "unsupported": what }),
        },
    };
    Ok(json!({
        "step": step, "op": op, "ok": error.is_none(), "error": error, "rev": doc.rev(),
        "can_undo": doc.can_undo(), "can_redo": doc.can_redo(),
        "project": st.to_python_json(), "geometry": geometry, "resolved": resolved,
    }))
}

fn replay(script: &str, folder: &str, pens: Vec<Value>, with_resolve: bool, pinned: bool, budget: Option<String>, history: bool) -> Result<(), String> {
    let text = std::fs::read_to_string(script).map_err(|e| format!("{script}: {e}"))?;
    let ops: Vec<Value> = serde_json::from_str(&text).map_err(|e| format!("{script}: {e}"))?;
    let mut doc = import_folder(Path::new(folder), pens)?;
    if pinned {
        pin(&mut doc);
    }
    if let Some(n) = budget {
        doc.set_budget(Budget::Points(n.parse().map_err(|_| "--budget-points: a number")?));
    }
    if history {
        let older = axibridge_document::import::folder_history(Path::new(folder), doc.state())?;
        doc.prepend_history(older);
    }
    let mut resolver = if with_resolve { Some(Resolver::new(ResolveOptions::default())?) } else { None };
    println!("{}", step_json(&doc, 0, "import", None, resolver.as_mut())?);
    for (i, op) in ops.iter().enumerate() {
        let name = op.get("op").and_then(Value::as_str).unwrap_or("?").to_string();
        let error = apply(&mut doc, op).err();
        let want = op.get("resolve").and_then(Value::as_bool).unwrap_or(true);
        println!("{}", step_json(&doc, i + 1, &name, error, if want { resolver.as_mut() } else { None })?);
    }
    Ok(())
}

fn resolve_once(folder: &str, pens: Vec<Value>, fast: bool) -> Result<(), String> {
    let t0 = std::time::Instant::now();
    let doc = import_folder(Path::new(folder), pens)?;
    let loaded = t0.elapsed().as_secs_f64();
    let mut r = Resolver::new(if fast { ResolveOptions::fast() } else { ResolveOptions::default() })?;
    let t1 = std::time::Instant::now();
    let out = resolve(doc.state(), &doc.pens, &doc.unreadable, &mut r, None)?;
    let resolved = t1.elapsed().as_secs_f64();
    match out {
        Ok(d) => {
            let layers: Vec<Value> = d.layers.iter().map(|(id, p)| json!({"id": id, "points": p.iter().map(|x| x.points.len()).sum::<usize>(), "sha": paths_sha(p)})).collect();
            println!("{}", json!({"load_s": loaded, "resolve_s": resolved, "layers": layers}));
        }
        Err(what) => println!("{}", json!({"load_s": loaded, "unsupported": what})),
    }
    Ok(())
}

/// An old folder (it has `project.json`) is imported; anything else is read as a package.
fn load(src: &Path) -> Result<(Document, &'static str), String> {
    if src.join("project.json").is_file() {
        Ok((import_folder(src, Vec::new())?, "folder"))
    } else {
        Ok((package::read(src)?, "package"))
    }
}

fn save(src: &str, dst: &str, pens: Vec<Value>, flag: &dyn Fn(&str) -> bool, value: &dyn Fn(&str) -> Option<String>) -> Result<(), String> {
    let t0 = std::time::Instant::now();
    let (mut doc, kind) = load(Path::new(src))?;
    doc.pens = pens;
    let load_s = t0.elapsed().as_secs_f64();
    let t_hist = std::time::Instant::now();
    if flag("--with-history") && kind == "folder" {
        let older = axibridge_document::import::folder_history(Path::new(src), doc.state())?;
        doc.prepend_history(older);
    }
    let history_s = t_hist.elapsed().as_secs_f64();
    let mut steps = Vec::new();
    if let Some(script) = value("--script") {
        let text = std::fs::read_to_string(&script).map_err(|e| format!("{script}: {e}"))?;
        let ops: Vec<Value> = serde_json::from_str(&text).map_err(|e| format!("{script}: {e}"))?;
        for op in &ops {
            let r = apply(&mut doc, op);
            steps.push(json!({"op": op.get("op"), "ok": r.is_ok(), "error": r.err()}));
        }
    }
    let t1 = std::time::Instant::now();
    let fast = flag("--fast");
    let mut unsupported = Value::Null;
    let drawing = if flag("--keep-resolved") {
        if !steps.is_empty() {
            return Err("--keep-resolved with --script would keep a drawing of another state".into());
        }
        doc.last_resolved.as_ref().map(|s| (s.drawing.clone(), s.exactness.clone()))
    } else if flag("--no-resolve") {
        None
    } else {
        let mut r = Resolver::new(if fast { ResolveOptions::fast() } else { ResolveOptions::default() })?;
        match resolve(doc.state(), &doc.pens, &doc.unreadable, &mut r, None)? {
            Ok(d) => Some((d, if fast { "fast".to_string() } else { "exact".to_string() })),
            Err(what) => {
                unsupported = json!(what);
                None
            }
        }
    };
    let resolve_s = t1.elapsed().as_secs_f64();
    if let Some(f) = value("--export-before") {
        let v = package::export_state(&doc, drawing.as_ref().map(|(d, e)| (d, e.as_str())))?;
        std::fs::write(&f, serde_json::to_string(&v).map_err(|e| e.to_string())?).map_err(|e| format!("{f}: {e}"))?;
    }
    if flag("--announce") {
        use std::io::Write;
        println!("writing");
        std::io::stdout().flush().map_err(|e| e.to_string())?;
    }
    let exactness = match &drawing {
        Some((_, e)) => Some(package::exactness_of(e)?),
        None => None,
    };
    let rep = package::write(Path::new(dst), &doc, drawing.as_ref().map(|(d, _)| d).zip(exactness))?;
    println!(
        "{}",
        json!({
            "source": kind, "load_s": load_s, "history_s": history_s, "script": steps, "resolve_s": resolve_s,
            "resolved": drawing.is_some(), "unsupported": unsupported,
            "write": {"written": rep.written, "skipped": rep.skipped, "bytes": rep.bytes, "document_bytes": rep.document_bytes,
                      "hash_s": rep.hash_s, "pieces_s": rep.pieces_s, "commit_s": rep.commit_s, "total_s": rep.total_s,
                      "state": rep.state, "saves": rep.saves.len()},
        })
    );
    Ok(())
}

fn verify(dir: &str) -> Result<(), String> {
    let v = package::verify(Path::new(dir))?;
    println!(
        "{}",
        json!({"ok": v.problems.is_empty(), "pieces": v.pieces, "bytes": v.bytes, "referenced": v.referenced,
               "unreferenced": v.unreferenced, "stray": v.stray, "problems": v.problems})
    );
    if !v.problems.is_empty() {
        std::process::exit(1);
    }
    Ok(())
}

fn export(dir: &str) -> Result<(), String> {
    let doc = package::read(Path::new(dir))?;
    let v = package::export_state(&doc, doc.last_resolved.as_ref().map(|s| (&s.drawing, s.exactness.as_str())))?;
    println!("{}", serde_json::to_string(&v).map_err(|e| e.to_string())?);
    Ok(())
}

fn open_timed(dir: &str) -> Result<(), String> {
    let t0 = std::time::Instant::now();
    let (doc, t) = package::read_timed(Path::new(dir))?;
    let total = t0.elapsed().as_secs_f64();
    let (undo, redo) = doc.stacks();
    println!(
        "{}",
        json!({"drawing_s": t.drawing_s, "state_s": t.state_s, "history_s": t.history_s, "total_s": total,
               "layers": doc.state().layers.len(), "undo": undo.len(), "redo": redo.len(),
               "resolved_layers": doc.last_resolved.as_ref().map(|s| s.drawing.layers.len())})
    );
    Ok(())
}

/// `cat PIECE_FILE` or `cat PACKAGE HASH`: the piece checked against its name first.
fn cat(args: &[String], svg: bool) -> Result<(), String> {
    let plain: Vec<&String> = args.iter().filter(|a| !a.starts_with("--")).collect();
    let file = match plain.as_slice() {
        [f] => std::path::PathBuf::from(f),
        [pkg, h] => {
            let dir = Path::new(pkg.as_str()).join("pieces").join(&h[..2.min(h.len())]);
            let found = std::fs::read_dir(&dir)
                .map_err(|e| format!("{}: {e}", dir.display()))?
                .flatten()
                .map(|e| e.path())
                .find(|p| p.file_name().and_then(|n| n.to_str()).is_some_and(|n| n.split('.').next() == Some(h.as_str())));
            found.ok_or_else(|| format!("no piece {h} in {pkg}"))?
        }
        _ => return Err("cat: PIECE_FILE or PACKAGE HASH".into()),
    };
    let name = file.file_name().and_then(|n| n.to_str()).unwrap_or("").to_string();
    let (stem, ext) = name.split_once('.').unwrap_or((&name, ""));
    let bytes = std::fs::read(&file).map_err(|e| format!("{}: {e}", file.display()))?;
    if let Ok(h) = pieces::parse_hex(stem) {
        if pieces::hash(&bytes) != h {
            return Err(format!("{name} is damaged: its bytes do not match its name"));
        }
    }
    match ext {
        "geom" => {
            let paths = pieces::decode(&bytes)?;
            if svg {
                print!("{}", to_svg(&paths));
            } else {
                let v: Vec<Value> = paths.iter().map(|p| json!({"filled": p.filled, "points": p.points.iter().map(|&(x, y)| json!([x, y])).collect::<Vec<_>>()})).collect();
                println!("{}", package::pretty(&json!({"paths": v})).trim_end());
            }
        }
        "json" => println!("{}", package::pretty(&pieces::json_of(&bytes, &name)?).trim_end()),
        other => println!("{}", json!({"piece": name, "kind": other, "bytes": bytes.len()})),
    }
    Ok(())
}

/// A geometry piece as SVG in millimetres: open paths stroked, filled ones shaded.
fn to_svg(paths: &[axibridge_engine::Path]) -> String {
    let pts = paths.iter().flat_map(|p| p.points.iter());
    let (mut x0, mut y0, mut x1, mut y1) = (f64::INFINITY, f64::INFINITY, f64::NEG_INFINITY, f64::NEG_INFINITY);
    for &(x, y) in pts {
        x0 = x0.min(x);
        y0 = y0.min(y);
        x1 = x1.max(x);
        y1 = y1.max(y);
    }
    if !x0.is_finite() {
        (x0, y0, x1, y1) = (0.0, 0.0, 300.0, 218.0);
    }
    let (w, h) = ((x1 - x0).max(1e-3), (y1 - y0).max(1e-3));
    let mut out = format!(
        "<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"{w}mm\" height=\"{h}mm\" viewBox=\"{x0} {y0} {w} {h}\">\n"
    );
    for p in paths {
        let mut d = String::new();
        for (i, &(x, y)) in p.points.iter().enumerate() {
            d.push_str(&format!("{}{x} {y}", if i == 0 { "M" } else { " L" }));
        }
        let fill = if p.filled { "#00000022" } else { "none" };
        out.push_str(&format!("  <path d=\"{d}\" fill=\"{fill}\" stroke=\"black\" stroke-width=\"0.2\"/>\n"));
    }
    out.push_str("</svg>\n");
    out
}

/// The engine's SHA-256 on one file, best of five runs (H9: is it fast enough for a save?).
fn hash_speed(file: &str) -> Result<(), String> {
    let bytes = std::fs::read(file).map_err(|e| format!("{file}: {e}"))?;
    let mut best = f64::INFINITY;
    let mut h = [0u8; 32];
    for _ in 0..5 {
        let t = std::time::Instant::now();
        h = pieces::hash(&bytes);
        best = best.min(t.elapsed().as_secs_f64());
    }
    let mb = bytes.len() as f64 / 1e6;
    println!("{}", json!({"bytes": bytes.len(), "seconds": best, "mb_per_s": mb / best, "sha256": pieces::hex(&h)}));
    Ok(())
}

/// `axdoc session`: the host driven by JSON lines (the phase B tests use it).
mod session {
    use std::io::{BufRead, Read, Write};
    use std::path::PathBuf;
    use std::sync::atomic::{AtomicI32, Ordering};
    use std::sync::mpsc::{channel, RecvTimeoutError};
    use std::time::{Duration, Instant};

    use axibridge_document::host::{describe, Command, Event, Handle, HostOptions};
    use axibridge_document::replay::paths_sha;
    use axibridge_document::Document;
    use serde_json::{json, Value};

    fn out(v: Value) {
        let mut o = std::io::stdout().lock();
        let _ = writeln!(o, "{v}");
        let _ = o.flush();
    }

    static SIGNAL_FD: AtomicI32 = AtomicI32::new(-1);

    extern "C" {
        fn signal(sig: i32, handler: usize) -> usize;
        fn write(fd: i32, buf: *const std::ffi::c_void, n: usize) -> isize;
    }

    extern "C" fn on_signal(sig: i32) {
        let b = sig as u8;
        let fd = SIGNAL_FD.load(Ordering::Relaxed);
        if fd >= 0 {
            // SAFETY: write(2) is async-signal-safe; the descriptor stays open for the process's life.
            unsafe {
                write(fd, &b as *const u8 as *const std::ffi::c_void, 1);
            }
        }
    }

    /// SIGTERM, SIGINT, SIGHUP: a recovery point, then exit 128 + n. The handler only writes
    /// a byte to a socket; a thread does the rest (as the app's `engine::stop_on_signals`).
    fn on_signals(remote: axibridge_document::host::Remote) -> Result<(), String> {
        use std::os::unix::io::AsRawFd;
        let (tx, mut rx) = std::os::unix::net::UnixStream::pair().map_err(|e| e.to_string())?;
        SIGNAL_FD.store(tx.as_raw_fd(), Ordering::SeqCst);
        std::mem::forget(tx);
        std::thread::spawn(move || {
            let mut b = [0u8; 1];
            if rx.read_exact(&mut b).is_ok() {
                let r = remote.checkpoint(Duration::from_secs(60));
                out(json!({"signal": b[0], "checkpoint": match r { Ok(v) => v, Err(e) => json!({"error": e}) }}));
                std::process::exit(128 + b[0] as i32);
            }
        });
        for sig in [15, 2, 1] {
            // SAFETY: installs a handler that only calls write(2).
            unsafe {
                signal(sig, on_signal as extern "C" fn(i32) as usize);
            }
        }
        Ok(())
    }

    fn drawing_json(p: &axibridge_document::host::Published) -> Value {
        match &p.drawing {
            None => Value::Null,
            Some((rev, exact, d)) => json!({"rev": rev, "exact": exact,
                "layers": d.layers.iter().map(|(id, paths)| json!([id, paths_sha(paths)])).collect::<Vec<_>>()}),
        }
    }

    pub fn run(pens: Vec<Value>, open: Option<String>, every: Option<String>) -> Result<(), String> {
        let every = match every {
            Some(s) => Some(Duration::from_secs_f64(s.parse().map_err(|_| "--recovery-every: seconds")?)),
            None => HostOptions::default().recovery_every,
        };
        let doc = match &open {
            Some(p) => Document::open(std::path::Path::new(p), pens)?,
            None => Document::untitled(pens)?,
        };
        let mut handle = Handle::start_with(doc, || {}, HostOptions { recovery_every: every });
        on_signals(handle.remote())?;
        let (lines, inbox) = channel::<String>();
        std::thread::spawn(move || {
            for line in std::io::stdin().lock().lines() {
                match line {
                    Ok(l) => {
                        if lines.send(l).is_err() {
                            return;
                        }
                    }
                    Err(_) => return,
                }
            }
        });
        let mut waiting: Option<(Value, Instant)> = None;
        loop {
            for e in handle.poll() {
                let mut d = describe(&e);
                if let Event::Changed { file, .. } = &e {
                    d["file"] = file.clone();
                }
                out(d);
            }
            if let Some((w, deadline)) = &waiting {
                let p = handle.published();
                let exact_wanted = w.get("exact").and_then(Value::as_bool).unwrap_or(false);
                let drawn = p.drawing.as_ref().is_some_and(|(rev, exact, _)| *rev == p.rev && (*exact || !exact_wanted));
                let done = handle.pending == 0 && (drawn || p.unsupported.as_ref().is_some_and(|(rev, _)| *rev == p.rev));
                if done || Instant::now() > *deadline {
                    out(json!({"reply": "wait", "ok": done, "rev": p.rev, "pending": handle.pending}));
                    waiting = None;
                }
                std::thread::sleep(Duration::from_millis(5));
                continue;
            }
            let line = match inbox.recv_timeout(Duration::from_millis(10)) {
                Ok(l) => l,
                Err(RecvTimeoutError::Timeout) => continue,
                Err(RecvTimeoutError::Disconnected) => return Ok(()),
            };
            let c: Value = match serde_json::from_str(&line) {
                Ok(v) => v,
                Err(e) => {
                    out(json!({"reply": "?", "error": e.to_string()}));
                    continue;
                }
            };
            let cmd = c.get("cmd").and_then(Value::as_str).unwrap_or("").to_string();
            let path = || c.get("path").and_then(Value::as_str).map(PathBuf::from).unwrap_or_default();
            match cmd.as_str() {
                "open" => {
                    handle.send(Command::Open { path: path(), tag: 0 });
                }
                "new" => {
                    handle.send(Command::New { tag: 0 });
                }
                "save" => {
                    handle.send(Command::Save { tag: 0 });
                }
                "save_as" => {
                    let replace = c.get("replace").and_then(Value::as_bool).unwrap_or(false);
                    handle.send(Command::SaveAs { path: path(), replace, tag: 0 });
                }
                "restore" => {
                    handle.send(Command::RestoreRecovery { tag: 0 });
                }
                "discard" => {
                    handle.send(Command::DiscardRecovery { tag: 0 });
                }
                "refresh" => {
                    let layers = c.get("layers").and_then(Value::as_array).map(|a| a.iter().filter_map(|x| x.as_str().map(String::from)).collect());
                    handle.send(Command::Refresh { layers, tag: 0 });
                }
                "apply" => {
                    handle.apply(c.get("op").cloned().unwrap_or(Value::Null));
                }
                "checkpoint" => {
                    let r = handle.remote().checkpoint(Duration::from_secs(60));
                    out(json!({"reply": "checkpoint", "result": match r { Ok(v) => v, Err(e) => json!({"error": e}) }}));
                }
                "state" => {
                    let p = handle.published();
                    out(json!({"reply": "state", "rev": p.rev, "dirty": p.dirty, "can_undo": p.can_undo, "can_redo": p.can_redo,
                               "file": p.file, "held": p.held, "drawing": drawing_json(&p), "pending": handle.pending,
                               "project": p.state.to_python_json(),
                               "geometry": p.state.geometry.iter().map(|(k, g)| (k.clone(), json!(paths_sha(&g.paths)))).collect::<serde_json::Map<_, _>>()}));
                }
                "wait" => {
                    let t = c.get("timeout").and_then(Value::as_f64).unwrap_or(60.0);
                    waiting = Some((c.clone(), Instant::now() + Duration::from_secs_f64(t)));
                }
                "untitled" => {
                    out(json!({"reply": "untitled", "offers": axibridge_document::file::untitled_offers().iter().map(|o| o.to_json()).collect::<Vec<_>>()}));
                }
                "quit" => return Ok(()),
                other => out(json!({"reply": other, "error": "unknown command"})),
            }
        }
    }
}
