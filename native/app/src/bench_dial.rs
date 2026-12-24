//! A bench's rows with a lock on each (J9 B of docs/design/2026-11-23-native-ui-ideas.md): the label beside the
//! control (J2 B), then the lock, then the control: a dial's slider and its value on one line, a choice's select, a
//! switch's box. A locked row is left alone by Surprise. The lock is kept in the rows' own values under
//! `lock:{key}` (a companion of the row), so it travels with the rows; the bench reads the locks back from there.
//!
//! Craft's rows cannot carry an extra control, so a locked row is a custom row that draws the control itself, as
//! Craft's own row does (`SliderField` inline, `Select`, `Checkbox`). Where each lock was drawn is remembered for
//! `ui.inspect` (the check clicks it), by key, for the pass it was drawn in.

use craft::behavior::IconId;
use craft::ui::buttons::ToggleButton;
use craft::ui::choice::Checkbox;
use craft::ui::contract::{Bind, Entry, Props as _, Show as _, ShowContainer as _, Sizing};
use craft::ui::layout_components::Row;
use craft::ui::form::{SliderField, SliderFieldLayout};
use craft::ui::patterns::form_dialogs::{DialogFields, FieldValue, Param, ParamKind};
use craft::ui::pickers::Select;
use craft::ui::primitives::IconSpec;
use craft::ui::runtime::env::Label;
use egui::{Rect, Ui};

/// The field that holds whether `key` is locked.
pub fn lock_key(key: &str) -> String {
    format!("lock:{key}")
}

/// The tooltip of every lock.
const LOCK_TIP: &str = "Lock: Surprise leaves this as it is";

/// `param` (a range, choice or switch row) with a lock on its line, the lock kept under `lock` (usually
/// `lock_key(&param.key)`; a route's first slot holds its whole route's lock). `places` is the dial's decimals (`None`:
/// as dragged), `tip` the row's tooltip (Craft does not hand a row's tooltip back). Any other row is returned as it is.
pub fn locked_as(param: Param, lock: String, places: Option<u32>, tip: Option<Label>) -> Param {
    row(param, Some(lock), places, tip)
}

/// `param` drawn as a locked row is, with an empty space where the lock would be: a row that shares another row's
/// lock (a route's later slots), so its control lines up with theirs.
pub fn unlocked(param: Param, tip: Option<Label>) -> Param {
    row(param, None, None, tip)
}

fn row(param: Param, lock: Option<String>, places: Option<u32>, tip: Option<Label>) -> Param {
    if !matches!(param.kind, ParamKind::Range { .. } | ParamKind::Choice { .. } | ParamKind::Bool { .. }) {
        return param;
    }
    let key = param.key.clone();
    let name = param.label.clone();
    let kind = param.kind.clone();
    let opening = match &param.kind {
        ParamKind::Range { default, .. } => Some(FieldValue::Number(*default)),
        ParamKind::Bool { default, .. } => Some(FieldValue::Bool(*default)),
        ParamKind::Choice { options, default, .. } => default.clone().or_else(|| options.first().map(|(id, _)| id.clone())).map(FieldValue::Text),
        _ => None,
    };
    let lock_field = lock.clone();
    let draw = move |ui: &mut Ui, fields: &mut DialogFields, _: &mut craft::ui::patterns::form_dialogs::CustomContext| -> egui::Response {
        // Craft's own row (an egui row gives a Craft control no room): the lock, then the control over the rest.
        Row::new().fill_width().show(ui, |ui, _| {
            match &lock_field {
                Some(lock) => lock_toggle(ui, &key, &name, lock, fields),
                None => {
                    // The width a lock takes (the last one drawn), left empty.
                    let w = ui.ctx().data(|d| d.get_temp::<f32>(egui::Id::unique("bench-lock-w"))).unwrap_or(22.0);
                    ui.allocate_space(egui::vec2(w, 1.0));
                }
            }
            match &kind {
                ParamKind::Range { min, max, scale, .. } => {
                    let integer = matches!(fields.get(&key), Some(FieldValue::Int(_)));
                    let value = fields.number(&key).unwrap_or(*min);
                    let mut slider = SliderField::new(name.clone(), Bind::given(value), *min..=*max)
                        .scale(*scale)
                        .layout(SliderFieldLayout::Inline)
                        .sizing(Sizing::FillWidth)
                        .id_salt(("dial", key.as_str()));
                    if let Some(p) = places {
                        slider = slider.step(10f64.powi(-(p as i32)));
                    }
                    if let Some(v) = slider.show(ui).value().cloned() {
                        let v = match places {
                            Some(p) => {
                                let k = 10f64.powi(p as i32);
                                (v * k).round() / k
                            }
                            None => v,
                        };
                        fields.set(key.as_str(), if integer { FieldValue::Int(v.round() as i64) } else { FieldValue::Number(v) });
                    }
                }
                ParamKind::Choice { options, .. } => {
                    let value = fields.text(&key).map(str::to_owned).unwrap_or_default();
                    let entries: Vec<Entry<String>> = options.iter().map(|(id, label)| Entry::new(id.clone(), label.clone())).collect();
                    if let Some(v) = Select::new(name.clone(), Bind::given(value), &entries).sizing(Sizing::FillWidth).id_salt(("dial", key.as_str())).show(ui).value().cloned() {
                        fields.set(key.as_str(), FieldValue::Text(v));
                    }
                }
                ParamKind::Bool { .. } => {
                    let value = fields.bool(&key).unwrap_or(false);
                    if let Some(v) = Checkbox::new(Bind::given(value)).label(name.clone()).id_salt(("dial", key.as_str())).show(ui).value().cloned() {
                        fields.set(key.as_str(), FieldValue::Bool(v));
                    }
                }
                _ => {}
            }
        })
        .output
    };
    let mut row = Param::custom(param.key.clone(), param.label.clone(), draw).companions(lock.into_iter());
    if let Some(v) = opening {
        row = row.opens_with(v);
    }
    row.enabled_when = param.enabled_when;
    row.visible_when = param.visible_when;
    row.unit = param.unit;
    match tip {
        Some(t) => row.tooltip(t),
        None => row,
    }
}

/// [`locked_as`] with the row's own lock.
pub fn locked(param: Param, places: Option<u32>, tip: Option<Label>) -> Param {
    let lock = lock_key(&param.key);
    locked_as(param, lock, places, tip)
}

/// The lock at a row's start: an icon that shows the accent plate while locked.
pub fn lock_toggle(ui: &mut Ui, key: &str, name: &Label, lock: &str, fields: &mut DialogFields) {
    let was = fields.bool(lock).unwrap_or(false);
    let mut on = was;
    let shown = ToggleButton::new(Label::from(format!("Lock {}", name.as_str())), Bind::bound(&mut on))
        .icon(IconSpec::svg(IconId::new("lock_open")))
        .on_icon(IconSpec::svg(IconId::new("lock")))
        .icon_only()
        .tooltip(LOCK_TIP)
        .id_salt(("dial-lock", key))
        .show(ui);
    if on != was {
        fields.set(lock, FieldValue::Bool(on));
    }
    remember(ui, lock, shown.response.rect);
    ui.ctx().data_mut(|d| d.insert_temp(egui::Id::unique("bench-lock-w"), shown.response.rect.width()));
}

/// Where the lock `lock` was drawn on this pass.
fn remember(ui: &Ui, lock: &str, rect: Rect) {
    let pass = ui.ctx().cumulative_pass_nr();
    ui.ctx().data_mut(|d| d.insert_temp(egui::Id::unique(("bench-lock-at", lock)), (rect, pass)));
}

/// Where `lock` was drawn on the last pass that drew it, and that pass's number.
pub fn drawn_at(ctx: &egui::Context, lock: &str) -> Option<(Rect, u64)> {
    ctx.data(|d| d.get_temp::<(Rect, u64)>(egui::Id::unique(("bench-lock-at", lock))))
}
