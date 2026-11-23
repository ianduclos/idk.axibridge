//! The Layers panel's Show only this layer (Alt-click on an eye, Photoshop's rule): every other layer's eye goes off
//! and this one's on, in one undo step (the document's `set_visibility`, `POST /api/layers/visibility`); Alt-click it
//! again while it is still the only one shown and the eyes come back as they were before. Escape during an Alt eye
//! sweep takes the show-only back (one Undo). Animation keyframes are left alone: their visibility is their master's.
//! Document mode only: the engine has no one-step way (N patches would be N undo steps).

use crate::Scene;
use crate::server::{Change, Pick};
use serde_json::{Map, Value, json};
use std::sync::Mutex;

/// The layer last shown alone and every eye as it was before, for the way back.
static BEFORE: Mutex<Option<(String, Vec<(String, bool)>)>> = Mutex::new(None);

impl Scene {
    pub fn show_only(&mut self, id: &str) {
        if !self.is_document() {
            self.status = "Show only this layer needs document mode (one undo step)".into();
            return;
        }
        let eyes: Vec<(String, bool)> =
            self.layers.iter().filter(|l| l.animation_owner_id.is_none()).map(|l| (l.id.clone(), l.visible && l.inherited_visible)).collect();
        if !eyes.iter().any(|(l, _)| l == id) {
            return;
        }
        let alone = eyes.iter().all(|(l, on)| *on == (l == id));
        let mut before = BEFORE.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
        let wanted: Vec<(String, bool)> = match before.take() {
            // Alt-click again on the layer shown alone: the eyes as they were (layers made since keep theirs).
            Some((was, saved)) if alone && was == id => {
                self.status = "eyes restored".into();
                saved.into_iter().filter(|(l, _)| eyes.iter().any(|(e, _)| e == l)).collect()
            }
            _ => {
                *before = Some((id.to_owned(), eyes.clone()));
                self.status = "showing only this layer (Alt-click its eye again to bring the others back)".into();
                eyes.iter().map(|(l, _)| (l.clone(), l == id)).collect()
            }
        };
        drop(before);
        // Only what changes is sent; a layer already so is left alone.
        let visible: Map<String, Value> = wanted
            .into_iter()
            .filter(|(l, on)| eyes.iter().any(|(e, was)| e == l && was != on) || self.layers.iter().any(|x| x.id == *l && !x.inherited_visible))
            .map(|(l, on)| (l, json!(on)))
            .collect();
        if visible.is_empty() {
            return;
        }
        self.call("POST", "/api/layers/visibility", json!({ "visible": visible }), "visibility", Pick::Keep);
    }

    /// Escape during an Alt eye sweep: the show-only of that sweep is taken back.
    pub fn undo_show_only(&mut self, id: &str) {
        let mut before = BEFORE.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
        if before.as_ref().is_some_and(|(was, _)| was == id) {
            *before = None;
            drop(before);
            self.worker.change(Change::Undo);
            self.status = "show only taken back".into();
        }
    }
}
