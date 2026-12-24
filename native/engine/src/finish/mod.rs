//! Finishes: Matter's surfaces on shapes somebody drew (docs/design/2026-12-23-finishes-bench.md). A finish is a
//! function of (outlines, params, bed): closed outlines in millimetres on the paper, read even-odd, and what comes
//! back is one list of marks per ink. Nothing is drawn outside the outlines or the bed, a pen's own width counted.
//!
//! One finish today, [`grown`] ("Grown in"). A second one is another module here and another arm in [`run`].
//!
//! Native only: no Python port exists, and it is not bit-identical to the research code it comes from
//! (`tools/matter/r22_cover_1.py` `grown`); `parity/finishes.py` compares the two by eye and by coverage.

pub mod field;
pub mod grown;

use crate::geom::Pt;
use serde_json::{json, Value};

/// The source id a kept layer carries. No Python module has it: the web app gets such a layer as frozen geometry.
pub const MODULE: &str = "finishes";
/// How many inks a finish draws with, innermost first, the edge last (also light to dark: the order they are plotted).
pub const INKS: usize = 4;

#[derive(Clone, Debug, PartialEq)]
pub struct Ink {
    pub color: String,
    /// The pen's line width, mm.
    pub width: f64,
    /// The pen of the library this row was set to, if any.
    pub pen_id: Option<String>,
}

/// A number the bench shows: its bounds, and what a value outside them is brought back to.
pub struct Dial {
    pub key: &'static str,
    pub label: &'static str,
    pub lo: f64,
    pub hi: f64,
    pub places: u32,
    pub note: &'static str,
}

/// Every numeric control of "Grown in", in the bench's order (the seed and the ink widths have bounds of their own).
pub const DIALS: [Dial; 7] = [
    Dial { key: "depth", label: "Depth", lo: 4.0, hi: 120.0, places: 0, note: "How far in the colour grows where the shape is wide, mm" },
    Dial { key: "bands", label: "Bands", lo: 0.2, hi: 0.85, places: 2, note: "Where the outer inks hand over to the inner ones: 0.2 near the edge, 0.85 near the middle" },
    Dial { key: "rim", label: "Edge ink", lo: 0.03, hi: 0.4, places: 2, note: "How far in the edge's ink reaches, as a share of the depth" },
    Dial { key: "angle", label: "Faster side", lo: 0.0, hi: 360.0, places: 0, note: "The side the colour comes in from fastest" },
    Dial { key: "lean", label: "How much", lo: 0.0, hi: 1.2, places: 2, note: "How much faster that side is, and how much the speed wanders along the edge; 0 is even all round" },
    Dial { key: "uneven", label: "Unevenness", lo: 0.0, hi: 2.0, places: 2, note: "How irregular the front is; 0 follows the outline" },
    Dial { key: "mark", label: "Mark size", lo: 0.2, hi: 1.5, places: 2, note: "1 is as on an A2 sheet; smaller for small shapes" },
];
pub const SEED_TOP: i64 = 999_999;
pub const WIDTHS: (f64, f64) = (0.05, 5.0);

#[derive(Clone, Debug, PartialEq)]
pub struct Params {
    pub depth: f64,
    pub bands: f64,
    pub rim: f64,
    /// Degrees in the machine's frame (0 = +x, 90 = +y, which is down).
    pub angle: f64,
    pub lean: f64,
    pub uneven: f64,
    pub mark: f64,
    /// How open the middle is where a shape is too narrow for the full depth: below 1 the skins from both sides close
    /// over it, above 1 a bare line is left. Not a control: it comes with the preset (see [`PRESETS`]).
    pub open: f64,
    /// How much the speed wanders along the edge, as a share of `lean`. It comes with the preset too.
    pub wander: f64,
    pub seed: i64,
    pub inks: [Ink; INKS],
}

/// A starting point: its id, its name, and the sheet of round 22 it comes from.
pub struct Preset {
    pub id: &'static str,
    pub name: &'static str,
    /// depth, bands, rim, angle, lean, uneven, open, wander, seed
    v: [f64; 9],
    inks: [&'static str; INKS],
}

/// The settings of round 22, as Python really drew them. Its widest noises were measured on a sheet hardly larger than
/// themselves, so every seed gave them a large constant besides their pattern: e11's asked for 58 mm and a faster side,
/// but the constant slowed the skin to its limit everywhere, and what Ian saw and liked goes 20 to 30 mm in, evenly from
/// all sides. Here noise has no constant (another seed is another pattern, not another depth) and the presets carry what
/// it did: in the depth, in `open`, and in e11's `lean` of 0 (`parity/finishes.py offsets` measures it).
pub const PRESETS: [Preset; 3] = [
    Preset { id: "e11", name: "Slow bend", v: [22.0, 0.46, 0.13, 0.0, 0.0, 1.0, 0.86, 0.6, 8.0], inks: ["#DCD8D2", "#B3AED6", "#CF8A2E", "#1C3640"] },
    Preset { id: "e12", name: "Slipped", v: [67.0, 0.5, 0.16, 270.0, 0.75, 0.6, 0.81, 0.47, 15.0], inks: ["#DAD8CE", "#9DB9DB", "#B95F30", "#26282E"] },
    Preset { id: "e13", name: "Stops short", v: [30.0, 0.5, 0.16, 0.0, 0.6, 1.0, 1.08, 0.75, 23.0], inks: ["#DCD9CC", "#D3B553", "#A8466A", "#25305C"] },
];
/// The bounds of [`Params::open`].
pub const OPEN: (f64, f64) = (0.7, 1.3);
/// The widths every preset starts with, innermost first.
pub const PRESET_WIDTHS: [f64; INKS] = [1.5, 1.0, 1.0, 0.7];

pub fn preset(id: &str) -> Option<&'static Preset> {
    PRESETS.iter().find(|p| p.id == id)
}

impl Preset {
    pub fn params(&self) -> Params {
        let [depth, bands, rim, angle, lean, uneven, open, wander, seed] = self.v;
        let ink = |i: usize| Ink { color: self.inks[i].into(), width: PRESET_WIDTHS[i], pen_id: None };
        Params { depth, bands, rim, angle, lean, uneven, mark: 1.0, open, wander, seed: seed as i64, inks: [ink(0), ink(1), ink(2), ink(3)] }
    }
}

impl Default for Params {
    fn default() -> Self {
        PRESETS[0].params()
    }
}

/// `#rrggbb`, else `None`.
fn hex(c: &str) -> Option<String> {
    let d = c.strip_prefix('#')?;
    (d.len() == 6 && d.bytes().all(|b| b.is_ascii_hexdigit())).then(|| format!("#{}", d.to_ascii_uppercase()))
}

impl Params {
    pub fn get(&self, key: &str) -> f64 {
        match key {
            "depth" => self.depth,
            "bands" => self.bands,
            "rim" => self.rim,
            "angle" => self.angle,
            "lean" => self.lean,
            "uneven" => self.uneven,
            _ => self.mark,
        }
    }

    pub fn set(&mut self, key: &str, v: f64) {
        let Some(d) = DIALS.iter().find(|d| d.key == key).filter(|_| v.is_finite()) else { return };
        let v = v.clamp(d.lo, d.hi);
        match key {
            "depth" => self.depth = v,
            "bands" => self.bands = v,
            "rim" => self.rim = v,
            "angle" => self.angle = v,
            "lean" => self.lean = v,
            "uneven" => self.uneven = v,
            _ => self.mark = v,
        }
    }

    /// Params from JSON: a named preset first, then every value given, each inside its bounds. Unknown keys and
    /// values of another type are left out, so a recipe can never put an unbounded number into the engine.
    pub fn from_json(v: &Value) -> Params {
        let mut p = v.get("preset").and_then(Value::as_str).and_then(preset).unwrap_or(&PRESETS[0]).params();
        for d in &DIALS {
            if let Some(x) = v.get(d.key).and_then(Value::as_f64) {
                p.set(d.key, x);
            }
        }
        if let Some(x) = v.get("open").and_then(Value::as_f64).filter(|x| x.is_finite()) {
            p.open = x.clamp(OPEN.0, OPEN.1);
        }
        if let Some(x) = v.get("wander").and_then(Value::as_f64).filter(|x| x.is_finite()) {
            p.wander = x.clamp(0.0, 1.0);
        }
        if let Some(s) = v.get("seed").and_then(Value::as_f64).filter(|s| s.is_finite()) {
            p.seed = (s.round() as i64).clamp(0, SEED_TOP);
        }
        for (ink, given) in p.inks.iter_mut().zip(v.get("inks").and_then(Value::as_array).into_iter().flatten()) {
            if let Some(c) = given.get("color").and_then(Value::as_str).and_then(hex) {
                ink.color = c;
            }
            if let Some(w) = given.get("width").and_then(Value::as_f64).filter(|w| w.is_finite()) {
                ink.width = w.clamp(WIDTHS.0, WIDTHS.1);
            }
            ink.pen_id = given.get("pen_id").and_then(Value::as_str).filter(|s| !s.is_empty()).map(String::from);
        }
        p
    }

    /// The whole recipe (`from_json` reads it back to the same params).
    pub fn to_json(&self) -> Value {
        let inks: Vec<Value> = self.inks.iter().map(|i| json!({"color": i.color, "width": i.width, "pen_id": i.pen_id})).collect();
        json!({"finish": "grown", "depth": self.depth, "bands": self.bands, "rim": self.rim, "angle": self.angle, "lean": self.lean,
               "uneven": self.uneven, "mark": self.mark, "open": self.open, "wander": self.wander, "seed": self.seed, "inks": inks})
    }
}

/// A finish drawn: per ink, innermost first, its marks.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Drawn {
    pub inks: [Vec<Vec<Pt>>; INKS],
}

/// Draws the finish `recipe` names on `outlines` (rings of a region, even-odd, first point need not be repeated).
/// `margin` keeps the marks that far inside the bed besides half a pen's width.
pub fn run(outlines: &[Vec<Pt>], bed: (f64, f64), margin: f64, recipe: &Value) -> Result<Drawn, String> {
    match recipe.get("finish").and_then(Value::as_str).unwrap_or("grown") {
        "grown" => Ok(grown::run(outlines, bed, margin, &Params::from_json(recipe))),
        other => Err(format!("this build has no finish named {other}")),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn square(x: f64, y: f64, s: f64) -> Vec<Pt> {
        vec![(x, y), (x + s, y), (x + s, y + s), (x, y + s), (x, y)]
    }

    fn width(i: usize) -> f64 {
        PRESET_WIDTHS[i]
    }

    #[test]
    fn a_recipe_reads_back_and_stays_inside_its_bounds() {
        for p in &PRESETS {
            let q = p.params();
            assert_eq!(Params::from_json(&q.to_json()), q);
        }
        let wild = Params::from_json(&json!({"depth": 1e9, "lean": -4, "mark": 0, "seed": -3, "bands": "x", "angle": 1e300,
            "inks": [{"color": "red", "width": 900}, {"color": "#abcdef", "width": -1}]}));
        for d in &DIALS {
            let v = wild.get(d.key);
            assert!(v >= d.lo && v <= d.hi, "{} = {v}", d.key);
        }
        assert_eq!(wild.seed, 0);
        assert_eq!((wild.inks[0].color.as_str(), wild.inks[0].width), ("#DCD8D2", 5.0));
        assert_eq!((wild.inks[1].color.as_str(), wild.inks[1].width), ("#ABCDEF", 0.05));
    }

    #[test]
    fn marks_stay_inside_the_shape_its_hole_and_the_bed() {
        // A square with a hole, hanging over the bed's corner.
        let rings = [square(230.0, 150.0, 100.0), square(250.0, 170.0, 20.0)];
        let bed = (300.0, 218.0);
        for p in &PRESETS {
            let d = run(&rings, bed, 0.0, &p.params().to_json()).unwrap();
            for (i, marks) in d.inks.iter().enumerate() {
                assert!(!marks.is_empty(), "{} ink {i} drew nothing", p.id);
                let r = width(i) / 2.0 - 0.05;
                for &(x, y) in marks.iter().flatten() {
                    assert!(x >= 230.0 + r && y >= 150.0 + r && x <= bed.0 - r && y <= bed.1 - r, "{} ink {i}: {x}, {y}", p.id);
                    assert!(!(x > 250.0 - r && x < 270.0 + r && y > 170.0 - r && y < 190.0 + r), "{} ink {i} in the hole: {x}, {y}", p.id);
                }
            }
        }
    }

    #[test]
    fn the_finest_pens_on_a_whole_sheet_stop_at_the_most_marks() {
        let ink = json!({"color": "#000000", "width": 0.05});
        let d = run(&[square(1.0, 1.0, 415.0)], (594.0, 420.0), 0.0, &json!({"preset": "e12", "mark": 0.2, "inks": [ink, ink, ink, ink]})).unwrap();
        let marks = d.inks.iter().map(Vec::len).max().unwrap();
        assert!(marks >= grown::MOST_MARKS && marks < grown::MOST_MARKS + 1000, "{marks}");
    }

    #[test]
    fn the_same_recipe_draws_the_same_and_another_seed_does_not() {
        let rings = [square(20.0, 20.0, 60.0)];
        let p = PRESETS[1].params();
        let draw = |p: &Params| run(&rings, (300.0, 218.0), 0.0, &p.to_json()).unwrap();
        let a = draw(&p);
        assert_eq!(a, draw(&p));
        assert_ne!(a, draw(&Params { seed: 16, ..p }));
    }

    #[test]
    fn nothing_and_slivers_draw_nothing_without_a_fuss() {
        let r = PRESETS[0].params().to_json();
        for rings in [vec![], vec![vec![(1.0, 1.0)]], vec![square(10.0, 10.0, 0.2)], vec![square(900.0, 900.0, 50.0)], vec![square(f64::NAN, 0.0, 5.0)]] {
            let d = run(&rings, (300.0, 218.0), 0.0, &r).unwrap();
            assert!(d.inks.iter().all(Vec::is_empty));
        }
        assert!(run(&[], (300.0, 218.0), 0.0, &json!({"finish": "mould"})).is_err());
    }
}
