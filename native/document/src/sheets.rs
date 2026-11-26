//! Grid sheets (`Session.sheet_document`, `_grid_place`, `_sheet_marks`, `_sheet_groups`,
//! `sheet_passes`, `sheet_pages`): a flip-book's frames laid cols x rows a page on the paper
//! guide, one shared scale over every frame, grouped by pen into plot passes. Pure assembly:
//! nothing here changes the document; the tray (`ops::staging`) is how a sheet is kept.
//!
//! Each frame is the document resolved EXACTLY at its master time (`resolve::resolve` with
//! `master_t`), the visible layers with geometry, in drawing order: what the canvas and the
//! plotter show at that time. Frames are cached process-wide by the state's content and the
//! time, so stepping pages, a capture after a preview and an export after both resolve nothing
//! twice. The cache is bounded by bytes ([`FRAME_BUDGET`]).
//!
//! One deliberate difference from Python: the pen-nib offset (holder calibration, a machine
//! setting) is NOT applied here. Python applies it after placement; the native app hands each
//! pass to `POST /api/plot/document` with its pen, and the engine applies the same offset to the
//! placed geometry there, once. Exports here carry the uncompensated drawing (the web app's
//! exports carry the compensated one; with calibration off, the default, they are the same).

use std::collections::{HashMap, VecDeque};
use std::hash::{Hash, Hasher};
use std::sync::{Arc, Mutex};

use axibridge_engine::compose::{transform_paths, Affine, ResolveOptions, Resolver};
use axibridge_engine::context::Exactness;
use axibridge_engine::Path;
use serde_json::{json, Value};

use crate::model::{get_bool, get_str, id_of, State};

pub const BED_W: f64 = 300.0;
pub const BED_H: f64 = 218.0;
pub const INK: &str = "#26241f";
/// Bytes of frames the cache keeps (16 per point).
pub const FRAME_BUDGET: usize = 512 << 20;

/// `_CROP_MODES`: "timeline" (one bbox over every frame, a locked-off camera) or "full" (the
/// whole page in every cell).
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum Crop {
    Timeline,
    Full,
}

impl Crop {
    pub fn as_str(self) -> &'static str {
        match self {
            Crop::Timeline => "timeline",
            Crop::Full => "full",
        }
    }
    pub fn parse(s: &str) -> Result<Crop, String> {
        match s {
            "timeline" => Ok(Crop::Timeline),
            "full" => Ok(Crop::Full),
            _ => Err("crop must be one of ('timeline', 'full')".into()),
        }
    }
}

/// `SheetSpec` without page and pen: one layout of the whole flip-book.
#[derive(Clone, Debug, PartialEq)]
pub struct Spec {
    pub cols: u32,
    pub rows: u32,
    pub frames: u32,
    pub t_from: f64,
    pub t_to: f64,
    pub margin_mm: f64,
    pub crop: Crop,
    pub marks: bool,
}

impl Default for Spec {
    fn default() -> Self {
        Spec { cols: 2, rows: 2, frames: 4, t_from: 0.0, t_to: 1.0, margin_mm: 5.0, crop: Crop::Timeline, marks: false }
    }
}

impl Spec {
    /// The same bounds `sheet_document` checks, in its order and words.
    pub fn validate(&self) -> Result<(), String> {
        if !(1..=12).contains(&self.cols) || !(1..=12).contains(&self.rows) {
            return Err("cols and rows must each be 1..12".into());
        }
        if !(2..=240).contains(&self.frames) {
            return Err("frames must be 2..240".into());
        }
        if !(0.0..=30.0).contains(&self.margin_mm) {
            return Err("margin_mm must be 0..30".into());
        }
        if !(0.0..=1.0).contains(&self.t_from) || !(0.0..=1.0).contains(&self.t_to) {
            return Err("t_from/t_to must be 0..1".into());
        }
        Ok(())
    }

    /// From a JSON object with the `SheetSpec` / capture-format field names (missing fields take
    /// the web app's defaults: 1 x 1, frames 2, t 0..1, margin 5, crop timeline, no marks).
    pub fn from_json(v: &Value) -> Result<Spec, String> {
        let int = |k: &str, d: u32| -> Result<u32, String> {
            match v.get(k) {
                None | Some(Value::Null) => Ok(d),
                Some(x) => x.as_u64().filter(|n| *n <= 1000).map(|n| n as u32).ok_or_else(|| format!("{k}: an integer is required")),
            }
        };
        let num = |k: &str, d: f64| -> Result<f64, String> {
            match v.get(k) {
                None | Some(Value::Null) => Ok(d),
                Some(x) => x.as_f64().filter(|f| f.is_finite()).ok_or_else(|| format!("{k}: a number is required")),
            }
        };
        Ok(Spec {
            cols: int("cols", 1)?,
            rows: int("rows", 1)?,
            frames: int("frames", 2)?,
            t_from: num("t_from", 0.0)?,
            t_to: num("t_to", 1.0)?,
            margin_mm: num("margin_mm", 5.0)?,
            // `_crop_from_format`: a legacy `framing` (or nothing) reads as timeline
            crop: v.get("crop").and_then(Value::as_str).and_then(|s| Crop::parse(s).ok()).unwrap_or(Crop::Timeline),
            marks: v.get("marks").and_then(Value::as_bool).unwrap_or(false),
        })
    }

    pub fn to_json(&self) -> Value {
        json!({"cols": self.cols, "rows": self.rows, "frames": self.frames, "t_from": self.t_from, "t_to": self.t_to,
               "margin_mm": self.margin_mm, "crop": self.crop.as_str(), "marks": self.marks})
    }

    /// `sheet_pages`: the physical sheets the frames fill.
    pub fn pages(&self) -> u32 {
        self.frames.div_ceil((self.cols * self.rows).max(1))
    }

    /// Every frame's master time: `t_from + (t_to - t_from) * i / (frames - 1)`.
    pub fn times(&self) -> Vec<f64> {
        if self.frames <= 1 {
            return vec![self.t_from];
        }
        (0..self.frames).map(|i| self.t_from + (self.t_to - self.t_from) * f64::from(i) / f64::from(self.frames - 1)).collect()
    }

    /// Frames on `page` (the last may be partial).
    pub fn cells_on(&self, page: u32) -> u32 {
        let per = self.cols * self.rows;
        per.min(self.frames.saturating_sub(page * per))
    }
}

/// One frame: the visible layers with geometry at a master time, in drawing order, and their
/// bounds (None when nothing draws).
pub struct Frame {
    pub layers: Vec<(String, Arc<Vec<Path>>)>,
    pub bbox: Option<(f64, f64, f64, f64)>,
    bytes: usize,
}

/// One pass of a page: a pen (`""` = no pen) and every cell's geometry it draws, in drawing order.
#[derive(Clone, Debug)]
pub struct Pass {
    pub pen_id: String,
    pub paths: Vec<Path>,
}

/// One physical sheet: its passes in pass order (empty ones dropped) and how many pages there are.
#[derive(Clone, Debug)]
pub struct Page {
    pub passes: Vec<Pass>,
    pub pages: u32,
}

// -- the frame cache ------------------------------------------------------------------------

type FrameKey = (u64, u64);

static FRAMES: Mutex<VecDeque<(FrameKey, Arc<Frame>)>> = Mutex::new(VecDeque::new());

thread_local! {
    static RESOLVER: std::cell::RefCell<Option<Resolver>> = const { std::cell::RefCell::new(None) };
}

/// What a frame depends on beyond its time: the project (staging aside: a capture does not change
/// a frame), each layer's source geometry and the pens' line widths (occlusion masks).
pub fn fingerprint(state: &State, pens: &[Value]) -> u64 {
    let mut h = std::collections::hash_map::DefaultHasher::new();
    let mut json = state.to_python_json();
    if let Some(o) = json.as_object_mut() {
        o.remove("staging");
    }
    json.to_string().hash(&mut h);
    let mut keys: Vec<(&String, u128)> = state.geometry.iter().map(|(k, g)| (k, g.key().0)).collect();
    keys.sort();
    keys.hash(&mut h);
    let mut d: Vec<(String, u64)> = state.diameters(pens).into_iter().map(|(k, v)| (k, v.to_bits())).collect();
    d.sort();
    d.hash(&mut h);
    // The image assets: a replaced clip or depth map changes the frames without any other edit.
    axibridge_engine::image::assets::store().version().hash(&mut h);
    h.finish()
}

/// The frame of `state` at master time `t` (None: `resolved()` with no scrub), resolved exactly (cached by `fp`, the state's [`fingerprint`]).
pub fn frame(state: &State, pens: &[Value], unreadable: &[(String, String)], fp: u64, t: Option<f64>) -> Result<Arc<Frame>, String> {
    let key = (fp, t.map_or(u64::MAX, f64::to_bits));
    {
        let mut cache = FRAMES.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
        if let Some(i) = cache.iter().position(|(k, _)| *k == key) {
            let hit = cache.remove(i).unwrap();
            let f = Arc::clone(&hit.1);
            cache.push_back(hit);
            return Ok(f);
        }
    }
    let drawing = RESOLVER.with(|cell| -> Result<_, String> {
        let mut slot = cell.borrow_mut();
        if slot.is_none() {
            let mut r = Resolver::new(ResolveOptions::fast())?;
            r.opts.exactness = Exactness::Exact;
            *slot = Some(r);
        }
        crate::resolve::resolve(state, pens, unreadable, slot.as_mut().unwrap(), t)
    })?;
    let drawing = drawing.map_err(|what| format!("the drawing cannot be resolved here ({})", what.join(", ")))?;
    let by_id: HashMap<&str, &Arc<Vec<Path>>> = drawing.layers.iter().map(|(id, p)| (id.as_str(), p)).collect();
    let mut layers = Vec::new();
    for l in &state.layers {
        if !get_bool(l, "visible", true) {
            continue;
        }
        if let Some(p) = by_id.get(id_of(l)).filter(|p| !p.is_empty()) {
            layers.push((id_of(l).to_string(), Arc::clone(p)));
        }
    }
    let mut bbox: Option<(f64, f64, f64, f64)> = None;
    let mut points = 0usize;
    for (_, paths) in &layers {
        for p in paths.iter() {
            points += p.points.len();
            for &(x, y) in &p.points {
                let b = bbox.get_or_insert((x, y, x, y));
                if x < b.0 {
                    b.0 = x;
                }
                if y < b.1 {
                    b.1 = y;
                }
                if x > b.2 {
                    b.2 = x;
                }
                if y > b.3 {
                    b.3 = y;
                }
            }
        }
    }
    let f = Arc::new(Frame { layers, bbox, bytes: 16 * points + 64 });
    let mut cache = FRAMES.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
    cache.push_back((key, Arc::clone(&f)));
    let mut total: usize = cache.iter().map(|(_, f)| f.bytes).sum();
    while total > FRAME_BUDGET && cache.len() > 1 {
        let (_, gone) = cache.pop_front().unwrap();
        total -= gone.bytes;
    }
    Ok(f)
}

/// The paper rectangle sheets are laid on: the guide (`_sheet_rect`).
pub fn sheet_rect(state: &State) -> (f64, f64, f64, f64) {
    match state.meta.get("guide").and_then(Value::as_object) {
        Some(g) => {
            let n = |k: &str, d: f64| g.get(k).and_then(Value::as_f64).unwrap_or(d);
            (n("x", 0.0), n("y", 0.0), n("width", BED_W), n("height", BED_H))
        }
        None => {
            let (w, h) = state.bed();
            (0.0, 0.0, w, h)
        }
    }
}

/// Python's `min(a, b)`: `a` unless `b` is smaller.
fn pymin(a: f64, b: f64) -> f64 {
    if b < a { b } else { a }
}

/// `_grid_place(chunk, cols, rows, margin, master_scale_ts=all_ts, crop)`: the frames of `chunk`
/// (indices into `frames`, which holds every frame of the flip-book) placed into their cells.
fn grid_place(state: &State, frames: &[Arc<Frame>], chunk: std::ops::Range<usize>, spec: &Spec) -> Result<Vec<Vec<(String, Vec<Path>)>>, String> {
    let boxes: Vec<(f64, f64, f64, f64)> = frames.iter().filter_map(|f| f.bbox).collect();
    if boxes.is_empty() {
        return Err("nothing to place (no visible geometry across the frame range)".into());
    }
    let (sx, sy, sw, sh) = sheet_rect(state);
    let (cols, rows) = (spec.cols as usize, spec.rows as usize);
    let portrait = state.view() == "portrait";
    let (mcols, mrows) = if portrait { (rows, cols) } else { (cols, rows) };
    let cell_w = sw / mcols as f64 - 2.0 * spec.margin_mm;
    let cell_h = sh / mrows as f64 - 2.0 * spec.margin_mm;
    if cell_w <= 0.0 || cell_h <= 0.0 {
        return Err("margin too large for this grid on the current paper guide".into());
    }
    let (fit_w, fit_h, fcx, fcy) = match spec.crop {
        Crop::Full => (sw, sh, sx + sw / 2.0, sy + sh / 2.0),
        Crop::Timeline => {
            let mut u = boxes[0];
            for b in &boxes[1..] {
                u.0 = pymin(u.0, b.0);
                u.1 = pymin(u.1, b.1);
                if b.2 > u.2 {
                    u.2 = b.2;
                }
                if b.3 > u.3 {
                    u.3 = b.3;
                }
            }
            let w = u.2 - u.0;
            let h = u.3 - u.1;
            (if w > 1e-6 { w } else { 1e-6 }, if h > 1e-6 { h } else { 1e-6 }, (u.0 + u.2) / 2.0, (u.1 + u.3) / 2.0)
        }
    };
    let upright = pymin(cell_w / fit_w, cell_h / fit_h);
    let rotated = pymin(cell_w / fit_h, cell_h / fit_w);
    let rotate = rotated > upright;
    let scale = if rotate { rotated } else { upright };
    let mut out = Vec::new();
    for (i, fi) in chunk.enumerate() {
        let (mcol, mrow) = if portrait { (i / cols, (cols - 1) - i % cols) } else { (i % cols, i / cols) };
        let cx = sx + (mcol as f64 + 0.5) * (sw / mcols as f64);
        let cy = sy + (mrow as f64 + 0.5) * (sh / mrows as f64);
        let aff = if rotate {
            Affine { a: 0.0, b: scale, c: -scale, d: 0.0, e: cx + scale * fcy, f: cy - scale * fcx }
        } else {
            Affine { a: scale, b: 0.0, c: 0.0, d: scale, e: cx - scale * fcx, f: cy - scale * fcy }
        };
        out.push(frames[fi].layers.iter().map(|(id, paths)| (id.clone(), transform_paths(paths, &aff))).collect());
    }
    Ok(out)
}

/// `_sheet_marks(cols, rows)`: a cross at every grid intersection, clamped to the bed.
pub fn marks(state: &State, cols: u32, rows: u32) -> Vec<Path> {
    let arm = 2.0;
    let (x0, y0, w, h) = sheet_rect(state);
    let (bed_w, bed_h) = state.bed();
    let (mcols, mrows) = if state.view() == "portrait" { (rows, cols) } else { (cols, rows) };
    let mut out = Vec::new();
    for i in 0..=mcols {
        for j in 0..=mrows {
            let cx = x0 + f64::from(i) * w / f64::from(mcols);
            let cy = y0 + f64::from(j) * h / f64::from(mrows);
            let (l, r) = (if cx - arm > 0.0 { cx - arm } else { 0.0 }, pymin(cx + arm, bed_w));
            let (t, b) = (if cy - arm > 0.0 { cy - arm } else { 0.0 }, pymin(cy + arm, bed_h));
            out.push(Path { points: vec![(l, cy), (r, cy)], filled: false });
            out.push(Path { points: vec![(cx, t), (cx, b)], filled: false });
        }
    }
    out
}

/// Every frame of the flip-book, resolved (from the cache when it can). `stop` is asked between
/// frames (`Err("cancelled")`); `progress(done, total)` is told after each.
pub fn frames(state: &State, pens: &[Value], unreadable: &[(String, String)], spec: &Spec, stop: &dyn Fn() -> bool, progress: &dyn Fn(usize, usize)) -> Result<Vec<Arc<Frame>>, String> {
    spec.validate()?;
    let fp = fingerprint(state, pens);
    let times = spec.times();
    let mut out = Vec::with_capacity(times.len());
    for (i, &t) in times.iter().enumerate() {
        if stop() {
            return Err("cancelled".into());
        }
        out.push(frame(state, pens, unreadable, fp, Some(t))?);
        progress(i + 1, times.len());
    }
    Ok(out)
}

/// `_sheet_groups(...)` for `page` with every pass (`pen_id=None`), without the nib offset (module
/// docs), from the flip-book's `frames` ([`frames`]).
pub fn page_of(state: &State, frames: &[Arc<Frame>], spec: &Spec, page: u32) -> Result<Page, String> {
    spec.validate()?;
    let pages = spec.pages();
    if page >= pages {
        return Err(format!("page {page} out of range (0..{})", pages - 1));
    }
    let per = (spec.cols * spec.rows) as usize;
    let start = page as usize * per;
    let placed = grid_place(state, frames, start..(start + per).min(frames.len()), spec)?;
    let pen_of: HashMap<&str, &str> = state.layers.iter().map(|l| (id_of(l), get_str(l, "pen_id").unwrap_or(""))).collect();
    let mut rank: HashMap<&str, usize> = HashMap::new();
    for (i, l) in state.layers.iter().enumerate() {
        rank.entry(get_str(l, "pen_id").unwrap_or("")).or_insert(i);
    }
    let mut groups: Vec<Pass> = Vec::new();
    for cell in placed {
        for (lid, paths) in cell {
            let pid = pen_of.get(lid.as_str()).copied().unwrap_or("");
            match groups.iter_mut().find(|g| g.pen_id == pid) {
                Some(g) => g.paths.extend(paths),
                None => groups.push(Pass { pen_id: pid.to_string(), paths }),
            }
        }
    }
    // `sorted(groups, key=rank)` is stable over the dict's insertion order, as `sort_by_key` is
    groups.sort_by_key(|g| rank.get(g.pen_id.as_str()).copied().unwrap_or(1 << 30));
    groups.retain(|g| !g.paths.is_empty());
    if spec.marks && !groups.is_empty() {
        let mut m = marks(state, spec.cols, spec.rows);
        m.append(&mut groups[0].paths);
        groups[0].paths = m;
    }
    Ok(Page { passes: groups, pages })
}

/// [`frames`] then [`page_of`].
pub fn page(state: &State, pens: &[Value], unreadable: &[(String, String)], spec: &Spec, page: u32, stop: &dyn Fn() -> bool, progress: &dyn Fn(usize, usize)) -> Result<Page, String> {
    let all = frames(state, pens, unreadable, spec, stop, progress)?;
    page_of(state, &all, spec, page)
}

/// The drawing grouped by pen pass (`_grouped_document(target="all")`, again without the nib
/// offset): the visible layers of `frame` grouped by pen, in the order of each pen's first layer.
pub fn grouped(state: &State, frame: &Frame) -> Vec<Pass> {
    let pen_of: HashMap<&str, &str> = state.layers.iter().map(|l| (id_of(l), get_str(l, "pen_id").unwrap_or(""))).collect();
    let mut out: Vec<Pass> = Vec::new();
    for (lid, paths) in &frame.layers {
        let pid = pen_of.get(lid.as_str()).copied().unwrap_or("");
        match out.iter_mut().find(|p| p.pen_id == pid) {
            Some(p) => p.paths.extend(paths.iter().cloned()),
            None => out.push(Pass { pen_id: pid.to_string(), paths: paths.to_vec() }),
        }
    }
    out
}

/// A pass's pen name and colour, from `pens_used` with the machine `library` over it (`"no pen"`
/// and the ink colour without one), as `sheet_document` names its layers.
pub fn pen_label(state: &State, library: &[Value], pen_id: &str) -> (String, String) {
    let pens = crate::plot::pens(state, library);
    match pens.get(pen_id).filter(|_| !pen_id.is_empty()) {
        Some(p) => (
            p.get("name").and_then(Value::as_str).unwrap_or(pen_id).to_string(),
            p.get("color").and_then(Value::as_str).unwrap_or(INK).to_string(),
        ),
        None => ("no pen".into(), INK.into()),
    }
}

/// The plot handover body (`plot::request`'s shape) for a sheet or a tray sheet: one layer per
/// pass carrying its pen, so the engine applies the nib offset and the pen's heights per pass and
/// `pen:<id>` targets one pass. `name` labels the plotted document.
pub fn request(state: &State, name: &str, passes: &[Pass], target: &str) -> Value {
    let layers: Vec<Value> = passes
        .iter()
        .enumerate()
        .map(|(i, p)| {
            json!({
                "id": format!("pass-{}", i + 1),
                "name": if p.pen_id.is_empty() { "no pen".to_string() } else { p.pen_id.clone() },
                "pen_id": if p.pen_id.is_empty() { Value::Null } else { json!(p.pen_id) },
                "visible": true,
                "geometry": crate::plot::encode_geometry(&p.paths),
            })
        })
        .collect();
    let meta = |k: &str, default: Value| state.meta.get(k).cloned().filter(|v| !v.is_null()).unwrap_or(default);
    json!({
        "name": name,
        "layers": layers,
        "pens_used": meta("pens_used", json!({})),
        "plot_options": meta("plot_options", json!({})),
        "backend_params": meta("backend_params", json!({})),
        "guide": meta("guide", Value::Null),
        "view": state.view(),
        "target": target,
    })
}
