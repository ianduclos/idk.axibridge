//! The Fill tool (F): click inside a face bounded by the visible lines and it becomes a "Found face" pen layer,
//! styled with the chosen fill effect and/or outline, one undo step. The web app's `fill.js` is the behaviour
//! reference (`docs/FILL-TOOL.md`); the face is found by the Rust engine (`axibridge_engine::face`, GEOS), off the UI
//! thread, on the drawing the canvas shows.
//!
//! - Hovering previews the face under the pointer (its rings drawn in the accent, holes included) once it is found.
//!   A search running longer than a moment says so with its elapsed time in the options bar and the status bar;
//!   Escape stops waiting for it.
//! - A click inside the highlighted face stores it at once. A click before the face is found waits for it and stores
//!   it when it comes (Gap 0). With a positive Gap the repaired face must be seen first: the click shows it and a
//!   second click stores it, as in the web app.
//! - Gap (mm) bridges dangling ends; Detail chooses how closely the anchors follow the boundary. While the face just
//!   made is still the selected layer, Detail refits it (one coalesced undo step per slider gesture) and Fill and
//!   Outline restyle it; otherwise they are the style of the next face.
//! - What is stored goes through the document's `add_fill_layer` (`POST /api/layers/fill`, the engine's own route):
//!   the face found here travels with the request with the drawing's revision, and the document checks both again.

use crate::Scene;
use crate::server::{Change, Pick};
use axibridge_engine::face::{self, Face};
use craft::behavior::{CancelReason, PointerButton};
use craft::ui::canvas::{CanvasTool, ToolAction, ToolContext, ToolHost, ToolPass, ToolPath, ToolPointer};
use craft::ui::primitives::{Draw, PaintShape, StrokeWidth};
use craft_behavior::kurbo::Point;
use craft_behavior::{Cursor, CursorIcon};
use egui::{Pos2, Ui};
use serde_json::{Value, json};
use std::collections::HashSet;
use std::sync::mpsc::{Receiver, channel};
use std::time::Instant;

/// The fills the tool offers, as the web app's select lists them; "" is None (the outline alone).
pub const FILLS: [(&str, &str); 5] =
    [("", "None"), ("hatch_fill", "Hatch"), ("offset_fill", "Offset"), ("offset_fill_v2", "Offset v2"), ("eigen_fill", "Cymatic")];

/// What a search was asked for: a face is the same face only for the same click, controls and drawing.
#[derive(Clone, Debug, PartialEq)]
struct Key {
    point: (f64, f64),
    gap: f64,
    detail: f64,
    /// The document's bed (the pen's coordinate limits follow it).
    bed: (f64, f64),
    /// The drawing searched: the canvas's lines (their buffers' identity) and the document revision shown.
    stamp: (usize, u64),
}

struct Found {
    key: Key,
    result: Result<(Face, Vec<Value>), String>,
}

/// The face just stored, while it stays the selected layer: Detail refits it, Fill and Outline restyle it.
struct Latest {
    id: String,
    face: Face,
    point: (f64, f64),
    params: Value,
}

pub struct FillState {
    pub gap: f64,
    pub detail: f64,
    /// Index into [`FILLS`].
    pub effect: usize,
    pub outline: bool,
    hover: Option<Point>,
    press: Option<Point>,
    escaped: bool,
    job: Option<(Key, Instant, Receiver<Found>)>,
    candidate: Option<Found>,
    /// A click waiting for its face, and whether it only asks to see it (a positive Gap).
    intent: Option<(Key, bool)>,
    /// A stored face whose layer is not known yet: the layer ids before it, and what it was made from.
    landing: Option<(HashSet<String>, Face, (f64, f64))>,
    latest: Option<Latest>,
    refit: Option<(u64, Instant, Receiver<Result<Vec<Value>, String>>)>,
    refit_wanted: bool,
    /// The coalesce token of the Detail gesture running, and a counter for the next.
    token: Option<String>,
    serial: u64,
    pub message: String,
    pub stored: u32,
    pub refits: u32,
}

impl Default for FillState {
    fn default() -> Self {
        FillState {
            gap: 0.0,
            detail: 1.0,
            effect: 0,
            outline: true,
            hover: None,
            press: None,
            escaped: false,
            job: None,
            candidate: None,
            intent: None,
            landing: None,
            latest: None,
            refit: None,
            refit_wanted: false,
            token: None,
            serial: 0,
            message: "Hover a bounded face".into(),
            stored: 0,
            refits: 0,
        }
    }
}

/// Whether `p` lies strictly inside the face (inside its outer ring, outside every hole), by crossings.
fn inside(face: &Face, p: (f64, f64)) -> bool {
    fn in_ring(ring: &[(f64, f64)], p: (f64, f64)) -> bool {
        let mut c = false;
        for w in ring.windows(2) {
            let (a, b) = (w[0], w[1]);
            if (a.1 > p.1) != (b.1 > p.1) && p.0 < (b.0 - a.0) * (p.1 - a.1) / (b.1 - a.1) + a.0 {
                c = !c;
            }
        }
        c
    }
    in_ring(&face.exterior, p) && !face.holes.iter().any(|h| in_ring(h, p))
}

impl FillState {
    pub fn fill_effect(&self) -> Option<&'static str> {
        Some(FILLS[self.effect.min(FILLS.len() - 1)].0).filter(|e| !e.is_empty())
    }

    /// The search running, and for how long.
    pub fn pending(&self) -> Option<f64> {
        self.job.as_ref().map(|(_, t, _)| t.elapsed().as_secs_f64()).or_else(|| self.refit.as_ref().map(|(_, t, _)| t.elapsed().as_secs_f64()))
    }

    /// For `ui.inspect`'s `canvas.fill`.
    pub fn report(&self) -> Value {
        let candidate = self.candidate.as_ref().map(|c| match &c.result {
            Ok((f, subs)) => json!({"point": [c.key.point.0, c.key.point.1], "holes": f.holes.len(), "rings": subs.len(),
                                    "anchors": subs.iter().map(|s| s["anchors"].as_array().map_or(0, Vec::len)).sum::<usize>()}),
            Err(e) => json!({"point": [c.key.point.0, c.key.point.1], "error": e}),
        });
        json!({"gap": self.gap, "detail": self.detail, "fill": self.fill_effect(), "outline": self.outline,
               "candidate": candidate, "pending": self.pending(), "waiting_click": self.intent.is_some(),
               "latest": self.latest.as_ref().map(|l| l.id.clone()), "stored": self.stored, "refits": self.refits,
               "message": self.message})
    }

    /// Forgets the run: the candidate, a waiting click, the face being edited (leaving the tool, Escape).
    pub fn reset(&mut self) {
        self.job = None;
        self.candidate = None;
        self.intent = None;
        self.latest = None;
        self.refit = None;
        self.refit_wanted = false;
        self.token = None;
        self.press = None;
        self.message = "Hover a bounded face".into();
    }

    fn start(&mut self, key: Key, paths: Vec<axibridge_engine::Path>, ctx: &egui::Context) {
        let (send, receive) = channel();
        let k = key.clone();
        let ctx = ctx.clone();
        std::thread::spawn(move || {
            let result = face::capture_face(&paths, k.point, k.gap, k.detail, k.bed);
            let _ = send.send(Found { key: k, result });
            ctx.request_repaint();
        });
        self.job = Some((key, Instant::now(), receive));
    }
}

impl CanvasTool for FillState {
    fn press(&mut self, pointer: &ToolPointer, cx: &mut ToolContext<'_>) -> ToolAction {
        let Some(space) = cx.space() else { return ToolAction::Ignored };
        self.press = Some(space.view.to_doc(pointer.pos));
        ToolAction::Claimed
    }

    fn drag(&mut self, _: &ToolPointer, _: &mut ToolContext<'_>) {}

    fn release(&mut self, _: &ToolPointer, _: &mut ToolContext<'_>) {}

    fn hover(&mut self, pointer: &ToolPointer, cx: &mut ToolContext<'_>) {
        if let Some(space) = cx.space() {
            self.hover = Some(space.view.to_doc(pointer.pos));
        }
    }

    fn cancel(&mut self, reason: CancelReason, _: &mut ToolContext<'_>) {
        if matches!(reason, CancelReason::Escape) {
            self.escaped = true;
        }
    }

    fn key(&mut self, key: &craft::ui::canvas::ToolKey, _: &mut ToolContext<'_>) -> bool {
        if matches!(key, craft::ui::canvas::ToolKey::Cancel) {
            self.escaped = true;
            return true;
        }
        false
    }

    fn takes(&self, button: PointerButton, mods: craft::keymap::Mods) -> bool {
        button == PointerButton::Primary && !mods.cmd
    }

    fn paint(&self, draw: &Draw<'_>, cx: &ToolContext<'_>) {
        let (Some(space), Some(style)) = (cx.space(), cx.style()) else { return };
        let look = crate::pen::line_look(style);
        let ring = |r: &[(f64, f64)]| -> Vec<Pos2> { r.iter().map(|p| space.view.to_screen(Point::new(p.0, p.1))).collect() };
        if let Some(Found { result: Ok((f, _)), .. }) = &self.candidate {
            draw.stroke(&PaintShape::Polygon(ring(&f.exterior)), StrokeWidth::Thick, look.line);
            for h in &f.holes {
                draw.dashed(&ring(h), craft::ui::primitives::Dashes::new(look.dash, look.gap), StrokeWidth::Thick, look.line);
            }
        }
    }

    fn cursor(&self, _: &ToolContext<'_>) -> Cursor {
        if self.job.is_some() { Cursor::System(CursorIcon::Progress) } else { Cursor::System(CursorIcon::Crosshair) }
    }

    fn command_form(&self) -> ToolPath {
        ToolPath::Freehand("click inside an area enclosed by visible lines to make it a filled pen layer")
    }
}

impl Scene {
    /// The drawing the Fill tool searches: the canvas's lines (their buffers) and the revision shown.
    fn fill_stamp(&self) -> (usize, u64) {
        (std::sync::Arc::as_ptr(&self.plot.geometry) as *const u8 as usize, self.worker.shown_rev().unwrap_or(0))
    }

    fn fill_paths(&self) -> Result<Vec<axibridge_engine::Path>, String> {
        let segments: usize = self.plot.lines.iter().map(|l| l.points.len().saturating_sub(1)).sum();
        if segments > face::MAX_SEGMENTS {
            return Err("Fill geometry input segment limit exceeded; simplify the drawing".into());
        }
        Ok(self.plot.lines.iter().map(|l| axibridge_engine::Path::open(l.points.iter().map(|p| (p.x, p.y)).collect())).collect())
    }

    fn fill_key(&self, p: Point) -> Key {
        Key { point: (p.x, p.y), gap: self.fill.gap, detail: self.fill.detail, bed: (self.plot.bed.width, self.plot.bed.height),
              stamp: self.fill_stamp() }
    }

    fn fill_search(&mut self, key: Key, ctx: &egui::Context) {
        match self.fill_paths() {
            Ok(paths) => self.fill.start(key, paths, ctx),
            Err(e) => {
                self.fill.job = None;
                self.fill.candidate = Some(Found { key, result: Err(e) });
            }
        }
    }

    /// Stores a found face: one `add_fill_layer`, styled as the controls say.
    fn fill_commit(&mut self, key: &Key, face: Face, subpaths: Vec<Value>) {
        let Some(rev) = self.worker.shown_rev().filter(|_| self.is_document()) else {
            self.fill.message = "The Fill tool needs document mode".into();
            return;
        };
        let body = json!({"point": [key.point.0, key.point.1], "revision": rev, "gap_mm": key.gap, "detail": key.detail,
                          "fill_effect": self.fill.fill_effect(), "outline": self.fill.outline || self.fill.fill_effect().is_none(),
                          "subpaths": subpaths});
        // The face was found on the drawing shown: at the timeline's position when one is drawn (`master_t`), which is
        // what the document resolves at when it has to find the face itself (Python's `preview_fill_face`).
        let mut body = body;
        let drawn_t = self.worker.remote().and_then(|r| r.master_t().1);
        body["master_t"] = json!(drawn_t);
        let before: HashSet<String> = self.layers.iter().map(|l| l.id.clone()).collect();
        self.fill.landing = Some((before, face, key.point));
        self.fill.latest = None;
        self.fill.candidate = None;
        self.fill.intent = None;
        self.worker.change(Change::Call { method: "POST", path: "/api/layers/fill".into(), body, what: "face filled", pick: Pick::Layer });
        self.fill.stored += 1;
        self.fill.message = if self.fill.fill_effect().is_some() { "Face created".into() } else { "Boundary created — choose a fill".into() };
        if let Some(t) = drawn_t {
            self.fill.message = format!("{} (from the frame at t = {t:.3})", self.fill.message);
        }
    }

    /// The face just made: its Detail refit (off the UI thread), then one coalesced regenerate per slider gesture.
    pub fn fill_refit(&mut self, ctx: &egui::Context) {
        let Some(latest) = &self.fill.latest else { return };
        if self.fill.refit.is_some() {
            self.fill.refit_wanted = true;
            return;
        }
        let (face, point, detail) = (latest.face.clone(), latest.point, self.fill.detail);
        let bed = (self.plot.bed.width, self.plot.bed.height);
        let (send, receive) = channel();
        let ctx = ctx.clone();
        std::thread::spawn(move || {
            let r = face::fit_face(&face, detail).and_then(|subs| face::check_capture(&subs, point, bed).map(|_| subs));
            let _ = send.send(r);
            ctx.request_repaint();
        });
        self.fill.serial += 1;
        self.fill.refit = Some((self.fill.serial, Instant::now(), receive));
    }

    /// Fill or Outline changed while the face just made is selected: its fill step is replaced (one undo step).
    pub fn fill_restyle(&mut self) {
        let Some(latest) = &self.fill.latest else { return };
        let Some(layer) = self.layers.iter().find(|l| l.id == latest.id) else { return };
        let mut steps: Vec<Value> = layer
            .effects
            .iter()
            .filter(|s| !FILLS.iter().any(|(id, _)| !id.is_empty() && *id == s.effect))
            .map(|s| serde_json::to_value(s).unwrap_or(Value::Null))
            .collect();
        if let Some(e) = self.fill.fill_effect() {
            let old = layer.effects.iter().find(|s| s.effect == e).map(|s| s.params.clone());
            let mut params = old
                .or_else(|| axibridge_document::catalog::catalog().effect(e).and_then(|m| m.get("defaults")).and_then(Value::as_object).cloned())
                .unwrap_or_default();
            params.insert("outline".into(), json!(self.fill.outline));
            steps.push(json!({"effect": e, "enabled": true, "params": params}));
        }
        let id = latest.id.clone();
        self.worker.change(Change::Patch { layer: id, patch: json!({"effects": steps}), what: "fill style" });
    }

    /// One pass of the Fill tool's bookkeeping: answers that came back, the click, the hover, the run.
    fn fill_tick(&mut self, ctx: &egui::Context) {
        let stamp = self.fill_stamp();
        if std::mem::take(&mut self.fill.escaped) {
            // Escape stops what is waiting (a search, a click waiting for its face); with nothing waiting it leaves.
            let busy = self.fill.job.is_some() || self.fill.intent.is_some() || self.fill.refit.is_some();
            if busy {
                self.fill.reset();
                self.status = "fill: stopped".into();
            } else {
                self.set_tool(crate::pen::Tool::Select);
                return;
            }
        }
        // The face just made: adopted once its layer is selected, given up when another layer is.
        let lead = self.selected.last().and_then(|&i| self.layers.get(i));
        if let Some((before, _, _)) = &self.fill.landing
            && let Some(layer) = lead.filter(|l| !before.contains(&l.id) && l.name == "Found face")
        {
            let (_, face, point) = self.fill.landing.take().unwrap_or_else(|| unreachable!());
            let params = layer.source.params.clone().map(Value::Object).unwrap_or(Value::Null);
            self.fill.latest = Some(Latest { id: layer.id.clone(), face, point, params });
        }
        if let Some(latest) = &self.fill.latest
            && lead.is_none_or(|l| l.id != latest.id)
        {
            self.fill.latest = None;
            self.fill.token = None;
        }
        if self.fill.candidate.as_ref().is_some_and(|c| c.key.stamp != stamp) {
            self.fill.candidate = None;
        }
        // A finished search.
        if let Some((_, _, rx)) = &self.fill.job
            && let Ok(found) = rx.try_recv()
        {
            self.fill.job = None;
            if found.key.stamp == stamp {
                if let Err(e) = &found.result {
                    self.fill.message = e.clone();
                } else if self.fill.intent.is_none() {
                    self.fill.message = "Click the highlighted face".into();
                }
                self.fill.candidate = Some(found);
            }
        }
        // A click waiting for its face.
        if let Some((key, review)) = self.fill.intent.clone() {
            if key.stamp != stamp {
                self.fill.intent = None;
            } else if let Some(c) = self.fill.candidate.as_ref().filter(|c| c.key == key) {
                match &c.result {
                    Ok((f, subs)) if !review => {
                        let (f, subs) = (f.clone(), subs.clone());
                        self.fill_commit(&key, f, subs);
                    }
                    Ok(_) => {
                        self.fill.intent = None;
                        self.fill.message = "Review the repaired face, then click it again to create it".into();
                    }
                    Err(e) => {
                        self.fill.message = e.clone();
                        self.fill.intent = None;
                    }
                }
            }
        }
        // The click.
        if let Some(p) = self.fill.press.take() {
            let key = self.fill_key(p);
            let hit = self.fill.candidate.as_ref().and_then(|c| match &c.result {
                Ok((f, subs)) if c.key.gap == key.gap && c.key.detail == key.detail && c.key.stamp == stamp && inside(f, key.point) => {
                    Some((c.key.clone(), f.clone(), subs.clone()))
                }
                _ => None,
            });
            match hit {
                Some((k, f, subs)) => self.fill_commit(&k, f, subs),
                None => {
                    let review = key.gap > 0.0;
                    self.fill.intent = Some((key.clone(), review));
                    self.fill_search(key, ctx);
                    self.fill.message = if review {
                        "Finding the repaired face: review it before clicking again".into()
                    } else {
                        "Finding the face for this click…".into()
                    };
                }
            }
        } else if self.fill.job.is_none()
            && self.fill.intent.is_none()
            && let Some(h) = self.fill.hover
        {
            let key = self.fill_key(h);
            let fresh = match &self.fill.candidate {
                Some(c) if c.key.gap == key.gap && c.key.detail == key.detail && c.key.stamp == stamp => match &c.result {
                    Ok((f, _)) => !inside(f, key.point),
                    Err(_) => (c.key.point.0 - key.point.0).hypot(c.key.point.1 - key.point.1) > 0.01,
                },
                _ => true,
            };
            if fresh {
                self.fill_search(key, ctx);
            }
        }
        // A finished refit: stored as part of the Detail gesture's one undo step.
        if let Some((_, _, rx)) = &self.fill.refit
            && let Ok(result) = rx.try_recv()
        {
            self.fill.refit = None;
            match (result, &self.fill.latest) {
                (Ok(subs), Some(latest)) => {
                    let mut params = latest.params.as_object().cloned().unwrap_or_default();
                    params.insert("subpaths".into(), Value::Array(subs));
                    let token = self.fill.token.clone().unwrap_or_else(|| {
                        self.fill.serial += 1;
                        format!("fill-detail-{}", self.fill.serial)
                    });
                    let id = latest.id.clone();
                    self.worker.change(Change::Call {
                        method: "POST",
                        path: format!("/api/layers/{id}/regenerate"),
                        body: json!({"params": params, "coalesce": token}),
                        what: "face refitted",
                        pick: Pick::Keep,
                    });
                    self.fill.refits += 1;
                    self.fill.message = format!("Refitted at Detail {:.2}", self.fill.detail);
                }
                (Err(e), _) => self.fill.message = e,
                _ => {}
            }
            if std::mem::take(&mut self.fill.refit_wanted) {
                self.fill_refit(ctx);
            }
        }
        if let Some(seconds) = self.fill.pending().filter(|s| *s > 0.15) {
            self.status = format!("finding the face… {seconds:.1} s · Escape stops it");
            ctx.request_repaint_after(std::time::Duration::from_millis(100));
        }
    }

    /// The Detail gesture: a token for the run of refits it makes (one undo step), dropped when the pointer is up.
    pub fn fill_gesture(&mut self, dragging: bool) {
        if dragging && self.fill.token.is_none() {
            self.fill.serial += 1;
            self.fill.token = Some(format!("fill-detail-{}", self.fill.serial));
        } else if !dragging && self.fill.refit.is_none() {
            self.fill.token = None;
        }
    }
}

/// The Fill tool's pass: the tool, then what its answers and clicks did.
pub fn fill_pass(ui: &mut Ui, scene: &mut Scene, pass: Option<&ToolPass>) {
    let Some(pass) = pass else { return };
    let mut momentary = std::mem::replace(&mut scene.momentary, craft::ui::canvas::Momentary::new(craft::ui::canvas::NavigationOptions::default()));
    let reported = ToolHost::new().momentary(&mut momentary).run(ui, pass, &mut scene.fill).view;
    scene.momentary = momentary;
    if let Some(view) = reported {
        scene.view = view;
    }
    scene.fill_tick(ui.ctx());
}

/// The Fill tool's controls in the options bar: Fill, Outline, Gap, Detail, and what the tool is doing.
pub fn options(ui: &mut Ui, scene: &mut Scene) {
    use craft::ui::contract::{Bind, Entry, Props as _, Show as _};
    let entries: Vec<Entry<usize>> = FILLS.iter().enumerate().map(|(i, (_, label))| Entry::new(i, *label)).collect();
    let (effect, outline, gap, detail) = (scene.fill.effect, scene.fill.outline, scene.fill.gap, scene.fill.detail);
    ui.horizontal(|ui| {
        ui.label("Fill");
        let picked = craft::ui::pickers::Select::new("Fill", Bind::given(effect), &entries).id_salt("fill-effect").show(ui);
        if let Some(&i) = picked.value() {
            scene.fill.effect = i;
        }
        let mut on = scene.fill.outline || scene.fill.fill_effect().is_none();
        ui.add_enabled(scene.fill.fill_effect().is_some(), egui::Checkbox::new(&mut on, "Outline"));
        scene.fill.outline = on;
        ui.separator();
        ui.label("Gap (mm)");
        let g = ui.add(egui::Slider::new(&mut scene.fill.gap, 0.0..=5.0).step_by(0.1).max_decimals(1));
        ui.label("Detail");
        let d = ui.add(egui::Slider::new(&mut scene.fill.detail, 0.0..=1.0).step_by(0.01).max_decimals(2));
        scene.fill_gesture(d.dragged() || d.has_focus());
        ui.separator();
        match scene.fill.pending() {
            Some(s) if s > 0.15 => {
                ui.label(format!("Finding the face… {s:.1} s"));
                if ui.button("Stop").clicked() {
                    scene.fill.reset();
                    scene.fill.message = "stopped".into();
                }
            }
            _ => {
                ui.label(&scene.fill.message);
            }
        }
        let _ = g;
    });
    if scene.fill.effect != effect || scene.fill.outline != outline {
        scene.fill_restyle();
    }
    if scene.fill.gap != gap {
        scene.fill.candidate = None;
        scene.fill.intent = None;
    }
    if scene.fill.detail != detail {
        if scene.fill.latest.is_some() {
            let ctx = ui.ctx().clone();
            scene.fill_refit(&ctx);
        } else {
            scene.fill.candidate = None;
            scene.fill.intent = None;
        }
    }
}
