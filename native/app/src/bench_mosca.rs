//! The Mosca recording bench (`docs/MOSCA-BENCH.md`, the web's `static/js/mosca_bench.js`): the recordings of the
//! mosca-draw checkout (`AXIBRIDGE_MOSCA_DIR`) grouped by experiment, with a search; a recording chosen is prepared by
//! Python (read only, a compact NPZ named by its hash) and its accumulated drawing shown; Play, the sample before and
//! after, a scrub over the whole recording (0 % blank to 100 % the last sample) and the curve tolerance. Keep keeps the
//! drawing at the stopping point shown as a new layer, one undo step, with the recording stored beside it in the
//! document as an asset (outside history, as the web app's Keep stores it), so the layer regenerates and reopens
//! without the mosca-draw checkout. Reopened from a kept layer, the bench reads the recording from the document.
//!
//! Every Python call runs on a thread of its own (the door's `mosca` command), shown in the bench's badge with its
//! seconds and Cancel; the drawing itself is the generic bench's (`bench_engine::generate`, through the door, the
//! recording handed to the worker as a held asset so a restarted worker still draws it).

use super::instrument::{Asked, At, Instrument};
use craft::ui::buttons::Button;
use craft::ui::contract::{Bind, Props as _, Show as _, ShowContainer as _};
use craft::ui::display::{Shade, Text};
use craft::ui::form::SliderFieldLayout;
use craft::ui::patterns::form_dialogs::{DialogFields, FieldValue, Param, ParamKind, ParamRows};
use craft::ui::runtime::env::Label;
use craft::ui::sections::Section;
use craft::ui::text::TextField;
use craft::ui::value_drag::SliderScale;
use egui::{Rect, Ui};
use serde_json::{Value, json};
use std::collections::HashMap;
use std::sync::mpsc::{Receiver, channel};
use std::thread::ThreadId;
use std::time::Instant;

/// What a task's answer is for.
enum Then {
    /// The recordings listed (and, opened on a kept layer, its recording's facts).
    Listed,
    /// A recording chosen and prepared: a new try at 100 %.
    Prepared,
}

struct Task {
    label: String,
    since: Instant,
    thread: ThreadId,
    then: Then,
    rx: Receiver<Result<Value, String>>,
}

/// How far Play moves the stopping point each time the drawing has landed (the web bench's 1 %), and how long it rests
/// on each one first (the web bench's 70 ms).
const PLAY_STEP: f64 = 0.01;
const PLAY_REST: std::time::Duration = std::time::Duration::from_millis(70);

pub struct Mosca {
    /// Every recording of the checkout: `{id, experiment, label}`.
    records: Vec<Value>,
    listed: bool,
    search: String,
    open: HashMap<String, bool>,
    /// The chosen recording's facts (`samples`, `duration_ms`, `experiment`, `label`, `recording`).
    meta: Option<Value>,
    /// The recording chosen last (while it prepares).
    choosing: Option<String>,
    playing: bool,
    task: Option<Task>,
    error: Option<String>,
    fields: DialogFields,
    /// Opened on a kept layer's recording, still to be read.
    reopen: Option<String>,
    /// Play: when the stopping point shown landed.
    landed_at: Option<Instant>,
}

fn spawn(ctx: &egui::Context, name: &str, job: impl FnOnce() -> Result<Value, String> + Send + 'static) -> (Receiver<Result<Value, String>>, ThreadId) {
    let (tx, rx) = channel();
    let ctx = ctx.clone();
    let handle = std::thread::Builder::new()
        .name(format!("axibridge-mosca-{name}"))
        .spawn(move || {
            let _ = tx.send(job());
            ctx.request_repaint();
            ctx.send_viewport_cmd(egui::ViewportCommand::RequestPaintWhileHidden);
        })
        .expect("mosca thread");
    let id = handle.thread().id();
    (rx, id)
}

/// The recording `name` held for the bench's previews and Keep: from the process's asset store (a document's asset),
/// else from the worker (its cache of prepared recordings).
fn hold(name: &str) -> Result<String, String> {
    if let Some(path) = super::engine::held_asset(name) {
        return Ok(path);
    }
    let bytes = match axibridge_engine::image::assets::store().bytes(name).ok().flatten() {
        Some(b) => (*b).clone(),
        None => axibridge_document::door::mosca_bytes(name, None)?,
    };
    super::engine::hold_asset(name, &bytes).map(|p| p.to_string_lossy().into_owned())
}

fn held_map(name: &str) -> Option<serde_json::Map<String, Value>> {
    let path = super::engine::held_asset(name)?;
    let mut m = serde_json::Map::new();
    m.insert(name.to_owned(), json!(path));
    Some(m)
}

impl Mosca {
    pub fn new(recipe: &Value) -> Mosca {
        let name = recipe.get("recording").and_then(Value::as_str).filter(|s| !s.is_empty()).map(String::from);
        Mosca {
            records: Vec::new(),
            listed: false,
            search: String::new(),
            open: HashMap::new(),
            meta: None,
            choosing: None,
            playing: false,
            task: None,
            error: None,
            fields: DialogFields::new(),
            reopen: name,
            landed_at: None,
        }
    }

    fn progress(recipe: &Value) -> f64 {
        recipe.get("progress").and_then(Value::as_f64).unwrap_or(1.0).clamp(0.0, 1.0)
    }

    fn with_progress(recipe: &Value, p: f64) -> Value {
        let mut r = recipe.clone();
        r["progress"] = json!(p.clamp(0.0, 1.0));
        r
    }

    fn samples(&self) -> usize {
        self.meta.as_ref().and_then(|m| m.get("samples")).and_then(Value::as_u64).unwrap_or(0) as usize
    }

    /// The stopping point one sample before or after (`step` in the web bench).
    fn step(&self, recipe: &Value, by: i64) -> f64 {
        let n = self.samples().saturating_sub(1).max(1) as f64;
        let at = Self::progress(recipe) * n;
        let to = if by > 0 { (at + 1e-8).floor() + 1.0 } else { (at - 1e-8).ceil() - 1.0 };
        (to / n).clamp(0.0, 1.0)
    }

    fn run(&mut self, ctx: &egui::Context, label: &str, then: Then, job: impl FnOnce() -> Result<Value, String> + Send + 'static) {
        if let Some(old) = self.task.take() {
            axibridge_document::door::interrupt(old.thread);
        }
        let (rx, thread) = spawn(ctx, label, job);
        self.error = None;
        self.task = Some(Task { label: label.to_owned(), since: Instant::now(), thread, then, rx });
    }

    /// Lists the recordings (and reads a kept layer's recording once).
    fn list(&mut self, ctx: &egui::Context) {
        let reopen = self.reopen.take();
        self.listed = true;
        self.run(ctx, "Reading the recordings", Then::Listed, move || {
            let mut out = axibridge_document::door::mosca("recordings", &json!({}), None)?;
            if let Some(name) = reopen {
                let info = hold(&name).and_then(|_| axibridge_document::door::mosca("info", &json!({"recording": name}), held_map(&name).as_ref()));
                match info {
                    Ok(meta) => out["meta"] = meta,
                    Err(e) => out["meta_error"] = json!(e),
                }
            }
            Ok(out)
        });
    }

    fn choose(&mut self, ctx: &egui::Context, id: String) {
        self.playing = false;
        self.choosing = Some(id.clone());
        self.run(ctx, "Loading recording", Then::Prepared, move || {
            let meta = axibridge_document::door::mosca("prepare", &json!({"id": id}), None)?;
            let name = meta.get("recording").and_then(Value::as_str).ok_or("the recording has no name")?.to_owned();
            let bytes = axibridge_document::door::mosca_bytes(&name, None)?;
            super::engine::hold_asset(&name, &bytes)?;
            Ok(meta)
        });
    }

    fn readout_pct(&self, recipe: &Value) -> String {
        let p = Self::progress(recipe);
        let secs = self.meta.as_ref().and_then(|m| m.get("duration_ms")).and_then(Value::as_f64).map(|ms| format!(" · {:.2} s", p * ms / 1000.0)).unwrap_or_default();
        format!("{:.2} %{secs}", p * 100.0)
    }

    fn name(&self) -> Option<String> {
        let m = self.meta.as_ref()?;
        Some(format!("{} / {}", m.get("experiment").and_then(Value::as_str).unwrap_or("?"), m.get("label").and_then(Value::as_str).unwrap_or("?")))
    }
}

impl Instrument for Mosca {
    fn column(&mut self, ui: &mut Ui, at: &At) -> Asked {
        let mut asked = Asked::Nothing;
        let shown = match self.name() {
            Some(n) => format!("{n} · {}", self.readout_pct(at.recipe)),
            None => "Choose a recording".into(),
        };
        Text::new(shown).shade(Shade::Muted).show(ui);
        ui.add_space(4.0);
        // The tolerance (the source's own field: Lower keeps finer detail, zero every sample).
        let tol = at.recipe.get("tolerance").and_then(Value::as_f64).unwrap_or(0.05);
        let rows = [Param::new("tolerance", Label::from("Curve tolerance (mm)"), ParamKind::range(0.0, 5.0, tol, SliderScale::Linear)).decimals(2)];
        self.fields.set("tolerance", FieldValue::Number(tol));
        if ParamRows::new(Label::from("Mosca tolerance"), &rows, Bind::bound(&mut self.fields)).sliders(SliderFieldLayout::Stacked).show(ui).changed
            && let Some(FieldValue::Number(v)) = self.fields.get("tolerance").cloned()
        {
            let mut r = at.recipe.clone();
            r["tolerance"] = json!((v * 100.0).round() / 100.0);
            asked = Asked::Edited(r);
        }
        Text::new("Lower values keep finer detail; zero keeps every recorded sample.").shade(Shade::Faint).show(ui);
        ui.add_space(8.0);
        ui.horizontal(|ui| {
            let _ = TextField::search("Find a recording", Bind::bound(&mut self.search)).show(ui);
        });
        if Button::new("Refresh recordings").id_salt("mosca-refresh").enabled(self.task.is_none()).show(ui).clicked() {
            self.list(ui.ctx());
        }
        if let Some(e) = &self.error {
            Text::new(e.clone()).shade(Shade::Muted).show(ui);
        }
        let q = self.search.trim().to_lowercase();
        let mut groups: Vec<(String, Vec<&Value>)> = Vec::new();
        for r in &self.records {
            let exp = r.get("experiment").and_then(Value::as_str).unwrap_or("").to_owned();
            let label = r.get("label").and_then(Value::as_str).unwrap_or("");
            if !q.is_empty() && !format!("{exp} {label}").to_lowercase().contains(&q) {
                continue;
            }
            match groups.last_mut() {
                Some((g, list)) if *g == exp => list.push(r),
                _ => groups.push((exp, vec![r])),
            }
        }
        if self.listed && self.task.is_none() && groups.is_empty() && self.error.is_none() {
            Text::new("No matching recordings.").shade(Shade::Faint).show(ui);
        }
        let mut chosen: Option<String> = None;
        let current = self.meta.as_ref().map(|m| format!("{}/{}", m.get("experiment").and_then(Value::as_str).unwrap_or(""), m.get("label").and_then(Value::as_str).unwrap_or("")));
        for (exp, list) in groups {
            let mut open = self.open.get(&exp).copied().unwrap_or(false) || !q.is_empty();
            let n = list.len();
            let _ = Section::new(Label::from(exp.clone())).id_salt(format!("mosca-exp-{exp}")).open(Bind::bound(&mut open)).controls(|ui, _| {
                Text::new(format!("{n}")).shade(Shade::Muted).show(ui);
            }).show(ui, |ui, _| {
                for r in &list {
                    let id = r.get("id").and_then(Value::as_str).unwrap_or("").to_owned();
                    let label = r.get("label").and_then(Value::as_str).unwrap_or("").to_owned();
                    let mark = if current.as_deref() == Some(id.as_str()) { format!("{label} (shown)") } else { label };
                    if Button::new(mark).id_salt(format!("mosca-rec-{id}")).enabled(self.task.is_none()).show(ui).clicked() {
                        chosen = Some(id);
                    }
                }
            });
            if q.is_empty() {
                self.open.insert(exp, open);
            }
        }
        ui.add_space(6.0);
        Text::new("Recorded fruit fly trajectories · mosca-draw. Connectome data: Janelia FlyEM / Google, CC-BY.").shade(Shade::Faint).show(ui);
        if let Some(id) = chosen {
            self.choose(ui.ctx(), id);
        }
        asked
    }

    fn band_height(&self) -> f32 {
        40.0
    }

    fn band(&mut self, ui: &mut Ui, rect: Rect, at: &At) -> Asked {
        let ready = self.meta.is_some() && self.task.is_none();
        let now = Self::progress(at.recipe);
        let mut to: Option<f64> = None;
        let mut toggle = false;
        let mut child = ui.new_child(egui::UiBuilder::new().max_rect(rect));
        child.horizontal(|ui| {
            if Button::new(if self.playing { "Pause" } else { "Play" }).id_salt("mosca-play").enabled(ready).show(ui).clicked() {
                toggle = true;
            }
            if Button::new("Sample −").id_salt("mosca-prev").enabled(ready).show(ui).clicked() {
                to = Some(self.step(at.recipe, -1));
            }
            if Button::new("Sample +").id_salt("mosca-next").enabled(ready).show(ui).clicked() {
                to = Some(self.step(at.recipe, 1));
            }
            let rows = [Param::new("progress", Label::from("Progress"), ParamKind::range(0.0, 1.0, now, SliderScale::Linear)).decimals(4)];
            let mut fields = DialogFields::new();
            fields.set("progress", FieldValue::Number(now));
            if ready
                && ParamRows::new(Label::from("Mosca transport"), &rows, Bind::bound(&mut fields)).show(ui).changed
                && let Some(FieldValue::Number(v)) = fields.get("progress").cloned()
            {
                to = Some(v);
            }
        });
        if toggle {
            self.playing = !self.playing;
            // Playing from the end starts again from a blank sheet.
            if self.playing && now >= 1.0 {
                to = Some(0.0);
            }
        } else if to.is_some() {
            self.playing = false;
        }
        match to {
            Some(p) if (p - now).abs() > 1e-12 => Asked::Edited(Self::with_progress(at.recipe, p)),
            _ => Asked::Nothing,
        }
    }

    fn tick(&mut self, ctx: &egui::Context, at: &At) -> Asked {
        if !self.listed {
            self.list(ctx);
        }
        if let Some(t) = &self.task
            && let Ok(answer) = t.rx.try_recv()
        {
            let t = self.task.take().expect("a task");
            match (answer, t.then) {
                (Ok(v), Then::Listed) => {
                    self.records = v.get("recordings").and_then(Value::as_array).cloned().unwrap_or_default();
                    if let Some(meta) = v.get("meta").filter(|m| m.is_object()) {
                        self.meta = Some(meta.clone());
                        // The kept recording is held now: draw it (the bench asked for nothing until then).
                        return Asked::Jump(at.recipe.clone());
                    }
                    if let Some(e) = v.get("meta_error").and_then(Value::as_str) {
                        self.error = Some(format!("the kept recording could not be read: {e}"));
                    }
                }
                (Ok(meta), Then::Prepared) => {
                    let name = meta.get("recording").and_then(Value::as_str).unwrap_or("").to_owned();
                    // The first recording takes the bench's first try (it had nothing to draw); another is a jump.
                    let first = self.meta.is_none() && !self.ready(at.recipe);
                    self.meta = Some(meta);
                    self.choosing = None;
                    let mut r = at.recipe.clone();
                    r["recording"] = json!(name);
                    r["progress"] = json!(1.0);
                    return if first { Asked::Edited(r) } else { Asked::Jump(r) };
                }
                (Err(e), _) => {
                    self.choosing = None;
                    if e != axibridge_document::door::INTERRUPTED {
                        self.error = Some(e);
                    }
                }
            }
        }
        if self.task.is_some() {
            ctx.request_repaint_after(std::time::Duration::from_millis(120));
        }
        // Play: one step on each time the stopping point shown has landed and rested.
        if self.playing && at.landed {
            let now = Self::progress(at.recipe);
            if now >= 1.0 {
                self.playing = false;
            } else {
                let since = *self.landed_at.get_or_insert_with(Instant::now);
                if since.elapsed() >= PLAY_REST {
                    self.landed_at = None;
                    return Asked::Edited(Self::with_progress(at.recipe, (now + PLAY_STEP).min(1.0)));
                }
            }
        } else {
            self.landed_at = None;
        }
        if self.playing {
            ctx.request_repaint_after(std::time::Duration::from_millis(60));
        }
        Asked::Nothing
    }

    fn rows(&self) -> bool {
        false
    }

    fn seeded(&self) -> Option<bool> {
        Some(false)
    }

    fn ready(&self, recipe: &Value) -> bool {
        recipe.get("recording").and_then(Value::as_str).is_some_and(|s| !s.is_empty() && super::engine::held_asset(s).is_some())
    }

    fn keep_blocked(&self, at: &At) -> Option<String> {
        if !self.ready(at.recipe) {
            return Some("choose a recording first".into());
        }
        if at.strokes.is_some_and(<[Vec<[f64; 2]>]>::is_empty) {
            return Some("nothing drawn yet at this stopping point".into());
        }
        None
    }

    fn keep_body(&self, module: &str, recipe: &Value) -> Option<Value> {
        let name = recipe.get("recording").and_then(Value::as_str)?;
        Some(json!({"module": module, "params": recipe, "assets": held_map(name).map(Value::Object).unwrap_or(Value::Null)}))
    }

    fn task(&self) -> Option<(String, f64, Option<ThreadId>)> {
        self.task.as_ref().map(|t| (format!("{}…", t.label), t.since.elapsed().as_secs_f64(), Some(t.thread)))
    }

    fn cancel(&mut self) -> bool {
        if let Some(t) = self.task.take() {
            axibridge_document::door::interrupt(t.thread);
            self.error = Some(format!("{} cancelled", t.label));
            self.choosing = None;
            return true;
        }
        if self.playing {
            self.playing = false;
            return true;
        }
        false
    }

    fn readout(&self, at: &At, _base: &str) -> Option<String> {
        if self.meta.is_none() {
            return Some(if self.task.is_some() { "reading the Mosca recordings…".into() } else { "Choose a recording to begin".into() });
        }
        let strokes = at.strokes?;
        let ink: f64 = strokes.iter().map(|s| s.windows(2).map(|w| ((w[1][0] - w[0][0]).powi(2) + (w[1][1] - w[0][1]).powi(2)).sqrt()).sum::<f64>()).sum();
        let points: usize = strokes.iter().map(Vec::len).sum();
        Some(format!("{} · {} · {:.1} m ink · {} ink paths · {points} points", self.name().unwrap_or_default(), self.readout_pct(at.recipe), ink / 1000.0, strokes.len()))
    }

    fn report(&self, at: &At) -> Value {
        json!({
            "kind": "mosca",
            "records": self.records.len(),
            "experiments": self.records.iter().filter_map(|r| r.get("experiment").and_then(Value::as_str)).collect::<std::collections::BTreeSet<_>>().len(),
            "meta": self.meta,
            "choosing": self.choosing,
            "playing": self.playing,
            "progress": Self::progress(at.recipe),
            "recording": at.recipe.get("recording"),
            "held": at.recipe.get("recording").and_then(Value::as_str).and_then(super::engine::held_asset),
            "task": self.task.as_ref().map(|t| json!({"label": t.label, "elapsed": t.since.elapsed().as_secs_f64()})),
            "error": self.error,
        })
    }
}
