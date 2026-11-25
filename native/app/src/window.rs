//! The window's arrangement, as Ian decided it on 2026-11-23 (`docs/design/2026-11-23-native-ui-ideas.md`; the
//! handles in brackets are that note's):
//!
//! - **Split** (W1 B): the tool rail at the window's start, Layers beside it (hideable), the canvas, the Inspector full
//!   height at the end. A setting moves Layers under the Inspector instead, shorter, so both forms can be judged in the
//!   app ("Try both"). View > Show Layers and View > Layers Under the Inspector; both persist.
//! - **A takeover** (a bench) replaces the canvas and the Inspector only (W2 B): the layer list stays, the try is a
//!   row in it, and a click on a layer leaves the takeover. Sheets and Versions are tabs beside Layers (uiplot, Z5
//!   and Z2) and go wherever Layers goes; the Plot workspace (Z7 B) takes the whole body while it is open.
//! - **A switcher in the title bar** (W3 B, W8): Compose, Bench, Sheets, Plot; the lit word is where you are.
//! - **The options bar** under the title bar is always there (Q8, Q9 B, Q10 B, Q11; `tool_options.rs`), so the canvas
//!   never jumps when the tool changes and the paper is never covered.
//! - **A step's parameters open in the list**, the row unfolding in place (Ian, 2026-11-24, after trying the palette:
//!   "i prefer a collapsible dropdown than this thing"). The palette beside the selection (J1 D) stays as a setting,
//!   off by default: View > Step Parameters in a Palette (`inspector.rs`).
//!
//! The settings are the window's, not the document's: `CONFIG_DIR/native-window.json`.

use crate::{Panel, Scene, State};
use craft::ui::contract::{Bind, Entry, Props as _, Show as _};
use craft::ui::docking::HidePanels;
use craft::ui::patterns::dock::DockArea;
use craft_behavior::Axis;
use craft_behavior::dock::{Column, DockEdge, Group, Layout, Node, Permissions, SplitSize, Workspace};
use egui::{Rect, Ui, pos2, vec2};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::path::PathBuf;

/// Where the Layers panel stands.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum LayersAt {
    /// Beside the tool rail, full height (W1 B).
    #[default]
    Left,
    /// Under the Inspector at the window's end, shorter (the switch Ian asked for to judge both).
    Right,
}

/// The window's own settings, kept across launches.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct Settings {
    pub layers: LayersAt,
    pub layers_hidden: bool,
    /// A step's parameters open in a palette beside the selection (J1 D); off, they open in the list (J1 A).
    pub palette: bool,
}

impl Default for Settings {
    fn default() -> Self {
        Settings { layers: LayersAt::Left, layers_hidden: false, palette: false }
    }
}

/// Where the window is: the switcher's lit word.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Place {
    Compose,
    Bench,
    Sheets,
    Plot,
}

impl Place {
    pub fn word(self) -> &'static str {
        match self {
            Place::Compose => "Compose",
            Place::Bench => "Bench",
            Place::Sheets => "Sheets",
            Place::Plot => "Plot",
        }
    }
}

/// The screen rects of the window's parts on the last pass, for the palette's placement and `ui.inspect`.
#[derive(Clone, Copy, Debug, Default)]
pub struct Rects {
    pub rail: Option<Rect>,
    pub layers: Option<Rect>,
    pub inspector: Option<Rect>,
    pub canvas: Option<Rect>,
    pub options: Option<Rect>,
    pub takeover: Option<Rect>,
    pub palette: Option<Rect>,
}

pub struct Window {
    pub settings: Settings,
    path: Option<PathBuf>,
    /// The settings the dock's workspace was built for.
    built: Option<LayersAt>,
    pub rects: Rects,
    /// The Layers panel's height in the arrangement under the Inspector, for the takeover's list (it keeps its place).
    right_layers_h: f32,
}

/// The takeover's column width as a bench or Sheets reported it this pass (`takeover_split`).
const COLUMN_KEY: &str = "axibridge-takeover-column";
/// The height kept free at the foot of the takeover's column for the Layers list (the arrangement under the
/// Inspector).
const FOOT_KEY: &str = "axibridge-takeover-foot";

/// The Layers column's width in the split (W1 B's mock gives it about a quarter less than the Inspector).
const LAYERS_W: f32 = 240.0;
/// The Inspector's width.
const INSPECTOR_W: f32 = 320.0;
/// The Inspector's height above Layers.
const INSPECTOR_H: f32 = 420.0;

impl Window {
    /// The settings in `dir/native-window.json`, else the defaults; `None` keeps them for the session only.
    pub fn load(dir: Option<PathBuf>) -> Self {
        let path = dir.map(|dir| dir.join("native-window.json"));
        let settings = path.as_ref().and_then(|p| std::fs::read_to_string(p).ok()).and_then(|text| serde_json::from_str(&text).ok()).unwrap_or_default();
        Window { settings, path, built: None, rects: Rects::default(), right_layers_h: 0.0 }
    }

    fn save(&self) {
        let Some(path) = &self.path else { return };
        let Ok(text) = serde_json::to_string_pretty(&self.settings) else { return };
        let tmp = path.with_extension("json.tmp");
        if std::fs::write(&tmp, text).is_ok() {
            let _ = std::fs::rename(&tmp, path);
        }
    }

    pub fn set_layers_at(&mut self, at: LayersAt) {
        if self.settings.layers != at {
            self.settings.layers = at;
            self.save();
        }
    }

    pub fn set_layers_hidden(&mut self, hidden: bool) {
        if self.settings.layers_hidden != hidden {
            self.settings.layers_hidden = hidden;
            self.save();
        }
    }

    pub fn set_palette(&mut self, on: bool) {
        if self.settings.palette != on {
            self.settings.palette = on;
            self.save();
        }
    }

    /// What `ui.inspect` reports as `layout`: the settings, where the window is, and its parts' rects
    /// (`[x, y, w, h]` in points).
    pub fn report(&self, place: Place) -> Value {
        let r = |rect: Option<Rect>| rect.map(|r| json!([r.min.x, r.min.y, r.width(), r.height()]));
        json!({
            "layers": self.settings.layers,
            "layers_hidden": self.settings.layers_hidden,
            "palette": self.settings.palette,
            "place": place.word(),
            "panels": {
                "Rail": r(self.rects.rail), "Layers": r(self.rects.layers), "Inspector": r(self.rects.inspector),
                "Canvas": r(self.rects.canvas), "Options": r(self.rects.options), "Takeover": r(self.rects.takeover),
                "Palette": r(self.rects.palette),
            },
        })
    }
}

/// The dock's workspace for `at`: the canvas and the Inspector, and Layers on its side.
pub fn workspace(at: LayersAt) -> Workspace<Panel> {
    let canvas = Node::tabs(vec![Panel::Canvas], 0);
    let group = |panel| Group::new(vec![panel], 0);
    // Sheets and Versions are tabs beside Layers (uiplot, Z5 and Z2): they go where Layers goes.
    let layers_group = || Group::new(vec![Panel::Layers, Panel::Sheets, Panel::Versions], 0);
    let root = match at {
        LayersAt::Left => {
            let layers = Node::dock(DockEdge::Start, vec![Column::new(vec![layers_group()]).with_width(LAYERS_W)]);
            let inspector = Node::dock(DockEdge::End, vec![Column::new(vec![group(Panel::Inspector)]).with_width(INSPECTOR_W)]);
            Node::split(Axis::X, SplitSize::Ratio(0.2), layers, Node::split(Axis::X, SplitSize::Ratio(0.78), canvas, inspector))
        }
        // Layers under the Inspector in one column: the last group fills what the Inspector's height leaves
        // (`inspector_heights`).
        LayersAt::Right => {
            let side = Column::new(vec![group(Panel::Inspector), layers_group()]).with_width(INSPECTOR_W);
            Node::split(Axis::X, SplitSize::Ratio(0.78), canvas, Node::dock(DockEdge::End, vec![side]))
        }
    };
    Workspace::new(Layout::new(Some(root), Vec::new()))
}

/// The Inspector's heights in a dock column: under it, Layers takes what this leaves (about 300 points in a window of
/// the default height); alone in its column it fills it.
pub fn inspector_heights() -> craft::ui::docking::DockHeights {
    craft::ui::docking::DockHeights::new(INSPECTOR_H).compact(260.0)
}

/// Where the window is now: Plot while its workspace is open, a bench while one takes over, Sheets while its tab is in
/// front (the canvas shows the sheet), else Compose.
pub fn place(scene: &Scene) -> Place {
    if scene.plot_dialog.is_some() {
        Place::Plot
    } else if scene.bench_ws.is_some() {
        Place::Bench
    } else if scene.sheets_front && scene.sheets.ws.is_some() {
        Place::Sheets
    } else {
        Place::Compose
    }
}

/// Whether a takeover (a bench) has the canvas and the Inspector.
pub fn taken_over(scene: &Scene) -> bool {
    scene.bench_ws.is_some()
}

/// Leaves a takeover for the document, as its own Close does.
pub fn leave_takeover(scene: &mut Scene) {
    if scene.park_bench() {
        scene.status = "bench closed".into();
    }
}

/// Goes to `place`: the switcher's click. Compose leaves a takeover; Bench opens one (the selected layer's when it was
/// kept from a bench, else the generator benched last this session, else the catalogue narrowed to generators:
/// `Scene::bench_from_switcher`); Sheets opens the workspace; Plot opens today's Plot dialog over whatever is
/// shown (Plot plots what the canvas shows).
pub fn go(scene: &mut Scene, to: Place) {
    if place(scene) == to {
        return;
    }
    // Leaving Plot by the switcher closes it, as its own Close does (Ian, 2026-11-24: "you cant leave the plot tab
    // without clicking on close button"); while a job runs it stays, so Stop stays on screen.
    if let Some(dialog) = scene.plot_dialog.as_mut() {
        if dialog.busy() {
            dialog.say("A job is running: stop it before leaving Plot.");
            scene.status = "A job is running: stop it before leaving Plot".into();
            return;
        }
        scene.plot_dialog = None;
        scene.status = "Plot closed".into();
        // Plot stood over this place already (a bench, Sheets, or the drawing).
        if place(scene) == to {
            return;
        }
    }
    // Leaving Sheets: the drawing again on the canvas, Layers in front.
    let sheets_front = scene.sheets_front;
    let to_layers = |scene: &mut Scene| {
        if sheets_front {
            scene.tab_wanted = Some(Panel::Layers);
        }
    };
    match to {
        Place::Compose => {
            leave_takeover(scene);
            to_layers(scene);
        }
        Place::Bench => {
            to_layers(scene);
            scene.bench_from_switcher();
        }
        Place::Sheets => {
            leave_takeover(scene);
            // The Sheets tab is beside Layers: shown, whatever F7 left.
            scene.window.set_layers_hidden(false);
            scene.open_sheets();
        }
        // uiplot's Plot workspace (Z7 B), opened on the next pass; it plots what the canvas shows.
        Place::Plot => {
            leave_takeover(scene);
            scene.plot_wanted = true;
        }
    }
}

/// The switcher at the title bar's start (W3 B): four words, the lit one where the window is. Returns the place
/// clicked.
pub fn switcher(ui: &mut Ui, now: Place, document: bool) -> Option<Place> {
    let places = [Place::Compose, Place::Bench, Place::Sheets, Place::Plot];
    let entries: Vec<Entry<u8>> = places
        .iter()
        .enumerate()
        .map(|(i, p)| {
            let entry = Entry::new(i as u8, p.word());
            // Sheets and Plot are the document's (engine mode has the web app's Plot tab).
            if matches!(p, Place::Sheets | Place::Plot) && !document { entry.enabled(false) } else { entry }
        })
        .collect();
    let at = places.iter().position(|p| *p == now).unwrap_or(0) as u8;
    let picked = craft::ui::choice::Segmented::new("Workspace", Bind::given(at), &entries).id_salt("axibridge-switcher").show(ui);
    picked.value().copied().filter(|i| *i != at).and_then(|i| places.get(usize::from(i)).copied())
}

/// The takeover's stage and column inside `full`, for a bench or Sheets that draws its column `column` wide: the
/// column at the end, shortened at its foot when the Layers list stands under it (the arrangement under the
/// Inspector).
pub fn takeover_split(ctx: &egui::Context, full: Rect, column: f32) -> (Rect, Rect) {
    let foot = ctx.data(|d| d.get_temp::<f32>(egui::Id::unique(FOOT_KEY))).unwrap_or(0.0);
    ctx.data_mut(|d| d.insert_temp(egui::Id::unique(COLUMN_KEY), column));
    let stage = Rect::from_min_max(full.min, pos2(full.max.x - column, full.max.y));
    let side = Rect::from_min_max(pos2(full.max.x - column, full.min.y), pos2(full.max.x, (full.max.y - foot).max(full.min.y + 120.0)));
    (stage, side)
}

/// The tool rail, in the shell's start slot: the canvas's tools, dimmed while a takeover has the canvas.
pub fn rail(ui: &mut Ui, scene: &mut Scene) {
    scene.window.rects.rail = Some(ui.max_rect());
    let takeover = taken_over(scene) || scene.plot_dialog.is_some();
    ui.scope(|ui| {
        if takeover {
            ui.disable();
        }
        crate::tool_rail(ui, scene);
    });
}

/// The window's body: the dock (Layers, the canvas, the Inspector), a takeover in the canvas's and the Inspector's
/// place.
pub fn body(ui: &mut Ui, state: &mut State) {
    // The Plot workspace takes the whole body while it is open (uiplot, Z7 B): the drawing with the pen, the time left,
    // the next pen, Stop. Editing controls are gone until it closes.
    if state.scene.plot_dialog.is_some() {
        state.scene.window.rects = Rects { rail: state.scene.window.rects.rail, options: state.scene.window.rects.options, takeover: Some(ui.max_rect()), ..Rects::default() };
        crate::plotting::workspace(ui, &mut state.scene);
        return;
    }
    let State { workspace, scene } = state;
    let at = scene.window.settings.layers;
    if scene.window.built != Some(at) {
        *workspace = self::workspace(at);
        scene.window.built = Some(at);
        scene.inspector_folded = false;
    }
    // A tab beside Layers asked for (File > Sheets…, File > Versions…, the switcher) comes to the front; then which
    // tabs are.
    if let Some(panel) = scene.tab_wanted.take() {
        let _ = workspace.apply(craft_behavior::dock::Action::activate(panel), false, |_| Permissions::ALL);
    }
    let front = |panel: Panel| workspace.layout.panel_state(&panel) == craft_behavior::dock::PanelState::Front;
    scene.sheets_front = front(Panel::Sheets) && !scene.window.settings.layers_hidden;
    scene.versions_front = front(Panel::Versions) && !scene.window.settings.layers_hidden;
    // Under the Inspector, while a sheet is on the canvas the Inspector has nothing of it to edit: its group folds to
    // its tab so the Sheets tab has the column (uiplot); it opens again when the tab goes behind. Beside the rail the
    // Sheets tab has its own column, and the Inspector stays.
    let fold = scene.sheets_front && at == LayersAt::Right;
    if fold != scene.inspector_folded {
        let was = workspace.layout.panel_state(&Panel::Inspector) != craft_behavior::dock::PanelState::Front;
        if fold && !was || !fold {
            let _ = workspace.apply(craft_behavior::dock::Action::set_minimized(Panel::Inspector, fold), false, |_| Permissions::ALL);
        }
        scene.inspector_folded = fold;
    }
    let takeover = taken_over(scene);
    let rects = scene.window.rects;
    scene.window.rects = Rects { rail: rects.rail, options: rects.options, ..Rects::default() };
    // Under the Inspector, a takeover's column keeps its foot for the Layers list (`takeover_in`); the dock hides it.
    let hidden = scene.window.settings.layers_hidden || (takeover && at == LayersAt::Right);
    // Sheets is a place of the switcher, not a tab to find beside Layers (Ian, 2026-11-24: "confused by sheets being in
    // 2 different places"): its tab shows only while the window is there, alone in the column; Compose brings Layers
    // and Versions back.
    let in_sheets = scene.sheets_front;
    let keep = move |panel: &Panel| match panel {
        Panel::Sheets => !hidden && in_sheets,
        Panel::Layers | Panel::Versions => !hidden && !in_sheets,
        Panel::Inspector => !takeover,
        Panel::Canvas => true,
    };
    let hide = HidePanels::Except(&keep);
    let _ = DockArea::new("Dock", Bind::bound(workspace), scene, craft::ui::docking::DockConfig::default().native_windows(false)).hide(hide).show(ui);
}

/// The canvas group's room: a takeover draws there in place of the canvas (and of the Inspector, which the dock hid),
/// and under the Inspector the Layers list at its column's foot. Returns whether it did.
pub fn takeover_in(ui: &mut Ui, scene: &mut Scene, rect: Rect) -> bool {
    if !taken_over(scene) {
        return false;
    }
    scene.window.rects.takeover = Some(rect);
    let foot = if scene.window.settings.layers == LayersAt::Right && !scene.window.settings.layers_hidden { scene.window.right_layers_h.max(200.0) } else { 0.0 };
    ui.ctx().data_mut(|d| d.insert_temp(egui::Id::unique(FOOT_KEY), foot));
    ui.scope_builder(egui::UiBuilder::new().max_rect(rect), |ui| {
        ui.set_clip_rect(rect);
        crate::bench::show(ui, scene);
    });
    if foot > 0.0 {
        let column = ui.ctx().data(|d| d.get_temp::<f32>(egui::Id::unique(COLUMN_KEY))).unwrap_or(INSPECTOR_W);
        foot_layers(ui, scene, Rect::from_min_max(pos2(rect.max.x - column, rect.max.y - foot), rect.max));
    }
    true
}

/// The Layers list at the foot of a takeover's column: a heading as the dock's, the list under it.
fn foot_layers(ui: &mut Ui, scene: &mut Scene, rect: Rect) {
    let painter = ui.painter_at(rect);
    painter.rect_filled(rect, 0.0, ui.visuals().panel_fill);
    painter.line_segment([rect.left_top(), rect.right_top()], ui.visuals().widgets.noninteractive.bg_stroke);
    let head = 28.0;
    painter.text(rect.left_top() + vec2(12.0, head / 2.0), egui::Align2::LEFT_CENTER, "Layers", egui::FontId::proportional(13.0), ui.visuals().strong_text_color());
    let body = Rect::from_min_max(rect.min + vec2(0.0, head), rect.max);
    scene.window.rects.layers = Some(body);
    // A layer of its own, sized to the foot: inside the canvas group's room the list was given no height.
    egui::Area::new(egui::Id::unique("axibridge-takeover-layers")).order(egui::Order::Middle).fixed_pos(body.min).constrain(false).show(ui.ctx(), |ui| {
        ui.set_min_size(body.size());
        ui.set_max_size(body.size());
        ui.set_clip_rect(body);
        crate::layers::show(ui, scene);
    });
}

/// Notes the Layers panel's rect (the dock's), and in the arrangement under the Inspector its height, which the
/// takeover's list keeps.
pub fn note_layers(scene: &mut Scene, rect: Rect) {
    scene.window.rects.layers = Some(rect);
    if scene.window.settings.layers == LayersAt::Right && !taken_over(scene) {
        scene.window.right_layers_h = rect.height() + 28.0;
    }
}

/// Where the step palette stands (J1 D): beside the selection's box on screen, inside the canvas; with no selection
/// on screen, at the canvas's top end. `None` before the canvas has been drawn.
pub fn palette_at(scene: &Scene) -> Option<crate::inspector::PaletteAt> {
    let view = scene.edit.shown?;
    let room = scene.window.rects.canvas.unwrap_or(view.rect);
    let corners = scene.edit.frame_corners().map(|p| view.to_screen(p));
    let bounds = Rect::from_points(&corners);
    let fallback = Rect::from_min_size(pos2(room.max.x, room.min.y + 12.0), egui::Vec2::ZERO);
    let near = if !scene.selection_ids().is_empty() && bounds.area() > 1.0 && bounds.intersects(room) { bounds } else { fallback };
    Some(crate::inspector::PaletteAt { near, room })
}

impl Scene {
    /// Opens the effect step `at` of `layer` in the Inspector (W9: a double click on its row in the Layers panel),
    /// selecting the layer; in the palette arrangement the palette shows it.
    pub fn open_step(&mut self, layer: &str, at: usize) {
        let Some(i) = self.layer_at(layer) else { return };
        let Some(step) = self.layers[i].effects.get(at) else { return };
        let module = step.effect.clone();
        let label = self.modules.effects.get(&module).map_or_else(|| module.clone(), |m| m.label.clone());
        self.select_ids(&[layer.to_owned()]);
        self.inspector.open_effect(layer, at, module);
        self.status = format!("{label} opened in the Inspector");
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn both_arrangements_are_valid_layouts() {
        for at in [LayersAt::Left, LayersAt::Right] {
            let ws = workspace(at);
            assert!(ws.validate().is_ok(), "{at:?}: {:?}", ws.validate());
            let layout = &ws.layout;
            for panel in [Panel::Canvas, Panel::Layers, Panel::Inspector] {
                assert!(layout.contains(&panel), "{at:?} lacks {panel:?}");
            }
        }
    }

    #[test]
    fn settings_default_and_partial_files() {
        let s: Settings = serde_json::from_str("{}").unwrap();
        assert_eq!(s, Settings::default());
        assert!(!s.palette && !s.layers_hidden && s.layers == LayersAt::Left);
        let s: Settings = serde_json::from_str(r#"{"layers": "right"}"#).unwrap();
        assert_eq!(s.layers, LayersAt::Right);
        assert!(!s.palette);
        let text = serde_json::to_string(&Settings { layers: LayersAt::Right, layers_hidden: true, palette: false }).unwrap();
        assert_eq!(text, r#"{"layers":"right","layers_hidden":true,"palette":false}"#);
    }

    #[test]
    fn the_takeover_column_keeps_the_layers_foot() {
        let ctx = egui::Context::default();
        let full = Rect::from_min_max(pos2(0.0, 0.0), pos2(1000.0, 800.0));
        let (stage, side) = takeover_split(&ctx, full, 320.0);
        assert_eq!((stage.max.x, side.min.x, side.max.y), (680.0, 680.0, 800.0));
        ctx.data_mut(|d| d.insert_temp(egui::Id::unique(FOOT_KEY), 300.0_f32));
        let (_, side) = takeover_split(&ctx, full, 320.0);
        assert_eq!(side.max.y, 500.0);
    }
}
