//! The pen tools on the canvas: the Pen (Bézier anchors into a `pen` layer) and Draw (freehand strokes into a
//! `drawing` layer).
//!
//! The gestures are the Craft libraries' own, not a port of the web app's JavaScript:
//!
//! - The path being drawn is `craft::draw`'s [`PenTool`]: a click adds a corner anchor, a drag pulls out symmetric
//!   handles (⌥ during the drag breaks the pair, ⇧ snaps to 45°, Space moves the anchor), a press on the last anchor
//!   retracts its out handle, a press on the first anchor closes the path, a press on an open end of the selected pen
//!   layer continues that line. Enter ends the path open; Backspace or Delete, and Undo, take back the last anchor.
//! - The selected pen layer's anchors are shown and edited by `craft::draw`'s [`BezierOverlay`], with the tool each
//!   pass's keys select ([`PathMode::resolve`] for the Pen, Photoshop's table): with nothing held a click on a line
//!   adds an anchor and a click on an inner anchor removes it (Auto Add/Delete); ⌘ is Direct Selection (drag
//!   anchors, handles and lines, a line bends; marquee; Delete removes the selected anchors); ⌥ is Convert Point.
//!
//! The document owns the layer. Every stored change is one of the document's existing operations, exactly the web
//! pen's requests: a finished path is appended to the selected pen layer with one `regenerate` (no coalesce: one undo
//! step), or makes a new pen layer (`add_generator_layer`); an edit of the layer's anchors is one coalesced run of
//! `regenerate`s with a token of its own (`coalesce: "<token>"`), live while the pointer moves and one undo step for
//! the gesture. The draft itself (the anchors placed before the path is finished) is the window's, never history.
//!
//! The anchors are edited where the ink shows, on the bed: a layer's subpaths are read and written through its
//! placement (its group's world transform times its own), as the web app's `pen_space.js` does. Subpaths an edit
//! leaves alone are written back verbatim.

use crate::Scene;
use crate::server::{Change, Pick, ProjectLayer};
use craft::behavior::{CancelReason, EditEvent, PointerButton};
use craft::draw::ui::pen::{
    AnchorDelete, BezierOverlay, EditPath, EditSubpath, HandleSide, HandlesShown, Knot, KnotRef, PathMode, PathOptionsSettings, PathSelection,
    PathTool, PenDraft, PenEnd, PenEvent, PenStyle, PenTool,
};
use craft::ui::canvas::{CanvasTool, ToolAction, ToolContext, ToolHost, ToolPass, ToolPath, ToolPointer};
use craft::ui::contract::{Bind, Show as _};
use craft::ui::primitives::{Draw, PaintShape, StrokeWidth};
use craft_behavior::kurbo::{Affine, Point};
use craft_behavior::{Cursor, CursorIcon};
use egui::{Pos2, Ui};
use serde_json::{Map, Value, json};

/// The canvas tool the window runs.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum Tool {
    /// Select and place layers (`canvas.rs`'s picker).
    #[default]
    Select,
    /// Bézier anchors into a pen layer.
    Pen,
    /// Freehand strokes into a drawing layer.
    Draw,
}

impl Tool {
    pub fn word(self) -> &'static str {
        match self {
            Tool::Select => "select",
            Tool::Pen => "pen",
            Tool::Draw => "draw",
        }
    }
}

/// The overlay's key for the selected pen layer, and for the draft when the overlay edits it (⌘ while drawing).
const LAYER_KEY: u64 = 1;
const DRAFT_KEY: u64 = 2;
/// The bed, in millimetres: a freehand point is kept on it (`drawing.py` clamps the same way).
const BED: (f64, f64) = (300.0, 218.0);

/// What the pen keeps between passes.
pub struct PenState {
    pub tool: PenTool,
    /// The draft as the pen last reported it; `None` between drafts.
    draft: Option<EditSubpath>,
    /// The draft continues this subpath of the target layer (a press on one of its open ends).
    resumed: Option<Resumed>,
    /// The target layer's subpaths on the bed, as the overlay edits them.
    paths: Vec<EditPath>,
    /// The target layer's subpaths on the bed as its params hold them, and the params' subpath objects.
    base: Vec<EditSubpath>,
    base_json: Vec<Value>,
    /// The pen layer edited: its id and its placement (bed = placement · params).
    target: Option<(String, Affine)>,
    selection: PathSelection,
    /// An overlay gesture is running; its coalesce token, and whether a change of it was sent.
    overlay_live: bool,
    token: u64,
    sent: bool,
    /// The newest coalesced change not yet sent (one at a time, as the web pen's queue): layer, params, token.
    outbox: Option<(String, Map<String, Value>, String)>,
    /// A finished path shown until the document's drawing has it.
    landing: Option<EditSubpath>,
    /// Commits made by the draft that just finished, for going back to Select.
    committed: bool,
    /// The paths stored by the pen in this session, for `ui.inspect`.
    pub stored: u32,
}

#[derive(Clone)]
struct Resumed {
    layer: String,
    subpath: usize,
    /// The subpath as it was, in drawing order (the continued end last).
    before: EditSubpath,
}

impl Default for PenState {
    fn default() -> Self {
        PenState {
            tool: PenTool::new(),
            draft: None,
            resumed: None,
            paths: Vec::new(),
            base: Vec::new(),
            base_json: Vec::new(),
            target: None,
            selection: PathSelection::default(),
            overlay_live: false,
            token: 0,
            sent: false,
            outbox: None,
            landing: None,
            committed: false,
            stored: 0,
        }
    }
}

impl PenState {
    /// The draft's anchors, for `ui.inspect`.
    pub fn draft_len(&self) -> usize {
        self.draft.as_ref().map_or(0, |d| d.knots.len())
    }

    /// Whether a pen gesture or a change of one is still going: live sync waits for it.
    pub fn busy(&self) -> bool {
        self.overlay_live || self.outbox.is_some()
    }

    pub fn target(&self) -> Option<&str> {
        self.target.as_ref().map(|(id, _)| id.as_str())
    }

    /// The target's subpaths on the bed, for `ui.inspect`: per subpath its anchors `[x, y]` and whether it is closed.
    pub fn report(&self) -> Value {
        let subs: Vec<Value> = self
            .paths
            .iter()
            .flat_map(|p| p.subpaths.iter())
            .map(|s| json!({ "closed": s.closed, "anchors": s.knots.iter().map(|k| [k.anchor.x, k.anchor.y]).collect::<Vec<_>>() }))
            .collect();
        let draft = self.draft.as_ref().map(|d| d.knots.iter().map(|k| [k.anchor.x, k.anchor.y]).collect::<Vec<_>>());
        json!({ "target": self.target(), "subpaths": subs, "draft": draft, "live": self.overlay_live, "stored": self.stored })
    }
}

/// What the freehand tool keeps between passes.
#[derive(Default)]
pub struct Freehand {
    /// The stroke being drawn, on the bed: `[x, y, t]`, `t` seconds since the press.
    stroke: Vec<[f64; 3]>,
    start: f64,
    pressing: bool,
    /// A finished stroke the pass hands to the document.
    done: Option<Vec<[f64; 3]>>,
    /// A stored stroke shown until the document's drawing has it.
    landing: Option<Vec<[f64; 3]>>,
    /// Escape with no stroke running: the pass leaves the tool.
    escaped: bool,
    pub stored: u32,
}

// -- the subpaths' two frames ---------------------------------------------------------------------------------------

fn pair(v: Option<&Value>) -> Option<(f64, f64)> {
    let a = v?.as_array()?;
    Some((a.first()?.as_f64()?, a.get(1)?.as_f64()?))
}

/// A subpath of a pen layer's params (`PenSubpath`: anchors with handle deltas) as knots on the bed through `m`.
fn subpath_of(v: &Value, m: &Affine) -> EditSubpath {
    let closed = v.get("closed").and_then(Value::as_bool).unwrap_or(false);
    let mut knots = Vec::new();
    for a in v.get("anchors").and_then(Value::as_array).into_iter().flatten() {
        let (Some(x), Some(y)) = (a.get("x").and_then(Value::as_f64), a.get("y").and_then(Value::as_f64)) else { continue };
        let inh = pair(a.get("in_handle"));
        let outh = pair(a.get("out_handle"));
        let p = Point::new(x, y);
        let in_ctrl = inh.map_or(p, |(dx, dy)| Point::new(x + dx, y + dy));
        let out_ctrl = outh.map_or(p, |(dx, dy)| Point::new(x + dx, y + dy));
        let smooth = match a.get("join").and_then(Value::as_str) {
            Some("corner") => false,
            Some(_) => true,
            // No join written (an old path): smooth when both arms lie on one line through the anchor, as `classifyJoin`.
            None => match (inh, outh) {
                (Some(i), Some(o)) => {
                    let cross = i.0 * o.1 - i.1 * o.0;
                    let dot = i.0 * o.0 + i.1 * o.1;
                    let scale = (i.0.hypot(i.1) * o.0.hypot(o.1)).max(1e-12);
                    dot < 0.0 && (cross / scale).abs() < 1e-3
                }
                _ => false,
            },
        };
        knots.push(Knot::new(*m * p, *m * in_ctrl, *m * out_ctrl, smooth));
    }
    EditSubpath::new(knots, closed)
}

/// The subpath `s` on the bed as params in the layer's frame (`inverse` is the placement's inverse), keeping the keys
/// of `like` that are not anchors. A subpath edited here is a plain Bézier line (`kind` "bezier").
fn subpath_json(s: &EditSubpath, inverse: &Affine, like: Option<&Value>) -> Value {
    let anchors: Vec<Value> = s
        .knots
        .iter()
        .map(|k| {
            let p = *inverse * k.anchor;
            let arm = |side: HandleSide| -> Value {
                if k.retracted(side) {
                    return Value::Null;
                }
                let h = *inverse * k.handle(side);
                json!([h.x - p.x, h.y - p.y])
            };
            let (inh, outh) = (arm(HandleSide::In), arm(HandleSide::Out));
            let join = if !k.smooth {
                "corner"
            } else {
                let (li, lo) = (k.in_ctrl.distance(k.anchor), k.out_ctrl.distance(k.anchor));
                if (li - lo).abs() < 1e-9 { "symmetric" } else { "smooth" }
            };
            json!({ "x": p.x, "y": p.y, "in_handle": inh, "out_handle": outh, "join": join })
        })
        .collect();
    let mut out = like.and_then(Value::as_object).cloned().unwrap_or_default();
    out.insert("anchors".into(), Value::Array(anchors));
    out.insert("closed".into(), json!(s.closed));
    if out.get("kind").and_then(Value::as_str) == Some("curvature") {
        out.insert("kind".into(), json!("bezier"));
    }
    Value::Object(out)
}

/// A subpath with its knots in the other order: each knot's handles swap sides.
fn reversed(s: &EditSubpath) -> EditSubpath {
    let knots = s.knots.iter().rev().map(|k| Knot::new(k.anchor, k.out_ctrl, k.in_ctrl, k.smooth)).collect();
    EditSubpath::new(knots, s.closed)
}

fn placement(t: &crate::server::Affine) -> Affine {
    Affine::new([t.a, t.b, t.c, t.d, t.e, t.f])
}

// -- the scene's side -----------------------------------------------------------------------------------------------

impl Scene {
    /// The lead selected layer when it is a layer of `module` the pen can edit: its id and its placement on the bed.
    fn tool_target(&self, module: &str) -> Option<(String, Affine)> {
        if self.group_lead {
            return None;
        }
        let at = *self.selected.last()?;
        let layer = self.layers.get(at)?;
        if !is_module(layer, module) {
            return None;
        }
        let m = self.world_of(layer.group_id.as_deref()) * placement(&layer.transform);
        // A placement that squashes the layer flat cannot be edited through (the web pen draws a new layer then).
        (m.determinant().abs() > 1e-9).then(|| (layer.id.clone(), m))
    }

    /// Switches the canvas tool. Leaving the Pen with a path of two anchors or more stores it (the anchors are the
    /// user's work, as the Craft pen and the web pen both keep them); a shorter one is dropped.
    pub fn set_tool(&mut self, tool: Tool) {
        if tool == self.tool {
            return;
        }
        if self.tool == Tool::Pen {
            if let Some(draft) = self.pen.draft.take() {
                if draft.knots.len() >= 2 {
                    self.store_draft(draft);
                }
            }
            self.pen.resumed = None;
            let _ = self.pen.tool.draft(None);
            self.pen.selection = PathSelection::default();
        }
        if self.tool == Tool::Draw {
            self.draw.stroke.clear();
            self.draw.pressing = false;
        }
        self.tool = tool;
        self.status = format!("{} tool", tool.word());
    }

    /// Edit › Undo while a tool holds work of its own: the Pen takes back the last anchor of its draft. Returns
    /// whether the tool used it (else the document undoes).
    pub fn tool_undo(&mut self) -> bool {
        self.tool == Tool::Pen && self.pen.draft.is_some() && self.pen.tool.remove_last()
    }

    /// Edit › Redo while the pen draws a path does nothing (the web pen's rule); else the document redoes.
    pub fn tool_redo_blocked(&self) -> bool {
        self.tool == Tool::Pen && self.pen.draft.is_some()
    }

    /// Edit › Delete under the Pen: the anchors selected on the pen layer go (one undo step); the layers stay.
    pub fn tool_delete(&mut self) -> bool {
        if self.tool == Tool::Select {
            return false;
        }
        if self.tool == Tool::Pen && self.pen.selection.path == Some(LAYER_KEY) && !self.pen.selection.anchors.is_empty() {
            let delete = AnchorDelete::new(LAYER_KEY, self.pen.selection.anchors.clone(), true);
            self.delete_anchors(&delete);
        }
        true
    }

    /// Sends the waiting coalesced pen change once the document has answered the last one (one at a time, so a
    /// fast drag never queues a backlog; the last frame of a gesture is always sent).
    pub fn pen_flush(&mut self, ctx: &egui::Context) {
        if self.pen.outbox.is_none() {
            return;
        }
        if self.worker.pending() > 0 {
            ctx.request_repaint_after(std::time::Duration::from_millis(15));
            return;
        }
        if let Some((layer, params, token)) = self.pen.outbox.take() {
            self.pen.sent = true;
            let body = json!({ "params": params, "coalesce": token });
            self.call("POST", format!("/api/layers/{layer}/regenerate"), body, "pen edit", Pick::Keep);
        }
    }

    /// The params of the target layer with its subpaths replaced by `subs` (on the bed). Subpaths equal to what the
    /// params held are kept as they were written.
    fn pen_params(&self, layer: &ProjectLayer, m: &Affine, subs: &[EditSubpath]) -> Map<String, Value> {
        let inverse = m.inverse();
        let mut params = layer.source.params.clone().unwrap_or_default();
        let list: Vec<Value> = subs
            .iter()
            .enumerate()
            .filter(|(_, s)| !s.knots.is_empty())
            .map(|(i, s)| match (self.pen.base.get(i), self.pen.base_json.get(i)) {
                (Some(old), Some(json)) if old == s => json.clone(),
                (_, like) => subpath_json(s, &inverse, like),
            })
            .collect();
        params.insert("subpaths".into(), Value::Array(list));
        params
    }

    /// A finished draft: the subpath it continued is replaced, or it is appended to the selected pen layer, or it
    /// makes a new pen layer, which is selected. One undo step.
    fn store_draft(&mut self, draft: EditSubpath) {
        if let Some(resumed) = self.pen.resumed.take() {
            if draft == resumed.before {
                return;
            }
            let Some(at) = self.layer_at(&resumed.layer) else { return };
            let layer = self.layers[at].clone();
            let m = self.world_of(layer.group_id.as_deref()) * placement(&layer.transform);
            let mut subs = self.pen.base.clone();
            if resumed.subpath < subs.len() {
                subs[resumed.subpath] = draft.clone();
            }
            let params = self.pen_params(&layer, &m, &subs);
            self.call("POST", format!("/api/layers/{}/regenerate", layer.id), json!({ "params": params }), "path continued", Pick::Keep);
        } else if draft.knots.len() < 2 {
            return;
        } else if let Some((id, m)) = self.tool_target("pen") {
            let at = self.layer_at(&id).expect("the target is a layer");
            let layer = self.layers[at].clone();
            let mut subs = self.pen.base.clone();
            subs.push(draft.clone());
            let params = self.pen_params(&layer, &m, &subs);
            self.call("POST", format!("/api/layers/{id}/regenerate"), json!({ "params": params }), "path added", Pick::Keep);
        } else {
            let sub = subpath_json(&draft, &Affine::IDENTITY, None);
            self.call("POST", "/api/layers/generate", json!({ "module": "pen", "params": { "subpaths": [sub] } }), "pen layer", Pick::Layer);
        }
        self.pen.stored += 1;
        self.pen.committed = true;
        self.pen.landing = Some(draft);
    }

    /// The overlay's edit of the target layer's subpaths, as one change of the coalesced run (sent when the document
    /// is ready, `pen_flush`), or, `alone`, as one change of its own.
    fn send_layer_edit(&mut self, paths: &[EditPath], alone: bool) {
        let Some((id, m)) = self.pen.target.clone() else { return };
        let Some(at) = self.layer_at(&id) else { return };
        let Some(path) = paths.iter().find(|p| p.key == LAYER_KEY) else { return };
        let layer = self.layers[at].clone();
        let params = self.pen_params(&layer, &m, &path.subpaths);
        if alone {
            self.call("POST", format!("/api/layers/{id}/regenerate"), json!({ "params": params }), "pen edit", Pick::Keep);
        } else {
            self.pen.outbox = Some((id, params, format!("pen-{}", self.pen.token)));
        }
    }

    /// Delete Anchor Point on the layer or the draft: the anchors go, the line closes over them; a subpath left with
    /// fewer than two anchors goes too.
    fn delete_anchors(&mut self, delete: &AnchorDelete) {
        let mut anchors = delete.anchors.clone();
        anchors.sort_by(|a, b| (b.subpath, b.knot).cmp(&(a.subpath, a.knot)));
        if delete.path == DRAFT_KEY {
            if let Some(mut draft) = self.pen.draft.clone() {
                for r in &anchors {
                    draft.remove_knot(r.knot);
                }
                let _ = self.pen.tool.replace(&draft);
            }
            return;
        }
        let mut paths = self.pen.paths.clone();
        let Some(path) = paths.iter_mut().find(|p| p.key == LAYER_KEY) else { return };
        for r in &anchors {
            if let Some(sub) = path.subpaths.get_mut(r.subpath) {
                sub.remove_knot(r.knot);
            }
        }
        for sub in &mut path.subpaths {
            if sub.knots.len() < 2 {
                sub.knots.clear();
            }
        }
        self.pen.selection = PathSelection::default();
        self.pen.paths = paths.clone();
        self.send_layer_edit(&paths, true);
    }

    /// Reads the target layer's subpaths again, unless an edit of them is on its way to the document.
    fn refresh_pen_paths(&mut self) {
        let target = self.tool_target("pen");
        if target.as_ref().map(|t| &t.0) != self.pen.target.as_ref().map(|t| &t.0) {
            self.pen.selection = PathSelection::default();
        }
        let waiting = self.pen.busy() || self.worker.pending() > 0;
        if waiting && target.as_ref().map(|t| &t.0) == self.pen.target.as_ref().map(|t| &t.0) {
            return;
        }
        self.pen.target = target.clone();
        self.pen.base.clear();
        self.pen.base_json.clear();
        if let Some((id, m)) = &target {
            let layer = &self.layers[self.layer_at(id).expect("the target is a layer")];
            let subs = layer.source.params.as_ref().and_then(|p| p.get("subpaths")).and_then(Value::as_array).cloned().unwrap_or_default();
            self.pen.base = subs.iter().map(|s| subpath_of(s, m)).collect();
            self.pen.base_json = subs;
        }
        // While a draft continues a subpath, the overlay leaves that subpath to the draft.
        let mut shown = self.pen.base.clone();
        if let Some(r) = &self.pen.resumed
            && let Some(s) = shown.get_mut(r.subpath)
        {
            *s = EditSubpath::default();
        }
        self.pen.paths = if target.is_some() { vec![EditPath::new(LAYER_KEY, shown).copies(false)] } else { Vec::new() };
        if self.worker.pending() == 0 {
            self.pen.landing = None;
            self.draw.landing = None;
        }
    }

    /// A finished freehand stroke: appended to the selected drawing layer (one undo step), or a new drawing layer.
    fn store_stroke(&mut self, stroke: Vec<[f64; 3]>) {
        let clamp = |p: [f64; 3]| [p[0].clamp(0.0, BED.0), p[1].clamp(0.0, BED.1), p[2].max(0.0)];
        match self.tool_target("drawing") {
            Some((id, m)) => {
                let inverse = m.inverse();
                let local: Vec<Value> = stroke
                    .iter()
                    .map(|p| {
                        let q = inverse * Point::new(p[0], p[1]);
                        json!(clamp([q.x, q.y, p[2]]))
                    })
                    .collect();
                let at = self.layer_at(&id).expect("the target is a layer");
                let mut params = self.layers[at].source.params.clone().unwrap_or_default();
                let mut strokes = params.get("strokes").and_then(Value::as_array).cloned().unwrap_or_default();
                strokes.push(Value::Array(local));
                params.insert("strokes".into(), Value::Array(strokes));
                self.call("POST", format!("/api/layers/{id}/regenerate"), json!({ "params": params }), "stroke added", Pick::Keep);
            }
            None => {
                let points: Vec<Value> = stroke.iter().map(|p| json!(clamp(*p))).collect();
                self.call("POST", "/api/layers/generate", json!({ "module": "drawing", "params": { "strokes": [points] } }), "drawing layer", Pick::Layer);
            }
        }
        self.draw.stored += 1;
        self.draw.landing = Some(stroke);
    }

    /// The pen's events of a pass: the draft the window holds, a continued line, a finished path stored.
    fn take_pen_events(&mut self, escaped: bool) {
        let mut back_to_select = false;
        for event in self.pen.tool.take_events() {
            match event {
                PenEvent::Edit(EditEvent::Update { value, .. }) => self.pen.draft = Some(value),
                PenEvent::Edit(EditEvent::Commit { after, .. }) => {
                    self.pen.draft = Some(after.clone());
                    // Escape during a press interrupts the draft, which the Craft pen keeps: here Escape cancels.
                    if !escaped {
                        self.store_draft(after);
                    }
                }
                PenEvent::Edit(EditEvent::Cancel { .. }) => {}
                PenEvent::Edit(_) => {}
                PenEvent::Finished(end) => {
                    self.pen.draft = None;
                    self.pen.resumed = None;
                    if std::mem::take(&mut self.pen.committed) && matches!(end, PenEnd::Submit | PenEnd::Closed) && !self.repeat {
                        back_to_select = true;
                    }
                }
                PenEvent::Resumed(path, knot) => {
                    if path != LAYER_KEY {
                        continue;
                    }
                    let Some((id, _)) = self.pen.target.clone() else { continue };
                    let Some(sub) = self.pen.base.get(knot.subpath).cloned() else { continue };
                    // The end pressed goes last: the draft carries on from it.
                    let draft = if knot.knot == 0 && sub.knots.len() > 1 { reversed(&sub) } else { sub };
                    self.pen.resumed = Some(Resumed { layer: id, subpath: knot.subpath, before: draft.clone() });
                    let kept = draft.knots.len();
                    let _ = self.pen.tool.draft(Some(PenDraft::Own(&draft))).kept(kept);
                    self.pen.draft = Some(draft);
                    self.status = "continuing the line".to_owned();
                }
                _ => {}
            }
        }
        if back_to_select {
            self.set_tool(Tool::Select);
        }
    }

    /// The overlay's report: edits of the layer's subpaths (live, one coalesced run per gesture), of the draft, the
    /// anchors it asks to delete or insert, and its selection.
    fn take_overlay(&mut self, out: craft::draw::ui::pen::BezierOutput, before: &[EditPath]) {
        if let Some(select) = out.select {
            self.pen.selection = select;
        }
        if let Some(delete) = out.delete.as_ref() {
            self.delete_anchors(delete);
        }
        if let Some((key, knot, t)) = out.insert {
            let mut paths = self.pen.paths.clone();
            if let Some(path) = paths.iter_mut().find(|p| p.key == key)
                && let Some(sub) = path.subpaths.get_mut(knot.subpath)
                && sub.insert_at(knot.knot, t).is_some()
            {
                if key == DRAFT_KEY {
                    let draft = sub.clone();
                    let _ = self.pen.tool.replace(&draft);
                } else {
                    self.pen.paths = paths.clone();
                    self.send_layer_edit(&paths, true);
                }
            }
        }
        for event in out.edit.events.iter() {
            let (value, ends) = match event {
                EditEvent::Begin { .. } => {
                    self.pen.overlay_live = true;
                    self.pen.token += 1;
                    self.pen.sent = false;
                    continue;
                }
                EditEvent::Update { value, .. } => (value.clone(), false),
                EditEvent::Commit { after, .. } | EditEvent::Set { after, .. } => (after.clone(), true),
                EditEvent::Cancel { .. } => {
                    self.pen.overlay_live = false;
                    self.pen.outbox = None;
                    if std::mem::take(&mut self.pen.sent) {
                        // The run's changes are one undo step: taking it back puts the layer as it was.
                        self.worker.change(Change::Undo);
                    }
                    self.pen.paths = before.to_vec();
                    continue;
                }
                _ => continue,
            };
            let single = matches!(event, EditEvent::Set { .. });
            if single {
                self.pen.token += 1;
            }
            // The draft's share of the edit goes back to the pen; the layer's to the document.
            if let Some(draft) = value.iter().find(|p| p.key == DRAFT_KEY).and_then(|p| p.subpaths.first()) {
                let _ = self.pen.tool.replace(draft);
            }
            let layer_changed = value.iter().find(|p| p.key == LAYER_KEY) != before.iter().find(|p| p.key == LAYER_KEY);
            self.pen.paths = value.iter().filter(|p| p.key == LAYER_KEY).cloned().collect();
            if layer_changed {
                self.send_layer_edit(&value, single);
            }
            if ends {
                self.pen.overlay_live = false;
            }
        }
    }
}

fn is_module(layer: &ProjectLayer, module: &str) -> bool {
    layer.source.kind == "generator" && layer.source.generator.as_deref() == Some(module)
}

// -- the passes -----------------------------------------------------------------------------------------------------

/// The Craft pen as the canvas runs it, with one change: Escape cancels the draft (the Craft pen ends it and keeps it,
/// as Enter does). Escape with no draft, or during a press, is noted for the pass, which then leaves the tool.
struct PenHost<'a> {
    tool: &'a mut PenTool,
    escaped: &'a mut bool,
}

impl CanvasTool for PenHost<'_> {
    fn each_pass(&mut self, cx: &mut ToolContext<'_>) {
        self.tool.each_pass(cx);
    }

    fn press(&mut self, pointer: &ToolPointer, cx: &mut ToolContext<'_>) -> ToolAction {
        self.tool.press(pointer, cx)
    }

    fn drag(&mut self, pointer: &ToolPointer, cx: &mut ToolContext<'_>) {
        self.tool.drag(pointer, cx);
    }

    fn release(&mut self, pointer: &ToolPointer, cx: &mut ToolContext<'_>) {
        self.tool.release(pointer, cx);
    }

    fn hover(&mut self, pointer: &ToolPointer, cx: &mut ToolContext<'_>) {
        self.tool.hover(pointer, cx);
    }

    /// Escape during a press: the Craft pen keeps the draft (its commit follows); the pass drops that commit.
    fn cancel(&mut self, reason: CancelReason, cx: &mut ToolContext<'_>) {
        if matches!(reason, CancelReason::Escape) {
            *self.escaped = true;
        }
        self.tool.cancel(reason, cx);
    }

    fn claims(&self) -> craft::ui::canvas::ToolClaims {
        self.tool.claims()
    }

    fn key(&mut self, key: &craft::ui::canvas::ToolKey, cx: &mut ToolContext<'_>) -> bool {
        if matches!(key, craft::ui::canvas::ToolKey::Cancel) {
            *self.escaped = true;
            let _ = self.tool.discard();
            return true;
        }
        self.tool.key(key, cx)
    }

    fn paint(&self, draw: &Draw<'_>, cx: &ToolContext<'_>) {
        self.tool.paint(draw, cx);
    }

    fn cursor(&self, cx: &ToolContext<'_>) -> Cursor {
        self.tool.cursor(cx)
    }

    fn takes(&self, button: PointerButton, mods: craft::keymap::Mods) -> bool {
        self.tool.takes(button, mods)
    }

    fn access(&self, cx: &ToolContext<'_>) -> Option<craft::ui::canvas::ToolAccess> {
        self.tool.access(cx)
    }

    fn command_form(&self) -> ToolPath {
        self.tool.command_form()
    }
}

/// The Pen's pass on the canvas: the selected pen layer's anchors under the overlay, then the draft tool.
pub fn pen_pass(ui: &mut Ui, rect: egui::Rect, scene: &mut Scene, pass: Option<&ToolPass>) {
    scene.refresh_pen_paths();
    let mods = craft::keymap::Mods::from_egui(&ui.input(|i| i.modifiers), craft::keymap::Platform::current());
    let drawing = scene.pen.draft.is_some();
    let mode = PathMode::resolve(PathTool::Pen, mods, drawing, true);
    // The overlay edits the draft too when it does not sense (⌘ while drawing): one more path, last.
    let mut paths = scene.pen.paths.clone();
    if drawing && !mode.draft_senses
        && let Some(draft) = &scene.pen.draft
    {
        paths.push(EditPath::new(DRAFT_KEY, vec![draft.clone()]).copies(false));
    }
    let before = paths.clone();
    let selection = scene.pen.selection.clone();
    let out = BezierOverlay::new("Pen layer", Bind::bound(&mut paths), &selection).tool(mode.bezier).handles(HandlesShown::Selected).show_at(ui, rect);
    if pass.is_some() {
        scene.take_overlay(out, &before);
    }
    let Some(pass) = pass else { return };
    let ends: Vec<(u64, KnotRef, Point)> = if drawing {
        Vec::new()
    } else {
        scene
            .pen
            .paths
            .iter()
            .flat_map(|p| p.subpaths.iter().enumerate().map(move |(si, s)| (p.key, si, s)))
            .filter(|(_, _, s)| !s.closed && !s.knots.is_empty())
            .flat_map(|(key, si, s)| {
                let last = s.knots.len() - 1;
                let mut out = vec![(key, KnotRef::new(si, last), s.knots[last].anchor)];
                if last > 0 {
                    out.push((key, KnotRef::new(si, 0), s.knots[0].anchor));
                }
                out
            })
            .collect()
    };
    let draft = scene.pen.draft.clone();
    let tool = &mut scene.pen.tool;
    let _ = tool.draft(draft.as_ref().map(PenDraft::Own)).ends(&ends).sensing(mode.draft_senses).auto_add_delete(true);
    let mut momentary = std::mem::replace(&mut scene.momentary, craft::ui::canvas::Momentary::new(craft::ui::canvas::NavigationOptions::default()));
    // Escape cancels the path being drawn and leaves the tool in one press, as the web pen.
    let mut escaped = false;
    let mut host = PenHost { tool: &mut scene.pen.tool, escaped: &mut escaped };
    let reported = ToolHost::new().momentary(&mut momentary).run(ui, pass, &mut host).view;
    scene.momentary = momentary;
    if let Some(view) = reported {
        scene.view = view;
    }
    scene.take_pen_events(escaped);
    if escaped && scene.pen.draft.is_none() {
        scene.set_tool(Tool::Select);
    }
    if let Some(landing) = scene.pen.landing.clone() {
        paint_landing(ui, scene, &landing.bez_path_points());
    }
}

/// Draw's pass on the canvas: the freehand tool, and the stroke it finished stored.
pub fn draw_pass(ui: &mut Ui, scene: &mut Scene, pass: Option<&ToolPass>) {
    scene.refresh_pen_paths();
    let Some(pass) = pass else { return };
    let mut momentary = std::mem::replace(&mut scene.momentary, craft::ui::canvas::Momentary::new(craft::ui::canvas::NavigationOptions::default()));
    let reported = ToolHost::new().momentary(&mut momentary).run(ui, pass, &mut scene.draw).view;
    scene.momentary = momentary;
    if let Some(view) = reported {
        scene.view = view;
    }
    if let Some(stroke) = scene.draw.done.take() {
        scene.store_stroke(stroke);
    }
    if std::mem::take(&mut scene.draw.escaped) {
        scene.set_tool(Tool::Select);
    }
    if let Some(landing) = scene.draw.landing.clone() {
        let points: Vec<Point> = landing.iter().map(|p| Point::new(p[0], p[1])).collect();
        paint_landing(ui, scene, &points);
    }
}

/// A stored path or stroke drawn thin until the document's drawing has it, so nothing blinks out in between.
fn paint_landing(ui: &Ui, scene: &Scene, points: &[Point]) {
    let Some(view) = scene.edit.shown else { return };
    if points.len() < 2 {
        return;
    }
    let screen: Vec<Pos2> = points.iter().map(|p| view.to_screen(*p)).collect();
    ui.painter().add(egui::Shape::line(screen, egui::Stroke::new(1.0, egui::Color32::from_rgb(0x26, 0x24, 0x1f))));
}

trait Flatten {
    fn bez_path_points(&self) -> Vec<Point>;
}

impl Flatten for EditSubpath {
    /// The subpath as a polyline (0.05 mm), for the landing line.
    fn bez_path_points(&self) -> Vec<Point> {
        let mut out = Vec::new();
        craft_behavior::kurbo::flatten(self.bez_path(), 0.05, |el| match el {
            craft_behavior::kurbo::PathEl::MoveTo(p) | craft_behavior::kurbo::PathEl::LineTo(p) => out.push(p),
            craft_behavior::kurbo::PathEl::ClosePath => {
                if let Some(first) = out.first().copied() {
                    out.push(first);
                }
            }
            _ => {}
        });
        out
    }
}

// -- the freehand tool ----------------------------------------------------------------------------------------------

impl CanvasTool for Freehand {
    fn press(&mut self, pointer: &ToolPointer, cx: &mut ToolContext<'_>) -> ToolAction {
        let Some(space) = cx.space() else { return ToolAction::Ignored };
        let p = space.view.to_doc(pointer.pos);
        self.stroke = vec![[p.x, p.y, 0.0]];
        self.start = pointer.time;
        self.pressing = true;
        ToolAction::Claimed
    }

    fn drag(&mut self, pointer: &ToolPointer, cx: &mut ToolContext<'_>) {
        let Some(space) = cx.space() else { return };
        let p = space.view.to_doc(pointer.pos);
        let t = (pointer.time - self.start).max(0.0);
        // A pass that repeats the last position adds nothing.
        if self.stroke.last().is_some_and(|q| (q[0] - p.x).abs() < 1e-9 && (q[1] - p.y).abs() < 1e-9) {
            return;
        }
        self.stroke.push([p.x, p.y, t]);
    }

    fn release(&mut self, pointer: &ToolPointer, cx: &mut ToolContext<'_>) {
        self.drag(pointer, cx);
        self.pressing = false;
        let stroke = std::mem::take(&mut self.stroke);
        // A click with no drag leaves no stroke (`drawing.py` keeps a lone point, which draws nothing).
        if stroke.len() >= 2 {
            self.done = Some(stroke);
        }
    }

    fn cancel(&mut self, _: CancelReason, _: &mut ToolContext<'_>) {
        self.stroke.clear();
        self.pressing = false;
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
        if self.stroke.len() < 2 {
            return;
        }
        let look = PenStyle::of(style, &PathOptionsSettings::default());
        let points: Vec<Pos2> = self.stroke.iter().map(|p| space.view.to_screen(Point::new(p[0], p[1]))).collect();
        draw.stroke(&PaintShape::Path(points), StrokeWidth::Medium, look.line);
    }

    fn cursor(&self, _: &ToolContext<'_>) -> Cursor {
        Cursor::System(CursorIcon::Crosshair)
    }

    fn command_form(&self) -> ToolPath {
        ToolPath::Freehand("drag on the paper to draw a stroke into the selected drawing layer, or a new one")
    }
}
