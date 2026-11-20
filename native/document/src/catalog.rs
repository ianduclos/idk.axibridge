//! The module catalog: every Python module's form (JSON Schema, defaults, label, ...) and the
//! facts the document's operations read from its class, generated from the Python registry
//! by `tools/catalog.py` into `data/modules.json` and compiled in, so the inspector renders and
//! layers are added without Python (DOCUMENT.md J step 5). `tools/catalog.py --check` fails
//! when the file is stale.

use std::sync::OnceLock;

use serde_json::Value;

pub struct Catalog {
    pub sources: Vec<Value>,
    pub effects: Vec<Value>,
}

static TEXT: &str = include_str!("../data/modules.json");

pub fn catalog() -> &'static Catalog {
    static CATALOG: OnceLock<Catalog> = OnceLock::new();
    CATALOG.get_or_init(|| {
        let v: Value = serde_json::from_str(TEXT).expect("data/modules.json is valid JSON");
        let list = |k: &str| v.get(k).and_then(Value::as_array).cloned().unwrap_or_default();
        Catalog { sources: list("sources"), effects: list("effects") }
    })
}

impl Catalog {
    pub fn source(&self, id: &str) -> Option<&Value> {
        self.sources.iter().find(|m| m.get("id").and_then(Value::as_str) == Some(id))
    }

    pub fn effect(&self, id: &str) -> Option<&Value> {
        self.effects.iter().find(|m| m.get("id").and_then(Value::as_str) == Some(id))
    }
}

/// A source's catalog facts, with what the Rust engine has.
pub struct SourceInfo<'a> {
    pub entry: &'a Value,
}

impl<'a> SourceInfo<'a> {
    pub fn get(id: &str) -> Option<SourceInfo<'static>> {
        catalog().source(id).map(|entry| SourceInfo { entry })
    }
    pub fn label(&self) -> &str {
        self.entry.get("label").and_then(Value::as_str).unwrap_or("layer")
    }
    pub fn has_field(&self, name: &str) -> bool {
        self.entry.get("fields").and_then(Value::as_array).is_some_and(|f| f.iter().any(|x| x.as_str() == Some(name)))
    }
    pub fn orientation(&self) -> Option<&str> {
        self.entry.get("orientation").and_then(Value::as_str)
    }
    pub fn placement_frame(&self) -> bool {
        self.entry.get("placement_frame").and_then(Value::as_bool).unwrap_or(false)
    }
    pub fn completes(&self) -> bool {
        self.entry.get("completes").and_then(Value::as_bool).unwrap_or(false)
    }
    pub fn seed_top(&self) -> Option<i64> {
        self.entry.get("seed_top").and_then(Value::as_i64)
    }
    pub fn time_axis(&self) -> Option<&str> {
        self.entry.get("time_axis").and_then(Value::as_str)
    }
}

/// Whether the Rust engine can run this source / effect.
pub fn source_ported(id: &str) -> bool {
    axibridge_engine::registry::get_source(id).is_some()
}

pub fn effect_ported(id: &str) -> bool {
    axibridge_engine::registry::effects().iter().any(|m| m.id == id)
}

/// An effect whose stored params its module completes (`complete_params` overridden).
pub fn effect_completes(id: &str) -> bool {
    catalog().effect(id).and_then(|e| e.get("completes")).and_then(Value::as_bool).unwrap_or(false)
}
