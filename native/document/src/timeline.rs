//! The master timeline: where it is lives outside the document (no undo step, no revision, never dirty: a scrub
//! may not write the document, `ARCHITECTURE.md` "Keyframe chains"), and the resolver draws at it
//! (`Session.resolved(master_t)`). A state with nothing that follows the timeline resolves as it does at rest, so a
//! static document never pays for a position and never reports one.
//!
//! - [`follows`]: the web bar's strict predicate (`timeline.js` `renderTimelineBar`): a tween with
//!   `follow_master`, or any `frame_follow` layer.
//! - [`effective`]: the position a resolve of `state` uses (`None` = at rest: every tween at its stored `t`).
//! - [`key_positions`]: where each keyframe of a following tween shows on the timeline (`chainKeyPositions`):
//!   isometric, mapped through the tween's window; none for a ping-pong curve (it reaches a key mid-window).
//! - [`snap`]: a raw position snapped to an `n`-frame grid over `[from, to]` (`snapToGrid`).

use serde_json::Value;

use crate::model::{get_str, id_of, source, source_type, tween_ref_ids, Obj, State};

/// Whether a tween layer follows the master timeline.
pub fn follows_master(l: &Obj) -> bool {
    source_type(l) == "tween" && source(l).get("params").and_then(|p| p.get("follow_master")).and_then(Value::as_bool).unwrap_or(false)
}

/// Whether anything in `state` follows the master timeline.
pub fn follows(state: &State) -> bool {
    state.layers.iter().any(|l| follows_master(l) || l.get("frame_follow").and_then(Value::as_bool).unwrap_or(false))
}

/// The position a resolve of `state` uses: clamped to 0..1, and none when nothing follows the timeline.
pub fn effective(state: &State, master_t: Option<f64>) -> Option<f64> {
    master_t.filter(|t| t.is_finite()).filter(|_| follows(state)).map(|t| t.clamp(0.0, 1.0))
}

/// One keyframe's place on the timeline.
#[derive(Clone, Debug, PartialEq)]
pub struct KeyAt {
    /// The tween that owns or references it.
    pub tween: String,
    pub key: String,
    /// Its index in the chain (0 = A).
    pub index: usize,
    pub t: f64,
}

/// `chainKeyPositions(p)` for one tween; empty when it does not follow the timeline or its curve is a ping-pong.
pub fn key_positions(l: &Obj) -> Vec<KeyAt> {
    if !follows_master(l) {
        return Vec::new();
    }
    let p = source(l).get("params").cloned().unwrap_or(Value::Null);
    let curve = p.get("time_curve").and_then(Value::as_str).unwrap_or("linear");
    if curve != "linear" && curve != "cosine" {
        return Vec::new();
    }
    let keys = tween_ref_ids(l);
    if keys.len() < 2 {
        return Vec::new();
    }
    let wf = p.get("window_from").and_then(Value::as_f64).unwrap_or(0.0);
    let wt = p.get("window_to").and_then(Value::as_f64).unwrap_or(1.0);
    let n = (keys.len() - 1) as f64;
    keys.into_iter().enumerate().map(|(k, key)| KeyAt { tween: id_of(l).to_string(), key, index: k, t: wf + (wt - wf) * (k as f64 / n) }).collect()
}

/// Every following tween's keyframe positions, in layer order.
pub fn all_key_positions(state: &State) -> Vec<KeyAt> {
    state.layers.iter().flat_map(|l| key_positions(l)).collect()
}

/// Where a keyframe layer shows: the first following tween that has it as a key (`jumpTimelineToKeyframe`).
pub fn key_time(state: &State, layer: &str) -> Option<f64> {
    all_key_positions(state).into_iter().find(|k| k.key == layer).map(|k| k.t)
}

/// The tween a layer belongs to as an animation: itself when it is a tween, its owner when it is an owned key, else
/// the first tween that references it.
pub fn animation_of<'a>(state: &'a State, layer: &str) -> Option<&'a Obj> {
    let l = state.layer(layer).ok()?;
    if source_type(l) == "tween" {
        return Some(l);
    }
    if let Some(owner) = get_str(l, "animation_owner_id") {
        return state.layer(owner).ok();
    }
    state.layers.iter().map(|x| &**x).find(|t| source_type(t) == "tween" && tween_ref_ids(t).iter().any(|k| k == layer))
}

/// `snapToGrid(v)`: `(t, frame index)` on an `n`-frame grid over `[from, to]`; the index is a real frame (0..n-1)
/// only inside the grid.
pub fn snap(v: f64, n: usize, from: f64, to: f64) -> (f64, Option<usize>) {
    let clamp = |x: f64| x.clamp(0.0, 1.0);
    if n <= 1 || to == from {
        return (clamp(v), None);
    }
    let step = (to - from) / (n - 1) as f64;
    let k = ((v - from) / step).round();
    let t = clamp(from + k * step);
    let index = (k >= 0.0 && k <= (n - 1) as f64).then_some(k as usize);
    (t, index)
}

/// The position of frame `i` of an `n`-frame grid over `[from, to]` (`animT`).
pub fn frame_t(i: usize, n: usize, from: f64, to: f64) -> f64 {
    if n <= 1 {
        return from.clamp(0.0, 1.0);
    }
    (from + (to - from) * i as f64 / (n - 1) as f64).clamp(0.0, 1.0)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn snapping() {
        assert_eq!(snap(0.49, 3, 0.0, 1.0), (0.5, Some(1)));
        assert_eq!(snap(0.0, 8, 0.0, 1.0), (0.0, Some(0)));
        let (t, i) = snap(1.0, 8, 0.0, 1.0);
        assert!((t - 1.0).abs() < 1e-12 && i == Some(7));
        assert_eq!(snap(0.3, 1, 0.0, 1.0), (0.3, None));
        assert_eq!(frame_t(7, 8, 0.0, 1.0), 1.0);
    }
}
