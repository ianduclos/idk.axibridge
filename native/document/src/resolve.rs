//! The document's resolve: the state handed to the engine exactly as `Session.resolved()`
//! hands it to `compose.resolve_project` (DOCUMENT.md B2), through the project JSON form and
//! the engine's caching `Resolver`. Tweens and clip-follow layers are materialised by the
//! engine's project path (`LoadedProject::resolve_with`).

use std::collections::HashMap;
use std::sync::Arc;

use axibridge_engine::compose::{self, Resolve, Resolver};
use axibridge_engine::project::LoadedProject;
use axibridge_engine::Path;
use serde_json::Value;

use crate::model::State;

#[path = "door_clip.rs"]
mod door_clip;

/// One resolved drawing: per layer, in Python's dict order, its final geometry.
#[derive(Clone)]
pub struct Drawing {
    pub layers: Vec<(String, Arc<Vec<Path>>)>,
}

/// The layers the last resolve left out because a step of theirs waits for Python (no worker,
/// no memo hit): the caller keeps their last drawing.
pub fn waiting() -> Vec<String> {
    crate::door_memo::waiting()
}

/// `Session.resolved(master_t)` on `state`. `unreadable` names layers whose imported geometry
/// could not be read (they block the resolve when needed, as in the engine's loader).
pub fn resolve(
    state: &State,
    pens: &[Value],
    unreadable: &[(String, String)],
    resolver: &mut Resolver,
    master_t: Option<f64>,
) -> Result<Result<Drawing, Vec<String>>, String> {
    let mut json = state.to_python_json();
    let mut geometry: HashMap<String, Vec<Path>> = state.geometry.iter().map(|(k, g)| (k.clone(), g.paths.clone())).collect();
    // Clip-follow layers of generators only Python has: through the door at this position (door_clip.rs).
    if let Some(t) = master_t {
        door_clip::overrides(&mut json, &mut geometry, t);
    }
    let project = compose::Project::from_json(&json)?;
    let loaded = LoadedProject {
        json,
        project,
        geometry,
        unreadable: unreadable.iter().filter(|(id, _)| state.layer_index(id).is_some()).cloned().collect(),
        diameters: state.diameters(pens),
        assets_dir: None,
    };
    // Effects the Rust engine lacks run through the Python door and its memo (DOCUMENT.md F3).
    if resolver.opts.foreign.is_none() {
        resolver.opts.foreign = Some(crate::door_memo::foreign());
    }
    crate::door_memo::begin();
    let result = loaded.resolve_with(resolver, master_t);
    crate::door_memo::end(resolver.opts.exactness == axibridge_engine::context::Exactness::Exact && matches!(result, Ok(Resolve::Done(_))));
    match result? {
        Resolve::Done(layers) => Ok(Ok(Drawing { layers: layers.into_iter().map(|(id, p)| (id, Arc::new(p))).collect() })),
        Resolve::Unsupported(what) => Ok(Err(what)),
    }
}
