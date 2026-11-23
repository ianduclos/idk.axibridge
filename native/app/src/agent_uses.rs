//! Usage counted for agents' changes (the control channel's `doc.apply` and `doc.request`, so the MCP's `native`
//! target too), as the engine's API counts them for its clients (`api.py` `record_module_use`): a generator layer made
//! or regenerated, a shape op (as `shape`, the layer's generator after it), an effect whose (module, settings) pair is
//! new to the stack, all judged by `library::uses_of`, and recorded only once the document took the change. A
//! coalesced regenerate run counts once, at its first step (`api.py`'s `continuing`): a regenerate with the same
//! (layer, coalesce) as the agent's last change adds nothing.

use axibridge_document::host::Remote;
use serde_json::Value;
use std::sync::Mutex;

/// The (layer, coalesce key) of the agent's last change when it was a coalesced regenerate.
static LAST: Mutex<Option<(String, String)>> = Mutex::new(None);

/// The uses `op` would make, judged on the document before it.
fn uses_before(op: &Value, doc: &Remote) -> Vec<(axibridge_document::library::Kind, String)> {
    let state = doc.published().state.clone();
    let mut uses = crate::library::uses_of(op, Some(&state));
    let key = (op["op"].as_str() == Some("regenerate"))
        .then(|| match &op["coalesce"] {
            Value::String(k) if !k.is_empty() => Some(k.clone()),
            Value::Bool(true) => Some("true".to_owned()),
            _ => None,
        })
        .flatten()
        .map(|k| (op["id"].as_str().unwrap_or("").to_owned(), k));
    let mut last = LAST.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
    if key.is_some() && *last == key {
        uses.clear();
    }
    *last = key;
    uses
}

/// `doc.apply(op)` for an agent, with its uses recorded when the document took it.
pub fn apply(doc: &Remote, op: Value) -> Result<Value, String> {
    let uses = uses_before(&op, doc);
    let done = doc.apply(op)?;
    let config = crate::local::config_dir();
    for (kind, module) in uses {
        crate::library::record_use(&config, kind, &module);
    }
    Ok(done)
}
