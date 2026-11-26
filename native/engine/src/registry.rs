//! Run a module by its Python id with a JSON params object.
//!
//! A module implements [`EffectModule`] or [`SourceModule`] with a typed
//! params struct; [`effects`] / [`sources`] list them type-erased. `prepare`
//! parses and validates the params once (Pydantic's job in Python) and returns
//! a runner, so a benchmark can time the module body alone, as the Python
//! harness times `apply` / `generate` alone.

use serde_json::Value;

use crate::context::EffectContext;
use crate::geom::{Path, PathDocument};
use crate::params::{FieldSpec, FromParams};

/// `registry.EffectModule`: `(paths, params, ctx) -> paths`, pure.
pub trait EffectModule: Sync {
    type P: FromParams + Send + Sync + 'static;
    const ID: &'static str;
    fn apply(paths: &[Path], p: &Self::P, ctx: &EffectContext) -> Vec<Path>;
    /// Override when the Python module can raise for some inputs.
    fn try_apply(paths: &[Path], p: &Self::P, ctx: &EffectContext) -> Result<Vec<Path>, String> {
        Ok(Self::apply(paths, p, ctx))
    }
}

/// `registry.SourceModule`: `params -> PathDocument`, pure.
pub trait SourceModule: Sync {
    type P: FromParams + Send + Sync + 'static;
    const ID: &'static str;
    fn generate(p: &Self::P) -> PathDocument;
    /// Override when the Python module can raise for some params.
    fn try_generate(p: &Self::P) -> Result<PathDocument, String> {
        Ok(Self::generate(p))
    }
}

pub type EffectRunner = Box<dyn Fn(&[Path], &EffectContext) -> Result<Vec<Path>, String> + Send + Sync>;
pub type SourceRunner = Box<dyn Fn() -> Result<PathDocument, String> + Send + Sync>;

/// Python validates every `Path(points=...)` it builds (`min_length=1`), so
/// a module emitting an empty path raises there; the port fails the same way.
fn check_paths<'a>(paths: impl IntoIterator<Item = &'a Path>) -> Result<(), String> {
    for p in paths {
        if p.points.is_empty() {
            return Err("Path: points must have at least 1 item".into());
        }
    }
    Ok(())
}

pub struct DynEffect {
    pub id: &'static str,
    pub fields: fn() -> Vec<FieldSpec>,
    pub prepare: fn(&Value) -> Result<EffectRunner, String>,
}

pub struct DynSource {
    pub id: &'static str,
    pub fields: fn() -> Vec<FieldSpec>,
    pub prepare: fn(&Value) -> Result<SourceRunner, String>,
}

pub fn erase_effect<M: EffectModule + 'static>() -> DynEffect {
    DynEffect {
        id: M::ID,
        fields: M::P::fields,
        prepare: |v| {
            let p = M::P::from_json(v)?;
            Ok(Box::new(move |paths: &[Path], ctx: &EffectContext| {
                let out = M::try_apply(paths, &p, ctx)?;
                check_paths(&out)?;
                Ok(out)
            }))
        },
    }
}

pub fn erase_source<M: SourceModule + 'static>() -> DynSource {
    DynSource {
        id: M::ID,
        fields: M::P::fields,
        prepare: |v| {
            let p = M::P::from_json(v)?;
            Ok(Box::new(move || {
                let doc = M::try_generate(&p)?;
                check_paths(doc.layers.iter().flat_map(|l| l.paths.iter()))?;
                Ok(doc)
            }))
        },
    }
}

pub fn effects() -> Vec<DynEffect> {
    crate::modules::effects()
}

pub fn sources() -> Vec<DynSource> {
    crate::modules::sources()
}

pub fn get_effect(id: &str) -> Option<DynEffect> {
    effects().into_iter().find(|m| m.id == id)
}

pub fn get_source(id: &str) -> Option<DynSource> {
    sources().into_iter().find(|m| m.id == id)
}

/// One-shot convenience: run effect `id` with JSON params.
pub fn run_effect(id: &str, params: &Value, paths: &[Path], ctx: &EffectContext) -> Result<Vec<Path>, String> {
    let m = get_effect(id).ok_or_else(|| format!("unknown effect module: {id:?}"))?;
    (m.prepare)(params)?(paths, ctx)
}

/// One-shot convenience: run source `id` with JSON params.
pub fn run_source(id: &str, params: &Value) -> Result<PathDocument, String> {
    let m = get_source(id).ok_or_else(|| format!("unknown source module: {id:?}"))?;
    (m.prepare)(params)?()
}

/// `SourceModule.uses_bed`: the source's output depends on the project's bed (the hand-drawn
/// ones clamp to it and report it as their size). Such a source has `bed_width`/`bed_height`.
pub fn uses_bed(id: &str) -> bool {
    get_source(id).is_some_and(|m| (m.fields)().iter().any(|f| f.name == "bed_width"))
}

/// `registry.with_bed`: `params` with the project's `bed` written into a bed-using source's
/// `bed_width`/`bed_height` (a copy). Identity for every other source and for `None`.
pub fn with_bed(id: &str, params: &Value, bed: Option<(f64, f64)>) -> Value {
    match (bed, params.as_object()) {
        (Some((w, h)), Some(m)) if uses_bed(id) => {
            let mut m = m.clone();
            m.insert("bed_width".into(), Value::from(w));
            m.insert("bed_height".into(), Value::from(h));
            Value::Object(m)
        }
        _ => params.clone(),
    }
}

/// `gencache.generate_cached(src, params, bed=bed)`: [`run_source`] on the project's bed.
pub fn run_source_on(id: &str, params: &Value, bed: Option<(f64, f64)>) -> Result<PathDocument, String> {
    if bed.is_none() {
        return run_source(id, params);
    }
    run_source(id, &with_bed(id, params, bed))
}

/// A time-axis source's step report beside its drawing (the door's
/// `extra.process`: `turn`, `telemetry`, `trace`); `None` when the engine has
/// none for `id`.
pub fn process_report(id: &str, params: &Value) -> Option<Result<Value, String>> {
    crate::modules::process_report(id, params)
}

/// Sources that declare `time_axis` (registry `effective_time_axis`); every
/// other source with a `frame` field falls back to it. Of the ported sources
/// `grammar` declares one, and `homeostat` and `venation` (each a `ProcessModule`, `time_axis = "steps"`).
const DECLARED_TIME_AXES: &[(&str, &str)] = &[("grammar", "iterations"), ("homeostat", "steps"), ("venation", "steps")];

/// `registry.effective_time_axis(src)` for a ported source.
pub fn effective_time_axis(source_id: &str) -> Option<&'static str> {
    let m = get_source(source_id)?;
    let fields = (m.fields)();
    if let Some((_, axis)) = DECLARED_TIME_AXES.iter().find(|(id, _)| *id == source_id) {
        if fields.iter().any(|f| f.name == *axis) {
            return Some(axis);
        }
    }
    fields.iter().any(|f| f.name == "frame").then_some("frame")
}

/// `registry.fold_time_axis(src, params, shift)`: `params` with `shift`
/// (normalised 0..1 across the axis's own `ge`/`le`) folded into the time
/// axis; unchanged without a shift, an axis or both bounds. Err = the
/// source is not ported.
pub fn fold_time_axis(source_id: &str, params: &Value, shift: f64) -> Result<Value, String> {
    let mut out = match params {
        Value::Object(m) => m.clone(),
        _ => serde_json::Map::new(),
    };
    if shift == 0.0 {
        return Ok(Value::Object(out));
    }
    let m = get_source(source_id).ok_or_else(|| format!("no source {source_id:?}"))?;
    let Some(axis) = effective_time_axis(source_id) else { return Ok(Value::Object(out)) };
    let fields = (m.fields)();
    let f = fields.iter().find(|f| f.name == axis).expect("axis field");
    let (Some(lo), Some(hi)) = (f.bounds.ge, f.bounds.le) else { return Ok(Value::Object(out)) };
    let span = hi - lo;
    let current = out.get(axis).cloned().unwrap_or_else(|| f.default.clone());
    let cur = crate::params::coerce_float(axis, &current)?;
    let norm = if span != 0.0 { (cur - lo) / span } else { 0.0 };
    let mut value = lo + crate::pyfloat::min(1.0, crate::pyfloat::max(0.0, norm + shift)) * span;
    value = crate::pyfloat::min(hi, crate::pyfloat::max(lo, value));
    let v = if f.ty == "int" {
        let r = crate::pyfloat::round(value);
        Value::from(hi.floor().min(lo.ceil().max(r as f64)) as i64)
    } else {
        Value::from(value)
    };
    out.insert(axis.to_string(), v);
    Ok(Value::Object(out))
}
