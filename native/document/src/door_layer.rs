//! Layers whose generator only Python has, made through the door (DOCUMENT.md F3): the worker
//! generates (with `keep`: the seed roll, `complete_params` and the opening placement exactly as
//! `Session.add_generated_layer` and `regenerate_layer` do them) and the result is frozen into
//! the document as the layer's geometry block (`made_with.engine = "python"`), one undo step,
//! like a Rust generation. Without the worker such a layer keeps its geometry; editing its
//! source is refused with the reason, and nothing else about the document changes.
//!
//! A child module of `ops`, so it reaches the document's private parts without widening them.

use super::*;
use crate::door::{self, GenOptions};

/// `made_with` for a block the Python door made (C2).
pub fn made_with_python(module: &str, rev: i64) -> Value {
    let build = door::hello().and_then(|h| h.get("build").cloned()).unwrap_or(Value::Null);
    json!({"engine": "python", "module": module, "rev": rev, "build": build})
}

/// A door request's refusal as the status bar says it: Python's own reason, or that the layer
/// waits for Python when the worker is not there.
fn refused(label: &str, error: String) -> String {
    if door::up() {
        format!("{label}: {error}")
    } else {
        format!("{label} waits for Python: {error}")
    }
}

/// `Session._fit_frame_placement(frame, view)`: one affine for a declared physical frame.
fn fit_frame_placement(frame: (f64, f64), view: &str) -> Affine {
    let (width, height) = frame;
    let (bw, bh) = BED;
    let pymin = |vals: [f64; 3]| vals.into_iter().reduce(|m, v| if v < m { v } else { m }).unwrap();
    if view == "portrait" {
        let scale = pymin([1.0, bw / height, bh / width]);
        return Affine { a: 0.0, b: -scale, c: scale, d: 0.0, e: (bw - scale * height) / 2.0, f: (bh + scale * width) / 2.0 };
    }
    let scale = pymin([1.0, bw / width, bh / height]);
    Affine { a: scale, b: 0.0, c: 0.0, d: scale, e: (bw - scale * width) / 2.0, f: (bh - scale * height) / 2.0 }
}

impl Document {
    /// `set_view` on a layer whose source declares a placement frame: the frame is Python's
    /// (`placement_frame(params)`, asked of the door), the change of placement
    /// `fit(after) * fit(before)^-1`, so toggling back restores the scale exactly.
    pub(super) fn frame_view_delta(&self, l: &Obj, old: &str, view: &str) -> Result<Affine, String> {
        let gen = crate::model::generator(l).unwrap_or("");
        let label = SourceInfo::get(gen).map(|i| i.label().to_string()).unwrap_or_else(|| gen.to_string());
        let params = Value::Object(source(l).get("params").and_then(Value::as_object).cloned().unwrap_or_default());
        let frame = door::placement_frame(gen, &params).map_err(|e| refused(&label, e))?;
        match frame {
            Some(frame) => Ok(mul(&fit_frame_placement(frame, view), &invert(&fit_frame_placement(frame, old))?)),
            None => {
                let step = Affine { a: 0.0, b: -1.0, c: 1.0, d: 0.0, e: 0.0, f: BED.1 };
                if old == "portrait" { invert(&step) } else { Ok(step) }
            }
        }
    }

    /// The assets as the worker reads them: name -> file. Held bytes (an upload, a package's
    /// piece) are written once into a temporary folder named by their hash.
    fn door_assets(&self) -> Result<Map<String, Value>, String> {
        let mut out = Map::new();
        for (name, asset) in &self.assets {
            let path = match &asset.src {
                AssetSrc::File(p) => p.clone(),
                AssetSrc::Bytes(b) => {
                    let dir = std::env::temp_dir().join(format!("axibridge-door-assets-{}", std::process::id()));
                    let path = dir.join(crate::pieces::hex(&asset.hash()?));
                    if !path.is_file() {
                        std::fs::create_dir_all(&dir).map_err(|e| format!("{}: {e}", dir.display()))?;
                        let tmp = path.with_extension("tmp");
                        std::fs::write(&tmp, b.as_slice()).and_then(|_| std::fs::rename(&tmp, &path)).map_err(|e| format!("{}: {e}", path.display()))?;
                    }
                    path
                }
            };
            out.insert(name.clone(), json!(path));
        }
        Ok(out)
    }

    /// `add_generated_layer(module, params)` for a module only Python has.
    pub(super) fn add_door_layer(&mut self, module: &str, params: &Obj) -> Result<Applied, String> {
        let info = SourceInfo::get(module).ok_or_else(|| format!("unknown source module: '{module}'"))?;
        if module == "mosca" {
            return Err("mosca keeps its recording beside the layer; add it in engine mode".into());
        }
        let mut params = params.clone();
        if let Some(top) = info.seed_top() {
            if !params.contains_key("seed") {
                let s = (self.seeds)(0, top);
                params.insert("seed".into(), json!(s));
            }
        }
        let options = GenOptions { keep: true, view: self.state.view().to_string(), assets: Some(self.door_assets()?), ..Default::default() };
        let g = door::generate(module, &Value::Object(params), &options).map_err(|e| refused(info.label(), e))?;
        let placement = Affine::from_json(g.transform.as_ref().ok_or("the Python door gave no placement")?)?;
        let paths = Self::flatten(g.doc);
        let id = self.new_id();
        let layer = complete_layer(
            &json!({
                "id": id,
                "name": info.label(),
                "source": {"type": "generator", "generator": module, "params": g.params},
                "transform": placement.to_json(),
                "frame_follow": g.frame_follow.unwrap_or(false),
            }),
            None,
        )?;
        let mut p = self.state.clone();
        p.layers.push(Arc::new(layer.clone()));
        p.geometry.insert(id.clone(), Block::made(paths, Some(made_with_python(module, g.rev))));
        self.commit(p, None);
        Ok(Applied { what: "layer added", select: Some(vec![id]), answer: Value::Object(layer) })
    }

    /// `regenerate_layer(id, params, coalesce)` for a generator only Python has: the worker
    /// completes the new params and generates (with the layer's `frame_offset` folded in)
    /// before anything changes.
    pub(super) fn regenerate_door(&mut self, id: &str, params: Option<Obj>, coalesce: Coalesce) -> Result<Applied, String> {
        let idx = self.state.layer_index(id).ok_or_else(|| format!("unknown layer: '{id}'"))?;
        let layer = self.state.layers[idx].clone();
        let gen = crate::model::generator(&layer).map(String::from).ok_or("layer was not generated; nothing to regenerate")?;
        let keep = params.is_some();
        let given = match params {
            Some(p) => Value::Object(p),
            None => Value::Object(source(&layer).get("params").and_then(Value::as_object).cloned().unwrap_or_default()),
        };
        let shift = layer.get("frame_offset").and_then(Value::as_f64).unwrap_or(0.0);
        let options = GenOptions { keep, no_roll: true, no_placement: true, view: self.state.view().to_string(), frame_offset: shift, assets: Some(self.door_assets()?) };
        let label = SourceInfo::get(&gen).map(|i| i.label().to_string()).unwrap_or_else(|| gen.clone());
        let g = door::generate(&gen, &given, &options).map_err(|e| refused(&label, e))?;
        let mut p = self.state.clone();
        {
            let l = p.layer_mut(idx);
            let src = l.get_mut("source").and_then(Value::as_object_mut).ok_or("source")?;
            if keep {
                src.insert("params".into(), g.params.clone());
            }
            src.insert("type".into(), json!("generator"));
            src.insert("file".into(), Value::Null);
        }
        p.geometry.insert(id.to_string(), Block::made(Self::flatten(g.doc), Some(made_with_python(&gen, g.rev))));
        let answer = Value::Object((*p.layers[idx]).clone());
        self.commit(p, coalesce.key(id));
        Ok(Applied { what: "regenerated", select: None, answer })
    }
}

/// `_completed_effects(steps, before)`: a step whose module completes its params
/// (`complete_params`: the Hand effect pins its hand) is completed by Python through the door,
/// with the params of every step of that effect the layer kept before; every other step is kept
/// as it is (the default `complete_params` is the identity). Without Python such a step is
/// refused, saying it waits for Python.
pub(super) fn completed_effects(steps: &Value, before: &Value) -> Result<Value, String> {
    let Some(list) = steps.as_array() else { return Ok(steps.clone()) };
    let mut out = Vec::with_capacity(list.len());
    for s in list {
        let effect = s.get("effect").and_then(Value::as_str);
        let params = s.get("params").cloned().unwrap_or_else(|| json!({}));
        match effect {
            Some(e) if effect_completes(e) && params.is_object() => {
                let previous: Vec<Value> = before
                    .as_array()
                    .into_iter()
                    .flatten()
                    .filter(|b| b.get("effect").and_then(Value::as_str) == Some(e))
                    .map(|b| b.get("params").cloned().unwrap_or_else(|| json!({})))
                    .collect();
                let done = door::complete_effect(e, &params, &Value::Array(previous)).map_err(|err| refused(e, err))?;
                let mut step = s.clone();
                step["params"] = done;
                out.push(step);
            }
            _ => out.push(s.clone()),
        }
    }
    Ok(Value::Array(out))
}

