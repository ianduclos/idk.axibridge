//! Output files (File > Export): the drawing as SVG and as PNG, a grid sheet's pages as SVGs in a
//! zip and as one contact-sheet PNG, a tray's sheets as SVGs in a zip, and Export for the Web App
//! (an old-format project folder, DOCUMENT.md E3). The files are made by `axibridge_document::export`
//! from what the document publishes; the PNG is drawn here.
//!
//! Every export asks where to write with the macOS save panel (`AXIBRIDGE_SAVE_FILE_ANSWER=DIR`
//! answers it with `DIR/<the suggested name>` for a scripted check), then runs on a thread of its
//! own: the status bar counts its seconds and says where it wrote, or why it did not. Nothing is
//! written over without the panel's own Replace question; Export for the Web App never writes over
//! anything (a folder that exists is refused).

use axibridge_document::host::Remote;
use axibridge_document::sheets::{self, Pass, Spec};
use axibridge_document::{export, staging};
use axibridge_engine::Path;
use craft::dialogs::{Answer, Dialogs, FileDialog, Wake};
use serde_json::{Value, json};
use std::path::PathBuf;
use std::sync::mpsc::{Receiver, Sender, channel};
use std::time::{Duration, Instant};

/// Paper, as the canvas shows it (Flexoki paper).
const PAPER: [u8; 3] = [0xFF, 0xFC, 0xF0];

/// What to export.
#[derive(Clone, Debug, PartialEq)]
pub enum Kind {
    DrawingSvg,
    DrawingPng,
    /// One page of a grid sheet.
    SheetSvg { spec: Spec, page: u32 },
    /// Every page of a grid sheet, one SVG each, in a zip.
    SheetsZip { spec: Spec },
    /// Every page of a grid sheet in one PNG.
    ContactPng { spec: Spec },
    /// One tray sheet.
    TraySvg { group: String, sheet: String },
    /// A tray group's sheets (or every group's) in a zip.
    TrayZip { group: Option<String> },
    WebFolder,
}

impl Kind {
    pub fn of(name: &str, params: &Value) -> Result<Kind, String> {
        let spec = || Spec::from_json(params.get("spec").unwrap_or(&json!({})));
        let s = |k: &str| params.get(k).and_then(Value::as_str).map(String::from);
        Ok(match name {
            "drawing_svg" => Kind::DrawingSvg,
            "drawing_png" => Kind::DrawingPng,
            "sheet_svg" => Kind::SheetSvg { spec: spec()?, page: params.get("page").and_then(Value::as_u64).unwrap_or(0) as u32 },
            "sheets_zip" => Kind::SheetsZip { spec: spec()? },
            "contact_png" => Kind::ContactPng { spec: spec()? },
            "tray_svg" => Kind::TraySvg { group: s("group_id").ok_or("`group_id` is required")?, sheet: s("sheet_id").ok_or("`sheet_id` is required")? },
            "tray_zip" => Kind::TrayZip { group: s("group_id") },
            "web_folder" => Kind::WebFolder,
            other => return Err(format!("unknown export `{other}` (drawing_svg, drawing_png, sheet_svg, sheets_zip, contact_png, tray_svg, tray_zip, web_folder)")),
        })
    }

    pub(crate) fn noun(&self) -> &'static str {
        match self {
            Kind::DrawingSvg => "the drawing as SVG",
            Kind::DrawingPng => "the drawing as PNG",
            Kind::SheetSvg { .. } => "the sheet as SVG",
            Kind::SheetsZip { .. } => "the sheets as SVGs",
            Kind::ContactPng { .. } => "the contact sheet",
            Kind::TraySvg { .. } => "the tray sheet as SVG",
            Kind::TrayZip { .. } => "the tray as SVGs",
            Kind::WebFolder => "the project for the web app",
        }
    }

    /// The file name the save panel suggests.
    fn file_name(&self, name: &str) -> String {
        let base = export::safe_name(name);
        match self {
            Kind::DrawingSvg => format!("{base}.svg"),
            Kind::DrawingPng => format!("{base}.png"),
            Kind::SheetSvg { page, .. } => format!("{base}_sheet_{page:02}.svg"),
            Kind::SheetsZip { .. } => format!("{base}_sheets.zip"),
            Kind::ContactPng { .. } => format!("{base}_contact.png"),
            Kind::TraySvg { .. } => format!("{base}_tray_sheet.svg"),
            Kind::TrayZip { .. } => format!("{base}_staging.zip"),
            Kind::WebFolder => format!("{base} (web)"),
        }
    }
}

pub(crate) fn library() -> Vec<Value> {
    axibridge_document::import::read_pen_library(&crate::local::config_dir().join("pens.json"))
}

/// The exact drawing of the newest revision, waited for.
fn exact(remote: &Remote, wait: Duration) -> Result<(axibridge_document::model::State, axibridge_document::resolve::Drawing), String> {
    let deadline = Instant::now() + wait;
    loop {
        let p = remote.published();
        if let Some(d) = p.exact_current() {
            return Ok((p.state.clone(), d.clone()));
        }
        if let Some((rev, what)) = &p.unsupported
            && *rev == p.rev
        {
            return Err(format!("the drawing cannot be resolved here ({})", what.join(", ")));
        }
        if Instant::now() >= deadline {
            return Err(format!("the exact drawing was not ready within {} s", wait.as_secs()));
        }
        std::thread::sleep(Duration::from_millis(100));
    }
}

/// A pass list's layers for the rasteriser: colour, width, paths.
pub(crate) fn raster_layers(state: &axibridge_document::model::State, pens: &[Value], passes: &[Pass]) -> Vec<([u8; 3], f64, Vec<Path>)> {
    passes
        .iter()
        .map(|p| {
            let (_, colour) = sheets::pen_label(state, pens, &p.pen_id);
            (rgb(&colour), export::width_of(state, pens, &p.pen_id), p.paths.clone())
        })
        .collect()
}

pub(crate) fn rgb(hex: &str) -> [u8; 3] {
    let h = hex.trim_start_matches('#');
    let full: String = if h.len() == 3 { h.chars().flat_map(|c| [c, c]).collect() } else { h.to_string() };
    let byte = |i: usize| full.get(i..i + 2).and_then(|s| u8::from_str_radix(s, 16).ok()).unwrap_or(0x26);
    [byte(0), byte(2), byte(4)]
}

/// The machine frame onto the picture: landscape as the bed lies, portrait a quarter turn as the
/// canvas shows it (machine (x, y) -> (H - y, x), H the bed's height: 218 on the default bed).
fn to_px(bed: (f64, f64), portrait: bool, k: f64, (x, y): (f64, f64)) -> (f64, f64) {
    if portrait { ((bed.1 - y) * k, x * k) } else { (x * k, y * k) }
}

/// The paper with `layers` drawn on it at `k` pixels a millimetre: round, anti-aliased lines of
/// each pen's width (one pixel at least). `bed` is the document's (width, height).
pub fn raster(layers: &[([u8; 3], f64, Vec<Path>)], bed: (f64, f64), portrait: bool, k: f64) -> image::RgbImage {
    let (w, h) = if portrait { (bed.1, bed.0) } else { (bed.0, bed.1) };
    let (pw, ph) = ((w * k).round() as u32, (h * k).round() as u32);
    let mut img = image::RgbImage::from_pixel(pw, ph, image::Rgb(PAPER));
    for (colour, width, paths) in layers {
        let r = (width * k / 2.0).max(0.5);
        for p in paths {
            let pts: Vec<(f64, f64)> = p.points.iter().map(|&q| to_px(bed, portrait, k, q)).collect();
            let segs: Vec<((f64, f64), (f64, f64))> = if pts.len() == 1 { vec![(pts[0], pts[0])] } else { pts.windows(2).map(|s| (s[0], s[1])).collect() };
            for (a, b) in segs {
                let x0 = (a.0.min(b.0) - r - 1.0).floor().max(0.0) as u32;
                let y0 = (a.1.min(b.1) - r - 1.0).floor().max(0.0) as u32;
                let x1 = ((a.0.max(b.0) + r + 1.0).ceil().max(0.0) as u32).min(pw);
                let y1 = ((a.1.max(b.1) + r + 1.0).ceil().max(0.0) as u32).min(ph);
                let (dx, dy) = (b.0 - a.0, b.1 - a.1);
                let len2 = dx * dx + dy * dy;
                for y in y0..y1 {
                    for x in x0..x1 {
                        let (cx, cy) = (f64::from(x) + 0.5, f64::from(y) + 0.5);
                        let t = if len2 > 0.0 { (((cx - a.0) * dx + (cy - a.1) * dy) / len2).clamp(0.0, 1.0) } else { 0.0 };
                        let (ex, ey) = (cx - (a.0 + t * dx), cy - (a.1 + t * dy));
                        let cover = (r + 0.5 - (ex * ex + ey * ey).sqrt()).clamp(0.0, 1.0);
                        if cover > 0.0 {
                            let px = img.get_pixel_mut(x, y);
                            for c in 0..3 {
                                let target = f64::from(colour[c]);
                                let now = f64::from(px.0[c]);
                                // keep the darkest cover a pixel has had from this pen: joints do not darken twice
                                let mixed = now + (target - now) * cover;
                                if (target < now && mixed < now) || (target > now && mixed > now) {
                                    px.0[c] = mixed.round() as u8;
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    img
}

/// Pages side by side in one picture, row-major in reading order, on a grey ground.
fn contact(pages: &[image::RgbImage]) -> image::RgbImage {
    let n = pages.len().max(1);
    let cols = (n as f64).sqrt().ceil() as u32;
    let rows = (n as u32).div_ceil(cols);
    let (pw, ph) = pages.first().map_or((1, 1), |p| p.dimensions());
    let gap = 24;
    let mut out = image::RgbImage::from_pixel(cols * pw + (cols + 1) * gap, rows * ph + (rows + 1) * gap, image::Rgb([0x87, 0x85, 0x80]));
    for (i, p) in pages.iter().enumerate() {
        let (c, r) = (i as u32 % cols, i as u32 / cols);
        image::imageops::replace(&mut out, p, i64::from(gap + c * (pw + gap)), i64::from(gap + r * (ph + gap)));
    }
    out
}

pub(crate) fn png_bytes(img: &image::RgbImage) -> Result<Vec<u8>, String> {
    let mut out = std::io::Cursor::new(Vec::new());
    img.write_to(&mut out, image::ImageFormat::Png).map_err(|e| e.to_string())?;
    Ok(out.into_inner())
}

/// Every page of `spec`, its passes.
fn all_pages(remote: &Remote, spec: &Spec) -> Result<(axibridge_document::model::State, Vec<Vec<Pass>>), String> {
    let p = remote.published();
    let pens = library();
    let frames = sheets::frames(&p.state, &pens, &[], spec, &|| false, &|_, _| {})?;
    let pages = (0..spec.pages()).map(|i| sheets::page_of(&p.state, &frames, spec, i).map(|pg| pg.passes)).collect::<Result<Vec<_>, String>>()?;
    Ok((p.state, pages))
}

/// Writes `kind` to `path`. What it wrote, for the status bar and the control channel.
pub fn run(remote: &Remote, kind: &Kind, path: &std::path::Path) -> Result<Value, String> {
    let pens = library();
    let wrote = |bytes: Vec<u8>, files: usize| -> Result<Value, String> {
        export::write_atomic(path, &bytes)?;
        Ok(json!({"path": path, "bytes": bytes.len(), "files": files}))
    };
    match kind {
        Kind::DrawingSvg => {
            let (state, drawing) = exact(remote, Duration::from_secs(120))?;
            wrote(export::drawing_svg(&state, &pens, &drawing).into_bytes(), 1)
        }
        Kind::DrawingPng => {
            let (state, drawing) = exact(remote, Duration::from_secs(120))?;
            let by_id: std::collections::HashMap<&str, _> = drawing.layers.iter().map(|(id, p)| (id.as_str(), p)).collect();
            let passes: Vec<Pass> = state
                .layers
                .iter()
                .filter(|l| axibridge_document::model::get_bool(l, "visible", true))
                .filter_map(|l| {
                    let id = axibridge_document::model::id_of(l);
                    by_id.get(id).map(|p| Pass { pen_id: axibridge_document::model::get_str(l, "pen_id").unwrap_or("").into(), paths: p.to_vec() })
                })
                .collect();
            let img = raster(&raster_layers(&state, &pens, &passes), state.bed(), state.view() == "portrait", 8.0);
            wrote(png_bytes(&img)?, 1)
        }
        Kind::SheetSvg { spec, page } => {
            let p = remote.published();
            let pg = sheets::page(&p.state, &pens, &[], spec, *page, &|| false, &|_, _| {})?;
            wrote(export::passes_svg(&p.state, &pens, &pg.passes, true).into_bytes(), 1)
        }
        Kind::SheetsZip { spec } => {
            let (state, pages) = all_pages(remote, spec)?;
            let entries: Vec<(String, Vec<u8>)> = pages.iter().enumerate().map(|(i, passes)| (format!("sheet_{i:02}.svg"), export::passes_svg(&state, &pens, passes, true).into_bytes())).collect();
            let n = entries.len();
            wrote(export::zip(&entries)?, n)
        }
        Kind::ContactPng { spec } => {
            let (state, pages) = all_pages(remote, spec)?;
            let portrait = state.view() == "portrait";
            let imgs: Vec<image::RgbImage> = pages.iter().map(|passes| raster(&raster_layers(&state, &pens, passes), state.bed(), portrait, 4.0)).collect();
            wrote(png_bytes(&contact(&imgs))?, imgs.len())
        }
        Kind::TraySvg { group, sheet } => {
            let p = remote.published();
            let passes = staging::staged(&p.state, group, Some(sheet))?;
            wrote(export::passes_svg(&p.state, &pens, &passes, true).into_bytes(), 1)
        }
        Kind::TrayZip { group } => {
            let p = remote.published();
            let mut entries = Vec::new();
            for g in staging::list(&p.state) {
                let gid = g.get("id").and_then(Value::as_str).unwrap_or("").to_string();
                if group.as_ref().is_some_and(|want| *want != gid) {
                    continue;
                }
                let gname = export::safe_name(g.get("name").and_then(Value::as_str).unwrap_or("capture"));
                for (i, s) in g.get("sheets").and_then(Value::as_array).into_iter().flatten().enumerate() {
                    let Ok(passes) = staging::staged(&p.state, &gid, s.get("id").and_then(Value::as_str)) else { continue };
                    entries.push((format!("{gname}_sheet_{i:02}.svg"), export::passes_svg(&p.state, &pens, &passes, true).into_bytes()));
                }
            }
            if entries.is_empty() {
                return Err("no staged geometry to export".into());
            }
            let n = entries.len();
            wrote(export::zip(&entries)?, n)
        }
        Kind::WebFolder => {
            let p = remote.published();
            let w = export::web_folder(&p.state, &export::store_assets(), path)?;
            Ok(json!({"path": path, "bytes": w.bytes, "files": w.files}))
        }
    }
}

/// One export on its way.
struct Job {
    kind: Kind,
    started: Instant,
    done: Receiver<Result<Value, String>>,
}

/// The export panels and the export running.
pub struct Exports {
    dialogs: Option<Dialogs<Kind>>,
    job: Option<Job>,
    /// The last export's outcome, for `ui.inspect`.
    pub last: Value,
}

impl Default for Exports {
    fn default() -> Self {
        Exports { dialogs: None, job: None, last: Value::Null }
    }
}

impl Exports {
    fn dialogs(&mut self, ctx: &egui::Context) -> &mut Dialogs<Kind> {
        self.dialogs.get_or_insert_with(|| {
            let wake = ctx.clone();
            let mut d = Dialogs::new(Wake::new(move || wake.request_repaint()));
            if let Some(dir) = std::env::var_os("AXIBRIDGE_SAVE_FILE_ANSWER") {
                let dir = PathBuf::from(dir);
                d.set_override(Some(Box::new(move |req| match req {
                    craft::dialogs::Request::File(f) => Answer::Paths(vec![dir.join(f.file_name.clone().unwrap_or_else(|| "export".into()))]),
                    _ => Answer::Cancelled,
                })));
            }
            d
        })
    }

    /// Asks where to write `kind` (the project's `name` suggests the file name).
    pub fn ask(&mut self, ctx: &egui::Context, kind: Kind, name: &str) {
        let panel = match &kind {
            Kind::WebFolder => FileDialog::save().title("Export for the web app: a project folder it can open").file_name(kind.file_name(name)),
            Kind::DrawingPng | Kind::ContactPng { .. } => FileDialog::save().title(format!("Export {}", kind.noun())).filter("PNG image", &["png"]).file_name(kind.file_name(name)),
            Kind::SheetsZip { .. } | Kind::TrayZip { .. } => FileDialog::save().title(format!("Export {}", kind.noun())).filter("Zip archive", &["zip"]).file_name(kind.file_name(name)),
            _ => FileDialog::save().title(format!("Export {}", kind.noun())).filter("SVG", &["svg"]).file_name(kind.file_name(name)),
        };
        let panel = panel.directory(crate::local::projects_root());
        self.dialogs(ctx).ask(panel, kind);
    }

    pub fn busy(&self) -> Option<(String, f64)> {
        self.job.as_ref().map(|j| (j.kind.noun().to_string(), j.started.elapsed().as_secs_f64()))
    }

    /// Shows a waiting panel, starts an answered export, reports one that ended. The status line it
    /// wants shown, when there is one.
    pub fn tick(&mut self, ctx: &egui::Context, remote: Option<Remote>) -> Option<String> {
        let mut say = None;
        if let Some(d) = self.dialogs.as_mut() {
            d.show_pending(None::<&eframe::Frame>);
            for (kind, answer) in d.take_answers() {
                match answer {
                    Answer::Paths(paths) if !paths.is_empty() => {
                        let Some(remote) = remote.clone() else {
                            say = Some("export is for documents".into());
                            continue;
                        };
                        if self.job.is_some() {
                            say = Some("an export is already running".into());
                            continue;
                        }
                        let path = paths[0].clone();
                        let (send, done): (Sender<_>, _) = channel();
                        let wake = ctx.clone();
                        let k = kind.clone();
                        let _ = std::thread::Builder::new().name("export".into()).spawn(move || {
                            let _ = send.send(run(&remote, &k, &path));
                            wake.request_repaint();
                        });
                        self.job = Some(Job { kind, started: Instant::now(), done });
                    }
                    Answer::Unavailable(why) => say = Some(format!("no save panel: {why}")),
                    _ => {}
                }
            }
        }
        if let Some(job) = &self.job {
            match job.done.try_recv() {
                Ok(result) => {
                    let secs = job.started.elapsed().as_secs_f64();
                    say = Some(match &result {
                        Ok(v) => format!("exported {} to {} ({:.1} s)", job.kind.noun(), v["path"].as_str().unwrap_or("?"), secs),
                        Err(e) => format!("export refused: {e}"),
                    });
                    self.last = match result {
                        Ok(v) => json!({"ok": true, "kind": job.kind.noun(), "result": v, "seconds": secs}),
                        Err(e) => json!({"ok": false, "kind": job.kind.noun(), "error": e}),
                    };
                    self.job = None;
                }
                Err(_) => {
                    say = Some(format!("exporting {}… {:.0} s", job.kind.noun(), job.started.elapsed().as_secs_f64()));
                    ctx.request_repaint_after(Duration::from_millis(250));
                }
            }
        }
        say
    }
}
