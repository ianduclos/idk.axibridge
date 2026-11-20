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

mod browser;
mod control;
mod edits;
mod engine;
mod file;
mod form;
mod inspector;
mod layer_form;
mod layers;
mod ops;
mod prompt;
mod server;

use craft::layers::ui::options::LayersSettings;
use craft::theme::ModeChoice;
use craft::ui::bars::{Bar, BarKind, StatusItem, StatusReadout, StatusValues};
use craft::ui::canvas::{Canvas, HandTool, Momentary, NavigationOptions, ToolHost, ViewCommands, ViewTarget, canvas_space, tool_pass};
use craft::ui::contract::{Bind, BodyCx, CommandSet, Show as _, ShowContainer as _, SizeLimits};
use craft::ui::display::{Divider, Text};
use craft::ui::docking::{DockConfig, DockPanels, GroupAt, PanelSpec};
use craft::ui::list::ThumbSize;
use craft::ui::patterns::dock::DockArea;
use craft::ui::runtime::commands::{self, CommandInput, CommandRef, CommandState, EditCommands, FireSource};
use craft::ui::runtime::env::{RootEnv, WindowKey};
use craft::ui::runtime::frame::{FrameInput, FrameOutput};
use craft::ui::runtime::windows::{WindowAction, WindowHost};
use craft::ui::shell::app::{AppSpec, ShellApp, run};
use craft::ui::shell::embed::CloseDecision;
use craft::ui::shell::{AppShell, CanvasPanel, Title, TitleBar};
use craft::window::Prefix;
use craft::window::policy::{Backend, TitleBarPref, decide_for};
use craft_behavior::dock::{Column, DockEdge, Group, Layout, Node, Permissions, SplitSize, Workspace};
use craft_behavior::kurbo::{Point, Rect as DocRect, Size};
use craft_behavior::placement::Defaults;
use craft_behavior::{Axis, CanvasView};
use egui::{Color32, Pos2, Shape, Stroke, Ui};
use serde_json::{Value, json};
use craft::dialogs::{Answer, Dialogs};
use edits::{Pending, dialogs, seed_now};
use inspector::UploadTarget;
use server::{Catalog, Change, Loaded, Modules, Outcome, ProjectLayer, Resolved, Worker};
use std::collections::{HashSet, VecDeque};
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
    /// Opens the module browser to add a generator layer.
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
    /// Dissolves the selected groups (the web app's Cmd+Shift+G).
    #[command(label = "Ungroup", default = "Cmd+Shift+G")]
    Ungroup,
}

/// One polyline in millimetres with its bounding box, colour, pen width and the layer it is on.
struct Line {
    layer: usize,
    points: Vec<Point>,
    bounds: DocRect,
    color: Color32,
    width_mm: f64,
}

struct Plot {
    bed: Size,
    lines: Vec<Line>,
}

fn hex(color: Option<&str>) -> Color32 {
    let parsed = color.and_then(|c| c.strip_prefix('#')).filter(|c| c.len() == 6).and_then(|c| u32::from_str_radix(c, 16).ok());
    match parsed {
        Some(rgb) => Color32::from_rgb((rgb >> 16) as u8, (rgb >> 8) as u8, rgb as u8),
        None => Color32::from_rgb(0x26, 0x24, 0x1f),
    }
}

fn line(layer: usize, points: Vec<Point>, color: Color32, width_mm: f64) -> Line {
    let bounds = points.iter().fold(DocRect::from_points(points[0], points[0]), |acc, p| acc.union_pt(*p));
    Line { layer, points, bounds, color, width_mm }
}

/// The resolved geometry as lines, each tagged with its layer's position in `layers`, and the
/// pen (colour, width in mm) of each layer.
fn plot_of(resolved: &Resolved, layers: &[ProjectLayer]) -> (Plot, Vec<(Color32, f64)>) {
    let mut lines = Vec::new();
    let mut pens = vec![(Color32::GRAY, 0.2); layers.len()];
    for layer in &resolved.layers {
        let Some(at) = layers.iter().position(|known| known.id == layer.id) else { continue };
        let pen = (hex(layer.color.as_deref()), layer.line_diameter_mm.unwrap_or(0.2));
        pens[at] = pen;
        for path in layer.paths.iter().filter(|path| path.points.len() > 1) {
            lines.push(line(at, path.points.iter().map(|p| Point::new(p[0], p[1])).collect(), pen.0, pen.1));
        }
    }
    (Plot { bed: Size::new(resolved.bed.width, resolved.bed.height), lines }, pens)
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
    /// The New Layer module browser while it is open.
    browser: Option<browser::Browser>,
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
    /// One layer's lines under the stack being dragged, shown in place of its resolved lines.
    preview: Option<(usize, Vec<Line>)>,
    worker: Worker,
    status: String,
    status_item: StatusItem,
    view: CanvasView,
    hand: HandTool,
    momentary: Momentary,
    /// Whether the project is shown a quarter turn clockwise.
    portrait: bool,
    /// The saved projects the File menu offers.
    projects: Vec<String>,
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
                    let lines = lines.map(|points| line(at, points.iter().map(|p| Point::new(p[0], p[1])).collect(), color, width)).collect();
                    self.preview = Some((at, lines));
                    self.status = format!("preview {:.0} ms", seconds * 1000.0);
                }
                Outcome::Project { project, resolved, what, seconds, lists, select, projects } => {
                    if let Some(projects) = projects {
                        self.projects = projects;
                    }
                    self.dirty = project.dirty;
                    if let Some((pens, assets)) = lists {
                        self.catalog.pens = pens;
                        self.catalog.assets = assets;
                    }
                    let selected: Vec<String> = self.selected.iter().filter_map(|at| self.layers.get(*at)).map(|layer| layer.id.clone()).collect();
                    (self.plot, self.pens) = plot_of(&resolved, &project.layers);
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
                Outcome::Failed(error) => self.status = error,
            }
        }
    }
}

impl Scene {
    /// Live sync: reads the project again after another client changed it, once nothing here is mid-gesture: no
    /// pointer held, no text being typed, no edit of this window waiting or in flight. The window's own edits carry
    /// its name to the engine and come back as no event, so they cause no second read.
    fn sync_when_idle(&mut self, ctx: &egui::Context) {
        use std::sync::atomic::Ordering;
        if !self.external.load(Ordering::SeqCst) {
            return;
        }
        let busy = self.worker.pending > 0 || self.unsaved.is_some() || ctx.input(|input| input.pointer.any_down()) || WindowHost::of(ctx).typing();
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
}

struct State {
    workspace: Workspace<Panel>,
    scene: Scene,
}

/// What the window shows: nothing yet while the engine starts, the reason it could not, or the project.
enum Phase {
    Starting(Receiver<Result<(String, Loaded), String>>),
    Failed(String),
    Ready(Box<State>),
}

struct App {
    phase: Phase,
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
    /// The control channel a script drives the window through (`--control-port`).
    control: Option<control::Control>,
    /// `--background`: the window stays below every other window, for a scripted check that should not take the
    /// screen; cleared once the window has been sent there.
    background: bool,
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
            Ok((url, mut loaded)) => {
                self.base = Some(url.clone());
                let recoveries = std::mem::take(&mut loaded.recoveries);
                let mut state = state_of(url, loaded, self.select.take(), ctx);
                state.scene.offer_recoveries(recoveries);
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
        FrameInput::new(self.env.clone()).commands(commands)
    }

    /// The app-scope commands fired since the last frame, from a key, a menu row or the native menu.
    /// The zoom commands never come here: the canvas applies them itself.
    fn output(&mut self, output: FrameOutput) {
        let Some(scene) = self.scene() else { return };
        let open = CommandRef::from(AppCmd::Open).id;
        for fired in output.fired {
            if fired.command.id == open {
                if let Some(name) = fired.command.params.get("name").and_then(Value::as_str) {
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
                Some(AppCmd::Group) => scene.group_ids(&selection),
                Some(AppCmd::Ungroup) => scene.ungroup_selection(),
                _ => {}
            }
            match EditCommands::from_ref(&fired.command) {
                Some(EditCommands::Undo) => scene.worker.change(Change::Undo),
                Some(EditCommands::Redo) => scene.worker.change(Change::Redo),
                // Delete and Backspace reach the app only when no text is being edited.
                Some(EditCommands::Delete) => scene.delete_ids(&selection),
                _ => {}
            }
        }
    }

    /// Decides a close request the way the web shell does: an owned engine mid-plot refuses, the
    /// engine checkpoints the project for recovery, and an owned engine is then stopped. The
    /// framework quits the app after a `Close`, without returning from `run`.
    fn close_requested(&mut self) -> CloseDecision {
        let refusal = match self.base.as_deref() {
            Some(base) if engine::owns() && engine::plot_running(base) => Some("A plot is running. Stop it before closing.".to_owned()),
            Some(base) if !self.close_warned => {
                let failed = engine::checkpoint(base).err();
                self.close_warned = failed.is_some();
                failed.map(|error| format!("{error}. Close again to quit anyway."))
            }
            _ => None,
        };
        let Some(reason) = refusal else {
            engine::stop();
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
            // A window in the back runs no pass of its own: while a script drives it, the engine's answers and the
            // edits waiting on them still reach the panels.
            let busy = matches!(&self.phase, Phase::Ready(state) if state.scene.worker.pending > 0 || state.scene.unsaved.is_some());
            if busy && !WindowHost::of(ctx).visible() {
                ctx.send_viewport_cmd(egui::ViewportCommand::RequestPaintWhileHidden);
                ctx.request_repaint_after(std::time::Duration::from_millis(30));
            }
        }
    }

    fn ui(&mut self, ui: &mut Ui) {
        if let Some(control) = self.control.as_mut() {
            control.pass_started(ui.ctx());
        }
        let ready = match &mut self.phase {
            Phase::Ready(state) => {
                state.scene.receive();
                if let Some(name) = self.open.take() {
                    state.scene.worker.change(Change::Open(name));
                }
                AppShell::new(WindowKey::main())
                    .title_bar_if(true, |ui, _, state: &mut State| title_bar(ui, state))
                    .status(true, |ui, _, state: &mut State| status_bar(ui, state))
                    .body_label("AxiBridge")
                    .body(body)
                    .show(ui, state.as_mut());
                browser::show(ui, &mut state.scene);
                prompt::show(ui, &mut state.scene);
                file::show(ui, &mut state.scene);
                state.scene.sync_when_idle(ui.ctx());
                state.scene.store_when_released(ui.ctx());
                // An Open panel needs no parent window; it shows free-standing on macOS.
                state.scene.dialogs.show_pending(None::<&eframe::Frame>);
                true
            }
            Phase::Starting(_) => waiting(ui, "Starting the engine…"),
            Phase::Failed(error) => waiting(ui, error),
        };
        #[cfg(target_os = "macos")]
        {
            let projects = match &self.phase {
                Phase::Ready(state) => state.scene.projects.as_slice(),
                _ => &[],
            };
            let layout = native_layout(ui.ctx(), projects);
            if let Some(menu) = self.native_menu.as_mut() {
                let _ = menu.sync(layout);
            }
        }
        if let Some(frames) = self.close_after.as_mut().filter(|_| ready) {
            *frames = frames.saturating_sub(1);
            if *frames == 0 {
                self.close_after = None;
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
        // Last, once everything this pass draws has run: its injected input counts as consumed.
        if let Some(control) = self.control.as_mut() {
            if let Phase::Ready(state) = &self.phase {
                let scene = &state.scene;
                control.note(control::AppState {
                    selected: scene.selection_ids(),
                    project: scene.name.clone(),
                    status: scene.status.clone(),
                    pending: scene.worker.pending,
                    dirty: scene.dirty,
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
/// the system menu bar, so it carries only the project's name.
fn title_bar(ui: &mut Ui, state: &mut State) {
    let scene = &state.scene;
    let name = if scene.name.is_empty() { "Untitled".to_owned() } else { scene.name.clone() };
    // Unsaved: the engine says the project changed since its last save, or an edit here has not reached it yet.
    let title = if scene.dirty || scene.unsaved.is_some() { Title::unsaved(name) } else { Title::new(name) };
    let _ = TitleBar::new().show_titled(ui, title, |_, _| {}, |_, _| {});
}

/// The status bar: the zoom field, the bed's size and what the engine last did.
fn status_bar(ui: &mut Ui, state: &mut State) {
    let scene = &mut state.scene;
    let values = StatusValues::default();
    let bed = scene.plot.bed;
    let mut picked = None;
    let _ = Bar::new("Status", BarKind::Status).show(ui, |ui, _| {
        picked = StatusReadout::new(Bind::bound(&mut scene.view), bed, scene.status_item, &values).show(ui).item;
        Divider::vertical().show(ui);
        Text::new(format!("{:.0} × {:.0} mm", bed.width, bed.height)).show(ui);
        Divider::vertical().show(ui);
        let working = if scene.worker.pending > 0 { "working… " } else { "" };
        Text::new(format!("{working}{}", scene.status)).show(ui);
    });
    if let Some(item) = picked {
        scene.status_item = item;
    }
}

/// The menus of the system menu bar, built from the same commands the keys fire.
#[cfg(target_os = "macos")]
fn native_layout(ctx: &egui::Context, projects: &[String]) -> craft::menu::Layout {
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
    let layer = [AppCmd::NewLayer, AppCmd::Duplicate, AppCmd::DeleteLayer, AppCmd::Rename].map(|command| item(command.into()));
    let group = [AppCmd::Group, AppCmd::Ungroup].map(|command| item(command.into()));
    let clip = [EditCommands::Cut, EditCommands::Copy, EditCommands::Paste].map(|command| item(command.into()));
    let zoom = [ViewCommands::ZoomIn, ViewCommands::ZoomOut, ViewCommands::FitOnScreen, ViewCommands::PrintSize].map(|command| item(command.into()));
    let turn = [ViewCommands::RotateClockwise, ViewCommands::RotateCounterclockwise, ViewCommands::ResetRotation].map(|command| item(command.into()));
    // One row per saved project, each the Open command with that project's name.
    let open = CommandRef::from(AppCmd::Open).id;
    let saved = projects.iter().map(|name| Node::from(Item::new(CommandRef::with_params(open.clone(), json!({ "name": name })), name.clone()))).collect();
    let bar = MenuBar::new(vec![
        Menu::new(
            "File",
            vec![
                item(AppCmd::New.into()),
                item(AppCmd::OpenDialog.into()),
                Node::submenu("Open Recent", saved),
                Node::Separator,
                item(AppCmd::Save.into()),
                item(AppCmd::SaveAs.into()),
                Node::Separator,
                item(AppCmd::Reload.into()),
            ],
        )
        .role(MenuRole::File),
        Menu::new("Edit", edit.into_iter().chain([Node::Separator]).chain(clip).chain([item(EditCommands::Delete.into())]).collect()).role(MenuRole::Edit),
        Menu::new("Layer", layer.into_iter().chain([Node::Separator]).chain(group).collect()),
        Menu::new("View", zoom.into_iter().chain([Node::Separator]).chain(turn).collect()).role(MenuRole::View),
        Menu::new("Window", Vec::new()).role(MenuRole::Window),
    ]);
    let keys = |chord: &craft::menu::Chord| commands::holder(ctx, chord);
    mac_layout(&bar, &LayoutOptions::new("AxiBridge").keys(&keys))
}

fn body(ui: &mut Ui, _: &mut BodyCx<'_>, state: &mut State) {
    let State { workspace, scene } = state;
    let _ = DockArea::new("Dock", Bind::bound(workspace), scene, DockConfig::default().native_windows(false)).show(ui);
}

impl DockPanels<Panel> for Scene {
    fn spec(&self, panel: &Panel) -> PanelSpec {
        let name = match panel {
            Panel::Canvas => "Canvas",
            Panel::Layers => "Layers",
            Panel::Inspector => "Inspector",
        };
        let spec = PanelSpec::new(name).limits(SizeLimits::default());
        if *panel == Panel::Canvas { spec.canvas() } else { spec }
    }

    fn permissions(&self, panel: &Panel) -> Permissions {
        if *panel == Panel::Canvas { Permissions::PROTECTED } else { Permissions::ALL }
    }

    fn body(&mut self, panel: &Panel, ui: &mut Ui, _: &mut BodyCx<'_>) {
        match panel {
            Panel::Layers => layers::show(ui, self),
            Panel::Inspector => show_inspector(ui, self),
            Panel::Canvas => {}
        }
    }

    fn group_view(&mut self, panels: &[Panel], _: usize, ui: &mut Ui, at: GroupAt, _: &mut BodyCx<'_>) -> Option<f32> {
        let GroupAt::Show(rect) = at else { return None };
        if !panels.contains(&Panel::Canvas) {
            return None;
        }
        CanvasPanel::new().show(ui, |ui, _| canvas(ui, self));
        Some(rect.height())
    }
}

/// The inspector over the lead selected layer; what it changed goes to `Scene::take`.
fn show_inspector(ui: &mut Ui, scene: &mut Scene) {
    let lead = scene.selected.last().copied().filter(|at| *at < scene.layers.len() && !scene.group_lead);
    let input = inspector::Input {
        modules: &scene.modules,
        catalog: &scene.catalog,
        portrait: scene.portrait,
        generation: scene.generation,
        may_rebuild: scene.unsaved.is_none() && scene.worker.pending == 0,
        empty: if scene.group_lead { "A group: select one of its layers to edit it" } else { "Select a layer" },
    };
    let layer = lead.map(|at| &mut scene.layers[at]);
    let edits = inspector::show(ui, &mut scene.inspector, layer, &input);
    if let Some(at) = lead {
        for edit in edits {
            scene.take(at, edit);
        }
    }
}

fn canvas(ui: &mut Ui, scene: &mut Scene) {
    let Scene { plot, layers, preview, view, hand, momentary, .. } = scene;
    let target = ViewTarget::new(plot.bed).fit_ceiling(64.0).ppi(25.4);
    let mut reported = None;
    let _ = Canvas::new("Plot").view(Bind::given(*view)).document(target).show(ui, |ui, body| {
        if let Some(pass) = tool_pass(&body.env) {
            reported = ToolHost::new().momentary(momentary).run(ui, &pass, hand).view;
        }
        let Some(space) = canvas_space(&body.env) else { return };
        let shown = space.view.visible();
        let mut shapes = Vec::with_capacity(plot.lines.len() + 1);
        let corners = space.view.quad(DocRect::from_origin_size(Point::ORIGIN, plot.bed));
        shapes.push(Shape::convex_polygon(corners.to_vec(), Color32::from_rgb(0xf2, 0xf0, 0xe5), Stroke::NONE));
        // Hidden layers and lines outside the view are not drawn.
        let visible = |line: &&Line| layers.get(line.layer).is_some_and(|layer| layer.visible) && line.bounds.overlaps(shown);
        // A layer being dragged shows its preview in place of its resolved lines.
        let (previewed, candidate) = match preview {
            Some((layer, lines)) => (Some(*layer), lines.as_slice()),
            None => (None, [].as_slice()),
        };
        let stored = plot.lines.iter().filter(|line| Some(line.layer) != previewed);
        for line in stored.chain(candidate).filter(visible) {
            let points: Vec<Pos2> = line.points.iter().map(|p| space.view.to_screen(*p)).collect();
            let width = ((line.width_mm * space.view.zoom) as f32).max(1.0 / space.pixels_per_point);
            shapes.push(Shape::line(points, Stroke::new(width, line.color)));
        }
        space.paint_picture(ui.ctx(), shapes);
    });
    if let Some(next) = reported {
        *view = next;
    }
}

fn workspace() -> Workspace<Panel> {
    let side = Column::new(vec![Group::new(vec![Panel::Layers], 0), Group::new(vec![Panel::Inspector], 0)]).with_width(300.0);
    let root = Node::split(Axis::X, SplitSize::Ratio(0.78), Node::tabs(vec![Panel::Canvas], 0), Node::dock(DockEdge::End, vec![side]));
    Workspace::new(Layout::new(Some(root), Vec::new()))
}

/// The layer a project starts on: the one `named`, else the topmost visible layer with effects,
/// else the topmost.
fn default_selection(layers: &[ProjectLayer], named: Option<String>) -> Vec<usize> {
    let named = named.and_then(|id| layers.iter().position(|layer| layer.id == id));
    let with_effects = layers.iter().rposition(|layer| layer.visible && !layer.effects.is_empty());
    named.or(with_effects).or(layers.len().checked_sub(1)).into_iter().collect()
}

/// The project's window, from the engine's first answer.
fn state_of(url: String, loaded: Loaded, select: Option<String>, ctx: &egui::Context) -> State {
    let project = loaded.project;
    let (plot, pens) = plot_of(&loaded.resolved, &project.layers);
    let options = NavigationOptions::default();
    let center = Point::new(plot.bed.width / 2.0, plot.bed.height / 2.0);
    let portrait = project.view.as_deref() == Some("portrait");
    let wake = ctx.clone();
    let selected = default_selection(&project.layers, select);
    let fx_open: HashSet<String> = selected.iter().map(|at| project.layers[*at].id.clone()).collect();
    // No thumbnails: the layers are line work the panel has no pictures of.
    let mut layers_settings = LayersSettings::default();
    layers_settings.options.thumbnail_size = ThumbSize::None;
    layers_settings.show_filters = false;
    // Live sync: the engine's event stream says when another client changed the project.
    let external = std::sync::Arc::new(std::sync::atomic::AtomicBool::new(false));
    let woken = ctx.clone();
    server::follow(url.clone(), external.clone(), move || {
        woken.request_repaint();
        woken.send_viewport_cmd(egui::ViewportCommand::RequestPaintWhileHidden);
    });
    let status = if engine::owns() { format!("engine started on {url}") } else { format!("attached to the engine on {url}") };
    State {
        workspace: workspace(),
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
            browser: None,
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
            worker: Worker::start(url, move || wake.request_repaint()),
            status,
            status_item: StatusItem::default(),
            view: CanvasView::new(egui::Rect::NOTHING, center, 1.0).rotation(turn_of(portrait)),
            hand: HandTool::new(options),
            momentary: Momentary::new(options),
            portrait,
            projects: loaded.projects,
        },
    }
}

fn main() -> eframe::Result {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let value = |flag: &str| args.iter().position(|arg| arg == flag).and_then(|at| args.get(at + 1)).cloned();
    let url = value("--url");
    let port = value("--port").and_then(|port| port.parse().ok()).unwrap_or(engine::PORT);
    let screenshot = value("--screenshot").map(|path| (path, 0));
    let close_after = value("--close-after").and_then(|frames| frames.parse().ok());
    let select = value("--select");
    let open = value("--open");
    let settle = value("--screenshot-after").and_then(|frames| frames.parse().ok()).unwrap_or(40u32);
    let control = control::options(&value);
    let background = args.iter().any(|arg| arg == "--background");
    // The window draws its own title bar; on macOS the traffic lights stay and sit over its start.
    let decision = decide_for(Prefix::new("AXIBRIDGE"), Backend::from_env(), TitleBarPref::Integrated);
    let spec = AppSpec::new("axibridge-native", "AxiBridge", Defaults::new([1440.0, 900.0], [800.0, 520.0])).frame(decision);
    let outcome = run(spec, move |ctx| {
        // The window opens at once; the engine starts (or is found) and the project loads behind it.
        let (report, started) = channel();
        let wake = ctx.clone();
        std::thread::spawn(move || {
            let base = match url {
                Some(url) => Ok(url),
                None => engine::start(port),
            };
            let _ = report.send(base.and_then(|base| server::load(&base).map(|loaded| (base, loaded))));
            wake.request_repaint();
        });
        App {
            phase: Phase::Starting(started),
            base: None,
            select,
            #[cfg(target_os = "macos")]
            native_menu: craft::menu::mac::install(ctx, &native_layout(ctx, &[]).bar),
            // PhotoCraft's desktop default: the suite theme (craft.artcraft) in dark mode.
            env: RootEnv::new().mode(ModeChoice::Dark),
            screenshot,
            settle,
            open,
            close_after,
            close_warned: false,
            control: control::Control::start(ctx, &control),
            background,
        }
    });
    // However the window ended, an engine this process started does not outlive it.
    engine::stop();
    outcome
}
