//! `compose.Affine` and the arithmetic of `groups.py` / `session.py` on it, operation for
//! operation (the same products in the same order, so every coordinate matches Python's).

use serde_json::{json, Map, Value};

/// `x' = a x + c y + e`, `y' = b x + d y + f`, millimetres.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Affine {
    pub a: f64,
    pub b: f64,
    pub c: f64,
    pub d: f64,
    pub e: f64,
    pub f: f64,
}

impl Default for Affine {
    fn default() -> Self {
        Affine::IDENTITY
    }
}

impl Affine {
    pub const IDENTITY: Affine = Affine { a: 1.0, b: 0.0, c: 0.0, d: 1.0, e: 0.0, f: 0.0 };

    /// `Affine.model_validate(v)`: missing fields take their defaults, ints become floats.
    pub fn from_json(v: &Value) -> Result<Affine, String> {
        let Some(m) = v.as_object() else { return Err("transform: an object of a..f is required".into()) };
        let mut out = Affine::IDENTITY;
        for (k, slot) in [("a", &mut out.a), ("b", &mut out.b), ("c", &mut out.c), ("d", &mut out.d), ("e", &mut out.e), ("f", &mut out.f)] {
            if let Some(x) = m.get(k) {
                *slot = crate::model::coerce_float(&format!("transform.{k}"), x)?;
            }
        }
        Ok(out)
    }

    /// `model_dump()`: always six floats, in field order.
    pub fn to_json(&self) -> Value {
        json!({ "a": self.a, "b": self.b, "c": self.c, "d": self.d, "e": self.e, "f": self.f })
    }

    pub fn to_obj(&self) -> Map<String, Value> {
        match self.to_json() {
            Value::Object(m) => m,
            _ => unreachable!(),
        }
    }

    pub fn apply(&self, x: f64, y: f64) -> (f64, f64) {
        (self.a * x + self.c * y + self.e, self.b * x + self.d * y + self.f)
    }

    pub fn translation(&self) -> (f64, f64) {
        (self.e, self.f)
    }
}

/// `groups.mul` (= `session._mul_affine`).
pub fn mul(l: &Affine, r: &Affine) -> Affine {
    Affine {
        a: l.a * r.a + l.c * r.b,
        b: l.b * r.a + l.d * r.b,
        c: l.a * r.c + l.c * r.d,
        d: l.b * r.c + l.d * r.d,
        e: l.a * r.e + l.c * r.f + l.e,
        f: l.b * r.e + l.d * r.f + l.f,
    }
}

/// `groups.inverse`: refuses a non-finite or singular placement.
pub fn inverse(m: &Affine) -> Result<Affine, String> {
    let det = m.a * m.d - m.b * m.c;
    let finite = [m.a, m.b, m.c, m.d, m.e, m.f].iter().all(|v| v.is_finite());
    if !finite || !det.is_finite() || det.abs() < 1e-12 {
        return Err("placement must be finite and non-singular".into());
    }
    Ok(inv(m, det))
}

/// `session._invert_affine`: refuses only a singular matrix.
pub fn invert(m: &Affine) -> Result<Affine, String> {
    let det = m.a * m.d - m.b * m.c;
    if det.abs() < 1e-12 {
        return Err("cannot transform animation group through a singular matrix".into());
    }
    Ok(inv(m, det))
}

fn inv(m: &Affine, det: f64) -> Affine {
    Affine {
        a: m.d / det,
        b: -m.b / det,
        c: -m.c / det,
        d: m.a / det,
        e: (m.c * m.f - m.d * m.e) / det,
        f: (m.b * m.e - m.a * m.f) / det,
    }
}
