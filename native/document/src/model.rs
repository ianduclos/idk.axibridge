//! The document's state: Python's `Project` kept as Python-shaped JSON objects (the exact
//! `Project.model_dump(mode="json")` shape, so import, the parity harness and an export back
//! stay trivial: DOCUMENT.md B2), each layer and group behind its own `Arc`, and the source
//! geometry as immutable blocks shared by reference.
//!
//! Layers and groups are JSON objects rather than typed structs (a deliberate simplification
//! of DOCUMENT.md B1's sketch, same sharing): params stay `Value`s as B2 requires, unknown
//! fields survive, and `Arc::make_mut` copies only the layer an edit touches, so an undo
//! snapshot costs the vector of pointers. Every write goes through [`complete_layer`] /
//! [`complete_group`], which apply Pydantic's defaults and coercions for the typed fields.

use std::collections::HashMap;
use std::sync::{Arc, OnceLock};

use axibridge_engine::cache::{hash_paths, Key};
use axibridge_engine::Path;
use serde_json::{json, Map, Value};

use crate::affine::Affine;

pub type Obj = Map<String, Value>;

/// A layer's source geometry: never mutated, replaced wholesale (the engine's purity
/// contract), shared by every undo state that did not replace it.
pub struct Block {
    pub paths: Vec<Path>,
    pub points: usize,
    key: OnceLock<Key>,
}

pub type Geo = Arc<Block>;

impl Block {
    pub fn new(paths: Vec<Path>) -> Geo {
        let points = paths.iter().map(|p| p.points.len()).sum();
        Arc::new(Block { paths, points, key: OnceLock::new() })
    }

    /// The engine's 128-bit content key (`cache::hash_paths`), computed once.
    pub fn key(&self) -> Key {
        *self.key.get_or_init(|| hash_paths(&self.paths))
    }

    /// Bytes this block pins: 16 per point plus about 25 per path (DOCUMENT.md B4).
    pub fn bytes(&self) -> usize {
        16 * self.points + 25 * self.paths.len()
    }
}

/// One immutable state of the document. Cloning is cheap: every field is shared.
#[derive(Clone, Default)]
pub struct State {
    /// Every `Project` field except `layers` and `groups`, in Python's field order.
    pub meta: Arc<Obj>,
    /// Drawing order, bottom first, as Python.
    pub layers: Vec<Arc<Obj>>,
    pub groups: Vec<Arc<Obj>>,
    /// Source geometry per layer id, in the layer's local frame.
    pub geometry: HashMap<String, Geo>,
}

const PROJECT_FIELDS: [&str; 10] =
    ["version", "name", "layers", "groups", "guide", "view", "pens_used", "backend_params", "plot_options", "staging"];

impl State {
    /// `Project.model_dump(mode="json")`.
    pub fn to_python_json(&self) -> Value {
        let mut out = Obj::new();
        for k in PROJECT_FIELDS {
            match k {
                "layers" => out.insert(k.into(), Value::Array(self.layers.iter().map(|l| Value::Object((**l).clone())).collect())),
                "groups" => out.insert(k.into(), Value::Array(self.groups.iter().map(|g| Value::Object((**g).clone())).collect())),
                _ => out.insert(k.into(), self.meta.get(k).cloned().unwrap_or(Value::Null)),
            };
        }
        for (k, v) in self.meta.iter() {
            if !out.contains_key(k) {
                out.insert(k.clone(), v.clone());
            }
        }
        Value::Object(out)
    }

    /// From a project JSON (`project.json` as the engine's loader normalised it): every model
    /// completed with Python's defaults, geometry empty.
    pub fn from_python_json(v: &Value) -> Result<State, String> {
        let m = v.as_object().ok_or("project: not an object")?;
        let mut meta = Obj::new();
        meta.insert("version".into(), json!(3));
        meta.insert("name".into(), Value::String(get_str(m, "name").unwrap_or("untitled").to_string()));
        meta.insert("guide".into(), complete_guide(m.get("guide"))?);
        let view = match m.get("view") {
            None => "portrait",
            Some(Value::String(s)) if s == "portrait" || s == "landscape" => s.as_str(),
            Some(_) => return Err("view: 'portrait' or 'landscape'".into()),
        };
        meta.insert("view".into(), json!(view));
        let mut pens = Obj::new();
        for (k, p) in m.get("pens_used").and_then(Value::as_object).into_iter().flatten() {
            pens.insert(k.clone(), complete_pen(p)?);
        }
        meta.insert("pens_used".into(), Value::Object(pens));
        meta.insert("backend_params".into(), m.get("backend_params").cloned().unwrap_or_else(|| json!({})));
        meta.insert("plot_options".into(), complete_plot_options(m.get("plot_options"))?);
        meta.insert("staging".into(), m.get("staging").cloned().unwrap_or_else(|| json!([])));
        for (k, x) in m {
            if !PROJECT_FIELDS.contains(&k.as_str()) {
                meta.insert(k.clone(), x.clone());
            }
        }
        let mut layers = Vec::new();
        for l in m.get("layers").and_then(Value::as_array).into_iter().flatten() {
            layers.push(Arc::new(complete_layer(l, None)?));
        }
        let mut groups = Vec::new();
        for g in m.get("groups").and_then(Value::as_array).into_iter().flatten() {
            groups.push(Arc::new(complete_group(g, None)?));
        }
        Ok(State { meta: Arc::new(meta), layers, groups, geometry: HashMap::new() })
    }

    pub fn layer_index(&self, id: &str) -> Option<usize> {
        self.layers.iter().position(|l| get_str(l, "id") == Some(id))
    }

    /// `Project.layer(id)`: an unknown id is an error.
    pub fn layer(&self, id: &str) -> Result<&Obj, String> {
        self.layer_index(id).map(|i| &*self.layers[i]).ok_or_else(|| format!("unknown layer: '{id}'"))
    }

    pub fn layer_mut(&mut self, i: usize) -> &mut Obj {
        Arc::make_mut(&mut self.layers[i])
    }

    pub fn group_index(&self, id: &str) -> Option<usize> {
        self.groups.iter().position(|g| get_str(g, "id") == Some(id))
    }

    pub fn view(&self) -> &str {
        get_str(&self.meta, "view").unwrap_or("portrait")
    }

    /// Pen id -> line diameter (mm) from `pens_used` with the machine `library` over it
    /// (`Session.pens()`).
    pub fn diameters(&self, library: &[Value]) -> HashMap<String, f64> {
        let mut out = HashMap::new();
        for (k, p) in self.meta.get("pens_used").and_then(Value::as_object).into_iter().flatten() {
            out.insert(k.clone(), p.get("line_diameter_mm").and_then(Value::as_f64).unwrap_or(0.4));
        }
        for p in library {
            if let Some(id) = p.get("id").and_then(Value::as_str) {
                out.insert(id.to_string(), p.get("line_diameter_mm").and_then(Value::as_f64).unwrap_or(0.4));
            }
        }
        out
    }
}

// -- accessors ---------------------------------------------------------------------------

pub fn get_str<'a>(o: &'a Obj, k: &str) -> Option<&'a str> {
    o.get(k).and_then(Value::as_str)
}

pub fn get_bool(o: &Obj, k: &str, default: bool) -> bool {
    o.get(k).and_then(Value::as_bool).unwrap_or(default)
}

pub fn id_of(o: &Obj) -> &str {
    get_str(o, "id").unwrap_or("")
}

pub fn source(l: &Obj) -> &Obj {
    static EMPTY: OnceLock<Obj> = OnceLock::new();
    l.get("source").and_then(Value::as_object).unwrap_or_else(|| EMPTY.get_or_init(Obj::new))
}

pub fn source_type(l: &Obj) -> &str {
    get_str(source(l), "type").unwrap_or("")
}

pub fn generator(l: &Obj) -> Option<&str> {
    get_str(source(l), "generator").filter(|g| !g.is_empty())
}

pub fn transform(o: &Obj) -> Affine {
    o.get("transform").and_then(|t| Affine::from_json(t).ok()).unwrap_or_default()
}

pub fn affine_field(o: &Obj, k: &str) -> Affine {
    o.get(k).and_then(|t| Affine::from_json(t).ok()).unwrap_or_default()
}

pub fn set_affine(o: &mut Obj, k: &str, a: &Affine) {
    o.insert(k.into(), a.to_json());
}

/// `dict[str, Affine]` field (`tween_reference_*`) in its stored order.
pub fn affine_map(o: &Obj, k: &str) -> Vec<(String, Affine)> {
    o.get(k)
        .and_then(Value::as_object)
        .map(|m| m.iter().map(|(k, v)| (k.clone(), Affine::from_json(v).unwrap_or_default())).collect())
        .unwrap_or_default()
}

pub fn set_affine_map(o: &mut Obj, k: &str, m: &[(String, Affine)]) {
    let mut out = Obj::new();
    for (id, a) in m {
        out.insert(id.clone(), a.to_json());
    }
    o.insert(k.into(), Value::Object(out));
}

/// `Session._tween_refs`: every layer id a tween references (`keys`, else `[a, b]`), as values
/// (a missing `a` is `null`, as Python's `p.get("a")`).
pub fn tween_refs(l: &Obj) -> Vec<Value> {
    let p = source(l).get("params").and_then(Value::as_object);
    let keys = p.and_then(|p| p.get("keys")).and_then(Value::as_array).filter(|k| !k.is_empty());
    match keys {
        Some(k) => k.clone(),
        None => vec![p.and_then(|p| p.get("a")).cloned().unwrap_or(Value::Null), p.and_then(|p| p.get("b")).cloned().unwrap_or(Value::Null)],
    }
}

/// [`tween_refs`] as strings (non-strings dropped).
pub fn tween_ref_ids(l: &Obj) -> Vec<String> {
    tween_refs(l).iter().filter_map(|v| v.as_str().map(String::from)).collect()
}

// -- Pydantic coercion -------------------------------------------------------------------

/// Pydantic lax `float`: ints and floats (a numeric string too); bools refused.
pub fn coerce_float(name: &str, v: &Value) -> Result<f64, String> {
    match v {
        Value::Number(n) => n.as_f64().ok_or_else(|| format!("{name}: not a number")),
        Value::String(s) => s.trim().parse::<f64>().map_err(|_| format!("{name}: Input should be a valid number")),
        _ => Err(format!("{name}: Input should be a valid number")),
    }
}

/// Pydantic lax `bool`.
pub fn coerce_bool(name: &str, v: &Value) -> Result<bool, String> {
    match v {
        Value::Bool(b) => Ok(*b),
        Value::Number(n) if n.as_f64() == Some(0.0) => Ok(false),
        Value::Number(n) if n.as_f64() == Some(1.0) => Ok(true),
        Value::String(s) => match s.to_ascii_lowercase().as_str() {
            "0" | "off" | "f" | "false" | "n" | "no" => Ok(false),
            "1" | "on" | "t" | "true" | "y" | "yes" => Ok(true),
            _ => Err(format!("{name}: Input should be a valid boolean")),
        },
        _ => Err(format!("{name}: Input should be a valid boolean")),
    }
}

/// Pydantic lax `int`: ints, and floats with no fractional part.
pub fn coerce_int(name: &str, v: &Value) -> Result<i64, String> {
    match v {
        Value::Number(n) => {
            if let Some(i) = n.as_i64() {
                return Ok(i);
            }
            match n.as_f64() {
                Some(x) if x.fract() == 0.0 && x.is_finite() => Ok(x as i64),
                _ => Err(format!("{name}: Input should be a valid integer")),
            }
        }
        _ => Err(format!("{name}: Input should be a valid integer")),
    }
}

fn coerce_str(name: &str, v: &Value) -> Result<String, String> {
    v.as_str().map(String::from).ok_or_else(|| format!("{name}: Input should be a valid string"))
}

fn opt_str(name: &str, v: Option<&Value>) -> Result<Value, String> {
    match v {
        None | Some(Value::Null) => Ok(Value::Null),
        Some(x) => coerce_str(name, x).map(Value::String),
    }
}

fn float_field(name: &str, v: Option<&Value>, default: f64, lo: Option<f64>, hi: Option<f64>) -> Result<Value, String> {
    let x = match v {
        None => default,
        Some(x) => coerce_float(name, x)?,
    };
    if lo.is_some_and(|lo| !(x >= lo)) || hi.is_some_and(|hi| !(x <= hi)) {
        return Err(format!("{name}: out of range"));
    }
    Ok(json!(x))
}

fn bool_field(name: &str, v: Option<&Value>, default: bool) -> Result<Value, String> {
    Ok(json!(match v {
        None => default,
        Some(x) => coerce_bool(name, x)?,
    }))
}

fn affine_value(name: &str, v: Option<&Value>) -> Result<Value, String> {
    match v {
        None => Ok(Affine::IDENTITY.to_json()),
        Some(x) => Affine::from_json(x).map(|a| a.to_json()).map_err(|e| format!("{name}: {e}")),
    }
}

fn affine_dict(name: &str, v: Option<&Value>) -> Result<Value, String> {
    let mut out = Obj::new();
    match v {
        None => {}
        Some(Value::Object(m)) => {
            for (k, x) in m {
                out.insert(k.clone(), Affine::from_json(x).map_err(|e| format!("{name}.{k}: {e}"))?.to_json());
            }
        }
        Some(_) => return Err(format!("{name}: an object is required")),
    }
    Ok(Value::Object(out))
}

fn letters(name: &str, v: Option<&Value>) -> Result<Value, String> {
    let mut out = Vec::new();
    match v {
        None => {}
        Some(Value::Array(a)) => {
            for x in a {
                match x.as_str() {
                    Some(s @ ("A" | "B" | "C" | "D")) => out.push(json!(s)),
                    _ => return Err(format!("{name}: each must be one of 'A', 'B', 'C', 'D'")),
                }
            }
        }
        Some(_) => return Err(format!("{name}: a list is required")),
    }
    Ok(Value::Array(out))
}

fn dict_or_none(name: &str, v: Option<&Value>) -> Result<Value, String> {
    match v {
        None | Some(Value::Null) => Ok(Value::Null),
        Some(Value::Object(m)) => Ok(Value::Object(m.clone())),
        Some(_) => Err(format!("{name}: Input should be a valid dictionary")),
    }
}

/// `EffectStep.model_validate(v).model_dump()`.
pub fn complete_effect(v: &Value) -> Result<Value, String> {
    let m = v.as_object().ok_or("effects: each step must be an object")?;
    let mut out = Obj::new();
    out.insert("effect".into(), json!(coerce_str("effect", m.get("effect").ok_or("effect: Field required")?)?));
    out.insert("enabled".into(), bool_field("enabled", m.get("enabled"), true)?);
    out.insert(
        "params".into(),
        match m.get("params") {
            None => json!({}),
            Some(Value::Object(p)) => Value::Object(p.clone()),
            Some(_) => return Err("params: Input should be a valid dictionary".into()),
        },
    );
    Ok(Value::Object(out))
}

/// `LayerSource.model_validate(v).model_dump()`.
fn complete_source(v: &Value) -> Result<Value, String> {
    let m = v.as_object().ok_or("source: an object is required")?;
    let ty = coerce_str("source.type", m.get("type").ok_or("source.type: Field required")?)?;
    if !["generator", "svg", "baked", "tween"].contains(&ty.as_str()) {
        return Err("source.type: 'generator', 'svg', 'baked' or 'tween'".into());
    }
    let mut out = Obj::new();
    out.insert("type".into(), json!(ty));
    out.insert("generator".into(), opt_str("source.generator", m.get("generator"))?);
    out.insert("params".into(), dict_or_none("source.params", m.get("params"))?);
    out.insert("file".into(), opt_str("source.file", m.get("file"))?);
    out.insert(
        "svg_layer".into(),
        match m.get("svg_layer") {
            None | Some(Value::Null) => Value::Null,
            Some(x) => json!(coerce_int("source.svg_layer", x)?),
        },
    );
    out.insert("quantization_mm".into(), float_field("source.quantization_mm", m.get("quantization_mm"), 0.1, None, None)?);
    Ok(Value::Object(out))
}

const LAYER_FIELDS: [&str; 24] = [
    "id", "name", "group_id", "inherited_visible", "tween_input_transform", "tween_reference_transforms",
    "tween_reference_baselines", "animation_owner_id", "visible", "draw", "source", "transform", "effects",
    "effect_seed", "pen_id", "occluder", "receives_occlusion", "occlude_groups", "receives_groups", "region",
    "region_boundary", "occlusion_margin_mm", "frame_offset", "frame_follow",
];

/// `CanvasLayer(**v).model_dump()`: Python's defaults and coercions, the legacy
/// `occlusion_group` migration, fields in declaration order; fields this build does not know
/// are kept after them (DOCUMENT.md B1 `extra`). `new_id` supplies the id when `v` has none.
pub fn complete_layer(v: &Value, new_id: Option<&mut dyn FnMut() -> String>) -> Result<Obj, String> {
    let mut m = v.as_object().ok_or("layer: an object is required")?.clone();
    if let Some(legacy) = m.shift_remove("occlusion_group") {
        let truthy = !(legacy.is_null() || legacy == json!("") || legacy == json!(false) || legacy == json!(0));
        if truthy {
            m.entry("occlude_groups").or_insert_with(|| json!([legacy.clone()]));
            m.entry("receives_groups").or_insert_with(|| json!([legacy]));
        }
    }
    let mut out = Obj::new();
    let id = match m.get("id") {
        Some(x) => coerce_str("id", x)?,
        None => match new_id {
            Some(f) => f(),
            None => return Err("id: Field required".into()),
        },
    };
    out.insert("id".into(), json!(id));
    out.insert("name".into(), json!(match m.get("name") {
        None => "layer".to_string(),
        Some(x) => coerce_str("name", x)?,
    }));
    out.insert("group_id".into(), opt_str("group_id", m.get("group_id"))?);
    out.insert("inherited_visible".into(), bool_field("inherited_visible", m.get("inherited_visible"), true)?);
    out.insert("tween_input_transform".into(), affine_value("tween_input_transform", m.get("tween_input_transform"))?);
    out.insert("tween_reference_transforms".into(), affine_dict("tween_reference_transforms", m.get("tween_reference_transforms"))?);
    out.insert("tween_reference_baselines".into(), affine_dict("tween_reference_baselines", m.get("tween_reference_baselines"))?);
    out.insert("animation_owner_id".into(), opt_str("animation_owner_id", m.get("animation_owner_id"))?);
    out.insert("visible".into(), bool_field("visible", m.get("visible"), true)?);
    out.insert("draw".into(), bool_field("draw", m.get("draw"), true)?);
    out.insert("source".into(), complete_source(m.get("source").ok_or("source: Field required")?)?);
    out.insert("transform".into(), affine_value("transform", m.get("transform"))?);
    let effects = match m.get("effects") {
        None => Vec::new(),
        Some(Value::Array(a)) => a.iter().map(complete_effect).collect::<Result<_, _>>()?,
        Some(_) => return Err("effects: Input should be a valid list".into()),
    };
    out.insert("effects".into(), Value::Array(effects));
    out.insert(
        "effect_seed".into(),
        match m.get("effect_seed") {
            None | Some(Value::Null) => Value::Null,
            Some(x) => {
                let s = coerce_int("effect_seed", x)?;
                if !(0..=4294967295).contains(&s) {
                    return Err("effect_seed: out of range".into());
                }
                json!(s)
            }
        },
    );
    out.insert("pen_id".into(), opt_str("pen_id", m.get("pen_id"))?);
    out.insert("occluder".into(), bool_field("occluder", m.get("occluder"), false)?);
    out.insert("receives_occlusion".into(), bool_field("receives_occlusion", m.get("receives_occlusion"), true)?);
    out.insert("occlude_groups".into(), letters("occlude_groups", m.get("occlude_groups"))?);
    out.insert("receives_groups".into(), letters("receives_groups", m.get("receives_groups"))?);
    out.insert("region".into(), bool_field("region", m.get("region"), false)?);
    out.insert(
        "region_boundary".into(),
        match m.get("region_boundary") {
            None => json!("cut"),
            Some(Value::String(s)) if s == "cut" || s == "continuous" => json!(s),
            Some(_) => return Err("region_boundary: 'cut' or 'continuous'".into()),
        },
    );
    out.insert("occlusion_margin_mm".into(), float_field("occlusion_margin_mm", m.get("occlusion_margin_mm"), 0.0, Some(-20.0), Some(20.0))?);
    out.insert("frame_offset".into(), float_field("frame_offset", m.get("frame_offset"), 0.0, Some(-1.0), Some(1.0))?);
    out.insert("frame_follow".into(), bool_field("frame_follow", m.get("frame_follow"), false)?);
    for (k, x) in m {
        if !LAYER_FIELDS.contains(&k.as_str()) {
            out.insert(k, x);
        }
    }
    Ok(out)
}

/// `LayerGroup.model_validate(v).model_dump()`.
pub fn complete_group(v: &Value, new_id: Option<&mut dyn FnMut() -> String>) -> Result<Obj, String> {
    let m = v.as_object().ok_or("group: an object is required")?;
    let mut out = Obj::new();
    out.insert("inherited_visible".into(), bool_field("inherited_visible", m.get("inherited_visible"), true)?);
    let id = match m.get("id") {
        Some(x) => coerce_str("id", x)?,
        None => match new_id {
            Some(f) => f(),
            None => return Err("id: Field required".into()),
        },
    };
    out.insert("id".into(), json!(id));
    out.insert("name".into(), json!(match m.get("name") {
        None => "Group".to_string(),
        Some(x) => coerce_str("name", x)?,
    }));
    out.insert("parent_id".into(), opt_str("parent_id", m.get("parent_id"))?);
    out.insert("visible".into(), bool_field("visible", m.get("visible"), true)?);
    out.insert("transform".into(), affine_value("transform", m.get("transform"))?);
    for (k, x) in m {
        if !["inherited_visible", "id", "name", "parent_id", "visible", "transform"].contains(&k.as_str()) {
            out.insert(k.clone(), x.clone());
        }
    }
    Ok(out)
}

pub fn complete_guide(v: Option<&Value>) -> Result<Value, String> {
    let empty = Obj::new();
    let m = v.and_then(Value::as_object).unwrap_or(&empty);
    Ok(json!({
        "x": float_field("guide.x", m.get("x"), 0.0, None, None)?,
        "y": float_field("guide.y", m.get("y"), 0.0, None, None)?,
        "width": float_field("guide.width", m.get("width"), 297.0, None, None)?,
        "height": float_field("guide.height", m.get("height"), 210.0, None, None)?,
    }))
}

/// `Pen.model_validate(v).model_dump()`.
pub fn complete_pen(v: &Value) -> Result<Value, String> {
    let empty = Obj::new();
    let m = v.as_object().unwrap_or(&empty);
    let opt = |k: &str| -> Result<Value, String> {
        match m.get(k) {
            None | Some(Value::Null) => Ok(Value::Null),
            Some(x) => float_field(k, Some(x), 0.0, Some(0.0), Some(100.0)),
        }
    };
    let mut out = Obj::new();
    out.insert("id".into(), json!(m.get("id").and_then(Value::as_str).unwrap_or("")));
    out.insert("name".into(), json!(m.get("name").and_then(Value::as_str).unwrap_or("unnamed pen")));
    out.insert("color".into(), json!(m.get("color").and_then(Value::as_str).unwrap_or("#26241f")));
    out.insert("barrel_diameter_mm".into(), float_field("barrel_diameter_mm", m.get("barrel_diameter_mm"), 10.0, Some(1.0), Some(30.0))?);
    out.insert("line_diameter_mm".into(), float_field("line_diameter_mm", m.get("line_diameter_mm"), 0.4, Some(0.03), Some(10.0))?);
    out.insert("opacity".into(), float_field("opacity", m.get("opacity"), 1.0, Some(0.05), Some(1.0))?);
    out.insert("pen_pos_down".into(), opt("pen_pos_down")?);
    out.insert("pen_pos_up".into(), opt("pen_pos_up")?);
    Ok(Value::Object(out))
}

pub fn complete_plot_options(v: Option<&Value>) -> Result<Value, String> {
    let empty = Obj::new();
    let m = v.and_then(Value::as_object).unwrap_or(&empty);
    let crop = match m.get("crop") {
        None => "off".to_string(),
        Some(Value::String(s)) if ["off", "guide", "bed", "custom"].contains(&s.as_str()) => s.clone(),
        Some(_) => return Err("plot_options.crop: 'off', 'guide', 'bed' or 'custom'".into()),
    };
    Ok(json!({
        "sort": bool_field("sort", m.get("sort"), true)?,
        "merge": bool_field("merge", m.get("merge"), true)?,
        "merge_tolerance_mm": float_field("merge_tolerance_mm", m.get("merge_tolerance_mm"), 0.05, Some(0.0), Some(10.0))?,
        "simplify": bool_field("simplify", m.get("simplify"), false)?,
        "simplify_tolerance_mm": float_field("simplify_tolerance_mm", m.get("simplify_tolerance_mm"), 0.05, Some(0.001), Some(2.0))?,
        "reloop": bool_field("reloop", m.get("reloop"), false)?,
        "crop": crop,
        "crop_margin_mm": float_field("crop_margin_mm", m.get("crop_margin_mm"), 0.0, Some(0.0), Some(100.0))?,
        "crop_x": float_field("crop_x", m.get("crop_x"), 1.5, Some(0.0), Some(300.0))?,
        "crop_y": float_field("crop_y", m.get("crop_y"), 4.0, Some(0.0), Some(218.0))?,
        "crop_w": float_field("crop_w", m.get("crop_w"), 297.0, Some(1.0), Some(300.0))?,
        "crop_h": float_field("crop_h", m.get("crop_h"), 210.0, Some(1.0), Some(218.0))?,
    }))
}

/// `tween.TweenParams(**p).model_dump()` (with `_sync_chain_endpoints`).
pub fn complete_tween_params(p: &Obj) -> Result<Value, String> {
    let a = coerce_str("a", p.get("a").ok_or("a: Field required")?)?;
    let b = coerce_str("b", p.get("b").ok_or("b: Field required")?)?;
    let keys: Vec<String> = match p.get("keys") {
        None => Vec::new(),
        Some(Value::Array(k)) => k.iter().map(|x| coerce_str("keys", x)).collect::<Result<_, _>>()?,
        Some(_) => return Err("keys: Input should be a valid list".into()),
    };
    if keys.len() > 24 {
        return Err("keys: at most 24".into());
    }
    let (a, b) = if keys.is_empty() {
        (a, b)
    } else {
        if keys.len() < 2 {
            return Err("a keyframe chain needs at least 2 keys".into());
        }
        let mut seen = std::collections::HashSet::new();
        if !keys.iter().all(|k| seen.insert(k)) {
            return Err("a keyframe chain cannot repeat a layer".into());
        }
        (keys[0].clone(), keys[keys.len() - 1].clone())
    };
    let curve = match p.get("time_curve") {
        None => "linear".to_string(),
        Some(Value::String(s)) if ["linear", "cosine", "cosine_pingpong"].contains(&s.as_str()) => s.clone(),
        Some(_) => return Err("time_curve: 'linear', 'cosine' or 'cosine_pingpong'".into()),
    };
    let sweep = match p.get("sweep") {
        None => 1,
        Some(x) => coerce_int("sweep", x)?,
    };
    if !(1..=60).contains(&sweep) {
        return Err("sweep: out of range".into());
    }
    Ok(json!({
        "a": a, "b": b, "keys": keys,
        "t": float_field("t", p.get("t"), 0.5, Some(0.0), Some(1.0))?,
        "sweep": sweep,
        "follow_master": bool_field("follow_master", p.get("follow_master"), false)?,
        "time_curve": curve,
        "window_from": float_field("window_from", p.get("window_from"), 0.0, Some(0.0), Some(1.0))?,
        "window_to": float_field("window_to", p.get("window_to"), 1.0, Some(0.0), Some(1.0))?,
    }))
}
