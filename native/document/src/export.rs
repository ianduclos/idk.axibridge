//! Output files: the drawing as a layered SVG (one layer per drawn layer, `GET /api/doc/all/svg`),
//! a sheet or a tray sheet as a layered SVG (one layer per pass), several SVGs in one zip
//! (`/api/animation/export.zip` with cols and rows, `/api/staging/export.zip`), and "Export for
//! the web app": the document as an old-format project folder the web app loads (DOCUMENT.md E3).
//!
//! The layered SVG is the shape `svg_io.doc_from_svg` reads (each top-level `<g>` a layer, named
//! by `inkscape:label`, absolute `M`/`L`/`Z` paths, lengths in mm through the viewBox) and the
//! engine's own `svg::read_svg` reads back, so a tray sheet stored as one is read by both apps.
//! Coordinates are written in the shortest form that reads back to the same double. Lines only,
//! as vpype writes them: no fills (an export is plotted, and a fill would hide lines on screen).
//!
//! The web-app folder: `project.json` (the state's Python JSON; generator, baked and tween layers
//! pointing at `sources/gen-<id>.svg`, written in `project_io.snapshot_svg`'s exact format with 17
//! significant digits and real fills), uploaded SVGs and staged sheets verbatim, `assets/` with
//! `safe_name`d files, no history. Capture snapshots stay inline in `project.json` (the web app
//! still loads that layout). Provenance and versions do not travel.

use std::io::Write as _;
use std::path::Path as FsPath;

use axibridge_engine::pyfloat::format_g_prec;
use axibridge_engine::Path;
use serde_json::Value;

use crate::model::{get_str, id_of, State};

/// One layer of a layered SVG.
pub struct SvgLayer<'a> {
    pub name: String,
    pub color: String,
    pub width_mm: f64,
    pub paths: &'a [Path],
}

fn xml_escape(s: &str) -> String {
    s.chars()
        .map(|c| match c {
            '&' => "and".to_string(),
            '<' | '>' | '"' | '\'' => "_".to_string(),
            c if (c as u32) < 0x20 => " ".to_string(),
            c => c.to_string(),
        })
        .collect()
}

/// A colour attribute value: `#rgb`/`#rrggbb` as given, else the ink colour.
fn colour(c: &str) -> &str {
    let ok = c.starts_with('#') && matches!(c.len(), 4 | 7) && c[1..].chars().all(|x| x.is_ascii_hexdigit());
    if ok { c } else { crate::sheets::INK }
}

/// The layered SVG of `layers` on a `w` x `h` mm page.
pub fn layered_svg(layers: &[SvgLayer], w: f64, h: f64) -> String {
    let mut out = String::new();
    out.push_str(&format!(
        "<svg xmlns=\"http://www.w3.org/2000/svg\" xmlns:inkscape=\"http://www.inkscape.org/namespaces/inkscape\" width=\"{w:.4}mm\" height=\"{h:.4}mm\" viewBox=\"0 0 {w:.4} {h:.4}\">\n"
    ));
    for (i, l) in layers.iter().enumerate() {
        out.push_str(&format!(
            "<g id=\"layer{}\" inkscape:groupmode=\"layer\" inkscape:label=\"{}\" fill=\"none\" stroke=\"{}\" stroke-width=\"{}\" stroke-linecap=\"round\" stroke-linejoin=\"round\">\n",
            i + 1,
            xml_escape(&l.name),
            colour(&l.color),
            l.width_mm
        ));
        for p in l.paths.iter().filter(|p| !p.points.is_empty()) {
            out.push_str("<path d=\"M");
            for (j, &(x, y)) in p.points.iter().enumerate() {
                if j > 0 {
                    out.push_str(" L");
                }
                out.push_str(&format!(" {x} {y}"));
            }
            out.push_str("\"/>\n");
        }
        out.push_str("</g>\n");
    }
    out.push_str("</svg>\n");
    out
}

/// `project_io.snapshot_svg(paths)`, character for character: one layer's source geometry with
/// real fills and 17 significant digits.
pub fn snapshot_svg(paths: &[Path]) -> String {
    let fold = |pick: fn(&(f64, f64)) -> f64| -> f64 {
        let mut m: Option<f64> = None;
        for p in paths {
            for pt in &p.points {
                let v = pick(pt);
                m = Some(match m {
                    Some(a) if !(v > a) => a,
                    _ => v,
                });
            }
        }
        m.unwrap_or(0.0)
    };
    let (mx, my) = (fold(|p| p.0), fold(|p| p.1));
    let w = if 1.0 > mx { 1.0 } else { mx };
    let h = if 1.0 > my { 1.0 } else { my };
    let mut parts = vec![
        format!("<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"{w:.4}mm\" height=\"{h:.4}mm\" viewBox=\"0 0 {w:.4} {h:.4}\">"),
        "<g id=\"snapshot\">".to_string(),
    ];
    for p in paths {
        let pts: Vec<String> = p.points.iter().map(|&(x, y)| format!("{} {}", format_g_prec(x, 17), format_g_prec(y, 17))).collect();
        let mut d = format!("M {}", pts.join(" L "));
        let closed = p.points.len() > 2 && p.points.first() == p.points.last();
        if closed {
            d.push_str(" Z");
        }
        let fill = if p.filled && closed { "#000000" } else { "none" };
        parts.push(format!("<path d=\"{d}\" fill=\"{fill}\" stroke=\"#000000\" stroke-width=\"0.1\"/>"));
    }
    parts.push("</g>".into());
    parts.push("</svg>".into());
    parts.join("\n")
}

/// `project_io.safe_name`.
pub fn safe_name(name: &str) -> String {
    let mut out = String::new();
    let mut bad = false;
    for c in name.chars() {
        if c.is_ascii_alphanumeric() || matches!(c, '.' | '_' | ' ' | '#' | '-') {
            if bad {
                out.push('_');
                bad = false;
            }
            out.push(c);
        } else {
            bad = true;
        }
    }
    if bad {
        out.push('_');
    }
    let t = out.trim();
    if t.is_empty() { "untitled".into() } else { t.to_string() }
}

// -- crop (the plot options' crop rectangle, as `session.cropped` applies it to exports) ---------

/// `plotting.crop_rect`: the active crop rectangle, or None.
pub fn crop_rect(state: &State) -> Option<(f64, f64, f64, f64)> {
    let o = state.meta.get("plot_options")?.as_object()?;
    let n = |k: &str, d: f64| o.get(k).and_then(Value::as_f64).unwrap_or(d);
    let (x, y, w, h) = match o.get("crop").and_then(Value::as_str).unwrap_or("off") {
        "off" => return None,
        "guide" => crate::sheets::sheet_rect(state),
        "bed" => {
            let (w, h) = state.bed();
            (0.0, 0.0, w, h)
        }
        _ => (n("crop_x", 0.0), n("crop_y", 0.0), n("crop_w", 300.0), n("crop_h", 218.0)),
    };
    let m = n("crop_margin_mm", 0.0);
    let (x, y, w, h) = (x + m, y + m, w - 2.0 * m, h - 2.0 * m);
    (w > 0.0 && h > 0.0).then_some((x, y, w, h))
}

/// The paths cut to the rectangle (Liang-Barsky per segment; a path leaving and re-entering the
/// rectangle becomes several open paths). vpype's `crop` does the same for lines.
pub fn crop(paths: &[Path], (rx, ry, rw, rh): (f64, f64, f64, f64)) -> Vec<Path> {
    let (x0, y0, x1, y1) = (rx, ry, rx + rw, ry + rh);
    let inside = |(x, y): (f64, f64)| x >= x0 && x <= x1 && y >= y0 && y <= y1;
    let mut out = Vec::new();
    for p in paths {
        if p.points.iter().all(|&q| inside(q)) {
            out.push(p.clone());
            continue;
        }
        let mut cur: Vec<(f64, f64)> = Vec::new();
        for w in p.points.windows(2) {
            let ((ax, ay), (bx, by)) = (w[0], w[1]);
            let (dx, dy) = (bx - ax, by - ay);
            let (mut t0, mut t1) = (0.0f64, 1.0f64);
            let mut keep = true;
            for (pp, q) in [(-dx, ax - x0), (dx, x1 - ax), (-dy, ay - y0), (dy, y1 - ay)] {
                if pp == 0.0 {
                    if q < 0.0 {
                        keep = false;
                        break;
                    }
                } else {
                    let r = q / pp;
                    if pp < 0.0 {
                        t0 = t0.max(r);
                    } else {
                        t1 = t1.min(r);
                    }
                }
            }
            if !keep || t0 > t1 {
                if cur.len() >= 2 {
                    out.push(Path { points: std::mem::take(&mut cur), filled: false });
                }
                cur.clear();
                continue;
            }
            let a = if t0 > 0.0 { (ax + t0 * dx, ay + t0 * dy) } else { (ax, ay) };
            let b = if t1 < 1.0 { (ax + t1 * dx, ay + t1 * dy) } else { (bx, by) };
            if cur.last() != Some(&a) {
                if cur.len() >= 2 {
                    out.push(Path { points: std::mem::take(&mut cur), filled: false });
                }
                cur.clear();
                cur.push(a);
            }
            cur.push(b);
            if t1 < 1.0 {
                if cur.len() >= 2 {
                    out.push(Path { points: std::mem::take(&mut cur), filled: false });
                }
                cur.clear();
            }
        }
        if cur.len() >= 2 {
            out.push(Path { points: cur, filled: false });
        }
    }
    out
}

// -- zip (stored, no compression: SVG text, a few megabytes at most) ---------------------------

fn crc32(bytes: &[u8]) -> u32 {
    let mut table = [0u32; 256];
    for (i, slot) in table.iter_mut().enumerate() {
        let mut c = i as u32;
        for _ in 0..8 {
            c = if c & 1 != 0 { 0xEDB8_8320 ^ (c >> 1) } else { c >> 1 };
        }
        *slot = c;
    }
    let mut c = 0xFFFF_FFFFu32;
    for &b in bytes {
        c = table[((c ^ u32::from(b)) & 0xFF) as usize] ^ (c >> 8);
    }
    c ^ 0xFFFF_FFFF
}

/// A zip archive of `entries` (name, bytes), stored. Names are ASCII paths.
pub fn zip(entries: &[(String, Vec<u8>)]) -> Result<Vec<u8>, String> {
    let mut out: Vec<u8> = Vec::new();
    let mut central: Vec<u8> = Vec::new();
    for (name, data) in entries {
        if data.len() > u32::MAX as usize || out.len() > u32::MAX as usize {
            return Err("export too large for a zip without zip64".into());
        }
        let crc = crc32(data);
        let offset = out.len() as u32;
        let n = name.as_bytes();
        let le16 = |v: u16| v.to_le_bytes();
        let le32 = |v: u32| v.to_le_bytes();
        // local header: version 20, no flags, stored, time/date 1980-01-01 00:00
        for part in [&le32(0x0403_4b50)[..], &le16(20), &le16(0), &le16(0), &le16(0), &le16(0x21), &le32(crc), &le32(data.len() as u32), &le32(data.len() as u32), &le16(n.len() as u16), &le16(0)] {
            out.extend_from_slice(part);
        }
        out.extend_from_slice(n);
        out.extend_from_slice(data);
        for part in [&le32(0x0201_4b50)[..], &le16(20), &le16(20), &le16(0), &le16(0), &le16(0), &le16(0x21), &le32(crc), &le32(data.len() as u32), &le32(data.len() as u32), &le16(n.len() as u16), &le16(0), &le16(0), &le16(0), &le16(0), &le32(0), &le32(offset)] {
            central.extend_from_slice(part);
        }
        central.extend_from_slice(n);
    }
    let cd_offset = out.len() as u32;
    let count = entries.len() as u16;
    out.extend_from_slice(&central);
    for part in [&0x0605_4b50u32.to_le_bytes()[..], &0u16.to_le_bytes(), &0u16.to_le_bytes(), &count.to_le_bytes(), &count.to_le_bytes(), &(central.len() as u32).to_le_bytes(), &cd_offset.to_le_bytes(), &0u16.to_le_bytes()] {
        out.extend_from_slice(part);
    }
    Ok(out)
}

/// Writes `bytes` to `path` atomically (a temporary file beside it, then a rename).
pub fn write_atomic(path: &FsPath, bytes: &[u8]) -> Result<(), String> {
    let tmp = path.with_extension(format!("tmp-{}", std::process::id()));
    let mut f = std::fs::File::create(&tmp).map_err(|e| format!("{}: {e}", tmp.display()))?;
    f.write_all(bytes).and_then(|_| f.sync_all()).map_err(|e| format!("{}: {e}", tmp.display()))?;
    std::fs::rename(&tmp, path).map_err(|e| format!("{}: {e}", path.display()))
}

// -- the drawing -----------------------------------------------------------------------------

/// A pen's line width for an export layer (the pen's, else the default 0.2 mm).
pub fn width_of(state: &State, library: &[Value], pen_id: &str) -> f64 {
    crate::plot::pens(state, library).get(pen_id).and_then(|p| p.get("line_diameter_mm")).and_then(Value::as_f64).unwrap_or(0.2)
}

/// `GET /api/doc/all/svg`: `flatten_to_document` of the resolved `drawing` (visible layers with an
/// entry, not keyframes of an animation, in drawing order, each named by the layer and coloured by
/// its pen), cut by the active crop, as a layered SVG of the bed.
pub fn drawing_svg(state: &State, library: &[Value], drawing: &crate::resolve::Drawing) -> String {
    let by_id: std::collections::HashMap<&str, &std::sync::Arc<Vec<Path>>> = drawing.layers.iter().map(|(id, p)| (id.as_str(), p)).collect();
    let rect = crop_rect(state);
    let mut kept: Vec<(String, String, f64, Vec<Path>)> = Vec::new();
    for l in &state.layers {
        let owned = l.get("animation_owner_id").is_some_and(|v| !v.is_null() && v != "");
        if owned || !crate::model::get_bool(l, "visible", true) {
            continue;
        }
        let Some(paths) = by_id.get(id_of(l)) else { continue };
        let pen = get_str(l, "pen_id").unwrap_or("");
        let (_, colour) = crate::sheets::pen_label(state, library, pen);
        let paths = match rect {
            Some(r) => crop(paths, r),
            None => paths.to_vec(),
        };
        kept.push((get_str(l, "name").unwrap_or("layer").to_string(), colour, width_of(state, library, pen), paths));
    }
    let layers: Vec<SvgLayer> = kept.iter().map(|(n, c, w, p)| SvgLayer { name: n.clone(), color: c.clone(), width_mm: *w, paths: p }).collect();
    let (bw, bh) = state.bed();
    layered_svg(&layers, bw, bh)
}

/// A sheet's (or a tray sheet's) passes as a layered SVG of the bed: one layer per pass, named and
/// coloured by its pen; cut by the active crop as the plot would be when `cropped` (an export),
/// whole when not (a tray sheet's frozen drawing: the crop applies when it is plotted).
pub fn passes_svg(state: &State, library: &[Value], passes: &[crate::sheets::Pass], cropped: bool) -> String {
    let rect = if cropped { crop_rect(state) } else { None };
    let kept: Vec<(String, String, f64, Vec<Path>)> = passes
        .iter()
        .map(|p| {
            let (name, colour) = crate::sheets::pen_label(state, library, &p.pen_id);
            let paths = match rect {
                Some(r) => crop(&p.paths, r),
                None => p.paths.clone(),
            };
            (name, colour, width_of(state, library, &p.pen_id), paths)
        })
        .collect();
    let layers: Vec<SvgLayer> = kept.iter().map(|(n, c, w, p)| SvgLayer { name: n.clone(), color: c.clone(), width_mm: *w, paths: p }).collect();
    let (bw, bh) = state.bed();
    layered_svg(&layers, bw, bh)
}

// -- the web app's folder (DOCUMENT.md E3) -----------------------------------------------------

/// What [`web_folder`] wrote.
#[derive(Debug, Default)]
pub struct Written {
    pub files: usize,
    pub bytes: u64,
}

/// The assets the open document put into the engine's process-wide store (one document per
/// process: the store holds exactly its assets), by name.
pub fn store_assets() -> Vec<(String, std::sync::Arc<Vec<u8>>)> {
    let store = axibridge_engine::image::assets::store();
    store.names().into_iter().filter_map(|n| store.bytes(&n).ok().flatten().map(|b| (n, b))).collect()
}

/// Writes `state` (with `assets`) as an old-format project folder at `dir`, which must not exist
/// yet (nothing is ever written over). Built in `dir` + ".partial" and renamed into place, so a
/// failure leaves no half folder under the real name.
pub fn web_folder(state: &State, assets: &[(String, std::sync::Arc<Vec<u8>>)], dir: &FsPath) -> Result<Written, String> {
    if dir.exists() {
        return Err(format!("{} already exists: choose another name", dir.display()));
    }
    let partial = dir.with_file_name(format!("{}.partial", dir.file_name().and_then(|n| n.to_str()).unwrap_or("export")));
    if partial.exists() {
        std::fs::remove_dir_all(&partial).map_err(|e| format!("{}: {e}", partial.display()))?;
    }
    let result = write_folder(state, assets, &partial);
    match result {
        Ok(w) => {
            std::fs::rename(&partial, dir).map_err(|e| format!("{}: {e}", dir.display()))?;
            Ok(w)
        }
        Err(e) => {
            let _ = std::fs::remove_dir_all(&partial);
            Err(e)
        }
    }
}

fn write_folder(state: &State, assets: &[(String, std::sync::Arc<Vec<u8>>)], dir: &FsPath) -> Result<Written, String> {
    let mut w = Written::default();
    let mut put = |rel: &str, bytes: &[u8]| -> Result<(), String> {
        let path = dir.join(rel);
        if let Some(parent) = path.parent() {
            std::fs::create_dir_all(parent).map_err(|e| format!("{}: {e}", parent.display()))?;
        }
        std::fs::write(&path, bytes).map_err(|e| format!("{}: {e}", path.display()))?;
        w.files += 1;
        w.bytes += bytes.len() as u64;
        Ok(())
    };
    std::fs::create_dir_all(dir.join("sources")).map_err(|e| format!("{}: {e}", dir.display()))?;
    std::fs::create_dir_all(dir.join("staging")).map_err(|e| format!("{}: {e}", dir.display()))?;
    let mut project = state.to_python_json();
    if let Some(layers) = project.get_mut("layers").and_then(Value::as_array_mut) {
        for l in layers.iter_mut() {
            let id = l.get("id").and_then(Value::as_str).unwrap_or("").to_string();
            let ty = l.get("source").and_then(|s| s.get("type")).and_then(Value::as_str).unwrap_or("").to_string();
            if matches!(ty.as_str(), "generator" | "baked" | "tween") {
                let rel = format!("sources/gen-{id}.svg");
                let paths = state.geometry.get(&id).map(|g| g.paths.as_slice()).unwrap_or(&[]);
                put(&rel, snapshot_svg(paths).as_bytes())?;
                if let Some(src) = l.get_mut("source").and_then(Value::as_object_mut) {
                    src.insert("file".into(), Value::String(rel));
                    src.insert("svg_layer".into(), Value::Null);
                    // A finish is this app's own: Python has no such generator and would refuse to regenerate it, so it
                    // travels as what it is there, frozen lines.
                    if src.get("generator").and_then(Value::as_str) == Some(axibridge_engine::finish::MODULE) {
                        src.insert("type".into(), Value::String("baked".into()));
                        src.insert("generator".into(), Value::Null);
                        src.insert("params".into(), Value::Null);
                    }
                }
            }
        }
    }
    for (rel, bytes) in state.svg_files.iter() {
        put(rel, bytes)?;
    }
    for (rel, bytes) in state.staged.iter() {
        put(rel, bytes)?;
    }
    for (name, bytes) in assets {
        put(&format!("assets/{}", safe_name(name)), bytes)?;
    }
    let text = serde_json::to_string_pretty(&project).map_err(|e| e.to_string())?;
    put("project.json", text.as_bytes())?;
    Ok(w)
}
