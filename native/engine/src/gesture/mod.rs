//! Gesture Studies in Rust, slice by slice (plan and state: `native/engine/GESTURE-PORT.md`).
//!
//! Slices 1 and 2: the Hand Drift study (engine `hand_drift`), every control included (Regimes
//! off, timing and field, the five ink styles) (the four hands from the engine's own set or the frozen library, plateau, blend,
//! joins, length, 1-8 lines, route per line, pen, frame, seed). Slice 3: kit studies whose
//! modules are all ported (`kit::PORTED`: morphing_belt, leaf_miner, brood_gallery and recipes on
//! the same modules). [`generate`] takes the
//! `gesture_studies` source's params exactly as the bench sends them (`{study, values, library?,
//! pins?, ...}`) and returns what `GestureStudiesSource().generate(GestureStudiesParams(**params))`
//! returns, bit for bit (`parity/gesture.py`), or [`Outcome::NotPorted`] for anything a later
//! slice ports, so a caller can fall back to the Python door. Errors are the cases Python raises.
//!
//! Not in the module registry yet: the registry has no "not ported" answer, and
//! `parity.py` checks every registered module on its whole schema grid (GESTURE-PORT.md (f)).

pub mod accel;
pub mod handdrift;
pub mod kit;
pub mod kitcorpus;
pub mod kitmods;
pub mod kitnib;
pub mod kitpen;
pub mod kitpoly;
pub mod kitpros;
pub mod library;
pub mod npmath;
pub mod nprandom;
pub mod npz;
pub mod penrender;
pub mod pildraw;
pub mod prosody;
pub mod regime;
pub mod scipy;
pub mod study;

use serde_json::{Map, Value};

use crate::geom::{Layer, PathDocument};

pub use library::Data;

const INK: &str = "#100f0f";

/// What [`generate`] produced.
#[derive(Debug)]
pub enum Outcome {
    /// The drawing, as the Python source returns it.
    Drawn(PathDocument),
    /// A study, setting or option a later slice ports (the reason, for a log line).
    NotPorted(String),
}

const PARAM_KEYS: &[&str] = &["study", "values", "library", "pins", "sampled", "voice", "devices", "show",
    "measure_device", "measure_role"];
const ROLES: &[&str] = &["drawing", "chart", "index", "answer", "shadow", "rechain"];
const ROLE_LABELS: &[(&str, &str)] = &[("chart", "Chart"), ("index", "Numbers"), ("answer", "Answer"),
    ("shadow", "Shadow"), ("rechain", "Re-chain")];

fn pins_of(v: Option<&Value>) -> Result<Vec<(String, String, String)>, String> {
    let Some(v) = v.filter(|v| !v.is_null()) else { return Ok(Vec::new()) };
    let a = v.as_array().ok_or("pins: not a list")?;
    if a.len() > 64 {
        return Err("pins: at most 64".into());
    }
    let mut out = Vec::new();
    for p in a {
        let m = p.as_object().ok_or("pin: not an object")?;
        if let Some(k) = m.keys().find(|k| !["kind", "id", "version", "hash"].contains(&k.as_str())) {
            return Err(format!("pin: extra field {k}"));
        }
        let kind = m.get("kind").and_then(Value::as_str).filter(|k| ["hand", "tempo", "dance_trail"].contains(k))
            .ok_or("pin: kind")?;
        let id = m.get("id").and_then(Value::as_str)
            .filter(|i| (1..=64).contains(&i.len()) && i.bytes().all(|c| c.is_ascii_alphanumeric() || b"_.-".contains(&c)))
            .ok_or("pin: id")?;
        let version = crate::params::coerce_int("version", m.get("version").ok_or("pin: version required")?)?;
        if !(1..=100_000).contains(&version) {
            return Err("pin: version".into());
        }
        let hash = m.get("hash").and_then(Value::as_str)
            .filter(|h| h.len() == 12 && h.bytes().all(|c| c.is_ascii_digit() || (b'a'..=b'f').contains(&c)))
            .ok_or("pin: hash")?;
        out.push((kind.to_string(), id.to_string(), hash.to_string()));
    }
    Ok(out)
}

/// The built-in default study (`studies/index.json`'s first entry): `GestureStudiesParams`'s
/// default when the params carry none.
fn default_study(data: &Data) -> Result<Value, String> {
    let dir = data.sources.join("_gesture_studies").join("studies");
    let index = npz::read_json_cached(&dir.join("index.json"))?;
    let first = index["order"][0].as_str().ok_or("studies index: empty")?;
    Ok((*npz::read_json_cached(&dir.join(first).join("study.json"))?).clone())
}

/// `engine._simplify` + `engine._tagged`: kit inks as app paths, simplified at 0.01 mm (a result
/// under 2 points keeps the original), closed rings closed exactly, `filled` only on a closed ring
/// of at least 4 points; inks under 2 points dropped.
fn tagged(inks: &[kit::Ink]) -> Result<Vec<crate::geom::Path>, String> {
    use crate::geom::poly::{Geom, GeomLike, GeomOps};
    let mut out = Vec::new();
    for ink in inks {
        let a = if ink.points.len() >= 2 {
            let c = Geom::line_string(&ink.points)?.simplify_dp(handdrift::SIMPLIFY_MM)?.coords();
            if c.len() >= 2 { c } else { ink.points.clone() }
        } else {
            ink.points.clone()
        };
        if a.len() < 2 {
            continue;
        }
        if ink.closed {
            let mut pts = if a.len() >= 4 { a } else { ink.points.clone() };
            if pts[0] != pts[pts.len() - 1] {
                pts.push(pts[0]);
            }
            let n = pts.len();
            pts[n - 1] = pts[0];
            let filled = ink.filled && n >= 4;
            out.push(crate::geom::Path::new(pts, filled));
        } else {
            out.push(crate::geom::Path::open(a));
        }
    }
    Ok(out)
}

/// `GestureStudiesSource().generate(GestureStudiesParams(**params))`, for what slices 1 to 3 port.
pub fn generate(params: &Value, data: &Data) -> Result<Outcome, String> {
    let p = match params {
        Value::Object(m) => m.clone(),
        Value::Null => Map::new(),
        other => return Err(format!("params must be an object, got {other}")),
    };
    if let Some(k) = p.keys().find(|k| !PARAM_KEYS.contains(&k.as_str())) {
        return Err(format!("extra field not permitted: {k}"));
    }
    let study_v = match p.get("study") {
        Some(s) => s.clone(),
        None => default_study(data)?,
    };
    let st = study::parse_study(&study_v)?;
    if st.engine == "sampler" {
        return Ok(Outcome::NotPorted(format!("study engine {:?}", st.engine)));
    }
    if st.engine == "kit" {
        if st.keep == "voices" {
            return Ok(Outcome::NotPorted("a voices study (keep: voices)".into()));
        }
        if let Some(why) = kit::unported(&st.recipe) {
            return Ok(Outcome::NotPorted(why));
        }
    }
    if st.has_modes {
        return Ok(Outcome::NotPorted("a study with modes".into()));
    }
    let values = match p.get("values") {
        None => Map::new(),
        Some(Value::Object(m)) if m.len() <= 32 => m.clone(),
        Some(_) => return Err("values: an object of at most 32 entries".into()),
    };
    let library = match p.get("library") {
        None | Some(Value::Null) => None,
        Some(Value::String(s)) if s.len() == 12 && s.bytes().all(|c| c.is_ascii_digit() || (b'a'..=b'f').contains(&c)) => Some(s.clone()),
        Some(_) => return Err("library: a 12-hex snapshot id".into()),
    };
    let pins = pins_of(p.get("pins"))?;
    if let Some(s) = p.get("sampled").filter(|v| !v.is_null()) {
        if !s.is_object() {
            return Err("sampled: an object or null".into());
        }
    }
    let voice = match p.get("voice") {
        None | Some(Value::Null) => None,
        Some(v) => {
            let i = crate::params::coerce_int("voice", v)?;
            if !(0..=15).contains(&i) {
                return Err("voice: 0..15".into());
            }
            Some(i)
        }
    };
    let devices = match p.get("devices") {
        None => 0,
        Some(Value::Array(a)) if a.len() <= 13 && a.iter().all(Value::is_object) => a.len(),
        Some(_) => return Err("devices: a list of at most 13 objects".into()),
    };
    let show = match p.get("show") {
        None => "all".to_string(),
        Some(Value::String(s)) if ["all", "drawing", "measure"].contains(&s.as_str()) => s.clone(),
        Some(_) => return Err("show: all | drawing | measure".into()),
    };
    let measure_device = match p.get("measure_device") {
        None | Some(Value::Null) => None,
        Some(Value::String(s)) if s.chars().count() <= 64 => Some(s.clone()),
        Some(_) => return Err("measure_device: a string".into()),
    };
    let role = match p.get("measure_role") {
        None | Some(Value::Null) => None,
        Some(Value::String(s)) if ROLES.contains(&s.as_str()) => Some(s.clone()),
        Some(_) => return Err("measure_role: not a role".into()),
    };

    // GestureStudiesParams._resolve, in its order
    let lib = library::FrozenLibrary::open(data, library.as_deref(), &pins)?;
    study::check_study(&st, &lib)?;
    let recipe = study::resolve(&st, &values, &lib)?;
    if devices > 0 {
        return Ok(Outcome::NotPorted("measuring devices".into()));
    }
    if show != "all" {
        return Err("only a study with measuring devices shows its drawing or its measure alone".into());
    }
    if measure_device.is_some() {
        return Err("a measurement device is selected only on a measure layer".into());
    }
    if voice.is_some() {
        return Err("only a voices study (the chorus) draws one voice per layer".into());
    }

    // GestureStudiesSource._generate (a study without voices or devices)
    let (w, h) = if st.engine == "kit" {
        let fr = recipe["frame"].as_array().unwrap();
        (fr[0].as_f64().unwrap(), fr[1].as_f64().unwrap())
    } else {
        (recipe["width"].as_f64().unwrap(), recipe["height"].as_f64().unwrap())
    };
    let mut tag = format!("gesture_studies {} v{} (kit {}, library {})", st.id, st.version, data.kit_frozen_from()?,
                          lib.snapshot_id);
    if let Some(r) = &role {
        tag.push(' ');
        tag.push_str(r);
    }
    let measurement = role.as_deref().is_some_and(|r| r != "drawing");
    let paths = if st.engine == "kit" {
        // engine.render_styled: the whole sheet is run and fitted, then one kind of ink kept. No
        // ported kit module draws a measurement (`role_of` is None for every ink), so a
        // measurement role keeps nothing and `drawing` keeps everything.
        let inks = kit::run(&recipe, &lib)?;
        let fitted = handdrift::fit_inside(tagged(&inks)?, w, h);
        if measurement { Vec::new() } else { fitted }
    } else if measurement {
        Vec::new()
    } else {
        let ep = study::engine_params(&recipe);
        let tempo = recipe["timing"].as_str().unwrap().to_string();
        handdrift::render(&ep, &|name| library::load_hand(data, &lib, name),
                          &|| library::load_timing(data, &lib, &tempo))?
    };
    let name = if measurement {
        let r = role.as_deref().unwrap();
        format!("Measure · {}", ROLE_LABELS.iter().find(|(k, _)| *k == r).map(|(_, l)| *l).unwrap_or(r))
    } else {
        st.label.clone()
    };
    let layers = if paths.is_empty() { Vec::new() } else { vec![Layer::new(1, &name, INK, paths)] };
    Ok(Outcome::Drawn(PathDocument { layers, width: Some(w), height: Some(h), source: tag }))
}
