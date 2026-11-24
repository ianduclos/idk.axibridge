//! Synthesis's player in Rust (`axibridge/sources/synthesis.py`, `_synthesis/engine.py` and the frozen
//! executor `_synthesis/kit/_synth.py`, research commit 6f96418): a score of layers and the relations
//! between them, played into one sheet, then into app paths per score layer.
//!
//! The Synthesis kit is the Gesture Studies kit copied (GESTURE-PORT.md (b): 53 files identical, `core.py`
//! differs by an advice-only `Param.when`), so a layer's part, a sealed composer and every renderer run on
//! the Rust kit (`kit.rs` and the files it calls). What only the Synthesis kit has lives here and in
//! `synrel*.rs`: the score's validation, the play loop (grow relations right after a layer's own part,
//! contact relations at every step, `p`, budgets and budget groups, wildcard filters, pins and locks), the
//! relations themselves, the `place` modulator, and the app side (`layer_paths`, `clip_to_frame`,
//! `played_summary`, the preview's styles and extra). Specs the kit declares in Python code come from
//! `data/syn_specs.json` (`parity/export_syn_specs.py`).
//!
//! [`generate`] takes the `synthesis` source's params exactly as the bench and a kept layer send them
//! (`{score, show, layer, library, pins}`) and answers [`Outcome::Drawn`] with the document, the preview's
//! style runs and its extra (`SynthesisSource.preview_styles` / `preview_extra`), or
//! [`Outcome::NotPorted`] for what is not in Rust yet (measuring devices, relations of a later slice), so a
//! caller can fall back to the Python door. Errors are the cases Python raises.
//!
//! Marks travel as `Arc<Mark>`: Python decides two things by object identity (a sealed layer whose marks
//! no relation replaced keeps its composer's own inks; `_keep_meta` keeps a mark object whose tags already
//! match), and an `Arc` kept or replaced is exactly that.

use std::collections::{BTreeMap, HashMap, HashSet};
use std::sync::{Arc, Mutex, OnceLock};

use serde_json::{json, Map, Value};

use crate::geom::{Layer, Path, PathDocument, Pt};
use crate::pyfloat;

use super::kit::{self, Ctx, Ink, MSpec, Mark, PSpec, Tag};
use super::library::{Data, FrozenLibrary};
use super::nprandom::{Rng, SeedItem};

pub type M = Arc<Mark>;

const SCORE_VERSION: i64 = 2;
const TOP: &[&str] = &["version", "label", "notes", "frame", "seed", "margin", "base", "layers", "relations", "devices",
    "decisions", "renderer", "parts", "budget_groups"];
const LAYER: &[&str] = &["id", "role", "pen", "label", "region", "part", "lines", "composer", "lock", "renderer", "seed", "pin"];
const REL: &[&str] = &["id", "kind", "src", "dst", "p", "params", "note", "except", "roles", "not_roles", "budget",
    "src_except", "src_roles", "src_not_roles", "dst_except", "dst_roles", "dst_not_roles", "budget_group", "seed"];
pub const NEUTRAL: &[&str] = &["silent", "spent", "cross", "unplaced"];
const UNSEEN: &str = "unseen";
const DEFAULT_MARGIN: f64 = 5.0;
const MAX_LAYERS: usize = 24;
const MAX_RELATIONS: usize = 64;
const MAX_POINTS: usize = 150_000;
const MAX_BYTES: usize = 4_000_000;
const MAX_FRAME: f64 = 600.0;
const INK_HEX: &str = "#100f0f";
/// `engine.MEASURE` (the device inks' group id) and `synthesis.MEASURE_NAME`
const MEASURE: &str = "measure";
const MEASURE_NAME: &str = "Measure";

/// `synthesis.measure_colour(styles)`: the ink most of the Measure layer's paths are drawn in (ties to
/// black, then to the first seen).
fn measure_colour(items: &[(Path, (String, f64))]) -> String {
    let mut count: Vec<(String, usize)> = Vec::new();
    for (_, (c, _)) in items {
        match count.iter_mut().find(|(k, _)| k == c) {
            Some(e) => e.1 += 1,
            None => count.push((c.clone(), 1)),
        }
    }
    let mut best: Option<&(String, usize)> = None;
    for e in &count {
        let key = (e.1, e.0 == INK_HEX);
        if best.is_none_or(|b| key > (b.1, b.0 == INK_HEX)) {
            best = Some(e);
        }
    }
    best.map(|b| b.0.clone()).unwrap_or_else(|| INK_HEX.to_string())
}
/// `kit/FROZEN.json`: the research commit the Synthesis kit was frozen from, and its library snapshot.
const FROZEN_FROM: &str = "6f96418";
const LIBRARY_SNAPSHOT: &str = "982e5887bbc2";

/// What an error message starts with when the score reaches something not in Rust yet.
pub const NOT_PORTED: &str = "not ported: ";

fn np<T>(why: impl std::fmt::Display) -> Result<T, String> {
    Err(format!("{NOT_PORTED}{why}"))
}

// ---------------------------------------------------------------------------
// specs (data/syn_specs.json)
// ---------------------------------------------------------------------------

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Phase {
    Grow,
    Contact,
}

pub struct RelSpec {
    pub id: String,
    pub phase: Phase,
    pub params: Vec<PSpec>,
}

struct Specs {
    relations: Vec<RelSpec>,
    modules: HashMap<String, Vec<MSpec>>,
}

static SPECS_JSON: &str = include_str!("../../data/syn_specs.json");

fn specs() -> &'static Specs {
    static S: OnceLock<Specs> = OnceLock::new();
    S.get_or_init(|| {
        let v: Value = serde_json::from_str(SPECS_JSON).expect("data/syn_specs.json");
        let params = |a: &Value| a.as_array().unwrap().iter().map(kit::parse_pspec).collect::<Vec<_>>();
        let relations = v["relations"].as_array().unwrap().iter().map(|r| RelSpec {
            id: r["id"].as_str().unwrap().to_string(),
            phase: if r["phase"] == "grow" { Phase::Grow } else { Phase::Contact },
            params: params(&r["params"]),
        }).collect();
        let mut modules = HashMap::new();
        for (kind, ms) in v["modules"].as_object().unwrap() {
            let list = ms.as_array().unwrap().iter().map(|m| MSpec { kind: kind.clone(), id: m["id"].as_str().unwrap().to_string(),
                                                                     params: params(&m["params"]) }).collect();
            modules.insert(kind.clone(), list);
        }
        Specs { relations, modules }
    })
}

/// The modules only the Synthesis kit registers, of one kind (`kit::module` looks here while a score plays).
pub fn kit_modules(kind: &str) -> &'static [MSpec] {
    specs().modules.get(kind).map(Vec::as_slice).unwrap_or(&[])
}

/// `_relations.get_relation(id)`.
pub fn relation(id: &str) -> Result<&'static RelSpec, String> {
    specs().relations.iter().find(|r| r.id == id).ok_or_else(|| {
        let ids: Vec<&str> = specs().relations.iter().map(|r| r.id.as_str()).collect();
        format!("unknown relation {id:?}; known: {ids:?}")
    })
}

/// The Synthesis-only kit modules this port runs.
pub const PORTED_MODULES: &[(&str, &str)] = &[("modulator", "place")];

// ---------------------------------------------------------------------------
// small Python semantics
// ---------------------------------------------------------------------------

pub(crate) fn truthy(v: &Value) -> bool {
    match v {
        Value::Null => false,
        Value::Bool(b) => *b,
        Value::Number(n) => n.as_f64() != Some(0.0),
        Value::String(s) => !s.is_empty(),
        Value::Array(a) => !a.is_empty(),
        Value::Object(m) => !m.is_empty(),
    }
}

/// `str(v)` for the values a score holds.
fn py_str(v: &Value) -> String {
    match v {
        Value::String(s) => s.clone(),
        Value::Bool(true) => "True".into(),
        Value::Bool(false) => "False".into(),
        Value::Null => "None".into(),
        Value::Number(n) if kit::is_int(n) => n.to_string(),
        Value::Number(n) => pyfloat::repr(n.as_f64().unwrap()),
        other => other.to_string(),
    }
}

/// `str(v or default)`.
fn str_or(v: Option<&Value>, d: &str) -> String {
    match v {
        Some(x) if truthy(x) => py_str(x),
        _ => d.to_string(),
    }
}

fn is_num(v: &Value) -> bool {
    matches!(v, Value::Number(_))
}

fn int_of(v: &Value) -> Option<i64> {
    match v {
        Value::Number(n) if kit::is_int(n) => n.as_i64(),
        _ => None,
    }
}

/// `v.replace("_", "").replace("-", "").isalnum()`.
fn word(v: &str) -> bool {
    let s: String = v.chars().filter(|c| *c != '_' && *c != '-').collect();
    !s.is_empty() && s.chars().all(char::is_alphanumeric)
}

fn ident(v: &Value, wh: &str) -> Result<String, String> {
    match v {
        Value::String(s) if !s.is_empty() && s != "*" && word(s) => Ok(s.clone()),
        _ => Err(format!("{wh}: id must be a non-empty word (letters, digits, _ -), got {v}")),
    }
}

fn f(v: &Value) -> f64 {
    v.as_f64().unwrap()
}

/// `np.asarray(line, float)` of a list of [x, y]: None when it is not an (n, 2) array of numbers.
fn points_of(v: &Value) -> Option<Vec<Pt>> {
    let a = v.as_array()?;
    let mut out = Vec::with_capacity(a.len());
    for p in a {
        let q = p.as_array()?;
        if q.len() != 2 {
            return None;
        }
        let x = num_like(&q[0])?;
        let y = num_like(&q[1])?;
        out.push((x, y));
    }
    Some(out)
}

/// `float(v)` for a number or a bool.
fn num_like(v: &Value) -> Option<f64> {
    match v {
        Value::Number(n) => n.as_f64(),
        Value::Bool(b) => Some(*b as i64 as f64),
        _ => None,
    }
}

/// `json.dumps(obj, separators=(",", ":"))` length, near enough for the 4 MB bound.
fn json_size(v: &Value) -> usize {
    serde_json::to_string(v).map(|s| s.len()).unwrap_or(0)
}

pub(crate) fn intern(s: &str) -> &'static str {
    static S: OnceLock<Mutex<HashSet<&'static str>>> = OnceLock::new();
    let mut set = S.get_or_init(|| Mutex::new(HashSet::new())).lock().unwrap_or_else(std::sync::PoisonError::into_inner);
    if let Some(&x) = set.get(s) {
        return x;
    }
    let x: &'static str = Box::leak(s.to_string().into_boxed_str());
    set.insert(x);
    x
}

// ---------------------------------------------------------------------------
// mark meta
// ---------------------------------------------------------------------------

/// The score meta a mark carries (empty outside a score).
pub fn smeta(m: &Mark) -> &Map<String, Value> {
    static EMPTY: OnceLock<Map<String, Value>> = OnceLock::new();
    m.meta.syn.as_deref().unwrap_or_else(|| EMPTY.get_or_init(Map::new))
}

pub fn sget<'a>(m: &'a Mark, k: &str) -> Option<&'a Value> {
    m.meta.syn.as_deref().and_then(|s| s.get(k))
}

/// `m.evolve(meta=kv)` on the score meta: merged over the mark's (a None value deletes the key).
pub fn with_meta(mut m: Mark, kv: &[(&str, Option<Value>)]) -> Mark {
    let mut s = m.meta.syn.as_deref().cloned().unwrap_or_default();
    for (k, v) in kv {
        match v {
            Some(v) => {
                s.insert((*k).to_string(), v.clone());
            }
            None => {
                s.remove(*k);
            }
        }
    }
    m.meta.syn = Some(Arc::new(s));
    m
}

/// `mark.meta.get("mid_s0", 0.0)`.
pub fn mid_s0(m: &Mark) -> f64 {
    sget(m, "mid_s0").and_then(Value::as_f64).unwrap_or(0.0)
}

// ---------------------------------------------------------------------------
// relation context
// ---------------------------------------------------------------------------

/// What a relation knows (`_relations.RCtx`).
pub struct RCtx<'a> {
    pub frame: [f64; 2],
    pub sheet_seed: i64,
    pub rid: &'a str,
    pub kind: &'a str,
    pub src: &'a str,
    pub dst: &'a str,
    pub step: usize,
    pub ground: &'a Ground,
    pub left: Option<i64>,
    pub lib: &'a FrozenLibrary,
}

impl RCtx<'_> {
    /// `rctx.rng(*tags)`: `default_rng([tag(seed), tag("relation"), tag(rid), tag(src), tag(dst), *tags])`.
    pub fn rng(&self, tags: &[Tag]) -> Rng {
        let t = |s: &str| SeedItem::Int(kit::crc32(s.as_bytes()) as u128);
        let mut items = vec![SeedItem::Int(self.sheet_seed as u128), t("relation"), t(self.rid), t(self.src), t(self.dst)];
        for tg in tags {
            items.push(match *tg {
                Tag::Int(i) => SeedItem::Int(i as u128),
                Tag::Str(s) => t(s),
            });
        }
        Rng::from_items(&items)
    }

    pub fn remaining(&self) -> Option<i64> {
        self.left
    }
}

/// What a relation returns (`RelOut`): None = that side unchanged.
#[derive(Default)]
pub struct RelOut {
    pub dst: Option<Vec<M>>,
    pub src: Option<Vec<M>>,
    pub events: Vec<Map<String, Value>>,
}

/// An event: `{"outcome": ..., more}`.
pub fn ev(outcome: &str) -> Map<String, Value> {
    let mut m = Map::new();
    m.insert("outcome".into(), Value::from(outcome));
    m
}

/// Every layer placed so far, id -> marks, in drawing order (a reassigned layer keeps its place).
#[derive(Clone, Default)]
pub struct Ground {
    pub order: Vec<String>,
    pub marks: HashMap<String, Vec<M>>,
}

impl Ground {
    pub fn get(&self, id: &str) -> &[M] {
        self.marks.get(id).map(Vec::as_slice).unwrap_or(&[])
    }

    fn set(&mut self, id: &str, ms: Vec<M>) {
        if !self.marks.contains_key(id) {
            self.order.push(id.to_string());
        }
        self.marks.insert(id.to_string(), ms);
    }

    pub fn index(&self, id: &str) -> Option<usize> {
        self.order.iter().position(|x| x == id)
    }
}

/// One relation applied: dispatch by kind.
fn call(kind: &str, rctx: &RCtx, src: &[M], dst: &[M], p: &Map<String, Value>) -> Result<RelOut, String> {
    match kind {
        "cross" | "yield" | "crossing" | "sympathy" | "hesitate" | "accompany" | "make_room" => super::synrel::call(kind, rctx, src, dst, p),
        k if super::synlisten::PORTED.contains(&k) => super::synlisten::call(kind, rctx, src, dst, p),
        k if super::synccolour::PORTED.contains(&k) => super::synccolour::call(kind, rctx, src, dst, p),
        other => np(format!("relation {other:?}")),
    }
}

// ---------------------------------------------------------------------------
// validation (`_synth.validate`, `SynthesisParams._check`, `check_bounds`)
// ---------------------------------------------------------------------------

fn literal_points(score: &Map<String, Value>) -> usize {
    let n_lines = |v: Option<&Value>| -> usize {
        v.and_then(Value::as_array).map(|a| a.iter().map(|l| l.as_array().map_or(0, Vec::len)).sum()).unwrap_or(0)
    };
    let mut n = n_lines(score.get("base").and_then(|b| b.get("lines")));
    for l in score.get("layers").and_then(Value::as_array).into_iter().flatten() {
        n += n_lines(l.get("lines"));
        if let Some(ms) = l.get("pin").and_then(|p| p.get("marks")).and_then(Value::as_array) {
            n += ms.iter().map(|m| m.get("points").and_then(Value::as_array).map_or(0, Vec::len)).sum::<usize>();
        }
    }
    n
}

/// `synthesis.check_bounds(score)`.
fn check_bounds(score: &Value) -> Result<(), String> {
    let s = score.as_object().ok_or("score must be an object")?;
    let size = json_size(score);
    if size > MAX_BYTES {
        return Err(format!("score is {:.1} MB; at most 4 MB (unpin some layers: a pin stores its lines)", size as f64 / 1e6));
    }
    let empty = Value::Array(vec![]);
    let layers = s.get("layers").filter(|v| truthy(v)).unwrap_or(&empty);
    if !layers.as_array().is_some_and(|a| a.len() <= MAX_LAYERS) {
        return Err(format!("a score has at most {MAX_LAYERS} layers"));
    }
    let rels = s.get("relations").filter(|v| truthy(v)).unwrap_or(&empty);
    if !rels.as_array().is_some_and(|a| a.len() <= MAX_RELATIONS) {
        return Err(format!("a score has at most {MAX_RELATIONS} relations"));
    }
    if let Some(fr) = s.get("frame").filter(|v| truthy(v)) {
        let ok = fr.as_array().is_some_and(|a| a.len() == 2 && a.iter().all(|v| is_num(v) && (10.0..=MAX_FRAME).contains(&f(v))));
        if !ok {
            return Err(format!("frame must be [W, H] mm in [10, {MAX_FRAME:.0}]"));
        }
    }
    let n = literal_points(s);
    if n > MAX_POINTS {
        return Err(format!("the score holds {n} literal points (lines, base, pins); at most {MAX_POINTS}"));
    }
    Ok(())
}

fn valid_marks(raw: &[Value], wh: &str, first: usize) -> Result<Vec<Value>, String> {
    let mut out = Vec::new();
    for (j, m) in raw.iter().enumerate() {
        let j = j + first;
        let m = m.as_object().ok_or_else(|| format!("{wh}: pin mark {j} must be a dict"))?;
        let pts = m.get("points").and_then(points_of).filter(|p| p.len() >= 2 && p.iter().all(|q| q.0.is_finite() && q.1.is_finite()))
            .ok_or_else(|| format!("{wh}: pin mark {j} points are ≥2 [x, y]"))?;
        let mut ch = Map::new();
        if let Some(c) = m.get("channels").filter(|v| truthy(v)) {
            for (name, v) in c.as_object().ok_or_else(|| format!("{wh}: pin mark {j} channels"))? {
                let vals: Option<Vec<f64>> = v.as_array().and_then(|a| a.iter().map(num_like).collect());
                let vals = vals.filter(|a| a.len() == pts.len() && a.iter().all(|x| x.is_finite()))
                    .ok_or_else(|| format!("{wh}: pin mark {j} channel {name:?} must have one finite value per point"))?;
                ch.insert(name.clone(), Value::from(vals));
            }
        }
        let meta = m.get("meta").filter(|v| truthy(v)).cloned().unwrap_or_else(|| Value::Object(Map::new()));
        if !meta.is_object() {
            return Err(format!("{wh}: pin mark {j} meta"));
        }
        out.push(json!({"points": pts.iter().map(|p| json!([p.0, p.1])).collect::<Vec<_>>(), "channels": ch, "meta": meta}));
    }
    Ok(out)
}

fn valid_items(items: Option<&Value>, src: Option<&Value>, wh: &str) -> Result<Vec<Value>, String> {
    let a = items.and_then(Value::as_array).ok_or_else(|| format!("{wh}: a list of values and {{\"copy\": [start, n]}} runs"))?;
    let n_src = src.and_then(Value::as_array).map(Vec::len);
    let mut out = Vec::new();
    for it in a {
        if let Some(o) = it.as_object() {
            let c = o.get("copy").and_then(Value::as_array);
            let ok = o.len() == 1 && c.is_some_and(|c| c.len() == 2 && c.iter().all(|v| int_of(v).is_some()))
                && n_src.is_some_and(|n| {
                    let c = c.unwrap();
                    let (s, k) = (int_of(&c[0]).unwrap(), int_of(&c[1]).unwrap());
                    s >= 0 && k >= 1 && (s + k) as usize <= n
                });
            if !ok {
                return Err(format!("{wh}: a run is {{\"copy\": [start, n]}} inside the grown mark's array"));
            }
            out.push(it.clone());
            continue;
        }
        match it {
            Value::Array(xs) => {
                let v: Option<Vec<f64>> = xs.iter().map(num_like).collect();
                out.push(Value::from(v.ok_or_else(|| format!("{wh}: {it} is not a value"))?));
            }
            other => out.push(Value::from(num_like(other).ok_or_else(|| format!("{wh}: {it} is not a value"))?)),
        }
    }
    Ok(out)
}

/// `_unshared(m, grown)`: a final mark as a literal one.
fn unshared(m: &Value, grown: &[Value]) -> Value {
    let Some(i) = m.get("of").and_then(int_of) else { return m.clone() };
    let g = &grown[i as usize];
    let expand = |items: &Value, src: Option<&Value>| -> Value {
        let src = src.and_then(Value::as_array).cloned().unwrap_or_default();
        let mut out = Vec::new();
        for it in items.as_array().into_iter().flatten() {
            if let Some(c) = it.get("copy").and_then(Value::as_array) {
                let (a, n) = (int_of(&c[0]).unwrap() as usize, int_of(&c[1]).unwrap() as usize);
                out.extend(src[a.min(src.len())..(a + n).min(src.len())].iter().cloned());
            } else {
                out.push(it.clone());
            }
        }
        Value::Array(out)
    };
    let mut ch = Map::new();
    for (c, v) in m["channels"].as_object().into_iter().flatten() {
        ch.insert(c.clone(), expand(v, g["channels"].get(c)));
    }
    json!({"points": expand(&m["points"], Some(&g["points"])), "channels": ch, "meta": m["meta"]})
}

fn valid_pin(pin: &Value, wh: &str) -> Result<Value, String> {
    let p = pin.as_object().filter(|p| p.get("marks").is_some_and(Value::is_array)).ok_or_else(|| format!("{wh}: pin is {{\"marks\": [...]}}"))?;
    if let Some(k) = p.keys().find(|k| *k != "marks" && *k != "final") {
        return Err(format!("{wh}: pin has unknown key(s) [{k:?}]"));
    }
    let marks = valid_marks(p["marks"].as_array().unwrap(), wh, 0)?;
    let mut out = Map::new();
    if let Some(fin) = p.get("final").filter(|v| !v.is_null()) {
        let fa = fin.as_array().ok_or_else(|| format!("{wh}: pin final is a list of marks"))?;
        let mut fv = Vec::new();
        let w = format!("{wh} (final)");
        for (j, m) in fa.iter().enumerate() {
            let Some(mo) = m.as_object().filter(|o| o.contains_key("of")) else {
                fv.extend(valid_marks(std::slice::from_ref(m), &w, j)?);
                continue;
            };
            let i = int_of(&mo["of"]).filter(|&i| i >= 0 && (i as usize) < marks.len())
                .ok_or_else(|| format!("{w}: pin mark {j} 'of' is the index of a grown mark"))?;
            if let Some(k) = mo.keys().find(|k| !["of", "points", "channels", "meta"].contains(&k.as_str())) {
                return Err(format!("{w}: pin mark {j} has unknown key(s) [{k:?}]"));
            }
            let g = &marks[i as usize];
            let mut ch = Map::new();
            for (c, v) in mo.get("channels").and_then(Value::as_object).into_iter().flatten() {
                ch.insert(c.clone(), Value::from(valid_items(Some(v), g["channels"].get(c), &format!("{w}: pin mark {j} channel {c:?}"))?));
            }
            let meta = mo.get("meta").filter(|v| truthy(v)).cloned().unwrap_or_else(|| Value::Object(Map::new()));
            let sh = json!({"of": i, "points": valid_items(mo.get("points"), Some(&g["points"]), &format!("{w}: pin mark {j} points"))?,
                            "channels": ch, "meta": meta});
            valid_marks(&[unshared(&sh, &marks)], &w, j)?;
            fv.push(sh);
        }
        out.insert("marks".into(), Value::from(marks));
        out.insert("final".into(), Value::from(fv));
    } else {
        out.insert("marks".into(), Value::from(marks));
    }
    Ok(Value::Object(out))
}

/// `_synth.validate(score, library=lib)`: the normalised score.
fn validate(score: &Value, lib: &FrozenLibrary) -> Result<Map<String, Value>, String> {
    let s = score.as_object().ok_or("a score is a dict")?;
    let mut extra: Vec<&String> = s.keys().filter(|k| !TOP.contains(&k.as_str())).collect();
    extra.sort();
    if !extra.is_empty() {
        return Err(format!("score: unknown key(s) {extra:?}"));
    }
    if s.get("version").is_some_and(|v| !kit::py_eq(v, &Value::from(SCORE_VERSION))) {
        return Err(format!("score: version must be {SCORE_VERSION}"));
    }
    let frame_v = s.get("frame").cloned().unwrap_or_else(|| json!([267.0, 180.0]));
    let frame: Vec<f64> = match frame_v.as_array() {
        Some(a) if a.len() == 2 && a.iter().all(|v| is_num(v) && (10.0..=2000.0).contains(&f(v))) => a.iter().map(f).collect(),
        _ => return Err(format!("score: frame must be [W, H] mm in [10, 2000], got {frame_v}")),
    };
    let (w, h) = (frame[0], frame[1]);
    let seed = match s.get("seed") {
        None => 0,
        Some(v) => int_of(v).filter(|x| (0..=kit::SEED_MAX).contains(x)).ok_or_else(|| format!("score: seed must be an int in [0, {}]", kit::SEED_MAX))?,
    };
    let margin = match s.get("margin") {
        None | Some(Value::Null) => DEFAULT_MARGIN,
        Some(v) => num_like(v).ok_or("score: margin out of range")?,
    };
    if !(0.0 <= margin && margin <= 0.25 * pyfloat::min(w, h)) {
        return Err("score: margin out of range".into());
    }
    let wire = json!({"id": "wire"});
    let renderer = kit::module_spec("renderer", s.get("renderer").filter(|v| truthy(v)).unwrap_or(&wire), "score", lib)?;

    let mut layers_in: Vec<Value> = s.get("layers").filter(|v| truthy(v)).map(|v| v.as_array().cloned().ok_or("score: layers must be a list"))
        .transpose()?.unwrap_or_default();
    if let Some(base) = s.get("base").filter(|v| !v.is_null()) {
        let b = base.as_object().filter(|b| b.contains_key("lines"))
            .ok_or("score: base is null or {\"lines\": [...]} (picture extraction comes later)")?;
        let label = b.get("label").cloned().unwrap_or_else(|| Value::from("base"));
        layers_in.insert(0, json!({"id": "base", "role": UNSEEN, "lines": b["lines"], "label": label}));
    }
    if layers_in.is_empty() {
        return Err("score: needs at least one layer".into());
    }
    let mut layers: Vec<Value> = Vec::new();
    let mut ids: Vec<String> = Vec::new();
    for (k, l) in layers_in.iter().enumerate() {
        let wh = format!("layer {k}");
        let l = l.as_object().ok_or_else(|| format!("{wh}: must be a dict"))?;
        let mut bad: Vec<&String> = l.keys().filter(|x| !LAYER.contains(&x.as_str())).collect();
        bad.sort();
        if !bad.is_empty() {
            return Err(format!("{wh}: unknown key(s) {bad:?}"));
        }
        let lid = ident(l.get("id").unwrap_or(&Value::from(format!("L{k}"))), &wh)?;
        if ids.contains(&lid) {
            return Err(format!("{wh}: duplicate id {lid:?}"));
        }
        ids.push(lid.clone());
        let kinds: Vec<&str> = ["part", "lines", "composer"].into_iter().filter(|x| l.get(*x).is_some_and(|v| !v.is_null())).collect();
        if kinds.len() > 1 {
            return Err(format!("{wh} ({lid}): give at most one of part / lines / composer"));
        }
        let kind = kinds.first().copied().unwrap_or("relations");
        let mut out = Map::new();
        out.insert("id".into(), Value::from(lid.clone()));
        out.insert("role".into(), Value::from(str_or(l.get("role"), "line")));
        out.insert("pen".into(), Value::from(str_or(l.get("pen"), "black")));
        out.insert("label".into(), Value::from(str_or(l.get("label"), "")));
        if let Some(reg) = l.get("region").filter(|v| !v.is_null()) {
            let r: Option<Vec<f64>> = reg.as_array().filter(|a| a.len() == 4 && a.iter().all(is_num)).map(|a| a.iter().map(f).collect());
            let ok = r.as_ref().is_some_and(|r| !(r[2] <= 1.0 || r[3] <= 1.0 || r[0] < 0.0 || r[1] < 0.0 || r[0] + r[2] > w + 1e-6 || r[1] + r[3] > h + 1e-6));
            if !ok {
                return Err(format!("{wh} ({lid}): region must be [x, y, w, h] inside the frame"));
            }
            out.insert("region".into(), Value::from(r.unwrap()));
        }
        if l.get("lock").is_some_and(truthy) {
            out.insert("lock".into(), Value::Bool(true));
        }
        if let Some(sd) = l.get("seed").filter(|v| !v.is_null()) {
            let sd = int_of(sd).filter(|x| (0..=kit::SEED_MAX).contains(x)).ok_or_else(|| format!("{wh} ({lid}): seed must be an int in [0, {}]", kit::SEED_MAX))?;
            out.insert("seed".into(), Value::from(sd));
        }
        if let Some(pin) = l.get("pin").filter(|v| !v.is_null()) {
            if l.get("composer").is_some_and(|v| !v.is_null()) {
                return Err(format!("{wh} ({lid}): a composer layer is held still by its seed, not a pin"));
            }
            out.insert("pin".into(), valid_pin(pin, &format!("{wh} ({lid})"))?);
            out.insert("lock".into(), Value::Bool(true));
        }
        let lrend = l.get("renderer").filter(|v| !v.is_null());
        if lrend.is_some() && kind != "lines" && kind != "relations" {
            return Err(format!("{wh} ({lid}): a layer-level renderer is for lines layers and relation-grown ones (a part has its own)"));
        }
        match kind {
            "relations" => {
                if let Some(r) = lrend {
                    out.insert("renderer".into(), kit::module_spec("renderer", r, &wh, lib)?);
                }
            }
            "part" => {
                let p = l["part"].as_object().filter(|p| p.contains_key("voice")).ok_or_else(|| format!("{wh} ({lid}): part needs a voice"))?;
                let mut q = Map::new();
                q.insert("voice".into(), kit::module_spec("voice", &p["voice"], &wh, lib)?);
                let mods = match p.get("modulators").filter(|v| truthy(v)) {
                    None => vec![],
                    Some(v) => v.as_array().ok_or_else(|| format!("{wh}: modulators must be a list"))?.clone(),
                };
                let ms = mods.iter().enumerate().map(|(j, m)| kit::module_spec("modulator", m, &format!("{wh} modulator {j}"), lib))
                    .collect::<Result<Vec<_>, _>>()?;
                q.insert("modulators".into(), Value::from(ms));
                if let Some(r) = p.get("renderer").filter(|v| !v.is_null()) {
                    q.insert("renderer".into(), kit::module_spec("renderer", r, &wh, lib)?);
                }
                out.insert("part".into(), Value::Object(q));
            }
            "lines" => {
                let mut lines = Vec::new();
                for line in l["lines"].as_array().ok_or_else(|| format!("{wh} ({lid}): lines are lists of ≥2 [x, y] points"))? {
                    let a = points_of(line).filter(|a| a.len() >= 2 && a.iter().all(|p| p.0.is_finite() && p.1.is_finite()))
                        .ok_or_else(|| format!("{wh} ({lid}): lines are lists of ≥2 [x, y] points"))?;
                    lines.push(Value::from(a.iter().map(|p| json!([pyfloat::round_ndigits(p.0, 4), pyfloat::round_ndigits(p.1, 4)]))
                        .collect::<Vec<_>>()));
                }
                out.insert("lines".into(), Value::from(lines));
                if let Some(r) = lrend {
                    out.insert("renderer".into(), kit::module_spec("renderer", r, &wh, lib)?);
                }
            }
            _ => {
                let c = l["composer"].as_object().ok_or_else(|| format!("{wh} ({lid}): composer must be a dict"))?.clone();
                for k2 in ["frame", "seed"] {
                    if c.contains_key(k2) {
                        return Err(format!("{wh} ({lid}): a composer layer's frame and seed come from the score"));
                    }
                }
                if !c.contains_key("arranger") {
                    return Err(format!("{wh} ({lid}): composer needs an arranger"));
                }
                let probe = out.get("region").map(|r| r.as_array().unwrap().iter().map(f).collect::<Vec<_>>())
                    .unwrap_or_else(|| vec![margin, margin, w - 2.0 * margin, h - 2.0 * margin]);
                let mut pr = c.clone();
                pr.insert("frame".into(), json!([pyfloat::max(probe[2], 10.0), pyfloat::max(probe[3], 10.0)]));
                pr.insert("seed".into(), Value::from(0));
                kit::validate(&Value::Object(pr), lib)?;
                out.insert("composer".into(), Value::Object(c));
            }
        }
        layers.push(Value::Object(out));
    }

    let pos: HashMap<&str, usize> = ids.iter().enumerate().map(|(k, x)| (x.as_str(), k)).collect();
    let groups = s.get("budget_groups").filter(|v| truthy(v)).cloned().unwrap_or_else(|| Value::Object(Map::new()));
    let gm = groups.as_object().filter(|g| g.iter().all(|(n, b)| word(n) && int_of(b).is_some_and(|b| (0..=100_000).contains(&b))))
        .ok_or("score: budget_groups is {name: int in [0, 100000]} (firings shared by its relations)")?.clone();
    let mut relations: Vec<Value> = Vec::new();
    let mut rids: Vec<String> = Vec::new();
    let rel_in = s.get("relations").filter(|v| truthy(v)).map(|v| v.as_array().cloned().ok_or("score: relations must be a list")).transpose()?
        .unwrap_or_default();
    for (j, r) in rel_in.iter().enumerate() {
        let wh = format!("relation {j}");
        let r = r.as_object().ok_or_else(|| format!("{wh}: must be a dict"))?;
        let mut bad: Vec<&String> = r.keys().filter(|x| !REL.contains(&x.as_str())).collect();
        bad.sort();
        if !bad.is_empty() {
            return Err(format!("{wh}: unknown key(s) {bad:?}"));
        }
        let rid = ident(r.get("id").unwrap_or(&Value::from(format!("R{j}"))), &wh)?;
        if rids.contains(&rid) {
            return Err(format!("{wh}: duplicate id {rid:?}"));
        }
        rids.push(rid.clone());
        let rel = relation(&r.get("kind").map(py_str).unwrap_or_default())?;
        let raw_src = r.get("src").cloned().unwrap_or_else(|| Value::from("*"));
        let srcs: Option<Vec<String>> = match &raw_src {
            Value::Array(a) => {
                if rel.phase != Phase::Grow || !(2..=8).contains(&a.len()) {
                    return Err(format!("{wh} ({rid}): a list src (2–8 layers) is for grow relations"));
                }
                let v: Vec<String> = a.iter().map(py_str).collect();
                if v.iter().collect::<HashSet<_>>().len() != v.len() {
                    return Err(format!("{wh} ({rid}): src lists a layer twice"));
                }
                Some(v)
            }
            _ => None,
        };
        let src = srcs.as_ref().map(|v| v.join("+")).unwrap_or_else(|| py_str(&raw_src));
        let dst = r.get("dst").map(py_str).unwrap_or_else(|| "*".into());
        let side_list: Vec<(&str, &str)> = srcs.as_ref().map(|v| v.iter().map(|x| ("src", x.as_str())).collect())
            .unwrap_or_else(|| vec![("src", src.as_str())]).into_iter().chain([("dst", dst.as_str())]).collect();
        for (side, v) in &side_list {
            if *v != "*" && !pos.contains_key(v) {
                return Err(format!("{wh} ({rid}): {side} {v:?} is not a layer; have {ids:?}"));
            }
        }
        let src_one: Vec<&str> = srcs.as_ref().map(|v| v.iter().map(String::as_str).collect()).unwrap_or_else(|| vec![src.as_str()]);
        if src_one.iter().any(|x| *x != "*" && *x == dst) {
            return Err(format!("{wh} ({rid}): src and dst are the same layer"));
        }
        if rel.phase == Phase::Grow {
            if dst == "*" {
                return Err(format!("{wh} ({rid}): a grow relation needs one dst layer"));
            }
            for x in &src_one {
                if *x != "*" && pos[x] >= pos[dst.as_str()] {
                    return Err(format!("{wh} ({rid}): a grow relation hears an EARLIER layer ({x} is not before {dst})"));
                }
            }
        }
        let p = r.get("p").cloned().unwrap_or_else(|| Value::from(1.0));
        let pf = match &p {
            Value::Number(n) => n.as_f64().unwrap(),
            _ => return Err(format!("{wh} ({rid}): p must be in [0, 1]")),
        };
        if !(0.0..=1.0).contains(&pf) {
            return Err(format!("{wh} ({rid}): p must be in [0, 1]"));
        }
        let mut rout = Map::new();
        rout.insert("id".into(), Value::from(rid.clone()));
        rout.insert("kind".into(), Value::from(rel.id.clone()));
        rout.insert("src".into(), srcs.as_ref().map(|v| Value::from(v.clone())).unwrap_or_else(|| Value::from(src.clone())));
        rout.insert("dst".into(), Value::from(dst.clone()));
        rout.insert("p".into(), Value::from(pf));
        rout.insert("params".into(), Value::Object(rel_validate(rel, r.get("params"), &format!("{wh} ({rid})"))?));
        rout.insert("note".into(), Value::from(str_or(r.get("note"), "")));
        let has = |k: &str| r.get(k).is_some_and(|v| !v.is_null());
        if ["except", "roles", "not_roles"].iter().any(|k| has(k)) && src != "*" && dst != "*" {
            return Err(format!("{wh} ({rid}): except / roles / not_roles filter a \"*\" side; this relation has none"));
        }
        for (side, v) in [("src", &src), ("dst", &dst)] {
            if v != "*" && ["except", "roles", "not_roles"].iter().any(|k| has(&format!("{side}_{k}"))) {
                return Err(format!("{wh} ({rid}): {side}_except / {side}_roles / {side}_not_roles filter a \"*\" {side}; this relation's {side} is {v:?}"));
            }
        }
        for k2 in ["except", "src_except", "dst_except"] {
            if has(k2) {
                let ex = &r[k2];
                let ok = ex.as_array().is_some_and(|a| a.iter().all(|v| v.as_str().is_some_and(|x| pos.contains_key(x))));
                if !ok {
                    return Err(format!("{wh} ({rid}): {k2} is a list of layer ids; have {ids:?}"));
                }
                rout.insert(k2.into(), Value::from(ex.as_array().unwrap().iter().map(py_str).collect::<Vec<_>>()));
            }
        }
        for k2 in ["roles", "not_roles", "src_roles", "src_not_roles", "dst_roles", "dst_not_roles"] {
            if has(k2) {
                let v = &r[k2];
                if !v.as_array().is_some_and(|a| a.iter().all(Value::is_string)) {
                    return Err(format!("{wh} ({rid}): {k2} is a list of role names"));
                }
                rout.insert(k2.into(), v.clone());
            }
        }
        if has("seed") {
            let sd = int_of(&r["seed"]).filter(|x| (0..=kit::SEED_MAX).contains(x)).ok_or_else(|| format!("{wh} ({rid}): seed must be an int in [0, {}]", kit::SEED_MAX))?;
            rout.insert("seed".into(), Value::from(sd));
        }
        if has("budget_group") {
            let g = &r["budget_group"];
            if !g.as_str().is_some_and(|g| gm.contains_key(g)) {
                return Err(format!("{wh} ({rid}): budget_group {g} is not in the score's budget_groups"));
            }
            rout.insert("budget_group".into(), g.clone());
        }
        if has("budget") {
            let b = int_of(&r["budget"]).filter(|x| (0..=100_000).contains(x)).ok_or_else(|| format!("{wh} ({rid}): budget is an int in [0, 100000] (firings across all pairs)"))?;
            rout.insert("budget".into(), Value::from(b));
        }
        relations.push(Value::Object(rout));
    }
    for l in &layers {
        let id = l["id"].as_str().unwrap();
        let has_geom = ["part", "lines", "composer", "pin"].iter().any(|k| l.get(*k).is_some());
        let grown = relations.iter().any(|r| r["dst"] == id && relation(r["kind"].as_str().unwrap()).is_ok_and(|x| x.phase == Phase::Grow));
        if !has_geom && !grown {
            return Err(format!("layer {id:?}: has no part / lines / composer, so a grow relation must draw it"));
        }
    }
    let devices = s.get("devices").filter(|v| truthy(v)).cloned().unwrap_or_else(|| json!([]));
    let decisions = s.get("decisions").filter(|v| truthy(v)).cloned().unwrap_or_else(|| json!({}));
    let mut out = Map::new();
    out.insert("version".into(), Value::from(SCORE_VERSION));
    out.insert("frame".into(), json!([w, h]));
    out.insert("seed".into(), Value::from(seed));
    out.insert("margin".into(), Value::from(margin));
    out.insert("renderer".into(), renderer);
    out.insert("layers".into(), Value::from(layers));
    out.insert("relations".into(), Value::from(relations));
    out.insert("devices".into(), devices);
    out.insert("decisions".into(), decisions);
    if !gm.is_empty() {
        out.insert("budget_groups".into(), Value::Object(gm));
    }
    for k in ["label", "notes"] {
        if let Some(v) = s.get(k).filter(|v| truthy(v)) {
            out.insert(k.into(), Value::from(py_str(v)));
        }
    }
    Ok(out)
}

/// `Relation.validate(spec)`: every param, defaults filled, in declaration order.
fn rel_validate(rel: &RelSpec, spec: Option<&Value>, wh: &str) -> Result<Map<String, Value>, String> {
    let empty = Map::new();
    let spec = match spec {
        None | Some(Value::Null) => &empty,
        Some(Value::Object(m)) => m,
        Some(v) if !truthy(v) => &empty,
        Some(_) => return Err(format!("{wh}: relation params must be a dict")),
    };
    let mut bad: Vec<&String> = spec.keys().filter(|k| !rel.params.iter().any(|p| &p.name == *k)).collect();
    bad.sort();
    if !bad.is_empty() {
        return Err(format!("{wh}: relation {:?} has no param(s) {bad:?}", rel.id));
    }
    let mut out = Map::new();
    for p in &rel.params {
        let v = spec.get(&p.name).unwrap_or(&p.default);
        out.insert(p.name.clone(), p.validate(v, &format!("{wh} ({})", rel.id))?);
    }
    Ok(out)
}

// ---------------------------------------------------------------------------
// the executor (`_synth.run`)
// ---------------------------------------------------------------------------

fn layer_seed(rec: &Map<String, Value>, l: &Value, k: usize) -> i64 {
    l.get("seed").and_then(Value::as_i64).unwrap_or_else(|| rec["seed"].as_i64().unwrap() + k as i64)
}

fn region(rec: &Map<String, Value>, l: &Value) -> [f64; 4] {
    if let Some(r) = l.get("region").and_then(Value::as_array) {
        return [f(&r[0]), f(&r[1]), f(&r[2]), f(&r[3])];
    }
    let fr = rec["frame"].as_array().unwrap();
    let m = f(&rec["margin"]);
    [m, m, f(&fr[0]) - 2.0 * m, f(&fr[1]) - 2.0 * m]
}

fn renderer_of<'a>(rec: &'a Map<String, Value>, l: &'a Value) -> &'a Value {
    if let Some(p) = l.get("part") {
        return p.get("renderer").unwrap_or(&rec["renderer"]);
    }
    l.get("renderer").unwrap_or(&rec["renderer"])
}

fn pen_mm(spec: &Value) -> Option<f64> {
    match spec.get("pen") {
        Some(Value::Number(n)) => Some(pyfloat::round_ndigits(n.as_f64().unwrap(), 4)),
        _ => None,
    }
}

/// `_layer_tags(rec, L, k)`.
fn layer_tags(rec: &Map<String, Value>, l: &Value, k: usize) -> Vec<(&'static str, Value)> {
    let mut t = vec![("layer", l["id"].clone()), ("score_layer", l["id"].clone()), ("part", Value::from(k)),
                     ("of_role", l["role"].clone()), ("colour", l["pen"].clone())];
    if l.get("composer").is_none() {
        if let Some(pm) = pen_mm(renderer_of(rec, l)) {
            t.push(("pen_mm", Value::from(pm)));
        }
    }
    t
}

/// The layer tags laid on a mark, as `{**meta, **tags}` (its typed `of_role` too).
fn tagged_mark(mut m: Mark, tags: &[(&str, Value)], role: &str, k: usize) -> Mark {
    let kv: Vec<(&str, Option<Value>)> = tags.iter().map(|(a, b)| (*a, Some(b.clone()))).collect();
    m = with_meta(m, &kv);
    m.meta.of_role = Some(intern(role));
    m.part = k;
    m
}

/// A mark built from a pin's JSON (`_pinned`) or from a literal line.
fn mark_from_json(m: &Value) -> Result<Mark, String> {
    let pts = points_of(&m["points"]).ok_or("pin mark points")?;
    let mut mk = Mark::new(pts);
    for (c, v) in m["channels"].as_object().into_iter().flatten() {
        let vals: Vec<f64> = v.as_array().unwrap().iter().map(|x| num_like(x).unwrap()).collect();
        if c == "age" {
            mk.age = Some(vals);
        } else {
            mk.ch.insert(c.clone(), vals);
        }
    }
    let meta = m["meta"].as_object().cloned().unwrap_or_default();
    // the typed meta the kit's renderers read (a pinned mark keeps what it was drawn with)
    for k in ["prosody", "fit_prosody"] {
        if meta.contains_key(k) {
            return np(format!("a pinned mark with meta {k:?}"));
        }
    }
    let flex = |v: Option<&Value>| v.and_then(Value::as_str).map(|s| super::kitfound::FLEXOKI.iter().find(|(k, _)| *k == s).map(|(k, _)| *k)
        .unwrap_or_else(|| intern(s)));
    mk.meta.ink = flex(meta.get("ink"));
    mk.meta.pen = meta.get("pen").and_then(Value::as_f64);
    mk.meta.draw = meta.get("draw").and_then(Value::as_str).map(intern);
    mk.meta.nib_style = meta.get("nib_style").and_then(Value::as_str).map(intern);
    mk.meta.voice_ink = flex(meta.get("voice_ink"));
    mk.meta.register = meta.get("register").and_then(Value::as_str).map(intern);
    mk.meta.swell = meta.get("swell").and_then(Value::as_object).map(|o| Arc::new(o.clone()));
    mk.meta.text = meta.get("text").is_some_and(truthy);
    mk.meta.line = meta.get("line").and_then(Value::as_u64).map(|x| x as usize);
    mk.meta.vrole = match meta.get("voice_id").and_then(Value::as_str) {
        Some("annotate") => Some("chart"),
        Some(v) if v.starts_with("measure:") => Some(intern(&v[8..])),
        _ => None,
    };
    mk.meta.syn = Some(Arc::new(meta));
    Ok(mk)
}

/// `_pinned(rec, L, k, which)`.
fn pinned(rec: &Map<String, Value>, l: &Value, k: usize, which: &str) -> Result<Vec<M>, String> {
    let t = layer_tags(rec, l, k);
    let pin = &l["pin"];
    let grown = pin["marks"].as_array().unwrap();
    let mut out = Vec::new();
    for (i, m) in pin[which].as_array().unwrap().iter().enumerate() {
        let m = unshared(m, grown);
        let mut mk = mark_from_json(&m)?;
        let own = sget(&mk, "own_pen").is_some_and(truthy);
        let has_pen = sget(&mk, "pen_mm").is_some();
        let kv: Vec<(&str, Option<Value>)> = t.iter().filter(|(a, _)| !(*a == "colour" && own) && !(*a == "pen_mm" && has_pen))
            .map(|(a, b)| (*a, Some(b.clone()))).collect();
        mk = with_meta(mk, &kv);
        if sget(&mk, "mid").is_none() {
            mk = with_meta(mk, &[("mid", Some(Value::from(format!("{}:{i}", l["id"].as_str().unwrap()))))]);
        }
        if sget(&mk, "mid_s0").is_none() {
            mk = with_meta(mk, &[("mid_s0", Some(Value::from(0.0)))]);
        }
        mk.meta.of_role = Some(intern(l["role"].as_str().unwrap()));
        mk.part = k;
        out.push(Arc::new(mk));
    }
    Ok(out)
}

/// A sealed composer's sheet, placed in its region.
struct Sealed {
    recipe: Map<String, Value>,
    inks: Vec<Ink>,
    marks0: Option<Vec<M>>,
}

/// `_grow_layer(rec, L, k, ...)`.
fn grow_layer(rec: &Map<String, Value>, l: &Value, k: usize, lib: &FrozenLibrary, sealed: &mut HashMap<String, Sealed>) -> Result<Vec<Mark>, String> {
    let fr = rec["frame"].as_array().unwrap();
    let (w, h) = (f(&fr[0]), f(&fr[1]));
    let bx = region(rec, l);
    if let Some(p) = l.get("part") {
        if let Some(why) = kit::unported(&json!({"parts": [p]})) {
            return np(why);
        }
        let mut spec = p.as_object().unwrap().clone();
        spec.remove("renderer");
        let seed = layer_seed(rec, l, k);
        let part = kit::Part { index: k, spec, seed, frame: [w, h], sheet_seed: rec["seed"].as_i64().unwrap(), lib };
        return part.run(bx);
    }
    if let Some(lines) = l.get("lines") {
        return Ok(lines.as_array().unwrap().iter().map(|line| {
            let m = Mark::new(points_of(line).unwrap());
            with_meta(m, &[("lines", Some(Value::Bool(true)))])
        }).collect());
    }
    let Some(c) = l.get("composer") else { return Ok(Vec::new()) };
    let [x0, y0, cw, ch] = bx;
    let mut sub = c.as_object().unwrap().clone();
    sub.insert("frame".into(), json!([cw, ch]));
    sub.insert("seed".into(), Value::from(layer_seed(rec, l, k)));
    let subv = Value::Object(sub);
    if let Some(why) = kit::unported(&subv) {
        return np(why);
    }
    let srec = kit::validate(&subv, lib)?;
    let (marks, inks) = kit::run_sheet(&srec, lib)?;
    let placed: Vec<Mark> = marks.iter().map(|m| {
        let mut t = m.transformed(1.0, (x0, y0));
        let inner_layer = sget(m, "layer").cloned().unwrap_or(Value::Null);
        t = with_meta(t, &[("inner_layer", Some(inner_layer)), ("inner_part", Some(Value::from(m.part)))]);
        t
    }).collect();
    let inks = inks.into_iter().map(|i| Ink { points: i.points.iter().map(|p| (p.0 + x0, p.1 + y0)).collect(), ..i }).collect();
    sealed.insert(l["id"].as_str().unwrap().to_string(), Sealed { recipe: srec, inks, marks0: None });
    Ok(placed)
}

/// `_tag(marks, L, k, rec, sealed)`.
fn tag_marks(marks: Vec<Mark>, rec: &Map<String, Value>, l: &Value, k: usize, sealed: &HashMap<String, Sealed>) -> Vec<M> {
    let t = layer_tags(rec, l, k);
    let lid = l["id"].as_str().unwrap();
    let role = l["role"].as_str().unwrap();
    let sub = sealed.get(lid).map(|s| &s.recipe);
    marks.into_iter().enumerate().map(|(i, m)| {
        let mut kv: Vec<(&str, Value)> = t.clone();
        kv.push(("mid", Value::from(format!("{lid}:{i}"))));
        kv.push(("mid_s0", Value::from(0.0)));
        if let Some(sub) = sub {
            let j = sget(&m, "inner_part").and_then(Value::as_u64).unwrap_or(0) as usize;
            let parts = sub["parts"].as_array().unwrap();
            let r = if j < parts.len() { parts[j].get("renderer").unwrap_or(&sub["renderer"]) } else { &sub["renderer"] };
            if let Some(pm) = pen_mm(r) {
                kv.push(("pen_mm", Value::from(pm)));
            }
        }
        Arc::new(tagged_mark(m, &kv, role, k))
    }).collect()
}

/// `_wild_ok(R, L, side)`.
fn wild_ok(r: &Value, l: &Value, side: Option<&str>) -> bool {
    let id = l["id"].as_str().unwrap();
    let role = l["role"].as_str().unwrap();
    let pres: Vec<String> = std::iter::once(String::new()).chain(side.map(|s| format!("{s}_"))).collect();
    for pre in pres {
        let list = |k: &str| r.get(format!("{pre}{k}")).and_then(Value::as_array);
        if list("except").is_some_and(|a| a.iter().any(|v| v == id))
            || list("roles").is_some_and(|a| !a.iter().any(|v| v == role))
            || list("not_roles").is_some_and(|a| a.iter().any(|v| v == role)) {
            return false;
        }
    }
    true
}

fn visible<'a>(layers: &'a [Value], k: usize, r: &Value, side: &str) -> Vec<&'a str> {
    layers[..k].iter().filter(|l| l["role"] != UNSEEN && wild_ok(r, l, Some(side))).map(|l| l["id"].as_str().unwrap()).collect()
}

/// `_pairs(R, k, layers, pos)`.
fn pairs(r: &Value, k: usize, layers: &[Value], pos: &HashMap<String, usize>) -> Vec<(String, String)> {
    let cur = layers[k]["id"].as_str().unwrap();
    let vis_cur = layers[k]["role"] != UNSEEN;
    let (s, d) = (r["src"].as_str().unwrap_or(""), r["dst"].as_str().unwrap());
    let o = |a: &str, b: &str| (a.to_string(), b.to_string());
    if s == "*" && d == "*" {
        return if vis_cur && wild_ok(r, &layers[k], Some("dst")) { visible(layers, k, r, "src").into_iter().map(|i| o(i, cur)).collect() } else { vec![] };
    }
    if s == "*" {
        if d == cur {
            return visible(layers, k, r, "src").into_iter().map(|i| o(i, d)).collect();
        }
        return if vis_cur && pos[d] < k && wild_ok(r, &layers[k], Some("src")) { vec![o(cur, d)] } else { vec![] };
    }
    if d == "*" {
        if s == cur {
            return visible(layers, k, r, "dst").into_iter().map(|j| o(s, j)).collect();
        }
        return if vis_cur && pos[s] < k && wild_ok(r, &layers[k], Some("dst")) { vec![o(s, cur)] } else { vec![] };
    }
    if pos[s].max(pos[d]) == k { vec![o(s, d)] } else { vec![] }
}

fn phase_of(r: &Value) -> Phase {
    relation(r["kind"].as_str().unwrap()).map(|x| x.phase).unwrap_or(Phase::Contact)
}

/// `_keep_meta(new, tags)`.
fn keep_meta(new: Vec<M>, tags: &[(&'static str, Value)], role: &str, k: usize) -> Vec<M> {
    new.into_iter().map(|m| {
        let own = sget(&m, "own_pen").is_some_and(truthy);
        let has_pen = sget(&m, "pen_mm").is_some();
        let want: Vec<(&str, Value)> = tags.iter().filter(|(a, _)| !(*a == "colour" && own) && !(*a == "pen_mm" && has_pen))
            .map(|(a, b)| (*a, b.clone())).collect();
        if want.iter().all(|(a, b)| sget(&m, a).is_some_and(|v| kit::py_eq(v, b))) {
            m
        } else {
            Arc::new(tagged_mark((*m).clone(), &want, role, k))
        }
    }).collect()
}

/// `_r(v)`: values rounded to 2 places.
fn r2(v: &Value) -> Value {
    match v.as_array() {
        Some(a) => Value::from(a.iter().map(|x| pyfloat::round_ndigits(x.as_f64().unwrap_or(f64::NAN), 2)).collect::<Vec<_>>()),
        None => Value::Null,
    }
}

/// `_mark_ref(marks, i, s, s0_key)`.
fn mark_ref(marks: &[M], i: Option<&Value>, s: Option<&Value>) -> Option<(Value, Option<Value>)> {
    let i = i.and_then(int_of).filter(|&i| i >= 0 && (i as usize) < marks.len())? as usize;
    let m = &marks[i];
    let mid = sget(m, "mid")?.clone();
    let s0 = mid_s0(m);
    let s_u = s.filter(|v| !v.is_null()).map(|s| {
        Value::from(s.as_array().into_iter().flatten().map(|v| pyfloat::round_ndigits(v.as_f64().unwrap_or(f64::NAN) + s0, 2)).collect::<Vec<_>>())
    });
    Some((mid, s_u))
}

struct Play<'a> {
    rec: &'a Map<String, Value>,
    layers: &'a [Value],
    lib: &'a FrozenLibrary,
    ground: Ground,
    log: Vec<Map<String, Value>>,
    spent: HashMap<String, i64>,
    unseen: HashSet<String>,
    tags: HashMap<String, (Vec<(&'static str, Value)>, usize)>,
}

impl Play<'_> {
    /// `_apply(rec, R, src_id, dst_id, k, ...)`.
    fn apply(&mut self, r: &Value, src_id: &str, dst_id: &str, k: usize) -> Result<(), String> {
        let rid = r["id"].as_str().unwrap();
        let kind = r["kind"].as_str().unwrap();
        let rel = relation(kind)?;
        let budget = r.get("budget").and_then(Value::as_i64);
        let mut left = budget.map(|b| (b - self.spent.get(rid).copied().unwrap_or(0)).max(0));
        let grp = r.get("budget_group").and_then(Value::as_str);
        if let Some(g) = grp {
            let gl = (self.rec["budget_groups"][g].as_i64().unwrap() - self.spent.get(&format!("group:{g}")).copied().unwrap_or(0)).max(0);
            left = Some(match left { None => gl, Some(l) => l.min(gl) });
        }
        let seed = r.get("seed").and_then(Value::as_i64).unwrap_or_else(|| self.rec["seed"].as_i64().unwrap());
        let fr = self.rec["frame"].as_array().unwrap();
        let srcs: Option<Vec<&str>> = r["src"].as_array().map(|_| src_id.split('+').collect());
        let mut base = Map::new();
        base.insert("relation".into(), Value::from(rid));
        base.insert("kind".into(), Value::from(kind));
        base.insert("src".into(), Value::from(srcs.as_ref().map(|s| s[0]).unwrap_or(src_id)));
        base.insert("dst".into(), Value::from(dst_id));
        base.insert("step".into(), Value::from(k));
        if let Some(s) = &srcs {
            base.insert("srcs".into(), Value::from(s.iter().map(|x| x.to_string()).collect::<Vec<_>>()));
        }
        let p = f(&r["p"]);
        let out = {
            let rctx = RCtx { frame: [f(&fr[0]), f(&fr[1])], sheet_seed: seed, rid, kind, src: src_id, dst: dst_id, step: k,
                              ground: &self.ground, left, lib: self.lib };
            if p < 1.0 && rctx.rng(&[Tag::Str("p")]).random() >= p {
                let mut e = base.clone();
                e.insert("outcome".into(), Value::from("silent"));
                self.log.push(e);
                return Ok(());
            }
            if left == Some(0) {
                let mut e = base.clone();
                e.insert("outcome".into(), Value::from("spent"));
                self.log.push(e);
                return Ok(());
            }
            let src: Vec<M> = if let Some(s) = &srcs {
                s.iter().flat_map(|lid| self.ground.get(lid).iter().cloned()).collect()
            } else if src_id == "*" {
                let upto = self.ground.index(dst_id).unwrap_or(self.ground.order.len());
                let mut v = Vec::new();
                for lid in &self.ground.order[..upto] {
                    let l = &self.layers[self.tags[lid].1];
                    if !self.unseen.contains(lid) && wild_ok(r, l, Some("src")) {
                        v.extend(self.ground.get(lid).iter().cloned());
                    }
                }
                v
            } else {
                self.ground.get(src_id).to_vec()
            };
            let dst: Vec<M> = self.ground.get(dst_id).to_vec();
            let o = call(kind, &rctx, &src, &dst, r["params"].as_object().unwrap())?;
            if rel.phase == Phase::Grow && o.src.is_some() {
                return Err(format!("relation {rid:?} ({kind}): a grow relation may not rewrite its src (the past)"));
            }
            (o, src, dst)
        };
        let (o, src, dst) = out;
        if let Some(nd) = o.dst {
            let (t, kk) = &self.tags[dst_id];
            let role = self.layers[*kk]["role"].as_str().unwrap();
            let v = keep_meta(nd, t, role, *kk);
            self.ground.set(dst_id, v);
        }
        if let Some(ns) = o.src {
            if src_id != "*" && srcs.is_none() {
                let (t, kk) = &self.tags[src_id];
                let role = self.layers[*kk]["role"].as_str().unwrap();
                let v = keep_meta(ns, t, role, *kk);
                self.ground.set(src_id, v);
            }
        }
        for mut e in o.events {
            let outcome = e.remove("outcome").map(|v| py_str(&v)).unwrap_or_else(|| "fired".into());
            let mut evm = base.clone();
            evm.insert("outcome".into(), Value::from(outcome.clone()));
            for key in ["at", "s", "s_src"] {
                if let Some(v) = e.remove(key) {
                    evm.insert(key.into(), r2(&v));
                }
            }
            for (a, b) in e {
                evm.insert(a, b);
            }
            if let Some((mid, s_u)) = mark_ref(&dst, evm.get("mark"), evm.get("s")) {
                evm.insert("mid".into(), mid);
                if let Some(s) = s_u {
                    evm.insert("s_uncut".into(), s);
                }
            }
            let ms = evm.get("mark_src").or_else(|| evm.get("src_mark")).cloned();
            if let Some((mid, s_u)) = mark_ref(&src, ms.as_ref(), evm.get("s_src")) {
                evm.insert("mid_src".into(), mid);
                if let Some(s) = s_u {
                    evm.insert("s_src_uncut".into(), s);
                }
            }
            self.log.push(evm);
            if !NEUTRAL.contains(&outcome.as_str()) {
                *self.spent.entry(rid.to_string()).or_insert(0) += 1;
                if let Some(g) = grp {
                    *self.spent.entry(format!("group:{g}")).or_insert(0) += 1;
                }
            }
        }
        Ok(())
    }
}

/// A played score: per layer its marks once the score had played, the inks, and the log.
pub struct Sheet {
    pub frame: [f64; 2],
    /// (score layer id, ink, its colour name or hex)
    pub inks: Vec<(String, Ink, String)>,
    pub log: Vec<Map<String, Value>>,
    /// every layer's marks once the score had played, in layer order (`sheet.marks`, what devices read)
    pub marks: Vec<M>,
}

/// `_own_pen_jobs(jobs, lib)`: marks with `own_pen` render with their own renderer and colour, after the
/// layer's own marks.
fn own_pen_jobs(jobs: Vec<(Value, Vec<M>, Option<String>)>, lib: &FrozenLibrary) -> Result<Vec<(Value, Vec<M>, Option<String>)>, String> {
    let mut out = Vec::new();
    for (spec, ms, colour) in jobs {
        let mut keys: Vec<String> = vec![String::new()];
        let mut groups: HashMap<String, (Value, Vec<M>, Option<String>)> = HashMap::new();
        groups.insert(String::new(), (spec.clone(), Vec::new(), colour.clone()));
        for m in ms {
            let op = sget(&m, "own_pen").filter(|v| truthy(v)).cloned();
            let Some(op) = op else {
                groups.get_mut("").unwrap().1.push(m);
                continue;
            };
            let o = op.as_object().ok_or_else(|| format!("own_pen must be {{colour, renderer}}, got {op}"))?;
            let rs = kit::module_spec("renderer", o.get("renderer").filter(|v| truthy(v)).unwrap_or(&spec), "own_pen", lib)?;
            let key = serde_json::to_string(&json!([o.get("colour"), rs])).unwrap();
            if !groups.contains_key(&key) {
                let c = o.get("colour").filter(|v| truthy(v)).map(py_str).or_else(|| colour.clone());
                groups.insert(key.clone(), (rs, Vec::new(), c));
                keys.push(key.clone());
            }
            groups.get_mut(&key).unwrap().1.push(m);
        }
        for k in keys {
            let g = groups.remove(&k).unwrap();
            if !g.1.is_empty() {
                out.push(g);
            }
        }
    }
    Ok(out)
}

/// `_synth.run(score)` on a validated score (devices left off).
fn run(rec: &Map<String, Value>, lib: &FrozenLibrary) -> Result<Sheet, String> {
    let layers = rec["layers"].as_array().unwrap();
    let rels = rec["relations"].as_array().unwrap();
    let pos: HashMap<String, usize> = layers.iter().enumerate().map(|(k, l)| (l["id"].as_str().unwrap().to_string(), k)).collect();
    let unseen: HashSet<String> = layers.iter().filter(|l| l["role"] == UNSEEN).map(|l| l["id"].as_str().unwrap().to_string()).collect();
    let tags: HashMap<String, (Vec<(&'static str, Value)>, usize)> =
        layers.iter().enumerate().map(|(k, l)| (l["id"].as_str().unwrap().to_string(), (layer_tags(rec, l, k), k))).collect();
    let mut play = Play { rec, layers, lib, ground: Ground::default(), log: Vec::new(), spent: HashMap::new(), unseen, tags };
    let mut sealed: HashMap<String, Sealed> = HashMap::new();
    for (k, l) in layers.iter().enumerate() {
        let lid = l["id"].as_str().unwrap();
        let acting: Vec<&Value> = rels.iter().filter(|r| (r["dst"] == lid && phase_of(r) == Phase::Grow)
            || (phase_of(r) == Phase::Contact && !pairs(r, k, layers, &pos).is_empty())).collect();
        if l.get("pin").is_some() {
            let ms = pinned(rec, l, k, "marks")?;
            play.ground.set(lid, ms);
        } else {
            let grown = grow_layer(rec, l, k, lib, &mut sealed)?;
            let ms = tag_marks(grown, rec, l, k, &sealed);
            if let Some(s) = sealed.get_mut(lid) {
                s.marks0 = Some(ms.clone());
            }
            play.ground.set(lid, ms);
            for r in &acting {
                if phase_of(r) == Phase::Grow {
                    let s_id = match r["src"].as_array() {
                        Some(a) => a.iter().map(|v| v.as_str().unwrap()).collect::<Vec<_>>().join("+"),
                        None => r["src"].as_str().unwrap().to_string(),
                    };
                    play.apply(r, &s_id, lid, k)?;
                }
            }
        }
        for r in &acting {
            if phase_of(r) == Phase::Contact {
                for (s_id, d_id) in pairs(r, k, layers, &pos) {
                    play.apply(r, &s_id, &d_id, k)?;
                }
            }
        }
    }
    for (k, l) in layers.iter().enumerate() {
        if l.get("pin").is_some_and(|p| p.get("final").is_some()) {
            let ms = pinned(rec, l, k, "final")?;
            play.ground.set(l["id"].as_str().unwrap(), ms);
        }
    }
    let fr = rec["frame"].as_array().unwrap();
    let (w, h) = (f(&fr[0]), f(&fr[1]));
    let mut inks: Vec<(String, Ink, String)> = Vec::new();
    for (k, l) in layers.iter().enumerate() {
        let lid = l["id"].as_str().unwrap();
        if l["role"] == UNSEEN {
            continue;
        }
        let pen = l["pen"].as_str().unwrap().to_string();
        let mine = play.ground.get(lid).to_vec();
        if let Some(s) = sealed.get(lid) {
            if let Some(m0) = &s.marks0 {
                if mine.len() == m0.len() && mine.iter().zip(m0).all(|(a, b)| Arc::ptr_eq(a, b)) {
                    for i in &s.inks {
                        let c = i.name.map(str::to_string).unwrap_or_else(|| pen.clone());
                        inks.push((lid.to_string(), i.clone(), c));
                    }
                    continue;
                }
            }
        }
        let mut jobs: Vec<(Value, Vec<M>, Option<String>)> = if let Some(s) = sealed.get(lid) {
            let sub = &s.recipe;
            let mut groups: BTreeMap<usize, Vec<M>> = BTreeMap::new();
            for m in &mine {
                groups.entry(sget(m, "inner_part").and_then(Value::as_u64).unwrap_or(0) as usize).or_default().push(m.clone());
            }
            let parts = sub["parts"].as_array().unwrap();
            groups.into_iter().map(|(i, ms)| (parts[i].get("renderer").unwrap_or(&sub["renderer"]).clone(), ms, None)).collect()
        } else {
            vec![(renderer_of(rec, l).clone(), mine.clone(), None)]
        };
        if mine.iter().any(|m| sget(m, "own_pen").is_some_and(truthy)) {
            jobs = own_pen_jobs(jobs, lib)?;
        }
        for (spec, ms, own) in jobs {
            let id = spec["id"].as_str().unwrap().to_string();
            if !kit_renderer_ported(&id) {
                return np(format!("kit renderer {id:?}"));
            }
            let ctx = Ctx { frame: [w, h], sheet_seed: rec["seed"].as_i64().unwrap(), box_: region(rec, l), seed: layer_seed(rec, l, k),
                            stage: "renderer".into(), module: id, lib };
            let refs: Vec<&Mark> = ms.iter().map(|m| m.as_ref()).collect();
            for i in super::kitmods::render(&ctx, spec.as_object().unwrap(), &refs)? {
                let c = own.clone().or_else(|| i.name.map(str::to_string)).unwrap_or_else(|| pen.clone());
                inks.push((lid.to_string(), i, c));
            }
        }
    }
    let marks = layers.iter().flat_map(|l| play.ground.get(l["id"].as_str().unwrap()).iter().cloned()).collect();
    Ok(Sheet { frame: [w, h], inks, log: play.log, marks })
}

/// `_synth.replay(sheet, ...)`: the written score played again with only the relations `keep` passes,
/// no devices: (its marks, its frame).
/// A refusal of the replayed score (`RecipeError`, a `KitError`) becomes the device's note.
pub fn replay(rec: &Map<String, Value>, lib: &FrozenLibrary, keep: &dyn Fn(&Value) -> bool)
              -> Result<(Vec<M>, [f64; 2]), super::devices::DevErr> {
    let mut w = rec.clone();
    let rels: Vec<Value> = rec["relations"].as_array().unwrap().iter().filter(|r| keep(r)).cloned().collect();
    w.insert("relations".into(), Value::from(rels));
    w.insert("devices".into(), Value::from(Vec::<Value>::new()));
    w.remove("parts");
    let rec2 = validate(&Value::Object(w), lib).map_err(|e| {
        // the note prints Python's str(e): its reprs quote with ' where Rust's {:?} writes "
        if e.starts_with(NOT_PORTED) { super::devices::DevErr::Other(e) } else { super::devices::DevErr::Kit(e.replace('"', "'")) }
    })?;
    let sh = run(&rec2, lib).map_err(super::devices::DevErr::Other)?;
    Ok((sh.marks, sh.frame))
}

fn kit_renderer_ported(id: &str) -> bool {
    kit::unported(&json!({"parts": [{"voice": "hand", "renderer": id}]})).is_none()
}

// ---------------------------------------------------------------------------
// the app side (`engine.layer_paths`, `clip_to_frame`, `played_summary`, `SynthesisSource._generate`)
// ---------------------------------------------------------------------------

fn flexoki_hex(name: &str) -> Option<&'static str> {
    super::kitfound::FLEXOKI.iter().find(|(k, _)| *k == name).map(|(_, v)| *v)
}

/// `engine.clip_to_frame(p, W, H)`.
fn clip_to_frame(p: Path, w: f64, h: f64) -> Result<Vec<Path>, String> {
    use crate::geom::poly::{Buffer, Geom, GeomLike, GeomOps, LINESTRING, POLYGON};
    if p.points.iter().all(|&(x, y)| 0.0 <= x && x <= w && 0.0 <= y && y <= h) {
        return Ok(vec![p]);
    }
    let bx = Geom::rect(0.0, 0.0, w, h);
    if p.filled && p.points.len() >= 4 {
        let g = Geom::polygon(&p.points)?.buffer(0.0, &Buffer::METHOD)?.intersection(&bx)?;
        let parts = if g.num_geometries() > 1 || g.type_id() > 3 { g.parts().into_iter().map(|x| x.to_owned_geom()).collect() } else { vec![g] };
        let mut out = Vec::new();
        for q in parts {
            if q.type_id() == POLYGON && !q.is_empty() {
                let r = q.exterior().coords();
                if r.len() >= 4 {
                    out.push(Path::new(r, true));
                }
            }
        }
        return Ok(out);
    }
    let g = Geom::line_string(&p.points)?.intersection(&bx)?;
    let parts = if g.type_id() > 3 { g.parts().into_iter().map(|x| x.to_owned_geom()).collect() } else { vec![g] };
    let mut out = Vec::new();
    for q in parts {
        if q.type_id() == LINESTRING && !q.is_empty() {
            let c = q.coords();
            if c.len() >= 2 {
                out.push(Path::open(c));
            }
        }
    }
    Ok(out)
}

/// `engine._tagged(inks)`'s path for one ink (simplified at 0.01 mm), or None when it has under 2 points.
fn ink_path(ink: &Ink) -> Result<Option<Path>, String> {
    use crate::geom::poly::{Geom, GeomLike, GeomOps};
    let a = if ink.points.len() >= 2 {
        let c = Geom::line_string(&ink.points)?.simplify_dp(super::handdrift::SIMPLIFY_MM)?.coords();
        if c.len() >= 2 { c } else { ink.points.clone() }
    } else {
        ink.points.clone()
    };
    if a.len() < 2 {
        return Ok(None);
    }
    if ink.closed {
        let mut pts = if a.len() >= 4 { a } else { ink.points.clone() };
        if pts[0] != pts[pts.len() - 1] {
            pts.push(pts[0]);
        }
        let n = pts.len();
        pts[n - 1] = pts[0];
        let filled = ink.filled && n >= 4;
        return Ok(Some(Path::new(pts, filled)));
    }
    Ok(Some(Path::open(a)))
}

/// What the bench draws: the document, its style runs and the preview's extra.
pub struct Drawn {
    pub doc: PathDocument,
    /// `preview_styles(doc)`: [{"color", "width", "paths"}]
    pub styles: Value,
    /// `preview_extra(doc)`: {"synthesis": {...}}
    pub extra: Value,
    /// the normalised score (`SynthesisParams(...).score`)
    pub score: Value,
}

pub enum Outcome {
    Drawn(Box<Drawn>),
    NotPorted(String),
}

/// `played_summary(sheet, score)` (less `seconds`, which `generate` fills).
fn played_summary(log: &[Map<String, Value>], rec: &Map<String, Value>) -> Value {
    let mut rel: Vec<(String, Map<String, Value>)> = rec["relations"].as_array().unwrap().iter()
        .map(|r| (r["id"].as_str().unwrap().to_string(), json!({"fired": 0, "applied": 0, "outcomes": {}}).as_object().unwrap().clone())).collect();
    let mut pairs: Vec<(String, Vec<(String, String)>)> = Vec::new();
    for e in log {
        let rid = e["relation"].as_str().unwrap();
        let i = match rel.iter().position(|(k, _)| k == rid) {
            Some(i) => i,
            None => {
                rel.push((rid.to_string(), json!({"fired": 0, "applied": 0, "outcomes": {}}).as_object().unwrap().clone()));
                rel.len() - 1
            }
        };
        let r = &mut rel[i].1;
        r["applied"] = Value::from(r["applied"].as_i64().unwrap() + 1);
        let o = e.get("outcome").and_then(Value::as_str).unwrap_or("fired").to_string();
        let oc = r["outcomes"].as_object_mut().unwrap();
        let n = oc.get(&o).and_then(Value::as_i64).unwrap_or(0) + 1;
        oc.insert(o.clone(), Value::from(n));
        if !NEUTRAL.contains(&o.as_str()) {
            r["fired"] = Value::from(r["fired"].as_i64().unwrap() + 1);
            let p = (e["src"].as_str().unwrap_or("").to_string(), e["dst"].as_str().unwrap_or("").to_string());
            match pairs.iter_mut().find(|(k, _)| k == rid) {
                Some((_, v)) => {
                    if !v.contains(&p) {
                        v.push(p);
                    }
                }
                None => pairs.push((rid.to_string(), vec![p])),
            }
        }
    }
    for (rid, mut ps) in pairs {
        ps.sort();
        let v: Vec<Value> = ps.into_iter().take(64).map(|(a, b)| json!([a, b])).collect();
        let i = rel.iter().position(|(k, _)| *k == rid).unwrap();
        rel[i].1.insert("pairs".into(), Value::from(v));
    }
    let mut decisions = rec["decisions"].as_object().cloned().unwrap_or_default();
    decisions.insert("order".into(), Value::from(rec["layers"].as_array().unwrap().iter().map(|l| l["id"].clone()).collect::<Vec<_>>()));
    let mut rm = Map::new();
    for (k, v) in rel {
        rm.insert(k, Value::Object(v));
    }
    json!({"relations": rm, "decisions": decisions})
}

fn pins_of(v: Option<&Value>) -> Result<Vec<(String, String, String)>, String> {
    let Some(v) = v.filter(|v| !v.is_null()) else { return Ok(Vec::new()) };
    let a = v.as_array().ok_or("pins: not a list")?;
    if a.len() > 128 {
        return Err("pins: at most 128".into());
    }
    let mut out = Vec::new();
    for p in a {
        let m = p.as_object().ok_or("pin: not an object")?;
        if let Some(k) = m.keys().find(|k| !["kind", "id", "version", "hash"].contains(&k.as_str())) {
            return Err(format!("pin: extra field {k}"));
        }
        let kind = m.get("kind").and_then(Value::as_str).filter(|k| ["hand", "tempo", "dance_trail", "river_stems", "corpus"].contains(k))
            .ok_or("pin: kind")?;
        let id = m.get("id").and_then(Value::as_str)
            .filter(|i| (1..=64).contains(&i.len()) && i.bytes().all(|c| c.is_ascii_alphanumeric() || b"_.-".contains(&c)))
            .ok_or("pin: id")?;
        let version = crate::params::coerce_int("version", m.get("version").ok_or("pin: version required")?)?;
        if !(1..=100_000).contains(&version) {
            return Err("pin: version".into());
        }
        let hash = m.get("hash").and_then(Value::as_str)
            .filter(|h| h.len() == 12 && h.bytes().all(|c| c.is_ascii_digit() || (b'a'..=b'f').contains(&c)))
            .ok_or("pin: hash")?;
        out.push((kind.to_string(), id.to_string(), hash.to_string()));
    }
    Ok(out)
}

/// Whether the Rust port draws Synthesis (`AXENGINE_RSSYN=0`: every caller keeps the Python door).
pub fn enabled() -> bool {
    static ON: OnceLock<bool> = OnceLock::new();
    *ON.get_or_init(|| std::env::var("AXENGINE_RSSYN").map_or(true, |v| v.trim() != "0"))
}

/// `SynthesisSource().generate(SynthesisParams(**params))` with its preview styles and extra.
pub fn generate(params: &Value, data: &Data) -> Result<Outcome, String> {
    let _kit = kit::SynthesisKit::enter();
    match generate_inner(params, data) {
        Ok(d) => Ok(Outcome::Drawn(Box::new(d))),
        Err(e) if e.starts_with(NOT_PORTED) => Ok(Outcome::NotPorted(e[NOT_PORTED.len()..].to_string())),
        Err(e) if e.contains(" is not ported") => Ok(Outcome::NotPorted(e)),
        Err(e) => Err(e),
    }
}

fn generate_inner(params: &Value, data: &Data) -> Result<Drawn, String> {
    let t0 = std::time::Instant::now();
    let p = match params {
        Value::Object(m) => m.clone(),
        Value::Null => Map::new(),
        other => return Err(format!("params must be an object, got {other}")),
    };
    if let Some(k) = p.keys().find(|k| !["score", "show", "layer", "library", "pins"].contains(&k.as_str())) {
        return Err(format!("extra field not permitted: {k}"));
    }
    let default_score = json!({"version": 2, "frame": [250.0, 175.0], "seed": 16001, "label": "one line",
        "layers": [{"id": "L0", "role": "speaker", "pen": "black", "label": "matisse speaks",
                    "part": {"voice": {"id": "hand", "hand": "matisse"}}}], "relations": []});
    let score = match p.get("score") {
        None => default_score,
        Some(v @ Value::Object(_)) => v.clone(),
        Some(_) => return Err("score: a dict".into()),
    };
    let show = match p.get("show") {
        None => "all".to_string(),
        Some(Value::String(s)) if ["all", "layer", "measure"].contains(&s.as_str()) => s.clone(),
        Some(_) => return Err("show: all | layer | measure".into()),
    };
    let layer = match p.get("layer") {
        None | Some(Value::Null) => None,
        Some(Value::String(s)) if (1..=64).contains(&s.len()) && s.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'_' || c == b'-') => Some(s.clone()),
        Some(_) => return Err("layer: a score layer id".into()),
    };
    let library = match p.get("library") {
        None | Some(Value::Null) => None,
        Some(Value::String(s)) if s.len() == 12 && s.bytes().all(|c| c.is_ascii_digit() || (b'a'..=b'f').contains(&c)) => Some(s.clone()),
        Some(_) => return Err("library: a 12-hex snapshot id".into()),
    };
    let pins = pins_of(p.get("pins"))?;
    check_bounds(&score)?;
    let lib = FrozenLibrary::open(data, Some(library.as_deref().unwrap_or(LIBRARY_SNAPSHOT)), &pins)?;
    let mut rec = validate(&score, &lib)?;
    let specs = super::devices::check_specs(rec.get("devices").filter(|v| truthy(v)), &|| lib.ids("hand"))?;
    rec.insert("devices".into(), Value::from(specs.iter().cloned().map(Value::Object).collect::<Vec<_>>()));
    check_bounds(&Value::Object(rec.clone()))?;
    let layers = rec["layers"].as_array().unwrap();
    if show == "layer" {
        let Some(l) = layer.as_ref().and_then(|id| layers.iter().find(|l| l["id"] == id.as_str())) else {
            return Err("show=layer needs `layer`, a score layer id".into());
        };
        if l["role"] == UNSEEN {
            return Err(format!("layer {:?} is unseen: it is heard, never inked", layer.unwrap()));
        }
    } else if layer.is_some() {
        return Err("`layer` is for show=layer".into());
    }
    if show == "measure" && specs.is_empty() {
        return Err("only a score with measuring devices shows its Measure layer".into());
    }
    if let Some(why) = super::devices::unported(&specs) {
        return np(why);
    }
    // every kit module the score names must be one Rust runs
    for l in layers {
        if let Some(pt) = l.get("part") {
            if let Some(why) = kit::unported(&json!({"parts": [pt]})) {
                return np(why);
            }
        }
        if let Some(c) = l.get("composer") {
            if let Some(why) = kit::unported(c) {
                return np(why);
            }
        }
    }
    for r in rec["relations"].as_array().unwrap() {
        let kind = r["kind"].as_str().unwrap();
        if !super::synrel::PORTED.contains(&kind) && !super::synlisten::PORTED.contains(&kind)
            && !super::synccolour::PORTED.contains(&kind) {
            return np(format!("relation {kind:?}"));
        }
    }
    let t1 = std::time::Instant::now();
    let sheet = run(&rec, &lib)?;
    let t2 = std::time::Instant::now();
    // the app's device layer (`devices.apply` over `apply_devices`) on the played sheet
    let (mut all_inks, mut notes, mut frame) = (Vec::new(), None, sheet.frame);
    if specs.is_empty() {
        all_inks.extend(sheet.inks.iter().map(|(l, i, c)| (l.clone(), i.clone(), c.clone())));
    } else {
        let index: HashMap<&str, usize> = layers.iter().enumerate().map(|(k, l)| (l["id"].as_str().unwrap(), k)).collect();
        let process = super::devread::Process {
            lib: &lib,
            rec: &rec,
            log: &sheet.log,
            ink_info: sheet.inks.iter().map(|(l, _, c)| (index[l.as_str()], c.clone())).collect(),
            stems: lib.used_stems.lock().unwrap().iter().cloned().collect(),
            sealed: layers.iter().filter(|l| l.get("composer").is_some())
                .map(|l| (l["id"].as_str().unwrap().to_string(), super::devread::technique(l))).collect(),
        };
        let ds = super::devices::DevSheet { frame: sheet.frame, marks: &sheet.marks, inks: sheet.inks.iter().map(|(_, i, _)| i).collect(),
                                            seed: rec["seed"].as_i64().unwrap(), process: Some(process) };
        let ap = super::devices::apply(&ds, &specs)?;
        let dev = |d: super::devices::DInk| (MEASURE.to_string(), Ink { points: d.points, closed: d.closed, filled: false, pen: d.pen, part: 0,
                                                                        role: None, name: None }, d.colour);
        all_inks.extend(ap.under.into_iter().map(dev));
        all_inks.extend(sheet.inks.iter().map(|(l, i, c)| (l.clone(), i.clone(), c.clone())));
        all_inks.extend(ap.over.into_iter().map(dev));
        notes = Some(ap.notes);
        frame = ap.frame;
    }
    let (w, h) = (frame[0], frame[1]);
    // layer_paths
    let mut by: HashMap<String, Vec<(Path, (String, f64))>> = HashMap::new();
    for (lid, ink, colour) in &all_inks {
        let Some(path) = ink_path(ink)? else { continue };
        let hex = if colour.starts_with('#') { colour.clone() } else { flexoki_hex(colour).unwrap_or(INK_HEX).to_string() };
        for q in clip_to_frame(path, w, h)? {
            by.entry(lid.clone()).or_default().push((q, (hex.clone(), ink.pen)));
        }
    }
    let mut groups: Vec<(&Value, Vec<(Path, (String, f64))>)> = Vec::new();
    for l in layers {
        let id = l["id"].as_str().unwrap();
        if l["role"] == UNSEEN {
            continue;
        }
        if let Some(items) = by.get(id).filter(|v| !v.is_empty()) {
            groups.push((l, items.clone()));
        }
    }
    let measure_spec = json!({"id": MEASURE, "label": "Measure", "pen": null, "role": "measure"});
    if let Some(items) = by.remove(MEASURE).filter(|v| !v.is_empty()) {
        if !specs.is_empty() && specs.iter().all(|d| d.get("place").and_then(Value::as_str) == Some("under")) {
            groups.insert(0, (&measure_spec, items));
        } else {
            groups.push((&measure_spec, items));
        }
    }
    if show == "layer" {
        groups.retain(|(l, _)| l["role"] != "measure" && Some(l["id"].as_str().unwrap()) == layer.as_deref());
    } else if show == "measure" {
        groups.retain(|(l, _)| l["role"] == "measure");
    }
    let mut doc_layers = Vec::new();
    let mut styles: Vec<(String, f64)> = Vec::new();
    let mut index = Vec::new();
    for (k, (l, items)) in groups.into_iter().enumerate() {
        if l["role"] == "measure" && l["pen"].is_null() {
            let colour = measure_colour(&items);
            index.push(json!({"id": MEASURE, "role": "measure", "pen": null, "paths": items.len()}));
            styles.extend(items.iter().map(|(_, s)| s.clone()));
            doc_layers.push(Layer::new(k as i64 + 1, MEASURE_NAME, &colour, items.into_iter().map(|(p, _)| p).collect()));
            continue;
        }
        let pen = l["pen"].as_str().unwrap();
        let colour = flexoki_hex(pen).ok_or_else(|| format!("Layer: the pen {pen:?} is not a Flexoki ink"))?;
        let name = l["label"].as_str().filter(|s| !s.is_empty()).unwrap_or(l["id"].as_str().unwrap());
        index.push(json!({"id": l["id"], "role": l["role"], "pen": pen, "paths": items.len()}));
        styles.extend(items.iter().map(|(_, s)| s.clone()));
        doc_layers.push(Layer::new(k as i64 + 1, name, colour, items.into_iter().map(|(p, _)| p).collect()));
    }
    let label = rec.get("label").and_then(Value::as_str).unwrap_or("");
    let mut tag = format!("synthesis {label} seed {} (kit {FROZEN_FROM}, library {})", rec["seed"], lib.snapshot_id);
    if show != "all" {
        tag.push_str(&format!(" {show} {}", layer.as_deref().unwrap_or("")));
    }
    let source = tag.replace("  ", " ").trim().to_string();
    let doc = PathDocument { layers: doc_layers, width: Some(w), height: Some(h), source };
    // preview_styles: runs of (colour, width rounded to 3)
    let mut runs: Vec<Value> = Vec::new();
    for (c, wd) in styles {
        let wr = pyfloat::round_ndigits(wd, 3);
        if let Some(last) = runs.last_mut() {
            if last["color"] == c.as_str() && last["width"].as_f64() == Some(wr) {
                last["paths"] = Value::from(last["paths"].as_i64().unwrap() + 1);
                continue;
            }
        }
        runs.push(json!({"color": c, "width": wr, "paths": 1}));
    }
    let mut syn = played_summary(&sheet.log, &rec);
    let s = syn.as_object_mut().unwrap();
    s.insert("seconds".into(), json!({"marks": pyfloat::round_ndigits((t2 - t1).as_secs_f64(), 3), "inks": 0.0}));
    s.insert("cache_hits".into(), Value::from(0));
    s.insert("layers".into(), Value::from(index.clone()));
    s.insert("devices".into(), notes.clone().map(Value::from).unwrap_or(Value::Null));
    s.insert("frame".into(), json!([w, h]));
    let _ = t0;
    let mut extra = json!({"synthesis": syn});
    if std::env::var("AXENGINE_SYNLOG").is_ok() {
        // a debugging aid for the parity harness's log check (never set by the app)
        extra["_log"] = Value::from(sheet.log.iter().cloned().map(Value::Object).collect::<Vec<_>>());
    }
    if let Some(n) = notes {
        extra["devices"] = Value::from(n);
        let at = index.iter().position(|x| x["id"] == MEASURE);
        extra["measure_layer"] = at.map(Value::from).unwrap_or(Value::Null);
    }
    Ok(Drawn { doc, styles: Value::from(runs), extra, score: Value::Object(rec) })
}

// ---------------------------------------------------------------------------
// the `place` modulator (`modulators_place.py`)
// ---------------------------------------------------------------------------

/// `place(ctx, marks, centre, align, tilt, turn_by, box, margin, longest, step)`.
pub fn place(ctx: &Ctx, p: &Map<String, Value>, marks: Vec<Mark>) -> Result<Vec<Mark>, String> {
    use super::kitnib::{length, resampled};
    let mut ms: Vec<Mark> = marks.iter().filter(|m| m.points.len() >= 2).cloned().collect();
    if ms.is_empty() {
        return Ok(marks);
    }
    let longest_of = |ms: &[Mark]| -> usize {
        let mut best = 0;
        let mut bl = f64::NEG_INFINITY;
        for (i, m) in ms.iter().enumerate() {
            let l = length(&m.points);
            if i == 0 || l > bl {
                best = i;
                bl = l;
            }
        }
        best
    };
    if p["longest"].as_bool().unwrap() {
        let i = longest_of(&ms);
        ms = vec![ms.swap_remove(i)];
    }
    let step = f(&p["step"]);
    if step > 0.0 {
        ms = ms.into_iter().map(|m| if length(&m.points) > step { resampled(&m, step) } else { m }).collect();
    }
    let rf = &ms[longest_of(&ms)].points;
    let n = rf.len() as f64;
    let (mut cx, mut cy) = (rf[0].0, rf[0].1);
    for q in &rf[1..] {
        cx += q.0;
        cy += q.1;
    }
    let c0 = (cx / n, cy / n);
    let (align, tilt) = (f(&p["align"]), f(&p["tilt"]));
    let turn = if p["turn_by"] == "axis" {
        let q: Vec<Pt> = rf.iter().map(|&(x, y)| (x - c0.0, y - c0.1)).collect();
        let (_, v) = super::accel::eigh2(super::accel::cov2(&q))?;
        let ev = (v[1], v[3]);
        align - pyfloat::degrees(ev.1.atan2(ev.0)) + tilt
    } else {
        align + tilt
    };
    let a = pyfloat::radians(turn);
    let target = match p.get("centre").and_then(Value::as_array) {
        Some(c) => (f(&c[0]), f(&c[1])),
        None => c0,
    };
    let mut pts: Vec<Vec<Pt>> = ms.iter().map(|m| {
        let rel: Vec<Pt> = m.points.iter().map(|&(x, y)| (x - c0.0, y - c0.1)).collect();
        super::kitmods::rot(&rel, a).into_iter().map(|(x, y)| (x + target.0, y + target.1)).collect()
    }).collect();
    let (x0, y0, x1, y1) = match p.get("box").and_then(Value::as_array) {
        None => (0.0, 0.0, ctx.frame[0], ctx.frame[1]),
        Some(b) => (f(&b[0]), f(&b[1]), f(&b[0]) + f(&b[2]), f(&b[1]) + f(&b[3])),
    };
    let bounds = |pts: &[Vec<Pt>]| {
        let (mut lo, mut hi) = (pts[0][0], pts[0][0]);
        for q in pts.iter().flatten() {
            lo = (if q.0 < lo.0 { q.0 } else { lo.0 }, if q.1 < lo.1 { q.1 } else { lo.1 });
            hi = (if q.0 > hi.0 { q.0 } else { hi.0 }, if q.1 > hi.1 { q.1 } else { hi.1 });
        }
        (lo, hi)
    };
    let margin = f(&p["margin"]);
    let (lo, hi) = bounds(&pts);
    let mut k = pyfloat::min(1.0, (x1 - x0 - 2.0 * margin) / pyfloat::max(hi.0 - lo.0, 1e-9));
    k = pyfloat::min(k, (y1 - y0 - 2.0 * margin) / pyfloat::max(hi.1 - lo.1, 1e-9));
    let k = pyfloat::max(k, 1e-3);
    let mid = ((lo.0 + hi.0) / 2.0, (lo.1 + hi.1) / 2.0);
    for line in &mut pts {
        for q in line.iter_mut() {
            *q = ((q.0 - mid.0) * k + mid.0, (q.1 - mid.1) * k + mid.1);
        }
    }
    let (lo, hi) = bounds(&pts);
    let pos = |v: f64| if v >= 0.0 || v.is_nan() { v } else { 0.0 };
    let shift = (pos(x0 + margin - lo.0) - pos(hi.0 - (x1 - margin)), pos(y0 + margin - lo.1) - pos(hi.1 - (y1 - margin)));
    let placed = json!({"turn_deg": pyfloat::round_ndigits(turn, 2), "scale": pyfloat::round_ndigits(k, 4)});
    Ok(ms.into_iter().zip(pts).map(|(mut m, q)| {
        m.points = q.into_iter().map(|(x, y)| (x + shift.0, y + shift.1)).collect();
        with_meta(m, &[("placed", Some(placed.clone()))])
    }).collect())
}
