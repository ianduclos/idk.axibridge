//! The inspector: the lead selected layer's own properties, its effect stack and its source, in the
//! web layer inspector's order (`compose.js` `renderLayerDetail`): Placement, Pen & occlusion,
//! Effects, then the generator. Each part is a section that opens and closes; the open state of a
//! layer section is kept by its name for the session, as the web keeps it by name.
//!
//! The inspector edits its copy of the layer in place and says what changed ([`Edit`]); the scene
//! decides when the engine hears of it (`Scene::store_when_released`): a drag previews or waits, and
//! one change is stored when the pointer lets go.

use crate::form::{self, Ctx, Form, text_row};
use crate::server::{Affine, Catalog, EffectStep, Modules, Pen, ProjectLayer};
use craft::behavior::IconId;
use craft::theme::Srgba;
use craft::ui::buttons::{Button, IconButton, ToggleButton};
use craft::ui::contract::{Bind, Entry, Props as _, Show as _, ShowContainer as _};
use craft::ui::display::{Shade, Text};
use craft::ui::layout_components::Row;
use craft::ui::menu::MenuItem;
use craft::ui::patterns::form_dialogs::{DialogFields, FieldValue, Param, ParamKind, ParamRows, open_fields};
use craft::ui::patterns::panels::Inspector;
use craft::ui::pickers::Select;
use craft::ui::choice::Checkbox;
use craft::ui::primitives::IconSpec;
use craft::ui::runtime::env::Label;
use craft::ui::sections::{Section, SectionStack};
use egui::Ui;
use serde_json::{Map, Value, json};
use std::cell::RefCell;
use std::collections::HashMap;

/// Which form of the layer an upload is for.
#[derive(Clone, Debug, PartialEq)]
pub enum FormRef {
    Effect(usize),
    Source,
}

/// An asset row's upload button was pressed: the file chosen goes into `key` of that form.
#[derive(Clone, Debug)]
pub struct UploadTarget {
    pub layer: String,
    pub form: FormRef,
    pub key: String,
}

/// What the inspector changed in its copy of the layer this pass.
pub enum Edit {
    /// The effect stack changed; `preview` when a param row moved (a drag may follow).
    Effects { preview: bool },
    /// Layer fields changed, as the patch that stores them.
    Layer(Map<String, Value>),
    /// The generator's params changed; the whole params to regenerate with.
    Source(Map<String, Value>),
    /// The Regenerate button: run the generator again with what it has.
    Regenerate,
    /// Ask for an image file to upload.
    Upload(UploadTarget),
}

/// The layer's own rows: placement, pen and occlusion, over one set of values.
struct LayerForm {
    sections: Vec<(&'static str, Vec<Param>)>,
    fields: DialogFields,
    opened: DialogFields,
}

/// The inspector's forms for one layer at one engine state, and what it keeps for the session.
#[derive(Default)]
pub struct State {
    /// The layer and the scene generation the forms were built from.
    of: Option<(String, u64)>,
    layer: Option<LayerForm>,
    effects: Vec<Option<Form>>,
    source: Option<Form>,
    /// Open state of sections and groups, by name: `section:Placement`, `step:{layer}:{i}`, ...
    open: HashMap<String, bool>,
    /// The Random buttons' sequence.
    pub seed: u64,
}

impl State {
    /// No forms yet; `seed` starts the Random buttons' sequence.
    pub fn new(seed: u64) -> Self {
        State { seed, ..State::default() }
    }

    /// Forms built again on the next pass, from whatever the scene then holds.
    pub fn invalidate(&mut self) {
        self.of = None;
    }

    /// Whether the forms show `layer` at `generation`.
    pub fn shows(&self, layer: &str, generation: u64) -> bool {
        self.of.as_ref().is_some_and(|(id, at)| id == layer && *at == generation)
    }

    /// Whether the forms show `layer` at any generation.
    pub fn shows_layer(&self, layer: &str) -> bool {
        self.of.as_ref().is_some_and(|(id, _)| id == layer)
    }

    /// Opens the section of a newly added effect step.
    fn open_step(&mut self, layer: &str, at: usize) {
        self.open.insert(format!("step:{layer}:{at}"), true);
    }
}

/// The groups A to D a layer can occlude into or receive from.
const GROUPS: [&str; 4] = ["A", "B", "C", "D"];

/// `canvas.js` decomposition of the affine: x, y, uniform scale and rotation in degrees.
fn placement(t: &Affine) -> (f64, f64, f64, f64) {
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

fn hex(color: Option<&str>) -> Srgba {
    let parsed = color.and_then(|c| c.strip_prefix('#')).filter(|c| c.len() == 6).and_then(|c| u32::from_str_radix(c, 16).ok()).unwrap_or(0x26241f);
    Srgba::rgb(((parsed >> 16) & 0xff) as f32 / 255.0, ((parsed >> 8) & 0xff) as f32 / 255.0, (parsed & 0xff) as f32 / 255.0)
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
    fn build(layer: &ProjectLayer, pens: &[Pen]) -> LayerForm {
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
            Param::new("x", "x", ParamKind::number(None, None, 0.0, 0.1, 2)),
            Param::new("y", "y", ParamKind::number(None, None, 0.0, 0.1, 2)),
            Param::new("scale", "scale", ParamKind::number(Some(0.02), None, 1.0, 0.01, 3)),
            Param::new("rot", "rot°", ParamKind::number(None, None, 0.0, 0.5, 1)),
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
        let mut sections = vec![("Layer", own), ("Placement", place), (if owned { "Pen" } else { "Pen & occlusion" }, pen)];
        sections.retain(|(_, rows)| !rows.is_empty());
        let all: Vec<Param> = sections.iter().flat_map(|(_, rows)| rows.iter().cloned()).collect();
        open_fields(&all, &mut fields);
        let opened = fields.clone();
        LayerForm { sections, fields, opened }
    }

    /// The patch of what changed since the form opened. Placement is stored whole, from all four
    /// fields, as the web recomposes it.
    fn patch(&self) -> Map<String, Value> {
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
}

/// Writes `patch` into the inspector's copy of the layer, so the panels show it before the engine answers.
fn apply_patch(layer: &mut ProjectLayer, patch: &Map<String, Value>) {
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

/// The module's defaults with `stored` over them: what a form shows.
fn merged(defaults: &Map<String, Value>, stored: &Map<String, Value>) -> Map<String, Value> {
    let mut values = defaults.clone();
    values.extend(stored.iter().map(|(k, v)| (k.clone(), v.clone())));
    values
}

/// What the inspector reads from the scene.
pub struct Input<'a> {
    pub modules: &'a Modules,
    pub catalog: &'a Catalog,
    pub portrait: bool,
    pub generation: u64,
    /// Whether the forms may be built again now: no edit is waiting and the engine is idle.
    pub may_rebuild: bool,
}

/// What kind of thing the layer's source is, for the header.
fn source_kind(layer: &ProjectLayer, modules: &Modules) -> String {
    let source = &layer.source;
    match source.kind.as_str() {
        "generator" => source.generator.as_ref().map_or_else(|| "generator".to_owned(), |id| modules.sources.get(id).map_or(id.clone(), |m| m.label.clone())),
        "svg" => "SVG file".to_owned(),
        "baked" => "baked".to_owned(),
        "tween" => "interpolation".to_owned(),
        other => other.to_owned(),
    }
}

/// Shows the inspector for `layer`, or the empty notice; returns what changed.
pub fn show(ui: &mut Ui, state: &mut State, layer: Option<&mut ProjectLayer>, input: &Input<'_>) -> Vec<Edit> {
    let Some(layer) = layer else {
        Inspector::new("Inspector").empty("Select a layer").show(ui, |_, _| {});
        state.of = None;
        return Vec::new();
    };
    if !state.shows_layer(&layer.id) || (!state.shows(&layer.id, input.generation) && input.may_rebuild) {
        rebuild(state, layer, input);
    }
    let kind = source_kind(layer, input.modules);
    let target = layer.id.clone();
    // A body may run twice in a pass (measuring, then the real run): it only records what was asked,
    // and the layer changes once, after the panel.
    let intents = RefCell::new(Intents::default());
    let shown: &ProjectLayer = layer;
    Inspector::new("Inspector").target(target.as_str()).header(Label::from(shown.name.clone())).kind(Label::from(kind)).show(ui, |ui, _| {
        layer_sections(ui, state);
        effects_section(ui, state, shown, input, &intents);
        source_section(ui, state, shown, input, &intents);
    });
    let mut edits = Vec::new();
    apply_layer_form(state, layer, &mut edits);
    apply_effects(state, layer, input, intents.borrow_mut().take(), &mut edits);
    apply_source(state, layer, input, &intents.borrow(), &mut edits);
    edits
}

/// What the panel's controls asked for this pass, recorded while it shows.
#[derive(Default)]
struct Intents {
    /// Header actions of the effect steps, each once.
    actions: Vec<StepAction>,
    /// The effect module picked in the Add select.
    added: Option<String>,
    /// A param row of an effect step changed a value.
    params_changed: bool,
    /// A param row of the generator changed a value.
    source_changed: bool,
    upload: Option<UploadTarget>,
    regenerate: bool,
}

impl Intents {
    fn act(&mut self, action: StepAction) {
        if !self.actions.contains(&action) {
            self.actions.push(action);
        }
    }

    /// The effect-stack part, leaving the rest.
    fn take(&mut self) -> Intents {
        Intents {
            actions: std::mem::take(&mut self.actions),
            added: self.added.take(),
            params_changed: self.params_changed,
            upload: self.upload.clone(),
            ..Intents::default()
        }
    }
}

fn rebuild(state: &mut State, layer: &ProjectLayer, input: &Input<'_>) {
    let ctx = Ctx { portrait: input.portrait, catalog: input.catalog };
    state.layer = Some(LayerForm::build(layer, &input.catalog.pens));
    state.effects = layer
        .effects
        .iter()
        .enumerate()
        .map(|(at, step)| input.modules.effects.get(&step.effect).map(|module| Form::build(format!("fx{at}"), &module.schema, &merged(&module.defaults, &step.params), &ctx)))
        .collect();
    state.source = match (&layer.source.generator, layer.source.kind.as_str()) {
        (Some(id), "generator" | "baked") => input.modules.sources.get(id).map(|module| {
            let stored = layer.source.params.clone().unwrap_or_default();
            Form::build("src", &module.schema, &merged(&module.defaults, &stored), &ctx)
        }),
        _ => None,
    };
    state.of = Some((layer.id.clone(), input.generation));
}

/// A section that opens and closes, its open state kept under `key` (open at first).
fn section<R>(ui: &mut Ui, open: &mut HashMap<String, bool>, key: String, title: impl Into<Label>, body: impl FnMut(&mut Ui) -> R) -> Option<R> {
    let mut is_open = *open.get(&key).unwrap_or(&true);
    let mut body = body;
    let mut out = None;
    let _ = Section::new(title).id_salt(key.as_str()).open(Bind::bound(&mut is_open)).show(ui, |ui, _| out = Some(body(ui)));
    open.insert(key, is_open);
    out
}

fn layer_sections(ui: &mut Ui, state: &mut State) {
    let State { layer: form, open, .. } = state;
    let Some(form) = form.as_mut() else { return };
    let LayerForm { sections, fields, .. } = form;
    for (title, rows) in sections.iter() {
        section(ui, open, format!("section:{title}"), *title, |ui| {
            ParamRows::new(Label::from(format!("layer {title}")), rows, Bind::bound(&mut *fields)).show(ui);
        });
    }
}

/// The layer rows' changes: written into the layer's copy and reported as the patch that stores them.
fn apply_layer_form(state: &mut State, layer: &mut ProjectLayer, edits: &mut Vec<Edit>) {
    let Some(form) = state.layer.as_ref() else { return };
    let patch = form.patch();
    // Only what differs from the copy is news: the patch keeps every changed field until stored.
    let mut fresh = Map::new();
    for (key, value) in &patch {
        let held = layer_value(layer, key);
        if held.as_ref() != Some(value) {
            fresh.insert(key.clone(), value.clone());
        }
    }
    if !fresh.is_empty() {
        apply_patch(layer, &fresh);
        edits.push(Edit::Layer(fresh));
    }
}

/// The layer's value of a patchable field, as JSON.
fn layer_value(layer: &ProjectLayer, key: &str) -> Option<Value> {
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

/// What a step's header asked for this pass.
#[derive(Clone, Copy, Debug, PartialEq)]
enum StepAction {
    Enable(usize, bool),
    Remove(usize),
    Move(usize, usize),
}

fn effects_section(ui: &mut Ui, state: &mut State, layer: &ProjectLayer, input: &Input<'_>, intents: &RefCell<Intents>) {
    let label_of = |id: &str| input.modules.effects.get(id).map_or_else(|| id.to_owned(), |module| module.label.clone());
    let entries: Vec<Entry<String>> = input
        .modules
        .effect_order
        .iter()
        .filter_map(|id| input.modules.effects.get(id))
        .map(|module| {
            let label = if module.available { module.label.clone() } else { format!("{} (unavailable)", module.label) };
            Entry::new(module.id.clone(), label).enabled(module.available)
        })
        .collect();
    let title = if layer.region { "Effects (region: applied to the layers below)" } else { "Effects" };
    let layer_id = layer.id.clone();
    let State { effects: forms, open, seed, .. } = state;
    let mut is_open = *open.get("section:Effects").unwrap_or(&true);
    let _ = Section::new(title).id_salt("section:Effects").open(Bind::bound(&mut is_open)).show(ui, |ui, _| {
        let picked = Select::new("Add effect", Bind::given(String::new()), &entries).placeholder("Add effect").id_salt("add-effect").show(ui);
        if let Some(id) = picked.value() {
            intents.borrow_mut().added = Some(id.clone());
        }
        let order: Vec<usize> = (0..layer.effects.len()).collect();
        let stack = SectionStack::new(&order);
        let rows = stack.rows();
        let count = order.len();
        let shown = stack.show(ui, |ui, _| {
            rows.each(ui, |ui, at, slot| {
                let at = *at;
                let step = &layer.effects[at];
                let key = format!("step:{layer_id}:{at}");
                let mut step_open = *open.get(&key).unwrap_or(&true);
                let enabled = step.enabled;
                let name = label_of(&step.effect);
                let title = if enabled { name.clone() } else { format!("{name} (off)") };
                let out = Section::new(Label::from(title))
                    .open(Bind::bound(&mut step_open))
                    .in_stack(slot)
                    .controls(|ui, _| {
                        let check = Checkbox::new(Bind::given(enabled)).label("on").tooltip(format!("Apply {name}")).id_salt("on").show(ui);
                        if let Some(on) = check.value() {
                            intents.borrow_mut().act(StepAction::Enable(at, *on));
                        }
                        let remove = IconButton::new(IconSpec::svg(IconId::new("trash"))).label("Remove effect").tooltip("Remove effect").id_salt("remove").show(ui);
                        if remove.clicked() {
                            intents.borrow_mut().act(StepAction::Remove(at));
                        }
                    })
                    .menu(|ui, _| {
                        if MenuItem::new("Move up").enabled(at > 0).show(ui).ran {
                            intents.borrow_mut().act(StepAction::Move(at, at - 1));
                        }
                        if MenuItem::new("Move down").enabled(at + 1 < count).show(ui).ran {
                            intents.borrow_mut().act(StepAction::Move(at, at + 1));
                        }
                        if MenuItem::new("Remove effect").show(ui).ran {
                            intents.borrow_mut().act(StepAction::Remove(at));
                        }
                    })
                    .show(ui, |ui, _| {
                        let Some(Some(form)) = forms.get_mut(at) else {
                            let effect = &layer.effects[at].effect;
                            Text::new(format!("unknown effect `{effect}`: its params are kept as they are")).shade(Shade::Faint).show(ui);
                            return;
                        };
                        let shown = form.show(ui, open, &format!("group:{layer_id}:fx{at}:"), seed);
                        let mut intents = intents.borrow_mut();
                        intents.params_changed |= shown.changed;
                        if let Some(key) = shown.upload {
                            intents.upload = Some(UploadTarget { layer: layer_id.clone(), form: FormRef::Effect(at), key });
                        }
                        drop(intents);
                        if let Some(line) = form.not_shown() {
                            Text::new(line).shade(Shade::Faint).show(ui);
                        }
                    })
                    .output;
                open.insert(key, step_open);
                out
            });
        });
        for edit in &shown.output.moves {
            if let Some(moved) = edit.value() {
                intents.borrow_mut().act(StepAction::Move(moved.key, moved.to));
            }
        }
    });
    open.insert("section:Effects".to_owned(), is_open);
}

/// The effect stack's changes: param rows, header actions and an added step, written into the
/// layer's copy and reported once.
fn apply_effects(state: &mut State, layer: &mut ProjectLayer, input: &Input<'_>, intents: Intents, edits: &mut Vec<Edit>) {
    if let Some(target) = intents.upload.filter(|target| target.form != FormRef::Source) {
        edits.push(Edit::Upload(target));
    }
    // Param rows: the step's stored params with the edited ones over them.
    if intents.params_changed {
        let mut moved = false;
        for (at, form) in state.effects.iter().enumerate() {
            let (Some(form), Some(step)) = (form, layer.effects.get_mut(at)) else { continue };
            let mut params = step.params.clone();
            for (key, value) in form.edits() {
                params.insert(key, value);
            }
            if params != step.params {
                step.params = params;
                moved = true;
            }
        }
        if moved {
            edits.push(Edit::Effects { preview: true });
        }
    }
    let mut structural = !intents.actions.is_empty();
    for action in intents.actions {
        match action {
            StepAction::Enable(at, on) => {
                if let Some(step) = layer.effects.get_mut(at) {
                    step.enabled = on;
                }
            }
            StepAction::Remove(at) if at < layer.effects.len() => {
                layer.effects.remove(at);
            }
            StepAction::Move(from, to) if from < layer.effects.len() => {
                let step = layer.effects.remove(from);
                layer.effects.insert(to.min(layer.effects.len()), step);
            }
            _ => {}
        }
    }
    if let Some(id) = intents.added
        && let Some(module) = input.modules.effects.get(&id)
    {
        let mut params = module.defaults.clone();
        form::roll_seed(&module.schema, &mut params, &mut state.seed);
        form::apply_view_defaults(&module.schema, &mut params, input.portrait);
        layer.effects.push(EffectStep { effect: id, enabled: true, params, rest: Map::new() });
        state.open_step(&layer.id, layer.effects.len() - 1);
        structural = true;
    }
    if structural {
        // The forms follow the stack's new shape at once.
        state.invalidate();
        edits.push(Edit::Effects { preview: false });
    }
}

fn source_section(ui: &mut Ui, state: &mut State, layer: &ProjectLayer, input: &Input<'_>, intents: &RefCell<Intents>) {
    let source = &layer.source;
    let module = source.generator.as_ref().and_then(|id| input.modules.sources.get(id));
    let State { source: form, open, seed, .. } = state;
    let (Some(module), Some(form)) = (module, form.as_mut()) else {
        let line = match source.kind.as_str() {
            "svg" => format!("Drawn from an SVG file{}", source.file.as_ref().map(|f| format!(": {f}")).unwrap_or_default()),
            "baked" => "Baked geometry: transform and effects consolidated into the source".to_owned(),
            "tween" => "An interpolation between two layers; its controls are not in this inspector yet".to_owned(),
            "generator" => format!("Generator `{}` is not one the engine offers", source.generator.as_deref().unwrap_or("?")),
            other => format!("Source: {other}"),
        };
        section(ui, open, "section:Source".to_owned(), "Source", |ui| {
            Text::new(line.clone()).shade(Shade::Muted).show(ui);
        });
        return;
    };
    let baked = source.kind == "baked";
    let layer_id = layer.id.clone();
    let title = format!("Generator: {}", module.label);
    let mut is_open = *open.get("section:Generator").unwrap_or(&true);
    let _ = Section::new(Label::from(title)).id_salt("section:Generator").open(Bind::bound(&mut is_open)).show(ui, |ui, _| {
        if baked {
            Text::new("baked: regenerating discards the bake").shade(Shade::Faint).show(ui);
        }
        let shown = form.show(ui, open, &format!("group:{layer_id}:src:"), seed);
        {
            let mut intents = intents.borrow_mut();
            intents.source_changed |= shown.changed;
            if let Some(key) = shown.upload {
                intents.upload = Some(UploadTarget { layer: layer_id.clone(), form: FormRef::Source, key });
            }
        }
        if let Some(line) = form.not_shown() {
            Text::new(line).shade(Shade::Faint).show(ui);
        }
        if Button::new("Regenerate").id_salt("regenerate").show(ui).clicked() {
            intents.borrow_mut().regenerate = true;
        }
    });
    open.insert("section:Generator".to_owned(), is_open);
}

/// The generator's changes: new params to regenerate with, the Regenerate button, an upload.
fn apply_source(state: &mut State, layer: &mut ProjectLayer, input: &Input<'_>, intents: &Intents, edits: &mut Vec<Edit>) {
    if let Some(target) = intents.upload.clone().filter(|target| target.form == FormRef::Source) {
        edits.push(Edit::Upload(target));
    }
    let module = layer.source.generator.as_ref().and_then(|id| input.modules.sources.get(id));
    if intents.source_changed
        && let (Some(module), Some(form)) = (module, state.source.as_ref())
    {
        let mut params = layer.source.params.clone().unwrap_or_default();
        for (key, value) in form.edits() {
            params.insert(key, value);
        }
        if Some(&params) != layer.source.params.as_ref() {
            layer.source.params = Some(params.clone());
            edits.push(Edit::Source(merged(&module.defaults, &params)));
        }
    }
    if intents.regenerate {
        edits.push(Edit::Regenerate);
    }
}

/// Sets `key` of the form `target` names to `name` in the layer's copy, after an upload: the asset
/// row picks the file it uploaded. Returns the edit that stores it.
pub fn set_uploaded(layer: &mut ProjectLayer, modules: &Modules, target: &UploadTarget, name: &str) -> Option<Edit> {
    match target.form {
        FormRef::Effect(at) => {
            let step = layer.effects.get_mut(at)?;
            step.params.insert(target.key.clone(), json!(name));
            Some(Edit::Effects { preview: false })
        }
        FormRef::Source => {
            let module = layer.source.generator.as_ref().and_then(|id| modules.sources.get(id))?;
            let mut params = layer.source.params.clone().unwrap_or_default();
            params.insert(target.key.clone(), json!(name));
            layer.source.params = Some(params.clone());
            Some(Edit::Source(merged(&module.defaults, &params)))
        }
    }
}
