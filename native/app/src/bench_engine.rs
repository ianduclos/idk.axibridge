//! The bench's one engine call: a generator's drawing for a preview, from the Rust engine when the
//! module is ported (`axibridge_engine::registry`), else through the Python door (`door::generate`
//! without `keep`). Every bench but Territory (which runs its own Rust meander engine) draws through
//! [`generate`], so a generator moves from Python to Rust here, and only here, when its port lands:
//! `catalog::source_ported` answers true and the door is no longer asked.
//!
//! The drawing comes back in the bed's millimetres, placed as a kept layer opens in landscape:
//! a source with a placement frame (Gesture Studies, Synthesis, Hand Drift...) is fitted onto the
//! bed, an image generator is centred, every other source keeps its own coordinates
//! (`Session._placement_transform`, `ops.rs` `placement_transform`).

use axibridge_document::catalog::{SourceInfo, source_ported};
use egui::Color32;
use serde_json::Value;
use std::sync::Arc;

pub type P2 = [f64; 2];

/// The bed, landscape.
pub const BED: (f64, f64) = (300.0, 218.0);
/// The ink a stroke takes when the source names none.
pub const INK: Color32 = Color32::from_rgb(0x10, 0x0F, 0x0F);

/// A preview: strokes on the bed, each stroke's ink where the source says, and what else the source reports.
#[derive(Clone)]
pub struct Drawing {
    pub strokes: Arc<Vec<Vec<P2>>>,
    pub inks: Option<Arc<Vec<Color32>>>,
    /// The source's preview report beside its drawing (Gesture Studies' devices, Synthesis' layers and relations).
    pub extra: Option<Value>,
    /// The process step's report for a time-axis generator (`turn`, `telemetry`, `trace`, its metadata): the engine's
    /// (`registry::process_report`) when Rust draws it, else the door's `extra.process`.
    pub process: Option<Value>,
    /// How many layers the source's document has (a voices study has one per voice).
    pub layers: usize,
    /// The engine that drew it: "rust" or "python".
    pub engine: &'static str,
    /// Each document layer's name and ink when the source draws several (a voices study's voices).
    pub voices: Vec<(String, Color32)>,
}

/// The document's layers as (name, ink), when it has several.
fn voices(doc: &axibridge_engine::PathDocument) -> Vec<(String, Color32)> {
    if doc.layers.len() < 2 {
        return Vec::new();
    }
    doc.layers.iter().map(|l| (l.name.clone(), Color32::from_hex(&l.color).unwrap_or(INK))).collect()
}

/// Files a bench's previews need that the worker may not hold (a Mosca recording it prepared, or one read from the
/// document): name -> file, passed with every door preview while held.
fn held() -> &'static std::sync::Mutex<serde_json::Map<String, Value>> {
    static HELD: std::sync::OnceLock<std::sync::Mutex<serde_json::Map<String, Value>>> = std::sync::OnceLock::new();
    HELD.get_or_init(Default::default)
}

/// Holds `bytes` as the asset `name` for the bench's door previews: written once to a temporary file named by the
/// asset, which is returned (Keep hands the same file to the document).
pub fn hold_asset(name: &str, bytes: &[u8]) -> Result<std::path::PathBuf, String> {
    let dir = std::env::temp_dir().join(format!("axibridge-bench-assets-{}", std::process::id()));
    std::fs::create_dir_all(&dir).map_err(|e| format!("{}: {e}", dir.display()))?;
    let path = dir.join(name.replace(['/', '\\'], "_"));
    if std::fs::read(&path).ok().as_deref() != Some(bytes) {
        let tmp = path.with_extension("tmp");
        std::fs::write(&tmp, bytes).and_then(|_| std::fs::rename(&tmp, &path)).map_err(|e| format!("{}: {e}", path.display()))?;
    }
    held().lock().unwrap_or_else(std::sync::PoisonError::into_inner).insert(name.to_owned(), Value::from(path.to_string_lossy().into_owned()));
    Ok(path)
}

/// The file a held asset is in.
pub fn held_asset(name: &str) -> Option<String> {
    held().lock().unwrap_or_else(std::sync::PoisonError::into_inner).get(name).and_then(Value::as_str).map(String::from)
}

/// Which engine draws `module` today.
pub fn engine_of(module: &str) -> &'static str {
    // Hand Drift: the Rust engine draws every setting the generator takes (`gesture_route`).
    if source_ported(module) || module == "hand_drift" { "rust" } else { "python" }
}

/// The preview of `module` at `params` (the full params: defaults with the bench's values over them).
pub fn generate(module: &str, params: &Value) -> Result<Drawing, String> {
    generate_until(module, params, &|| false)
}

/// Linedraw v3's drawing job as last polled: its fraction and stage (the bench's readout while it draws).
pub fn linedraw_progress() -> Option<(f64, String)> {
    LINEDRAW_PROGRESS.lock().unwrap_or_else(std::sync::PoisonError::into_inner).clone()
}

static LINEDRAW_PROGRESS: std::sync::Mutex<Option<(f64, String)>> = std::sync::Mutex::new(None);

/// A Linedraw v3 job through the door (`linedraw`, `/api/linedraw/jobs` in the web app): started, polled until it
/// ends, and cancelled cooperatively as soon as `stale` says a newer try wants the drawing instead (the job ends its
/// model process group itself; ending the whole worker, as a stale `generate` is ended, would orphan it). Returns the
/// job's result (accepted params, preview, warnings, diagnostics).
pub fn linedraw_job(operation: &str, params: &Value, stale: &dyn Fn() -> bool) -> Result<Value, String> {
    use axibridge_document::door;
    let assets = axibridge_document::ops::asset_ops::door_files(params).ok().filter(|a| !a.is_empty());
    let set = |p: Option<(f64, String)>| *LINEDRAW_PROGRESS.lock().unwrap_or_else(std::sync::PoisonError::into_inner) = p;
    let mut job = door::linedraw("start", &serde_json::json!({"params": params, "operation": operation, "revision": "native-bench"}), assets.as_ref())?;
    let id = job.get("id").and_then(Value::as_str).unwrap_or_default().to_owned();
    let outcome = loop {
        match job.get("state").and_then(Value::as_str).unwrap_or("") {
            "complete" => break job.get("result").cloned().ok_or_else(|| "the drawing job answered no result".to_owned()),
            "failed" => break Err(job.get("error").and_then(Value::as_str).unwrap_or("the drawing job failed").to_owned()),
            "cancelled" => break Err(door::INTERRUPTED.into()),
            _ => {}
        }
        if stale() {
            let _ = door::linedraw("cancel", &serde_json::json!({"id": id}), None);
            break Err(door::INTERRUPTED.into());
        }
        set(Some((job.get("progress").and_then(Value::as_f64).unwrap_or(0.0), job.get("message").and_then(Value::as_str).unwrap_or("").to_owned())));
        std::thread::sleep(std::time::Duration::from_millis(60));
        job = door::linedraw("get", &serde_json::json!({"id": id}), None)?;
    };
    set(None);
    outcome
}

/// Linedraw v3's preview as a bench drawing: its components (contours, form, cores) in order, in the document's ink,
/// placed as a kept layer opens; `extra.linedraw` carries the job's warnings, device and component counts.
fn linedraw_v3(params: &Value, stale: &dyn Fn() -> bool) -> Result<Drawing, String> {
    let result = linedraw_job("render", params, stale)?;
    let preview = result.get("preview").cloned().unwrap_or(Value::Null);
    let mut paths: Vec<axibridge_engine::Path> = Vec::new();
    let mut counts = Vec::new();
    for c in preview.get("components").and_then(Value::as_array).into_iter().flatten() {
        let lines = c.get("lines").and_then(Value::as_array).cloned().unwrap_or_default();
        counts.push(serde_json::json!({"id": c.get("id"), "count": lines.len()}));
        for line in lines {
            let points: Vec<(f64, f64)> = line.as_array().into_iter().flatten().filter_map(|p| Some((p.get(0)?.as_f64()?, p.get(1)?.as_f64()?))).collect();
            paths.push(axibridge_engine::Path::new(points, false));
        }
    }
    let refs: Vec<&axibridge_engine::Path> = paths.iter().collect();
    let place = placement("linedraw_v3", params, preview.get("width").and_then(Value::as_f64), preview.get("height").and_then(Value::as_f64));
    let extra = serde_json::json!({"linedraw": {"warnings": result.get("warnings"), "diagnostics": result.get("diagnostics"), "components": counts,
                                                "width": preview.get("width"), "height": preview.get("height")}});
    Ok(finish(&refs, None, place, Some(extra), None, counts.len(), "python"))
}

/// [`generate`], given a way to tell that a newer try has made this one stale (Linedraw v3's jobs stop then).
pub fn generate_until(module: &str, params: &Value, stale: &dyn Fn() -> bool) -> Result<Drawing, String> {
    if module == "linedraw_v3" {
        return linedraw_v3(params, stale);
    }
    // Synthesis: the Rust engine's preview with the bench's extra (its layer rows, played relations and device notes, in
    // the door's shape: native/engine/RESULTS-rssyn.md), else the door below (what the port does not cover, or
    // AXENGINE_RSSYN=0). Keep / Replace group and the writers stay Python's.
    if module == "synthesis"
        && let Ok(s) = axibridge_document::gesture_route::synthesis_preview(params)
    {
        let paths: Vec<&axibridge_engine::Path> = s.doc.layers.iter().flat_map(|l| l.paths.iter()).collect();
        let inks = style_inks(Some(&s.styles), paths.len(), &s.doc);
        let place = placement(module, params, s.doc.width, s.doc.height);
        let mut d = finish(&paths, inks, place, Some(s.extra), None, s.doc.layers.len(), "rust");
        d.voices = voices(&s.doc);
        return Ok(d);
    }
    // Gesture Studies and Hand Drift: the Rust engine when it draws this request, else the door (`gesture_route`).
    if axibridge_document::gesture_route::handles(module)
        && let axibridge_document::gesture_route::Route::Drawn(doc, _) = axibridge_document::gesture_route::draw(module, params)
    {
        let paths: Vec<&axibridge_engine::Path> = doc.layers.iter().flat_map(|l| l.paths.iter()).collect();
        let inks = layer_inks(&doc);
        let place = placement(module, params, doc.width, doc.height);
        let mut d = finish(&paths, inks, place, None, None, doc.layers.len(), "rust");
        d.voices = voices(&doc);
        return Ok(d);
    }
    if source_ported(module) {
        let doc = axibridge_engine::registry::run_source(module, params)?;
        let paths: Vec<&axibridge_engine::Path> = doc.layers.iter().flat_map(|l| l.paths.iter()).collect();
        let inks = layer_inks(&doc);
        let place = placement(module, params, doc.width, doc.height);
        // A time-axis source's step report (Homeostat, Second Reading: the "This step" lines and the trace chart), as the
        // door's `extra.process`. When a switch turns a port off (`AXENGINE_RSHOMEO=0`, `AXENGINE_RS2R=0`) the source is
        // not ported, so the door draws it and reports it below.
        let process = axibridge_engine::registry::process_report(module, params).and_then(Result::ok);
        return Ok(finish(&paths, inks, place, None, process, doc.layers.len(), "rust"));
    }
    // The images the params name go with the request (an image generator's try; `asset_ops::door_files`), and the files
    // the bench holds for its previews (a Mosca recording: `hold_asset`).
    let mut assets = axibridge_document::ops::asset_ops::door_files(params).ok().unwrap_or_default();
    for (name, path) in held().lock().unwrap_or_else(std::sync::PoisonError::into_inner).iter() {
        assets.insert(name.clone(), path.clone());
    }
    let options = axibridge_document::door::GenOptions { keep: false, assets: (!assets.is_empty()).then_some(assets), ..Default::default() };
    let g = axibridge_document::door::generate(module, params, &options)?;
    let paths: Vec<&axibridge_engine::Path> = g.doc.layers.iter().flat_map(|l| l.paths.iter()).collect();
    let inks = style_inks(g.styles.as_ref(), paths.len(), &g.doc);
    let place = placement(module, params, g.doc.width, g.doc.height);
    let process = g.extra.as_ref().and_then(|e| e.get("process")).cloned();
    let mut d = finish(&paths, inks, place, g.extra, process, g.doc.layers.len(), "python");
    d.voices = voices(&g.doc);
    Ok(d)
}

/// The source's own runs of ink (`preview_styles`: `[{"color", "paths"}]`, Gesture Studies' and Synthesis'), one colour
/// per path, when they cover every path; else each document layer's colour.
fn style_inks(styles: Option<&Value>, paths: usize, doc: &axibridge_engine::PathDocument) -> Option<Vec<Color32>> {
    let mut runs: Vec<Color32> = Vec::new();
    for run in styles.and_then(Value::as_array).into_iter().flatten() {
        let c = run.get("color").and_then(Value::as_str).and_then(|c| Color32::from_hex(c).ok()).unwrap_or(INK);
        let n = run.get("paths").and_then(Value::as_u64).unwrap_or(0) as usize;
        runs.extend(std::iter::repeat_n(c, n));
    }
    if runs.len() == paths { Some(runs) } else { layer_inks(doc) }
}

/// Each path's colour from its document layer, when the document has several layers of different colours.
fn layer_inks(doc: &axibridge_engine::PathDocument) -> Option<Vec<Color32>> {
    if doc.layers.len() < 2 {
        return None;
    }
    let mut out = Vec::new();
    for l in &doc.layers {
        let c = Color32::from_hex(&l.color).unwrap_or(INK);
        out.extend(std::iter::repeat_n(c, l.paths.len()));
    }
    Some(out)
}

/// `(scale, dx, dy)`: where a kept layer of this source opens, in landscape.
pub fn placement(module: &str, params: &Value, w: Option<f64>, h: Option<f64>) -> (f64, f64, f64) {
    let info = SourceInfo::get(module);
    let (Some(w), Some(h)) = (w, h) else { return (1.0, 0.0, 0.0) };
    if w <= 0.0 || h <= 0.0 {
        return (1.0, 0.0, 0.0);
    }
    if info.as_ref().is_some_and(|i| i.placement_frame()) {
        let s = (BED.0 / w).min(BED.1 / h).min(1.0);
        return (s, (BED.0 - s * w) / 2.0, (BED.1 - s * h) / 2.0);
    }
    let image = info.as_ref().is_some_and(|i| i.has_field("image"));
    let sequence = params.get("image").and_then(Value::as_str).is_some_and(|n| n.contains('#'));
    if image && !sequence {
        return (1.0, (BED.0 - w) / 2.0, (BED.1 - h) / 2.0);
    }
    (1.0, 0.0, 0.0)
}

fn finish(paths: &[&axibridge_engine::Path], inks: Option<Vec<Color32>>, (s, dx, dy): (f64, f64, f64), extra: Option<Value>, process: Option<Value>, layers: usize, engine: &'static str) -> Drawing {
    let keep: Vec<bool> = paths.iter().map(|p| p.points.len() > 1).collect();
    let inks = inks.map(|c| Arc::new(c.into_iter().zip(&keep).filter(|(_, k)| **k).map(|(c, _)| c).collect::<Vec<_>>()));
    let strokes = paths.iter().filter(|p| p.points.len() > 1).map(|p| p.points.iter().map(|&(x, y)| [dx + s * x, dy + s * y]).collect()).collect();
    Drawing { strokes: Arc::new(strokes), inks, extra, process, layers, engine, voices: Vec::new() }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_ported_generator_draws_in_rust() {
        let params = serde_json::json!({"sides": 5, "radius": 30, "star_ratio": 1.0, "rotation_deg": 0, "rings": 1, "ring_gap": 3, "filled": true});
        let d = generate("polygon", &params).expect("polygon draws");
        assert_eq!(d.engine, "rust");
        assert_eq!(engine_of("polygon"), "rust");
        // Mosca reads a recording through Python and is not ported (nor being ported): the door draws it.
        assert_eq!(engine_of("mosca"), "python");
        // Venation moved to Rust (RESULTS-rsgen.md); a port moves a generator here and nowhere else.
        assert_eq!(engine_of("venation"), "rust");
        assert!(!d.strokes.is_empty());
        assert!(d.process.is_none(), "polygon has no time axis");
    }

    /// Synthesis' bench preview draws in Rust with the bench's extra (its played relations), unless the port is off.
    #[test]
    fn synthesis_previews_in_rust_with_its_extra() {
        if !axibridge_engine::gesture::synth::enabled() {
            return; // AXENGINE_RSSYN=0: the door answers
        }
        let score = serde_json::json!({"version": 2, "seed": 7, "layers": [
            {"id": "A", "role": "speaker", "pen": "black", "part": {"voice": {"id": "hand", "hand": "matisse"}}},
            {"id": "B", "role": "listener", "pen": "red", "part": {"voice": {"id": "hand", "hand": "hokusai"}}}],
            "relations": [{"id": "X", "kind": "crossing"}]});
        let d = generate("synthesis", &serde_json::json!({"score": score})).expect("synthesis draws");
        assert_eq!(d.engine, "rust");
        assert_eq!(d.layers, 2);
        assert!(!d.strokes.is_empty());
        assert!(d.inks.as_ref().is_some_and(|i| i.len() == d.strokes.len()), "an ink per stroke");
        assert!(d.extra.as_ref().is_some_and(|e| e["synthesis"]["relations"]["X"]["applied"].as_u64().is_some_and(|n| n > 0)));
    }

    /// Homeostat and Second Reading draw in Rust and carry their step report (the bench's trace) with the drawing.
    #[test]
    fn a_ported_process_reports_its_step() {
        let d = generate("homeostat", &serde_json::json!({"steps": 40})).expect("homeostat draws");
        assert_eq!(d.engine, "rust");
        let p = d.process.expect("homeostat's report");
        assert_eq!(p["turn"], 40);
        assert!(p["trace"].as_object().is_some_and(|t| t.values().all(|v| v.as_array().map_or(false, |a| a.len() == 41))));
        let d = generate("second_reading", &serde_json::json!({"turns": 5})).expect("second_reading draws");
        assert_eq!(d.engine, "rust");
        let p = d.process.expect("second_reading's report");
        assert_eq!(p["turn"], 5);
        assert!(p["action"].is_string() && p["trace"]["passages"].as_array().is_some_and(|a| a.len() == 6));
    }
}
