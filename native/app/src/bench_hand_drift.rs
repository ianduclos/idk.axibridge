//! The Hand Drift instrument (`static/js/hand_drift_bench.js`, the behaviour reference): the drift line's route of
//! frozen hands and its regimes, in the generic bench's column in place of the schema's form (as the Magnetic field's
//! magnets are an instrument over the generic bench).
//!
//! - **Route**: the four hands as pickers of the generator's eight frozen hands by name (Matisse, Hokusai, ...,
//!   Bubble chamber; hands 3 and 4 may be none), and the plateau.
//! - **Line**: blend, joins and route per line as switches, each with the web bench's one-line hint for the choice
//!   made; length and lines.
//! - **Regimes**: off, timing or field, with its hint. The tempo (the six frozen dance tempos by name) and the wrist
//!   show only for timing; amount, nib and mass widths only with a regime on; the nib angle only when the wrist does
//!   not hold the nib. The ink style is dimmed while regimes are off (it inks nothing then).
//! - **Frame and seed**: width, height, pen, seed.
//!
//! A readout under the rows names the route ("Matisse → Shikasta → Lichtenberg", "|" when each line keeps one hand).
//! Seed − / +, Surprise, locks and Keep stay the generic bench's.

use craft::ui::contract::{Bind, Show as _};
use craft::ui::display::{Shade, Text};
use craft::ui::form::SliderFieldLayout;
use craft::ui::patterns::form_dialogs::{DialogFields, FieldValue, Param, ParamKind, ParamRows};
use craft::ui::runtime::env::Label;
use craft::ui::value_drag::SliderScale;
use serde_json::{Value, json};

const HANDS: [(&str, &str); 8] = [
    ("matisse", "Matisse"), ("hokusai", "Hokusai"), ("ingres", "Ingres"), ("shikasta", "Shikasta"), ("nastaliq", "Nasta’liq"),
    ("marden", "Marden"), ("lichtenberg", "Lichtenberg"), ("bubble", "Bubble chamber"),
];
const TEMPI: [(&str, &str); 6] = [
    ("cmu_49_10", "CMU 49 · fold in, curl"), ("cmu_55_mantis", "CMU 55 · praying mantis"), ("staccato", "Staccato"),
    ("levitation", "Levitation"), ("fluidity", "Fluidity"), ("particles", "Particles"),
];
/// The switches: param, label, [(value, label, hint)].
const SWITCHES: [(&str, &str, &[(&str, &str, &str)]); 5] = [
    ("blend", "Blend", &[("mixture", "Mixture", "Each token from one hand, chosen by weight"),
                         ("interp", "Interpolate", "Tokens moved toward the other hand: tokens neither hand has")]),
    ("joins", "Joins", &[("smooth", "Smooth", "Chunks start fresh; curvature continuous at the joint"),
                         ("chain", "Chain", "Chunks continue the previous context: straight runs and corners break in")]),
    ("route_per_line", "Route per line", &[("same", "Same", "Every line follows the route"), ("rotate", "Rotate", "Line i starts at hand i"),
                                           ("shuffle", "Shuffle", "A seeded order per line"),
                                           ("each", "Each", "Every line keeps ONE hand whole: no drift, grammars side by side")]),
    ("regimes", "Regimes", &[("off", "Off", "Wire: the centreline only"),
                             ("timing", "Timing", "A dancer’s tempo: stillness pools into masses, flow leaves a nib"),
                             ("field", "Field", "A noise-front field over the frame decides line, nib and mass")]),
    ("ink", "Ink style", &[("a", "Outline", "Ribbon outline and mass fill only"), ("b+", "Insets", "Concentric insets fill every nib"),
                           ("c", "Lanes", "Passes along the stroke"), ("e", "Nib traces", "Paths of points along the nib edge"),
                           ("c+e", "Lanes + traces", "Both pass families")]),
];
/// The sliders: param, label, lo, hi, decimals, group.
const SLIDERS: [(&str, &str, f64, f64, u32, &str); 9] = [
    ("plateau", "Plateau", 0.0, 0.6, 2, "Route"),
    ("length", "Length (R)", 1.0, 12.0, 1, "Line"),
    ("lines", "Lines", 1.0, 8.0, 0, "Line"),
    ("amount", "Regime amount", 0.0, 2.0, 2, "Regimes"),
    ("nib_width", "Nib width (mm)", 0.5, 12.0, 1, "Regimes"),
    ("mass_width", "Mass width (mm)", 1.0, 30.0, 1, "Regimes"),
    ("nib_angle", "Nib angle (°)", -90.0, 90.0, 0, "Regimes"),
    ("pen", "Pen width (mm)", 0.1, 2.0, 2, "Ink"),
    ("width", "Width (mm)", 40.0, 300.0, 0, "Frame"),
];

/// The generator's defaults (`HandDriftParams`).
fn default(key: &str) -> Value {
    match key {
        "hand_1" => json!("matisse"),
        "hand_2" => json!("shikasta"),
        "hand_3" => json!("lichtenberg"),
        "hand_4" => json!("none"),
        "plateau" => json!(0.12),
        "blend" => json!("mixture"),
        "joins" => json!("smooth"),
        "length" => json!(6.0),
        "lines" => json!(1),
        "route_per_line" => json!("same"),
        "regimes" => json!("off"),
        "timing" => json!("staccato"),
        "wrist_nib" => json!(true),
        "amount" => json!(1.0),
        "nib_width" => json!(3.5),
        "mass_width" => json!(9.0),
        "nib_angle" => json!(35.0),
        "ink" => json!("e"),
        "pen" => json!(0.4),
        "width" => json!(267.0),
        "height" => json!(180.0),
        "seed" => json!(7000),
        _ => Value::Null,
    }
}

fn get(recipe: &Value, key: &str) -> Value {
    recipe.get(key).cloned().unwrap_or_else(|| default(key))
}

/// The groups of rows, in order.
const GROUPS: [&str; 5] = ["Route", "Line", "Regimes", "Ink", "Frame"];

#[derive(Default)]
pub struct HandDrift {
    groups: Vec<(&'static str, Vec<Param>)>,
    fields: DialogFields,
    built: Value,
}

impl HandDrift {
    fn rebuild(&mut self, recipe: &Value) {
        let mut f = DialogFields::new();
        let mut groups: Vec<(&'static str, Vec<Param>)> = GROUPS.iter().map(|g| (*g, Vec::new())).collect();
        let at = |g: &str| GROUPS.iter().position(|x| *x == g).unwrap();
        for i in 1..=4 {
            let key = format!("hand_{i}");
            let mut opts: Vec<(String, Label)> = Vec::new();
            if i > 2 {
                opts.push(("none".into(), Label::from("none")));
            }
            opts.extend(HANDS.iter().map(|(id, l)| (id.to_string(), Label::from(*l))));
            let v = get(recipe, &key).as_str().unwrap_or("none").to_string();
            f.set(key.as_str(), FieldValue::Text(v));
            let row = Param::new(key, Label::from(format!("Hand {i}")), ParamKind::choice(opts, None));
            groups[at("Route")].1.push(if i == 1 { row.tooltip(Label::from("Where the line starts (route order)")) } else { row });
        }
        for (key, label, lo, hi, dec, group) in SLIDERS {
            let v = get(recipe, key).as_f64().unwrap_or(lo).clamp(lo, hi);
            f.set(key, FieldValue::Number(v));
            let mut row = Param::new(key, Label::from(label), ParamKind::range(lo, hi, v, SliderScale::Linear)).decimals(dec);
            if group == "Regimes" {
                row = row.visible_when(if key == "nib_angle" { "vis:angle" } else { "vis:regime" }, FieldValue::Bool(true));
            }
            if key == "pen" {
                groups[at("Ink")].1.push(row);
            } else {
                groups[at(group)].1.push(row);
            }
        }
        let h = get(recipe, "height").as_f64().unwrap_or(180.0).clamp(40.0, 218.0);
        f.set("height", FieldValue::Number(h));
        groups[at("Frame")].1.push(Param::new("height", Label::from("Height (mm)"), ParamKind::range(40.0, 218.0, h, SliderScale::Linear)).decimals(0));
        let seed = get(recipe, "seed").as_i64().unwrap_or(7000);
        f.set("seed", FieldValue::Int(seed));
        groups[at("Frame")].1.push(Param::new("seed", Label::from("Seed"), ParamKind::int(Some(0), Some(2_147_483_647), seed)));
        for (key, label, choices) in SWITCHES {
            let v = get(recipe, key).as_str().unwrap_or("").to_string();
            f.set(key, FieldValue::Text(v));
            let opts: Vec<(String, Label)> = choices.iter().map(|(id, l, _)| (id.to_string(), Label::from(*l))).collect();
            let row = Param::new(key, Label::from(label), ParamKind::choice(opts, None));
            match key {
                "regimes" => groups[at("Regimes")].1.insert(0, row),
                "ink" => groups[at("Ink")].1.insert(0, row.enabled_when("vis:regime", FieldValue::Bool(true))),
                _ => groups[at("Line")].1.push(row),
            }
        }
        let tempo = get(recipe, "timing").as_str().unwrap_or("staccato").to_string();
        f.set("timing", FieldValue::Text(tempo));
        let tempi: Vec<(String, Label)> = TEMPI.iter().map(|(id, l)| (id.to_string(), Label::from(*l))).collect();
        groups[at("Regimes")].1.insert(1, Param::new("timing", Label::from("Tempo"), ParamKind::choice(tempi, None)).visible_when("vis:timing", FieldValue::Bool(true)));
        f.set("wrist_nib", FieldValue::Bool(get(recipe, "wrist_nib").as_bool().unwrap_or(true)));
        groups[at("Regimes")].1.insert(2, Param::new("wrist_nib", Label::from("Wrist holds the nib"), ParamKind::bool(true)).visible_when("vis:timing", FieldValue::Bool(true)));
        self.groups = groups;
        self.fields = f;
        self.built = recipe.clone();
    }

    /// `recipe` with the rows' values written in (only the params whose value changed).
    fn read(&self, recipe: &Value) -> Value {
        let mut r = recipe.clone();
        let Some(o) = r.as_object_mut() else { return r };
        for (key, v) in self.fields.iter() {
            if key.starts_with("vis:") {
                continue;
            }
            let new = match v {
                FieldValue::Text(t) => json!(t),
                FieldValue::Bool(b) => json!(b),
                FieldValue::Int(i) => json!(i),
                FieldValue::Number(n) if key == "lines" => json!(n.round() as i64),
                FieldValue::Number(n) => json!(n),
                _ => continue,
            };
            let old = get(recipe, key);
            let same = match (&old, &new) {
                (Value::Number(a), Value::Number(b)) => a.as_f64() == b.as_f64(),
                _ => old == new,
            };
            if !same {
                o.insert(key.to_string(), new);
            }
        }
        r
    }

    /// The route in words, as the web bench's status line says it.
    fn route(recipe: &Value) -> String {
        let names: Vec<&str> = (1..=4)
            .filter_map(|i| get(recipe, &format!("hand_{i}")).as_str().map(String::from))
            .filter(|h| h != "none")
            .map(|h| HANDS.iter().find(|(id, _)| *id == h).map_or("?", |(_, l)| *l))
            .collect();
        names.join(if get(recipe, "route_per_line").as_str() == Some("each") { " | " } else { " → " })
    }

    /// The instrument's column: a new recipe when a row changed.
    pub fn column(&mut self, ui: &mut egui::Ui, recipe: &Value, dice: &mut u64) -> Option<Value> {
        if self.built != *recipe {
            self.rebuild(recipe);
        }
        let regimes = get(recipe, "regimes").as_str().unwrap_or("off").to_string();
        let wrist = get(recipe, "wrist_nib").as_bool().unwrap_or(true);
        self.fields.set("vis:regime", FieldValue::Bool(regimes != "off"));
        self.fields.set("vis:timing", FieldValue::Bool(regimes == "timing"));
        self.fields.set("vis:angle", FieldValue::Bool(regimes != "off" && !(regimes == "timing" && wrist)));
        Text::new(Self::route(recipe)).shade(Shade::Muted).show(ui);
        let mut changed = false;
        let hint = |key: &str| {
            let v = get(recipe, key);
            SWITCHES.iter().find(|(k, _, _)| *k == key).and_then(|(_, _, cs)| cs.iter().find(|(id, _, _)| Some(*id) == v.as_str())).map(|(_, _, h)| *h)
        };
        let HandDrift { groups, fields, .. } = self;
        for (title, rows) in groups.iter() {
            ui.add_space(4.0);
            Text::new(*title).shade(Shade::Muted).show(ui);
            changed |= ParamRows::new(Label::from(format!("Hand Drift {title}")), rows, Bind::bound(&mut *fields))
                .seed(Bind::bound(&mut *dice))
                .sliders(SliderFieldLayout::Stacked)
                .show(ui)
                .changed;
            let hints: &[&str] = match *title {
                "Line" => &["joins", "route_per_line"],
                "Regimes" => &["regimes"],
                _ => &[],
            };
            for k in hints {
                if let Some(h) = hint(k) {
                    Text::new(h).shade(Shade::Faint).show(ui);
                }
            }
            if *title == "Ink" && regimes == "off" {
                Text::new("The ink style acts when a regime is on.").shade(Shade::Faint).show(ui);
            }
        }
        if !changed {
            return None;
        }
        let r = self.read(recipe);
        (r != *recipe).then_some(r)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rows_read_back_what_they_were_built_on() {
        let mut h = HandDrift::default();
        let recipe = json!({"seed": 12, "lines": 2, "hand_3": "none"});
        h.rebuild(&recipe);
        assert_eq!(h.read(&recipe), recipe);
        h.fields.set("regimes", FieldValue::Text("timing".into()));
        h.fields.set("lines", FieldValue::Number(3.0));
        let r = h.read(&recipe);
        assert_eq!(r["regimes"], "timing");
        assert_eq!(r["lines"], json!(3));
        assert_eq!(HandDrift::route(&r), "Matisse → Shikasta");
    }
}
