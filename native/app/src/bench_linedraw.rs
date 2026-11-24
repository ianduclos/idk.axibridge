//! The Linedraw bench (`docs/LINEDRAW.md`; the web's `static/js/linedraw_bench.js`, `linedraw_regions.js` and
//! `linedraw_detail_regions.js`): an instrument inside the generic bench for both Linedraw generators.
//!
//! - **Linedraw (sketch)** (`linedraw`) draws in Rust (`axibridge_engine`'s bit-identical port), on the bench's thread,
//!   while the dials move. The instrument adds the source image under the drawing; the dials are the generic bench's,
//!   in the groups Image, Drawing and Tone (`bench_generic.rs`). A clip (`name#`) plays and scrubs on the time axis.
//! - **Linedraw v3** (`linedraw_v3`) has no Rust port: the learned models run in Python. Its drawing is a render job
//!   through the door (`bench_engine::linedraw_job`, the web's `/api/linedraw/jobs`), cancelled cooperatively when a
//!   newer try supersedes it; Analyse is an analysis job (faces detected, identities taken). The guides are edited on
//!   the stage, over the source image, in its own normalised coordinates: face regions (ellipses: drag inside to move,
//!   the corner dot to resize, drag on the image to make one), people and detail regions (polygons: drag inside to
//!   move, a vertex to reshape it, drag on the image for a rectangle, or Draw outline and click its points). Delete
//!   removes the selected guide; Edit › Undo and Redo walk the guides' own history while the bench is open, without
//!   touching the document's. As in the web bench, adding a guide or starting an outline turns automatic redraw off
//!   (each guide asks the models for new crops); Redraw draws on demand.

use super::instrument::{Asked, At, Instrument};
use craft::ui::buttons::Button;
use craft::ui::choice::Checkbox;
use craft::ui::contract::{Bind, Props as _, Show as _};
use craft::ui::display::{Shade, Text};
use craft::ui::patterns::form_dialogs::{DialogFields, FieldValue, Param, ParamKind, ParamRows};
use craft::ui::runtime::env::Label;
use craft::ui::sections::{HeaderStrength, TitleRow};
use egui::{Color32, Pos2, Rect, Stroke, Ui, vec2};
use serde_json::{Value, json};
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::mpsc::{Receiver, channel};
use std::time::Instant;

/// Which guides the stage edits.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Mode {
    Faces,
    People,
    Details,
}

impl Mode {
    fn key(self) -> &'static str {
        match self {
            Mode::Faces => "faces",
            Mode::People => "people",
            Mode::Details => "details",
        }
    }
    /// The recipe's list this mode edits.
    fn list(self) -> &'static str {
        match self {
            Mode::Faces => "faces",
            Mode::People => "people",
            Mode::Details => "detail_regions",
        }
    }
}

const CATEGORIES: [(&str, &str); 4] = [("hands_feet", "Hands and feet"), ("clothing", "Clothing"), ("hair", "Hair"), ("body", "Body")];
const COMPONENTS: [(&str, &str); 3] = [("contours", "Contours"), ("form", "Form shading"), ("cores", "Dark cores")];
const GUIDE_KEYS: [&str; 5] = ["faces", "people", "detail_regions", "detail_categories", "ink_components"];
/// A drag shorter than this (in normalised image units) makes no new guide.
const MIN_NEW: f64 = 0.02;
const HANDLE_PX: f32 = 9.0;

/// What a drag on the stage does.
#[derive(Clone, Debug)]
enum Drag {
    /// Moves guide `i` of the mode's list.
    Move(usize),
    /// Resizes face `i` by its corner dot.
    Resize(usize),
    /// Moves vertex `v` of polygon `i`.
    Vertex(usize, usize),
    /// A new guide from the drag's box.
    Create,
}

struct Gesture {
    drag: Drag,
    start: [f64; 2],
    /// The guides when the drag began (its undo step, and what each move is measured from).
    before: Value,
}

/// How the source image lies on the bed: its pixel size, the rotation, and where a kept layer's drawing goes.
#[derive(Clone, Copy, Debug)]
struct Frame {
    w: f64,
    h: f64,
    rot: i64,
    /// Millimetres per source pixel, and the placement (scale and offset) of the drawing on the bed.
    mm: f64,
    s: f64,
    dx: f64,
    dy: f64,
}

impl Frame {
    /// Normalised source coordinates to the bed (mm), through the generator's rotation (clockwise on paper,
    /// `engine.rotate_points`) and the drawing's placement.
    fn bed(&self, uv: [f64; 2]) -> [f64; 2] {
        let (x, y) = (uv[0] * self.w, uv[1] * self.h);
        let (px, py) = match self.rot {
            90 => (self.h - y, x),
            180 => (self.w - x, self.h - y),
            270 => (y, self.w - x),
            _ => (x, y),
        };
        [self.dx + self.s * self.mm * px, self.dy + self.s * self.mm * py]
    }
    fn uv(&self, bed: [f64; 2]) -> [f64; 2] {
        let k = self.s * self.mm;
        let (px, py) = ((bed[0] - self.dx) / k, (bed[1] - self.dy) / k);
        let (x, y) = match self.rot {
            90 => (py, self.h - px),
            180 => (self.w - px, self.h - py),
            270 => (self.w - py, px),
            _ => (px, py),
        };
        [x / self.w, y / self.h]
    }
}

fn to_screen(paper: Rect, bed: [f64; 2]) -> Pos2 {
    let k = paper.width() as f64 / super::engine::BED.0;
    paper.min + vec2((bed[0] * k) as f32, (bed[1] * k) as f32)
}

fn to_bed(paper: Rect, p: Pos2) -> [f64; 2] {
    let k = paper.width() as f64 / super::engine::BED.0;
    [(p.x - paper.min.x) as f64 / k, (p.y - paper.min.y) as f64 / k]
}

fn f(v: &Value, k: &str) -> f64 {
    v.get(k).and_then(Value::as_f64).unwrap_or(0.0)
}

fn round4(v: f64) -> f64 {
    (v * 10_000.0).round() / 10_000.0
}

fn points(v: &Value) -> Vec<[f64; 2]> {
    v.get("polygon").and_then(Value::as_array).into_iter().flatten().filter_map(|p| Some([p.get(0)?.as_f64()?, p.get(1)?.as_f64()?])).collect()
}

fn polygon_json(pts: &[[f64; 2]]) -> Value {
    Value::Array(pts.iter().map(|p| json!([round4(p[0].clamp(0.0, 1.0)), round4(p[1].clamp(0.0, 1.0))])).collect())
}

fn inside(pts: &[[f64; 2]], q: [f64; 2]) -> bool {
    let mut hit = false;
    let n = pts.len();
    for i in 0..n {
        let (a, b) = (pts[i], pts[(i + n - 1) % n]);
        if (a[1] > q[1]) != (b[1] > q[1]) && q[0] < (b[0] - a[0]) * (q[1] - a[1]) / (b[1] - a[1]) + a[0] {
            hit = !hit;
        }
    }
    hit
}

/// A simple polygon with positive area (the recipe's `valid_outline`, shapely's test in Python): no two edges that do
/// not share a corner cross.
pub fn simple(pts: &[[f64; 2]]) -> bool {
    let n = pts.len();
    if n < 3 {
        return false;
    }
    let area: f64 = (0..n).map(|i| pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1]).sum::<f64>() / 2.0;
    if area.abs() <= 1e-8 {
        return false;
    }
    let cross = |o: [f64; 2], a: [f64; 2], b: [f64; 2]| (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
    for i in 0..n {
        for j in i + 1..n {
            if j == i + 1 || (i == 0 && j == n - 1) {
                continue;
            }
            let (a, b, c, d) = (pts[i], pts[(i + 1) % n], pts[j], pts[(j + 1) % n]);
            let (d1, d2, d3, d4) = (cross(c, d, a), cross(c, d, b), cross(a, b, c), cross(a, b, d));
            if ((d1 > 0.0) != (d2 > 0.0)) && ((d3 > 0.0) != (d4 > 0.0)) {
                return false;
            }
        }
    }
    true
}

/// A fresh guide id (the recipe's ids are opaque strings of at most 64 characters).
fn new_id(kind: &str) -> String {
    static N: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(1);
    let t = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |d| d.as_micros() as u64);
    format!("{kind}-{t:x}-{}", N.fetch_add(1, Ordering::Relaxed))
}

fn guides(recipe: &Value) -> Value {
    let mut g = serde_json::Map::new();
    for k in GUIDE_KEYS {
        g.insert(k.into(), recipe.get(k).cloned().unwrap_or(Value::Null));
    }
    Value::Object(g)
}

fn with_guides(recipe: &Value, g: &Value) -> Value {
    let mut r = recipe.clone();
    for k in GUIDE_KEYS {
        if let Some(v) = g.get(k).filter(|v| !v.is_null()) {
            r[k] = v.clone();
        }
    }
    r
}

fn list<'a>(g: &'a Value, key: &str) -> &'a [Value] {
    g.get(key).and_then(Value::as_array).map_or(&[], Vec::as_slice)
}

/// An analysis on its own thread.
struct Task {
    since: Instant,
    stop: Arc<AtomicBool>,
    rx: Receiver<Result<Value, String>>,
}

/// The source image as a texture, for the name (a frame resolved) it was made of.
struct Picture {
    name: String,
    size: [f64; 2],
    texture: Option<egui::TextureHandle>,
}

pub struct Linedraw {
    v3: bool,
    module: String,
    show_image: bool,
    mode: Mode,
    /// The selected guide of each mode.
    sel: [Option<usize>; 3],
    /// The outline being drawn by clicks (normalised points), and which guide it is for.
    outline: Option<Vec<[f64; 2]>>,
    gesture: Option<Gesture>,
    /// The guides shown while a drag is under way (sent when it ends).
    live: Option<Value>,
    undo: Vec<Value>,
    redo: Vec<Value>,
    auto: bool,
    task: Option<Task>,
    status: Option<Value>,
    status_rx: Option<Receiver<Result<Value, String>>>,
    note: Option<String>,
    picture: Option<Picture>,
    /// The image and frame the guides belong to (another one resets them, as in the web bench), and the style seen.
    seen: Option<(String, f64)>,
    style: String,
    paper: Option<Rect>,
    fields: DialogFields,
    /// Where the guides were drawn on the last pass (`ui.inspect`): screen points.
    drawn: Value,
}

impl Linedraw {
    pub fn new(module: &str, recipe: &Value) -> Linedraw {
        let v3 = module == "linedraw_v3";
        let style = recipe.get("style").and_then(Value::as_str).unwrap_or("").to_owned();
        Linedraw {
            v3,
            module: module.to_owned(),
            show_image: v3,
            mode: if style == "regional_form" { Mode::Details } else { Mode::Faces },
            sel: [None; 3],
            outline: None,
            gesture: None,
            live: None,
            undo: Vec::new(),
            redo: Vec::new(),
            auto: true,
            task: None,
            status: None,
            status_rx: None,
            note: None,
            picture: None,
            seen: None,
            style,
            paper: None,
            fields: DialogFields::new(),
            drawn: Value::Null,
        }
    }

    /// Whether people or detail regions exist (drawn faintly under faces only then).
    fn regional_guides(g: &Value) -> bool {
        !list(g, "people").is_empty() || !list(g, "detail_regions").is_empty()
    }

    fn mi(&self) -> usize {
        self.mode as usize
    }

    fn regional(recipe: &Value) -> bool {
        recipe.get("style").and_then(Value::as_str) == Some("regional_form")
    }

    /// The guides shown now: the drag's, else the recipe's.
    fn shown(&self, recipe: &Value) -> Value {
        self.live.clone().unwrap_or_else(|| guides(recipe))
    }

    /// An edit of the guides: one step of the bench's own history, the current try changed in place.
    fn commit(&mut self, recipe: &Value, before: Value, after: Value) -> Asked {
        if before == after {
            return Asked::Nothing;
        }
        self.undo.push(before);
        if self.undo.len() > 100 {
            self.undo.remove(0);
        }
        self.redo.clear();
        Asked::Edited(with_guides(recipe, &after))
    }

    fn pause(&mut self) {
        if self.auto {
            self.auto = false;
            self.note = Some("automatic redraw is off while guides are added; Redraw when ready".into());
        }
    }

    /// A person owning the whole frame, linked to the only face when there is one face no one owns (web `addPerson`).
    fn person(g: &Value) -> Value {
        let faces = list(g, "faces");
        let people = list(g, "people");
        let only = (faces.len() == 1 && !people.iter().any(|p| p.get("face_id") == faces[0].get("id"))).then(|| faces[0].get("id").cloned()).flatten();
        json!({"id": new_id("person"), "face_id": only.unwrap_or(json!("")), "polygon": [[0, 0], [1, 0], [1, 1], [0, 1]]})
    }

    /// The image the recipe draws now (a sequence's frame resolved), decoded once into a texture.
    fn picture(&mut self, ctx: &egui::Context, recipe: &Value) -> Option<&Picture> {
        let name = recipe.get("image").and_then(Value::as_str).filter(|s| !s.is_empty())?;
        let store = axibridge_engine::image::assets::store();
        let resolved = store.resolve_frame(name, f(recipe, "frame"));
        if self.picture.as_ref().is_none_or(|p| p.name != resolved) {
            let decoded = store.bytes(&resolved).ok().flatten().and_then(|b| axibridge_engine::image::decode::open(&b).ok());
            self.picture = Some(match decoded {
                Some(img) => {
                    use axibridge_engine::image::Mode as M;
                    let step = (img.w.max(img.h) / 1024).max(1);
                    let (w, h) = (img.w.div_ceil(step), img.h.div_ceil(step));
                    let bands = img.mode.bands();
                    let mut px = Vec::with_capacity(w * h);
                    for y in 0..h {
                        for x in 0..w {
                            let at = ((y * step).min(img.h - 1) * img.w + (x * step).min(img.w - 1)) * bands;
                            let d = &img.data[at..at + bands];
                            px.push(match img.mode {
                                M::L | M::LA => Color32::from_gray(d[0]),
                                M::RGB | M::RGBA => Color32::from_rgb(d[0], d[1], d[2]),
                            });
                        }
                    }
                    let tex = ctx.load_texture(format!("linedraw-source-{resolved}"), egui::ColorImage { size: [w, h], source_size: vec2(w as f32, h as f32), pixels: px }, egui::TextureOptions::LINEAR);
                    Picture { name: resolved, size: [img.w as f64, img.h as f64], texture: Some(tex) }
                }
                None => Picture { name: resolved, size: [0.0, 0.0], texture: None },
            });
        }
        self.picture.as_ref().filter(|p| p.size[0] > 0.0)
    }

    /// Where the source lies on the bed for `recipe`, as the drawing is placed (`bench_engine::placement`).
    fn frame(&self, recipe: &Value) -> Option<Frame> {
        let p = self.picture.as_ref().filter(|p| p.size[0] > 0.0)?;
        let rot = recipe.get("rotate").and_then(Value::as_i64).unwrap_or(0);
        let (pw, ph) = if matches!(rot, 90 | 270) { (p.size[1], p.size[0]) } else { (p.size[0], p.size[1]) };
        let width = recipe.get("width").and_then(Value::as_f64).unwrap_or(150.0);
        let height = width * ph / pw;
        let (s, dx, dy) = super::engine::placement(&self.module, recipe, Some(width), Some(height));
        Some(Frame { w: p.size[0], h: p.size[1], rot, mm: width / pw, s, dx, dy })
    }

    fn start_status(&mut self, ctx: &egui::Context) {
        if !self.v3 || self.status.is_some() || self.status_rx.is_some() {
            return;
        }
        let (tx, rx) = channel();
        let ctx = ctx.clone();
        let _ = std::thread::Builder::new().name("axibridge-linedraw-status".into()).spawn(move || {
            let _ = tx.send(axibridge_document::door::linedraw("status", &json!({}), None));
            ctx.request_repaint();
        });
        self.status_rx = Some(rx);
    }

    fn analyse(&mut self, ctx: &egui::Context, recipe: &Value) {
        let (tx, rx) = channel();
        let stop = Arc::new(AtomicBool::new(false));
        let (ctx, recipe, flag) = (ctx.clone(), recipe.clone(), stop.clone());
        let _ = std::thread::Builder::new().name("axibridge-linedraw-analyse".into()).spawn(move || {
            let _ = tx.send(super::engine::linedraw_job("analyze", &recipe, &|| flag.load(Ordering::SeqCst)));
            ctx.request_repaint();
            ctx.send_viewport_cmd(egui::ViewportCommand::RequestPaintWhileHidden);
        });
        self.task = Some(Task { since: Instant::now(), stop, rx });
        self.note = None;
    }

    /// Paints the guides of the mode shown, and records where (for `ui.inspect`).
    fn paint_guides(&mut self, ui: &Ui, paper: Rect, fr: &Frame, g: &Value) {
        let painter = ui.painter_at(paper);
        let accent = ui.visuals().selection.bg_fill;
        let ink = Color32::from_rgb(0xD0, 0xA2, 0x15);
        let scr = |uv: [f64; 2]| to_screen(paper, fr.bed(uv));
        let mut out = json!({"faces": [], "polygons": [], "outline": []});
        let sel = self.sel[self.mi()];
        // The other modes' guides, faint, for reference (only the mode shown is edited).
        let faint = Stroke::new(1.0, Color32::from_gray(120).gamma_multiply(0.7));
        for m in [Mode::Faces, Mode::People, Mode::Details] {
            if m == self.mode || (m != Mode::Faces && !Self::regional_guides(g)) {
                continue;
            }
            for it in list(g, m.list()) {
                if m == Mode::Faces {
                    let (cx, cy, rx, ry) = (f(it, "cx"), f(it, "cy"), f(it, "rx"), f(it, "ry"));
                    let ring: Vec<Pos2> = (0..=48).map(|k| {
                        let t = k as f64 / 48.0 * std::f64::consts::TAU;
                        scr([cx + rx * t.cos(), cy + ry * t.sin()])
                    }).collect();
                    painter.add(egui::Shape::dashed_line(&ring, faint, 4.0, 3.0));
                } else {
                    let mut pts: Vec<Pos2> = points(it).iter().map(|p| scr(*p)).collect();
                    if let Some(first) = pts.first().copied() {
                        pts.push(first);
                    }
                    painter.add(egui::Shape::dashed_line(&pts, faint, 4.0, 3.0));
                }
            }
        }
        if self.mode == Mode::Faces {
            for (i, face) in list(g, "faces").iter().enumerate() {
                let (cx, cy, rx, ry) = (f(face, "cx"), f(face, "cy"), f(face, "rx"), f(face, "ry"));
                let on = face.get("enabled").and_then(Value::as_bool).unwrap_or(true);
                let ring: Vec<Pos2> = (0..=64).map(|k| {
                    let t = k as f64 / 64.0 * std::f64::consts::TAU;
                    scr([cx + rx * t.cos(), cy + ry * t.sin()])
                }).collect();
                let colour = if Some(i) == sel { accent } else { ink };
                let stroke = Stroke::new(if Some(i) == sel { 2.0 } else { 1.4 }, if on { colour } else { colour.gamma_multiply(0.4) });
                painter.add(egui::Shape::line(ring, stroke));
                let handle = scr([cx + rx, cy + ry]);
                if Some(i) == sel {
                    painter.circle_filled(handle, HANDLE_PX * 0.6, accent);
                }
                out["faces"].as_array_mut().map(|a| a.push(json!({"centre": [scr([cx, cy]).x, scr([cx, cy]).y], "handle": [handle.x, handle.y], "enabled": on})));
            }
        } else {
            for (i, item) in list(g, self.mode.list()).iter().enumerate() {
                let pts = points(item);
                if pts.len() < 2 {
                    continue;
                }
                let on = item.get("enabled").and_then(Value::as_bool).unwrap_or(true);
                let colour = if Some(i) == sel { accent } else if self.mode == Mode::People { Color32::from_rgb(0x87, 0x9A, 0x39) } else { ink };
                let screen: Vec<Pos2> = pts.iter().map(|p| scr(*p)).collect();
                painter.add(egui::Shape::closed_line(screen.clone(), Stroke::new(if Some(i) == sel { 2.0 } else { 1.4 }, if on { colour } else { colour.gamma_multiply(0.4) })));
                if Some(i) == sel {
                    for p in &screen {
                        painter.circle_filled(*p, HANDLE_PX * 0.5, accent);
                    }
                }
                out["polygons"].as_array_mut().map(|a| a.push(Value::Array(screen.iter().map(|p| json!([p.x, p.y])).collect())));
            }
        }
        if let Some(o) = &self.outline {
            let screen: Vec<Pos2> = o.iter().map(|p| scr(*p)).collect();
            painter.add(egui::Shape::line(screen.clone(), Stroke::new(1.6, accent)));
            for p in &screen {
                painter.circle_filled(*p, 3.0, accent);
            }
            out["outline"] = Value::Array(screen.iter().map(|p| json!([p.x, p.y])).collect());
        }
        self.drawn = out;
    }

    /// Which guide is under `uv` (screen point `at` for the handles): the selected one's handles first, then the
    /// topmost guide.
    fn hit(&self, g: &Value, fr: &Frame, paper: Rect, uv: [f64; 2], at: Pos2) -> Option<Drag> {
        let near = |q: [f64; 2]| to_screen(paper, fr.bed(q)).distance(at) <= HANDLE_PX;
        let items = list(g, self.mode.list());
        if let Some(i) = self.sel[self.mi()].filter(|i| *i < items.len()) {
            let it = &items[i];
            if self.mode == Mode::Faces {
                if near([f(it, "cx") + f(it, "rx"), f(it, "cy") + f(it, "ry")]) {
                    return Some(Drag::Resize(i));
                }
            } else if let Some(v) = points(it).iter().position(|p| near(*p)) {
                return Some(Drag::Vertex(i, v));
            }
        }
        for (i, it) in items.iter().enumerate().rev() {
            let hit = if self.mode == Mode::Faces {
                let (rx, ry) = (f(it, "rx").max(1e-6), f(it, "ry").max(1e-6));
                ((uv[0] - f(it, "cx")) / rx).powi(2) + ((uv[1] - f(it, "cy")) / ry).powi(2) <= 1.0
            } else {
                inside(&points(it), uv)
            };
            if hit {
                return Some(Drag::Move(i));
            }
        }
        None
    }

    /// The guides `before` with drag `d` applied from `start` to `uv`.
    fn dragged(&self, before: &Value, d: &Drag, start: [f64; 2], uv: [f64; 2]) -> Value {
        let mut g = before.clone();
        let key = self.mode.list();
        let (du, dv) = (uv[0] - start[0], uv[1] - start[1]);
        match d {
            Drag::Move(i) if self.mode == Mode::Faces => {
                let it = &mut g[key][*i];
                it["cx"] = json!(round4((f(&before[key][*i], "cx") + du).clamp(0.0, 1.0)));
                it["cy"] = json!(round4((f(&before[key][*i], "cy") + dv).clamp(0.0, 1.0)));
                it["origin"] = json!("manual");
            }
            Drag::Resize(i) => {
                let it = &mut g[key][*i];
                it["rx"] = json!(round4((uv[0] - f(&before[key][*i], "cx")).abs().clamp(0.005, 0.5)));
                it["ry"] = json!(round4((uv[1] - f(&before[key][*i], "cy")).abs().clamp(0.005, 0.5)));
                it["origin"] = json!("manual");
            }
            Drag::Move(i) => {
                let pts = points(&before[key][*i]);
                let (lo_x, hi_x) = pts.iter().fold((1.0f64, 0.0f64), |(a, b), p| (a.min(p[0]), b.max(p[0])));
                let (lo_y, hi_y) = pts.iter().fold((1.0f64, 0.0f64), |(a, b), p| (a.min(p[1]), b.max(p[1])));
                let (du, dv) = (du.clamp(-lo_x, 1.0 - hi_x), dv.clamp(-lo_y, 1.0 - hi_y));
                g[key][*i]["polygon"] = polygon_json(&pts.iter().map(|p| [p[0] + du, p[1] + dv]).collect::<Vec<_>>());
            }
            Drag::Vertex(i, v) => {
                let mut pts = points(&before[key][*i]);
                if let Some(p) = pts.get_mut(*v) {
                    *p = [uv[0].clamp(0.0, 1.0), uv[1].clamp(0.0, 1.0)];
                }
                g[key][*i]["polygon"] = polygon_json(&pts);
            }
            Drag::Create => {
                let (a, b) = ([start[0].min(uv[0]).clamp(0.0, 1.0), start[1].min(uv[1]).clamp(0.0, 1.0)], [start[0].max(uv[0]).clamp(0.0, 1.0), start[1].max(uv[1]).clamp(0.0, 1.0)]);
                let new = match self.mode {
                    Mode::Faces => json!({"id": "new", "cx": round4((a[0] + b[0]) / 2.0), "cy": round4((a[1] + b[1]) / 2.0),
                                          "rx": round4(((b[0] - a[0]) / 2.0).clamp(0.005, 0.5)), "ry": round4(((b[1] - a[1]) / 2.0).clamp(0.005, 0.5)),
                                          "enabled": true, "origin": "manual"}),
                    _ => json!({"id": "new", "polygon": polygon_json(&[a, [b[0], a[1]], b, [a[0], b[1]]])}),
                };
                if let Some(arr) = g[key].as_array_mut() {
                    arr.push(new);
                } else {
                    g[key] = json!([new]);
                }
            }
        }
        g
    }

    /// A new guide made from `g` (a drag's box, an outline): given its id and its mode's other fields.
    fn finish_new(&self, g: &mut Value) {
        let key = self.mode.list();
        let mut people = list(g, "people").to_vec();
        let Some(last) = g[key].as_array_mut().and_then(|a| a.last_mut()) else { return };
        match self.mode {
            Mode::Faces => last["id"] = json!(new_id("face")),
            Mode::People => {
                last["id"] = json!(new_id("person"));
                last["face_id"] = json!("");
            }
            Mode::Details => {
                last["id"] = json!(new_id("detail"));
                last["category"] = json!("hands_feet");
                last["exclude_polygons"] = json!([]);
                last["enabled"] = json!(true);
                if people.is_empty() {
                    people.push(Self::person(g));
                }
            }
        }
        if self.mode == Mode::Details {
            let owner = self.sel[Mode::People as usize].and_then(|i| people.get(i)).or(people.first()).and_then(|p| p.get("id")).cloned().unwrap_or(json!("person-1"));
            if let Some(last) = g["detail_regions"].as_array_mut().and_then(|a| a.last_mut()) {
                last["person_id"] = owner;
            }
            g["people"] = Value::Array(people);
        }
    }

    /// Deletes the selected guide of the mode shown (a face unlinks its person; a person takes its details with it).
    fn delete_selected(&mut self, recipe: &Value) -> Asked {
        let before = guides(recipe);
        let key = self.mode.list();
        let Some(i) = self.sel[self.mi()].filter(|i| *i < list(&before, key).len()) else { return Asked::Nothing };
        let mut g = before.clone();
        let removed = g[key].as_array_mut().map(|a| a.remove(i)).unwrap_or(Value::Null);
        match self.mode {
            Mode::Faces => {
                for p in g["people"].as_array_mut().into_iter().flatten() {
                    if p.get("face_id") == removed.get("id") {
                        p["face_id"] = json!("");
                    }
                }
            }
            Mode::People => {
                if let Some(d) = g["detail_regions"].as_array_mut() {
                    d.retain(|r| r.get("person_id") != removed.get("id"));
                }
            }
            Mode::Details => {}
        }
        let n = list(&g, key).len();
        self.sel[self.mi()] = if n == 0 { None } else { Some(i.min(n - 1)) };
        self.note = None;
        self.commit(recipe, before, g)
    }

    fn finish_outline(&mut self, recipe: &Value) -> Asked {
        let Some(o) = self.outline.clone() else { return Asked::Nothing };
        if o.len() < 3 {
            self.note = Some("an outline needs at least three points".into());
            return Asked::Nothing;
        }
        if !simple(&o) {
            self.note = Some("the outline crosses itself; draw it again".into());
            self.outline = None;
            return Asked::Nothing;
        }
        self.outline = None;
        let before = guides(recipe);
        let mut g = before.clone();
        let key = self.mode.list();
        match self.sel[self.mi()].filter(|i| *i < list(&g, key).len()) {
            // Draw outline reshapes the selected guide, as the web bench's polygon does.
            Some(i) => g[key][i]["polygon"] = polygon_json(&o),
            None => {
                let new = json!({"id": "new", "polygon": polygon_json(&o)});
                match g[key].as_array_mut() {
                    Some(a) => a.push(new),
                    None => g[key] = json!([new]),
                }
                self.finish_new(&mut g);
                self.sel[self.mi()] = Some(list(&g, key).len() - 1);
            }
        }
        self.note = None;
        self.commit(recipe, before, g)
    }

    /// The selected guide's own controls (the web bench's Selected face, person and detail panels).
    fn selected_rows(&mut self, ui: &mut Ui, recipe: &Value) -> Option<Value> {
        let g = guides(recipe);
        let key = self.mode.list();
        let items = list(&g, key);
        let i = self.sel[self.mi()].filter(|i| *i < items.len())?;
        let it = items[i].clone();
        let faces = list(&g, "faces");
        let people = list(&g, "people");
        let mut rows = Vec::new();
        let mut fields = std::mem::take(&mut self.fields);
        match self.mode {
            Mode::Faces => {
                rows.push(Param::new("enabled", Label::from("Include"), ParamKind::bool(true)));
                fields.set("enabled", FieldValue::Bool(it.get("enabled").and_then(Value::as_bool).unwrap_or(true)));
            }
            Mode::People => {
                let taken: Vec<&Value> = people.iter().enumerate().filter(|(j, _)| *j != i).filter_map(|(_, p)| p.get("face_id")).collect();
                let mut choices = vec![(String::new(), Label::from("Unlinked"))];
                for (j, face) in faces.iter().enumerate() {
                    let id = face.get("id").and_then(Value::as_str).unwrap_or("").to_owned();
                    if !taken.iter().any(|t| t.as_str() == Some(id.as_str())) {
                        choices.push((id, Label::from(format!("Face {}", j + 1))));
                    }
                }
                rows.push(Param::new("face_id", Label::from("Face"), ParamKind::choice(choices, None)));
                fields.set("face_id", FieldValue::Text(it.get("face_id").and_then(Value::as_str).unwrap_or("").to_owned()));
            }
            Mode::Details => {
                let owners: Vec<(String, Label)> = people.iter().enumerate().map(|(j, p)| (p.get("id").and_then(Value::as_str).unwrap_or("").to_owned(), Label::from(format!("Person {}", j + 1)))).collect();
                let owners = if owners.is_empty() { vec![("person-1".to_owned(), Label::from("Person 1"))] } else { owners };
                rows.push(Param::new("person_id", Label::from("Owner"), ParamKind::choice(owners, None)));
                rows.push(Param::new("category", Label::from("Category"), ParamKind::choice(CATEGORIES.iter().map(|(k, l)| ((*k).to_owned(), Label::from(*l))).collect(), None)));
                rows.push(Param::new("enabled", Label::from("Include"), ParamKind::bool(true)));
                fields.set("person_id", FieldValue::Text(it.get("person_id").and_then(Value::as_str).unwrap_or("person-1").to_owned()));
                fields.set("category", FieldValue::Text(it.get("category").and_then(Value::as_str).unwrap_or("clothing").to_owned()));
                fields.set("enabled", FieldValue::Bool(it.get("enabled").and_then(Value::as_bool).unwrap_or(true)));
            }
        }
        let changed = ParamRows::new(Label::from(format!("Linedraw {}", self.mode.key())), &rows, Bind::bound(&mut fields)).show(ui).changed;
        let mut out = None;
        if changed {
            let mut n = it.clone();
            for k in ["face_id", "person_id", "category"] {
                if let Some(FieldValue::Text(v)) = fields.get(k) {
                    n[k] = json!(v);
                }
            }
            if let Some(FieldValue::Bool(v)) = fields.get("enabled") {
                n["enabled"] = json!(v);
            }
            if n != it {
                let mut after = g.clone();
                after[key][i] = n;
                out = Some(after);
            }
        }
        self.fields = fields;
        out
    }
}

impl Instrument for Linedraw {
    fn tick(&mut self, ctx: &egui::Context, at: &At) -> Asked {
        self.start_status(ctx);
        if let Some(rx) = &self.status_rx
            && let Ok(got) = rx.try_recv()
        {
            self.status = Some(got.unwrap_or_else(|e| json!({"available": false, "detail": e})));
            self.status_rx = None;
        }
        let _ = self.picture(ctx, at.recipe);
        let mut asked = Asked::Nothing;
        if let Some(t) = &self.task
            && let Ok(got) = t.rx.try_recv()
        {
            self.task = None;
            match got {
                Ok(result) => {
                    // The accepted recipe: faces found (they replace the ones there, one step of the guides' history),
                    // image and model identities taken. What the job did not answer stays as it was.
                    let mut r = at.recipe.clone();
                    if let (Some(o), Some(p)) = (r.as_object_mut(), result.get("params").and_then(Value::as_object)) {
                        for (k, v) in p {
                            o.insert(k.clone(), v.clone());
                        }
                    }
                    let before = guides(at.recipe);
                    if before != guides(&r) {
                        self.undo.push(before);
                        self.redo.clear();
                    }
                    self.sel[0] = (!list(&r, "faces").is_empty()).then_some(0);
                    let found = list(&r, "faces").len();
                    let words: Vec<String> = result.get("warnings").and_then(Value::as_array).into_iter().flatten().filter_map(|w| w.as_str().map(String::from)).collect();
                    self.note = Some(format!("analysed · {found} face region{} · {}", if found == 1 { "" } else { "s" }, words.join(" ")).trim_end_matches(" · ").trim().to_owned());
                    self.seen = Some((r.get("image").and_then(Value::as_str).unwrap_or("").to_owned(), f(&r, "frame")));
                    asked = Asked::Edited(r);
                }
                Err(e) if e == axibridge_document::door::INTERRUPTED => self.note = Some("analysis cancelled; the drawing before is kept".into()),
                Err(e) => self.note = Some(format!("could not analyse: {e}")),
            }
        }
        if !self.v3 {
            return asked;
        }
        // Another image or frame: the guides belonged to the one before (the web bench resets them).
        let now = (at.recipe.get("image").and_then(Value::as_str).unwrap_or("").to_owned(), f(at.recipe, "frame"));
        match &self.seen {
            None => self.seen = Some(now),
            Some(was) if *was != now && matches!(asked, Asked::Nothing) => {
                self.seen = Some(now);
                let mut r = at.recipe.clone();
                let had = ["faces", "people", "detail_regions"].iter().any(|k| !list(at.recipe, k).is_empty());
                for k in ["faces", "people", "detail_regions"] {
                    r[k] = json!([]);
                }
                r["image_identity"] = json!("");
                r["model_identity"] = json!("");
                self.sel = [None; 3];
                self.outline = None;
                if had {
                    self.note = Some("another image: its guides start empty".into());
                }
                if r != *at.recipe {
                    let before = guides(at.recipe);
                    if before != guides(&r) {
                        self.undo.push(before);
                        self.redo.clear();
                    }
                    return Asked::Edited(r);
                }
            }
            _ => {}
        }
        // Regional face + form edits people and details; the others only faces (web `style.onchange`).
        let style = at.recipe.get("style").and_then(Value::as_str).unwrap_or("").to_owned();
        if style != self.style && matches!(asked, Asked::Nothing) {
            self.style = style;
            if Self::regional(at.recipe) {
                self.mode = Mode::Details;
                let g = guides(at.recipe);
                if list(&g, "people").is_empty() && list(&g, "faces").len() <= 1 {
                    let mut r = at.recipe.clone();
                    r["people"] = json!([Self::person(&g)]);
                    self.sel[Mode::People as usize] = Some(0);
                    return Asked::Edited(r);
                }
            } else {
                self.mode = Mode::Faces;
                self.outline = None;
            }
        }
        if self.outline.is_some() && ctx.input(|i| i.key_pressed(egui::Key::Enter)) {
            return self.finish_outline(at.recipe);
        }
        asked
    }

    fn column(&mut self, ui: &mut Ui, at: &At) -> Asked {
        let mut asked = Asked::Nothing;
        let engine = if self.v3 { "the Python door (the learned models are Python's)" } else { "Rust" };
        Text::new(format!("Drawn by {engine}")).shade(Shade::Faint).show(ui);
        let _ = Checkbox::new(Bind::bound(&mut self.show_image)).label("Show the image").tooltip("The source image under the drawing, where the drawing lies").id_salt("ld-image").show(ui);
        if !self.v3 {
            return asked;
        }
        // ---- the models and the analysis
        let status = match &self.status {
            Some(s) if s.get("available").and_then(Value::as_bool) == Some(true) => {
                let faces = if s.get("faces").and_then(Value::as_bool) == Some(true) { "face finding on" } else { "face finding not configured" };
                format!("Local models configured · {faces}")
            }
            Some(s) => s.get("detail").and_then(Value::as_str).unwrap_or("Linedraw models are not configured").to_owned(),
            None => "Asking Python about the models…".into(),
        };
        Text::new(status).shade(Shade::Faint).show(ui);
        ui.horizontal(|ui| {
            let can = self.task.is_none() && at.recipe.get("image").and_then(Value::as_str).is_some_and(|s| !s.is_empty()) && self.outline.is_none();
            if Button::new("Analyse").id_salt("ld-analyse").tooltip("Run the models on the image and find face regions (replaces the face regions)").enabled(can).show(ui).clicked() {
                self.analyse(ui.ctx(), at.recipe);
            }
            if Button::new("Redraw").id_salt("ld-redraw").tooltip("Draw the recipe now").enabled(!at.waiting && self.outline.is_none() && !at.landed).show(ui).clicked() {
                asked = Asked::Redraw;
            }
        });
        let was = self.auto;
        let _ = Checkbox::new(Bind::bound(&mut self.auto)).label("Automatic redraw").tooltip("Redraw after each change; adding a guide turns it off").id_salt("ld-auto").show(ui);
        if self.auto && !was {
            self.note = None;
            asked = Asked::Redraw;
        }
        asked
    }

    fn column_after(&mut self, ui: &mut Ui, at: &At) -> Asked {
        let mut asked = Asked::Nothing;
        if !self.v3 {
            return asked;
        }
        // ---- the drawing's components
        ui.add_space(6.0);
        let _ = TitleRow::new(Label::from("Components")).strength(HeaderStrength::Caption).show(ui);
        let comps: Vec<String> = at.recipe.get("ink_components").and_then(Value::as_array).into_iter().flatten().filter_map(|v| v.as_str().map(String::from)).collect();
        let mut picked = comps.clone();
        ui.horizontal_wrapped(|ui| {
            for (k, label) in COMPONENTS {
                let mut on = picked.iter().any(|c| c == k);
                if let Some(v) = Checkbox::new(Bind::bound(&mut on)).label(label).id_salt(("ld-comp", k)).show(ui).value().cloned() {
                    picked.retain(|c| c != k);
                    if v {
                        picked.push(k.to_owned());
                    }
                }
            }
        });
        let ordered: Vec<String> = COMPONENTS.iter().filter(|(k, _)| picked.iter().any(|c| c == k)).map(|(k, _)| (*k).to_owned()).collect();
        if ordered != comps {
            let before = guides(at.recipe);
            let mut after = before.clone();
            after["ink_components"] = json!(ordered);
            asked = self.commit(at.recipe, before, after);
        }
        // ---- the guides
        ui.add_space(6.0);
        let _ = TitleRow::new(Label::from("Guides")).strength(HeaderStrength::Caption).show(ui);
        let regional = Self::regional(at.recipe);
        if !regional && self.mode != Mode::Faces {
            // People and detail regions belong to Regional face + form (web `updateGuides`).
            self.mode = Mode::Faces;
            self.outline = None;
        }
        let modes: Vec<(String, Label)> = if regional {
            vec![("faces".into(), Label::from("Face regions")), ("people".into(), Label::from("People")), ("details".into(), Label::from("Detail regions"))]
        } else {
            vec![("faces".into(), Label::from("Face regions"))]
        };
        let mut f2 = DialogFields::new();
        f2.set("mode", FieldValue::Text(self.mode.key().into()));
        if ParamRows::new(Label::from("Linedraw guides"), &[Param::new("mode", Label::from("Edit"), ParamKind::choice(modes, None))], Bind::bound(&mut f2)).show(ui).changed
            && let Some(FieldValue::Text(m)) = f2.get("mode")
        {
            self.mode = match m.as_str() {
                "people" => Mode::People,
                "details" => Mode::Details,
                _ => Mode::Faces,
            };
            self.outline = None;
        }
        let hint = match self.mode {
            Mode::Faces => "Drag on the image to add a face region; drag one to move it, its dot to resize it. Regions ask for detail, not landmarks.",
            Mode::People => "Each person owns its detail regions and allowance. Drag on the image for a rectangle, or Draw outline and click its points.",
            Mode::Details => "Detail regions ask for hands, clothing, hair or body detail. Drag a region or a vertex; Delete removes the selected one.",
        };
        Text::new(hint).shade(Shade::Faint).show(ui);
        let g = guides(at.recipe);
        let items = list(&g, self.mode.list());
        let what = match self.mode {
            Mode::Faces => "face",
            Mode::People => "person",
            Mode::Details => "detail",
        };
        let sel = self.sel[self.mi()].filter(|i| *i < items.len());
        Text::new(match sel {
            Some(i) => format!("{} {what} guide{} · {} {} selected", items.len(), if items.len() == 1 { "" } else { "s" }, capital(what), i + 1),
            None => format!("{} {what} guide{}", items.len(), if items.len() == 1 { "" } else { "s" }),
        })
        .shade(Shade::Muted)
        .show(ui);
        ui.horizontal_wrapped(|ui| {
            if Button::new(format!("Previous {what}")).id_salt("ld-prev").enabled(items.len() > 1).show(ui).clicked() {
                self.sel[self.mi()] = Some(sel.map_or(0, |i| (i + items.len() - 1) % items.len()));
            }
            if Button::new(format!("Next {what}")).id_salt("ld-next").enabled(!items.is_empty()).show(ui).clicked() {
                self.sel[self.mi()] = Some(sel.map_or(0, |i| (i + 1) % items.len()));
            }
        });
        ui.horizontal_wrapped(|ui| {
            let busy = self.task.is_some();
            if Button::new(format!("Add {what}")).id_salt("ld-add").enabled(!busy && self.outline.is_none()).show(ui).clicked() {
                let before = g.clone();
                let mut after = g.clone();
                let new = match self.mode {
                    Mode::Faces => json!({"id": "new", "cx": 0.5, "cy": 0.3, "rx": 0.1, "ry": 0.15, "enabled": true, "origin": "manual"}),
                    Mode::People => Self::person(&g),
                    Mode::Details => json!({"id": "new", "polygon": [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]]}),
                };
                let person = self.mode == Mode::People;
                match after[self.mode.list()].as_array_mut() {
                    Some(a) => a.push(new),
                    None => after[self.mode.list()] = json!([new]),
                }
                if !person {
                    self.finish_new(&mut after);
                }
                self.sel[self.mi()] = Some(list(&after, self.mode.list()).len() - 1);
                self.pause();
                asked = self.commit(at.recipe, before, after);
            }
            if Button::new(format!("Delete {what}")).id_salt("ld-delete").enabled(!busy && sel.is_some()).show(ui).clicked() {
                asked = self.delete_selected(at.recipe);
            }
            if self.mode != Mode::Faces {
                match &self.outline {
                    None => {
                        let label = if sel.is_some() { "Redraw outline" } else { "Draw outline" };
                        if Button::new(label).id_salt("ld-outline").tooltip("Click the outline's points on the image, then Finish (or Enter)").enabled(!busy).show(ui).clicked() {
                            self.outline = Some(Vec::new());
                            self.pause();
                            self.note = Some("click the outline's points on the image, then Finish outline or Enter; Escape stops".into());
                        }
                    }
                    Some(o) => {
                        let n = o.len();
                        if Button::new("Finish outline").id_salt("ld-finish").enabled(n >= 3).show(ui).clicked() {
                            asked = self.finish_outline(at.recipe);
                        }
                    }
                }
            }
        });
        ui.horizontal(|ui| {
            if Button::new("Undo").id_salt("ld-undo").tooltip("The guides as they were (Command-Z)").enabled(!self.undo.is_empty()).show(ui).clicked()
                && let Some(a) = self.undo(at)
            {
                asked = a;
            }
            if Button::new("Redo").id_salt("ld-redo").tooltip("Command-Shift-Z").enabled(!self.redo.is_empty()).show(ui).clicked()
                && let Some(a) = self.redo(at)
            {
                asked = a;
            }
        });
        if let Some(after) = self.selected_rows(ui, at.recipe) {
            if self.mode == Mode::People {
                let fid = after["people"][self.sel[1].unwrap_or(0)].get("face_id").cloned();
                if fid.as_ref().and_then(Value::as_str).is_some_and(|s| !s.is_empty())
                    && list(&g, "people").iter().enumerate().any(|(j, p)| Some(j) != self.sel[1] && p.get("face_id") == fid.as_ref())
                {
                    self.note = Some("that face is already another person's".into());
                } else {
                    asked = self.commit(at.recipe, g.clone(), after);
                }
            } else {
                asked = self.commit(at.recipe, g.clone(), after);
            }
        }
        if regional {
            ui.add_space(4.0);
            Text::new("Detail categories").shade(Shade::Muted).show(ui);
            let cats: Vec<String> = at.recipe.get("detail_categories").and_then(Value::as_array).into_iter().flatten().filter_map(|v| v.as_str().map(String::from)).collect();
            let mut picked = cats.clone();
            ui.horizontal_wrapped(|ui| {
                for (k, label) in CATEGORIES {
                    let mut on = picked.iter().any(|c| c == k);
                    if let Some(v) = Checkbox::new(Bind::bound(&mut on)).label(label).id_salt(("ld-cat", k)).show(ui).value().cloned() {
                        picked.retain(|c| c != k);
                        if v {
                            picked.push(k.to_owned());
                        }
                    }
                }
            });
            let ordered: Vec<String> = CATEGORIES.iter().filter(|(k, _)| picked.iter().any(|c| c == k)).map(|(k, _)| (*k).to_owned()).collect();
            if ordered != cats {
                let before = guides(at.recipe);
                let mut after = before.clone();
                after["detail_categories"] = json!(ordered);
                asked = self.commit(at.recipe, before, after);
            }
        }
        if let Some(n) = &self.note {
            Text::new(n.clone()).shade(Shade::Muted).show(ui);
        }
        ui.add_space(4.0);
        asked
    }

    fn underlay(&mut self, ui: &mut Ui, paper: Rect, at: &At) {
        self.paper = Some(paper);
        if !self.show_image {
            return;
        }
        let Some(fr) = self.frame(at.recipe) else { return };
        let Some(tex) = self.picture.as_ref().and_then(|p| p.texture.as_ref()).map(|t| t.id()) else { return };
        let corners = [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]];
        let mut mesh = egui::Mesh::with_texture(tex);
        // Faint, so the drawing reads over it: the paper's colour shows through.
        let tint = Color32::from_white_alpha(if self.v3 { 72 } else { 56 });
        for c in corners {
            mesh.vertices.push(egui::epaint::Vertex { pos: to_screen(paper, fr.bed(c)), uv: Pos2::new(c[0] as f32, c[1] as f32), color: tint });
        }
        mesh.indices.extend([0, 1, 2, 0, 2, 3]);
        ui.painter_at(paper).add(egui::Shape::mesh(mesh));
    }

    fn stage(&mut self, ui: &mut Ui, paper: Rect, at: &At) -> Asked {
        self.paper = Some(paper);
        if !self.v3 {
            return Asked::Nothing;
        }
        let Some(fr) = self.frame(at.recipe) else {
            self.drawn = Value::Null;
            return Asked::Nothing;
        };
        let g = self.shown(at.recipe);
        self.paint_guides(ui, paper, &fr, &g);
        if self.task.is_some() {
            return Asked::Nothing;
        }
        // The pointer area sits in egui's Middle order: the window's dock registers a click-and-drag area over its whole
        // body (the pinned Craft framework), and after a bench is reopened it can be hit-tested above a Background
        // widget here, taking the press (a drag on a guide then silently did nothing). Popups and tooltips stay above.
        // While a drawing is pending, the badge's Cancel at the paper's centre keeps its clicks.
        let badge = Rect::from_center_size(paper.center(), vec2(300.0f32.min(paper.width()), 150.0));
        let over_badge = at.waiting && ui.input(|i| i.pointer.interact_pos()).is_some_and(|p| badge.contains(p));
        let sense = if over_badge { egui::Sense::hover() } else { egui::Sense::click_and_drag() };
        let resp = egui::Area::new(ui.make_persistent_id("ld-stage-area"))
            .order(egui::Order::Middle)
            .fixed_pos(paper.min)
            .show(ui.ctx(), |ui| ui.allocate_exact_size(paper.size(), sense).1)
            .inner;
        let uv_of = |p: Pos2| fr.uv(to_bed(paper, p));
        let on_image = |uv: [f64; 2]| (0.0..=1.0).contains(&uv[0]) && (0.0..=1.0).contains(&uv[1]);
        if let Some(p) = resp.hover_pos() {
            let uv = uv_of(p);
            let icon = if self.outline.is_some() {
                egui::CursorIcon::Crosshair
            } else {
                match self.gesture.as_ref().map(|g| g.drag.clone()).or_else(|| self.hit(&g, &fr, paper, uv, p)) {
                    Some(Drag::Resize(_)) | Some(Drag::Vertex(..)) => egui::CursorIcon::ResizeNwSe,
                    Some(Drag::Move(_)) => egui::CursorIcon::Move,
                    _ if on_image(uv) => egui::CursorIcon::Crosshair,
                    _ => egui::CursorIcon::Default,
                }
            };
            ui.ctx().set_cursor_icon(icon);
        }
        let mut asked = Asked::Nothing;
        if resp.clicked()
            && let Some(p) = resp.interact_pointer_pos()
        {
            let uv = uv_of(p);
            if let Some(o) = self.outline.as_mut() {
                if on_image(uv) && o.len() < 64 {
                    o.push([uv[0].clamp(0.0, 1.0), uv[1].clamp(0.0, 1.0)]);
                }
            } else {
                // A click selects the guide under it, or nothing.
                self.sel[self.mi()] = match self.hit(&g, &fr, paper, uv, p) {
                    Some(Drag::Move(i) | Drag::Resize(i) | Drag::Vertex(i, _)) => Some(i),
                    _ => None,
                };
            }
        }
        // A drag begins on egui's word, or on the pointer's own state: pressed on the paper, now decidedly dragging,
        // and no other widget dragging. egui starts a drag only on a widget it found hovered when the press came, which
        // it judges from the frame before; a press that arrives with the first frames of a bench just shown can miss
        // that (the reopened layer's first drag), and the guide would silently not move.
        let (down, released, origin, deciding, at_now) = ui.input(|i| (i.pointer.primary_down(), i.pointer.primary_released(), i.pointer.press_origin(), i.pointer.is_decidedly_dragging(), i.pointer.interact_pos()));
        let free = ui.ctx().dragged_id().is_none_or(|id| id == resp.id);
        let raw_start = self.gesture.is_none() && down && deciding && free && origin.is_some_and(|o| paper.contains(o));
        if (resp.drag_started() || raw_start) && self.gesture.is_none() && self.outline.is_none() {
            let origin = origin.or(resp.interact_pointer_pos());
            if let Some(o) = origin {
                let uv = uv_of(o);
                let drag = match self.hit(&g, &fr, paper, uv, o) {
                    Some(d) => Some(d),
                    None if on_image(uv) => Some(Drag::Create),
                    None => None,
                };
                if let Some(d) = drag {
                    if let Drag::Move(i) | Drag::Resize(i) | Drag::Vertex(i, _) = d {
                        self.sel[self.mi()] = Some(i);
                    }
                    self.gesture = Some(Gesture { drag: d, start: [uv[0].clamp(0.0, 1.0), uv[1].clamp(0.0, 1.0)], before: guides(at.recipe) });
                }
            }
        }
        if down
            && let (Some(gs), Some(p)) = (self.gesture.as_ref(), at_now)
        {
            self.live = Some(self.dragged(&gs.before, &gs.drag, gs.start, uv_of(p)));
        }
        if (resp.drag_stopped() || released || !down)
            && let Some(gs) = self.gesture.take()
        {
            let end = at_now.map(uv_of).unwrap_or(gs.start);
            let mut after = self.live.take().unwrap_or_else(|| gs.before.clone());
            if let Drag::Create = gs.drag {
                if (end[0] - gs.start[0]).abs() < MIN_NEW || (end[1] - gs.start[1]).abs() < MIN_NEW {
                    return Asked::Nothing;
                }
                self.finish_new(&mut after);
                self.sel[self.mi()] = Some(list(&after, self.mode.list()).len() - 1);
                self.pause();
            }
            let key = self.mode.list();
            if self.mode != Mode::Faces
                && let Some(i) = self.sel[self.mi()]
                && !simple(&points(&after[key][i]))
            {
                self.note = Some("that would make the outline cross itself; left as it was".into());
                return Asked::Nothing;
            }
            asked = self.commit(at.recipe, gs.before, after);
        }
        asked
    }

    fn ready(&self, _recipe: &Value) -> bool {
        !self.v3 || (self.auto && self.outline.is_none() && self.gesture.is_none())
    }

    fn keep_blocked(&self, at: &At) -> Option<String> {
        if !self.v3 {
            return None;
        }
        if self.outline.is_some() {
            return Some("finish the outline first".into());
        }
        (!at.landed).then(|| "Redraw first: Keep keeps the drawing shown".into())
    }

    fn task(&self) -> Option<(String, f64, Option<std::thread::ThreadId>)> {
        self.task.as_ref().map(|t| ("Analysing the image…".to_owned(), t.since.elapsed().as_secs_f64(), None))
    }

    fn cancel(&mut self) -> bool {
        if let Some(t) = self.task.take() {
            t.stop.store(true, Ordering::SeqCst);
            self.note = Some("analysis cancelled; the drawing before is kept".into());
            return true;
        }
        if self.gesture.take().is_some() {
            self.live = None;
            return true;
        }
        if self.outline.take().is_some() {
            self.note = None;
            return true;
        }
        false
    }

    fn undo(&mut self, at: &At) -> Option<Asked> {
        if !self.v3 {
            return None;
        }
        let Some(snap) = self.undo.pop() else { return Some(Asked::Nothing) };
        self.redo.push(guides(at.recipe));
        self.select_changed(&guides(at.recipe), &snap);
        Some(Asked::Edited(with_guides(at.recipe, &snap)))
    }

    fn redo(&mut self, at: &At) -> Option<Asked> {
        if !self.v3 {
            return None;
        }
        let Some(snap) = self.redo.pop() else { return Some(Asked::Nothing) };
        self.undo.push(guides(at.recipe));
        self.select_changed(&guides(at.recipe), &snap);
        Some(Asked::Edited(with_guides(at.recipe, &snap)))
    }

    fn delete(&mut self, at: &At) -> Option<Asked> {
        if !self.v3 {
            return None;
        }
        Some(self.delete_selected(at.recipe))
    }

    fn readout(&self, at: &At, base: &str) -> Option<String> {
        if !self.v3 {
            return None;
        }
        if !at.landed && !at.waiting {
            return Some(if self.outline.is_some() {
                "drawing an outline · click its points, then Finish outline or Enter".into()
            } else {
                "settings changed · Redraw when ready (automatic redraw is off)".into()
            });
        }
        let _ = base;
        None
    }

    fn report(&self, at: &At) -> Value {
        let g = self.shown(at.recipe);
        json!({
            "kind": "linedraw",
            "style": at.recipe.get("style"),
            "v3": self.v3,
            "mode": self.mode.key(),
            "faces": list(&g, "faces").len(),
            "people": list(&g, "people").len(),
            "details": list(&g, "detail_regions").len(),
            "selected": self.sel,
            "undo": self.undo.len(),
            "redo": self.redo.len(),
            "auto": self.auto,
            "outline": self.outline.as_ref().map(Vec::len),
            "dragging": self.gesture.is_some(),
            "show_image": self.show_image,
            "image": self.picture.as_ref().map(|p| json!({"name": p.name, "size": p.size, "texture": p.texture.is_some()})),
            "image_rect": self.paper.zip(self.frame(at.recipe)).map(|(paper, fr)| {
                let a = to_screen(paper, fr.bed([0.0, 0.0]));
                let b = to_screen(paper, fr.bed([1.0, 1.0]));
                json!([a.x.min(b.x), a.y.min(b.y), a.x.max(b.x), a.y.max(b.y)])
            }),
            "drawn": self.drawn,
            "models": self.status,
            "task": self.task.as_ref().map(|t| json!({"elapsed": t.since.elapsed().as_secs_f64()})),
            "note": self.note,
            "guides": g,
        })
    }
}

impl Linedraw {
    /// After Undo or Redo from the guides `from` to `to`: each mode selects the guide that changed (a deleted one
    /// restored, a moved one moved back), else keeps its selection where it still exists.
    fn select_changed(&mut self, from: &Value, to: &Value) {
        for (m, key) in [(0, "faces"), (1, "people"), (2, "detail_regions")] {
            let (a, b) = (list(from, key), list(to, key));
            let n = b.len();
            let changed = (0..n).find(|i| a.get(*i) != b.get(*i));
            self.sel[m] = changed.or(self.sel[m].filter(|i| *i < n)).or(if n > 0 { Some(n - 1) } else { None });
        }
    }
}

fn capital(s: &str) -> String {
    let mut c = s.chars();
    c.next().map(|f| f.to_uppercase().collect::<String>() + c.as_str()).unwrap_or_default()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn source_coordinates_go_round_through_each_rotation() {
        for rot in [0, 90, 180, 270] {
            let fr = Frame { w: 400.0, h: 300.0, rot, mm: 0.5, s: 1.0, dx: 20.0, dy: 10.0 };
            for uv in [[0.0, 0.0], [0.25, 0.75], [1.0, 1.0], [0.5, 0.1]] {
                let back = fr.uv(fr.bed(uv));
                assert!((back[0] - uv[0]).abs() < 1e-9 && (back[1] - uv[1]).abs() < 1e-9, "rot {rot}: {uv:?} -> {back:?}");
            }
        }
        // 90 is clockwise on paper (`engine.rotate_points`): the source's top-left corner goes to the top right.
        let fr = Frame { w: 400.0, h: 300.0, rot: 90, mm: 1.0, s: 1.0, dx: 0.0, dy: 0.0 };
        assert_eq!(fr.bed([0.0, 0.0]), [300.0, 0.0]);
    }

    #[test]
    fn outlines_must_be_simple_with_area() {
        assert!(simple(&[[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]]));
        assert!(!simple(&[[0.1, 0.1], [0.9, 0.9], [0.9, 0.1], [0.1, 0.9]]), "a bow tie crosses itself");
        assert!(!simple(&[[0.1, 0.1], [0.5, 0.5], [0.9, 0.9]]), "no area");
        assert!(inside(&[[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]], [0.5, 0.5]));
        assert!(!inside(&[[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]], [0.95, 0.5]));
    }

    #[test]
    fn a_drag_makes_moves_and_resizes_guides() {
        let ld = Linedraw::new("linedraw_v3", &json!({"style": "light_form"}));
        let g = json!({"faces": [], "people": [], "detail_regions": []});
        let made = ld.dragged(&g, &Drag::Create, [0.2, 0.2], [0.4, 0.6]);
        let face = &made["faces"][0];
        assert_eq!((f(face, "cx"), f(face, "cy"), f(face, "rx"), f(face, "ry")), (0.3, 0.4, 0.1, 0.2));
        let moved = ld.dragged(&made, &Drag::Move(0), [0.3, 0.4], [0.35, 0.3]);
        assert_eq!((f(&moved["faces"][0], "cx"), f(&moved["faces"][0], "cy")), (0.35, 0.3));
        let sized = ld.dragged(&moved, &Drag::Resize(0), [0.0, 0.0], [0.55, 0.5]);
        assert_eq!((f(&sized["faces"][0], "rx"), f(&sized["faces"][0], "ry")), (0.2, 0.2));
    }

    #[test]
    fn undo_and_redo_walk_the_guides() {
        let mut ld = Linedraw::new("linedraw_v3", &json!({"style": "light_form"}));
        let r0 = json!({"style": "light_form", "faces": [], "people": [], "detail_regions": [], "detail_categories": [], "ink_components": ["contours"]});
        let mut r1 = r0.clone();
        r1["faces"] = json!([{"id": "a", "cx": 0.5, "cy": 0.5, "rx": 0.1, "ry": 0.1, "enabled": true, "origin": "manual"}]);
        let Asked::Edited(r) = ld.commit(&r0, guides(&r0), guides(&r1)) else { panic!("an edit") };
        assert_eq!(r, r1);
        let at = At { recipe: &r1, landed: true, waiting: false, strokes: None };
        let Some(Asked::Edited(back)) = ld.undo(&at) else { panic!("undone") };
        assert_eq!(back, r0);
        let at = At { recipe: &back, landed: true, waiting: false, strokes: None };
        let Some(Asked::Edited(again)) = ld.redo(&at) else { panic!("redone") };
        assert_eq!(again, r1);
        // The sketch generator keeps no history: Undo is the document's.
        let mut sketch = Linedraw::new("linedraw", &json!({}));
        assert!(sketch.undo(&at).is_none());
    }
}
