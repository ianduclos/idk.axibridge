//! Tween layers: `axibridge/tween.py` `materialize` and the session's
//! `_materialize_tweens`, which fill every tween layer's source geometry
//! before `resolve_project` runs.
//!
//! Ported: `TweenParams` (validation and the keys/a/b sync), pairs and
//! keyframe chains (`chain_segment`: isometric segments, the key snap,
//! per-segment vs global curves), sweeps (time-invariant stamps),
//! `follow_master` with a master t (`map_window`, `map_time_curve`,
//! `resolve_local_t`, `master_driven_curve`), nested tweens
//! (`effective_generator`, depth 8), both compatibility routes (the parameter
//! route regenerates through the ported generator; the structural route is
//! `lerp_paths`), `lerp_params` (int/float/bool/str rules, the `seed` rule
//! with `_frame_seed`'s SHA-256 of `f"{va}:{vb}:{t}"`), `lerp_affine`
//! (decomposed, shortest arc; `math.hypot` and lone sin/cos are CPython's),
//! `blend_effect_stacks`, and the endpoint effect stack run on the placed
//! in-between with the tween's own ctx.
//!
//! `model(**p).model_dump()` (`_blend_module_params`) is reproduced from the
//! port's field declarations ([`model_dump`]): a declared float holds a float
//! once given (a given `3` dumps `3.0`) and its declared default otherwise
//! (an int default stays an int, rule 8), ints and bools as coerced, strings
//! and Literals as given, undeclared keys dropped. The hidden captured-geometry
//! field of pen, drawing, brush and shape is dumped and deep-lerped by
//! [`crate::tween_geometry`] (`_blend_geometry`, `_blend_source_params`);
//! mosca2's is not, and its tweens are refused (`tween-geometry:mosca2`). A
//! module with any other structured field type makes the tween unsupported. Group placement is `groups.tween_frames` and
//! `groups.tween_source_correction`, ported literally ([`tween_frames`],
//! [`source_correction`]); the compositor runs a grouped tween's effects from
//! its `_effect_translation` (`Project::effect_origins`). Time offsets fold
//! through `registry::fold_time_axis`.
//!
//! `materialize` never raises in Python: any exception makes the tween empty.
//! Here a Python exception (invalid params, a missing reference, an
//! incompatible pair, a module error) likewise gives an empty tween, while
//! something not ported is reported ("tween-groups", "tween-geometry:mosca2", "tween-params:<kind>:<id>",
//! a module id), never guessed.

use std::collections::HashMap;

use serde_json::{Map, Value};

use crate::compose::{self, Affine, CanvasLayer, Project};
use crate::context::EffectContext;
use crate::geom::Path;
use crate::params::{self, FieldSpec, PyNum};
use crate::pyfloat;

pub const MAX_CHAIN_KEYS: usize = 24;
const KEY_SNAP: f64 = 1e-9;

/// A Python exception inside `materialize` (the tween resolves empty).
struct PyErr;

enum Fail {
    Py,
    Unsupported(String),
}

impl From<PyErr> for Fail {
    fn from(_: PyErr) -> Fail {
        Fail::Py
    }
}

type R<T> = Result<T, Fail>;

fn unsupported<T>(what: impl Into<String>) -> R<T> {
    Err(Fail::Unsupported(what.into()))
}

// --- TweenParams ---------------------------------------------------------------

pub struct TweenParams {
    pub a: String,
    pub b: String,
    pub keys: Vec<String>,
    pub t: f64,
    pub sweep: i64,
}

/// `TweenParams(**params)`: Err = ValidationError.
pub fn tween_params(v: &Value) -> Result<TweenParams, String> {
    let empty = Value::Object(Map::new());
    let v = if v.is_null() { &empty } else { v };
    let mut r = params::Params::new(v)?;
    let req_str = |k: &str| -> Result<String, String> {
        match v.get(k) {
            Some(Value::String(s)) => Ok(s.clone()),
            _ => Err(format!("{k}: a string is required")),
        }
    };
    let mut a = req_str("a")?;
    let mut b = req_str("b")?;
    let keys: Vec<String> = match v.get("keys") {
        None => Vec::new(),
        Some(Value::Array(ks)) => ks.iter().map(|k| k.as_str().map(String::from).ok_or("keys: strings"))
            .collect::<Result<_, _>>()?,
        Some(_) => return Err("keys: a list".into()),
    };
    if keys.len() > MAX_CHAIN_KEYS {
        return Err("keys: too many".into());
    }
    let t = r.float("t", 0.5, params::ge_le(0.0, 1.0))?;
    let sweep = r.int("sweep", 1, params::ge_le(1.0, 60.0))?;
    r.bool("follow_master", false)?;
    r.choice("time_curve", "linear", &["linear", "cosine", "cosine_pingpong"])?;
    r.float("window_from", 0.0, params::ge_le(0.0, 1.0))?;
    r.float("window_to", 1.0, params::ge_le(0.0, 1.0))?;
    if !keys.is_empty() {
        if keys.len() < 2 {
            return Err("a keyframe chain needs at least 2 keys".into());
        }
        let mut u = keys.clone();
        u.sort();
        u.dedup();
        if u.len() != keys.len() {
            return Err("a keyframe chain cannot repeat a layer".into());
        }
        a = keys[0].clone();
        b = keys[keys.len() - 1].clone();
    }
    Ok(TweenParams { a, b, keys, t, sweep })
}

/// `chain_key_ids`: the keys when 3 or more, else none (a pair).
fn chain_keys(p: &TweenParams) -> &[String] {
    if p.keys.len() > 2 { &p.keys } else { &[] }
}

// --- time mapping ------------------------------------------------------------------

/// `map_time_curve`
pub fn map_time_curve(local_t: f64, curve: &str) -> f64 {
    let t = pyfloat::min(1.0, pyfloat::max(0.0, local_t));
    match curve {
        "cosine" => 0.5 - 0.5 * pyfloat::cos(std::f64::consts::PI * t),
        "cosine_pingpong" => 0.5 - 0.5 * pyfloat::cos(2.0 * std::f64::consts::PI * t),
        _ => t,
    }
}

/// `chain_segment(u, n_keys, curve)`
pub fn chain_segment(u: f64, n_keys: usize, curve: &str) -> (usize, f64) {
    let n_seg = n_keys.saturating_sub(1).max(1);
    let global = curve == "cosine_pingpong";
    let mut g = pyfloat::min(1.0, pyfloat::max(0.0, u));
    if global {
        g = map_time_curve(g, curve);
    }
    if n_seg == 1 {
        return (0, if global { g } else { map_time_curve(g, curve) });
    }
    let mut pos = g * n_seg as f64;
    let nearest = pyfloat::round(pos) as f64;
    if (pos - nearest).abs() < KEY_SNAP {
        pos = nearest;
    }
    let seg = pos.floor() as i64;
    let (seg, mut local) = if seg >= n_seg as i64 { (n_seg - 1, 1.0) } else { (seg as usize, pos - seg as f64) };
    if !global {
        local = map_time_curve(local, curve);
    }
    (seg, local)
}

fn num_or(v: Option<&Value>, d: f64) -> f64 {
    v.and_then(Value::as_f64).unwrap_or(d)
}

/// `map_window`
pub fn map_window(master_t: f64, window_from: f64, window_to: f64) -> f64 {
    let mt = pyfloat::min(1.0, pyfloat::max(0.0, master_t));
    if window_to > window_from {
        return pyfloat::min(1.0, pyfloat::max(0.0, (mt - window_from) / (window_to - window_from)));
    }
    if mt < window_from { 0.0 } else { 1.0 }
}

/// `resolve_local_t(params, master_t)` on the RAW stored params (a stored
/// int `t` stays an int: it reaches `_frame_seed`'s f-string).
fn resolve_local_t(params: &Value, master_t: Option<f64>) -> PyNum {
    if let Some(mt) = master_t {
        if params.get("follow_master").and_then(Value::as_bool).unwrap_or(false) {
            let local = map_window(mt, num_or(params.get("window_from"), 0.0), num_or(params.get("window_to"), 1.0));
            let keys = params.get("keys").and_then(Value::as_array).map_or(0, Vec::len);
            if keys > 2 {
                return PyNum { v: local, is_int: false };
            }
            let curve = params.get("time_curve").and_then(Value::as_str).unwrap_or("linear");
            return PyNum { v: map_time_curve(local, curve), is_int: false };
        }
    }
    match params.get("t") {
        Some(Value::Number(n)) if n.is_i64() || n.is_u64() => PyNum { v: n.as_f64().unwrap(), is_int: true },
        Some(v) => PyNum { v: v.as_f64().unwrap_or(0.5), is_int: false },
        None => PyNum { v: 0.5, is_int: false },
    }
}

/// `master_driven_curve`
fn master_driven_curve(params: &Value, master_t: Option<f64>) -> String {
    if master_t.is_some() && params.get("follow_master").and_then(Value::as_bool).unwrap_or(false) {
        params.get("time_curve").and_then(Value::as_str).unwrap_or("linear").to_string()
    } else {
        "linear".into()
    }
}

// --- params dumps and lerps -------------------------------------------------------

/// `Model(**given).model_dump()` from a port's field declarations (see the
/// module doc). Err(None) = a field type this does not reproduce.
pub fn model_dump(fields: &[FieldSpec], given: &Value) -> Result<Map<String, Value>, Option<String>> {
    let mut out = Map::new();
    for f in fields {
        let v = given.get(f.name);
        let dumped = match (f.ty, v) {
            (_, None) => f.default.clone(),
            ("float", Some(x)) => Value::from(params::coerce_float(f.name, x).map_err(Some)?),
            ("int", Some(x)) => Value::from(params::coerce_int(f.name, x).map_err(Some)?),
            ("bool", Some(x)) => Value::Bool(params::Params::coerce_bool(f.name, x).map_err(Some)?),
            ("str", Some(x)) | ("literal", Some(x)) => x.clone(),
            _ => return Err(None),
        };
        out.insert(f.name.to_string(), dumped);
    }
    Ok(out)
}

#[derive(Clone, Copy)]
enum Num {
    I(i64),
    F(f64),
}

fn num(v: &Value) -> Option<Num> {
    match v {
        Value::Number(n) if n.is_i64() => Some(Num::I(n.as_i64().unwrap())),
        Value::Number(n) if n.is_u64() => None,
        Value::Number(n) => Some(Num::F(n.as_f64().unwrap())),
        _ => None,
    }
}

fn numf(n: Num) -> f64 {
    match n {
        Num::I(i) => i as f64,
        Num::F(f) => f,
    }
}

/// `_lerp_value`
fn lerp_value(va: &Value, vb: &Value, t: f64) -> Value {
    if va.is_boolean() || vb.is_boolean() {
        return if t < 0.5 { va.clone() } else { vb.clone() };
    }
    match (num(va), num(vb)) {
        (Some(a), Some(b)) => {
            // va + (vb - va) * t: the int difference is exact before it meets t
            let diff = match (a, b) {
                (Num::I(x), Num::I(y)) => (y - x) as f64,
                _ => numf(b) - numf(a),
            };
            let out = numf(a) + diff * t;
            match (a, b) {
                (Num::I(_), Num::I(_)) => Value::from(pyfloat::round(out)),
                _ => Value::from(out),
            }
        }
        _ => if t < 0.5 { va.clone() } else { vb.clone() },
    }
}

/// Python `==` on two JSON-ish values (1 == 1.0, True == 1).
fn py_eq(a: &Value, b: &Value) -> bool {
    let n = |v: &Value| -> Option<f64> {
        match v {
            Value::Bool(x) => Some(if *x { 1.0 } else { 0.0 }),
            Value::Number(n) => n.as_f64(),
            _ => None,
        }
    };
    match (n(a), n(b)) {
        (Some(x), Some(y)) => x == y,
        (None, None) => a == b,
        _ => false,
    }
}

/// `str(v)` for a param value
fn py_str(v: &Value) -> String {
    match v {
        Value::Null => "None".into(),
        Value::Bool(b) => if *b { "True".into() } else { "False".into() },
        Value::Number(_) => match num(v) {
            Some(Num::I(i)) => i.to_string(),
            Some(Num::F(f)) => pyfloat::repr(f),
            None => v.to_string(),
        },
        Value::String(s) => s.clone(),
        other => other.to_string(),
    }
}

/// `_frame_seed(va, vb, t)`
fn frame_seed(va: &Value, vb: &Value, t: PyNum) -> i64 {
    let s = format!("{}:{}:{}", py_str(va), py_str(vb), t.repr());
    let d = crate::sha256::sha256(s.as_bytes());
    (u32::from_be_bytes([d[0], d[1], d[2], d[3]]) % 10000) as i64
}

/// `lerp_params(pa, pb, t, defaults)` over full dumps (same keys).
fn lerp_params(pa: &Map<String, Value>, pb: &Map<String, Value>, t: PyNum, defaults: &Map<String, Value>)
               -> Map<String, Value> {
    let mut out = Map::new();
    let mut keys: Vec<&String> = defaults.keys().collect();
    for k in pa.keys().chain(pb.keys()) {
        if !keys.contains(&k) {
            keys.push(k);
        }
    }
    let null = Value::Null;
    for key in keys {
        let va = pa.get(key).or(defaults.get(key)).unwrap_or(&null);
        let vb = pb.get(key).or(defaults.get(key)).unwrap_or(&null);
        let v = if key == "seed" {
            let nz = |v: &Value| !py_eq(v, &Value::from(0));
            if py_eq(va, vb) {
                va.clone()
            } else if nz(va) && t.v <= 0.0 {
                va.clone()
            } else if nz(vb) && t.v >= 1.0 {
                vb.clone()
            } else {
                Value::from(frame_seed(va, vb, t))
            }
        } else {
            lerp_value(va, vb, t.v)
        };
        out.insert(key.clone(), v);
    }
    out
}

/// `_blend_module_params(module, pa, pb, t)` for a ported module's fields;
/// `validate` runs the port's own validation on each side (Python's
/// `model(**p)` raising).
fn blend_module_params(kind: &str, id: &str, fields: &[FieldSpec], validate: &dyn Fn(&Value) -> bool,
                       pa: &Value, pb: &Value, t: PyNum) -> R<Map<String, Value>> {
    let empty = Value::Object(Map::new());
    let pa = if pa.is_null() { &empty } else { pa };
    let pb = if pb.is_null() { &empty } else { pb };
    if !validate(pa) || !validate(pb) {
        return Err(Fail::Py);
    }
    let dump = |v: &Value| model_dump(fields, v).map_err(|e| match e {
        Some(_) => Fail::Py,
        None => Fail::Unsupported(format!("tween-params:{kind}:{id}")),
    });
    let (da, db, dd) = (dump(pa)?, dump(pb)?, dump(&empty)?);
    Ok(lerp_params(&da, &db, t, &dd))
}

/// `_blend_module_params` for a source (`morph` false: the nested reduction in `effective_generator`), or
/// `_blend_source_params` (`morph` true: `_source_paths_at`), whose hidden captured-geometry field is deep-lerped
/// on top of the stepped value when A and B share its structure (`tween_geometry`).
fn source_blend(gen: &str, pa: &Value, pb: &Value, t: PyNum, morph: bool) -> R<Map<String, Value>> {
    let Some(m) = crate::registry::get_source(gen) else { return unsupported(gen) };
    let mut fields = (m.fields)();
    let validate = |v: &Value| (m.prepare)(v).is_ok();
    let Some(hidden) = crate::tween_geometry::hidden_field(gen) else {
        return blend_module_params("source", gen, &fields, &validate, pa, pb, t);
    };
    // The hidden field is dumped here (its JSON-mode dump), the rest as any module's.
    fields.retain(|f| f.name != hidden);
    let mut out = blend_module_params("source", gen, &fields, &validate, pa, pb, t)?;
    let dump = |v: &Value| crate::tween_geometry::dump(gen, v.get(hidden)).map_err(|_| Fail::Py);
    let (ga, gb) = (dump(pa)?, dump(pb)?);
    let blended = if morph { crate::tween_geometry::blend(&ga, &gb, t.v) } else { None };
    // else lerp_params' stepped value (`_lerp_value` on two lists)
    out.insert(hidden.to_string(), blended.unwrap_or(if t.v < 0.5 { ga } else { gb }));
    Ok(out)
}

fn effect_blend(eid: &str, pa: &Value, pb: &Value, t: PyNum) -> R<Map<String, Value>> {
    let Some(m) = crate::registry::get_effect(eid) else { return unsupported(eid) };
    let fields = (m.fields)();
    let validate = |v: &Value| (m.prepare)(v).is_ok();
    blend_module_params("effect", eid, &fields, &validate, pa, pb, t)
}

// --- affine lerp ------------------------------------------------------------------

/// `decompose_affine`
fn decompose(m: &Affine) -> [f64; 6] {
    let rot = m.b.atan2(m.a); // libm atan2 (rule 13)
    let mut sx = pyfloat::hypot(m.a, m.b);
    if sx == 0.0 {
        sx = 1e-12;
    }
    let sy = (m.a * m.d - m.b * m.c) / sx;
    let shear = (m.a * m.c + m.b * m.d) / (sx * sx);
    [m.e, m.f, rot, sx, sy, shear]
}

/// `compose_affine`
fn compose_affine(v: [f64; 6]) -> Affine {
    let [e, f, rot, sx, sy, shear] = v;
    let (cos, sin) = (pyfloat::cos(rot), pyfloat::sin(rot));
    Affine { a: sx * cos, b: sx * sin, c: sx * cos * shear - sy * sin, d: sx * sin * shear + sy * cos, e, f }
}

/// `lerp_affine(ma, mb, t)`
pub fn lerp_affine(ma: &Affine, mb: &Affine, t: f64) -> Affine {
    let (da, db) = (decompose(ma), decompose(mb));
    let two_pi = 2.0 * std::f64::consts::PI;
    let mut drot = db[2] - da[2];
    if drot > std::f64::consts::PI {
        drot -= two_pi;
    } else if drot < -std::f64::consts::PI {
        drot += two_pi;
    }
    let mut vals = [0.0; 6];
    for i in 0..6 {
        vals[i] = da[i] + (db[i] - da[i]) * t;
    }
    vals[2] = da[2] + drot * t;
    compose_affine(vals)
}

// --- the materialiser ---------------------------------------------------------------

/// Everything `materialize` reads: the normalised project JSON (for source
/// params and tween fields) and the compositor's parsed layers.
pub struct Scene<'a> {
    pub json: &'a Value,
    pub project: &'a Project,
}

impl<'a> Scene<'a> {
    fn layer_json(&self, id: &str) -> Option<&'a Value> {
        self.json["layers"].as_array()?.iter().find(|l| l["id"].as_str() == Some(id))
    }
    fn layer(&self, id: &str) -> Option<&'a CanvasLayer> {
        self.project.layers.iter().find(|l| l.id == id)
    }
    fn needs_group_frames(&self) -> bool {
        if !self.project.groups.is_empty() {
            return true;
        }
        self.json["layers"].as_array().into_iter().flatten().any(|l| {
            let tin = l.get("tween_input_transform");
            let ident = match tin {
                None | Some(Value::Null) => true,
                Some(v) => Affine::from_json(Some(v)).map_or(false, |a| a == Affine::default()),
            };
            !ident || l.get("tween_reference_transforms").and_then(Value::as_object).map_or(false, |m| !m.is_empty())
        })
    }
}

/// `effective_generator(layer, project, master_t)`: Ok(None) = Python's None.
fn effective_generator(sc: &Scene, lj: &Value, master_t: Option<f64>, depth: u32)
                       -> R<Option<(String, Value, f64)>> {
    if depth > 8 {
        return Ok(None);
    }
    let src = &lj["source"];
    let ty = src["type"].as_str().unwrap_or("");
    let own = || {
        let fo = num_or(lj.get("frame_offset"), 0.0);
        let ff = lj.get("frame_follow").and_then(Value::as_bool).unwrap_or(false);
        fo + match master_t { Some(m) if ff => m, _ => 0.0 }
    };
    if ty == "generator" {
        if let Some(g) = src.get("generator").and_then(Value::as_str).filter(|g| !g.is_empty()) {
            let p = match src.get("params") {
                None | Some(Value::Null) => Value::Object(Map::new()),
                Some(v) => v.clone(),
            };
            return Ok(Some((g.to_string(), p, own())));
        }
        return Ok(None);
    }
    if ty != "tween" {
        return Ok(None);
    }
    let params = src.get("params").cloned().unwrap_or(Value::Null);
    let Ok(p) = tween_params(&params) else { return Ok(None) };
    let keys = chain_keys(&p);
    let (ka, kb, ti) = if !keys.is_empty() {
        let (seg, ti) = chain_segment(resolve_local_t(&params, master_t).v, keys.len(),
                                      &master_driven_curve(&params, master_t));
        (keys[seg].clone(), keys[seg + 1].clone(), PyNum { v: ti, is_int: false })
    } else {
        (p.a.clone(), p.b.clone(), resolve_local_t(&params, master_t))
    };
    let (Some(la), Some(lb)) = (sc.layer_json(&ka), sc.layer_json(&kb)) else { return Ok(None) };
    let ega = effective_generator(sc, la, master_t, depth + 1)?;
    let egb = effective_generator(sc, lb, master_t, depth + 1)?;
    let (Some(ega), Some(egb)) = (ega, egb) else { return Ok(None) };
    if ega.0 != egb.0 {
        return Ok(None);
    }
    let blended = source_blend(&ega.0, &ega.1, &egb.1, ti, false)?;
    let off = ega.2 + (egb.2 - ega.2) * ti.v;
    Ok(Some((ega.0, Value::Object(blended), off + own())))
}

fn structures_match(ga: &[Path], gb: &[Path]) -> bool {
    ga.len() == gb.len() && ga.iter().zip(gb).all(|(a, b)| a.points.len() == b.points.len())
}

/// `check_compatible(la, lb, geo_a, geo_b, project)`: true = compatible.
fn compatible(sc: &Scene, la: &Value, lb: &Value, ga: &[Path], gb: &[Path]) -> R<bool> {
    if la["id"] == lb["id"] {
        return Ok(false);
    }
    let ega = effective_generator(sc, la, None, 0)?;
    let egb = effective_generator(sc, lb, None, 0)?;
    if let (Some(a), Some(b)) = (&ega, &egb) {
        if a.0 == b.0 {
            return Ok(true);
        }
    }
    Ok(!ga.is_empty() && !gb.is_empty() && structures_match(ga, gb))
}

/// `check_compatible(la, lb, geo_a, geo_b, project)` with Python's reasons: `Ok(None)` when A and B can tween, else
/// the sentence `create_tween_layer` refuses with. An endpoint whose reduction raises in Python is an `Err`.
pub fn check_compatible(json: &Value, project: &Project, a: &str, b: &str, ga: &[Path], gb: &[Path]) -> Result<Option<String>, String> {
    if a == b {
        return Ok(Some("pick two different layers".into()));
    }
    let sc = Scene { json, project };
    let (Some(la), Some(lb)) = (sc.layer_json(a), sc.layer_json(b)) else { return Err(format!("unknown layer: {a} or {b}")) };
    let fail = |f: Fail| match f {
        Fail::Py => "the interpolation endpoints could not be evaluated".to_string(),
        Fail::Unsupported(what) => what,
    };
    let ega = effective_generator(&sc, la, None, 0).map_err(fail)?;
    let egb = effective_generator(&sc, lb, None, 0).map_err(fail)?;
    if let (Some(x), Some(y)) = (&ega, &egb) {
        if x.0 == y.0 {
            return Ok(None);
        }
    }
    if !ga.is_empty() && !gb.is_empty() && structures_match(ga, gb) {
        return Ok(None);
    }
    let is_tween = |l: &Value| l["source"]["type"].as_str() == Some("tween");
    if is_tween(la) || is_tween(lb) {
        return Ok(Some("interpolation layers can only nest when both sides reduce to the same generator".into()));
    }
    Ok(Some("layers are not interpolatable: need the same generator on both, or identical path structure (use 'duplicate layer')".into()))
}

/// `tween.materialize(layer, project, source_geometry)` for the tween `id` of `json` (its params as `json` holds them,
/// at its own stored position): every tween is materialised in dependency order over `geo`, and `id`'s paths come
/// back. A module or effect Rust lacks is an `Err` naming it.
pub fn materialize_layer(json: &Value, project: &Project, id: &str, geo: &HashMap<String, Vec<Path>>, diameters: &HashMap<String, f64>) -> Result<Vec<Path>, String> {
    let sc = Scene { json, project };
    let mut geo = geo.clone();
    let blocked = materialize_all(&sc, &mut geo, None, diameters);
    if let Some((_, what)) = blocked.into_iter().next() {
        return Err(what);
    }
    Ok(geo.remove(id).unwrap_or_default())
}

/// `_source_paths_at(la, lb, geo_a, geo_b, t, master_t, project)`
fn source_paths_at(sc: &Scene, la: &Value, lb: &Value, ga: &[Path], gb: &[Path], t: f64, master_t: Option<f64>)
                   -> R<Vec<Path>> {
    let ega = effective_generator(sc, la, master_t, 0)?;
    let egb = effective_generator(sc, lb, master_t, 0)?;
    if let (Some(a), Some(b)) = (&ega, &egb) {
        if a.0 == b.0 {
            if crate::tween_geometry::NOT_DUMPED.contains(&a.0.as_str()) {
                return unsupported(format!("tween-geometry:{}", a.0));
            }
            let mut params = Value::Object(source_blend(&a.0, &a.1, &b.1, PyNum { v: t, is_int: false }, true)?);
            let off = a.2 + (b.2 - a.2) * t;
            if off != 0.0 || a.2 != 0.0 || b.2 != 0.0 {
                params = crate::registry::fold_time_axis(&a.0, &params, off).map_err(|_| Fail::Py)?;
            }
            let bed = crate::compose::project_bed(sc.json);
            let doc = crate::registry::run_source_on(&a.0, &params, Some(bed)).map_err(|_| Fail::Py)?;
            return Ok(doc.layers.into_iter().flat_map(|l| l.paths).collect());
        }
    }
    // structural: pointwise lerp
    let mut out = Vec::with_capacity(ga.len());
    for (pa, pb) in ga.iter().zip(gb) {
        let pts: Vec<_> = pa.points.iter().zip(&pb.points)
            .map(|(&(ax, ay), &(bx, by))| (ax + (bx - ax) * t, ay + (by - ay) * t)).collect();
        if pts.is_empty() {
            return Err(Fail::Py); // Path(points=[]) raises
        }
        out.push(Path::new(pts, if t < 0.5 { pa.filled } else { pb.filled }));
    }
    Ok(out)
}

/// `groups.inverse`: a singular or non-finite placement raises (the tween resolves empty).
fn inverse(m: &Affine) -> R<Affine> {
    let det = m.a * m.d - m.b * m.c;
    let finite = [m.a, m.b, m.c, m.d, m.e, m.f].iter().all(|v| v.is_finite());
    if !finite || !det.is_finite() || det.abs() < 1e-12 {
        return Err(Fail::Py);
    }
    Ok(Affine { a: m.d / det, b: -m.b / det, c: -m.c / det, d: m.a / det,
                e: (m.c * m.f - m.d * m.e) / det, f: (m.b * m.e - m.a * m.f) / det })
}

/// `groups.chain(project, gid)` as group ids, root first.
fn chain_ids(sc: &Scene, gid: Option<&str>) -> R<Vec<String>> {
    Ok(sc.project.chain(gid).map_err(|_| Fail::Py)?.into_iter().map(|g| g.id.clone()).collect())
}

/// `groups.world(project, gid)`
fn world(sc: &Scene, gid: Option<&str>) -> R<Affine> {
    let mut w = Affine::default();
    for g in sc.project.chain(gid).map_err(|_| Fail::Py)? {
        w = compose::mul(&w, &g.transform);
    }
    Ok(w)
}

fn affine_of(v: Option<&Value>) -> Affine {
    match v {
        None | Some(Value::Null) => Affine::default(),
        v => Affine::from_json(v).unwrap_or_default(),
    }
}

/// A layer's `tween_reference_transforms` / `tween_reference_baselines` entry.
fn affine_entry(lj: &Value, field: &str, id: &str) -> Option<Affine> {
    lj.get(field).and_then(Value::as_object).and_then(|m| m.get(id)).map(|v| affine_of(Some(v)))
}

/// The refs `tween_frames` reads: `keys or [a, b]` of the raw params.
fn frame_refs(lj: &Value) -> Vec<String> {
    let p = &lj["source"]["params"];
    match p.get("keys").and_then(Value::as_array) {
        Some(k) if !k.is_empty() => k.iter().map(|v| v.as_str().unwrap_or("").to_string()).collect(),
        _ => [p.get("a"), p.get("b")].iter().map(|v| v.and_then(Value::as_str).unwrap_or("").to_string()).collect(),
    }
}

/// `groups.tween_frames(project, layer)`: the input frame, and per reference its frame with the ancestry it shares
/// with the tween removed.
fn tween_frames(sc: &Scene, tween: &CanvasLayer, tj: &Value) -> R<(Affine, Vec<(String, Affine)>)> {
    let own = chain_ids(sc, tween.group_id.as_deref())?;
    let refs = frame_refs(tj);
    let mut layers = Vec::new();
    for r in &refs {
        layers.push((sc.layer(r).ok_or(Fail::Py)?, sc.layer_json(r).ok_or(Fail::Py)?));
    }
    let input_tf = affine_of(tj.get("tween_input_transform"));
    let extra = tj.get("tween_reference_transforms").and_then(Value::as_object).filter(|m| !m.is_empty());
    if own.is_empty() && layers.iter().all(|(l, _)| l.group_id.is_none()) && input_tf == Affine::default() && extra.is_none() {
        return Ok((Affine::default(), refs.iter().zip(&layers).map(|(r, (l, _))| (r.clone(), l.transform)).collect()));
    }
    let input = compose::mul(
        &compose::mul(&inverse(&tween.transform)?, &compose::mul(&world(sc, tween.group_id.as_deref())?, &tween.transform)),
        &input_tf,
    );
    let mut out = Vec::new();
    for (rid, (rl, rj)) in refs.iter().zip(&layers) {
        let theirs = chain_ids(sc, rl.group_id.as_deref())?;
        let shared = own.iter().zip(&theirs).take_while(|(a, b)| a == b).map(|(a, _)| a.clone()).last();
        let shared_tf = world(sc, shared.as_deref())?;
        let base = if rj["source"]["type"].as_str() == Some("tween") {
            rl.transform
        } else {
            compose::mul(&world(sc, rl.group_id.as_deref())?, &rl.transform)
        };
        let ex = affine_entry(tj, "tween_reference_transforms", rid).unwrap_or_default();
        out.push((rid.clone(), compose::mul(&ex, &compose::mul(&inverse(&shared_tf)?, &base))));
    }
    Ok((input, out))
}

/// `math.isclose(a, b, rel_tol=1e-10, abs_tol=1e-10)`
fn isclose(a: f64, b: f64) -> bool {
    if a == b {
        return true;
    }
    if a.is_infinite() || b.is_infinite() {
        return false;
    }
    let d = (a - b).abs();
    d <= 1e-10 * a.abs().max(b.abs()) || d <= 1e-10
}

/// `groups.tween_source_correction(project, layer, master_t, depth)`: the placement hierarchy edits introduced
/// relative to a nested tween's parameter morph.
fn source_correction(sc: &Scene, lj: &Value, master_t: Option<f64>, depth: u32) -> R<Affine> {
    if lj["source"]["type"].as_str() != Some("tween") || depth > 8 {
        return Ok(Affine::default());
    }
    let params = lj["source"].get("params").cloned().unwrap_or(Value::Null);
    let params = if params.is_null() { Value::Object(Map::new()) } else { params };
    let keys: Vec<String> = match params.get("keys").and_then(Value::as_array) {
        Some(k) if k.len() > 2 => k.iter().map(|v| v.as_str().unwrap_or("").to_string()).collect(),
        _ => Vec::new(),
    };
    let u = resolve_local_t(&params, master_t);
    let (a, b, t) = if !keys.is_empty() {
        let (seg, t) = chain_segment(u.v, keys.len(), &master_driven_curve(&params, master_t));
        (keys[seg].clone(), keys[seg + 1].clone(), t)
    } else {
        let s = |k: &str| params.get(k).and_then(Value::as_str).map(String::from).ok_or(Fail::Py);
        (s("a")?, s("b")?, u.v)
    };
    let id = lj["id"].as_str().unwrap_or("");
    let layer = sc.layer(id).ok_or(Fail::Py)?;
    let (la, lb) = (sc.layer(&a).ok_or(Fail::Py)?, sc.layer(&b).ok_or(Fail::Py)?);
    let (laj, lbj) = (sc.layer_json(&a).ok_or(Fail::Py)?, sc.layer_json(&b).ok_or(Fail::Py)?);
    let (c, refs) = tween_frames(sc, layer, lj)?;
    let frame = |k: &str| refs.iter().find(|(r, _)| r == k).map(|(_, f)| *f).ok_or(Fail::Py);
    let ra = compose::mul(&frame(&a)?, &source_correction(sc, laj, master_t, depth + 1)?);
    let rb = compose::mul(&frame(&b)?, &source_correction(sc, lbj, master_t, depth + 1)?);
    let ba = affine_entry(lj, "tween_reference_baselines", &a).unwrap_or(la.transform);
    let bb = affine_entry(lj, "tween_reference_baselines", &b).unwrap_or(lb.transform);
    if c == Affine::default() && ra == ba && rb == bb {
        return Ok(Affine::default());
    }
    let left = compose::mul(&ra, &inverse(&ba)?);
    let right = compose::mul(&rb, &inverse(&bb)?);
    let (l6, r6) = ([left.a, left.b, left.c, left.d, left.e, left.f], [right.a, right.b, right.c, right.d, right.e, right.f]);
    if l6.iter().zip(&r6).all(|(x, y)| isclose(*x, *y)) {
        return Ok(compose::mul(&c, &left));
    }
    let baseline = lerp_affine(&ba, &bb, t);
    match inverse(&baseline) {
        Ok(inv) => Ok(compose::mul(&compose::mul(&c, &lerp_affine(&ra, &rb, t)), &inv)),
        Err(_) => Ok(compose::mul(&c, &lerp_affine(&left, &right, t))),
    }
}

/// `materialize(layer, project, source_geometry, override_t, master_t, line_diameter_mm)`
fn materialize_inner(sc: &Scene, tween: &CanvasLayer, tj: &Value, geo: &HashMap<String, Vec<Path>>,
                     override_t: Option<f64>, master_t: Option<f64>, line_diameter_mm: f64) -> R<Vec<Path>> {
    let stored = tj["source"].get("params").cloned().unwrap_or(Value::Null);
    let p = tween_params(&stored).map_err(|_| Fail::Py)?;
    let keys = chain_keys(&p).to_vec();
    let ids: Vec<String> = if keys.is_empty() { vec![p.a.clone(), p.b.clone()] } else { keys.clone() };
    let mut lj = Vec::new();
    let mut lc = Vec::new();
    for id in &ids {
        let (Some(j), Some(c)) = (sc.layer_json(id), sc.layer(id)) else { return Err(Fail::Py) };
        lj.push(j);
        lc.push(c);
    }
    let empty: Vec<Path> = Vec::new();
    let geos: Vec<&Vec<Path>> = ids.iter().map(|id| geo.get(id).unwrap_or(&empty)).collect();
    for i in 0..ids.len() - 1 {
        if !compatible(sc, lj[i], lj[i + 1], geos[i], geos[i + 1])? {
            return Ok(Vec::new());
        }
    }
    let mut curve = "linear".to_string();
    let us: Vec<f64> = if p.sweep <= 1 {
        if override_t.is_some() {
            curve = master_driven_curve(&stored, master_t);
        }
        vec![override_t.unwrap_or(p.t)]
    } else {
        (1..=p.sweep).map(|i| i as f64 / (p.sweep + 1) as f64).collect()
    };
    // `tween_frames`: the input frame and each reference's frame, shared group ancestry removed
    let (input_tf, reference_tfs) = tween_frames(sc, tween, tj)?;
    let grouped = sc.needs_group_frames();
    let page = sc.project.page;
    let mut out = Vec::new();
    for u in us {
        let (seg, t) = if !keys.is_empty() { chain_segment(u, ids.len(), &curve) } else { (0, u) };
        let paths = source_paths_at(sc, lj[seg], lj[seg + 1], geos[seg], geos[seg + 1], t, master_t)?;
        let frame = |id: &str| reference_tfs.iter().find(|(k, _)| k == id).map(|(_, a)| *a).ok_or(Fail::Py);
        let (mut ra, mut rb) = (frame(&ids[seg])?, frame(&ids[seg + 1])?);
        if grouped {
            ra = compose::mul(&ra, &source_correction(sc, lj[seg], master_t, 0)?);
            rb = compose::mul(&rb, &source_correction(sc, lj[seg + 1], master_t, 0)?);
        }
        let placement = compose::mul(&input_tf, &lerp_affine(&ra, &rb, t));
        let mut placed = compose::transform_paths(&paths, &placement);
        let ctx = EffectContext {
            layer_id: tween.id.clone(),
            translation: (placement.e, placement.f),
            seed: if t < 0.5 { compose::layer_effect_seed(lc[seg]) } else { compose::layer_effect_seed(lc[seg + 1]) },
            page: Some(page),
            line_diameter_mm,
            // tween geometry is source geometry: always materialised exactly
            exactness: crate::context::Exactness::Exact,
        };
        // blend_effect_stacks: same effect-id sequence -> per-step lerp, else step whole
        let (ea, eb) = (&lc[seg].effects, &lc[seg + 1].effects);
        let same = ea.len() == eb.len() && ea.iter().zip(eb.iter()).all(|(x, y)| x.effect == y.effect);
        let mut steps: Vec<(String, Value)> = Vec::new();
        if !same {
            for s in if t < 0.5 { ea } else { eb } {
                if s.enabled {
                    steps.push((s.effect.clone(), s.params.clone()));
                }
            }
        } else {
            for (sa, sb) in ea.iter().zip(eb.iter()) {
                let params = effect_blend(&sa.effect, &sa.params, &sb.params, PyNum { v: t, is_int: false })?;
                if if t < 0.5 { sa.enabled } else { sb.enabled } {
                    steps.push((sa.effect.clone(), Value::Object(params)));
                }
            }
        }
        for (eid, params) in steps {
            if crate::registry::get_effect(&eid).is_none() {
                return unsupported(eid);
            }
            placed = crate::registry::run_effect(&eid, &params, &placed, &ctx).map_err(|_| Fail::Py)?;
        }
        out.extend(placed);
    }
    Ok(out)
}

/// The tween ids in `Session._tween_dependency_order`.
fn dependency_order<'a>(sc: &Scene<'a>) -> Vec<&'a Value> {
    let tweens: Vec<&'a Value> = sc.json["layers"].as_array().into_iter().flatten()
        .filter(|l| l["source"]["type"].as_str() == Some("tween")).collect();
    fn refs(l: &Value) -> Vec<String> {
        let p = &l["source"]["params"];
        match p.get("keys").and_then(Value::as_array) {
            Some(k) if !k.is_empty() => k.iter().filter_map(|v| v.as_str().map(String::from)).collect(),
            _ => [p.get("a"), p.get("b")].iter().filter_map(|v| v.and_then(Value::as_str).map(String::from)).collect(),
        }
    }
    let mut ordered: Vec<&'a Value> = Vec::new();
    let mut seen: Vec<String> = Vec::new();
    fn visit<'v>(l: &'v Value, tweens: &[&'v Value], seen: &mut Vec<String>, stack: &mut Vec<String>,
                 ordered: &mut Vec<&'v Value>, refs: &dyn Fn(&Value) -> Vec<String>) {
        let id = l["id"].as_str().unwrap_or("").to_string();
        if seen.contains(&id) || stack.contains(&id) {
            return;
        }
        stack.push(id.clone());
        for r in refs(l) {
            if let Some(dep) = tweens.iter().find(|t| t["id"].as_str() == Some(&r)) {
                visit(dep, tweens, seen, stack, ordered, refs);
            }
        }
        stack.retain(|x| x != &id);
        seen.push(id);
        ordered.push(l);
    }
    for l in &tweens {
        visit(l, &tweens, &mut seen, &mut Vec::new(), &mut ordered, &refs);
    }
    ordered
}

/// `Session._materialize_tweens(master_t, geo)`: every tween layer's geometry
/// written into `geo`, in dependency order. Returns, per tween that could not
/// be materialised, (tween id, what is not ported); its geometry is left
/// empty, and the caller decides whether the resolve needed it.
pub fn materialize_all(sc: &Scene, geo: &mut HashMap<String, Vec<Path>>, master_t: Option<f64>,
                       diameters: &HashMap<String, f64>) -> Vec<(String, String)> {
    materialize_all_memo(sc, geo, master_t, diameters, None)
}

/// Every layer a tween's materialisation can read: its references (`a`, `b`,
/// chain keys), and theirs when a reference is itself a tween, transitively.
fn tween_closure(sc: &Scene, tj: &Value) -> Vec<String> {
    let mut out: Vec<String> = Vec::new();
    let mut todo: Vec<&Value> = vec![tj];
    while let Some(lj) = todo.pop() {
        for id in frame_refs(lj) {
            if id.is_empty() || out.contains(&id) {
                continue;
            }
            if let Some(j) = sc.layer_json(&id) {
                if j["source"]["type"].as_str() == Some("tween") {
                    todo.push(j);
                }
            }
            out.push(id);
        }
    }
    out
}

/// The memo key of one tween's materialisation (rsperf): everything it reads.
/// Its own layer JSON; every layer of its closure, JSON and current geometry;
/// the groups and the scene-wide group-frames switch; the page; the times;
/// the pen diameter; the asset store's version (generators read images).
fn memo_key(sc: &Scene, tj: &Value, geo: &HashMap<String, Vec<Path>>, override_t: Option<f64>,
            master_t: Option<f64>, d: f64) -> crate::cache::Key {
    let mut h = crate::cache::Hasher128::new();
    // a layer as JSON and as parsed (callers keep the two in step; the parse
    // is what blending, frames and seeds read)
    let layer = |h: &mut crate::cache::Hasher128, id: &str| {
        h.str(id).str(&sc.layer_json(id).map(params::canonical_json).unwrap_or_default());
        if let Some(l) = sc.layer(id) {
            let t = &l.transform;
            for v in [t.a, t.b, t.c, t.d, t.e, t.f] {
                h.f64(v);
            }
            h.str(l.group_id.as_deref().unwrap_or("\0")).u64(l.effect_seed.map_or(u64::MAX, |v| v as u64));
            compose::effects_key(h, &l.effects);
        }
    };
    h.str("tween");
    layer(&mut h, tj["id"].as_str().unwrap_or(""));
    for id in tween_closure(sc, tj) {
        layer(&mut h, &id);
        h.key(geo.get(&id).map(|g| crate::cache::hash_paths(g)).unwrap_or(crate::cache::Key(0)));
    }
    h.str(&params::canonical_json(&sc.json["groups"])).u64(sc.needs_group_frames() as u64);
    let page = sc.project.page;
    h.f64(page.0).f64(page.1).f64(page.2).f64(page.3);
    for t in [override_t, master_t] {
        match t {
            Some(v) => h.u64(1).f64(v),
            None => h.u64(0),
        };
    }
    h.f64(d).u64(crate::image::assets::store().version());
    h.finish()
}

/// [`materialize_all`] with a memo: each tween whose inputs ([`memo_key`])
/// are unchanged since a resolve through `memo` takes that resolve's
/// geometry (the same bytes; anan's tween redid 78 ms per edit). Only
/// successful materialisations are kept.
pub fn materialize_all_memo(sc: &Scene, geo: &mut HashMap<String, Vec<Path>>, master_t: Option<f64>,
                            diameters: &HashMap<String, f64>, mut memo: Option<&mut compose::Resolver>)
                            -> Vec<(String, String)> {
    let clamped = master_t.map(|m| pyfloat::min(1.0, pyfloat::max(0.0, m)));
    let mut blocked = Vec::new();
    for tj in dependency_order(sc) {
        let id = tj["id"].as_str().unwrap_or("").to_string();
        let Some(layer) = sc.layer(&id) else { continue };
        let params = tj["source"].get("params").cloned().unwrap_or(Value::Null);
        let override_t = match clamped {
            Some(m) if params.get("follow_master").and_then(Value::as_bool).unwrap_or(false) =>
                Some(resolve_local_t(&params, Some(m)).v),
            _ => None,
        };
        let d = diameters.get(layer.pen_id.as_deref().unwrap_or("")).copied()
            .unwrap_or(compose::DEFAULT_LINE_DIAMETER_MM);
        let key = memo.as_ref().map(|_| memo_key(sc, tj, geo, override_t, clamped, d));
        if let (Some(r), Some(k)) = (memo.as_deref_mut(), key) {
            if let Some(p) = r.tween_get(k) {
                geo.insert(id, p.as_ref().clone());
                continue;
            }
        }
        let paths = match materialize_inner(sc, layer, tj, geo, override_t, clamped, d) {
            Ok(p) => {
                if let (Some(r), Some(k)) = (memo.as_deref_mut(), key) {
                    r.tween_put(k, p.clone());
                }
                p
            }
            Err(Fail::Py) => Vec::new(),
            Err(Fail::Unsupported(what)) => {
                blocked.push((id.clone(), what));
                Vec::new()
            }
        };
        geo.insert(id, paths);
    }
    blocked
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn chain_segments() {
        assert_eq!(chain_segment(0.5, 3, "linear"), (1, 0.0));
        assert_eq!(chain_segment(1.0, 4, "linear"), (2, 1.0));
        assert_eq!(chain_segment(0.25, 2, "linear"), (0, 0.25));
    }

    #[test]
    fn affine_endpoints() {
        let a = Affine { a: 0.0, b: 1.0, c: -1.0, d: 0.0, e: 3.0, f: 4.0 };
        let m = lerp_affine(&a, &a, 0.3);
        assert!((m.b - 1.0).abs() < 1e-15 && (m.e - 3.0).abs() < 1e-15);
    }
}
