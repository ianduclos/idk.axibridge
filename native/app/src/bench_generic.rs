//! The generic bench: any generator, from its JSON Schema. Its controls are the inspector's form for that module
//! (`form::Form`), less the time axis; a seed, when the schema has an integer `seed`; locks on every number;
//! Surprise; and, for a generator that declares a time axis (Homeostat, Venation, every `frame` generator), a
//! transport under the drawing: Play, step back and on, a scrub over the axis, and the step's own report (Python's
//! process telemetry) in the column. Keep keeps the drawing shown, at the step shown.
//!
//! The drawing goes through `bench_engine::generate`, which picks the Rust engine for a ported generator and the
//! Python door for the rest. Behaviour reference: the web's generic bench (`static/js/process.js`,
//! `openGenericBench`), not its layout.

use crate::form::{Ctx, Form};
use crate::server::{Catalog, Modules};
use axibridge_document::catalog::SourceInfo;
use craft::ui::patterns::form_dialogs::{Param, ParamKind};
use craft::ui::runtime::env::Label;
use serde_json::{Map, Value, json};
use std::collections::HashMap;

/// The drawn sources: their layers are drawn by hand on the canvas, and a bench has nothing to try.
pub const DRAWN: [&str; 4] = ["pen", "drawing", "shape", "brush"];

/// Fields a Surprise leaves alone until unlocked: the frame of the drawing, not its character.
const FRAME_FIELDS: [&str; 6] = ["width", "height", "x", "y", "margin", "frame"];

/// A time axis: its key, bounds and whether it steps by whole numbers.
#[derive(Clone, Debug)]
pub struct Axis {
    pub key: String,
    pub lo: f64,
    pub hi: f64,
    pub integer: bool,
}

impl Axis {
    /// One step of the transport: 1 for a whole-number axis, else a two-hundredth of its span (`process.js`).
    pub fn step(&self) -> f64 {
        if self.integer { 1.0 } else { (self.hi - self.lo) / 200.0 }
    }
}

pub struct Generic {
    pub module: String,
    pub label: String,
    schema: Value,
    defaults: Map<String, Value>,
    pub axis: Option<Axis>,
    /// The rows, and the params they were built over (an edit is the rows' changes laid over these).
    form: Option<Form>,
    base: Map<String, Value>,
    open: HashMap<String, bool>,
    /// Playing the time axis: the next step is asked for once the last one has landed.
    pub playing: bool,
    /// The rows say nothing of the params they do not show (an instrument of its own shows them).
    pub quiet: bool,
    /// The numeric fields with bounds, in schema order: (key, label, lo, hi, integer).
    numbers: Vec<(String, String, f64, f64, bool)>,
    /// The metric the step's trace charts (`bench_trace.rs`).
    pub trace_metric: String,
}

/// Homeostat's own control hierarchy (the web's `homeostat_bench.js`): its fields in four groups, Viability open.
const HOMEOSTAT_GROUPS: [(&str, &[&str]); 4] = [
    ("Viability", &["measure", "target", "tolerance", "patience"]),
    ("Hand and coupling", &["variety", "escalation", "pens", "unit"]),
    ("Frame and seed", &["width", "height", "seed"]),
    ("Fine tuning", &["step_len", "memory", "lift_on_reroll"]),
];

/// Linedraw's groups (the web's Linedraw v3 bench groups its controls as Image, Drawing and Shading and direction; the
/// sketch generator's own follow the same order): open unless the third member says folded.
const LINEDRAW_GROUPS: [(&str, &[&str], bool); 3] = [
    ("Image", &["image", "channel", "black_generation", "rotate", "width", "show_map"], true),
    ("Drawing", &["contours", "contour_detail", "hatching", "hatch_scale", "noise_scale", "resolution"], true),
    ("Tone", &["invert", "brightness", "contrast", "gamma", "black_point", "white_point"], false),
];
const LINEDRAW_V3_GROUPS: [(&str, &[&str], bool); 3] = [
    ("Image", &["image", "rotate", "width", "show_map"], true),
    ("Drawing", &["style", "contour_budget", "face_budget", "detail_budget", "hatch_spacing", "fill_spacing", "clearance", "smoothing_mm"], true),
    ("Shading and direction", &["shadow_proxy", "shadow_strength", "shading_mode", "form_flow", "form_density", "core_strength", "hair_flow"], false),
];

const LINEDRAW_V3_WORDS: [(&str, &[&str]); 4] = [
    ("style", &["Contours", "Light form", "Shadow shapes", "Face + form", "Light form support", "Regional face + form"]),
    ("shadow_proxy", &["Local darkness", "Material"]),
    ("shading_mode", &["Original", "Tonal"]),
    ("form_flow", &["Original", "Coherent"]),
];

/// The schema with each field in its bench group (J7 B): a module lists its groups in order at the schema's top as
/// `bench_groups` (`[{"name", "open"?}]`, open unless it says otherwise) and names each field's with `bench_group`;
/// the properties are put in the groups' order (fields in no group first), so the rows follow it. Homeostat's are the
/// web's `homeostatFormSchema`. A bench group stands in for the inspector's `group`, which the bench does not show.
fn grouped(module: &str, mut schema: Value) -> Value {
    let order: Vec<(String, bool)> = schema
        .get("bench_groups")
        .and_then(Value::as_array)
        .into_iter()
        .flatten()
        .filter_map(|g| Some((g.get("name")?.as_str()?.to_owned(), g.get("open").and_then(Value::as_bool).unwrap_or(true))))
        .collect();
    if !order.is_empty()
        && let Some(props) = schema.get_mut("properties").and_then(Value::as_object_mut)
    {
        let rank = |spec: &Value| spec.get("bench_group").and_then(Value::as_str).and_then(|g| order.iter().position(|(n, _)| n == g));
        let mut fields: Vec<(String, Value)> = std::mem::take(props).into_iter().collect();
        // A stable sort: the fields keep the module's order inside a group.
        fields.sort_by_key(|(_, spec)| rank(spec).map_or(0, |r| r + 1));
        for (key, mut spec) in fields {
            if let Some(o) = spec.as_object_mut() {
                o.remove("group");
                o.remove("groupOpen");
                if let Some(r) = rank(&Value::Object(o.clone())) {
                    o.insert("group".into(), json!(order[r].0));
                    o.insert("groupOpen".into(), json!(order[r].1));
                }
            }
            props.insert(key, spec);
        }
    }
    let own: &[(&str, &[&str], bool)] = match module {
        "linedraw" => &LINEDRAW_GROUPS,
        "linedraw_v3" => &LINEDRAW_V3_GROUPS,
        _ => &[],
    };
    if !own.is_empty()
        && let Some(props) = schema.get_mut("properties").and_then(Value::as_object_mut)
    {
        // The fields in the groups' order (a stable sort), each group's members in the order listed.
        let rank = |k: &str| own.iter().enumerate().find_map(|(g, (_, keys, _))| keys.iter().position(|x| *x == k).map(|i| (g + 1, i)));
        let mut fields: Vec<(String, Value)> = std::mem::take(props).into_iter().collect();
        fields.sort_by_key(|(k, _)| rank(k).unwrap_or((0, 0)));
        for (key, mut spec) in fields {
            if let (Some(o), Some((g, _))) = (spec.as_object_mut(), rank(&key)) {
                o.insert("group".into(), json!(own[g - 1].0));
                o.insert("groupOpen".into(), json!(own[g - 1].2));
            }
            // The web bench's words for Linedraw v3's choices (`linedraw_bench.js`), in each enum's order.
            if module == "linedraw_v3"
                && let Some((_, words)) = LINEDRAW_V3_WORDS.iter().find(|(k, _)| *k == key)
                && let Some(o) = spec.as_object_mut()
            {
                o.insert("enumLabels".into(), json!(words));
            }
            props.insert(key, spec);
        }
        return schema;
    }
    if module != "homeostat" {
        return schema;
    }
    if let Some(props) = schema.get_mut("properties").and_then(Value::as_object_mut) {
        for (group, keys) in HOMEOSTAT_GROUPS {
            for k in keys {
                if let Some(spec) = props.get_mut(*k).and_then(Value::as_object_mut) {
                    spec.insert("group".into(), json!(group));
                    spec.insert("groupOpen".into(), json!(group == "Viability"));
                }
            }
        }
    }
    schema
}

impl Generic {
    /// The generic bench of `module`, on `params` (a kept layer's) or the module's defaults.
    pub fn new(module: &str, modules: &Modules, params: Option<&Value>) -> (Generic, Value) {
        let found = modules.sources.get(module);
        let info = SourceInfo::get(module);
        let schema = found.map(|m| m.schema.clone()).or_else(|| info.as_ref().and_then(|i| i.entry.get("schema").cloned())).unwrap_or(json!({}));
        let defaults = found
            .map(|m| m.defaults.clone())
            .or_else(|| info.as_ref().and_then(|i| i.entry.get("defaults").and_then(Value::as_object).cloned()))
            .unwrap_or_default();
        let label = found.map(|m| m.label.clone()).or_else(|| info.as_ref().map(|i| i.label().to_owned())).unwrap_or_else(|| module.to_owned());
        let props = schema.get("properties").and_then(Value::as_object).cloned().unwrap_or_default();
        let axis = info.as_ref().and_then(|i| i.time_axis()).and_then(|key| {
            let spec = props.get(key)?;
            let bound = |a: &str, b: &str| spec.get(a).or_else(|| spec.get(b)).and_then(Value::as_f64);
            let (lo, hi) = (bound("minimum", "exclusiveMinimum")?, bound("maximum", "exclusiveMaximum")?);
            (hi > lo).then(|| Axis { key: key.to_owned(), lo, hi, integer: spec.get("type").and_then(Value::as_str) == Some("integer") })
        });
        let mut numbers = Vec::new();
        for (key, spec) in &props {
            if axis.as_ref().is_some_and(|a| a.key == *key) || spec.get("enum").is_some() {
                continue;
            }
            let ty = spec.get("type").and_then(Value::as_str);
            if !matches!(ty, Some("integer" | "number")) {
                continue;
            }
            let bound = |a: &str, b: &str| spec.get(a).or_else(|| spec.get(b)).and_then(Value::as_f64);
            if let (Some(lo), Some(hi)) = (bound("minimum", "exclusiveMinimum"), bound("maximum", "exclusiveMaximum")) {
                let title = spec.get("title").and_then(Value::as_str).unwrap_or(key).to_owned();
                numbers.push((key.clone(), title, lo, hi, ty == Some("integer")));
            }
        }
        let mut values = defaults.clone();
        if let Some(p) = params.and_then(Value::as_object) {
            for (k, v) in p {
                values.insert(k.clone(), v.clone());
            }
        }
        // A new bench starts on a fresh seed, as a new layer does.
        let schema = grouped(module, schema);
        let g = Generic { module: module.to_owned(), label, schema, defaults, axis, form: None, base: Map::new(), open: HashMap::new(), playing: false, quiet: false, numbers, trace_metric: String::new() };
        (g, Value::Object(values))
    }

    /// The rows over `recipe` (the full params): the time axis is the transport's and the seed the shell's seed row, so
    /// neither is a row here. Each bounded number has a lock, on as `locked(key)` says (`None`: as it starts, the
    /// frame of the drawing locked).
    pub fn rebuild(&mut self, recipe: &Value, catalog: &Catalog, locked: &dyn Fn(&str) -> Option<bool>) {
        let mut schema = self.schema.clone();
        let seeded = self.has_seed();
        if let Some(props) = schema.get_mut("properties").and_then(Value::as_object_mut) {
            if let Some(axis) = &self.axis {
                props.shift_remove(&axis.key);
            }
            if seeded {
                props.shift_remove("seed");
            }
        }
        self.base = recipe.as_object().cloned().unwrap_or_default();
        let mut form = Form::build(format!("Bench {}", self.module), &schema, &self.base, &Ctx { portrait: false, catalog });
        let numbers: Vec<String> = self.numbers.iter().map(|(k, ..)| k.clone()).collect();
        form.lock_rows(&|key| numbers.iter().any(|k| k == key).then(|| locked(key).unwrap_or(FRAME_FIELDS.contains(&key))));
        self.form = Some(form);
    }

    /// The locks of the rows (`lock:{key}`, on or off) as they stand now.
    pub fn locks(&self) -> Vec<(String, bool)> {
        self.form.as_ref().map(Form::locks).unwrap_or_default()
    }

    /// The rows: whether one changed this pass.
    pub fn show_rows(&mut self, ui: &mut egui::Ui, seed: &mut u64) -> bool {
        let Some(form) = self.form.as_mut() else { return false };
        let out = form.show(ui, &mut self.open, "bench-group:", seed);
        if let Some(note) = form.not_shown().filter(|_| !self.quiet) {
            craft::ui::contract::Show::show(craft::ui::display::Text::new(note).shade(craft::ui::display::Shade::Faint), ui);
        }
        out.changed
    }

    /// The recipe the rows show: their changes laid over the current recipe (what another instrument or the transport
    /// changed since the rows were built stays).
    pub fn read(&self, recipe: &Value) -> Value {
        let mut p = recipe.as_object().cloned().unwrap_or_else(|| self.base.clone());
        if let Some(form) = &self.form {
            for (k, v) in form.bench_edits() {
                if self.axis.as_ref().is_none_or(|a| a.key != k) {
                    p.insert(k, v);
                }
            }
        }
        Value::Object(p)
    }

    /// The lock rows: the seed and every bounded number.
    pub fn lock_rows(&self) -> Vec<(String, Param, bool)> {
        let mut out = Vec::new();
        if self.has_seed() {
            out.push(("lock:seed".to_owned(), Param::new("lock:seed", Label::from("Seed"), ParamKind::bool(false)), false));
        }
        for (key, title, ..) in &self.numbers {
            if key == "seed" {
                continue;
            }
            let k = format!("lock:{key}");
            out.push((k.clone(), Param::new(k, Label::from(title.clone()), ParamKind::bool(false)), FRAME_FIELDS.contains(&key.as_str())));
        }
        out
    }

    pub fn has_seed(&self) -> bool {
        self.schema.get("properties").and_then(|p| p.get("seed")).and_then(|s| s.get("type")).and_then(Value::as_str) == Some("integer")
    }

    fn seed_top(&self) -> i64 {
        self.schema.get("properties").and_then(|p| p.get("seed")).and_then(|s| s.get("maximum")).and_then(Value::as_i64).unwrap_or(99_999)
    }

    pub fn seed_of(recipe: &Value) -> Option<i64> {
        recipe.get("seed").and_then(Value::as_i64)
    }

    pub fn step_seed(&self, recipe: &Value, by: i64) -> Value {
        let mut r = recipe.clone();
        let s = Self::seed_of(recipe).unwrap_or(0);
        r["seed"] = json!((s + by).clamp(0, self.seed_top()));
        r
    }

    /// Surprise: a new seed, and every unlocked bounded number moved by up to a quarter of its range from where it
    /// is (a walk, not a jump to anywhere: a schema's bounds are its safe limits, not its good ranges). Choices,
    /// switches, text and images stay as they are.
    pub fn surprise(&self, recipe: &Value, locked: &dyn Fn(&str) -> bool, roll: &mut dyn FnMut() -> f64) -> Value {
        let mut r = recipe.clone();
        if self.has_seed() && !locked("seed") {
            r["seed"] = json!((roll() * (self.seed_top() as f64 + 1.0)).floor() as i64);
        }
        for (key, _, lo, hi, integer) in &self.numbers {
            if key == "seed" || locked(key) {
                continue;
            }
            let cur = r.get(key).and_then(Value::as_f64).or_else(|| self.defaults.get(key).and_then(Value::as_f64)).unwrap_or(*lo);
            let span = hi - lo;
            let v = (cur + (roll() * 2.0 - 1.0) * 0.25 * span).clamp(*lo, *hi);
            r[key.as_str()] = if *integer {
                json!(v.round() as i64)
            } else {
                let places = if span < 2.0 { 1000.0 } else { 100.0 };
                json!((v * places).round() / places)
            };
        }
        r
    }

    /// Where the transport stands.
    pub fn axis_value(&self, recipe: &Value) -> Option<f64> {
        let a = self.axis.as_ref()?;
        Some(recipe.get(&a.key).and_then(Value::as_f64).unwrap_or(a.lo).clamp(a.lo, a.hi))
    }

    /// The recipe with the axis at `v` (clamped; whole numbers stay whole).
    pub fn with_axis(&self, recipe: &Value, v: f64) -> Value {
        let Some(a) = &self.axis else { return recipe.clone() };
        let mut r = recipe.clone();
        let v = v.clamp(a.lo, a.hi);
        r[a.key.as_str()] = if a.integer { json!(v.round() as i64) } else { json!(v) };
        r
    }

    /// The step's report (Python's process telemetry), as lines for the column.
    pub fn process_lines(process: &Value) -> Vec<String> {
        let mut out = Vec::new();
        if let Some(t) = process.get("turn").and_then(Value::as_i64) {
            out.push(format!("step {t}"));
        }
        for (k, v) in process.get("telemetry").and_then(Value::as_object).into_iter().flatten() {
            if let Some(x) = v.as_f64() {
                out.push(format!("{}: {}", k.replace('_', " "), crate::layer_form::short(x, 3)));
            }
        }
        for (k, v) in process.as_object().into_iter().flatten() {
            if matches!(k.as_str(), "turn" | "telemetry") {
                continue;
            }
            let shown = match v {
                Value::String(s) => s.clone(),
                Value::Number(n) => n.to_string(),
                Value::Bool(b) => b.to_string(),
                _ => continue,
            };
            out.push(format!("{}: {shown}", k.replace('_', " ")));
        }
        out
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn modules() -> Modules {
        let mut m = Modules::default();
        for entry in &axibridge_document::catalog::catalog().sources {
            let id = entry["id"].as_str().unwrap().to_owned();
            let module: crate::server::Module = serde_json::from_value(entry.clone()).unwrap();
            m.source_order.push(id.clone());
            m.sources.insert(id, module);
        }
        m
    }

    #[test]
    fn a_time_axis_comes_from_the_catalog() {
        let (g, recipe) = Generic::new("homeostat", &modules(), None);
        let a = g.axis.clone().expect("homeostat has steps");
        assert_eq!(a.key, "steps");
        assert!(a.integer && a.step() == 1.0);
        assert_eq!(g.axis_value(&recipe), Some(300.0));
        let r = g.with_axis(&recipe, 12.4);
        assert_eq!(r["steps"], json!(12));
        let (p, _) = Generic::new("polygon", &modules(), None);
        assert!(p.axis.is_none());
    }

    #[test]
    fn bench_groups_follow_the_module() {
        // Flow field names its bench groups in order (Field, Lines, Frame folded); the rows follow that order.
        let schema = SourceInfo::get("flowfield").expect("flowfield").entry["schema"].clone();
        let s = grouped("flowfield", schema);
        let props = s["properties"].as_object().unwrap();
        let keys: Vec<&str> = props.keys().map(String::as_str).collect();
        assert_eq!(keys, ["seed", "wavelength", "detail", "swirl", "separation", "step", "max_length", "width", "height", "margin"]);
        assert_eq!(props["width"]["group"], json!("Frame"));
        assert_eq!(props["width"]["groupOpen"], json!(false));
        assert_eq!(props["swirl"]["groupOpen"], json!(true));
        // Taking the seed out (the shell's seed row) keeps the order.
        let mut s = s;
        s["properties"].as_object_mut().unwrap().shift_remove("seed");
        assert_eq!(s["properties"].as_object().unwrap().keys().next().map(String::as_str), Some("wavelength"));
    }

    #[test]
    fn surprise_leaves_locks_and_frame_alone() {
        let (g, recipe) = Generic::new("venation", &modules(), None);
        let mut n = 0.37;
        let mut roll = || {
            n = (n * 7.13_f64).fract();
            n
        };
        let locks: Vec<String> = g.lock_rows().into_iter().filter(|(_, _, on)| *on).map(|(k, ..)| k).collect();
        assert!(locks.contains(&"lock:width".to_owned()));
        let locked = |k: &str| k == "attractors" || locks.contains(&format!("lock:{k}"));
        let r = g.surprise(&recipe, &locked, &mut roll);
        assert_eq!(r["attractors"], recipe["attractors"]);
        assert_eq!(r["width"], recipe["width"]);
        assert_eq!(r["steps"], recipe["steps"]);
        assert_ne!(r["seed"], recipe["seed"]);
    }
}
