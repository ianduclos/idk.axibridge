//! `glyphgram` <- axibridge/sources/glyphgram.py, with the narrow path of
//! vpype 1.15's `text_block` it calls (left aligned, no justification, no
//! hyphenation, `line_spacing=1.35`) and the ten Hershey fonts its `font`
//! Literal allows, embedded from vpype's pickles (`data/hershey/*.bin`,
//! written by `parity/export_fonts.py`; every value there is a small int).
//!
//! vpype's `LineCollection` keeps lines of 2+ points (`append` drops the
//! rest), offsets them by complex addition (component-wise) and scales real
//! and imaginary parts separately; `_word_wrap` groups runs by Python's
//! `str.isspace`. The module itself: soup text from `random.Random(seed *
//! 7919 + 13)`, densify, a bilinear random field, cut / drop / swap / warp,
//! mirror echoes, greedy chaining and one smoothing pass. `math.dist` /
//! `math.hypot` are CPython's (rule 1), centroids use `sum()` (rule 2),
//! paired `cos` / `sin` are out of line (rule 3), `a ** 1.6` is libm `pow`.

use crate::geom::{Layer, Path, PathDocument, Pt};
use crate::params::{ge_le, FromParams, Params};
use crate::pyfloat;
use crate::pyrandom::PyRandom;
use crate::registry::SourceModule;

pub const FONTS: &[&str] = &["futural", "rowmant", "scriptc", "gothiceng", "greek",
                             "japanese", "symbolic", "astrology", "music", "mathupp"];
const SOUP: &str = "abcdefghijklmnopqrstuvwxyzABCDEFGHKMRSWX023589&?!#@";

fn font_bytes(name: &str) -> &'static [u8] {
    match name {
        "futural" => include_bytes!("../../data/hershey/futural.bin"),
        "rowmant" => include_bytes!("../../data/hershey/rowmant.bin"),
        "scriptc" => include_bytes!("../../data/hershey/scriptc.bin"),
        "gothiceng" => include_bytes!("../../data/hershey/gothiceng.bin"),
        "greek" => include_bytes!("../../data/hershey/greek.bin"),
        "japanese" => include_bytes!("../../data/hershey/japanese.bin"),
        "symbolic" => include_bytes!("../../data/hershey/symbolic.bin"),
        "astrology" => include_bytes!("../../data/hershey/astrology.bin"),
        "music" => include_bytes!("../../data/hershey/music.bin"),
        _ => include_bytes!("../../data/hershey/mathupp.bin"),
    }
}

struct Glyph {
    lt: f64,
    rt: f64,
    /// lines of 2+ points (vpype's `append` drops shorter ones)
    lines: Vec<Vec<Pt>>,
}

struct Font {
    glyphs: Vec<Glyph>,
    max_height: f64,
}

fn load_font(name: &str) -> Font {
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

/// `_text_line(txt, font)` (spacing 0, extra 0)
fn text_line(txt: &str, font: &Font) -> Vec<Vec<Pt>> {
    let mut out = Vec::new();
    let mut x = 0.0f64;
    for ch in txt.chars() {
        let index = ch as i64 - 32;
        if !(0..96).contains(&index) {
            x += 0.0;
            continue;
        }
        let g = &font.glyphs[index as usize];
        let dx = x - g.lt;
        for l in &g.lines {
            out.push(l.iter().map(|&(a, b)| (a + dx, b + 0.0)).collect());
        }
        x += g.rt - g.lt + 0.0;
    }
    out
}

/// `LineCollection.bounds()[2]` or 0.0 when empty
fn xmax(lc: &[Vec<Pt>]) -> f64 {
    let mut m: Option<f64> = None;
    for l in lc {
        let mut lm = l[0].0;
        for &(x, _) in &l[1..] {
            if x > lm { lm = x; }
        }
        m = Some(match m { None => lm, Some(c) => pyfloat::max(c, lm) });
    }
    m.unwrap_or(0.0)
}

/// CPython `str.isspace` for one character
fn py_isspace(c: char) -> bool {
    matches!(c as u32, 0x09..=0x0D | 0x1C..=0x20 | 0x85 | 0xA0 | 0x1680 | 0x2000..=0x200A | 0x2028 | 0x2029
             | 0x202F | 0x205F | 0x3000)
}

/// `str.strip()` (Python whitespace)
fn py_strip(s: &str) -> &str {
    s.trim_matches(py_isspace)
}

/// `_word_wrap(paragraph, width, None, measure)`
fn word_wrap(paragraph: &str, width: f64, font: &Font) -> Vec<String> {
    let measure = |t: &str| xmax(&text_line(t, font));
    let mut result = Vec::new();
    for line in paragraph.split('\n') {
        if line.is_empty() {
            result.push("\n".to_string());
            continue;
        }
        // itertools.groupby(line, isspace)
        let mut fields: Vec<String> = Vec::new();
        let mut cur = String::new();
        let mut cur_ws: Option<bool> = None;
        for c in line.chars() {
            let w = py_isspace(c);
            if cur_ws == Some(w) {
                cur.push(c);
            } else {
                if cur_ws.is_some() {
                    fields.push(std::mem::take(&mut cur));
                }
                cur.push(c);
                cur_ws = Some(w);
            }
        }
        fields.push(cur);
        if fields.len() % 2 == 1 {
            fields.push(String::new());
        }
        let mut x = String::new();
        for k in 0..fields.len() / 2 {
            let (a, b) = (&fields[2 * k], &fields[2 * k + 1]);
            let w = measure(&format!("{x}{a}"));
            if w > width {
                if x.is_empty() {
                    result.push(a.clone());
                    continue;
                }
                result.push(std::mem::take(&mut x));
                x.push_str(a);
                x.push_str(b);
            } else {
                x.push_str(a);
                x.push_str(b);
            }
        }
        if !x.is_empty() {
            result.push(format!("{x}\n"));
        }
    }
    result
}

/// `vpype.text_block(paragraph, width, font_name, size, line_spacing=1.35)`
fn text_block(paragraph: &str, width: f64, font_name: &str, size: f64) -> Vec<Vec<Pt>> {
    let font = load_font(font_name);
    let sf = size / font.max_height;
    let width = width / sf;
    let lines = word_wrap(paragraph, width, &font);
    let spacing = 1.35 * font.max_height;
    let mut result: Vec<Vec<Pt>> = Vec::new();
    let mut y = 0.0f64;
    for line in &lines {
        for l in text_line(line, &font) {
            result.push(l.iter().map(|&(a, b)| (a + 0.0, b + y)).collect());
        }
        y += spacing;
    }
    for l in result.iter_mut() {
        for p in l.iter_mut() {
            p.0 *= sf;
            p.1 *= sf;
        }
    }
    result
}

pub struct GlyphGramParams {
    pub text: String,
    pub font: String,
    pub size: f64,
    pub width: f64,
    pub abstraction: f64,
    pub continuity: f64,
    pub echoes: i64,
    pub scatter: f64,
    pub soup_glyphs: i64,
    pub seed: i64,
}

impl FromParams for GlyphGramParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        Ok(GlyphGramParams {
            text: r.str("text", "")?,
            font: r.choice("font", "futural", FONTS)?,
            size: r.float("size", 18.0, ge_le(5.0, 80.0))?,
            width: r.float("width", 160.0, ge_le(40.0, 280.0))?,
            abstraction: r.float("abstraction", 0.65, ge_le(0.0, 1.0))?,
            continuity: r.float("continuity", 0.6, ge_le(0.0, 1.0))?,
            echoes: r.int("echoes", 1, ge_le(0.0, 4.0))?,
            scatter: r.float("scatter", 12.0, ge_le(0.0, 60.0))?,
            soup_glyphs: r.int("soup_glyphs", 48, ge_le(8.0, 200.0))?,
            seed: r.int("seed", 0, ge_le(0.0, 99999.0))?,
        })
    }
}

struct Field {
    x0: f64,
    y0: f64,
    cell: f64,
    gw: i64,
    gh: i64,
    g: Vec<f64>,
}

impl Field {
    fn new(x0: f64, y0: f64, x1: f64, y1: f64, cell: f64, rng: &mut PyRandom) -> Field {
        let cell = pyfloat::max(cell, 1e-6);
        let gw = ((x1 - x0) / cell) as i64 + 3;
        let gh = ((y1 - y0) / cell) as i64 + 3;
        let mut g = Vec::with_capacity((gw * gh * 4) as usize);
        for _ in 0..gh {
            for _ in 0..gw {
                for _ in 0..4 {
                    g.push(rng.uniform(-1.0, 1.0));
                }
            }
        }
        Field { x0, y0, cell, gw, gh, g }
    }

    fn v(&self, iy: i64, ix: i64, ch: usize) -> f64 {
        self.g[((iy * self.gw + ix) * 4) as usize + ch]
    }

    fn at(&self, x: f64, y: f64, ch: usize) -> f64 {
        let fx = pyfloat::min(pyfloat::max((x - self.x0) / self.cell, 0.0), self.gw as f64 - 2.001);
        let fy = pyfloat::min(pyfloat::max((y - self.y0) / self.cell, 0.0), self.gh as f64 - 2.001);
        let (ix, iy) = (fx as i64, fy as i64);
        let (tx, ty) = (fx - ix as f64, fy - iy as f64);
        self.v(iy, ix, ch) * (1.0 - tx) * (1.0 - ty) + self.v(iy, ix + 1, ch) * tx * (1.0 - ty)
            + self.v(iy + 1, ix, ch) * (1.0 - tx) * ty + self.v(iy + 1, ix + 1, ch) * tx * ty
    }
}

fn densify(pts: Vec<Pt>, step: f64) -> Vec<Pt> {
    if pts.len() < 2 {
        return pts;
    }
    let mut out = vec![pts[0]];
    for w in pts.windows(2) {
        let (a, b) = (w[0], w[1]);
        let n = 1i64.max((pyfloat::dist(a, b) / step) as i64);
        for k in 1..=n {
            let t = k as f64 / n as f64;
            out.push((a.0 + (b.0 - a.0) * t, a.1 + (b.1 - a.1) * t));
        }
    }
    out
}

fn smooth(pts: Vec<Pt>) -> Vec<Pt> {
    if pts.len() < 3 {
        return pts;
    }
    let mut out = vec![pts[0]];
    for w in pts.windows(3) {
        let (a, b, c) = (w[0], w[1], w[2]);
        out.push(((a.0 + 2.0 * b.0 + c.0) / 4.0, (a.1 + 2.0 * b.1 + c.1) / 4.0));
    }
    out.push(pts[pts.len() - 1]);
    out
}

fn cut(points: &[Pt], piece_len: f64, rng: &mut PyRandom) -> Vec<Vec<Pt>> {
    if points.len() < 2 {
        return vec![points.to_vec()];
    }
    let mut out = Vec::new();
    let mut cur = vec![points[0]];
    let mut budget = piece_len * rng.uniform(0.6, 1.4);
    for w in points.windows(2) {
        let (a, b) = (w[0], w[1]);
        cur.push(b);
        budget -= pyfloat::dist(a, b);
        if budget <= 0.0 && cur.len() >= 2 {
            out.push(std::mem::replace(&mut cur, vec![b]));
            budget = piece_len * rng.uniform(0.6, 1.4);
        }
    }
    if cur.len() >= 2 {
        out.push(cur);
    }
    out
}

fn centroid(pts: &[Pt]) -> Pt {
    let n = pts.len() as f64;
    (pyfloat::sum(pts.iter().map(|p| p.0)) / n, pyfloat::sum(pts.iter().map(|p| p.1)) / n)
}

fn chain(strokes: Vec<Vec<Pt>>, join_r: f64) -> Vec<Vec<Pt>> {
    if join_r <= 0.0 || strokes.len() < 2 {
        return strokes;
    }
    let mut pool = strokes;
    let mut out = Vec::new();
    while let Some(mut cur) = pool.pop() {
        let mut grown = true;
        while grown && !pool.is_empty() {
            grown = false;
            let (tx, ty) = cur[cur.len() - 1];
            let (mut best_i, mut best_flip, mut best_d) = (-1i64, false, join_r);
            for (i, s) in pool.iter().enumerate() {
                for (flip, (px, py)) in [(false, s[0]), (true, s[s.len() - 1])] {
                    let d = pyfloat::hypot(px - tx, py - ty);
                    if d < best_d {
                        best_i = i as i64;
                        best_flip = flip;
                        best_d = d;
                    }
                }
            }
            if best_i >= 0 {
                let s = pool.remove(best_i as usize);
                if best_flip { cur.extend(s.into_iter().rev()) } else { cur.extend(s) }
                grown = true;
            }
        }
        out.push(cur);
    }
    out
}

fn list_min(xs: impl Iterator<Item = f64>) -> f64 {
    let mut m: Option<f64> = None;
    for x in xs {
        m = Some(match m { None => x, Some(c) => pyfloat::min(c, x) });
    }
    m.expect("min of an empty sequence")
}

fn list_max(xs: impl Iterator<Item = f64>) -> f64 {
    let mut m: Option<f64> = None;
    for x in xs {
        m = Some(match m { None => x, Some(c) => pyfloat::max(c, x) });
    }
    m.expect("max of an empty sequence")
}

pub struct GlyphGram;

impl SourceModule for GlyphGram {
    type P = GlyphGramParams;
    const ID: &'static str = "glyphgram";

    fn generate(p: &GlyphGramParams) -> PathDocument {
        Self::try_generate(p).expect("glyphgram")
    }

    fn try_generate(p: &GlyphGramParams) -> Result<PathDocument, String> {
        let mut rng = PyRandom::new(p.seed as i128 * 7919 + 13);
        let a = p.abstraction;
        let mut text = py_strip(&p.text).to_string();
        if text.is_empty() {
            let soup: Vec<char> = SOUP.chars().collect();
            let mut words: Vec<String> = Vec::new();
            let mut n = 0i64;
            while n < p.soup_glyphs {
                let k = rng.randint(2, 7);
                let w: String = (0..k).map(|_| soup[rng.choice_index(soup.len())]).collect();
                n += w.chars().count() as i64;
                words.push(w);
            }
            text = words.join(" ");
        }
        let lc = text_block(&text, p.width, &p.font, p.size);
        if lc.is_empty() {
            return Err("ValueError: the chosen font renders none of this text — try soup (empty text)".into());
        }
        let step = pyfloat::min(pyfloat::max(p.size / 12.0, 0.8), 2.5);
        let strokes: Vec<Vec<Pt>> = lc.into_iter().map(|s| densify(s, step)).collect();
        let xs = || strokes.iter().flat_map(|s| s.iter().map(|q| q.0));
        let ys = || strokes.iter().flat_map(|s| s.iter().map(|q| q.1));
        let field = Field::new(list_min(xs()), list_min(ys()), list_max(xs()), list_max(ys()), p.size * 2.2, &mut rng);

        let piece_len = p.size * (2.6 - 2.2 * a);
        let drop_p = 0.02 + 0.25 * a * a;
        let rot_max = std::f64::consts::PI * pyfloat::pow(a, 1.6);
        let drift = p.scatter * a;
        let swap_p = 0.5 * pyfloat::max(a - 0.5, 0.0);

        let mut frags: Vec<Vec<Pt>> = Vec::new();
        for s in &strokes {
            frags.extend(cut(s, pyfloat::max(piece_len, 1.0), &mut rng));
        }
        let mut kept = Vec::with_capacity(frags.len());
        for f in frags {
            if rng.random() > drop_p {
                kept.push(f);
            }
        }
        let frags = if kept.is_empty() { vec![strokes[0].clone()] } else { kept };
        let mut homes: Vec<Pt> = frags.iter().map(|f| centroid(f)).collect();
        for i in 0..frags.len() {
            if rng.random() < swap_p {
                let j = rng.randrange(frags.len() as i64) as usize;
                homes.swap(i, j);
            }
        }
        let mut placed: Vec<Vec<Pt>> = Vec::with_capacity(frags.len());
        for (f, &(hx, hy)) in frags.iter().zip(&homes) {
            let (cx, cy) = centroid(f);
            let ang = rot_max * field.at(cx, cy, 2) + rng.uniform(-0.08, 0.08) * rot_max;
            let scale = 1.0 + 0.6 * a * field.at(cx, cy, 3);
            let (c, s) = (pyfloat::cos(ang), pyfloat::sin(ang));
            let mut warped = Vec::with_capacity(f.len());
            for &(x, y) in f {
                let (dx, dy) = ((x - cx) * scale, (y - cy) * scale);
                let (rx, ry) = (cx + dx * c - dy * s, cy + dx * s + dy * c);
                let (px, py) = (rx + (hx - cx), ry + (hy - cy));
                warped.push((px + drift * field.at(px, py, 0), py + drift * field.at(px, py, 1)));
            }
            placed.push(warped);
        }
        if !placed.is_empty() && p.echoes > 0 {
            let exs = || placed.iter().flat_map(|f| f.iter().map(|q| q.0));
            let eys = || placed.iter().flat_map(|f| f.iter().map(|q| q.1));
            let mx = (list_min(exs()) + list_max(exs())) / 2.0;
            let my = (list_min(eys()) + list_max(eys())) / 2.0;
            for _ in 0..p.echoes {
                let mut subset: Vec<usize> = Vec::new();
                for i in 0..placed.len() {
                    if rng.random() < 0.3 {
                        subset.push(i);
                    }
                }
                if subset.is_empty() {
                    subset.push(0);
                }
                let ang = rng.uniform(0.0, std::f64::consts::PI);
                let (c, s) = (pyfloat::cos(2.0 * ang), pyfloat::sin(2.0 * ang));
                for i in subset {
                    let e: Vec<Pt> = placed[i].iter()
                        .map(|&(x, y)| (mx + (x - mx) * c + (y - my) * s, my + (x - mx) * s - (y - my) * c)).collect();
                    placed.push(e);
                }
            }
        }
        let join_r = p.size * (0.12 + 1.1 * p.continuity);
        let placed: Vec<Vec<Pt>> = chain(placed, join_r).into_iter().map(smooth).collect();
        let minx = list_min(placed.iter().flat_map(|f| f.iter().map(|q| q.0)));
        let miny = list_min(placed.iter().flat_map(|f| f.iter().map(|q| q.1)));
        let (sx, sy) = (pyfloat::max(0.0, -minx), pyfloat::max(0.0, -miny));
        let paths = placed.into_iter()
            .map(|f| Path::new(f.into_iter().map(|(x, y)| (x + sx, y + sy)).collect(), false)).collect();
        Ok(PathDocument {
            layers: vec![Layer::new(1, "glyphgram", "#0066cc", paths)],
            source: format!("glyphgram:{} a={}", p.font, pyfloat::repr(p.abstraction)),
            ..Default::default()
        })
    }
}
