//! A study for the Hand Drift engine: `studies.py`'s `check_study`, `resolve` and
//! `validate_recipe` (engine `hand_drift`), and the `HandDriftParams` validation they run.
//!
//! The study arrives inside the params (the whole snapshot), so a kept layer never depends on a
//! built-in study file. What this checks: the Study and Control shapes Pydantic enforces that a
//! hand_drift study can violate (required fields, unique keys, control kinds and bounds, `when`
//! conditions), every control against the param it points at, the default values, the given
//! values, and the recipe. Not checked: the recipe's 64 kB size limit and the text patterns of
//! labels and help (they never change what is drawn).

use serde_json::{Map, Value};

use crate::params::{ge_le, Params};

use super::handdrift;
use super::kit;
use super::library::{FrozenLibrary, HAND_IDS, TIMING_IDS};

const HD_HANDS: [&str; 4] = ["hand_1", "hand_2", "hand_3", "hand_4"];
pub const SEED_MAX: f64 = 2_147_483_647.0;

/// What a control may set at a path (`studies.Spec`): the param's type and bounds.
#[derive(Clone, Debug)]
enum Spec {
    Ref { kind: String, optional: bool, none_value: Option<String> },
    Refs { kind: String, min_len: Option<i64>, max_len: Option<i64> },
    Choice(Vec<Value>),
    Bool,
    Num { int: bool, lo: Option<f64>, hi: Option<f64> },
    Str,
    Other(String),
}

impl Spec {
    fn type_name(&self) -> &str {
        match self {
            Spec::Ref { .. } => "ref",
            Spec::Refs { .. } => "refs",
            Spec::Choice(_) => "choice",
            Spec::Bool => "bool",
            Spec::Num { int: true, .. } => "int",
            Spec::Num { int: false, .. } => "float",
            Spec::Str => "str",
            Spec::Other(t) => t,
        }
    }
}

fn hd_ref(kind: &str, optional: bool) -> Spec {
    Spec::Ref { kind: kind.into(), optional, none_value: Some("none".into()) }
}

fn num(int: bool, lo: f64, hi: f64) -> Spec {
    Spec::Num { int, lo: Some(lo), hi: Some(hi) }
}

fn choice(ch: &[&str]) -> Spec {
    Spec::Choice(ch.iter().map(|s| Value::from(*s)).collect())
}

const BLEND: &[&str] = &["mixture", "interp"];
const JOINS: &[&str] = &["smooth", "chain"];
const ROUTE: &[&str] = &["same", "rotate", "shuffle", "each"];
const REGIMES: &[&str] = &["off", "timing", "field"];
const INK: &[&str] = &["a", "b+", "c", "e", "c+e"];

/// `HandDriftParams.model_fields`, in declaration order.
const FIELDS: &[&str] = &["hand_1", "hand_2", "hand_3", "hand_4", "plateau", "blend", "joins", "length", "lines",
    "route_per_line", "regimes", "timing", "wrist_nib", "amount", "nib_width", "mass_width", "nib_angle", "ink", "pen",
    "width", "height", "seed"];

/// `studies.hand_drift_spec(path)`.
fn hd_spec(path: &str) -> Result<Spec, String> {
    Ok(match path {
        "hand_1" | "hand_2" => hd_ref("hand", false),
        "hand_3" | "hand_4" => hd_ref("hand", true),
        "timing" => Spec::Ref { kind: "tempo".into(), optional: false, none_value: None },
        "blend" => choice(BLEND),
        "joins" => choice(JOINS),
        "route_per_line" => choice(ROUTE),
        "regimes" => choice(REGIMES),
        "ink" => choice(INK),
        "wrist_nib" => Spec::Bool,
        "plateau" => num(false, 0.0, 0.6),
        "length" => num(false, 1.0, 12.0),
        "lines" => num(true, 1.0, 8.0),
        "amount" => num(false, 0.0, 2.0),
        "nib_width" => num(false, 0.5, 12.0),
        "mass_width" => num(false, 1.0, 30.0),
        "nib_angle" => num(false, -90.0, 90.0),
        "pen" => num(false, 0.1, 2.0),
        "width" => num(false, 40.0, 300.0),
        "height" => num(false, 40.0, 218.0),
        "seed" => num(true, 0.0, SEED_MAX),
        _ => return Err(format!("control path {path:?} is not a Hand Drift param")),
    })
}

/// One step of a dotted path (`studies._steps`: digits are list indices).
#[derive(Clone, Debug, PartialEq)]
enum Step {
    Idx(usize),
    Key(String),
}

fn steps(path: &str) -> Vec<Step> {
    path.split('.').map(|s| if !s.is_empty() && s.bytes().all(|c| c.is_ascii_digit()) {
        s.parse::<usize>().map(Step::Idx).unwrap_or_else(|_| Step::Key(s.into()))
    } else {
        Step::Key(s.into())
    }).collect()
}

/// `studies.kit_spec(recipe, path)`: the module param a control path points at.
fn kit_spec(recipe: &Map<String, Value>, path: &str) -> Result<Spec, String> {
    let s = steps(path);
    let from_param = |kind: &str, mid: &Value, name: &Step| -> Result<Spec, String> {
        let no = || format!("path {path:?}: {kind} {mid} has no param {name:?}");
        let m = kit::module(kind, mid.as_str().ok_or_else(no)?).map_err(|_| no())?;
        let Step::Key(name) = name else { return Err(no()) };
        let p = m.param(name).ok_or_else(no)?;
        Ok(match p.ty.as_str() {
            "int" | "float" => Spec::Num { int: p.ty == "int", lo: p.min, hi: p.max },
            "bool" => Spec::Bool,
            "choice" => Spec::Choice(p.choices.clone().unwrap_or_default()),
            "ref" => Spec::Ref { kind: p.kind.clone().unwrap_or_default(), optional: p.optional, none_value: None },
            "refs" => Spec::Refs { kind: p.kind.clone().unwrap_or_default(), min_len: p.min_len, max_len: p.max_len },
            "str" => Spec::Str,
            t => Spec::Other(t.into()),
        })
    };
    if s == [Step::Key("seed".into())] {
        return Ok(num(true, 0.0, SEED_MAX));
    }
    fn key(st: &Step) -> Option<&str> {
        match st { Step::Key(k) => Some(k.as_str()), _ => None }
    }
    let id_at = |v: Option<&Value>| v.and_then(|x| x.get("id")).cloned();
    if s.len() == 2 && matches!(key(&s[0]), Some("arranger" | "renderer")) {
        let k = key(&s[0]).unwrap();
        if let Some(id) = id_at(recipe.get(k)) {
            return from_param(k, &id, &s[1]);
        }
    }
    if s.len() >= 4 && key(&s[0]) == Some("parts") {
        if let Step::Idx(pi) = s[1] {
            if let Some(part) = recipe.get("parts").and_then(|p| p.get(pi)) {
                match (key(&s[2]), s.len()) {
                    (Some("voice"), 4) => {
                        if let Some(id) = id_at(part.get("voice")) {
                            return from_param("voice", &id, &s[3]);
                        }
                    }
                    (Some("modulators"), 5) => {
                        if let Step::Idx(mi) = s[3] {
                            if let Some(id) = id_at(part.get("modulators").and_then(|m| m.get(mi))) {
                                return from_param("modulator", &id, &s[4]);
                            }
                        }
                    }
                    (Some("renderer"), 4) => {
                        if let Some(r) = part.get("renderer").filter(|r| !r.is_null()) {
                            if let Some(id) = r.get("id").cloned() {
                                return from_param("renderer", &id, &s[3]);
                            }
                        }
                    }
                    _ => {}
                }
            }
        }
    }
    Err(format!("control path {path:?} does not point at a module param of this recipe"))
}

/// `studies.spec_at(study, recipe, path)`.
fn spec_at(st: &Study, recipe: &Map<String, Value>, path: &str) -> Result<Spec, String> {
    match st.engine.as_str() {
        "kit" => kit_spec(recipe, path),
        "sampler" => sampler_spec(path),
        _ => hd_spec(path),
    }
}

/// `studies.sampler_spec(path)`: a sampler study's controls are its seed and clean.
fn sampler_spec(path: &str) -> Result<Spec, String> {
    match path {
        "seed" => Ok(num(true, 0.0, SEED_MAX)),
        "clean" => Ok(Spec::Bool),
        _ => Err(format!("control path {path:?}: a sampler study's controls are its seed and clean")),
    }
}

/// `hand_drift_ids(kind, lib)`: the engine's own ids plus the library's generative ones.
fn ids(kind: &str, lib: &FrozenLibrary) -> Result<Vec<String>, String> {
    let own: &[&str] = match kind {
        "hand" => &HAND_IDS,
        "tempo" => &TIMING_IDS,
        _ => &[],
    };
    let mut out: Vec<String> = own.iter().map(|s| s.to_string()).collect();
    for id in lib.generative_ids(kind)? {
        if !out.contains(&id) {
            out.push(id);
        }
    }
    Ok(out)
}

/// `HandDriftParams(**loose).model_dump()` with the hands and timing checked against the library
/// (`studies.validate_recipe`, engine hand_drift): every field present, validated values.
fn hd_validate_recipe(r: &Value, lib: &FrozenLibrary) -> Result<Map<String, Value>, String> {
    let m = r.as_object().ok_or("recipe: not an object")?;
    let mut loose = m.clone();
    for h in HD_HANDS {
        if loose.contains_key(h) {
            loose.insert(h.into(), Value::from("matisse"));
        }
    }
    loose.insert("timing".into(), Value::from("staccato"));
    let lv = Value::Object(loose);
    let base = (|| -> Result<Map<String, Value>, String> {
        let mut p = Params::new(&lv)?;
        let mut out = Map::new();
        let hands = ["matisse", "hokusai", "ingres", "shikasta", "nastaliq", "marden", "lichtenberg", "bubble"];
        let opt = ["none", "matisse", "hokusai", "ingres", "shikasta", "nastaliq", "marden", "lichtenberg", "bubble"];
        out.insert("hand_1".into(), p.choice("hand_1", "matisse", &hands)?.into());
        out.insert("hand_2".into(), p.choice("hand_2", "shikasta", &hands)?.into());
        out.insert("hand_3".into(), p.choice("hand_3", "lichtenberg", &opt)?.into());
        out.insert("hand_4".into(), p.choice("hand_4", "none", &opt)?.into());
        out.insert("plateau".into(), p.float("plateau", 0.12, ge_le(0.0, 0.6))?.into());
        out.insert("blend".into(), p.choice("blend", "mixture", BLEND)?.into());
        out.insert("joins".into(), p.choice("joins", "smooth", JOINS)?.into());
        out.insert("length".into(), p.float("length", 6.0, ge_le(1.0, 12.0))?.into());
        out.insert("lines".into(), p.int("lines", 1, ge_le(1.0, 8.0))?.into());
        out.insert("route_per_line".into(), p.choice("route_per_line", "same", ROUTE)?.into());
        out.insert("regimes".into(), p.choice("regimes", "off", REGIMES)?.into());
        out.insert("timing".into(), p.choice("timing", "staccato", &TIMING_IDS)?.into());
        out.insert("wrist_nib".into(), p.bool("wrist_nib", true)?.into());
        out.insert("amount".into(), p.float("amount", 1.0, ge_le(0.0, 2.0))?.into());
        out.insert("nib_width".into(), p.float("nib_width", 3.5, ge_le(0.5, 12.0))?.into());
        out.insert("mass_width".into(), p.float("mass_width", 9.0, ge_le(1.0, 30.0))?.into());
        out.insert("nib_angle".into(), p.float("nib_angle", 35.0, ge_le(-90.0, 90.0))?.into());
        out.insert("ink".into(), p.choice("ink", "e", INK)?.into());
        out.insert("pen".into(), p.float("pen", 0.4, ge_le(0.1, 2.0))?.into());
        out.insert("width".into(), p.float("width", 267.0, ge_le(40.0, 300.0))?.into());
        out.insert("height".into(), p.float("height", 180.0, ge_le(40.0, 218.0))?.into());
        out.insert("seed".into(), p.int("seed", 7000, ge_le(0.0, SEED_MAX))?.into());
        p.forbid_extra()?;
        Ok(out)
    })().map_err(|e| format!("recipe: {e}"))?;
    let mut base = base;
    let hands = ids("hand", lib)?;
    let tempi = ids("tempo", lib)?;
    for h in HD_HANDS {
        let v = m.get(h).cloned().unwrap_or_else(|| base[h].clone());
        let ok = v.as_str().is_some_and(|s| hands.iter().any(|x| x == s) || (s == "none" && (h == "hand_3" || h == "hand_4")));
        if !ok {
            return Err(format!("recipe: {h}={v} is not a library hand"));
        }
        base.insert(h.into(), v);
    }
    let t = m.get("timing").cloned().unwrap_or_else(|| Value::from("staccato"));
    if !t.as_str().is_some_and(|s| tempi.iter().any(|x| x == s)) {
        return Err(format!("recipe: timing={t} is not a library tempo"));
    }
    base.insert("timing".into(), t);
    Ok(base)
}

/// One control of a study (the fields a hand_drift study uses).
#[derive(Clone, Debug)]
pub struct Control {
    pub key: String,
    pub targets: Vec<String>,
    pub label: String,
    pub ty: String,
    pub min: Option<f64>,
    pub max: Option<f64>,
    pub choices: Option<Vec<Value>>,
    pub allow_none: bool,
    pub none_value: Option<String>,
    pub join: Option<String>,
    pub min_len: Option<i64>,
    pub max_len: Option<i64>,
    pub when: Option<Value>,
}

/// The study snapshot (the fields a hand_drift study reads).
#[derive(Clone, Debug)]
pub struct Study {
    pub id: String,
    pub label: String,
    pub version: i64,
    pub engine: String,
    pub keep: String,
    pub recipe: Value,
    pub controls: Vec<Control>,
    pub has_modes: bool,
}

fn re_key(s: &str) -> bool {
    (1..=120).contains(&s.len()) && s.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'_' || c == b'.' || c == b'-')
}

fn re_id(s: &str) -> bool {
    let b = s.as_bytes();
    !b.is_empty() && b.len() <= 64 && (b[0].is_ascii_lowercase() || b[0].is_ascii_digit())
        && b.iter().all(|&c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == b'_' || c == b'-')
}

fn re_path(s: &str) -> bool {
    if s.is_empty() || s.len() > 200 {
        return false;
    }
    let parts: Vec<&str> = s.split('.').collect();
    if parts.len() > 8 {
        return false;
    }
    let first = parts[0].as_bytes();
    if first.is_empty() || !(first[0].is_ascii_alphabetic() || first[0] == b'_')
        || !first.iter().all(|&c| c.is_ascii_alphanumeric() || c == b'_') {
        return false;
    }
    parts[1..].iter().all(|p| !p.is_empty() && p.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'_'))
}

const CONTROL_KEYS: &[&str] = &["key", "path", "paths", "label", "type", "min", "max", "step", "choices", "min_len",
    "max_len", "allow_none", "none_value", "none_label", "join", "group", "help", "when"];
const TYPES: &[&str] = &["int", "float", "bool", "choice", "toggles", "hand", "hands", "tempo", "trail"];

fn num_opt(c: &Map<String, Value>, k: &str) -> Result<Option<f64>, String> {
    match c.get(k) {
        None | Some(Value::Null) => Ok(None),
        Some(v) => {
            let x = crate::params::coerce_float(k, v)?;
            if !(-1e10..=1e10).contains(&x) {
                return Err(format!("control {k}: out of range"));
            }
            Ok(Some(x))
        }
    }
}

fn int_opt(c: &Map<String, Value>, k: &str, lo: i64, hi: i64) -> Result<Option<i64>, String> {
    match c.get(k) {
        None | Some(Value::Null) => Ok(None),
        Some(v) => {
            let x = crate::params::coerce_int(k, v)?;
            if x < lo || x > hi {
                return Err(format!("control {k}: out of range"));
            }
            Ok(Some(x))
        }
    }
}

/// `_when_shape(w, label)`.
fn when_shape(w: &Value, label: &str, depth: usize) -> Result<(), String> {
    let wh = format!("control {label:?}: when");
    if depth > 4 {
        return Err(format!("{wh} nests deeper than 4"));
    }
    let m = w.as_object().ok_or_else(|| format!("{wh} must be an object"))?;
    if let Some(say) = m.get("say").filter(|v| !v.is_null()) {
        if !say.as_str().is_some_and(|s| !s.is_empty() && s.chars().count() <= 120) {
            return Err(format!("{wh}: say is a short sentence"));
        }
    }
    let ops: Vec<&str> = ["is", "not", "in", "all", "any"].into_iter().filter(|k| m.contains_key(*k)).collect();
    let extra = m.keys().any(|k| !["key", "is", "not", "in", "all", "any", "say"].contains(&k.as_str()));
    if extra || ops.len() != 1 {
        return Err(format!("{wh} takes key + one of is / not / in, or all / any"));
    }
    let op = ops[0];
    if op == "all" || op == "any" {
        let l = m[op].as_array().filter(|l| (1..=8).contains(&l.len()) && !m.contains_key("key"))
            .ok_or_else(|| format!("{wh}: {op} is a list of 1-8 conditions, without a key"))?;
        for x in l {
            when_shape(x, label, depth + 1)?;
        }
        return Ok(());
    }
    if !m.get("key").and_then(Value::as_str).is_some_and(re_key) {
        return Err(format!("{wh}: key names another control"));
    }
    let vals: Vec<&Value> = if op == "in" {
        let l = m["in"].as_array().filter(|l| (1..=32).contains(&l.len()))
            .ok_or_else(|| format!("{wh}: in is a list of 1-32 values"))?;
        l.iter().collect()
    } else {
        vec![&m[op]]
    };
    for v in vals {
        let ok = match v {
            Value::String(_) | Value::Number(_) | Value::Bool(_) => true,
            Value::Array(a) => a.len() <= 64,
            _ => false,
        };
        if !ok {
            return Err(format!("{wh}: {v} is not a control value"));
        }
    }
    Ok(())
}

fn parse_control(v: &Value) -> Result<Control, String> {
    let c = v.as_object().ok_or("control: not an object")?;
    if let Some(k) = c.keys().find(|k| !CONTROL_KEYS.contains(&k.as_str())) {
        return Err(format!("control: extra field {k}"));
    }
    let label = c.get("label").and_then(Value::as_str).ok_or("control: label required")?.to_string();
    if label.is_empty() || label.chars().count() > 80 {
        return Err("control: label length".into());
    }
    let ty = c.get("type").and_then(Value::as_str).filter(|t| TYPES.contains(t))
        .ok_or_else(|| format!("control {label:?}: type"))?.to_string();
    let path = match c.get("path") {
        None | Some(Value::Null) => None,
        Some(Value::String(s)) if re_path(s) => Some(s.clone()),
        Some(_) => return Err(format!("control {label:?}: path")),
    };
    let paths = match c.get("paths") {
        None | Some(Value::Null) => None,
        Some(Value::Array(a)) if (1..=8).contains(&a.len()) => Some(a.iter().map(|p| match p.as_str() {
            Some(s) if re_path(s) => Ok(s.to_string()),
            _ => Err(format!("control {label:?}: paths")),
        }).collect::<Result<Vec<_>, _>>()?),
        Some(_) => return Err(format!("control {label:?}: paths")),
    };
    if path.is_some() == paths.is_some() {
        return Err(format!("control {label:?}: give exactly one of path / paths"));
    }
    let targets = path.clone().map(|p| vec![p]).or(paths).unwrap();
    let key = match c.get("key") {
        None | Some(Value::Null) => targets[0].clone(),
        Some(Value::String(s)) if re_key(s) => s.clone(),
        Some(_) => return Err(format!("control {label:?}: key")),
    };
    let min = num_opt(c, "min")?;
    let max = num_opt(c, "max")?;
    if let Some(s) = c.get("step").filter(|v| !v.is_null()) {
        let x = crate::params::coerce_float("step", s)?;
        if !(x > 0.0 && x <= 1e9) {
            return Err(format!("control {label:?}: step"));
        }
    }
    let choices = match c.get("choices") {
        None | Some(Value::Null) => None,
        Some(Value::Array(a)) if (1..=32).contains(&a.len())
            && a.iter().all(|x| matches!(x, Value::String(_) | Value::Number(_) | Value::Bool(_) | Value::Null)) => Some(a.clone()),
        Some(_) => return Err(format!("control {label:?}: choices")),
    };
    let min_len = int_opt(c, "min_len", 0, 64)?;
    let max_len = int_opt(c, "max_len", 1, 64)?;
    let allow_none = match c.get("allow_none") {
        None | Some(Value::Null) => false,
        Some(v) => Params::coerce_bool("allow_none", v)?,
    };
    let none_value = match c.get("none_value") {
        None | Some(Value::Null) => None,
        Some(Value::String(s)) if s.chars().count() <= 40 => Some(s.clone()),
        Some(_) => return Err(format!("control {label:?}: none_value")),
    };
    let join = match c.get("join") {
        None | Some(Value::Null) => None,
        Some(Value::String(s)) if [" ", ",", "+", "|"].contains(&s.as_str()) => Some(s.clone()),
        Some(_) => return Err(format!("control {label:?}: join")),
    };
    let when = c.get("when").filter(|v| !v.is_null()).cloned();
    // Control._shape
    if ty == "int" || ty == "float" {
        match (min, max) {
            (Some(lo), Some(hi)) if lo < hi => {
                if ty == "int" && (lo != lo.trunc() || hi != hi.trunc()) {
                    return Err(format!("control {label:?}: int bounds must be integers"));
                }
            }
            _ => return Err(format!("control {label:?}: numeric controls need min < max")),
        }
    } else if min.is_some() || max.is_some() {
        return Err(format!("control {label:?}: min/max only on numeric controls"));
    }
    if choices.is_some() && ty != "choice" && ty != "toggles" {
        return Err(format!("control {label:?}: choices only on choice / toggles controls"));
    }
    let mut join = join;
    if ty == "toggles" {
        let ch = choices.as_ref().filter(|c| c.iter().all(|x| x.as_str().is_some_and(|s| !s.is_empty())))
            .ok_or_else(|| format!("control {label:?}: a toggles control lists its words as choices"))?;
        let words: Vec<&str> = ch.iter().map(|x| x.as_str().unwrap()).collect();
        if (1..words.len()).any(|i| words[..i].contains(&words[i])) {
            return Err(format!("control {label:?}: choices must be distinct"));
        }
        let j = join.clone().unwrap_or_else(|| ",".into());
        if words.iter().any(|w| w.contains(j.as_str()) || *w != w.trim()) {
            return Err(format!("control {label:?}: a choice may not contain the join"));
        }
        if max_len.is_some_and(|m| m as usize > words.len()) {
            return Err(format!("control {label:?}: max_len exceeds the number of choices"));
        }
        join = Some(j);
    } else if ty == "hands" {
        if join.as_deref().is_some_and(|j| j != " ") {
            return Err(format!("control {label:?}: a joined hands control joins with a space"));
        }
    } else if min_len.is_some() || max_len.is_some() || join.is_some() {
        return Err(format!("control {label:?}: min_len/max_len/join only on hands / toggles controls"));
    }
    if let Some(w) = &when {
        when_shape(w, &label, 0)?;
    }
    if allow_none && !["hand", "tempo", "trail"].contains(&ty.as_str()) {
        return Err(format!("control {label:?}: allow_none only on hand/tempo/trail controls"));
    }
    Ok(Control { key, targets, label, ty, min, max, choices, allow_none, none_value, join, min_len, max_len, when })
}

const STUDY_KEYS: &[&str] = &["id", "label", "version", "parent", "created", "source", "engine", "keep", "inks", "notes",
    "family", "recipe", "controls", "modes"];

/// `Study(**snapshot)` for the fields this engine reads (Pydantic's shape rules on them).
pub fn parse_study(v: &Value) -> Result<Study, String> {
    let s = v.as_object().ok_or("study: not an object")?;
    if let Some(k) = s.keys().find(|k| !STUDY_KEYS.contains(&k.as_str())) {
        return Err(format!("study: extra field {k}"));
    }
    let id = s.get("id").and_then(Value::as_str).filter(|i| re_id(i)).ok_or("study: id")?.to_string();
    let label = s.get("label").and_then(Value::as_str).filter(|l| !l.is_empty() && l.chars().count() <= 120)
        .ok_or("study: label")?.to_string();
    let version = match s.get("version") {
        None => 1,
        Some(v) => crate::params::coerce_int("version", v)?,
    };
    if !(1..=100_000).contains(&version) {
        return Err("study: version".into());
    }
    let engine = match s.get("engine") {
        None => "kit".to_string(),
        Some(Value::String(e)) if ["kit", "hand_drift", "sampler"].contains(&e.as_str()) => e.clone(),
        Some(_) => return Err("study: engine".into()),
    };
    let keep = match s.get("keep") {
        None => "layer".to_string(),
        Some(Value::String(k)) if k == "layer" || k == "voices" => k.clone(),
        Some(_) => return Err("study: keep".into()),
    };
    let recipe = s.get("recipe").filter(|r| r.is_object()).ok_or("study: recipe")?.clone();
    let controls_v = s.get("controls").and_then(Value::as_array).filter(|c| (1..=32).contains(&c.len()))
        .ok_or("study: controls")?;
    let controls = controls_v.iter().map(parse_control).collect::<Result<Vec<_>, _>>()?;
    let keys: Vec<&str> = controls.iter().map(|c| c.key.as_str()).collect();
    if (1..keys.len()).any(|i| keys[..i].contains(&keys[i])) {
        return Err("control keys must be unique".into());
    }
    if keep == "voices" && engine != "kit" {
        return Err("only a kit study can keep its voices as a group of layers".into());
    }
    if s.get("inks").is_some_and(|i| !i.is_null()) && keep != "voices" {
        return Err("inks name the voices of a voices study (keep: voices)".into());
    }
    let has_modes = s.get("modes").is_some_and(|m| !m.is_null());
    Ok(Study { id, label, version, engine, keep, recipe, controls, has_modes })
}

const FRAME_MM: (f64, f64) = (20.0, 400.0);

/// `studies.validate_recipe(study, recipe, lib)`: the engine's normalised recipe.
pub fn validate_recipe(st: &Study, r: &Value, lib: &FrozenLibrary) -> Result<Map<String, Value>, String> {
    match st.engine.as_str() {
        "kit" => kit_recipe(r, lib),
        "sampler" => sampler_recipe(r),
        _ => hd_validate_recipe(r, lib),
    }
}

/// `studies._sampler_recipe(recipe)`: frame + seed (+ clean), normalised; "clean" kept only when given.
fn sampler_recipe(r: &Value) -> Result<Map<String, Value>, String> {
    let r = r.as_object().ok_or("recipe: not an object")?;
    let mut extra: Vec<&String> = r.keys().filter(|k| !["frame", "seed", "clean"].contains(&k.as_str())).collect();
    extra.sort();
    if !extra.is_empty() {
        return Err(format!("recipe: a sampler recipe is frame + seed (+ clean), not {extra:?}"));
    }
    if r.get("clean").is_some_and(|c| !c.is_boolean()) {
        return Err("recipe: clean must be true or false".into());
    }
    let dflt = serde_json::json!([267.0, 180.0]);
    let frame = r.get("frame").unwrap_or(&dflt);
    let ok = frame.as_array().is_some_and(|a| a.len() == 2 && a.iter().all(|v| v.is_number()
        && (FRAME_MM.0..=FRAME_MM.1).contains(&v.as_f64().unwrap())));
    if !ok {
        return Err("recipe: frame must be [W, H] with sides 20-400 mm".into());
    }
    let seed = r.get("seed").cloned().unwrap_or(Value::from(0));
    let seed = seed.as_i64().filter(|s| (0.0..=SEED_MAX).contains(&(*s as f64)))
        .ok_or_else(|| format!("recipe: seed must be an int in [0, {SEED_MAX}]"))?;
    let fr = frame.as_array().unwrap();
    let mut out = Map::new();
    out.insert("frame".into(), serde_json::json!([fr[0].as_f64().unwrap(), fr[1].as_f64().unwrap()]));
    out.insert("seed".into(), Value::from(seed));
    if let Some(c) = r.get("clean") {
        out.insert("clean".into(), c.clone());
    }
    Ok(out)
}

/// `studies._kit_recipe(recipe, lib)`: the kit's validation, then the app's frame limit.
pub fn kit_recipe(r: &Value, lib: &FrozenLibrary) -> Result<Map<String, Value>, String> {
    let out = kit::validate(r, lib).map_err(|e| format!("recipe: {e}"))?;
    let fr = out["frame"].as_array().unwrap();
    if !fr.iter().all(|v| (FRAME_MM.0..=FRAME_MM.1).contains(&v.as_f64().unwrap())) {
        return Err(format!("recipe: frame sides must be 20-400 mm, got {}", out["frame"]));
    }
    Ok(out)
}

/// `studies.get_at(obj, path)`.
fn get_at<'a>(recipe: &'a Map<String, Value>, path: &str) -> Result<&'a Value, String> {
    let no = || format!("path {path:?} does not exist in the recipe");
    let st = steps(path);
    let mut cur = match &st[0] {
        Step::Key(k) => recipe.get(k).ok_or_else(no)?,
        Step::Idx(_) => return Err(no()),
    };
    for step in &st[1..] {
        cur = match (step, cur) {
            (Step::Key(k), Value::Object(m)) => m.get(k).ok_or_else(no)?,
            (Step::Idx(i), Value::Array(a)) => a.get(*i).ok_or_else(no)?,
            _ => return Err(no()),
        };
    }
    Ok(cur)
}

/// `studies.set_at(obj, path, value)`.
fn set_at(recipe: &mut Map<String, Value>, path: &str, value: Value) -> Result<(), String> {
    get_at(recipe, path)?;
    let no = || format!("path {path:?} does not exist in the recipe");
    let st = steps(path);
    let Step::Key(k0) = &st[0] else { return Err(no()) };
    let mut cur = recipe.get_mut(k0).ok_or_else(no)?;
    for step in &st[1..] {
        cur = match (step, cur) {
            (Step::Key(k), Value::Object(m)) => m.get_mut(k).ok_or_else(no)?,
            (Step::Idx(i), Value::Array(a)) => a.get_mut(*i).ok_or_else(no)?,
            _ => return Err(no()),
        };
    }
    *cur = value;
    Ok(())
}

/// `FL.KIND_OF[c.type]`.
fn kind_of(ty: &str) -> &'static str {
    match ty {
        "tempo" => "tempo",
        "trail" => "dance_trail",
        _ => "hand",
    }
}

/// `studies.options_for(study, c, lib)`.
fn options_for(st: &Study, ty: &str, lib: &FrozenLibrary) -> Result<Vec<String>, String> {
    if st.engine == "hand_drift" { ids(kind_of(ty), lib) } else { lib.generative_ids(kind_of(ty)) }
}

/// `studies.coerce(study, recipe, c, v, lib)`.
fn coerce(st: &Study, recipe: &Map<String, Value>, c: &Control, v: &Value, lib: &FrozenLibrary) -> Result<Value, String> {
    let wh = format!("{} ({})", c.label, c.key);
    match c.ty.as_str() {
        "int" | "float" => {
            let n = match v {
                Value::Number(n) => n,
                _ => return Err(format!("{wh}: needs a number, got {v}")),
            };
            let (lo, hi) = (c.min.unwrap(), c.max.unwrap());
            if c.ty == "int" {
                let i = if let Some(i) = n.as_i64() {
                    i
                } else {
                    let f = n.as_f64().ok_or_else(|| format!("{wh}: needs an integer"))?;
                    if !f.is_finite() || f != f.trunc() {
                        return Err(format!("{wh}: needs an integer, got {v}"));
                    }
                    f as i64
                };
                if !(lo <= i as f64 && i as f64 <= hi) {
                    return Err(format!("{wh}: {i} outside [{lo}, {hi}]"));
                }
                Ok(Value::from(i))
            } else {
                let f = n.as_f64().ok_or_else(|| format!("{wh}: needs a number"))?;
                if !f.is_finite() {
                    return Err(format!("{wh}: needs a finite number"));
                }
                if !(lo <= f && f <= hi) {
                    return Err(format!("{wh}: {f} outside [{lo}, {hi}]"));
                }
                Ok(Value::from(f))
            }
        }
        "bool" => match v {
            Value::Bool(_) => Ok(v.clone()),
            _ => Err(format!("{wh}: needs true/false, got {v}")),
        },
        "toggles" => {
            let join = c.join.as_deref().unwrap_or(",");
            let items: Vec<String> = match v {
                Value::String(s) if s.trim().is_empty() => vec![],
                Value::String(s) => s.split(join).map(|x| x.trim().to_string()).collect(),
                Value::Array(a) if a.iter().all(Value::is_string) => a.iter().map(|x| x.as_str().unwrap().to_string()).collect(),
                _ => return Err(format!("{wh}: needs a list of words, got {v}")),
            };
            let ch = c.choices.as_ref().unwrap();
            if items.iter().any(|x| !ch.iter().any(|w| w.as_str() == Some(x))) {
                return Err(format!("{wh}: words are not among the choices"));
            }
            if (1..items.len()).any(|i| items[..i].contains(&items[i])) {
                return Err(format!("{wh}: a word is on twice"));
            }
            let lo = c.min_len.unwrap_or(0);
            let hi = c.max_len.unwrap_or(ch.len() as i64);
            if !(lo <= items.len() as i64 && items.len() as i64 <= hi) {
                return Err(format!("{wh}: takes {lo}-{hi} words, got {}", items.len()));
            }
            Ok(Value::from(items.join(join)))
        }
        "choice" => {
            let allowed: Vec<Value> = match &c.choices {
                Some(ch) => ch.clone(),
                None => match spec_at(st, recipe, &c.targets[0])? {
                    Spec::Choice(ch) => ch,
                    _ => return Err(format!("{wh}: not a choice")),
                },
            };
            if allowed.iter().any(|a| kit::py_eq(a, v)) {
                Ok(v.clone())
            } else {
                Err(format!("{wh}: {v} is not one of the choices"))
            }
        }
        "hands" => {
            let ids = options_for(st, &c.ty, lib)?;
            let items: Vec<String> = match v {
                Value::String(s) if c.join.is_some() => s.split_whitespace().map(str::to_string).collect(),
                Value::Array(a) if a.iter().all(Value::is_string) => a.iter().map(|x| x.as_str().unwrap().to_string()).collect(),
                _ => return Err(format!("{wh}: needs a list of hand ids")),
            };
            let lo = c.min_len.unwrap_or(1);
            let hi = c.max_len.unwrap_or(8);
            if !(lo <= items.len() as i64 && items.len() as i64 <= hi) {
                return Err(format!("{wh}: takes {lo}-{hi} hands, got {}", items.len()));
            }
            if items.iter().any(|x| !ids.contains(x)) {
                return Err(format!("{wh}: hands not in the frozen library"));
            }
            Ok(if c.join.is_some() { Value::from(items.join(" ")) } else { Value::from(items) })
        }
        _ => {
            let options = options_for(st, &c.ty, lib)?;
            // `v == c.none_value` (a null none_value matches a null value)
            if c.allow_none && ((v.is_null() && c.none_value.is_none()) || (v.as_str().is_some() && v.as_str() == c.none_value.as_deref())) {
                return Ok(v.clone());
            }
            match v.as_str() {
                Some(s) if options.iter().any(|o| o == s) => Ok(v.clone()),
                _ => Err(format!("{wh}: {v} is not a frozen library {}", kind_of(&c.ty))),
            }
        }
    }
}

/// Python's `==` between JSON values (1 == 1.0 == True, lists and dicts deep).
fn py_eq_deep(a: &Value, b: &Value) -> bool {
    match (a, b) {
        (Value::Array(x), Value::Array(y)) => x.len() == y.len() && x.iter().zip(y).all(|(p, q)| py_eq_deep(p, q)),
        (Value::Object(x), Value::Object(y)) => x.len() == y.len() && x.iter().all(|(k, p)| y.get(k).is_some_and(|q| py_eq_deep(p, q))),
        _ => kit::py_eq(a, b),
    }
}

/// `_check_control(study, recipe, c)`: does control c fit the params it points at?
fn check_control(st: &Study, recipe: &Map<String, Value>, c: &Control) -> Result<(), String> {
    let mut first: Option<&Value> = None;
    for (i, path) in c.targets.iter().enumerate() {
        let sp = spec_at(st, recipe, path)?;
        let v = get_at(recipe, path)?;
        if i == 0 {
            first = Some(v);
        } else if !py_eq_deep(v, first.unwrap()) {
            return Err(format!("control {:?}: its paths hold different values", c.label));
        }
        let wh = format!("control {:?} ({path})", c.label);
        match c.ty.as_str() {
            "int" | "float" => match &sp {
                Spec::Num { lo, hi, .. } if sp.type_name() == c.ty => {
                    if lo.is_some_and(|l| c.min.unwrap() < l) || hi.is_some_and(|h| c.max.unwrap() > h) {
                        return Err(format!("{wh}: bounds exceed the param's"));
                    }
                }
                _ => return Err(format!("{wh}: the param is {}, not {}", sp.type_name(), c.ty)),
            },
            "bool" => {
                if !matches!(sp, Spec::Bool) {
                    return Err(format!("{wh}: the param is not bool"));
                }
            }
            "choice" if matches!(sp, Spec::Str) => {
                if !c.choices.as_ref().is_some_and(|ch| !ch.is_empty() && ch.iter().all(Value::is_string)) {
                    return Err(format!("{wh}: a choice over a text param lists its choices (as text)"));
                }
            }
            "choice" => match &sp {
                Spec::Choice(ch) => {
                    if let Some(cc) = &c.choices {
                        if !cc.iter().all(|x| ch.iter().any(|s| kit::py_eq(s, x))) {
                            return Err(format!("{wh}: choices are not all among the param's"));
                        }
                    }
                }
                _ => return Err(format!("{wh}: the param is {}, not a choice", sp.type_name())),
            },
            "toggles" => {
                if !matches!(sp, Spec::Str) {
                    return Err(format!("{wh}: toggles join their words into a text param"));
                }
            }
            "hands" if c.join.is_some() => {
                if !matches!(sp, Spec::Str) {
                    return Err(format!("{wh}: a joined hands control needs a string param"));
                }
            }
            "hands" => match &sp {
                Spec::Refs { kind, min_len, max_len } if kind == "hand" => {
                    let lo = c.min_len.filter(|&x| x != 0).unwrap_or(1);
                    let hi = c.max_len.filter(|&x| x != 0).unwrap_or(max_len.filter(|&x| x != 0).unwrap_or(8));
                    if min_len.is_some_and(|m| lo < m) || max_len.is_some_and(|m| hi > m) {
                        return Err(format!("{wh}: length bounds exceed the param's"));
                    }
                }
                _ => return Err(format!("{wh}: the param is not a list of hands")),
            },
            _ => {
                let kind = kind_of(&c.ty);
                match &sp {
                    Spec::Ref { kind: k, optional, none_value } if k == kind => {
                        if c.allow_none && (!optional || c.none_value != *none_value) {
                            return Err(format!("{wh}: the param does not take that value as none"));
                        }
                    }
                    _ => return Err(format!("{wh}: the param is not one {kind} id")),
                }
            }
        }
    }
    Ok(())
}

fn check_when(st: &Study, recipe: &Map<String, Value>, c: &Control, w: &Value, by_key: &[Control],
              lib: &FrozenLibrary) -> Result<(), String> {
    let m = w.as_object().unwrap();
    for op in ["all", "any"] {
        if m.contains_key(op) {
            let l = m.get("all").filter(|v| truthy_list(v)).or_else(|| m.get("any")).and_then(Value::as_array);
            for x in l.into_iter().flatten() {
                check_when(st, recipe, c, x, by_key, lib)?;
            }
            return Ok(());
        }
    }
    let key = m["key"].as_str().unwrap();
    let other = by_key.iter().find(|o| o.key == key).filter(|o| o.key != c.key)
        .ok_or_else(|| format!("control {:?}: when names {key:?}, which is not another control of this study", c.label))?;
    let vals: Vec<&Value> = match m.get("in") {
        Some(Value::Array(a)) => a.iter().collect(),
        _ => vec![m.get("is").or_else(|| m.get("not")).unwrap_or(&Value::Null)],
    };
    for v in vals {
        coerce(st, recipe, other, v, lib).map_err(|e| format!("control {:?}: when {key}: {e}", c.label))?;
    }
    Ok(())
}

fn truthy_list(v: &Value) -> bool {
    v.as_array().is_some_and(|a| !a.is_empty())
}

/// `check_study(study, lib)` for a study without modes.
pub fn check_study(st: &Study, lib: &FrozenLibrary) -> Result<(), String> {
    let recipe = validate_recipe(st, &st.recipe, lib)?;
    let mut controls = Vec::new();
    for c in &st.controls {
        check_control(st, &recipe, c)?;
        let mut c = c.clone();
        if c.ty == "choice" && c.choices.is_none() {
            match spec_at(st, &recipe, &c.targets[0])? {
                Spec::Choice(ch) => c.choices = Some(ch),
                _ => return Err(format!("control {:?}: no choices", c.label)),
            }
        }
        coerce(st, &recipe, &c, get_at(&recipe, &c.targets[0])?, lib)?;
        controls.push(c);
    }
    for c in &controls {
        if let Some(w) = &c.when {
            check_when(st, &recipe, c, w, &controls, lib)?;
        }
    }
    Ok(())
}

/// `resolve(study, values, lib)` for a study without modes: the recipe with the control values
/// written in, validated.
pub fn resolve(st: &Study, values: &Map<String, Value>, lib: &FrozenLibrary) -> Result<Map<String, Value>, String> {
    let mut extra: Vec<&String> = values.keys().filter(|k| !st.controls.iter().any(|c| &c.key == *k)).collect();
    extra.sort();
    if !extra.is_empty() {
        return Err(format!("unknown control value(s) {extra:?}"));
    }
    let mut recipe = validate_recipe(st, &st.recipe, lib)?;
    for c in &st.controls {
        let v = match values.get(&c.key) {
            Some(v) => v.clone(),
            None => get_at(&recipe, &c.targets[0])?.clone(),
        };
        let v = coerce(st, &recipe, c, &v, lib)?;
        for path in &c.targets {
            set_at(&mut recipe, path, v.clone())?;
        }
    }
    validate_recipe(st, &Value::Object(recipe), lib)
}

/// The validated recipe as the engine's params.
pub fn engine_params(r: &Map<String, Value>) -> handdrift::Params {
    let s = |k: &str| r[k].as_str().unwrap().to_string();
    let f = |k: &str| r[k].as_f64().unwrap();
    let route: Vec<String> = HD_HANDS.iter().map(|h| s(h)).filter(|h| h != "none").collect();
    handdrift::Params {
        route,
        plateau: f("plateau"),
        interp: s("blend") == "interp",
        chain: s("joins") == "chain",
        length: f("length"),
        lines: r["lines"].as_i64().unwrap() as usize,
        route_per_line: s("route_per_line"),
        pen: f("pen"),
        width: f("width"),
        height: f("height"),
        seed: r["seed"].as_i64().unwrap(),
        regimes: (s("regimes") != "off").then(|| super::prosody::Regimes {
            kind: s("regimes"),
            wrist_nib: r["wrist_nib"].as_bool().unwrap(),
            amount: f("amount"),
            nib_width: f("nib_width"),
            mass_width: f("mass_width"),
            nib_angle: f("nib_angle"),
            ink: s("ink"),
        }),
    }
}

#[allow(dead_code)]
fn _fields_cover_specs() -> bool {
    FIELDS.iter().all(|f| hd_spec(f).is_ok())
}

#[cfg(test)]
mod tests {
    #[test]
    fn every_field_has_a_spec() {
        assert!(super::_fields_cover_specs());
    }
}
