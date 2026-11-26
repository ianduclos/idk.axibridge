//! The Animation dialog (document mode; the timeline bar's Animation… button, or File > Animation…): a dialog of its
//! own as a first placement (the web app keeps the same controls in its Plot tab's Animation panel and a render
//! popup). It holds:
//!
//! - **the frame grid** the bar, the Sheets workspace and the Plot dialog's label share (`timeline::Grid`): Frames,
//!   From and To on the timeline, the speed, Palindrome (A to the end and back without doubling either end);
//! - **a raster preview** of the animation that plays in the window: every frame of the grid resolved exactly (the
//!   plot's path, `sheets::frame`, cached by the document's content) and drawn as a picture of the paper on a thread
//!   of its own; it plays as soon as frames are there, and a frame not drawn yet is waited for and said so, with the
//!   seconds and Cancel;
//! - **exports without a grid**: an animated GIF (`gif.rs`), an MP4 (ffmpeg, when the machine has it; refused with the
//!   reason otherwise), and a zip of one layered SVG a frame (`frame_0000.svg`, the plot options' crop, as the web
//!   app's `/api/animation/export.zip`). Each asks where with the save panel, runs on its thread, counts its frames
//!   and seconds, and stops on Cancel without writing anything.
//!
//! Pictures are 3 px a millimetre (900 px across the bed, the web app's export width); the exports are exactly the
//! frames the preview shows.

use crate::Scene;
use crate::timeline::{self, Grid};
use axibridge_document::export;
use axibridge_document::host::Remote;
use axibridge_document::model::{State, get_str, id_of};
use axibridge_document::sheets::{self, Pass};
use craft::dialogs::{Answer, Dialogs, FileDialog, Wake};
use craft::ui::buttons::Button;
use craft::ui::contract::{Bind, Props as _, Show as _, ShowContainer as _};
use craft::ui::dialog::Dialog;
use craft::ui::display::{Shade, Text};
use craft::ui::runtime::focus::Initial;
use craft::ui::sections::{DialogRole, FooterButton};
use egui::{Ui, vec2};
use serde_json::{Value, json};
use std::path::{Path as FsPath, PathBuf};
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
use std::sync::mpsc::{Receiver, channel};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

/// Pixels a millimetre of every picture (preview and exports).
const K: f64 = 3.0;
const PAPER: [u8; 3] = [0xFF, 0xFC, 0xF0];

/// What an export writes.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Out {
    Gif,
    Mp4,
    Frames,
}

impl Out {
    fn of(s: &str) -> Result<Out, String> {
        Ok(match s {
            "gif" => Out::Gif,
            "mp4" => Out::Mp4,
            "frames" | "zip" => Out::Frames,
            other => return Err(format!("unknown animation export `{other}` (gif, mp4, frames)")),
        })
    }
    fn noun(self) -> &'static str {
        match self {
            Out::Gif => "the animation as GIF",
            Out::Mp4 => "the animation as MP4",
            Out::Frames => "the frames as SVGs",
        }
    }
    fn file_name(self, name: &str, g: &Grid) -> String {
        let base = export::safe_name(name);
        match self {
            Out::Gif => format!("{base}_{}f_{}fps.gif", g.times().len(), g.fps),
            Out::Mp4 => format!("{base}_{}f_{}fps.mp4", g.times().len(), g.fps),
            Out::Frames => format!("{base}_frames.zip"),
        }
    }
}

/// The preview's frames on their way.
struct Render {
    rev: u64,
    grid: Grid,
    times: Vec<f64>,
    started: Instant,
    stop: Arc<AtomicBool>,
    rx: Receiver<(usize, Result<egui::ColorImage, String>)>,
    got: usize,
    ended: Option<f64>,
    error: Option<String>,
}

/// An export on its way.
struct Job {
    noun: &'static str,
    path: PathBuf,
    started: Instant,
    stop: Arc<AtomicBool>,
    done: Arc<AtomicUsize>,
    total: usize,
    encoding: Arc<AtomicBool>,
    rx: Receiver<Result<Value, String>>,
}

/// The export running (one at a time, the dialog's or an agent's) and the last one's outcome: process-wide, so the
/// control channel (which has no Scene) starts and reads them as the dialog does.
static JOB: Mutex<Option<Job>> = Mutex::new(None);
static LAST: Mutex<Value> = Mutex::new(Value::Null);

fn job() -> std::sync::MutexGuard<'static, Option<Job>> {
    JOB.lock().unwrap_or_else(std::sync::PoisonError::into_inner)
}

fn open_id() -> egui::Id {
    egui::Id::unique("axibridge-animation-dialog-open")
}

/// Whether the dialog is open (window state in egui's memory, so the bar, the menu and agents can open it).
pub fn is_open(ctx: &egui::Context) -> bool {
    ctx.data(|d| d.get_temp::<bool>(open_id())).unwrap_or(false)
}

pub fn set_open(ctx: &egui::Context, open: bool) {
    ctx.data_mut(|d| d.insert_temp(open_id(), open));
    ctx.request_repaint();
}

/// The dialog's state (a Scene field): the preview's pictures and the player.
#[derive(Default)]
pub struct Motion {
    /// The menu's Animation… asked for the dialog (opened on the next pass).
    pub want_open: bool,
    render: Option<Render>,
    frames: Vec<Option<egui::TextureHandle>>,
    playing: bool,
    at: usize,
    stepped: Option<Instant>,
    dialogs: Option<Dialogs<Out>>,
    /// Save panels asked for and answered (for `doc.animation`).
    asked: (u32, u32),
}

fn pen_of(state: &State, id: &str) -> String {
    state.layers.iter().find(|l| id_of(l) == id).and_then(|l| get_str(l, "pen_id")).unwrap_or("").to_string()
}

/// The frame of `state` at `t`, its passes (one per layer, in drawing order).
fn frame_passes(state: &State, pens: &[Value], fp: u64, t: f64) -> Result<(Vec<Pass>, Arc<sheets::Frame>), String> {
    let f = sheets::frame(state, pens, &[], fp, Some(t))?;
    let passes = f.layers.iter().map(|(id, paths)| Pass { pen_id: pen_of(state, id), paths: paths.to_vec() }).collect();
    Ok((passes, f))
}

fn picture(state: &State, pens: &[Value], passes: &[Pass]) -> image::RgbImage {
    crate::output::raster(&crate::output::raster_layers(state, pens, passes), state.bed(), state.view() == "portrait", K)
}

/// The pen colours a drawing may use, for the GIF palette.
fn inks(state: &State, pens: &[Value]) -> Vec<[u8; 3]> {
    let mut out: Vec<[u8; 3]> = Vec::new();
    let mut ids: Vec<String> = state.layers.iter().map(|l| get_str(l, "pen_id").unwrap_or("").to_string()).collect();
    ids.dedup();
    for id in ids {
        let c = crate::output::rgb(&sheets::pen_label(state, pens, &id).1);
        if !out.contains(&c) {
            out.push(c);
        }
    }
    out
}

fn ffmpeg() -> Option<PathBuf> {
    let mut dirs: Vec<PathBuf> = std::env::var_os("PATH").map(|p| std::env::split_paths(&p).collect()).unwrap_or_default();
    dirs.extend(["/opt/homebrew/bin", "/usr/local/bin", "/usr/bin"].map(PathBuf::from));
    dirs.into_iter().map(|d| d.join("ffmpeg")).find(|p| p.is_file())
}

/// Writes `out` of `state` over `grid` to `path`; `stop` ends it between frames (nothing is written then).
pub fn run(state: &State, out: Out, grid: &Grid, path: &FsPath, stop: &AtomicBool, done: &AtomicUsize, encoding: &AtomicBool) -> Result<Value, String> {
    let pens = crate::output::library();
    let fp = sheets::fingerprint(state, &pens);
    let cancelled = || Err::<Value, String>("cancelled".into());
    let mut any = false;
    match out {
        Out::Frames => {
            let times: Vec<f64> = (0..grid.frames).map(|k| grid.t(k)).collect();
            let mut entries = Vec::new();
            for (i, t) in times.iter().enumerate() {
                if stop.load(Ordering::Relaxed) {
                    return cancelled();
                }
                let (_, f) = frame_passes(state, &pens, fp, *t)?;
                any |= f.layers.iter().any(|(_, p)| !p.is_empty());
                let drawing = axibridge_document::resolve::Drawing { layers: f.layers.clone() };
                entries.push((format!("frame_{i:04}.svg"), export::drawing_svg(state, &pens, &drawing).into_bytes()));
                done.store(i + 1, Ordering::Relaxed);
            }
            if !any {
                return Err("project resolves to no geometry — nothing to export".into());
            }
            let bytes = export::zip(&entries)?;
            export::write_atomic(path, &bytes)?;
            Ok(json!({"path": path, "bytes": bytes.len(), "files": entries.len()}))
        }
        Out::Gif | Out::Mp4 => {
            let ffmpeg = if out == Out::Mp4 {
                Some(ffmpeg().ok_or("ffmpeg not found on this machine — install it (e.g. `brew install ffmpeg`) or use the GIF export instead")?)
            } else {
                None
            };
            let mut pictures = Vec::new();
            for (i, t) in grid.times().iter().enumerate() {
                if stop.load(Ordering::Relaxed) {
                    return cancelled();
                }
                let (passes, _) = frame_passes(state, &pens, fp, *t)?;
                any |= passes.iter().any(|p| !p.paths.is_empty());
                pictures.push(picture(state, &pens, &passes));
                done.store(i + 1, Ordering::Relaxed);
            }
            if !any {
                return Err("project resolves to no geometry — nothing to export".into());
            }
            encoding.store(true, Ordering::Relaxed);
            let bytes = match ffmpeg {
                None => {
                    let (w, h) = pictures[0].dimensions();
                    let delay = (100.0 / grid.fps).round().max(1.0) as u16;
                    let mut gif = crate::gif::Writer::new(w, h, crate::gif::palette(PAPER, &inks(state, &pens)), delay);
                    for p in &pictures {
                        if stop.load(Ordering::Relaxed) {
                            return cancelled();
                        }
                        gif.frame(p.as_raw());
                    }
                    gif.finish()
                }
                Some(ffmpeg) => mp4(&ffmpeg, &pictures, grid.fps, stop)?,
            };
            export::write_atomic(path, &bytes)?;
            Ok(json!({"path": path, "bytes": bytes.len(), "files": 1, "frames": pictures.len()}))
        }
    }
}

/// The frames through ffmpeg (H.264, yuv420p, even dimensions by a paper border), in a temporary folder of its own.
fn mp4(ffmpeg: &FsPath, pictures: &[image::RgbImage], fps: f64, stop: &AtomicBool) -> Result<Vec<u8>, String> {
    static N: AtomicUsize = AtomicUsize::new(0);
    let dir = std::env::temp_dir().join(format!("axibridge-mp4-{}-{}", std::process::id(), N.fetch_add(1, Ordering::Relaxed)));
    std::fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    let result = (|| {
        for (i, p) in pictures.iter().enumerate() {
            let (w, h) = p.dimensions();
            let mut even = image::RgbImage::from_pixel(w + w % 2, h + h % 2, image::Rgb(PAPER));
            image::imageops::replace(&mut even, p, 0, 0);
            std::fs::write(dir.join(format!("frame_{i:05}.png")), crate::output::png_bytes(&even)?).map_err(|e| e.to_string())?;
        }
        let out = dir.join("out.mp4");
        let mut child = std::process::Command::new(ffmpeg)
            .args(["-y", "-loglevel", "error", "-framerate", &format!("{}", fps.round() as u32), "-i"])
            .arg(dir.join("frame_%05d.png"))
            .args(["-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart"])
            .arg(&out)
            .stdin(std::process::Stdio::null())
            .stdout(std::process::Stdio::null())
            .stderr(std::process::Stdio::piped())
            .spawn()
            .map_err(|e| format!("ffmpeg did not start: {e}"))?;
        loop {
            if stop.load(Ordering::Relaxed) {
                let _ = child.kill();
                let _ = child.wait();
                return Err("cancelled".to_string());
            }
            if let Some(status) = child.try_wait().map_err(|e| e.to_string())? {
                if !status.success() {
                    let mut err = String::new();
                    if let Some(mut e) = child.stderr.take() {
                        let _ = std::io::Read::read_to_string(&mut e, &mut err);
                    }
                    return Err(format!("ffmpeg failed: {}", err.chars().rev().take(2000).collect::<String>().chars().rev().collect::<String>()));
                }
                break;
            }
            std::thread::sleep(Duration::from_millis(50));
        }
        std::fs::read(&out).map_err(|e| e.to_string())
    })();
    let _ = std::fs::remove_dir_all(&dir);
    result
}

/// Starts an export of `state` to `path` (refused while one runs).
pub fn start(ctx: &egui::Context, state: State, out: Out, grid: Grid, path: PathBuf) -> Result<(), String> {
    let total = if out == Out::Frames { grid.frames } else { grid.times().len() };
    start_with(ctx, out.noun(), total, path.clone(), move |s, d, e| run(&state, out, &grid, &path, s, d, e))
}

type Work = Box<dyn FnOnce(&AtomicBool, &AtomicUsize, &AtomicBool) -> Result<Value, String> + Send>;

/// Runs `work` as the one export off the window's thread (`stop`, frames done, encoding), reported as an export.
fn start_with(ctx: &egui::Context, noun: &'static str, total: usize, path: PathBuf, work: impl FnOnce(&AtomicBool, &AtomicUsize, &AtomicBool) -> Result<Value, String> + Send + 'static) -> Result<(), String> {
    let mut slot = job();
    if slot.is_some() {
        return Err("an export is already running".into());
    }
    let work: Work = Box::new(work);
    let (stop, done, encoding) = (Arc::new(AtomicBool::new(false)), Arc::new(AtomicUsize::new(0)), Arc::new(AtomicBool::new(false)));
    let (send, rx) = channel();
    let (s, d, e, wake) = (stop.clone(), done.clone(), encoding.clone(), ctx.clone());
    std::thread::Builder::new()
        .name("export".into())
        .spawn(move || {
            let _ = send.send(work(&s, &d, &e));
            wake.request_repaint();
        })
        .map_err(|e| e.to_string())?;
    *slot = Some(Job { noun, path, started: Instant::now(), stop, done, total, encoding, rx });
    Ok(())
}

/// `doc.export {…, wait: false}`: a sheet, tray or drawing export (`output::run`) off the window's thread; its
/// outcome is `doc.animation`'s `last_export` (`exporting` while it runs).
pub fn export_in_background(ctx: &egui::Context, doc: &Remote, params: &Value) -> Result<Value, String> {
    let kind = crate::output::Kind::of(params.get("kind").and_then(Value::as_str).ok_or("`kind` is required")?, params)?;
    let path = PathBuf::from(params.get("path").and_then(Value::as_str).ok_or("`path` is required")?);
    if path.exists() && !params.get("replace").and_then(Value::as_bool).unwrap_or(false) {
        return Err(format!("{} exists: pass replace: true to write over it", path.display()));
    }
    let (remote, noun) = (doc.clone(), kind.noun());
    start_with(ctx, noun, 1, path.clone(), move |_, d, _| {
        let r = crate::output::run(&remote, &kind, &path);
        d.store(1, Ordering::Relaxed);
        r
    })?;
    Ok(json!({"started": noun, "path": params.get("path"), "poll": "doc.animation (exporting, last_export)"}))
}

/// Stops the running export between frames (or ffmpeg); nothing is written.
pub fn cancel_export() {
    if let Some(j) = job().as_ref() {
        j.stop.store(true, Ordering::Relaxed);
    }
}

fn export_line(j: &Job) -> String {
    let secs = j.started.elapsed().as_secs_f64();
    if j.encoding.load(Ordering::Relaxed) {
        format!("exporting {}: encoding {} frames… {secs:.0} s · Cancel in the Animation dialog stops it", j.noun, j.total)
    } else {
        format!("exporting {}: frame {} of {}… {secs:.0} s · Cancel in the Animation dialog stops it", j.noun, j.done.load(Ordering::Relaxed), j.total)
    }
}

/// An export that ended: its line for the status bar (and `LAST` set); a running one: its progress line. A worker
/// that died (a panic) ends the job too, with that said.
fn poll(ctx: &egui::Context) -> Option<String> {
    let mut slot = job();
    let j = slot.as_ref()?;
    let result = match j.rx.try_recv() {
        Ok(result) => result,
        Err(std::sync::mpsc::TryRecvError::Disconnected) => Err("the export stopped with an internal error (see the app's log)".into()),
        Err(std::sync::mpsc::TryRecvError::Empty) => {
            ctx.request_repaint_after(Duration::from_millis(200));
            return Some(export_line(j));
        }
    };
    let secs = j.started.elapsed().as_secs_f64();
    let line = match &result {
        Ok(v) => format!("exported {} to {} ({secs:.1} s)", j.noun, v["path"].as_str().unwrap_or("?")),
        Err(e) if e == "cancelled" => format!("export of {} cancelled; nothing written", j.noun),
        Err(e) => format!("export refused: {e}"),
    };
    *LAST.lock().unwrap_or_else(std::sync::PoisonError::into_inner) = match result {
        Ok(v) => json!({"ok": true, "kind": j.noun, "result": v, "seconds": secs}),
        Err(e) => json!({"ok": false, "kind": j.noun, "error": e}),
    };
    *slot = None;
    Some(line)
}

fn preview_id() -> egui::Id {
    egui::Id::unique("axibridge-animation-preview-report")
}

/// What `doc.animation` reports: the grid, the preview (as the last pass left it), the export running, the last one.
pub fn report(ctx: &egui::Context) -> Value {
    // An export that ended is settled here too, so an agent never waits on the window's next pass.
    if job().as_ref().is_some_and(|j| j.done.load(Ordering::Relaxed) >= j.total) {
        let _ = poll(ctx);
    }
    let g = timeline::grid(ctx);
    let preview = ctx.data(|d| d.get_temp::<Value>(preview_id())).unwrap_or(Value::Null);
    let exporting = job().as_ref().map(|j| json!({"kind": j.noun, "path": j.path, "done": j.done.load(Ordering::Relaxed), "total": j.total, "encoding": j.encoding.load(Ordering::Relaxed), "elapsed": j.started.elapsed().as_secs_f64()}));
    json!({
        "open": is_open(ctx),
        "grid": {"frames": g.frames, "t_from": g.t_from, "t_to": g.t_to, "fps": g.fps, "palindrome": g.palindrome, "times": g.times()},
        "preview": preview,
        "exporting": exporting,
        "last_export": LAST.lock().unwrap_or_else(std::sync::PoisonError::into_inner).clone(),
        "ffmpeg": ffmpeg().is_some(),
    })
}

impl Motion {
    fn preview_report(&self) -> Value {
        self.render.as_ref().map_or(Value::Null, |r| json!({
            "rev": r.rev, "frames": r.times.len(), "drawn": r.got, "seconds": r.ended.unwrap_or_else(|| r.started.elapsed().as_secs_f64()),
            "done": r.ended.is_some(), "error": r.error, "playing": self.playing, "at": self.at,
            "size": self.frames.iter().flatten().next().map(|t| t.size()),
            "panels": {"asked": self.asked.0, "answered": self.asked.1},
        }))
    }

    fn dialogs(&mut self, ctx: &egui::Context) -> &mut Dialogs<Out> {
        self.dialogs.get_or_insert_with(|| {
            let wake = ctx.clone();
            let mut d = Dialogs::new(Wake::new(move || wake.request_repaint()));
            if let Some(dir) = std::env::var_os("AXIBRIDGE_SAVE_FILE_ANSWER") {
                let dir = PathBuf::from(dir);
                d.set_override(Some(Box::new(move |req| match req {
                    craft::dialogs::Request::File(f) => Answer::Paths(vec![dir.join(f.file_name.clone().unwrap_or_else(|| "export".into()))]),
                    _ => Answer::Cancelled,
                })));
            }
            d
        })
    }

    /// Keeps the preview current: a new revision or grid starts a new render (the old one stops between frames).
    fn want(&mut self, ctx: &egui::Context, remote: &Remote, grid: &Grid) {
        let p = remote.published();
        let current = self.render.as_ref().is_some_and(|r| r.rev == p.rev && r.grid == *grid);
        if current {
            return;
        }
        if let Some(r) = &self.render {
            r.stop.store(true, Ordering::Relaxed);
        }
        let times = grid.times();
        let stop = Arc::new(AtomicBool::new(false));
        let (send, rx) = channel();
        let (state, ts, s, wake) = (p.state.clone(), times.clone(), stop.clone(), ctx.clone());
        let _ = std::thread::Builder::new().name("animation-preview".into()).spawn(move || {
            let pens = crate::output::library();
            let fp = sheets::fingerprint(&state, &pens);
            for (i, t) in ts.iter().enumerate() {
                if s.load(Ordering::Relaxed) {
                    return;
                }
                let img = frame_passes(&state, &pens, fp, *t).map(|(passes, _)| {
                    let p = picture(&state, &pens, &passes);
                    egui::ColorImage::from_rgb([p.width() as usize, p.height() as usize], p.as_raw())
                });
                let failed = img.is_err();
                if send.send((i, img)).is_err() || failed {
                    return;
                }
                wake.request_repaint();
            }
        });
        self.frames = vec![None; times.len()];
        self.at = self.at.min(times.len().saturating_sub(1));
        self.render = Some(Render { rev: p.rev, grid: grid.clone(), times, started: Instant::now(), stop, rx, got: 0, ended: None, error: None });
    }

    fn receive(&mut self, ctx: &egui::Context) {
        let Some(r) = self.render.as_mut() else { return };
        while let Ok((i, img)) = r.rx.try_recv() {
            match img {
                Ok(img) => {
                    // Repeated times (the palindrome's way back) share their picture's texture.
                    let same = r.times[..i.min(r.times.len())].iter().position(|t| *t == r.times[i]).and_then(|j| self.frames.get(j).cloned().flatten());
                    if let Some(slot) = self.frames.get_mut(i) {
                        *slot = Some(same.unwrap_or_else(|| ctx.load_texture(format!("axibridge-anim-{i}"), img, egui::TextureOptions::LINEAR)));
                    }
                    r.got += 1;
                }
                Err(e) => r.error = Some(e),
            }
            if r.got == r.times.len() && r.ended.is_none() {
                r.ended = Some(r.started.elapsed().as_secs_f64());
            }
        }
    }
}

/// The dialog, each pass (and the export's progress in the status bar, whether or not it is open).
pub fn show(ui: &mut Ui, scene: &mut Scene) {
    let ctx = ui.ctx().clone();
    let remote = scene.worker.remote();
    let name = scene.name.clone();
    let m = &mut scene.motion;
    if std::mem::take(&mut m.want_open) {
        set_open(&ctx, true);
    }
    // The save panel's answers start an export.
    let mut said: Option<String> = None;
    if let Some(d) = m.dialogs.as_mut() {
        d.show_pending(None::<&eframe::Frame>);
        for (out, answer) in d.take_answers() {
            m.asked.1 += 1;
            if let (Answer::Paths(paths), Some(remote)) = (answer, remote.as_ref())
                && let Some(path) = paths.first()
                && let Err(e) = start(&ctx, remote.published().state, out, timeline::grid(&ctx), path.clone())
            {
                said = Some(e);
            }
        }
    }
    if let Some(line) = poll(&ctx) {
        said = Some(line);
    }
    if let Some(say) = said {
        scene.status = say;
    }
    let m = &mut scene.motion;
    let Some(remote) = remote.filter(|_| is_open(&ctx)) else {
        if let Some(r) = m.render.take() {
            r.stop.store(true, Ordering::Relaxed);
            m.frames.clear();
            m.playing = false;
        }
        ctx.data_mut(|d| d.insert_temp(preview_id(), Value::Null));
        return;
    };
    let mut g = timeline::grid(&ctx);
    m.want(&ctx, &remote, &g);
    m.receive(&ctx);
    // Play: the next frame once its time is up and it is drawn.
    let n = m.frames.len().max(1);
    if m.playing {
        let due = m.stepped.is_none_or(|s| s.elapsed().as_secs_f64() >= 1.0 / g.fps.max(1.0));
        let next = (m.at + 1) % n;
        if due && m.frames.get(next).is_some_and(Option::is_some) {
            m.at = next;
            m.stepped = Some(Instant::now());
        }
        ctx.request_repaint_after(Duration::from_millis(15));
    }
    if m.render.as_ref().is_some_and(|r| r.ended.is_none()) {
        ctx.request_repaint_after(Duration::from_millis(120));
    }
    let mut open = true;
    let mut ask: Option<Out> = None;
    let mut cancel = false;
    let shown = Dialog::new("Animation")
        .opened(Bind::bound(&mut open))
        .close_on_enter(false)
        .initial_focus(Initial::Keep)
        .buttons([FooterButton::new("Close", DialogRole::Cancel)])
        .show(ui, |ui, _| {
            // The grid, shared with the bar and Sheets.
            ui.horizontal(|ui| {
                Text::new("Frames").show(ui);
                let mut f = g.frames as i64;
                ui.add(egui::DragValue::new(&mut f).range(2..=240).speed(0.2));
                g.frames = f as usize;
                Text::new("From").show(ui);
                ui.add(egui::DragValue::new(&mut g.t_from).range(0.0..=1.0).speed(0.005).max_decimals(3));
                Text::new("To").show(ui);
                ui.add(egui::DragValue::new(&mut g.t_to).range(0.0..=1.0).speed(0.005).max_decimals(3));
                Text::new("fps").show(ui);
                ui.add(egui::DragValue::new(&mut g.fps).range(1.0..=24.0).speed(0.1).max_decimals(0));
                ui.checkbox(&mut g.palindrome, "Palindrome");
            });
            Text::new(format!("{} pictures · {:.2} s a loop · the bar, Sheets and the exports use this grid", g.times().len(), g.times().len() as f64 / g.fps.max(1.0)))
                .shade(Shade::Faint)
                .show(ui);
            ui.add_space(6.0);
            // The preview.
            // Fits 640 x 440 points, whichever way the paper turns.
            let tex = m.frames.get(m.at).cloned().flatten();
            let paper = tex.as_ref().map_or(vec2(300.0, 218.0), |t| t.size_vec2());
            let k = (640.0 / paper.x.max(1.0)).min(440.0 / paper.y.max(1.0));
            let size = paper * k;
            let (rect, _) = ui.allocate_exact_size(size, egui::Sense::hover());
            ui.painter().rect_filled(rect, 2.0, egui::Color32::from_rgb(PAPER[0], PAPER[1], PAPER[2]));
            if let Some(t) = &tex {
                ui.painter().image(t.id(), rect, egui::Rect::from_min_max(egui::pos2(0.0, 0.0), egui::pos2(1.0, 1.0)), egui::Color32::WHITE);
            }
            if let Some(r) = &m.render {
                if let Some(e) = &r.error {
                    ui.painter().text(rect.center(), egui::Align2::CENTER_CENTER, format!("cannot draw the animation: {e}"), egui::FontId::proportional(14.0), ui.visuals().error_fg_color);
                } else if tex.is_none() {
                    ui.painter().text(rect.center(), egui::Align2::CENTER_CENTER, format!("Drawing frame {} of {}… {:.1} s", r.got + 1, r.times.len(), r.started.elapsed().as_secs_f64()), egui::FontId::proportional(14.0), ui.visuals().text_color());
                }
            }
            ui.horizontal(|ui| {
                if Button::new(if m.playing { "Pause" } else { "Play" }).id_salt("anim-play").show(ui).clicked() {
                    m.playing = !m.playing;
                    m.stepped = None;
                }
                if Button::new("Frame −").id_salt("anim-prev").show(ui).clicked() {
                    m.playing = false;
                    m.at = (m.at + n - 1) % n;
                }
                if Button::new("Frame +").id_salt("anim-next").show(ui).clicked() {
                    m.playing = false;
                    m.at = (m.at + 1) % n;
                }
                let t = m.render.as_ref().and_then(|r| r.times.get(m.at)).copied().unwrap_or(0.0);
                Text::new(format!("picture {} of {n} · t {t:.3}", m.at + 1)).show(ui);
                if let Some(r) = &m.render {
                    let line = match (r.ended, &r.error) {
                        (_, Some(_)) => "stopped".to_string(),
                        (Some(s), _) => format!("all {} drawn in {s:.1} s", r.times.len()),
                        (None, _) => format!("drawing {} of {}… {:.1} s", r.got + 1, r.times.len(), r.started.elapsed().as_secs_f64()),
                    };
                    Text::new(line).shade(Shade::Faint).show(ui);
                    if r.ended.is_none() && r.error.is_none() && Button::new("Cancel").id_salt("anim-cancel-preview").show(ui).clicked() {
                        r.stop.store(true, Ordering::Relaxed);
                    }
                }
            });
            ui.add_space(6.0);
            // The exports.
            ui.horizontal(|ui| {
                let running = job().as_ref().map(export_line);
                let busy = running.is_some();
                if Button::new("Export GIF…").id_salt("anim-gif").enabled(!busy).show(ui).clicked() {
                    ask = Some(Out::Gif);
                }
                let mp4 = ffmpeg().is_some();
                let tip = if mp4 { "H.264 through ffmpeg" } else { "ffmpeg not found on this machine (brew install ffmpeg); the GIF export needs nothing" };
                if Button::new("Export MP4…").id_salt("anim-mp4").enabled(!busy && mp4).tooltip(tip).show(ui).clicked() {
                    ask = Some(Out::Mp4);
                }
                if Button::new("Export frames (SVG zip)…").id_salt("anim-zip").enabled(!busy).show(ui).clicked() {
                    ask = Some(Out::Frames);
                }
                if let Some(line) = running {
                    Text::new(line).shade(Shade::Muted).show(ui);
                    if Button::new("Cancel export").id_salt("anim-cancel-export").show(ui).clicked() {
                        cancel = true;
                    }
                }
            });
        });
    if cancel {
        cancel_export();
    }
    if let Some(out) = ask {
        let panel = FileDialog::save()
            .title(format!("Export {}", out.noun()))
            .filter(match out { Out::Gif => "GIF image", Out::Mp4 => "MP4 video", Out::Frames => "Zip archive" }, &[match out { Out::Gif => "gif", Out::Mp4 => "mp4", Out::Frames => "zip" }])
            .file_name(out.file_name(&name, &g))
            .directory(crate::local::projects_root());
        m.asked.0 += 1;
        m.dialogs(&ctx).ask(panel, out);
        // The panel's answer is read on a later pass: make sure there is one (a window in the back gets no input).
        ctx.request_repaint();
    }
    ctx.data_mut(|d| d.insert_temp(preview_id(), m.preview_report()));
    if !open || shown.closed.is_some() {
        set_open(&ctx, false);
        m.playing = false;
    }
    if g != timeline::grid(&ctx) {
        timeline::set_grid(&ctx, g);
    }
}

/// `doc.animation {action?, …}`: the grid, the preview, the export running and the last one (`report`); `action`
/// "open" or "close" shows or hides the dialog, "grid" sets the frame grid (`frames`, `t_from`, `t_to`, `fps`,
/// `palindrome`), "export" starts an export of the document as it is now (`kind` gif, mp4 or frames; `path`; an
/// existing file only with `replace: true`) and answers at once: its frames, seconds and outcome are in this method's
/// `exporting` and `last_export`; "cancel" stops it. It runs off the window's thread.
pub fn control(ctx: &egui::Context, doc: &Remote, params: &Value) -> Result<Value, String> {
    let action = params.get("action").and_then(Value::as_str).unwrap_or("");
    match action {
        "" => {}
        "open" => set_open(ctx, true),
        "close" => set_open(ctx, false),
        "cancel" => cancel_export(),
        "grid" => {
            let mut g = timeline::grid(ctx);
            if let Some(v) = params.get("frames").and_then(Value::as_u64) {
                g.frames = v as usize;
            }
            if let Some(v) = params.get("t_from").and_then(Value::as_f64) {
                g.t_from = v;
            }
            if let Some(v) = params.get("t_to").and_then(Value::as_f64) {
                g.t_to = v;
            }
            if let Some(v) = params.get("fps").and_then(Value::as_f64) {
                g.fps = v;
            }
            if let Some(v) = params.get("palindrome").and_then(Value::as_bool) {
                g.palindrome = v;
            }
            timeline::set_grid(ctx, g);
            ctx.request_repaint();
        }
        "export" => {
            let out = Out::of(params.get("kind").and_then(Value::as_str).ok_or("`kind` is required (gif, mp4, frames)")?)?;
            let path = PathBuf::from(params.get("path").and_then(Value::as_str).ok_or("`path` is required")?);
            if path.exists() && !params.get("replace").and_then(Value::as_bool).unwrap_or(false) {
                return Err(format!("{} exists (pass replace: true to write over it)", path.display()));
            }
            start(ctx, doc.published().state, out, timeline::grid(ctx), path)?;
        }
        other => return Err(format!("unknown action `{other}` (open, close, grid, export, cancel)")),
    }
    Ok(report(ctx))
}
