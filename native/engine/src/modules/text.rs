//! `text` <- axibridge/sources/text.py: CamBam stick fonts (fontTools outlines, `fontglyph`) and
//! vpype's Hershey fonts (`hershey`), multiline, the block shifted to the bed origin.
//!
//! Stick glyphs flatten at `flatten_tol` in FONT UNITS (Python passes the mm label straight to
//! `glyph_contours`), dedupe keys are `round(v, 3)` (`pyfloat::round_ndigits`, -0.0 folded into
//! 0.0 as Python's set equality does), and `min` / `max` over the points keep the first extreme
//! (rule 6). Hershey lines are `text_line(line, font, size, spacing=tracking)`: `_text_line`
//! scaled by `size / max_height`, real and imaginary parts separately.

use std::collections::HashSet;

use crate::geom::{Layer, Path, PathDocument, Pt};
use crate::params::{ge_le, FromParams, Params};
use crate::pyfloat::round_ndigits;
use crate::registry::SourceModule;
use super::fontglyph::{pen_contours, stick_font, STICK_IDS};
use super::hershey::{load_font, py_strip, text_line, FONT_NAMES};

pub struct TextParams {
    pub text: String,
    pub font: String,
    pub size: f64,
    pub line_spacing: f64,
    pub tracking_mm: f64,
    pub dedupe: bool,
    pub flatten_tol: f64,
}

/// `_FONT_IDS`: the stick ids, then `sorted(vpype.FONT_NAMES)`
pub fn font_ids() -> &'static [&'static str] {
    static IDS: std::sync::OnceLock<Vec<&'static str>> = std::sync::OnceLock::new();
    IDS.get_or_init(|| STICK_IDS.iter().chain(FONT_NAMES).copied().collect())
}

impl FromParams for TextParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        Ok(TextParams {
            text: r.str_len("text", Some(""), 0, 2000)?,
            font: r.choice("font", "stick3", font_ids())?,
            size: r.float("size", 10.0, ge_le(1.0, 100.0))?,
            line_spacing: r.float("line_spacing", 1.2, ge_le(0.5, 3.0))?,
            tracking_mm: r.float("tracking_mm", 0.0, ge_le(-5.0, 10.0))?,
            dedupe: r.bool("dedupe", true)?,
            flatten_tol: r.float("flatten_tol", 0.05, ge_le(0.02, 1.0))?,
        })
    }
}

type Key = (u64, u64, u64, u64);

/// `round(v, 3)` as a set-key component (`-0.0 == 0.0` in Python's set).
///
/// Fast path, exact: when `y = v * 1000.0` (one rounding, at most half an ulp of y off the exact
/// product) is clearly away from a half, the exact product rounds to the same integer `r`, and
/// `r / 1000.0` (r exact, one correctly rounded division) is the correctly rounded reading of
/// the decimal `r e-3` that CPython's `round` returns. Near a half, the exact-decimal formatting
/// of `pyfloat::round_ndigits` decides.
fn kc(v: f64) -> u64 {
    let y = v * 1000.0;
    let r = y.round_ties_even();
    let q = if y.abs() < 1e9 && (y - r).abs() < 0.49 { r / 1000.0 } else { round_ndigits(v, 3) };
    (q + 0.0).to_bits()
}

/// `_dedupe_segments`
fn dedupe_segments(contours: Vec<Vec<Pt>>, seen: &mut HashSet<Key>) -> Vec<Vec<Pt>> {
    let mut out = Vec::new();
    for contour in contours {
        let mut cur: Vec<Pt> = Vec::new();
        for w in contour.windows(2) {
            let (a, b) = (w[0], w[1]);
            let key = (kc(a.0), kc(a.1), kc(b.0), kc(b.1));
            let rkey = (key.2, key.3, key.0, key.1);
            if seen.contains(&key) || seen.contains(&rkey) {
                continue;
            }
            seen.insert(key);
            if !cur.is_empty() && *cur.last().unwrap() != a {
                if cur.len() >= 2 {
                    out.push(std::mem::take(&mut cur));
                }
                cur.clear();
            }
            if cur.is_empty() {
                cur.push(a);
            }
            cur.push(b);
        }
        if cur.len() >= 2 {
            out.push(cur);
        }
    }
    out
}

/// `_stick_line`. Python's `seen` set is per `_dedupe_segments` call, i.e. per glyph.
fn stick_line(text: &str, font_id: &str, size: f64, tracking: f64, dedupe: bool, tol: f64) -> Vec<Vec<Pt>> {
    let font = stick_font(font_id);
    let scale = size / font.units_per_em;
    let mut out = Vec::new();
    let mut x = 0.0f64;
    for ch in text.chars() {
        let Some(&gi) = font.cmap.get(&(ch as u32)) else {
            x += 0.5 * size;
            continue;
        };
        let g = &font.glyphs[gi];
        let mut contours = pen_contours(&g.ops, tol);
        if dedupe {
            contours = dedupe_segments(contours, &mut HashSet::new());
        }
        for c in contours {
            out.push(c.iter().map(|&(px, py)| (x + px * scale, -py * scale)).collect());
        }
        x += g.advance * scale + tracking;
    }
    out
}

/// `vpype.text_line(txt, font, size=size, spacing=tracking)` as (x, y) lists
fn hershey_line(text: &str, font_name: &str, size: f64, tracking: f64) -> Vec<Vec<Pt>> {
    let font = load_font(font_name);
    let sf = size / font.max_height;
    let mut lc = text_line(text, font, tracking);
    for l in lc.iter_mut() {
        for p in l.iter_mut() {
            p.0 *= sf;
            p.1 *= sf;
        }
    }
    lc
}

/// `_block`
fn block(p: &TextParams) -> Vec<Vec<Pt>> {
    let step = p.size * p.line_spacing;
    let stick = STICK_IDS.contains(&p.font.as_str());
    let mut paths: Vec<Vec<Pt>> = Vec::new();
    for (i, line) in p.text.split('\n').enumerate() {
        if line.is_empty() {
            continue;
        }
        let yoff = i as f64 * step;
        let segs = if stick {
            stick_line(line, &p.font, p.size, p.tracking_mm, p.dedupe, p.flatten_tol)
        } else {
            hershey_line(line, &p.font, p.size, p.tracking_mm)
        };
        for seg in segs {
            if seg.len() >= 2 {
                paths.push(seg.into_iter().map(|(x, y)| (x, y + yoff)).collect());
            }
        }
    }
    if paths.is_empty() {
        return paths;
    }
    let first_min = |f: fn(&Pt) -> f64| {
        let mut it = paths.iter().flatten().map(f);
        let mut m = it.next().unwrap();
        for v in it {
            if v < m {
                m = v;
            }
        }
        m
    };
    let minx = first_min(|p| p.0);
    let miny = first_min(|p| p.1);
    paths.into_iter().map(|s| s.into_iter().map(|(x, y)| (x - minx, y - miny)).collect()).collect()
}

/// builtin `max(xs)` (first maximum), 0.0 when empty
fn first_max(mut it: impl Iterator<Item = f64>) -> f64 {
    let Some(mut m) = it.next() else { return 0.0 };
    for v in it {
        if v > m {
            m = v;
        }
    }
    m
}

pub struct Text;

impl SourceModule for Text {
    type P = TextParams;
    const ID: &'static str = "text";

    fn generate(p: &TextParams) -> PathDocument {
        if py_strip(&p.text).is_empty() {
            return PathDocument { layers: vec![], width: None, height: None, source: "text (empty)".into() };
        }
        let paths: Vec<Path> = block(p).into_iter().map(|s| Path::new(s, false)).collect();
        let w = first_max(paths.iter().flat_map(|q| q.points.iter().map(|p| p.0)));
        let h = first_max(paths.iter().flat_map(|q| q.points.iter().map(|p| p.1)));
        PathDocument {
            layers: vec![Layer::new(1, "text", "#0066cc", paths)],
            width: Some(w),
            height: Some(h),
            source: format!("text {} chars ({})", p.text.chars().count(), p.font),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn fast_round3_matches_exact_decimal_rounding() {
        let mut s = 0x9E3779B97F4A7C15u64;
        let mut vals: Vec<f64> = vec![0.0005, 0.0015, 1.2345, -1.2345, 2.675, -0.0004, 0.0, -0.0, 999.9995];
        for _ in 0..200_000 {
            s ^= s << 13;
            s ^= s >> 7;
            s ^= s << 17;
            let u = (s >> 11) as f64 / (1u64 << 53) as f64;
            vals.push((u - 0.5) * 2400.0);
            vals.push(((u * 2_000_000.0).round() + 0.5) / 1000.0); // exact-looking halves
        }
        for v in vals {
            assert_eq!(kc(v), (round_ndigits(v, 3) + 0.0).to_bits(), "{v:?}");
        }
    }
}
