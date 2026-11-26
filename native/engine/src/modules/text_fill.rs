//! `text_fill` <- axibridge/sources/text_fill.py: font outlines as closed, filled rings.
//!
//! NOT bit-identical, by decision (RESULTS-rsgen.md "text_fill"): Python instances the variable
//! font with fontTools' `instantiateVariableFont` and resolves overlapping contours with
//! skia-pathops' non-zero `simplify()`; reproducing either means reimplementing fontTools'
//! instancer arithmetic and Skia's path ops. Here the outlines come from `skrifa` (glyf / CFF /
//! CFF2 with gvar / HVAR at the requested axis location), flattened by the ported
//! `_pen_contours`, and overlaps are resolved by `i_overlay`'s non-zero simplify. Same rings,
//! same holes (the compositor's even-odd), same layout; vertices differ by fractions of a font
//! unit (the instancer rounds to integers, skrifa does not) and ring start points / orientation
//! follow i_overlay instead of Skia.
//!
//! Fonts resolve as `_resolve_font` does: a catalogue id (the bundled `recursive`, or a
//! `sys:<path>#<face>` system face in one of `system_fonts._SEARCH_DIRS`), then an uploaded font
//! asset, else the bundled font.

use std::collections::HashMap;
use std::sync::{Arc, Mutex, OnceLock};

use i_overlay::core::fill_rule::FillRule;
use i_overlay::float::simplify::SimplifyShape;
use skrifa::instance::{Location, Size};
use skrifa::outline::{DrawSettings, OutlinePen};
use skrifa::raw::TableProvider;
use skrifa::{FontRef, MetadataProvider};

use crate::geom::{Layer, Path, PathDocument, Pt};
use crate::params::{ge_le, FromParams, Params};
use crate::registry::SourceModule;
use super::fontglyph::{pen_contours, Op, PenOp};
use super::hershey::py_strip;

static RECURSIVE: &[u8] = include_bytes!("../../../../axibridge/fonts/variable/Recursive-Variable.ttf");

pub struct TextFillParams {
    pub text: String,
    pub font: String,
    pub size: f64,
    pub line_spacing: f64,
    pub tracking_mm: f64,
    pub weight: f64,
    pub slant: f64,
    pub mono: f64,
    pub casual: f64,
    pub flatten_tol: f64,
}

impl FromParams for TextFillParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        Ok(TextFillParams {
            text: r.str_len("text", Some(""), 0, 2000)?,
            font: r.str("font", "recursive")?,
            size: r.float("size", 10.0, ge_le(1.0, 100.0))?,
            line_spacing: r.float("line_spacing", 1.2, ge_le(0.5, 3.0))?,
            tracking_mm: r.float("tracking_mm", 0.0, ge_le(-5.0, 10.0))?,
            weight: r.float("weight", 400.0, ge_le(300.0, 1000.0))?,
            slant: r.float("slant", 0.0, ge_le(-15.0, 0.0))?,
            mono: r.float("mono", 0.0, ge_le(0.0, 1.0))?,
            casual: r.float("casual", 0.0, ge_le(0.0, 1.0))?,
            flatten_tol: r.float("flatten_tol", 0.05, ge_le(0.02, 1.0))?,
        })
    }
}

/// `system_fonts._SEARCH_DIRS` (the home-relative ones resolved at call time)
fn in_search_dirs(path: &std::path::Path) -> bool {
    let home = std::env::var("HOME").unwrap_or_default();
    let dirs = ["/System/Library/Fonts".to_string(), "/System/Library/Fonts/Supplemental".into(),
                "/Library/Fonts".into(), format!("{home}/Library/Fonts"), "/usr/share/fonts".into(),
                "/usr/local/share/fonts".into(), format!("{home}/.fonts"), format!("{home}/.local/share/fonts")];
    let ext_ok = path.extension().and_then(|e| e.to_str())
        .is_some_and(|e| matches!(e.to_ascii_lowercase().as_str(), "ttf" | "otf" | "ttc"));
    ext_ok && path.parent().and_then(|p| p.to_str()).is_some_and(|p| dirs.iter().any(|d| d == p))
}

/// A system font file's bytes, read once per process.
fn system_bytes(path: &str) -> Option<Arc<Vec<u8>>> {
    static FILES: OnceLock<Mutex<HashMap<String, Option<Arc<Vec<u8>>>>>> = OnceLock::new();
    let mut m = FILES.get_or_init(Default::default).lock().unwrap();
    m.entry(path.to_string()).or_insert_with(|| std::fs::read(path).ok().map(Arc::new)).clone()
}

/// Bytes + face index of the font `_resolve_font(font_id)` would load.
fn resolve_font(font_id: &str) -> (Arc<Vec<u8>>, u32) {
    if font_id != "recursive" {
        if let Some(rest) = font_id.strip_prefix("sys:") {
            if let Some((path, face)) = rest.rsplit_once('#') {
                if let (Ok(i), true) = (face.parse::<u32>(), in_search_dirs(std::path::Path::new(path))) {
                    if let Some(b) = system_bytes(path) {
                        if FontRef::from_index(&b, i).is_ok() {
                            return (b, i);
                        }
                    }
                }
            }
        } else if let Ok(Some(b)) = crate::image::assets::store().bytes(font_id) {
            if FontRef::from_index(&b, 0).is_ok() {
                return (b, 0);
            }
        }
    }
    static BUNDLED: OnceLock<Arc<Vec<u8>>> = OnceLock::new();
    (BUNDLED.get_or_init(|| Arc::new(RECURSIVE.to_vec())).clone(), 0)
}

/// fontTools' pen protocol, recorded (skrifa splits TrueType's implied on-curve points itself).
#[derive(Default)]
struct Recorder(Vec<PenOp>);

impl OutlinePen for Recorder {
    fn move_to(&mut self, x: f32, y: f32) {
        self.0.push((Op::MoveTo, vec![Some((x as f64, y as f64))]));
    }
    fn line_to(&mut self, x: f32, y: f32) {
        self.0.push((Op::LineTo, vec![Some((x as f64, y as f64))]));
    }
    fn quad_to(&mut self, cx: f32, cy: f32, x: f32, y: f32) {
        self.0.push((Op::QCurveTo, vec![Some((cx as f64, cy as f64)), Some((x as f64, y as f64))]));
    }
    fn curve_to(&mut self, a: f32, b: f32, c: f32, d: f32, x: f32, y: f32) {
        self.0.push((Op::CurveTo, vec![Some((a as f64, b as f64)), Some((c as f64, d as f64)), Some((x as f64, y as f64))]));
    }
    fn close(&mut self) {
        self.0.push((Op::ClosePath, vec![]));
    }
}

/// `_fontglyph.resolve_rings`: close, keep rings of 4+ points, then non-zero simplify.
fn resolve_rings(contours: Vec<Vec<Pt>>) -> Vec<Vec<Pt>> {
    let closed: Vec<Vec<[f64; 2]>> = contours.into_iter().filter(|c| c.len() >= 2).filter_map(|mut c| {
        if c[0] != c[c.len() - 1] {
            c.push(c[0]);
        }
        (c.len() >= 4).then(|| c[..c.len() - 1].iter().map(|p| [p.0, p.1]).collect())
    }).collect();
    if closed.is_empty() {
        return Vec::new();
    }
    closed.simplify_shape(FillRule::NonZero).into_iter().flatten().filter(|c| c.len() >= 3).map(|c| {
        let mut v: Vec<Pt> = c.iter().map(|p| (p[0], p[1])).collect();
        v.push(v[0]);
        v
    }).collect()
}

/// `_line`: one line of rings, y down, from x = 0 on the baseline.
fn line_rings(text: &str, p: &TextFillParams) -> Vec<Vec<Pt>> {
    let (bytes, face) = resolve_font(&p.font);
    let Ok(font) = FontRef::from_index(&bytes, face) else { return Vec::new() };
    let axes = font.axes();
    let location: Location = if axes.is_empty() {
        Location::default()
    } else {
        axes.location([("wght", p.weight as f32), ("slnt", p.slant as f32), ("MONO", p.mono as f32),
                       ("CASL", p.casual as f32)])
    };
    let upm = font.head().map(|h| h.units_per_em() as f64).unwrap_or(1000.0);
    let scale = p.size / upm;
    let tol_fu = if scale != 0.0 { p.flatten_tol / scale } else { p.flatten_tol };
    let cmap = font.charmap();
    let outlines = font.outline_glyphs();
    let metrics = font.glyph_metrics(Size::unscaled(), &location);
    let mut out = Vec::new();
    let mut x = 0.0f64;
    for ch in text.chars() {
        let Some(gid) = cmap.map(ch) else {
            x += 0.5 * p.size;
            continue;
        };
        let mut rec = Recorder::default();
        if let Some(g) = outlines.get(gid) {
            // scaled at ppem = unitsPerEm: skrifa's unscaled mode rounds instanced points to
            // whole units, its scaled mode keeps 1/64 (fontTools keeps doubles)
            let _ = g.draw(DrawSettings::unhinted(Size::new(upm as f32), &location), &mut rec);
        }
        for ring in resolve_rings(pen_contours(&rec.0, tol_fu)) {
            out.push(ring.iter().map(|&(px, py)| (x + px * scale, -py * scale)).collect());
        }
        // the instancer writes hmtx as ints (otRound of advance + HVAR delta)
        let adv = (metrics.advance_width(gid).unwrap_or(0.0) as f64 + 0.5).floor();
        x += adv * scale + p.tracking_mm;
    }
    out
}

/// `_block`
fn block(p: &TextFillParams) -> Vec<Vec<Pt>> {
    let step = p.size * p.line_spacing;
    let mut rings: Vec<Vec<Pt>> = Vec::new();
    for (i, line) in p.text.split('\n').enumerate() {
        if line.is_empty() {
            continue;
        }
        let yoff = i as f64 * step;
        for r in line_rings(line, p) {
            rings.push(r.into_iter().map(|(x, y)| (x, y + yoff)).collect());
        }
    }
    if rings.is_empty() {
        return rings;
    }
    let minx = rings.iter().flatten().map(|q| q.0).fold(f64::INFINITY, f64::min);
    let miny = rings.iter().flatten().map(|q| q.1).fold(f64::INFINITY, f64::min);
    rings.into_iter().map(|r| r.into_iter().map(|(x, y)| (x - minx, y - miny)).collect()).collect()
}

pub struct TextFill;

impl SourceModule for TextFill {
    type P = TextFillParams;
    const ID: &'static str = "text_fill";

    fn generate(p: &TextFillParams) -> PathDocument {
        if py_strip(&p.text).is_empty() {
            return PathDocument { layers: vec![], width: None, height: None, source: "text_fill (empty)".into() };
        }
        let paths: Vec<Path> = block(p).into_iter().map(|r| Path::new(r, true)).collect();
        let w = paths.iter().flat_map(|q| q.points.iter().map(|p| p.0)).fold(None, |m: Option<f64>, v| Some(m.map_or(v, |m| m.max(v))));
        let h = paths.iter().flat_map(|q| q.points.iter().map(|p| p.1)).fold(None, |m: Option<f64>, v| Some(m.map_or(v, |m| m.max(v))));
        PathDocument {
            layers: vec![Layer::new(1, "text (filled)", "#0066cc", paths)],
            width: Some(w.unwrap_or(0.0)),
            height: Some(h.unwrap_or(0.0)),
            source: format!("text_fill {} chars ({})", p.text.chars().count(), p.font),
        }
    }
}
