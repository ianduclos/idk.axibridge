//! The line-asset gallery (document mode; docs/ASSET-GALLERY.md): finished line shapes kept across projects.
//!
//! **Placement, a first one:** two dialogs. Layer > Save to Gallery… (from the menu, no shortcut taken) collects the
//! selected layer, or the open bench's drawing, and shows it with a suggested name, tags (the most
//! used offered) and a note, and saves it. Layer > Gallery… browses: search over names, notes, tags and origins,
//! filters by tag, generator and geometry type, three tile sizes, newest first; the selected asset's name, tags and
//! note are edited there, it is deleted there (twice), **Add as layer** inserts an independent baked copy centred on
//! the paper guide (one undo step), and **Preview on canvas** folds the dialog to a small panel while the asset is
//! drawn over the canvas in blue at its insertion size and place, with an opacity and a Hide; Back to gallery or
//! Close ends it. The overlay is display only: no layer, no undo step. Alternatives for Ian: a Gallery tab in the
//! side panel; a strip along the canvas's foot.
//!
//! **The folder** is the machine's `CONFIG_DIR/gallery/` (one JSON file per asset), shared with the Python app; see
//! `axibridge_document::ops::gallery` for why the two apps never overwrite each other there. The dialog re-reads the
//! folder when it opens and every second while it is open, so assets saved in the web app appear.

use crate::Scene;
use crate::library::Picture;
use axibridge_document::ops::gallery::{self as store, Index};
use axibridge_engine::Path as Line;
use craft::ui::buttons::{Button, ToggleButton};
use craft::ui::contract::{Bind, Entry, Props as _, Show as _, ShowContainer as _};
use craft::ui::dialog::Dialog;
use craft::ui::display::{Shade, Text};
use craft::ui::pickers::Select;
use craft::ui::runtime::focus::Initial;
use craft::ui::sections::{DialogRole, FooterButton};
use craft::ui::text::{ChipField, TextField};
use egui::{Color32, Rect, Sense, Ui, Vec2};
use serde_json::{Value, json};
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

/// The overlay's blue (Flexoki blue 400, as the web's overlay is blue).
const OVERLAY: Color32 = Color32::from_rgb(0x43, 0x85, 0xbe);
const REREAD_EVERY: Duration = Duration::from_secs(1);

/// What a capture made: full-precision paths, a suggested name and the origin.
pub struct Captured {
    pub id: String,
    pub paths: Vec<Line>,
    pub name: String,
    pub origin: Value,
    pub picture: Picture,
}

/// The Save to Gallery dialog: the capture (collected off the window's thread), then its fields.
pub struct SaveDialog {
    started: Instant,
    what: String,
    result: Arc<Mutex<Option<Result<Captured, String>>>>,
    name: Option<String>,
    tags: Vec<String>,
    note: String,
    error: String,
}

/// The asset shown on the canvas while comparing.
pub struct Preview {
    pub id: String,
    pub name: String,
    /// The asset's sampled lines, already at their insertion place on the bed (millimetres).
    pub lines: Vec<Vec<(f64, f64)>>,
    pub opacity: f64,
    pub hidden: bool,
}

/// The gallery as the window knows it, and its dialogs.
pub struct GalleryUi {
    pub dir: PathBuf,
    pub index: Index,
    read_at: Option<Instant>,
    pub wanted: bool,
    pub save_wanted: bool,
    pub open: bool,
    pub query: String,
    pub tag: String,
    pub generator: String,
    pub geometry: String,
    pub size: f32,
    pub selected: Option<String>,
    /// The metadata being edited: for which asset, name, tags, note.
    edit: Option<(String, String, Vec<String>, String)>,
    confirm_delete: bool,
    pub preview: Option<Preview>,
    pub save: Option<SaveDialog>,
    pub last: String,
}

impl GalleryUi {
    pub fn new(config_dir: &Path) -> GalleryUi {
        GalleryUi {
            dir: store::dir_in(config_dir),
            index: Index::default(),
            read_at: None,
            wanted: false,
            save_wanted: false,
            open: false,
            query: String::new(),
            tag: String::new(),
            generator: String::new(),
            geometry: String::new(),
            size: 96.0,
            selected: None,
            edit: None,
            confirm_delete: false,
            preview: None,
            save: None,
            last: String::new(),
        }
    }

    fn reread(&mut self, now: bool) {
        if now || self.read_at.is_none_or(|t| t.elapsed() >= REREAD_EVERY) {
            self.read_at = Some(Instant::now());
            self.index.refresh(&self.dir);
        }
    }

    /// For `ui.inspect`.
    pub fn report(&self) -> Value {
        let save = self.save.as_ref().map(|s| {
            let ready = s.result.lock().map(|r| r.as_ref().map(|r| r.as_ref().map(|c| c.paths.len()).map_err(Clone::clone))).ok().flatten();
            json!({ "waiting": ready.is_none(), "elapsed": s.started.elapsed().as_secs_f64(), "paths": ready.as_ref().and_then(|r| r.as_ref().ok()), "error": ready.and_then(|r| r.err()).unwrap_or_else(|| s.error.clone()) })
        });
        json!({
            "open": self.open,
            "dir": self.dir,
            "assets": self.index.items().len(),
            "selected": self.selected,
            "preview": self.preview.as_ref().map(|p| json!({ "id": p.id, "opacity": p.opacity, "hidden": p.hidden, "lines": p.lines.len() })),
            "save": save,
            "last": self.last,
        })
    }
}

impl Scene {
    /// Layer > Save to Gallery…: collects the open bench's drawing, else the selected layer, behind the window.
    pub fn ask_save_to_gallery(&mut self) {
        let Some(remote) = self.worker.remote() else {
            self.status = "the gallery is for documents; in engine mode the web app saves to it".into();
            return;
        };
        let result = Arc::new(Mutex::new(None));
        let slot = result.clone();
        let what;
        if let Some((module, recipe)) = self.bench_ws.as_ref().and_then(|b| b.shown_recipe()) {
            // A bench: its drawing at full precision, generated again from the recipe it shows (not its preview).
            what = format!("the {module} bench's drawing");
            std::thread::spawn(move || {
                let made = generate_full(module, &recipe).map(|paths| {
                    let label = axibridge_document::catalog::SourceInfo::get(module).map(|i| i.label().to_owned()).unwrap_or_else(|| module.to_owned());
                    (paths, label.clone(), json!({ "kind": "generator", "module": module, "label": label }))
                });
                *slot.lock().unwrap_or_else(std::sync::PoisonError::into_inner) = Some(made.and_then(captured));
            });
        } else if let Some(group) = self.group_lead.then(|| self.groups_selected.last().cloned()).flatten() {
            // A group (a kept bench group): its visible layers as one asset, at the frame shown (`capture_group`).
            what = "the selected group".to_owned();
            let state = remote.published().state.clone();
            let pens = self.library.pens.clone();
            let master_t = remote.master_t().1;
            std::thread::spawn(move || {
                let made = store::capture_group(&state, &pens, &group, master_t);
                *slot.lock().unwrap_or_else(std::sync::PoisonError::into_inner) = Some(made.and_then(captured));
            });
        } else {
            let Some(layer) = self.selected.last().and_then(|at| self.layers.get(*at)).map(|l| (l.id.clone(), l.name.clone())) else {
                self.status = "select a layer or a group (or open a bench) to save its drawing to the gallery".into();
                return;
            };
            // At the timeline's frame when one is drawn (`Session.gallery_capture(layer_id, master_t)`).
            let master_t = remote.master_t().1;
            what = match master_t {
                Some(t) => format!("layer {} at t = {t:.3}", layer.1),
                None => format!("layer {}", layer.1),
            };
            let state = remote.published().state.clone();
            let pens = self.library.pens.clone();
            std::thread::spawn(move || {
                let made = store::capture_at(&state, &pens, &layer.0, master_t);
                *slot.lock().unwrap_or_else(std::sync::PoisonError::into_inner) = Some(made.and_then(captured));
            });
        }
        self.gallery.save = Some(SaveDialog { started: Instant::now(), what, result, name: None, tags: Vec::new(), note: String::new(), error: String::new() });
    }
}

fn captured((paths, name, origin): (Vec<Line>, String, Value)) -> Result<Captured, String> {
    store::bounds(&paths)?;
    let picture = Picture::of_lines(&store::sampled(&paths, 4000));
    Ok(Captured { id: axibridge_document::library::new_id32(), paths, name, origin, picture })
}

/// A generator's whole drawing from its params: the Rust engine's, else Python's through the door.
fn generate_full(module: &str, params: &Value) -> Result<Vec<Line>, String> {
    let doc = if axibridge_document::catalog::source_ported(module) {
        axibridge_engine::registry::run_source(module, params)?
    } else {
        axibridge_document::door::generate(module, params, &axibridge_document::door::GenOptions::default())?.doc
    };
    Ok(doc.layers.into_iter().flat_map(|l| l.paths).collect())
}

/// The most used tags, at most `n`, leaving out those in `taken` (case folded).
fn suggestions(index: &Index, taken: &[String], n: usize) -> Vec<String> {
    let taken: Vec<String> = taken.iter().map(|t| t.to_lowercase()).collect();
    index.tag_counts().into_iter().map(|(t, _)| t).filter(|t| !taken.contains(&t.to_lowercase())).take(n).collect()
}

/// Tags with suggestions to click (up to eight most used, as the web offers).
fn tag_editor(ui: &mut Ui, index: &Index, salt: &str, tags: &mut Vec<String>) {
    let _ = ChipField::new("Tags", Bind::bound(tags)).placeholder("Add a tag, then Enter").id_salt(("gallery-tags", salt)).show(ui);
    let offered = suggestions(index, tags, 8);
    if !offered.is_empty() {
        ui.horizontal_wrapped(|ui| {
            Text::new("Most used:").shade(Shade::Muted).show(ui);
            for tag in offered {
                if Button::new(tag.clone()).id_salt(("gallery-suggest", salt, tag.as_str())).show(ui).clicked() {
                    tags.push(tag);
                }
            }
        });
    }
}

/// Shows the Save to Gallery dialog while there is one.
pub fn show_save(ui: &mut Ui, scene: &mut Scene) {
    if std::mem::take(&mut scene.gallery.save_wanted) {
        scene.ask_save_to_gallery();
    }
    let Some(mut save) = scene.gallery.save.take() else { return };
    let ctx = ui.ctx().clone();
    let mut open = true;
    let mut action: Option<&'static str> = None;
    if scene.gallery.index.items().is_empty() {
        scene.gallery.reread(true);
    }
    let done = save.result.lock().unwrap_or_else(std::sync::PoisonError::into_inner).take();
    let mut slot = done;
    let index = &scene.gallery.index;
    let _ = Dialog::new("Save to Gallery")
        .opened(Bind::bound(&mut open))
        .close_on_enter(false)
        .initial_focus(Initial::Keep)
        .buttons([FooterButton::new("Cancel", DialogRole::Cancel)])
        .show(ui, |ui, _| {
            match &slot {
                None => {
                    // Pending work shows at once, with its time and a way out.
                    Text::new(format!("Collecting {}… {:.0} s", save.what, save.started.elapsed().as_secs_f64())).show(ui);
                    Text::new("Its own transform and effects, before regions and occlusion. Cancel stops waiting.").shade(Shade::Muted).show(ui);
                    ctx.request_repaint_after(Duration::from_millis(200));
                }
                Some(Err(why)) => {
                    Text::new(format!("Nothing to save from {}: {why}", save.what)).show(ui);
                }
                Some(Ok(c)) => {
                    let name = save.name.get_or_insert_with(|| c.name.clone());
                    let (rect, _) = ui.allocate_exact_size(Vec2::new(360.0, 160.0), Sense::hover());
                    c.picture.paint(ui, rect, Color32::from_rgb(0x10, 0x0f, 0x0f));
                    let points: usize = c.paths.iter().map(|p| p.points.len()).sum();
                    let (x0, y0, x1, y1) = store::bounds(&c.paths).unwrap_or_default();
                    let kind = store::geometry_type(&c.paths);
                    Text::new(format!("{} paths, {points} points, {:.1} × {:.1} mm, {kind}-based", c.paths.len(), x1 - x0, y1 - y0)).shade(Shade::Muted).show(ui);
                    let _ = TextField::new("Name", Bind::bound(name)).id_salt("gallery-save-name").show(ui);
                    tag_editor(ui, index, "save", &mut save.tags);
                    let _ = TextField::new("Note", Bind::bound(&mut save.note)).id_salt("gallery-save-note").show(ui);
                    if Button::new("Save to gallery").id_salt("gallery-save").show(ui).clicked() {
                        action = Some("save");
                    }
                    if !save.error.is_empty() {
                        Text::new(save.error.clone()).show(ui);
                    }
                }
            }
        });
    if action == Some("save") {
        if let Some(Ok(c)) = &slot {
            let name = save.name.clone().unwrap_or_default();
            let made = store::new_record(&c.id, &name, &save.tags, &save.note, &c.origin, &c.paths, &axibridge_document::library::now_iso())
                .and_then(|record| store::save(&scene.gallery.dir, &record));
            match made {
                Ok(meta) => {
                    scene.gallery.reread(true);
                    scene.gallery.last = format!("saved {} to the gallery", meta["name"].as_str().unwrap_or(""));
                    scene.status = scene.gallery.last.clone();
                    return;
                }
                // A failed save keeps what was typed.
                Err(why) => save.error = format!("not saved: {why}"),
            }
        }
    }
    if open {
        // The capture's answer stays with the dialog until it closes.
        if let Some(answer) = slot.take() {
            *save.result.lock().unwrap_or_else(std::sync::PoisonError::into_inner) = Some(answer);
        }
        scene.gallery.save = Some(save);
    }
}

/// One tile: the asset's picture and its name. True when clicked; `double` when double clicked.
fn tile(ui: &mut Ui, entry: &store::Entry, size: f32, on: bool) -> (bool, bool) {
    let (rect, response) = ui.allocate_exact_size(Vec2::new(size, size + 18.0), Sense::click());
    if ui.is_rect_visible(rect) {
        let visuals = ui.visuals();
        if on {
            ui.painter().rect_filled(rect.expand(2.0), 4.0, visuals.selection.bg_fill);
        }
        let pic = Rect::from_min_size(rect.min, Vec2::splat(size));
        Picture::of_lines(&entry.picture).paint(ui, pic, Color32::from_rgb(0x10, 0x0f, 0x0f));
        let mut name = entry.name().to_owned();
        let max = (size / 6.5) as usize;
        if name.chars().count() > max {
            name = name.chars().take(max.saturating_sub(1)).collect::<String>() + "…";
        }
        ui.painter().text(egui::pos2(rect.left() + 2.0, pic.bottom() + 3.0), egui::Align2::LEFT_TOP, name, egui::FontId::proportional(11.0), visuals.text_color());
    }
    (response.clicked(), response.double_clicked())
}

/// What a click in the gallery asks for.
enum Act {
    Select(String),
    SaveDetails(String, String, Vec<String>, String),
    Insert(String),
    Preview(String),
    Back,
    Delete(String),
}

/// Shows the Gallery while it is open: the grid, or the compact panel while an asset is previewed on the canvas.
pub fn show(ui: &mut Ui, scene: &mut Scene) {
    if std::mem::take(&mut scene.gallery.wanted) {
        if scene.worker.remote().is_none() {
            scene.status = "the gallery is for documents; in engine mode the web app's Gallery shows it".into();
        } else {
            scene.gallery.open = true;
            scene.gallery.reread(true);
        }
    }
    if !scene.gallery.open {
        scene.gallery.preview = None;
        return;
    }
    scene.gallery.reread(false);
    ui.ctx().request_repaint_after(REREAD_EVERY);
    let mut acts = Vec::new();
    let mut open = true;
    let g = &mut scene.gallery;
    if let Some(p) = g.preview.as_mut() {
        // The compact panel, in the window's corner so the paper's middle (where the asset lands) stays in view; the
        // canvas shows the asset in blue at its insertion size and place. Modal: the canvas takes no edit meanwhile.
        let _ = Dialog::new("Gallery preview")
            .opened(Bind::bound(&mut open))
            .close_on_enter(false)
            .initial_focus(Initial::Keep)
            .first_place(egui::pos2(76.0, 64.0))
            .buttons([FooterButton::new("Close", DialogRole::Cancel)])
            .show(ui, |ui, _| {
                ui.set_max_width(340.0);
                ui.label(egui::RichText::new(p.name.clone()).strong());
                Text::new("In blue on the canvas, centred on the paper guide, where Add as layer puts it.").shade(Shade::Muted).show(ui);
                ui.add_space(4.0);
                let mut opacity = p.opacity;
                let _ = craft::ui::form::SliderField::new("Overlay opacity", Bind::bound(&mut opacity), 0.1..=1.0).id_salt("gallery-opacity").show(ui);
                p.opacity = opacity;
                ui.add_space(4.0);
                ui.horizontal(|ui| {
                    if Button::new("Add as layer").id_salt("gallery-insert").variant(craft::theme::Variant::PRIMARY).show(ui).clicked() {
                        acts.push(Act::Insert(p.id.clone()));
                    }
                    if Button::new("Back to gallery").id_salt("gallery-back").show(ui).clicked() {
                        acts.push(Act::Back);
                    }
                    let hidden = p.hidden;
                    if ToggleButton::new("Hide overlay", Bind::given(hidden)).id_salt("gallery-hide").show(ui).value().is_some() {
                        p.hidden = !hidden;
                    }
                });
            });
    } else {
        let _ = Dialog::new("Gallery")
            .opened(Bind::bound(&mut open))
            .close_on_enter(false)
            .initial_focus(Initial::Keep)
            .buttons([FooterButton::new("Close", DialogRole::Cancel)])
            .show(ui, |ui, _| browse(ui, g, &mut acts));
    }
    if !open {
        scene.gallery.open = false;
        scene.gallery.preview = None;
    }
    for act in acts {
        perform(scene, act);
    }
}

/// Width of the grid's column and of the details' column.
const GRID_W: f32 = 400.0;
const DETAILS_W: f32 = 300.0;

fn browse(ui: &mut Ui, g: &mut GalleryUi, acts: &mut Vec<Act>) {
    let _ = TextField::search("Search names, notes, tags and origins", Bind::bound(&mut g.query)).id_salt("gallery-search").show(ui);
    // The four filters on one line, under the search.
    ui.horizontal(|ui| {
        let mut tags = vec![Entry::new(String::new(), "All tags".to_owned())];
        tags.extend(g.index.tag_counts().into_iter().map(|(t, n)| Entry::new(t.clone(), format!("{t} ({n})"))));
        if let Some(t) = Select::new("Tag", Bind::given(g.tag.clone()), &tags).id_salt("gallery-tag").show(ui).value() {
            g.tag = t.clone();
        }
        let mut gens = vec![Entry::new(String::new(), "All generators".to_owned())];
        gens.extend(g.index.generators().into_iter().map(|(m, l)| Entry::new(m, l)));
        if let Some(m) = Select::new("Generator", Bind::given(g.generator.clone()), &gens).id_salt("gallery-gen").show(ui).value() {
            g.generator = m.clone();
        }
        let types = [Entry::new(String::new(), "All types"), Entry::new("line".to_owned(), "Line-based"), Entry::new("shape".to_owned(), "Shape-based"), Entry::new("mixed".to_owned(), "Mixed")];
        if let Some(t) = Select::new("Type", Bind::given(g.geometry.clone()), &types).id_salt("gallery-type").show(ui).value() {
            g.geometry = t.clone();
        }
        let sizes = [Entry::new(72u32, "Small"), Entry::new(96u32, "Medium"), Entry::new(144u32, "Large")];
        if let Some(s) = Select::new("Size", Bind::given(g.size as u32), &sizes).id_salt("gallery-size").show(ui).value() {
            g.size = *s as f32;
        }
    });
    ui.add_space(6.0);
    let query = g.query.trim().to_lowercase();
    let items: Vec<store::Entry> = g
        .index
        .items()
        .into_iter()
        .filter(|e| g.tag.is_empty() || e.tags().iter().any(|t| t.eq_ignore_ascii_case(&g.tag)))
        .filter(|e| g.generator.is_empty() || e.meta["origin"]["module"].as_str() == Some(g.generator.as_str()))
        .filter(|e| g.geometry.is_empty() || e.meta["geometry_type"].as_str() == Some(g.geometry.as_str()))
        .filter(|e| query.is_empty() || e.haystack().contains(&query))
        .cloned()
        .collect();
    let selected = g.selected.clone().filter(|id| items.iter().any(|e| e.id() == id));
    ui.horizontal_top(|ui| {
        ui.vertical(|ui| {
            ui.set_width(GRID_W);
            egui::ScrollArea::vertical().id_salt("gallery-grid").max_height(420.0).auto_shrink([false, false]).show(ui, |ui| {
                if items.is_empty() {
                    let empty = if g.index.items().is_empty() { "The gallery is empty. Layer > Save to Gallery… keeps a layer here." } else { "No assets match these filters." };
                    Text::new(empty).shade(Shade::Muted).show(ui);
                }
                ui.horizontal_wrapped(|ui| {
                    for e in &items {
                        let (click, double) = tile(ui, e, g.size, selected.as_deref() == Some(e.id()));
                        if click {
                            acts.push(Act::Select(e.id().to_owned()));
                        }
                        if double {
                            acts.push(Act::Preview(e.id().to_owned()));
                        }
                    }
                });
            });
        });
        ui.separator();
        ui.vertical(|ui| {
            ui.set_width(DETAILS_W);
            let Some(e) = selected.as_deref().and_then(|id| items.iter().find(|e| e.id() == id)) else {
                ui.add_space(150.0);
                ui.vertical_centered(|ui| {
                    Text::new("Select a piece to see it, edit its details or add it as a layer.").shade(Shade::Faint).show(ui);
                });
                return;
            };
            details(ui, g, e, acts);
        });
    });
    let mut foot = format!("{} of {} piece{}", items.len(), g.index.items().len(), if g.index.items().len() == 1 { "" } else { "s" });
    for w in &g.index.warnings {
        foot.push_str(&format!(" · {w}"));
    }
    Text::new(foot).shade(Shade::Muted).show(ui);
    if !g.last.is_empty() {
        Text::new(g.last.clone()).shade(Shade::Muted).show(ui);
    }
}

fn details(ui: &mut Ui, g: &mut GalleryUi, e: &store::Entry, acts: &mut Vec<Act>) {
    let (rect, _) = ui.allocate_exact_size(Vec2::new(DETAILS_W - 10.0, 170.0), Sense::hover());
    Picture::of_lines(&e.picture).paint(ui, rect, Color32::from_rgb(0x10, 0x0f, 0x0f));
    let m = &e.meta;
    let num = |k: &str| m[k].as_f64().unwrap_or(0.0);
    let kind = match m["geometry_type"].as_str() {
        Some("shape") => "Shape-based",
        Some("mixed") => "Mixed",
        _ => "Line-based",
    };
    let created = m["created_at"].as_str().unwrap_or("");
    let origin = m["origin"]["label"].as_str().unwrap_or("");
    Text::new(format!("{:.1} × {:.1} mm · {kind} · from {origin} · {}", num("width_mm"), num("height_mm"), created.get(..10).unwrap_or(created))).shade(Shade::Muted).show(ui);
    let id = e.id().to_owned();
    if g.edit.as_ref().is_none_or(|(of, ..)| *of != id) {
        g.edit = Some((id.clone(), e.name().to_owned(), e.tags(), m["note"].as_str().unwrap_or("").to_owned()));
        g.confirm_delete = false;
    }
    let mut edit = g.edit.take().unwrap_or_default();
    let _ = TextField::new("Name", Bind::bound(&mut edit.1)).id_salt(("gallery-name", id.as_str())).show(ui);
    tag_editor(ui, &g.index, &id, &mut edit.2);
    let _ = TextField::new("Note", Bind::bound(&mut edit.3)).id_salt(("gallery-note", id.as_str())).show(ui);
    let changed = edit.1 != e.name() || edit.2 != e.tags() || edit.3 != m["note"].as_str().unwrap_or("");
    // The main action first, then looking, then the details' own Save, then Delete.
    ui.add_space(4.0);
    ui.horizontal_wrapped(|ui| {
        if Button::new("Add as layer").id_salt("gallery-add").variant(craft::theme::Variant::PRIMARY).tooltip("An independent copy at its own size, centred on the paper guide: one undo step").show(ui).clicked() {
            acts.push(Act::Insert(id.clone()));
        }
        if Button::new("Preview on canvas").id_salt("gallery-preview").tooltip("Shows it over the drawing, in blue, where Add as layer would put it").show(ui).clicked() {
            acts.push(Act::Preview(id.clone()));
        }
    });
    ui.horizontal_wrapped(|ui| {
        if Button::new("Save details").id_salt("gallery-save-details").enabled(changed).show(ui).clicked() {
            acts.push(Act::SaveDetails(id.clone(), edit.1.clone(), edit.2.clone(), edit.3.clone()));
        }
        let delete = if g.confirm_delete { "Delete: click again" } else { "Delete" };
        if Button::new(delete).id_salt("gallery-delete").show(ui).clicked() {
            acts.push(Act::Delete(id.clone()));
        }
    });
    if g.confirm_delete {
        Text::new("Layers already added from it stay as they are.").shade(Shade::Muted).show(ui);
    }
    g.edit = Some(edit);
}

fn perform(scene: &mut Scene, act: Act) {
    let g = &mut scene.gallery;
    match act {
        Act::Select(id) => {
            g.selected = Some(id);
            g.confirm_delete = false;
        }
        Act::SaveDetails(id, name, tags, note) => match store::update(&g.dir, &id, &name, &tags, &note) {
            Ok(meta) => {
                g.reread(true);
                g.edit = None;
                g.last = format!("details of {} saved", meta["name"].as_str().unwrap_or(""));
            }
            Err(why) => g.last = format!("not saved: {why}"),
        },
        Act::Delete(id) => {
            if !g.confirm_delete {
                g.confirm_delete = true;
                return;
            }
            g.confirm_delete = false;
            match store::delete(&g.dir, &id) {
                Ok(()) => {
                    g.reread(true);
                    g.selected = None;
                    g.last = "asset deleted from the gallery".into();
                }
                Err(why) => g.last = format!("not deleted: {why}"),
            }
        }
        Act::Back => g.preview = None,
        Act::Preview(id) => {
            let Some(remote) = scene.worker.remote() else { return };
            let guide = remote.published().state.meta.get("guide").cloned().unwrap_or(Value::Null);
            match store::read(&g.dir, &id).and_then(|(record, paths)| Ok((record, store::placement(&guide, &paths)?, paths))) {
                Ok((record, (dx, dy), paths)) => {
                    let lines = store::sampled(&paths, 60_000).into_iter().map(|l| l.into_iter().map(|(x, y)| (x + dx, y + dy)).collect()).collect();
                    g.selected = Some(id.clone());
                    g.preview = Some(Preview { id, name: record["name"].as_str().unwrap_or("").to_owned(), lines, opacity: 0.85, hidden: false });
                }
                Err(why) => g.last = format!("no preview: {why}"),
            }
        }
        Act::Insert(id) => match store::read(&g.dir, &id) {
            // Read once: a delete or an edit in the other app cannot split what goes into the layer.
            Ok((record, paths)) => {
                let name = record["name"].as_str().unwrap_or("Gallery asset").to_owned();
                g.preview = None;
                g.open = false;
                g.last = format!("{name} added as a layer");
                let body = json!({ "name": name, "paths": store::paths_to_json(&paths) });
                scene.call("POST", "/api/gallery/insert", body, "gallery asset added", crate::server::Pick::Layer);
            }
            Err(why) => g.last = format!("not added: {why}"),
        },
    }
}

/// The preview's lines on the canvas, over the drawing (display only), as egui shapes in screen points.
pub fn overlay_shapes(scene: &Scene, to_screen: &dyn Fn(f64, f64) -> egui::Pos2) -> Vec<egui::Shape> {
    let Some(p) = scene.gallery.preview.as_ref().filter(|p| !p.hidden && scene.gallery.open) else { return Vec::new() };
    let color = OVERLAY.gamma_multiply(p.opacity as f32);
    p.lines.iter().map(|l| egui::Shape::line(l.iter().map(|&(x, y)| to_screen(x, y)).collect(), egui::Stroke::new(1.25, color))).collect()
}
