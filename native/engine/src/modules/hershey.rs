//! vpype 1.15's Hershey fonts and `_text_line`, shared by `glyphgram` and `text`.
//!
//! The fonts are embedded from vpype's pickles (`data/hershey/<name>.bin`, written by
//! `parity/export_fonts.py`; every value there is a small int). vpype's `LineCollection` keeps
//! lines of 2+ points (`append` drops the rest), offsets them by complex addition (component-wise).

use std::collections::HashMap;
use std::sync::{Mutex, OnceLock};

use crate::geom::Pt;

/// `sorted(vpype.FONT_NAMES)`
pub const FONT_NAMES: &[&str] = &["astrology", "cursive", "cyrilc_1", "cyrillic", "futural", "futuram", "gothgbt", "gothgrt", "gothiceng", "gothicger", "gothicita", "gothitt", "greek", "greekc", "greeks", "japanese", "markers", "mathlow", "mathupp", "meteorology", "music", "rowmand", "rowmans", "rowmant", "scriptc", "scripts", "symbolic", "timesg", "timesi", "timesib", "timesr", "timesrb"];

fn font_bytes(name: &str) -> &'static [u8] {
    match name {
        "astrology" => include_bytes!("../../data/hershey/astrology.bin"),
        "cursive" => include_bytes!("../../data/hershey/cursive.bin"),
        "cyrilc_1" => include_bytes!("../../data/hershey/cyrilc_1.bin"),
        "cyrillic" => include_bytes!("../../data/hershey/cyrillic.bin"),
        "futural" => include_bytes!("../../data/hershey/futural.bin"),
        "futuram" => include_bytes!("../../data/hershey/futuram.bin"),
        "gothgbt" => include_bytes!("../../data/hershey/gothgbt.bin"),
        "gothgrt" => include_bytes!("../../data/hershey/gothgrt.bin"),
        "gothiceng" => include_bytes!("../../data/hershey/gothiceng.bin"),
        "gothicger" => include_bytes!("../../data/hershey/gothicger.bin"),
        "gothicita" => include_bytes!("../../data/hershey/gothicita.bin"),
        "gothitt" => include_bytes!("../../data/hershey/gothitt.bin"),
        "greek" => include_bytes!("../../data/hershey/greek.bin"),
        "greekc" => include_bytes!("../../data/hershey/greekc.bin"),
        "greeks" => include_bytes!("../../data/hershey/greeks.bin"),
        "japanese" => include_bytes!("../../data/hershey/japanese.bin"),
        "markers" => include_bytes!("../../data/hershey/markers.bin"),
        "mathlow" => include_bytes!("../../data/hershey/mathlow.bin"),
        "mathupp" => include_bytes!("../../data/hershey/mathupp.bin"),
        "meteorology" => include_bytes!("../../data/hershey/meteorology.bin"),
        "music" => include_bytes!("../../data/hershey/music.bin"),
        "rowmand" => include_bytes!("../../data/hershey/rowmand.bin"),
        "rowmans" => include_bytes!("../../data/hershey/rowmans.bin"),
        "rowmant" => include_bytes!("../../data/hershey/rowmant.bin"),
        "scriptc" => include_bytes!("../../data/hershey/scriptc.bin"),
        "scripts" => include_bytes!("../../data/hershey/scripts.bin"),
        "symbolic" => include_bytes!("../../data/hershey/symbolic.bin"),
        "timesg" => include_bytes!("../../data/hershey/timesg.bin"),
        "timesi" => include_bytes!("../../data/hershey/timesi.bin"),
        "timesib" => include_bytes!("../../data/hershey/timesib.bin"),
        "timesr" => include_bytes!("../../data/hershey/timesr.bin"),
        "timesrb" => include_bytes!("../../data/hershey/timesrb.bin"),
        _ => panic!("no Hershey font {name:?}"),
    }
}


pub struct Glyph {
    pub lt: f64,
    pub rt: f64,
    /// lines of 2+ points (vpype's `append` drops shorter ones)
    pub lines: Vec<Vec<Pt>>,
}

pub struct Font {
    pub glyphs: Vec<Glyph>,
    pub max_height: f64,
}

/// The font, parsed once per process.
pub fn load_font(name: &str) -> &'static Font {
    static CACHE: OnceLock<Mutex<HashMap<String, &'static Font>>> = OnceLock::new();
    let mut m = CACHE.get_or_init(Default::default).lock().unwrap();
    if let Some(f) = m.get(name) {
        return f;
    }
    let f: &'static Font = Box::leak(Box::new(parse_font(name)));
    m.insert(name.to_string(), f);
    f
}

fn parse_font(name: &str) -> Font {
    let b = font_bytes(name);
    let mut pos = 0usize;
    let mut u16_ = || { let v = u16::from_le_bytes([b[pos], b[pos + 1]]); pos += 2; v };
    let n = u16_() as usize;
    let mut raw: Vec<(i16, i16, Vec<Vec<(i16, i16)>>)> = Vec::with_capacity(n);
    for _ in 0..n {
        let lt = u16_() as i16;
        let rt = u16_() as i16;
        let nl = u16_() as usize;
        let mut lines = Vec::with_capacity(nl);
        for _ in 0..nl {
            let np = u16_() as usize;
            let mut pts = Vec::with_capacity(np);
            for _ in 0..np {
                let x = u16_() as i16;
                let y = u16_() as i16;
                pts.push((x, y));
            }
            lines.push(pts);
        }
        raw.push((lt, rt, lines));
    }
    let glyphs: Vec<Glyph> = raw.into_iter().map(|(lt, rt, lines)| Glyph {
        lt: lt as f64,
        rt: rt as f64,
        lines: lines.into_iter().filter(|l| l.len() > 1)
            .map(|l| l.into_iter().map(|(x, y)| (x as f64, y as f64)).collect()).collect(),
    }).collect();
    // all_glyphs.height(): max of per-line imag maxima - min of per-line minima
    let (mut lo, mut hi) = (f64::INFINITY, f64::NEG_INFINITY);
    let mut any = false;
    for g in &glyphs {
        for l in &g.lines {
            any = true;
            for &(_, y) in l {
                if y < lo { lo = y; }
                if y > hi { hi = y; }
            }
        }
    }
    Font { glyphs, max_height: if any { hi - lo } else { 0.0 } }
}

/// `_text_line(txt, font, spacing)` (extra 0): x starts at 0, unmapped characters advance by
/// `spacing` only.
pub fn text_line(txt: &str, font: &Font, spacing: f64) -> Vec<Vec<Pt>> {
    let mut out = Vec::new();
    let mut x = 0.0f64;
    for ch in txt.chars() {
        let index = ch as i64 - 32;
        if !(0..96).contains(&index) {
            x += spacing;
            continue;
        }
        let g = &font.glyphs[index as usize];
        let dx = x - g.lt;
        for l in &g.lines {
            out.push(l.iter().map(|&(a, b)| (a + dx, b + 0.0)).collect());
        }
        x += g.rt - g.lt + spacing;
    }
    out
}

/// CPython `str.isspace` for one character
pub fn py_isspace(c: char) -> bool {
    matches!(c as u32, 0x09..=0x0D | 0x1C..=0x20 | 0x85 | 0xA0 | 0x1680 | 0x2000..=0x200A | 0x2028 | 0x2029
             | 0x202F | 0x205F | 0x3000)
}

/// `str.strip()` (Python whitespace)
pub fn py_strip(s: &str) -> &str {
    s.trim_matches(py_isspace)
}

