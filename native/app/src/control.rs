//! The control channel: with `--control-port N` a script drives the running window over a loopback
//! socket (`tools/ctl.py`). It is the framework's own channel (`craft::automation`), wired the way
//! PhotoCraft wires it, with a method table of only the window's input and its picture:
//!
//!   ui.click  ui.move  ui.wheel  ui.key  ui.release  ui.type   injected input, in egui points
//!   ui.screenshot {path?, focus?}                               the window as a PNG
//!   ui.inspect                                                  what the last pass painted and the app's state
//!   app.command {id, params?}                                   fires a command as the native menu does
//!   app.bench {motion, frames, zoom?, center?}                  the canvas pans or zooms by itself, timed
//!   app.quit                                                    asks the window to close
//!   app.close                                                   the window's close as a person's: unsaved work is asked about
//!   doc.state                                                   the open document (document mode)
//!   doc.resolved {points?, exact?}                              its resolved drawing
//!   doc.apply {op, ...}                                         one document operation, as the owner's own
//!   doc.request {method, path, body?}                           an engine HTTP edit, as that operation
//!   doc.catalog                                                 every module's form
//!   doc.log                                                     the operations committed since the open
//!   doc.file                                                    path, title, dirty, read-only, recovery offer,
//!                                                               proposed path, and what the projects folder holds
//!   doc.save                                                    saves over the document's package
//!   doc.save_as {name | path, replace?}                         saves as <projects folder>/<name>.axibridge (or path)
//!   doc.open {name | path, recovery_action?}                    a document, an old project folder, an untitled package
//!   doc.new {recovery_action?}                                  a new empty document
//!   doc.plot_request {target?, wait?}                           the plot request the document would send for its
//!                                                               exact drawing (`target` "all" by default), unsent
//!   doc.plan {target?, wait?}                                   that request's estimate from the engine already
//!                                                               on the app's port (`/api/plan/document`, read-only)
//!
//! No method here starts motion: a plot starts only from a click on Start in the Plot dialog.
//!
//! `doc.open` and `doc.new` refuse to replace unkept work unless `recovery_action` says what happens to it, as the
//! engine's `_guard_replacement` does: `save` (saved first; refused for a document with no file yet), `recover` (a
//! recovery point first, offered when it is opened again) or `discard`.
//!   methods                                                     this list
//!
//! The `doc.*` methods are the agents' door to the open document (DOCUMENT.md decision D11):
//! an agent reads the project, sees the drawing, edits layers, adds and deletes them and
//! undoes, and the window shows each edit at once ("synced" in the status bar), as the MCP's
//! `live` target allows on the engine. They answer only in document mode; in engine mode an
//! agent uses the engine's HTTP API, as before. Motion (plot, pen, jog) is not reachable here.
//!
//! `ui.inspect` answers `{texts, selected, project, status, status_bar, pending, dirty, canvas, window}`: every text the last
//! finished pass painted with its rect in egui points (`{text, x, y, w, h, layer}`, texts wholly
//! outside their clip left out), the ids of the selected layers, the project's name, the status
//! bar's text, the engine requests still in flight and the window's size. It is the pass before
//! the request, so poll it rather than read it once after an edit. `app.command` is for the
//! commands that live in the macOS menu bar, which synthetic input cannot click: `edit.undo`,
//! `edit.redo`, `axibridge.reload`, `axibridge.open` with `{"name": …}`. An unknown id, or a
//! command that is disabled, is an error reply.
//!
//! One JSON object per line each way; the first line authenticates with the token
//! (`{"method": "auth", "params": {"token": …}}`). The token is `--control-token`, the content of
//! `--control-token-file` (created, mode 0600, when missing), or a fresh one printed to stderr.
//! Without `--control-port` nothing listens.
//!
//! Where each call sits in a frame is the framework's contract, not a choice: requests are run and
//! finished pictures collected in `logic`, before the pass; a pass counts toward a picture's
//! settling when it starts; and at its end the replies waiting on injected input are answered and
//! the pictures that are due are issued.

use axibridge_document::host::Command;
use craft::automation::args::{ControlOptions, EnvNames, FlagNames, Source, Sources, USAGE_EXIT_CODE};
use craft::automation::control::{ControlChannel, ControlRequest, Reply};
use craft::automation::screenshot::{Finished, settle_ms};
use craft::automation::server::{Listening, listen};
use craft::automation::synthetic::input_method;
use craft::ui::runtime::commands::{self, CommandRef, FireSource};
use craft::ui::runtime::motion;
use craft::ui::runtime::windows::{WindowAction, WindowHost};
use egui::emath::TSTransform;
use egui::{Context, Rect, Shape, ViewportCommand, ViewportId, WindowLevel};
use serde_json::{Value, json};
use std::time::Duration;

/// Every method the channel answers; anything else is an error reply that names these.
const METHODS: [&str; 37] = [
    "app.bench",
    "app.command",
    "app.open_urls",
    "app.quit",
    "app.close",
    "app.window",
    "doc.apply",
    "doc.catalog",
    "doc.export",
    "doc.delete_version",
    "doc.file",
    "doc.keep_version",
    "doc.log",
    "doc.new",
    "doc.open",
    "doc.plan",
    "doc.plot_request",
    "doc.request",
    "doc.resolved",
    "doc.restore_version",
    "doc.save",
    "doc.save_as",
    "doc.sheet",
    "doc.sheet_request",
    "doc.state",
    "doc.timeline",
    "doc.animation",
    "doc.versions",
    "methods",
    "ui.click",
    "ui.inspect",
    "ui.key",
    "ui.move",
    "ui.release",
    "ui.screenshot",
    "ui.type",
    "ui.wheel",
];

/// What the app tells the channel about itself once a pass, for `ui.inspect`.
#[derive(Clone, Default)]
pub struct AppState {
    /// The ids of the selected layers, the lead last.
    pub selected: Vec<String>,
    pub project: String,
    /// The status bar's text.
    pub status: String,
    /// The status bar as drawn: `{warning, timeline: {text, tip, warn} | null}` (the message's look, the timeline
    /// segment).
    pub status_bar: Value,
    /// Engine requests sent and not yet answered.
    pub pending: usize,
    /// The project has changes since its last save.
    pub dirty: bool,
    /// The canvas: its view, the selection box, the layer under the pointer (`Scene::canvas_state`).
    pub canvas: Value,
    /// How long the app's last pass took on the CPU, and the time between the last two frames, in milliseconds.
    pub pass_ms: f64,
    pub frame_ms: f64,
    /// The last frames, oldest first: `[between frames, eframe's CPU time of the frame before, the app's pass]` in ms.
    pub frames: Vec<[f64; 3]>,
    /// The benchmark `app.bench` started, while there is one: its motion, frames asked for, whether it is done and
    /// its frames as in `frames`.
    pub bench: Option<Value>,
    /// The Plot dialog while it is open (`PlotDialog::report`): engine, machine, queue, estimate, passes, progress.
    pub plot: Option<Value>,
    /// The bench workspace while one is open (`bench::Bench::report`): what it is drawing, for how long, its tries.
    pub workbench: Option<Value>,
    /// The machine pen library, its last write and the Pens dialog (`pens::Library::report`).
    pub pens: Value,
    /// The Sheets workspace and the last export (`sheets::Sheets::report`).
    pub sheets: Value,
    /// The module library and the gallery: their dialogs, counts and last actions (`library.rs`, `gallery.rs`).
    pub library: Value,
    /// The window's arrangement: its settings, where it is, its parts' rects (`window::Window::report`).
    pub layout: Value,
}

/// The flags as this app spells them, for usage errors.
fn flag_names() -> FlagNames {
    FlagNames { port: "--control-port".into(), token: "--control-token".into(), token_file: "--control-token-file".into() }
}

/// Prints a usage error the way the framework's apps do and exits with their status.
fn usage(error: impl std::fmt::Display) -> ! {
    eprintln!("error: {error}");
    std::process::exit(USAGE_EXIT_CODE)
}

/// The control values of the command line, each falling back to its `AXIBRIDGE_CONTROL_*`
/// variable. `value` reads one flag's value. A bad value ends the process with a usage error.
pub fn options(value: impl Fn(&str) -> Option<String>) -> ControlOptions {
    let names = flag_names();
    let env = EnvNames::for_app("AXIBRIDGE");
    let port = value(&names.port).map(|given| given.trim().parse::<u16>().unwrap_or_else(|_| usage(format!("invalid value '{given}' for '{} <PORT>': expected a port, 0-65535", names.port))));
    let token = value(&names.token);
    let token_file = value(&names.token_file).map(std::path::PathBuf::from);
    let from_flag = Some(Source::Flag);
    let sources = Sources { port: port.and(from_flag), token: token.as_ref().and(from_flag), token_file: token_file.as_ref().and(from_flag) };
    let resolved = ControlOptions::resolve(ControlOptions { port, token, token_file, sources }, &env).unwrap_or_else(|error| usage(error));
    if let Err(error) = resolved.check(&names, &env) {
        usage(error);
    }
    resolved
}

/// A listening control channel and the server thread behind it; dropping it frees the port.
pub struct Control {
    channel: ControlChannel,
    _server: Listening,
    /// The id of the next picture; the queue wants one per pending request.
    next_capture: u64,
    /// The app's state as of the last pass.
    state: AppState,
    /// The texts the last finished pass painted, and the window's size then, in points.
    texts: Vec<Value>,
    window: (f32, f32),
    /// A benchmark asked for and not yet taken by the app: the motion, the number of frames, and the zoom and centre
    /// (millimetres) to start from when given.
    pub bench: Option<(String, u32, Option<f64>, Option<[f64; 2]>)>,
    /// The open document, in document mode (set by the window every pass).
    pub doc: Option<axibridge_document::host::Remote>,
    /// `app.quit` was called: the close is a script's, and is not asked about unsaved changes.
    pub quit_asked: bool,
}

impl Control {
    /// Starts listening when `options` names a port; `None` otherwise. Says where and with which
    /// token on stderr, in the framework's wording, so a script can read both. A port that cannot
    /// be bound or a token that cannot be set up ends the process: a script asked for the channel
    /// and would otherwise wait on nothing.
    pub fn start(ctx: &Context, options: &ControlOptions) -> Option<Self> {
        let port = options.port?;
        let token = options.server_token().unwrap_or_else(|error| usage(format!("cannot configure control authentication: {error}")));
        let (requests, server) = listen(port, token.clone(), WindowHost::of(ctx)).unwrap_or_else(|error| usage(format!("cannot listen on 127.0.0.1:{port}: {error}")));
        eprintln!("axibridge-native: {}", options.token_notice(&token));
        eprintln!("axibridge-native: control server listening on {}", server.addr);
        Some(Self { channel: ControlChannel::new(requests), _server: server, next_capture: 0, state: AppState::default(), texts: Vec::new(), window: (0.0, 0.0), bench: None, doc: None, quit_asked: false })
    }

    /// Before each pass, also while the window is hidden: collects the pictures that arrived, then
    /// runs the requests that came in since the last frame.
    pub fn logic(&mut self, ctx: &Context) {
        let host = WindowHost::of(ctx);
        // The window is measured before a finished picture is taken, so one from an older layout
        // is retried, not saved.
        self.channel.captures.note_windows(&host, None);
        let finished = self.channel.captures.drain(motion::now(), None);
        self.finish(finished);
        let settle = settle_ms(ctx.global_style().animation_time);
        while let Some(request) = self.channel.next_request() {
            let reply = self.handle(ctx, &request);
            self.channel.settle(request, reply, None, settle);
        }
        // Nothing else wakes the window while a picture is on its way.
        if self.channel.captures.any_pending() {
            ctx.request_repaint_after(Duration::from_millis(16));
        }
        // A hidden window runs no pass, and both a queued picture and queued input wait for one.
        if self.channel.captures.any_pending() || !host.injected_idle() {
            ctx.send_viewport_cmd(egui::ViewportCommand::RequestPaintWhileHidden);
        }
    }

    /// At the start of a real pass: the window's measure, and one more pass a waiting picture has
    /// settled for.
    pub fn pass_started(&mut self, ctx: &Context) {
        self.channel.captures.note_windows(&WindowHost::of(ctx), None);
        self.channel.captures.note_pass();
    }

    /// The app's state this pass, for `ui.inspect`. Called once a pass, before `pass_ended`.
    pub fn note(&mut self, state: AppState) {
        self.state = state;
    }

    /// At the end of a pass, after the whole UI ran: answers the requests whose injected input
    /// this pass consumed, keeps what the pass painted for `ui.inspect`, and issues the pictures
    /// that are due. A pass egui will run again shows nothing, so it is not kept and issues none.
    pub fn pass_ended(&mut self, ctx: &Context) {
        let host = WindowHost::of(ctx);
        self.channel.poll_input(&host);
        if ctx.will_discard() {
            return;
        }
        self.texts = painted_texts(ctx);
        let window = ctx.content_rect();
        self.window = (window.width(), window.height());
        let finished = self.channel.captures.issue(&host, motion::now(), None);
        self.finish(finished);
    }

    /// Answers the finished pictures, writing each PNG where its request asked.
    fn finish(&mut self, finished: Vec<Finished>) {
        self.channel.finish_captures(finished, &mut |path: &str, bytes: &[u8]| std::fs::write(path, bytes).map_err(|error| format!("{path}: {error}")));
    }

    /// The method table.
    fn handle(&mut self, ctx: &Context, request: &ControlRequest) -> Reply {
        let method = request.method.as_str();
        // The module library and the gallery (machine-level stores; `library.rs` lists their methods).
        if method.starts_with("library.") || method.starts_with("gallery.") {
            ctx.request_repaint();
            return Reply::from_result(crate::library::control(method, &request.params, self.doc.as_ref()));
        }
        // Only the methods listed are served, though the framework's input table knows a few more.
        if !METHODS.contains(&method) {
            return Reply::from_result(Err(format!("unknown method `{method}` (methods: {})", METHODS.join(", "))));
        }
        match method {
            "methods" => Reply::from_result(Ok(json!(METHODS.as_slice()))),
            // The window's own close path, so the project is checkpointed and an owned engine stopped.
            "app.quit" => {
                self.quit_asked = true;
                WindowHost::of(ctx).act(ViewportId::ROOT, WindowAction::Close);
                Reply::from_result(Ok(Value::Null))
            }
            // The close button's press: a document with unsaved changes asks Save, Don't Save or Cancel first.
            "app.close" => {
                WindowHost::of(ctx).act(ViewportId::ROOT, WindowAction::Close);
                Reply::from_result(Ok(Value::Null))
            }
            "ui.screenshot" => self.screenshot(ctx, &request.params),
            "ui.inspect" => {
                // The answer is the last pass; ask for another so a script that polls sees the next,
                // also while the window is minimized or covered.
                ctx.request_repaint();
                ctx.send_viewport_cmd(ViewportCommand::RequestPaintWhileHidden);
                let state = &self.state;
                let info = ctx.input(|input| input.viewport().clone());
                let window = json!({
                    "w": self.window.0,
                    "h": self.window.1,
                    "focused": info.focused,
                    "minimized": info.minimized,
                    "occluded": info.occluded,
                });
                Reply::from_result(Ok(json!({
                    "texts": self.texts,
                    "selected": state.selected,
                    "project": state.project,
                    "status": state.status,
                    "status_bar": state.status_bar,
                    "pending": state.pending,
                    "dirty": state.dirty,
                    "canvas": state.canvas,
                    "pass_ms": state.pass_ms,
                    "frame_ms": state.frame_ms,
                    "frames": state.frames,
                    "bench": state.bench,
                    "plot": state.plot,
                    "workbench": state.workbench,
                    "pens": state.pens,
                    "sheets": state.sheets,
                    "library": state.library,
                    "layout": state.layout,
                    "window": window,
                })))
            }
            "app.command" => Reply::from_result(command(ctx, &request.params)),
            "app.bench" => {
                let motion = request.params.get("motion").and_then(Value::as_str).unwrap_or("pan");
                if !["pan", "zoom", "still"].contains(&motion) {
                    return Reply::from_result(Err(format!("unknown motion `{motion}` (motions: pan, zoom, still)")));
                }
                let frames = request.params.get("frames").and_then(Value::as_u64).unwrap_or(240).clamp(1, 10_000) as u32;
                let zoom = request.params.get("zoom").and_then(Value::as_f64).filter(|zoom| zoom.is_finite() && *zoom > 0.0);
                let center = request.params.get("center").and_then(Value::as_array).and_then(|xy| Some([xy.first()?.as_f64()?, xy.get(1)?.as_f64()?]));
                self.bench = Some((motion.to_owned(), frames, zoom, center));
                ctx.request_repaint();
                ctx.send_viewport_cmd(ViewportCommand::RequestPaintWhileHidden);
                Reply::from_result(Ok(json!({ "motion": motion, "frames": frames })))
            }
            "app.window" => Reply::from_result(window(ctx, &request.params)),
            // Documents as Finder hands them over: through the application delegate's `application:openURLs:` (`finder.rs`).
            "app.open_urls" => {
                let paths: Vec<String> = request.params.get("paths").and_then(Value::as_array).into_iter().flatten().filter_map(|p| p.as_str().map(String::from)).collect();
                #[cfg(target_os = "macos")]
                let done = crate::finder::simulate(&paths).map(|_| json!({ "sent": paths.len() }));
                #[cfg(not(target_os = "macos"))]
                let done: Result<Value, String> = Err("macOS only".into());
                ctx.request_repaint();
                Reply::from_result(done)
            }
            m if m.starts_with("doc.") => {
                let Some(doc) = self.doc.as_ref() else {
                    return Reply::from_result(Err(format!("`{m}`: the window is in engine mode; use the engine's HTTP API")));
                };
                // The Animation dialog's state lives in the window's memory (motion.rs).
                let background = m == "doc.export" && request.params.get("wait").and_then(Value::as_bool) == Some(false);
                let answer = if m == "doc.animation" {
                    crate::motion::control(ctx, doc, &request.params)
                } else if background {
                    crate::motion::export_in_background(ctx, doc, &request.params)
                } else {
                    document(doc, m, &request.params)
                };
                ctx.request_repaint();
                Reply::from_result(answer)
            }
            // No document coordinates: every point is a screen point, in egui points.
            _ => match input_method(method, &request.params, &WindowHost::of(ctx), ViewportId::ROOT, &|_| None) {
                Some(Ok(())) => Reply::AfterInput,
                Some(Err(error)) => Reply::from_result(Err(error)),
                None => Reply::from_result(Err(format!("`{method}` is not an input method"))),
            },
        }
    }

    /// `ui.screenshot {path?, focus?}`: the window's picture, written to `path` or returned as
    /// base64 without one. `focus` brings the window forward first; macOS does not draw a window
    /// that is fully covered, and its picture would time out.
    fn screenshot(&mut self, ctx: &Context, params: &Value) -> Reply {
        let fields = params.as_object().cloned().unwrap_or_default();
        if let Some(unknown) = fields.keys().find(|key| !["path", "focus"].contains(&key.as_str())) {
            return Reply::from_result(Err(format!("unknown field `{unknown}` (fields: path, focus)")));
        }
        let path = match fields.get("path") {
            None | Some(Value::Null) => None,
            Some(Value::String(path)) => Some(path.clone()),
            Some(_) => return Reply::from_result(Err("path must be a string".into())),
        };
        let focus = match fields.get("focus") {
            None | Some(Value::Null) => false,
            Some(Value::Bool(focus)) => *focus,
            Some(_) => return Reply::from_result(Err("focus must be a boolean".into())),
        };
        if focus {
            WindowHost::of(ctx).act(ViewportId::ROOT, WindowAction::Focus);
        }
        self.next_capture += 1;
        ctx.request_repaint();
        Reply::screenshot(self.next_capture, path, ViewportId::ROOT)
    }
}

/// `app.command {id, params?}`: fires the command `id` the way a native menu row does. An id no
/// linked command set defines, and a command that does not fire (disabled, or scoped with no live
/// instance), are errors.
fn command(ctx: &Context, params: &Value) -> Result<Value, String> {
    let fields = params.as_object().cloned().unwrap_or_default();
    if let Some(unknown) = fields.keys().find(|key| !["id", "params"].contains(&key.as_str())) {
        return Err(format!("unknown field `{unknown}` (fields: id, params)"));
    }
    let id = fields.get("id").and_then(Value::as_str).ok_or("missing `id`, a string")?;
    let known = commands::sets().iter().filter_map(|set| (set.defs)().ok()).flatten().any(|def| def.command.id == id);
    if !known {
        return Err(format!("unknown command `{id}`"));
    }
    let with = fields.get("params").cloned().unwrap_or(Value::Null);
    if !commands::fire(ctx, CommandRef::with_params(id, with), FireSource::Menu) {
        return Err(format!("`{id}` did not fire: it is disabled here"));
    }
    ctx.request_repaint();
    Ok(json!({ "fired": id }))
}

/// `app.window {state}`: where the window stands. `front` raises it and gives it the keys; `back`
/// puts it below every other app's windows without the keys; `minimized` sends it to the Dock;
/// `normal` restores a minimized window and its ordinary level without raising it.
fn window(ctx: &Context, params: &Value) -> Result<Value, String> {
    let state = params.get("state").and_then(Value::as_str).ok_or("missing `state`: front, back, minimized or normal")?;
    let host = WindowHost::of(ctx);
    match state {
        "front" => {
            ctx.send_viewport_cmd(ViewportCommand::Minimized(false));
            ctx.send_viewport_cmd(ViewportCommand::WindowLevel(WindowLevel::Normal));
            host.act(ViewportId::ROOT, WindowAction::Focus);
        }
        "back" => {
            ctx.send_viewport_cmd(ViewportCommand::Minimized(false));
            ctx.send_viewport_cmd(ViewportCommand::WindowLevel(WindowLevel::AlwaysOnBottom));
        }
        "minimized" => ctx.send_viewport_cmd(ViewportCommand::Minimized(true)),
        "normal" => {
            ctx.send_viewport_cmd(ViewportCommand::Minimized(false));
            ctx.send_viewport_cmd(ViewportCommand::WindowLevel(WindowLevel::Normal));
        }
        other => return Err(format!("unknown state `{other}` (states: front, back, minimized, normal)")),
    }
    ctx.send_viewport_cmd(ViewportCommand::RequestPaintWhileHidden);
    ctx.request_repaint();
    Ok(json!({ "state": state }))
}

/// Every text shape painted so far this pass, with its rect in screen points, back to front.
fn painted_texts(ctx: &Context) -> Vec<Value> {
    let layers: Vec<egui::LayerId> = ctx.memory(|memory| memory.layer_ids().collect());
    let mut texts = Vec::new();
    for layer in layers {
        let to_screen = ctx.layer_transform_to_global(layer).unwrap_or_default();
        let name = format!("{:?}", layer.order);
        ctx.graphics(|graphics| {
            let Some(list) = graphics.get(layer) else { return };
            for clipped in list.all_entries() {
                let transform = to_screen * clipped.transform_after_tessellation;
                collect_texts(&clipped.shape, clipped.clip_rect, transform, &name, &mut texts);
            }
        });
    }
    texts
}

/// The texts in `shape`, recursing into nested lists; a text wholly outside `clip` is not shown.
fn collect_texts(shape: &Shape, clip: Rect, to_screen: TSTransform, layer: &str, out: &mut Vec<Value>) {
    match shape {
        Shape::Vec(shapes) => {
            for shape in shapes {
                collect_texts(shape, clip, to_screen, layer, out);
            }
        }
        Shape::Text(text) => {
            let words = text.galley.text();
            let rect = text.galley.rect.translate(text.pos.to_vec2());
            if words.trim().is_empty() || !clip.intersects(rect) {
                return;
            }
            let rect = to_screen.mul_rect(rect);
            let round = |v: f32| (f64::from(v) * 10.0).round() / 10.0;
            out.push(json!({ "text": words, "x": round(rect.min.x), "y": round(rect.min.y), "w": round(rect.width()), "h": round(rect.height()), "layer": layer }));
        }
        _ => {}
    }
}

/// The Python door as `doc.state` reports it: its state, why it is down, its start time to `hello`, its pid.
fn python_state() -> Value {
    use axibridge_document::door::{self, Status};
    let (status, why) = match door::status() {
        Status::Off => ("off", None),
        Status::Starting => ("starting", None),
        Status::Up => ("up", None),
        Status::Down(why) => ("down", Some(why)),
    };
    let hello = door::hello();
    json!({ "status": status, "why": why, "start_seconds": hello.as_ref().and_then(|h| h.get("start_seconds")).cloned(),
            "pid": hello.as_ref().and_then(|h| h.get("pid")).cloned() })
}

/// The `doc.*` methods.
fn document(doc: &axibridge_document::host::Remote, method: &str, params: &Value) -> Result<Value, String> {
    match method {
        "doc.state" => {
            let p = doc.published();
            let mut project = p.state.to_python_json();
            if let Some(o) = project.as_object_mut() {
                o.insert("edit_rev".into(), json!(p.rev));
                o.insert("dirty".into(), json!(p.dirty));
            }
            let unsupported = p.unsupported.as_ref().filter(|(rev, _)| *rev == p.rev).map(|(_, what)| what.clone());
            let assets: Vec<Value> = crate::local::assets()
                .iter()
                .map(|a| json!({ "name": a.name, "width": a.width, "height": a.height, "frames": a.frames }))
                .collect();
            // Which engine made each layer's source geometry (DOCUMENT.md C2), by layer id.
            let made_with: serde_json::Map<String, Value> = p.state.geometry.iter().map(|(id, g)| (id.clone(), g.made_with.clone().unwrap_or(Value::Null))).collect();
            Ok(json!({ "project": project, "rev": p.rev, "can_undo": p.can_undo, "can_redo": p.can_redo, "dirty": p.dirty,
                       "backend": "document", "unsupported": unsupported, "assets": assets, "python": python_state(), "made_with": made_with }))
        }
        "doc.resolved" => {
            let p = doc.published();
            let points = params.get("points").and_then(Value::as_bool).unwrap_or(false);
            let want_exact = params.get("exact").and_then(Value::as_bool).unwrap_or(false);
            let Some((rev, exact, drawing)) = p.drawing.as_ref().filter(|(rev, exact, _)| *rev == p.rev && (*exact || !want_exact)) else {
                let unsupported = p.unsupported.as_ref().filter(|(rev, _)| *rev == p.rev).map(|(_, what)| what.clone());
                return Ok(json!({ "ready": false, "rev": p.rev, "unsupported": unsupported }));
            };
            let resolved = crate::local::resolved_of(&p.state, drawing, &crate::local::pen_library());
            let shas: std::collections::HashMap<&str, String> =
                drawing.layers.iter().map(|(id, paths)| (id.as_str(), axibridge_document::replay::paths_sha(paths))).collect();
            let by_id: std::collections::HashMap<&str, &std::sync::Arc<Vec<axibridge_engine::Path>>> = drawing.layers.iter().map(|(id, p)| (id.as_str(), p)).collect();
            let layers: Vec<Value> = resolved
                .layers
                .iter()
                .map(|l| {
                    let mut out = json!({ "id": l.id, "color": l.color, "line_diameter_mm": l.line_diameter_mm, "opacity": l.opacity,
                                          "points": l.paths.iter().map(|p| p.points.len()).sum::<usize>(), "sha": shas.get(l.id.as_str()) });
                    if points {
                        let filled = by_id.get(l.id.as_str());
                        let paths: Vec<Value> = l.paths.iter().enumerate().map(|(i, p)| {
                            let f = filled.and_then(|f| f.get(i)).is_some_and(|f| f.filled);
                            json!({ "points": p.points, "filled": f })
                        }).collect();
                        out["paths"] = Value::Array(paths);
                    }
                    out
                })
                .collect();
            Ok(json!({ "ready": true, "rev": rev, "exact": exact, "layers": layers, "bed": { "width": resolved.bed.width, "height": resolved.bed.height } }))
        }
        "doc.apply" => crate::agent_uses::apply(doc, params.clone()),
        // File > Versions… for agents (`version_ops.rs`): the lists, keep (a name), restore and delete (an id).
        "doc.versions" | "doc.keep_version" | "doc.restore_version" | "doc.delete_version" => {
            let mut op = params.as_object().cloned().unwrap_or_default();
            op.insert("op".into(), json!(&method[4..]));
            doc.apply(Value::Object(op)).map(|done| done.get("answer").cloned().unwrap_or(Value::Null))
        }
        "doc.request" => {
            let method = params.get("method").and_then(Value::as_str).unwrap_or("GET").to_ascii_uppercase();
            let path = params.get("path").and_then(Value::as_str).ok_or("`path` is required")?;
            let body = params.get("body").cloned().unwrap_or(json!({}));
            let op = axibridge_document::http::op_of(&method, path, &body)?;
            crate::agent_uses::apply(doc, op).map(|done| done.get("answer").cloned().unwrap_or(Value::Null))
        }
        "doc.catalog" => {
            let c = axibridge_document::catalog::catalog();
            Ok(json!({ "modules": { "sources": c.sources, "effects": c.effects } }))
        }
        "doc.log" => Ok(json!(doc.published().log)),
        "doc.timeline" => crate::timeline::control(doc, params),
        "doc.file" => {
            let p = doc.published();
            let root = crate::local::projects_root();
            let documents: Vec<Value> = axibridge_document::file::openable(&root)
                .into_iter()
                .map(|(name, path, is_doc)| json!({ "name": name, "path": path, "document": is_doc }))
                .collect();
            Ok(json!({ "file": p.file, "rev": p.rev, "projects_root": root, "documents": documents }))
        }
        "doc.sheet" | "doc.sheet_request" | "doc.export" => crate::sheets::control(doc, method, params),
        "doc.plot_request" => {
            let target = params.get("target").and_then(Value::as_str).unwrap_or("all");
            let wait = std::time::Duration::from_secs_f64(params.get("wait").and_then(Value::as_f64).unwrap_or(30.0).clamp(0.0, 300.0));
            let (rev, body) = crate::plotting::exact_request(doc, target, wait, None)?;
            Ok(json!({ "rev": rev, "body": body }))
        }
        "doc.plan" => {
            // Attaches only: an engine is never started from here.
            let port = crate::engine::port();
            let base = crate::engine::attached(port).ok_or_else(|| format!("no engine answers on port {port}"))?;
            let target = params.get("target").and_then(Value::as_str).unwrap_or("all");
            let wait = std::time::Duration::from_secs_f64(params.get("wait").and_then(Value::as_f64).unwrap_or(30.0).clamp(0.0, 300.0));
            let (rev, mut body) = crate::plotting::exact_request(doc, target, wait, None)?;
            body["target"] = json!(target);
            let answer = crate::plotting::plan_request(&base, &body)?;
            Ok(json!({ "rev": rev, "engine": base, "plan": answer }))
        }
        "doc.save" => file(doc, Command::Save { tag: 0 }),
        "doc.save_as" => {
            let path = match (params.get("path").and_then(Value::as_str), params.get("name").and_then(Value::as_str)) {
                (Some(path), _) => std::path::PathBuf::from(path),
                (None, Some(name)) => crate::local::save_path(name),
                (None, None) => return Err("`name` or `path` is required".into()),
            };
            let replace = params.get("replace").and_then(Value::as_bool).unwrap_or(false);
            file(doc, Command::SaveAs { path, replace, tag: 0 })
        }
        "doc.open" | "doc.new" => {
            let then = if method == "doc.new" {
                Command::New { tag: 0 }
            } else {
                let path = match (params.get("path").and_then(Value::as_str), params.get("name").and_then(Value::as_str)) {
                    (Some(path), _) => std::path::PathBuf::from(path),
                    (None, Some(name)) => crate::local::path_for(name).ok_or_else(|| format!("no document or project called {name}"))?,
                    (None, None) => return Err("`name` or `path` is required".into()),
                };
                Command::Open { path, tag: 0 }
            };
            settle_unkept(doc, params.get("recovery_action").and_then(Value::as_str))?;
            file(doc, then)
        }
        other => Err(format!("unknown method `{other}`")),
    }
}

/// A file command on the document host, waited for (`Remote::file`).
fn file(doc: &axibridge_document::host::Remote, command: Command) -> Result<Value, String> {
    doc.file(command, std::time::Duration::from_secs(120))
}

/// Unkept work before a replacement: refused without a `recovery_action`, else saved, kept as a recovery point, or
/// discarded with its recovery points (the engine's `_guard_replacement` and its three answers).
fn settle_unkept(doc: &axibridge_document::host::Remote, action: Option<&str>) -> Result<(), String> {
    if !doc.published().dirty {
        return Ok(());
    }
    match action {
        None => Err("unsaved work: pass recovery_action \"save\", \"recover\" or \"discard\"".into()),
        Some("save") => {
            let has_file = doc.published().file.get("path").is_some_and(|p| p.is_string());
            if !has_file {
                return Err("unsaved work in a document with no file yet: doc.save_as it first, or pass \"recover\" or \"discard\"".into());
            }
            file(doc, Command::Save { tag: 0 }).map(drop)
        }
        Some("recover") => doc.checkpoint(std::time::Duration::from_secs(60)).map(drop),
        Some("discard") => file(doc, Command::DiscardRecovery { tag: 0 }).map(drop),
        Some(other) => Err(format!("recovery_action: \"save\", \"recover\" or \"discard\", not \"{other}\"")),
    }
}
