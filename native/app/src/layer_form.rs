//! The layer's own rows in the inspector: Layer (name, visibility), Placement and Pen & occlusion, over one set of
//! values, and the patch that stores what changed. The web's counterpart is `compose.js` `renderLayerDetail`.

use crate::form::text_row;
use crate::server::{Affine, Pen, ProjectLayer};
use craft::behavior::NumberCodec;
use craft::theme::Srgba;
use craft::ui::buttons::ToggleButton;
use craft::ui::contract::{Bind, Entry, FieldLayout, GlyphLabel, LabelKind, Props as _, Show as _, ShowContainer as _, SideLabel};
use craft::ui::form::Field;
use craft::ui::layout_components::Row;
use craft::ui::patterns::form_dialogs::{DialogFields, FieldValue, Param, ParamKind, open_fields};
use craft::ui::pickers::Select;
use craft::ui::runtime::env::Env;
use craft::ui::text::NumberField;
use serde_json::{Map, Value, json};

/// The groups A to D a layer can occlude into or receive from.
const GROUPS: [&str; 4] = ["A", "B", "C", "D"];

/// Which of the layer's rows a set of params belongs to.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum Part {
    Layer,
    Placement,
    Pen,
}

/// The layer's own rows: name and visibility, placement, pen and occlusion, over one set of values.
pub struct LayerForm {
    pub parts: Vec<(Part, &'static str, Vec<Param>)>,
    pub fields: DialogFields,
    opened: DialogFields,
}

/// `canvas.js` decomposition of the affine: x, y, uniform scale and rotation in degrees.
pub fn placement(t: &Affine) -> (f64, f64, f64, f64) {
    let scale = t.a.hypot(t.b);
    let scale = if scale == 0.0 { 1.0 } else { scale };
    (t.e, t.f, scale, t.b.atan2(t.a).to_degrees())
}

/// `compose.js` `commitPlacement`: translate · rotate · scale, scale at least 0.02.
fn compose(x: f64, y: f64, scale: f64, degrees: f64) -> Affine {
    let s = scale.max(0.02);
    let r = degrees.to_radians();
    Affine { a: s * r.cos(), b: s * r.sin(), c: -s * r.sin(), d: s * r.cos(), e: x, f: y }
}

pub fn hex(color: Option<&str>) -> Srgba {
    let parsed = color.and_then(|c| c.strip_prefix('#')).filter(|c| c.len() == 6).and_then(|c| u32::from_str_radix(c, 16).ok()).unwrap_or(0x26241f);
    Srgba::rgb(((parsed >> 16) & 0xff) as f32 / 255.0, ((parsed >> 8) & 0xff) as f32 / 255.0, (parsed & 0xff) as f32 / 255.0)
}

/// A number as a readout shows it: at most `places` decimals, no trailing zeros.
pub fn short(value: f64, places: usize) -> String {
    let text = format!("{value:.places$}");
    let text = if text.contains('.') { text.trim_end_matches('0').trim_end_matches('.').to_owned() } else { text };
    if text == "-0" { "0".to_owned() } else { text }
}

/// One number of a pair row: its field key, the glyph inside its box, the step of an arrow or a notch, the decimals
/// it shows, and the least value it takes.
type PairPart = (&'static str, &'static str, f64, usize, Option<f64>);

/// A row of two number fields side by side, each with its name inside its box: narrower than one field per row,
/// so the values sit where they are read.
fn pair_row(key: &'static str, title: &'static str, parts: [PairPart; 2]) -> Param {
    Param::custom(key, title, move |ui, fields, _| {
        let units = Env::of(ui).units();
        let shown = Row::new().show(ui, |ui, _| {
            for (field_key, glyph, step, places, least) in parts {
                let value = fields.number(field_key);
                let side = SideLabel::new().kind(LabelKind::Glyph(GlyphLabel::text(glyph))).layout(FieldLayout::Inside).scrub(true);
                let _ = Field::new(glyph).side(side).id_salt(field_key).show(ui, |ui, _| {
                    let mut field = NumberField::new(glyph, Bind::given(value)).codec(NumberCodec::new(units.reader(None), places)).step(step).scrub_by_label();
                    if let Some(least) = least {
                        field = field.range(least..=f64::INFINITY);
                    }
                    let edited = field.id_salt(field_key).show(ui);
                    if let Some(v) = edited.edit.value().cloned().flatten() {
                        fields.set(field_key, FieldValue::Number(v));
                    }
                });
            }
        });
        shown.output
    })
    .companions(parts.map(|part| part.0))
}

/// The pen row: "none" and every pen of the library, each with its colour.
fn pen_row(pens: &[Pen], current: &str) -> Param {
    let mut entries = vec![Entry::new(String::new(), "none").empty_swatch()];
    entries.extend(pens.iter().map(|pen| Entry::new(pen.id.clone(), pen.name.clone()).swatch(hex(pen.color.as_deref()))));
    if !current.is_empty() && !pens.iter().any(|pen| pen.id == current) {
        entries.push(Entry::new(current.to_owned(), format!("{current} (missing)")).empty_swatch());
    }
    Param::custom("pen", "pen", move |ui, fields, _| {
        let value = fields.text("pen").unwrap_or_default().to_owned();
        let picked = Select::new("pen", Bind::given(value), &entries).show(ui);
        if let Some(id) = picked.value() {
            fields.set("pen", FieldValue::Text(id.clone()));
        }
        picked.response
    })
}

/// A row of the four group toggles; the value is the letters that are on (`"AC"`).
fn groups_row(key: &'static str, title: &'static str, tooltip: &'static str) -> Param {
    Param::custom(key, title, move |ui, fields, _| {
        let held = fields.text(key).unwrap_or_default().to_owned();
        let mut next = held.clone();
        let shown = Row::new().show(ui, |ui, _| {
            for group in GROUPS {
                let on = held.contains(group);
                let toggled = ToggleButton::new(group, Bind::given(on)).id_salt(group).show(ui);
                if let Some(now) = toggled.value() {
                    next = GROUPS.iter().filter(|g| if **g == group { *now } else { next.contains(**g) }).copied().collect();
                }
            }
        });
        if next != held {
            fields.set(key, FieldValue::Text(next));
        }
        shown.output.on_hover_text(tooltip)
    })
}

fn letters(groups: &[String]) -> String {
    GROUPS.iter().filter(|g| groups.iter().any(|held| held == *g)).copied().collect()
}

impl LayerForm {
    pub fn build(layer: &ProjectLayer, pens: &[Pen]) -> LayerForm {
        let owned = layer.animation_owner_id.is_some();
        let (x, y, scale, degrees) = placement(&layer.transform);
        let mut fields = DialogFields::new();
        fields.set("name", FieldValue::Text(layer.name.clone()));
        fields.set("visible", FieldValue::Bool(layer.visible));
        fields.set("x", FieldValue::Number(x));
        fields.set("y", FieldValue::Number(y));
        fields.set("scale", FieldValue::Number(scale));
        fields.set("rot", FieldValue::Number(degrees));
        fields.set("pen", FieldValue::Text(layer.pen_id.clone().unwrap_or_default()));
        fields.set("draw", FieldValue::Bool(layer.draw));
        fields.set("occluder", FieldValue::Bool(layer.occluder));
        fields.set("receives_occlusion", FieldValue::Bool(layer.receives_occlusion));
        fields.set("region", FieldValue::Bool(layer.region));
        fields.set("continuous", FieldValue::Bool(layer.region_boundary.as_deref() == Some("continuous")));
        fields.set("occlusion_margin_mm", FieldValue::Number(layer.occlusion_margin_mm));
        fields.set("occlude_groups", FieldValue::Text(letters(&layer.occlude_groups)));
        fields.set("receives_groups", FieldValue::Text(letters(&layer.receives_groups)));
        let mut own = vec![text_row("name", "name", 1)];
        // An animation keyframe's visibility belongs to its master; the engine refuses it.
        if !owned {
            own.push(Param::new("visible", "visible", ParamKind::bool(true)));
        }
        let place = vec![
            pair_row("position", "position", [("x", "x", 0.1, 2, None), ("y", "y", 0.1, 2, None)]),
            pair_row("size", "scale, rot°", [("scale", "s", 0.01, 3, Some(0.02)), ("rot", "r", 0.5, 1, None)]),
        ];
        let mut pen = vec![pen_row(pens, layer.pen_id.as_deref().unwrap_or_default())];
        if !owned {
            pen.extend([
                Param::new("draw", "draw strokes", ParamKind::bool(true)),
                Param::new("occluder", "occluder (masks below)", ParamKind::bool(false)),
                Param::new("receives_occlusion", "receives occlusion", ParamKind::bool(true)),
                Param::new("region", "region: effects apply to layers below", ParamKind::bool(false)).tooltip(
                    "Adjustment-layer mode: this layer's silhouette becomes a mask and its effect stack is applied to the layers below it, clipped to the region. The layer itself is never drawn or plotted.",
                ),
                Param::new("continuous", "continuous lines", ParamKind::bool(false))
                    .visible_when("region", true)
                    .tooltip("Instead of lifting the pen at the region edge, each path below is stitched back into one continuous path."),
                Param::new("occlusion_margin_mm", "margin (mm)", ParamKind::number(Some(-20.0), Some(20.0), 0.0, 0.25, 2))
                    .tooltip("+ opens a gap, - bleeds under"),
                groups_row("occlude_groups", "occludes into", "When this layer occludes: which groups it masks. None on: every layer below."),
                groups_row("receives_groups", "receives from", "Group channels this layer listens to, on top of the global mask. None on: global only."),
            ]);
        }
        let parts = vec![(Part::Layer, "Layer", own), (Part::Placement, "Placement", place), (Part::Pen, if owned { "Pen" } else { "Pen & occlusion" }, pen)];
        let all: Vec<Param> = parts.iter().flat_map(|(_, _, rows)| rows.iter().cloned()).collect();
        open_fields(&all, &mut fields);
        let opened = fields.clone();
        LayerForm { parts, fields, opened }
    }

    /// The patch of what changed since the form opened. Placement is stored whole, from all four
    /// fields, as the web recomposes it.
    pub fn patch(&self) -> Map<String, Value> {
        let changed = |key: &str| self.fields.get(key) != self.opened.get(key);
        let mut patch = Map::new();
        if changed("name")
            && let Some(name) = self.fields.text("name")
        {
            patch.insert("name".into(), json!(name));
        }
        for key in ["visible", "draw", "occluder", "receives_occlusion", "region"] {
            if changed(key)
                && let Some(on) = self.fields.bool(key)
            {
                patch.insert(key.into(), json!(on));
            }
        }
        if changed("continuous")
            && let Some(on) = self.fields.bool("continuous")
        {
            patch.insert("region_boundary".into(), json!(if on { "continuous" } else { "cut" }));
        }
        if changed("occlusion_margin_mm")
            && let Some(margin) = self.fields.number("occlusion_margin_mm")
        {
            patch.insert("occlusion_margin_mm".into(), json!(margin));
        }
        if changed("pen") {
            let id = self.fields.text("pen").unwrap_or_default();
            patch.insert("pen_id".into(), if id.is_empty() { Value::Null } else { json!(id) });
        }
        for key in ["occlude_groups", "receives_groups"] {
            if changed(key) {
                let held = self.fields.text(key).unwrap_or_default();
                patch.insert(key.into(), json!(GROUPS.iter().filter(|g| held.contains(**g)).collect::<Vec<_>>()));
            }
        }
        if ["x", "y", "scale", "rot"].iter().any(|key| changed(key)) {
            let n = |key: &str| self.fields.number(key).unwrap_or(0.0);
            let t = compose(n("x"), n("y"), n("scale"), n("rot"));
            patch.insert("transform".into(), json!(t));
        }
        patch
    }

    /// The collapsed row's readout of a part: visibility, the position, or nothing (the pen row shows its swatch).
    pub fn readout(&self, part: Part) -> String {
        match part {
            Part::Layer => if self.fields.bool("visible").unwrap_or(true) { "visible" } else { "hidden" }.to_owned(),
            Part::Placement => {
                let n = |key: &str| self.fields.number(key).unwrap_or(0.0);
                format!("{}, {}", short(n("x"), 2), short(n("y"), 2))
            }
            Part::Pen => String::new(),
        }
    }
}

/// Writes `patch` into the inspector's copy of the layer, so the panels show it before the engine answers.
pub fn apply_patch(layer: &mut ProjectLayer, patch: &Map<String, Value>) {
    for (key, value) in patch {
        match key.as_str() {
            "name" => layer.name = value.as_str().unwrap_or_default().to_owned(),
            "visible" => layer.visible = value.as_bool().unwrap_or(layer.visible),
            "draw" => layer.draw = value.as_bool().unwrap_or(layer.draw),
            "occluder" => layer.occluder = value.as_bool().unwrap_or(layer.occluder),
            "receives_occlusion" => layer.receives_occlusion = value.as_bool().unwrap_or(layer.receives_occlusion),
            "region" => layer.region = value.as_bool().unwrap_or(layer.region),
            "region_boundary" => layer.region_boundary = value.as_str().map(str::to_owned),
            "occlusion_margin_mm" => layer.occlusion_margin_mm = value.as_f64().unwrap_or(layer.occlusion_margin_mm),
            "pen_id" => layer.pen_id = value.as_str().map(str::to_owned),
            "occlude_groups" => layer.occlude_groups = serde_json::from_value(value.clone()).unwrap_or_default(),
            "receives_groups" => layer.receives_groups = serde_json::from_value(value.clone()).unwrap_or_default(),
            "transform" => layer.transform = serde_json::from_value(value.clone()).unwrap_or(layer.transform),
            _ => {}
        }
    }
}

/// The layer's value of a patchable field, as JSON.
pub fn layer_value(layer: &ProjectLayer, key: &str) -> Option<Value> {
    Some(match key {
        "name" => json!(layer.name),
        "visible" => json!(layer.visible),
        "draw" => json!(layer.draw),
        "occluder" => json!(layer.occluder),
        "receives_occlusion" => json!(layer.receives_occlusion),
        "region" => json!(layer.region),
        "region_boundary" => json!(layer.region_boundary.as_deref().unwrap_or("cut")),
        "occlusion_margin_mm" => json!(layer.occlusion_margin_mm),
        "pen_id" => json!(layer.pen_id),
        "occlude_groups" => json!(layer.occlude_groups),
        "receives_groups" => json!(layer.receives_groups),
        "transform" => json!(layer.transform),
        _ => return None,
    })
}
