//! Finishes: Matter's surfaces on shapes somebody drew (docs/design/2026-12-23-finishes-bench.md and
//! 2026-12-24-finishes-mould-worn.md). A finish is a function of (outlines, params, bed): closed outlines in millimetres
//! on the paper, read even-odd, and what comes back is one list of marks per ink. Nothing is drawn outside the outlines
//! or the bed, a pen's own width counted.
//!
//! Three finishes: [`grown`] ("Grown in"), [`mould`] ("Mould": a stain that starts somewhere and spreads) and [`worn`]
//! ("Worn surface": one painted and scraped surface under the whole sheet, which the shapes only cut). The recipe names
//! its finish; one that doesn't is Grown in. What they share is in [`marks`] and [`field`].
//!
//! Native only: no Python port exists, and none is bit-identical to the research code it comes from
//! (`tools/matter/r22_cover_1.py` `grown`, `r23_lead_fills.py`); `parity/finishes.py` and `finishes2.py` compare them by
//! eye and by coverage.

pub mod field;
pub mod grown;
pub mod marks;
pub mod mould;
pub mod worn;

use crate::geom::Pt;
use serde_json::{json, Value};
use std::sync::Arc;

/// The source id a kept layer carries. No Python module has it: the web app gets such a layer as frozen geometry.
pub const MODULE: &str = "finishes";
/// How many inks a finish draws with at most ([`Preset::inks`] says how many it has), in the order they are plotted:
/// Grown in's innermost first and its edge last, the others' ground first.
pub const INKS: usize = 4;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Finish {
    Grown,
    Mould,
    Worn,
}

impl Finish {
    pub const ALL: [Finish; 3] = [Finish::Grown, Finish::Mould, Finish::Worn];
    pub fn id(self) -> &'static str {
        match self {
            Finish::Grown => "grown",
            Finish::Mould => "mould",
            Finish::Worn => "worn",
        }
    }
    pub fn name(self) -> &'static str {
        match self {
            Finish::Grown => "Grown in",
            Finish::Mould => "Mould",
            Finish::Worn => "Worn surface",
        }
    }
    pub fn dials(self) -> &'static [Dial] {
        match self {
            Finish::Grown => &DIALS,
            Finish::Mould => &MOULD_DIALS,
            Finish::Worn => &WORN_DIALS,
        }
    }
    /// Its starting points, the first one first.
    pub fn presets(self) -> &'static [Preset] {
        match self {
            Finish::Grown => &PRESETS,
            Finish::Mould => &MOULD,
            Finish::Worn => &WORN,
        }
    }
    /// The finish a recipe names, else the one its preset belongs to, else Grown in; `None` for a name unknown here.
    pub fn of(recipe: &Value) -> Option<Finish> {
        match recipe.get("finish").and_then(Value::as_str) {
            Some(id) => Finish::ALL.into_iter().find(|f| f.id() == id),
            None => Some(recipe.get("preset").and_then(Value::as_str).and_then(preset).map_or(Finish::Grown, |p| p.finish)),
        }
    }
}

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

const MARK: Dial = Dial { key: "mark", label: "Mark size", lo: 0.2, hi: 1.5, places: 2, note: "1 is as on an A2 sheet; smaller for small shapes" };

/// Every numeric control of "Grown in", in the bench's order (the seed and the ink widths have bounds of their own).
pub const DIALS: [Dial; 7] = [
    Dial { key: "depth", label: "Depth", lo: 4.0, hi: 120.0, places: 0, note: "How far in the colour grows where the shape is wide, mm" },
    Dial { key: "bands", label: "Bands", lo: 0.2, hi: 0.85, places: 2, note: "Where the outer inks hand over to the inner ones: 0.2 near the edge, 0.85 near the middle" },
    Dial { key: "rim", label: "Edge ink", lo: 0.03, hi: 0.4, places: 2, note: "How far in the edge's ink reaches, as a share of the depth" },
    Dial { key: "angle", label: "Faster side", lo: 0.0, hi: 360.0, places: 0, note: "The side the colour comes in from fastest" },
    Dial { key: "lean", label: "How much", lo: 0.0, hi: 1.2, places: 2, note: "How much faster that side is, and how much the speed wanders along the edge; 0 is even all round" },
    Dial { key: "uneven", label: "Unevenness", lo: 0.0, hi: 2.0, places: 2, note: "How irregular the front is; 0 follows the outline" },
    MARK,
];
const MOULD_DIALS: [Dial; 5] = [
    Dial { key: "spread", label: "Spread", lo: 8.0, hi: 250.0, places: 0, note: "How far the stain gets from where it started, mm" },
    Dial { key: "rings", label: "Rings", lo: 0.0, hi: 2.0, places: 2, note: "How strong the rings are that it left as it dried; 0 is none. In Damp only the oldest stains have them" },
    Dial { key: "ragged", label: "Raggedness", lo: 0.0, hi: 2.0, places: 2, note: "How uneven the front is; 0 spreads evenly" },
    Dial { key: "crossing", label: "Crossing", lo: 0.0, hi: 40.0, places: 0, note: "The widest gap between two shapes it gets over, mm; 0 leaves every shape by itself" },
    MARK,
];
const WORN_DIALS: [Dial; 5] = [
    Dial { key: "turn", label: "Turn", lo: 0.0, hi: 360.0, places: 0, note: "Turns the whole surface, and the scrape with it" },
    Dial { key: "scrape", label: "Scrape", lo: 0.0, hi: 1.5, places: 2, note: "How deep the blade went; 0 is no scrape" },
    Dial { key: "patches", label: "Patches", lo: 0.2, hi: 2.0, places: 2, note: "How large the colour patches are, and the blade's lane with them; 1 is as on an A2 sheet" },
    Dial { key: "fray", label: "Frayed edge", lo: 0.0, hi: 1.0, places: 2, note: "How much of the contour dissolves; 0 is a clean cut" },
    MARK,
];
pub const SEED_TOP: i64 = 999_999;
pub const WIDTHS: (f64, f64) = (0.05, 5.0);

/// Where a stain starts.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Spot {
    pub at: Pt,
    /// How much later than the oldest it started, as a share of the spread: it gets that much less far.
    pub lag: f64,
    /// How its pattern lies on the paper, radians (One drop: the same stain in every shape, turned).
    pub turn: f64,
}
pub const LAG_TOP: f64 = 0.9;
/// Most starting spots a recipe holds.
pub const MOST_SPOTS: usize = 24;
/// How far from the bed's corner a place in a recipe may be, mm.
pub const FAR: f64 = 3000.0;

/// The settings of a finish. Only those of its own finish are read, written and bounded; the others stay 0.
#[derive(Clone, Debug, PartialEq)]
pub struct Params {
    pub finish: Finish,
    /// The starting point it came from. Mould and Worn surface draw what it names; Grown in only takes its values.
    pub preset: &'static str,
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
    pub spread: f64,
    pub rings: f64,
    pub ragged: f64,
    pub crossing: f64,
    /// The starting spots; `None` lets the shapes and the seed place them ([`mould::places`]).
    pub spots: Option<Vec<Spot>>,
    /// Degrees, as `angle`.
    pub turn: f64,
    pub scrape: f64,
    pub patches: f64,
    pub fray: f64,
    /// Where on the paper the middle of the worn surface lies, mm: what sliding it changes, and what it turns about.
    pub slide: Pt,
    pub seed: i64,
    pub inks: Vec<Ink>,
}

/// A starting point: its id, its name, and what it sets besides the seed (0 where it says nothing).
pub struct Preset {
    pub id: &'static str,
    pub name: &'static str,
    pub finish: Finish,
    v: &'static [(&'static str, f64)],
    /// Colour and width of each ink, and what its row is called.
    pub inks: &'static [(&'static str, f64, &'static str)],
}

/// The settings of round 22, as Python really drew them. Its widest noises were measured on a sheet hardly larger than
/// themselves, so every seed gave them a large constant besides their pattern: e11's asked for 58 mm and a faster side,
/// but the constant slowed the skin to its limit everywhere, and what Ian saw and liked goes 20 to 30 mm in, evenly from
/// all sides. Here noise has no constant (another seed is another pattern, not another depth) and the presets carry what
/// it did: in the depth, in `open`, and in e11's `lean` of 0 (`parity/finishes.py offsets` measures it).
pub const PRESETS: [Preset; 3] = [
    Preset {
        id: "e11",
        name: "Slow bend",
        finish: Finish::Grown,
        v: &[("depth", 22.0), ("bands", 0.46), ("rim", 0.13), ("angle", 0.0), ("lean", 0.0), ("uneven", 1.0), ("open", 0.86), ("wander", 0.6), ("seed", 8.0)],
        inks: &[("#DCD8D2", PRESET_WIDTHS[0], "Innermost"), ("#B3AED6", PRESET_WIDTHS[1], "Inner"), ("#CF8A2E", PRESET_WIDTHS[2], "Outer"), ("#1C3640", PRESET_WIDTHS[3], "Edge")],
    },
    Preset {
        id: "e12",
        name: "Slipped",
        finish: Finish::Grown,
        v: &[("depth", 67.0), ("bands", 0.5), ("rim", 0.16), ("angle", 270.0), ("lean", 0.75), ("uneven", 0.6), ("open", 0.81), ("wander", 0.47), ("seed", 15.0)],
        inks: &[("#DAD8CE", PRESET_WIDTHS[0], "Innermost"), ("#9DB9DB", PRESET_WIDTHS[1], "Inner"), ("#B95F30", PRESET_WIDTHS[2], "Outer"), ("#26282E", PRESET_WIDTHS[3], "Edge")],
    },
    Preset {
        id: "e13",
        name: "Stops short",
        finish: Finish::Grown,
        v: &[("depth", 30.0), ("bands", 0.5), ("rim", 0.16), ("angle", 0.0), ("lean", 0.6), ("uneven", 1.0), ("open", 1.08), ("wander", 0.75), ("seed", 23.0)],
        inks: &[("#DCD9CC", PRESET_WIDTHS[0], "Innermost"), ("#D3B553", PRESET_WIDTHS[1], "Inner"), ("#A8466A", PRESET_WIDTHS[2], "Outer"), ("#25305C", PRESET_WIDTHS[3], "Edge")],
    },
];
/// Mould: d04 of round 21, and a08 of round 18, as `r23_lead_fills.py` puts them on foreign outlines.
const MOULD: [Preset; 2] = [
    Preset {
        id: "damp",
        name: "Damp",
        finish: Finish::Mould,
        v: &[("spread", 96.0), ("rings", 1.0), ("ragged", 1.0), ("seed", 8.0)],
        inks: &[("#E2DDC6", 3.0, "Ground"), ("#B9B1CF", 2.0, "Front"), ("#86A595", 1.5, "Growth"), ("#4B6A72", 0.7, "Rings")],
    },
    Preset {
        id: "drop",
        name: "One drop",
        finish: Finish::Mould,
        v: &[("spread", 112.0), ("rings", 1.0), ("ragged", 1.0), ("seed", 5.0)],
        inks: &[("#DDD8BE", 1.5, "Ground"), ("#A9A0C6", 1.0, "Halo"), ("#41716F", 0.5, "Core")],
    },
];
/// Worn surface: t03 of round 17 and c3 of round 18, without their cracks.
const WORN: [Preset; 2] = [
    Preset {
        id: "scraped",
        name: "Scraped",
        finish: Finish::Worn,
        v: &[("scrape", 1.0), ("patches", 1.0), ("seed", 9.0)],
        inks: &[("#DDC79A", 1.5, "Ground"), ("#6D8A9B", 1.0, "Second"), ("#B9623C", 0.7, "Third"), ("#6E3A58", 0.7, "Top")],
    },
    Preset {
        id: "pelt",
        name: "Rose and olive",
        finish: Finish::Worn,
        v: &[("scrape", 1.0), ("patches", 1.0), ("seed", 1.0)],
        inks: &[("#AFC9D8", 1.5, "Ground"), ("#D4566A", 0.7, "Second"), ("#7F8A2E", 0.7, "Third"), ("#2C2350", 0.5, "Top")],
    },
];
/// The bounds of [`Params::open`].
pub const OPEN: (f64, f64) = (0.7, 1.3);
/// The widths every preset starts with, innermost first.
pub const PRESET_WIDTHS: [f64; INKS] = [1.5, 1.0, 1.0, 0.7];

pub fn preset(id: &str) -> Option<&'static Preset> {
    Finish::ALL.iter().flat_map(|f| f.presets()).find(|p| p.id == id)
}

impl Preset {
    pub fn params(&self) -> Params {
        let v = |key: &str| self.v.iter().find(|(k, _)| *k == key).map_or(0.0, |(_, v)| *v);
        Params {
            finish: self.finish,
            preset: self.id,
            depth: v("depth"),
            bands: v("bands"),
            rim: v("rim"),
            angle: v("angle"),
            lean: v("lean"),
            uneven: v("uneven"),
            mark: 1.0,
            open: v("open"),
            wander: v("wander"),
            spread: v("spread"),
            rings: v("rings"),
            ragged: v("ragged"),
            crossing: v("crossing"),
            spots: None,
            turn: v("turn"),
            scrape: v("scrape"),
            patches: v("patches"),
            fray: v("fray"),
            slide: worn::MIDDLE,
            seed: v("seed") as i64,
            inks: self.inks.iter().map(|(c, w, _)| Ink { color: (*c).into(), width: *w, pen_id: None }).collect(),
        }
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
    fn slot(&mut self, key: &str) -> Option<&mut f64> {
        Some(match key {
            "depth" => &mut self.depth,
            "bands" => &mut self.bands,
            "rim" => &mut self.rim,
            "angle" => &mut self.angle,
            "lean" => &mut self.lean,
            "uneven" => &mut self.uneven,
            "mark" => &mut self.mark,
            "spread" => &mut self.spread,
            "rings" => &mut self.rings,
            "ragged" => &mut self.ragged,
            "crossing" => &mut self.crossing,
            "turn" => &mut self.turn,
            "scrape" => &mut self.scrape,
            "patches" => &mut self.patches,
            "fray" => &mut self.fray,
            _ => return None,
        })
    }

    pub fn get(&self, key: &str) -> f64 {
        self.clone().slot(key).map_or(0.0, |v| *v)
    }

    /// Sets a dial of this finish, inside its bounds.
    pub fn set(&mut self, key: &str, v: f64) {
        let Some(d) = self.finish.dials().iter().find(|d| d.key == key).filter(|_| v.is_finite()) else { return };
        if let Some(slot) = self.slot(key) {
            *slot = v.clamp(d.lo, d.hi);
        }
    }

    /// What the rows of its inks are called.
    pub fn ink_names(&self) -> Vec<&'static str> {
        preset(self.preset).unwrap_or(&PRESETS[0]).inks.iter().map(|i| i.2).collect()
    }

    /// Params from JSON: a named preset first, then every value given, each inside its bounds. Unknown keys and
    /// values of another type are left out, so a recipe can never put an unbounded number into the engine. A preset of
    /// another finish than the one named gives way to that finish's first.
    pub fn from_json(v: &Value) -> Params {
        let finish = Finish::of(v).unwrap_or(Finish::Grown);
        let mut p = v.get("preset").and_then(Value::as_str).and_then(preset).filter(|p| p.finish == finish).unwrap_or(&finish.presets()[0]).params();
        for d in finish.dials() {
            if let Some(x) = v.get(d.key).and_then(Value::as_f64) {
                p.set(d.key, x);
            }
        }
        let num = |v: Option<&Value>| v.and_then(Value::as_f64).filter(|x| x.is_finite());
        let place = |v: &Value| Some((num(v.get(0))?.clamp(-FAR, FAR), num(v.get(1))?.clamp(-FAR, FAR)));
        match finish {
            Finish::Grown => {
                if let Some(x) = num(v.get("open")) {
                    p.open = x.clamp(OPEN.0, OPEN.1);
                }
                if let Some(x) = num(v.get("wander")) {
                    p.wander = x.clamp(0.0, 1.0);
                }
            }
            Finish::Mould => {
                let spot = |s: &Value| {
                    let turn = num(s.get(3)).unwrap_or(0.0).clamp(-std::f64::consts::PI, std::f64::consts::PI);
                    Some(Spot { at: place(s)?, lag: num(s.get(2)).unwrap_or(0.0).clamp(0.0, LAG_TOP), turn })
                };
                p.spots = v.get("spots").and_then(Value::as_array).map(|l| l.iter().filter_map(spot).take(MOST_SPOTS).collect());
            }
            Finish::Worn => p.slide = v.get("slide").and_then(place).unwrap_or(p.slide),
        }
        if let Some(s) = num(v.get("seed")) {
            p.seed = (s.round() as i64).clamp(0, SEED_TOP);
        }
        for (ink, given) in p.inks.iter_mut().zip(v.get("inks").and_then(Value::as_array).into_iter().flatten()) {
            if let Some(c) = given.get("color").and_then(Value::as_str).and_then(hex) {
                ink.color = c;
            }
            if let Some(w) = num(given.get("width")) {
                ink.width = w.clamp(WIDTHS.0, WIDTHS.1);
            }
            ink.pen_id = given.get("pen_id").and_then(Value::as_str).filter(|s| !s.is_empty()).map(String::from);
        }
        p
    }

    /// The whole recipe (`from_json` reads it back to the same params).
    pub fn to_json(&self) -> Value {
        let inks: Vec<Value> = self.inks.iter().map(|i| json!({"color": i.color, "width": i.width, "pen_id": i.pen_id})).collect();
        if self.finish == Finish::Grown {
            return json!({"finish": "grown", "preset": self.preset, "depth": self.depth, "bands": self.bands, "rim": self.rim, "angle": self.angle, "lean": self.lean,
               "uneven": self.uneven, "mark": self.mark, "open": self.open, "wander": self.wander, "seed": self.seed, "inks": inks});
        }
        let mut r = json!({"finish": self.finish.id(), "preset": self.preset});
        for d in self.finish.dials() {
            r[d.key] = json!(self.get(d.key));
        }
        if let Some(spots) = &self.spots {
            r["spots"] = spots_json(spots);
        }
        if self.finish == Finish::Worn {
            r["slide"] = json!([self.slide.0, self.slide.1]);
        }
        r["seed"] = json!(self.seed);
        r["inks"] = json!(inks);
        r
    }
}

pub fn spots_json(spots: &[Spot]) -> Value {
    json!(spots.iter().map(|s| [s.at.0, s.at.1, s.lag, s.turn]).collect::<Vec<_>>())
}

/// A finish drawn: per ink, in the recipe's order, its marks.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Drawn {
    pub inks: Vec<Vec<Vec<Pt>>>,
}

impl Drawn {
    /// Nothing drawn, for `n` inks.
    pub fn nothing(n: usize) -> Drawn {
        Drawn { inks: vec![Vec::new(); n] }
    }
}

/// Draws the finish `recipe` names on `outlines` (rings of a region, even-odd, first point need not be repeated).
/// `margin` keeps the marks that far inside the bed besides half a pen's width.
pub fn run(outlines: &[Vec<Pt>], bed: (f64, f64), margin: f64, recipe: &Value) -> Result<Drawn, String> {
    run_given(outlines, bed, margin, recipe, &Arc::default())
}

/// [`run`] with noise from outside in place of the engine's own (`field::Given`; Mould and Worn surface only).
pub fn run_given(outlines: &[Vec<Pt>], bed: (f64, f64), margin: f64, recipe: &Value, given: &Arc<field::Given>) -> Result<Drawn, String> {
    let finish = Finish::of(recipe).ok_or_else(|| format!("this build has no finish named {}", recipe["finish"].as_str().unwrap_or("?")))?;
    let p = Params::from_json(recipe);
    Ok(match finish {
        Finish::Grown => grown::run(outlines, bed, margin, &p),
        Finish::Mould => mould::run(outlines, bed, margin, &p, given),
        Finish::Worn => worn::run(outlines, bed, margin, &p, given),
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn all() -> impl Iterator<Item = &'static Preset> {
        Finish::ALL.iter().flat_map(|f| f.presets())
    }

    fn square(x: f64, y: f64, s: f64) -> Vec<Pt> {
        vec![(x, y), (x + s, y), (x + s, y + s), (x, y + s), (x, y)]
    }

    #[test]
    fn a_recipe_reads_back_and_stays_inside_its_bounds() {
        for p in all() {
            let mut q = p.params();
            if q.finish == Finish::Mould {
                q.spots = Some(vec![Spot { at: (12.5, 40.0), lag: 0.25, turn: -1.5 }]);
            }
            assert_eq!(Params::from_json(&q.to_json()), q);
        }
        // A recipe kept before there was a second finish, and a preset that is not the finish's own.
        assert_eq!(Params::from_json(&json!({"preset": "e13", "depth": 9})).finish, Finish::Grown);
        assert_eq!(Params::from_json(&json!({"finish": "worn", "preset": "damp"})).preset, "scraped");
        let far = Params::from_json(&json!({"preset": "damp", "spread": 1e12, "rings": -1, "spots": [[1e99, 5, 7, 99], ["x", 1], [3]]}));
        assert_eq!((far.spread, far.rings, far.spots), (250.0, 0.0, Some(vec![Spot { at: (FAR, 5.0), lag: LAG_TOP, turn: std::f64::consts::PI }])));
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
        for p in all() {
            let mut q = p.params();
            (q.slide, q.fray, q.crossing) = ((265.0, 185.0), if p.id == "pelt" { 0.6 } else { 0.0 }, 5.0);
            let d = run(&rings, bed, 0.0, &q.to_json()).unwrap();
            assert_eq!(d.inks.len(), p.inks.len());
            for (i, marks) in d.inks.iter().enumerate() {
                assert!(!marks.is_empty(), "{} ink {i} drew nothing", p.id);
                let r = p.inks[i].1 / 2.0 - 0.05;
                for &(x, y) in marks.iter().flatten() {
                    assert!(x >= 230.0 + r && y >= 150.0 + r && x <= bed.0 - r && y <= bed.1 - r, "{} ink {i}: {x}, {y}", p.id);
                    let off = (x - x.clamp(250.0, 270.0)).hypot(y - y.clamp(170.0, 190.0));
                    assert!(off >= r, "{} ink {i} in the hole: {x}, {y}", p.id);
                }
            }
        }
    }

    #[test]
    fn the_finest_pens_on_a_whole_sheet_stop_at_the_most_marks() {
        let ink = json!({"color": "#000000", "width": 0.05});
        for id in ["e12", "damp", "pelt"] {
            let d = run(&[square(1.0, 1.0, 415.0)], (594.0, 420.0), 0.0, &json!({"preset": id, "mark": 0.2, "inks": [ink, ink, ink, ink]})).unwrap();
            let most = d.inks.iter().map(Vec::len).max().unwrap();
            assert!((marks::MOST_MARKS..marks::MOST_MARKS + 1000).contains(&most), "{id}: {most}");
        }
    }

    #[test]
    fn the_same_recipe_draws_the_same_and_another_seed_does_not() {
        let rings = [square(20.0, 20.0, 60.0)];
        for p in [&PRESETS[1], &MOULD[0], &MOULD[1], &WORN[0], &WORN[1]].map(Preset::params) {
            let draw = |p: &Params| run(&rings, (300.0, 218.0), 0.0, &p.to_json()).unwrap();
            let a = draw(&p);
            assert_eq!(a, draw(&p));
            assert_ne!(a, draw(&Params { seed: 16, ..p }));
        }
    }

    #[test]
    fn nothing_and_slivers_draw_nothing_without_a_fuss() {
        for p in all() {
            let r = p.params().to_json();
            for rings in [vec![], vec![vec![(1.0, 1.0)]], vec![square(10.0, 10.0, 0.2)], vec![square(900.0, 900.0, 50.0)], vec![square(f64::NAN, 0.0, 5.0)]] {
                let d = run(&rings, (300.0, 218.0), 0.0, &r).unwrap();
                assert!(d.inks.len() == p.inks.len() && d.inks.iter().all(Vec::is_empty));
            }
        }
        assert!(run(&[], (300.0, 218.0), 0.0, &json!({"finish": "moss"})).is_err());
    }
}
