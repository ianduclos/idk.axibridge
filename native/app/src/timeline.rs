//! The timeline bar (document mode): a strip under the canvas, on screen only while something animates (Ian's window
//! pick, 2026-11-20) or while the selected layer belongs to an animation. It positions the master timeline and edits
//! the selected animation; it never writes the document to move (`timeline.js`'s no-PATCH discipline): the position
//! goes to the document host (`Remote::set_master_t`), outside history, and the resolver draws the current state at
//! it (`axibridge_document::timeline`).
//!
//! - **Transport:** Rest (each animation at its own stored position, what Save keeps as the drawing), to the start, a
//!   frame back, Play / Pause, a frame forward, to the end. The track snaps to the frame grid (Shift drags freely); its
//!   ticks are the frames, its diamonds the keyframes of the animations that follow it (a click on one jumps there).
//!   Play steps one frame at a time and waits for each frame's drawing, so its speed is honest: the bar shows the rate
//!   reached when the drawing is slower than the one asked for.
//! - **Pending work** shows in the status bar's timeline segment with its elapsed time ("drawing frame 3/8… 0.4 s");
//!   Rest or another position is the way out (a newer position replaces the one drawing). A position whose resolve
//!   comes back without a drawing (unsupported, failed) ends the wait and says so once ("frame 8/8 cannot be drawn",
//!   why in the tooltip); one drawn with nothing in the animations says it is empty.
//! - **The selected animation:** its keys as buttons (a click selects the key and jumps to it), Add key, Remove key,
//!   Easing (per segment; ping-pong is global), Follows timeline, Un-animate. A plain layer gets Animate; a layer that
//!   reads a frame sequence gets Follows timeline and its frame offset.
//! - Selecting a keyframe of a following animation jumps the timeline to it (`jumpTimelineToKeyframe`).

use crate::Scene;
use crate::server::{Pick, ProjectLayer};
use craft::ui::buttons::{Button, IconButton, ToggleButton};
use craft::ui::contract::{Bind, Props as _, Show as _};
use craft::ui::display::{Shade, Text};
use craft_behavior::IconId;
use egui::{Pos2, Rect, Sense, Stroke, Ui, vec2};
use serde_json::{Value, json};
use std::time::{Duration, Instant};

/// The bar's height in points (two rows).
pub const HEIGHT: f32 = 62.0;

/// The frame grid: how many frames, over which part of the timeline, at what speed. One setting shared by the bar
/// (ticks, snapping, Play), the Sheets workspace (its Frames, From and To), the Animation dialog (preview, exports) and
/// the Plot dialog's label, as the web app's Plot tab shares `frameGrid()` with its bar. Window state, not document
/// state: it is never saved and never makes the document dirty.
#[derive(Clone, Debug, PartialEq)]
pub struct Grid {
    pub frames: usize,
    pub t_from: f64,
    pub t_to: f64,
    pub fps: f64,
    /// Play and the exports run A to the end and back without doubling either end.
    pub palindrome: bool,
}

impl Default for Grid {
    fn default() -> Self {
        // The web app's Plot tab defaults: 8 frames over the whole timeline, 8 fps.
        Grid { frames: 8, t_from: 0.0, t_to: 1.0, fps: 8.0, palindrome: false }
    }
}

impl Grid {
    /// Frame `k`'s position (`t_from + (t_to - t_from) k / (n - 1)`).
    pub fn t(&self, k: usize) -> f64 {
        if self.frames <= 1 { self.t_from } else { self.t_from + (self.t_to - self.t_from) * k as f64 / (self.frames - 1) as f64 }
    }

    /// `snapToGrid`: a raw value onto the grid's lattice, phase-locked to `t_from`; the frame index only when it is
    /// one of the grid's own frames.
    pub fn snap(&self, v: f64) -> (f64, Option<usize>) {
        let clamp = |x: f64| x.clamp(0.0, 1.0);
        if self.frames <= 1 || self.t_to == self.t_from {
            return (clamp(v), None);
        }
        let step = (self.t_to - self.t_from) / (self.frames - 1) as f64;
        let k = ((v - self.t_from) / step).round();
        let t = clamp(self.t_from + k * step);
        (t, (k >= 0.0 && k <= (self.frames - 1) as f64).then_some(k as usize))
    }

    /// The grid frame at exactly `t`, if any.
    pub fn frame_of(&self, t: f64) -> Option<usize> {
        (0..self.frames).find(|&k| (self.t(k) - t).abs() < 1e-9)
    }

    /// The nearest grid frame to `t`.
    pub fn nearest(&self, t: f64) -> usize {
        (0..self.frames).min_by(|a, b| (self.t(*a) - t).abs().total_cmp(&(self.t(*b) - t).abs())).unwrap_or(0)
    }

    /// `_frame_times`: every frame's position, with the palindrome's way back (its middle, reversed) when asked.
    pub fn times(&self) -> Vec<f64> {
        let mut ts: Vec<f64> = (0..self.frames).map(|k| self.t(k)).collect();
        if self.palindrome && self.frames > 2 {
            let back: Vec<f64> = ts[1..ts.len() - 1].iter().rev().copied().collect();
            ts.extend(back);
        }
        ts
    }

    /// The bounds the web app's controls hold.
    pub fn clamped(mut self) -> Grid {
        self.frames = self.frames.clamp(2, 240);
        self.t_from = self.t_from.clamp(0.0, 1.0);
        self.t_to = self.t_to.clamp(0.0, 1.0);
        self.fps = self.fps.clamp(1.0, 24.0).round();
        self
    }
}

fn grid_id() -> egui::Id {
    egui::Id::unique("axibridge-frame-grid")
}

/// The window's frame grid.
pub fn grid(ctx: &egui::Context) -> Grid {
    ctx.data(|d| d.get_temp::<Grid>(grid_id())).unwrap_or_default()
}

/// Sets the window's frame grid (clamped to its bounds).
pub fn set_grid(ctx: &egui::Context, g: Grid) {
    ctx.data_mut(|d| d.insert_temp(grid_id(), g.clamped()));
}

/// What the Plot dialog says it plots when it plots the canvas: the frame or position the canvas shows, or "at rest"
/// when something follows the timeline.
pub fn plot_label(ctx: &egui::Context, scene: &Scene) -> String {
    let base = "the drawing on the canvas";
    let Some(remote) = scene.worker.remote() else { return base.into() };
    let animating = scene.layers.iter().any(|l| follows_master(l) || l.frame_follow);
    match remote.master_t().0 {
        None if animating => format!("{base}, at rest (each animation at its own stored position)"),
        None => base.into(),
        Some(t) => {
            let g = grid(ctx);
            match g.frame_of(t) {
                Some(k) => format!("{base}, frame {} of {} (t {t:.3})", k + 1, g.frames),
                None => format!("{base}, at t {t:.3}"),
            }
        }
    }
}

/// What the bar says about the position it moved to, drawn by the status bar in its timeline segment (fixed width,
/// at its right end): drawing (with the time it takes), cannot be drawn (once, with why), empty, playing, drawn.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Readout {
    pub text: String,
    /// The full sentence, for the tooltip.
    pub tip: String,
    /// Drawn in the warning colour.
    pub warn: bool,
}

fn readout_id() -> egui::Id {
    egui::Id::unique("axibridge-timeline-readout")
}

/// The timeline's readout for the status bar, while the bar is on screen.
pub fn readout(ctx: &egui::Context, scene: &Scene) -> Option<Readout> {
    if !wanted(scene) {
        return None;
    }
    ctx.data(|d| d.get_temp::<Readout>(readout_id()))
}

/// The bar's own state, kept in egui's memory: none of it is document state.
#[derive(Clone, Default)]
struct Bar {
    playing: bool,
    /// When Play last stepped, and the frames shown since Play started with the time it took (for the rate shown).
    stepped: Option<Instant>,
    played: (u32, Option<Instant>),
    /// Where Play is in the grid's `times()` (the palindrome's way back included).
    play_at: usize,
    /// When the position now drawing was sent.
    sent: Option<(f64, Instant)>,
    /// The lead layer last seen, to jump to a keyframe once when it becomes selected.
    lead: Option<String>,
    /// Frames drawn at this revision and grid, lit on the track (a hint, as the web app's S5 ticks).
    lit: (u64, Option<Grid>, std::collections::BTreeSet<usize>),
    /// A keyframe chip being dragged: (key index, pointer x when pressed).
    dragging: Option<(usize, f32)>,
    /// A manual tween's t or window value while its field is dragged (committed on release).
    editing: Option<(String, f64)>,
}

fn params(l: &ProjectLayer) -> serde_json::Map<String, Value> {
    l.source.params.clone().unwrap_or_default()
}

fn is_tween(l: &ProjectLayer) -> bool {
    l.source.kind == "tween"
}

fn follows_master(l: &ProjectLayer) -> bool {
    is_tween(l) && params(l).get("follow_master").and_then(Value::as_bool).unwrap_or(false)
}

/// A tween's keys: `keys` or `[a, b]`.
fn keys_of(l: &ProjectLayer) -> Vec<String> {
    let p = params(l);
    match p.get("keys").and_then(Value::as_array) {
        Some(k) if !k.is_empty() => k.iter().filter_map(|x| x.as_str().map(str::to_owned)).collect(),
        _ => ["a", "b"].iter().filter_map(|k| p.get(*k).and_then(Value::as_str).map(str::to_owned)).collect(),
    }
}

/// `chainKeyPositions`: (key id, index, t) of a following tween; none for a ping-pong curve.
fn key_positions(l: &ProjectLayer) -> Vec<(String, usize, f64)> {
    if !follows_master(l) {
        return Vec::new();
    }
    let p = params(l);
    let curve = p.get("time_curve").and_then(Value::as_str).unwrap_or("linear");
    if curve != "linear" && curve != "cosine" {
        return Vec::new();
    }
    let keys = keys_of(l);
    if keys.len() < 2 {
        return Vec::new();
    }
    let wf = p.get("window_from").and_then(Value::as_f64).unwrap_or(0.0);
    let wt = p.get("window_to").and_then(Value::as_f64).unwrap_or(1.0);
    let n = (keys.len() - 1) as f64;
    keys.into_iter().enumerate().map(|(k, id)| (id, k, wf + (wt - wf) * k as f64 / n)).collect()
}

/// Whether a layer reads a frame sequence through a generator's `frame` field (a clip it can follow).
fn clip_backed(scene: &Scene, l: &ProjectLayer) -> bool {
    if l.source.kind != "generator" {
        return false;
    }
    let Some(module) = l.source.generator.as_deref() else { return false };
    let has_frame = scene.modules.sources.get(module).is_some_and(|m| m.schema.pointer("/properties/frame").is_some());
    let image = params(l).get("image").and_then(Value::as_str).map(str::to_owned);
    has_frame && image.is_some_and(|img| axibridge_engine::image::assets::store().is_sequence(&img))
}

/// The animation a layer belongs to: itself (a tween), its owner (an owned key), or a tween that references it.
fn animation_of<'a>(scene: &'a Scene, l: &'a ProjectLayer) -> Option<&'a ProjectLayer> {
    if is_tween(l) {
        return Some(l);
    }
    if let Some(owner) = &l.animation_owner_id {
        return scene.layers.iter().find(|x| x.id == *owner);
    }
    scene.layers.iter().find(|t| is_tween(t) && keys_of(t).contains(&l.id))
}

fn lead(scene: &Scene) -> Option<&ProjectLayer> {
    if scene.group_lead {
        return None;
    }
    scene.selected.last().and_then(|at| scene.layers.get(*at))
}

/// Whether the bar is on screen: document mode, and something follows the timeline or the lead layer belongs to an
/// animation or reads a clip.
pub fn wanted(scene: &Scene) -> bool {
    if scene.worker.remote().is_none() || scene.bench_ws.is_some() {
        return false;
    }
    if scene.layers.iter().any(|l| follows_master(l) || l.frame_follow) {
        return true;
    }
    lead(scene).is_some_and(|l| animation_of(scene, l).is_some() || clip_backed(scene, l))
}

/// A button that shows whether it is on (Craft's toggle); true when clicked.
fn toggle(ui: &mut Ui, label: &str, salt: &str, on: bool, tip: &str) -> bool {
    ToggleButton::new(label.to_owned(), Bind::given(on)).id_salt(salt.to_owned()).tooltip(tip.to_owned()).show(ui).value().is_some()
}

fn set_t(scene: &Scene, bar: &mut Bar, t: Option<f64>) {
    if let Some(remote) = scene.worker.remote() {
        remote.set_master_t(t);
    }
    bar.sent = t.map(|t| (t, Instant::now()));
}

/// The bar, in `rect` under the canvas.
pub fn show(ui: &mut Ui, scene: &mut Scene) {
    let id = egui::Id::unique("axibridge-timeline");
    let mut bar: Bar = ui.ctx().data_mut(|d| d.get_temp::<Bar>(id)).unwrap_or_default();
    let mut g = grid(ui.ctx());
    let Some(remote) = scene.worker.remote() else { return };
    let (set, drawn) = remote.master_t();
    let now = Instant::now();
    let animating = scene.layers.iter().any(|l| follows_master(l) || l.frame_follow);
    // A drawing that landed at the position asked for ends the wait, and so does a resolve of it that came back
    // without one (unsupported, failed): the host publishes no drawing then, so `drawn` never reaches `t`.
    let undrawn = remote.undrawn().filter(|_| animating);
    let waiting = match (set, bar.sent) {
        (Some(t), Some((sent, at))) if (t - sent).abs() < 1e-12 && animating && drawn != Some(t) && undrawn.is_none() => Some(at.elapsed()),
        _ => None,
    };
    if waiting.is_none() {
        bar.sent = None;
    }
    // Lit ticks: the grid frames drawn at this revision (cleared by an edit or a new grid).
    let published = remote.published();
    if bar.lit.0 != published.rev || bar.lit.1.as_ref() != Some(&g) {
        bar.lit = (published.rev, Some(g.clone()), Default::default());
    }
    if let (Some(t), Some((rev, _, _))) = (published.drawn_t, published.drawing.as_ref())
        && *rev == published.rev
        && let Some(k) = g.frame_of(t)
    {
        bar.lit.2.insert(k);
    }
    // The position drawn at this revision, with nothing in any animation that follows the timeline.
    let empty = match (set, published.drawing.as_ref()) {
        (Some(t), Some((rev, _, drawing))) if drawn == Some(t) && *rev == published.rev => {
            let tweens: Vec<&str> = scene.layers.iter().filter(|l| l.visible && follows_master(l)).map(|l| l.id.as_str()).collect();
            !tweens.is_empty() && tweens.iter().all(|id| drawing.layers.iter().find(|(lid, _)| lid == id).is_none_or(|(_, p)| p.is_empty()))
        }
        _ => false,
    };
    drop(published);

    // Selecting a keyframe of a following animation jumps there, once per selection.
    let lead_id = lead(scene).map(|l| l.id.clone());
    if lead_id != bar.lead {
        bar.lead = lead_id.clone();
        if let Some(lid) = &lead_id {
            let at = scene.layers.iter().flat_map(key_positions).find(|(k, _, _)| k == lid).map(|(_, _, t)| t);
            if let Some(t) = at {
                bar.playing = false;
                set_t(scene, &mut bar, Some(t));
            }
        }
    }

    // Play: one frame at a time over the grid (and back, as a palindrome), the next once this one is drawn and its
    // time is up.
    if bar.playing {
        let step = Duration::from_secs_f64(1.0 / g.fps.max(0.5));
        let due = bar.stepped.is_none_or(|s| now.duration_since(s) >= step);
        if due && waiting.is_none() {
            let times = g.times();
            let i = if bar.stepped.is_none() { set.map_or(0, |t| g.nearest(t)) } else { (bar.play_at + 1) % times.len() };
            bar.play_at = i;
            set_t(scene, &mut bar, Some(times[i]));
            bar.stepped = Some(now);
            bar.played.0 += 1;
            bar.played.1.get_or_insert(now);
        }
        ui.ctx().request_repaint_after(Duration::from_millis(15));
    }
    if waiting.is_some() {
        ui.ctx().request_repaint_after(Duration::from_millis(100));
    }

    let n = g.frames;
    let rect = ui.max_rect();
    ui.painter().rect_filled(rect, 0.0, ui.visuals().panel_fill);
    ui.painter().hline(rect.x_range(), rect.top(), Stroke::new(1.0, ui.visuals().widgets.noninteractive.bg_stroke.color));
    let mut jump: Option<Option<f64>> = None;
    let mut select_key: Option<String> = None;
    let mut open_dialog = false;
    let row1 = Rect::from_min_size(rect.min + vec2(8.0, 4.0), vec2(rect.width() - 16.0, 26.0));
    ui.scope_builder(egui::UiBuilder::new().max_rect(row1).layout(egui::Layout::left_to_right(egui::Align::Center)), |ui| {
        if toggle(ui, "Rest", "tl-rest", set.is_none(), "Each animation at its own stored position: what Save keeps as the drawing") {
            jump = Some(None);
            bar.playing = false;
        }
        let icon = |ui: &mut Ui, name: &'static str, label: &str| IconButton::new(IconId::new(name)).label(label.to_owned()).show(ui).clicked();
        if icon(ui, "chevrons_left", "To the first frame") {
            jump = Some(Some(g.t(0)));
        }
        if icon(ui, "step_back", "A frame back") {
            let k = set.map_or(0, |t| g.frame_of(t).map_or_else(|| g.nearest(t), |k| k.saturating_sub(1)));
            jump = Some(Some(g.t(k)));
        }
        let playing = bar.playing;
        if icon(ui, if playing { "pause" } else { "play" }, if playing { "Pause" } else { "Play" }) {
            bar.playing = !playing;
            bar.stepped = None;
            bar.played = (0, None);
        }
        if icon(ui, "step_forward", "A frame forward") {
            let k = set.map_or(0, |t| g.frame_of(t).map_or_else(|| g.nearest(t), |k| (k + 1).min(n - 1)));
            jump = Some(Some(g.t(k)));
        }
        if icon(ui, "chevrons_right", "To the last frame") {
            jump = Some(Some(g.t(n - 1)));
        }
        // The track spans the whole timeline; the grid's range is shaded, its frames are ticks (filled once drawn at
        // this revision), keyframes are diamonds, the playhead a line; a press or drag positions it.
        Text::new("0").shade(Shade::Faint).show(ui);
        let width = (ui.available_width() - 420.0).max(120.0);
        let (track, response) = ui.allocate_exact_size(vec2(width, 22.0), Sense::click_and_drag());
        let painter = ui.painter_at(track.expand(4.0));
        let line_y = track.center().y;
        let x_of = |t: f64| track.left() + track.width() * t.clamp(0.0, 1.0) as f32;
        let faint = ui.visuals().weak_text_color();
        let accent = ui.visuals().selection.stroke.color;
        let (lo, hi) = (g.t_from.min(g.t_to), g.t_from.max(g.t_to));
        painter.rect_filled(Rect::from_x_y_ranges(x_of(lo)..=x_of(hi), (line_y - 7.0)..=(line_y + 7.0)), 2.0, faint.gamma_multiply(0.18));
        painter.hline(track.x_range(), line_y, Stroke::new(2.0, faint));
        for k in 0..n {
            let x = x_of(g.t(k));
            let lit = bar.lit.2.contains(&k);
            painter.vline(x, (line_y - 5.0)..=(line_y + 5.0), Stroke::new(if lit { 2.0 } else { 1.0 }, if lit { accent.gamma_multiply(0.7) } else { faint }));
        }
        let lead_anim = lead(scene).and_then(|l| animation_of(scene, l)).map(|a| a.id.clone());
        let mut diamonds: Vec<(Pos2, String, f64)> = Vec::new();
        for tw in scene.layers.iter().filter(|l| follows_master(l)) {
            for (key, _, t) in key_positions(tw) {
                let p = egui::pos2(x_of(t), line_y);
                let on = lead_anim.as_deref() == Some(tw.id.as_str());
                let r = if on { 5.5 } else { 4.0 };
                let shape = vec![p + vec2(0.0, -r), p + vec2(r, 0.0), p + vec2(0.0, r), p + vec2(-r, 0.0)];
                painter.add(egui::Shape::convex_polygon(shape, if on { accent } else { faint }, Stroke::NONE));
                diamonds.push((p, key, t));
            }
        }
        if let Some(t) = set {
            let x = x_of(t);
            painter.vline(x, (track.top())..=(track.bottom()), Stroke::new(2.0, accent));
        } else {
            painter.circle_stroke(egui::pos2(x_of(0.0), line_y), 4.0, Stroke::new(1.0, faint));
        }
        if let Some(pos) = response.interact_pointer_pos() {
            if response.clicked() || response.dragged() || response.drag_started() {
                // A click on a diamond jumps to its key and selects it.
                let hit = diamonds.iter().find(|(p, _, _)| p.distance(pos) <= 7.0).filter(|_| response.clicked());
                if let Some((_, key, t)) = hit {
                    select_key = Some(key.clone());
                    jump = Some(Some(*t));
                } else {
                    let v = ((pos.x - track.left()) / track.width()).clamp(0.0, 1.0) as f64;
                    let free = ui.input(|i| i.modifiers.shift);
                    let t = if free { v } else { g.snap(v).0 };
                    if set != Some(t) {
                        jump = Some(Some(t));
                    }
                }
                bar.playing = false;
            }
        }
        Text::new("1").shade(Shade::Faint).show(ui);
        let frame = set.and_then(|t| g.frame_of(t));
        let readout = match (set, frame) {
            (None, _) => "at rest".to_owned(),
            (Some(t), Some(i)) => format!("t {t:.3} · frame {}/{n}", i + 1),
            (Some(t), None) => format!("t {t:.3}"),
        };
        // Places of fixed width, digits tabular (`status.rs`): a changing readout never moves the buttons after it.
        let place = crate::status::width_of(ui, "t 0.000 · frame 240/240");
        crate::status::line(ui, &readout, place, crate::status::Look::Normal, None);
        if Button::new("−").id_salt("tl-fewer").tooltip("Fewer frames on the grid").enabled(n > 2).show(ui).clicked() {
            g.frames = n - 1;
        }
        let place = crate::status::width_of(ui, "240 frames");
        crate::status::line(ui, &format!("{n} frames"), place, crate::status::Look::Faint, None);
        if Button::new("+").id_salt("tl-more").tooltip("More frames on the grid").enabled(n < 240).show(ui).clicked() {
            g.frames = n + 1;
        }
        if Button::new("Animation…").id_salt("tl-animation").tooltip("The frame range and speed, a preview that plays, and the GIF, MP4 and frame exports").show(ui).clicked() {
            open_dialog = true;
        }
    });

    // What is drawing goes to the status bar's timeline segment (`readout`); row two holds only controls.
    let what = match set {
        Some(t) => g.frame_of(t).map_or_else(|| format!("t {t:.3}"), |i| format!("frame {}/{n}", i + 1)),
        None => "the drawing at rest".to_owned(),
    };
    let plain = |text: String, tip: &str| Readout { text, tip: tip.to_owned(), warn: false };
    let said = if let Some(elapsed) = waiting {
        plain(format!("drawing {what}… {:.1} s", elapsed.as_secs_f64()), "The position asked for is being drawn")
    } else if let Some(u) = &undrawn {
        let why = u.error.clone().unwrap_or_else(|| crate::local::plain_unsupported(&u.unsupported));
        Readout { text: format!("{what} cannot be drawn"), tip: format!("{what} cannot be drawn: {why}"), warn: true }
    } else if bar.playing {
        let rate = match bar.played {
            (k, Some(start)) if k > 2 => {
                let s = start.elapsed().as_secs_f64();
                if s > 0.0 { format!("playing {:.1} fps of {:.0}", (k - 1) as f64 / s, g.fps) } else { "playing".to_owned() }
            }
            _ => "playing".to_owned(),
        };
        plain(rate, "The rate reached: each frame is drawn before the next")
    } else if !animating {
        plain("nothing follows the timeline yet".to_owned(), "No animation follows the timeline")
    } else if empty {
        plain(format!("{what} is empty"), "Drawn: the animations that follow the timeline draw nothing at this position")
    } else {
        plain("drawn".to_owned(), "The position shown is drawn")
    };
    ui.ctx().data_mut(|d| d.insert_temp(readout_id(), said));
    let row2 = Rect::from_min_size(rect.min + vec2(8.0, 32.0), vec2(rect.width() - 16.0, 26.0));
    ui.scope_builder(egui::UiBuilder::new().max_rect(row2).layout(egui::Layout::left_to_right(egui::Align::Center)), |ui| {
        controls(ui, scene, &mut bar, &mut select_key, &mut jump);
    });

    // Row three: the selected tween's numbers and Explode.
    let row3 = Rect::from_min_size(rect.min + vec2(8.0, 62.0), vec2(rect.width() - 16.0, 26.0));
    if rect.height() > HEIGHT + 10.0 {
        ui.scope_builder(egui::UiBuilder::new().max_rect(row3).layout(egui::Layout::left_to_right(egui::Align::Center)), |ui| tween_row(ui, scene, &mut bar));
    }
    if let Some(key) = select_key {
        scene.select_ids(&[key.clone()]);
        bar.lead = Some(key);
    }
    if let Some(t) = jump {
        set_t(scene, &mut bar, t);
    }
    if open_dialog {
        crate::motion::set_open(ui.ctx(), true);
    }
    if g != grid(ui.ctx()) {
        set_grid(ui.ctx(), g);
    }
    ui.ctx().data_mut(|d| d.insert_temp(id, bar));
}

/// The lead layer's animation controls.
fn controls(ui: &mut Ui, scene: &mut Scene, bar: &mut Bar, select_key: &mut Option<String>, jump: &mut Option<Option<f64>>) {
    let Some(l) = lead(scene).cloned() else { return };
    let anim = animation_of(scene, &l).cloned();
    let call = |scene: &mut Scene, method: &'static str, path: String, body: Value, what: &'static str, pick: Pick| scene.call(method, path, body, what, pick);
    match anim {
        None => {
            if clip_backed(scene, &l) {
                let follow = l.frame_follow;
                if toggle(ui, "Follows timeline", "tl-clip-follow", follow, "The clip's frame follows the timeline") {
                    call(scene, "PATCH", format!("/api/layers/{}", l.id), json!({ "frame_follow": !follow }), "frame follow", Pick::Keep);
                }
                Text::new(format!("offset {:+.3}", l.frame_offset)).shade(Shade::Faint).show(ui);
                for (label, d) in [("−0.05", -0.05), ("+0.05", 0.05)] {
                    if Button::new(label).id_salt(format!("tl-offset{label}")).show(ui).clicked() {
                        let v = ((l.frame_offset + d) * 1000.0).round() / 1000.0;
                        call(scene, "PATCH", format!("/api/layers/{}", l.id), json!({ "frame_offset": v.clamp(-1.0, 1.0) }), "frame offset", Pick::Keep);
                    }
                }
            }
            if Button::new("Animate").id_salt("tl-animate").tooltip("Make this layer an animation: keyframes A and B, both as it is now").show(ui).clicked() {
                call(scene, "POST", format!("/api/layers/{}/animate", l.id), json!({}), "animated", Pick::Layer);
            }
        }
        Some(tw) => {
            Text::new(tw.name.clone()).show(ui);
            let keys = keys_of(&tw);
            let positions = key_positions(&tw);
            if let Some(order) = key_chips(ui, bar, &keys, &l.id, select_key) {
                call(scene, "PUT", format!("/api/layers/{}/chain/order", tw.id), json!({ "order": order }), "keyframes reordered", Pick::Keep);
            }
            if let Some(key) = select_key.as_ref()
                && let Some((_, _, t)) = positions.iter().find(|(id, _, _)| id == key)
            {
                *jump = Some(Some(*t));
            }
            if Button::new("Add key").id_salt("tl-add-key").tooltip("A new last keyframe, a copy of the last one").show(ui).clicked() {
                call(scene, "POST", format!("/api/layers/{}/chain/keyframe", tw.id), json!({}), "keyframe added", Pick::Layer);
            }
            let is_key = keys.contains(&l.id);
            if Button::new("Remove key").id_salt("tl-remove-key").enabled(is_key).tooltip("Remove the selected keyframe").show(ui).clicked() {
                let pick = Pick::Ids(vec![if keys.len() > 2 { tw.id.clone() } else { keys.iter().find(|k| **k != l.id).cloned().unwrap_or_default() }]);
                call(scene, "DELETE", format!("/api/layers/{}/chain/keyframe/{}", tw.id, l.id), json!({}), "keyframe removed", pick);
            }
            let p = params(&tw);
            let curve = p.get("time_curve").and_then(Value::as_str).unwrap_or("linear").to_owned();
            for (value, label) in [("linear", "Linear"), ("cosine", "Ease"), ("cosine_pingpong", "Ping-pong")] {
                if toggle(ui, label, &format!("tl-curve-{value}"), curve == value, "Easing: per segment, so motion settles at every key; ping-pong runs A to the last key and back")
                    && curve != value
                {
                    call(scene, "PUT", format!("/api/layers/{}/tween", tw.id), json!({ "time_curve": value }), "easing", Pick::Keep);
                }
            }
            let follow = follows_master(&tw);
            if toggle(ui, "Follows timeline", "tl-follow", follow, "Off: the animation holds its own position") {
                call(scene, "PUT", format!("/api/layers/{}/tween", tw.id), json!({ "follow_master": !follow }), "follows timeline", Pick::Keep);
            }
            let owned = tw.id != l.id || scene.layers.iter().any(|k| k.animation_owner_id.as_deref() == Some(tw.id.as_str()));
            if owned && Button::new("Un-animate").id_salt("tl-unanimate").tooltip("Keep keyframe A as a plain layer; the other keys go").show(ui).clicked() {
                call(scene, "POST", format!("/api/layers/{}/unanimate", tw.id), json!({}), "un-animated", Pick::Layer);
            }
        }
    }
}

/// The third row, for a tween: its own numbers (its window on the timeline while it follows, else its position and its
/// sweep) and Explode.
fn tween_row(ui: &mut Ui, scene: &mut Scene, bar: &mut Bar) {
    let Some(tw) = lead(scene).and_then(|l| animation_of(scene, l)).filter(|t| is_tween(t)).cloned() else { return };
    let call = |scene: &mut Scene, method: &'static str, path: String, body: Value, what: &'static str, pick: Pick| scene.call(method, path, body, what, pick);
    let p = params(&tw);
    let follow = follows_master(&tw);
    Text::new(if follow { "Window on the timeline" } else { "Position" }).shade(Shade::Faint).show(ui);
    let num = |k: &str, d: f64| p.get(k).and_then(Value::as_f64).unwrap_or(d);
    let fields: Vec<(&str, &str, f64, f64, f64)> = if follow {
        vec![("window_from", "from", num("window_from", 0.0), 0.0, 1.0), ("window_to", "to", num("window_to", 1.0), 0.0, 1.0)]
    } else {
        vec![("t", "t", num("t", 0.5), 0.0, 1.0)]
    };
    for (key, label, stored, lo, hi) in fields {
        if let Some(v) = number(ui, bar, &tw.id, key, label, stored, lo, hi) {
            call(scene, "PUT", format!("/api/layers/{}/tween", tw.id), json!({ key: v }), "animation", Pick::Keep);
        }
    }
    if !follow {
        let sweep = p.get("sweep").and_then(Value::as_i64).unwrap_or(1);
        Text::new(format!("sweep {sweep}")).shade(Shade::Faint).show(ui);
        for (label, d) in [("−", -1i64), ("+", 1)] {
            let v = (sweep + d).clamp(1, 60);
            if Button::new(label).id_salt(format!("tl-sweep{label}")).enabled(v != sweep).tooltip("Sweep copies: the tween drawn this many times between A and B").show(ui).clicked() {
                call(scene, "PUT", format!("/api/layers/{}/tween", tw.id), json!({ "sweep": v }), "sweep", Pick::Keep);
            }
        }
    }
    if Button::new("Explode").id_salt("tl-explode").tooltip("One baked layer per sweep step (or at t); the tween stays, hidden").show(ui).clicked() {
        call(scene, "POST", format!("/api/layers/{}/explode", tw.id), json!({}), "exploded", Pick::Keep);
    }
}

/// The bar's height: a third row while a tween is the lead's animation.
pub fn height(scene: &Scene) -> f32 {
    if lead(scene).and_then(|l| animation_of(scene, l)).is_some() { HEIGHT + 30.0 } else { HEIGHT }
}

/// The keyframes as letter chips: a click selects one, a drag along the row moves it to a new place in the chain.
/// The new order when a drag ended somewhere else.
fn key_chips(ui: &mut Ui, bar: &mut Bar, keys: &[String], selected: &str, select_key: &mut Option<String>) -> Option<Vec<String>> {
    let mut rects = Vec::new();
    let mut ended: Option<(usize, f32)> = None;
    let font = egui::TextStyle::Button.resolve(ui.style());
    let accent = ui.visuals().selection.bg_fill;
    let idle = ui.visuals().widgets.inactive.weak_bg_fill;
    let ink = ui.visuals().text_color();
    for (k, key) in keys.iter().enumerate() {
        let (rect, r) = ui.allocate_exact_size(vec2(22.0, 20.0), Sense::click_and_drag());
        let r = r.on_hover_text("Select this keyframe and show it; drag along the row to move it in the chain");
        rects.push(rect);
        if r.drag_started() {
            bar.dragging = Some((k, r.interact_pointer_pos().map_or(rect.center().x, |p| p.x)));
        }
        let dragging_this = bar.dragging.is_some_and(|(d, _)| d == k);
        if r.drag_stopped() && dragging_this {
            let x = ui.input(|i| i.pointer.latest_pos()).map_or(rect.center().x, |p| p.x);
            ended = Some((k, x));
        } else if r.clicked() {
            *select_key = Some(key.clone());
        }
        let offset = if dragging_this && r.dragged() { ui.input(|i| i.pointer.latest_pos()).map_or(0.0, |p| p.x - bar.dragging.map_or(p.x, |(_, x)| x)) } else { 0.0 };
        let shown = rect.translate(vec2(offset, 0.0));
        let on = *key == selected;
        ui.painter().rect_filled(shown, 4.0, if on { accent } else { idle });
        if dragging_this && offset != 0.0 {
            ui.painter().rect_stroke(shown, 4.0, Stroke::new(1.0, ink), egui::StrokeKind::Inside);
        }
        let letter = char::from_u32('A' as u32 + k as u32).unwrap_or('?').to_string();
        ui.painter().text(shown.center(), egui::Align2::CENTER_CENTER, letter, font.clone(), ink);
    }
    if !ui.input(|i| i.pointer.any_down()) && ended.is_none() {
        bar.dragging = None;
    }
    let (from, x) = ended?;
    bar.dragging = None;
    let to = rects.iter().enumerate().filter(|(i, r)| *i != from && r.center().x < x).count();
    if to == from {
        return None;
    }
    let mut order = keys.to_vec();
    let moved = order.remove(from);
    order.insert(to, moved);
    Some(order)
}

/// A number of the tween, dragged or typed; committed once, on release or Enter (one undo step).
#[allow(clippy::too_many_arguments)]
fn number(ui: &mut Ui, bar: &mut Bar, tween: &str, key: &str, label: &str, stored: f64, lo: f64, hi: f64) -> Option<f64> {
    let tag = format!("{tween}/{key}");
    Text::new(label.to_owned()).shade(Shade::Faint).show(ui);
    let mut v = match &bar.editing {
        Some((t, v)) if *t == tag => *v,
        _ => stored,
    };
    let r = ui.add_sized(vec2(52.0, 20.0), egui::DragValue::new(&mut v).range(lo..=hi).speed(0.005).max_decimals(3));
    let live = r.dragged() || r.has_focus();
    if live {
        bar.editing = Some((tag.clone(), v));
    }
    let done = r.drag_stopped() || r.lost_focus() || (!live && bar.editing.as_ref().is_some_and(|(t, _)| *t == tag));
    if done {
        bar.editing = None;
        if (v - stored).abs() > 1e-12 {
            return Some(v);
        }
    }
    None
}


/// Whether Animate, Add Keyframe and Un-animate apply to the lead layer.
pub fn commands(scene: &Scene) -> [bool; 3] {
    let Some(l) = lead(scene) else { return [false; 3] };
    match animation_of(scene, l) {
        None => [true, false, false],
        Some(tw) => {
            let owned = scene.layers.iter().any(|k| k.animation_owner_id.as_deref() == Some(tw.id.as_str()));
            [false, true, owned]
        }
    }
}

/// Whether Interpolate Between Layers (exactly two plain layers selected) and Explode Tween (the lead is a tween)
/// apply.
pub fn tween_commands(scene: &Scene) -> [bool; 2] {
    let picked = pair(scene).is_some();
    let explode = lead(scene).is_some_and(is_tween);
    [picked, explode]
}

/// The two selected layers, in drawing order, when exactly two layers (no group) are selected.
fn pair(scene: &Scene) -> Option<(String, String)> {
    if scene.group_lead || scene.selected.len() != 2 {
        return None;
    }
    let mut at = scene.selected.clone();
    at.sort_unstable();
    let a = scene.layers.get(at[0])?;
    let b = scene.layers.get(at[1])?;
    (a.animation_owner_id.is_none() && b.animation_owner_id.is_none()).then(|| (a.id.clone(), b.id.clone()))
}

impl Scene {
    /// Layer › Animate Layer on the lead layer.
    pub fn animate_lead(&mut self) {
        if let Some(l) = lead(self).filter(|l| animation_of(self, l).is_none()).map(|l| l.id.clone()) {
            self.call("POST", format!("/api/layers/{l}/animate"), json!({}), "animated", Pick::Layer);
        }
    }

    /// Layer › Add Keyframe on the lead layer's animation.
    pub fn add_keyframe_lead(&mut self) {
        if let Some(tw) = lead(self).and_then(|l| animation_of(self, l)).map(|t| t.id.clone()) {
            self.call("POST", format!("/api/layers/{tw}/chain/keyframe"), json!({}), "keyframe added", Pick::Layer);
        }
    }

    /// Layer › Interpolate Between Layers: a manual tween from the lower selected layer to the upper (`POST
    /// /layers/tween`), one undo step; the engine's reason when the two cannot tween.
    pub fn interpolate_selection(&mut self) {
        if let Some((a, b)) = pair(self) {
            self.call("POST", "/api/layers/tween", json!({ "a": a, "b": b }), "interpolation layer", Pick::Layer);
        } else {
            self.status = "Interpolate Between Layers takes exactly two plain layers".into();
        }
    }

    /// Layer › Explode Tween on the lead tween: one baked layer per sweep step, the tween hidden, one undo step.
    pub fn explode_lead(&mut self) {
        if let Some(tw) = lead(self).filter(|l| is_tween(l)).map(|t| t.id.clone()) {
            self.call("POST", format!("/api/layers/{tw}/explode"), json!({}), "exploded", Pick::Keep);
        }
    }

    /// Layer › Un-animate on the lead layer's animation.
    pub fn unanimate_lead(&mut self) {
        if let Some(tw) = lead(self).and_then(|l| animation_of(self, l)).map(|t| t.id.clone()) {
            self.call("POST", format!("/api/layers/{tw}/unanimate"), json!({}), "un-animated", Pick::Layer);
        }
    }
}

/// `doc.timeline {t?}`: the master timeline (`master_t` as set, `drawn_t` of the newest drawing, `exact_t` of the newest
/// exact one, `undrawn` when the position set came back without a drawing), whether anything follows it, and every following tween's keyframe positions. With `t` (a number, or
/// null for rest) it moves the timeline first, as the bar does; it never edits the document.
pub fn control(doc: &axibridge_document::host::Remote, params: &Value) -> Result<Value, String> {
    if let Some(t) = params.get("t") {
        let t = match t {
            Value::Null => None,
            v => Some(v.as_f64().filter(|t| t.is_finite()).ok_or("t: a number from 0 to 1, or null for rest")?),
        };
        doc.set_master_t(t);
    }
    let p = doc.published();
    let keys: Vec<Value> = axibridge_document::timeline::all_key_positions(&p.state)
        .into_iter()
        .map(|k| json!({ "tween": k.tween, "key": k.key, "index": k.index, "t": k.t }))
        .collect();
    let drawn_rev = p.drawing.as_ref().map(|(rev, exact, _)| json!({ "rev": rev, "exact": exact }));
    let undrawn = doc.undrawn().map(|u| json!({ "rev": u.rev, "t": u.t, "unsupported": u.unsupported, "error": u.error }));
    Ok(json!({
        "master_t": p.master_t, "drawn_t": p.drawn_t, "exact_t": p.exact_t, "rev": p.rev, "drawing": drawn_rev,
        "undrawn": undrawn, "follows": axibridge_document::timeline::follows(&p.state), "keys": keys,
    }))
}
