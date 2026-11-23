//! Versions (document mode), a tab beside Layers (Z2; File > Versions… brings it to the front): the document's named
//! versions first, then its dated list (saves and recovery points, thinned as D4 says), newest first. Keep This
//! Version takes a name; Restore is one ordinary undoable edit, and since the tab is no dialog Edit > Undo works while
//! it is open; Delete removes a named version and asks first (a second click). The document's library does the work
//! (`version_ops.rs`, `versions.rs`); the tab talks to the document host off the UI thread and shows what is pending.

use crate::Scene;
use craft::ui::buttons::Button;
use craft::ui::contract::{Bind, Props as _, Show as _, ShowContainer as _};
use craft::ui::display::{Shade, Text};
use craft::ui::layout_components::Row;
use craft::ui::text::TextField;
use egui::Ui;
use serde_json::{Value, json};
use std::sync::mpsc::{Receiver, channel};
use std::time::Instant;

pub struct VersionsDialog {
    open: bool,
    list: Value,
    name: String,
    confirm: Option<String>,
    job: Option<(&'static str, Instant, Receiver<Result<Value, String>>)>,
    pub message: String,
}

impl VersionsDialog {
    pub fn report(&self) -> Value {
        json!({"open": self.open, "versions": self.list, "pending": self.job.as_ref().map(|(w, t, _)| json!({"what": w, "seconds": t.elapsed().as_secs_f64()})),
               "message": self.message, "confirm": self.confirm})
    }
}

fn run(remote: &axibridge_document::host::Remote, what: &'static str, op: Value, ctx: &egui::Context) -> (&'static str, Instant, Receiver<Result<Value, String>>) {
    let (send, receive) = channel();
    let (remote, ctx) = (remote.clone(), ctx.clone());
    std::thread::spawn(move || {
        let mut r = remote.apply(op).map(|done| done.get("answer").cloned().unwrap_or(Value::Null));
        // Every action ends with the lists as they now are.
        if r.is_ok() {
            if let Ok(list) = remote.apply(json!({"op": "versions"})) {
                r = r.map(|answer| json!({"answer": answer, "list": list.get("answer").cloned().unwrap_or(Value::Null)}));
            }
        }
        let _ = send.send(r);
        ctx.request_repaint();
    });
    (what, Instant::now(), receive)
}

fn when(e: &Value) -> String {
    e.get("at").and_then(Value::as_str).map(|s| s.replace('T', " ").trim_end_matches('Z').to_owned()).unwrap_or_default()
}

impl Scene {
    /// Reads the versions again into the tab (the list is read when the tab comes to the front).
    pub fn open_versions(&mut self, ctx: &egui::Context) {
        let Some(remote) = self.worker.remote() else {
            self.status = "Versions are kept by documents (document mode)".into();
            return;
        };
        let job = run(&remote, "reading", json!({"op": "noop"}), ctx);
        match self.versions.as_mut() {
            Some(tab) => {
                tab.job = Some(job);
                tab.open = true;
            }
            None => self.versions = Some(VersionsDialog { open: true, list: Value::Null, name: String::new(), confirm: None, job: Some(job), message: String::new() }),
        }
    }
}

/// Every frame: File > Versions… brings the tab to the front; the tab coming to the front reads the list again, and
/// the answer of what it asked for is taken.
pub fn show(ui: &mut Ui, scene: &mut Scene) {
    if std::mem::take(&mut scene.versions_wanted) {
        scene.tab_wanted = Some(crate::Panel::Versions);
    }
    let was = scene.versions.as_ref().is_some_and(|v| v.open);
    if scene.versions_front && !was {
        scene.open_versions(ui.ctx());
    } else if !scene.versions_front
        && let Some(tab) = scene.versions.as_mut()
    {
        tab.open = false;
    }
    let Some(dialog) = scene.versions.as_mut() else { return };
    if let Some((what, _, rx)) = &dialog.job
        && let Ok(result) = rx.try_recv()
    {
        let what = *what;
        dialog.job = None;
        match result {
            Ok(v) => {
                dialog.list = v.get("list").cloned().unwrap_or(Value::Null);
                dialog.message = match what {
                    "keeping" => format!("Kept \"{}\"", v["answer"]["name"].as_str().unwrap_or("")),
                    "restoring" if v["answer"]["unchanged"] == json!(true) => "That version is what the document already is".into(),
                    "restoring" => "Restored: Edit > Undo takes it back".into(),
                    "deleting" => "Deleted; its pieces go at the next save".into(),
                    _ => String::new(),
                };
                if what != "reading" {
                    scene.status = dialog.message.clone();
                }
            }
            Err(e) => {
                dialog.message = e.clone();
                scene.status = e;
            }
        }
    }
}

/// A version's line: what it is, when, and how many layers, with its buttons at the end.
fn entry_row(ui: &mut Ui, title: &str, detail: String, add: impl FnOnce(&mut Ui)) {
    // The title with the buttons at the line's end, the date and layers under it: the buttons never share a line
    // with the longer date.
    ui.horizontal(|ui| {
        Text::new(title.to_owned()).show(ui);
        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), add);
    });
    Text::new(detail).shade(Shade::Faint).show(ui);
    ui.add_space(6.0);
}

/// The Versions tab beside Layers (Z2): keep a named version, the named ones, then the dated list the app thins by
/// itself. Restore is one ordinary undoable edit, and Edit > Undo works while the tab is open.
pub fn panel(ui: &mut Ui, scene: &mut Scene) {
    let ctx = ui.ctx().clone();
    let remote = scene.worker.remote();
    let Some(dialog) = scene.versions.as_mut() else {
        Text::new(if remote.is_some() { "Reading the versions…" } else { "Versions are kept by documents (document mode)." }).shade(Shade::Muted).show(ui);
        return;
    };
    let mut action: Option<(&'static str, Value)> = None;
    let busy = dialog.job.is_some();
    egui::ScrollArea::vertical().id_salt("versions-tab").show(ui, |ui| {
        ui.add_space(4.0);
        let _ = Row::new().show(ui, |ui, _| {
            let _ = TextField::new("Name", Bind::bound(&mut dialog.name)).id_salt("version-name").show(ui);
            let can = !dialog.name.trim().is_empty() && !busy;
            if Button::new("Keep This Version").id_salt("version-keep").variant(craft::theme::Variant::PRIMARY).enabled(can).show(ui).clicked() {
                action = Some(("keeping", json!({"op": "keep_version", "name": dialog.name.trim()})));
            }
        });
        if let Some((what, started, _)) = &dialog.job {
            Text::new(format!("{} {:.1} s", match *what { "reading" => "Reading the versions…", "keeping" => "Keeping…", "restoring" => "Restoring…", _ => "Deleting…" }, started.elapsed().as_secs_f64()))
                .shade(Shade::Muted)
                .show(ui);
            ctx.request_repaint_after(std::time::Duration::from_millis(100));
        }
        let rows = |key: &str| dialog.list.get(key).and_then(Value::as_array).cloned().unwrap_or_default();
        let (named, dated) = (rows("snapshots"), rows("dated"));
        ui.add_space(8.0);
        ui.label(egui::RichText::new(format!("Named ({})", named.len())).strong());
        if named.is_empty() {
            Text::new("None yet. Kept versions stay until you delete them.").shade(Shade::Faint).show(ui);
        }
        for e in &named {
            let id = e["id"].as_str().unwrap_or("").to_owned();
            let present = e["pieces_present"].as_bool().unwrap_or(false);
            let asking = dialog.confirm.as_deref() == Some(id.as_str());
            entry_row(ui, e["name"].as_str().unwrap_or("?"), format!("{} · {} layers", when(e), e["layers"].as_u64().unwrap_or(0)), |ui| {
                if Button::new(if asking { "Delete: click again" } else { "Delete" }).id_salt(("version-delete", id.as_str())).enabled(!busy).show(ui).clicked() {
                    if asking {
                        action = Some(("deleting", json!({"op": "delete_version", "id": id})));
                    } else {
                        dialog.confirm = Some(id.clone());
                    }
                }
                if Button::new("Restore").id_salt(("version-restore", id.as_str())).enabled(present && !busy).show(ui).clicked() {
                    action = Some(("restoring", json!({"op": "restore_version", "id": id})));
                }
            });
        }
        ui.add_space(8.0);
        ui.label(egui::RichText::new(format!("Dated ({})", dated.len())).strong());
        if dated.is_empty() {
            Text::new("Nothing saved yet. Saves are kept one an hour for a day, one a day for a month.").shade(Shade::Faint).show(ui);
        }
        for e in &dated {
            let id = e["id"].as_str().unwrap_or("").to_owned();
            let present = e["pieces_present"].as_bool().unwrap_or(false);
            let kind = e["kind"].as_str().unwrap_or("save");
            entry_row(ui, &when(e), format!("{kind} · {} layers", e["layers"].as_u64().unwrap_or(0)), |ui| {
                if Button::new("Restore").id_salt(("version-restore", id.as_str())).enabled(present && !busy).show(ui).clicked() {
                    action = Some(("restoring", json!({"op": "restore_version", "id": id})));
                }
            });
        }
        if !dialog.message.is_empty() {
            ui.add_space(6.0);
            Text::new(dialog.message.clone()).shade(Shade::Muted).show(ui);
        }
    });
    if let (Some((what, op)), Some(remote)) = (action, remote.as_ref()) {
        dialog.confirm = None;
        if what == "keeping" {
            dialog.name.clear();
        }
        dialog.job = Some(run(remote, what, op, &ctx));
    }
}
