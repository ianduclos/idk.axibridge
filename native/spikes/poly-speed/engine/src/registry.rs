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
