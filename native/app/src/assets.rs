//! File > Images… (document mode): the document's image assets and what is made from them.
//!
//! **Placement, a first one:** a dialog of its own (the main window is not rearranged). Alternatives for Ian: an
//! Images tab beside Layers in the side panel; a strip along the canvas's foot with the thumbnails.
//!
//! - The list: every still and every frame sequence (`clip#`, one entry), a thumbnail, its size in pixels, frames,
//!   bytes, and the layers that read it ("not used"; "only an undo step uses it").
//! - **Add Images…** takes one or several files (each named after its file; one with an existing name replaces it
//!   and the layers that read it are drawn again, one undo step). **Import Frames…** takes several images or one
//!   video and makes a sequence through the Python door, exactly as the web app's import does (Frames, Start,
//!   Every); Cancel stops Python. **Remove Unused** is the web app's "clear unused".
//! - The selected image: **Rename** (every layer and effect that names it follows, one undo step), **Replace…**
//!   (new pixels under the same name, its layers drawn again, one undo step), **Delete** (twice; refused while a
//!   layer uses it).
//! - **Separate**: the selected image into one generator layer per plate, each with a pen, in one undo step: the
//!   web app's Separate row (CMYK, CMY, RGB, HSL, tone bands; per-plate generator; misregistration).
//!
//! Work runs off the UI thread through the document host; what is pending shows with its time and a way out.

use crate::Scene;
use axibridge_document::ops::separation::mode_plates;
use craft::dialogs::{Answer, Dialogs, FileDialog, Wake};
use craft::ui::buttons::{Button, ToggleButton};
use craft::ui::choice::Checkbox;
use craft::ui::contract::{Bind, Entry, Props as _, Show as _, ShowContainer as _};
use craft::ui::dialog::Dialog;
use craft::ui::display::{Shade, Text};
use craft::ui::form::SliderField;
use craft::ui::layout_components::Row;
use craft::ui::pickers::Select;
use craft::ui::runtime::focus::Initial;
use craft::ui::sections::{DialogRole, FooterButton};
use craft::ui::text::TextField;
use egui::{Color32, ColorImage, TextureHandle, TextureOptions, Ui, Vec2};
use serde_json::{Value, json};
use std::collections::HashMap;
use std::path::PathBuf;
use std::sync::mpsc::{Receiver, channel};
use std::thread::ThreadId;
use std::time::{Duration, Instant};

/// What a file panel was opened for.
#[derive(Clone, Debug)]
pub enum Ask {
    Add,
    Frames,
    Replace(String),
}

/// One plate row of the Separate section.
struct Plate {
    name: String,
    params: Value,
    on: bool,
    pen: String,
    generator: String,
}

struct Job {
    what: String,
    started: Instant,
    rx: Receiver<Result<Value, String>>,
    /// The helper thread, so Cancel can stop the Python request it has on the wire.
    thread: Option<ThreadId>,
}

pub struct AssetsUi {
    pub wanted: bool,
    open: bool,
    list: Vec<Value>,
    selected: Option<String>,
    rename: String,
    confirm_delete: Option<String>,
    job: Option<Job>,
    message: String,
    thumbs: HashMap<String, (u64, Option<TextureHandle>)>,
    dialogs: Option<Dialogs<Ask>>,
    frames: String,
    start: String,
    every: String,
    module: String,
    mode: String,
    plates: Vec<Plate>,
    slop: f64,
}

impl Default for AssetsUi {
    fn default() -> Self {
        AssetsUi {
            wanted: false,
            open: false,
            list: Vec::new(),
            selected: None,
            rename: String::new(),
            confirm_delete: None,
            job: None,
            message: String::new(),
            thumbs: HashMap::new(),
            dialogs: None,
            frames: String::new(),
            start: "0".into(),
            every: String::new(),
            module: "halftone".into(),
            mode: "cmyk".into(),
            plates: Vec::new(),
            slop: 0.0,
        }
    }
}

impl AssetsUi {
    pub fn report(&self) -> Value {
        json!({"open": self.open, "assets": self.list, "selected": self.selected, "message": self.message,
               "pending": self.job.as_ref().map(|j| json!({"what": j.what, "seconds": j.started.elapsed().as_secs_f64()})),
               "confirm_delete": self.confirm_delete, "module": self.module, "mode": self.mode,
               "plates": self.plates.iter().map(|p| json!({"name": p.name, "on": p.on, "pen": p.pen, "generator": p.generator})).collect::<Vec<_>>()})
    }

    fn entry(&self, name: &str) -> Option<&Value> {
        self.list.iter().find(|a| a["name"].as_str() == Some(name))
    }

    fn set_plates(&mut self) {
        let kept: HashMap<String, (String, String)> = self.plates.drain(..).map(|p| (p.name, (p.pen, p.generator))).collect();
        for (name, params) in mode_plates(&self.mode).unwrap_or_default() {
            let (pen, generator) = kept.get(name).cloned().unwrap_or_default();
            self.plates.push(Plate { name: name.into(), params, on: true, pen, generator });
        }
    }
}

/// A scripted check answers the file panels instead of showing them (a native panel takes no synthetic input):
/// `AXIBRIDGE_ASSET_FILES_ANSWER` holds the paths, separated as `PATH` is; `AXIBRIDGE_ASSET_FILES_ANSWER_FILE` names a
/// file read at each answer, one path a line (so one run can answer several panels differently).
fn dialogs(ctx: &egui::Context) -> Dialogs<Ask> {
    let wake = ctx.clone();
    let mut d = Dialogs::new(Wake::new(move || wake.request_repaint()));
    if let Some(v) = std::env::var_os("AXIBRIDGE_ASSET_FILES_ANSWER") {
        let paths: Vec<PathBuf> = std::env::split_paths(&v).collect();
        d.set_override(Some(Box::new(move |_| Answer::Paths(paths.clone()))));
    } else if let Some(f) = std::env::var_os("AXIBRIDGE_ASSET_FILES_ANSWER_FILE") {
        let f = PathBuf::from(f);
        d.set_override(Some(Box::new(move |_| {
            let text = std::fs::read_to_string(&f).unwrap_or_default();
            Answer::Paths(text.lines().filter(|l| !l.trim().is_empty()).map(PathBuf::from).collect())
        })));
    }
    d
}

/// Runs `op` on the document host from a helper thread, then reads the list as it now is.
fn run(scene: &Scene, what: String, ops: Vec<Value>, frames: Option<(Vec<PathBuf>, Value)>, ctx: &egui::Context) -> Option<Job> {
    let remote = scene.worker.remote()?;
    let (send, rx) = channel();
    let (tid_send, tid_rx) = channel();
    let ctx = ctx.clone();
    std::thread::spawn(move || {
        let _ = tid_send.send(std::thread::current().id());
        let mut ops = ops;
        // A sequence: Python makes the frames here, on this thread, so Cancel can stop it; the document stores them.
        if let Some((paths, sel)) = frames {
            let int = |k: &str| sel.get(k).and_then(Value::as_i64);
            match axibridge_document::door::frames(&paths, int("frames"), int("start").unwrap_or(0), int("every")) {
                Ok(jpegs) => {
                    let dir = std::env::temp_dir().join(format!("axibridge-frames-{}-{}", std::process::id(), axibridge_document::ops::random_id()));
                    let mut files = Vec::new();
                    let stored = std::fs::create_dir_all(&dir).map_err(|e| e.to_string()).and_then(|_| {
                        for (i, j) in jpegs.iter().enumerate() {
                            let f = dir.join(format!("{i:04}.jpg"));
                            std::fs::write(&f, j).map_err(|e| e.to_string())?;
                            files.push(f);
                        }
                        Ok(())
                    });
                    if let Err(e) = stored {
                        let _ = send.send(Err(e));
                        return;
                    }
                    let stem = axibridge_document::ops::asset_ops::sequence_stem(&paths[0]);
                    ops.insert(0, json!({"op": "import_sequence", "encoded": true, "paths": files, "stem": stem}));
                    let r = run_ops(&remote, ops);
                    for f in &files {
                        let _ = std::fs::remove_file(f);
                    }
                    let _ = std::fs::remove_dir(&dir);
                    let _ = send.send(r);
                }
                Err(e) => {
                    let _ = send.send(Err(if e == axibridge_document::door::INTERRUPTED { "frame import cancelled".into() } else { e }));
                }
            }
        } else {
            let _ = send.send(run_ops(&remote, ops));
        }
        ctx.request_repaint();
    });
    let thread = tid_rx.recv_timeout(Duration::from_secs(1)).ok();
    Some(Job { what, started: Instant::now(), rx, thread })
}

fn run_ops(remote: &axibridge_document::host::Remote, ops: Vec<Value>) -> Result<Value, String> {
    let mut answer = Value::Null;
    for op in ops {
        answer = remote.apply(op)?.get("answer").cloned().unwrap_or(Value::Null);
    }
    let list = remote.apply(json!({"op": "assets"}))?;
    Ok(json!({"answer": answer, "list": list["answer"]["assets"]}))
}

/// A small picture of an image's first frame (stills of the engine's modes; anything else grey).
fn thumbnail(ctx: &egui::Context, name: &str) -> Option<TextureHandle> {
    let store = axibridge_engine::image::assets::store();
    let first = if name.ends_with('#') {
        let mut frames: Vec<String> = store.names().into_iter().filter(|n| axibridge_engine::image::assets::sequence_prefix(n) == Some(name)).collect();
        frames.sort();
        frames.into_iter().next()?
    } else {
        name.to_string()
    };
    let bytes = store.bytes(&first).ok()??;
    let img = axibridge_engine::image::decode::open(&bytes).ok()?;
    use axibridge_engine::image::Mode;
    let step = (img.w.max(img.h) / 96).max(1);
    let (w, h) = (img.w.div_ceil(step), img.h.div_ceil(step));
    let bands = img.mode.bands();
    let mut px = Vec::with_capacity(w * h);
    for y in 0..h {
        for x in 0..w {
            let at = ((y * step) * img.w + x * step) * bands;
            let d = &img.data[at..at + bands];
            px.push(match img.mode {
                Mode::L | Mode::LA => Color32::from_gray(d[0]),
                Mode::RGB | Mode::RGBA => Color32::from_rgb(d[0], d[1], d[2]),
            });
        }
    }
    Some(ctx.load_texture(format!("asset-thumb-{name}"), ColorImage { size: [w, h], source_size: Vec2::new(w as f32, h as f32), pixels: px }, TextureOptions::LINEAR))
}

fn kb(bytes: u64) -> String {
    if bytes >= 1 << 20 { format!("{:.1} MB", bytes as f64 / (1u64 << 20) as f64) } else { format!("{} KB", bytes.div_ceil(1024)) }
}

fn describe(a: &Value) -> String {
    let frames = a["frames"].as_u64().unwrap_or(1);
    let size = if a["image"] == json!(true) { format!("{} × {} px", a["width"], a["height"]) } else { "not an image".into() };
    let frames = if frames > 1 { format!(" · {frames} frames") } else { String::new() };
    let used: Vec<String> = a["used_by"].as_array().into_iter().flatten().map(|u| u["name"].as_str().unwrap_or("").to_string()).collect();
    let used = if !used.is_empty() {
        format!("used by {}", used.join(", "))
    } else if a["in_history"] == json!(true) {
        "only an undo step uses it".into()
    } else {
        "not used".into()
    };
    format!("{size}{frames} · {} · {used}", kb(a["bytes"].as_u64().unwrap_or(0)))
}

impl Scene {
    fn open_assets(&mut self, ctx: &egui::Context) {
        if self.worker.remote().is_none() {
            self.status = "Images are kept by documents (document mode)".into();
            return;
        }
        let a = &mut self.assets_ui;
        a.open = true;
        a.message.clear();
        if a.plates.is_empty() {
            a.set_plates();
        }
        if a.dialogs.is_none() {
            a.dialogs = Some(dialogs(ctx));
        }
        self.assets_ui.job = run(self, "reading".into(), vec![json!({"op": "noop"})], None, ctx);
    }
}

pub fn show(ui: &mut Ui, scene: &mut Scene) {
    let ctx = ui.ctx().clone();
    if std::mem::take(&mut scene.assets_ui.wanted) {
        scene.open_assets(&ctx);
    }
    if !scene.assets_ui.open {
        return;
    }
    // Answers of the file panels.
    let mut start: Option<(String, Vec<Value>, Option<(Vec<PathBuf>, Value)>)> = None;
    if let Some(d) = scene.assets_ui.dialogs.as_mut() {
        d.show_pending(None::<&eframe::Frame>);
        for (ask, answer) in d.take_answers() {
            let Answer::Paths(paths) = answer else { continue };
            if paths.is_empty() {
                continue;
            }
            let a = &scene.assets_ui;
            start = Some(match ask {
                Ask::Add => (format!("Adding {} image(s)", paths.len()), vec![json!({"op": "put_assets", "paths": paths})], None),
                Ask::Replace(name) => (format!("Replacing {name}"), vec![json!({"op": "replace_asset", "name": name, "path": paths[0]})], None),
                Ask::Frames => {
                    let num = |s: &str| s.trim().parse::<i64>().ok();
                    let sel = json!({"frames": num(&a.frames), "start": num(&a.start).unwrap_or(0), "every": num(&a.every)});
                    (format!("Importing frames from {} file(s)", paths.len()), Vec::new(), Some((paths, sel)))
                }
            });
        }
    }
    // A finished job.
    if let Some(job) = &scene.assets_ui.job
        && let Ok(result) = job.rx.try_recv()
    {
        let what = job.what.clone();
        scene.assets_ui.job = None;
        match result {
            Ok(v) => {
                if let Some(list) = v["list"].as_array() {
                    scene.assets_ui.list = list.clone();
                    scene.assets_ui.thumbs.retain(|n, _| list.iter().any(|a| a["name"].as_str() == Some(n)));
                }
                let ans = &v["answer"];
                let redrawn = ans["redrawn"].as_array().map_or(0, Vec::len);
                let redrawn = if redrawn > 0 { format!("; {redrawn} layer(s) drawn again (one undo step)") } else { String::new() };
                let msg = if what == "reading" {
                    String::new()
                } else if let Some(n) = ans["names"].as_array() {
                    format!("Added {}{redrawn}", n.iter().filter_map(Value::as_str).collect::<Vec<_>>().join(", "))
                } else if ans["frames"].is_number() {
                    scene.assets_ui.selected = ans["name"].as_str().map(String::from);
                    format!("Imported {} as {} frames{redrawn}", ans["name"].as_str().unwrap_or(""), ans["frames"])
                } else if let Some(layers) = ans["layers"].as_array().filter(|_| what.starts_with("Separating")) {
                    format!("Separated into {} layers (one undo step)", layers.len())
                } else if what.starts_with("Renaming") {
                    scene.assets_ui.selected = ans["name"].as_str().map(String::from);
                    let kept = if ans["old_kept_for_undo"] == json!(true) { "; the old name stays while an undo step uses it" } else { "" };
                    format!("Renamed to {}; {} layer(s) follow (one undo step){kept}", ans["name"].as_str().unwrap_or(""), ans["layers"].as_array().map_or(0, Vec::len))
                } else if let Some(r) = ans["removed"].as_array() {
                    if what.starts_with("Deleting") {
                        scene.assets_ui.selected = None;
                    }
                    format!("Removed {} stored file(s)", r.len())
                } else {
                    format!("{what}: done{redrawn}")
                };
                if !msg.is_empty() {
                    scene.status = msg.clone();
                }
                scene.assets_ui.message = msg;
                scene.catalog.assets = crate::local::assets();
            }
            Err(e) => {
                scene.assets_ui.message = e.clone();
                scene.status = e;
            }
        }
    }
    if let Some((what, ops, frames)) = start.filter(|_| scene.assets_ui.job.is_none()) {
        scene.assets_ui.message.clear();
        scene.assets_ui.job = run(scene, what, ops, frames, &ctx);
    }

    let pens: Vec<Entry<String>> = std::iter::once(Entry::new(String::new(), "No pen".to_owned()))
        .chain(scene.catalog.pens.iter().map(|p| Entry::new(p.id.clone(), p.name.clone())))
        .collect();
    let mut sources: Vec<(String, String)> = scene
        .modules
        .sources
        .values()
        .filter(|m| m.listed && m.schema.pointer("/properties/channel").is_some())
        .map(|m| (m.id.clone(), m.label.clone()))
        .collect();
    sources.sort_by(|a, b| a.1.cmp(&b.1));

    let a = &mut scene.assets_ui;
    let busy = a.job.is_some();
    let mut open = a.open;
    let mut ask: Option<(FileDialog, Ask)> = None;
    let mut action: Option<(String, Vec<Value>)> = None;
    let _ = Dialog::new("Images")
        .opened(Bind::bound(&mut open))
        .close_on_enter(false)
        .initial_focus(Initial::Keep)
        .buttons([FooterButton::new("Close", DialogRole::Cancel)])
        .show(ui, |ui, _| {
            Text::new("The images this document holds. Layers and effects read them by name; they are saved inside the document.")
                .shade(Shade::Muted)
                .show(ui);
            ui.add_space(4.0);
            let _ = Row::new().show(ui, |ui, _| {
                if Button::new("Add Images…").id_salt("assets-add").enabled(!busy).show(ui).clicked() {
                    ask = Some((FileDialog::open_many().title("Add images").filter("Images", &["png", "jpg", "jpeg"]), Ask::Add));
                }
                if Button::new("Import Frames…").id_salt("assets-frames").enabled(!busy).show(ui).clicked() {
                    ask = Some((
                        FileDialog::open_many().title("Import a frame sequence: several images, or one video").filter("Images and videos", &["png", "jpg", "jpeg", "mp4", "mov", "webm", "mkv", "avi", "m4v"]),
                        Ask::Frames,
                    ));
                }
                if Button::new("Remove Unused").id_salt("assets-unused").enabled(!busy && !a.list.is_empty()).show(ui).clicked() {
                    action = Some(("Removing unused images".into(), vec![json!({"op": "remove_unused_assets"})]));
                }
            });
            let _ = Row::new().show(ui, |ui, _| {
                // Labels of their own: a TextField in a row shows none.
                Text::new("Frames").show(ui);
                let _ = TextField::new("Frames (blank: all, up to 240)", Bind::bound(&mut a.frames)).id_salt("assets-frames-n").show(ui);
                Text::new("Start").show(ui);
                let _ = TextField::new("Start", Bind::bound(&mut a.start)).id_salt("assets-frames-start").show(ui);
                Text::new("Every").show(ui);
                let _ = TextField::new("Every", Bind::bound(&mut a.every)).id_salt("assets-frames-every").show(ui);
            });
            if let Some(job) = &a.job {
                let _ = Row::new().show(ui, |ui, _| {
                    Text::new(format!("{}… {:.0} s", job.what, job.started.elapsed().as_secs_f64())).show(ui);
                    if job.thread.is_some() && job.what.starts_with("Importing") && Button::new("Cancel").id_salt("assets-cancel").show(ui).clicked() {
                        if let Some(t) = job.thread {
                            axibridge_document::door::interrupt(t);
                        }
                    }
                });
                ctx.request_repaint_after(Duration::from_millis(250));
            } else if !a.message.is_empty() {
                Text::new(a.message.clone()).show(ui);
            }
            ui.separator();
            if a.list.is_empty() && a.job.is_none() {
                Text::new("No images yet: Add Images… or Import Frames….").shade(Shade::Muted).show(ui);
            }
            egui::ScrollArea::vertical().id_salt("assets-list").max_height(260.0).show(ui, |ui| {
                for entry in a.list.clone() {
                    let name = entry["name"].as_str().unwrap_or("").to_string();
                    let stamp = entry["bytes"].as_u64().unwrap_or(0) ^ entry["frames"].as_u64().unwrap_or(0) << 40;
                    let thumb = match a.thumbs.get(&name) {
                        Some((s, t)) if *s == stamp => t.clone(),
                        _ => {
                            let t = thumbnail(&ctx, &name);
                            a.thumbs.insert(name.clone(), (stamp, t.clone()));
                            t
                        }
                    };
                    ui.horizontal(|ui| {
                        let side = 40.0;
                        match &thumb {
                            Some(t) => {
                                let s = t.size_vec2();
                                let k = side / s.x.max(s.y);
                                ui.add(egui::Image::new(t).fit_to_exact_size(s * k));
                            }
                            None => {
                                ui.allocate_exact_size(Vec2::splat(side), egui::Sense::hover());
                            }
                        }
                        let picked = a.selected.as_deref() == Some(name.as_str());
                        if ToggleButton::new(name.clone(), Bind::given(picked)).id_salt(format!("asset-{name}")).show(ui).value().is_some() {
                            a.selected = if picked { None } else { Some(name.clone()) };
                            a.rename = name.trim_end_matches('#').to_string();
                            a.confirm_delete = None;
                        }
                        Text::new(describe(&entry)).shade(Shade::Muted).show(ui);
                    });
                }
            });
            let Some(sel) = a.selected.clone().filter(|s| a.entry(s).is_some()) else { return };
            ui.separator();
            let _ = Row::new().show(ui, |ui, _| {
                Text::new("Name").show(ui);
                let _ = TextField::new("Name", Bind::bound(&mut a.rename)).id_salt("asset-rename").show(ui);
                let new = a.rename.trim().to_string();
                if Button::new("Rename").id_salt("asset-rename-go").enabled(!busy && !new.is_empty() && new != sel.trim_end_matches('#')).show(ui).clicked() {
                    action = Some((format!("Renaming {sel}"), vec![json!({"op": "rename_asset", "name": sel, "to": new})]));
                }
                let still = !sel.ends_with('#');
                if Button::new("Replace…").id_salt("asset-replace").enabled(!busy && still).show(ui).clicked() {
                    ask = Some((FileDialog::open().title(format!("New pixels for {sel}")).filter("Images", &["png", "jpg", "jpeg"]), Ask::Replace(sel.clone())));
                }
                let confirm = a.confirm_delete.as_deref() == Some(sel.as_str());
                if Button::new(if confirm { "Delete: click again" } else { "Delete" }).id_salt("asset-delete").enabled(!busy).show(ui).clicked() {
                    if confirm {
                        a.confirm_delete = None;
                        action = Some((format!("Deleting {sel}"), vec![json!({"op": "delete_asset", "name": sel})]));
                    } else {
                        a.confirm_delete = Some(sel.clone());
                    }
                }
            });
            // Separate.
            ui.add_space(6.0);
            Text::new(format!("Separate {sel} into one layer per plate, each with its pen (one undo step)")).show(ui);
            let gens: Vec<Entry<String>> = sources.iter().map(|(id, label)| Entry::new(id.clone(), label.clone())).collect();
            let modes: Vec<Entry<String>> = [("cmyk", "CMYK"), ("cmy", "CMY (no black plate)"), ("rgb", "RGB"), ("hsl", "HSL"), ("tone", "Tone bands")]
                .into_iter()
                .map(|(v, l)| Entry::new(v.to_owned(), l.to_owned()))
                .collect();
            let _ = Row::new().show(ui, |ui, _| {
                if let Some(g) = Select::new("Generator", Bind::given(a.module.clone()), &gens).id_salt("sep-module").show(ui).value() {
                    a.module = g.clone();
                }
                if let Some(m) = Select::new("Plates", Bind::given(a.mode.clone()), &modes).id_salt("sep-mode").show(ui).value() {
                    a.mode = m.clone();
                    a.set_plates();
                }
            });
            let same: Vec<Entry<String>> = std::iter::once(Entry::new(String::new(), "same as above".to_owned()))
                .chain(sources.iter().filter(|(id, _)| *id != a.module).map(|(id, label)| Entry::new(id.clone(), label.clone())))
                .collect();
            for (i, plate) in a.plates.iter_mut().enumerate() {
                ui.horizontal(|ui| {
                    if let Some(v) = Checkbox::new(Bind::given(plate.on)).label(plate.name.clone()).id_salt(format!("sep-on-{i}")).show(ui).value() {
                        plate.on = *v;
                    }
                    if let Some(p) = Select::new("Pen", Bind::given(plate.pen.clone()), &pens).id_salt(format!("sep-pen-{i}")).show(ui).value() {
                        plate.pen = p.clone();
                    }
                    if let Some(g) = Select::new("Generator", Bind::given(plate.generator.clone()), &same).id_salt(format!("sep-gen-{i}")).show(ui).value() {
                        plate.generator = g.clone();
                    }
                });
            }
            let _ = SliderField::new("Misregistration (mm)", Bind::bound(&mut a.slop), 0.0..=3.0).id_salt("sep-slop").show(ui);
            if a.mode == "cmyk" {
                Text::new("Black is pulled out at the generator's Black generation (default 1); at 0 the K plate comes out empty.").shade(Shade::Muted).show(ui);
            }
            let on: Vec<Value> = a
                .plates
                .iter()
                .filter(|p| p.on)
                .map(|p| json!({"name": p.name, "params": p.params, "generator": (!p.generator.is_empty()).then_some(&p.generator), "pen_id": (!p.pen.is_empty()).then_some(&p.pen)}))
                .collect();
            let label = format!("Separate into {} layers", on.len());
            if Button::new(label).id_salt("sep-go").enabled(!busy && !on.is_empty() && !a.module.is_empty()).show(ui).clicked() {
                // The web app's Separate row sends no seed (0): the drift is the same at every press.
                action = Some((
                    format!("Separating {sel}"),
                    vec![json!({"op": "separate", "module": a.module, "params": {"image": sel}, "plates": on, "misregistration_mm": (a.slop * 100.0).round() / 100.0, "seed": 0})],
                ));
            }
        });
    a.open = open;
    if let Some((dialog, then)) = ask
        && let Some(d) = a.dialogs.as_mut()
    {
        d.ask(dialog, then);
    }
    if let Some((what, ops)) = action {
        a.message.clear();
        scene.assets_ui.job = run(scene, what, ops, None, &ctx);
    }
}
