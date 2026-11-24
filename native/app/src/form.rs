//! A parameter form built at runtime from a module's JSON Schema, the native counterpart of the web's
//! `forms.js`: one row per property, in the schema's order, the control chosen by the property's
//! type and tags, with grouped properties collapsed into a section each after the plain ones.
//!
//! The form shows values in the current view and keeps the machine frame for what it stores: in a
//! portrait project the `viewAxis`, `viewAngle`, `viewRotate`, `viewOrient` and `viewSize` tags map a
//! value and its label for display, exactly as `fieldViewTransform` and `viewmap.js` do, and
//! [`Form::edits`] maps an edited value back. Only the properties the user changed are reported, so
//! a value the display rounds is never written back by an edit of another row.

use crate::server::{Asset, Catalog};
use craft::ui::buttons::IconButton;
use craft::ui::contract::{Bind, Props as _, Show as _, ShowContainer as _};
use craft::ui::layout_components::Row;
use craft::ui::patterns::form_dialogs::{DialogFields, FieldValue, Param, ParamKind, ParamRows, open_fields};
use craft::ui::pickers::Select;
use craft::ui::primitives::IconSpec;
use craft::ui::runtime::env::Label;
use craft::ui::sections::{HeaderStrength, TitleRow};
use craft::ui::text::TextField;
use craft::ui::value_drag::SliderScale;
use craft::behavior::IconId;
use craft::ui::contract::Entry;
use egui::Ui;
use serde_json::{Map, Value};
use std::collections::HashMap;

/// What a form reads besides the schema and the values: whether the project is shown in portrait,
/// and the lists its pickers choose from.
pub struct Ctx<'a> {
    pub portrait: bool,
    pub catalog: &'a Catalog,
}

/// How a row's value goes back to JSON.
#[derive(Clone, Copy, Debug, PartialEq)]
enum Out {
    Integer,
    Number,
    Bool,
    Text,
    /// A select whose ids are the JSON of numbers (`"90"`): stored as an integer or a number.
    NumberChoice { integer: bool },
}

/// The display mapping of a portrait-tagged number.
#[derive(Clone, Copy, Debug, PartialEq)]
enum View {
    /// `viewAxis` on the y field: shown negated.
    Negate,
    /// `viewAngle`: shown a quarter turn on, modulo the period.
    Angle(f64),
    /// `viewSize`: shown times the aspect factor.
    Size(f64),
}

impl View {
    fn show(self, v: f64) -> f64 {
        match self {
            View::Negate => -v,
            View::Angle(period) => rot_to_display(v, period, true),
            View::Size(f) => (v * f * 100.0).round() / 100.0,
        }
    }

    fn store(self, v: f64) -> f64 {
        match self {
            View::Negate => -v,
            View::Angle(period) => rot_to_stored(v, period, true),
            View::Size(f) => v / f,
        }
    }
}

/// `viewmap.js` `rotToDisplay`: displayed = (stored + 90) mod period in portrait.
pub fn rot_to_display(v: f64, period: f64, portrait: bool) -> f64 {
    if !portrait {
        return v;
    }
    ((v + 90.0) % period + period) % period
}

/// `viewmap.js` `rotToStored`: stored = (displayed - 90) mod period in portrait.
pub fn rot_to_stored(v: f64, period: f64, portrait: bool) -> f64 {
    if !portrait {
        return v;
    }
    ((v - 90.0) % period + period) % period
}

/// `viewmap.js` `sizeFactor`: the displayed width over the stored one of a `viewSize` field, from the
/// image the schema's first asset property names and the `viewRotate` field; `None` when the image
/// is not known.
fn size_factor(values: &Map<String, Value>, properties: &Map<String, Value>, assets: &[Asset]) -> Option<f64> {
    let image_key = properties.iter().find(|(_, p)| format_of(p) == Some("asset")).map(|(key, _)| key)?;
    let name = values.get(image_key).and_then(Value::as_str).filter(|name| !name.is_empty())?;
    let asset = assets.iter().find(|asset| asset.name == name).filter(|asset| asset.width > 0.0 && asset.height > 0.0)?;
    let rotate_key = properties.iter().find(|(_, p)| truthy(p.get("viewRotate"))).map(|(key, _)| key);
    let rotate = rotate_key.and_then(|key| values.get(key)).and_then(Value::as_f64).unwrap_or(0.0);
    let (w, h) = if rotate == 90.0 || rotate == 270.0 { (asset.height, asset.width) } else { (asset.width, asset.height) };
    (w > 0.0).then_some(h / w)
}

fn truthy(value: Option<&Value>) -> bool {
    match value {
        Some(Value::Bool(on)) => *on,
        Some(Value::Null) | None => false,
        Some(Value::Number(n)) => n.as_f64() != Some(0.0),
        Some(_) => true,
    }
}

/// The property's own `format`, or that of the first `anyOf` member that has one.
fn format_of(spec: &Value) -> Option<&str> {
    spec.get("format").and_then(Value::as_str).or_else(|| spec.get("anyOf")?.as_array()?.iter().find_map(|a| a.get("format")?.as_str()))
}

/// Pydantic writes an optional as `anyOf`: the first member with a `type` is the property's shape.
fn concrete(spec: &Value) -> &Value {
    if spec.get("type").is_some() {
        return spec;
    }
    spec.get("anyOf").and_then(Value::as_array).and_then(|members| members.iter().find(|m| m.get("type").is_some())).unwrap_or(spec)
}

/// `forms.js` `stepFor`: the coarse step of a bounded number by its span; `None` ("any") unbounded.
fn step_for(min: Option<f64>, max: Option<f64>) -> Option<f64> {
    let span = max? - min?;
    Some(if span <= 2.0 {
        0.01
    } else if span <= 20.0 {
        0.1
    } else {
        1.0
    })
}

/// The digits after the decimal mark of a quantum (`0.001` is 3).
fn decimals_of(step: f64) -> u32 {
    (-step.log10()).ceil().max(0.0) as u32
}

/// Replaces the first stand-alone `x` or `y` of `title` with the other letter: `fieldViewTransform`'s
/// `mapTitle` for `viewAxis`.
fn swap_axis(title: &str) -> String {
    swap_word(title, |word| match word {
        "x" => Some("y"),
        "y" => Some("x"),
        _ => None,
    })
}

/// Whether `title` has a stand-alone `y` (the field whose display is negated).
fn has_word(title: &str, wanted: &str) -> bool {
    words(title).any(|(_, word)| word == wanted)
}

/// The words of `text` (runs of letters, digits and `_`) with their byte offsets.
fn words(text: &str) -> impl Iterator<Item = (usize, &str)> {
    let mut out = Vec::new();
    let mut start = None;
    for (at, c) in text.char_indices().chain(std::iter::once((text.len(), ' '))) {
        let inside = c.is_alphanumeric() || c == '_';
        match (start, inside) {
            (None, true) => start = Some(at),
            (Some(from), false) => {
                out.push((from, &text[from..at]));
                start = None;
            }
            _ => {}
        }
    }
    out.into_iter()
}

/// `title` with its first word that `swap` maps replaced.
fn swap_word(title: &str, swap: impl Fn(&str) -> Option<&'static str>) -> String {
    for (at, word) in words(title) {
        if let Some(other) = swap(word) {
            return format!("{}{}{}", &title[..at], other, &title[at + word.len()..]);
        }
    }
    title.to_owned()
}

/// `forms.js` `swapOrient`: the label of a `viewOrient` option in portrait.
fn swap_orient(option: &str) -> &str {
    match option {
        "horizontal" => "vertical",
        "vertical" => "horizontal",
        other => other,
    }
}

/// The JSON of a number as a select id: `90` for an integer, else the shortest form.
fn number_id(value: &Value) -> Option<String> {
    match value {
        Value::Number(n) => Some(n.to_string()),
        Value::String(s) => Some(s.clone()),
        _ => None,
    }
}

/// What a row of the form remembers to write its value back.
struct Field {
    out: Out,
    view: Option<View>,
}

/// A form over one module's params: its rows, the values they edit and what was there when it opened.
pub struct Form {
    /// Names the form's rows apart from the other forms of the panel.
    salt: String,
    plain: Vec<Param>,
    /// `(group, open at first, rows)` in the order the groups first appear.
    groups: Vec<(String, bool, Vec<Param>)>,
    /// Every row in one list: the plain ones, then each group's header and its rows, which show while the header's
    /// open key holds. One list is one label column, so the groups' labels line up with the plain rows'.
    rows: Vec<Param>,
    pub fields: DialogFields,
    opened: DialogFields,
    meta: HashMap<String, Field>,
    /// The properties no row shows (lists, objects, references), by name.
    pub skipped: Vec<String>,
    /// The first bounded number of the schema (a slider row; `frame` passed over), as `(key, decimals)`: the
    /// collapsed row's readout.
    readout: Option<(String, u32)>,
    /// Sliders stacked (label and value on one line, the slider under them). Off everywhere since the 2026-11-23 look
    /// (`look.rs`: the slider sits on its label's line); kept for a surface that wants the old layout.
    pub stacked: bool,
    /// Each slider row's decimals and each row's tooltip, by key: what a bench's locked row draws again (`bench_dial.rs`).
    places: HashMap<String, u32>,
    tips: HashMap<String, Label>,
    /// The fields a bench's rows have changed since the form was built ([`Form::bench_edits`]).
    touched: std::cell::RefCell<std::collections::HashSet<String>>,
}

/// The field that holds whether a group of a form is open.
pub(crate) fn group_key(group: &str) -> String {
    format!("{GROUP_PREFIX}{group}")
}

const GROUP_PREFIX: &str = "group-open:";

/// A group's header: a caption-strength title row whose disclosure opens and closes the rows under it.
pub(crate) fn group_header(group: &str) -> Param {
    let key = group_key(group);
    let title = Label::from(group.to_owned());
    Param::custom(key.clone(), title.clone(), move |ui, fields, _| {
        let mut open = fields.bool(&key).unwrap_or(false);
        let shown = TitleRow::new(title.clone()).strength(HeaderStrength::Caption).disclosure(Bind::bound(&mut open)).show(ui);
        if fields.bool(&key) != Some(open) {
            fields.set(key.as_str(), FieldValue::Bool(open));
        }
        shown.edit.response
    })
    .full_width()
}

/// What a pass of the form reports.
#[derive(Default)]
pub struct FormOutput {
    /// A row changed a value this pass.
    pub changed: bool,
    /// The asset row whose upload button was pressed, by key.
    pub upload: Option<String>,
}

/// The key under which an asset row reports its upload button.
fn upload_key(key: &str) -> String {
    format!("{key}.upload")
}

impl Form {
    /// The form of `schema` over `values` (the module's defaults with the stored params over them).
    pub fn build(salt: impl Into<String>, schema: &Value, values: &Map<String, Value>, ctx: &Ctx<'_>) -> Form {
        let empty = Map::new();
        let properties = schema.get("properties").and_then(Value::as_object).unwrap_or(&empty);
        let mut form = Form {
            salt: salt.into(),
            plain: Vec::new(),
            groups: Vec::new(),
            rows: Vec::new(),
            fields: DialogFields::new(),
            opened: DialogFields::new(),
            meta: HashMap::new(),
            skipped: Vec::new(),
            readout: None,
            stacked: false,
            places: HashMap::new(),
            tips: HashMap::new(),
            touched: Default::default(),
        };
        for (key, spec) in properties {
            if truthy(spec.get("hidden")) {
                continue;
            }
            let Some(param) = form.row(key, spec, values.get(key).or_else(|| spec.get("default")), values, properties, ctx) else {
                form.skipped.push(key.clone());
                continue;
            };
            let param = match spec.get("description").and_then(Value::as_str) {
                Some(text) => {
                    form.tips.insert(key.clone(), Label::from(text.to_owned()));
                    param.tooltip(Label::from(text.to_owned()))
                }
                None => param,
            };
            match spec.get("group").and_then(Value::as_str) {
                Some(group) => match form.groups.iter_mut().find(|(name, ..)| name == group) {
                    Some((_, _, rows)) => rows.push(param),
                    None => form.groups.push((group.to_owned(), truthy(spec.get("groupOpen")), vec![param])),
                },
                None => form.plain.push(param),
            }
        }
        let all: Vec<Param> = form.plain.iter().chain(form.groups.iter().flat_map(|(_, _, rows)| rows)).cloned().collect();
        open_fields(&all, &mut form.fields);
        form.rows = form.plain.clone();
        for (group, first, rows) in &form.groups {
            form.fields.set(group_key(group), FieldValue::Bool(*first));
            form.rows.push(group_header(group));
            form.rows.extend(rows.iter().cloned().map(|row| row.visible_when(group_key(group), true)));
        }
        form.opened = form.fields.clone();
        form
    }

    /// The collapsed row's readout: the first bounded number of the schema as its field shows it, or `None`.
    pub fn readout(&self) -> Option<String> {
        let (key, places) = self.readout.as_ref()?;
        let value = match self.fields.get(key)? {
            FieldValue::Int(i) => *i as f64,
            FieldValue::Number(n) => *n,
            _ => return None,
        };
        Some(crate::layer_form::short(value, *places as usize))
    }

    /// The row of one property, its value set in the fields; `None` for a shape no row shows.
    fn row(&mut self, key: &str, spec: &Value, value: Option<&Value>, values: &Map<String, Value>, properties: &Map<String, Value>, ctx: &Ctx<'_>) -> Option<Param> {
        let s = concrete(spec);
        let kind = s.get("type").and_then(Value::as_str);
        let tag = |name: &str| truthy(spec.get(name));
        let mut title = spec.get("title").and_then(Value::as_str).unwrap_or(key).to_owned();
        let format = format_of(spec);
        let options = s.get("enum").and_then(Value::as_array);
        let set = |fields: &mut DialogFields, v: FieldValue| fields.set(key, v);
        let text_value = || value.and_then(Value::as_str).unwrap_or_default().to_owned();

        if format == Some("asset") {
            set(&mut self.fields, FieldValue::Text(text_value()));
            self.meta.insert(key.to_owned(), Field { out: Out::Text, view: None });
            return Some(asset_row(key, &title, &text_value(), &ctx.catalog.assets));
        }
        if format == Some("library-hand") {
            set(&mut self.fields, FieldValue::Text(text_value()));
            self.meta.insert(key.to_owned(), Field { out: Out::Text, view: None });
            let Some(hands) = &ctx.catalog.hands else { return Some(text_row(key, &title, 1)) };
            let mut options: Vec<(String, Label)> = hands.iter().map(|(id, label)| (id.clone(), Label::from(label.clone()))).collect();
            let current = text_value();
            if !current.is_empty() && !hands.iter().any(|(id, _)| *id == current) {
                options.push((current.clone(), Label::from(format!("{current} (missing)"))));
            }
            return Some(Param::new(key, Label::from(title), ParamKind::choice(options, None)));
        }
        if format == Some("font") {
            set(&mut self.fields, FieldValue::Text(text_value()));
            self.meta.insert(key.to_owned(), Field { out: Out::Text, view: None });
            return Some(font_row(key, &title, &text_value(), ctx.catalog));
        }
        if let Some(options) = options {
            let numeric = matches!(kind, Some("integer" | "number"));
            let rotate = ctx.portrait && tag("viewRotate");
            let orient = ctx.portrait && tag("viewOrient");
            let mut ids = Vec::new();
            // `enumLabels`, beside `enum` in the same order: the words each option shows (a bench's own schema hint).
            let labels = s.get("enumLabels").and_then(Value::as_array);
            for (at, option) in options.iter().enumerate() {
                let Some(id) = number_id(option) else { continue };
                let label = if rotate {
                    // The enum lists what is shown (0/90/180/270); the id is what it stores.
                    let stored = rot_to_stored(option.as_f64().unwrap_or(0.0), 360.0, true);
                    let stored = if kind == Some("integer") { Value::from(stored.round() as i64) } else { Value::from(stored) };
                    ids.push((number_id(&stored).unwrap_or_default(), Label::from(id)));
                    continue;
                } else if orient {
                    swap_orient(&id).to_owned()
                } else if let Some(words) = labels.and_then(|l| l.get(at)).and_then(Value::as_str) {
                    words.to_owned()
                } else {
                    id.clone()
                };
                ids.push((id, Label::from(label)));
            }
            if ids.is_empty() {
                return None;
            }
            let current = value.and_then(number_id);
            if let Some(current) = current {
                set(&mut self.fields, FieldValue::Text(current));
            }
            let out = if numeric { Out::NumberChoice { integer: kind == Some("integer") } } else { Out::Text };
            self.meta.insert(key.to_owned(), Field { out, view: None });
            return Some(Param::new(key, Label::from(title), ParamKind::choice(ids, None)));
        }
        match kind {
            Some("boolean") => {
                set(&mut self.fields, FieldValue::Bool(value.and_then(Value::as_bool).unwrap_or(false)));
                self.meta.insert(key.to_owned(), Field { out: Out::Bool, view: None });
                Some(Param::new(key, Label::from(title), ParamKind::bool(false)))
            }
            Some("number" | "integer") => {
                let integer = kind == Some("integer");
                let bound = |a: &str, b: &str| s.get(a).or_else(|| s.get(b)).and_then(Value::as_f64);
                let (min, max) = (bound("minimum", "exclusiveMinimum"), bound("maximum", "exclusiveMaximum"));
                let mut view = None;
                let mut step = if integer { Some(1.0) } else { step_for(min, max) };
                if ctx.portrait {
                    if tag("viewAxis") {
                        // Only the field whose own axis letter is y is negated; the x field swaps its label only.
                        let is_y = has_word(&title, "y");
                        title = swap_axis(&title);
                        view = is_y.then_some(View::Negate);
                    } else if let Some(period) = spec.get("viewAngle").and_then(Value::as_f64).filter(|p| *p > 0.0) {
                        view = Some(View::Angle(period));
                    } else if tag("viewSize") {
                        match size_factor(values, properties, &ctx.catalog.assets) {
                            Some(f) => {
                                view = Some(View::Size(f));
                                step = Some(0.1);
                            }
                            None => title = swap_word(&title, |word| (word == "Width").then_some("Height")),
                        }
                    }
                }
                let (dmin, dmax) = match view {
                    Some(View::Negate) => (max.map(|m| -m), min.map(|m| -m)),
                    Some(View::Size(f)) => (min.map(|m| m * f), max.map(|m| m * f)),
                    _ => (min, max),
                };
                let stored = value.and_then(Value::as_f64).unwrap_or(dmin.unwrap_or(0.0));
                let shown = view.map_or(stored, |view| view.show(stored));
                self.meta.insert(key.to_owned(), Field { out: if integer { Out::Integer } else { Out::Number }, view });
                let label = Label::from(title);
                // A seed is a whole-number field with the framework's Random button, not a slider over billions.
                if integer && key == "seed" {
                    set(&mut self.fields, FieldValue::Int(shown.round() as i64));
                    let param = Param::new(key, label, ParamKind::int(dmin.map(|m| m as i64), dmax.map(|m| m as i64), 0));
                    return Some(if dmin.is_some() && dmax.is_some() { param.randomize() } else { param });
                }
                match (dmin, dmax) {
                    (Some(lo), Some(hi)) if hi > lo => {
                        // forms.js quantizes to the fine step, one decimal under the coarse one.
                        let places = if integer { 0 } else { decimals_of(step.unwrap_or(0.01) / 10.0) };
                        // A frame of a sequence says where in time, not how the step looks: not the readout.
                        if self.readout.is_none() && key != "frame" {
                            self.readout = Some((key.to_owned(), places));
                        }
                        set(&mut self.fields, if integer { FieldValue::Int(shown.round() as i64) } else { FieldValue::Number(shown.clamp(lo, hi)) });
                        self.places.insert(key.to_owned(), places);
                        Some(Param::new(key, label, ParamKind::range(lo, hi, shown.clamp(lo, hi), SliderScale::Linear)).decimals(places))
                    }
                    _ if integer => {
                        set(&mut self.fields, FieldValue::Int(shown.round() as i64));
                        Some(Param::new(key, label, ParamKind::int(dmin.map(|m| m as i64), dmax.map(|m| m as i64), 0)))
                    }
                    _ => {
                        set(&mut self.fields, FieldValue::Number(shown));
                        let (step, places) = match step {
                            Some(step) => (step, decimals_of(step / 10.0)),
                            None => (0.1, 3),
                        };
                        Some(Param::new(key, label, ParamKind::number(dmin, dmax, shown, step, places)))
                    }
                }
            }
            Some("string") => {
                set(&mut self.fields, FieldValue::Text(text_value()));
                self.meta.insert(key.to_owned(), Field { out: Out::Text, view: None });
                let lines = if format == Some("textarea") { 3 } else { 1 };
                Some(text_row(key, &title, lines))
            }
            _ => None,
        }
    }

    /// A lock on each row `lockable` names (a bench's dials, J9 B): `lockable(key)` is `Some(locked)` for a row that
    /// takes a lock, with whether it starts locked. The locks are kept in the form's own values (`lock:{key}`).
    pub fn lock_rows(&mut self, lockable: &dyn Fn(&str) -> Option<bool>) {
        for row in &mut self.rows {
            let Some(on) = lockable(&row.key) else { continue };
            if !matches!(row.kind, ParamKind::Range { .. }) {
                continue;
            }
            let lock = crate::bench::dial::lock_key(&row.key);
            self.fields.set(lock.as_str(), FieldValue::Bool(on));
            let places = self.places.get(&row.key).copied();
            let tip = self.tips.get(&row.key).cloned();
            *row = crate::bench::dial::locked(row.clone(), places, tip);
        }
    }

    /// Every lock of the rows and whether it is on, by its field (`lock:{key}`).
    pub fn locks(&self) -> Vec<(String, bool)> {
        self.fields.iter().filter(|(k, _)| k.starts_with("lock:")).map(|(k, v)| (k.to_owned(), matches!(v, FieldValue::Bool(true)))).collect()
    }

    /// Shows the rows in one list: the plain rows, then each group under a header that opens and closes it; `open`
    /// keeps the groups' open state under `{prefix}{group}`. `seed` drives the Random buttons.
    pub fn show(&mut self, ui: &mut Ui, open: &mut HashMap<String, bool>, prefix: &str, seed: &mut u64) -> FormOutput {
        let mut out = FormOutput::default();
        for (group, first, _) in &self.groups {
            let held = *open.entry(format!("{prefix}{group}")).or_insert(*first);
            self.fields.set(group_key(group), FieldValue::Bool(held));
        }
        let Form { salt, rows, fields, stacked, .. } = self;
        if !rows.is_empty() {
            let mut list = ParamRows::new(Label::from(salt.clone()), rows, Bind::bound(fields)).seed(Bind::bound(seed));
            if *stacked {
                list = list.sliders(craft::ui::form::SliderFieldLayout::Stacked);
            }
            let shown = list.show(ui);
            out.changed |= shown.changed;
        }
        for (group, _, _) in &self.groups {
            if let Some(held) = self.fields.bool(&group_key(group)) {
                open.insert(format!("{prefix}{group}"), held);
            }
        }
        let pressed: Vec<String> = self.meta.keys().filter(|key| self.fields.remove(&upload_key(key)).is_some()).cloned().collect();
        out.upload = pressed.into_iter().next();
        out
    }

    /// The rows not shown, as one line, or `None` when every property has a row.
    pub fn not_shown(&self) -> Option<String> {
        (!self.skipped.is_empty()).then(|| format!("not shown: {}", self.skipped.join(", ")))
    }

    /// The properties the user changed since the form opened, as the JSON to store, in the
    /// machine frame.
    pub fn edits(&self) -> Vec<(String, Value)> {
        self.edits_where(|_, moved| moved)
    }

    /// A bench's edits: every field its rows have changed since the form was built, including one changed back to its
    /// opening value. The bench lays these over a recipe that already holds the earlier change (a choice turned back,
    /// a box unticked again), so `edits`, which leaves out a field back at its opening value, would keep the change.
    pub fn bench_edits(&self) -> Vec<(String, Value)> {
        for (key, _) in self.edits_where(|_, moved| moved) {
            self.touched.borrow_mut().insert(key);
        }
        self.edits_where(|key, moved| moved || self.touched.borrow().contains(key))
    }

    fn edits_where(&self, keep: impl Fn(&str, bool) -> bool) -> Vec<(String, Value)> {
        let mut out = Vec::new();
        for (key, field) in &self.meta {
            let now = self.fields.get(key);
            if !keep(key, now != self.opened.get(key)) {
                continue;
            }
            let Some(now) = now else { continue };
            let number = match now {
                FieldValue::Int(i) => Some(*i as f64),
                FieldValue::Number(n) => Some(*n),
                _ => None,
            };
            let value = match field.out {
                Out::Bool => match now {
                    FieldValue::Bool(on) => Value::from(*on),
                    _ => continue,
                },
                Out::Text => match now {
                    FieldValue::Text(text) => Value::from(text.clone()),
                    _ => continue,
                },
                Out::Integer | Out::Number => {
                    let Some(shown) = number else { continue };
                    let stored = field.view.map_or(shown, |view| view.store(shown));
                    if field.out == Out::Integer { Value::from(stored.round() as i64) } else { Value::from(stored) }
                }
                Out::NumberChoice { integer } => {
                    let Some(n) = (match now {
                        FieldValue::Text(id) => id.parse::<f64>().ok(),
                        _ => number,
                    }) else {
                        continue;
                    };
                    if integer { Value::from(n.round() as i64) } else { Value::from(n) }
                }
            };
            out.push((key.clone(), value));
        }
        out.sort_by(|a, b| a.0.cmp(&b.0));
        out
    }
}

/// A single- or multi-line text row that stores what was typed once the edit is committed (Enter,
/// Tab, or leaving the field), not on every keystroke.
pub fn text_row(key: &str, title: &str, lines: usize) -> Param {
    let name = Label::from(title.to_owned());
    let own = key.to_owned();
    Param::custom(key, name.clone(), move |ui, fields, _| {
        let value = fields.text(&own).unwrap_or_default().to_owned();
        let mut field = TextField::new(name.clone(), Bind::given(value)).id_salt("text");
        if lines > 1 {
            field = field.lines(lines);
        }
        let shown = field.show(ui);
        if let Some(typed) = shown.events.committed() {
            fields.set(own.as_str(), FieldValue::Text(typed.clone()));
        }
        shown.response
    })
}

/// The entries of an asset select: "none", every asset (a sequence with its frame count), and the
/// stored name marked missing when the project no longer has it.
fn asset_entries(current: &str, assets: &[Asset]) -> Vec<Entry<String>> {
    let mut entries = vec![Entry::new(String::new(), "none")];
    for asset in assets {
        let label = if asset.frames > 1 { format!("{} ({} frames)", asset.name, asset.frames) } else { asset.name.clone() };
        entries.push(Entry::new(asset.name.clone(), label));
    }
    if !current.is_empty() && !assets.iter().any(|asset| asset.name == current) {
        entries.push(Entry::new(current.to_owned(), format!("{current} (missing)")));
    }
    entries
}

/// An asset row: a select over the project's images and a button that uploads one.
fn asset_row(key: &str, title: &str, current: &str, assets: &[Asset]) -> Param {
    let entries = asset_entries(current, assets);
    let name = Label::from(title.to_owned());
    let own = key.to_owned();
    Param::custom(key, name.clone(), move |ui, fields, _| {
        let value = fields.text(&own).unwrap_or_default().to_owned();
        let mut response = None;
        let _ = Row::new().show(ui, |ui, _| {
            let picked = Select::new(name.clone(), Bind::given(value.clone()), &entries).show(ui);
            if let Some(id) = picked.value() {
                fields.set(own.as_str(), FieldValue::Text(id.clone()));
            }
            let upload = IconButton::new(IconSpec::svg(IconId::new("folder_open"))).label("Upload an image").tooltip("Upload an image").show(ui);
            if upload.clicked() {
                fields.set(upload_key(&own), FieldValue::Bool(true));
            }
            response = Some(picked.response);
        });
        response.unwrap_or_else(|| ui.response())
    })
    .companions([upload_key(key)])
}

/// A font row: a searchable select over the bundled, uploaded and system fonts, under a heading each.
fn font_row(key: &str, title: &str, current: &str, catalog: &Catalog) -> Param {
    let mut entries = Vec::new();
    for (source, heading) in [("bundled", "Bundled"), ("uploaded", "Uploaded"), ("system", "System")] {
        let fonts: Vec<_> = catalog.fonts.iter().filter(|font| font.source == source).collect();
        if fonts.is_empty() {
            continue;
        }
        entries.push(Entry::heading(heading));
        entries.extend(fonts.into_iter().map(|font| Entry::new(font.id.clone(), font.label.clone())));
    }
    if !current.is_empty() && !catalog.fonts.iter().any(|font| font.id == current) {
        entries.push(Entry::new(current.to_owned(), format!("{current} (missing)")));
    }
    let name = Label::from(title.to_owned());
    let own = key.to_owned();
    Param::custom(key, name.clone(), move |ui, fields, _| {
        let value = fields.text(&own).unwrap_or_default().to_owned();
        let picked = Select::new(name.clone(), Bind::given(value), &entries).searchable().show(ui);
        if let Some(id) = picked.value() {
            fields.set(own.as_str(), FieldValue::Text(id.clone()));
        }
        picked.response
    })
}

/// A random number below `n` from the SplitMix64 sequence at `state`, which advances.
pub fn random_below(state: &mut u64, n: u64) -> u64 {
    *state = state.wrapping_add(0x9E37_79B9_7F4A_7C15);
    let mut z = *state;
    z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
    z ^= z >> 31;
    if n == 0 { 0 } else { z % n }
}

/// `compose.js` `rollSeed`: a fresh `seed` for a new effect, when the schema has one.
pub fn roll_seed(schema: &Value, params: &mut Map<String, Value>, state: &mut u64) {
    let Some(spec) = schema.get("properties").and_then(|p| p.get("seed")) else { return };
    if !matches!(spec.get("type").and_then(Value::as_str), Some("integer" | "number")) {
        return;
    }
    let max = spec.get("maximum").and_then(Value::as_f64).unwrap_or(99999.0).max(0.0);
    params.insert("seed".to_owned(), Value::from(random_below(state, max as u64 + 1)));
}

/// `viewmap.js` `applyViewDefaults`: in portrait, the default of every `viewRotate` / `viewAngle`
/// property is what reads as that default on screen.
pub fn apply_view_defaults(schema: &Value, params: &mut Map<String, Value>, portrait: bool) {
    let Some(properties) = schema.get("properties").and_then(Value::as_object).filter(|_| portrait) else { return };
    for (key, spec) in properties {
        let Some(held) = params.get(key).and_then(Value::as_f64) else { continue };
        let period = if truthy(spec.get("viewRotate")) { 360.0 } else if let Some(period) = spec.get("viewAngle").and_then(Value::as_f64) { period } else { continue };
        let stored = rot_to_stored(held, period, true);
        let integer = params.get(key).is_some_and(|v| v.is_i64() || v.is_u64());
        params.insert(key.clone(), if integer { Value::from(stored.round() as i64) } else { Value::from(stored) });
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rotation_maps_like_viewmap() {
        assert_eq!(rot_to_display(270.0, 360.0, true), 0.0);
        assert_eq!(rot_to_stored(0.0, 360.0, true), 270.0);
        assert_eq!(rot_to_display(90.0, 180.0, true), 0.0);
    }

    #[test]
    fn axis_titles_swap_one_letter() {
        assert_eq!(swap_axis("Map x (mm)"), "Map y (mm)");
        assert_eq!(swap_axis("Map y (mm)"), "Map x (mm)");
        assert!(has_word("Map y (mm)", "y"));
        assert!(!has_word("Pivot dy", "y"));
    }

    /// A bench's row turned back to its opening value still applies (the recipe already holds the earlier change);
    /// the inspector's `edits` leaves it out, as before. Option labels show the `enumLabels` words.
    #[test]
    fn a_choice_turned_back_is_a_bench_edit() {
        let schema = serde_json::json!({"properties": {"style": {"type": "string", "enum": ["a", "b"], "enumLabels": ["Alpha", "Beta"], "title": "Style"}}});
        let catalog = crate::server::Catalog::default();
        let mut form = Form::build("t", &schema, &serde_json::Map::new(), &Ctx { portrait: false, catalog: &catalog });
        assert!(form.bench_edits().is_empty());
        form.fields.set("style", FieldValue::Text("b".into()));
        assert_eq!(form.bench_edits(), vec![("style".to_owned(), Value::from("b"))]);
        form.fields.set("style", FieldValue::Text("a".into()));
        assert_eq!(form.bench_edits(), vec![("style".to_owned(), Value::from("a"))]);
        assert!(form.edits().is_empty());
        let row = form.rows.iter().find(|p| p.key == "style").expect("the style row");
        assert!(format!("{:?}", row.kind).contains("Beta"), "{:?}", row.kind);
    }
}
