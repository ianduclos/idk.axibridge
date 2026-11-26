//! Sheets (document mode): a tab beside Layers (Z5, "more panel tab for me i feel"; File > Sheets… brings it to the
//! front). While the tab is in front the canvas shows ONE sheet and says which in its label: the live grid sheet (a
//! page of the flip-book laid out from the document's master timeline), or a frozen tray sheet. Plot… from the tab
//! (or File > Plot… while it is in front) plots exactly that, pass by pass: the label is the contract (CLAUDE.md "Plot
//! plots what the canvas shows"). With the tab behind, the canvas shows the drawing and Plot plots it.
//!
//! The tab, in groups with one main action (Plot…): the layout (1, 2, 4 or 16 frames a page, or any cols x rows),
//! the grid (1, 2, 4 or 16 frames a page, or any cols x rows), frames and their time
//! range, margin, crop (timeline or full), crosshair marks, the page stepper and the page's passes;
//! Capture to tray, Plot…, the exports; then the tray: every capture group with its sheets (click to
//! show one), and per group Rename, Duplicate, Re-bake, Move up / down, Delete, Insert as layers and
//! Export. Every tray action is one document operation (`ops::staging`), one undo step.
//!
//! Laying a page out resolves every frame of the flip-book exactly (the shared scale needs all of
//! them), on a thread of its own: the old page fades under a veil, a badge counts the frames and the
//! seconds, and Cancel (or Escape) stops it between frames. Frames are cached by the document's
//! content, so stepping pages, a capture and an export after a preview resolve nothing again.

use crate::Scene;
use crate::output::Kind;
use axibridge_document::host::Remote;
use axibridge_document::sheets::{self, Crop, Frame, Pass, Spec};
use axibridge_document::staging;
use craft::ui::buttons::Button;
use craft::ui::contract::{Bind, Props as _, Show as _};
use craft::ui::display::{Shade, Text};
use craft::ui::patterns::form_dialogs::{DialogFields, FieldValue, Param, ParamKind, ParamRows};
use craft::ui::runtime::env::Label;
use craft::ui::text::TextField;
use craft::ui::value_drag::SliderScale;
use egui::{Color32, Pos2, Rect, Stroke, Ui, vec2};
use serde_json::{Value, json};
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
use std::sync::mpsc::{Receiver, channel};
use std::sync::Arc;
use std::time::{Duration, Instant};

/// The document's paper, as the canvas paints it (the main window's colours, `look.rs`).
const PAPER: Color32 = crate::canvas::PAPER;

/// What the stage shows.
#[derive(Clone, Debug, PartialEq)]
pub enum View {
    /// A page of the live grid sheet.
    Live,
    /// A frozen tray sheet: group and sheet ids.
    Tray { group: String, sheet: String },
}

/// A page laid out: what it was made from and its passes.
struct Shown {
    rev: u64,
    spec: Spec,
    page: u32,
    view: View,
    passes: Arc<Vec<Pass>>,
    pages: u32,
    frames: Option<Arc<Vec<Arc<Frame>>>>,
    /// The tray group's geometry already carries pen registration (the web app's captures).
    precompensated: bool,
}

/// A layout on its way.
struct Job {
    rev: u64,
    spec: Spec,
    page: u32,
    started: Instant,
    stop: Arc<AtomicBool>,
    done: Arc<AtomicUsize>,
    total: usize,
    answer: Receiver<Result<(Vec<Arc<Frame>>, Vec<Pass>, u32), String>>,
}

/// The workspace while it is open.
pub struct Workspace {
    spec: Spec,
    page: u32,
    view: View,
    rows: Vec<Param>,
    fields: DialogFields,
    shown: Option<Shown>,
    job: Option<Job>,
    error: Option<String>,
    /// A tray operation on its way (word, started) and its answer.
    pending: Option<(String, Instant, Receiver<Result<Value, String>>)>,
    rename: Option<(String, String)>,
    said: String,
    /// A tray group's title being dragged to a new place (its index).
    drag_group: Option<usize>,
}

/// The Scene's part: the workspace when open, and the exports (which also serve File > Export).
#[derive(Default)]
pub struct Sheets {
    pub ws: Option<Box<Workspace>>,
    pub out: crate::output::Exports,
    pub wanted: bool,
    /// File > Export asked for this (asked where on the next pass).
    pub export_wanted: Option<Kind>,
}

impl Sheets {
    /// What `ui.inspect`'s `sheets` reports: the workspace while open, the export running and the last one.
    pub fn report(&self, front: bool) -> Value {
        json!({
            "open": front && self.ws.is_some(),
            "workspace": self.ws.as_ref().filter(|_| front).map(|w| w.report()),
            "exporting": self.out.busy().map(|(what, s)| json!({"what": what, "elapsed": s})),
            "last_export": self.out.last,
        })
    }
}

fn params(spec: &Spec) -> (Vec<Param>, DialogFields) {
    let mut f = DialogFields::new();
    let crops = vec![("timeline".to_owned(), Label::from("Timeline: one frame box for all")), ("full".to_owned(), Label::from("Full page in every cell"))];
    let rows = vec![
        Param::new("cols", Label::from("Columns"), ParamKind::int(Some(1), Some(12), i64::from(spec.cols))),
        Param::new("rows", Label::from("Rows"), ParamKind::int(Some(1), Some(12), i64::from(spec.rows))),
        Param::new("frames", Label::from("Frames"), ParamKind::int(Some(2), Some(240), i64::from(spec.frames))),
        Param::new("t_from", Label::from("From (timeline)"), ParamKind::range(0.0, 1.0, spec.t_from, SliderScale::Linear)).decimals(2),
        Param::new("t_to", Label::from("To (timeline)"), ParamKind::range(0.0, 1.0, spec.t_to, SliderScale::Linear)).decimals(2),
        Param::new("margin_mm", Label::from("Cell margin mm"), ParamKind::range(0.0, 30.0, spec.margin_mm, SliderScale::Linear)).decimals(1),
        Param::new("crop", Label::from("Crop"), ParamKind::choice(crops, None)),
        Param::new("marks", Label::from("Crosshair marks"), ParamKind::bool(false)).tooltip(Label::from("Registration crosses at the grid's corners, drawn with the first pass")),
    ];
    f.set("cols", FieldValue::Int(i64::from(spec.cols)));
    f.set("rows", FieldValue::Int(i64::from(spec.rows)));
    f.set("frames", FieldValue::Int(i64::from(spec.frames)));
    f.set("t_from", FieldValue::Number(spec.t_from));
    f.set("t_to", FieldValue::Number(spec.t_to));
    f.set("margin_mm", FieldValue::Number(spec.margin_mm));
    f.set("crop", FieldValue::Text(spec.crop.as_str().into()));
    f.set("marks", FieldValue::Bool(spec.marks));
    (rows, f)
}

fn read(f: &DialogFields, old: &Spec) -> Spec {
    let int = |k: &str, d: u32, lo: i64, hi: i64| f.int(k).map_or(d, |v| v.clamp(lo, hi) as u32);
    let num = |k: &str, d: f64, lo: f64, hi: f64| f.number(k).map_or(d, |v| v.clamp(lo, hi));
    Spec {
        cols: int("cols", old.cols, 1, 12),
        rows: int("rows", old.rows, 1, 12),
        frames: int("frames", old.frames, 2, 240),
        t_from: num("t_from", old.t_from, 0.0, 1.0),
        t_to: num("t_to", old.t_to, 0.0, 1.0),
        margin_mm: num("margin_mm", old.margin_mm, 0.0, 30.0),
        crop: f.text("crop").and_then(|c| Crop::parse(c).ok()).unwrap_or(old.crop),
        marks: f.bool("marks").unwrap_or(old.marks),
    }
}

impl Workspace {
    fn new() -> Workspace {
        let spec = Spec::default();
        let (rows, fields) = params(&spec);
        Workspace { spec, page: 0, view: View::Live, rows, fields, shown: None, job: None, error: None, pending: None, rename: None, said: String::new(), drag_group: None }
    }

    fn set_spec(&mut self, spec: Spec) {
        self.spec = spec;
        let (rows, fields) = params(&self.spec);
        self.rows = rows;
        self.fields = fields;
        self.page = self.page.min(self.spec.pages().saturating_sub(1));
    }

    /// The label: what the stage shows, which is what Plot… plots.
    pub fn label(&self) -> String {
        match (&self.view, &self.shown) {
            (View::Live, _) => format!(
                "Live sheet · page {} of {} · {} frames, {} × {} a page · t {:.2} to {:.2}",
                self.page + 1,
                self.spec.pages(),
                self.spec.frames,
                self.spec.cols,
                self.spec.rows,
                self.spec.t_from,
                self.spec.t_to
            ),
            (View::Tray { .. }, Some(s)) => format!("Tray sheet (frozen) · {}", s.pages),
            (View::Tray { .. }, None) => "Tray sheet (frozen)".into(),
        }
    }

    pub fn cancel(&mut self) {
        if let Some(j) = self.job.take() {
            j.stop.store(true, Ordering::SeqCst);
        }
    }

    /// Starts laying out what the view needs, when what is shown is not it.
    fn want(&mut self, remote: &Remote, ctx: &egui::Context, library: &[Value]) {
        let p = remote.published();
        match self.view.clone() {
            View::Live => {
                let fresh = self.shown.as_ref().is_some_and(|s| s.view == View::Live && s.rev == p.rev && s.spec == self.spec && s.page == self.page);
                if fresh {
                    return;
                }
                // A page step over the same frames needs no resolve.
                if let Some(s) = self.shown.as_ref().filter(|s| s.view == View::Live && s.rev == p.rev && s.spec == self.spec)
                    && let Some(frames) = s.frames.clone()
                {
                    match sheets::page_of(&p.state, &frames, &self.spec, self.page) {
                        Ok(pg) => {
                            self.shown = Some(Shown { rev: p.rev, spec: self.spec.clone(), page: self.page, view: View::Live, passes: Arc::new(pg.passes), pages: pg.pages, frames: Some(frames), precompensated: false });
                            self.error = None;
                        }
                        Err(e) => self.error = Some(e),
                    }
                    return;
                }
                if self.job.as_ref().is_some_and(|j| j.rev == p.rev && j.spec == self.spec && j.page == self.page) {
                    return;
                }
                self.cancel();
                if let Err(e) = self.spec.validate() {
                    self.error = Some(e);
                    return;
                }
                let stop = Arc::new(AtomicBool::new(false));
                let done = Arc::new(AtomicUsize::new(0));
                let (send, answer) = channel();
                let (state, spec, page, pens) = (p.state.clone(), self.spec.clone(), self.page, library.to_vec());
                let (stop2, done2, wake) = (stop.clone(), done.clone(), ctx.clone());
                let _ = std::thread::Builder::new().name("sheet-layout".into()).spawn(move || {
                    let r = sheets::frames(&state, &pens, &[], &spec, &|| stop2.load(Ordering::SeqCst), &|d, _| {
                        done2.store(d, Ordering::SeqCst);
                        wake.request_repaint();
                    })
                    .and_then(|frames| sheets::page_of(&state, &frames, &spec, page).map(|pg| (frames, pg.passes, pg.pages)));
                    let _ = send.send(r);
                    wake.request_repaint();
                });
                self.job = Some(Job { rev: p.rev, spec: self.spec.clone(), page: self.page, started: Instant::now(), stop, done, total: self.spec.frames as usize, answer });
            }
            View::Tray { group, sheet } => {
                if self.shown.as_ref().is_some_and(|s| s.view == self.view && s.rev == p.rev) {
                    return;
                }
                self.cancel();
                let groups = staging::list(&p.state);
                let g = groups.iter().find(|g| g.get("id").and_then(Value::as_str) == Some(group.as_str()));
                let Some(g) = g else {
                    // The group went (an undo, a delete): back to the live sheet.
                    self.view = View::Live;
                    return;
                };
                let sheets_of = g.get("sheets").and_then(Value::as_array).cloned().unwrap_or_default();
                let at = sheets_of.iter().position(|s| s.get("id").and_then(Value::as_str) == Some(sheet.as_str()));
                let name = g.get("name").and_then(Value::as_str).unwrap_or("capture");
                match staging::staged(&p.state, &group, Some(&sheet)) {
                    Ok(passes) => {
                        let pages = format!("{name} · sheet {} of {}", at.map_or(0, |i| i + 1), sheets_of.len());
                        self.shown = Some(Shown {
                            rev: p.rev,
                            spec: self.spec.clone(),
                            page: 0,
                            view: self.view.clone(),
                            passes: Arc::new(passes),
                            pages: 0,
                            frames: None,
                            precompensated: staging::compensated(g),
                        });
                        self.said = pages;
                        self.error = None;
                    }
                    Err(e) => {
                        self.shown = None;
                        self.error = Some(e);
                    }
                }
            }
        }
    }

    fn receive(&mut self) {
        let Some(job) = &self.job else { return };
        if let Ok(r) = job.answer.try_recv() {
            let job = self.job.take().unwrap();
            match r {
                Ok((frames, passes, pages)) => {
                    self.shown = Some(Shown { rev: job.rev, spec: job.spec, page: job.page, view: View::Live, passes: Arc::new(passes), pages, frames: Some(Arc::new(frames)), precompensated: false });
                    self.error = None;
                }
                Err(e) if e == "cancelled" => {}
                Err(e) => self.error = Some(e),
            }
        }
    }

    /// What Plot… hands over for what the stage shows: its label, and the request for a target.
    pub fn plot_source(&self, remote: &Remote, library: &[Value]) -> Option<crate::plotting::Shown> {
        let s = self.shown.as_ref().filter(|s| s.view == self.view)?;
        if self.view == View::Live && (s.spec != self.spec || s.page != self.page) {
            return None;
        }
        let rev = s.rev;
        let passes = s.passes.clone();
        let label = if self.view == View::Live { self.label() } else { format!("Tray sheet (frozen) · {}", self.said) };
        let remote = remote.clone();
        let name = format!("{} [{}]", remote.published().state.meta.get("name").and_then(Value::as_str).unwrap_or("untitled"), label);
        let _ = library;
        Some(crate::plotting::Shown {
            label,
            precompensated: s.precompensated,
            request: Arc::new(move |target: &str| {
                let p = remote.published();
                if p.rev != rev {
                    return Err("the document changed since this sheet was laid out: look at it again in Sheets, then plot".into());
                }
                Ok((rev, sheets::request(&p.state, &name, &passes, target)))
            }),
        })
    }

    /// What `ui.inspect`'s `sheets` reports.
    pub fn report(&self) -> Value {
        json!({
            "view": match &self.view { View::Live => json!("live"), View::Tray { group, sheet } => json!({"group": group, "sheet": sheet}) },
            "label": self.label(),
            "spec": self.spec.to_json(), "page": self.page, "pages": self.spec.pages(),
            "shown": self.shown.as_ref().map(|s| json!({"rev": s.rev, "page": s.page, "pages": s.pages, "passes": s.passes.iter().map(|p| json!({"pen_id": p.pen_id, "paths": p.paths.len(), "points": p.paths.iter().map(|x| x.points.len()).sum::<usize>()})).collect::<Vec<_>>(), "current": s.spec == self.spec && s.page == self.page && s.view == self.view})),
            "waiting": self.job.as_ref().map(|j| json!({"elapsed": j.started.elapsed().as_secs_f64(), "done": j.done.load(Ordering::SeqCst), "total": j.total})),
            "pending": self.pending.as_ref().map(|(w, t, _)| json!({"what": w, "elapsed": t.elapsed().as_secs_f64()})),
            "error": self.error,
        })
    }
}

impl Scene {
    /// File > Sheets…: opens the workspace (document mode).
    pub fn open_sheets(&mut self) {
        if !self.is_document() {
            self.status = "Sheets is for documents; in engine mode the web app's Plot tab has them".into();
            return;
        }
        if self.sheets.ws.is_none() {
            self.sheets.ws = Some(Box::new(Workspace::new()));
        }
        self.tab_wanted = Some(crate::Panel::Sheets);
        self.status = "Sheets: the canvas shows one sheet; Plot… plots it".into();
    }

    /// File > Export…: asks where, then writes (`output.rs`).
    pub fn export(&mut self, ctx: &egui::Context, kind: Kind) {
        if !self.is_document() {
            self.status = "Export is for documents; in engine mode the web app exports".into();
            return;
        }
        let name = self.worker.remote().map(|r| r.published().state.meta.get("name").and_then(Value::as_str).unwrap_or("untitled").to_string()).unwrap_or_default();
        self.sheets.out.ask(ctx, kind, &name);
    }

    /// Plot… while the Sheets workspace is open plots what its stage shows; None when it is closed.
    pub fn sheet_plot_source(&self) -> Option<Result<crate::plotting::Shown, String>> {
        if !self.sheets_front {
            return None;
        }
        let ws = self.sheets.ws.as_ref()?;
        let remote = self.worker.remote()?;
        Some(ws.plot_source(&remote, &self.library.pens).ok_or_else(|| "the sheet is still being laid out (or could not be): Plot… waits for the page shown".to_string()))
    }
}

/// A tray operation on a thread: the document answers, the column says it.
fn tray(ws: &mut Workspace, remote: &Remote, ctx: &egui::Context, word: &str, op: Value) {
    if ws.pending.is_some() {
        return;
    }
    let (send, answer) = channel();
    let (remote, wake) = (remote.clone(), ctx.clone());
    let _ = std::thread::Builder::new().name("tray".into()).spawn(move || {
        let _ = send.send(remote.apply(op));
        wake.request_repaint();
    });
    ws.pending = Some((word.to_string(), Instant::now(), answer));
}

/// The machine frame onto the stage's paper rect (the document's `bed`, width x height).
fn to_screen(paper: Rect, bed: (f64, f64), portrait: bool, (x, y): (f64, f64)) -> Pos2 {
    let k = if portrait { paper.width() as f64 / bed.1 } else { paper.width() as f64 / bed.0 };
    let (sx, sy) = if portrait { ((bed.1 - y) * k, x * k) } else { (x * k, y * k) };
    paper.min + vec2(sx as f32, sy as f32)
}

fn colour(hex: &str) -> Color32 {
    let h = hex.trim_start_matches('#');
    let full: String = if h.len() == 3 { h.chars().flat_map(|c| [c, c]).collect() } else { h.to_string() };
    let b = |i: usize| full.get(i..i + 2).and_then(|s| u8::from_str_radix(s, 16).ok()).unwrap_or(0x26);
    Color32::from_rgb(b(0), b(2), b(4))
}

/// Every pass on the paper in its pen's colour; very large pages are thinned for the screen only.
fn paint(painter: &egui::Painter, paper: Rect, portrait: bool, state: &axibridge_document::model::State, pens: &[Value], passes: &[Pass], alpha: f32) {
    let total: usize = passes.iter().flat_map(|p| p.paths.iter()).map(|p| p.points.len()).sum();
    let every = (total / 400_000).max(1);
    let bed = state.bed();
    let k = paper.width() / if portrait { bed.1 as f32 } else { bed.0 as f32 };
    for p in passes {
        let (_, hex) = sheets::pen_label(state, pens, &p.pen_id);
        let w = (axibridge_document::export::width_of(state, pens, &p.pen_id) as f32 * k).clamp(0.6, 2.5);
        let stroke = Stroke::new(w, colour(&hex).gamma_multiply(alpha));
        for path in &p.paths {
            let n = path.points.len();
            let pts: Vec<Pos2> = path.points.iter().enumerate().filter(|(i, _)| i % every == 0 || *i == n - 1).map(|(_, &q)| to_screen(paper, bed, portrait, q)).collect();
            if pts.len() > 1 {
                painter.add(egui::Shape::line(pts, stroke));
            }
        }
    }
}

fn fit(r: Rect, a: f32) -> Rect {
    let (w, h) = if r.width() / r.height() > a { (r.height() * a, r.height()) } else { (r.width(), r.width() / a) };
    Rect::from_center_size(r.center(), vec2(w, h))
}

/// Every frame: the exports' panels and jobs; File > Sheets… and File > Export asked for; while the Sheets tab is in
/// front, the sheet it shows laid out and the tray operation's answer.
pub fn tick(ui: &mut Ui, scene: &mut Scene) {
    let remote = scene.worker.remote();
    if let Some(say) = scene.sheets.out.tick(ui.ctx(), remote) {
        scene.status = say;
    }
    if std::mem::take(&mut scene.sheets.wanted) {
        scene.open_sheets();
    }
    if let Some(kind) = scene.sheets.export_wanted.take() {
        scene.export(ui.ctx(), kind);
    }
    if scene.sheets_front && scene.sheets.ws.is_none() && scene.is_document() {
        scene.sheets.ws = Some(Box::new(Workspace::new()));
    }
    if !scene.sheets_front {
        // A layout under way stops when the tab goes behind; the page is laid out again when it comes back.
        if let Some(ws) = scene.sheets.ws.as_mut() {
            ws.cancel();
        }
        return;
    }
    let Some(remote) = scene.worker.remote() else { return };
    let pens = scene.library.pens.clone();
    let ctx = ui.ctx().clone();
    let Some(ws) = scene.sheets.ws.as_mut() else { return };
    // Frames, From and To are the frame grid the timeline bar and the Animation dialog share (timeline::Grid).
    let g = crate::timeline::grid(&ctx);
    if (g.frames as u32, g.t_from, g.t_to) != (ws.spec.frames, ws.spec.t_from, ws.spec.t_to) {
        let mut s = ws.spec.clone();
        (s.frames, s.t_from, s.t_to) = (g.frames as u32, g.t_from, g.t_to);
        ws.set_spec(s);
    }
    ws.receive();
    ws.want(&remote, &ctx, &pens);
    let mut said: Option<String> = None;
    if let Some((word, started, answer)) = &ws.pending {
        match answer.try_recv() {
            Ok(Ok(v)) => {
                said = Some(format!("{word}: {}", v["what"].as_str().unwrap_or("done")));
                // A capture shows what it made.
                if let Some(g) = v["answer"]["group"].as_object()
                    && word == "capture"
                    && let (Some(gid), Some(sid)) = (g.get("id").and_then(Value::as_str), g.get("sheets").and_then(Value::as_array).and_then(|s| s.first()).and_then(|s| s.get("id")).and_then(Value::as_str))
                {
                    ws.view = View::Tray { group: gid.into(), sheet: sid.into() };
                }
                ws.pending = None;
            }
            Ok(Err(e)) => {
                said = Some(format!("{word} refused: {e}"));
                ws.pending = None;
            }
            Err(_) => {
                said = Some(format!("{word}… {:.0} s", started.elapsed().as_secs_f64()));
                ctx.request_repaint_after(Duration::from_millis(200));
            }
        }
    }
    if ws.job.is_some() {
        ctx.request_repaint_after(Duration::from_millis(120));
    }
    if let Some(s) = said {
        scene.status = s;
    }
}

/// Whether the page shown is the one the column asks for (else it is the previous one, faded, while it is laid out).
fn current(ws: &Workspace) -> bool {
    ws.shown.as_ref().is_some_and(|s| s.view == ws.view && (ws.view != View::Live || (s.spec == ws.spec && s.page == ws.page)))
}

/// The canvas while the Sheets tab is in front: the label, the paper, the page; while a page is laid out, the badge
/// with its Cancel.
pub fn stage(ui: &mut Ui, scene: &mut Scene) {
    let Some(remote) = scene.worker.remote() else { return };
    let pens = scene.library.pens.clone();
    let Some(ws) = scene.sheets.ws.as_mut() else { return };
    let p = remote.published();
    let portrait = p.state.view() == "portrait";
    let stage = ui.max_rect();
    let painter = ui.painter_at(stage);
    painter.rect_filled(stage, 0.0, crate::look::Surfaces::of(ui.ctx()).canvas);
    let label = if ws.view == View::Live { ws.label() } else { format!("Tray sheet (frozen) · {}", ws.said) };
    painter.text(stage.left_top() + vec2(24.0, 14.0), egui::Align2::LEFT_TOP, format!("Showing: {label}"), egui::FontId::proportional(14.0), ui.visuals().strong_text_color());
    let room = Rect::from_min_max(stage.min + vec2(24.0, 44.0), stage.max - vec2(24.0, 24.0));
    let bed = p.state.bed();
    let paper = fit(room, if portrait { (bed.1 / bed.0) as f32 } else { (bed.0 / bed.1) as f32 });
    painter.rect_filled(paper, 0.0, PAPER);
    // The guide and, on a live sheet, its cells, faint.
    let (gx, gy, gw, gh) = sheets::sheet_rect(&p.state);
    let guide = Rect::from_two_pos(to_screen(paper, bed, portrait, (gx, gy)), to_screen(paper, bed, portrait, (gx + gw, gy + gh)));
    let faint = Stroke::new(1.0, Color32::from_rgba_unmultiplied(0x6F, 0x6E, 0x69, 70));
    painter.rect_stroke(guide, 0.0, faint, egui::StrokeKind::Inside);
    if ws.view == View::Live {
        let (mcols, mrows) = if portrait { (ws.spec.rows, ws.spec.cols) } else { (ws.spec.cols, ws.spec.rows) };
        for i in 1..mcols {
            let x = gx + f64::from(i) * gw / f64::from(mcols);
            painter.line_segment([to_screen(paper, bed, portrait, (x, gy)), to_screen(paper, bed, portrait, (x, gy + gh))], faint);
        }
        for j in 1..mrows {
            let y = gy + f64::from(j) * gh / f64::from(mrows);
            painter.line_segment([to_screen(paper, bed, portrait, (gx, y)), to_screen(paper, bed, portrait, (gx + gw, y))], faint);
        }
    }
    let now = current(ws);
    if let Some(s) = &ws.shown {
        paint(&painter, paper, portrait, &p.state, &pens, &s.passes, if now { 1.0 } else { 0.4 });
    }
    let mut cancel = false;
    if let Some(job) = &ws.job {
        painter.rect_filled(paper, 0.0, PAPER.gamma_multiply(0.72));
        let title = format!("Laying out page {} of {}…", job.page + 1, job.spec.pages());
        let line = format!("frame {} of {} · {:.0} s{}", job.done.load(Ordering::SeqCst), job.total, job.started.elapsed().as_secs_f64(), if ws.shown.is_some() { " · the faded page is the previous one" } else { "" });
        let badge = Rect::from_center_size(paper.center(), vec2(360.0_f32.min(paper.width() - 20.0), 112.0));
        painter.rect_filled(badge, 8.0, Color32::from_rgba_unmultiplied(0x10, 0x0F, 0x0F, 235));
        painter.text(badge.center_top() + vec2(0.0, 14.0), egui::Align2::CENTER_TOP, title, egui::FontId::proportional(17.0), Color32::WHITE);
        painter.text(badge.center_top() + vec2(0.0, 40.0), egui::Align2::CENTER_TOP, line, egui::FontId::proportional(12.0), Color32::from_gray(200));
        let mut inner = ui.new_child(egui::UiBuilder::new().max_rect(Rect::from_center_size(badge.center_bottom() - vec2(0.0, 26.0), vec2(96.0, 30.0))));
        inner.vertical_centered(|ui| {
            if Button::new("Cancel").id_salt("sheets-cancel").show(ui).clicked() {
                cancel = true;
            }
        });
    } else if let Some(e) = &ws.error {
        painter.text(paper.center(), egui::Align2::CENTER_CENTER, e, egui::FontId::proportional(14.0), Color32::from_rgb(0xAF, 0x30, 0x29));
    }
    let escape = ui.input(|i| i.key_pressed(egui::Key::Escape));
    if cancel || (escape && ws.job.is_some()) {
        ws.cancel();
        scene.status = "layout cancelled".into();
    }
}

/// A group's heading in the column.
fn group(ui: &mut Ui, title: &str) {
    ui.add_space(10.0);
    ui.label(egui::RichText::new(title).strong());
    ui.add_space(2.0);
}

/// The Sheets tab beside Layers (Z5): what is shown and its one main action, Plot…; then the layout, the tray and
/// the exports, each in its own group.
pub fn column(ui: &mut Ui, scene: &mut Scene) {
    let Some(remote) = scene.worker.remote() else {
        Text::new("Sheets are for documents; in engine mode the web app's Plot tab has them.").shade(Shade::Muted).show(ui);
        return;
    };
    let pens = scene.library.pens.clone();
    let ctx = ui.ctx().clone();
    let Some(ws) = scene.sheets.ws.as_mut() else {
        Text::new("Laying out…").shade(Shade::Muted).show(ui);
        return;
    };
    let p = remote.published();
    let now = current(ws);
    let mut close = false;
    let mut plot = false;
    let mut export: Option<Kind> = None;
    let mut op: Option<(&'static str, Value)> = None;
    // Labels beside their controls, no colon (`look::beside`), as the Inspector and the benches.
    egui::ScrollArea::vertical().id_salt("sheets-column").show(ui, |ui| crate::look::beside(ui, |ui| {
        ui.add_space(4.0);
        // ---- what is shown, and the main action: Plot plots it
        let live = ws.view == View::Live;
        Text::new(if live { format!("Live sheet · page {} of {}", ws.page + 1, ws.spec.pages()) } else { "Tray sheet (frozen)".to_owned() }).show(ui);
        Text::new("The canvas shows the sheet while this tab is in front; Plot… plots it.").shade(Shade::Faint).show(ui);
        ui.add_space(6.0);
        // The page stepper beside what is shown: it changes what the canvas shows, and so what Plot plots.
        ui.horizontal(|ui| {
            if Button::new("Page −").id_salt("sheets-prev").enabled(ws.page > 0).show(ui).clicked() {
                ws.page -= 1;
                ws.view = View::Live;
            }
            Text::new(format!("page {} of {}", ws.page + 1, ws.spec.pages())).show(ui);
            if Button::new("Page +").id_salt("sheets-next").enabled(ws.page + 1 < ws.spec.pages()).show(ui).clicked() {
                ws.page += 1;
                ws.view = View::Live;
            }
        });
        ui.add_space(4.0);
        ui.horizontal(|ui| {
            if crate::look::main_button("Plot…").id_salt("sheets-plot").enabled(now && ws.job.is_none()).show(ui).clicked() {
                plot = true;
            }
            if !live && Button::new("Show the live sheet").id_salt("sheets-live").show(ui).clicked() {
                ws.view = View::Live;
            }
            if Button::new("Close").id_salt("sheets-close").show(ui).clicked() {
                close = true;
            }
        });
        // ---- the layout of the live sheet
        group(ui, "Layout");
        ui.horizontal(|ui| {
            Text::new("Frames a page").shade(Shade::Muted).show(ui);
            for (n, c, r) in [(1, 1, 1), (2, 2, 1), (4, 2, 2), (16, 4, 4)] {
                let on = ws.spec.cols == c && ws.spec.rows == r;
                if Button::new(format!("{n}")).id_salt(("sheets-preset", n)).enabled(!on || !live).show(ui).clicked() {
                    let mut s = ws.spec.clone();
                    s.cols = c;
                    s.rows = r;
                    if s.frames < 2 {
                        s.frames = 2;
                    }
                    ws.set_spec(s);
                    ws.view = View::Live;
                }
            }
        });
        let changed = ParamRows::new(Label::from("Sheet"), &ws.rows, Bind::bound(&mut ws.fields)).sliders(crate::look::SLIDERS).show(ui).changed;
        if changed {
            let s = read(&ws.fields, &ws.spec);
            if s != ws.spec {
                let mut g = crate::timeline::grid(ui.ctx());
                (g.frames, g.t_from, g.t_to) = (s.frames as usize, s.t_from, s.t_to);
                crate::timeline::set_grid(ui.ctx(), g);
                ws.spec = s;
                ws.page = ws.page.min(ws.spec.pages().saturating_sub(1));
                ws.view = View::Live;
            }
        }
        if live && let Some(s) = ws.shown.as_ref().filter(|_| now) {
            Text::new(format!("{} cells on this page · {} pass(es)", ws.spec.cells_on(ws.page), s.passes.len())).shade(Shade::Muted).show(ui);
            for (i, pass) in s.passes.iter().enumerate() {
                let (name, _) = sheets::pen_label(&p.state, &pens, &pass.pen_id);
                let pts: usize = pass.paths.iter().map(|x| x.points.len()).sum();
                Text::new(format!("{}. {name} · {} paths, {pts} points", i + 1, pass.paths.len())).shade(Shade::Faint).show(ui);
            }
        }
        // ---- the tray
        group(ui, "Tray");
        let groups = staging::list(&p.state);
        ui.horizontal_wrapped(|ui| {
            let spec = ws.spec.clone();
            if Button::new("Capture to tray").id_salt("sheets-capture").enabled(ws.pending.is_none()).show(ui).clicked() {
                let mut params = spec.to_json();
                params["kind"] = json!("sheet");
                params["name"] = json!(format!("{} × {} · {} frames", spec.cols, spec.rows, spec.frames));
                op = Some(("capture", json!({"op": "capture_to_staging", "params": params})));
            }
            if Button::new("Capture drawing").id_salt("sheets-capture-plot").enabled(ws.pending.is_none()).show(ui).clicked() {
                op = Some(("capture", json!({"op": "capture_to_staging", "params": {"kind": "plot", "name": "drawing"}})));
            }
        });
        if groups.is_empty() {
            ws.drag_group = None;
            Text::new("Nothing captured yet. Capture keeps a sheet frozen, as it is now, to plot or export later.").shade(Shade::Faint).show(ui);
        }
        let n = groups.len();
        let mut titles: Vec<egui::Rect> = Vec::new();
        let mut dropped: Option<(usize, f32)> = None;
        for (gi, g) in groups.iter().enumerate() {
            let gid = g.get("id").and_then(Value::as_str).unwrap_or("").to_string();
            let name = g.get("name").and_then(Value::as_str).unwrap_or("capture").to_string();
            let kind = g.get("kind").and_then(Value::as_str).unwrap_or("?");
            let list = g.get("sheets").and_then(Value::as_array).cloned().unwrap_or_default();
            let selected_group = matches!(&ws.view, View::Tray { group, .. } if *group == gid);
            ui.add_space(4.0);
            // The title line drags the group to a new place in the tray (Up and Down do it a step at a time).
            let title = ui
                .add(egui::Label::new(egui::RichText::new(format!("{name}  ·  {kind}, {} sheet(s){}", list.len(), if staging::compensated(g) { " · from the web app" } else { "" }))).sense(egui::Sense::drag()))
                .on_hover_cursor(egui::CursorIcon::Grab);
            titles.push(title.rect);
            if title.drag_started() {
                ws.drag_group = Some(gi);
            }
            if title.drag_stopped() && ws.drag_group == Some(gi) {
                dropped = Some((gi, ui.input(|i| i.pointer.latest_pos()).map_or(title.rect.center().y, |p| p.y)));
            }
            ui.horizontal_wrapped(|ui| {
                for (si, s) in list.iter().enumerate() {
                    let sid = s.get("id").and_then(Value::as_str).unwrap_or("").to_string();
                    let on = matches!(&ws.view, View::Tray { group, sheet } if *group == gid && *sheet == sid);
                    if Button::new(format!("{}", si + 1)).id_salt(("sheets-tray-sheet", gi, si)).enabled(!on).show(ui).clicked() {
                        ws.view = View::Tray { group: gid.clone(), sheet: sid };
                    }
                }
            });
            if selected_group {
                let busy = ws.pending.is_some();
                ui.horizontal_wrapped(|ui| {
                    if Button::new("Insert as layers").id_salt(("sheets-insert", gi)).enabled(!busy).show(ui).clicked()
                        && let View::Tray { sheet, .. } = &ws.view
                    {
                        op = Some(("insert", json!({"op": "insert_staged_sheet", "group_id": gid, "sheet_id": sheet})));
                    }
                    if Button::new("Rename…").id_salt(("sheets-rename", gi)).enabled(!busy).show(ui).clicked() {
                        ws.rename = Some((gid.clone(), name.clone()));
                    }
                    if Button::new("Duplicate").id_salt(("sheets-dup", gi)).enabled(!busy).show(ui).clicked() {
                        op = Some(("duplicate", json!({"op": "duplicate_capture_group", "group_id": gid})));
                    }
                    if Button::new("Re-bake").id_salt(("sheets-rebake", gi)).enabled(!busy && kind != "batch").show(ui).clicked() {
                        op = Some(("re-bake", json!({"op": "rebake_capture_group", "group_id": gid})));
                    }
                });
                ui.horizontal_wrapped(|ui| {
                    if Button::new("Up").id_salt(("sheets-up", gi)).enabled(!busy && gi > 0).show(ui).clicked() {
                        let mut ids: Vec<String> = groups.iter().filter_map(|g| g.get("id").and_then(Value::as_str).map(String::from)).collect();
                        ids.swap(gi, gi - 1);
                        op = Some(("move", json!({"op": "reorder_capture_groups", "ids": ids})));
                    }
                    if Button::new("Down").id_salt(("sheets-down", gi)).enabled(!busy && gi + 1 < n).show(ui).clicked() {
                        let mut ids: Vec<String> = groups.iter().filter_map(|g| g.get("id").and_then(Value::as_str).map(String::from)).collect();
                        ids.swap(gi, gi + 1);
                        op = Some(("move", json!({"op": "reorder_capture_groups", "ids": ids})));
                    }
                    if Button::new("Export SVG…").id_salt(("sheets-export-sheet", gi)).show(ui).clicked()
                        && let View::Tray { sheet, .. } = &ws.view
                    {
                        export = Some(Kind::TraySvg { group: gid.clone(), sheet: sheet.clone() });
                    }
                    if Button::new("Export zip…").id_salt(("sheets-export-group", gi)).show(ui).clicked() {
                        export = Some(Kind::TrayZip { group: Some(gid.clone()) });
                    }
                    if Button::new("Delete").id_salt(("sheets-delete", gi)).enabled(!busy).show(ui).clicked() {
                        op = Some(("delete", json!({"op": "delete_capture_group", "group_id": gid})));
                    }
                });
                if let Some((rid, text)) = ws.rename.as_mut().filter(|(r, _)| *r == gid) {
                    let _ = TextField::new("New name", Bind::bound(text)).show(ui);
                    // Enter commits, as the Rename button does (the field does not pass Enter on itself).
                    let enter = ui.input(|i| i.key_pressed(egui::Key::Enter));
                    let rid = rid.clone();
                    let text = text.clone();
                    ui.horizontal(|ui| {
                        if Button::new("Rename").id_salt(("sheets-rename-ok", gi)).show(ui).clicked() || (enter && !text.trim().is_empty()) {
                            op = Some(("rename", json!({"op": "rename_capture_group", "group_id": rid, "name": text})));
                        }
                        if Button::new("Cancel").id_salt(("sheets-rename-cancel", gi)).show(ui).clicked() {
                            ws.rename = Some((String::new(), String::new()));
                        }
                    });
                }
            }
        }
        // While a title is dragged, a line shows where it lands; released elsewhere, one reorder (one undo step).
        if let (Some(from), Some(pos)) = (ws.drag_group, ui.input(|i| i.pointer.latest_pos()))
            && dropped.is_none()
            && let Some(first) = titles.first()
        {
            let to = titles.iter().filter(|r| r.center().y < pos.y).count();
            let y = titles.get(to).map_or_else(|| titles.last().map_or(first.bottom(), |r| r.bottom() + 4.0), |r| r.top() - 2.0);
            if to != from && to != from + 1 {
                ui.painter().hline(first.left()..=first.left() + 260.0, y, Stroke::new(2.0, ui.visuals().selection.stroke.color));
            }
        }
        if let Some((from, y)) = dropped {
            ws.drag_group = None;
            let mut to = titles.iter().enumerate().filter(|(i, r)| *i != from && r.center().y < y).count();
            to = to.min(n.saturating_sub(1));
            if to != from && ws.pending.is_none() {
                let mut ids: Vec<String> = groups.iter().filter_map(|g| g.get("id").and_then(Value::as_str).map(String::from)).collect();
                let moved = ids.remove(from);
                ids.insert(to, moved);
                op = Some(("move", json!({"op": "reorder_capture_groups", "ids": ids})));
            }
        }
        if !ui.input(|i| i.pointer.any_down()) && dropped.is_none() {
            ws.drag_group = None;
        }
        if let Some((w, t, _)) = &ws.pending {
            Text::new(format!("{w}… {:.0} s", t.elapsed().as_secs_f64())).shade(Shade::Muted).show(ui);
        }
        // ---- the exports
        group(ui, "Export");
        ui.horizontal_wrapped(|ui| {
            let spec = ws.spec.clone();
            if Button::new("Export page SVG…").id_salt("sheets-export-page").show(ui).clicked() {
                export = Some(Kind::SheetSvg { spec: spec.clone(), page: ws.page });
            }
            if Button::new("Export sheets zip…").id_salt("sheets-export-zip").show(ui).clicked() {
                export = Some(Kind::SheetsZip { spec: spec.clone() });
            }
            if Button::new("Contact sheet PNG…").id_salt("sheets-export-contact").show(ui).clicked() {
                export = Some(Kind::ContactPng { spec });
            }
            if Button::new("Export tray zip…").id_salt("sheets-export-tray").enabled(!groups.is_empty()).show(ui).clicked() {
                export = Some(Kind::TrayZip { group: None });
            }
        });
        ui.add_space(8.0);
    }));
    if let Some((word, v)) = op {
        if word == "rename" {
            ws.rename = None;
        }
        tray(ws, &remote, &ctx, word, v);
    }
    if ws.rename.as_ref().is_some_and(|(r, _)| r.is_empty()) {
        ws.rename = None;
    }
    if let Some(kind) = export {
        scene.export(&ctx, kind);
    }
    if plot {
        scene.plot_wanted = true;
    }
    if close {
        if let Some(ws) = scene.sheets.ws.as_mut() {
            ws.cancel();
        }
        scene.tab_wanted = Some(crate::Panel::Layers);
        scene.status = "Sheets closed: the canvas shows the drawing".into();
    }
}

/// The control channel's sheet methods (`doc.sheet`, `doc.sheet_request`, `doc.export`): what Sheets lays out, the
/// plot body for it (read-only: nothing here moves the machine), and an export written straight to a path.
pub fn control(doc: &Remote, method: &str, params: &Value) -> Result<Value, String> {
    let pens = axibridge_document::import::read_pen_library(&crate::local::config_dir().join("pens.json"));
    let p = doc.published();
    let spec = || Spec::from_json(params.get("spec").unwrap_or(&json!({})));
    let page = params.get("page").and_then(Value::as_u64).unwrap_or(0) as u32;
    let passes = |target_group: Option<&str>| -> Result<(Vec<Pass>, String), String> {
        match target_group {
            Some(g) => Ok((staging::staged(&p.state, g, params.get("sheet_id").and_then(Value::as_str))?, format!("tray {g}"))),
            None => {
                let s = spec()?;
                Ok((sheets::page(&p.state, &pens, &[], &s, page, &|| false, &|_, _| {})?.passes, format!("sheet page {}", page + 1)))
            }
        }
    };
    match method {
        "doc.sheet" => {
            let s = spec()?;
            let started = Instant::now();
            let (list, _) = passes(params.get("group_id").and_then(Value::as_str))?;
            Ok(json!({
                "rev": p.rev, "pages": s.pages(), "cells": s.cells_on(page), "seconds": started.elapsed().as_secs_f64(),
                "passes": list.iter().map(|x| {
                    let (name, color) = sheets::pen_label(&p.state, &pens, &x.pen_id);
                    json!({"pen_id": x.pen_id, "name": name, "color": color, "paths": x.paths.len(), "points": x.paths.iter().map(|q| q.points.len()).sum::<usize>(),
                           "sha": axibridge_document::replay::paths_sha(&x.paths)})
                }).collect::<Vec<_>>(),
                "tray": staging::list(&p.state),
            }))
        }
        "doc.sheet_request" => {
            let (list, label) = passes(params.get("group_id").and_then(Value::as_str))?;
            let target = params.get("target").and_then(Value::as_str).unwrap_or("all");
            let name = format!("{} [{label}]", p.state.meta.get("name").and_then(Value::as_str).unwrap_or("untitled"));
            Ok(json!({"rev": p.rev, "body": sheets::request(&p.state, &name, &list, target)}))
        }
        "doc.export" => {
            let kind = Kind::of(params.get("kind").and_then(Value::as_str).ok_or("`kind` is required")?, params)?;
            let path = std::path::PathBuf::from(params.get("path").and_then(Value::as_str).ok_or("`path` is required")?);
            if path.exists() && !params.get("replace").and_then(Value::as_bool).unwrap_or(false) {
                return Err(format!("{} exists: pass replace: true to write over it", path.display()));
            }
            crate::output::run(doc, &kind, &path)
        }
        other => Err(format!("unknown sheet method `{other}`")),
    }
}
