//! Territory: the meander drawing engine of the Territory bench, ported from
//! `axibridge/static/js/territory/engine.js` (generated from `tools/territory-prototype`,
//! Version 10). The JS engine stays the reference; `parity/territory.py` runs both on fixed
//! seeds across the dials and both fills and compares the strokes.
//!
//! Only what the bench reaches is ported: `randomSheet(seed)`, then
//! `runTerritory(cores, {BASE, dials, camps}, seed, 'reversed')` with `render: 'meander'`
//! (the v2 fields, the meander M1-M3 passes, round 3, and the density pass with the grown
//! field). The organic, volume and v5 renders, the found window and the metrics are not.
//!
//! Not bit-identical, and why:
//! * `Math.pow` (V8's differs from fdlibm by one ulp on ~4.7 % of inputs; see `jsmath`). The
//!   engine calls it ~20,000 times on a dense sheet, mostly compared against random draws or
//!   fed into widths, so a one-ulp difference only rarely changes a branch.
//! * Everything else is meant to be the same operation in the same order: V8's fdlibm `exp`,
//!   `log`, `atan2`, `sin`, `cos`, `tanh` and its `Math.hypot`, Float32Array stores rounded
//!   to f32, V8's sort for comparators that are not consistent.
//!
//! The kept layer is unchanged: the `territory` source replays strokes simplified at 0.05 mm
//! and rounded to 0.01 mm ([`kept_strokes`]), with the recipe.

pub mod base;
mod bridges;
mod bundle;
mod channels;
mod density;
mod draw;

use base::P2;
use serde_json::Value;

/// The bench's dials (`TerritoryRecipe`); `planes` and `mutate` absent = the Version 8 fill.
#[derive(Clone, Debug)]
pub struct Recipe {
    pub seed: f64,
    pub complexity: f64,
    pub drift: f64,
    pub band: f64,
    pub chaos: f64,
    pub accents: f64,
    pub bridges: f64,
    pub history: f64,
    pub density: f64,
    pub cont: f64,
    pub cover: f64,
    pub planes: f64,
    pub mutate: f64,
    pub slash: f64,
    pub surprise: f64,
    pub ink: f64,
    /// `grown` (Version 10) or `v8` (the Version 8 planes: no planes / mutate keys).
    pub v8: bool,
}

impl Default for Recipe {
    fn default() -> Self {
        Recipe {
            seed: 22.0,
            complexity: 0.5,
            drift: 0.6,
            band: 1.0,
            chaos: 0.5,
            accents: 0.5,
            bridges: 0.5,
            history: 0.6,
            density: 0.0,
            cont: 0.5,
            cover: 0.45,
            planes: 0.15,
            mutate: 1.0,
            slash: 0.5,
            surprise: 0.5,
            ink: 40.0,
            v8: false,
        }
    }
}

/// A dial: its key, label, range and the range Surprise draws from (the bench's `DIALS`).
pub struct Dial {
    pub key: &'static str,
    pub label: &'static str,
    pub lo: f64,
    pub hi: f64,
    pub rand: (f64, f64),
    pub note: &'static str,
    /// Only with density > 0 (the "sub" group of the web bench).
    pub sub: bool,
}

pub const DIALS: [Dial; 15] = [
    Dial { key: "complexity", label: "Complexity", lo: 0.0, hi: 1.0, rand: (0.2, 0.9), note: "How many channels, and whether a second river crosses the first.", sub: false },
    Dial { key: "drift", label: "Drift", lo: 0.2, hi: 1.0, rand: (0.35, 0.9), note: "How far the bends migrate from where they started.", sub: false },
    Dial { key: "band", label: "Band", lo: 0.5, hi: 2.0, rand: (0.7, 1.5), note: "Width of the strand bundles; low is nearly single lines.", sub: false },
    Dial { key: "chaos", label: "Chaos", lo: 0.0, hi: 1.0, rand: (0.2, 0.8), note: "Tangles and searching passes, kept to a few places.", sub: false },
    Dial { key: "accents", label: "Accents", lo: 0.0, hi: 1.0, rand: (0.2, 0.9), note: "Tight stated arcs beside sharp bends and next to the chaos.", sub: false },
    Dial { key: "bridges", label: "Bridges", lo: 0.0, hi: 1.0, rand: (0.2, 0.9), note: "Curves that join lines where they cross or nearly meet.", sub: false },
    Dial { key: "history", label: "History", lo: 0.0, hi: 1.0, rand: (0.3, 0.9), note: "Traces of where a channel used to be.", sub: false },
    Dial { key: "density", label: "Density", lo: 0.0, hi: 1.5, rand: (0.3, 1.2), note: "How busy the sheet gets. 0 is the calm drawing; past 1 is over.", sub: false },
    Dial { key: "continue", label: "Continue", lo: 0.0, hi: 2.0, rand: (0.2, 1.6), note: "Bands run past their ends and cross the sheet as ribbons.", sub: true },
    Dial { key: "cover", label: "Cover", lo: 0.0, hi: 1.0, rand: (0.3, 0.55), note: "How much of the ground gets filled; some voids stay dark.", sub: true },
    Dial { key: "planes", label: "Planes", lo: 0.0, hi: 1.0, rand: (0.0, 0.6), note: "0: fields grow out of the lines. Higher: brushed planes.", sub: true },
    Dial { key: "mutate", label: "Mutate", lo: 0.0, hi: 1.5, rand: (0.3, 1.3), note: "Changes inside the grown fields, passed on echo to echo.", sub: true },
    Dial { key: "slash", label: "Slash", lo: 0.0, hi: 2.0, rand: (0.0, 1.6), note: "Straight cuts and shard wedges across the forms.", sub: true },
    Dial { key: "surprise", label: "Surprise", lo: 0.0, hi: 2.0, rand: (0.0, 1.6), note: "A region in another register; past 1.3 there are two.", sub: true },
    Dial { key: "ink", label: "Ink limit (m)", lo: 5.0, hi: 100.0, rand: (20.0, 80.0), note: "Most ink the sheet may use.", sub: true },
];

impl Recipe {
    pub fn get(&self, key: &str) -> f64 {
        match key {
            "seed" => self.seed,
            "complexity" => self.complexity,
            "drift" => self.drift,
            "band" => self.band,
            "chaos" => self.chaos,
            "accents" => self.accents,
            "bridges" => self.bridges,
            "history" => self.history,
            "density" => self.density,
            "continue" | "cont" => self.cont,
            "cover" => self.cover,
            "planes" => self.planes,
            "mutate" => self.mutate,
            "slash" => self.slash,
            "surprise" => self.surprise,
            "ink" => self.ink,
            _ => f64::NAN,
        }
    }

    pub fn set(&mut self, key: &str, v: f64) {
        match key {
            "seed" => self.seed = v,
            "complexity" => self.complexity = v,
            "drift" => self.drift = v,
            "band" => self.band = v,
            "chaos" => self.chaos = v,
            "accents" => self.accents = v,
            "bridges" => self.bridges = v,
            "history" => self.history = v,
            "density" => self.density = v,
            "continue" | "cont" => self.cont = v,
            "cover" => self.cover = v,
            "planes" => self.planes = v,
            "mutate" => self.mutate = v,
            "slash" => self.slash = v,
            "surprise" => self.surprise = v,
            "ink" => self.ink = v,
            _ => {}
        }
    }

    /// From the stored `recipe` (TerritoryRecipe's JSON: `continue` or `cont`, `fill`).
    pub fn from_json(v: &Value) -> Recipe {
        let mut r = Recipe::default();
        if let Some(o) = v.as_object() {
            for (k, x) in o {
                if let Some(f) = x.as_f64() {
                    r.set(k, f);
                }
            }
            r.v8 = o.get("fill").and_then(Value::as_str) == Some("v8");
        }
        r
    }

    /// The stored `recipe`: seed, every dial, `fill`.
    pub fn to_json(&self) -> Value {
        let mut o = serde_json::Map::new();
        o.insert("seed".into(), Value::from(self.seed as i64));
        for d in DIALS.iter() {
            o.insert(d.key.into(), serde_json::json!(self.get(d.key)));
        }
        o.insert("fill".into(), Value::from(if self.v8 { "v8" } else { "grown" }));
        Value::Object(o)
    }
}

/// The parameters the meander code reads (`expandMacros({...MEANDER_DEFAULTS, ...prm})`).
pub struct Prm {
    pub channels: f64,
    pub drift: f64,
    pub band: f64,
    pub history: f64,
    pub activity: f64,
    pub events: f64,
    pub hetero: f64,
    pub search: f64,
    pub tangle: f64,
    pub work: f64,
    pub graft: f64,
    pub complexity: f64,
    pub chaos: f64,
    pub accents: f64,
    pub bridges: f64,
    pub density: f64,
    pub cont: f64,
    pub cover: f64,
    pub planes: Option<f64>,
    pub mutate: Option<f64>,
    pub slash: f64,
    pub surprise: f64,
    pub ink: f64,
}

impl Prm {
    fn of(r: &Recipe) -> Prm {
        let h = base::clamp(r.chaos, 0.0, 1.0);
        Prm {
            channels: crate::jsmath::round(5.0 + 6.0 * base::clamp(r.complexity, 0.0, 1.0)),
            drift: r.drift,
            band: r.band,
            history: r.history,
            activity: 0.9,
            events: crate::jsmath::round(4.0 * h),
            hetero: 1.2 * h,
            search: 2.0 * h,
            tangle: crate::jsmath::min(1.0, 2.0 * h),
            work: 0.5,
            graft: 0.5,
            complexity: r.complexity,
            chaos: r.chaos,
            accents: r.accents,
            bridges: r.bridges,
            density: r.density,
            cont: r.cont,
            cover: r.cover,
            planes: (!r.v8).then_some(r.planes),
            mutate: (!r.v8).then_some(r.mutate),
            slash: r.slash,
            surprise: r.surprise,
            ink: r.ink,
        }
    }
}

/// The drawing of a recipe: every stroke with two or more points, in the engine's order, in
/// millimetres on the 300 x 218 bed (the worker's `lines.flatMap(l => l.strokes)`).
pub fn run(r: &Recipe) -> Vec<Vec<P2>> {
    let seed = r.seed;
    let (raw, camps) = base::random_sheet(seed);
    let (t, _cores) = base::territory(&raw, camps.max(2), seed, 15.0, 0.7, 0.03, 0.15);
    let prm = Prm::of(r);
    let mut m = draw::meander(&t, &prm);
    if prm.density > 0.0 {
        density::density_pass(seed, &prm, &mut m);
    }
    m.out.into_iter().flat_map(|l| l.strokes).filter(|s| s.len() > 1).collect()
}

/// Ink length of a drawing, mm.
pub fn ink_mm(strokes: &[Vec<P2>]) -> f64 {
    strokes.iter().map(|s| base::poly_len(s)).sum()
}

/// What Keep stores (`territoryStrokes`): each stroke as Float32 (the worker packs them so),
/// simplified at `tol` mm (Ramer-Douglas-Peucker), rounded to 0.01 mm, two points or more.
pub fn kept_strokes(strokes: &[Vec<P2>], tol: f64) -> Vec<Vec<P2>> {
    let mut out = Vec::new();
    for s in strokes {
        let pts: Vec<P2> = s.iter().map(|p| [p[0] as f32 as f64, p[1] as f32 as f64]).collect();
        let kept = rdp(&pts, tol);
        let r: Vec<P2> = kept.iter().map(|p| [crate::jsmath::round(p[0] * 100.0) / 100.0, crate::jsmath::round(p[1] * 100.0) / 100.0]).collect();
        if r.len() > 1 {
            out.push(r);
        }
    }
    out
}

fn rdp(pts: &[P2], tol: f64) -> Vec<P2> {
    if pts.len() < 3 {
        return pts.to_vec();
    }
    let mut keep = vec![false; pts.len()];
    keep[0] = true;
    keep[pts.len() - 1] = true;
    let mut stack = vec![(0usize, pts.len() - 1)];
    while let Some((a, b)) = stack.pop() {
        let (mut idx, mut dmax) = (0usize, tol);
        let ([ax, ay], [bx, by]) = (pts[a], pts[b]);
        let (dx, dy) = (bx - ax, by - ay);
        let l = crate::jsmath::hypot(dx, dy);
        let l = if l == 0.0 || l.is_nan() { 1e-9 } else { l };
        for i in a + 1..b {
            let d = ((pts[i][0] - ax) * dy - (pts[i][1] - ay) * dx).abs() / l;
            if d > dmax {
                dmax = d;
                idx = i;
            }
        }
        if idx > 0 {
            keep[idx] = true;
            stack.push((a, idx));
            stack.push((idx, b));
        }
    }
    pts.iter().zip(keep).filter(|(_, k)| *k).map(|(p, _)| *p).collect()
}
