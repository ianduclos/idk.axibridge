//! File > Versions… (document mode): the document's named versions first, then its dated list (saves and recovery
//! points, thinned as D4 says), newest first. Keep This Version… asks for a name; Restore is one ordinary undoable
//! edit; Delete removes a named version and asks first (a second click). A first form for Ian to judge, a dialog of
//! its own (the main window is not rearranged). The document's library does the work (`version_ops.rs`,
//! `versions.rs`); the dialog talks to the document host off the UI thread and shows what is pending with its time.

use crate::Scene;
use craft::ui::buttons::Button;
use craft::ui::contract::{Bind, Props as _, Show as _, ShowContainer as _};
use craft::ui::dialog::Dialog;
use craft::ui::display::{Shade, Text};
use craft::ui::layout_components::Row;
use craft::ui::runtime::focus::Initial;
use craft::ui::sections::{DialogRole, FooterButton};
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
    pub fn open_versions(&mut self, ctx: &egui::Context) {
        let Some(remote) = self.worker.remote() else {
            self.status = "Versions are kept by documents (document mode)".into();
            return;
        };
        let job = run(&remote, "reading", json!({"op": "noop"}), ctx);
        self.versions = Some(VersionsDialog { open: true, list: Value::Null, name: String::new(), confirm: None, job: Some(job), message: String::new() });
    }
}

pub fn show(ui: &mut Ui, scene: &mut Scene) {
    if std::mem::take(&mut scene.versions_wanted) {
        scene.open_versions(ui.ctx());
    }
    let Some(mut dialog) = scene.versions.take() else { return };
    let ctx = ui.ctx().clone();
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
    let remote = scene.worker.remote();
    let mut open = dialog.open;
    let mut action: Option<(&'static str, Value)> = None;
    let busy = dialog.job.is_some();
    let _ = Dialog::new("Versions")
        .opened(Bind::bound(&mut open))
        .close_on_enter(false)
        .initial_focus(Initial::Keep)
        .buttons([FooterButton::new("Close", DialogRole::Cancel)])
        .show(ui, |ui, _| {
            Text::new("Named versions are kept until you delete them. The dated list keeps one entry an hour for a day and one a day for a month.")
                .shade(Shade::Muted)
                .show(ui);
            ui.add_space(6.0);
            let _ = Row::new().show(ui, |ui, _| {
                let _ = TextField::new("Name", Bind::bound(&mut dialog.name)).id_salt("version-name").show(ui);
                let can = !dialog.name.trim().is_empty() && !busy;
                if Button::new("Keep This Version").id_salt("version-keep").enabled(can).show(ui).clicked() {
                    action = Some(("keeping", json!({"op": "keep_version", "name": dialog.name.trim()})));
                }
            });
            ui.add_space(6.0);
            if let Some((what, started, _)) = &dialog.job {
                Text::new(format!("{} {:.1} s", match *what { "reading" => "Reading the versions…", "keeping" => "Keeping…", "restoring" => "Restoring…", _ => "Deleting…" }, started.elapsed().as_secs_f64()))
                    .show(ui);
                ctx.request_repaint_after(std::time::Duration::from_millis(100));
            }
            let rows = |key: &str| dialog.list.get(key).and_then(Value::as_array).cloned().unwrap_or_default();
            let (named, dated) = (rows("snapshots"), rows("dated"));
            Text::new(format!("Named ({})", named.len())).show(ui);
            if named.is_empty() {
                Text::new("None yet.").shade(Shade::Muted).show(ui);
            }
            for e in &named {
                let id = e["id"].as_str().unwrap_or("").to_owned();
                let _ = Row::new().show(ui, |ui, _| {
                    Text::new(format!("{}  ·  {}  ·  {} layers", e["name"].as_str().unwrap_or("?"), when(e), e["layers"].as_u64().unwrap_or(0))).show(ui);
                    let present = e["pieces_present"].as_bool().unwrap_or(false);
                    if Button::new("Restore").id_salt(("version-restore", id.as_str())).enabled(present && !busy).show(ui).clicked() {
                        action = Some(("restoring", json!({"op": "restore_version", "id": id})));
                    }
                    let asking = dialog.confirm.as_deref() == Some(id.as_str());
                    if Button::new(if asking { "Delete: click again" } else { "Delete" }).id_salt(("version-delete", id.as_str())).enabled(!busy).show(ui).clicked() {
                        if asking {
                            action = Some(("deleting", json!({"op": "delete_version", "id": id})));
                        } else {
                            dialog.confirm = Some(id.clone());
                        }
                    }
                });
            }
            ui.add_space(6.0);
            Text::new(format!("Dated ({})", dated.len())).show(ui);
            if dated.is_empty() {
                Text::new("Nothing saved yet.").shade(Shade::Muted).show(ui);
            }
            for e in &dated {
                let id = e["id"].as_str().unwrap_or("").to_owned();
                let _ = Row::new().show(ui, |ui, _| {
                    Text::new(format!("{}  ·  {}  ·  {} layers", when(e), e["kind"].as_str().unwrap_or("save"), e["layers"].as_u64().unwrap_or(0))).show(ui);
                    let present = e["pieces_present"].as_bool().unwrap_or(false);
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
        if what != "deleting" {
            dialog.confirm = None;
        } else {
            dialog.confirm = None;
        }
        if what == "keeping" {
            dialog.name.clear();
        }
        dialog.job = Some(run(remote, what, op, &ctx));
    }
    dialog.open = open;
    if open {
        scene.versions = Some(dialog);
    }
}
