//! THROWAWAY SPIKE. A craft-libs (`next`) window whose canvas draws the resolved polylines of
//! whatever project a running axibridge server has open.
//!
//!   axibridge-ui-spike [--url http://127.0.0.1:29872] [--copies N] [--no-cull]
//!
//! `--copies N` draws the plot N times (offset copies) to stress the canvas. Frame timing is
//! printed once a second and shown over the canvas.

use craft::ui::canvas::{Canvas, HandTool, Momentary, NavigationOptions, ToolHost, ViewTarget, canvas_space, tool_pass};
use craft::ui::contract::{Bind, BodyCx, ShowContainer as _};
use craft::ui::runtime::env::{RootEnv, WindowKey};
use craft::ui::runtime::frame::FrameInput;
use craft::ui::shell::AppShell;
use craft::ui::shell::app::{AppSpec, ShellApp, run};
use craft_behavior::CanvasView;
use craft_behavior::kurbo::{Point, Rect as DocRect, Size};
use craft_behavior::placement::Defaults;
use egui::{Color32, Pos2, Shape, Stroke, Ui};
use serde::Deserialize;
use std::time::Instant;

#[derive(Deserialize)]
struct Resolved {
    layers: Vec<LayerIn>,
    bed: Bed,
}

#[derive(Deserialize)]
struct Bed {
    width: f64,
    height: f64,
}

#[derive(Deserialize)]
struct LayerIn {
    name: String,
    visible: bool,
    color: Option<String>,
    line_diameter_mm: Option<f64>,
    paths: Vec<PathIn>,
}

#[derive(Deserialize)]
struct PathIn {
    points: Vec<[f64; 2]>,
}

/// One polyline in millimetres with its bounding box, colour and pen width.
struct Line {
    points: Vec<Point>,
    bounds: DocRect,
    color: Color32,
    width_mm: f64,
}

struct Plot {
    bed: Size,
    lines: Vec<Line>,
    vertices: usize,
    title: String,
}

fn hex(color: Option<&str>) -> Color32 {
    let parsed = color.and_then(|c| c.strip_prefix('#')).filter(|c| c.len() == 6).and_then(|c| u32::from_str_radix(c, 16).ok());
    match parsed {
        Some(rgb) => Color32::from_rgb((rgb >> 16) as u8, (rgb >> 8) as u8, rgb as u8),
        None => Color32::from_rgb(0x26, 0x24, 0x1f),
    }
}

fn fetch(url: &str, copies: usize) -> Result<Plot, String> {
    let endpoint = format!("{url}/api/compose/resolved?stats=false");
    let body = ureq::get(&endpoint).call().map_err(|e| format!("GET {endpoint}: {e}"))?.into_string().map_err(|e| e.to_string())?;
    let resolved: Resolved = serde_json::from_str(&body).map_err(|e| format!("parse: {e}"))?;
    let mut lines = Vec::new();
    let mut names = Vec::new();
    for layer in resolved.layers.iter().filter(|layer| layer.visible) {
        names.push(layer.name.clone());
        let color = hex(layer.color.as_deref());
        let width_mm = layer.line_diameter_mm.unwrap_or(0.3);
        for path in layer.paths.iter().filter(|path| path.points.len() > 1) {
            // Copies are laid out on a grid of small offsets so they neither coincide nor leave the bed by much.
            for copy in 0..copies {
                let (dx, dy) = ((copy % 16) as f64 * 0.37, (copy / 16) as f64 * 0.37);
                let points: Vec<Point> = path.points.iter().map(|p| Point::new(p[0] + dx, p[1] + dy)).collect();
                let bounds = points.iter().fold(DocRect::from_points(points[0], points[0]), |acc, p| acc.union_pt(*p));
                lines.push(Line { points, bounds, color, width_mm });
            }
        }
    }
    let vertices = lines.iter().map(|line| line.points.len()).sum();
    Ok(Plot { bed: Size::new(resolved.bed.width, resolved.bed.height), lines, vertices, title: names.join(", ") })
}

struct State {
    plot: Plot,
    view: CanvasView,
    hand: HandTool,
    momentary: Momentary,
    cull: bool,
    /// Rolling frame statistics: (window start, frames, summed build seconds, drawn lines, drawn vertices).
    window: (Instant, u32, f64, usize, usize),
    last: Instant,
    report: String,
}

struct Spike {
    state: State,
    env: RootEnv,
}

impl ShellApp for Spike {
    fn frame_input(&mut self) -> FrameInput {
        FrameInput::new(self.env.clone())
    }

    fn ui(&mut self, ui: &mut Ui) {
        AppShell::new(WindowKey::main()).body_label("Plot").body(body).show(ui, &mut self.state);
        // Repaint continuously so the frame rate measures the canvas, not egui's idle.
        ui.ctx().request_repaint();
    }
}

fn body(ui: &mut Ui, _: &mut BodyCx<'_>, state: &mut State) {
    let State { plot, view, hand, momentary, cull, window, last, report } = state;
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
        for line in plot.lines.iter().filter(|line| !*cull || line.bounds.overlaps(shown)) {
            let points: Vec<Pos2> = line.points.iter().map(|p| space.view.to_screen(*p)).collect();
            let width = ((line.width_mm * space.view.zoom) as f32).max(1.0 / space.pixels_per_point);
            drawn_lines += 1;
            drawn_vertices += points.len();
            shapes.push(Shape::line(points, Stroke::new(width, line.color)));
        }
        space.paint_picture(ui.ctx(), shapes);
        built = start.elapsed().as_secs_f64();
        ui.painter().text(
            body.rect.left_top() + egui::vec2(12.0, 12.0),
            egui::Align2::LEFT_TOP,
            report.as_str(),
            egui::FontId::monospace(12.0),
            Color32::from_rgb(0xaf, 0x30, 0x29),
        );
    });
    if let Some(next) = reported {
        *view = next;
    }
    let now = Instant::now();
    *last = now;
    window.1 += 1;
    window.2 += built;
    (window.3, window.4) = (drawn_lines, drawn_vertices);
    let elapsed = now.duration_since(window.0).as_secs_f64();
    if elapsed >= 1.0 {
        let frames = f64::from(window.1);
        *report = format!(
            "{}\n{} lines / {} vertices loaded; drawn {} / {}\n{:.1} fps ({:.2} ms/frame), shape build {:.2} ms, zoom {:.2} pt/mm",
            plot.title,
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

fn main() -> eframe::Result {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let value = |flag: &str| args.iter().position(|arg| arg == flag).and_then(|at| args.get(at + 1)).cloned();
    let url = value("--url").unwrap_or_else(|| "http://127.0.0.1:29872".to_owned());
    let copies = value("--copies").and_then(|n| n.parse().ok()).unwrap_or(1usize).max(1);
    let cull = !args.iter().any(|arg| arg == "--no-cull");
    let plot = match fetch(&url, copies) {
        Ok(plot) => plot,
        Err(error) => {
            eprintln!("could not load a plot from {url}: {error}");
            std::process::exit(2);
        }
    };
    println!("loaded {:?}: {} lines, {} vertices, bed {} x {} mm", plot.title, plot.lines.len(), plot.vertices, plot.bed.width, plot.bed.height);
    let spec = AppSpec::new("axibridge-ui-spike", "axibridge native spike", Defaults::new([1280.0, 800.0], [640.0, 480.0]));
    run(spec, move |_| {
        let options = NavigationOptions::default();
        let center = Point::new(plot.bed.width / 2.0, plot.bed.height / 2.0);
        let now = Instant::now();
        Spike {
            state: State {
                plot,
                view: CanvasView::new(egui::Rect::NOTHING, center, 1.0),
                hand: HandTool::new(options),
                momentary: Momentary::new(options),
                cull,
                window: (now, 0, 0.0, 0, 0),
                last: now,
                report: String::from("measuring…"),
            },
            env: RootEnv::new(),
        }
    })
}
