//! `registry.EffectContext`: what an effect may know about its layer.

use serde_json::Value;

#[derive(Clone, Debug, PartialEq)]
pub struct EffectContext {
    pub layer_id: String,
    /// the layer transform's (e, f): noise fields sample at `point - translation`
    pub translation: (f64, f64),
    /// stable per independent layer; Python ints are unbounded, real values fit i64
    pub seed: i64,
    /// paper-guide rect (x, y, w, h); None only in hand-built contexts
    pub page: Option<(f64, f64, f64, f64)>,
    pub line_diameter_mm: f64,
}

impl Default for EffectContext {
    fn default() -> Self {
        EffectContext { layer_id: String::new(), translation: (0.0, 0.0), seed: 0, page: None,
                        line_diameter_mm: 0.2 }
    }
}

impl EffectContext {
    /// From `EffectContext.model_dump()` JSON (missing keys take the defaults).
    pub fn from_json(v: &Value) -> Result<Self, String> {
        let mut c = EffectContext::default();
        let Some(m) = v.as_object() else {
            return if v.is_null() { Ok(c) } else { Err("ctx must be an object".into()) };
        };
        let f = |v: &Value| v.as_f64().ok_or_else(|| format!("ctx: not a number: {v}"));
        if let Some(s) = m.get("layer_id") {
            c.layer_id = s.as_str().ok_or("ctx.layer_id must be a string")?.to_string();
        }
        if let Some(t) = m.get("translation") {
            let a = t.as_array().filter(|a| a.len() == 2).ok_or("ctx.translation must be [x, y]")?;
            c.translation = (f(&a[0])?, f(&a[1])?);
        }
        if let Some(s) = m.get("seed") {
            c.seed = s.as_i64().ok_or("ctx.seed must be an integer in i64 range")?;
        }
        if let Some(p) = m.get("page") {
            if !p.is_null() {
                let a = p.as_array().filter(|a| a.len() == 4).ok_or("ctx.page must be [x, y, w, h]")?;
                c.page = Some((f(&a[0])?, f(&a[1])?, f(&a[2])?, f(&a[3])?));
            }
        }
        if let Some(d) = m.get("line_diameter_mm") {
            c.line_diameter_mm = f(d)?;
        }
        Ok(c)
    }
}
