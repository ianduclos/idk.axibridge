//! The frozen gesture kit's core (`_gesture_studies/kit/core.py`, research commit c712045):
//! module parameter specs, `validate` (a recipe normalised, defaults filled), part seeds and
//! `Ctx.rng`'s CRC-32 tags, `run` (arranger, then voices, then modulators, then each part's
//! renderer), `fit` / `fitted`.
//!
//! The kit declares its module params in Python code, so they come from `data/kit_specs.json`
//! (`parity/export_kit_specs.py` writes it from `kit.describe()`; `parity/gesture.py` fails when it
//! has drifted from the frozen kit). Which modules run in Rust is [`unported`]'s list: a recipe
//! naming any other module answers "not ported" before anything is drawn, so the caller keeps the
//! Python door for it.
//!
//! Marks and inks carry only what reaches the drawing: points, the channels a stage wrote (the
//! `age` channel the trail gallery reads, r / phi / W / M for the nib), a mark's role and its
//! part. The kit's meta (hand logs, fit records, library use) never changes a coordinate.

use std::collections::HashMap;
use std::sync::{Arc, OnceLock};

use serde_json::{Map, Value};

use crate::geom::Pt;
use crate::pyfloat;

use super::handdrift::Grammar;
use super::library::{self, FrozenLibrary};
use super::nprandom::{Rng, SeedItem};

pub const KIT_VERSION: i64 = 1;
pub const SEED_MAX: i64 = 2_147_483_647;
const DEFAULT_FRAME: [f64; 2] = [267.0, 180.0];
const TOP: &[&str] = &["label", "notes", "frame", "seed", "margin", "arranger", "parts", "renderer", "voice", "modulators", "kit"];
const PART: &[&str] = &["label", "voice", "modulators", "renderer"];

/// The modules this slice runs, by kind.
const PORTED: &[(&str, &[&str])] = &[
    ("arranger", &["single", "poly_scatter", "poly_converse", "poly_page", "dev_chorus", "grid", "oehlen_found", "listen", "found_play", "arch"]),
    ("voice", &["hand", "drift", "drift_tokens", "belt", "trail_brood", "dance", "diagram", "river_zoom", "revisit_glyph", "oehlen_found_river", "machine", "accrue_walk", "hdist_zoom", "gmorph", "morph_handover", "passage"]),
    ("modulator", &["wire", "constant", "timing", "field", "own_tempo", "prosody", "measure_pair", "measure_shadow", "measure_next", "measure_next_rechain", "handover", "annotate"]),
    ("renderer", &["wire", "trail_gallery", "nib", "swell", "swell_dots", "restate", "dev_beads", "measure_wire", "revisit_nib", "oehlen_found_ink", "arch_ink", "lcorp_ink", "coil"]),
];

// ---------------------------------------------------------------------------
// params
// ---------------------------------------------------------------------------

/// One module parameter (`core.Param`).
#[derive(Clone, Debug)]
pub struct PSpec {
    pub name: String,
    pub ty: String,
    pub default: Value,
    pub min: Option<f64>,
    pub max: Option<f64>,
    pub choices: Option<Vec<Value>>,
    pub kind: Option<String>,
    pub min_len: Option<i64>,
    pub max_len: Option<i64>,
    pub optional: bool,
}

/// One registered module (`core.Module`): its kind, id and params in declaration order.
#[derive(Clone, Debug)]
pub struct MSpec {
    pub kind: String,
    pub id: String,
    pub params: Vec<PSpec>,
}

static SPECS_JSON: &str = include_str!("../../data/kit_specs.json");

struct Registry {
    by_kind: HashMap<String, Vec<MSpec>>,
}

fn registry() -> &'static Registry {
    static R: OnceLock<Registry> = OnceLock::new();
    R.get_or_init(|| {
        let v: Value = serde_json::from_str(SPECS_JSON).expect("data/kit_specs.json");
        let mut by_kind = HashMap::new();
        for (kind, mods) in v.as_object().expect("kit specs: an object") {
            let mut list = Vec::new();
            for m in mods.as_array().expect("kit specs: a list per kind") {
                let params = m["params"].as_array().unwrap().iter().map(parse_pspec).collect();
                list.push(MSpec { kind: kind.clone(), id: m["id"].as_str().unwrap().to_string(), params });
            }
            by_kind.insert(kind.clone(), list);
        }
        Registry { by_kind }
    })
}

/// One param spec from `kit.describe()`'s JSON (`data/kit_specs.json`, `data/syn_specs.json`).
pub fn parse_pspec(p: &Value) -> PSpec {
    PSpec {
        name: p["name"].as_str().unwrap().to_string(),
        ty: p["type"].as_str().unwrap().to_string(),
        default: p["default"].clone(),
        min: p.get("min").and_then(Value::as_f64),
        max: p.get("max").and_then(Value::as_f64),
        choices: p.get("choices").and_then(Value::as_array).cloned(),
        kind: p.get("kind").and_then(Value::as_str).map(str::to_string),
        min_len: p.get("min_len").and_then(Value::as_i64),
        max_len: p.get("max_len").and_then(Value::as_i64),
        optional: p.get("optional").and_then(Value::as_bool).unwrap_or(false),
    }
}

/// `core.get(kind, id)`.
pub fn module(kind: &str, id: &str) -> Result<&'static MSpec, String> {
    let r = registry();
    let list = r.by_kind.get(kind).ok_or_else(|| format!("unknown module kind {kind:?}"))?;
    let syn = if synthesis_kit() { super::synth::kit_modules(kind) } else { &[] };
    list.iter().chain(syn.iter()).find(|m| m.id == id).ok_or_else(|| {
        let mut ids: Vec<&str> = list.iter().chain(syn.iter()).map(|m| m.id.as_str()).collect();
        ids.sort();
        format!("unknown {kind} {id:?}; registered: {ids:?}")
    })
}

thread_local! {
    static SYN_KIT: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// Whether this thread is playing a Synthesis score: the Synthesis kit registers a few modules the
/// Gesture Studies kit does not (`data/syn_specs.json`), and [`module`] finds them only then.
pub fn synthesis_kit() -> bool {
    SYN_KIT.with(|c| c.get())
}

/// While alive, [`module`] resolves ids as the Synthesis kit does (`synth.rs`).
pub struct SynthesisKit(bool);

impl SynthesisKit {
    pub fn enter() -> SynthesisKit {
        SynthesisKit(SYN_KIT.with(|c| c.replace(true)))
    }
}

impl Drop for SynthesisKit {
    fn drop(&mut self) {
        let was = self.0;
        SYN_KIT.with(|c| c.set(was));
    }
}

impl MSpec {
    pub fn param(&self, name: &str) -> Option<&PSpec> {
        self.params.iter().find(|p| p.name == name)
    }

    /// `Module.validate(spec)`: `{"id", every param}` with defaults filled.
    pub fn validate(&self, spec: &Map<String, Value>, wh: &str) -> Result<Map<String, Value>, String> {
        let mut extra: Vec<&String> = spec.keys().filter(|k| *k != "id" && self.param(k).is_none()).collect();
        extra.sort();
        if !extra.is_empty() {
            return Err(format!("{wh}: unknown param(s) {extra:?}"));
        }
        let mut out = Map::new();
        out.insert("id".into(), Value::from(self.id.clone()));
        for p in &self.params {
            let v = spec.get(&p.name).unwrap_or(&p.default);
            out.insert(p.name.clone(), p.validate(v, wh)?);
        }
        Ok(out)
    }
}

/// A JSON number as Python sees it: an int (`isinstance(v, int)`) or a float.
pub fn is_int(n: &serde_json::Number) -> bool {
    n.is_i64() || n.is_u64()
}

/// Python's `==` between JSON scalars (1 == 1.0 == True).
pub fn py_eq(a: &Value, b: &Value) -> bool {
    let num = |v: &Value| match v {
        Value::Number(n) => n.as_f64(),
        Value::Bool(x) => Some(*x as i64 as f64),
        _ => None,
    };
    match (num(a), num(b)) {
        (Some(x), Some(y)) => x == y,
        _ => a == b,
    }
}

impl PSpec {
    /// `Param.validate(v)`.
    pub fn validate(&self, v: &Value, wh: &str) -> Result<Value, String> {
        let name = &self.name;
        if v.is_null() {
            return if self.optional { Ok(Value::Null) } else { Err(format!("{wh}: {name} may not be None")) };
        }
        match self.ty.as_str() {
            "bool" => match v {
                Value::Bool(_) => Ok(v.clone()),
                _ => Err(format!("{wh}: {name} must be true/false, got {v}")),
            },
            "int" | "float" => {
                let Value::Number(n) = v else { return Err(format!("{wh}: {name} must be a number, got {v}")) };
                let (lo, hi) = (self.min.unwrap(), self.max.unwrap());
                if self.ty == "int" {
                    let i = if is_int(n) {
                        n.as_i64().ok_or_else(|| format!("{wh}: {name} out of range"))?
                    } else {
                        let f = n.as_f64().unwrap();
                        if f != f.trunc() {
                            return Err(format!("{wh}: {name} must be an integer, got {v}"));
                        }
                        f as i64
                    };
                    if (i as f64) < lo || (i as f64) > hi {
                        return Err(format!("{wh}: {name}={i} outside [{lo}, {hi}]"));
                    }
                    Ok(Value::from(i))
                } else {
                    let f = n.as_f64().unwrap();
                    if !f.is_finite() {
                        return Err(format!("{wh}: {name} must be finite"));
                    }
                    if f < lo || f > hi {
                        return Err(format!("{wh}: {name}={f} outside [{lo}, {hi}]"));
                    }
                    Ok(Value::from(f))
                }
            }
            "str" | "ref" => match v {
                Value::String(_) => Ok(v.clone()),
                _ => Err(format!("{wh}: {name} must be a string, got {v}")),
            },
            "choice" => {
                if self.choices.as_ref().unwrap().iter().any(|c| py_eq(c, v)) {
                    Ok(v.clone())
                } else {
                    Err(format!("{wh}: {name}={v} not one of {:?}", self.choices))
                }
            }
            "weights" => {
                let m = v.as_object().ok_or_else(|| format!("{wh}: {name} must be a dict of name -> weight"))?;
                let ch = self.choices.as_ref().unwrap();
                if m.keys().any(|k| !ch.iter().any(|c| c.as_str() == Some(k))) {
                    return Err(format!("{wh}: {name} has unknown key(s)"));
                }
                let mut out = Map::new();
                for c in ch {
                    let k = c.as_str().unwrap_or_default();
                    let x = match m.get(k) {
                        None => 0.0,
                        Some(Value::Number(n)) => n.as_f64().unwrap(),
                        Some(_) => return Err(format!("{wh}: {name}[{k}] must be a finite number")),
                    };
                    if x < self.min.unwrap() || x > self.max.unwrap() {
                        return Err(format!("{wh}: {name}[{k}]={x} outside bounds"));
                    }
                    out.insert(k.to_string(), Value::from(x));
                }
                Ok(Value::Object(out))
            }
            "refs" | "floats" => {
                let a = v.as_array().ok_or_else(|| format!("{wh}: {name} must be a list, got {v}"))?;
                if self.min_len.is_some_and(|m| (a.len() as i64) < m) {
                    return Err(format!("{wh}: {name} needs >= {:?} items", self.min_len));
                }
                if self.max_len.is_some_and(|m| (a.len() as i64) > m) {
                    return Err(format!("{wh}: {name} takes <= {:?} items", self.max_len));
                }
                if self.ty == "refs" {
                    if !a.iter().all(Value::is_string) {
                        return Err(format!("{wh}: {name} items must be strings"));
                    }
                    return Ok(v.clone());
                }
                let mut out = Vec::new();
                for x in a {
                    let Value::Number(n) = x else { return Err(format!("{wh}: {name} items must be finite numbers")) };
                    let f = n.as_f64().unwrap();
                    if self.min.is_some_and(|m| f < m) || self.max.is_some_and(|m| f > m) {
                        return Err(format!("{wh}: {name} item {f} outside bounds"));
                    }
                    out.push(Value::from(f));
                }
                Ok(Value::Array(out))
            }
            t => Err(format!("{wh}: unhandled type {t}")),
        }
    }
}

/// `_module_spec(kind, spec, where, library)`.
pub fn module_spec(kind: &str, spec: &Value, wh: &str, lib: &FrozenLibrary) -> Result<Value, String> {
    let owned;
    let spec = match spec {
        Value::String(s) => {
            let mut m = Map::new();
            m.insert("id".into(), Value::from(s.clone()));
            owned = m;
            &owned
        }
        Value::Object(m) if m.contains_key("id") => m,
        _ => return Err(format!("{wh}: a {kind} is {{\"id\": ..., params}}, got {spec}")),
    };
    let id = spec["id"].as_str().ok_or_else(|| format!("{wh}: unknown {kind} {}", spec["id"]))?;
    let m = module(kind, id)?;
    let out = m.validate(spec, &format!("{wh} ({kind} {id:?})"))?;
    for p in &m.params {
        let v = &out[&p.name];
        let refs: Vec<&str> = match (p.ty.as_str(), v) {
            ("ref", Value::String(s)) => vec![s.as_str()],
            ("refs", Value::Array(a)) => a.iter().filter_map(Value::as_str).collect(),
            _ => vec![],
        };
        for r in refs {
            if !lib.has(p.kind.as_deref().unwrap_or(""), r) {
                return Err(format!("{wh} ({kind} {id:?}): {}={r:?} is not a library {:?}", p.name, p.kind));
            }
        }
    }
    Ok(Value::Object(out))
}

fn num_f(v: &Value) -> Option<f64> {
    match v {
        Value::Number(n) => n.as_f64(),
        _ => None,
    }
}

/// `core.validate(recipe, library=lib)`: the normalised recipe.
pub fn validate(recipe: &Value, lib: &FrozenLibrary) -> Result<Map<String, Value>, String> {
    let r0 = recipe.as_object().ok_or("a recipe is a dict")?;
    let mut extra: Vec<&String> = r0.keys().filter(|k| !TOP.contains(&k.as_str())).collect();
    extra.sort();
    if !extra.is_empty() {
        return Err(format!("recipe: unknown key(s) {extra:?}"));
    }
    let mut r = r0.clone();
    if r.contains_key("parts") && (r.contains_key("voice") || r.contains_key("modulators")) {
        return Err("recipe: give either parts or a top-level voice/modulators, not both".into());
    }
    if !r.contains_key("parts") {
        let voice = r.remove("voice").ok_or("recipe: needs parts (or a top-level voice)")?;
        let mods = r.remove("modulators").unwrap_or_else(|| Value::Array(vec![]));
        let mut p = Map::new();
        p.insert("voice".into(), voice);
        p.insert("modulators".into(), mods);
        r.insert("parts".into(), Value::Array(vec![Value::Object(p)]));
    }
    let frame_v = r.get("frame").cloned().unwrap_or_else(|| Value::from(DEFAULT_FRAME.to_vec()));
    let frame: Vec<f64> = match &frame_v {
        Value::Array(a) if a.len() == 2 && a.iter().all(|v| v.is_number()) => a.iter().map(|v| num_f(v).unwrap()).collect(),
        _ => return Err(format!("recipe: frame must be [W, H] mm in [10, 2000], got {frame_v}")),
    };
    if !frame.iter().all(|&v| (10.0..=2000.0).contains(&v)) {
        return Err(format!("recipe: frame must be [W, H] mm in [10, 2000], got {frame_v}"));
    }
    let seed = match r.get("seed") {
        None => 0,
        Some(Value::Number(n)) if is_int(n) => n.as_i64().filter(|s| (0..=SEED_MAX).contains(s))
            .ok_or_else(|| format!("recipe: seed must be an int in [0, {SEED_MAX}]"))?,
        Some(_) => return Err(format!("recipe: seed must be an int in [0, {SEED_MAX}]")),
    };
    let margin = match r.get("margin") {
        None | Some(Value::Null) => None,
        Some(Value::Number(n)) => {
            let m = n.as_f64().unwrap();
            // Python's min(frame) keeps the first of equal sides; 0.25 * either is the same value
            let lim = 0.25 * pyfloat::min(frame[0], frame[1]);
            if !(0.0 <= m && m <= lim) {
                return Err(format!("recipe: margin must be null or mm in [0, {lim}]"));
            }
            Some(m)
        }
        Some(_) => return Err("recipe: margin must be null or mm".into()),
    };
    let parts = match r.get("parts") {
        Some(Value::Array(a)) if !a.is_empty() => a.clone(),
        _ => return Err("recipe: parts must be a non-empty list".into()),
    };
    let mut out_parts = Vec::new();
    for (i, p) in parts.iter().enumerate() {
        let wh = format!("part {i}");
        let p = p.as_object().ok_or_else(|| format!("{wh}: must be a dict"))?;
        let mut bad: Vec<&String> = p.keys().filter(|k| !PART.contains(&k.as_str())).collect();
        bad.sort();
        if !bad.is_empty() {
            return Err(format!("{wh}: unknown key(s) {bad:?}"));
        }
        let voice = p.get("voice").ok_or_else(|| format!("{wh}: needs a voice"))?;
        let empty = Value::Array(vec![]);
        let mods = p.get("modulators").unwrap_or(&empty).as_array().ok_or_else(|| format!("{wh}: modulators must be a list"))?;
        let mut q = Map::new();
        q.insert("voice".into(), module_spec("voice", voice, &wh, lib)?);
        let ms = mods.iter().enumerate().map(|(j, m)| module_spec("modulator", m, &format!("{wh} modulator {j}"), lib))
            .collect::<Result<Vec<_>, _>>()?;
        q.insert("modulators".into(), Value::Array(ms));
        if let Some(rd) = p.get("renderer").filter(|v| !v.is_null()) {
            q.insert("renderer".into(), module_spec("renderer", rd, &wh, lib)?);
        }
        if let Some(l) = p.get("label").filter(|v| truthy(v)) {
            q.insert("label".into(), l.clone());
        }
        out_parts.push(Value::Object(q));
    }
    let mut out = Map::new();
    out.insert("kit".into(), Value::from(KIT_VERSION));
    out.insert("frame".into(), Value::from(frame.clone()));
    out.insert("seed".into(), Value::from(seed));
    out.insert("margin".into(), margin.map(Value::from).unwrap_or(Value::Null));
    let single = Value::from("single");
    let wire = Value::from("wire");
    out.insert("arranger".into(), module_spec("arranger", r.get("arranger").unwrap_or(&single), "recipe", lib)?);
    out.insert("parts".into(), Value::Array(out_parts));
    out.insert("renderer".into(), module_spec("renderer", r.get("renderer").unwrap_or(&wire), "recipe", lib)?);
    for k in ["label", "notes"] {
        if let Some(v) = r.get(k).filter(|v| truthy(v)) {
            out.insert(k.into(), v.clone());
        }
    }
    Ok(out)
}

/// Python truthiness of a JSON value.
fn truthy(v: &Value) -> bool {
    match v {
        Value::Null => false,
        Value::Bool(b) => *b,
        Value::Number(n) => n.as_f64() != Some(0.0),
        Value::String(s) => !s.is_empty(),
        Value::Array(a) => !a.is_empty(),
        Value::Object(m) => !m.is_empty(),
    }
}

/// The first module a (raw) kit recipe names that this slice does not run, or None. Lenient:
/// a recipe whose shape is wrong passes here and is refused by [`validate`].
pub fn unported(recipe: &Value) -> Option<String> {
    let r = recipe.as_object()?;
    let ported = |kind: &str, id: &str| PORTED.iter().any(|(k, ids)| *k == kind && ids.contains(&id))
        || (synthesis_kit() && super::synth::PORTED_MODULES.contains(&(kind, id)));
    let id_of = |v: &Value| -> Option<String> {
        match v {
            Value::String(s) => Some(s.clone()),
            Value::Object(m) => m.get("id").and_then(Value::as_str).map(str::to_string),
            _ => None,
        }
    };
    let mut named: Vec<(&str, String)> = Vec::new();
    named.push(("arranger", r.get("arranger").and_then(id_of).unwrap_or_else(|| "single".into())));
    named.push(("renderer", r.get("renderer").and_then(id_of).unwrap_or_else(|| "wire".into())));
    let mut parts: Vec<&Value> = Vec::new();
    if let Some(Value::Array(a)) = r.get("parts") {
        parts.extend(a.iter());
    }
    let top;
    if let Some(v) = r.get("voice") {
        let mut m = Map::new();
        m.insert("voice".into(), v.clone());
        if let Some(ms) = r.get("modulators") {
            m.insert("modulators".into(), ms.clone());
        }
        top = Value::Object(m);
        parts.push(&top);
    }
    for p in parts {
        let Some(p) = p.as_object() else { continue };
        if let Some(id) = p.get("voice").and_then(id_of) {
            if id == "revisit_glyph" && p["voice"].get("pick").and_then(Value::as_str) == Some("turning") {
                return Some("kit voice revisit_glyph pick \"turning\"".into());
            }
            named.push(("voice", id));
        }
        if let Some(Value::Array(ms)) = p.get("modulators") {
            for m in ms {
                if let Some(id) = id_of(m) {
                    if let Some(why) = m.as_object().and_then(|o| super::kitnib::unported_params(&id, o)
                        .or_else(|| super::kitmeasure::unported_params(&id, o))
                        .or_else(|| super::kitnext::unported_params(&id, o))
                        .or_else(|| super::kitmachine::unported_params(&id, o))) {
                        return Some(why);
                    }
                    named.push(("modulator", id));
                }
            }
        }
        if let Some(id) = p.get("renderer").and_then(id_of) {
            named.push(("renderer", id));
        }
    }
    named.into_iter().find(|(k, id)| !ported(k, id)).map(|(k, id)| format!("kit {k} {id:?}"))
}

// ---------------------------------------------------------------------------
// seeds
// ---------------------------------------------------------------------------

/// `zlib.crc32` of a byte string.
pub fn crc32(b: &[u8]) -> u32 {
    static T: OnceLock<[u32; 256]> = OnceLock::new();
    let t = T.get_or_init(|| {
        let mut t = [0u32; 256];
        for (i, e) in t.iter_mut().enumerate() {
            let mut c = i as u32;
            for _ in 0..8 {
                c = if c & 1 != 0 { 0xEDB8_8320 ^ (c >> 1) } else { c >> 1 };
            }
            *e = c;
        }
        t
    });
    let mut c = 0xFFFF_FFFFu32;
    for &x in b {
        c = t[((c ^ x as u32) & 0xFF) as usize] ^ (c >> 8);
    }
    c ^ 0xFFFF_FFFF
}

/// A seed tag (`core.tag`): an int as is, a string by CRC-32 of its UTF-8.
#[derive(Clone, Copy, Debug)]
pub enum Tag<'a> {
    Int(u64),
    Str(&'a str),
}

pub(crate) fn tag(t: Tag) -> u128 {
    match t {
        Tag::Int(i) => i as u128,
        Tag::Str(s) => crc32(s.as_bytes()) as u128,
    }
}

// ---------------------------------------------------------------------------
// marks, inks, ctx
// ---------------------------------------------------------------------------

/// A mark: a centreline (mm, sheet frame) with what the renderers here read of it.
#[derive(Clone, Debug)]
pub struct Mark {
    pub points: Vec<Pt>,
    /// the `age` channel (trail_brood's larvae), else None
    pub age: Option<Vec<f64>>,
    /// meta "role" ("mother", "larva"), else None
    pub role: Option<&'static str>,
    pub part: usize,
    /// meta "fit": (scale, offset) from native units to these points, while the mark is still a
    /// pure scale + offset of its voice's line (`core.fitted`, `transformed`); None once dropped
    pub fit: Option<(f64, Pt)>,
    /// every other channel a stage wrote (r, phi, W, M, tremor, ...); a required channel that is
    /// absent holds its default (`DEFAULT_CHANNELS`), see [`Mark::chan`]
    pub ch: std::collections::BTreeMap<String, Vec<f64>>,
    /// meta "prosody" (the `prosody` modulator's events and params, for `answer_mark`)
    pub prosody: Option<Arc<super::kitpros::ProsodyMeta>>,
    /// the meta the measure family reads
    pub meta: Meta,
}

/// Mark meta beyond the fields above: what `voices_machine_diagram.measure` and `engine.role_of` read.
#[derive(Clone, Debug, Default)]
pub struct Meta {
    /// meta "voices" (the hands a voice line speaks, by its `voice` channel's index), None = absent
    pub voices: Option<Arc<Vec<String>>>,
    /// meta "machines" (the machine grammars a handover spoke)
    pub machines: Vec<String>,
    /// meta "measure_role" (measure_pairs / measure_next marks)
    pub mrole: Option<&'static str>,
    /// the role meta "voice_id" names (`measure:<role>`, or "annotate" -> chart), for `role_of`
    pub vrole: Option<&'static str>,
    /// meta "plate_role" (measure_next's chart lines: specimen / trace / rule / label / hist)
    pub plate_role: Option<&'static str>,
    /// meta "of_role" (oehlen_found: found / made / late / edge)
    pub of_role: Option<&'static str>,
    /// meta "ink" (a Flexoki pen name) and "pen" (mm), as oehlen_found writes them
    pub ink: Option<&'static str>,
    pub pen: Option<f64>,
    /// meta "text" (found_play: a found piece short enough to be lettering) and "line" (its made line)
    pub text: bool,
    pub line: Option<usize>,
    /// arch / ccolour: meta "register", "obj", "draw" (wire / nib / swell), "nib_style", "voice_ink", "swell"
    pub register: Option<&'static str>,
    pub obj: Option<(&'static str, String)>,
    pub draw: Option<&'static str>,
    pub nib_style: Option<&'static str>,
    pub voice_ink: Option<&'static str>,
    pub swell: Option<Arc<Map<String, Value>>>,
    /// a Synthesis score's meta on the mark (`_synth._tag`: layer, score_layer, part, of_role, colour,
    /// pen_mm, mid, mid_s0, own_pen, and what relations write), as JSON; None outside a score
    pub syn: Option<Arc<Map<String, Value>>>,
    /// meta "length_R" (`voices_base.grow`: the hand / drift voices' length, reference lengths)
    pub length_r: Option<f64>,
    /// meta "voice_id" (`Part.voice` stamps the voice module's id; the process devices read it)
    pub voice_id: Option<&'static str>,
}

/// `core.DEFAULT_CHANNELS`.
pub fn default_channel(name: &str) -> Option<f64> {
    match name {
        "r" => Some(0.0),
        "phi" => Some(pyfloat::radians(35.0)),
        "W" => Some(3.5),
        "M" => Some(9.0),
        _ => None,
    }
}

impl Mark {
    pub fn new(points: Vec<Pt>) -> Mark {
        Mark { points, age: None, role: None, part: 0, fit: None, ch: Default::default(), prosody: None, meta: Meta::default() }
    }

    /// `Mark.transformed(scale, offset)`: points * scale + offset, a recorded fit composed.
    pub fn transformed(&self, k: f64, off: Pt) -> Mark {
        let mut m = self.clone();
        m.points = place(&self.points, k, off);
        m.fit = self.fit.map(|(s, o)| (s * k, (o.0 * k + off.0, o.1 * k + off.1)));
        m
    }

    /// `mark[name]` for a required channel (its default when no stage wrote it), or a written one.
    pub fn chan(&self, name: &str) -> Vec<f64> {
        if name == "age" {
            if let Some(a) = &self.age {
                return a.clone();
            }
        }
        match self.ch.get(name) {
            Some(v) => v.clone(),
            None => vec![default_channel(name).unwrap_or(f64::NAN); self.points.len()],
        }
    }

    /// The channel names the mark carries (required ones included).
    pub fn channel_names(&self) -> Vec<String> {
        let mut v: Vec<String> = ["M", "W", "phi", "r"].iter().map(|s| s.to_string()).collect();
        v.extend(self.ch.keys().cloned());
        if self.age.is_some() {
            v.push("age".into());
        }
        v.sort();
        v.dedup();
        v
    }
}

/// An ink: a pen path as the renderer returns it.
#[derive(Clone, Debug)]
pub struct Ink {
    pub points: Vec<Pt>,
    pub closed: bool,
    pub filled: bool,
    pub pen: f64,
    pub part: usize,
    /// `engine.role_of(ink)`: the measurement this ink draws (None = the drawing)
    pub role: Option<&'static str>,
    /// `engine.ink_name(ink)`: the Flexoki pen the ink names (meta "ink"), None = black
    pub name: Option<&'static str>,
}

/// What a stage knows (`core.Ctx`).
pub struct Ctx<'a> {
    pub frame: [f64; 2],
    pub sheet_seed: i64,
    pub box_: [f64; 4],
    pub seed: i64,
    pub stage: String,
    pub module: String,
    pub lib: &'a FrozenLibrary,
}

impl Ctx<'_> {
    /// `ctx.rng(*tags)`: `default_rng([tag(seed), tag(stage), tag(module), *tags])`.
    pub fn rng(&self, tags: &[Tag]) -> Rng {
        let mut items = vec![SeedItem::Int(self.seed as u128), SeedItem::Int(tag(Tag::Str(&self.stage))),
                             SeedItem::Int(tag(Tag::Str(&self.module)))];
        items.extend(tags.iter().map(|&t| SeedItem::Int(tag(t))));
        Rng::from_items(&items)
    }

    /// `ctx.use("hand", id)`: a library hand through the policy gate.
    pub fn use_hand(&self, id: &str) -> Result<Arc<Grammar>, String> {
        library::load_library_hand(self.lib, id)
    }
}

/// `core.fit(points, box)`: (scale, offset) fitting the points' bounding box into box, centred.
pub fn fit(lines: &[&[Pt]], b: [f64; 4]) -> (f64, Pt) {
    let mut lo = (f64::NAN, f64::NAN);
    let mut hi = (f64::NAN, f64::NAN);
    let mut first = true;
    for l in lines {
        for &(x, y) in l.iter() {
            if first {
                lo = (x, y);
                hi = (x, y);
                first = false;
            } else {
                // numpy's min / max reductions (finite values: any order gives the same value)
                if x < lo.0 { lo.0 = x; }
                if y < lo.1 { lo.1 = y; }
                if x > hi.0 { hi.0 = x; }
                if y > hi.1 { hi.1 = y; }
            }
        }
    }
    let [x0, y0, w, h] = b;
    let (bw, bh) = (hi.0 - lo.0, hi.1 - lo.1);
    let s = pyfloat::min(w / pyfloat::max(bw, 1e-9), h / pyfloat::max(bh, 1e-9));
    let centre = (x0 + 0.5 * w, y0 + 0.5 * h);
    let off = (centre.0 - (lo.0 + hi.0) / 2.0 * s, centre.1 - (lo.1 + hi.1) / 2.0 * s);
    (s, off)
}

/// `p * s + off` per point (numpy, unfused).
pub fn place(p: &[Pt], s: f64, off: Pt) -> Vec<Pt> {
    p.iter().map(|&(x, y)| (x * s + off.0, y * s + off.1)).collect()
}

/// `core.fitted(native, box, channels, metas)`: the lines placed at one common fit.
pub fn fitted(lines: Vec<(Vec<Pt>, Option<Vec<f64>>, Option<&'static str>)>, b: [f64; 4]) -> Vec<Mark> {
    let refs: Vec<&[Pt]> = lines.iter().map(|(p, _, _)| p.as_slice()).filter(|p| !p.is_empty()).collect();
    let (s, off) = fit(&refs, b);
    lines.into_iter().map(|(p, age, role)| Mark { points: place(&p, s, off), age, role, part: 0, fit: Some((s, off)),
                                                 ch: Default::default(), prosody: None, meta: Meta::default() })
        .collect()
}

// ---------------------------------------------------------------------------
// run
// ---------------------------------------------------------------------------

fn obj(v: &Value) -> &Map<String, Value> {
    v.as_object().expect("a validated module spec")
}

/// `Module.reach_mm(params)` for the ported modules (0 for a module without a reach).
fn reach(kind: &str, p: &Map<String, Value>) -> f64 {
    if let Some(r) = super::kitmeasure::reach(kind, p) {
        return r;
    }
    let f = |k: &str| p[k].as_f64().unwrap();
    match (kind, p["id"].as_str().unwrap()) {
        ("renderer", "wire") | ("renderer", "nib") | ("renderer", "revisit_nib") | ("renderer", "lcorp_ink") => 0.5 * f("pen"),
        ("renderer", "oehlen_found_ink") | ("renderer", "arch_ink") => 0.5,
        ("modulator", "constant") => {
            let o = |k: &str| p[k].as_f64().filter(|&v| v != 0.0);
            let w = o("W").unwrap_or(0.0);
            let m = if o("r").unwrap_or(0.0) > 1.0 { o("M").unwrap_or(0.0) } else { 0.0 };
            0.5 * pyfloat::max(w, m)
        }
        ("modulator", "timing") => {
            if f("amount") > 0.0 { 0.5 * 1.6 * f("mass_width") + 3.5 * f("pen") * f("jitter_gain") } else { 0.0 }
        }
        ("modulator", "own_tempo") => if f("amount") > 0.0 { 0.5 * 1.25 * f("mass_width") + 0.4 } else { 0.0 },
        ("modulator", "prosody") => super::kitpros::reach(p),
        ("modulator", "annotate") => super::kitmachine::annotate_reach(p),
        ("modulator", "field") => if f("amount") > 0.0 { 0.5 * 1.25 * 9.0 + 0.4 } else { 0.0 },
        ("renderer", "swell") => super::kitswell::swell_reach(p),
        ("renderer", "swell_dots") => super::kitswell::dots_reach(p),
        ("renderer", "coil") => p["rings"].as_i64().unwrap() as f64 * f("spacing") * (1.0 + f("jitter")) + 0.5 * f("pen"),
        ("renderer", "restate") => {
            0.5 * f("pen") + 3.0 * (f("drift") + f("wobble")) + if p["bound"].as_str() != Some("none") { f("bound_gap") + 1.0 } else { 0.0 }
        }
        ("renderer", "dev_beads") => {
            0.5 * f("size") * 1.3 * (if p["shape"].as_str() == Some("cluster") { 1.6 } else { 1.0 }) + 0.5 * f("pen") + 0.5
        }
        ("renderer", "trail_gallery") => {
            0.5 * pyfloat::max(f("w1") * pyfloat::max(f("chamber"), 1.0), f("mother_w")) + 0.5 * f("pen") + 0.5
        }
        _ => 0.0,
    }
}

/// One voice -> modulators chain, handed to arrangers (`core.Part`).
#[derive(Clone)]
pub struct Part<'a> {
    pub index: usize,
    /// the validated part spec (`voice`, `modulators`, ...)
    pub spec: Map<String, Value>,
    pub seed: i64,
    pub frame: [f64; 2],
    pub sheet_seed: i64,
    pub lib: &'a FrozenLibrary,
}

impl<'a> Part<'a> {
    pub fn ctx(&self, stage: &str, module: &str, box_: [f64; 4]) -> Ctx<'a> {
        Ctx { frame: self.frame, sheet_seed: self.sheet_seed, box_, seed: self.seed, stage: stage.into(), module: module.into(),
              lib: self.lib }
    }

    pub fn voice_spec(&self) -> &Map<String, Value> {
        obj(&self.spec["voice"])
    }

    /// `Part.voice(box)`: the voice's marks, fitted into box.
    pub fn voice(&self, box_: [f64; 4]) -> Result<Vec<Mark>, String> {
        let v = self.voice_spec();
        let mut ms = super::kitmods::voice(&self.ctx("voice", v["id"].as_str().unwrap(), box_), v)?;
        let vid = super::synth::intern(v["id"].as_str().unwrap());
        for m in &mut ms {
            m.part = self.index;
            m.meta.voice_id = Some(vid);
        }
        Ok(ms)
    }

    /// `Part.modulate(marks, box)`.
    pub fn modulate(&self, mut ms: Vec<Mark>, box_: [f64; 4]) -> Result<Vec<Mark>, String> {
        for (j, m) in self.spec["modulators"].as_array().unwrap().iter().enumerate() {
            let m = obj(m);
            ms = super::kitnib::modulate(&self.ctx(&format!("modulator.{j}"), m["id"].as_str().unwrap(), box_), m, ms)?;
        }
        Ok(ms)
    }

    /// `Part.run(box)`.
    pub fn run(&self, box_: [f64; 4]) -> Result<Vec<Mark>, String> {
        let ms = self.voice(box_)?;
        self.modulate(ms, box_)
    }
}

/// `core.native_bbox(marks)`: (lo, hi, scale) in native units, or None.
fn native_bbox(marks: &[Mark]) -> Option<(Pt, Pt, f64)> {
    if marks.is_empty() || marks.iter().any(|m| m.fit.is_none()) {
        return None;
    }
    let s0 = marks[0].fit.unwrap().0;
    let (mut lo, mut hi) = ((f64::INFINITY, f64::INFINITY), (f64::NEG_INFINITY, f64::NEG_INFINITY));
    for m in marks {
        let (s, o) = m.fit.unwrap();
        for &(x, y) in &m.points {
            let (a, b) = ((x - o.0) / s, (y - o.1) / s);
            lo = (lo.0.min(a), lo.1.min(b));
            hi = (hi.0.max(a), hi.1.max(b));
        }
    }
    Some((lo, hi, s0))
}

/// `core.refit(marks, box, scale=)`.
fn refit_at(marks: &[Mark], b: [f64; 4], scale: Option<f64>) -> Result<Vec<Mark>, String> {
    if marks.is_empty() {
        return Ok(Vec::new());
    }
    let (mut lo, mut hi) = ((f64::INFINITY, f64::INFINITY), (f64::NEG_INFINITY, f64::NEG_INFINITY));
    for m in marks {
        for &(x, y) in &m.points {
            lo = (lo.0.min(x), lo.1.min(y));
            hi = (hi.0.max(x), hi.1.max(y));
        }
    }
    let [x0, y0, w, h] = b;
    let (bw, bh) = (hi.0 - lo.0, hi.1 - lo.1);
    let k = match scale {
        Some(s) => s / native_bbox(marks).ok_or("refit at a native scale needs meta['fit'] on every mark")?.2,
        None => pyfloat::min(w / pyfloat::max(bw, 1e-9), h / pyfloat::max(bh, 1e-9)),
    };
    let c = (x0 + 0.5 * w, y0 + 0.5 * h);
    let off = (c.0 - (lo.0 + hi.0) / 2.0 * k, c.1 - (lo.1 + hi.1) / 2.0 * k);
    Ok(marks.iter().map(|m| m.transformed(k, off)).collect())
}

/// `arrangers_base.grid`: one part per cell.
fn grid(ctx: &Ctx, parts: &[Part], arr: &Map<String, Value>) -> Result<Vec<Mark>, String> {
    let [x0, y0, ww, hh] = ctx.box_;
    let grown: Vec<Vec<Mark>> = parts.iter().map(|p| p.voice(ctx.box_)).collect::<Result<_, _>>()?;
    let n = parts.len();
    let nb: Vec<Option<(Pt, Pt, f64)>> = grown.iter().map(|m| native_bbox(m)).collect();
    let natives = nb.iter().all(Option::is_some);
    let boxes: Vec<(f64, f64)> = if natives {
        nb.iter().map(|b| { let (lo, hi, _) = b.unwrap(); (hi.0 - lo.0, hi.1 - lo.1) }).collect()
    } else {
        grown.iter().map(|m| {
            if m.is_empty() {
                return (1.0, 1.0);
            }
            let pts = m.iter().flat_map(|k| k.points.iter());
            let (mut lo, mut hi) = ((f64::INFINITY, f64::INFINITY), (f64::NEG_INFINITY, f64::NEG_INFINITY));
            for &(x, y) in pts {
                lo = (lo.0.min(x), lo.1.min(y));
                hi = (hi.0.max(x), hi.1.max(y));
            }
            (hi.0 - lo.0, hi.1 - lo.1)
        }).collect()
    };
    let scale_of = |cw: f64, ch: f64| boxes.iter().map(|&(bw, bh)| pyfloat::min(cw / pyfloat::max(bw, 1e-9), ch / pyfloat::max(bh, 1e-9)))
        .fold(f64::INFINITY, |a, b| if b < a { b } else { a });
    let mut cols = arr["cols"].as_i64().unwrap() as usize;
    let (rows, s) = if cols == 0 {
        let mut best: Option<(usize, usize, f64)> = None;
        for c in 1..=n {
            let r = n.div_ceil(c);
            let s = scale_of(ww / c as f64, hh / r as f64);
            if best.is_none_or(|b| s > b.2 + 1e-12) {
                best = Some((c, r, s));
            }
        }
        let b = best.ok_or("grid needs a part")?;
        cols = b.0;
        (b.1, b.2)
    } else {
        let r = n.div_ceil(cols);
        (r, scale_of(ww / cols as f64, hh / r as f64))
    };
    let (cw, ch) = (ww / cols as f64, hh / rows as f64);
    let gap = arr["gap"].as_f64().unwrap();
    let common = arr["scale"].as_str() == Some("common");
    let mut out = Vec::new();
    for (i, (p, marks)) in parts.iter().zip(grown).enumerate() {
        let (r, c) = (i / cols, i % cols);
        let cell = [x0 + c as f64 * cw + gap / 2.0, y0 + r as f64 * ch + gap / 2.0, pyfloat::max(cw - gap, 1e-3), pyfloat::max(ch - gap, 1e-3)];
        let placed = if common && natives && gap == 0.0 {
            refit_at(&marks, cell, Some(s))?
        } else if common && natives {
            refit_at(&marks, cell, Some(scale_of(cw - gap, ch - gap)))?
        } else {
            refit_at(&marks, cell, None)?
        };
        out.extend(p.modulate(placed, cell)?);
    }
    Ok(out)
}

/// `core.run(recipe, library=lib)` on a validated recipe: the sheet's inks, in renderer order.
pub fn run(rec: &Map<String, Value>, lib: &FrozenLibrary) -> Result<Vec<Ink>, String> {
    Ok(run_sheet(rec, lib)?.1)
}

/// `core.run(recipe, library=lib)` on a validated recipe: the sheet's marks (the arranger's, in its
/// order) and inks (in renderer order).
pub fn run_sheet(rec: &Map<String, Value>, lib: &FrozenLibrary) -> Result<(Vec<Mark>, Vec<Ink>), String> {
    let frame = rec["frame"].as_array().unwrap();
    let (w, h) = (frame[0].as_f64().unwrap(), frame[1].as_f64().unwrap());
    let seed = rec["seed"].as_i64().unwrap();
    let specs: Vec<&Map<String, Value>> = rec["parts"].as_array().unwrap().iter().map(obj).collect();
    let renderers: Vec<&Map<String, Value>> = specs.iter().map(|p| p.get("renderer").map(obj).unwrap_or_else(|| obj(&rec["renderer"])))
        .collect();
    // Part.reach: the renderer's, then the voice's, then each modulator's (Python's max keeps the first)
    let inset = match rec["margin"].as_f64() {
        Some(m) => m,
        None => {
            let mut best: Option<f64> = None;
            for (p, r) in specs.iter().zip(&renderers) {
                let mut x = reach("renderer", r);
                x = pyfloat::max(x, reach("voice", obj(&p["voice"])));
                for m in p["modulators"].as_array().unwrap() {
                    x = pyfloat::max(x, reach("modulator", obj(m)));
                }
                best = Some(match best { None => x, Some(b) => pyfloat::max(b, x) });
            }
            best.unwrap()
        }
    };
    let inset = pyfloat::min(inset, 0.25 * pyfloat::min(w, h));
    let bx = [inset, inset, w - 2.0 * inset, h - 2.0 * inset];
    let parts: Vec<Part> = specs.iter().enumerate().map(|(i, p)| Part { index: i, spec: (*p).clone(), seed: seed + i as i64,
                                                                        frame: [w, h], sheet_seed: seed, lib }).collect();
    let arr = obj(&rec["arranger"]);
    let actx = Ctx { frame: [w, h], sheet_seed: seed, box_: bx, seed, stage: "arranger".into(),
                     module: arr["id"].as_str().unwrap().into(), lib };
    let marks = match arr["id"].as_str().unwrap() {
        "single" => {
            let mut out = Vec::new();
            for p in &parts {
                out.extend(p.run(bx)?);
            }
            out
        }
        "poly_converse" => super::kitpoly::poly_converse(&actx, &parts, arr)?,
        "poly_scatter" => super::kitpoly::poly_scatter(&actx, &parts, arr)?,
        "poly_page" => super::kitpoly::poly_page(&actx, &parts, arr)?,
        "dev_chorus" => super::kitchorus::dev_chorus(&actx, &parts, arr)?,
        "grid" => grid(&actx, &parts, arr)?,
        "oehlen_found" => super::kitfound::oehlen_found(&actx, &parts, arr)?,
        "listen" => super::kitlisten::listen(&actx, &parts, arr)?,
        "found_play" => super::kitplay::found_play(&actx, &parts, arr)?.0,
        "arch" => super::kitarch::arch(&actx, &parts, arr)?,
        other => return Err(format!("kit arranger {other:?} is not ported")),
    };
    let mut inks = Vec::new();
    for (i, r) in renderers.iter().enumerate() {
        let mine: Vec<&Mark> = marks.iter().filter(|m| m.part == i).collect();
        let ctx = parts[i].ctx("renderer", r["id"].as_str().unwrap(), bx);
        let out = super::kitmods::render(&ctx, r, &mine)?;
        inks.extend(out.into_iter().map(|k| Ink { part: i, ..k }));
    }
    Ok((marks, inks))
}

#[cfg(test)]
mod tests {
    #[test]
    fn crc32_matches_zlib() {
        assert_eq!(super::crc32(b""), 0);
        assert_eq!(super::crc32(b"123456789"), 0xCBF4_3926);
    }
}
