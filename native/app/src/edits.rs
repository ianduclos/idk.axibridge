//! How the inspector's edits reach the engine: an edit waits while the pointer is down (a drag
//! previews an effect stack, or waits), and one change is stored when it lets go, so one drag is
//! one undo step. Discrete edits (a checkbox, a pick, a typed value) store at once.

use crate::inspector::{Edit, UploadTarget};
use crate::server::{Change, Preview};
use crate::Scene;
use craft::dialogs::{Answer, Dialogs, FileDialog, Wake};
use serde_json::{Map, json};

/// An edit the inspector made that the engine has not stored yet: it waits while the pointer is
/// down, so one drag is one stored change.
#[derive(Clone, Debug, PartialEq)]
pub enum Pending {
    /// The effect stack of the layer at this position, and what changed in it; previews while it waits.
    Effects(usize, &'static str),
    /// Fields of the layer at this position, as the patch that stores them.
    Layer(usize, Map<String, serde_json::Value>),
    /// The generator params of the layer at this position: regenerated when the pointer lets go.
    Source(usize, Map<String, serde_json::Value>),
}

impl Pending {
    pub fn at(&self) -> usize {
        match self {
            Pending::Effects(at, _) | Pending::Layer(at, _) | Pending::Source(at, _) => *at,
        }
    }
}

impl Scene {
    /// Takes what the inspector changed in the layer at `at`: an edit waits in `unsaved` until the
    /// pointer lets go; the Regenerate button and an upload request go at once.
    pub fn take(&mut self, at: usize, edit: Edit) {
        match edit {
            Edit::Effects { preview, what } => {
                self.hold(Pending::Effects(at, what));
                if preview && let Some(layer) = self.layers.get(at) {
                    self.worker.preview(Preview { layer: layer.id.clone(), effects: layer.effects.clone() });
                }
            }
            Edit::Layer(patch) => {
                let mut merged = match &self.unsaved {
                    Some(Pending::Layer(held, held_patch)) if *held == at => held_patch.clone(),
                    _ => Map::new(),
                };
                merged.extend(patch);
                self.hold(Pending::Layer(at, merged));
            }
            Edit::Source(params) => self.hold(Pending::Source(at, params)),
            Edit::Regenerate => {
                self.send_unsaved();
                if let Some(layer) = self.layers.get(at) {
                    self.worker.change(Change::Regenerate { layer: layer.id.clone(), params: None });
                }
            }
            Edit::Upload(target) => {
                let dialog = FileDialog::open().title("Upload an image").filter("Images", &["png", "jpg", "jpeg"]);
                self.dialogs.ask(dialog, target);
            }
        }
    }

    /// Keeps `pending` as the edit waiting for the pointer; one of another kind or layer is stored first.
    fn hold(&mut self, pending: Pending) {
        let same = match (&self.unsaved, &pending) {
            (Some(Pending::Effects(a, _)), Pending::Effects(b, _)) => a == b,
            (Some(Pending::Layer(a, _)), Pending::Layer(b, _)) | (Some(Pending::Source(a, _)), Pending::Source(b, _)) => a == b,
            (None, _) => true,
            _ => false,
        };
        if !same {
            self.send_unsaved();
        }
        self.unsaved = Some(pending);
    }

    /// Sends the waiting edit: one PATCH or one regenerate, so one undo step.
    pub fn send_unsaved(&mut self) {
        let Some(pending) = self.unsaved.take() else { return };
        let Some(layer) = self.layers.get(pending.at()) else { return };
        let id = layer.id.clone();
        let change = match pending {
            Pending::Effects(_, what) => Change::Patch { layer: id, patch: json!({ "effects": layer.effects }), what },
            Pending::Layer(_, patch) => {
                // A pen picked with several layers selected goes to all of them, one step (document mode).
                if self.pen_to_selection(&id, &patch) {
                    return;
                }
                let what = word_of_patch(&patch);
                Change::Patch { layer: id, patch: serde_json::Value::Object(patch), what }
            }
            Pending::Source(_, params) => Change::Regenerate { layer: id, params: Some(params) },
        };
        self.worker.change(change);
    }

    /// Stores the inspector's edit once the pointer has let go.
    pub fn store_when_released(&mut self, ctx: &egui::Context) {
        if self.unsaved.is_none() || ctx.input(|input| input.pointer.any_down()) {
            return;
        }
        self.send_unsaved();
    }
}

/// What a layer patch changed, in a word for the status bar.
fn word_of_patch(patch: &Map<String, serde_json::Value>) -> &'static str {
    let only = |key: &str| patch.len() == 1 && patch.contains_key(key);
    if only("name") {
        "renamed"
    } else if only("visible") {
        "visibility"
    } else if only("transform") {
        "placement"
    } else if only("pen_id") {
        "pen"
    } else if patch.keys().all(|key| ["draw", "occluder", "receives_occlusion", "region", "region_boundary", "occlusion_margin_mm", "occlude_groups", "receives_groups"].contains(&key.as_str())) {
        "occlusion"
    } else {
        "stored"
    }
}

/// A seed for the Random buttons and new effects' seeds: the clock, so runs differ.
pub fn seed_now() -> u64 {
    std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0x5eed, |time| time.as_nanos() as u64)
}

/// The file dialogs. `AXIBRIDGE_OPEN_FILE_ANSWER` answers every one with that path instead of a
/// native panel, for a scripted check (a native panel cannot be driven by synthetic input).
pub fn dialogs(ctx: &egui::Context) -> Dialogs<UploadTarget> {
    let wake = ctx.clone();
    let mut dialogs = Dialogs::new(Wake::new(move || wake.request_repaint()));
    if let Some(path) = std::env::var_os("AXIBRIDGE_OPEN_FILE_ANSWER") {
        let path = std::path::PathBuf::from(path);
        dialogs.set_override(Some(Box::new(move |_| Answer::Paths(vec![path.clone()]))));
    }
    dialogs
}

