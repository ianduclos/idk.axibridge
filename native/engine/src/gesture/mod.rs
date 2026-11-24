//! Gesture Studies in Rust, slice by slice (plan and state: `native/engine/GESTURE-PORT.md`).
//!
//! Slices 1 and 2: the Hand Drift study (engine `hand_drift`), every control included (Regimes
//! off, timing and field, the five ink styles) (the four hands from the engine's own set or the frozen library, plateau, blend,
//! joins, length, 1-8 lines, route per line, pen, frame, seed). Slice 3: kit studies whose
//! modules are all ported (`kit::PORTED`: morphing_belt, leaf_miner, brood_gallery and recipes on
//! the same modules). Slice 4: the nib renderer, the polyphonic arrangers, the prosody family and
//! the voices glue (a voices study draws one layer per voice, or the voice asked for). [`generate`] takes the
//! `gesture_studies` source's params exactly as the bench sends them (`{study, values, library?,
//! pins?, ...}`) and returns what `GestureStudiesSource().generate(GestureStudiesParams(**params))`
//! returns, bit for bit (`parity/gesture.py`), or [`Outcome::NotPorted`] for anything a later
//! slice ports, so a caller can fall back to the Python door. Errors are the cases Python raises.
//!
//! Bit for bit means the exact path (`AXENGINE_GFAST=0`). The default since 2026-11-23 is the fast
//! mode ([`gfast`], RESULTS-gspeed.md): the same drawings within ~0.1 mm, several times faster.
//!
//! Not in the module registry yet: the registry has no "not ported" answer, and
//! `parity.py` checks every registered module on its whole schema grid (GESTURE-PORT.md (f)).

pub mod accel;
pub mod clothoid;
pub mod devices;
pub mod devmdoc;
pub mod devmeas;
pub mod devread;
pub mod gfast;
pub mod handdrift;
pub mod kit;
pub mod kdtree;
pub mod kitaccrue;
pub mod kitarch;
pub mod kitchorus;
pub mod kitcorpus;
pub mod kitdrawn;
pub mod kitfound;
pub mod kithdist;
pub mod kitlisten;
pub mod kitmachine;
pub mod kitmeasure;
pub mod kitmods;
pub mod kitmorph;
pub mod kitnext;
pub mod kitnib;
pub mod kitpen;
pub mod kitplay;
pub mod kitpoly;
pub mod kitpros;
pub mod kitrevisit;
pub mod kitrzoom;
pub mod kitsampler;
pub mod kitswell;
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
pub mod synccolour;
pub mod synlisten;
pub mod synrel;
pub mod synth;

pub(crate) use synth::truthy as synth_truthy;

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
fn tagged(inks: &[kit::Ink]) -> Result<Vec<(usize, Option<&'static str>, crate::geom::Path)>, String> {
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
            out.push((ink.part, ink.role, crate::geom::Path::new(pts, filled)));
        } else {
            out.push((ink.part, ink.role, crate::geom::Path::open(a)));
        }
    }
    Ok(out)
}

/// `studies.voices_of(study, recipe)` for a voices study without its own inks: the ink of each
/// voice sung (the `dev_chorus` arranger's Flexoki inks, cycled; black for any other arranger).
fn voices_of(recipe: &Map<String, Value>) -> Result<Vec<String>, String> {
    let arr = recipe["arranger"].as_object().unwrap();
    let mut n = recipe["parts"].as_array().unwrap().len();
    if let Some(v) = arr.get("voices").and_then(Value::as_i64) {
        n = n.min(v as usize);
    }
    let inks = if arr["id"].as_str() == Some("dev_chorus") {
        kitchorus::parse_inks(arr["inks"].as_str().unwrap_or(""))?
    } else {
        vec!["black".to_string()]
    };
    Ok((0..n).map(|i| inks[i % inks.len()].clone()).collect())
}

/// `GestureStudiesSource().generate(GestureStudiesParams(**params))`, for what slices 1 to 4 port.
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
    let base = study::parse_study(&study_v)?;
    let mut values = match p.get("values") {
        None => Map::new(),
        Some(Value::Object(m)) if m.len() <= 32 => m.clone(),
        Some(_) => return Err("values: an object of at most 32 entries".into()),
    };
    // studies.active: the study as the chosen mode draws it (the first mode, or a mode without its
    // own recipe, is the study itself), the switch's value dropped; check_study checks every mode
    let mut variants = vec![base.clone()];
    let mut st = base;
    if st.has_modes {
        let modes = &study_v["modes"];
        let key = modes.get("key").and_then(Value::as_str).unwrap_or("mode");
        let choices = modes["choices"].as_array().cloned().unwrap_or_default();
        let ids: Vec<&str> = choices.iter().filter_map(|c| c["id"].as_str()).collect();
        let chosen = values.get(key).cloned().unwrap_or_else(|| Value::from(ids.first().copied().unwrap_or("")));
        let Some(m) = chosen.as_str().filter(|m| ids.contains(m)).map(str::to_string) else {
            let label = modes.get("label").and_then(Value::as_str).unwrap_or("");
            return Err(format!("{label} ({key}): {chosen} is not one of {ids:?}"));
        };
        values.remove(key);
        for (i, c) in choices.iter().enumerate().skip(1) {
            let mut v = study_v.as_object().unwrap().clone();
            v.remove("modes");
            if let Some(r) = c.get("recipe").filter(|r| !r.is_null()) {
                v.insert("recipe".into(), r.clone());
                v.insert("controls".into(), c.get("controls").cloned().unwrap_or(Value::Null));
            }
            let one = study::parse_study(&Value::Object(v))?;
            if ids[i] == m {
                st = one.clone();
            }
            variants.push(one);
        }
    }
    if st.engine == "kit" {
        if let Some(why) = kit::unported(&st.recipe) {
            return Ok(Outcome::NotPorted(why));
        }
    }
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
    for one in &variants {
        study::check_study(one, &lib)?;
    }
    let recipe = study::resolve(&st, &values, &lib)?;
    // studies.run_recipe: a sampler study runs the kit recipe its seed samples (or, for a kept
    // layer, the combination it stored when that was sampled from this very recipe)
    let recipe = if st.engine == "sampler" {
        let key = kitsampler::sample_key(&recipe);
        let stored = p.get("sampled").filter(|s| s.get("of").and_then(Value::as_str) == Some(key.as_str()))
            .and_then(|s| s.get("recipe")).filter(|r| r.is_object());
        let run = match stored {
            Some(r) => study::kit_recipe(r, &lib)?,
            None => {
                let fr = recipe["frame"].as_array().unwrap();
                let out = kitsampler::sample(recipe["seed"].as_i64().unwrap(), &lib, [fr[0].as_f64().unwrap(), fr[1].as_f64().unwrap()],
                                             recipe.get("clean") == Some(&Value::Bool(true))).map_err(|e| format!("sampler: {e}"))?;
                study::kit_recipe(&out, &lib)?
            }
        };
        if let Some(why) = kit::unported(&Value::Object(run.clone())) {
            return Ok(Outcome::NotPorted(why));
        }
        run
    } else {
        recipe
    };
    let is_kit = st.engine != "hand_drift";
    if devices > 0 {
        return Ok(Outcome::NotPorted("measuring devices".into()));
    }
    if show != "all" {
        return Err("only a study with measuring devices shows its drawing or its measure alone".into());
    }
    if measure_device.is_some() {
        return Err("a measurement device is selected only on a measure layer".into());
    }
    if role.as_deref().is_some_and(|r| r != "drawing") && voice.is_some() {
        return Err("a measurement layer draws the measurement of every voice: it takes no voice".into());
    }
    // a voices study with its own `inks` (studies.voices_of): one voice per pen, and every ink is
    // that voice by the pen it names (engine.render_voices_styled's tag)
    let own_inks: Option<Vec<String>> = study_v.get("inks").and_then(Value::as_array).filter(|a| !a.is_empty())
        .map(|a| a.iter().filter_map(|x| x.as_str().map(str::to_string)).collect());
    let own_inks = if st.keep == "voices" { own_inks } else { None };
    let voices = match &own_inks {
        Some(i) => i.clone(),
        None if st.keep == "voices" => voices_of(&recipe)?,
        None => Vec::new(),
    };
    if let Some(v) = voice {
        if voices.is_empty() {
            return Err("only a voices study (the chorus) draws one voice per layer".into());
        }
        if v as usize >= voices.len() {
            return Err(format!("voice {v} is not sung: this chorus has {} voices", voices.len()));
        }
    }

    // GestureStudiesSource._generate (a study without voices or devices)
    let (w, h) = if is_kit {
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
    let paths = if is_kit {
        // engine.render_styled: the whole sheet is run and fitted, then one kind of ink kept
        // (`_role_keeps`: no role keeps everything, `drawing` the inks `role_of` gives None)
        let mut inks = kit::run(&recipe, &lib)?;
        if let Some(own) = &own_inks {
            for ink in inks.iter_mut() {
                let name = ink.name.unwrap_or("black");
                ink.part = own.iter().position(|n| n == name).ok_or_else(|| {
                    format!("the drawing uses the pen {name:?}, which is not one of this study's inks {own:?}")
                })?;
            }
        }
        let tg = tagged(&inks)?;
        let roles: Vec<Option<&'static str>> = tg.iter().map(|t| t.1).collect();
        let (parts, paths): (Vec<usize>, Vec<crate::geom::Path>) = tg.into_iter().map(|t| (t.0, t.2)).unzip();
        let fitted = handdrift::fit_inside(paths, w, h);
        if !voices.is_empty() && !measurement {
            // engine.render_voices_styled: the sheet fitted whole, then one layer per voice sung
            let mut layers = Vec::new();
            for (vi, ink) in voices.iter().enumerate() {
                if voice.is_some_and(|v| v as usize != vi) {
                    continue;
                }
                let mine: Vec<crate::geom::Path> = parts.iter().zip(&fitted).filter(|(p, _)| **p == vi).map(|(_, q)| q.clone()).collect();
                if !mine.is_empty() {
                    layers.push(Layer::new(vi as i64 + 1, &format!("{} · {ink}", st.label), kitfound::flexoki(ink), mine));
                }
            }
            if let Some(v) = voice {
                tag.push_str(&format!(" voice {v}"));
            }
            return Ok(Outcome::Drawn(PathDocument { layers, width: Some(w), height: Some(h), source: tag }));
        }
        if measurement && !voices.is_empty() {
            // a voices study's measurement (render_voices_styled): no ported voices study measures
            Vec::new()
        } else {
            let want = match role.as_deref() { None => None, Some("drawing") => Some(None), Some(r) => Some(Some(r)) };
            fitted.into_iter().zip(&roles).filter(|(_, r)| want.is_none_or(|w| **r == w)).map(|(p, _)| p).collect()
        }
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
    // a measurement layer takes `measure_colour(styles)`: the pen most of its inks name, and every
    // ported measurement ink names none, so Flexoki's black as `flexoki()` spells it
    let colour = if measurement { kitchorus::flexoki("black").to_string() } else { INK.to_string() };
    let layers = if paths.is_empty() { Vec::new() } else { vec![Layer::new(1, &name, &colour, paths)] };
    Ok(Outcome::Drawn(PathDocument { layers, width: Some(w), height: Some(h), source: tag }))
}
