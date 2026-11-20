//! Module params read from the same JSON the Python Pydantic models accept.
//!
//! Each module builds its typed params struct by calling a [`Params`] reader
//! once per field, in declaration order, with the field's name, default and
//! bounds. The reader applies Pydantic v2's lax-mode coercion:
//!
//! * missing key -> the default, NOT validated (Pydantic never validates
//!   defaults: a `float` field with `default=3` stays the int `3`, which
//!   matters only when a module prints it; see [`PyNum`]);
//! * unknown keys are ignored (`extra="ignore"`, the BaseModel default);
//! * `float`: any JSON number, `true`/`false`, or a numeric string;
//! * `int`: a JSON integer, an integral float (`3.0`), a bool, or a numeric string;
//!   `3.5` is an error;
//! * `bool`: `true`/`false`, `0`/`1`, or one of Pydantic's strings ("yes", "off", ...);
//! * `str`: strings only; `Literal[...]`: one of the listed strings;
//! * bounds (`ge`/`le`/`gt`/`lt`) are checked on given values; a violation is
//!   an error, as a Pydantic `ValidationError` is.
//!
//! The same calls, made against an empty object, record a [`FieldSpec`] per
//! field: the parity harness checks those names, defaults and bounds against
//! the Python model, so a port cannot silently drift from its schema.

use serde_json::{json, Map, Value};

#[derive(Clone, Copy, Debug, Default)]
pub struct Bounds {
    pub ge: Option<f64>,
    pub le: Option<f64>,
    pub gt: Option<f64>,
    pub lt: Option<f64>,
}

/// `Field(ge=lo, le=hi)`
pub const fn ge_le(lo: f64, hi: f64) -> Bounds {
    Bounds { ge: Some(lo), le: Some(hi), gt: None, lt: None }
}

/// no bounds
pub const NONE: Bounds = Bounds { ge: None, le: None, gt: None, lt: None };

impl Bounds {
    pub fn check(&self, name: &str, v: f64) -> Result<(), String> {
        if let Some(lo) = self.ge {
            if !(v >= lo) {
                return Err(format!("{name}: {v} is not >= {lo}"));
            }
        }
        if let Some(hi) = self.le {
            if !(v <= hi) {
                return Err(format!("{name}: {v} is not <= {hi}"));
            }
        }
        if let Some(lo) = self.gt {
            if !(v > lo) {
                return Err(format!("{name}: {v} is not > {lo}"));
            }
        }
        if let Some(hi) = self.lt {
            if !(v < hi) {
                return Err(format!("{name}: {v} is not < {hi}"));
            }
        }
        Ok(())
    }
}

/// A Python number that remembers whether it is an int: a `float` field's
/// unvalidated int default (`default=3`) prints as `3`, a given value as `3.0`.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct PyNum {
    pub v: f64,
    pub is_int: bool,
}

impl PyNum {
    /// Python `str()` / f-string `{x}` of the value.
    pub fn repr(&self) -> String {
        if self.is_int {
            format!("{}", self.v as i64)
        } else {
            crate::pyfloat::repr(self.v)
        }
    }

    /// f-string `{x:g}`
    pub fn format_g(&self) -> String {
        if self.is_int {
            // format(int, "g") converts to float first
            crate::pyfloat::format_g(self.v)
        } else {
            crate::pyfloat::format_g(self.v)
        }
    }
}

/// One field's declaration, as recorded for the harness's schema check.
#[derive(Clone, Debug)]
pub struct FieldSpec {
    pub name: &'static str,
    pub ty: &'static str,
    pub default: Value,
    pub bounds: Bounds,
    /// Literal options as JSON values (strings, or ints for `Literal[0, 90]`)
    pub choices: Vec<Value>,
}

impl FieldSpec {
    pub fn to_json(&self) -> Value {
        json!({
            "name": self.name, "type": self.ty, "default": self.default,
            "ge": self.bounds.ge, "le": self.bounds.le, "gt": self.bounds.gt, "lt": self.bounds.lt,
            "choices": self.choices,
        })
    }
}

/// Field-by-field reader over a params JSON object.
pub struct Params<'a> {
    obj: Option<&'a Map<String, Value>>,
    pub specs: Vec<FieldSpec>,
}

const TRUE_STRS: [&str; 6] = ["1", "on", "t", "true", "y", "yes"];
const FALSE_STRS: [&str; 6] = ["0", "off", "f", "false", "n", "no"];

impl<'a> Params<'a> {
    pub fn new(v: &'a Value) -> Result<Self, String> {
        match v {
            Value::Object(m) => Ok(Params { obj: Some(m), specs: Vec::new() }),
            Value::Null => Ok(Params { obj: None, specs: Vec::new() }),
            other => Err(format!("params must be an object, got {other}")),
        }
    }

    fn get(&self, name: &str) -> Option<&'a Value> {
        self.obj.and_then(|m| m.get(name))
    }

    fn record(&mut self, name: &'static str, ty: &'static str, default: Value, bounds: Bounds,
              choices: Vec<Value>) {
        self.specs.push(FieldSpec { name, ty, default, bounds, choices });
    }

    /// Pydantic lax `bool` from one JSON value.
    pub fn coerce_bool(name: &str, v: &Value) -> Result<bool, String> {
        match v {
            Value::Bool(b) => Ok(*b),
            Value::Number(n) => match n.as_f64() {
                Some(f) if f == 0.0 => Ok(false),
                Some(f) if f == 1.0 => Ok(true),
                _ => Err(format!("{name}: not a bool: {n}")),
            },
            Value::String(s) => {
                let l = s.trim().to_lowercase();
                if TRUE_STRS.contains(&l.as_str()) {
                    Ok(true)
                } else if FALSE_STRS.contains(&l.as_str()) {
                    Ok(false)
                } else {
                    Err(format!("{name}: not a bool: {s:?}"))
                }
            }
            other => Err(format!("{name}: not a bool: {other}")),
        }
    }

    fn coerce_float(name: &str, v: &Value) -> Result<f64, String> {
        match v {
            Value::Number(n) => n.as_f64().ok_or_else(|| format!("{name}: bad number")),
            Value::Bool(b) => Ok(if *b { 1.0 } else { 0.0 }),
            Value::String(s) => s.trim().parse::<f64>().map_err(|_| format!("{name}: not a float: {s:?}")),
            other => Err(format!("{name}: not a float: {other}")),
        }
    }

    fn coerce_int(name: &str, v: &Value) -> Result<i64, String> {
        match v {
            Value::Number(n) => {
                if let Some(i) = n.as_i64() {
                    Ok(i)
                } else if n.is_u64() {
                    Err(format!("{name}: integer out of range"))
                } else {
                    let f = n.as_f64().unwrap();
                    if f.is_finite() && f.fract() == 0.0 && f.abs() < 9.2e18 {
                        Ok(f as i64)
                    } else {
                        Err(format!("{name}: not an integer: {f}"))
                    }
                }
            }
            Value::Bool(b) => Ok(*b as i64),
            Value::String(s) => s.trim().parse::<i64>().map_err(|_| format!("{name}: not an int: {s:?}")),
            other => Err(format!("{name}: not an int: {other}")),
        }
    }

    /// `name: float = Field(default=<float>, ...)`
    pub fn float(&mut self, name: &'static str, default: f64, b: Bounds) -> Result<f64, String> {
        self.record(name, "float", json!(default), b, vec![]);
        match self.get(name) {
            None => Ok(default),
            Some(v) => {
                let x = Self::coerce_float(name, v)?;
                b.check(name, x)?;
                Ok(x)
            }
        }
    }

    /// `name: float = Field(default=<int literal>, ...)`: the value plus whether
    /// it is still Python's unvalidated int default. Use [`Params::float`]'s
    /// result (`.v`) for arithmetic: an int default is exact as a double.
    pub fn float_int_default(&mut self, name: &'static str, default: i64, b: Bounds) -> Result<PyNum, String> {
        self.record(name, "float", json!(default), b, vec![]);
        match self.get(name) {
            None => Ok(PyNum { v: default as f64, is_int: true }),
            Some(v) => {
                let x = Self::coerce_float(name, v)?;
                b.check(name, x)?;
                Ok(PyNum { v: x, is_int: false })
            }
        }
    }

    /// `name: int = Field(default=..., ...)`
    pub fn int(&mut self, name: &'static str, default: i64, b: Bounds) -> Result<i64, String> {
        self.record(name, "int", json!(default), b, vec![]);
        match self.get(name) {
            None => Ok(default),
            Some(v) => {
                let x = Self::coerce_int(name, v)?;
                b.check(name, x as f64)?;
                Ok(x)
            }
        }
    }

    /// `name: bool = ...`
    pub fn bool(&mut self, name: &'static str, default: bool) -> Result<bool, String> {
        self.record(name, "bool", json!(default), NONE, vec![]);
        match self.get(name) {
            None => Ok(default),
            Some(Value::Bool(b)) => Ok(*b),
            Some(Value::Number(n)) => match n.as_f64() {
                Some(f) if f == 0.0 => Ok(false),
                Some(f) if f == 1.0 => Ok(true),
                _ => Err(format!("{name}: not a bool: {n}")),
            },
            Some(Value::String(s)) => {
                let l = s.trim().to_lowercase();
                if TRUE_STRS.contains(&l.as_str()) {
                    Ok(true)
                } else if FALSE_STRS.contains(&l.as_str()) {
                    Ok(false)
                } else {
                    Err(format!("{name}: not a bool: {s:?}"))
                }
            }
            Some(other) => Err(format!("{name}: not a bool: {other}")),
        }
    }

    /// `name: str = ...`
    pub fn str(&mut self, name: &'static str, default: &str) -> Result<String, String> {
        self.record(name, "str", json!(default), NONE, vec![]);
        match self.get(name) {
            None => Ok(default.to_string()),
            Some(Value::String(s)) => Ok(s.clone()),
            Some(other) => Err(format!("{name}: not a string: {other}")),
        }
    }

    /// `name: Literal["a", "b", ...] = ...`
    pub fn choice(&mut self, name: &'static str, default: &'static str, choices: &[&'static str])
                  -> Result<String, String> {
        self.record(name, "literal", json!(default), NONE, choices.iter().map(|c| json!(c)).collect());
        match self.get(name) {
            None => Ok(default.to_string()),
            Some(Value::String(s)) if choices.contains(&s.as_str()) => Ok(s.clone()),
            Some(other) => Err(format!("{name}: {other} not one of {choices:?}")),
        }
    }

    /// A structured field the module parses itself (lists of strokes, ...).
    /// `default` is recorded for the schema check; the raw value is returned.
    pub fn raw(&mut self, name: &'static str, ty: &'static str, default: Value) -> Option<&'a Value> {
        self.record(name, ty, default, NONE, vec![]);
        self.get(name)
    }

    /// A `Literal[...]` field whose options are not strings (`Literal[0, 90]`):
    /// records the options, returns the raw value for the module to coerce.
    pub fn raw_choices(&mut self, name: &'static str, default: Value, choices: Vec<Value>) -> Option<&'a Value> {
        self.record(name, "literal", default, NONE, choices);
        self.get(name)
    }

    /// The raw value of any key, declared or not (a `mode="before"` validator's view).
    pub fn peek(&self, name: &str) -> Option<&'a Value> {
        self.get(name)
    }

    /// `float` field whose value comes from elsewhere (a `mode="before"`
    /// validator moved it there): recorded like [`Params::float`], validated
    /// the same way.
    pub fn float_from(&mut self, name: &'static str, default: f64, b: Bounds, v: &Value) -> Result<f64, String> {
        self.record(name, "float", json!(default), b, vec![]);
        let x = Self::coerce_float(name, v)?;
        b.check(name, x)?;
        Ok(x)
    }

    /// A nested `BaseModel` field: a reader over its object (an empty one
    /// when missing: the default_factory model). Not a dict -> error.
    pub fn model(&mut self, name: &'static str, default: Value) -> Result<Params<'a>, String> {
        self.record(name, "model", default, NONE, vec![]);
        match self.get(name) {
            None => Ok(Params { obj: None, specs: Vec::new() }),
            Some(Value::Object(m)) => Ok(Params { obj: Some(m), specs: Vec::new() }),
            Some(other) => Err(format!("{name}: not an object: {other}")),
        }
    }

    /// `float` field with a validation alias (`Field(alias="continue")` +
    /// `populate_by_name=True`): the alias is looked up first, then the name.
    pub fn float_aliased(&mut self, name: &'static str, alias: &'static str, default: f64, b: Bounds)
                         -> Result<f64, String> {
        self.record(name, "float", json!(default), b, vec![]);
        match self.get(alias).or_else(|| self.get(name)) {
            None => Ok(default),
            Some(v) => {
                let x = coerce_float(name, v)?;
                b.check(name, x)?;
                Ok(x)
            }
        }
    }

    /// `str` with `min_length` / `max_length` (counted in code points, as Python does).
    pub fn str_len(&mut self, name: &'static str, default: Option<&str>, min_len: usize, max_len: usize)
                   -> Result<String, String> {
        self.record(name, "str", default.map_or(Value::Null, |d| json!(d)), NONE, vec![]);
        let s = match (self.get(name), default) {
            (None, Some(d)) => return Ok(d.to_string()),
            (None, None) => return Err(format!("{name}: field required")),
            (Some(Value::String(s)), _) => s.clone(),
            (Some(other), _) => return Err(format!("{name}: not a string: {other}")),
        };
        let n = s.chars().count();
        if n < min_len || n > max_len {
            return Err(format!("{name}: length {n} outside [{min_len}, {max_len}]"));
        }
        Ok(s)
    }

    /// A required `Literal[...]` field (no default).
    pub fn choice_required(&mut self, name: &'static str, choices: &[&'static str]) -> Result<String, String> {
        self.record(name, "literal", Value::Null, NONE, choices.iter().map(|c| json!(c)).collect());
        match self.get(name) {
            None => Err(format!("{name}: field required")),
            Some(Value::String(s)) if choices.contains(&s.as_str()) => Ok(s.clone()),
            Some(other) => Err(format!("{name}: {other} not one of {choices:?}")),
        }
    }

    /// A required `float` field (no default).
    pub fn float_required(&mut self, name: &'static str, b: Bounds) -> Result<f64, String> {
        self.record(name, "float", Value::Null, b, vec![]);
        let v = self.get(name).ok_or_else(|| format!("{name}: field required"))?;
        let x = coerce_float(name, v)?;
        b.check(name, x)?;
        Ok(x)
    }

    /// `model_config = ConfigDict(extra="forbid")`: call after reading every
    /// field; any key that is not a declared field is an error.
    pub fn forbid_extra(&self) -> Result<(), String> {
        if let Some(m) = self.obj {
            // the first extra key in sorted order, whatever the map's order
            // (insertion order under serde_json's `preserve_order`)
            let mut extra: Vec<&String> = m.keys().filter(|k| !self.specs.iter().any(|s| s.name == k.as_str())).collect();
            extra.sort();
            if let Some(k) = extra.first() {
                return Err(format!("extra field not permitted: {k}"));
            }
        }
        Ok(())
    }
}

/// A JSON text with every object's keys sorted, whatever the map's own order:
/// serde_json keeps insertion order when any crate in the build enables its
/// `preserve_order` feature (Cargo unifies features), and sorted order
/// otherwise. Use this wherever a text of a value feeds a key or a hash.
pub fn canonical_json(v: &Value) -> String {
    fn write(v: &Value, out: &mut String) {
        match v {
            Value::Object(m) => {
                let mut keys: Vec<&String> = m.keys().collect();
                keys.sort();
                out.push('{');
                for (i, k) in keys.into_iter().enumerate() {
                    if i > 0 {
                        out.push(',');
                    }
                    out.push_str(&Value::String(k.clone()).to_string());
                    out.push(':');
                    write(&m[k.as_str()], out);
                }
                out.push('}');
            }
            Value::Array(a) => {
                out.push('[');
                for (i, x) in a.iter().enumerate() {
                    if i > 0 {
                        out.push(',');
                    }
                    write(x, out);
                }
                out.push(']');
            }
            other => out.push_str(&other.to_string()),
        }
    }
    let mut out = String::new();
    write(v, &mut out);
    out
}

/// Pydantic lax `float` from one JSON value.
pub fn coerce_float(name: &str, v: &Value) -> Result<f64, String> {
    Params::coerce_float(name, v)
}

/// Pydantic lax `int` from one JSON value.
pub fn coerce_int(name: &str, v: &Value) -> Result<i64, String> {
    Params::coerce_int(name, v)
}

/// `list[...]`: a JSON array.
pub fn as_list<'v>(name: &str, v: &'v Value) -> Result<&'v Vec<Value>, String> {
    v.as_array().ok_or_else(|| format!("{name}: not a list: {v}"))
}

/// `tuple[float, ...]` of exactly N items (Pydantic rejects other lengths).
pub fn float_tuple<const N: usize>(name: &str, v: &Value) -> Result<[f64; N], String> {
    let a = as_list(name, v)?;
    if a.len() != N {
        return Err(format!("{name}: expected {N} items, got {}", a.len()));
    }
    let mut out = [0.0; N];
    for (o, x) in out.iter_mut().zip(a) {
        *o = coerce_float(name, x)?;
    }
    Ok(out)
}

/// `float` with optional bounds, for items inside structured fields.
pub fn float_bounded(name: &str, v: &Value, b: Bounds) -> Result<f64, String> {
    let x = coerce_float(name, v)?;
    b.check(name, x)?;
    Ok(x)
}

/// A params struct readable from JSON.
pub trait FromParams: Sized {
    fn read(r: &mut Params) -> Result<Self, String>;

    fn from_json(v: &Value) -> Result<Self, String> {
        let mut r = Params::new(v)?;
        Self::read(&mut r)
    }

    /// The field declarations (read against `{}`).
    fn fields() -> Vec<FieldSpec> {
        let empty = Value::Object(Map::new());
        let mut r = Params::new(&empty).unwrap();
        Self::read(&mut r).expect("defaults must parse");
        r.specs
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    struct P {
        a: PyNum,
        b: i64,
        c: bool,
        d: f64,
    }

    impl FromParams for P {
        fn read(r: &mut Params) -> Result<Self, String> {
            Ok(P {
                a: r.float_int_default("a", 3, ge_le(1.0, 32.0))?,
                b: r.int("b", 2, ge_le(1.0, 5.0))?,
                c: r.bool("c", true)?,
                d: r.float("d", 0.5, NONE)?,
            })
        }
    }

    #[test]
    fn pydantic_coercion() {
        let p = P::from_json(&json!({})).unwrap();
        assert_eq!(p.a.repr(), "3");
        let p = P::from_json(&json!({"a": 3, "b": 3.0, "c": 0, "d": "2.5", "zzz": [1]})).unwrap();
        assert_eq!(p.a.repr(), "3.0");
        assert_eq!(p.b, 3);
        assert!(!p.c);
        assert_eq!(p.d, 2.5);
        assert!(P::from_json(&json!({"b": 3.5})).is_err());
        assert!(P::from_json(&json!({"a": 40})).is_err());
        assert!(P::from_json(&json!({"c": "x"})).is_err());
        assert!(P::from_json(&json!({"c": "YES"})).unwrap().c);
        assert_eq!(P::from_json(&json!({"b": true})).unwrap().b, 1);
        assert_eq!(P::fields().len(), 4);
    }
}
