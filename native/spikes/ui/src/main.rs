//! THROWAWAY SPIKE. A craft-libs (`next`) window over a running axibridge server: a dock with the
//! canvas, a layers panel and an inspector built at runtime from each effect's JSON Schema. Moving
//! a control patches the layer on the server and redraws the re-resolved geometry.
//!
//!   axibridge-ui-spike [--url http://127.0.0.1:29872] [--select LAYER_ID] [--copies N] [--no-cull] [--bench]
//!
//! `--copies N` draws the plot N times to stress the canvas; `--bench` repaints continuously and
//! prints frame timing once a second. `--screenshot FILE` saves the window's own picture as a PNG
//! after it has settled, then exits (for checking the spike without a person at the screen).

mod layers;
mod server;

use craft::theme::ModeChoice;
use craft::ui::canvas::{Canvas, HandTool, Momentary, NavigationOptions, ToolHost, ViewTarget, canvas_space, tool_pass};
use craft::ui::contract::{Bind, BodyCx, ShowContainer as _, SizeLimits};
use craft::ui::docking::{DockConfig, DockPanels, GroupAt, PanelSpec};
use craft::ui::patterns::dock::DockArea;
use craft::ui::patterns::form_dialogs::{DialogFields, FieldValue, Param, ParamKind, ParamRows, open_fields};
use craft::ui::patterns::panels::Inspector;
use craft::ui::runtime::env::{Label, RootEnv, WindowKey};
use craft::ui::runtime::frame::FrameInput;
use craft::ui::shell::app::{AppSpec, ShellApp, run};
use craft::ui::shell::{AppShell, CanvasPanel};
use craft::ui::value_drag::SliderScale;
use craft_behavior::dock::{Column, DockEdge, Group, Layout, Node, Permissions, SplitSize, Workspace};
use craft_behavior::kurbo::{Point, Rect as DocRect, Size};
use craft_behavior::placement::Defaults;
use craft_behavior::{Axis, CanvasView};
use egui::{Color32, Pos2, Shape, Stroke, Ui};
use serde_json::Value;
use server::{Edit, EffectModule, EffectStep, ProjectLayer, Resolved, Worker};
use craft::layers::ui::options::LayersSettings;
use craft::ui::list::ThumbSize;
use std::collections::{HashMap, HashSet};
use std::time::Instant;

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
    vertices: usize,
}

fn hex(color: Option<&str>) -> Color32 {
    let parsed = color.and_then(|c| c.strip_prefix('#')).filter(|c| c.len() == 6).and_then(|c| u32::from_str_radix(c, 16).ok());
    match parsed {
        Some(rgb) => Color32::from_rgb((rgb >> 16) as u8, (rgb >> 8) as u8, rgb as u8),
        None => Color32::from_rgb(0x26, 0x24, 0x1f),
    }
}

/// The resolved geometry as lines, each tagged with its layer's position in `layers`, and the
/// pen colour of each layer.
fn plot_of(resolved: &Resolved, layers: &[ProjectLayer], copies: usize) -> (Plot, Vec<Color32>) {
    let mut lines = Vec::new();
    let mut colors = vec![Color32::GRAY; layers.len()];
    for layer in &resolved.layers {
        let Some(at) = layers.iter().position(|known| known.id == layer.id) else { continue };
        let color = hex(layer.color.as_deref());
        colors[at] = color;
        let width_mm = layer.line_diameter_mm.unwrap_or(0.3);
        for path in layer.paths.iter().filter(|path| path.points.len() > 1) {
            // Copies sit on a grid of small offsets so they neither coincide nor leave the bed by much.
            for copy in 0..copies {
                let (dx, dy) = ((copy % 16) as f64 * 0.37, (copy / 16) as f64 * 0.37);
                let points: Vec<Point> = path.points.iter().map(|p| Point::new(p[0] + dx, p[1] + dy)).collect();
                let bounds = points.iter().fold(DocRect::from_points(points[0], points[0]), |acc, p| acc.union_pt(*p));
                lines.push(Line { layer: at, points, bounds, color, width_mm });
            }
        }
    }
    let vertices = lines.iter().map(|line| line.points.len()).sum();
    (Plot { bed: Size::new(resolved.bed.width, resolved.bed.height), lines, vertices }, colors)
}

/// The form of one effect step: its rows, built from the module's JSON Schema, and their values.
struct EffectForm {
    step: usize,
    label: String,
    params: Vec<Param>,
    fields: DialogFields,
    /// Schema properties the form could not show (objects, arrays, assets).
    skipped: usize,
}

/// Builds the rows of `step` from `module`'s schema. Numbers with both bounds become sliders,
/// other numbers and integers become number fields, booleans checkboxes, enums selects and plain
/// strings text fields; anything else is counted as skipped and left untouched in the step.
fn form_of(at: usize, step: &EffectStep, module: &EffectModule) -> EffectForm {
    let mut params = Vec::new();
    let mut fields = DialogFields::new();
    let mut skipped = 0;
    let properties = module.schema.get("properties").and_then(Value::as_object);
    for (key, schema) in properties.into_iter().flatten() {
        let label = Label::from(schema.get("title").and_then(Value::as_str).unwrap_or(key).to_owned());
        let default = schema.get("default");
        let current = step.params.get(key).or(default);
        let (min, max) = (schema.get("minimum").and_then(Value::as_f64), schema.get("maximum").and_then(Value::as_f64));
        let options = schema.get("enum").and_then(Value::as_array);
        let asset = schema.get("format").is_some();
        let kind = match (schema.get("type").and_then(Value::as_str), options) {
            (Some("number"), None) => {
                let start = default.and_then(Value::as_f64).unwrap_or(min.unwrap_or(0.0));
                if let Some(value) = current.and_then(Value::as_f64) {
                    fields.set(key.clone(), value);
                }
                Some(match (min, max) {
                    (Some(min), Some(max)) if max > min => ParamKind::range(min, max, start.clamp(min, max), SliderScale::Linear),
                    _ => ParamKind::number(min, max, start, 0.1, 3),
                })
            }
            (Some("integer"), None) => {
                if let Some(value) = current.and_then(Value::as_i64) {
                    fields.set(key.clone(), value);
                }
                Some(ParamKind::int(min.map(|v| v as i64), max.map(|v| v as i64), default.and_then(Value::as_i64).unwrap_or(0)))
            }
            (Some("boolean"), None) => {
                if let Some(value) = current.and_then(Value::as_bool) {
                    fields.set(key.clone(), value);
                }
                Some(ParamKind::bool(default.and_then(Value::as_bool).unwrap_or(false)))
            }
            (Some("string") | None, Some(options)) => {
                let ids: Vec<String> = options.iter().filter_map(Value::as_str).map(str::to_owned).collect();
                if let Some(value) = current.and_then(Value::as_str) {
                    fields.set(key.clone(), value);
                }
                let first = default.and_then(Value::as_str).map(str::to_owned).or_else(|| ids.first().cloned());
                (!ids.is_empty()).then(|| ParamKind::choice(ids.into_iter().map(|id| (id.clone(), Label::from(id))).collect(), first))
            }
            (Some("string"), None) if !asset => {
                if let Some(value) = current.and_then(Value::as_str) {
                    fields.set(key.clone(), value);
                }
                Some(ParamKind::text(default.and_then(Value::as_str).unwrap_or_default()))
            }
            _ => None,
        };
        let Some(kind) = kind else {
            skipped += 1;
            continue;
        };
        let is_range = matches!(kind, ParamKind::Range { .. });
        let mut param = Param::new(key.clone(), label, kind);
        if is_range {
            param = param.decimals(2);
        }
        if let Some(text) = schema.get("description").and_then(Value::as_str) {
            param = param.tooltip(Label::from(text.to_owned()));
        }
        params.push(param);
    }
    open_fields(&params, &mut fields);
    EffectForm { step: at, label: module.label.clone(), params, fields, skipped }
}

/// Writes the form's values back into the step's params, as JSON of the kind each row holds.
fn apply(form: &EffectForm, step: &mut EffectStep) {
    for param in &form.params {
        let value = match form.fields.get(&param.key) {
            Some(FieldValue::Bool(value)) => Value::from(*value),
            Some(FieldValue::Int(value)) => Value::from(*value),
            Some(FieldValue::Number(value)) => Value::from(*value),
            Some(FieldValue::Text(value)) => Value::from(value.clone()),
            _ => continue,
        };
        step.params.insert(param.key.clone(), value);
    }
}

/// Everything the dock's panels read and edit.
struct Scene {
    plot: Plot,
    layers: Vec<ProjectLayer>,
    colors: Vec<Color32>,
    /// Positions in `layers` of the selected layers; the last is the lead, which the inspector shows.
    selected: Vec<usize>,
    /// The layers whose effect rows are open in the panel.
    fx_open: HashSet<String>,
    layers_settings: LayersSettings,
    modules: HashMap<String, EffectModule>,
    /// The forms of the lead selected layer's effect steps, rebuilt when the selection changes.
    forms: Vec<EffectForm>,
    forms_of: Option<usize>,
    worker: Worker,
    status: String,
    view: CanvasView,
    hand: HandTool,
    momentary: Momentary,
    copies: usize,
    cull: bool,
    bench: bool,
    /// Rolling frame statistics: (window start, frames, summed shape-build seconds, drawn lines, drawn vertices).
    window: (Instant, u32, f64, usize, usize),
    report: String,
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

struct Spike {
    state: State,
    env: RootEnv,
    /// Where to save a picture of the window, and the frames shown so far.
    screenshot: Option<(String, u32)>,
}

impl ShellApp for Spike {
    fn frame_input(&mut self) -> FrameInput {
        FrameInput::new(self.env.clone())
    }

    fn ui(&mut self, ui: &mut Ui) {
        let scene = &mut self.state.scene;
        if let Some(outcome) = scene.worker.poll() {
            match outcome.result {
                Ok(resolved) => {
                    (scene.plot, scene.colors) = plot_of(&resolved, &scene.layers, scene.copies);
                    scene.status = format!("server round trip {:.0} ms", outcome.seconds * 1000.0);
                }
                Err(error) => scene.status = error,
            }
        }
        AppShell::new(WindowKey::main()).body_label("axibridge").body(body).show(ui, &mut self.state);
        if let Some((path, frames)) = self.screenshot.as_mut() {
            *frames += 1;
            if *frames == 40 {
                let path = path.clone();
                let callback = egui::ScreenshotCallback::new(move |image: std::sync::Arc<egui::ColorImage>| {
                    let [width, height] = image.size;
                    let saved = image::save_buffer(path.as_str(), image.as_raw(), width as u32, height as u32, image::ColorType::Rgba8);
                    println!("screenshot {path}: {width} x {height} {saved:?}");
                    std::process::exit(0);
                });
                ui.ctx().send_viewport_cmd(egui::ViewportCommand::Screenshot(callback));
            }
            ui.ctx().request_repaint();
        }
        if self.state.scene.bench {
            // Repaint continuously so the frame rate measures the canvas, not egui's idle.
            ui.ctx().request_repaint();
        }
    }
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
            Panel::Inspector => inspector(ui, self),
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

/// The inspector: the lead selected layer's effect steps, each a heading over its rows. A changed
/// row writes the step's params and sends the layer's whole effect stack to the server.
fn inspector(ui: &mut Ui, scene: &mut Scene) {
    let lead = scene.selected.last().copied().filter(|at| *at < scene.layers.len());
    if scene.forms_of != lead {
        scene.forms = match lead {
            Some(at) => {
                let steps = scene.layers[at].effects.iter().enumerate();
                steps.filter_map(|(step, effect)| scene.modules.get(&effect.effect).map(|module| form_of(step, effect, module))).collect()
            }
            None => Vec::new(),
        };
        scene.forms_of = lead;
    }
    let Some(at) = lead else {
        Inspector::new("Inspector").empty("Select a layer").show(ui, |_, _| {});
        return;
    };
    let Scene { layers, forms, worker, status, .. } = scene;
    let layer = &mut layers[at];
    let mut edited = false;
    let kind = match forms.len() {
        0 => "no effects".to_owned(),
        1 => "1 effect".to_owned(),
        n => format!("{n} effects"),
    };
    Inspector::new("Inspector").target(layer.id.as_str()).header(Label::from(layer.name.clone())).kind(Label::from(kind)).show(ui, |ui, _| {
        for form in forms.iter_mut() {
            ui.add_space(6.0);
            ui.strong(form.label.as_str());
            let rows = ParamRows::new(Label::from(format!("{} {}", form.label, form.step)), &form.params, Bind::bound(&mut form.fields)).show(ui);
            if form.skipped > 0 {
                ui.weak(format!("{} more not shown", form.skipped));
            }
            if rows.changed
                && let Some(step) = layer.effects.get_mut(form.step)
            {
                apply(form, step);
                edited = true;
            }
        }
        ui.add_space(8.0);
        ui.weak(if worker.busy { "sending…" } else { status.as_str() });
    });
    if edited {
        worker.send(Edit { layer: layer.id.clone(), effects: layer.effects.clone() });
    }
}

fn canvas(ui: &mut Ui, scene: &mut Scene) {
    let Scene { plot, layers, view, hand, momentary, cull, bench, window, report, .. } = scene;
    let target = ViewTarget::new(plot.bed).fit_ceiling(64.0).ppi(25.4);
    let mut reported = None;
    let mut built = 0.0;
    let (mut drawn_lines, mut drawn_vertices) = (0usize, 0usize);
    let _ = Canvas::new("Plot").view(Bind::given(*view)).document(target).show(ui, |ui, body| {
        if let Some(pass) = tool_pass(&body.env) {
            reported = ToolHost::new().momentary(momentary).run(ui, &pass, hand).view;
        }
        let Some(space) = canvas_space(&body.env) else { return };
        let start = Instant::now();
        let shown = space.view.visible();
        let mut shapes = Vec::with_capacity(plot.lines.len() + 1);
        let corners = space.view.quad(DocRect::from_origin_size(Point::ORIGIN, plot.bed));
        shapes.push(Shape::convex_polygon(corners.to_vec(), Color32::from_rgb(0xf2, 0xf0, 0xe5), Stroke::NONE));
        let visible = |line: &&Line| layers.get(line.layer).is_some_and(|layer| layer.visible) && (!*cull || line.bounds.overlaps(shown));
        for line in plot.lines.iter().filter(visible) {
            let points: Vec<Pos2> = line.points.iter().map(|p| space.view.to_screen(*p)).collect();
            let width = ((line.width_mm * space.view.zoom) as f32).max(1.0 / space.pixels_per_point);
            drawn_lines += 1;
            drawn_vertices += points.len();
            shapes.push(Shape::line(points, Stroke::new(width, line.color)));
        }
        space.paint_picture(ui.ctx(), shapes);
        built = start.elapsed().as_secs_f64();
        if *bench {
            let at = body.rect.left_top() + egui::vec2(12.0, 12.0);
            ui.painter().text(at, egui::Align2::LEFT_TOP, report.as_str(), egui::FontId::monospace(12.0), Color32::from_rgb(0xaf, 0x30, 0x29));
        }
    });
    if let Some(next) = reported {
        *view = next;
    }
    if !*bench {
        return;
    }
    let now = Instant::now();
    window.1 += 1;
    window.2 += built;
    (window.3, window.4) = (drawn_lines, drawn_vertices);
    let elapsed = now.duration_since(window.0).as_secs_f64();
    if elapsed >= 1.0 {
        let frames = f64::from(window.1);
        *report = format!(
            "{} lines / {} vertices loaded; drawn {} / {}\n{:.1} fps ({:.2} ms/frame), shape build {:.2} ms, zoom {:.2} pt/mm",
            plot.lines.len(),
            plot.vertices,
            window.3,
            window.4,
            frames / elapsed,
            1000.0 * elapsed / frames,
            1000.0 * window.2 / frames,
            view.zoom,
        );
        println!("{}", report.replace('\n', " | "));
        *window = (now, 0, 0.0, 0, 0);
    }
}

fn workspace() -> Workspace<Panel> {
    let side = Column::new(vec![Group::new(vec![Panel::Layers], 0), Group::new(vec![Panel::Inspector], 0)]).with_width(300.0);
    let root = Node::split(Axis::X, SplitSize::Ratio(0.78), Node::tabs(vec![Panel::Canvas], 0), Node::dock(DockEdge::End, vec![side]));
    Workspace::new(Layout::new(Some(root), Vec::new()))
}

fn main() -> eframe::Result {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let value = |flag: &str| args.iter().position(|arg| arg == flag).and_then(|at| args.get(at + 1)).cloned();
    let url = value("--url").unwrap_or_else(|| "http://127.0.0.1:29872".to_owned());
    let copies = value("--copies").and_then(|n| n.parse().ok()).unwrap_or(1usize).max(1);
    let cull = !args.iter().any(|arg| arg == "--no-cull");
    let bench = args.iter().any(|arg| arg == "--bench");
    let screenshot = value("--screenshot").map(|path| (path, 0));
    let select = value("--select");
    let loaded = match server::load(&url) {
        Ok(loaded) => loaded,
        Err(error) => {
            eprintln!("could not load a project from {url}: {error}");
            std::process::exit(2);
        }
    };
    let (plot, colors) = plot_of(&loaded.resolved, &loaded.layers, copies);
    println!("loaded {:?}: {} layers, {} lines, {} vertices", loaded.name, loaded.layers.len(), plot.lines.len(), plot.vertices);
    let title = format!("{} — axibridge native spike", loaded.name);
    let spec = AppSpec::new("axibridge-ui-spike", title, Defaults::new([1440.0, 900.0], [800.0, 520.0]));
    run(spec, move |ctx| {
        let options = NavigationOptions::default();
        let center = Point::new(plot.bed.width / 2.0, plot.bed.height / 2.0);
        let wake = ctx.clone();
        // Starts on the layer `--select` names, else the topmost layer with effects, else the topmost.
        let named = select.and_then(|id| loaded.layers.iter().position(|layer| layer.id == id));
        let with_effects = loaded.layers.iter().rposition(|layer| layer.visible && !layer.effects.is_empty());
        let selected: Vec<usize> = named.or(with_effects).or(loaded.layers.len().checked_sub(1)).into_iter().collect();
        let fx_open: HashSet<String> = selected.iter().map(|at| loaded.layers[*at].id.clone()).collect();
        // No thumbnails: the layers are line work the panel has no pictures of.
        let mut layers_settings = LayersSettings::default();
        layers_settings.options.thumbnail_size = ThumbSize::None;
        layers_settings.show_filters = false;
        Spike {
            state: State {
                workspace: workspace(),
                scene: Scene {
                    plot,
                    layers: loaded.layers,
                    colors,
                    selected,
                    fx_open,
                    layers_settings,
                    modules: loaded.effects,
                    forms: Vec::new(),
                    forms_of: None,
                    worker: Worker::start(url, move || wake.request_repaint()),
                    status: String::new(),
                    view: CanvasView::new(egui::Rect::NOTHING, center, 1.0),
                    hand: HandTool::new(options),
                    momentary: Momentary::new(options),
                    copies,
                    cull,
                    bench,
                    window: (Instant::now(), 0, 0.0, 0, 0),
                    report: String::from("measuring…"),
                },
            },
            // PhotoCraft's desktop default: the suite theme (craft.artcraft) in dark mode.
            env: RootEnv::new().mode(ModeChoice::Dark),
            screenshot,
        }
    })
}
