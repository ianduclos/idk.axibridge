//! `add_generated_layer("mosca", params)`: a Mosca recording kept as a layer (`Session.add_generated_layer`,
//! `axibridge/session.py`), one undo step, with its recording stored beside it as an asset of the document, outside
//! history, as Python stores it (`asset_store.put` under the same lock, after the checkpoint). A kept Mosca layer so
//! regenerates and reopens without the mosca-draw checkout and without the bench that prepared it.
//!
//! Where the recording's bytes come from, first found: `given` (name -> file: the bench's copy of the prepared
//! recording, `door::mosca_bytes`), the document's own assets (a second keep of the same recording), else the worker's
//! cache of prepared recordings (`mosca {op: "bytes"}`). Without any, the keep is refused: Python refuses the same
//! ("no Mosca recording asset named ...").

use super::door_layer::refused;
use super::*;
use crate::door;

/// A Mosca recording asset's name: the SHA-256 of its compact NPZ (`mosca._ASSET_RE`).
fn recording_name(name: &str) -> bool {
    name.len() == 68 && name.ends_with(".npz") && name[..64].bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}

impl Document {
    /// `add_generated_layer("mosca", params)`; `given` names files holding assets the document does not have yet.
    pub fn add_mosca_layer(&mut self, params: &Obj, given: Option<&Map<String, Value>>) -> Result<Applied, String> {
        const MODULE: &str = "mosca";
        let label = SourceInfo::get(MODULE).map(|i| i.label().to_string()).unwrap_or_else(|| "Mosca".into());
        let name = params.get("recording").and_then(Value::as_str).unwrap_or("").to_owned();
        if !recording_name(&name) {
            return Err("invalid Mosca recording asset name".into());
        }
        // The worker reads the recording from these files (the document's assets, and the given ones over them).
        let mut assets = self.door_assets()?;
        let mut bytes: Option<Vec<u8>> = None;
        if !self.assets.contains_key(&name) {
            if let Some(path) = given.and_then(|g| g.get(&name)).and_then(Value::as_str) {
                let data = std::fs::read(path).map_err(|e| format!("{path}: {e}"))?;
                assets.insert(name.clone(), json!(path));
                bytes = Some(data);
            } else {
                bytes = Some(door::mosca_bytes(&name, Some(&assets)).map_err(|e| refused(&label, e))?);
            }
        }
        // The layer, made and placed by Python before anything changes (a refused recording changes nothing).
        let options = door::GenOptions { keep: true, view: self.state.view().to_string(), assets: Some(assets), ..Default::default() };
        let g = door::generate(MODULE, &Value::Object(params.clone()), &options).map_err(|e| refused(&label, e))?;
        let placement = Affine::from_json(g.transform.as_ref().ok_or("the Python door gave no placement")?)?;
        let paths = Self::flatten(g.doc);
        let id = self.new_id();
        let layer = complete_layer(
            &json!({
                "id": id,
                "name": label,
                "source": {"type": "generator", "generator": MODULE, "params": g.params},
                "transform": placement.to_json(),
                "frame_follow": g.frame_follow.unwrap_or(false),
            }),
            None,
        )?;
        let mut p = self.state.clone();
        p.layers.push(Arc::new(layer.clone()));
        p.geometry.insert(id.clone(), Block::made(paths, Some(super::door_layer::made_with_python(MODULE, g.rev))));
        self.commit(p, None);
        if let Some(data) = bytes {
            // Outside history, as Python's asset store: an undo of the keep leaves the recording. In the process's asset
            // store too, as every asset is, so a bench reopened on this layer reads it from there.
            self.put_asset(&name, data);
        }
        Ok(Applied { what: "layer added", select: Some(vec![id]), answer: Value::Object(layer) })
    }
}

#[cfg(test)]
mod tests {
    use super::recording_name;

    #[test]
    fn recording_names_are_content_hashes() {
        assert!(recording_name(&format!("{}.npz", "a".repeat(64))));
        assert!(!recording_name("walk.npz"));
        assert!(!recording_name(&format!("{}.npz", "A".repeat(64))));
        assert!(!recording_name(&format!("{}.png", "a".repeat(64))));
    }
}
