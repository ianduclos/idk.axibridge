//! The native AxiBridge window: a Mac title bar and native menus, a dock with the canvas, a layers
//! panel and an inspector (`inspector.rs`, its forms built at runtime from each module's JSON
//! Schema in `form.rs`), and a status bar, over the Python engine. Dragging an effect control
//! previews on the engine; letting go stores the edit there (one undo step), and Undo and Redo are
//! the engine's.
//!
//!   axibridge-native [--port N | --url http://host:port] [--select LAYER_ID]
//!
//! With no flag the window attaches to the engine on the user port, or starts one and stops it on
//! close (`engine.rs`). `--port N` does the same on another port; `--url` only attaches.
//! `--screenshot FILE` saves the window's own picture as a PNG once it has settled, then exits;
//! `--close-after N` asks the window to close after N frames. Both are for checking the app
//! without a person at the screen. `--control-port N` lets a script click, type and take pictures
//! while the window runs (`control.rs`); with `--background` the window opens below every other window, so a
//! scripted check can drive it without taking the screen.

mod agent_uses;
mod assets;
mod backend;
mod bench;
mod browser;
mod canvas;
mod control;
mod edits;
mod engine;
mod file;
#[cfg(target_os = "macos")]
mod finder;
mod fill;
mod form;
mod gallery;
mod inspector;
mod layer_form;
mod layer_pens;
mod layers;
mod library;
mod library_keys;
mod lines;
mod look;
mod local;
mod occlusion;
mod ops;
mod pen;
mod pen_modes;
mod pens;
mod plotting;
mod prompt;
mod real_size;
mod quick;
mod server;
mod timeline;
mod output;
mod sheets;
mod status;
mod show_only;
mod tool_options;
mod versions;
// The window's arrangement, the title bar's switcher, the takeover (native/app/RESULTS-uiwindow.md).
mod window;
// Animation and sheets, what was left (native/app/RESULTS-motion.md).
mod glyphs;
mod gif;
mod motion;

use craft::layers::ui::options::LayersSettings;
use craft::theme::ModeChoice;
use craft::ui::bars::{Bar, BarKind};
use craft::ui::canvas::{Momentary, NavigationOptions, ViewCommands};
use craft::ui::contract::{BodyCx, CommandSet, Show as _, ShowContainer as _, SizeLimits};
use craft::ui::display::{Divider, Text};
use craft::ui::docking::{DockPanels, GroupAt, PanelSpec};
use craft::ui::list::ThumbSize;
use craft::ui::runtime::commands::{self, CommandInput, CommandRef, CommandState, EditCommands, FireSource};
use craft::ui::runtime::env::{RootEnv, WindowKey};
use craft::ui::runtime::frame::{FrameInput, FrameOutput};
use craft::ui::runtime::windows::{WindowAction, WindowHost};
use craft::ui::shell::app::{AppSpec, ShellApp, native_options};
use craft::ui::shell::embed;
use craft::ui::shell::embed::CloseDecision;
use craft::ui::shell::{AppShell, CanvasPanel, Title, TitleBar};
use craft::window::Prefix;
use craft::window::policy::{Backend, TitleBarPref, decide_for};
use craft_behavior::dock::{Permissions, Workspace};
use craft_behavior::kurbo::Point;
use craft_behavior::placement::Defaults;
use craft_behavior::CanvasView;
use egui::{Color32, Ui};
use serde_json::{Value, json};
use craft::dialogs::{Answer, Dialogs};
use edits::{Pending, dialogs, seed_now};
use inspector::UploadTarget;
use canvas::{Line, Plot, line};
use window::Place;
use server::{Catalog, Change, Loaded, Modules, Outcome, ProjectLayer, Worker};
use std::collections::{HashMap, HashSet, VecDeque};
use std::sync::mpsc::{Receiver, channel};

/// The app's own commands; Undo and Redo are the library's `EditCommands`, the zoom commands the canvas's.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, CommandSet)]
#[command(prefix = "axibridge")]
#[non_exhaustive]
pub enum AppCmd {
    /// Reads the project from the server again.
    #[command(label = "Reload Project", default = "Cmd+Shift+R")]
    Reload,
    /// Opens a saved project; the menu rows carry the project's name as a parameter.
    #[command(label = "Open Project")]
    Open,
    /// Replaces the project with a new, empty one (unsaved changes are asked about first).
    #[command(label = "New Project", default = "Cmd+N")]
    New,
    /// Lists the saved projects to open one.
    #[command(label = "Open…", default = "Cmd+O")]
    OpenDialog,
    /// Saves the project under its name.
    #[command(label = "Save", default = "Cmd+S")]
    Save,
    /// Saves the project under a new name, which renames it.
    #[command(label = "Save As…", default = "Cmd+Shift+S")]
    SaveAs,
    /// Opens the catalogue (the Module Library's generators, the drawn kinds first) to add a layer.
    #[command(label = "New Layer…")]
    NewLayer,
    /// Duplicates the selected layers and groups (the web app's Cmd+D).
    #[command(label = "Duplicate", default = "Cmd+D")]
    Duplicate,
    /// Deletes the selected layers and groups; Delete and Backspace run Edit's Delete.
    #[command(label = "Delete Layer")]
    DeleteLayer,
    /// Asks for a new name for the lead row of the Layers panel.
    #[command(label = "Rename Layer…")]
    Rename,
    /// Wraps the selection in a new group (the web app's Cmd+G).
    #[command(label = "Group Layers", default = "Cmd+G")]
    Group,
    /// Document mode: layers that keep their saved drawing (a module changed since it was saved) show today's.
    #[command(label = "Update Drawing")]
    RefreshDrawing,
    /// Document mode: opens a document or an old project folder anywhere, through the macOS panel.
    #[command(label = "Open Other Location…")]
    OpenOther,
    /// Document mode: the Plot workspace (`plotting.rs`): the drawing with the pen, the machine and Connect, the
    /// passes, Start and Stop. Opening it starts nothing on the machine, and no engine.
    #[command(label = "Plot…")]
    Plot,
    /// Document mode: the Pens dialog (`pens.rs`): the machine pen library, shared with the web app.
    #[command(label = "Pens…")]
    Pens,
    /// Document mode: the Images dialog (`assets.rs`): the document's images and frame sequences, and Separate.
    #[command(label = "Images…")]
    Assets,
    /// Makes the selected layer an animation (keyframes A and B, a master following the timeline), one undo step.
    #[command(label = "Animate Layer")]
    Animate,
    /// Appends a keyframe to the selected animation (a copy of its last key).
    #[command(label = "Add Keyframe")]
    AddKeyframe,
    /// Keeps the selected animation's keyframe A as a plain layer and removes the rest.
    #[command(label = "Un-animate")]
    Unanimate,
    /// A manual tween from the lower of two selected layers to the upper (`timeline.rs`), one undo step.
    #[command(label = "Interpolate Between Layers")]
    Interpolate,
    /// The selected tween as baked layers, one per sweep step; the tween stays, hidden.
    #[command(label = "Explode Tween")]
    Explode,
    /// Document mode: the Animation dialog (`motion.rs`): the frame grid, a preview that plays, GIF, MP4 and frame exports.
    #[command(label = "Animation…")]
    Animation,
    /// Document mode: the Sheets workspace (`sheets.rs`): grid sheets, the tray, Plot… of the sheet shown.
    #[command(label = "Sheets…")]
    Sheets,
    /// Document mode: the drawing as a layered SVG (`output.rs`).
    #[command(label = "Export Drawing as SVG…")]
    ExportSvg,
    /// Document mode: the drawing as a PNG picture.
    #[command(label = "Export Drawing as PNG…")]
    ExportPng,
    /// Document mode: the tray's sheets as SVGs in a zip.
    #[command(label = "Export Tray as SVG Zip…")]
    ExportTray,
    /// Document mode: the document as an old-format project folder the web app opens.
    #[command(label = "Export for the Web App…")]
    ExportWeb,
    /// Document mode: the generator and effect browsers with presets, stars, ratings and tags (`library.rs`).
    #[command(label = "Module Library…", default = "Cmd+L")]
    ModuleLibrary,
    /// Document mode: the line-asset gallery (`gallery.rs`): browse, preview on the canvas, add as a layer.
    #[command(label = "Gallery…")]
    Gallery,
    /// Document mode: the selected layer's drawing (or the open bench's) kept in the gallery.
    #[command(label = "Save to Gallery…")]
    SaveToGallery,
    /// Document mode: File > Versions… (`versions.rs`): keep, list, restore and delete versions of the document.
    #[command(label = "Versions…")]
    Versions,
    /// Opens a bench: the selected layer's when it was kept from one, else the one named by the `bench`
    /// parameter (`territory`, `gesture_studies`), else Territory.
    #[command(label = "Open in Bench", default = "Cmd+B")]
    OpenBench,
    /// Document mode: a surface of Matter's on the selected layers' closed shapes, or the kept finish the selection is
    /// in, in its bench (`bench_finishes.rs`).
    #[command(label = "Finishes…")]
    Finishes,
    /// Dissolves the selected groups (the web app's Cmd+Shift+G).
    #[command(label = "Ungroup", default = "Cmd+Shift+G")]
    Ungroup,
    /// The canvas selects and places layers.
    #[command(label = "Select", icon = "mouse_pointer_2", kind = "tool", default = "V")]
    ToolSelect,
    /// The Pen: Bézier anchors into a pen layer (`pen.rs`).
    #[command(label = "Pen", icon = "pen_tool", kind = "tool", default = "P")]
    ToolPen,
    /// Draw: freehand strokes into a drawing layer.
    #[command(label = "Draw", icon = "pencil", kind = "tool", default = "N")]
    ToolDraw,
    /// The Pen stays the tool after a path is finished (the web app's Repeat), instead of going back to Select.
    #[command(label = "Keep the Pen After a Path", icon = "pin", kind = "toggle")]
    ToolRepeat,
    /// The Shape tool, dragging out rectangles.
    #[command(label = "Rectangle", icon = "square", kind = "tool", default = "U")]
    ToolRect,
    /// The Shape tool, dragging out ellipses.
    #[command(label = "Ellipse", icon = "circle", kind = "tool")]
    ToolEllipse,
    /// The Shape tool, dragging out straight lines (strokes in a drawing layer).
    #[command(label = "Line", icon = "slash", kind = "tool")]
    ToolLine,
    /// The knife: a straight cut across the selected pen layer.
    #[command(label = "Knife", icon = "scissors", kind = "tool", default = "K")]
    ToolKnife,
    /// Pen paths, rectangles and ellipses bite out of the selected pen, brush or shape layer instead of adding (E in
    /// the Pen and the Shape tool).
    #[command(label = "Subtract", icon = "minus", kind = "toggle", default = "E")]
    ToolSubtract,
    /// The Fill tool: a click inside a face bounded by the visible lines makes it a filled pen layer (`fill.rs`).
    #[command(label = "Fill", icon = "paint_bucket", kind = "tool", default = "G")]
    ToolFill,
    /// The Pen's draft closes and is stored, wherever the pointer is (Shift+Enter does the same while drawing).
    #[command(label = "Close Path", default = "C")]
    ToolClosePath,
    /// The Layers panel shown or hidden (`window.rs`); kept across launches.
    #[command(label = "Show Layers", kind = "toggle", default = "F7")]
    ShowLayers,
    /// Layers under the Inspector at the window's end, shorter, instead of beside the tool rail (`window.rs`).
    #[command(label = "Layers Under the Inspector", kind = "toggle")]
    LayersUnder,
    /// A step's parameters open in a palette beside the selection; off, in the Inspector's list (`inspector.rs`).
    #[command(label = "Step Parameters in a Palette", kind = "toggle")]
    StepPalette,
}

/// `ui.inspect`'s `canvas.tool.finder`: the open-from-Finder delegate (`finder.rs`).
fn finder_report() -> Value {
    #[cfg(target_os = "macos")]
    return finder::report();
    #[cfg(not(target_os = "macos"))]
    Value::Null
}

/// Everything the window's panels and bars read and edit.
struct Scene {
    name: String,
    plot: Plot,
    layers: Vec<ProjectLayer>,
    pens: Vec<(Color32, f64)>,
    /// Positions in `layers` of the selected layers; the last is the lead, which the inspector shows.
    selected: Vec<usize>,
    /// The project's layer groups.
    groups: Vec<server::Group>,
    /// The selected groups, and whether the lead is a group (the inspector then shows none).
    groups_selected: Vec<String>,
    group_lead: bool,
    /// The groups open in the Layers panel.
    groups_open: HashSet<String>,
    /// New Layer asked for the catalogue (the Module Library opened as New Layer, `browser.rs`).
    modlib_new_layer: bool,
    /// The name prompt of a rename or Save As while it is open.
    prompt: Option<prompt::NamePrompt>,
    /// The file dialog (unsaved changes, Open, the recovery offer) while it is open.
    file: Option<file::FileDialog>,
    /// The project has changes since its last save, as the engine says.
    dirty: bool,
    /// Set by the event stream when another client changed the project (live sync).
    external: std::sync::Arc<std::sync::atomic::AtomicBool>,
    /// The layers whose effect rows are open in the panel.
    fx_open: HashSet<String>,
    layers_settings: LayersSettings,
    modules: Modules,
    /// Pens, assets, fonts and hands the inspector's pickers offer.
    catalog: Catalog,
    /// The inspector's forms and what it keeps for the session.
    inspector: inspector::State,
    /// Counts the engine states the scene has taken in; the inspector rebuilds its forms on a new one.
    generation: u64,
    /// The inspector's edit not yet stored on the server.
    unsaved: Option<Pending>,
    /// The file dialogs (an asset upload), answered on a later frame with what they were for.
    dialogs: Dialogs<UploadTarget>,
    /// The uploads sent to the engine, in order, waiting for its answer.
    uploads: VecDeque<UploadTarget>,
    /// One layer's lines under the stack being dragged, shown in place of its resolved lines, and as the GPU draws
    /// them.
    preview: Option<(usize, Vec<Line>, std::sync::Arc<lines::Geometry>)>,
    /// Selecting and placing on the canvas: the gesture, what it shows, the selection box.
    edit: canvas::CanvasEdit,
    worker: backend::Backend,
    /// Document mode could not open a project (its name, why): the window reopens it in engine mode.
    fallback: Option<(String, String)>,
    status: String,
    /// The status message that is a warning (an error, something that cannot be drawn): drawn in the warning colour
    /// while it is the one shown, so any later message, set anywhere, reads plainly again.
    status_warning: Option<String>,
    view: CanvasView,
    momentary: Momentary,
    /// Whether the project is shown a quarter turn clockwise.
    portrait: bool,
    /// The project's plot options as the engine or the document last answered (the Plot workspace edits them).
    plot_options: Value,
    /// The saved projects the File menu offers.
    projects: Vec<String>,
    /// Document mode: the document's file facts as the host last published them (`Document::file_json`).
    doc_file: Value,
    /// Document mode: what replaces the document once the save in flight is done (the unkept-work question's Save).
    after_save: Option<file::Replace>,
    /// The close question was answered Don't Save: the window closes once the unkept work is discarded.
    quit_on_discard: bool,
    /// The close question is settled (saved, or discarded): the window closes on the next pass, unasked.
    quit_wanted: bool,
    /// Document mode: the package whose recovery offer was shown (offered once per open).
    offered: Option<String>,
    /// Document mode: recently opened and saved documents (Open Recent).
    recent: Vec<std::path::PathBuf>,
    /// Document mode: the Open panel of "Other location…".
    open_dialogs: Dialogs<()>,
    /// The canvas's tool, whether the Pen stays after a path (Repeat), and the pen tools' own state.
    tool: pen::Tool,
    repeat: bool,
    pen: pen::PenState,
    draw: pen::Freehand,
    shape: pen::ShapeTool,
    knife: pen::KnifeTool,
    /// Rectangles and ellipses subtract (the Shape tool's E).
    subtract: bool,
    /// The tool rail's remembered tools (one per slot here, so nothing to remember yet).
    rail_last: craft::ui::rails::LastUsed<pen::Tool>,
    /// Document mode: the Plot dialog while it is open, and Plot… asked for (opened on the next pass).
    plot_dialog: Option<plotting::PlotDialog>,
    /// The bench while one is open (it takes over the body).
    bench_ws: Option<Box<bench::Bench>>,
    /// The generator of the last bench opened this session (the switcher's Bench goes back to it), and the benches of
    /// new drawings left this session, by generator, with their tries (`bench.rs`, `Scene::park_bench`).
    bench_last: Option<String>,
    bench_parked: HashMap<String, Box<bench::Bench>>,
    plot_wanted: bool,
    /// The sheet Plot… plots while the Sheets workspace is open (handed to the dialog as it opens).
    plot_shows: Option<plotting::Shown>,
    /// Sheets, the tray and the exports (`sheets.rs`, `output.rs`).
    sheets: sheets::Sheets,
    /// A tab beside Layers to bring to the front on the next pass (File > Sheets…, File > Versions…, a Close).
    tab_wanted: Option<Panel>,
    /// The Sheets and Versions tabs are in front this pass.
    sheets_front: bool,
    versions_front: bool,
    /// The Inspector's group was folded because the Sheets tab came to the front.
    inspector_folded: bool,
    /// The Animation dialog's preview (`motion.rs`).
    motion: motion::Motion,
    /// The machine pen library (`CONFIG_DIR/pens.json`), its writes and the Pens dialog (`pens.rs`).
    library: pens::Library,
    /// Pens a stored change used that the library lacks, to store in it at the next pass (`pens_tick`).
    pens_to_store: Vec<Value>,
    /// The module library (`CONFIG_DIR/module-library/`) and its dialog (`library.rs`).
    modlib: library::LibraryUi,
    /// The line-asset gallery (`CONFIG_DIR/gallery/`) and its dialogs (`gallery.rs`).
    gallery: gallery::GalleryUi,
    /// File > Images… (`assets.rs`).
    assets_ui: assets::AssetsUi,
    /// The Fill tool (`fill.rs`), and File > Versions… while it is open (`versions.rs`).
    fill: fill::FillState,
    versions: Option<versions::VersionsDialog>,
    versions_wanted: bool,
    /// The Pen's mode and Draw's brush (`pen_modes.rs`).
    modes: pen_modes::Modes,
    /// The window's arrangement and its settings (`window.rs`).
    window: window::Window,
}

impl Scene {
    /// Takes what the worker finished: a preview replaces one layer's lines, a stored change
    /// replaces the project and its geometry.
    fn receive(&mut self) {
        for (target, answer) in self.dialogs.take_answers() {
            match answer {
                Answer::Paths(paths) => {
                    if let Some(path) = paths.into_iter().next() {
                        self.uploads.push_back(target);
                        self.worker.change(Change::Upload(path));
                    }
                }
                Answer::Unavailable(why) => self.status = why,
                _ => {}
            }
        }
        for outcome in self.worker.poll() {
            match outcome {
                Outcome::Preview { layer, lines, seconds } => {
                    let Some(at) = self.layers.iter().position(|known| known.id == layer) else { continue };
                    // A preview that arrives after its drag was stored is stale.
                    if !matches!(self.unsaved, Some(Pending::Effects(held, _)) if held == at) {
                        continue;
                    }
                    let (color, width) = self.pens[at];
                    let lines = lines.into_iter().filter(|points| points.len() > 1);
                    let lines: Vec<Line> = lines.map(|points| line(at, points.iter().map(|p| Point::new(p[0], p[1])).collect(), color, width)).collect();
                    let geometry = lines::Geometry::build(&lines);
                    self.preview = Some((at, lines, geometry));
                    self.status = format!("preview {:.0} ms", seconds * 1000.0);
                }
                Outcome::Project { project, plot, what, seconds, lists, select, projects } => {
                    self.edit.answered(what);
                    if let Some(projects) = projects {
                        self.projects = projects;
                    }
                    self.dirty = project.dirty;
                    if let Some((pens, assets)) = lists {
                        self.catalog.pens = pens;
                        self.catalog.assets = assets;
                    }
                    let selected: Vec<String> = self.selected.iter().filter_map(|at| self.layers.get(*at)).map(|layer| layer.id.clone()).collect();
                    (self.plot, self.pens) = plot;
                    self.plot_options = project.plot_options.clone().unwrap_or(Value::Null);
                    let portrait = project.view.as_deref() == Some("portrait");
                    if portrait != self.portrait {
                        self.portrait = portrait;
                        self.view = self.view.rotation(turn_of(portrait));
                    }
                    self.selected = selected.iter().filter_map(|id| project.layers.iter().position(|layer| layer.id == *id)).collect();
                    // Another project has none of the old layers, and a reload that lost the selection has no lead:
                    // start on the default layer.
                    // A sync keeps what is still there and selects nothing in place of what went, as the web app's does.
                    if matches!(what, "opened" | "new project") || (what == "reloaded" && self.selected.is_empty()) {
                        self.selected = default_selection(&project.layers, None);
                        self.fx_open = self.selected.iter().map(|at| project.layers[*at].id.clone()).collect();
                    }
                    // While a drag is going the layer keeps the inspector's copy of what it edits.
                    let held = self.unsaved.as_ref().and_then(|pending| self.layers.get(pending.at()).cloned());
                    self.layers = project.layers;
                    if let Some(held) = held
                        && let Some(at) = self.layers.iter().position(|layer| layer.id == held.id)
                    {
                        self.layers[at] = held;
                    }
                    self.name = project.name;
                    self.groups = project.groups;
                    let groups = &self.groups;
                    self.groups_selected.retain(|id| groups.iter().any(|group| group.id == *id));
                    self.groups_open.retain(|id| groups.iter().any(|group| group.id == *id));
                    self.group_lead &= !self.groups_selected.is_empty();
                    // An operation names what is selected after it; one that left nothing selectable starts on the
                    // default layer.
                    if let Some(ids) = select {
                        self.select_ids(&ids);
                        if self.selected.is_empty() && self.groups_selected.is_empty() {
                            self.selected = default_selection(&self.layers, None);
                        }
                    }
                    if what == "layer added"
                        && let Some(layer) = self.selected.last().and_then(|at| self.layers.get(*at))
                    {
                        self.inspector.open_source(&layer.id);
                    }
                    self.preview = None;
                    // The inspector shows the server's values again, unless a drag is still going.
                    self.generation += 1;
                    self.status = format!("{what} ({:.0} ms)", seconds * 1000.0);
                }
                Outcome::Uploaded { name, assets } => {
                    self.catalog.assets = assets;
                    self.generation += 1;
                    self.inspector.invalidate();
                    let Some(target) = self.uploads.pop_front() else { continue };
                    self.status = format!("uploaded {name}");
                    let Some(at) = self.layers.iter().position(|layer| layer.id == target.layer) else { continue };
                    if let Some(edit) = inspector::set_uploaded(&mut self.layers[at], &self.modules, &target, &name) {
                        self.take(at, edit);
                    }
                }
                Outcome::Drawing { plot, note } => {
                    // Only a drawing of the layers shown: one that arrives after they changed is stale.
                    if plot.1.len() == self.layers.len() {
                        (self.plot, self.pens) = plot;
                        self.preview = None;
                        if !note.is_empty() {
                            self.status = note;
                        }
                    }
                }
                Outcome::Status(note) => self.status = note,
                Outcome::Warning(note) => {
                    self.status_warning = Some(note.clone());
                    self.status = note;
                }
                Outcome::NewPens(pens) => self.pens_to_store.extend(pens),
                Outcome::Then(..) => {}
                Outcome::Fallback(name, why) => {
                    self.status = format!("{name}: {why}; opening it in engine mode");
                    self.fallback = Some((name, why));
                }
                Outcome::File(facts) => self.file_facts(facts),
                Outcome::FileDone(what, info) => self.file_done(what, &info),
                Outcome::Failed(error) => {
                    self.quit_on_discard = false;
                    if self.after_save.take().is_some() {
                        // The save before a replacement failed: nothing is replaced.
                        self.status = format!("{error}; the document was not replaced");
                        self.status_warning = Some(self.status.clone());
                        continue;
                    }
                    self.status_warning = Some(error.clone());
                    self.status = error;
                    // A placement shown here that the engine may not hold: read the project again.
                    if self.edit.refused() {
                        self.worker.change(Change::Reload);
                    }
                }
            }
        }
    }
}

impl Scene {
    /// What `ui.inspect` reports of the canvas: the view (`affine`, millimetres to screen points: x' = a x + c y + e,
    /// y' = b x + d y + f), the selection box's corners in millimetres while one shows, the layer under the pointer
    /// and whether a drag is being shown.
    fn canvas_state(&self) -> Value {
        let edit = &self.edit;
        let view = edit.shown.map(|view| {
            let rect = view.rect;
            json!({ "affine": view.affine().as_coeffs(), "rect": [rect.min.x, rect.min.y, rect.max.x, rect.max.y], "zoom": view.zoom })
        });
        let shown = !self.selection_ids().is_empty();
        let corners = shown.then(|| edit.frame_corners().map(|p| [p.x, p.y]));
        let hover = edit.hovered().and_then(|at| self.layers.get(at)).map(|layer| layer.id.clone());
        let vertices: usize = self.plot.layer_vertices.iter().sum();
        let lines = json!({ "gpu": lines::available(), "vertices": vertices, "gpu_bytes": self.plot.geometry.bytes });
        let shape = match self.tool {
            pen::Tool::Shape(kind) => kind.word(),
            _ => "",
        };
        let tool = json!({ "name": self.tool.word(), "shape": shape, "subtract": self.subtract, "repeat": self.repeat, "pen": self.pen.report(),
                           "draft": self.pen.draft_len(), "strokes": self.draw.stored, "shapes": self.shape.stored, "cuts": self.knife.cuts,
                           "fill": self.fill.report(), "versions": self.versions.as_ref().map(versions::VersionsDialog::report), "occlusion": self.occlusion_report(), "finder": finder_report(), "assets": self.assets_ui.report() });
        let mut tool = tool;
        tool["sketch"] = self.modes.sketch.report();
        tool["knife"] = self.knife.report();
        json!({ "view": view, "box": corners, "hover": hover, "moving": edit.moving(), "hit_us": edit.hit_micros, "lines": lines, "tool": tool })
    }

    /// Live sync: reads the project again after another client changed it, once nothing here is mid-gesture: no
    /// pointer held, no text being typed, no edit of this window waiting or in flight. The window's own edits carry
    /// its name to the engine and come back as no event, so they cause no second read.
    fn sync_when_idle(&mut self, ctx: &egui::Context) {
        use std::sync::atomic::Ordering;
        if !self.external.load(Ordering::SeqCst) {
            return;
        }
        let busy = self.worker.pending() > 0
            || self.unsaved.is_some()
            || self.edit.busy()
            || self.pen.busy()
            || ctx.input(|input| input.pointer.any_down())
            || WindowHost::of(ctx).typing();
        if busy {
            ctx.request_repaint_after(std::time::Duration::from_millis(100));
            return;
        }
        self.external.store(false, Ordering::SeqCst);
        self.worker.change(Change::Sync);
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
enum Panel {
    Canvas,
    Layers,
    Inspector,
    /// Tabs beside Layers (uiplot, Z5 and Z2): Sheets shows the sheet on the canvas while it is in front, so Plot
    /// plots what is shown; Versions lists the document's versions, and undo works while it is open.
    Sheets,
    Versions,
}

struct State {
    workspace: Workspace<Panel>,
    scene: Scene,
}

/// What the window shows: nothing yet while the engine starts, the reason it could not, or the project.
enum Phase {
    Starting(Receiver<Result<Start, String>>),
    Failed(String),
    Ready(Box<State>),
}

/// What the window starts on: the engine's project (engine mode), or a project folder imported
/// as a document (document mode).
enum Start {
    /// The engine's URL, what it sent, and a note for the status bar (why engine mode).
    Engine(String, Loaded, Option<String>, Option<String>),
    Document(local::Opened),
}

struct App {
    phase: Phase,
    /// The engine's port when engine mode starts one (`--port`, else the user port).
    port: u16,
    /// The engine's URL once it answers.
    base: Option<String>,
    select: Option<String>,
    env: RootEnv,
    #[cfg(target_os = "macos")]
    native_menu: Option<craft::menu::NativeMenu>,
    /// Where to save a picture of the window, and the frames shown since the project appeared.
    screenshot: Option<(String, u32)>,
    /// The frame the picture is taken on.
    settle: u32,
    /// A saved project to open as soon as the window is ready (`--open`).
    open: Option<String>,
    /// Frames left before the window asks itself to close.
    close_after: Option<u32>,
    /// A close was refused once because the recovery checkpoint failed; the next one goes through.
    close_warned: bool,
    /// The close question was answered: this close goes through unasked, and writes no recovery point.
    close_settled: bool,
    /// The close was asked for by a script (the control channel's `app.quit`, `--close-after`), not a person.
    close_scripted: bool,
    /// The control channel a script drives the window through (`--control-port`).
    control: Option<control::Control>,
    /// `--background`: the window stays below every other window, for a scripted check that should not take the
    /// screen; cleared once the window has been sent there.
    background: bool,
    /// eframe's CPU time of the last frame (the passes and the rendering, not the wait for the display), in ms.
    cpu_ms: Option<f64>,
    /// The last frames' times for `ui.inspect`: between frames, the frame's CPU time, the app's pass, in ms.
    frames: VecDeque<[f64; 3]>,
    /// A benchmark the control channel asked for (`app.bench`): the view moves by itself, each frame recorded.
    bench: Option<Bench>,
}

/// How many frames `ui.inspect` reports.
const FRAMES_KEPT: usize = 240;

/// A benchmark run: the canvas pans in a circle or zooms in and out by itself, a frame at a time, and each frame's
/// times are kept (`app.bench`, read back through `ui.inspect`'s `bench`).
struct Bench {
    motion: String,
    frames: u32,
    /// A view to start from: the zoom (the canvas's `view.zoom`) and the centre in millimetres; else the current view.
    at: (Option<f64>, Option<Point>),
    start: Option<CanvasView>,
    samples: Vec<[f64; 3]>,
}

impl Bench {
    /// The view of frame `at`: `pan` circles a fifth of the bed's width around the start, `zoom` goes to four times
    /// the start's zoom and back, `still` stays.
    fn view(&self, start: CanvasView, bed: craft_behavior::kurbo::Size, at: u32) -> CanvasView {
        let turn = std::f64::consts::TAU * f64::from(at) / 120.0;
        let mut view = start;
        match self.motion.as_str() {
            "pan" => {
                let r = bed.width.max(bed.height) * 0.2;
                view.center = Point::new(start.center.x + r * turn.cos() - r, start.center.y + r * turn.sin());
            }
            "zoom" => view.zoom = start.zoom * 4f64.powf(0.5 - 0.5 * turn.cos()),
            _ => {}
        }
        view
    }

    fn report(&self) -> Value {
        json!({ "motion": self.motion, "frames": self.frames, "done": self.samples.len() as u32 >= self.frames, "samples": self.samples })
    }
}

impl App {
    fn scene(&mut self) -> Option<&mut Scene> {
        match &mut self.phase {
            Phase::Ready(state) => Some(&mut state.scene),
            _ => None,
        }
    }

    /// Takes the engine's first answer and builds the project's window from it.
    fn begin(&mut self, ctx: &egui::Context) {
        let Phase::Starting(started) = &self.phase else { return };
        let Ok(result) = started.try_recv() else { return };
        self.phase = match result {
            Ok(Start::Engine(url, mut loaded, note, open)) => {
                self.base = Some(url.clone());
                if open.is_some() {
                    self.open = open;
                }
                let recoveries = std::mem::take(&mut loaded.recoveries);
                let wake = ctx.clone();
                let worker = backend::Backend::Engine(Worker::start(url.clone(), move || wake.request_repaint()));
                let status = match note {
                    Some(note) => note,
                    None if engine::owns() => format!("engine started on {url}"),
                    None => format!("attached to the engine on {url}"),
                };
                let mut state = state_of(worker, loaded, self.select.take(), ctx, status, Some(url));
                state.scene.offer_recoveries(recoveries);
                Phase::Ready(Box::new(state))
            }
            Ok(Start::Document(opened)) => {
                self.base = None;
                let local::Opened { document, name, drawing } = opened;
                let project: server::Project = match serde_json::from_value(document.state().to_python_json()) {
                    Ok(project) => project,
                    Err(error) => {
                        self.phase = Phase::Failed(format!("project: {error}"));
                        return;
                    }
                };
                let plot = local::plot_for(document.state(), &drawing, Some(&project));
                let catalog = local::catalog(document.state());
                let loaded = Loaded { project, recoveries: Vec::new(), projects: local::project_names(), modules: local::modules(), catalog, plot };
                let wake = ctx.clone();
                let worker = local::Worker::start(document, move || {
                    wake.request_repaint();
                    wake.send_viewport_cmd(egui::ViewportCommand::RequestPaintWhileHidden);
                });
                let status = if name.is_empty() { "document mode: a new document".to_owned() } else { format!("document mode: opening {name}…") };
                engine::set_document(Some(worker.remote()));
                let mut state = state_of(backend::Backend::Document(Box::new(worker)), loaded, self.select.take(), ctx, status, None);
                // Never-saved documents an earlier session left, offered once at start.
                state.scene.offer_untitled();
                Phase::Ready(Box::new(state))
            }
            Err(error) => Phase::Failed(error),
        };
    }
}

impl ShellApp for App {
    fn frame_input(&mut self) -> FrameInput {
        let off = || CommandState::new().enabled(false);
        // No clipboard yet; Undo and Redo stay on, and the engine says when there is nothing to step to.
        let mut commands = CommandInput::new().state(EditCommands::Cut, off()).state(EditCommands::Copy, off()).state(EditCommands::Paste, off());
        // The layer commands need a selection; Ungroup a selected group.
        let (any, group) = match &self.phase {
            Phase::Ready(state) => (!state.scene.selection_ids().is_empty(), !state.scene.groups_selected.is_empty()),
            _ => (false, false),
        };
        let on = |enabled: bool| CommandState::new().enabled(enabled);
        for command in [AppCmd::Duplicate, AppCmd::DeleteLayer, AppCmd::Rename, AppCmd::Group] {
            commands = commands.state(command, on(any));
        }
        commands = commands.state(AppCmd::Ungroup, on(group)).state(AppCmd::NewLayer, on(matches!(self.phase, Phase::Ready(_))));
        let document = matches!(&self.phase, Phase::Ready(state) if state.scene.is_document());
        let anim = match &self.phase {
            Phase::Ready(state) => timeline::commands(&state.scene),
            _ => [false; 3],
        };
        commands = commands.state(AppCmd::Animate, on(anim[0])).state(AppCmd::AddKeyframe, on(anim[1])).state(AppCmd::Unanimate, on(anim[2]));
        let tween = match &self.phase {
            Phase::Ready(state) => timeline::tween_commands(&state.scene),
            _ => [false; 2],
        };
        commands = commands.state(AppCmd::Interpolate, on(tween[0])).state(AppCmd::Explode, on(tween[1])).state(AppCmd::Animation, on(document));
        for command in [AppCmd::Sheets, AppCmd::ExportSvg, AppCmd::ExportPng, AppCmd::ExportTray, AppCmd::ExportWeb] {
            commands = commands.state(command, on(document));
        }
        for command in [AppCmd::ModuleLibrary, AppCmd::Gallery, AppCmd::SaveToGallery] {
            commands = commands.state(command, on(document));
        }
        commands = commands.state(AppCmd::Plot, on(document)).state(AppCmd::Pens, on(document)).state(AppCmd::Versions, on(document)).state(AppCmd::Assets, on(document));
        let (tool, repeat, subtract) = match &self.phase {
            Phase::Ready(state) => (state.scene.tool, state.scene.repeat, state.scene.subtract),
            _ => (pen::Tool::Select, false, false),
        };
        for (command, which) in TOOLS {
            commands = commands.state(command, CommandState::new().checked(tool == which));
        }
        commands = commands.state(AppCmd::ToolRepeat, CommandState::new().checked(repeat)).state(AppCmd::ToolSubtract, CommandState::new().checked(subtract));
        let settings = match &self.phase {
            Phase::Ready(state) => state.scene.window.settings.clone(),
            _ => window::Settings::default(),
        };
        commands = commands
            .state(AppCmd::ShowLayers, CommandState::new().checked(!settings.layers_hidden))
            .state(AppCmd::LayersUnder, CommandState::new().checked(settings.layers == window::LayersAt::Right))
            .state(AppCmd::StepPalette, CommandState::new().checked(settings.palette));
        FrameInput::new(self.env.clone()).commands(commands)
    }

    /// The app-scope commands fired since the last frame, from a key, a menu row or the native menu.
    /// The zoom commands never come here: the canvas applies them itself.
    fn output(&mut self, output: FrameOutput) {
        let Some(scene) = self.scene() else { return };
        let open = CommandRef::from(AppCmd::Open).id;
        for fired in output.fired {
            if fired.command.id == open {
                if let Some(path) = fired.command.params.get("path").and_then(Value::as_str) {
                    scene.replace(file::Replace::Path(path.into()));
                } else if let Some(name) = fired.command.params.get("name").and_then(Value::as_str) {
                    scene.replace(file::Replace::Load(name.to_owned()));
                }
                continue;
            }
            let selection = scene.selection_ids();
            match AppCmd::from_ref(&fired.command) {
                Some(AppCmd::Reload) => scene.worker.change(Change::Reload),
                Some(AppCmd::New) => scene.replace(file::Replace::New),
                Some(AppCmd::OpenDialog) => scene.ask_open(),
                Some(AppCmd::Save) => scene.save(),
                Some(AppCmd::SaveAs) => scene.ask_save_as(),
                Some(AppCmd::NewLayer) => scene.open_browser(),
                Some(AppCmd::Duplicate) => scene.duplicate_ids(&selection),
                Some(AppCmd::DeleteLayer) => scene.delete_ids(&selection),
                Some(AppCmd::Rename) => scene.ask_rename(selection.last()),
                Some(AppCmd::Animate) => scene.animate_lead(),
                Some(AppCmd::AddKeyframe) => scene.add_keyframe_lead(),
                Some(AppCmd::Unanimate) => scene.unanimate_lead(),
                Some(AppCmd::Interpolate) => scene.interpolate_selection(),
                Some(AppCmd::Explode) => scene.explode_lead(),
                Some(AppCmd::Animation) => scene.motion.want_open = true,
                Some(AppCmd::Group) => scene.group_ids(&selection),
                Some(AppCmd::Ungroup) => scene.ungroup_selection(),
                Some(AppCmd::RefreshDrawing) => scene.refresh_drawing(),
                Some(AppCmd::OpenOther) => scene.ask_open_other(),
                Some(AppCmd::Plot) => scene.plot_wanted = true,
                Some(AppCmd::Pens) => scene.library.wanted = true,
                Some(AppCmd::Assets) => scene.assets_ui.wanted = true,
                Some(AppCmd::Sheets) => scene.sheets.wanted = true,
                Some(AppCmd::ExportSvg) => scene.sheets.export_wanted = Some(output::Kind::DrawingSvg),
                Some(AppCmd::ExportPng) => scene.sheets.export_wanted = Some(output::Kind::DrawingPng),
                Some(AppCmd::ExportTray) => scene.sheets.export_wanted = Some(output::Kind::TrayZip { group: None }),
                Some(AppCmd::ExportWeb) => scene.sheets.export_wanted = Some(output::Kind::WebFolder),
                Some(AppCmd::ModuleLibrary) => scene.modlib.wanted = Some(axibridge_document::library::SOURCE),
                Some(AppCmd::Gallery) => scene.gallery.wanted = true,
                Some(AppCmd::SaveToGallery) => scene.gallery.save_wanted = true,
                Some(AppCmd::OpenBench) => {
                    let kind = fired.command.params.get("bench").and_then(Value::as_str).and_then(bench::Kind::of);
                    match fired.command.params.get("module").and_then(Value::as_str) {
                        Some(module) => scene.open_module_bench(module),
                        None => scene.open_bench(kind),
                    }
                }
                Some(AppCmd::Finishes) => scene.open_finishes(),
                Some(AppCmd::ToolSelect) => scene.set_tool(pen::Tool::Select),
                Some(AppCmd::ToolPen) => scene.set_tool(pen::Tool::Pen),
                Some(AppCmd::ToolDraw) => scene.set_tool(pen::Tool::Draw),
                Some(AppCmd::ToolRect) => scene.set_tool(pen::Tool::Shape(pen::ShapeKind::Rect)),
                Some(AppCmd::ToolEllipse) => scene.set_tool(pen::Tool::Shape(pen::ShapeKind::Ellipse)),
                Some(AppCmd::ToolLine) => scene.set_tool(pen::Tool::Shape(pen::ShapeKind::Line)),
                Some(AppCmd::ToolKnife) => scene.set_tool(pen::Tool::Knife),
                Some(AppCmd::ToolFill) => scene.set_tool(pen::Tool::Fill),
                Some(AppCmd::Versions) => scene.versions_wanted = true,
                Some(AppCmd::ToolClosePath) => {
                    let _ = scene.close_draft();
                }
                Some(AppCmd::ToolSubtract) => scene.flip_subtract(),
                Some(AppCmd::ShowLayers) => {
                    let hidden = !scene.window.settings.layers_hidden;
                    scene.window.set_layers_hidden(hidden);
                    scene.status = if hidden { "Layers hidden (View > Show Layers, F7)".to_owned() } else { "Layers shown".to_owned() };
                }
                Some(AppCmd::LayersUnder) => {
                    let under = scene.window.settings.layers != window::LayersAt::Right;
                    scene.window.set_layers_at(if under { window::LayersAt::Right } else { window::LayersAt::Left });
                    scene.status = if under { "Layers under the Inspector".to_owned() } else { "Layers beside the tools".to_owned() };
                }
                Some(AppCmd::StepPalette) => {
                    let on = !scene.window.settings.palette;
                    scene.window.set_palette(on);
                    scene.status = if on { "a step's parameters open in a palette beside the selection".to_owned() } else { "a step's parameters open in the Inspector's list".to_owned() };
                }
                Some(AppCmd::ToolRepeat) => {
                    scene.repeat = !scene.repeat;
                    scene.status = if scene.repeat { "the Pen stays after a path".to_owned() } else { "back to Select after a path".to_owned() };
                }
                _ => {}
            }
            match EditCommands::from_ref(&fired.command) {
                // A bench with a history of its own (Linedraw's guides) undoes, redoes and deletes there.
                Some(EditCommands::Undo) if scene.bench_ws.as_mut().is_some_and(|b| b.edit("undo")) => {}
                Some(EditCommands::Redo) if scene.bench_ws.as_mut().is_some_and(|b| b.edit("redo")) => {}
                Some(EditCommands::Delete) if scene.bench_ws.as_mut().is_some_and(|b| b.edit("delete")) => {}
                // While the Pen draws a path, Undo takes back its last anchor and Redo waits.
                Some(EditCommands::Undo) if scene.tool_undo() => {}
                Some(EditCommands::Redo) if scene.tool_redo_blocked() => {}
                Some(EditCommands::Undo) => scene.worker.change(Change::Undo),
                Some(EditCommands::Redo) => scene.worker.change(Change::Redo),
                // Delete and Backspace reach the app only when no text is being edited; under the pen tools they
                // are the anchors', never the layers'.
                Some(EditCommands::Delete) if scene.tool_delete() => {}
                Some(EditCommands::Delete) => scene.delete_ids(&selection),
                _ => {}
            }
        }
    }

    /// Decides a close request the way the web shell does: an owned engine mid-plot refuses, the
    /// engine checkpoints the project for recovery, and an owned engine is then stopped. The
    /// framework quits the app after a `Close`, without returning from `run`.
    fn close_requested(&mut self) -> CloseDecision {
        // Document mode: an engine this window started for a plot is not stopped mid-job.
        let plotting = self.base.is_none() && engine::owned_base().is_some_and(|base| engine::plot_running(&base));
        let refusal = match self.base.as_deref() {
            _ if plotting => Some("A plot is running. Stop it before closing.".to_owned()),
            Some(base) if engine::owns() && engine::plot_running(base) => Some("A plot is running. Stop it before closing.".to_owned()),
            Some(base) if !self.close_warned => {
                let failed = engine::checkpoint(base).err();
                self.close_warned = failed.is_some();
                failed.map(|error| format!("{error}. Close again to quit anyway."))
            }
            _ => None,
        };
        // Document mode: unsaved changes are asked about first (Save, Don't Save, Cancel); the answer closes the
        // window itself (`quit_wanted`). A scripted close (`app.quit`, `--close-after`) is never asked.
        let scripted = self.close_scripted || self.control.as_ref().is_some_and(|control| control.quit_asked);
        if refusal.is_none() && !self.close_settled && !scripted {
            if let Phase::Ready(state) = &mut self.phase {
                if state.scene.ask_before_close() {
                    return CloseDecision::Hold;
                }
            }
        }
        // Document mode: unkept work a scripted close leaves gets a recovery point before the window goes (offered at
        // the next open).
        let refusal = refusal.or_else(|| {
            let remote = match &self.phase {
                Phase::Ready(state) => state.scene.worker.remote(),
                _ => None,
            }?;
            if self.close_warned || self.close_settled {
                return None;
            }
            let failed = remote.checkpoint(std::time::Duration::from_secs(20)).err();
            self.close_warned = failed.is_some();
            failed.map(|error| format!("the recovery point was not written ({error}). Close again to quit anyway."))
        });
        let Some(reason) = refusal else {
            engine::stop();
            axibridge_document::door::stop();
            return CloseDecision::Close;
        };
        match self.scene() {
            Some(scene) => scene.status = reason,
            None => self.phase = Phase::Failed(reason),
        }
        CloseDecision::Hold
    }

    fn logic(&mut self, ctx: &egui::Context) {
        #[cfg(target_os = "macos")]
        if let Some(menu) = self.native_menu.as_mut() {
            menu.poll(ctx);
            for command in menu.take_clicks(ctx) {
                commands::fire(ctx, command, FireSource::Menu);
            }
        }
        self.begin(ctx);
        if std::mem::take(&mut self.background) {
            ctx.send_viewport_cmd(egui::ViewportCommand::WindowLevel(egui::WindowLevel::AlwaysOnBottom));
        }
        if let Some(control) = self.control.as_mut() {
            control.logic(ctx);
            if let Some((motion, frames, zoom, center)) = control.bench.take() {
                let at = (zoom, center.map(|[x, y]| Point::new(x, y)));
                self.bench = Some(Bench { motion, frames, at, start: None, samples: Vec::new() });
                ctx.request_repaint();
            }
            // A window in the back runs no pass of its own: while a script drives it, the engine's answers and the
            // edits waiting on them still reach the panels.
            let busy = matches!(&self.phase, Phase::Ready(state) if state.scene.worker.pending() > 0 || state.scene.unsaved.is_some());
            if busy && !WindowHost::of(ctx).visible() {
                ctx.send_viewport_cmd(egui::ViewportCommand::RequestPaintWhileHidden);
                ctx.request_repaint_after(std::time::Duration::from_millis(30));
            }
        }
    }

    fn ui(&mut self, ui: &mut Ui) {
        let started = std::time::Instant::now();
        if let Some(control) = self.control.as_mut() {
            control.pass_started(ui.ctx());
        }
        let ready = match &mut self.phase {
            Phase::Ready(state) => {
                if let Some(bench) = self.bench.as_mut().filter(|bench| (bench.samples.len() as u32) < bench.frames) {
                    let (zoom, center) = bench.at;
                    let start = *bench.start.get_or_insert_with(|| {
                        let mut view = state.scene.view;
                        view.zoom = zoom.unwrap_or(view.zoom);
                        view.center = center.unwrap_or(view.center);
                        view
                    });
                    state.scene.view = bench.view(start, state.scene.plot.bed, bench.samples.len() as u32);
                    ui.ctx().request_repaint();
                }
                state.scene.pens_tick(ui.ctx());
                state.scene.receive();
                state.scene.pen_flush(ui.ctx());
                state.scene.brush_tick();
                #[cfg(target_os = "macos")]
                if let Some(path) = finder::take().pop() {
                    state.scene.replace(file::Replace::Path(path));
                }
                if let Some(name) = self.open.take() {
                    state.scene.worker.change(Change::Open(name));
                }
                if let Some(control) = self.control.as_mut() {
                    control.doc = state.scene.worker.remote();
                }
                for (_, answer) in state.scene.open_dialogs.take_answers() {
                    match answer {
                        Answer::Paths(paths) => {
                            if let Some(path) = paths.into_iter().next() {
                                state.scene.replace(file::Replace::Path(path));
                            }
                        }
                        Answer::Unavailable(why) => state.scene.status = why,
                        _ => {}
                    }
                }
                if let Some((name, why)) = state.scene.fallback.take() {
                    engine::set_document(None);
                    // A project the document cannot hold: the engine opens it, as before this build.
                    self.phase = Phase::Starting(start_engine(self.port, Some(format!("engine mode: {name} {why}")), ui.ctx().clone()));
                    self.open = Some(name);
                    ui.ctx().request_repaint();
                    return;
                }
                AppShell::new(WindowKey::main())
                    .title_bar_if(true, |ui, _, state: &mut State| title_bar(ui, state))
                    // Always there, whatever the tool, so the canvas never jumps (`tool_options.rs`).
                    .options_bar(true, |ui, _, state: &mut State| tool_options::bar(ui, &mut state.scene))
                    // The tool rail at the window's start, under the options bar (W1 B: Layers stands beside it).
                    .start(craft::ui::shell::Slot::new("tools"), |ui, _, state: &mut State| window::rail(ui, &mut state.scene))
                    .status(true, |ui, _, state: &mut State| status_bar(ui, state))
                    .body_label("AxiBridge")
                    .body(body)
                    .show(ui, state.as_mut());
                prompt::show(ui, &mut state.scene);
                file::show(ui, &mut state.scene);
                sheets::tick(ui, &mut state.scene);
                plotting::show(ui, &mut state.scene);
                motion::show(ui, &mut state.scene);
                pens::show(ui, &mut state.scene);
                library::show(ui, &mut state.scene);
                gallery::show(ui, &mut state.scene);
                gallery::show_save(ui, &mut state.scene);
                assets::show(ui, &mut state.scene);
                versions::show(ui, &mut state.scene);
                if std::mem::take(&mut state.scene.quit_wanted) {
                    self.close_settled = true;
                    WindowHost::of(ui.ctx()).act(egui::ViewportId::ROOT, WindowAction::Close);
                }
                state.scene.sync_when_idle(ui.ctx());
                state.scene.store_when_released(ui.ctx());
                // An Open panel needs no parent window; it shows free-standing on macOS.
                state.scene.dialogs.show_pending(None::<&eframe::Frame>);
                state.scene.open_dialogs.show_pending(None::<&eframe::Frame>);
                true
            }
            Phase::Starting(_) => waiting(ui, "Starting the engine…"),
            Phase::Failed(error) => waiting(ui, error),
        };
        #[cfg(target_os = "macos")]
        {
            let rows = match &self.phase {
                Phase::Ready(state) => state.scene.recent_rows(),
                _ => Vec::new(),
            };
            let layout = native_layout(ui.ctx(), &rows);
            if let Some(menu) = self.native_menu.as_mut() {
                let _ = menu.sync(layout);
            }
        }
        if let Some(frames) = self.close_after.as_mut().filter(|_| ready) {
            *frames = frames.saturating_sub(1);
            if *frames == 0 {
                self.close_after = None;
                self.close_scripted = true;
                WindowHost::of(ui.ctx()).act(egui::ViewportId::ROOT, WindowAction::Close);
            }
            ui.ctx().request_repaint();
        }
        if let Some((path, frames)) = self.screenshot.as_mut().filter(|_| ready) {
            *frames += 1;
            if *frames == self.settle {
                let path = path.clone();
                let callback = egui::ScreenshotCallback::new(move |image: std::sync::Arc<egui::ColorImage>| {
                    let [width, height] = image.size;
                    let saved = image::save_buffer(path.as_str(), image.as_raw(), width as u32, height as u32, image::ColorType::Rgba8);
                    println!("screenshot {path}: {width} x {height} {saved:?}");
                    engine::stop();
                    std::process::exit(0);
                });
                ui.ctx().send_viewport_cmd(egui::ViewportCommand::Screenshot(callback));
            }
            ui.ctx().request_repaint();
        }
        let pass_ms = started.elapsed().as_secs_f64() * 1000.0;
        let frame = [f64::from(ui.ctx().input(|input| input.unstable_dt)) * 1000.0, self.cpu_ms.unwrap_or(0.0), pass_ms];
        if self.frames.len() == FRAMES_KEPT {
            self.frames.pop_front();
        }
        self.frames.push_back(frame);
        if let Some(bench) = self.bench.as_mut().filter(|bench| bench.start.is_some() && (bench.samples.len() as u32) < bench.frames) {
            bench.samples.push(frame);
        }
        // Last, once everything this pass draws has run: its injected input counts as consumed.
        if let Some(control) = self.control.as_mut() {
            if let Phase::Ready(state) = &self.phase {
                let scene = &state.scene;
                control.note(control::AppState {
                    selected: scene.selection_ids(),
                    project: scene.name.clone(),
                    status: scene.status.clone(),
                    status_bar: {
                        let timeline = timeline::readout(ui.ctx(), scene).map(|r| json!({ "text": r.text, "tip": r.tip, "warn": r.warn }));
                        json!({ "warning": scene.status_warning.as_deref() == Some(scene.status.as_str()), "timeline": timeline })
                    },
                    pending: scene.worker.pending(),
                    dirty: scene.dirty,
                    canvas: scene.canvas_state(),
                    pass_ms,
                    frame_ms: frame[0],
                    frames: self.frames.iter().copied().collect(),
                    bench: self.bench.as_ref().map(Bench::report),
                    plot: scene.plot_dialog.as_ref().map(plotting::PlotDialog::report),
                    workbench: scene.bench_ws.as_ref().map(|b| b.report()),
                    sheets: scene.sheets.report(scene.sheets_front),
                    pens: scene.library.report(),
                    library: json!({ "modules": scene.modlib.report(), "gallery": scene.gallery.report() }),
                    layout: {
                        let mut layout = scene.window.report(window::place(scene));
                        let lead = scene.selected.last().and_then(|at| scene.layers.get(*at)).map(|layer| layer.id.as_str());
                        layout["open_row"] = json!(lead.and_then(|id| scene.inspector.open_word(id)));
                        layout["bench_last"] = json!(scene.bench_last);
                        let mut parked: Vec<&String> = scene.bench_parked.keys().collect();
                        parked.sort();
                        layout["benches_parked"] = json!(parked);
                        layout
                    },
                });
            }
            control.pass_ended(ui.ctx());
        }
    }
}

/// The window before there is a project to show: one line in the middle. Returns false, "not ready".
fn waiting(ui: &mut Ui, text: &str) -> bool {
    ui.painter().rect_filled(ui.max_rect(), 0.0, ui.visuals().panel_fill);
    ui.centered_and_justified(|ui| ui.label(text));
    false
}

fn turn_of(portrait: bool) -> f64 {
    // A portrait project is the same machine-frame geometry shown a quarter turn clockwise.
    if portrait { 90.0 } else { 0.0 }
}

/// The window's own title bar: on macOS the traffic lights sit over its start and the menus are in
/// the system menu bar, so it carries only the project's name (in document mode the document's, and whether it is
/// open read-only).
fn title_bar(ui: &mut Ui, state: &mut State) {
    let scene = &state.scene;
    let mut name = scene.doc_file.get("title").and_then(Value::as_str).filter(|t| !t.is_empty()).map(str::to_owned).unwrap_or_else(|| scene.name.clone());
    if name.is_empty() {
        name = "Untitled".to_owned();
    }
    if scene.doc_file.get("read_only").and_then(Value::as_bool) == Some(true) {
        name.push_str(" (read-only)");
    }
    // Unsaved: the engine says the project changed since its last save, or an edit here has not reached it yet.
    // Where the window is (W8): a takeover names itself after the document's name.
    let place = window::place(scene);
    match (&scene.bench_ws, place) {
        (Some(bench), Place::Bench | Place::Plot) => name.push_str(&format!(" · {} bench", bench.title())),
        (None, Place::Sheets) => name.push_str(" · Sheets"),
        (None, Place::Plot) => name.push_str(" · Plot"),
        _ => {}
    }
    let title = if scene.dirty || scene.unsaved.is_some() { Title::unsaved(name) } else { Title::new(name) };
    let document = scene.is_document();
    let mut picked = None;
    let _ = TitleBar::new().show_titled(ui, title, |ui, _| picked = window::switcher(ui, place, document), |_, _| {});
    if let Some(to) = picked {
        window::go(&mut state.scene, to);
    }
}

/// The status bar: what the app last did, from the left edge and cut at the right (whole in a tooltip; a warning in
/// the warning colour); at the right end, outside the scroll, the timeline's readout in a place of fixed width, the
/// zoom field and the bed's size.
fn status_bar(ui: &mut Ui, state: &mut State) {
    let scene = &mut state.scene;
    let bed = scene.plot.bed;
    let readout = timeline::readout(ui.ctx(), scene);
    let working = if scene.worker.pending() > 0 { "working… " } else { "" };
    let message = format!("{working}{}", scene.status);
    let warn = scene.status_warning.as_deref() == Some(scene.status.as_str());
    let bench = scene.bench_ws.is_some();
    let view = &mut scene.view;
    let _ = Bar::new("Status", BarKind::Status)
        .trailing(|ui, _| {
            if let Some(r) = &readout {
                let look = if r.warn { status::Look::Warning } else { status::Look::Normal };
                status::line(ui, &r.text, TIMELINE_READOUT, look, Some(&r.tip));
                Divider::vertical().show(ui);
            }
            if bench {
                // A bench always fits its paper to its stage: there is no zoom to read or set (the canvas's field would
                // show the hidden canvas's zoom, in device pixels per millimetre).
                Text::new("Fit").show(ui);
            } else {
                // 100 % is the real size on this screen, Fit the fitted bed (`real_size.rs`; Craft's readout read
                // device pixels per millimetre, and its info items had nothing to show here).
                real_size::zoom_field(ui, view, bed);
            }
            Divider::vertical().show(ui);
            Text::new(format!("{:.0} × {:.0} mm", bed.width, bed.height)).show(ui);
        })
        .show(ui, |ui, _| {
            // The body scrolls sideways in Craft's bar: the message takes the room it shows, never more.
            let room = (ui.clip_rect().right() - ui.cursor().min.x - 4.0).min(ui.available_width()).max(40.0);
            let look = if warn { status::Look::Warning } else { status::Look::Normal };
            status::line(ui, &message, room, look, None);
        });
}

/// The width of the status bar's timeline segment: "drawing frame 240/240… 99.9 s" fits.
const TIMELINE_READOUT: f32 = 230.0;

/// The menus of the system menu bar, built from the same commands the keys fire.
#[cfg(target_os = "macos")]
fn native_layout(ctx: &egui::Context, recent: &[(String, Value)]) -> craft::menu::Layout {
    use craft::menu::{Item, LayoutOptions, Menu, MenuBar, MenuRole, Node, mac_layout};
    let item = |command: CommandRef| {
        let resolved = commands::resolve(ctx, command.clone());
        let mut item = Item::new(command.clone(), resolved.label.to_string()).enabled(resolved.enabled);
        if let Some(chord) = commands::chord(ctx, &command) {
            item = item.shortcut(chord);
        }
        Node::from(item)
    };
    let edit = [EditCommands::Undo, EditCommands::Redo].map(|command| item(command.into()));
    let layer = [AppCmd::NewLayer, AppCmd::Duplicate, AppCmd::DeleteLayer, AppCmd::Rename, AppCmd::OpenBench, AppCmd::Finishes].map(|command| item(command.into()));
    let library = [AppCmd::ModuleLibrary, AppCmd::Gallery, AppCmd::SaveToGallery].map(|command| item(command.into()));
    let group = [AppCmd::Group, AppCmd::Ungroup].map(|command| item(command.into()));
    let animate = [AppCmd::Animate, AppCmd::AddKeyframe, AppCmd::Unanimate, AppCmd::Interpolate, AppCmd::Explode, AppCmd::Animation].map(|command| item(command.into()));
    let tools = [AppCmd::ToolSelect, AppCmd::ToolPen, AppCmd::ToolDraw, AppCmd::ToolRect, AppCmd::ToolEllipse, AppCmd::ToolLine, AppCmd::ToolKnife, AppCmd::ToolFill, AppCmd::ToolClosePath]
        .map(|command| item(command.into()));
    let clip = [EditCommands::Cut, EditCommands::Copy, EditCommands::Paste].map(|command| item(command.into()));
    let zoom = [ViewCommands::ZoomIn, ViewCommands::ZoomOut, ViewCommands::FitOnScreen, ViewCommands::PrintSize].map(|command| item(command.into()));
    let turn = [ViewCommands::RotateClockwise, ViewCommands::RotateCounterclockwise, ViewCommands::ResetRotation].map(|command| item(command.into()));
    // One row per recent document (document mode) or saved project (engine mode), each the Open command with it.
    let open = CommandRef::from(AppCmd::Open).id;
    let saved = recent.iter().map(|(label, params)| Node::from(Item::new(CommandRef::with_params(open.clone(), params.clone()), label.clone()))).collect();
    let bar = MenuBar::new(vec![
        Menu::new(
            "File",
            vec![
                item(AppCmd::New.into()),
                item(AppCmd::OpenDialog.into()),
                item(AppCmd::OpenOther.into()),
                Node::submenu("Open Recent", saved),
                Node::Separator,
                item(AppCmd::Save.into()),
                item(AppCmd::SaveAs.into()),
                Node::Separator,
                item(AppCmd::Plot.into()),
                item(AppCmd::Pens.into()),
                item(AppCmd::Assets.into()),
                item(AppCmd::Versions.into()),
                item(AppCmd::Sheets.into()),
                Node::submenu(
                    "Export",
                    vec![item(AppCmd::ExportSvg.into()), item(AppCmd::ExportPng.into()), item(AppCmd::ExportTray.into()), Node::Separator, item(AppCmd::ExportWeb.into())],
                ),
                Node::Separator,
                item(AppCmd::Reload.into()),
            ],
        )
        .role(MenuRole::File),
        Menu::new("Edit", edit.into_iter().chain([Node::Separator]).chain(clip).chain([item(EditCommands::Delete.into())]).collect()).role(MenuRole::Edit),
        Menu::new("Layer", layer.into_iter().chain([Node::Separator]).chain(group).chain([Node::Separator]).chain(animate).chain([Node::Separator]).chain(library).collect()),
        Menu::new("Tools", tools.into_iter().chain([Node::Separator, item(AppCmd::ToolRepeat.into()), item(AppCmd::ToolSubtract.into())]).collect()),
        Menu::new(
            "View",
            zoom.into_iter()
                .chain([Node::Separator])
                .chain(turn)
                .chain([Node::Separator, item(AppCmd::ShowLayers.into()), item(AppCmd::LayersUnder.into()), item(AppCmd::StepPalette.into())])
                .chain([Node::Separator, item(AppCmd::RefreshDrawing.into())])
                .collect(),
        )
        .role(MenuRole::View),
        Menu::new("Window", Vec::new()).role(MenuRole::Window),
    ]);
    let keys = |chord: &craft::menu::Chord| commands::holder(ctx, chord);
    mac_layout(&bar, &LayoutOptions::new("AxiBridge").keys(&keys))
}

/// The rail, Layers, the canvas and the Inspector; a bench or Sheets in the canvas's and the Inspector's place
/// (`window.rs`).
fn body(ui: &mut Ui, _: &mut BodyCx<'_>, state: &mut State) {
    window::body(ui, state);
}

impl DockPanels<Panel> for Scene {
    fn spec(&self, panel: &Panel) -> PanelSpec {
        let name = match panel {
            Panel::Canvas => "Canvas",
            Panel::Layers => "Layers",
            Panel::Inspector => "Inspector",
            Panel::Sheets => "Sheets",
            Panel::Versions => "Versions",
        };
        let spec = PanelSpec::new(name).limits(SizeLimits::default());
        match panel {
            Panel::Canvas => spec.canvas(),
            Panel::Inspector => spec.heights(window::inspector_heights()),
            Panel::Layers | Panel::Sheets | Panel::Versions => spec,
        }
    }

    fn permissions(&self, panel: &Panel) -> Permissions {
        if *panel == Panel::Canvas { Permissions::PROTECTED } else { Permissions::ALL }
    }

    fn body(&mut self, panel: &Panel, ui: &mut Ui, _: &mut BodyCx<'_>) {
        match panel {
            Panel::Layers => {
                window::note_layers(self, ui.max_rect());
                layers::show(ui, self);
            }
            Panel::Inspector => {
                self.window.rects.inspector = Some(ui.max_rect());
                show_inspector(ui, self);
            }
            Panel::Sheets => sheets::column(ui, self),
            Panel::Versions => versions::panel(ui, self),
            Panel::Canvas => {}
        }
    }

    fn group_view(&mut self, panels: &[Panel], _: usize, ui: &mut Ui, at: GroupAt, _: &mut BodyCx<'_>) -> Option<f32> {
        let GroupAt::Show(rect) = at else { return None };
        if !panels.contains(&Panel::Canvas) {
            return None;
        }
        // A takeover in the canvas's place (the dock has hidden the Inspector for it).
        if window::takeover_in(ui, self, rect) {
            return Some(rect.height());
        }
        // While the Sheets tab is in front the canvas shows the sheet (Z5): what Plot plots is what is shown.
        if self.sheets_front && self.sheets.ws.is_some() {
            self.window.rects.canvas = Some(rect);
            ui.scope_builder(egui::UiBuilder::new().max_rect(rect), |ui| sheets::stage(ui, self));
            return Some(rect.height());
        }
        // The tool rail stands at the window's start (`window.rs`), Layers between it and the canvas.
        let mut rest = rect;
        // The timeline bar under the canvas, only while something animates (`timeline.rs`).
        if timeline::wanted(self) {
            let bar = egui::Rect::from_min_max(egui::pos2(rest.min.x, rest.max.y - timeline::height(self)), rest.max);
            rest.max.y = bar.min.y;
            ui.scope_builder(egui::UiBuilder::new().max_rect(bar), |ui| timeline::show(ui, self));
        }
        self.window.rects.canvas = Some(rest);
        ui.scope_builder(egui::UiBuilder::new().max_rect(rest), |ui| {
            CanvasPanel::new().show(ui, |ui, _| canvas::show(ui, self));
        });
        Some(rect.height())
    }
}

/// Each tool command and the tool it selects.
const TOOLS: [(AppCmd, pen::Tool); 8] = [
    (AppCmd::ToolSelect, pen::Tool::Select),
    (AppCmd::ToolPen, pen::Tool::Pen),
    (AppCmd::ToolDraw, pen::Tool::Draw),
    (AppCmd::ToolRect, pen::Tool::Shape(pen::ShapeKind::Rect)),
    (AppCmd::ToolEllipse, pen::Tool::Shape(pen::ShapeKind::Ellipse)),
    (AppCmd::ToolLine, pen::Tool::Shape(pen::ShapeKind::Line)),
    (AppCmd::ToolKnife, pen::Tool::Knife),
    (AppCmd::ToolFill, pen::Tool::Fill),
];

/// The canvas's tools: Select, Pen, Draw, the shapes, the knife and Fill. A click runs the tool's command, which
/// `ShellApp::output` turns into `Scene::set_tool`, as the keys do. Repeat and Subtract are not tools: they are words in
/// the options bar of the tools they change (Q8, Q9 B; `tool_options.rs`), and stay in the Tools menu.
fn tool_rail(ui: &mut Ui, scene: &mut Scene) {
    use craft::ui::rails::{RailTool, ToolRail, ToolSlot};
    use pen::{ShapeKind, Tool};
    let slots = [
        ToolSlot::new(0, vec![RailTool::new(Tool::Select, AppCmd::ToolSelect)]),
        ToolSlot::new(1, vec![RailTool::new(Tool::Pen, AppCmd::ToolPen)]),
        ToolSlot::new(2, vec![RailTool::new(Tool::Draw, AppCmd::ToolDraw)]),
        // One slot for the three shapes: its flyout lists them, the button shows the last one used.
        ToolSlot::new(
            3,
            vec![
                RailTool::new(Tool::Shape(ShapeKind::Rect), AppCmd::ToolRect),
                RailTool::new(Tool::Shape(ShapeKind::Ellipse), AppCmd::ToolEllipse),
                RailTool::new(Tool::Shape(ShapeKind::Line), AppCmd::ToolLine),
            ],
        ),
        ToolSlot::ending_group(4, vec![RailTool::new(Tool::Knife, AppCmd::ToolKnife)]),
        ToolSlot::ending_group(5, vec![RailTool::new(Tool::Fill, AppCmd::ToolFill)]),
    ];
    let out = ToolRail::new("Tools", &slots, &scene.tool, &scene.rail_last).show_column(ui, |_, _| {});
    if let Some(last) = out.last_used {
        scene.rail_last = last;
    }
}

/// The inspector over the lead selected layer; what it changed goes to `Scene::take`.
fn show_inspector(ui: &mut Ui, scene: &mut Scene) {
    let lead = scene.selected.last().copied().filter(|at| *at < scene.layers.len() && !scene.group_lead);
    // The stars of Add effect's quick list as the file says now (the web app or an agent may have changed them).
    scene.modlib.watch();
    let input = inspector::Input {
        modules: &scene.modules,
        catalog: &scene.catalog,
        portrait: scene.portrait,
        generation: scene.generation,
        may_rebuild: scene.unsaved.is_none() && scene.worker.pending() == 0,
        empty: if scene.group_lead {
            "A group: select one of its layers to edit it"
        } else if scene.layers.is_empty() {
            // A new user looks here first: say where layers come from.
            "No layers yet: New layer, under Layers, adds one"
        } else {
            "Select a layer"
        },
        document: matches!(scene.worker, backend::Backend::Document(_)),
        drawn_filled: lead.filter(|&at| {
            let layer = &scene.layers[at];
            layer.visible && !layer.region && scene.plot.layer_vertices.get(at).copied().unwrap_or(0) > 0
        })
        .and_then(|at| scene.plot.layer_filled.get(at).copied()),
        starred: quick::starred(&scene.modlib.lib, "effect"),
        palette: scene.window.settings.palette.then(|| window::palette_at(scene)).flatten(),
    };
    let layer = lead.map(|at| &mut scene.layers[at]);
    let edits = inspector::show(ui, &mut scene.inspector, layer, &input);
    scene.window.rects.palette = scene.inspector.palette;
    if let Some(at) = lead {
        for edit in edits {
            scene.take(at, edit);
        }
    }
}


/// The layer a project starts on: the one `named`, else the topmost visible layer with effects,
/// else the topmost.
fn default_selection(layers: &[ProjectLayer], named: Option<String>) -> Vec<usize> {
    let named = named.and_then(|id| layers.iter().position(|layer| layer.id == id));
    let with_effects = layers.iter().rposition(|layer| layer.visible && !layer.effects.is_empty());
    named.or(with_effects).or(layers.len().checked_sub(1)).into_iter().collect()
}

/// The project's window, from the engine's first answer.
fn state_of(worker: backend::Backend, loaded: Loaded, select: Option<String>, ctx: &egui::Context, status: String, follow: Option<String>) -> State {
    let project = loaded.project;
    let (plot, pens) = loaded.plot;
    let options = NavigationOptions::default();
    let center = Point::new(plot.bed.width / 2.0, plot.bed.height / 2.0);
    let portrait = project.view.as_deref() == Some("portrait");
    let selected = default_selection(&project.layers, select);
    let fx_open: HashSet<String> = selected.iter().map(|at| project.layers[*at].id.clone()).collect();
    // No thumbnails: the layers are line work the panel has no pictures of.
    let mut layers_settings = LayersSettings::default();
    layers_settings.options.thumbnail_size = ThumbSize::None;
    layers_settings.show_filters = false;
    // Live sync: the engine's event stream says when another client changed the project.
    let external = std::sync::Arc::new(std::sync::atomic::AtomicBool::new(false));
    if let Some(url) = follow {
        let woken = ctx.clone();
        server::follow(url, external.clone(), move || {
            woken.request_repaint();
            woken.send_viewport_cmd(egui::ViewportCommand::RequestPaintWhileHidden);
        });
    }
    let window = window::Window::load(Some(local::config_dir()));
    State {
        workspace: window::workspace(window.settings.layers),
        scene: Scene {
            name: project.name,
            plot,
            layers: project.layers,
            pens,
            selected,
            groups: project.groups,
            groups_selected: Vec::new(),
            group_lead: false,
            groups_open: HashSet::new(),
            modlib_new_layer: false,
            prompt: None,
            file: None,
            dirty: project.dirty,
            external,
            fx_open,
            layers_settings,
            modules: loaded.modules,
            catalog: loaded.catalog,
            inspector: inspector::State::new(seed_now()),
            generation: 0,
            unsaved: None,
            dialogs: dialogs(ctx),
            uploads: VecDeque::new(),
            preview: None,
            edit: canvas::CanvasEdit::default(),
            worker,
            fallback: None,
            status,
            status_warning: None,
            view: CanvasView::new(egui::Rect::NOTHING, center, 1.0).rotation(turn_of(portrait)),
            momentary: Momentary::new(options),
            portrait,
            plot_options: project.plot_options.clone().unwrap_or(Value::Null),
            projects: loaded.projects,
            doc_file: Value::Null,
            after_save: None,
            quit_on_discard: false,
            quit_wanted: false,
            offered: None,
            recent: local::recent(),
            open_dialogs: file::open_dialogs(ctx),
            tool: pen::Tool::Select,
            repeat: false,
            pen: pen::PenState::default(),
            draw: pen::Freehand::default(),
            shape: pen::ShapeTool::default(),
            knife: pen::KnifeTool::default(),
            fill: Default::default(),
            versions: None,
            versions_wanted: false,
            modes: Default::default(),
            subtract: false,
            rail_last: craft::ui::rails::LastUsed::default(),
            plot_dialog: None,
            bench_ws: None,
            bench_last: None,
            bench_parked: HashMap::new(),
            plot_wanted: false,
            plot_shows: None,
            sheets: sheets::Sheets::default(),
            tab_wanted: None,
            sheets_front: false,
            versions_front: false,
            inspector_folded: false,
            motion: motion::Motion::default(),
            library: pens::Library::new(local::config_dir().join("pens.json")),
            pens_to_store: Vec::new(),
            modlib: library::LibraryUi::new(&local::config_dir()),
            gallery: gallery::GalleryUi::new(&local::config_dir()),
            assets_ui: Default::default(),
            window,
        },
    }
}

/// `AXIBRIDGE_TRACE_POINTER=1` (the scripted check sets it): every pointer, wheel and focus event the OS gives the
/// window goes to stderr. This hook runs before the framework appends injected input, so what it sees is the OS's
/// alone: a real cursor over the uncovered part of a window the check drives in the back lands among its steps.
fn trace_os_pointer(raw: &egui::RawInput) {
    use egui::Event;
    static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    if !*ON.get_or_init(|| std::env::var("AXIBRIDGE_TRACE_POINTER").is_ok_and(|value| value == "1")) {
        return;
    }
    for event in &raw.events {
        let what = match event {
            Event::PointerMoved(at) => format!("moved {:.0},{:.0}", at.x, at.y),
            Event::PointerGone => "gone".to_owned(),
            Event::PointerButton { pos, pressed, .. } => format!("button {} {:.0},{:.0}", if *pressed { "down" } else { "up" }, pos.x, pos.y),
            Event::MouseWheel { delta, .. } => format!("wheel {:.0},{:.0}", delta.x, delta.y),
            Event::WindowFocused(on) => format!("focused {on}"),
            _ => continue,
        };
        eprintln!("axibridge-native: os pointer t={:.3} {what}", raw.time.unwrap_or_default());
    }
}

/// eframe's app over the window: the framework's own driver (`craft::ui::shell::app::run`), repeated here through its
/// public hooks (`craft::ui::shell::embed`) because only eframe's creation context holds the GPU state the canvas's
/// line renderer is built on (`lines.rs`), and only eframe's frame says how long a frame took.
struct Driver {
    app: App,
}

impl eframe::App for Driver {
    fn raw_input_hook(&mut self, ctx: &egui::Context, raw: &mut egui::RawInput) {
        trace_os_pointer(raw);
        embed::before_input(ctx, |output| {
            self.app.output(output);
            self.app.frame_input()
        });
    }

    fn logic(&mut self, ctx: &egui::Context, _: &mut eframe::Frame) {
        self.app.logic(ctx);
        embed::logic(ctx, || self.app.close_requested());
    }

    fn ui(&mut self, ui: &mut Ui, frame: &mut eframe::Frame) {
        self.app.cpu_ms = frame.info().cpu_usage.map(|seconds| f64::from(seconds) * 1000.0);
        embed::before_ui(ui.ctx(), frame);
        glyphs::install(ui.ctx());
        self.app.ui(ui);
    }
}

/// Opens the root window and runs `make`'s app until it closes, as `craft::ui::shell::app::run` does: the runtime is
/// installed on eframe's context first. The line renderer is installed on the window's GPU state.
/// `AXIBRIDGE_NO_VSYNC=1` presents without waiting for the display, for measuring frame times.
fn run_app(spec: AppSpec, make: impl FnOnce(&egui::Context) -> App + 'static) -> eframe::Result {
    use craft::ui::fonts::{I18nScripts, UiFonts};
    let mut options = native_options(&spec);
    if std::env::var("AXIBRIDGE_NO_VSYNC").is_ok_and(|value| value == "1") {
        options.wgpu_options.surface.present_mode = eframe::wgpu::PresentMode::AutoNoVsync;
    }
    let msaa = u32::from(options.multisampling);
    let depth = eframe::egui_wgpu::depth_format_from_bits(options.depth_buffer, options.stencil_buffer);
    let title = spec.app_id.clone();
    eframe::run_native(
        &title,
        options,
        Box::new(move |cc| {
            if let Some(state) = cc.wgpu_render_state.as_ref() {
                lines::install(state, msaa, depth);
            }
            let ctx = cc.egui_ctx.clone();
            let system = craft::ui::runtime::env::SystemReader::start(move || ctx.request_repaint());
            let mut install = craft::ui::InstallSpec::new(spec.shell_info, spec.window_system).placement(spec.placement).system(system).app_id(spec.app_id.clone());
            if let Some(decision) = spec.frame {
                install = install.frame(decision);
            }
            let fonts = UiFonts::new(&I18nScripts);
            embed::install(&cc.egui_ctx, install, &fonts).map_err(|error| format!("the runtime could not be installed: {error}"))?;
            Ok(Box::new(Driver { app: make(&cc.egui_ctx) }))
        }),
    )
}

/// Starts (or finds) the engine on `port` and loads what it has open, behind the window.
fn start_engine(port: u16, note: Option<String>, ctx: egui::Context) -> Receiver<Result<Start, String>> {
    let (report, started) = channel();
    std::thread::spawn(move || {
        let _ = report.send(engine::start(port).and_then(|base| server::load(&base).map(|loaded| Start::Engine(base, loaded, note, None))));
        ctx.request_repaint();
    });
    started
}

/// Attaches to the engine at `url` (`--url`).
fn attach(url: String, ctx: egui::Context) -> Receiver<Result<Start, String>> {
    let (report, started) = channel();
    std::thread::spawn(move || {
        let _ = report.send(server::load(&url).map(|loaded| Start::Engine(url, loaded, None, None)));
        ctx.request_repaint();
    });
    started
}

fn main() -> eframe::Result {
    // An application delegate for documents opened from Finder, set when launching is about to finish (`finder.rs`).
    #[cfg(target_os = "macos")]
    finder::install();
    // Before any thread starts: a TERM, INT or HUP stops an engine this process starts.
    engine::stop_on_signals();
    let args: Vec<String> = std::env::args().skip(1).collect();
    let value = |flag: &str| args.iter().position(|arg| arg == flag).and_then(|at| args.get(at + 1)).cloned();
    let url = value("--url");
    let port = value("--port").and_then(|port| port.parse().ok()).unwrap_or(engine::PORT);
    engine::set_port(port);
    let screenshot = value("--screenshot").map(|path| (path, 0));
    let close_after = value("--close-after").and_then(|frames| frames.parse().ok());
    let select = value("--select");
    let open = value("--open");
    let settle = value("--screenshot-after").and_then(|frames| frames.parse().ok()).unwrap_or(40u32);
    let control = control::options(&value);
    let background = args.iter().any(|arg| arg == "--background");
    // Document mode unless `--engine` (or `--url`, which names an engine to attach to).
    let engine_mode = args.iter().any(|arg| arg == "--engine") || url.is_some();
    // The window draws its own title bar; on macOS the traffic lights stay and sit over its start.
    let decision = decide_for(Prefix::new("AXIBRIDGE"), Backend::from_env(), TitleBarPref::Integrated);
    let spec = AppSpec::new("axibridge-native", "AxiBridge", Defaults::new([1440.0, 900.0], [800.0, 520.0])).frame(decision);
    let outcome = run_app(spec, move |ctx| {
        // The window opens at once; the project loads behind it: in engine mode the engine starts (or is found),
        // in document mode the project folder is imported (or a new document starts), and a project the document
        // cannot hold opens in engine mode instead.
        let open = open;
        let started = if engine_mode {
            match url {
                Some(url) => attach(url, ctx.clone()),
                None => start_engine(port, None, ctx.clone()),
            }
        } else {
            // Document mode starts on a new document; `--open NAME` then opens on the host once the window is ready
            // (`App::open`), so a package shows its stored drawing at once and an old folder the Rust engine cannot
            // resolve still falls back to engine mode.
            let (report, started) = channel();
            let wake = ctx.clone();
            let name = open.clone().unwrap_or_default();
            std::thread::spawn(move || {
                let opened = local::Opened { document: local::empty(), name, drawing: axibridge_document::resolve::Drawing { layers: Vec::new() } };
                let _ = report.send(Ok(Start::Document(opened)));
                wake.request_repaint();
            });
            started
        };
        App {
            phase: Phase::Starting(started),
            port,
            base: None,
            select,
            #[cfg(target_os = "macos")]
            native_menu: craft::menu::mac::install(ctx, &native_layout(ctx, &[]).bar),
            // PhotoCraft's desktop default: the suite theme (craft.artcraft) in dark mode.
            env: {
                // The app's one look (`look.rs`): low-radius buttons everywhere.
                let mut env = RootEnv::new().mode(ModeChoice::Dark);
                env.sizes = look::sizes();
                env
            },
            screenshot,
            settle,
            open,
            close_after,
            close_warned: false,
            close_settled: false,
            close_scripted: false,
            control: control::Control::start(ctx, &control),
            background,
            cpu_ms: None,
            frames: VecDeque::new(),
            bench: None,
        }
    });
    // However the window ended, an engine this process started does not outlive it.
    engine::stop();
    outcome
}
