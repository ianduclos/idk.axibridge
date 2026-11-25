//! File basics: New, Open, Save, Save As, the unkept-work question and the recovery offers, with the web app's words
//! and requests (`recovery_ui.js`, `main.js` `saveProject`/`saveProjectAs`, `settings.js`).
//!
//! Replacing a project with unsaved changes asks first, as `resolveProjectReplacement` does: Cancel, Discard,
//! Continue with recovery, Save.
//!
//! * **Engine mode**: the choice travels to `/api/project/new` or `/api/project/load` as its `recovery_action`;
//!   Save stores the project first. The engine refuses a replacement without one while work is unkept
//!   (`_guard_replacement`), and its words reach the status bar.
//! * **Document mode** (`native/DOCUMENT.md` stage 2): the document host does the file work. Save writes the
//!   document's package (`NAME.axibridge`); a document that has none yet (new, or an old project folder imported)
//!   asks for a name first, and the first Save of an imported folder proposes its name, beside it in the projects
//!   folder. Continue with recovery writes a recovery point, then replaces; Discard removes the document's recovery
//!   points, then replaces; Save saves, and only once that is done replaces. Open lists the documents and the old
//!   project folders of the projects folder, with "Other location…" for the macOS panel. Two offers: a package
//!   opened with a recovery point newer than its save (Restore, Discard, Keep for later), and at start the untitled
//!   documents an earlier session never saved (Restore, Start fresh, Keep for later).

use crate::Scene;
use crate::server::{FileOp, Pick, Recovery};
use craft::behavior::{DisplayOrder, ItemSource, Selection};
use craft::dialogs::{Dialogs, FileDialog as Panel, Wake};
use craft::ui::contract::{Bind, CollectionEvent, SelectMode, Show as _, ShowCollection as _, ShowContainer as _};
use craft::ui::dialog::Dialog;
use craft::ui::display::{Shade, Text};
use craft::ui::list::{List, ListRow};
use craft::ui::sections::{DialogRole, FooterButton};
use egui::Ui;
use serde_json::{Value, json};
use std::borrow::Cow;
use std::path::PathBuf;

/// What replaces the project once the unkept work is settled.
#[derive(Clone, Debug)]
pub enum Replace {
    New,
    /// A saved project by name (document mode: its document, else its old folder).
    Load(String),
    /// Document mode: a document, an old project folder or an untitled package, by path.
    Path(PathBuf),
    /// Nothing: the window closes (document mode; the close asked about unsaved changes first).
    Quit,
}

/// The file dialog open now, if any.
pub enum FileDialog {
    /// Unsaved changes: what happens to them before `then`.
    Unkept { then: Replace, open: bool },
    /// A saved project to open (document mode: rows keyed by path).
    Open { selection: Selection<String>, open: bool },
    /// The recoveries the engine offers at start.
    Recover { entries: Vec<Recovery>, selection: Selection<String>, open: bool },
    /// Document mode: the opened package has a recovery point newer than its save.
    Offer { at: String, open: bool },
    /// Document mode, at start: never-saved documents an earlier session left (path, label).
    Untitled { entries: Vec<(String, String)>, selection: Selection<String>, open: bool },
}

/// Names a list over: rows of (key, label).
struct Names<'a>(&'a [(String, String)]);

impl DisplayOrder<String> for Names<'_> {
    fn len(&self) -> usize {
        self.0.len()
    }

    fn key(&self, at: usize) -> String {
        self.0[at].0.clone()
    }

    fn text(&self, at: usize) -> Option<Cow<'_, str>> {
        Some(Cow::Borrowed(self.0[at].1.as_str()))
    }
}

impl ItemSource<String> for Names<'_> {}

/// A single-choice list of `rows` in a dialog body; returns the key a double click or Enter activated.
fn pick_list(ui: &mut Ui, label: &str, rows: &[(String, String)], selection: &mut Selection<String>) -> Option<String> {
    if selection.lead.as_ref().is_none_or(|lead| !rows.iter().any(|(key, _)| key == lead)) {
        *selection = rows.first().map(|(key, _)| Selection::single(key.clone())).unwrap_or_default();
    }
    let names = Names(rows);
    let out = List::<String>::new(label.to_owned())
        .select(SelectMode::Single)
        .selection(Bind::bound(selection))
        .empty("Nothing to choose")
        .show_items(ui, &names, &mut |key, icx| {
            let at = names.index_of(key).unwrap_or(0);
            ListRow::new(rows[at].1.clone()).state(icx.row.clone())
        });
    out.events.into_iter().find_map(|event| if let CollectionEvent::Activate(key) = event { Some(key) } else { None })
}

/// A recovery's time as the list shows it: the engine's timestamp, seconds since 1970 or text.
fn when(value: &Option<Value>) -> String {
    match value {
        Some(Value::Number(seconds)) => {
            let seconds = seconds.as_f64().unwrap_or(0.0) as i64;
            let (days, rest) = (seconds.div_euclid(86_400), seconds.rem_euclid(86_400));
            // Civil date from days since 1970-01-01 (Howard Hinnant's algorithm), in UTC.
            let z = days + 719_468;
            let era = z.div_euclid(146_097);
            let doe = z - era * 146_097;
            let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
            let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
            let mp = (5 * doy + 2) / 153;
            let day = doy - (153 * mp + 2) / 5 + 1;
            let month = if mp < 10 { mp + 3 } else { mp - 9 };
            let year = yoe + era * 400 + i64::from(month <= 2);
            format!("{year}-{month:02}-{day:02} {:02}:{:02} UTC", rest / 3600, rest % 3600 / 60)
        }
        Some(Value::String(text)) => text.replace('T', " ").replace('Z', " UTC"),
        _ => "unknown time".to_owned(),
    }
}

/// The "Other location…" Open panel. `AXIBRIDGE_OPEN_DOCUMENT_ANSWER` answers it with that path instead of a native
/// panel, for a scripted check.
pub fn open_dialogs(ctx: &egui::Context) -> Dialogs<()> {
    let wake = ctx.clone();
    let mut dialogs = Dialogs::new(Wake::new(move || wake.request_repaint()));
    if let Some(path) = std::env::var_os("AXIBRIDGE_OPEN_DOCUMENT_ANSWER") {
        let path = PathBuf::from(path);
        dialogs.set_override(Some(Box::new(move |_| craft::dialogs::Answer::Paths(vec![path.clone()]))));
    }
    dialogs
}

impl Scene {
    /// Whether the open project is a document in this process (document mode).
    pub fn is_document(&self) -> bool {
        self.worker.remote().is_some()
    }

    fn doc_path(&self) -> Option<PathBuf> {
        self.doc_file.get("path").and_then(Value::as_str).map(PathBuf::from)
    }

    /// Document mode, the window's close with unsaved changes: Save, Don't Save or Cancel, as any Mac app asks (Ian,
    /// 2026-11-25). A clean close therefore leaves no recovery point, and the recovery offers at the next start mean a
    /// crash or a kill. Returns whether it asked (the close is then held).
    pub fn ask_before_close(&mut self) -> bool {
        if !self.is_document() || !(self.dirty || self.unsaved.is_some()) {
            return false;
        }
        if !matches!(self.file, Some(FileDialog::Unkept { then: Replace::Quit, .. })) {
            self.file = Some(FileDialog::Unkept { then: Replace::Quit, open: true });
        }
        true
    }

    /// New or Open: asks about unsaved changes first, then replaces the project.
    pub fn replace(&mut self, then: Replace) {
        if self.dirty {
            self.file = Some(FileDialog::Unkept { then, open: true });
        } else {
            self.replace_now(then, None);
        }
    }

    fn replace_now(&mut self, then: Replace, action: Option<&str>) {
        if self.is_document() {
            return self.replace_document(then, action);
        }
        let action = action.map_or(Value::Null, |action| json!(action));
        match then {
            Replace::New => self.file_call("/api/project/new", json!({ "recovery_action": action }), "new project"),
            Replace::Load(name) => self.file_call("/api/project/load", json!({ "name": name, "recovery_action": action }), "opened"),
            Replace::Path(path) => self.status = format!("engine mode opens saved projects by name, not {}", path.display()),
            Replace::Quit => self.quit_wanted = true,
        }
    }

    /// Document mode: the unkept work settled as `action` says, then `then`.
    fn replace_document(&mut self, then: Replace, action: Option<&str>) {
        match action {
            Some("save") => {
                // Replaced once the save is done (`file_done`); a document with no file yet is named first.
                self.after_save = Some(then);
                if self.doc_path().is_some() && self.doc_file.get("read_only").and_then(Value::as_bool) != Some(true) {
                    self.file_op(FileOp::Save);
                } else {
                    self.ask_save_as();
                }
                return;
            }
            Some("recover") => self.file_op(FileOp::Checkpoint),
            // Closing: the window goes once the unkept work and its recovery points are gone (`file_done`).
            Some("discard") if matches!(then, Replace::Quit) => {
                self.quit_on_discard = true;
                return self.file_op(FileOp::Discard);
            }
            Some("discard") => self.file_op(FileOp::Discard),
            _ => {}
        }
        self.send_unsaved();
        match then {
            Replace::Quit => self.quit_wanted = true,
            Replace::New => self.file_op(FileOp::New),
            Replace::Load(name) => self.worker.change(crate::server::Change::Open(name)),
            Replace::Path(path) => self.file_op(FileOp::Open(path)),
        }
    }

    fn file_call(&mut self, path: &str, body: Value, what: &'static str) {
        self.send_unsaved();
        self.worker.change(crate::server::Change::Call { method: "POST", path: path.to_owned(), body, what, pick: Pick::Keep });
    }

    fn file_op(&mut self, op: FileOp) {
        self.send_unsaved();
        self.worker.change(crate::server::Change::File(op));
    }

    /// Save: the project under its name (document mode: its package; one without asks for a name first).
    pub fn save(&mut self) {
        if !self.is_document() {
            return self.file_call("/api/project/save", json!({}), "saved");
        }
        if self.doc_path().is_none() || self.doc_file.get("read_only").and_then(Value::as_bool) == Some(true) {
            return self.ask_save_as();
        }
        self.file_op(FileOp::Save);
    }

    /// Save As: the project under `name`, which renames it and leaves the old folder on disk (document mode:
    /// `<projects folder>/<name>.axibridge`, replacing an existing document only once the prompt asked).
    pub fn save_as(&mut self, name: &str, replace: bool) {
        if !self.is_document() {
            return self.file_call("/api/project/save", json!({ "name": name }), "saved");
        }
        self.file_op(FileOp::SaveAs { path: self.save_path(name), replace });
    }

    /// Where Save As puts `name`: beside the folder the document was imported from (D8), else in the projects
    /// folder (D2 (a)).
    pub fn save_path(&self, name: &str) -> PathBuf {
        save_path_in(&self.doc_file, name)
    }

    /// The name Save As starts with: the document's, else the folder it came from, else the project's.
    pub fn save_as_name(&self) -> String {
        if let Some(title) = self.doc_file.get("title").and_then(Value::as_str).filter(|t| !t.is_empty()) {
            return title.to_owned();
        }
        if self.name.is_empty() { "untitled".to_owned() } else { self.name.clone() }
    }

    /// Open…: the list of saved projects.
    pub fn ask_open(&mut self) {
        if self.is_document() {
            self.projects = crate::local::project_names();
        }
        self.file = Some(FileDialog::Open { selection: Selection::default(), open: true });
    }

    /// Document mode: the macOS Open panel, for a document or an old project folder anywhere.
    pub fn ask_open_other(&mut self) {
        if !self.is_document() {
            self.status = "engine mode opens saved projects from the list".to_owned();
            return;
        }
        let panel = Panel::folder().title("Open an AxiBridge document or an old project folder").directory(crate::local::projects_root());
        self.open_dialogs.ask(panel, ());
    }

    /// The recovery offer at start, when the engine has recoveries to offer. Showing it uses up the offer.
    pub fn offer_recoveries(&mut self, entries: Vec<Recovery>) {
        if entries.is_empty() {
            return;
        }
        self.file_call("/api/recovery/ack", json!({}), "recovery offered");
        self.file = Some(FileDialog::Recover { entries, selection: Selection::default(), open: true });
    }

    /// Document mode, at start: the never-saved documents an earlier session left in the untitled store.
    pub fn offer_untitled(&mut self) {
        let entries: Vec<(String, String)> = axibridge_document::file::untitled_offers()
            .into_iter()
            .map(|o| {
                let at = when(&Some(Value::String(o.info.at.clone())));
                (o.path.display().to_string(), format!("{}  ({at})", o.info.name))
            })
            .collect();
        if !entries.is_empty() && self.file.is_none() {
            self.file = Some(FileDialog::Untitled { entries, selection: Selection::default(), open: true });
        }
    }

    /// Document mode: the host's file facts, after any change to them. A package opened with a recovery point
    /// newer than its save is offered once.
    pub fn file_facts(&mut self, facts: Value) {
        self.dirty = facts.get("dirty").and_then(Value::as_bool).unwrap_or(self.dirty);
        if let Some(path) = facts.get("path").and_then(Value::as_str) {
            if self.doc_file.get("path").and_then(Value::as_str) != Some(path) {
                crate::local::remember(std::path::Path::new(path));
                self.recent = crate::local::recent();
            }
        }
        let offer = facts.get("recovery").filter(|r| r.is_object()).map(|r| r.get("at").and_then(Value::as_str).unwrap_or("").to_owned());
        let key = facts.get("path").and_then(Value::as_str).map(str::to_owned);
        if let (Some(at), Some(key)) = (offer, key) {
            if self.offered.as_deref() != Some(key.as_str()) && self.file.is_none() {
                self.offered = Some(key);
                self.file = Some(FileDialog::Offer { at, open: true });
            }
        }
        self.doc_file = facts;
    }

    /// Document mode: a file command was done.
    pub fn file_done(&mut self, what: &str, info: &Value) {
        match what {
            "saved" => {
                let path = info.get("path").and_then(Value::as_str).unwrap_or("");
                self.status = format!("saved {path}");
                self.projects = crate::local::project_names();
                self.recent = crate::local::recent();
                if let Some(then) = self.after_save.take() {
                    self.replace_now(then, None);
                }
            }
            "held" => {
                let n = info.get("layers").and_then(Value::as_array).map_or(0, Vec::len);
                self.status = if n == 0 {
                    "the drawing is today's".to_owned()
                } else {
                    format!("{n} layer(s) keep their saved drawing: a module draws them differently now (View > Update Drawing)")
                };
            }
            // Layers with an effect only Python runs, with no worker and no saved result: their last drawing stays.
            "waits" => {
                let n = info.get("layers").and_then(Value::as_array).map_or(0, Vec::len);
                self.status = format!("{n} layer(s) wait for Python: an effect only Python runs; their last drawing stays");
            }
            "recovery point" => {}
            "recovery discarded" => {
                self.status = "recovery discarded".to_owned();
                if std::mem::take(&mut self.quit_on_discard) {
                    self.quit_wanted = true;
                }
            }
            "drawing" => {}
            // An old folder's stored history attached below the undo steps: Undo simply reaches further.
            "history" => {}
            _ => {}
        }
    }

    /// Document mode: View > Update Drawing (D6 (a)).
    pub fn refresh_drawing(&mut self) {
        if self.is_document() {
            self.file_op(FileOp::Refresh);
        }
    }

    /// Open Recent: recent documents (document mode), else the saved projects, as (label, Open's params).
    pub fn recent_rows(&self) -> Vec<(String, Value)> {
        if self.is_document() {
            return self
                .recent
                .iter()
                .map(|p| (p.file_stem().map(|s| s.to_string_lossy().into_owned()).unwrap_or_default(), json!({ "path": p })))
                .collect();
        }
        self.projects.iter().map(|name| (name.clone(), json!({ "name": name }))).collect()
    }
}

/// [`Scene::save_path`] from the document's file facts.
pub fn save_path_in(doc_file: &Value, name: &str) -> PathBuf {
    let file = format!("{}.{}", folder_of(name), axibridge_document::file::EXTENSION);
    match doc_file.get("proposed").and_then(Value::as_str).map(PathBuf::from).and_then(|p| p.parent().map(PathBuf::from)) {
        Some(dir) => dir.join(file),
        None => crate::local::projects_root().join(file),
    }
}

/// The folder name a project is saved under: `project_io.safe_name`, as `saveProjectAs` mirrors it.
pub fn folder_of(name: &str) -> String {
    let mut out = String::new();
    let mut run = false;
    for c in name.chars() {
        if c.is_ascii_alphanumeric() || "._ #-".contains(c) {
            out.push(c);
            run = false;
        } else if !run {
            out.push('_');
            run = true;
        }
    }
    let trimmed = out.trim().to_owned();
    if trimmed.is_empty() { "untitled".to_owned() } else { trimmed }
}

/// Shows the open file dialog and carries out its answer.
pub fn show(ui: &mut Ui, scene: &mut Scene) {
    let document = scene.is_document();
    let Some(dialog) = scene.file.as_mut() else { return };
    // Enter does not reach a dialog's buttons from inside it in this app: read here, it is the default button.
    let enter = ui.input(|input| input.key_pressed(egui::Key::Enter));
    let mut done: Option<Box<dyn FnOnce(&mut Scene)>> = None;
    let still_open = match dialog {
        FileDialog::Unkept { then, open } => {
            let quit = matches!(then, Replace::Quit);
            let buttons = if quit {
                vec![FooterButton::new("Save", DialogRole::Accept), FooterButton::new("Don't Save", DialogRole::Destructive), FooterButton::new("Cancel", DialogRole::Cancel)]
            } else {
                vec![
                    FooterButton::new("Save", DialogRole::Accept),
                    FooterButton::new("Continue with recovery", DialogRole::Other),
                    FooterButton::new("Discard", DialogRole::Destructive),
                    FooterButton::new("Cancel", DialogRole::Cancel),
                ]
            };
            let (title, words) = if quit {
                ("Save changes before closing?", "This document has changes since its last save. Don't Save loses them.")
            } else if document {
                ("Replace unsaved document?", "This document has changes since its last save. Choose what happens to those changes before continuing.")
            } else {
                ("Replace unfinished project?", "This project has changes since its last save. Choose what happens to those changes before continuing.")
            };
            let shown = Dialog::prompt(title).opened(Bind::bound(&mut *open)).buttons(buttons).show(ui, |ui, _| {
                Text::new(words).show(ui);
            });
            let then = then.clone();
            let picked = if enter && *open { Some(0) } else { shown.picked };
            // The close question has no "Continue with recovery": its second button is Don't Save.
            let picked = if quit { picked.map(|at| if at == 1 { 2 } else if at == 2 { 3 } else { at }) } else { picked };
            match picked {
                Some(0) if document => done = Some(Box::new(move |scene: &mut Scene| scene.replace_now(then, Some("save")))),
                Some(0) => {
                    done = Some(Box::new(move |scene: &mut Scene| {
                        scene.save();
                        scene.replace_now(then, Some("save"));
                    }))
                }
                Some(1) => done = Some(Box::new(move |scene: &mut Scene| scene.replace_now(then, Some("recover")))),
                Some(2) => done = Some(Box::new(move |scene: &mut Scene| scene.replace_now(then, Some("discard")))),
                _ => {}
            }
            *open && picked.is_none()
        }
        FileDialog::Open { selection, open } => {
            // Document mode: documents and old folders by path; engine mode: saved projects by name.
            let rows: Vec<(String, String)> = if document {
                axibridge_document::file::openable(&crate::local::projects_root())
                    .into_iter()
                    .map(|(name, path, is_doc)| (path.display().to_string(), if is_doc { name } else { format!("{name}  (old project)") }))
                    .collect()
            } else {
                scene.projects.iter().map(|name| (name.clone(), name.clone())).collect()
            };
            let mut chosen = None;
            let mut other = false;
            let buttons: Vec<FooterButton> = if document {
                vec![FooterButton::new("Open", DialogRole::Accept), FooterButton::new("Other location…", DialogRole::Other), FooterButton::new("Cancel", DialogRole::Cancel)]
            } else {
                vec![FooterButton::new("Open", DialogRole::Accept), FooterButton::new("Cancel", DialogRole::Cancel)]
            };
            let title = if document { "Open" } else { "Open Project" };
            let shown = Dialog::new(title).opened(Bind::bound(&mut *open)).buttons(buttons).show(ui, |ui, _| {
                chosen = pick_list(ui, if document { "Documents and projects" } else { "Saved projects" }, &rows, selection);
            });
            if (enter && *open) || shown.picked == Some(0) {
                chosen = chosen.or_else(|| selection.lead.clone());
            }
            if document && shown.picked == Some(1) {
                other = true;
                done = Some(Box::new(|scene: &mut Scene| scene.ask_open_other()));
            }
            if let Some(key) = chosen.clone() {
                done = Some(if document {
                    Box::new(move |scene: &mut Scene| scene.replace(Replace::Path(PathBuf::from(key))))
                } else {
                    Box::new(move |scene: &mut Scene| scene.replace(Replace::Load(key)))
                });
            }
            *open && chosen.is_none() && shown.picked.is_none() && !other
        }
        FileDialog::Recover { entries, selection, open } => {
            let rows: Vec<(String, String)> =
                entries.iter().map(|entry| (entry.id.clone(), format!("{}  ({})", entry.name.clone().unwrap_or_else(|| "Untitled project".to_owned()), when(&entry.created_at)))).collect();
            let buttons = [
                FooterButton::new("Restore", DialogRole::Accept),
                FooterButton::new("Start fresh", DialogRole::Destructive),
                FooterButton::new("Keep for later", DialogRole::Cancel),
            ];
            let shown = Dialog::new("Recover unfinished project").opened(Bind::bound(&mut *open)).buttons(buttons).show(ui, |ui, _| {
                Text::new("Choose a saved recovery to restore, or start fresh. Only kept project content survives; unkept bench drafts are not included.")
                    .show(ui);
                let _ = pick_list(ui, "Recovery candidates", &rows, selection);
                Text::new("Start fresh discards the chosen recovery.").shade(Shade::Muted).show(ui);
            });
            let id = selection.lead.clone();
            let picked = if enter && *open { Some(0) } else { shown.picked };
            match (picked, id) {
                (Some(0), Some(id)) => done = Some(Box::new(move |scene: &mut Scene| scene.file_call(&format!("/api/recovery/{id}/restore"), json!({}), "opened"))),
                (Some(1), Some(id)) => done = Some(Box::new(move |scene: &mut Scene| scene.file_call(&format!("/api/recovery/{id}/discard"), json!({}), "recovery discarded"))),
                _ => {}
            }
            *open && picked.is_none()
        }
        FileDialog::Offer { at, open } => {
            let buttons = [
                FooterButton::new("Restore", DialogRole::Accept),
                FooterButton::new("Discard", DialogRole::Destructive),
                FooterButton::new("Keep for later", DialogRole::Cancel),
            ];
            let when = when(&Some(Value::String(at.clone())));
            let shown = Dialog::new("Restore unsaved work?").opened(Bind::bound(&mut *open)).buttons(buttons).show(ui, |ui, _| {
                Text::new(format!("This document has changes from {when} that were never saved. Restore them, or discard them and keep the saved document.")).show(ui);
                Text::new("Keep for later leaves them for the next time the document opens.").shade(Shade::Muted).show(ui);
            });
            let picked = if enter && *open { Some(0) } else { shown.picked };
            match picked {
                Some(0) => done = Some(Box::new(|scene: &mut Scene| scene.file_op(FileOp::Restore))),
                Some(1) => done = Some(Box::new(|scene: &mut Scene| scene.file_op(FileOp::Discard))),
                _ => {}
            }
            *open && picked.is_none()
        }
        FileDialog::Untitled { entries, selection, open } => {
            let buttons = [
                FooterButton::new("Restore", DialogRole::Accept),
                FooterButton::new("Start fresh", DialogRole::Destructive),
                FooterButton::new("Keep for later", DialogRole::Cancel),
            ];
            let rows = entries.clone();
            let shown = Dialog::new("Recover unsaved document").opened(Bind::bound(&mut *open)).buttons(buttons).show(ui, |ui, _| {
                Text::new("These documents were never saved. Choose one to restore, or start fresh.").show(ui);
                let _ = pick_list(ui, "Unsaved documents", &rows, selection);
                Text::new("Start fresh discards the chosen document.").shade(Shade::Muted).show(ui);
            });
            let path = selection.lead.clone();
            let picked = if enter && *open { Some(0) } else { shown.picked };
            match (picked, path) {
                (Some(0), Some(path)) => done = Some(Box::new(move |scene: &mut Scene| scene.replace(Replace::Path(PathBuf::from(path))))),
                (Some(1), Some(path)) => {
                    done = Some(Box::new(move |scene: &mut Scene| {
                        // Off the UI thread: a package can hold many pieces.
                        let path = PathBuf::from(path);
                        std::thread::spawn(move || {
                            if let Err(error) = axibridge_document::file::discard_untitled(&path) {
                                eprintln!("axibridge-native: {error}");
                            }
                        });
                        scene.status = "unsaved document discarded".to_owned();
                    }))
                }
                _ => {}
            }
            *open && picked.is_none()
        }
    };
    if !still_open || done.is_some() {
        scene.file = None;
    }
    if let Some(done) = done {
        done(scene);
    }
}
