//! Measuring devices (Synthesis slice D): the app's `devices.check_specs` / `apply` over the frozen
//! `kit/_devices.apply_devices`, and the devices themselves.
//!
//! * [`check_specs`]: `_gesture_studies/devices.check_specs` (the Synthesis catalogue: the 13 round-15
//!   devices and the six `mdoc_*`), driven by `data/syn_specs.json` ("devices": the frozen registry's
//!   params and the bench's default placement).
//! * [`apply`]: `apply_devices` (placement over / under / margin / beside, the frame growing panel by
//!   panel, seed `recipe.seed + 1000 * (i + 1)`, inks under first and over last) with the app's note
//!   per device (`{"id", "inks", "seconds", "error"?}`: a `KitError` draws nothing and says why).
//! * The general devices (`devices_measg1`: `scale_ruler`, `density_isoline`, `heading_rose`;
//!   `devices_measg2`: `arc_ticks`, `survey_marks`, `misfit_grid`) read the finished sheet only.
//!   The process devices (`meas_*`) and the process documents (`mdoc_*`) are not ported:
//!   [`unported`] names them and the caller keeps the Python door.
//!
//! numpy's order of operations where it shows in the output: `np.linalg.norm(v)` of a 1-D vector and
//! `v @ v` through Accelerate's `ddot`, `(n, 2) @ (2,)` through `dgemv` (`accel`), `np.sum(axis=0)` a
//! left fold per column, `.sum()` pairwise (`npmath::sum`), `np.einsum("nm,nmk->nk")` an FMA per term
//! (`sum_of_products_stride0_contig_outcontig_two`, NEON `vfmaq`), `np.einsum("n,ni,nj->ij")` a fold
//! from 0 of `fma(a * b, c, acc)` (`sum_of_products_three`'s `temp + out` contracted; measured: neither
//! the unfused fold, pairwise, chunked nor multi-accumulator sums match). Pillow's BOX reduction by 8 is integer arithmetic (`(sum + 4) >> 3`, rows first).

use std::collections::HashMap;
use std::sync::{Arc, OnceLock};

use serde_json::{json, Map, Value};

use crate::geom::Pt;
use crate::pyfloat;

use super::accel;
use super::kit::{Ink, Mark, PSpec};
use super::kitmeasure::{text, text_width, Anchor};
use super::kitnib::arclength;
use super::npmath;
use super::pildraw::Canvas;
use super::regime::{maximum, minimum};
use super::scipy::{gaussian_filter1d, gaussian_filter2d, map_coordinates_linear_nearest, Mode};

pub const MAX_DEVICES: usize = 13;
pub const PORTED: &[&str] = &["scale_ruler", "density_isoline", "heading_rose", "arc_ticks", "survey_marks", "misfit_grid",
                              "meas_air", "meas_ledger", "meas_arcs", "meas_inventory", "meas_stations", "meas_turning", "meas_roll",
                              "mdoc_staff", "mdoc_unheard", "mdoc_provenance", "mdoc_census", "mdoc_ledger", "mdoc_sympathy"];

pub struct DevSpec {
    pub id: String,
    pub place: String,
    pub params: Vec<PSpec>,
}

struct Catalogue {
    devices: Vec<DevSpec>,
    inks: Vec<String>,
}

static SPECS_JSON: &str = include_str!("../../data/syn_specs.json");

fn catalogue() -> &'static Catalogue {
    static C: OnceLock<Catalogue> = OnceLock::new();
    C.get_or_init(|| {
        let v: Value = serde_json::from_str(SPECS_JSON).expect("data/syn_specs.json");
        let devices = v["devices"].as_array().unwrap().iter().map(|d| DevSpec {
            id: d["id"].as_str().unwrap().to_string(),
            place: d["place"].as_str().unwrap().to_string(),
            params: d["params"].as_array().unwrap().iter().map(super::kit::parse_pspec).collect(),
        }).collect();
        let inks = v["device_inks"].as_array().unwrap().iter().map(|s| s.as_str().unwrap().to_string()).collect();
        Catalogue { devices, inks }
    })
}

fn device(id: &str) -> Option<&'static DevSpec> {
    catalogue().devices.iter().find(|d| d.id == id)
}

fn is_num(v: &Value) -> bool {
    v.is_number()
}

/// `devices._num(v, kind, where)`.
fn num(v: &Value, kind: &str, wh: &str) -> Result<Value, String> {
    if !is_num(v) {
        return Err(format!("{wh} must be a number"));
    }
    let x = v.as_f64().unwrap();
    if !x.is_finite() {
        return Err(format!("{wh} must be finite"));
    }
    if kind == "int" {
        if x != x.trunc() {
            return Err(format!("{wh} must be a whole number"));
        }
        return Ok(match v.as_i64() {
            Some(i) => Value::from(i),
            None => Value::from(x as i64),
        });
    }
    Ok(json!(x))
}

fn py_num(v: &Value) -> String {
    match v.as_i64() {
        Some(i) => i.to_string(),
        None => pyfloat::repr(v.as_f64().unwrap()),
    }
}

fn opt_num(v: Option<f64>) -> String {
    match v {
        None => "None".into(),
        Some(x) => pyfloat::repr(x),
    }
}

/// `_WORDS`: `^[a-z_]+(\s*,\s*[a-z_]+)*$`.
fn words(s: &str) -> bool {
    s.split(',').enumerate().all(|(i, w)| {
        let w = if i == 0 { w.trim_end() } else { w.trim() };
        let raw_ok = if i == 0 { !w.starts_with(char::is_whitespace) } else { true };
        raw_ok && !w.is_empty() && w.bytes().all(|c| c.is_ascii_lowercase() || c == b'_')
    })
}

/// `devices._string(did, p, v, lib)`.
fn string_param(did: &str, p: &PSpec, v: &Value, hands: &dyn Fn() -> Vec<String>) -> Result<Value, String> {
    let wh = format!("{did}.{}", p.name);
    let Some(s) = v.as_str().filter(|s| s.chars().count() <= 120) else {
        return Err(format!("{wh} must be a short string"));
    };
    match p.name.as_str() {
        "ink" | "bars" => {
            if s != "source" && !catalogue().inks.iter().any(|k| k == s) {
                return Err(format!("{wh} must be a Flexoki ink name or 'source' (each line's own ink)"));
            }
            Ok(v.clone())
        }
        "kinds" | "exclude" => {
            let t = s.trim();
            if !t.is_empty() && !words(t) {
                return Err(format!("{wh} must be words separated by commas"));
            }
            Ok(Value::from(t))
        }
        "drawn_by" => {
            if !s.is_empty() && !hands().iter().any(|h| h == s) {
                return Err(format!("{wh}: {s:?} is not a hand in this library"));
            }
            Ok(v.clone())
        }
        _ => Err(format!("{wh} is not settable here")),
    }
}

/// `devices.check_specs(specs, lib)`: a score's `devices` validated and normalised.
pub fn check_specs(specs: Option<&Value>, hands: &dyn Fn() -> Vec<String>) -> Result<Vec<Map<String, Value>>, String> {
    let specs = match specs {
        None | Some(Value::Null) => return Ok(Vec::new()),
        Some(Value::Array(a)) => a,
        Some(_) => return Err("devices must be a list".into()),
    };
    if specs.len() > MAX_DEVICES {
        return Err(format!("at most {MAX_DEVICES} devices"));
    }
    let mut out = Vec::new();
    let mut seen: Vec<String> = Vec::new();
    for spec in specs {
        let Some(sp) = spec.as_object().filter(|o| o.get("id").is_some_and(Value::is_string)) else {
            return Err("each device is an object with an id".into());
        };
        let did = sp["id"].as_str().unwrap();
        let Some(d) = device(did) else {
            let mut known: Vec<&str> = catalogue().devices.iter().map(|d| d.id.as_str()).collect();
            known.sort();
            return Err(format!("unknown device {did:?}; known: {known:?}"));
        };
        if seen.iter().any(|s| s == did) {
            return Err(format!("device {did:?} is listed twice"));
        }
        seen.push(did.to_string());
        let place = match sp.get("place") {
            None => Value::from(d.place.clone()),
            Some(v) => v.clone(),
        };
        let Some(place) = place.as_str().filter(|p| ["over", "under", "margin", "beside"].contains(p)) else {
            return Err(format!("{did}.place must be one of ['over', 'under', 'margin', 'beside']"));
        };
        let mut norm = Map::new();
        norm.insert("id".into(), Value::from(did));
        norm.insert("place".into(), Value::from(place));
        if place == "margin" || place == "beside" {
            let sides: &[&str] = if place == "margin" { &["bottom", "top", "left", "right"] } else { &["right", "bottom"] };
            let side = sp.get("side").cloned().unwrap_or_else(|| Value::from(sides[0]));
            if !side.as_str().is_some_and(|s| sides.contains(&s)) {
                return Err(format!("{did}.side must be one of {sides:?} when {place}"));
            }
            let (lo, hi, dflt) = if place == "margin" { (6.0, 60.0, 22.0) } else { (20.0, 240.0, 60.0) };
            let size = num(sp.get("size").unwrap_or(&json!(dflt)), "float", &format!("{did}.size"))?;
            let sz = size.as_f64().unwrap();
            if !(lo <= sz && sz <= hi) {
                return Err(format!("{did}.size={} outside [{}, {}] mm", pyfloat::repr(sz), pyfloat::repr(lo), pyfloat::repr(hi)));
            }
            norm.insert("side".into(), side);
            norm.insert("size".into(), size);
        }
        for (k, v) in sp {
            if ["id", "place", "side", "size"].contains(&k.as_str()) {
                continue;
            }
            let Some(p) = d.params.iter().find(|p| &p.name == k) else {
                return Err(format!("{did} has no param {k:?}"));
            };
            let wh = format!("{did}.{k}");
            let v = match p.ty.as_str() {
                "int" | "float" => {
                    let x = num(v, &p.ty, &wh)?;
                    let f = x.as_f64().unwrap();
                    if p.min.is_some_and(|m| f < m) || p.max.is_some_and(|m| f > m) {
                        return Err(format!("{wh}={} outside [{}, {}]", py_num(&x), opt_num(p.min), opt_num(p.max)));
                    }
                    x
                }
                "bool" => {
                    if !v.is_boolean() {
                        return Err(format!("{wh} must be true or false"));
                    }
                    v.clone()
                }
                "choice" => {
                    if !p.choices.as_ref().is_some_and(|c| c.iter().any(|c| c == v)) {
                        return Err(format!("{wh} must be one of {:?}", p.choices));
                    }
                    v.clone()
                }
                _ => string_param(did, p, v, hands)?,
            };
            norm.insert(k.clone(), v);
        }
        out.push(norm);
    }
    Ok(out)
}

/// A device the Rust engine does not run yet, by its id.
pub fn unported(specs: &[Map<String, Value>]) -> Option<String> {
    specs.iter().map(|s| s["id"].as_str().unwrap()).find(|id| !PORTED.contains(id)).map(|id| format!("measuring device {id:?}"))
}

// ---------------------------------------------------------------------------
// apply_devices
// ---------------------------------------------------------------------------

/// The finished sheet a device reads (`Sheet` before `apply_devices`).
pub struct DevSheet<'a> {
    pub frame: [f64; 2],
    pub marks: &'a [Arc<Mark>],
    /// the sheet's inks, in order (none is a device ink)
    pub inks: Vec<&'a Ink>,
    pub seed: i64,
    /// what the process devices read besides the geometry (None: a sheet with no score)
    pub process: Option<super::devread::Process<'a>>,
}

pub struct DCtx {
    pub frame: [f64; 2],
    pub region: [f64; 4],
    pub drawing_box: [f64; 4],
    pub place: String,
    pub seed: i64,
    pub device: String,
}

/// A device's ink (meta dropped but its "colour": the app reads only "layer" = device and the colour,
/// a Flexoki name; the general devices draw black).
#[derive(Clone, Debug)]
pub struct DInk {
    pub points: Vec<Pt>,
    pub closed: bool,
    pub pen: f64,
    pub colour: String,
}

pub enum DevErr {
    /// a `KitError`: the device refuses this drawing; it draws nothing and its note says why
    Kit(String),
    Other(String),
}

impl From<String> for DevErr {
    fn from(s: String) -> Self {
        DevErr::Other(s)
    }
}

pub struct Applied {
    pub frame: [f64; 2],
    pub under: Vec<DInk>,
    pub over: Vec<DInk>,
    pub notes: Vec<Value>,
}

/// `_devices._drawing_box(sheet)`.
fn drawing_box(sheet: &DevSheet) -> [f64; 4] {
    let mut pts = sheet.inks.iter().filter(|k| !k.points.is_empty()).flat_map(|k| k.points.iter());
    let Some(&first) = pts.next() else {
        return [0.0, 0.0, sheet.frame[0], sheet.frame[1]];
    };
    let (mut lo, mut hi) = (first, first);
    for &(x, y) in pts {
        lo = (minimum(lo.0, x), minimum(lo.1, y));
        hi = (maximum(hi.0, x), maximum(hi.1, y));
    }
    [lo.0, lo.1, hi.0 - lo.0, hi.1 - lo.1]
}

/// `_devices._params(d, spec)`: each param from the spec, else its default.
fn params_of(d: &DevSpec, spec: &Map<String, Value>) -> Map<String, Value> {
    d.params.iter().map(|p| (p.name.clone(), spec.get(&p.name).cloned().unwrap_or_else(|| p.default.clone()))).collect()
}

fn run_device(id: &str, dctx: &DCtx, sheet: &DevSheet, p: &Map<String, Value>) -> Result<Vec<DInk>, DevErr> {
    match id {
        "scale_ruler" => scale_ruler(dctx, p),
        "density_isoline" => Ok(density_isoline(dctx, sheet, p)?),
        "heading_rose" => Ok(heading_rose(dctx, sheet, p)),
        "arc_ticks" => Ok(arc_ticks(dctx, sheet, p)?),
        "survey_marks" => Ok(survey_marks(dctx, sheet, p)?),
        "misfit_grid" => Ok(misfit_grid(dctx, sheet, p)?),
        id if id.starts_with("meas_") || id.starts_with("mdoc_") => {
            let pr = sheet.process.as_ref().ok_or_else(|| DevErr::Other(format!("device {id:?} needs the played score")))?;
            super::devread::run_process(id, dctx, sheet, pr, p)
        }
        other => Err(DevErr::Other(format!("measuring device {other:?} is not ported"))),
    }
}

/// `devices.apply(sheet, specs, lib)` over `_devices.apply_devices`: the specs (checked) laid on the
/// sheet, the grown frame and one note per spec.
pub fn apply(sheet: &DevSheet, specs: &[Map<String, Value>]) -> Result<Applied, String> {
    let (mut w, mut h) = (sheet.frame[0], sheet.frame[1]);
    let (mut under, mut over, mut notes) = (Vec::new(), Vec::new(), Vec::new());
    let bx = drawing_box(sheet);
    for (i, spec) in specs.iter().enumerate() {
        let id = spec["id"].as_str().unwrap();
        let d = device(id).ok_or_else(|| format!("unknown device {id:?}"))?;
        let place = spec.get("place").and_then(Value::as_str).unwrap_or("over");
        let side = spec.get("side").and_then(Value::as_str).unwrap_or(if place == "beside" { "right" } else { "bottom" });
        let size = spec.get("size").and_then(Value::as_f64).unwrap_or(if place == "beside" { 60.0 } else { 22.0 });
        let region = match place {
            "over" | "under" => bx,
            "margin" => match side {
                "top" => [0.0, 0.0, w, size],
                "bottom" => [0.0, h - size, w, size],
                "left" => [0.0, 0.0, size, h],
                _ => [w - size, 0.0, size, h],
            },
            "beside" => {
                if side == "right" {
                    let r = [w, 0.0, size, h];
                    w += size;
                    r
                } else {
                    let r = [0.0, h, w, size];
                    h += size;
                    r
                }
            }
            other => return Err(format!("device {id:?}: unknown place {other:?}")),
        };
        let dctx = DCtx { frame: [w, h], region, drawing_box: bx, place: place.to_string(), seed: sheet.seed + 1000 * (i as i64 + 1),
                          device: id.to_string() };
        let t0 = std::time::Instant::now();
        let (out, error) = match run_device(id, &dctx, sheet, &params_of(d, spec)) {
            Ok(v) => (v, None),
            Err(DevErr::Kit(e)) => (Vec::new(), Some(e)),
            Err(DevErr::Other(e)) => return Err(e),
        };
        let mut note = json!({"id": id, "inks": out.len()});
        if let Some(e) = error {
            note["error"] = Value::from(e);
        }
        note["seconds"] = json!(pyfloat::round_ndigits(t0.elapsed().as_secs_f64(), 3));
        notes.push(note);
        if place == "under" { under.extend(out) } else { over.extend(out) }
    }
    Ok(Applied { frame: [w, h], under, over, notes })
}

// ---------------------------------------------------------------------------
// shared helpers
// ---------------------------------------------------------------------------

fn pf(p: &Map<String, Value>, k: &str) -> f64 {
    p[k].as_f64().unwrap()
}

fn ps<'a>(p: &'a Map<String, Value>, k: &str) -> &'a str {
    p[k].as_str().unwrap_or("")
}

/// `np.linalg.norm(np.diff(p, axis=0), axis=1)`.
pub(crate) fn seg_norms(p: &[Pt]) -> Vec<f64> {
    p.windows(2).map(|s| {
        let (dx, dy) = (s[1].0 - s[0].0, s[1].1 - s[0].1);
        (dx * dx + dy * dy).sqrt()
    }).collect()
}

/// `p[np.r_[True, norm(diff(p)) > tol]]`.
fn drop_still(p: &[Pt], tol: f64) -> Vec<Pt> {
    if p.is_empty() {
        return Vec::new();
    }
    let n = seg_norms(p);
    let mut out = vec![p[0]];
    for (i, &d) in n.iter().enumerate() {
        if d > tol {
            out.push(p[i + 1]);
        }
    }
    out
}

/// `np.linalg.norm(v)` of a 2-vector (`sqrt(dot(v, v))`, Accelerate's ddot).
fn norm2(v: Pt) -> f64 {
    accel::norm(&[v.0, v.1])
}

/// `a @ x` for a C-contiguous (m, 2) matrix: numpy's dot for m == 1, else dgemv.
fn matvec2(a: &[Pt], x: Pt) -> Vec<f64> {
    if a.is_empty() {
        return Vec::new();
    }
    if a.len() == 1 {
        return vec![accel::dot(&[a[0].0, a[0].1], &[x.0, x.1])];
    }
    let flat: Vec<f64> = a.iter().flat_map(|q| [q.0, q.1]).collect();
    accel::matvec(&flat, a.len(), 2, &[x.0, x.1])
}

fn kit_err(s: &str) -> DevErr {
    DevErr::Kit(s.to_string())
}

// ---------------------------------------------------------------------------
// devices_measg1: scale_ruler, density_isoline, heading_rose
// ---------------------------------------------------------------------------

/// measg1's `_ink`: closed when it has more than 2 points and ends where it starts.
fn ink1(points: Vec<Pt>, pen: f64) -> DInk {
    let closed = points.len() > 2 && points[0] == points[points.len() - 1];
    DInk { points, closed, pen, colour: "black".into() }
}

fn scale_ruler(dctx: &DCtx, p: &Map<String, Value>) -> Result<Vec<DInk>, DevErr> {
    let (anchor, label_h, pen) = (ps(p, "anchor"), pf(p, "label_h"), pf(p, "pen"));
    let [x0, y0, w, h] = dctx.region;
    if pyfloat::min(w, h) <= 0.0 {
        return Ok(Vec::new());
    }
    let horizontal = w >= h;
    let axis = if horizontal { 0 } else { 1 };
    let (mut start, available, cross) = if horizontal { (x0, w, h) } else { (y0, h, w) };
    let mut length = available;
    if anchor == "drawing" {
        length = dctx.drawing_box[axis + 2];
        if length > available + 1e-9 {
            return Err(kit_err("scale_ruler: drawing extent does not fit region at true millimetre scale"));
        }
        let projected = dctx.drawing_box[axis];
        start = if start - 1e-9 <= projected && projected <= start + available - length + 1e-9 {
            projected
        } else {
            start + (available - length) / 2.0
        };
    }
    if length <= 1e-9 {
        return Ok(Vec::new());
    }
    let baseline = pyfloat::min(1.0, 0.08 * cross);
    let tick = pyfloat::min(3.0, 0.28 * cross);
    let xy = |u: f64, v: f64| -> Pt { if horizontal { (start + u, y0 + v) } else { (x0 + v, start + u) } };
    let mut out = vec![ink1(vec![xy(0.0, baseline), xy(length, baseline)], pen)];
    let n = (length + 1e-9).floor() as i64;
    for i in 0..=n {
        let t = if i % 10 == 0 { tick } else { tick * (if i % 5 == 0 { 0.65 } else { 0.35 }) };
        let fi = i as f64;
        out.push(ink1(vec![xy(fi, baseline), xy(fi, baseline + t)], pen));
    }
    let rl = pyfloat::round(length) as f64;
    let isclose = (length - rl).abs() <= pyfloat::max(1e-9 * pyfloat::max(length.abs(), rl.abs()), 1e-9);
    if !isclose {
        out.push(ink1(vec![xy(length, baseline), xy(length, baseline + tick)], pen));
    }
    let cap = pyfloat::min(label_h, cross * 0.12);
    let num_v = baseline + tick + pyfloat::min(0.8, cross * 0.06);
    let spacing = if length < 200.0 { 10 } else { 50 };
    let label = |s: &str, u: f64, v: f64, out: &mut Vec<DInk>| {
        let tw = text_width(s, cap);
        if tw > length || v + cap > cross {
            return;
        }
        let left = pyfloat::max(0.0, pyfloat::min(u - tw / 2.0, length - tw));
        for q in text(s, left, v, cap, Anchor::Left) {
            out.push(ink1(q.iter().map(|&(a, b)| xy(a, b)).collect(), pen));
        }
    };
    let mut i = 0;
    while i <= length.floor() as i64 {
        label(&i.to_string(), i as f64, num_v, &mut out);
        i += spacing;
    }
    label(&format!("{length:.2} MM"), length / 2.0, num_v + 2.0 * cap + 0.8, &mut out);
    Ok(out)
}

/// Pillow `Image.resize(size, BOX)` of an `L` image by an exact integer factor `k` (k = 8 here):
/// fixed-point coefficients of exactly 1 / k, rounding `(sum + k / 2) / k` in integers, rows first.
fn box_reduce(img: &[u8], w: usize, h: usize, k: usize) -> Vec<u8> {
    let (ow, oh) = (w / k, h / k);
    let shift = k.trailing_zeros();
    let half = (k / 2) as u32;
    let mut tmp = vec![0u8; ow * h];
    for y in 0..h {
        let row = &img[y * w..(y + 1) * w];
        for x in 0..ow {
            let s: u32 = row[x * k..(x + 1) * k].iter().map(|&v| v as u32).sum();
            tmp[y * ow + x] = ((s + half) >> shift) as u8;
        }
    }
    let mut out = vec![0u8; ow * oh];
    for y in 0..oh {
        for x in 0..ow {
            let s: u32 = (0..k).map(|j| tmp[(y * k + j) * ow + x] as u32).sum();
            out[y * ow + x] = ((s + half) >> shift) as u8;
        }
    }
    out
}

/// `_density_grid(sheet, box, cell, sigma)` -> (xs, ys, field as rows of len(xs)).
fn density_grid(sheet: &DevSheet, bx: [f64; 4], cell: f64, sigma: f64) -> Result<(Vec<f64>, Vec<f64>, Vec<f64>), String> {
    let [x0, y0, w, h] = bx;
    let nx = 2usize.max((w / cell).ceil() as usize + 1);
    let ny = 2usize.max((h / cell).ceil() as usize + 1);
    let xs = npmath::linspace(x0, x0 + w, nx);
    let ys = npmath::linspace(y0, y0 + h, ny);
    if pyfloat::min(w, h) <= 0.0 {
        return Ok((xs, ys, vec![0.0; nx * ny]));
    }
    let live: Vec<&&Ink> = sheet.inks.iter().filter(|k| k.points.len() >= 2).collect();
    let mut max_pen = 0.0;
    for k in &live {
        max_pen = pyfloat::max(max_pen, k.pen);
    }
    let pad = ((4.0 * sigma + max_pen) / cell).ceil() as usize + 1;
    let ss = 8usize;
    let (iw, ih) = ((nx + 2 * pad) * ss, (ny + 2 * pad) * ss);
    if iw > i32::MAX as usize || ih > i32::MAX as usize || iw.saturating_mul(ih) > 400_000_000 {
        return Err("density_isoline: raster too large".into());
    }
    let mut img = Canvas::new(iw as i32, ih as i32);
    let org = (x0 - (pad as f64 + 0.5) * cell, y0 - (pad as f64 + 0.5) * cell);
    let px_scale = ss as f64 / cell;
    for ink in live {
        let mut pts = ink.points.clone();
        if !pts.iter().all(|q| q.0.is_finite() && q.1.is_finite()) {
            continue;
        }
        if ink.closed && pts[0] != pts[pts.len() - 1] {
            pts.push(pts[0]);
        }
        let q: Vec<Pt> = pts.iter().map(|&(x, y)| ((x - org.0) * px_scale, (y - org.1) * px_scale)).collect();
        let width = 1i64.max(pyfloat::round(ink.pen * px_scale));
        img.line(&q, 255, width as i32, true);
        let r = width as f64 / 2.0;
        for c in [q[0], q[q.len() - 1]] {
            img.ellipse_filled([(c.0 - r, c.1 - r), (c.0 + r, c.1 + r)], 255);
        }
    }
    let (cw, ch) = (nx + 2 * pad, ny + 2 * pad);
    let coarse = box_reduce(&img.px, iw, ih, ss);
    let a: Vec<f64> = coarse.iter().map(|&v| v as f64 / 255.0).collect();
    let field = gaussian_filter2d(&a, ch, cw, sigma / cell, Mode::Constant);
    let gx: Vec<f64> = xs.iter().map(|&x| pad as f64 + (x - x0) / cell).collect();
    let gy: Vec<f64> = ys.iter().map(|&y| pad as f64 + (y - y0) / cell).collect();
    let (mut yy, mut xx) = (Vec::with_capacity(nx * ny), Vec::with_capacity(nx * ny));
    for &y in &gy {
        for &x in &gx {
            yy.push(y);
            xx.push(x);
        }
    }
    Ok((xs, ys, map_coordinates_linear_nearest(&field, ch, cw, &yy, &xx)))
}

#[derive(Clone, Copy, PartialEq, Eq, Hash, Debug)]
enum VKey {
    H(usize, usize),
    V(usize, usize),
    P(usize, usize),
}

/// An insertion-ordered map (a Python dict's iteration order).
struct OMap<V> {
    keys: Vec<VKey>,
    at: HashMap<VKey, usize>,
    vals: Vec<V>,
}

impl<V> OMap<V> {
    fn new() -> Self {
        OMap { keys: Vec::new(), at: HashMap::new(), vals: Vec::new() }
    }
    fn slot(&mut self, k: VKey, init: impl FnOnce() -> V) -> &mut V {
        let i = *self.at.entry(k).or_insert_with(|| {
            self.keys.push(k);
            self.vals.push(init());
            self.vals.len() - 1
        });
        &mut self.vals[i]
    }
    fn get(&self, k: &VKey) -> &V {
        &self.vals[self.at[k]]
    }
}

/// `_marching_polylines(xs, ys, field, level)`.
fn marching(xs: &[f64], ys: &[f64], field: &[f64], level: f64) -> Vec<Vec<Pt>> {
    let (rows, cols) = (ys.len(), xs.len());
    let mut vertices: HashMap<VKey, Pt> = HashMap::new();
    let mut edges: Vec<(VKey, VKey)> = Vec::new();
    for j in 0..rows - 1 {
        for i in 0..cols - 1 {
            let corners = [(j, i), (j, i + 1), (j + 1, i + 1), (j + 1, i)];
            let v: Vec<f64> = corners.iter().map(|&(r, c)| field[r * cols + c]).collect();
            if !v.iter().all(|a| a.is_finite()) {
                continue;
            }
            let high: Vec<bool> = v.iter().map(|&a| a > level).collect();
            if high.iter().all(|&b| b) || !high.iter().any(|&b| b) {
                continue;
            }
            let mut hits: Vec<(usize, VKey)> = Vec::new();
            let pairs = [(0, 1, VKey::H(j, i)), (1, 2, VKey::V(j, i + 1)), (3, 2, VKey::H(j + 1, i)), (0, 3, VKey::V(j, i))];
            for (e, &(a, b, key)) in pairs.iter().enumerate() {
                if high[a] == high[b] {
                    continue;
                }
                let t = (level - v[a]) / (v[b] - v[a]);
                let (r0, c0) = corners[a];
                let (r1, c1) = corners[b];
                let key = if t == 0.0 { VKey::P(r0, c0) } else if t == 1.0 { VKey::P(r1, c1) } else { key };
                vertices.insert(key, (xs[c0] + t * (xs[c1] - xs[c0]), ys[r0] + t * (ys[r1] - ys[r0])));
                hits.push((e, key));
            }
            if hits.len() == 2 {
                let (a, b) = (hits[0].1, hits[1].1);
                if a != b {
                    edges.push((a, b));
                }
            } else if hits.len() == 4 {
                let q = (v[0] - level) * (v[2] - level) - (v[1] - level) * (v[3] - level);
                let hk = |e: usize| hits.iter().find(|h| h.0 == e).unwrap().1;
                let pp: [(usize, usize); 2] = if q >= 0.0 { [(0, 1), (2, 3)] } else { [(0, 3), (1, 2)] };
                for (a, b) in pp {
                    if hk(a) != hk(b) {
                        edges.push((hk(a), hk(b)));
                    }
                }
            }
        }
    }
    let mut adjacent: OMap<Vec<usize>> = OMap::new();
    for (e, &(a, b)) in edges.iter().enumerate() {
        adjacent.slot(a, Vec::new).push(e);
        adjacent.slot(b, Vec::new).push(e);
    }
    let mut used = vec![false; edges.len()];
    let mut out = Vec::new();
    let walk = |start: VKey, mut edge: usize, used: &mut Vec<bool>, out: &mut Vec<Vec<Pt>>| {
        let mut chain = vec![vertices[&start]];
        let mut node = start;
        while !used[edge] {
            used[edge] = true;
            let (a, b) = edges[edge];
            node = if node == a { b } else { a };
            chain.push(vertices[&node]);
            let inc = adjacent.get(&node);
            if node == start || inc.len() != 2 {
                break;
            }
            match inc.iter().find(|&&e| !used[e]) {
                Some(&e) => edge = e,
                None => break,
            }
        }
        let p = drop_still(&chain, 1e-12);
        if p.len() >= 2 {
            out.push(p);
        }
    };
    for k in 0..adjacent.keys.len() {
        let node = adjacent.keys[k];
        let incident = adjacent.vals[k].clone();
        if incident.len() != 2 {
            for e in incident {
                if !used[e] {
                    walk(node, e, &mut used, &mut out);
                }
            }
        }
    }
    for e in 0..edges.len() {
        if !used[e] {
            walk(edges[e].0, e, &mut used, &mut out);
        }
    }
    out
}

fn density_isoline(dctx: &DCtx, sheet: &DevSheet, p: &Map<String, Value>) -> Result<Vec<DInk>, String> {
    let (cell, sigma, levels, min_length, pen) = (pf(p, "cell"), pf(p, "sigma"), p["levels"].as_i64().unwrap(), pf(p, "min_length"), pf(p, "pen"));
    let [x0, y0, w, h] = dctx.region;
    let [bx, by, bw, bh] = dctx.drawing_box;
    if pyfloat::min(pyfloat::min(pyfloat::min(w, h), bw), bh) <= 0.0 {
        return Ok(Vec::new());
    }
    let (xs, ys, field) = density_grid(sheet, dctx.drawing_box, cell, sigma)?;
    let mut peak = field[0];
    for &v in &field[1..] {
        peak = maximum(peak, v);
    }
    if peak <= 0.0 || peak.is_nan() {
        return Ok(Vec::new());
    }
    let (scale, offset) = if dctx.place == "over" || dctx.place == "under" {
        (1.0, (0.0, 0.0))
    } else {
        let s = pyfloat::min(w / bw, h / bh);
        (s, (x0 + w / 2.0 - s * (bx + bw / 2.0), y0 + h / 2.0 - s * (by + bh / 2.0)))
    };
    let mut out = Vec::new();
    for fraction in npmath::linspace(0.2, 0.8, levels as usize) {
        let level = fraction * peak;
        for path in marching(&xs, &ys, &field, level) {
            let q: Vec<Pt> = path.iter().map(|&(x, y)| (x * scale + offset.0, y * scale + offset.1)).collect();
            let length = npmath::sum(&seg_norms(&q));
            if length + 1e-9 >= min_length {
                out.push(ink1(q, pen));
            }
        }
    }
    Ok(out)
}

fn heading_rose(dctx: &DCtx, sheet: &DevSheet, p: &Map<String, Value>) -> Vec<DInk> {
    let (bins, smooth, pen) = (p["bins"].as_i64().unwrap() as usize, pf(p, "smooth"), pf(p, "pen"));
    let pi = std::f64::consts::PI;
    let mut hist = vec![0.0; bins];
    for m in sheet.marks {
        let pts = &m.points;
        let mut live: Vec<(f64, f64)> = Vec::new(); // (length, theta)
        for s in pts.windows(2) {
            let (dx, dy) = (s[1].0 - s[0].0, s[1].1 - s[0].1);
            let l = (dx * dx + dy * dy).sqrt();
            if l > 1e-12 {
                live.push((l, npmath::pymod(dy.atan2(dx), pi)));
            }
        }
        if live.is_empty() {
            continue;
        }
        let parts: Vec<(f64, i64, f64)> = live.iter().map(|&(l, th)| {
            let u = th * bins as f64 / pi;
            let lo = u.floor();
            (l, lo as i64, u - lo)
        }).collect();
        for &(l, lo, f) in &parts {
            hist[lo.rem_euclid(bins as i64) as usize] += l * (1.0 - f);
        }
        for &(l, lo, f) in &parts {
            hist[(lo + 1).rem_euclid(bins as i64) as usize] += l * f;
        }
    }
    if npmath::sum(&hist) <= 0.0 {
        return Vec::new();
    }
    if smooth > 0.0 {
        hist = gaussian_filter1d(&hist, smooth, Mode::Wrap);
    }
    let [x0, y0, w, h] = dctx.region;
    if pyfloat::min(w, h) <= 0.0 {
        return Vec::new();
    }
    let centre = (x0 + w / 2.0, y0 + h / 2.0);
    let radius = pyfloat::min(w, h) * 0.43;
    let n = 360usize.max(bins * 8);
    let angles = npmath::linspace(0.0, 2.0 * pi, n + 1);
    let u: Vec<f64> = angles.iter().map(|&a| npmath::pymod(a, pi) * bins as f64 / pi).collect();
    let xp: Vec<f64> = (0..=bins).map(|i| i as f64).collect();
    let mut fp = hist.clone();
    fp.push(hist[0]);
    let values = npmath::interp(&u, &xp, &fp);
    let mut hmax = hist[0];
    for &v in &hist[1..] {
        hmax = maximum(hmax, v);
    }
    let dirs: Vec<Pt> = angles.iter().map(|&a| (pyfloat::cos(a), pyfloat::sin(a))).collect();
    let mut rose: Vec<Pt> = dirs.iter().zip(&values).map(|(d, &v)| {
        let s = radius * v / hmax;
        (centre.0 + d.0 * s, centre.1 + d.1 * s)
    }).collect();
    let r0 = rose[0];
    *rose.last_mut().unwrap() = r0;
    let mut circle: Vec<Pt> = dirs.iter().map(|d| (centre.0 + radius * d.0, centre.1 + radius * d.1)).collect();
    let c0 = circle[0];
    *circle.last_mut().unwrap() = c0;
    let mut out = vec![ink1(rose, pen), ink1(circle, pen)];
    for a in [0.0, pi / 2.0, pi, 3.0 * pi / 2.0] {
        let d = (pyfloat::cos(a), pyfloat::sin(a));
        let r2 = radius * 1.09;
        out.push(ink1(vec![(centre.0 + radius * d.0, centre.1 + radius * d.1), (centre.0 + r2 * d.0, centre.1 + r2 * d.1)], pen));
    }
    out
}

// ---------------------------------------------------------------------------
// devices_measg2: arc_ticks, survey_marks, misfit_grid
// ---------------------------------------------------------------------------

fn ink2(points: Vec<Pt>, pen: f64) -> DInk {
    DInk { points, closed: false, pen, colour: "black".into() }
}

/// `_lines(sheet)`: (ink index, points (closed rings closed once, still points dropped), arclength).
fn lines(sheet: &DevSheet) -> Vec<(usize, Vec<Pt>, Vec<f64>)> {
    let mut out = Vec::new();
    for (index, ink) in sheet.inks.iter().enumerate() {
        let mut p = ink.points.clone();
        if p.len() < 2 || !p.iter().all(|q| q.0.is_finite() && q.1.is_finite()) {
            continue;
        }
        if ink.closed && p[0] != p[p.len() - 1] {
            p.push(p[0]);
        }
        let p = drop_still(&p, 1e-12);
        let s = arclength(&p);
        if p.len() > 1 {
            out.push((index, p, s));
        }
    }
    out
}

/// `_view(dctx, points)`.
fn view(dctx: &DCtx, pts: &[Pt]) -> Vec<Pt> {
    if dctx.region == dctx.drawing_box {
        return pts.to_vec();
    }
    let [x, y, w, h] = dctx.region;
    let [bx, by, bw, bh] = dctx.drawing_box;
    let mut scales = Vec::new();
    if bw > 1e-12 {
        scales.push(w / bw);
    }
    if bh > 1e-12 {
        scales.push(h / bh);
    }
    let scale = if scales.is_empty() { 1.0 } else { scales[1..].iter().fold(scales[0], |a, &b| pyfloat::min(a, b)) };
    let (cx, cy) = (bx + bw / 2.0, by + bh / 2.0);
    let (ox, oy) = (x + w / 2.0, y + h / 2.0);
    pts.iter().map(|&(px, py)| ((px - cx) * scale + ox, (py - cy) * scale + oy)).collect()
}

/// `_segments(lines)`: (a, b, lengths).
fn segments(ls: &[(usize, Vec<Pt>, Vec<f64>)]) -> (Vec<Pt>, Vec<Pt>, Vec<f64>) {
    let mut a = Vec::new();
    let mut b = Vec::new();
    for (_, p, _) in ls {
        a.extend_from_slice(&p[..p.len() - 1]);
        b.extend_from_slice(&p[1..]);
    }
    let l = a.iter().zip(&b).map(|(p, q)| {
        let (dx, dy) = (q.0 - p.0, q.1 - p.1);
        (dx * dx + dy * dy).sqrt()
    }).collect();
    (a, b, l)
}

/// `_band_intervals(position, velocity, low, high)` for one element.
fn band(pos: f64, vel: f64, low: f64, high: f64) -> (f64, f64) {
    let parallel = vel.abs() < 1e-12;
    let div = if parallel { 1.0 } else { vel };
    let (u, v) = ((low - pos) / div, (high - pos) / div);
    let (begin, end) = (minimum(u, v), maximum(u, v));
    let inside = pos >= low && pos <= high;
    if parallel {
        if inside { (f64::NEG_INFINITY, f64::INFINITY) } else { (f64::INFINITY, f64::NEG_INFINITY) }
    } else {
        (begin, end)
    }
}

/// `_blocked_intervals(start, end, a, b, clear)`: merged parameter intervals where the segment
/// start -> end meets an ink capsule.
fn blocked(start: Pt, end: Pt, a: &[Pt], b: &[Pt], clear: f64) -> Vec<(f64, f64)> {
    let v = (end.0 - start.0, end.1 - start.1);
    let vv = accel::dot(&[v.0, v.1], &[v.0, v.1]);
    if vv < 1e-24 {
        return Vec::new();
    }
    let (smin, smax) = ((minimum(start.0, end.0), minimum(start.1, end.1)), (maximum(start.0, end.0), maximum(start.1, end.1)));
    let mut am = Vec::new();
    let mut bm = Vec::new();
    for (p, q) in a.iter().zip(b) {
        let hi = (maximum(p.0, q.0), maximum(p.1, q.1));
        let lo = (minimum(p.0, q.0), minimum(p.1, q.1));
        if hi.0 + clear >= smin.0 && hi.1 + clear >= smin.1 && lo.0 - clear <= smax.0 && lo.1 - clear <= smax.1 {
            am.push(*p);
            bm.push(*q);
        }
    }
    if am.is_empty() {
        return Vec::new();
    }
    let mut intervals: Vec<(f64, f64)> = Vec::new();
    let delta: Vec<Pt> = am.iter().chain(&bm).map(|q| (start.0 - q.0, start.1 - q.1)).collect();
    let linear = matvec2(&delta, v);
    let c2 = pyfloat::pow(clear, 2.0);
    for (d, &lin) in delta.iter().zip(&linear) {
        let disc = lin * lin - vv * ((d.0 * d.0 + d.1 * d.1) - c2);
        if disc > 0.0 {
            let root = maximum(disc, 0.0).sqrt();
            let lo = (-lin - root) / vv;
            let hi = (-lin + root) / vv;
            if pyfloat::min(hi, 1.0) > pyfloat::max(lo, 0.0) {
                intervals.push((pyfloat::max(lo, 0.0), pyfloat::min(hi, 1.0)));
            }
        }
    }
    let d: Vec<Pt> = am.iter().zip(&bm).map(|(p, q)| (q.0 - p.0, q.1 - p.1)).collect();
    let unit: Vec<Pt> = d.iter().map(|q| {
        let l = (q.0 * q.0 + q.1 * q.1).sqrt();
        (q.0 / l, q.1 / l)
    }).collect();
    let lengths: Vec<f64> = d.iter().map(|q| (q.0 * q.0 + q.1 * q.1).sqrt()).collect();
    let speed_along = matvec2(&unit, v);
    for k in 0..am.len() {
        let rel = (start.0 - am[k].0, start.1 - am[k].1);
        let u = unit[k];
        let along = rel.0 * u.0 + rel.1 * u.1;
        let across = u.0 * rel.1 - u.1 * rel.0;
        let speed_across = u.0 * v.1 - u.1 * v.0;
        let (lo1, hi1) = band(along, speed_along[k], 0.0, lengths[k]);
        let (lo2, hi2) = band(across, speed_across, -clear, clear);
        let lo = maximum(maximum(lo1, lo2), 0.0);
        let hi = minimum(minimum(hi1, hi2), 1.0);
        if hi > lo {
            intervals.push((lo, hi));
        }
    }
    intervals.sort_by(|x, y| x.0.partial_cmp(&y.0).unwrap().then(x.1.partial_cmp(&y.1).unwrap()));
    let mut merged: Vec<(f64, f64)> = Vec::new();
    for (lo, hi) in intervals {
        if let Some(last) = merged.last_mut() {
            if lo <= last.1 + 1e-12 {
                *last = (last.0, pyfloat::max(hi, last.1));
                continue;
            }
        }
        merged.push((lo, hi));
    }
    merged
}

/// `_tick_site(at, normal, length, offset, tick, a, b, clearance)`.
#[allow(clippy::too_many_arguments)]
fn tick_site(at: Pt, normal: Pt, length: f64, offset: f64, tick: f64, a: &[Pt], b: &[Pt], clearance: f64) -> Option<(Pt, Pt, Pt, f64)> {
    let reach = offset + length + 2.0 * tick;
    let mut cands: Vec<(f64, i32, Pt)> = Vec::new();
    for side in [1i32, -1] {
        let dir = if side == 1 { normal } else { (-normal.0, -normal.1) };
        let start = (at.0 + offset * dir.0, at.1 + offset * dir.1);
        let end = (at.0 + reach * dir.0, at.1 + reach * dir.1);
        let mut previous = 0.0;
        let mut iv = blocked(start, end, a, b, clearance);
        iv.push((1.0, 1.0));
        for (lo, hi) in iv {
            if (lo - previous) * (reach - offset) >= length - 1e-9 {
                let gap = offset + previous * (reach - offset) + 1e-8;
                cands.push((gap, side, dir));
                break;
            }
            previous = hi;
        }
    }
    let mut best = *cands.first()?;
    for c in &cands[1..] {
        if c.0 < best.0 || (c.0 == best.0 && -c.1 < -best.1) {
            best = *c;
        }
    }
    let (gap, _, dir) = best;
    Some(((at.0 + gap * dir.0, at.1 + gap * dir.1), (at.0 + (gap + length) * dir.0, at.1 + (gap + length) * dir.1), dir, gap))
}

fn arc_ticks(dctx: &DCtx, sheet: &DevSheet, p: &Map<String, Value>) -> Result<Vec<DInk>, String> {
    let (which, min_length, every) = (ps(p, "which"), pf(p, "min_length"), pf(p, "every"));
    let major_every = p["major_every"].as_i64().unwrap();
    let (tick, offset, label_h, pen) = (pf(p, "tick"), pf(p, "offset"), pf(p, "label_h"), pf(p, "pen"));
    let ls = lines(sheet);
    if ls.is_empty() {
        return Ok(Vec::new());
    }
    let last = |l: &(usize, Vec<Pt>, Vec<f64>)| *l.2.last().unwrap();
    let chosen: Vec<&(usize, Vec<Pt>, Vec<f64>)> = if which == "longest" {
        let mut best = &ls[0];
        for l in &ls[1..] {
            if last(l) > last(best) {
                best = l;
            }
        }
        vec![best]
    } else {
        ls.iter().filter(|l| last(l) >= min_length).collect()
    };
    let viewed: Vec<(usize, Vec<Pt>, Vec<f64>)> = ls.iter().map(|(i, q, s)| (*i, view(dctx, q), s.clone())).collect();
    let (a, b, _) = segments(&viewed);
    let mut maxpen = sheet.inks[ls[0].0].pen;
    for (i, _, _) in &ls[1..] {
        maxpen = pyfloat::max(maxpen, sheet.inks[*i].pen);
    }
    let clearance = (pen + maxpen) / 2.0 + 0.02;
    let mut out = Vec::new();
    for (_, pts, s) in chosen {
        let q = view(dctx, pts);
        let total = *s.last().unwrap();
        let n = ((total + 1e-9) / every).floor() as i64;
        for nth in 1..=n {
            let distance = pyfloat::min(nth as f64 * every, total);
            let mut j = s.partition_point(|&x| x < distance).min(s.len() - 1);
            j = j.max(1);
            let f = (distance - s[j - 1]) / (s[j] - s[j - 1]);
            let at = (q[j - 1].0 + f * (q[j].0 - q[j - 1].0), q[j - 1].1 + f * (q[j].1 - q[j - 1].1));
            let t = (q[j].0 - q[j - 1].0, q[j].1 - q[j - 1].1);
            let tn = pyfloat::max(norm2(t), 1e-12);
            let t = (t.0 / tn, t.1 / tn);
            let normal = (-t.1, t.0);
            let major = nth % major_every == 0;
            let length = tick * (if major { 2.0 } else { 1.0 });
            let Some((st, en, normal, _)) = tick_site(at, normal, length, offset, tick, &a, &b, clearance) else { continue };
            out.push(ink2(vec![st, en], pen));
            if major {
                let label = pyfloat::format_g(distance);
                let k = 0.8 + label_h / 2.0;
                let centre = (en.0 + k * normal.0, en.1 + k * normal.1);
                for stroke in text(&label, centre.0, centre.1 - label_h / 2.0, label_h, Anchor::Centre) {
                    out.push(ink2(stroke, pen));
                }
            }
        }
    }
    Ok(out)
}

fn survey_marks(dctx: &DCtx, sheet: &DevSheet, p: &Map<String, Value>) -> Result<Vec<DInk>, String> {
    let (cross, label_h, principal) = (pf(p, "cross"), pf(p, "label_h"), p["principal_axis"].as_bool().unwrap());
    let (dash, gap, pen) = (pf(p, "dash"), pf(p, "gap"), pf(p, "pen"));
    let ls = lines(sheet);
    if ls.is_empty() {
        return Ok(Vec::new());
    }
    let (a, b, lengths) = segments(&ls);
    // _moments
    let lsum = npmath::sum(&lengths);
    let mid: Vec<Pt> = a.iter().zip(&b).map(|(p, q)| ((p.0 + q.0) / 2.0, (p.1 + q.1) / 2.0)).collect();
    let mut acc = (mid[0].0 * lengths[0], mid[0].1 * lengths[0]);
    for k in 1..mid.len() {
        acc = (acc.0 + mid[k].0 * lengths[k], acc.1 + mid[k].1 * lengths[k]);
    }
    let centre = (acc.0 / lsum, acc.1 / lsum);
    let mut c1 = [0.0f64; 4];
    let mut c2 = [0.0f64; 4];
    for k in 0..mid.len() {
        let c = [mid[k].0 - centre.0, mid[k].1 - centre.1];
        let d = [b[k].0 - a[k].0, b[k].1 - a[k].1];
        let l12 = lengths[k] / 12.0;
        for i in 0..2 {
            for jj in 0..2 {
                c1[i * 2 + jj] = (lengths[k] * c[i]).mul_add(c[jj], c1[i * 2 + jj]);
                c2[i * 2 + jj] = (l12 * d[i]).mul_add(d[jj], c2[i * 2 + jj]);
            }
        }
    }
    let cov = [(c1[0] + c2[0]) / lsum, (c1[1] + c2[1]) / lsum, (c1[2] + c2[2]) / lsum, (c1[3] + c2[3]) / lsum];
    let [x, y, w, h] = dctx.drawing_box;
    let sites = [((x, y), false), ((x + w, y), false), ((x, y + h), false), ((x + w, y + h), false), (centre, true)];
    let mut out = Vec::new();
    for (source, is_centroid) in sites {
        let pos = view(dctx, &[source])[0];
        for vec in [(cross, 0.0), (0.0, cross)] {
            out.push(ink2(vec![(pos.0 - vec.0, pos.1 - vec.1), (pos.0 + vec.0, pos.1 + vec.1)], pen));
        }
        if is_centroid {
            let t = npmath::linspace(0.0, 2.0 * std::f64::consts::PI, 49);
            let r = cross * 0.85;
            let mut ring: Vec<Pt> = t.iter().map(|&a| (pos.0 + r * pyfloat::cos(a), pos.1 + r * pyfloat::sin(a))).collect();
            let r0 = ring[0];
            *ring.last_mut().unwrap() = r0;
            out.push(DInk { points: ring, closed: true, pen, colour: "black".into() });
        }
        let label = format!("X{:.1} Y{:.1}", source.0, source.1);
        let tw = text_width(&label, label_h);
        let mut label_x = pos.0 + cross + 0.8;
        let mut label_y = pos.1 - cross - label_h - 0.8;
        if label_x + tw > dctx.frame[0] - 1.0 {
            label_x = pos.0 - cross - 0.8 - tw;
        }
        if label_y < 1.0 {
            label_y = pos.1 + cross + 0.8;
        }
        for stroke in text(&label, label_x, label_y, label_h, Anchor::Left) {
            out.push(ink2(stroke, pen));
        }
    }
    if principal {
        let (vals, vecs) = accel::eigh2(cov)?;
        if vals[1] - vals[0] > 1e-10 * pyfloat::max(1.0, vals[1]) {
            let mut dir = (vecs[1], vecs[3]);
            let big = if dir.1.abs() > dir.0.abs() { dir.1 } else { dir.0 };
            if big < 0.0 {
                dir = (-dir.0, -dir.1);
            }
            let pos = view(dctx, &[centre])[0];
            if let Some((lo, hi)) = axis_limits(pos, dir, dctx.region) {
                let period = dash + gap;
                let i0 = ((lo - dash / 2.0) / period).floor() as i64;
                let i1 = ((hi + dash / 2.0) / period).ceil() as i64;
                for i in i0..=i1 {
                    let ta = pyfloat::max(lo, i as f64 * period - dash / 2.0);
                    let tb = pyfloat::min(hi, i as f64 * period + dash / 2.0);
                    if tb - ta > 1e-9 {
                        out.push(ink2(vec![(pos.0 + ta * dir.0, pos.1 + ta * dir.1), (pos.0 + tb * dir.0, pos.1 + tb * dir.1)], pen));
                    }
                }
            }
        }
    }
    Ok(out)
}

/// `_axis_limits(centre, direction, region)`.
fn axis_limits(c: Pt, d: Pt, region: [f64; 4]) -> Option<(f64, f64)> {
    let [x, y, w, h] = region;
    let (mut low, mut high) = (f64::NEG_INFINITY, f64::INFINITY);
    for (c, v, lo, hi) in [(c.0, d.0, x, x + w), (c.1, d.1, y, y + h)] {
        if v.abs() < 1e-12 {
            if c < lo - 1e-9 || c > hi + 1e-9 {
                return None;
            }
        } else {
            let (p, q) = ((lo - c) / v, (hi - c) / v);
            let (ta, tb) = if q < p { (q, p) } else { (p, q) };
            low = pyfloat::max(low, ta);
            high = pyfloat::min(high, tb);
        }
    }
    if high > low { Some((low, high)) } else { None }
}

/// `_displace(points, samples, weights, blur, strength, pitch)`.
fn displace(points: &[Pt], samples: &[Pt], weights: &[f64], blur: f64, strength: f64, pitch: f64) -> Vec<Pt> {
    let mut out = points.to_vec();
    if strength == 0.0 {
        return out;
    }
    let amplitude = pyfloat::min(strength.abs(), pitch * 0.45).copysign(strength);
    let two_b2 = 2.0 * blur * blur;
    let denom = (2.0 * std::f64::consts::PI).sqrt() * pyfloat::pow(blur, 2.0);
    for (k, q) in points.iter().enumerate() {
        let mut g = (0.0f64, 0.0f64);
        for (s, &wt) in samples.iter().zip(weights) {
            let d = (s.0 - q.0, s.1 - q.1);
            let kern = (-(d.0 * d.0 + d.1 * d.1) / two_b2).exp() * wt;
            g = (d.0.mul_add(kern, g.0), d.1.mul_add(kern, g.1));
        }
        let g = (g.0 / denom, g.1 / denom);
        let n = (g.0 * g.0 + g.1 * g.1).sqrt();
        out[k] = (out[k].0 + amplitude * g.0 / (1.0 + n), out[k].1 + amplitude * g.1 / (1.0 + n));
    }
    out
}

/// `_clear_parts(points, a, b, clear, min_stub)`.
fn clear_parts(points: &[Pt], a: &[Pt], b: &[Pt], clear: f64, min_stub: f64) -> Vec<Vec<Pt>> {
    let long_enough = |p: &[Pt]| *arclength(p).last().unwrap() >= min_stub;
    if clear == 0.0 {
        return if long_enough(points) { vec![points.to_vec()] } else { Vec::new() };
    }
    let mut out = Vec::new();
    let mut current: Vec<Pt> = Vec::new();
    let flush = |current: &mut Vec<Pt>, out: &mut Vec<Vec<Pt>>| {
        if current.len() > 1 && long_enough(current) {
            out.push(current.clone());
        }
        current.clear();
    };
    for s in points.windows(2) {
        let (start, end) = (s[0], s[1]);
        let bl = blocked(start, end, a, b, clear + 1e-9);
        let mut allowed = Vec::new();
        let mut previous = 0.0;
        for (lo, hi) in bl {
            if lo > previous {
                allowed.push((previous, lo));
            }
            previous = hi;
        }
        if previous < 1.0 {
            allowed.push((previous, 1.0));
        }
        if allowed.is_empty() {
            flush(&mut current, &mut out);
        }
        for (lo, hi) in allowed {
            let pa = (start.0 + lo * (end.0 - start.0), start.1 + lo * (end.1 - start.1));
            let pb = (start.0 + hi * (end.0 - start.0), start.1 + hi * (end.1 - start.1));
            if let Some(&c) = current.last() {
                if norm2((c.0 - pa.0, c.1 - pa.1)) > 1e-8 {
                    flush(&mut current, &mut out);
                }
            }
            if current.is_empty() {
                current.push(pa);
            }
            current.push(pb);
            if hi < 1.0 {
                flush(&mut current, &mut out);
            }
        }
    }
    flush(&mut current, &mut out);
    out
}

fn misfit_grid(dctx: &DCtx, sheet: &DevSheet, p: &Map<String, Value>) -> Result<Vec<DInk>, DevErr> {
    let (pitch, blur, strength) = (pf(p, "pitch"), pf(p, "blur"), pf(p, "strength"));
    let (clear, min_stub, pen) = (pf(p, "clear"), pf(p, "min_stub"), pf(p, "pen"));
    let ls = lines(sheet);
    if ls.is_empty() {
        return Ok(Vec::new());
    }
    let viewed: Vec<(usize, Vec<Pt>, Vec<f64>)> = ls.iter().map(|(i, q, s)| (*i, view(dctx, q), s.clone())).collect();
    let (a0, b0, l0) = segments(&viewed);
    let (mut a, mut b, mut lengths) = (Vec::new(), Vec::new(), Vec::new());
    for k in 0..a0.len() {
        if l0[k] > 1e-12 {
            a.push(a0[k]);
            b.push(b0[k]);
            lengths.push(l0[k]);
        }
    }
    if a.is_empty() {
        return Ok(Vec::new());
    }
    // _density_samples
    let dstep = pyfloat::min(1.0, blur / 4.0);
    let (mut samples, mut weights) = (Vec::new(), Vec::new());
    for k in 0..a.len() {
        let n = 1i64.max((lengths[k] / dstep).ceil() as i64);
        let d = (b[k].0 - a[k].0, b[k].1 - a[k].1);
        for i in 0..n {
            let t = (i as f64 + 0.5) / n as f64;
            samples.push((a[k].0 + t * d.0, a[k].1 + t * d.1));
            weights.push(lengths[k] / n as f64);
        }
    }
    let [x, y, w, h] = dctx.region;
    if w < 0.0 || h < 0.0 {
        return Err(kit_err("misfit_grid region must have nonnegative dimensions"));
    }
    let step = pyfloat::min(pyfloat::min(1.0, blur / 4.0), pitch / 8.0);
    let mut out = Vec::new();
    for (is_x, origin, extent, across, span) in [(true, x, w, y, h), (false, y, h, x, w)] {
        if span <= 0.0 {
            continue;
        }
        let varying = npmath::linspace(across, across + span, 2usize.max((span / step).ceil() as usize + 1));
        let n = ((extent + 1e-9) / pitch).floor() as i64;
        for i in 0..=n {
            let coordinate = origin + i as f64 * pitch;
            let pts: Vec<Pt> = varying.iter().map(|&v| if is_x { (coordinate, v) } else { (v, coordinate) }).collect();
            let pts = displace(&pts, &samples, &weights, blur, strength, pitch);
            let pts: Vec<Pt> = pts.iter().map(|&(px, py)| (minimum(maximum(px, x), x + w), minimum(maximum(py, y), y + h))).collect();
            let pts = drop_still(&pts, 1e-12);
            if pts.len() < 2 {
                continue;
            }
            for part in clear_parts(&pts, &a, &b, clear, min_stub) {
                out.push(ink2(part, pen));
            }
        }
    }
    Ok(out)
}
