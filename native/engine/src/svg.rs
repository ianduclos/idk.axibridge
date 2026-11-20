//! The project folder's SVG reader: `svg_io.doc_from_svg` (svgelements 1.9.6,
//! `reify=True`, `ppi=96`) for the SVG the engine itself writes, and nothing
//! more.
//!
//! What it reads: `project_io.snapshot_svg` (every `sources/gen-*.svg`: a root
//! `<svg width="Wmm" height="Hmm" viewBox="0 0 W H">`, one `<g>`, `<path d="M
//! x y L x y ... [Z]" fill=...>`), and line-only uploads in the same shape
//! (top-level `<g>` layers, absolute `M`/`L`/`H`/`V`/`Z`, `fill` attributes
//! inherited from groups). Anything else (curves, relative commands,
//! `transform` / `style` / `class` attributes, CSS, shapes other than
//! `<path>`, `preserveAspectRatio`, percentage sizes) is refused with an
//! error naming it, never approximated: a refused file makes the project
//! unsupported, it does not make it different.
//!
//! Exactness (each checked by `parity.py --svg` on every snapshot file in the
//! owner's projects and on synthetic snapshots):
//!
//! * a length in mm is `amount * 96.0 * 0.0393701` (svgelements' own
//!   constant, NOT 96/25.4); the reader divides by `1.0 * 96.0 * 0.0393701`;
//! * the viewBox becomes a transform STRING (`Viewbox.viewbox_transform`,
//!   every number through `Length.str` = `"%.12f"` with zeros stripped) that
//!   is parsed back, op by op, with `Matrix.pre_cat` (`matrix_multiply`
//!   literally, including its `* 0` and `* 1` terms);
//! * a point is `x * a + y * c + 1 * e` (`Matrix.point_in_matrix_space`);
//! * numbers are `float()` of svgelements' `PATTERN_FLOAT` tokens (Rust's
//!   `parse::<f64>` is correctly rounded, as `float()` is);
//! * a subpath keeps `Move` + `Line` ends; `Z` appends the first point only if
//!   it differs from the last; fewer than 2 points are dropped (a one-point
//!   snapshot path does not survive a load: Python's behaviour, ported);
//! * `filled` = the element's inherited fill is a colour with alpha > 0, and
//!   the subpath was closed by `Z`.

use crate::geom::{Path, Pt};

/// svgelements' `Matrix`: x' = a x + c y + e, y' = b x + d y + f.
#[derive(Clone, Copy, Debug, PartialEq)]
struct Matrix {
    a: f64,
    b: f64,
    c: f64,
    d: f64,
    e: f64,
    f: f64,
}

impl Matrix {
    const IDENTITY: Matrix = Matrix { a: 1.0, b: 0.0, c: 0.0, d: 1.0, e: 0.0, f: 0.0 };

    /// `Matrix.matrix_multiply(m, s)`, term for term.
    fn multiply(m: &Matrix, s: &Matrix) -> Matrix {
        Matrix {
            a: s.a * m.a + s.c * m.b + s.e * 0.0,
            c: s.a * m.c + s.c * m.d + s.e * 0.0,
            e: s.a * m.e + s.c * m.f + s.e * 1.0,
            b: s.b * m.a + s.d * m.b + s.f * 0.0,
            d: s.b * m.c + s.d * m.d + s.f * 0.0,
            f: s.b * m.e + s.d * m.f + s.f * 1.0,
        }
    }

    /// `pre_cat(mx)`: self = matrix_multiply(mx, self)
    fn pre_cat(&mut self, mx: &Matrix) {
        *self = Matrix::multiply(mx, self);
    }

    #[inline]
    fn apply(&self, x: f64, y: f64) -> Pt {
        // `v0[0] * a + v0[1] * c + 1 * e`: `1 * e` is e exactly
        (x * self.a + y * self.c + self.e, x * self.b + y * self.d + self.f)
    }
}

/// `Length.str` for a float: `"%.12f"`, then trailing zeros and dot stripped.
fn length_str(x: f64) -> String {
    let s = format!("{x:.12}");
    if s.contains('.') { s.trim_end_matches('0').trim_end_matches('.').to_string() } else { s }
}

/// `float(Length.str(x))`: the value after its trip through the transform string.
fn via_str(x: f64) -> Result<f64, String> {
    length_str(x).parse::<f64>().map_err(|e| format!("transform number: {e}"))
}

/// svgelements' mm constant: `Length("1mm").value(ppi=96.0)`.
pub fn se_px_per_mm() -> f64 {
    std::hint::black_box(1.0f64) * 96.0 * 0.0393701
}

// --- a minimal XML reader ------------------------------------------------------

#[derive(Debug)]
struct Element {
    name: String,
    attrs: Vec<(String, String)>,
    children: Vec<Element>,
}

impl Element {
    fn attr(&self, k: &str) -> Option<&str> {
        self.attrs.iter().find(|(n, _)| n == k).map(|(_, v)| v.as_str())
    }
}

fn decode_entities(s: &str) -> Result<String, String> {
    if !s.contains('&') {
        return Ok(s.to_string());
    }
    let mut out = String::new();
    let mut rest = s;
    while let Some(i) = rest.find('&') {
        out.push_str(&rest[..i]);
        let j = rest[i..].find(';').ok_or("svg: bad entity")? + i;
        let ent = &rest[i + 1..j];
        match ent {
            "amp" => out.push('&'),
            "lt" => out.push('<'),
            "gt" => out.push('>'),
            "quot" => out.push('"'),
            "apos" => out.push('\''),
            _ if ent.starts_with("#x") => out.push(
                char::from_u32(u32::from_str_radix(&ent[2..], 16).map_err(|e| e.to_string())?).ok_or("svg: entity")?),
            _ if ent.starts_with('#') => out.push(
                char::from_u32(ent[1..].parse::<u32>().map_err(|e| e.to_string())?).ok_or("svg: entity")?),
            _ => return Err(format!("svg: unsupported entity &{ent};")),
        }
        rest = &rest[j + 1..];
    }
    out.push_str(rest);
    Ok(out)
}

fn parse_xml(text: &str) -> Result<Element, String> {
    let b = text.as_bytes();
    let mut pos = 0usize;
    // stack of open elements; a synthetic document root holds the top level
    let mut stack: Vec<Element> = vec![Element { name: String::new(), attrs: vec![], children: vec![] }];
    while pos < b.len() {
        if b[pos] != b'<' {
            pos += 1; // character data: ignored (titles, whitespace)
            continue;
        }
        let rest = &text[pos..];
        if rest.starts_with("<!--") {
            pos += rest.find("-->").ok_or("svg: unterminated comment")? + 3;
        } else if rest.starts_with("<?") {
            pos += rest.find("?>").ok_or("svg: unterminated <?")? + 2;
        } else if rest.starts_with("<![CDATA[") {
            return Err("svg: CDATA not supported".into());
        } else if rest.starts_with("<!") {
            if rest.starts_with("<!DOCTYPE") && rest[..rest.find('>').unwrap_or(0)].contains('[') {
                return Err("svg: DOCTYPE with internal subset not supported".into());
            }
            pos += rest.find('>').ok_or("svg: unterminated <!")? + 1;
        } else if rest.starts_with("</") {
            let end = rest.find('>').ok_or("svg: unterminated end tag")?;
            let name = rest[2..end].trim();
            let el = stack.pop().ok_or("svg: unbalanced")?;
            if el.name != name || stack.is_empty() {
                return Err(format!("svg: mismatched </{name}>"));
            }
            stack.last_mut().unwrap().children.push(el);
            pos += end + 1;
        } else {
            // start tag: name, attributes, optional self-close
            let mut i = pos + 1;
            while i < b.len() && !b[i].is_ascii_whitespace() && b[i] != b'>' && b[i] != b'/' {
                i += 1;
            }
            let name = text[pos + 1..i].to_string();
            let mut attrs = Vec::new();
            loop {
                while i < b.len() && b[i].is_ascii_whitespace() {
                    i += 1;
                }
                if i >= b.len() {
                    return Err("svg: unterminated tag".into());
                }
                if b[i] == b'>' {
                    i += 1;
                    stack.push(Element { name, attrs, children: vec![] });
                    break;
                }
                if b[i] == b'/' {
                    if b.get(i + 1) != Some(&b'>') {
                        return Err("svg: bad tag".into());
                    }
                    i += 2;
                    stack.last_mut().unwrap().children.push(Element { name, attrs, children: vec![] });
                    break;
                }
                let k0 = i;
                while i < b.len() && b[i] != b'=' && !b[i].is_ascii_whitespace() && b[i] != b'>' {
                    i += 1;
                }
                let key = text[k0..i].to_string();
                while i < b.len() && b[i].is_ascii_whitespace() {
                    i += 1;
                }
                if b.get(i) != Some(&b'=') {
                    return Err(format!("svg: attribute {key} without value"));
                }
                i += 1;
                while i < b.len() && b[i].is_ascii_whitespace() {
                    i += 1;
                }
                let q = *b.get(i).ok_or("svg: unterminated attribute")?;
                if q != b'"' && q != b'\'' {
                    return Err("svg: unquoted attribute".into());
                }
                let v0 = i + 1;
                let v1 = v0 + text[v0..].find(q as char).ok_or("svg: unterminated attribute")?;
                attrs.push((key, decode_entities(&text[v0..v1])?));
                i = v1 + 1;
            }
            pos = i;
        }
    }
    if stack.len() != 1 {
        return Err("svg: unclosed elements".into());
    }
    let mut doc = stack.pop().unwrap();
    let mut roots: Vec<Element> = doc.children.drain(..).filter(|e| e.name == "svg").collect();
    if roots.len() != 1 {
        return Err("svg: expected one <svg> root".into());
    }
    Ok(roots.pop().unwrap())
}

// --- lengths, numbers, colours ---------------------------------------------------

/// The longest `[-+]?[0-9]*\.?[0-9]+(?:[eE][-+]?[0-9]+)?` match at `s[i..]`.
fn float_token(s: &[u8], i: usize) -> Option<usize> {
    let mut j = i;
    if j < s.len() && (s[j] == b'-' || s[j] == b'+') {
        j += 1;
    }
    let int0 = j;
    while j < s.len() && s[j].is_ascii_digit() {
        j += 1;
    }
    let int_digits = j - int0;
    let mut end = if int_digits > 0 { Some(j) } else { None };
    if j < s.len() && s[j] == b'.' {
        let f0 = j + 1;
        let mut k = f0;
        while k < s.len() && s[k].is_ascii_digit() {
            k += 1;
        }
        if k > f0 {
            end = Some(k);
        }
        // "1." alone: the regex backtracks to "1" (the dot needs a digit after)
    }
    let mut e = end?;
    if e < s.len() && (s[e] == b'e' || s[e] == b'E') {
        let mut k = e + 1;
        if k < s.len() && (s[k] == b'-' || s[k] == b'+') {
            k += 1;
        }
        let d0 = k;
        while k < s.len() && s[k].is_ascii_digit() {
            k += 1;
        }
        if k > d0 {
            e = k;
        }
    }
    Some(e)
}

fn parse_float(tok: &str) -> Result<f64, String> {
    tok.parse::<f64>().map_err(|e| format!("svg number {tok:?}: {e}"))
}

/// `Length(v).value(ppi=96.0)` for the units this reader accepts.
fn length_px(v: &str) -> Result<f64, String> {
    let v = v.trim();
    let b = v.as_bytes();
    let end = float_token(b, 0).ok_or_else(|| format!("svg: bad length {v:?}"))?;
    let amount = parse_float(&v[..end])?;
    let ppi = 96.0f64;
    match &v[end..] {
        "mm" => Ok(amount * ppi * 0.0393701),
        "cm" => Ok(amount * ppi * 0.393701),
        "in" => Ok(amount * ppi),
        "" | "px" => Ok(amount),
        "pt" => Ok(amount * 4.0 / 3.0),
        "pc" => Ok(amount * 16.0),
        u => Err(format!("svg: unsupported length unit {u:?}")),
    }
}

/// Fill colour -> "is a colour with alpha > 0" (`shape.fill.value is not None
/// and shape.fill.alpha > 0`).
fn fill_paints(v: &str) -> Result<bool, String> {
    let v = v.trim();
    let lower = v.to_ascii_lowercase();
    if lower == "none" {
        return Ok(false);
    }
    if lower == "transparent" {
        return Ok(false);
    }
    if let Some(h) = lower.strip_prefix('#') {
        if !h.bytes().all(|c| c.is_ascii_hexdigit()) {
            return Err(format!("svg: bad colour {v:?}"));
        }
        return match h.len() {
            3 | 6 => Ok(true),
            4 => Ok(u8::from_str_radix(&h[3..4], 16).unwrap() > 0),
            8 => Ok(u8::from_str_radix(&h[6..8], 16).unwrap() > 0),
            _ => Err(format!("svg: bad colour {v:?}")),
        };
    }
    if !lower.is_empty() && lower.bytes().all(|c| c.is_ascii_alphabetic()) && lower != "currentcolor" && lower != "inherit" {
        return Ok(true); // a CSS colour keyword (all opaque)
    }
    Err(format!("svg: unsupported fill {v:?}"))
}

// --- path data ---------------------------------------------------------------------

/// One `<path d>` -> subpaths (transformed by `m`, px), each with its
/// "closed by Z" flag; `Z` appends the first point at once when it differs
/// from the last (as `_shape_to_paths` does). Absolute M / L / H / V / Z only.
fn parse_d(d: &str, m: &Matrix) -> Result<Vec<(Vec<Pt>, bool)>, String> {
    let s = d.as_bytes();
    let mut i = 0usize;
    let mut subs: Vec<(Vec<Pt>, bool)> = Vec::new();
    let mut cur: Option<(Vec<Pt>, bool)> = None;
    let mut pen: Pt = (0.0, 0.0);
    let mut start: Pt = (0.0, 0.0);
    let skip = |i: &mut usize| {
        while *i < s.len() && matches!(s[*i], b' ' | b',' | b'\t' | b'\n' | b'\r' | 0x0c) {
            *i += 1;
        }
    };
    let number = |i: &mut usize| -> Result<Option<f64>, String> {
        skip(i);
        match float_token(s, *i) {
            Some(e) => {
                let v = parse_float(std::str::from_utf8(&s[*i..e]).unwrap())?;
                *i = e;
                Ok(Some(v))
            }
            None => Ok(None),
        }
    };
    let mut cmd: Option<u8> = None;
    loop {
        skip(&mut i);
        if i >= s.len() {
            break;
        }
        let c = s[i];
        if c.is_ascii_alphabetic() {
            i += 1;
            match c {
                b'M' | b'L' | b'H' | b'V' => cmd = Some(c),
                b'Z' | b'z' => {
                    if let Some((pts, closed)) = cur.as_mut() {
                        *closed = true;
                        if !pts.is_empty() && pts[0] != pts[pts.len() - 1] {
                            pts.push(pts[0]);
                        }
                    }
                    pen = start;
                    cmd = None;
                    continue;
                }
                other => return Err(format!("svg: path command {:?} not supported", other as char)),
            }
        }
        let Some(k) = cmd else {
            return Err("svg: path data without a command".into());
        };
        match k {
            b'M' => {
                let Some(x) = number(&mut i)? else { continue };
                let y = number(&mut i)?.ok_or("svg: odd coordinate count")?;
                if let Some(sp) = cur.take() {
                    subs.push(sp);
                }
                cur = Some((vec![m.apply(x, y)], false));
                pen = (x, y);
                start = pen;
                cmd = Some(b'L'); // further pairs are implicit linetos
            }
            b'L' => {
                let Some(x) = number(&mut i)? else { return Err("svg: L without coordinates".into()) };
                let y = number(&mut i)?.ok_or("svg: odd coordinate count")?;
                pen = (x, y);
                cur.as_mut().ok_or("svg: L before M")?.0.push(m.apply(pen.0, pen.1));
            }
            b'H' => {
                let Some(x) = number(&mut i)? else { return Err("svg: H without coordinate".into()) };
                pen = (x, pen.1);
                cur.as_mut().ok_or("svg: H before M")?.0.push(m.apply(pen.0, pen.1));
            }
            b'V' => {
                let Some(y) = number(&mut i)? else { return Err("svg: V without coordinate".into()) };
                pen = (pen.0, y);
                cur.as_mut().ok_or("svg: V before M")?.0.push(m.apply(pen.0, pen.1));
            }
            _ => unreachable!(),
        }
    }
    if let Some(sp) = cur.take() {
        subs.push(sp);
    }
    Ok(subs)
}

/// A layer of a read SVG: `(layer id, paths)` as `doc_from_svg` numbers them
/// (top-level groups with paths are 1, 2, ...; loose shapes last).
pub type SvgLayer = (i64, Vec<Path>);

const IGNORED: &[&str] = &["title", "desc", "metadata", "sodipodi:namedview"];
const ATTRS_IGNORED: &[&str] = &[
    "id", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin", "stroke-miterlimit", "stroke-dasharray",
    "stroke-opacity", "inkscape:label", "inkscape:groupmode", "data-name", "xmlns", "version", "fill-rule",
];

fn check_attrs(el: &Element, extra: &[&str]) -> Result<(), String> {
    for (k, _) in &el.attrs {
        if k == "fill" || ATTRS_IGNORED.contains(&k.as_str()) || extra.contains(&k.as_str()) || k.starts_with("xmlns:") {
            continue;
        }
        return Err(format!("svg: <{}> attribute {k:?} not supported", el.name));
    }
    Ok(())
}

/// `svg_io.doc_from_svg(text)`: the layers, coordinates in mm.
pub fn read_svg(text: &str) -> Result<Vec<SvgLayer>, String> {
    let root = parse_xml(text)?;
    check_attrs(&root, &["width", "height", "viewBox", "x", "y"])?;
    if root.attr("x").is_some() || root.attr("y").is_some() {
        return Err("svg: root x / y not supported".into());
    }
    // the viewport transform string (svgelements `viewbox_transform`)
    let mut m = Matrix::IDENTITY;
    if let Some(vb) = root.attr("viewBox") {
        let vb_s = vb.as_bytes();
        let mut dims = Vec::new();
        let mut i = 0;
        while i < vb_s.len() {
            match float_token(vb_s, i) {
                Some(e) => {
                    dims.push(parse_float(&vb[i..e])?);
                    i = e;
                }
                None => i += 1,
            }
        }
        if dims.len() < 4 {
            return Err("svg: viewBox needs 4 numbers".into());
        }
        let (Some(w), Some(h)) = (root.attr("width"), root.attr("height")) else {
            return Err("svg: a viewBox without width and height is not supported".into());
        };
        let (e_w, e_h) = (length_px(w)?, length_px(h)?);
        let (vb_x, vb_y, vb_w, vb_h) = (dims[0], dims[1], dims[2], dims[3]);
        let sx0 = e_w / vb_w;
        let sy0 = e_h / vb_h;
        // align xMidYMid, meet: min(scale_x, scale_y) (first on ties)
        let s = if sy0 < sx0 { sy0 } else { sx0 };
        let (sx, sy) = (s, s);
        let mut tx = 0.0 - vb_x * sx;
        let mut ty = 0.0 - vb_y * sy;
        tx += (e_w - vb_w * sx) / 2.0;
        ty += (e_h - vb_h * sy) / 2.0;
        let mut ops: Vec<Matrix> = Vec::new();
        if !(tx == 0.0 && ty == 0.0) {
            ops.push(Matrix { e: via_str(tx)?, f: via_str(ty)?, ..Matrix::IDENTITY });
        }
        if !(sx == 1.0 && sy == 1.0) {
            ops.push(Matrix { a: via_str(sx)?, d: via_str(sy)?, ..Matrix::IDENTITY });
        }
        for op in &ops {
            m.pre_cat(op);
        }
    }
    let se = se_px_per_mm();

    fn collect(el: &Element, fill: Option<&str>, m: &Matrix, out: &mut Vec<Path>) -> Result<(), String> {
        match el.name.as_str() {
            "g" => {
                check_attrs(el, &[])?;
                let fill = el.attr("fill").or(fill);
                for c in &el.children {
                    collect(c, fill, m, out)?;
                }
            }
            "path" => {
                check_attrs(el, &["d"])?;
                if !el.children.is_empty() {
                    return Err("svg: <path> with children not supported".into());
                }
                // the default fill is black
                let filled = fill_paints(el.attr("fill").or(fill).unwrap_or("black"))?;
                for (pts, closed) in parse_d(el.attr("d").unwrap_or(""), m)? {
                    if pts.len() >= 2 {
                        out.push(Path::new(pts, filled && closed));
                    }
                }
            }
            n if IGNORED.contains(&n) => {}
            "defs" if el.children.is_empty() => {}
            n => return Err(format!("svg: <{n}> not supported")),
        }
        Ok(())
    }

    let mut layers: Vec<SvgLayer> = Vec::new();
    let mut loose: Vec<Path> = Vec::new();
    let mut next_id = 1i64;
    let root_fill = root.attr("fill");
    for child in &root.children {
        if child.name == "g" {
            let mut paths = Vec::new();
            collect(child, root_fill, &m, &mut paths)?;
            if paths.is_empty() {
                continue;
            }
            layers.push((next_id, paths));
            next_id += 1;
        } else {
            collect(child, root_fill, &m, &mut loose)?;
        }
    }
    if !loose.is_empty() {
        layers.push((next_id, loose));
    }
    for (_, paths) in layers.iter_mut() {
        for p in paths.iter_mut() {
            for pt in p.points.iter_mut() {
                *pt = (pt.0 / se, pt.1 / se);
            }
        }
    }
    Ok(layers)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn length_str_matches_python() {
        assert_eq!(length_str(3.7795296000000001), "3.7795296");
        assert_eq!(length_str(1.0), "1");
        assert_eq!(length_str(-1e-14), "-0");
        assert_eq!(length_str(0.5), "0.5");
    }

    #[test]
    fn float_tokens() {
        fn t(s: &str) -> Option<&str> {
            float_token(s.as_bytes(), 0).map(|e| &s[..e])
        }
        assert_eq!(t("1.5e-3x"), Some("1.5e-3"));
        assert_eq!(t("-.5,"), Some("-.5"));
        assert_eq!(t("1."), Some("1"));
        assert_eq!(t("1e"), Some("1"));
        assert_eq!(t("-"), None);
    }

    #[test]
    fn snapshot_roundtrip_shape() {
        let svg = "<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"10.0000mm\" height=\"5.0000mm\" viewBox=\"0 0 10.0000 5.0000\">\n<g id=\"snapshot\">\n<path d=\"M 1 1 L 2 1 L 2 2 L 1 1 Z\" fill=\"#000000\" stroke=\"#000000\" stroke-width=\"0.1\"/>\n<path d=\"M 3 3\" fill=\"none\" stroke=\"#000000\" stroke-width=\"0.1\"/>\n</g>\n</svg>";
        let l = read_svg(svg).unwrap();
        assert_eq!(l.len(), 1);
        assert_eq!(l[0].1.len(), 1);
        assert!(l[0].1[0].filled);
        assert_eq!(l[0].1[0].points.len(), 4);
    }
}
