//! File basics: New, Open, Save, Save As, the engine's unkept-work flow and the recovery offer at start, with the web
//! app's words and requests (`recovery_ui.js`, `main.js` `saveProject`/`saveProjectAs`, `settings.js`).
//!
//! Replacing a project with unsaved changes asks first, as `resolveProjectReplacement` does: Cancel, Discard,
//! Continue with recovery, Save. The choice travels to `/api/project/new` or `/api/project/load` as its
//! `recovery_action`; Save stores the project first. The engine refuses a replacement without one while work is
//! unkept (`_guard_replacement`), and its words reach the status bar.

use crate::Scene;
use crate::server::{Pick, Recovery};
use craft::behavior::{DisplayOrder, ItemSource, Selection};
use craft::ui::contract::{Bind, CollectionEvent, SelectMode, Show as _, ShowCollection as _, ShowContainer as _};
use craft::ui::dialog::Dialog;
use craft::ui::display::{Shade, Text};
use craft::ui::list::{List, ListRow};
use craft::ui::sections::{DialogRole, FooterButton};
use egui::Ui;
use serde_json::{Value, json};
use std::borrow::Cow;

/// What replaces the project once the unkept work is settled.
#[derive(Clone, Debug)]
pub enum Replace {
    New,
    Load(String),
}

/// The file dialog open now, if any.
pub enum FileDialog {
    /// Unsaved changes: what happens to them before `then`.
    Unkept { then: Replace, open: bool },
    /// A saved project to open.
    Open { selection: Selection<String>, open: bool },
    /// The recoveries the engine offers at start.
    Recover { entries: Vec<Recovery>, selection: Selection<String>, open: bool },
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
        Some(Value::String(text)) => text.clone(),
        _ => "unknown time".to_owned(),
    }
}

impl Scene {
    /// New or Open: asks about unsaved changes first, then replaces the project.
    pub fn replace(&mut self, then: Replace) {
        if self.dirty {
            self.file = Some(FileDialog::Unkept { then, open: true });
        } else {
            self.replace_now(then, None);
        }
    }

    fn replace_now(&mut self, then: Replace, action: Option<&str>) {
        let action = action.map_or(Value::Null, |action| json!(action));
        match then {
            Replace::New => self.file_call("/api/project/new", json!({ "recovery_action": action }), "new project"),
            Replace::Load(name) => self.file_call("/api/project/load", json!({ "name": name, "recovery_action": action }), "opened"),
        }
    }

    fn file_call(&mut self, path: &str, body: Value, what: &'static str) {
        self.send_unsaved();
        self.worker.change(crate::server::Change::Call { method: "POST", path: path.to_owned(), body, what, pick: Pick::Keep });
    }

    /// Save: the project under its name.
    pub fn save(&mut self) {
        self.file_call("/api/project/save", json!({}), "saved");
    }

    /// Save As: the project under `name`, which renames it and leaves the old folder on disk.
    pub fn save_as(&mut self, name: &str) {
        self.file_call("/api/project/save", json!({ "name": name }), "saved");
    }

    /// Open…: the list of saved projects.
    pub fn ask_open(&mut self) {
        self.file = Some(FileDialog::Open { selection: Selection::default(), open: true });
    }

    /// The recovery offer at start, when the engine has recoveries to offer. Showing it uses up the offer.
    pub fn offer_recoveries(&mut self, entries: Vec<Recovery>) {
        if entries.is_empty() {
            return;
        }
        self.file_call("/api/recovery/ack", json!({}), "recovery offered");
        self.file = Some(FileDialog::Recover { entries, selection: Selection::default(), open: true });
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
    let Some(dialog) = scene.file.as_mut() else { return };
    // Enter does not reach a dialog's buttons from inside it in this app: read here, it is the default button.
    let enter = ui.input(|input| input.key_pressed(egui::Key::Enter));
    let mut done: Option<Box<dyn FnOnce(&mut Scene)>> = None;
    let still_open = match dialog {
        FileDialog::Unkept { then, open } => {
            let buttons = [
                FooterButton::new("Save", DialogRole::Accept),
                FooterButton::new("Continue with recovery", DialogRole::Other),
                FooterButton::new("Discard", DialogRole::Destructive),
                FooterButton::new("Cancel", DialogRole::Cancel),
            ];
            let shown = Dialog::prompt("Replace unfinished project?").opened(Bind::bound(&mut *open)).buttons(buttons).show(ui, |ui, _| {
                Text::new("This project has changes since its last save. Choose what happens to those changes before continuing.").show(ui);
            });
            let then = then.clone();
            let picked = if enter && *open { Some(0) } else { shown.picked };
            match picked {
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
            let rows: Vec<(String, String)> = scene.projects.iter().map(|name| (name.clone(), name.clone())).collect();
            let mut chosen = None;
            let buttons = [FooterButton::new("Open", DialogRole::Accept), FooterButton::new("Cancel", DialogRole::Cancel)];
            let shown = Dialog::new("Open Project").opened(Bind::bound(&mut *open)).buttons(buttons).show(ui, |ui, _| {
                chosen = pick_list(ui, "Saved projects", &rows, selection);
            });
            if (enter && *open) || shown.picked == Some(0) {
                chosen = chosen.or_else(|| selection.lead.clone());
            }
            if let Some(name) = chosen.clone() {
                done = Some(Box::new(move |scene: &mut Scene| scene.replace(Replace::Load(name))));
            }
            *open && chosen.is_none() && shown.picked.is_none()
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
    };
    if !still_open || done.is_some() {
        scene.file = None;
    }
    if let Some(done) = done {
        done(scene);
    }
}
