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
use super::library::{FrozenLibrary, HAND_IDS, TIMING_IDS};

const HD_HANDS: [&str; 4] = ["hand_1", "hand_2", "hand_3", "hand_4"];
pub const SEED_MAX: f64 = 2_147_483_647.0;

/// A `HandDriftParams` field as `studies.hand_drift_spec` describes it.
#[derive(Clone, Debug)]
enum Spec {
    Ref { kind: &'static str, optional: bool },
    Choice(&'static [&'static str]),
    Bool,
    Num { int: bool, lo: f64, hi: f64 },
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

fn spec(path: &str) -> Result<Spec, String> {
    Ok(match path {
        "hand_1" | "hand_2" => Spec::Ref { kind: "hand", optional: false },
        "hand_3" | "hand_4" => Spec::Ref { kind: "hand", optional: true },
        "timing" => Spec::Ref { kind: "tempo", optional: false },
        "blend" => Spec::Choice(BLEND),
        "joins" => Spec::Choice(JOINS),
        "route_per_line" => Spec::Choice(ROUTE),
        "regimes" => Spec::Choice(REGIMES),
        "ink" => Spec::Choice(INK),
        "wrist_nib" => Spec::Bool,
        "plateau" => Spec::Num { int: false, lo: 0.0, hi: 0.6 },
        "length" => Spec::Num { int: false, lo: 1.0, hi: 12.0 },
        "lines" => Spec::Num { int: true, lo: 1.0, hi: 8.0 },
        "amount" => Spec::Num { int: false, lo: 0.0, hi: 2.0 },
        "nib_width" => Spec::Num { int: false, lo: 0.5, hi: 12.0 },
        "mass_width" => Spec::Num { int: false, lo: 1.0, hi: 30.0 },
        "nib_angle" => Spec::Num { int: false, lo: -90.0, hi: 90.0 },
        "pen" => Spec::Num { int: false, lo: 0.1, hi: 2.0 },
        "width" => Spec::Num { int: false, lo: 40.0, hi: 300.0 },
        "height" => Spec::Num { int: false, lo: 40.0, hi: 218.0 },
        "seed" => Spec::Num { int: true, lo: 0.0, hi: SEED_MAX },
        _ => return Err(format!("control path {path:?} is not a Hand Drift param")),
    })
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
pub fn validate_recipe(r: &Value, lib: &FrozenLibrary) -> Result<Map<String, Value>, String> {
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

fn get_at<'a>(recipe: &'a Map<String, Value>, path: &str) -> Result<&'a Value, String> {
    // hand_drift paths are top-level fields
    recipe.get(path).ok_or_else(|| format!("path {path:?} does not exist in the recipe"))
}

/// `studies.coerce(study, recipe, c, v, lib)` (hand_drift engine).
fn coerce(c: &Control, v: &Value, lib: &FrozenLibrary) -> Result<Value, String> {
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
        "choice" => {
            let allowed: Vec<Value> = match &c.choices {
                Some(ch) => ch.clone(),
                None => match spec(&c.targets[0])? {
                    Spec::Choice(ch) => ch.iter().map(|s| Value::from(*s)).collect(),
                    _ => return Err(format!("{wh}: not a choice")),
                },
            };
            if allowed.iter().any(|a| py_eq(a, v)) {
                Ok(v.clone())
            } else {
                Err(format!("{wh}: {v} is not one of the choices"))
            }
        }
        "hand" | "tempo" | "trail" => {
            let kind = match c.ty.as_str() {
                "hand" => "hand",
                "tempo" => "tempo",
                _ => "dance_trail",
            };
            let options = ids(kind, lib)?;
            if c.allow_none && v.as_str().is_some() && v.as_str() == c.none_value.as_deref() {
                return Ok(v.clone());
            }
            match v.as_str() {
                Some(s) if options.iter().any(|o| o == s) => Ok(v.clone()),
                _ => Err(format!("{wh}: {v} is not a frozen library {kind}")),
            }
        }
        // toggles / hands never pass `check_control` for a hand_drift study
        _ => Err(format!("{wh}: {} controls do not apply to Hand Drift", c.ty)),
    }
}

/// Python's `==` between JSON scalars (1 == 1.0 == True).
fn py_eq(a: &Value, b: &Value) -> bool {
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

/// `_check_control(study, recipe, c)` (hand_drift engine).
fn check_control(recipe: &Map<String, Value>, c: &Control) -> Result<(), String> {
    let mut first: Option<&Value> = None;
    for (i, path) in c.targets.iter().enumerate() {
        let sp = spec(path)?;
        let v = get_at(recipe, path)?;
        if i == 0 {
            first = Some(v);
        } else if !py_eq(v, first.unwrap()) {
            return Err(format!("control {:?}: its paths hold different values", c.label));
        }
        let wh = format!("control {:?} ({path})", c.label);
        match c.ty.as_str() {
            "int" | "float" => match sp {
                Spec::Num { int, lo, hi } if int == (c.ty == "int") => {
                    if c.min.unwrap() < lo || c.max.unwrap() > hi {
                        return Err(format!("{wh}: bounds exceed the param's"));
                    }
                }
                _ => return Err(format!("{wh}: the param is not {}", c.ty)),
            },
            "bool" => {
                if !matches!(sp, Spec::Bool) {
                    return Err(format!("{wh}: the param is not bool"));
                }
            }
            "choice" => match sp {
                Spec::Choice(ch) => {
                    if let Some(cc) = &c.choices {
                        if !cc.iter().all(|x| ch.iter().any(|s| py_eq(&Value::from(*s), x))) {
                            return Err(format!("{wh}: choices are not all among the param's"));
                        }
                    }
                }
                _ => return Err(format!("{wh}: the param is not a choice")),
            },
            "toggles" => return Err(format!("{wh}: toggles join their words into a text param")),
            "hands" if c.join.is_some() => return Err(format!("{wh}: a joined hands control needs a string param")),
            "hands" => return Err(format!("{wh}: the param is not a list of hands")),
            _ => {
                let kind = match c.ty.as_str() {
                    "hand" => "hand",
                    "tempo" => "tempo",
                    _ => "dance_trail",
                };
                match sp {
                    Spec::Ref { kind: k, optional } if k == kind => {
                        if c.allow_none && (!optional || c.none_value.as_deref() != Some("none")) {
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

fn check_when(c: &Control, w: &Value, by_key: &[Control], lib: &FrozenLibrary) -> Result<(), String> {
    let m = w.as_object().unwrap();
    for op in ["all", "any"] {
        if let Some(l) = m.get(op).and_then(Value::as_array) {
            for x in l {
                check_when(c, x, by_key, lib)?;
            }
            return Ok(());
        }
    }
    let key = m["key"].as_str().unwrap();
    let other = by_key.iter().find(|o| o.key == key).filter(|o| o.key != c.key)
        .ok_or_else(|| format!("control {:?}: when names {key:?}, which is not another control of this study", c.label))?;
    let vals: Vec<&Value> = match m.get("in") {
        Some(Value::Array(a)) => a.iter().collect(),
        _ => vec![m.get("is").or_else(|| m.get("not")).unwrap()],
    };
    for v in vals {
        coerce(other, v, lib).map_err(|e| format!("control {:?}: when {key}: {e}", c.label))?;
    }
    Ok(())
}

/// `check_study(study, lib)` for a hand_drift study without modes.
pub fn check_study(st: &Study, lib: &FrozenLibrary) -> Result<(), String> {
    let recipe = validate_recipe(&st.recipe, lib)?;
    let mut controls = Vec::new();
    for c in &st.controls {
        check_control(&recipe, c)?;
        let mut c = c.clone();
        if c.ty == "choice" && c.choices.is_none() {
            if let Spec::Choice(ch) = spec(&c.targets[0])? {
                c.choices = Some(ch.iter().map(|s| Value::from(*s)).collect());
            }
        }
        coerce(&c, get_at(&recipe, &c.targets[0])?, lib)?;
        controls.push(c);
    }
    for c in &controls {
        if let Some(w) = &c.when {
            check_when(c, w, &controls, lib)?;
        }
    }
    Ok(())
}

/// `resolve(study, values, lib)` for a hand_drift study without modes: the recipe with the
/// control values written in, validated.
pub fn resolve(st: &Study, values: &Map<String, Value>, lib: &FrozenLibrary) -> Result<Map<String, Value>, String> {
    let mut extra: Vec<&String> = values.keys().filter(|k| !st.controls.iter().any(|c| &c.key == *k)).collect();
    extra.sort();
    if !extra.is_empty() {
        return Err(format!("unknown control value(s) {extra:?}"));
    }
    let mut recipe = validate_recipe(&st.recipe, lib)?;
    for c in &st.controls {
        let v = match values.get(&c.key) {
            Some(v) => v.clone(),
            None => get_at(&recipe, &c.targets[0])?.clone(),
        };
        let v = coerce(c, &v, lib)?;
        for path in &c.targets {
            if !recipe.contains_key(path) {
                return Err(format!("path {path:?} does not exist in the recipe"));
            }
            recipe.insert(path.clone(), v.clone());
        }
    }
    validate_recipe(&Value::Object(recipe), lib)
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
    FIELDS.iter().all(|f| spec(f).is_ok())
}

#[cfg(test)]
mod tests {
    #[test]
    fn every_field_has_a_spec() {
        assert!(super::_fields_cover_specs());
    }
}
