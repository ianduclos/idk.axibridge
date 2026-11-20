//! Frozen-geometry replay sources (the bench computes, the layer replays):
//!
//! * `territory` <- axibridge/sources/territory.py
//! * `mosca2`    <- axibridge/sources/mosca2.py
//!
//! The geometry is a clamp-and-copy; most of the port is the params
//! validation, which must reject exactly what Pydantic rejects (bounds, string
//! lengths, `extra="forbid"`, list lengths, the mosca2 geometry budget).

use serde_json::{json, Value};

use crate::geom::{Layer, Path, PathDocument, Pt};
use crate::params::{as_list, float_bounded, ge_le, Bounds, FromParams, Params};
use crate::pyfloat::{max, min};
use crate::registry::SourceModule;

const BED_WIDTH: f64 = 300.0;
const BED_HEIGHT: f64 = 218.0;

/// `list[list[tuple[float, float]]]`, each coordinate optionally bounded.
fn strokes(name: &str, v: Option<&Value>, bx: Bounds, by: Bounds) -> Result<Vec<Vec<Pt>>, String> {
    let Some(v) = v else { return Ok(Vec::new()) };
    as_list(name, v)?
        .iter()
        .map(|s| {
            as_list(name, s)?
                .iter()
                .map(|p| {
                    let pt = as_list(name, p)?;
                    if pt.len() != 2 {
                        return Err(format!("{name}: a point needs 2 items, got {}", pt.len()));
                    }
                    Ok((float_bounded(name, &pt[0], bx)?, float_bounded(name, &pt[1], by)?))
                })
                .collect()
        })
        .collect()
}

// ---------------------------------------------------------------------------
// territory
// ---------------------------------------------------------------------------

const TERRITORY_MAX_POINTS: i64 = 250_000;

pub struct TerritoryParams {
    pub strokes: Vec<Vec<Pt>>,
}

/// `TerritoryRecipe` (extra="ignore", `cont` accepts the alias "continue"):
/// validated only; the geometry never reads it.
fn territory_recipe(r: &mut Params) -> Result<(), String> {
    r.int("seed", 22, ge_le(1.0, 999_999.0))?;
    r.float("complexity", 0.5, ge_le(0.0, 1.0))?;
    r.float("drift", 0.6, ge_le(0.2, 1.0))?;
    r.float("band", 1.0, ge_le(0.5, 2.0))?;
    r.float("chaos", 0.5, ge_le(0.0, 1.0))?;
    r.float("accents", 0.5, ge_le(0.0, 1.0))?;
    r.float("bridges", 0.5, ge_le(0.0, 1.0))?;
    r.float("history", 0.6, ge_le(0.0, 1.0))?;
    r.float("density", 0.0, ge_le(0.0, 1.5))?;
    r.float_aliased("cont", "continue", 0.5, ge_le(0.0, 2.0))?;
    r.float("cover", 0.45, ge_le(0.0, 1.0))?;
    r.float("planes", 0.15, ge_le(0.0, 1.0))?;
    r.float("mutate", 1.0, ge_le(0.0, 1.5))?;
    r.float("slash", 0.5, ge_le(0.0, 2.0))?;
    r.float("surprise", 0.5, ge_le(0.0, 2.0))?;
    r.float_int_default("ink", 40, ge_le(5.0, 100.0))?;
    r.choice("fill", "grown", &["grown", "v8"])?;
    Ok(())
}

impl FromParams for TerritoryParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        let default_recipe = json!({"seed": 22, "complexity": 0.5, "drift": 0.6, "band": 1.0,
            "chaos": 0.5, "accents": 0.5, "bridges": 0.5, "history": 0.6, "density": 0.0,
            "cont": 0.5, "cover": 0.45, "planes": 0.15, "mutate": 1.0, "slash": 0.5,
            "surprise": 0.5, "ink": 40, "fill": "grown"});
        let mut rec = r.model("recipe", default_recipe)?;
        territory_recipe(&mut rec)?;
        let raw = r.raw("strokes", "list", json!([]));
        let strokes = strokes("strokes", raw, crate::params::NONE, crate::params::NONE)?;
        r.str_len("engine", Some(""), 0, 40)?;
        Ok(TerritoryParams { strokes })
    }
}

pub struct Territory;

impl SourceModule for Territory {
    type P = TerritoryParams;
    const ID: &'static str = "territory";

    fn generate(p: &TerritoryParams) -> PathDocument {
        // _frozen_paths
        let mut paths = Vec::new();
        let mut budget = TERRITORY_MAX_POINTS;
        for stroke in &p.strokes {
            if budget <= 0 {
                break;
            }
            let take = std::cmp::min(stroke.len(), budget as usize);
            let pts: Vec<Pt> = stroke[..take]
                .iter()
                .map(|&(x, y)| (min(max(x, 0.0), BED_WIDTH), min(max(y, 0.0), BED_HEIGHT)))
                .collect();
            budget -= pts.len() as i64;
            if pts.len() >= 2 {
                paths.push(Path::open(pts));
            }
        }
        let layers = if paths.is_empty() { vec![] } else { vec![Layer::new(1, "Territory", "#0066cc", paths)] };
        PathDocument { layers, width: Some(BED_WIDTH), height: Some(BED_HEIGHT), source: "territory".into() }
    }
}

// ---------------------------------------------------------------------------
// mosca2
// ---------------------------------------------------------------------------

const MOSCA_MAX_STROKES: usize = 50_000;
const MOSCA_MAX_POINTS: usize = 500_000;
const X_BOUNDS: Bounds = ge_le(0.0, BED_WIDTH);
const Y_BOUNDS: Bounds = ge_le(0.0, BED_HEIGHT);

pub struct MoscaPart {
    pub label: String,
    pub visible: bool,
    pub strokes: Vec<Vec<Pt>>,
}

pub struct Mosca2Params {
    pub parts: Vec<MoscaPart>,
}

fn obj<'v>(name: &str, v: &'v Value) -> Result<&'v Value, String> {
    if v.is_object() { Ok(v) } else { Err(format!("{name}: not an object: {v}")) }
}

/// `RunSettings` (extra="forbid")
fn run_settings(r: &mut Params) -> Result<(), String> {
    r.int("seed", 31, ge_le(1.0, 999_999.0))?;
    r.float("duration_s", 6.0, ge_le(1.0, 12.0))?;
    r.float("gesture_scale", 1.0, ge_le(0.5, 2.0))?;
    r.float("contact_hz", 25.0, ge_le(0.0, 100.0))?;
    r.float("start_x", 150.0, ge_le(2.0, 298.0))?;
    r.float("start_y", 109.0, ge_le(2.0, 216.0))?;
    r.float("heading_deg", 0.0, ge_le(-180.0, 180.0))?;
    r.forbid_extra()
}

fn default_settings() -> Value {
    json!({"seed": 31, "duration_s": 6.0, "gesture_scale": 1.0, "contact_hz": 25.0,
           "start_x": 150.0, "start_y": 109.0, "heading_deg": 0.0})
}

fn part(v: &Value) -> Result<MoscaPart, String> {
    let mut r = Params::new(obj("part", v)?)?;
    r.str_len("id", None, 1, 80)?;
    let label = r.str_len("label", None, 0, 120)?;
    r.choice_required("kind", &["territory", "flowing", "response"])?;
    let visible = r.bool("visible", true)?;
    let raw = r.raw("strokes", "list", json!([]));
    let strokes = strokes("strokes", raw, X_BOUNDS, Y_BOUNDS)?;
    r.str_len("provenance", Some(""), 0, 1000)?;
    r.forbid_extra()?;
    Ok(MoscaPart { label, visible, strokes })
}

fn event(v: &Value) -> Result<(), String> {
    let mut r = Params::new(obj("event", v)?)?;
    r.float_required("t_ms", ge_le(0.0, 12_000.0))?;
    r.str_len("kind", None, 0, 40)?;
    r.str_len("detail", Some(""), 0, 200)?;
    r.forbid_extra()
}

/// -> (before, added)
fn history(v: &Value) -> Result<(Vec<Vec<Pt>>, Vec<Vec<Pt>>), String> {
    let mut r = Params::new(obj("history", v)?)?;
    r.str_len("id", None, 1, 80)?;
    r.str_len("label", None, 0, 120)?;
    let raw = r.raw("before", "list", json!([]));
    let before = strokes("before", raw, X_BOUNDS, Y_BOUNDS)?;
    let raw = r.raw("added", "list", json!([]));
    let added = strokes("added", raw, X_BOUNDS, Y_BOUNDS)?;
    let mut s = r.model("settings", default_settings())?;
    run_settings(&mut s)?;
    r.str_len("summary", Some(""), 0, 1000)?;
    r.str_len("provenance", Some(""), 0, 10_000)?;
    if let Some(ev) = r.raw("events", "list", json!([])) {
        let ev = as_list("events", ev)?;
        if ev.len() > 2000 {
            return Err("events: at most 2000 items".into());
        }
        for e in ev {
            event(e)?;
        }
    }
    r.forbid_extra()?;
    Ok((before, added))
}

impl FromParams for Mosca2Params {
    fn read(r: &mut Params) -> Result<Self, String> {
        let parts = match r.raw("parts", "list", json!([])) {
            None => Vec::new(),
            Some(v) => {
                let l = as_list("parts", v)?;
                if l.len() > 32 {
                    return Err("parts: at most 32 items".into());
                }
                l.iter().map(part).collect::<Result<Vec<_>, _>>()?
            }
        };
        let hist = match r.raw("history", "list", json!([])) {
            None => Vec::new(),
            Some(v) => {
                let l = as_list("history", v)?;
                if l.len() > 12 {
                    return Err("history: at most 12 items".into());
                }
                l.iter().map(history).collect::<Result<Vec<_>, _>>()?
            }
        };
        let mut s = r.model("settings", default_settings())?;
        run_settings(&mut s)?;
        r.choice("engine", "mosca2-v1", &["mosca2-v1"])?;
        r.forbid_extra()?;
        // check_geometry_budget: parts' strokes, then each record's before, added
        let mut n_strokes = 0usize;
        let mut n_points = 0usize;
        let groups = parts.iter().map(|p| &p.strokes)
            .chain(hist.iter().flat_map(|(b, a)| [b, a]));
        for g in groups {
            n_strokes += g.len();
            if n_strokes > MOSCA_MAX_STROKES {
                return Err(format!("stroke budget exceeded ({MOSCA_MAX_STROKES})"));
            }
            n_points += g.iter().map(Vec::len).sum::<usize>();
            if n_points > MOSCA_MAX_POINTS {
                return Err(format!("point budget exceeded ({MOSCA_MAX_POINTS})"));
            }
        }
        Ok(Mosca2Params { parts })
    }
}

pub struct Mosca2;

impl SourceModule for Mosca2 {
    type P = Mosca2Params;
    const ID: &'static str = "mosca2";

    fn generate(p: &Mosca2Params) -> PathDocument {
        let mut layers: Vec<Layer> = Vec::new();
        for part in &p.parts {
            if !part.visible {
                continue;
            }
            let paths = part.strokes.iter().filter(|s| !s.is_empty()).map(|s| Path::open(s.clone())).collect();
            let id = layers.len() as i64 + 1;
            layers.push(Layer { id, name: part.label.clone(), color: "#0066cc".into(), paths });
        }
        PathDocument { layers, width: Some(BED_WIDTH), height: Some(BED_HEIGHT), source: "mosca2".into() }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn territory_clamps_and_budgets() {
        let p = TerritoryParams::from_json(&json!({"strokes": [[[-1, 5], [400, 300]], [[1, 1]]],
                                                   "recipe": {"continue": 1.5, "zzz": 1}})).unwrap();
        let d = Territory::generate(&p);
        assert_eq!(d.layers[0].paths.len(), 1);
        assert_eq!(d.layers[0].paths[0].points, vec![(0.0, 5.0), (300.0, 218.0)]);
        assert!(TerritoryParams::from_json(&json!({"recipe": {"continue": 3}})).is_err());
        assert!(TerritoryParams::from_json(&json!({"engine": "x".repeat(41)})).is_err());
    }

    #[test]
    fn mosca2_validation() {
        let ok = json!({"parts": [{"id": "a", "label": "L", "kind": "flowing",
                                   "strokes": [[[1, 2], [3, 4]], []]}]});
        let d = Mosca2::generate(&Mosca2Params::from_json(&ok).unwrap());
        assert_eq!(d.layers[0].paths.len(), 1);
        assert!(Mosca2Params::from_json(&json!({"zzz": 1})).is_err());
        assert!(Mosca2Params::from_json(&json!({"parts": [{"id": "", "label": "L", "kind": "flowing"}]})).is_err());
        assert!(Mosca2Params::from_json(&json!({"parts": [{"id": "a", "label": "L", "kind": "flowing",
                                                           "strokes": [[[301, 2]]]}]})).is_err());
    }
}
