//! Versions for agents and the Versions dialog: deleting a named snapshot (the library's other half,
//! `versions.rs`, keeps, lists and restores), and the three as JSON operations for `replay::apply`.
//!
//! Deleting is not an edit (no undo step, no revision), as keeping is not: the snapshot list changes, which is unkept
//! work until the next save (`Document::dirty` compares the snapshots too). The pieces only that snapshot held stay
//! in the package until that save's garbage collection. Only named snapshots can be deleted; the dated list thins
//! itself (D4).

use serde_json::Value;

use crate::ops::{Applied, Document};
use crate::versions::entry_id;

impl Document {
    /// "Delete" in File > Versions…: the named snapshot `id` leaves the list.
    pub fn delete_version(&mut self, id: &str) -> Result<Value, String> {
        let at = self
            .file
            .snapshots
            .iter()
            .position(|e| entry_id(e) == id || e.get("id").and_then(Value::as_str) == Some(id))
            .ok_or_else(|| {
                if self.file.saves.iter().any(|e| entry_id(e) == id) {
                    "only a named version can be deleted; the dated list thins itself".to_string()
                } else {
                    format!("no named version '{id}'")
                }
            })?;
        let entry = self.file.snapshots.remove(at);
        let state = entry.get("state").and_then(Value::as_str).unwrap_or("").to_string();
        let still = self.file.snapshots.iter().chain(self.file.saves.iter()).any(|e| e.get("state").and_then(Value::as_str) == Some(state.as_str()));
        if !still {
            self.file.held.0.remove(&state);
        }
        Ok(entry)
    }
}

/// `keep_version {name}`, `restore_version {id}`, `delete_version {id}`, `versions`.
pub fn apply(doc: &mut Document, name: &str, op: &Value) -> Option<Result<Applied, String>> {
    let id = || op.get("id").and_then(Value::as_str).map(String::from).ok_or_else(|| "`id`: a version id is required".to_string());
    Some(match name {
        "keep_version" => match op.get("name").and_then(Value::as_str) {
            Some(n) => doc.keep_version(n).map(|e| Applied { what: "kept version", select: None, answer: e }),
            None => Err("`name`: a name for the version is required".into()),
        },
        "restore_version" => id().and_then(|id| doc.restore_version(&id)),
        "delete_version" => id().and_then(|id| doc.delete_version(&id)).map(|e| Applied { what: "deleted version", select: None, answer: e }),
        "versions" => Ok(Applied { what: "versions", select: None, answer: doc.versions() }),
        _ => return None,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::model::State;
    use serde_json::json;

    #[test]
    fn keep_list_delete_and_the_dated_list_refuses() {
        let mut d = Document::new(State::from_python_json(&json!({"name": "v"})).unwrap());
        let kept = apply(&mut d, "keep_version", &json!({"name": "first"})).unwrap().unwrap();
        let id = kept.answer["id"].as_str().unwrap().to_string();
        let listed = apply(&mut d, "versions", &json!({})).unwrap().unwrap().answer;
        assert_eq!(listed["snapshots"][0]["name"], "first");
        assert!(apply(&mut d, "delete_version", &json!({"id": "nope"})).unwrap().is_err());
        apply(&mut d, "delete_version", &json!({"id": id})).unwrap().unwrap();
        assert_eq!(d.versions()["snapshots"].as_array().unwrap().len(), 0);
        assert!(d.file.held.0.is_empty());
        assert!(apply(&mut d, "keep_version", &json!({})).unwrap().is_err());
        assert!(apply(&mut d, "undo_everything", &json!({})).is_none());
    }
}
