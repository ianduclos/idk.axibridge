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
//! - **Pending work** shows with its elapsed time ("drawing frame 3/8… 0.4 s"); Rest or another position is the way
//!   out (a newer position replaces the one drawing).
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

/// The bar's own state, kept in egui's memory: none of it is document state.
#[derive(Clone)]
struct Bar {
    frames: usize,
    fps: f64,
    playing: bool,
    /// When Play last stepped, and the frames shown since Play started with the time it took (for the rate shown).
    stepped: Option<Instant>,
    played: (u32, Option<Instant>),
    /// When the position now drawing was sent.
    sent: Option<(f64, Instant)>,
    /// The lead layer last seen, to jump to a keyframe once when it becomes selected.
    lead: Option<String>,
}

impl Default for Bar {
    fn default() -> Self {
        // The web app's Plot tab defaults: 8 frames, 8 fps.
        Bar { frames: 8, fps: 8.0, playing: false, stepped: None, played: (0, None), sent: None, lead: None }
    }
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

fn frame_t(i: usize, n: usize) -> f64 {
    if n <= 1 { 0.0 } else { i as f64 / (n - 1) as f64 }
}

/// `snapToGrid` over the whole timeline: (t, frame index).
fn snap(v: f64, n: usize) -> (f64, usize) {
    let v = v.clamp(0.0, 1.0);
    if n <= 1 {
        return (v, 0);
    }
    let k = (v * (n - 1) as f64).round() as usize;
    (frame_t(k, n), k)
}

fn frame_of(t: f64, n: usize) -> Option<usize> {
    let (s, k) = snap(t, n);
    ((s - t).abs() < 1e-9).then_some(k)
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
    let Some(remote) = scene.worker.remote() else { return };
    let (set, drawn) = remote.master_t();
    let now = Instant::now();
    let animating = scene.layers.iter().any(|l| follows_master(l) || l.frame_follow);
    // A drawing that landed at the position asked for ends the wait.
    let waiting = match (set, bar.sent) {
        (Some(t), Some((sent, at))) if (t - sent).abs() < 1e-12 && animating && drawn != Some(t) => Some(at.elapsed()),
        _ => None,
    };
    if waiting.is_none() {
        bar.sent = None;
    }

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

    // Play: one frame at a time, the next once this one is drawn and its time is up.
    if bar.playing {
        let step = Duration::from_secs_f64(1.0 / bar.fps.max(0.5));
        let due = bar.stepped.is_none_or(|s| now.duration_since(s) >= step);
        if due && waiting.is_none() {
            let n = bar.frames.max(2);
            let i = set.and_then(|t| frame_of(t, n)).map_or(0, |i| (i + 1) % n);
            set_t(scene, &mut bar, Some(frame_t(i, n)));
            bar.stepped = Some(now);
            bar.played.0 += 1;
            bar.played.1.get_or_insert(now);
        }
        ui.ctx().request_repaint_after(Duration::from_millis(15));
    }
    if waiting.is_some() {
        ui.ctx().request_repaint_after(Duration::from_millis(100));
    }

    let n = bar.frames.max(2);
    let t_shown = set.unwrap_or(0.0);
    let rect = ui.max_rect();
    ui.painter().rect_filled(rect, 0.0, ui.visuals().panel_fill);
    ui.painter().hline(rect.x_range(), rect.top(), Stroke::new(1.0, ui.visuals().widgets.noninteractive.bg_stroke.color));
    let mut jump: Option<Option<f64>> = None;
    let mut select_key: Option<String> = None;
    let row1 = Rect::from_min_size(rect.min + vec2(8.0, 4.0), vec2(rect.width() - 16.0, 26.0));
    ui.scope_builder(egui::UiBuilder::new().max_rect(row1).layout(egui::Layout::left_to_right(egui::Align::Center)), |ui| {
        if toggle(ui, "Rest", "tl-rest", set.is_none(), "Each animation at its own stored position: what Save keeps as the drawing") {
            jump = Some(None);
            bar.playing = false;
        }
        let icon = |ui: &mut Ui, name: &'static str, label: &str| IconButton::new(IconId::new(name)).label(label.to_owned()).show(ui).clicked();
        if icon(ui, "chevrons_left", "To the start") {
            jump = Some(Some(0.0));
        }
        if icon(ui, "step_back", "A frame back") {
            let i = set.map_or(0, |t| snap(t, n).1);
            jump = Some(Some(frame_t(i.saturating_sub(1), n)));
        }
        let playing = bar.playing;
        if icon(ui, if playing { "pause" } else { "play" }, if playing { "Pause" } else { "Play" }) {
            bar.playing = !playing;
            bar.stepped = None;
            bar.played = (0, None);
        }
        if icon(ui, "step_forward", "A frame forward") {
            let i = set.map_or(0, |t| snap(t, n).1 + usize::from(frame_of(t, n).is_some()));
            jump = Some(Some(frame_t(i.min(n - 1), n)));
        }
        if icon(ui, "chevrons_right", "To the end") {
            jump = Some(Some(1.0));
        }
        // The track: frames as ticks, keyframes as diamonds, the playhead; a press or drag positions it.
        Text::new("0").shade(Shade::Faint).show(ui);
        let width = (ui.available_width() - 260.0).max(120.0);
        let (track, response) = ui.allocate_exact_size(vec2(width, 22.0), Sense::click_and_drag());
        let painter = ui.painter_at(track.expand(4.0));
        let line_y = track.center().y;
        let x_of = |t: f64| track.left() + track.width() * t.clamp(0.0, 1.0) as f32;
        let faint = ui.visuals().weak_text_color();
        let accent = ui.visuals().selection.stroke.color;
        painter.hline(track.x_range(), line_y, Stroke::new(2.0, faint));
        for k in 0..n {
            let x = x_of(frame_t(k, n));
            painter.vline(x, (line_y - 5.0)..=(line_y + 5.0), Stroke::new(1.0, faint));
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
                    let t = if free { v } else { snap(v, n).0 };
                    if set != Some(t) {
                        jump = Some(Some(t));
                    }
                }
                bar.playing = false;
            }
        }
        Text::new("1").shade(Shade::Faint).show(ui);
        let frame = set.and_then(|t| frame_of(t, n));
        let readout = match (set, frame) {
            (None, _) => "at rest".to_owned(),
            (Some(t), Some(i)) => format!("t {t:.3} · frame {}/{n}", i + 1),
            (Some(t), None) => format!("t {t:.3}"),
        };
        Text::new(readout).show(ui);
        if Button::new("−").id_salt("tl-fewer").tooltip("Fewer frames on the grid").enabled(n > 2).show(ui).clicked() {
            bar.frames = n - 1;
        }
        Text::new(format!("{n} frames")).shade(Shade::Faint).show(ui);
        if Button::new("+").id_salt("tl-more").tooltip("More frames on the grid").enabled(n < 240).show(ui).clicked() {
            bar.frames = n + 1;
        }
    });
    let _ = t_shown;

    // Row two: what is drawing, and the selected animation's controls.
    let row2 = Rect::from_min_size(rect.min + vec2(8.0, 32.0), vec2(rect.width() - 16.0, 26.0));
    ui.scope_builder(egui::UiBuilder::new().max_rect(row2).layout(egui::Layout::left_to_right(egui::Align::Center)), |ui| {
        if let Some(elapsed) = waiting {
            let what = set.and_then(|t| frame_of(t, n)).map_or_else(|| "this position".to_owned(), |i| format!("frame {}/{n}", i + 1));
            Text::new(format!("drawing {what}… {:.1} s", elapsed.as_secs_f64())).show(ui);
        } else if bar.playing {
            let rate = match bar.played {
                (k, Some(start)) if k > 2 => {
                    let s = start.elapsed().as_secs_f64();
                    if s > 0.0 { format!("playing {:.1} fps of {:.0}", (k - 1) as f64 / s, bar.fps) } else { "playing".to_owned() }
                }
                _ => "playing".to_owned(),
            };
            Text::new(rate).show(ui);
        } else if !animating {
            Text::new("nothing follows the timeline yet").shade(Shade::Faint).show(ui);
        } else {
            Text::new("drawn").shade(Shade::Faint).show(ui);
        }
        ui.add_space(12.0);
        controls(ui, scene, &mut select_key, &mut jump);
    });

    if let Some(key) = select_key {
        scene.select_ids(&[key.clone()]);
        bar.lead = Some(key);
    }
    if let Some(t) = jump {
        set_t(scene, &mut bar, t);
    }
    ui.ctx().data_mut(|d| d.insert_temp(id, bar));
}

/// The lead layer's animation controls.
fn controls(ui: &mut Ui, scene: &mut Scene, select_key: &mut Option<String>, jump: &mut Option<Option<f64>>) {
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
            for (k, key) in keys.iter().enumerate() {
                let letter = char::from_u32('A' as u32 + k as u32).unwrap_or('?').to_string();
                if toggle(ui, &letter, &format!("tl-key-{k}"), *key == l.id, "Select this keyframe and show it") {
                    *select_key = Some(key.clone());
                    if let Some((_, _, t)) = positions.iter().find(|(id, _, _)| id == key) {
                        *jump = Some(Some(*t));
                    }
                }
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

    /// Layer › Un-animate on the lead layer's animation.
    pub fn unanimate_lead(&mut self) {
        if let Some(tw) = lead(self).and_then(|l| animation_of(self, l)).map(|t| t.id.clone()) {
            self.call("POST", format!("/api/layers/{tw}/unanimate"), json!({}), "un-animated", Pick::Layer);
        }
    }
}

/// `doc.timeline {t?}`: the master timeline (`master_t` as set, `drawn_t` of the newest drawing, `exact_t` of the newest
/// exact one), whether anything follows it, and every following tween's keyframe positions. With `t` (a number, or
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
    Ok(json!({
        "master_t": p.master_t, "drawn_t": p.drawn_t, "exact_t": p.exact_t, "rev": p.rev, "drawing": drawn_rev,
        "follows": axibridge_document::timeline::follows(&p.state), "keys": keys,
    }))
}
