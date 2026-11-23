//! `kit/sampler.py` (research commit c712045): the Sampler study's combination sampler (round 10
//! `combo_search`'s sampling only): `library_pools`, `sample_recipe` (heavy voice, its weight, its
//! renderer; the wire; an optional measurement or third dance voice; an optional scatter), `repair`,
//! `summarize`, `tidy` (`clean`), `sample`; and `studies.sample_key`. It makes a kit recipe; the kit
//! draws it.
//!
//! Draw order is Python's: dict literals evaluate their values left to right, `_pick` without `p`
//! is `choice(len)` (a bounded integer), with `p` the probabilities as given (numpy normalises the
//! cdf), `rng.choice(pool, size=n, replace=False)` Floyd's algorithm. Checked against
//! `sampler.sample` recipe for recipe (`parity/gesture.py --sampler`).

use serde_json::{json, Map, Value};

use super::library::FrozenLibrary;
use super::nprandom::Rng;
use crate::pyfloat;

const HEAVY_HANDS: [&str; 13] = ["hokusai", "nastaliq", "shikasta", "matisse", "ingres", "marden", "meander69", "dance_fluidity",
                                 "dance_levitation", "dance_staccato", "mime_mantis", "mime_dragon", "mime_roadrunner"];
const WIRE_HANDS: [&str; 13] = ["bubble", "polygon_walk", "aaron", "lichtenberg", "molnar_letters", "meander69", "mime_roadrunner",
                                "mime_monkey_hands", "mime_prairiedog", "mime_penguin", "dance_particles", "dance_thrusting", "marden"];
const TRAILS: [&str; 9] = ["dragon", "hummingbird", "levitation", "mantis", "outofbalance", "particles", "penguin", "staccato", "thrusting"];
const TEMPI: [&str; 6] = ["cmu_49_10", "cmu_55_mantis", "fluidity", "levitation", "particles", "staccato"];
const MACHINES: [&str; 5] = ["compass", "ruler", "stair", "koch", "codebook"];
const CHARTS: [&str; 5] = ["kappa", "route", "phase", "atlas", "ledger"];
const STRAIGHT_MACHINES: [&str; 5] = ["compass", "ruler", "stair", "koch", "lsys"];

pub struct Pools {
    heavy: Vec<String>,
    wire: Vec<String>,
    trails: Vec<String>,
    tempi: Vec<String>,
}

/// `_generative(library, kind)`: policy generative and through the policy gate (withdrawn entries and
/// hands learned from measure-only corpus sheets are refused), sorted.
fn generative(lib: &FrozenLibrary, kind: &str) -> Result<Vec<String>, String> {
    let mut out = Vec::new();
    for id in lib.ids(kind) {
        let e = lib.entry(kind, &id)?;
        if e["policy"].as_str() != Some("generative") || lib.check_generate(&e).is_err() {
            continue;
        }
        out.push(id);
    }
    out.sort();
    Ok(out)
}

/// `library_pools(library)`.
pub fn library_pools(lib: &FrozenLibrary) -> Result<Pools, String> {
    let hands = generative(lib, "hand")?;
    let known = |h: &str| HEAVY_HANDS.contains(&h) || WIRE_HANDS.contains(&h);
    let extra: Vec<String> = hands.iter().filter(|h| !known(h)).cloned().collect();
    let keep = |pri: &[&str]| -> Vec<String> {
        pri.iter().filter(|h| hands.iter().any(|x| x == *h)).map(|s| s.to_string()).chain(extra.iter().cloned()).collect()
    };
    let order = |pri: &[&str], have: Vec<String>| -> Vec<String> {
        pri.iter().filter(|t| have.iter().any(|x| x == *t)).map(|s| s.to_string())
            .chain(have.iter().filter(|t| !pri.contains(&t.as_str())).cloned()).collect()
    };
    Ok(Pools { heavy: keep(&HEAVY_HANDS), wire: keep(&WIRE_HANDS), trails: order(&TRAILS, generative(lib, "dance_trail")?),
               tempi: order(&TEMPI, generative(lib, "tempo")?) })
}

fn r(rng: &mut Rng, lo: f64, hi: f64, nd: usize) -> f64 {
    pyfloat::round_ndigits(rng.uniform(lo, hi), nd)
}

fn pick<'a, T: Clone>(rng: &mut Rng, seq: &'a [T], p: Option<&[f64]>) -> T {
    let i = match p {
        Some(p) => rng.choice_p(p),
        None => rng.integers(seq.len() as u64) as usize,
    };
    seq[i].clone()
}

fn hands_of(part: &Value) -> Vec<String> {
    let v = &part["voice"];
    let mut out: Vec<String> = v.get("hands").and_then(Value::as_array).map(|a| a.iter().filter_map(|h| h.as_str().map(str::to_string)).collect())
        .unwrap_or_default();
    if let Some(h) = v.get("hand").and_then(Value::as_str) {
        if !h.is_empty() && !out.iter().any(|x| x == h) {
            out.push(h.to_string());
        }
    }
    out
}

fn sample_heavy_voice(rng: &mut Rng, avoid: &[String], pools: &Pools) -> Result<Value, String> {
    let pool: Vec<String> = pools.heavy.iter().filter(|h| !avoid.contains(h)).cloned().collect();
    let kind = pick(rng, &["drift", "hand", "dance"], Some(&[0.55, 0.25, 0.20]));
    Ok(match kind {
        "drift" => {
            let n = [2, 3][rng.choice_p(&[0.6, 0.4])];
            let idx = rng.choice_noreplace(pool.len(), n)?;
            let hands: Vec<String> = idx.iter().map(|&i| pool[i].clone()).collect();
            let blend = pick(rng, &["interp", "mixture"], Some(&[0.6, 0.4]));
            let length = r(rng, 2.5, 5.5, 1);
            let joins = pick(rng, &["smooth", "chain"], None);
            json!({"id": "drift", "hands": hands, "blend": blend, "length": length, "joins": joins})
        }
        "hand" => {
            let hand = pick(rng, &pool, None);
            let length = r(rng, 2.5, 5.5, 1);
            let joins = pick(rng, &["smooth", "chain"], None);
            json!({"id": "hand", "hand": hand, "length": length, "joins": joins})
        }
        _ => {
            let trail = pick(rng, &pools.trails, None);
            let eff = pick(rng, &["hands", "all", "lhand", "hands+head"], None);
            let t0 = r(rng, 0.0, 20.0, 1);
            let sec = r(rng, 5.0, 14.0, 1);
            json!({"id": "dance", "trail": trail, "effectors": eff, "t0": t0, "seconds": sec, "cut": "phrase"})
        }
    })
}

fn sample_weight(rng: &mut Rng, voice: &Value, pools: &Pools) -> Vec<Value> {
    let mut opts = vec!["field", "timing", "prosody"];
    if voice["id"] == "dance" {
        opts.push("own_tempo");
    }
    let w: Vec<f64> = opts.iter().map(|o| match *o { "field" => 0.35, "timing" => 0.3, "prosody" => 0.25, _ => 0.3 }).collect();
    let s = super::npmath::sum(&w);
    let p: Vec<f64> = w.iter().map(|x| x / s).collect();
    let kind = opts[rng.choice_p(&p)];
    match kind {
        "field" => {
            let ww = r(rng, 2.0, 4.0, 1);
            let m = r(rng, 5.0, 9.0, 1);
            let preset = pick(rng, &["noise", "noise", "noise", "radial", "bands"], None);
            let scale = r(rng, 0.08, 0.3, 2);
            let amount = r(rng, 0.5, 1.0, 2);
            vec![json!({"id": "constant", "r": null, "W": ww, "M": m}), json!({"id": "field", "preset": preset, "scale": scale, "amount": amount})]
        }
        "timing" => {
            let tempo = pick(rng, &pools.tempi, None);
            let amount = r(rng, 0.6, 1.2, 2);
            let mw = r(rng, 4.0, 9.0, 1);
            vec![json!({"id": "timing", "tempo": tempo, "amount": amount, "mass_width": mw})]
        }
        "prosody" => {
            let c = r(rng, 0.3, 1.0, 2);
            let d = r(rng, 0.5, 2.0, 2);
            let ww = r(rng, 2.0, 3.5, 1);
            let m = r(rng, 4.0, 8.0, 1);
            vec![json!({"id": "prosody", "rhythm": "event", "unit": "pulse", "contrast": c, "density": d, "W": ww, "M": m})]
        }
        _ => {
            let a = r(rng, 0.7, 1.3, 2);
            let beads = pick(rng, &["pauses", "dwell"], None);
            let mw = r(rng, 2.0, 5.0, 1);
            vec![json!({"id": "own_tempo", "amount": a, "beads": beads, "mass_width": mw})]
        }
    }
}

fn sample_heavy_renderer(rng: &mut Rng) -> Value {
    let u = rng.random();
    if u < 0.07 {
        return json!({"id": "restate", "copies": rng.integers_range(3, 9), "pen": 0.35});
    }
    if u < 0.12 {
        return json!({"id": "coil", "rings": rng.integers_range(3, 8), "pen": 0.35});
    }
    let style = pick(rng, &["c", "e", "c+e", "b+", "a"], Some(&[0.3, 0.3, 0.2, 0.1, 0.1]));
    json!({"id": "nib", "style": style, "pen": 0.4})
}

fn sample_heavy(rng: &mut Rng, pools: &Pools) -> Result<Value, String> {
    let mut v = sample_heavy_voice(rng, &[], pools)?;
    let mut mods = sample_weight(rng, &v, pools);
    if mods[0]["id"] == "prosody" && v["id"] == "drift" {
        v["id"] = "drift_tokens".into();
    }
    let vid = v["id"].as_str().unwrap().to_string();
    if ["drift", "drift_tokens", "hand"].contains(&vid.as_str()) && rng.random() < 0.15 {
        let a = pick(rng, &["ruler", "stair", "compass"], None);
        let share = r(rng, 0.1, 0.3, 2);
        let stretch = r(rng, 10.0, 30.0, 1);
        mods.insert(0, json!({"id": "handover", "a": a, "b": "none", "share": share, "stretch": stretch}));
    }
    let rd = sample_heavy_renderer(rng);
    Ok(json!({"label": "heavy", "voice": v, "modulators": mods, "renderer": rd}))
}

fn sample_wire(rng: &mut Rng, avoid: &[String], pools: &Pools) -> Value {
    let kind = pick(rng, &["hand", "machine", "dance"], Some(&[0.5, 0.25, 0.25]));
    let pool: Vec<String> = pools.wire.iter().filter(|h| !avoid.contains(h)).cloned().collect();
    let v = match kind {
        "hand" => {
            let hand = pick(rng, &pool, None);
            let length = r(rng, 2.5, 5.0, 1);
            let joins = pick(rng, &["chain", "smooth"], None);
            json!({"id": "hand", "hand": hand, "length": length, "joins": joins})
        }
        "machine" => {
            let g = pick(rng, &MACHINES, None);
            let both: Vec<String> = pools.heavy.iter().chain(pools.wire.iter()).filter(|h| !avoid.contains(h)).cloned().collect();
            let hand = pick(rng, &both, None);
            let length = r(rng, 2.0, 4.5, 1);
            json!({"id": "machine", "grammar": g, "hand": hand, "length": length})
        }
        _ => {
            let trail = pick(rng, &pools.trails, None);
            let eff = pick(rng, &["hands", "all", "rhand", "head"], None);
            let t0 = r(rng, 0.0, 20.0, 1);
            let sec = r(rng, 5.0, 15.0, 1);
            json!({"id": "dance", "trail": trail, "effectors": eff, "t0": t0, "seconds": sec, "cut": "phrase"})
        }
    };
    let pen = r(rng, 0.2, 0.35, 2);
    json!({"label": "wire", "voice": v, "modulators": [{"id": "wire"}], "renderer": {"id": "wire", "pen": pen}})
}

fn sample_measure(rng: &mut Rng) -> Value {
    let chart = pick(rng, &CHARTS, None);
    let layout = pick(rng, &["shadow", "right", "below"], Some(&[0.4, 0.3, 0.3]));
    let drawn_by = pick(rng, &[Value::Null, Value::from("matisse"), Value::from("hokusai")], Some(&[0.6, 0.2, 0.2]));
    let split = r(rng, 0.3, 0.45, 2);
    let gap = r(rng, 0.8, 2.5, 2);
    let gain = r(rng, 2.0, 6.0, 2);
    json!({"id": "annotate", "chart": chart, "layout": layout, "drawn_by": drawn_by, "split": split, "gap": gap, "gain": gain})
}

fn repair(mut rec: Value, pools: &Pools) -> Result<Value, String> {
    let parts = rec["parts"].as_array_mut().unwrap();
    if parts.len() < 2 {
        return Ok(rec);
    }
    let heavy = hands_of(&parts[0]);
    for part in parts[1..].iter_mut() {
        let v = &mut part["voice"];
        if let Some(h) = v.get("hand").and_then(Value::as_str) {
            if heavy.iter().any(|x| x == h) {
                let nh = pools.wire.iter().find(|w| !heavy.contains(w)).ok_or("sampler: StopIteration")?;
                v["hand"] = nh.clone().into();
            }
        }
    }
    Ok(rec)
}

/// `summarize(recipe)`: one line per recipe.
pub fn summarize(rec: &Value) -> String {
    let mut bits = Vec::new();
    for part in rec["parts"].as_array().unwrap() {
        let v = &part["voice"];
        let id = v["id"].as_str().unwrap_or("");
        let mut s = match id {
            "drift" | "drift_tokens" => {
                let hs: Vec<&str> = v["hands"].as_array().unwrap().iter().filter_map(Value::as_str).collect();
                hs.join(">") + if v.get("blend").and_then(Value::as_str) == Some("interp") { "~" } else { "" }
            }
            "hand" => v["hand"].as_str().unwrap().to_string(),
            "machine" => format!("{}({})", v["grammar"].as_str().unwrap(), v["hand"].as_str().unwrap()),
            "dance" => format!("dance:{}/{}", v["trail"].as_str().unwrap(), v.get("effectors").and_then(Value::as_str).unwrap_or("all")),
            other => other.to_string(),
        };
        if v.get("joins").and_then(Value::as_str) == Some("chain") {
            s.push_str("[ch]");
        }
        let mut mods = Vec::new();
        for m in part.get("modulators").and_then(Value::as_array).cloned().unwrap_or_default() {
            match m["id"].as_str().unwrap() {
                "wire" | "constant" => continue,
                "timing" => mods.push(format!("t:{}", py_str(m.get("tempo")))),
                "field" => mods.push(format!("f:{}", m.get("preset").and_then(Value::as_str).unwrap_or("noise"))),
                "annotate" => mods.push(format!("+{}/{}", py_str(m.get("chart")), py_str(m.get("layout")))),
                other => mods.push(other.to_string()),
            }
        }
        let rd = part.get("renderer").cloned().unwrap_or(json!({"id": "wire"}));
        let rid = rd["id"].as_str().unwrap();
        let rs = if rid == "nib" { format!("{rid}:{}", py_str(rd.get("style"))) } else { rid.to_string() };
        let mstr = if mods.is_empty() { String::new() } else { format!("{{{}}}", mods.join(",")) };
        bits.push(format!("{s}{mstr} {rs}"));
    }
    let arr = rec.get("arranger").and_then(|a| a["id"].as_str()).unwrap_or("single");
    (if arr != "single" { format!("[{arr}] ") } else { String::new() }) + &bits.join("  x  ")
}

/// Python's `f"{x}"` of a JSON value (a string as itself, None as "None").
fn py_str(v: Option<&Value>) -> String {
    match v {
        None | Some(Value::Null) => "None".into(),
        Some(Value::String(s)) => s.clone(),
        Some(o) => o.to_string(),
    }
}

/// `sample_recipe(rng, seed, pools, frame)` (validated by the caller).
fn sample_recipe(rng: &mut Rng, seed: i64, pools: &Pools, frame: [f64; 2]) -> Result<Value, String> {
    let mut heavy = sample_heavy(rng, pools)?;
    let wire = sample_wire(rng, &hands_of(&heavy), pools);
    let mut parts = vec![];
    let u = rng.random();
    let mut third = None;
    if u < 0.35 {
        let m = sample_measure(rng);
        heavy["modulators"].as_array_mut().unwrap().push(m);
    } else if u < 0.6 {
        let mut avoid = hands_of(&heavy);
        for h in hands_of(&wire) {
            if !avoid.contains(&h) {
                avoid.push(h);
            }
        }
        let mut t = sample_wire(rng, &avoid, pools);
        if t["voice"]["id"] != "dance" {
            let trail = pick(rng, &pools.trails, None);
            let t0 = r(rng, 0.0, 20.0, 1);
            let sec = r(rng, 5.0, 12.0, 1);
            t["voice"] = json!({"id": "dance", "trail": trail, "effectors": "hands", "t0": t0, "seconds": sec, "cut": "phrase"});
        }
        t["label"] = "dance".into();
        third = Some(t);
    }
    parts.push(heavy);
    parts.push(wire);
    if let Some(t) = third {
        parts.push(t);
    }
    let mut arranger = json!({"id": "single"});
    if rng.random() < 0.15 {
        let n = parts.len();
        let mut counts = vec![Value::from(1)];
        for _ in 0..n - 1 {
            counts.push(Value::from(rng.integers_range(2, 7)));
        }
        let mut sizes = vec![Value::from(r(rng, 0.7, 0.95, 2))];
        for _ in 0..n - 1 {
            sizes.push(Value::from(r(rng, 0.18, 0.4, 2)));
        }
        let bleed = r(rng, 0.1, 0.4, 2);
        arranger = json!({"id": "poly_scatter", "counts": counts, "sizes": sizes, "bleed": bleed});
    }
    let rec = json!({"frame": [frame[0], frame[1]], "seed": seed, "arranger": arranger, "parts": parts, "renderer": {"id": "wire", "pen": 0.4}});
    let mut rec = repair(rec, pools)?;
    let label = summarize(&rec);
    rec["label"] = label.into();
    Ok(rec)
}

/// `tidy(recipe)`: the `clean` option.
fn tidy(mut rec: Value, pools: &Pools, lib: &FrozenLibrary) -> Result<Value, String> {
    for part in rec["parts"].as_array_mut().unwrap() {
        let v = part["voice"].clone();
        if v["id"] == "machine" && v.get("grammar").and_then(Value::as_str).is_some_and(|g| STRAIGHT_MACHINES.contains(&g)) {
            part["voice"] = json!({"id": "hand", "hand": v["hand"], "length": v.get("length").cloned().unwrap_or(Value::from(3.0)), "joins": "smooth"});
        }
        let mods: Vec<Value> = part.get("modulators").and_then(Value::as_array).cloned().unwrap_or_default().into_iter().filter(|m| {
            let straight = |k: &str| m.get(k).and_then(Value::as_str).is_some_and(|g| STRAIGHT_MACHINES.contains(&g));
            !(m["id"] == "handover" && (straight("a") || straight("b")))
                && !(m["id"] == "annotate" && matches!(m.get("layout").and_then(Value::as_str), Some("right") | Some("below")))
        }).collect();
        part["modulators"] = Value::Array(mods);
    }
    if rec.get("arranger").and_then(|a| a["id"].as_str()) == Some("poly_scatter") {
        rec["arranger"] = json!({"id": "single"});
    }
    let mut rec = repair(rec, pools)?;
    let label = summarize(&rec);
    rec["label"] = label.into();
    super::kit::validate(&rec, lib)?;
    Ok(rec)
}

/// `sample(seed, library=, frame=, clean=)`: the kit recipe (not yet validated).
pub fn sample(seed: i64, lib: &FrozenLibrary, frame: [f64; 2], clean: bool) -> Result<Value, String> {
    let pools = library_pools(lib)?;
    let mut rng = Rng::from_int(seed as u128);
    let rec = sample_recipe(&mut rng, seed, &pools, frame)?;
    super::kit::validate(&rec, lib)?;
    if clean { tidy(rec, &pools, lib) } else { Ok(rec) }
}

/// `studies.sample_key(recipe)`: what a sampled recipe was sampled from, canonical JSON.
pub fn sample_key(recipe: &Map<String, Value>) -> String {
    let fr = recipe["frame"].as_array().unwrap();
    let f = |v: &Value| Value::from(v.as_f64().unwrap()).to_string();
    let mut s = String::from("{");
    if recipe.get("clean") == Some(&Value::Bool(true)) {
        s.push_str("\"clean\":true,");
    }
    s.push_str(&format!("\"frame\":[{},{}],\"seed\":{}}}", f(&fr[0]), f(&fr[1]), recipe["seed"]));
    s
}
