//! Second Reading as an instrument (`docs/plans/second-reading.md`, the web's `static/js/second_reading_bench.js`):
//! a small score editor over the `second_reading` source, whose recipe holds `events` at turns. Every change that can
//! affect the drawing is an event, and the selected branch's exact recipe is what the bench draws and Keep keeps.
//!
//! - **Continue** plays one more turn; control changes made since (the column's staged controls) are recorded as a
//!   `controls` event at that turn. **Your turn** arms the paper: a stroke drawn on it is a `stroke` event at the next
//!   turn (with the pen smoothing). **Try another** forks a branch whose next turn starts a new random stream (a
//!   `branch` event). Changing the past (a stroke, a control change, at a turn before the furthest one played) forks
//!   a branch too, so no branch's future is rewritten.
//! - The turn scrub inspects any turn already played; the branch select switches branches; Undo and Redo walk the
//!   bench's own history of these edits (memory only, as on the web); **New drawing** starts over with a boundary,
//!   frame and seed of its own.
//! - Turns, stroke points and events keep the source's bounds: 64 turns, 128 events, 20,000 captured points.
//!
//! The bench shell draws each recipe (through the door) and keeps the strip of tries: Continue and a stroke edit the
//! current try in place, Try another, a branch switch, Undo and Redo jump (a new try, or the one already holding that
//! recipe). A try picked in the strip is taken back into the branch it belongs to.

use super::instrument::{Asked, At, Instrument};
use craft::ui::buttons::Button;
use craft::ui::contract::{Bind, Props as _, Show as _, ShowContainer as _};
use craft::ui::display::{Shade, Text};
use craft::ui::form::SliderFieldLayout;
use craft::ui::patterns::form_dialogs::{DialogFields, FieldValue, Param, ParamKind, ParamRows};
use craft::ui::runtime::env::Label;
use craft::ui::sections::Section;
use craft::ui::value_drag::SliderScale;
use egui::{Color32, Pos2, Rect, Stroke, Ui, vec2};
use serde_json::{Map, Value, json};
use std::time::{Duration, Instant};

const MAX_TURN: i64 = 64;
const MAX_EVENTS: usize = 128;
const MAX_POINTS: usize = 20_000;
const MAX_SEED: u64 = 2_147_483_647;
const READINGS: [&str; 5] = ["responsive", "first", "shapes", "relations", "encounters"];
/// The staged controls, as the source names them (`reading` first).
const CONTROLS: [(&str, &str); 6] = [
    ("persistence", "Persistence"),
    ("reach", "Reach"),
    ("recurrence", "Recurrence"),
    ("attention", "Attention"),
    ("departure", "Departure"),
    ("scale", "Scale"),
];
/// How long Play rests on a turn once it has landed (the web bench's 360 ms).
const PLAY_REST: Duration = Duration::from_millis(360);

#[derive(Clone, PartialEq)]
struct Branch {
    id: u32,
    label: String,
    /// The recipe's params, `turns` and `events` included.
    params: Map<String, Value>,
    turn: i64,
    furthest: i64,
    /// The controls as they will be recorded at the next turn (`reading` and the six dials).
    staged: Map<String, Value>,
    smoothing: f64,
}

#[derive(Clone, PartialEq)]
struct Snap {
    branches: Vec<Branch>,
    active: usize,
}

fn order(kind: &str) -> u8 {
    match kind {
        "controls" => 0,
        "branch" => 1,
        "stroke" => 2,
        _ => 9,
    }
}

fn events(params: &Map<String, Value>) -> Vec<Value> {
    let mut e = params.get("events").and_then(Value::as_array).cloned().unwrap_or_default();
    e.sort_by(|a, b| {
        let t = |v: &Value| v.get("turn").and_then(Value::as_i64).unwrap_or(0);
        let k = |v: &Value| order(v.get("kind").and_then(Value::as_str).unwrap_or(""));
        t(a).cmp(&t(b)).then(k(a).cmp(&k(b)))
    });
    e
}

fn kind(e: &Value) -> &str {
    e.get("kind").and_then(Value::as_str).unwrap_or("")
}

fn turn_of(e: &Value) -> i64 {
    e.get("turn").and_then(Value::as_i64).unwrap_or(0)
}

impl Branch {
    fn fresh(params: &Map<String, Value>, id: u32, label: &str) -> Branch {
        let mut p = params.clone();
        let ev = events(&p);
        p.insert("events".into(), Value::Array(ev));
        let turn = p.get("turns").and_then(Value::as_f64).unwrap_or(12.0).round().clamp(0.0, MAX_TURN as f64) as i64;
        p.insert("turns".into(), json!(turn));
        let mut b = Branch { id, label: label.to_owned(), params: p, turn, furthest: turn, staged: Map::new(), smoothing: 0.6 };
        b.staged = b.effective();
        b.smoothing = b.last_smoothing();
        b
    }

    fn recipe(&self) -> Value {
        let mut p = self.params.clone();
        p.insert("turns".into(), json!(self.turn));
        p.insert("events".into(), Value::Array(events(&self.params)));
        Value::Object(p)
    }

    /// The controls in force at the turn shown: the params, then every controls event up to it.
    fn effective(&self) -> Map<String, Value> {
        let mut base = Map::new();
        base.insert("reading".into(), self.params.get("reading").cloned().unwrap_or(json!("responsive")));
        for (k, _) in CONTROLS {
            base.insert(k.into(), json!(self.params.get(k).and_then(Value::as_f64).unwrap_or(0.5)));
        }
        for e in events(&self.params) {
            if turn_of(&e) > self.turn || kind(&e) != "controls" {
                continue;
            }
            for k in std::iter::once("reading").chain(CONTROLS.iter().map(|(k, _)| *k)) {
                if let Some(v) = e.get(k).filter(|v| !v.is_null()) {
                    base.insert(k.into(), v.clone());
                }
            }
        }
        base
    }

    fn controls_changed(&self) -> bool {
        let now = self.effective();
        std::iter::once("reading").chain(CONTROLS.iter().map(|(k, _)| *k)).any(|k| self.staged.get(k) != now.get(k))
    }

    fn last_smoothing(&self) -> f64 {
        events(&self.params).iter().rev().find(|e| kind(e) == "stroke" && turn_of(e) <= self.turn).and_then(|e| e.get("smoothing")).and_then(Value::as_f64).unwrap_or(0.6).clamp(0.0, 1.0)
    }

    /// Turns played beyond the one shown, or events after it: an edit here would rewrite that future.
    fn has_future(&self) -> bool {
        self.turn < self.furthest || events(&self.params).iter().any(|e| turn_of(e) > self.turn)
    }

    fn next_turn(&self) -> i64 {
        (self.turn + 1).min(MAX_TURN)
    }

    fn points(&self) -> usize {
        events(&self.params).iter().filter(|e| kind(e) == "stroke" && turn_of(e) <= self.turn).map(|e| e.get("points").and_then(Value::as_array).map_or(0, Vec::len)).sum()
    }

    /// Whether events of `kinds` fit at `turn` (128 at most, the future dropped when it would be forked away).
    fn can_record(&self, kinds: &[&str], turn: i64) -> bool {
        let all = events(&self.params);
        let kept: Vec<&Value> = if self.has_future() && !kinds.is_empty() { all.iter().filter(|e| turn_of(e) <= self.turn).collect() } else { all.iter().collect() };
        let needed = kinds.iter().filter(|k| !kept.iter().any(|e| turn_of(e) == turn && kind(e) == **k)).count();
        kept.len() + needed <= MAX_EVENTS
    }

    /// One event at its turn, replacing one of the same kind there.
    fn put_event(&mut self, event: Value) -> bool {
        let mut all = events(&self.params);
        match all.iter().position(|e| turn_of(e) == turn_of(&event) && kind(e) == kind(&event)) {
            Some(at) => all[at] = event,
            None => {
                if all.len() >= MAX_EVENTS {
                    return false;
                }
                all.push(event);
            }
        }
        self.params.insert("events".into(), Value::Array(all));
        self.params.insert("events".into(), Value::Array(events(&self.params)));
        true
    }

    /// The staged controls as a controls event at `turn`, when they differ from those in force.
    fn commit_staged(&mut self, turn: i64) -> bool {
        if !self.controls_changed() {
            return true;
        }
        let mut e = Map::new();
        e.insert("kind".into(), json!("controls"));
        e.insert("turn".into(), json!(turn));
        for (k, v) in self.staged.clone() {
            e.insert(k, v);
        }
        self.put_event(Value::Object(e))
    }

    fn go_to(&mut self, turn: i64) {
        self.turn = turn;
        self.furthest = self.furthest.max(turn);
        self.params.insert("turns".into(), json!(turn));
    }
}

pub struct SecondReading {
    branches: Vec<Branch>,
    active: usize,
    serial: u32,
    undo: Vec<Snap>,
    redo: Vec<Snap>,
    /// Your turn: armed, and the stroke being drawn (drawing frame millimetres).
    armed: bool,
    stroke: Vec<[f64; 2]>,
    playing: bool,
    landed_at: Option<Instant>,
    fields: DialogFields,
    new_fields: DialogFields,
    new_open: bool,
    dice: u64,
    error: Option<String>,
    /// What this instrument last asked the bench to draw (a different recipe there came from the strip).
    told: Value,
    /// The paper on screen, last pass (`ui.inspect`: where a script draws its stroke).
    paper: Option<Rect>,
}

fn clamp01(v: f64) -> f64 {
    v.clamp(0.0, 1.0)
}

impl SecondReading {
    pub fn new(recipe: &Value, _reopened: bool) -> SecondReading {
        let params = recipe.as_object().cloned().unwrap_or_default();
        let first = Branch::fresh(&params, 1, "Reading 1");
        let mut new_fields = DialogFields::new();
        new_fields.set("boundary", FieldValue::Text(params.get("boundary").and_then(Value::as_str).unwrap_or("clip").to_owned()));
        new_fields.set("width", FieldValue::Number(params.get("width").and_then(Value::as_f64).unwrap_or(280.0)));
        new_fields.set("height", FieldValue::Number(params.get("height").and_then(Value::as_f64).unwrap_or(198.0)));
        new_fields.set("seed", FieldValue::Int(params.get("seed").and_then(Value::as_i64).unwrap_or(0)));
        SecondReading {
            told: first.recipe(),
            branches: vec![first],
            active: 0,
            serial: 1,
            undo: Vec::new(),
            redo: Vec::new(),
            armed: false,
            stroke: Vec::new(),
            playing: false,
            landed_at: None,
            fields: DialogFields::new(),
            new_fields,
            new_open: false,
            dice: std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(11, |d| d.as_nanos() as u64) | 1,
            error: None,
            paper: None,
        }
    }

    fn b(&self) -> &Branch {
        &self.branches[self.active]
    }

    fn bm(&mut self) -> &mut Branch {
        &mut self.branches[self.active]
    }

    fn snapshot(&self) -> Snap {
        Snap { branches: self.branches.clone(), active: self.active }
    }

    fn remember(&mut self) {
        self.undo.push(self.snapshot());
        if self.undo.len() > 80 {
            self.undo.remove(0);
        }
        self.redo.clear();
    }

    fn seed(&mut self) -> u64 {
        crate::form::random_below(&mut self.dice, MAX_SEED + 1)
    }

    /// A new branch from the active one's past up to the turn shown; it becomes the active one.
    fn fork(&mut self, label: &str) {
        let source = self.b().clone();
        let mut params = match source.recipe() {
            Value::Object(o) => o,
            _ => Map::new(),
        };
        let kept: Vec<Value> = events(&params).into_iter().filter(|e| turn_of(e) <= source.turn).collect();
        params.insert("events".into(), Value::Array(kept));
        self.serial += 1;
        let mut next = Branch::fresh(&params, self.serial, label);
        next.staged = source.staged.clone();
        next.smoothing = source.smoothing;
        self.branches.push(next);
        self.active = self.branches.len() - 1;
    }

    /// Asks the bench for the active branch's recipe: in place, or as a jump.
    fn tell(&mut self, jump: bool) -> Asked {
        let r = self.b().recipe();
        self.told = r.clone();
        if jump { Asked::Jump(r) } else { Asked::Edited(r) }
    }

    /// Continue: one more turn, the staged controls recorded at it.
    fn advance(&mut self) -> Asked {
        let b = self.b();
        if b.turn >= MAX_TURN {
            return Asked::Nothing;
        }
        let turn = b.next_turn();
        if b.controls_changed() && !b.can_record(&["controls"], turn) {
            self.error = Some("this working recipe already has 128 events; keep it and start another".into());
            self.playing = false;
            return Asked::Nothing;
        }
        self.remember();
        let forked = self.b().controls_changed() && self.b().has_future();
        if forked {
            self.fork("Revised controls");
        }
        let b = self.bm();
        b.commit_staged(turn);
        b.go_to(turn);
        self.tell(forked)
    }

    /// Try another: a branch whose next turn draws from a new random stream.
    fn try_another(&mut self) -> Asked {
        let b = self.b();
        if b.turn >= MAX_TURN {
            return Asked::Nothing;
        }
        let turn = b.next_turn();
        let mut kinds = vec!["branch"];
        if b.controls_changed() {
            kinds.insert(0, "controls");
        }
        if !b.can_record(&kinds, turn) {
            self.error = Some("this working recipe already has 128 events; keep it and start another".into());
            return Asked::Nothing;
        }
        let prior = events(&b.params).iter().rev().find(|e| kind(e) == "branch" && turn_of(e) <= b.turn).and_then(|e| e.get("seed")).and_then(Value::as_u64).unwrap_or(0);
        self.remember();
        self.playing = false;
        self.armed = false;
        self.stroke.clear();
        let n = self.branches.len() + 1;
        self.fork(&format!("Alternative {n}"));
        let mut seed = self.seed();
        if seed == prior {
            seed = (seed + 1) % (MAX_SEED + 1);
        }
        let b = self.bm();
        b.commit_staged(turn);
        b.put_event(json!({"kind": "branch", "turn": turn, "seed": seed}));
        b.turn = turn;
        b.furthest = turn;
        b.params.insert("turns".into(), json!(turn));
        self.tell(true)
    }

    /// A stroke drawn on the paper: a stroke event at the next turn.
    fn commit_stroke(&mut self, points: Vec<[f64; 2]>) -> Asked {
        if points.len() < 2 || !points.windows(2).any(|w| w[0] != w[1]) {
            return Asked::Nothing;
        }
        let b = self.b();
        if b.turn >= MAX_TURN {
            return Asked::Nothing;
        }
        let turn = b.next_turn();
        let mut kinds = vec!["stroke"];
        if b.controls_changed() {
            kinds.insert(0, "controls");
        }
        if !b.can_record(&kinds, turn) {
            self.error = Some("this working recipe already has 128 events; keep it and start another".into());
            return Asked::Nothing;
        }
        self.remember();
        let forked = self.b().has_future();
        if forked {
            self.fork("Human revision");
        }
        let b = self.bm();
        b.commit_staged(turn);
        let smoothing = b.smoothing;
        let pts: Vec<Value> = points.iter().map(|p| json!([p[0], p[1]])).collect();
        b.put_event(json!({"kind": "stroke", "turn": turn, "points": pts, "smoothing": smoothing}));
        b.go_to(turn);
        self.tell(forked)
    }

    fn restore(&mut self, snap: Snap) -> Asked {
        self.branches = snap.branches;
        self.active = snap.active.min(self.branches.len() - 1);
        self.playing = false;
        self.armed = false;
        self.stroke.clear();
        self.tell(true)
    }

    /// New drawing: one fresh branch with the column's boundary, frame and seed, no events.
    fn new_drawing(&mut self) -> Asked {
        self.remember();
        let mut p = self.b().params.clone();
        if let Some(FieldValue::Text(b)) = self.new_fields.get("boundary").cloned() {
            p.insert("boundary".into(), json!(b));
        }
        for (k, lo, hi) in [("width", 40.0, 300.0), ("height", 40.0, 218.0)] {
            if let Some(v) = num(self.new_fields.get(k)) {
                p.insert(k.into(), json!(v.round().clamp(lo, hi) as i64));
            }
        }
        if let Some(v) = num(self.new_fields.get("seed")) {
            p.insert("seed".into(), json!(v.round().clamp(0.0, MAX_SEED as f64) as i64));
        }
        p.insert("events".into(), json!([]));
        p.insert("turns".into(), json!(12));
        self.serial += 1;
        self.branches = vec![Branch::fresh(&p, self.serial, "New drawing")];
        self.active = 0;
        self.tell(true)
    }

    /// A recipe the bench shows that this instrument did not ask for (a try picked in the strip): back into its branch.
    fn adopt(&mut self, recipe: &Value) {
        if *recipe == self.told {
            return;
        }
        self.told = recipe.clone();
        if let Some(at) = self.branches.iter().position(|b| b.recipe() == *recipe) {
            self.active = at;
            return;
        }
        if let Some(o) = recipe.as_object() {
            let b = self.bm();
            let furthest = b.furthest;
            let (id, label, smoothing) = (b.id, b.label.clone(), b.smoothing);
            let mut fresh = Branch::fresh(o, id, &label);
            fresh.furthest = fresh.furthest.max(furthest.min(fresh.turn));
            fresh.smoothing = smoothing;
            *b = fresh;
        }
    }

    /// The drawing frame's millimetres of a point on the paper (the bed fitted on screen), and back.
    fn frame(&self, at: &At) -> (f64, f64, f64) {
        let w = at.recipe.get("width").and_then(Value::as_f64);
        let h = at.recipe.get("height").and_then(Value::as_f64);
        super::engine::placement("second_reading", at.recipe, w, h)
    }

    fn bounds(&self) -> ([f64; 2], [f64; 2]) {
        let p = &self.b().params;
        let (w, h) = (p.get("width").and_then(Value::as_f64).unwrap_or(280.0), p.get("height").and_then(Value::as_f64).unwrap_or(198.0));
        if p.get("boundary").and_then(Value::as_str) == Some("fit") { ([-w * 0.5, -h * 0.5], [w * 1.5, h * 1.5]) } else { ([0.0, 0.0], [w, h]) }
    }

    fn controls_note(&self) -> String {
        let b = self.b();
        if b.controls_changed() { format!("control change queued for turn {}", b.next_turn()) } else { format!("controls at turn {}", b.turn) }
    }
}

fn num(v: Option<&FieldValue>) -> Option<f64> {
    match v? {
        FieldValue::Int(i) => Some(*i as f64),
        FieldValue::Number(n) => Some(*n),
        _ => None,
    }
}

/// The web's live smoothing of a stroke being drawn: shallow corners eased toward their neighbours' midpoint.
fn smooth_live(points: &[[f64; 2]], amount: f64) -> Vec<[f64; 2]> {
    if points.len() < 3 || amount <= 0.0 {
        return points.to_vec();
    }
    (0..points.len())
        .map(|i| {
            if i == 0 || i == points.len() - 1 {
                return points[i];
            }
            let (a, p, c) = (points[i - 1], points[i], points[i + 1]);
            let (ax, ay, bx, by) = (p[0] - a[0], p[1] - a[1], c[0] - p[0], c[1] - p[1]);
            let lengths = ax.hypot(ay) * bx.hypot(by);
            if lengths == 0.0 || (ax * bx + ay * by) / lengths < 0.5 {
                return p;
            }
            let mid = [(a[0] + c[0]) / 2.0, (a[1] + c[1]) / 2.0];
            [p[0] + (mid[0] - p[0]) * amount, p[1] + (mid[1] - p[1]) * amount]
        })
        .collect()
}

impl Instrument for SecondReading {
    fn column(&mut self, ui: &mut Ui, at: &At) -> Asked {
        let mut asked = Asked::Nothing;
        let busy = at.waiting;
        let b = self.b().clone();
        let at_end = b.turn >= MAX_TURN;
        let next = b.next_turn();
        let mut kinds_c: Vec<&str> = Vec::new();
        if b.controls_changed() {
            kinds_c.push("controls");
        }
        Text::new(format!("{} · turn {} of {MAX_TURN}", b.label, b.turn)).shade(Shade::Muted).show(ui);
        ui.horizontal(|ui| {
            if Button::new("Continue").id_salt("sr-continue").enabled(!at_end && !busy && b.can_record(&kinds_c, next)).show(ui).clicked() {
                self.armed = false;
                self.stroke.clear();
                asked = self.advance();
            }
            let mut ks = kinds_c.clone();
            ks.push("stroke");
            let your = if self.armed { "Draw on the paper" } else { "Your turn" };
            if Button::new(your).id_salt("sr-your-turn").enabled(!at_end && !busy && b.can_record(&ks, next) && b.points() < MAX_POINTS - 1).show(ui).clicked() {
                self.playing = false;
                self.armed = !self.armed;
                self.stroke.clear();
            }
            let mut kb = kinds_c.clone();
            kb.push("branch");
            if Button::new("Try another").id_salt("sr-try-another").enabled(!at_end && !busy && b.can_record(&kb, next)).show(ui).clicked() {
                asked = self.try_another();
            }
        });
        ui.horizontal(|ui| {
            if Button::new("Undo").id_salt("sr-undo").enabled(!self.undo.is_empty()).show(ui).clicked() {
                let snap = self.undo.pop().expect("an undo step");
                self.redo.push(self.snapshot());
                asked = self.restore(snap);
            }
            if Button::new("Redo").id_salt("sr-redo").enabled(!self.redo.is_empty()).show(ui).clicked() {
                let snap = self.redo.pop().expect("a redo step");
                self.undo.push(self.snapshot());
                asked = self.restore(snap);
            }
        });
        if self.branches.len() > 1 {
            let opts: Vec<(String, Label)> = self.branches.iter().enumerate().map(|(i, x)| (x.id.to_string(), Label::from(format!("{}. {} · turn {}", i + 1, x.label, x.turn)))).collect();
            let rows = [Param::new("branch", Label::from("Branch"), ParamKind::choice(opts, None))];
            let mut f = DialogFields::new();
            f.set("branch", FieldValue::Text(b.id.to_string()));
            if ParamRows::new(Label::from("Second Reading branch"), &rows, Bind::bound(&mut f)).show(ui).changed
                && let Some(FieldValue::Text(id)) = f.get("branch").cloned()
                && let Some(i) = self.branches.iter().position(|x| x.id.to_string() == id)
            {
                self.playing = false;
                self.armed = false;
                self.active = i;
                asked = self.tell(true);
            }
        }
        if let Some(e) = &self.error {
            Text::new(e.clone()).shade(Shade::Muted).show(ui);
        }
        ui.add_space(8.0);
        // The staged controls: recorded at the next turn (Continue, a stroke, Try another).
        Text::new(self.controls_note()).shade(Shade::Faint).show(ui);
        let staged = b.staged.clone();
        let mut rows = Vec::new();
        let readings: Vec<(String, Label)> = READINGS.iter().map(|r| ((*r).to_owned(), Label::from(*r))).collect();
        rows.push(Param::new("reading", Label::from("Reading"), ParamKind::choice(readings, None)));
        self.fields.set("reading", FieldValue::Text(staged.get("reading").and_then(Value::as_str).unwrap_or("responsive").to_owned()));
        for (k, label) in CONTROLS {
            let v = staged.get(k).and_then(Value::as_f64).unwrap_or(0.5);
            rows.push(Param::new(k, Label::from(label), ParamKind::range(0.0, 1.0, v, SliderScale::Linear)).decimals(2));
            self.fields.set(k, FieldValue::Number(v));
        }
        rows.push(Param::new("smoothing", Label::from("Pen smoothing"), ParamKind::range(0.0, 1.0, b.smoothing, SliderScale::Linear)).decimals(2));
        self.fields.set("smoothing", FieldValue::Number(b.smoothing));
        if ParamRows::new(Label::from("Second Reading controls"), &rows, Bind::bound(&mut self.fields)).sliders(SliderFieldLayout::Stacked).show(ui).changed {
            let mut next = staged.clone();
            if let Some(FieldValue::Text(r)) = self.fields.get("reading").cloned() {
                next.insert("reading".into(), json!(r));
            }
            for (k, _) in CONTROLS {
                if let Some(v) = num(self.fields.get(k)) {
                    next.insert(k.into(), json!((clamp01(v) * 1000.0).round() / 1000.0));
                }
            }
            let smoothing = num(self.fields.get("smoothing")).map(clamp01).unwrap_or(b.smoothing);
            if next != staged {
                self.remember();
            }
            let bm = self.bm();
            bm.staged = next;
            bm.smoothing = smoothing;
        }
        if self.b().controls_changed() && Button::new("Discard pending").id_salt("sr-discard").show(ui).clicked() {
            self.remember();
            let bm = self.bm();
            bm.staged = bm.effective();
        }
        ui.add_space(8.0);
        let boundaries = vec![("clip".to_owned(), Label::from("Clip")), ("contain".to_owned(), Label::from("Turn inside")), ("fit".to_owned(), Label::from("Overshoot + fit element"))];
        let new_rows = [
            Param::new("boundary", Label::from("Boundary"), ParamKind::choice(boundaries, None)),
            Param::new("width", Label::from("Width (mm)"), ParamKind::range(40.0, 300.0, 280.0, SliderScale::Linear)).decimals(0),
            Param::new("height", Label::from("Height (mm)"), ParamKind::range(40.0, 218.0, 198.0, SliderScale::Linear)).decimals(0),
            Param::new("seed", Label::from("Seed"), ParamKind::int(Some(0), Some(MAX_SEED as i64), 0)),
        ];
        let mut start = false;
        let mut dice = false;
        let active_boundary = b.params.get("boundary").and_then(Value::as_str).unwrap_or("clip").to_owned();
        let Self { new_open, new_fields, .. } = self;
        let _ = Section::new(Label::from("New drawing")).id_salt("sr-new").open(Bind::bound(new_open)).show(ui, |ui, _| {
            Text::new(format!("Starts over with no events; the active drawing's boundary is {active_boundary}.")).shade(Shade::Faint).show(ui);
            let _ = ParamRows::new(Label::from("Second Reading new drawing"), &new_rows, Bind::bound(&mut *new_fields)).sliders(SliderFieldLayout::Stacked).show(ui);
            ui.horizontal(|ui| {
                if Button::new("Random seed").id_salt("sr-new-seed").show(ui).clicked() {
                    dice = true;
                }
                if Button::new("Start new drawing").id_salt("sr-new-start").enabled(!busy).show(ui).clicked() {
                    start = true;
                }
            });
        });
        if dice {
            let s = self.seed();
            self.new_fields.set("seed", FieldValue::Int(s as i64));
        }
        if start {
            asked = self.new_drawing();
        }
        asked
    }

    fn stage(&mut self, ui: &mut Ui, paper: Rect, at: &At) -> Asked {
        self.paper = Some(paper);
        if !self.armed {
            return Asked::Nothing;
        }
        let (s, dx, dy) = self.frame(at);
        let k = paper.width() as f64 / super::engine::BED.0;
        let to_frame = |p: Pos2| [((p.x - paper.min.x) as f64 / k - dx) / s, ((p.y - paper.min.y) as f64 / k - dy) / s];
        let to_screen = |q: [f64; 2]| paper.min + vec2(((dx + s * q[0]) * k) as f32, ((dy + s * q[1]) * k) as f32);
        let (lo, hi) = self.bounds();
        let clampq = |q: [f64; 2]| [((q[0].clamp(lo[0], hi[0])) * 100.0).round() / 100.0, ((q[1].clamp(lo[1], hi[1])) * 100.0).round() / 100.0];
        let resp = ui.interact(paper, ui.make_persistent_id("sr-stroke"), egui::Sense::drag());
        let painter = ui.painter_at(paper);
        painter.rect_stroke(paper.shrink(1.0), 0.0, Stroke::new(2.0, ui.visuals().selection.bg_fill), egui::StrokeKind::Inside);
        let mut asked = Asked::Nothing;
        if resp.drag_started()
            && let Some(p) = resp.interact_pointer_pos()
        {
            self.stroke = vec![clampq(to_frame(p))];
        }
        if resp.dragged()
            && let Some(p) = resp.interact_pointer_pos()
        {
            let q = clampq(to_frame(p));
            let far = self.stroke.last().is_none_or(|l| (q[0] - l[0]).hypot(q[1] - l[1]) >= 0.2);
            if far {
                let room = MAX_POINTS.saturating_sub(self.b().points());
                if self.stroke.len() >= room {
                    self.stroke.clear();
                    self.armed = false;
                    self.error = Some("this stroke would exceed 20,000 captured points; it was not added".into());
                } else {
                    self.stroke.push(q);
                }
            }
        }
        if resp.drag_stopped() {
            let points = std::mem::take(&mut self.stroke);
            self.armed = false;
            asked = self.commit_stroke(points);
        }
        if self.stroke.len() > 1 {
            let live: Vec<Pos2> = smooth_live(&self.stroke, self.b().smoothing).into_iter().map(to_screen).collect();
            painter.add(egui::Shape::line(live, Stroke::new(1.6, Color32::from_rgb(0x20, 0x5E, 0xA6))));
        }
        let hint = egui::FontId::proportional(12.0);
        painter.text(paper.left_top() + vec2(10.0, 8.0), egui::Align2::LEFT_TOP, format!("Your turn: draw a stroke for turn {} · Escape cancels", self.b().next_turn()), hint, Color32::from_rgb(0x20, 0x5E, 0xA6));
        asked
    }

    fn band_height(&self) -> f32 {
        40.0
    }

    fn band(&mut self, ui: &mut Ui, rect: Rect, at: &At) -> Asked {
        let b = self.b().clone();
        let mut asked = Asked::Nothing;
        let mut child = ui.new_child(egui::UiBuilder::new().max_rect(rect));
        child.horizontal(|ui| {
            if Button::new(if self.playing { "Pause" } else { "Play" }).id_salt("sr-play").enabled(self.playing || (b.turn < MAX_TURN && !at.waiting)).show(ui).clicked() {
                self.playing = !self.playing;
                self.armed = false;
                self.stroke.clear();
            }
            let hi = b.furthest.max(1) as f64;
            let rows = [Param::new("turn", Label::from("turn"), ParamKind::range(0.0, hi, b.turn as f64, SliderScale::Linear)).decimals(0)];
            let mut f = DialogFields::new();
            f.set("turn", FieldValue::Number(b.turn as f64));
            if ParamRows::new(Label::from("Second Reading turns"), &rows, Bind::bound(&mut f)).show(ui).changed
                && let Some(v) = num(f.get("turn"))
            {
                let t = v.round().clamp(0.0, hi) as i64;
                if t != b.turn {
                    self.playing = false;
                    self.armed = false;
                    let bm = self.bm();
                    bm.go_to(t);
                    bm.staged = bm.effective();
                    asked = self.tell(false);
                }
            }
        });
        asked
    }

    fn tick(&mut self, ctx: &egui::Context, at: &At) -> Asked {
        self.adopt(at.recipe);
        if !self.playing {
            self.landed_at = None;
            return Asked::Nothing;
        }
        if self.b().turn >= MAX_TURN {
            self.playing = false;
            return Asked::Nothing;
        }
        if !at.landed {
            self.landed_at = None;
            return Asked::Nothing;
        }
        let since = *self.landed_at.get_or_insert_with(Instant::now);
        if since.elapsed() < PLAY_REST {
            ctx.request_repaint_after(PLAY_REST);
            return Asked::Nothing;
        }
        self.landed_at = None;
        self.advance()
    }

    fn rows(&self) -> bool {
        false
    }

    fn seeded(&self) -> Option<bool> {
        Some(false)
    }

    fn keep_blocked(&self, _at: &At) -> Option<String> {
        (self.armed || !self.stroke.is_empty()).then(|| "finish or cancel the stroke first".to_owned())
    }

    fn cancel(&mut self) -> bool {
        if self.armed || !self.stroke.is_empty() {
            self.armed = false;
            self.stroke.clear();
            return true;
        }
        if self.playing {
            self.playing = false;
            return true;
        }
        false
    }

    fn readout(&self, _at: &At, base: &str) -> Option<String> {
        let b = self.b();
        let n = events(&b.params).len();
        Some(format!("{} · turn {} · {n} event(s){}", b.label, b.turn, if base.is_empty() { String::new() } else { format!(" · {base}") }))
    }

    fn report(&self, _at: &At) -> Value {
        let b = self.b();
        json!({
            "kind": "second_reading",
            "branches": self.branches.iter().map(|x| json!({"id": x.id, "label": x.label, "turn": x.turn, "furthest": x.furthest, "events": events(&x.params).iter().map(|e| json!({"kind": kind(e), "turn": turn_of(e)})).collect::<Vec<_>>()})).collect::<Vec<_>>(),
            "active": b.id,
            "turn": b.turn,
            "furthest": b.furthest,
            "events": events(&b.params).len(),
            "points": b.points(),
            "staged": b.controls_changed(),
            "armed": self.armed,
            "stroking": self.stroke.len(),
            "playing": self.playing,
            "undo": self.undo.len(),
            "redo": self.redo.len(),
            "error": self.error,
            "paper": self.paper.map(|r| [r.min.x, r.min.y, r.max.x, r.max.y]),
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn base() -> Value {
        json!({"reading": "responsive", "boundary": "clip", "attention": 0.5, "departure": 0.5, "scale": 0.5, "turns": 12, "width": 280, "height": 198,
               "persistence": 0.5, "reach": 0.5, "recurrence": 0.5, "seed": 0, "events": [], "historical_stacks": false})
    }

    #[test]
    fn continue_records_staged_controls_at_the_next_turn() {
        let mut sr = SecondReading::new(&base(), false);
        sr.bm().staged.insert("reach".into(), json!(0.9));
        let Asked::Edited(r) = sr.advance() else { panic!("continue edits in place") };
        assert_eq!(r["turns"], 13);
        assert_eq!(r["events"], json!([{"kind": "controls", "turn": 13, "reading": "responsive", "attention": 0.5, "departure": 0.5, "scale": 0.5,
                                         "persistence": 0.5, "reach": 0.9, "recurrence": 0.5}]));
        assert!(!sr.b().controls_changed());
    }

    #[test]
    fn an_edit_of_the_past_forks_a_branch_and_try_another_branches() {
        let mut sr = SecondReading::new(&base(), false);
        let _ = sr.advance();
        let _ = sr.advance();
        // Back to turn 12: a stroke there would rewrite turns 13 and 14.
        sr.bm().go_to(12);
        let asked = sr.commit_stroke(vec![[10.0, 10.0], [40.0, 30.0]]);
        assert!(matches!(asked, Asked::Jump(_)));
        assert_eq!(sr.branches.len(), 2);
        assert_eq!(sr.b().label, "Human revision");
        assert_eq!(sr.b().turn, 13);
        assert_eq!(events(&sr.b().params).iter().map(|e| (kind(e).to_owned(), turn_of(e))).collect::<Vec<_>>(), vec![("stroke".to_owned(), 13)]);
        assert_eq!(sr.branches[0].turn, 12, "the first branch keeps its own future");
        let Asked::Jump(r) = sr.try_another() else { panic!("try another jumps") };
        assert_eq!(r["turns"], 14);
        assert!(r["events"].as_array().unwrap().iter().any(|e| e["kind"] == "branch" && e["turn"] == 14));
        assert_eq!(sr.branches.len(), 3);
        // Undo goes back to the second branch as it was.
        let snap = sr.undo.pop().unwrap();
        let _ = sr.restore(snap);
        assert_eq!(sr.branches.len(), 2);
    }

    #[test]
    fn events_sort_by_turn_then_kind() {
        let p = json!({"events": [{"kind": "stroke", "turn": 3}, {"kind": "controls", "turn": 3}, {"kind": "branch", "turn": 1}]});
        let e = events(p.as_object().unwrap());
        assert_eq!(e.iter().map(|x| (kind(x).to_owned(), turn_of(x))).collect::<Vec<_>>(), vec![("branch".into(), 1), ("controls".into(), 3), ("stroke".into(), 3)]);
    }
}
