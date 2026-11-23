//! `second_reading` <- axibridge/sources/second_reading.py and the six
//! `_second_reading*.py` files: an additive drawing replayed turn by turn from
//! its recipe (params + `events`: strokes, control changes, branches).
//!
//! Every turn owns two CPython `random.Random` streams seeded from BLAKE2b
//! (`core::turn_rng`), drawn in Python's order; shapely's calls (simplify,
//! intersection, project, interpolate, distance) go to GEOS 3.13.1 as shapely
//! makes them. The run stops at `turns` (Python runs to 64 and slices: the
//! process is accumulative, so the prefix is the same). `AXENGINE_RS2R=0`
//! leaves the module unregistered, so the app falls back to the Python door.

pub mod core;
pub mod encounters;
pub mod experiment;
pub mod first;
pub mod gestures;
pub mod responses;

use serde_json::{json, Map, Value};

use self::core::{describe, Commitment, Passage};
use self::experiment::Dials;
use crate::geom::{Layer, Path, PathDocument, Pt};
use crate::params::{as_list, coerce_float, coerce_int, ge_le, FromParams, Params};
use crate::pyfloat;
use crate::registry::SourceModule;

pub const MAX_SEED: i64 = 2_147_483_647;
const READINGS: [&str; 5] = ["responsive", "first", "shapes", "relations", "encounters"];

/// Whether the port is registered: on unless `AXENGINE_RS2R=0` (read once per
/// process, as the other switches are: set it before the app starts).
pub fn enabled() -> bool {
    static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *ON.get_or_init(|| std::env::var("AXENGINE_RS2R").map_or(true, |v| v.trim() != "0"))
}

#[derive(Clone, Debug)]
pub struct ControlsEvent {
    pub turn: i64,
    pub reading: Option<String>,
    pub attention: Option<f64>,
    pub departure: Option<f64>,
    pub scale: Option<f64>,
    pub persistence: Option<f64>,
    pub reach: Option<f64>,
    pub recurrence: Option<f64>,
}

#[derive(Clone, Debug)]
pub enum Event {
    Stroke { turn: i64, points: Vec<Pt>, smoothing: f64 },
    Controls(ControlsEvent),
    Branch { turn: i64, seed: i64 },
}

impl Event {
    pub fn turn(&self) -> i64 {
        match self {
            Event::Stroke { turn, .. } | Event::Branch { turn, .. } => *turn,
            Event::Controls(c) => c.turn,
        }
    }
    fn kind(&self) -> &'static str {
        match self {
            Event::Stroke { .. } => "stroke",
            Event::Controls(_) => "controls",
            Event::Branch { .. } => "branch",
        }
    }
}

pub struct SecondReadingParams {
    pub reading: String,
    pub historical_stacks: bool,
    pub boundary: String,
    pub attention: f64,
    pub departure: f64,
    pub scale: f64,
    pub turns: i64,
    pub width: f64,
    pub height: f64,
    pub persistence: f64,
    pub reach: f64,
    pub recurrence: f64,
    pub seed: i64,
    pub events: Vec<Event>,
}

/// `model_config = ConfigDict(extra="forbid")` on an event object.
fn forbid(o: &Map<String, Value>, allowed: &[&str]) -> Result<(), String> {
    let mut extra: Vec<&String> = o.keys().filter(|k| !allowed.contains(&k.as_str())).collect();
    extra.sort();
    match extra.first() {
        Some(k) => Err(format!("events: extra field not permitted: {k}")),
        None => Ok(()),
    }
}

fn turn_of(o: &Map<String, Value>) -> Result<i64, String> {
    let t = coerce_int("turn", o.get("turn").ok_or("events: turn: field required")?)?;
    ge_le(1.0, 64.0).check("turn", t as f64)?;
    Ok(t)
}

fn unit_float(o: &Map<String, Value>, k: &str) -> Result<Option<f64>, String> {
    match o.get(k) {
        None | Some(Value::Null) => Ok(None),
        Some(v) => {
            let x = coerce_float(k, v)?;
            if !x.is_finite() {
                return Err(format!("{k}: must be finite"));
            }
            ge_le(0.0, 1.0).check(k, x)?;
            Ok(Some(x))
        }
    }
}

fn read_event(v: &Value) -> Result<Event, String> {
    let o = v.as_object().ok_or_else(|| format!("events: not an object: {v}"))?;
    match o.get("kind").and_then(Value::as_str) {
        Some("stroke") => {
            forbid(o, &["kind", "turn", "points", "smoothing"])?;
            let turn = turn_of(o)?;
            let raw = as_list("points", o.get("points").ok_or("events: points: field required")?)?;
            if raw.len() < 2 || raw.len() > 20_000 {
                return Err(format!("points: {} items, want 2..20000", raw.len()));
            }
            let mut points = Vec::with_capacity(raw.len());
            for p in raw {
                let a = as_list("points", p)?;
                if a.len() != 2 {
                    return Err(format!("points: a point needs 2 items, got {}", a.len()));
                }
                let (x, y) = (coerce_float("x", &a[0])?, coerce_float("y", &a[1])?);
                if !x.is_finite() || !y.is_finite() {
                    return Err("points: must be finite".into());
                }
                points.push((x, y));
            }
            let smoothing = match o.get("smoothing") {
                None => 0.0,
                Some(v) => {
                    let x = coerce_float("smoothing", v)?;
                    if !x.is_finite() {
                        return Err("smoothing: must be finite".into());
                    }
                    ge_le(0.0, 1.0).check("smoothing", x)?;
                    x
                }
            };
            Ok(Event::Stroke { turn, points, smoothing })
        }
        Some("controls") => {
            forbid(o, &["kind", "turn", "reading", "attention", "departure", "scale", "persistence", "reach", "recurrence"])?;
            let turn = turn_of(o)?;
            let reading = match o.get("reading") {
                None | Some(Value::Null) => None,
                Some(Value::String(s)) if READINGS.contains(&s.as_str()) => Some(s.clone()),
                Some(other) => return Err(format!("reading: {other} not one of {READINGS:?}")),
            };
            let c = ControlsEvent {
                turn,
                reading,
                attention: unit_float(o, "attention")?,
                departure: unit_float(o, "departure")?,
                scale: unit_float(o, "scale")?,
                persistence: unit_float(o, "persistence")?,
                reach: unit_float(o, "reach")?,
                recurrence: unit_float(o, "recurrence")?,
            };
            if c.reading.is_none() && [c.attention, c.departure, c.scale, c.persistence, c.reach, c.recurrence].iter().all(Option::is_none) {
                return Err("A controls event must specify a reading or a control".into());
            }
            Ok(Event::Controls(c))
        }
        Some("branch") => {
            forbid(o, &["kind", "turn", "seed"])?;
            let turn = turn_of(o)?;
            let seed = coerce_int("seed", o.get("seed").ok_or("events: seed: field required")?)?;
            ge_le(0.0, MAX_SEED as f64).check("seed", seed as f64)?;
            Ok(Event::Branch { turn, seed })
        }
        _ => Err(format!("events: unknown or missing kind in {v}")),
    }
}

impl FromParams for SecondReadingParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        let unit = ge_le(0.0, 1.0);
        let reading = r.choice("reading", "responsive", &READINGS)?;
        let historical_stacks = r.bool("historical_stacks", false)?;
        let boundary = r.choice("boundary", "clip", &["clip", "contain", "fit"])?;
        let attention = r.float("attention", 0.5, unit)?;
        let departure = r.float("departure", 0.5, unit)?;
        let scale = r.float("scale", 0.5, unit)?;
        let turns = r.int("turns", 12, ge_le(0.0, 64.0))?;
        let width = r.float_int_default("width", 280, ge_le(40.0, 300.0))?.v;
        let height = r.float_int_default("height", 198, ge_le(40.0, 218.0))?.v;
        let persistence = r.float("persistence", 0.5, unit)?;
        let reach = r.float("reach", 0.5, unit)?;
        let recurrence = r.float("recurrence", 0.5, unit)?;
        let seed = r.int("seed", 0, ge_le(0.0, MAX_SEED as f64))?;
        let events = match r.raw("events", "list", json!([])) {
            None => vec![],
            Some(v) => {
                let list = as_list("events", v)?;
                if list.len() > 128 {
                    return Err("events: at most 128".into());
                }
                list.iter().map(read_event).collect::<Result<Vec<_>, _>>()?
            }
        };
        let p = SecondReadingParams {
            reading, historical_stacks, boundary, attention, departure, scale, turns, width, height,
            persistence, reach, recurrence, seed, events,
        };
        p.validate_recipe()?;
        Ok(p)
    }
}

impl SecondReadingParams {
    /// `validate_recipe`: ordered turns, one event per kind per turn, controls and
    /// branches before a stroke, at most 20,000 points, inside the frame, distinct.
    fn validate_recipe(&self) -> Result<(), String> {
        let mut previous = 0;
        let mut seen: Vec<(i64, &str)> = Vec::new();
        let mut strokes: Vec<i64> = Vec::new();
        let mut count = 0usize;
        let fit = self.boundary == "fit";
        let (x0, x1) = if fit { (-self.width * 0.5, self.width * 1.5) } else { (0.0, self.width) };
        let (y0, y1) = if fit { (-self.height * 0.5, self.height * 1.5) } else { (0.0, self.height) };
        for e in &self.events {
            let t = e.turn();
            if t < previous {
                return Err("Events must be ordered by turn; keep the earlier turn first".into());
            }
            previous = t;
            if seen.contains(&(t, e.kind())) {
                return Err(format!("Only one {} event is allowed at turn {t}", e.kind()));
            }
            seen.push((t, e.kind()));
            if strokes.contains(&t) {
                return Err("Controls and branch events must precede the stroke at the same turn".into());
            }
            if let Event::Stroke { points, .. } = e {
                strokes.push(t);
                count += points.len();
                if count > 20_000 {
                    return Err("A recipe can contain at most 20,000 captured points; keep this drawing and start another".into());
                }
                if points.iter().any(|&(x, y)| !(x0 <= x && x <= x1 && y0 <= y && y <= y1)) {
                    return Err("Captured points must be finite and inside the drawing's width and height".into());
                }
                if !points.windows(2).any(|w| w[0] != w[1]) {
                    return Err("A stroke needs at least two distinct points; draw a short line".into());
                }
            }
        }
        Ok(())
    }
}

/// The controls a recipe carries through its turns (`controls` in `run`).
#[derive(Clone)]
struct Controls {
    reading: String,
    persistence: f64,
    reach: f64,
    recurrence: f64,
    attention: f64,
    departure: f64,
    scale: f64,
}

impl Controls {
    fn dials(&self) -> Dials {
        Dials { recurrence: self.recurrence, persistence: self.persistence, attention: self.attention,
                reach: self.reach, departure: self.departure, scale: self.scale }
    }
}

/// A turn's stream, seeded when first drawn from: seeding has no effect of its
/// own, and the first and encounters readings never touch the shape stream.
struct LazyRng {
    key: (i64, i64, i64),
    rng: Option<crate::pyrandom::PyRandom>,
}

impl LazyRng {
    fn new(seed: i64, turn: i64, branch: i64) -> Self {
        LazyRng { key: (seed, turn, branch), rng: None }
    }
    fn get(&mut self) -> &mut crate::pyrandom::PyRandom {
        let (s, t, b) = self.key;
        self.rng.get_or_insert_with(|| core::turn_rng(s, t, b))
    }
}

/// One step of the process: the marks added, and Python's telemetry and metadata.
pub struct Step {
    pub paths: Vec<Path>,
    pub telemetry: Map<String, Value>,
    pub metadata: Map<String, Value>,
}

fn is_shape_reading(r: &str) -> bool {
    matches!(r, "responsive" | "shapes" | "relations")
}

fn is_relational(r: &str) -> bool {
    matches!(r, "responsive" | "relations")
}

/// `dict.fromkeys(seq)` order: first occurrences.
fn dedup(seq: impl IntoIterator<Item = i64>) -> Vec<i64> {
    let mut out: Vec<i64> = Vec::new();
    for x in seq {
        if !out.contains(&x) {
            out.push(x);
        }
    }
    out
}

/// `if not p.historical_stacks`: reinforcement becomes a departure, transfers happen once.
fn unstack(c: &mut Commitment) {
    if c.action == "concentrate" {
        c.action = "extend";
        c.target_ids.truncate(1);
    }
    if c.action == "echo" || c.action == "traverse" {
        c.remaining = 1;
    }
}

/// `SecondReading.run`, steps 0..=`last` (the opening, then one per turn).
pub fn run(p: &SecondReadingParams, last: i64) -> Result<Vec<Step>, String> {
    let encounters_reading = p.reading == "encounters";
    let mut opening_rng = core::turn_rng(p.seed, 0, 0);
    let opened = if encounters_reading { core::opening(p.width, p.height, &mut opening_rng)? } else { first::opening(p.width, p.height, &mut opening_rng)? };
    let mut memory: Vec<Passage> = opened;
    let mut controls = Controls {
        reading: p.reading.clone(), persistence: p.persistence, reach: p.reach, recurrence: p.recurrence,
        attention: p.attention, departure: p.departure, scale: p.scale,
    };
    let fit = p.boundary == "fit";
    let boundary_fn: Option<&str> = if p.boundary != "clip" { Some(p.boundary.as_str()) } else { None };
    let mut commitment: Option<Commitment> = None;
    let mut branch: i64 = 0;
    let mut all_paths: Vec<Path> = memory.iter().flat_map(|m| m.paths.iter().cloned()).collect();
    let view = |all: &[Path], md: &mut Map<String, Value>| {
        if fit {
            let (s, dx, dy) = experiment::fit_transform(all, p.width, p.height);
            let (x, y, w, h) = experiment::frame(p.width, p.height, &p.boundary);
            md.insert("element_transform".into(), json!([s, dx, dy]));
            md.insert("work_frame".into(), json!([x, y, w, h]));
        }
    };
    let mut total_length = pyfloat::sum(memory.iter().map(|m| m.length));
    let mut steps = Vec::new();
    {
        let mut md = Map::new();
        md.insert("action".into(), json!("opening"));
        md.insert("target_passage_ids".into(), json!([]));
        view(&all_paths, &mut md);
        let mut tm = Map::new();
        tm.insert("passages".into(), json!(2.0));
        tm.insert("ink_mm".into(), json!(total_length));
        steps.push(Step { paths: all_paths.clone(), telemetry: tm, metadata: md });
    }
    for turn in 1..=last.min(64) {
        let mut human: Option<(&Vec<Pt>, f64)> = None;
        for e in p.events.iter().filter(|e| e.turn() == turn) {
            match e {
                Event::Branch { seed, .. } => {
                    if *seed != branch {
                        commitment = None;
                    }
                    branch = *seed;
                }
                Event::Controls(c) => {
                    let reading_changes = c.reading.as_ref().is_some_and(|r| *r != controls.reading);
                    let attention_changes = c.attention.is_some_and(|v| v != controls.attention);
                    if reading_changes || attention_changes {
                        commitment = None;
                    }
                    if controls.reading == "encounters"
                        && (c.persistence.is_some_and(|v| v != controls.persistence)
                            || c.recurrence.is_some_and(|v| v != controls.recurrence))
                    {
                        commitment = None;
                    }
                    if let Some(r) = &c.reading { controls.reading = r.clone(); }
                    if let Some(v) = c.attention { controls.attention = v; }
                    if let Some(v) = c.departure { controls.departure = v; }
                    if let Some(v) = c.scale { controls.scale = v; }
                    if let Some(v) = c.persistence { controls.persistence = v; }
                    if let Some(v) = c.reach { controls.reach = v; }
                    if let Some(v) = c.recurrence { controls.recurrence = v; }
                }
                Event::Stroke { points, smoothing, .. } => human = Some((points, *smoothing)),
            }
        }
        let reading = controls.reading.clone();
        let enc = reading == "encounters";
        let mut rng = LazyRng::new(p.seed, turn, branch);
        let mut shape_rng = LazyRng::new(p.seed, turn, branch + 2_147_483_648);
        let dials = controls.dials();
        let choose = |memory: &[Passage], rng: &mut crate::pyrandom::PyRandom| {
            let mut c = if is_shape_reading(&reading) {
                experiment::choose(memory, &dials, rng, is_relational(&reading))
            } else if enc {
                core::choose(memory, dials.recurrence, dials.persistence, rng)
            } else {
                first::choose(memory, dials.recurrence, dials.persistence, rng)
            };
            if !p.historical_stacks {
                unstack(&mut c);
            }
            c
        };
        let make = |c: &mut Commitment, memory: &[Passage], rng: &mut LazyRng, shape_rng: &mut LazyRng| {
            if is_shape_reading(&reading) {
                experiment::make_action(c, memory, &dials, p.width, p.height, shape_rng.get(), &p.boundary, is_relational(&reading))
            } else if enc {
                core::make_action(c, memory, dials.reach, p.width, p.height, rng.get(), true, boundary_fn)
            } else {
                first::make_action(c, memory, dials.reach, p.width, p.height, rng.get(), boundary_fn)
            }
        };
        let mut targets: Vec<i64> = vec![];
        let action: &'static str;
        let construction: &'static str;
        let paths: Vec<Path>;
        if let Some((points, smoothing)) = human {
            paths = vec![Path::open(gestures::smooth_capture(points, smoothing)?)];
            action = "human";
            construction = if enc { "organic" } else { "angular" };
            commitment = None;
        } else {
            let mut c = match commitment.take() {
                Some(c) if c.remaining > 0 => {
                    let mut c = c;
                    if enc && c.iteration != 0 {
                        core::reconsider(&mut c, &memory, rng.get());
                        if !p.historical_stacks {
                            unstack(&mut c);
                        }
                    }
                    c
                }
                _ => choose(&memory, rng.get()),
            };
            targets = c.target_ids.clone();
            let mut act = c.action;
            let (mut made, mut cons) = make(&mut c, &memory, &mut rng, &mut shape_rng);
            for _ in 0..3 {
                if !made.is_empty() {
                    break;
                }
                c = choose(&memory, rng.get());
                targets = c.target_ids.clone();
                act = c.action;
                (made, cons) = make(&mut c, &memory, &mut rng, &mut shape_rng);
            }
            if made.is_empty() {
                let target = &memory[memory.len() - 1];
                made = core::echo(target, (0.0, 0.0), 0.9);
                cons = target.construction;
                act = "echo";
                targets = vec![target.id];
                c = Commitment::new("echo", targets.clone(), 1, 1);
            }
            targets = dedup(targets.iter().copied().chain(c.context_ids.iter().copied()));
            c.remaining -= 1;
            c.iteration += 1;
            commitment = Some(c);
            paths = made;
            action = act;
            construction = cons;
        }
        let has_paths = !paths.is_empty();
        if has_paths {
            let ancestry = dedup(memory.iter().filter(|m| targets.contains(&m.id))
                .flat_map(|m| m.ancestry.iter().copied().chain(std::iter::once(m.id))));
            let passage = describe(turn + 1, paths.clone(), construction, action, targets.clone(), ancestry)?;
            all_paths.extend(paths.iter().cloned());
            total_length += passage.length;
            let pid = passage.id;
            memory.push(passage);
            if human.is_none() {
                if let Some(c) = commitment.as_mut() {
                    if c.action == "extend" {
                        c.target_ids = vec![pid];
                    }
                }
            }
        } else {
            commitment = None;
        }
        let mut tm = Map::new();
        tm.insert("passages".into(), json!(memory.len() as f64));
        tm.insert("ink_mm".into(), json!(total_length));
        tm.insert("commitment_remaining".into(), json!(commitment.as_ref().map_or(0.0, |c| c.remaining as f64)));
        let mut md = Map::new();
        md.insert("action".into(), json!(action));
        md.insert("target_passage_ids".into(), json!(targets));
        md.insert("response".into(), json!(commitment.as_ref().and_then(|c| c.response)));
        md.insert("passage_id".into(), if has_paths { json!(turn + 1) } else { Value::Null });
        view(&all_paths, &mut md);
        steps.push(Step { paths, telemetry: tm, metadata: md });
    }
    Ok(steps)
}

/// `document(params, state(turns))`
pub fn document(p: &SecondReadingParams, steps: &[Step]) -> PathDocument {
    let n = (p.turns.max(0) as usize).min(steps.len().saturating_sub(1));
    let mut paths: Vec<Path> = steps[..=n].iter().flat_map(|s| s.paths.iter().cloned()).collect();
    if p.boundary == "fit" {
        paths = experiment::transformed(&paths, experiment::fit_transform(&paths, p.width, p.height));
    }
    PathDocument {
        layers: vec![Layer::new(1, "Second Reading", "#26241f", paths)],
        width: Some(p.width),
        height: Some(p.height),
        source: format!("second_reading @ {}", p.turns),
    }
}

/// The door's `extra.process` for this recipe: the step's metadata with `turn`,
/// `telemetry` and `trace` (every telemetry value from step 0 to this one), as
/// `axibridge/door.py` builds it for a time-axis process. For the app's bench
/// trace; not part of the drawing.
pub fn process_report(params: &Value) -> Result<Value, String> {
    let p = SecondReadingParams::from_json(params)?;
    let steps = run(&p, p.turns)?;
    let turn = (p.turns.max(0) as usize).min(steps.len() - 1);
    let tel = &steps[turn].telemetry;
    let mut out = steps[turn].metadata.clone();
    out.insert("turn".into(), json!(turn));
    out.insert("telemetry".into(), Value::Object(tel.clone()));
    let mut trace = Map::new();
    for k in tel.keys() {
        trace.insert(k.clone(), Value::Array(steps[..=turn].iter().map(|s| s.telemetry.get(k).cloned().unwrap_or(Value::Null)).collect()));
    }
    out.insert("trace".into(), Value::Object(trace));
    Ok(Value::Object(out))
}

pub struct SecondReading;

impl SourceModule for SecondReading {
    type P = SecondReadingParams;
    const ID: &'static str = "second_reading";

    fn generate(p: &SecondReadingParams) -> PathDocument {
        Self::try_generate(p).expect("second_reading")
    }

    fn try_generate(p: &SecondReadingParams) -> Result<PathDocument, String> {
        let steps = run(p, p.turns)?;
        Ok(document(p, &steps))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    // `generate(SecondReadingParams())` in Python: 14 paths, 769 points, this bbox.
    #[test]
    fn defaults_as_python() {
        let doc = crate::registry::run_source("second_reading", &json!({})).unwrap();
        let paths = &doc.layers[0].paths;
        assert_eq!(paths.len(), 14);
        assert_eq!(paths.iter().map(|p| p.points.len()).sum::<usize>(), 769);
        let b = doc.bounds().unwrap();
        assert_eq!(b, (6.762066324200081, 60.970822368267264, 208.93448071027427, 198.0));
        assert_eq!(doc.source, "second_reading @ 12");
    }

    #[test]
    fn rejects_a_recipe_python_rejects() {
        let bad = json!({"events": [{"kind": "branch", "turn": 5, "seed": 1}, {"kind": "branch", "turn": 3, "seed": 2}]});
        assert!(crate::registry::run_source("second_reading", &bad).is_err());
    }
}
