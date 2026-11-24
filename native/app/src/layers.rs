//! The layers panel: the framework's `LayersPanel` over the project's layers and groups, topmost first. What the
//! panel reports goes to the engine as one request each (`ops.rs`): an eye, a drag, the footer's New Layer, New Group
//! and Delete, rows dropped on them, and the row menu. A double click or the menu's Rename opens a name prompt
//! (`prompt.rs`): the panel's own in-place rename field took typing but never committed (Enter, Tab, a click away)
//! in this app. Selection drives the inspector.

use crate::Scene;
use crate::ops::{self, children};
use crate::server::{Group, Module, ProjectLayer};
use craft::behavior::{EditEvent, SelectionChange};
use craft::layers::ui::panel::{ActivateOn, LayerColumn, LayerDrop, LayersEvent, LayersFooterAction, LayersFooterButton, LayersPanel, MenuTarget};
use craft::layers::ui::tree::{
    LayerInfo, LayerKind, LayerPart, LayerProperties, LayerRowKey, LayerSelection, LayerTree, LayersFooterState, SubRow, SubRowGroup, SubRows,
};
use craft::ui::contract::{Entry, Props as _, Show as _};
use egui::{Color32, Ui};
use std::collections::{HashMap, HashSet};

/// The row menu's commands.
pub const RENAME: &str = "rename";
pub const DUPLICATE: &str = "duplicate";
pub const DELETE: &str = "delete";
pub const GROUP: &str = "group";
pub const UNGROUP: &str = "ungroup";
pub const NEW_LAYER: &str = "new-layer";
/// Reopens the layer in its bench (J12 of the 2026-11-23 UI decisions).
pub const OPEN_BENCH: &str = "open-bench";

/// Whether `layer` was made by a generator with a bench: its double click and its row menu reopen it there.
fn has_bench(layer: &ProjectLayer) -> bool {
    layer.source.generator.as_deref().and_then(crate::bench::Kind::bench_for).is_some()
}

/// The row of a bench's try while a bench takes over the window (W2 B): not a layer of the document, so no event on it
/// reaches the document.
pub const TRY_ROW: &str = "axibridge:try";

/// The project's layers and groups as the panel reads them. Ids are the server's layer and group ids.
struct Tree<'a> {
    layers: &'a [ProjectLayer],
    groups: &'a [Group],
    selection: Vec<String>,
    lead: Option<String>,
    modules: &'a HashMap<String, Module>,
    fx_open: &'a HashSet<String>,
    groups_open: &'a HashSet<String>,
    /// The bench's try, named, at the top of the list while a bench takes over (W2 B).
    try_row: Option<String>,
}

impl Tree<'_> {
    fn get(&self, id: &str) -> Option<&ProjectLayer> {
        self.layers.iter().find(|layer| layer.id == id)
    }

    fn group(&self, id: &str) -> Option<&Group> {
        self.groups.iter().find(|group| group.id == id)
    }
}

impl LayerTree for Tree<'_> {
    type Id = String;

    fn children(&self, parent: Option<&String>) -> Vec<String> {
        if parent.is_some_and(|id| self.group(id).is_none()) {
            return Vec::new();
        }
        let mut rows = children(self.layers, self.groups, parent.map(String::as_str));
        // Keep makes a new layer at the top: that is where the try would join.
        if parent.is_none() && self.try_row.is_some() {
            rows.insert(0, TRY_ROW.to_owned());
        }
        rows
    }

    fn parent(&self, id: &String) -> Option<String> {
        if id == TRY_ROW {
            return None;
        }
        match self.group(id) {
            Some(group) => group.parent_id.clone(),
            None => self.get(id).and_then(|layer| layer.group_id.clone()),
        }
    }

    fn is_open(&self, id: &String) -> bool {
        self.groups_open.contains(id)
    }

    fn effects_open(&self, id: &String) -> bool {
        self.fx_open.contains(id)
    }

    fn info(&self, id: &String) -> LayerInfo {
        if let (true, Some(name)) = (id == TRY_ROW, &self.try_row) {
            let mut info = LayerInfo::new(name.clone(), LayerKind::Pixel);
            info.renamable = false;
            return info;
        }
        if let Some(group) = self.group(id) {
            let mut info = LayerInfo::new(group.name.clone(), LayerKind::Group);
            info.visible = group.visible;
            info.dimmed = !ops::group_shown(self.groups, Some(id));
            // Renamed in a prompt: a double click on the row is an `Activate`.
            info.renamable = false;
            return info;
        }
        let Some(layer) = self.get(id) else { return LayerInfo::new(String::new(), LayerKind::Pixel) };
        let mut info = LayerInfo::new(layer.name.clone(), LayerKind::Pixel);
        info.visible = layer.visible;
        info.dimmed = !ops::shown(layer, self.groups);
        info.has_effects = !layer.effects.is_empty();
        info.renamable = false;
        info
    }

    fn selection(&self) -> LayerSelection<String> {
        // While a bench takes over, the try is what the window is working on.
        if self.try_row.is_some() {
            return LayerSelection::new(vec![TRY_ROW.to_owned()], Some(TRY_ROW.to_owned()), LayerPart::Pixels);
        }
        LayerSelection::new(self.selection.clone(), self.lead.clone(), LayerPart::Pixels)
    }

    fn sub_rows(&self, id: &String, group: SubRowGroup) -> Option<SubRows> {
        let layer = self.get(id)?;
        if group != SubRowGroup::Effects || layer.effects.is_empty() {
            return None;
        }
        let label = |effect: &str| self.modules.get(effect).map_or_else(|| effect.to_owned(), |module| module.label.clone());
        let items = layer.effects.iter().map(|step| SubRow::new(label(&step.effect))).collect();
        Some(SubRows::new(SubRow::new("Effects"), items))
    }

    fn properties(&self) -> Option<LayerProperties> {
        None
    }

    fn blend_modes(&self, _: bool, _: &str) -> Vec<Entry<String>> {
        Vec::new()
    }

    /// Label colours are not part of a project: the row menu has no Label Color submenu.
    fn label_colors_in_menu(&self, _: &MenuTarget<String>) -> bool {
        false
    }

    fn footer(&self) -> LayersFooterState {
        let mut footer = LayersFooterState::new("Delete Layer");
        footer.delete_enabled = !self.selection.is_empty();
        footer
    }
}

/// The pen column at the list's right edge (Ian, 2026-11-23: "id make it smaller and always to the right of the list so
/// they stay aligned"): the strip's width and the chip's side, in points (about two thirds of the control-height swatch
/// it replaces). Craft's `LayersPanel::trailing` puts the host's cell inside the row's own trailing parts (left of the
/// fx badge and the effects arrow), and the framework is pinned, so the list is shown narrower by the strip and the
/// chips are painted in it, each at its row's height (`pen_column`).
const PEN_STRIP: f32 = 22.0;
const PEN_CHIP: f32 = 14.0;

/// A row's pen: its colour, or `None` for a group whose layers do not share one (drawn as a dash).
type RowPen = Option<Color32>;

/// Whether a pen is dark enough to vanish on the dark panel: it gets a thin lighter outline.
fn near_black(c: Color32) -> bool {
    let lin = |v: u8| f32::from(v) / 255.0;
    0.2126 * lin(c.r()) + 0.7152 * lin(c.g()) + 0.0722 * lin(c.b()) < 0.2
}

/// Paints each row's pen chip in the strip, centred on the row's height, clipped to the part of the row in view.
fn pen_column(ui: &Ui, strip: egui::Rect, rows: &[(egui::Rect, RowPen)]) {
    let edge = ui.visuals().weak_text_color();
    for (row, pen) in rows {
        let seen = row.intersect(ui.clip_rect());
        if seen.height() <= 0.0 {
            continue;
        }
        let chip = egui::Rect::from_center_size(egui::pos2(strip.center().x, row.center().y), egui::vec2(PEN_CHIP, PEN_CHIP));
        let painter = ui.painter().with_clip_rect(egui::Rect::from_x_y_ranges(strip.x_range(), seen.y_range()));
        let radius = egui::CornerRadius::same(2);
        match pen {
            Some(color) => {
                painter.rect_filled(chip, radius, *color);
                if near_black(*color) {
                    painter.rect_stroke(chip, radius, egui::Stroke::new(1.0, edge), egui::StrokeKind::Inside);
                }
            }
            None => {
                painter.rect_stroke(chip, radius, egui::Stroke::new(1.0, edge), egui::StrokeKind::Inside);
                let y = chip.center().y;
                painter.line_segment([egui::pos2(chip.left() + 3.5, y), egui::pos2(chip.right() - 3.5, y)], egui::Stroke::new(1.5, edge));
            }
        }
    }
}

/// The row menu where it was opened: on a group, on a layer, or on the empty space.
fn row_menu(target: &MenuTarget<String>, groups: &[Group], pens: &[crate::server::Pen], benched: &HashSet<String>) -> Vec<Entry<String>> {
    let entry = |id: &str, label: &str| Entry::new(id.to_owned(), label.to_owned());
    match &target.row {
        Some(LayerRowKey::Layer(id)) if id == TRY_ROW => Vec::new(),
        Some(LayerRowKey::Layer(id)) => {
            let group = groups.iter().any(|group| group.id == *id);
            let mut rows = Vec::new();
            if benched.contains(id) {
                rows.extend([entry(OPEN_BENCH, "Open in Bench"), Entry::separator()]);
            }
            rows.extend([entry(RENAME, "Rename…"), entry(DUPLICATE, "Duplicate"), entry(DELETE, "Delete"), Entry::separator(), entry(GROUP, "Group")]);
            if group {
                rows.push(entry(UNGROUP, "Ungroup"));
            } else {
                rows.extend(crate::layer_pens::entries(pens));
            }
            rows
        }
        None => vec![entry(NEW_LAYER, "New Layer…")],
        _ => Vec::new(),
    }
}

/// The New layer button's size at the footer's start.
const NEW_W: f32 = 104.0;
const NEW_H: f32 = 24.0;
/// The footer's working buttons at its end (group, new layer, delete): their width from the panel's end edge.
const FOOTER_LIVE_W: f32 = 86.0;

/// The New layer menu (Z3, and Ian 2026-11-24: "not clear about opening a specific type of layer or the generator
/// gallery"): the drawn kinds, then the catalogue of generators and the Gallery. The framework's + stays the quick
/// empty drawing layer.
const NEW_PEN: &str = "pen";
const NEW_FREEHAND: &str = "freehand";
const NEW_SHAPE: &str = "shape";
const NEW_GENERATOR: &str = "generator";
const NEW_GALLERY: &str = "gallery";

fn new_menu() -> Vec<Entry<&'static str>> {
    vec![
        Entry::new(NEW_PEN, "Pen"),
        Entry::new(NEW_FREEHAND, "Freehand"),
        Entry::new(NEW_SHAPE, "Shape"),
        Entry::separator(),
        Entry::new(NEW_GENERATOR, "Generator…"),
        Entry::new(NEW_GALLERY, "Gallery…"),
    ]
}

/// Runs a pick of the New layer menu. A bench taking over is left first for a drawn kind (it is drawn on the canvas).
fn new_layer(scene: &mut Scene, what: &str) {
    match what {
        NEW_PEN | NEW_FREEHAND | NEW_SHAPE => {
            crate::window::leave_takeover(scene);
            let label = match what {
                NEW_PEN => "Pen",
                NEW_FREEHAND => "Freehand",
                _ => "Shape",
            };
            scene.new_drawn_layer(label);
        }
        NEW_GENERATOR => scene.open_browser(),
        NEW_GALLERY => scene.gallery.wanted = true,
        _ => {}
    }
}

/// The hint an empty list shows, one quiet line at its top.
pub const EMPTY_HINT: &str = "No layers yet: New layer, below, adds one";

pub fn show(ui: &mut Ui, scene: &mut Scene) {
    // A selection made on the canvas scrolls its row into view (opening its groups when it is a layer inside them).
    let reveal = scene.edit.reveal.take();
    let tree_empty = scene.layers.is_empty() && scene.groups.is_empty() && scene.bench_ws.is_none();
    let events = {
        let selection = scene.selection_ids();
        let tree = Tree {
            layers: &scene.layers,
            groups: &scene.groups,
            lead: selection.last().cloned(),
            selection,
            modules: &scene.modules.effects,
            fx_open: &scene.fx_open,
            groups_open: &scene.groups_open,
            try_row: scene.bench_ws.as_ref().map(|bench| format!("{} (try)", bench.title())),
        };
        let (layers, pens, groups) = (&scene.layers, &scene.pens, &scene.groups);
        let library_pens = &scene.catalog.pens;
        let benched: HashSet<String> = layers.iter().filter(|l| has_bench(l)).map(|l| l.id.clone()).collect();
        // Each layer row's pen colour; a group's its layers' pen when they share one, else a dash. The row's own
        // trailing cell is an empty text: it draws nothing and reports where the row is, for the pen column.
        let pen_of = |id: &String| -> RowPen {
            let colors: Vec<Color32> = layers
                .iter()
                .enumerate()
                .filter(|(_, layer)| layer.id == *id || ops::chain(groups, layer.group_id.as_deref()).contains(id))
                .filter_map(|(at, _)| pens.get(at).map(|pen| pen.0))
                .collect();
            match colors.split_first() {
                Some((first, rest)) if rest.iter().all(|c| c == first) => Some(*first),
                _ => None,
            }
        };
        let mut rows: Vec<(egui::Rect, RowPen)> = Vec::new();
        let panel = LayersPanel::new(&tree)
            .settings(&scene.layers_settings)
            .blend_rows(false)
            .filter_bar(false)
            .trailing(|_: &String, _: &LayerInfo| craft::ui::display::Text::new(""), |id: &String, shown: egui::Response| rows.push((shown.rect, pen_of(id))))
            .row_menu(move |target| row_menu(target, groups, library_pens, &benched));
        let panel = match reveal {
            Some((id, groups)) => panel.reveal(id, groups),
            None => panel,
        };
        // The list, narrower by the pen column at its right edge; the column is painted beside it.
        let right = ui.max_rect().right();
        ui.set_max_width(ui.max_rect().width() - PEN_STRIP);
        let out = panel.show(ui);
        let strip = egui::Rect::from_min_max(egui::pos2(right - PEN_STRIP, out.response.rect.top()), egui::pos2(right, out.response.rect.bottom()));
        pen_column(ui, strip, &rows);
        // New layer, at the start of the footer's row, where the framework's own buttons leave room (they sit at its
        // end): a menu of the kinds of layer, the catalogue and the Gallery.
        let rect = out.response.rect;
        // The footer's start holds the framework's link, effects, mask and adjustment buttons, which do nothing here
        // (W7): under them goes the New layer button, so they are painted over (group, new layer and delete, at the
        // end, stay). In the 240-point Layers column of the split window they and the button overlapped.
        let dead = egui::Rect::from_min_max(egui::pos2(rect.left() + 1.0, rect.bottom() - NEW_H - 5.0), egui::pos2((rect.right() - FOOTER_LIVE_W).max(rect.left() + NEW_W + 8.0), rect.bottom() - 1.0));
        ui.painter().rect_filled(dead, 0.0, crate::look::Surfaces::of(ui.ctx()).panel);
        let at = egui::Rect::from_min_size(egui::pos2(rect.left() + 6.0, rect.bottom() - NEW_H - 2.0), egui::vec2(NEW_W, NEW_H));
        let mut slot = ui.new_child(egui::UiBuilder::new().max_rect(at).layout(egui::Layout::left_to_right(egui::Align::Center)));
        let button = craft::ui::buttons::Button::new("New layer")
            .trailing_icon(craft::ui::primitives::IconSpec::svg(craft::behavior::IconId::new("chevron_down")))
            .id_salt("layers-new")
            .tooltip("A new layer: Pen, Freehand or Shape to draw, a generator from the catalogue, or a drawing from the Gallery")
            .show(&mut slot);
        let picked = craft::ui::menu::Menu::new("New layer").opened_by(&button.response, craft::ui::contract::Trigger::Click).pick(ui, &new_menu()).picked;
        // An empty list says where to start, in one quiet line at its top.
        if tree_empty {
            // Wrapped to the list's width (the Layers column is narrow).
            let weak = ui.visuals().weak_text_color();
            let galley = ui.painter().layout(EMPTY_HINT.to_owned(), egui::FontId::proportional(12.0), weak, (rect.width() - 24.0).max(60.0));
            ui.painter().galley(egui::pos2(rect.left() + 12.0, rect.top() + 14.0), galley, weak);
        }
        (out.events, picked)
    };
    let (events, picked) = events;
    if let Some(what) = picked {
        new_layer(scene, what);
    }
    for event in events {
        if crate::window::taken_over(scene) {
            takeover_event(scene, event);
        } else {
            apply(scene, event);
        }
    }
}

/// An event of the list while a takeover has the window (W2 B): a click on a layer leaves the takeover and selects it;
/// the try's own row does nothing; the eyes, groups and row menus work as in the document.
fn takeover_event(scene: &mut Scene, event: LayersEvent<String>) {
    let on_try = |row: &LayerRowKey<String>| row.layer() == TRY_ROW;
    match event {
        LayersEvent::Select(select) => {
            let ids: Vec<String> = match select.change {
                SelectionChange::Set(ids) => ids,
                SelectionChange::Toggle(id) => vec![id],
                _ => Vec::new(),
            };
            let ids: Vec<String> = ids.into_iter().filter(|id| id != TRY_ROW).collect();
            if !ids.is_empty() {
                crate::window::leave_takeover(scene);
                scene.select_ids(&ids);
                scene.status = format!("{}; back to the document", scene.status);
            }
        }
        LayersEvent::Toggle(ref toggle) if toggle.rows.iter().any(on_try) => {}
        LayersEvent::Activate { ref row, .. } if on_try(row) => {}
        LayersEvent::Menu { ref target, .. } if target.row.as_ref().is_some_and(on_try) => {}
        LayersEvent::Drop(_) | LayersEvent::FooterDrop { .. } => {}
        event => apply(scene, event),
    }
}

/// The layer ids among dropped rows.
fn layer_rows(rows: &[LayerRowKey<String>]) -> Vec<String> {
    rows.iter().filter_map(|row| if let LayerRowKey::Layer(id) = row { Some(id.clone()) } else { None }).collect()
}

/// Runs a row menu command on the selection.
pub fn run_menu(scene: &mut Scene, command: &str) {
    let selection = scene.selection_ids();
    match command {
        RENAME => scene.ask_rename(selection.last()),
        DUPLICATE => scene.duplicate_ids(&selection),
        DELETE => scene.delete_ids(&selection),
        GROUP => scene.group_ids(&selection),
        UNGROUP => scene.ungroup_selection(),
        NEW_LAYER => scene.open_browser(),
        OPEN_BENCH => scene.open_bench(None),
        _ => {
            let _ = crate::layer_pens::run(scene, command);
        }
    }
}

fn apply(scene: &mut Scene, event: LayersEvent<String>) {
    match event {
        LayersEvent::Select(select) => match select.change {
            SelectionChange::Set(ids) => scene.select_ids(&ids),
            SelectionChange::Toggle(id) => scene.toggle_selected(&id),
            SelectionChange::Clear => scene.clear_selection(),
            _ => {}
        },
        LayersEvent::Toggle(toggle) if toggle.column == LayerColumn::Visibility => {
            let Some(&on) = toggle.edit.landed() else { return };
            // A sweep down the column updates as it goes and is stored when it ends.
            let stored = matches!(toggle.edit, EditEvent::Set { .. } | EditEvent::Commit { .. });
            let mut rows: Vec<String> = layer_rows(&toggle.rows);
            // A press on the eye of a row in a multi-selection sets every selected row's eye (not a keyframe's: its
            // visibility is its master's).
            let selection = scene.selection_ids();
            if matches!(toggle.edit, EditEvent::Set { .. }) && rows.len() == 1 && selection.len() > 1 && selection.contains(&rows[0]) {
                let keyframe = |id: &String| scene.layer_at(id).is_some_and(|at| scene.layers[at].animation_owner_id.is_some());
                let first = rows[0].clone();
                rows.extend(selection.into_iter().filter(|id| *id != first && !keyframe(id)));
            }
            for id in rows {
                scene.set_visible(&id, on, stored);
            }
        }
        LayersEvent::FxOpen { layer, open, all, .. } => {
            let ids: Vec<String> = scene.layers.iter().filter(|held| all || held.id == layer).map(|held| held.id.clone()).collect();
            for id in ids {
                if open {
                    scene.fx_open.insert(id);
                } else {
                    scene.fx_open.remove(&id);
                }
            }
        }
        LayersEvent::Open(change) => {
            let ids: Vec<String> = if change.all { scene.groups.iter().map(|group| group.id.clone()).collect() } else { vec![change.key] };
            for id in ids {
                if change.open {
                    scene.groups_open.insert(id);
                } else {
                    scene.groups_open.remove(&id);
                }
            }
        }
        LayersEvent::Rename { layer, text, .. } => scene.rename(&layer, &text),
        // A double click on a generator's layer reopens it in its bench (J12); on any other row it renames it (Rename…
        // in the row menu renames a generator's layer).
        LayersEvent::Activate { row: LayerRowKey::Layer(id), on: ActivateOn::Row, .. } => {
            if scene.layer_at(&id).is_some_and(|at| has_bench(&scene.layers[at])) {
                scene.select_ids(std::slice::from_ref(&id));
                scene.open_bench(None);
            } else {
                scene.ask_rename(Some(&id));
            }
        }
        // A double click on an effect row opens that step in the Inspector (W9); on the Effects row, the first step.
        LayersEvent::Activate { row: LayerRowKey::Effects(id, at), .. } => scene.open_step(&id, at.unwrap_or(0)),
        LayersEvent::Drop(edit) => {
            if matches!(edit, EditEvent::Set { .. } | EditEvent::Commit { .. })
                && let Some(LayerDrop::Layers(mv)) = edit.landed()
            {
                let mv = mv.clone();
                scene.drop_rows(&mv);
            }
        }
        LayersEvent::Footer(action) => match action {
            // The + makes an empty drawing layer at once; Alt+click (the framework's "ask") opens the catalogue, as
            // the button beside the footer does (Z3).
            LayersFooterAction::NewLayer { ask: true, .. } => scene.open_browser(),
            LayersFooterAction::NewLayer { .. } => scene.new_empty_layer(),
            LayersFooterAction::NewGroup { .. } => {
                let selection = scene.selection_ids();
                scene.group_ids(&selection);
            }
            LayersFooterAction::Delete { .. } => {
                let selection = scene.selection_ids();
                scene.delete_ids(&selection);
            }
            _ => scene.status = "not part of AxiBridge".to_owned(),
        },
        LayersEvent::FooterDrop { button, rows, .. } => {
            let ids = layer_rows(&rows);
            match button {
                LayersFooterButton::NewLayer => scene.duplicate_ids(&ids),
                LayersFooterButton::NewGroup => scene.group_ids(&ids),
                LayersFooterButton::Delete => scene.delete_ids(&ids),
                _ => {}
            }
        }
        LayersEvent::Menu { command, .. } => run_menu(scene, &command),
        LayersEvent::ShowOnly(LayerRowKey::Layer(id)) => scene.show_only(&id),
        LayersEvent::UndoShowOnly(LayerRowKey::Layer(id)) => scene.undo_show_only(&id),
        LayersEvent::ShowOnly(_) => scene.status = "Show only works on a layer's eye, not a group's".to_owned(),
        _ => {}
    }
}
