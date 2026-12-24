//! The inspector: the lead selected layer as a list of one-line rows, one open at a time. In order: Layer (name,
//! visibility), Placement, Pen & occlusion, the source (the generator, where the stack starts), one row per effect
//! step in stack order, then Add effect. A collapsed row shows its title and one key value; an effect row also its
//! on/off box, and its header still reorders (drag), and its menu moves and removes the step. Opening a row closes
//! the open one; the open row of each layer is kept for the session, and a layer seen for the first time opens the
//! row of the kind that was open last (`State::open_row`).
//!
//! In the palette arrangement (J1 D, off by default since 2026-11-24; View > Step Parameters in a Palette), the open step's controls (the
//! generator's or an effect's) show in a palette beside the selection on the canvas, and the list stays one-line rows:
//! the open row's disclosure says which step the palette shows. The layer's own rows (Layer, Placement, Pen) still
//! open in the list. Off, every row opens in the list, as before.
//!
//! The inspector edits its copy of the layer in place and says what changed ([`Edit`]); the scene decides when the
//! engine hears of it (`Scene::store_when_released`): a drag previews or waits, and one change is stored when the
//! pointer lets go.

use crate::form::{self, Ctx, Form};
use crate::layer_form::{self, LayerForm, Part};
use crate::server::{Catalog, EffectStep, Modules, Pen, ProjectLayer};
use craft::behavior::MotionMode;
use craft::ui::buttons::Button;
use craft::ui::choice::{Checkbox, Swatch};
use craft::ui::contract::{Bind, Entry, Props as _, Show as _, ShowContainer as _};
use craft::ui::display::{Shade, Text};
use craft::ui::menu::MenuItem;
use craft::ui::patterns::form_dialogs::ParamRows;
use craft::ui::patterns::panels::Inspector;
use craft::ui::pickers::Select;
use craft::ui::runtime::env::{Label, with_env};
use craft::ui::runtime::overlay::{OpenFilter, any_open};
use craft::ui::runtime::windows::WindowHost;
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
    /// The effect stack changed; `preview` when a param row moved (a drag may follow). `what` names the change
    /// for the status bar.
    Effects { preview: bool, what: &'static str },
    /// Layer fields changed, as the patch that stores them.
    Layer(Map<String, Value>),
    /// The generator's params changed; the whole params to regenerate with.
    Source(Map<String, Value>),
    /// The Regenerate button: run the generator again with what it has.
    Regenerate,
    /// Ask for an image file to upload.
    Upload(UploadTarget),
}

/// A row of the list.
#[derive(Clone, Debug, PartialEq)]
pub enum RowKey {
    /// One of the layer's own rows.
    Fixed(Part),
    /// The source: the generator and its params, or what the layer is drawn from.
    Source,
    /// The effect step at `at`, of `module`.
    Effect { at: usize, module: String },
}

/// The inspector's forms for one layer at one engine state, and what it keeps for the session.
#[derive(Default)]
pub struct State {
    /// The layer and the scene generation the forms were built from.
    of: Option<(String, u64)>,
    layer: Option<LayerForm>,
    effects: Vec<Option<Form>>,
    source: Option<Form>,
    /// Open state of the forms' groups, by name: `group:{layer}:fx{i}:{group}`, `group:{layer}:src:{group}`.
    open: HashMap<String, bool>,
    /// The open row of each layer shown this session (`None`: all closed).
    rows: HashMap<String, Option<RowKey>>,
    /// The row opened last, on any layer: what a layer shown for the first time opens.
    last: Option<RowKey>,
    /// Focus came by the keyboard (Tab) since the last press: it is not dropped when the pointer is elsewhere.
    keyboard: bool,
    /// The step palette's rect on the last pass, while one shows.
    pub palette: Option<egui::Rect>,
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

    /// The row open on `layer`: the one kept for it, else (shown for the first time) the row of the kind open last
    /// (the same effect module, or the same fixed row), else its first effect, else its source.
    fn open_row(&mut self, layer: &ProjectLayer) -> Option<RowKey> {
        if let Some(kept) = self.rows.get(&layer.id) {
            let valid = match kept {
                Some(RowKey::Effect { at, module }) => layer.effects.get(*at).is_some_and(|step| step.effect == *module),
                _ => true,
            };
            if valid {
                return kept.clone();
            }
        }
        let carried = match &self.last {
            Some(RowKey::Effect { module, .. }) => layer.effects.iter().position(|step| step.effect == *module).map(|at| RowKey::Effect { at, module: module.clone() }),
            Some(other) => Some(other.clone()),
            None => None,
        };
        let first_effect = || layer.effects.first().map(|step| RowKey::Effect { at: 0, module: step.effect.clone() });
        let row = carried.or_else(first_effect).or(Some(RowKey::Source));
        self.rows.insert(layer.id.clone(), row.clone());
        row
    }

    /// Opens the source row of `layer`: a layer just made from a generator shows its generator.
    pub fn open_source(&mut self, layer: &str) {
        self.set_open(layer, Some(RowKey::Source));
    }

    /// The row open on `layer` as `ui.inspect` reports it: `source`, `effect:{at}:{module}`, the fixed row's title, or
    /// `None` when all are closed or the layer was not shown yet.
    pub fn open_word(&self, layer: &str) -> Option<String> {
        match self.rows.get(layer)?.as_ref()? {
            RowKey::Source => Some("source".to_owned()),
            RowKey::Effect { at, module } => Some(format!("effect:{at}:{module}")),
            RowKey::Fixed(part) => Some(format!("{part:?}").to_lowercase()),
        }
    }

    /// Opens the effect step `at` (of `module`) on `layer`: a double click on its row in the Layers panel (W9).
    pub fn open_effect(&mut self, layer: &str, at: usize, module: String) {
        self.set_open(layer, Some(RowKey::Effect { at, module }));
    }

    /// Opens `row` on `layer` (or closes them all).
    fn set_open(&mut self, layer: &str, row: Option<RowKey>) {
        if row.is_some() {
            self.last = row.clone();
        }
        self.rows.insert(layer.to_owned(), row);
    }
}

/// What the inspector reads from the scene.
pub struct Input<'a> {
    pub modules: &'a Modules,
    pub catalog: &'a Catalog,
    pub portrait: bool,
    pub generation: u64,
    /// Whether the forms may be built again now: no edit is waiting and the engine is idle.
    pub may_rebuild: bool,
    /// What the inspector says with no layer to show.
    pub empty: &'static str,
    /// Document mode: a generator the Rust engine lacks is made through the Python door, and says so.
    pub document: bool,
    /// Whether the layer's drawing holds a closed, filled path; `None` when that is not known (hidden, not drawn
    /// yet, a region). A fill step on a layer without one has nothing to fill, and its row says so.
    pub drawn_filled: Option<bool>,
    /// The starred effects of the module library: Add effect lists only those when any is starred (`quick.rs`).
    pub starred: std::collections::HashSet<String>,
    /// The palette arrangement (J1 D): where a step's controls show, beside the selection; `None` opens them in the list.
    pub palette: Option<PaletteAt>,
}

/// Where the step palette stands: beside `near` (the selection on screen, or the canvas's top end), inside `room`
/// (the canvas).
#[derive(Clone, Copy, Debug)]
pub struct PaletteAt {
    pub near: egui::Rect,
    pub room: egui::Rect,
}

/// The palette's width.
const PALETTE_W: f32 = 300.0;

/// The effects that act on closed, filled paths only, passing everything else through unchanged; each keeps the
/// filled outlines it fills unless its `outline` is off.
const FILL_EFFECTS: &[&str] = &["offset_fill", "offset_fill_v2", "hatch_fill", "eigen_fill"];

/// The row's word when a fill step has nothing to fill, and the sentence in its body.
pub const NOTHING_TO_FILL: &str = "nothing to fill";
const NOTHING_TO_FILL_WHY: &str =
    "Nothing to fill: this layer has no closed, filled shape. Open lines and unfilled outlines pass through unchanged; close the path, or turn on the generator's Filled.";

/// A fill step with nothing to fill: enabled, keeping its outline (so a fill it made would leave filled outlines in
/// the drawing), on a layer whose drawing has no closed, filled path. Effects keep `filled` and closure (the module
/// contract), so steps after it cannot hide a fill it made.
fn nothing_to_fill(step: &crate::server::EffectStep, drawn_filled: Option<bool>) -> bool {
    FILL_EFFECTS.contains(&step.effect.as_str())
        && step.enabled
        && step.params.get("outline").and_then(Value::as_bool) != Some(false)
        && drawn_filled == Some(false)
}

/// What kind of thing the layer's source is, for the header and the source row.
fn source_kind(layer: &ProjectLayer, modules: &Modules) -> String {
    let source = &layer.source;
    match source.kind.as_str() {
        "generator" | "baked" => source.generator.as_ref().map_or_else(|| "generator".to_owned(), |id| modules.sources.get(id).map_or(id.clone(), |m| m.label.clone())),
        "svg" => "SVG file".to_owned(),
        "tween" => "interpolation".to_owned(),
        other => other.to_owned(),
    }
}

/// What the panel's controls asked for this pass, recorded while it shows.
#[derive(Default)]
struct Intents {
    /// A row's header opened (`true`) or closed it.
    toggled: Option<(RowKey, bool)>,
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
    /// A pen layer's path box: (path, Closed or Filled, its new value).
    pen_path: Option<(usize, PathFlag, bool)>,
    /// The Close paths button beside a fill step's "nothing to fill".
    close_paths: bool,
}

/// A pen path's two boxes in the Generator row.
#[derive(Clone, Copy, Debug, PartialEq)]
enum PathFlag {
    Closed,
    Filled,
}

/// A pen subpath's state: its anchors, whether it is closed, and whether it is filled (closed and not `filled: false`).
fn path_state(sp: &Value) -> (usize, bool, bool) {
    let n = sp.get("anchors").and_then(Value::as_array).map_or(0, Vec::len);
    let closed = sp.get("closed").and_then(Value::as_bool).unwrap_or(false);
    (n, closed, closed && sp.get("filled").and_then(Value::as_bool) != Some(false))
}

fn pen_subpaths(layer: &ProjectLayer) -> Vec<Value> {
    if layer.source.generator.as_deref() != Some("pen") {
        return Vec::new();
    }
    layer.source.params.as_ref().and_then(|p| p.get("subpaths")).and_then(Value::as_array).cloned().unwrap_or_default()
}

/// Whether Close paths has something to do on the layer: a pen path of three anchors or more that is open, or one
/// closed but not filled.
fn closable(layer: &ProjectLayer) -> bool {
    pen_subpaths(layer).iter().map(path_state).any(|(n, closed, filled)| (n >= 3 && !closed) || (closed && !filled))
}

/// The pen layer's paths, one line each: its number and anchors, Closed and Filled (Filled only while closed). A box
/// is one stored change.
fn pen_path_rows(ui: &mut Ui, layer: &ProjectLayer, intents: &RefCell<Intents>) {
    let subs = pen_subpaths(layer);
    if subs.is_empty() {
        Text::new("No paths yet: draw into this layer with the Pen (P).").shade(Shade::Faint).show(ui);
        return;
    }
    for (at, sp) in subs.iter().enumerate() {
        let (n, closed, filled) = path_state(sp);
        ui.horizontal(|ui| {
            Text::new(format!("Path {} · {n} points", at + 1)).show(ui);
            let c = Checkbox::new(Bind::given(closed)).label("Closed").enabled(n >= 2).id_salt(format!("pen-closed-{at}")).show(ui);
            if let Some(v) = c.value() {
                intents.borrow_mut().pen_path = Some((at, PathFlag::Closed, *v));
            }
            let f = Checkbox::new(Bind::given(filled)).label("Filled").enabled(closed).id_salt(format!("pen-filled-{at}")).show(ui);
            if let Some(v) = f.value() {
                intents.borrow_mut().pen_path = Some((at, PathFlag::Filled, *v));
            }
        });
    }
}

/// The pen paths' edits as the generator's new params (one regenerate, one undo step): a box, or Close paths (every
/// open path of three anchors or more closed, every closed path filled).
fn apply_pen_paths(layer: &mut ProjectLayer, input: &Input<'_>, pen_path: Option<(usize, PathFlag, bool)>, close_paths: bool, edits: &mut Vec<Edit>) {
    if pen_path.is_none() && !close_paths {
        return;
    }
    let Some(module) = layer.source.generator.as_ref().and_then(|id| input.modules.sources.get(id)) else { return };
    let mut subs = pen_subpaths(layer);
    if subs.is_empty() {
        return;
    }
    if let Some((at, flag, on)) = pen_path
        && let Some(sp) = subs.get_mut(at).and_then(Value::as_object_mut)
    {
        match flag {
            PathFlag::Closed => {
                sp.insert("closed".into(), json!(on));
            }
            // Filled is the rule for a closed path; only an outline says so.
            PathFlag::Filled if on => {
                sp.remove("filled");
            }
            PathFlag::Filled => {
                sp.insert("filled".into(), json!(false));
            }
        }
    }
    if close_paths {
        for sp in subs.iter_mut() {
            let (n, closed, _) = path_state(sp);
            let Some(o) = sp.as_object_mut() else { continue };
            if !closed && n >= 3 {
                o.insert("closed".into(), json!(true));
            }
            if closed || n >= 3 {
                o.remove("filled");
            }
        }
    }
    let mut params = layer.source.params.clone().unwrap_or_default();
    params.insert("subpaths".into(), Value::Array(subs));
    if Some(&params) != layer.source.params.as_ref() {
        layer.source.params = Some(params.clone());
        edits.push(Edit::Source(merged(&module.defaults, &params)));
    }
}

impl Intents {
    fn act(&mut self, action: StepAction) {
        if !self.actions.contains(&action) {
            self.actions.push(action);
        }
    }
}

/// What a step's header asked for this pass.
#[derive(Clone, Copy, Debug, PartialEq)]
enum StepAction {
    Enable(usize, bool),
    Remove(usize),
    Move(usize, usize),
}

/// Shows the inspector for `layer`, or the empty notice; returns what changed.
pub fn show(ui: &mut Ui, state: &mut State, layer: Option<&mut ProjectLayer>, input: &Input<'_>) -> Vec<Edit> {
    let area = ui.max_rect();
    let Some(layer) = layer else {
        // One quiet line at the top, as the empty Layers list has: the tab already says Inspector, and the framework's
        // notice (a second heading, a rule, an icon tight under it) read squeezed (Ian, 2026-11-24).
        let weak = ui.visuals().weak_text_color();
        let galley = ui.painter().layout(input.empty.to_owned(), egui::FontId::proportional(12.0), weak, (area.width() - 24.0).max(60.0));
        ui.painter().galley(egui::pos2(area.left() + 12.0, area.top() + 14.0), galley, weak);
        state.of = None;
        return Vec::new();
    };
    if !state.shows_layer(&layer.id) || (!state.shows(&layer.id, input.generation) && input.may_rebuild) {
        rebuild(state, layer, input);
    }
    let typing = WindowHost::of(ui.ctx()).typing();
    let entered = ui.ctx().input(|input| input.key_pressed(egui::Key::Enter));
    let open = state.open_row(layer);
    let kind = source_kind(layer, input.modules);
    let target = layer.id.clone();
    // A body may run twice in a pass (measuring, then the real run): it only records what was asked,
    // and the layer changes once, after the panel.
    let intents = RefCell::new(Intents::default());
    let shown: &ProjectLayer = layer;
    Inspector::new("Inspector").target(target.as_str()).header(Label::from(shown.name.clone())).kind(Label::from(kind)).show(ui, |ui, _| {
        // A row opens and closes at once: an animated body clips its content while it grows. Every row's label sits
        // beside its control with no colon, and the control fills the rest of the row (`look.rs`).
        with_env(
            ui,
            |scope| {
                scope.motion = Some(MotionMode::Off);
                scope.values.set(craft::ui::contract::LabelScheme::Inspector);
            },
            |ui| {
                layer_rows(ui, state, &input.catalog.pens, &open, &intents);
                source_row(ui, state, shown, input, &open, &intents);
                effect_rows(ui, state, shown, input, &open, &intents);
                add_effect(ui, input, &intents);
            },
        );
    });
    // The palette arrangement: the open step's controls beside the selection.
    let mut palette_rect = None;
    if let Some(at) = input.palette {
        let title = match &open {
            Some(RowKey::Source) => Some(if state.source.is_some() { "Generator".to_owned() } else { "Source".to_owned() }),
            Some(RowKey::Effect { module, .. }) => Some(input.modules.effects.get(module).map_or_else(|| module.clone(), |m| m.label.clone())),
            _ => None,
        };
        if let Some(title) = title {
            let row = open.clone().unwrap_or(RowKey::Source);
            let (rect, closed) = palette(ui.ctx(), &at, &title, &shown.name, |ui| match &row {
                RowKey::Effect { at, .. } => {
                    let State { effects: forms, open: groups, seed, .. } = &mut *state;
                    effect_body(ui, forms, groups, seed, shown, *at, input, &intents);
                }
                _ => source_body(ui, state, shown, input, &intents),
            });
            palette_rect = Some(rect);
            if closed {
                intents.borrow_mut().toggled = Some((row, false));
            }
        }
    }
    state.palette = palette_rect;
    let intents = intents.into_inner();
    let mut now = open;
    match &intents.toggled {
        Some((row, true)) => now = Some(row.clone()),
        Some((row, false)) if now.as_ref() == Some(row) => now = None,
        _ => {}
    }
    let mut edits = Vec::new();
    apply_layer_form(state, layer, &mut edits);
    let source_changed = intents.source_changed;
    let regenerate = intents.regenerate;
    let upload = intents.upload.clone();
    let (pen_path, close_paths) = (intents.pen_path, intents.close_paths);
    apply_effects(state, layer, input, intents, &mut now, &mut edits);
    apply_source(state, layer, input, source_changed, regenerate, upload, &mut edits);
    apply_pen_paths(layer, input, pen_path, close_paths, &mut edits);
    state.set_open(&layer.id, now);
    guard_focus(ui.ctx(), state, area, typing, entered);
    if let Some(rect) = palette_rect {
        guard_focus(ui.ctx(), state, rect, typing, entered);
    }
    edits
}

/// The step palette (J1 D): a floating panel beside the selection, inside the canvas, titled with the step and its
/// layer, with the step's controls in a scroll. It stands still while a pointer is held (a slider dragged in it may
/// move the selection's bounds). Returns its rect and whether its Close was clicked.
fn palette(ctx: &egui::Context, at: &PaletteAt, title: &str, layer: &str, body: impl FnOnce(&mut Ui)) -> (egui::Rect, bool) {
    let id = egui::Id::unique("axibridge-step-palette");
    let held = egui::Id::unique("axibridge-step-palette-pos");
    let size = ctx.memory(|m| m.area_rect(id)).map_or(egui::vec2(PALETTE_W, 240.0), |r| r.size());
    let room = at.room.shrink(10.0);
    let mut x = at.near.max.x + 18.0;
    if x + size.x > room.max.x {
        x = at.near.min.x - 18.0 - size.x;
    }
    let x = x.clamp(room.min.x, (room.max.x - size.x).max(room.min.x));
    let y = at.near.min.y.clamp(room.min.y, (room.max.y - size.y).max(room.min.y));
    let mut pos = egui::pos2(x, y);
    if ctx.input(|i| i.pointer.any_down())
        && let Some(kept) = ctx.data(|d| d.get_temp::<egui::Pos2>(held))
    {
        pos = kept;
    }
    ctx.data_mut(|d| d.insert_temp(held, pos));
    let mut closed = false;
    let shown = egui::Area::new(id).order(egui::Order::Middle).fixed_pos(pos).constrain(false).show(ctx, |ui| {
        egui::Frame::popup(ui.style()).show(ui, |ui| {
            let inner = PALETTE_W - 2.0 * ui.style().spacing.window_margin.leftf();
            ui.set_width(inner);
            ui.horizontal(|ui| {
                ui.vertical(|ui| {
                    ui.label(egui::RichText::new(title).strong());
                    Text::new(layer.to_owned()).shade(Shade::Faint).show(ui);
                });
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Min), |ui| {
                    if craft::ui::buttons::IconButton::new(craft::ui::primitives::IconSpec::svg(craft::behavior::IconId::new("x"))).label("Close the palette").id_salt("palette-close").show(ui).clicked() {
                        closed = true;
                    }
                });
            });
            ui.add_space(4.0);
            egui::ScrollArea::vertical().id_salt("palette-scroll").max_height((room.height() - 70.0).max(120.0)).show(ui, |ui| {
                ui.set_width(inner);
                // The Inspector's rows: labels beside their controls (`look.rs`).
                crate::look::beside(ui, body);
            });
        });
    });
    (shown.response.rect, closed)
}

/// Keeps a focused control of the inspector from taking input meant elsewhere, which the framework's defaults give
/// it: a focused number field or select takes the mouse wheel wherever the pointer is, and Edit > Undo goes to a
/// focused text field first. So the focus is let go of when a value is committed with Enter, and when the pointer
/// is off the focused control and no text is being typed (unless the focus came by Tab: keyboard use keeps it).
fn guard_focus(ctx: &egui::Context, state: &mut State, area: egui::Rect, typing: bool, entered: bool) {
    let (tabbed, pressed, down, pointer) =
        ctx.input(|input| (input.key_pressed(egui::Key::Tab), input.pointer.any_pressed(), input.pointer.any_down(), input.pointer.latest_pos()));
    if pressed {
        state.keyboard = false;
    }
    if tabbed {
        state.keyboard = true;
    }
    let Some(focused) = ctx.memory(|memory| memory.focused()) else { return };
    let Some(rect) = ctx.read_response(focused).map(|response| response.rect) else { return };
    if !area.contains(rect.center()) {
        return;
    }
    let committed = entered && typing;
    let away = !state.keyboard && !typing && !down && pointer.is_none_or(|at| !rect.expand(2.0).contains(at)) && !any_open(ctx, OpenFilter::Any);
    if committed || away {
        ctx.memory_mut(|memory| memory.surrender_focus(focused));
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

/// The module's defaults with `stored` over them: what a form shows.
fn merged(defaults: &Map<String, Value>, stored: &Map<String, Value>) -> Map<String, Value> {
    let mut values = defaults.clone();
    values.extend(stored.iter().map(|(k, v)| (k.clone(), v.clone())));
    values
}

/// A readout in a row's header: the row's key value, quieter than its title.
fn readout(ui: &mut Ui, text: &str) {
    if !text.is_empty() {
        Text::new(text.to_owned()).shade(Shade::Muted).show(ui);
    }
}

/// Records a row header's open state when the user changed it.
fn note_toggle(intents: &RefCell<Intents>, row: RowKey, was: bool, now: bool) {
    if was != now {
        intents.borrow_mut().toggled = Some((row, now));
    }
}

fn layer_rows(ui: &mut Ui, state: &mut State, pens: &[Pen], open: &Option<RowKey>, intents: &RefCell<Intents>) {
    let Some(form) = state.layer.as_mut() else { return };
    let pen_id = form.fields.text("pen").unwrap_or_default().to_owned();
    for at in 0..form.parts.len() {
        let (part, title) = (form.parts[at].0, form.parts[at].1);
        let row = RowKey::Fixed(part);
        let was = open.as_ref() == Some(&row);
        let mut is_open = was;
        let text = form.readout(part);
        let LayerForm { parts, fields, .. } = &mut *form;
        let rows = &parts[at].2;
        let _ = Section::new(title)
            .id_salt(format!("row:{title}"))
            .open(Bind::bound(&mut is_open))
            .controls(|ui, _| if part == Part::Pen { pen_readout(ui, pens, &pen_id) } else { readout(ui, &text) })
            .show(ui, |ui, _| {
                ParamRows::new(Label::from(format!("layer {title}")), rows, Bind::bound(&mut *fields)).show(ui);
            });
        note_toggle(intents, row, was, is_open);
    }
}

/// The pen row's readout: the pen's colour and name, or "none".
fn pen_readout(ui: &mut Ui, pens: &[Pen], id: &str) {
    if id.is_empty() {
        readout(ui, "none");
        return;
    }
    let pen = pens.iter().find(|pen| pen.id == id);
    Swatch::new("pen colour", layer_form::hex(pen.and_then(|pen| pen.color.as_deref()))).show(ui);
    readout(ui, pen.map_or(id, |pen| pen.name.as_str()));
}

fn source_row(ui: &mut Ui, state: &mut State, layer: &ProjectLayer, input: &Input<'_>, open: &Option<RowKey>, intents: &RefCell<Intents>) {
    let module = layer.source.generator.as_ref().and_then(|id| input.modules.sources.get(id));
    let row = RowKey::Source;
    let was = open.as_ref() == Some(&row);
    let mut is_open = was;
    let kind = source_kind(layer, input.modules);
    let title = if module.is_some() && state.source.is_some() { "Generator" } else { "Source" };
    let in_palette = input.palette.is_some();
    let _ = Section::new(title).id_salt("row:source").open(Bind::bound(&mut is_open)).controls(|ui, _| readout(ui, &kind)).show(ui, |ui, _| {
        // In the palette arrangement the controls are the palette's; the open row only says which step it shows.
        if !in_palette {
            source_body(ui, state, layer, input, intents);
        }
    });
    note_toggle(intents, row, was, is_open);
}

/// The source row's controls: the generator's form, its pen paths and Regenerate, or a line on what the layer is
/// drawn from.
fn source_body(ui: &mut Ui, state: &mut State, layer: &ProjectLayer, input: &Input<'_>, intents: &RefCell<Intents>) {
    let source = &layer.source;
    let module = source.generator.as_ref().and_then(|id| input.modules.sources.get(id));
    let State { source: form, open: groups, seed, .. } = state;
    let baked = source.kind == "baked";
    let layer_id = layer.id.clone();
    let Some(form) = form.as_mut().filter(|_| module.is_some()) else {
        let line = match source.kind.as_str() {
            "svg" => format!("Drawn from an SVG file{}", source.file.as_ref().map(|f| format!(": {f}")).unwrap_or_default()),
            "baked" => "Baked geometry: transform and effects consolidated into the source".to_owned(),
            "tween" => "An interpolation between two layers; its controls are not in this inspector yet".to_owned(),
            "generator" if source.generator.as_deref() == Some(axibridge_engine::finish::MODULE) => "One ink of a finish; its shapes, inks and dials are in its bench".to_owned(),
            "generator" => format!("Generator `{}` is not one the engine offers", source.generator.as_deref().unwrap_or("?")),
            other => format!("Source: {other}"),
        };
        Text::new(line).shade(Shade::Muted).show(ui);
        if source.generator.as_deref() == Some(axibridge_engine::finish::MODULE) {
            let _ = Button::command(crate::AppCmd::OpenBench).id_salt("inspector-open-bench").show(ui);
        }
        return;
    };
    if baked {
        Text::new("baked: regenerating discards the bake").shade(Shade::Faint).show(ui);
    }
    // (Gesture Studies and Hand Drift draw in Rust whenever the engine has the study: no blanket "made in Python".)
    if source.generator.as_deref().is_some_and(|id| input.document && !axibridge_document::catalog::source_ported(id) && !axibridge_document::gesture_route::handles(id)) {
        Text::new(axibridge_document::door::waiting_note()).shade(Shade::Faint).show(ui);
    }
    let shown = form.show(ui, groups, &format!("group:{layer_id}:src:"), seed);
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
    if source.generator.as_deref() == Some("pen") {
        pen_path_rows(ui, layer, intents);
    }
    let bench = source.generator.as_deref().and_then(crate::bench::Kind::bench_for).is_some();
    ui.horizontal(|ui| {
        if Button::new("Regenerate").id_salt("regenerate").show(ui).clicked() {
            intents.borrow_mut().regenerate = true;
        }
        // Reopens this layer in its bench, where Update changes it (Layer > Open in Bench, Cmd+B).
        if bench {
            let _ = Button::command(crate::AppCmd::OpenBench).id_salt("inspector-open-bench").show(ui);
        }
    });
}

fn effect_rows(ui: &mut Ui, state: &mut State, layer: &ProjectLayer, input: &Input<'_>, open: &Option<RowKey>, intents: &RefCell<Intents>) {
    let label_of = |id: &str| input.modules.effects.get(id).map_or_else(|| id.to_owned(), |module| module.label.clone());
    if layer.region && !layer.effects.is_empty() {
        Text::new("region: the effects apply to the layers below").shade(Shade::Faint).show(ui);
    }
    let State { effects: forms, open: groups, seed, .. } = state;
    let in_palette = input.palette.is_some();
    let order: Vec<usize> = (0..layer.effects.len()).collect();
    let stack = SectionStack::new(&order);
    let rows = stack.rows();
    let count = order.len();
    let shown = stack.show(ui, |ui, _| {
        rows.each(ui, |ui, at, slot| {
            let at = *at;
            let step = &layer.effects[at];
            let row = RowKey::Effect { at, module: step.effect.clone() };
            let was = open.as_ref() == Some(&row);
            let mut is_open = was;
            let enabled = step.enabled;
            let name = label_of(&step.effect);
            let empty = nothing_to_fill(step, input.drawn_filled);
            let value = if empty { NOTHING_TO_FILL.to_owned() } else { forms.get(at).and_then(Option::as_ref).and_then(Form::readout).unwrap_or_default() };
            let out = Section::new(Label::from(name.clone()))
                .open(Bind::bound(&mut is_open))
                .in_stack(slot)
                .controls(|ui, _| {
                    readout(ui, &value);
                    let check = Checkbox::new(Bind::given(enabled)).label("on").tooltip(format!("Apply {name}")).id_salt("on").show(ui);
                    if let Some(on) = check.value() {
                        intents.borrow_mut().act(StepAction::Enable(at, *on));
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
                    // In the palette arrangement the controls are the palette's (`palette`).
                    if !in_palette {
                        effect_body(ui, forms, groups, seed, layer, at, input, intents);
                    }
                })
                .output;
            note_toggle(intents, row, was, is_open);
            out
        });
    });
    for edit in &shown.output.moves {
        if let Some(moved) = edit.value() {
            intents.borrow_mut().act(StepAction::Move(moved.key, moved.to));
        }
    }
}

/// An effect row's controls: its form, and for a fill step with nothing to fill, why and Close paths.
#[allow(clippy::too_many_arguments)]
fn effect_body(
    ui: &mut Ui,
    forms: &mut [Option<Form>],
    groups: &mut HashMap<String, bool>,
    seed: &mut u64,
    layer: &ProjectLayer,
    at: usize,
    input: &Input<'_>,
    intents: &RefCell<Intents>,
) {
    let Some(step) = layer.effects.get(at) else { return };
    let layer_id = &layer.id;
    if nothing_to_fill(step, input.drawn_filled) {
        Text::new(NOTHING_TO_FILL_WHY).shade(Shade::Muted).show(ui);
        // A pen layer's open paths close (and closed outlines fill) in one stored change.
        if closable(layer)
            && Button::new("Close paths").id_salt(format!("close-paths-{at}")).tooltip("Close every open path of this pen layer and fill it: one undo step").show(ui).clicked()
        {
            intents.borrow_mut().close_paths = true;
        }
    }
    let Some(Some(form)) = forms.get_mut(at) else {
        Text::new(format!("unknown effect `{}`: its params are kept as they are", step.effect)).shade(Shade::Faint).show(ui);
        return;
    };
    let shown = form.show(ui, groups, &format!("group:{layer_id}:fx{at}:"), seed);
    let mut intents = intents.borrow_mut();
    intents.params_changed |= shown.changed;
    if let Some(key) = shown.upload {
        intents.upload = Some(UploadTarget { layer: layer_id.clone(), form: FormRef::Effect(at), key });
    }
    drop(intents);
    if let Some(line) = form.not_shown() {
        Text::new(line).shade(Shade::Faint).show(ui);
    }
}

/// The Add effect select, after the stack.
fn add_effect(ui: &mut Ui, input: &Input<'_>, intents: &RefCell<Intents>) {
    // Stars narrow the list (`quick.rs`); "All effects…" opens the Module Library on Effects.
    let order = crate::quick::narrowed(&input.modules.effect_order, &input.starred, None);
    let narrowed = order.len() < input.modules.effect_order.len();
    let mut entries: Vec<Entry<String>> = order
        .into_iter()
        .filter_map(|id| input.modules.effects.get(id))
        .map(|module| {
            let label = if module.available { module.label.clone() } else { format!("{} (unavailable)", module.label) };
            Entry::new(module.id.clone(), label).enabled(module.available)
        })
        .collect();
    if narrowed {
        entries.push(Entry::new(crate::quick::ALL_EFFECTS.to_owned(), "All effects…"));
    }
    let placeholder = if narrowed { "Add effect (starred)" } else { "Add effect" };
    let picked = Select::new("Add effect", Bind::given(String::new()), &entries).placeholder(placeholder).id_salt("add-effect").show(ui);
    if let Some(id) = picked.value() {
        if id == crate::quick::ALL_EFFECTS {
            crate::quick::want_all_effects();
        } else {
            intents.borrow_mut().added = Some(id.clone());
        }
    }
}

/// The layer rows' changes: written into the layer's copy and reported as the patch that stores them.
fn apply_layer_form(state: &mut State, layer: &mut ProjectLayer, edits: &mut Vec<Edit>) {
    let Some(form) = state.layer.as_ref() else { return };
    let patch = form.patch();
    // Only what differs from the copy is news: the patch keeps every changed field until stored.
    let mut fresh = Map::new();
    for (key, value) in &patch {
        let held = layer_form::layer_value(layer, key);
        if held.as_ref() != Some(value) {
            fresh.insert(key.clone(), value.clone());
        }
    }
    if !fresh.is_empty() {
        layer_form::apply_patch(layer, &fresh);
        edits.push(Edit::Layer(fresh));
    }
}

/// The open effect row after `action`: it follows its step when the step moves, and closes when it goes.
fn follow(open: &mut Option<RowKey>, action: StepAction) {
    let Some(RowKey::Effect { at, .. }) = open.as_mut() else { return };
    match action {
        StepAction::Remove(gone) if gone == *at => *open = None,
        StepAction::Remove(gone) if gone < *at => *at -= 1,
        StepAction::Move(from, to) if from == *at => *at = to,
        StepAction::Move(from, to) if from < *at && to >= *at => *at -= 1,
        StepAction::Move(from, to) if from > *at && to <= *at => *at += 1,
        _ => {}
    }
}

/// The effect stack's changes: param rows, header actions and an added step, written into the
/// layer's copy and reported once. The open row follows the stack's new shape.
fn apply_effects(state: &mut State, layer: &mut ProjectLayer, input: &Input<'_>, intents: Intents, open: &mut Option<RowKey>, edits: &mut Vec<Edit>) {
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
            edits.push(Edit::Effects { preview: true, what: "effect changed" });
        }
    }
    let mut structural = !intents.actions.is_empty();
    let mut what = "effects changed";
    for action in intents.actions {
        what = match action {
            StepAction::Enable(_, true) => "effect on",
            StepAction::Enable(_, false) => "effect off",
            StepAction::Remove(_) => "effect removed",
            StepAction::Move(..) => "effect moved",
        };
        match action {
            StepAction::Enable(at, on) => {
                if let Some(step) = layer.effects.get_mut(at) {
                    step.enabled = on;
                }
            }
            StepAction::Remove(at) if at < layer.effects.len() => {
                layer.effects.remove(at);
                follow(open, action);
            }
            StepAction::Move(from, to) if from < layer.effects.len() => {
                let step = layer.effects.remove(from);
                let to = to.min(layer.effects.len());
                layer.effects.insert(to, step);
                follow(open, StepAction::Move(from, to));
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
        layer.effects.push(EffectStep { effect: id.clone(), enabled: true, params, rest: Map::new() });
        // The new step opens, in place of the open row.
        *open = Some(RowKey::Effect { at: layer.effects.len() - 1, module: id });
        structural = true;
        what = "effect added";
    }
    if structural {
        // The forms follow the stack's new shape at once.
        state.invalidate();
        edits.push(Edit::Effects { preview: false, what });
    }
}

/// The generator's changes: new params to regenerate with, the Regenerate button, an upload.
fn apply_source(state: &mut State, layer: &mut ProjectLayer, input: &Input<'_>, changed: bool, regenerate: bool, upload: Option<UploadTarget>, edits: &mut Vec<Edit>) {
    if let Some(target) = upload.filter(|target| target.form == FormRef::Source) {
        edits.push(Edit::Upload(target));
    }
    let module = layer.source.generator.as_ref().and_then(|id| input.modules.sources.get(id));
    if changed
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
    if regenerate {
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
            Some(Edit::Effects { preview: false, what: "image picked" })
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
