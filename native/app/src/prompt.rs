//! The name prompt: a small dialog with one name field, for renaming a layer or a group and for Save As. Enter
//! answers as the first button does. Save As over another saved project asks once more, as the web app does.

use crate::Scene;
use crate::file::folder_of;
use craft::ui::contract::{Bind, Show as _, ShowContainer as _};
use craft::ui::dialog::Dialog;
use craft::ui::display::{Shade, Text};
use craft::ui::runtime::overlay::CloseReason;
use craft::ui::sections::{DialogRole, FooterButton};
use craft::ui::text::TextField;
use egui::Ui;

/// What a name is asked for.
#[derive(Clone, Debug, PartialEq)]
pub enum Purpose {
    /// A layer's or a group's new name.
    Rename { id: String, group: bool },
    /// The name to save the project under.
    SaveAs,
}

/// A name prompt while it is open.
pub struct NamePrompt {
    purpose: Purpose,
    name: String,
    open: bool,
    /// Save As onto this existing folder: asked once, the next answer overwrites it.
    overwrite: Option<String>,
}

impl Scene {
    /// Opens the name prompt for the layer or group `id`.
    pub fn ask_rename(&mut self, id: Option<&String>) {
        let Some(id) = id else { return };
        let (name, group) = match (self.group(id), self.layer_at(id)) {
            (Some(group), _) => (group.name.clone(), true),
            (None, Some(at)) => (self.layers[at].name.clone(), false),
            _ => return,
        };
        self.prompt = Some(NamePrompt { purpose: Purpose::Rename { id: id.clone(), group }, name, open: true, overwrite: None });
    }

    /// Opens Save As with the project's name (document mode: the document's, or the folder it was imported from).
    pub fn ask_save_as(&mut self) {
        let name = self.save_as_name();
        self.prompt = Some(NamePrompt { purpose: Purpose::SaveAs, name, open: true, overwrite: None });
    }
}

/// Shows the prompt while it is open and carries out its answer.
pub fn show(ui: &mut Ui, scene: &mut Scene) {
    // What Save As's overwrite question reads, taken before the prompt is borrowed.
    let document = scene.is_document();
    let doc_file = scene.doc_file.clone();
    let Some(prompt) = scene.prompt.as_mut() else { return };
    // Enter does not reach the dialog's buttons from its field in this app: it is read here, before the dialog runs.
    let enter = ui.input(|input| input.key_pressed(egui::Key::Enter));
    let (title, accept) = match &prompt.purpose {
        Purpose::Rename { group: true, .. } => ("Rename Group", "Rename"),
        Purpose::Rename { .. } => ("Rename Layer", "Rename"),
        Purpose::SaveAs if prompt.overwrite.is_some() => ("Save Project As", "Overwrite"),
        Purpose::SaveAs => ("Save Project As", "Save"),
    };
    let NamePrompt { open, name, overwrite, .. } = prompt;
    let warning = overwrite.as_ref().map(|folder| format!("\"{folder}\" already exists. Overwrite it?"));
    let shown = Dialog::prompt(title)
        .opened(Bind::bound(&mut *open))
        .buttons([FooterButton::new(accept, DialogRole::Accept), FooterButton::new("Cancel", DialogRole::Cancel)])
        .show(ui, |ui, _| {
            let _ = TextField::new("Name", Bind::bound(&mut *name)).show(ui);
            if let Some(warning) = &warning {
                Text::new(warning.clone()).shade(Shade::Muted).show(ui);
            }
        });
    let accepted = (enter && *open) || shown.picked == Some(0) || (shown.picked.is_none() && matches!(shown.closed, Some(CloseReason::Enter)));
    if !accepted {
        if !*open || shown.closed.is_some() {
            if scene.prompt.as_ref().is_some_and(|p| p.purpose == Purpose::SaveAs) {
                // A replacement waiting on this save does not happen.
                scene.after_save = None;
            }
            scene.prompt = None;
        }
        return;
    }
    let text = name.trim().to_owned();
    match prompt.purpose.clone() {
        Purpose::Rename { id, .. } => {
            scene.prompt = None;
            let old = scene.group(&id).map(|group| group.name.clone()).or_else(|| scene.layer_at(&id).map(|at| scene.layers[at].name.clone()));
            if !text.is_empty() && old.as_deref() != Some(text.as_str()) {
                scene.rename(&id, &text);
            }
        }
        Purpose::SaveAs => {
            if text.is_empty() {
                return;
            }
            // The engine writes over an existing folder without asking: ask here, once. Document mode: over an
            // existing document other than this one's own file.
            let folder = folder_of(&text);
            let taken = if document {
                let target = crate::file::save_path_in(&doc_file, &text);
                let own = doc_file.get("path").and_then(serde_json::Value::as_str).map(std::path::PathBuf::from);
                target.exists() && own.as_deref() != Some(target.as_path())
            } else {
                folder != scene.name && scene.projects.contains(&folder)
            };
            if taken && prompt.overwrite.as_deref() != Some(folder.as_str()) {
                prompt.overwrite = Some(folder);
                prompt.open = true;
                return;
            }
            let replace = prompt.overwrite.is_some();
            scene.prompt = None;
            scene.save_as(&text, replace);
        }
    }
}
