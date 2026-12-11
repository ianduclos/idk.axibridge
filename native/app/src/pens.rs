//! Pens (document mode): the machine pen library, its editor, and what a layer needs from a pen.
//!
//! **Where the library lives.** It is the machine's `CONFIG_DIR/pens.json`, the same file the Python app's pen
//! library (`axibridge/stores.py` `PenLibrary`) reads at start, keeps in memory and rewrites whole on every change.
//! Two writers of one file, so this app writes it one way or the other, never both:
//!
//! * **An engine answers on the app's port** (`engine::port()`, the one the Plot dialog uses): the change goes
//!   through the engine's own routes, `POST /api/pens` and `DELETE /api/pens/{id}`, so the engine's memory and the
//!   file stay one library and the web app shows the change. Before that the engine's list is compared with the
//!   file: an engine whose library is not this file (another config folder) is refused, so a check or a run with an
//!   isolated config never writes into somebody else's library. After it the file is read back to confirm.
//! * **No engine answers**: the file is changed directly, re-read just before, only the one pen changed, written to
//!   a temporary file beside it and renamed over it (`axibridge_document::pens::write_change`). An engine started
//!   afterwards reads it at its start.
//!
//! Either way the app re-reads the file whenever it changes on disk (its size or time, looked at twice a second), so
//! an edit in the web app's Pens tab reaches the open document: the document host gets the new library
//! (`Command::SetPens`), which re-resolves (line widths shape occlusion), refreshes the pens the document carries in
//! `pens_used`, and the inspector's pen picker follows.
//!
//! What stays open: an engine running on another port with this same config folder is not seen; a direct write then
//! lands beside its memory, and its next pen change rewrites the file without it (the app would show the pen go).
//! The web app has the same limit with two engines.
//!
//! **The editor** (File > Pens…) is a dialog, a first placement: the library's pens with their colour and line width,
//! New, Duplicate, Delete, and every field of `Pen` with its bounds. A typed value is stored when it commits, a drag
//! once the pointer lets go, as the inspector stores; pen edits are machine settings, not document edits, so they are
//! not on the undo stack (as in the web app). A deleted pen stays in every document that uses it (`pens_used`).
//!
//! **On layers**: the inspector's pen picker (swatch and name, `layer_form.rs`); with several layers selected a pen
//! picked there goes to all of them in one undo step (`assign_pen`, [`Scene::pen_to_selection`]).

use crate::Scene;
use axibridge_document::pens::{self as doc_pens, Change};
use craft::color_ui::ui::{ColorPopover, PickedColor};
use craft::theme::Srgba;
use craft::ui::buttons::Button;
use craft::ui::choice::Swatch;
use craft::ui::contract::{Bind, Props as _, Show as _, ShowContainer as _};
use craft::ui::dialog::Dialog;
use craft::ui::display::{Shade, Text};
use craft::ui::layout_components::Row;
use craft::ui::patterns::form_dialogs::{DialogFields, FieldValue, Param, ParamKind};
use craft::ui::runtime::env::Label;
use craft::ui::runtime::focus::Initial;
use craft::ui::sections::{DialogRole, FooterButton};
use craft::ui::text::TextField;
use craft::ui::value_drag::SliderScale;
use egui::Ui;
use serde_json::{Value, json};
use std::path::{Path, PathBuf};
use std::sync::mpsc::{Receiver, Sender, channel};
use std::sync::Arc;
use std::time::{Duration, Instant, SystemTime};

/// How often the library file's size and time are looked at.
const WATCH_EVERY: Duration = Duration::from_millis(500);

/// What a write on its thread reports: the library as the file holds it after, and what was done, or why not.
struct Written {
    result: Result<String, String>,
}

/// The machine pen library as this window knows it, and the writes in flight.
pub struct Library {
    pub path: PathBuf,
    stamp: Option<(SystemTime, u64)>,
    checked: Instant,
    /// The file's pens, completed (`Pen.model_dump()`), in its order.
    pub pens: Vec<Value>,
    send: Sender<Written>,
    results: Receiver<Written>,
    pub writing: usize,
    /// What the last write did, in a line ("saved through the engine at …", "written to …", a refusal).
    pub last: String,
    /// The editor while it is open, and File > Pens… asked for.
    pub editor: Option<Editor>,
    pub wanted: bool,
}

fn stamp_of(path: &Path) -> Option<(SystemTime, u64)> {
    let meta = std::fs::metadata(path).ok()?;
    Some((meta.modified().ok()?, meta.len()))
}

impl Library {
    pub fn new(path: PathBuf) -> Library {
        let (send, results) = channel();
        let stamp = stamp_of(&path);
        let pens = axibridge_document::import::read_pen_library(&path);
        Library { path, stamp, checked: Instant::now(), pens, send, results, writing: 0, last: String::new(), editor: None, wanted: false }
    }

    /// Takes what the writes reported and re-reads the file when it changed on disk. True when the library changed.
    pub fn tick(&mut self) -> bool {
        while let Ok(written) = self.results.try_recv() {
            self.writing = self.writing.saturating_sub(1);
            self.last = match written.result {
                Ok(done) => done,
                Err(why) => format!("not saved: {why}"),
            };
            // Read now, not at the next look: the file is what the write left.
            self.checked = Instant::now() - WATCH_EVERY;
        }
        if self.checked.elapsed() < WATCH_EVERY {
            return false;
        }
        self.checked = Instant::now();
        let stamp = stamp_of(&self.path);
        if stamp == self.stamp {
            return false;
        }
        self.stamp = stamp;
        let pens = axibridge_document::import::read_pen_library(&self.path);
        if pens == self.pens {
            return false;
        }
        self.pens = pens;
        true
    }

    /// Sends `change` to its writer thread (the engine's routes, else the file); `wake` repaints when it is done.
    pub fn write(&mut self, change: Change, wake: Arc<dyn Fn() + Send + Sync>) {
        self.writing += 1;
        let (send, path, port) = (self.send.clone(), self.path.clone(), crate::engine::port());
        let _ = std::thread::Builder::new().name("pen-write".into()).spawn(move || {
            let result = store(&path, port, &change);
            let _ = send.send(Written { result });
            wake();
        });
    }

    /// `changes` in order on one writer thread: each is stored (and checked against the engine) after the one before.
    pub fn write_all(&mut self, changes: Vec<Change>, wake: Arc<dyn Fn() + Send + Sync>) {
        self.writing += changes.len();
        let (send, path, port) = (self.send.clone(), self.path.clone(), crate::engine::port());
        let _ = std::thread::Builder::new().name("pen-write".into()).spawn(move || {
            for change in changes {
                let result = store(&path, port, &change);
                let _ = send.send(Written { result });
            }
            wake();
        });
    }

    fn get(&self, id: &str) -> Option<&Value> {
        self.pens.iter().find(|p| doc_pens::id(p) == id)
    }

    /// What `ui.inspect`'s `pens` reports.
    pub fn report(&self) -> Value {
        json!({ "file": self.path, "pens": self.pens, "writing": self.writing, "last": self.last,
                "editor": self.editor.as_ref().map(|e| json!({ "selected": e.selected, "confirm_delete": e.confirm_delete })) })
    }
}

// -- writing ---------------------------------------------------------------------------------------------------------

fn agent() -> ureq::Agent {
    ureq::AgentBuilder::new().timeout_connect(Duration::from_secs(3)).timeout(Duration::from_secs(20)).build()
}

fn http_error(url: &str, error: ureq::Error) -> String {
    match error {
        ureq::Error::Status(code, response) => {
            let body = response.into_string().unwrap_or_default();
            let detail = serde_json::from_str::<Value>(&body).ok().and_then(|v| v.get("detail").cloned());
            match detail {
                Some(Value::String(text)) => text,
                Some(other) => format!("{code}: {other}"),
                None => format!("{url}: status {code}"),
            }
        }
        other => format!("{url}: {other}"),
    }
}

/// Stores `change`: through the engine on `port` when one answers, else in the file at `path`. Returns what was done.
pub fn store(path: &Path, port: u16, change: &Change) -> Result<String, String> {
    if let Change::Upsert(pen) = change {
        doc_pens::completed(pen)?;
    }
    match crate::engine::attached(port) {
        Some(base) => through_engine(&base, path, change),
        None => {
            doc_pens::write_change(path, change)?;
            Ok(format!("written to {} (no engine answers on port {port})", path.display()))
        }
    }
}

/// The engine's routes, after checking that its library is this file, then the file read back.
fn through_engine(base: &str, path: &Path, change: &Change) -> Result<String, String> {
    let url = format!("{base}/api/pens");
    let theirs: Vec<Value> = match agent().get(&url).call() {
        Ok(r) => r.into_json::<Vec<Value>>().map_err(|e| format!("{url}: {e}"))?,
        Err(e) => return Err(http_error(&url, e)),
    };
    let theirs: Vec<Value> = theirs.iter().filter_map(|p| doc_pens::completed(p).ok()).collect();
    let ours = axibridge_document::import::read_pen_library(path);
    if theirs != ours {
        return Err(format!(
            "the engine at {base} holds a different pen library than {} (another config folder, or the file was changed beside it); \
             nothing was written. Edit the pens in its web app, or restart it so it reads this file",
            path.display()
        ));
    }
    let landed = match change {
        Change::Upsert(pen) => {
            let pen = doc_pens::completed(pen)?;
            agent().post(&url).set("X-Axb-Client", crate::server::client()).send_json(&pen).map_err(|e| http_error(&url, e))?;
            let after = axibridge_document::import::read_pen_library(path);
            after.iter().any(|p| *p == pen)
        }
        Change::Delete(id) => {
            let url = format!("{url}/{id}");
            agent().delete(&url).set("X-Axb-Client", crate::server::client()).call().map_err(|e| http_error(&url, e))?;
            let after = axibridge_document::import::read_pen_library(path);
            !after.iter().any(|p| doc_pens::id(p) == id)
        }
    };
    if !landed {
        return Err(format!("the engine at {base} took the change but {} does not show it: it keeps its pens elsewhere", path.display()));
    }
    Ok(format!("saved through the engine at {base}"))
}

// -- the editor ------------------------------------------------------------------------------------------------------

/// The Pens dialog's own state: the selected row, and the rows edited here that the library has not caught up with.
pub struct Editor {
    open: bool,
    pub selected: Option<String>,
    /// What an edited row shows until the library holds it: the pen as edited here, by id.
    shown: std::collections::HashMap<String, Value>,
    /// The edited rows not yet stored (a drag in progress is stored once the pointer is up).
    unstored: std::collections::BTreeSet<String>,
    pub confirm_delete: bool,
}

/// The fields of the editor, from a completed pen.
fn fields_of(pen: &Value) -> DialogFields {
    let mut fields = DialogFields::new();
    let text = |k: &str| pen.get(k).and_then(Value::as_str).unwrap_or("").to_owned();
    fields.set("name", FieldValue::Text(text("name")));
    fields.set("color", FieldValue::Text(text("color")));
    for k in ["barrel_diameter_mm", "line_diameter_mm", "opacity", "pen_pos_down", "pen_pos_up", "pen_z_down", "pen_z_up"] {
        if let Some(v) = pen.get(k).and_then(Value::as_f64) {
            fields.set(k, FieldValue::Number(v));
        }
    }
    fields
}

/// `held` with the fields' values: the pen the fields stand for.
fn pen_of(held: &Value, fields: &DialogFields) -> Value {
    let mut pen = held.clone();
    if let Some(name) = fields.text("name") {
        pen["name"] = json!(if name.trim().is_empty() { "unnamed pen" } else { name });
    }
    if let Some(color) = fields.text("color") {
        pen["color"] = json!(color);
    }
    for k in ["barrel_diameter_mm", "line_diameter_mm", "opacity"] {
        if let Some(v) = fields.number(k) {
            pen[k] = json!(v);
        }
    }
    for k in ["pen_pos_down", "pen_pos_up", "pen_z_down", "pen_z_up"] {
        pen[k] = fields.number(k).map_or(Value::Null, |v| json!(v));
    }
    pen
}

/// `#rrggbb` from what was typed (`#` optional, three digits doubled), lower-case.
fn hex_of(typed: &str) -> Option<String> {
    Srgba::from_hex(typed).filter(|_| matches!(typed.trim().trim_start_matches('#').len(), 3 | 6)).map(Srgba::to_hex)
}

/// The colour row: the framework's colour well (a picker in a popover) and the hex field beside it.
#[allow(dead_code)]
fn color_row() -> Param {
    Param::custom("color", Label::from("Colour"), move |ui, fields, _| {
        let hex = fields.text("color").unwrap_or("#26241f").to_owned();
        let mut response = None;
        let _ = Row::new().show(ui, |ui, _| {
            let picked = ColorPopover::new("Pen colour", Bind::given(PickedColor::rgb(crate::layer_form::hex(Some(&hex))))).show(ui);
            if let Some(color) = picked.events.value() {
                let to = color.color.to_hex();
                if to != hex && to.len() == 7 {
                    fields.set("color", FieldValue::Text(to));
                }
            }
            let shown = TextField::new("Hex", Bind::given(hex.clone())).id_salt("pen-hex").show(ui);
            if let Some(typed) = shown.events.committed()
                && let Some(to) = hex_of(typed)
            {
                fields.set("color", FieldValue::Text(to));
            }
            response = Some(picked.response);
        });
        response.unwrap_or_else(|| ui.response())
    })
}

/// Every field of `Pen` with the bounds `stores.py` gives it (the form the list's columns replace).
#[allow(dead_code)]
fn params() -> Vec<Param> {
    vec![
        crate::form::text_row("name", "Name", 1),
        color_row(),
        Param::new("line_diameter_mm", Label::from("Line width (mm)"), ParamKind::number(Some(0.03), Some(10.0), 0.4, 0.05, 2)),
        Param::new("opacity", Label::from("Opacity"), ParamKind::range(0.05, 1.0, 1.0, SliderScale::Linear)).decimals(2),
        Param::new("barrel_diameter_mm", Label::from("Barrel diameter (mm)"), ParamKind::number(Some(1.0), Some(30.0), 10.0, 0.5, 2)),
        Param::new("pen_pos_down", Label::from("Pen-down height (%)"), ParamKind::optional_number(0.0, 100.0, None, 30.0, 0)),
        Param::new("pen_pos_up", Label::from("Pen-up height (%)"), ParamKind::optional_number(0.0, 100.0, None, 60.0, 0)),
        Param::new("pen_z_down", Label::from("Pen-down height Z (mm)"), ParamKind::optional_number(0.0, 12.0, None, 0.5, 1)),
        Param::new("pen_z_up", Label::from("Pen-up height Z (mm)"), ParamKind::optional_number(0.0, 12.0, None, 0.5, 1)),
    ]
}

impl Editor {
    fn new(first: Option<&Value>) -> Editor {
        let mut editor = Editor { open: true, selected: None, shown: Default::default(), unstored: Default::default(), confirm_delete: false };
        editor.select(first);
        editor
    }

    fn select(&mut self, pen: Option<&Value>) {
        self.selected = pen.map(|p| doc_pens::id(p).to_owned());
        self.confirm_delete = false;
    }

    /// The pen as its row shows it: the edit made here, else the library's.
    fn row<'a>(&'a self, pen: &'a Value) -> &'a Value {
        self.shown.get(doc_pens::id(pen)).unwrap_or(pen)
    }
}

/// A pen's line in the list: diameter, line width and its own heights when it has them.
#[cfg_attr(not(test), allow(dead_code))]
pub fn summary(pen: &Value) -> String {
    let f = |k: &str| pen.get(k).and_then(Value::as_f64);
    let mut text = format!("line {} mm · barrel {} mm", crate::layer_form::short(f("line_diameter_mm").unwrap_or(0.4), 2), crate::layer_form::short(f("barrel_diameter_mm").unwrap_or(10.0), 2));
    if let Some(o) = f("opacity").filter(|o| *o < 1.0) {
        text.push_str(&format!(" · opacity {}", crate::layer_form::short(o, 2)));
    }
    if let Some(d) = f("pen_pos_down") {
        text.push_str(&format!(" · down {}", crate::layer_form::short(d, 0)));
    }
    if let Some(u) = f("pen_pos_up") {
        text.push_str(&format!(" · up {}", crate::layer_form::short(u, 0)));
    }
    if let Some(d) = f("pen_z_down") {
        text.push_str(&format!(" · Z down {} mm", crate::layer_form::short(d, 1)));
    }
    if let Some(u) = f("pen_z_up") {
        text.push_str(&format!(" · Z up {} mm", crate::layer_form::short(u, 1)));
    }
    text
}

/// The colour a pen is shown in: its ink, lightened toward the paper by its opacity (as the canvas draws it).
pub fn shown_color(pen: &Value) -> Srgba {
    let ink = crate::layer_form::hex(pen.get("color").and_then(Value::as_str));
    let o = pen.get("opacity").and_then(Value::as_f64).unwrap_or(1.0).clamp(0.0, 1.0) as f32;
    let paper = crate::canvas::PAPER;
    let mix = |i: f32, p: u8| f32::from(p) / 255.0 + (i - f32::from(p) / 255.0) * o;
    Srgba::rgb(mix(ink.r, paper.r()), mix(ink.g, paper.g()), mix(ink.b, paper.b()))
}

impl Scene {
    fn wake_fn(ctx: &egui::Context) -> Arc<dyn Fn() + Send + Sync> {
        let woken = ctx.clone();
        Arc::new(move || {
            woken.request_repaint();
            woken.send_viewport_cmd(egui::ViewportCommand::RequestPaintWhileHidden);
        })
    }

    /// Each pass: the library's writes and its file. A changed library goes to the document host, which re-resolves
    /// and answers with a `Changed` ("pens") that refreshes the pickers.
    pub fn pens_tick(&mut self, ctx: &egui::Context) {
        // Pens a stored change used that the library lacks go in as the editor stores a pen, one after another.
        let new: Vec<Value> = std::mem::take(&mut self.pens_to_store).into_iter().filter(|p| self.library.get(doc_pens::id(p)).is_none()).collect();
        if !new.is_empty() {
            self.library.write_all(new.into_iter().map(Change::Upsert).collect(), Self::wake_fn(ctx));
        }
        if self.library.writing > 0 || self.library.editor.is_some() {
            ctx.request_repaint_after(WATCH_EVERY);
        }
        if !self.library.tick() {
            return;
        }
        if let Some(remote) = self.worker.remote() {
            remote.set_pens(self.library.pens.clone());
        }
        // The list follows the library: a row stored here shows the library's pen again once it holds it (a change
        // made elsewhere to a row whose own edit is stored wins too); a selected pen deleted elsewhere selects the first.
        if let Some(editor) = self.library.editor.as_mut() {
            let pens = &self.library.pens;
            let unstored = &editor.unstored;
            editor.shown.retain(|id, _| unstored.contains(id));
            if editor.selected.as_deref().is_some_and(|id| !pens.iter().any(|p| doc_pens::id(p) == id)) {
                let first = pens.first().cloned();
                editor.select(first.as_ref());
            }
        }
    }

    /// File > Pens…: opens the editor (document mode).
    pub fn open_pens(&mut self) {
        if self.worker.remote().is_none() {
            self.status = "Pens… is for documents; in engine mode the web app's Pens tab edits the library".into();
            return;
        }
        if self.library.editor.is_none() {
            self.library.editor = Some(Editor::new(self.library.pens.first()));
        }
    }

    /// The pen a patch picks for the lead layer, given to every selected layer in one step when several are
    /// selected (document mode). False when it is the lead's alone (the caller patches it as before).
    pub fn pen_to_selection(&mut self, lead: &str, patch: &serde_json::Map<String, Value>) -> bool {
        if patch.len() != 1 || self.worker.remote().is_none() {
            return false;
        }
        let Some(pen) = patch.get("pen_id") else { return false };
        let mut ids: Vec<String> = self.selected.iter().filter_map(|at| self.layers.get(*at)).map(|l| l.id.clone()).collect();
        if ids.len() < 2 || !ids.iter().any(|id| id == lead) {
            return false;
        }
        ids.dedup();
        let body = json!({ "ids": ids, "pen_id": pen });
        self.worker.change(crate::server::Change::Call { method: "POST", path: "/api/layers/pen".into(), body, what: "pen", pick: crate::server::Pick::Keep });
        true
    }
}

/// The list's columns: a heading and the width of its cells, in points.
const COLUMNS: [(&str, f32); 10] = [("", 22.0), ("Name", 150.0), ("Colour", 118.0), ("Line mm", 64.0), ("Opacity", 64.0), ("Barrel mm", 70.0), ("Down %", 58.0), ("Up %", 58.0), ("Z down mm", 70.0), ("Z up mm", 62.0)];
const ROW_H: f32 = 28.0;
const GAP: f32 = 8.0;

/// A cell of the list: at least `width` points wide, its content centred on the row's line. Its left edge, for the
/// heading over it (a field takes the width it measures, which can be more than the cell asks).
fn cell(ui: &mut Ui, width: f32, add: impl FnOnce(&mut Ui)) -> f32 {
    ui.allocate_ui_with_layout(egui::vec2(width, ROW_H), egui::Layout::left_to_right(egui::Align::Center), |ui| {
        ui.set_min_width(width);
        add(ui);
    })
    .response
    .rect
    .left()
}

/// A number cell: `key` of `fields`, typed or scrubbed within `range`; an emptied optional cell is no value.
fn number_cell(ui: &mut Ui, fields: &mut DialogFields, id: &str, key: &'static str, range: (f64, f64), step: f64, places: usize, optional: bool) {
    let units = craft::ui::runtime::env::Env::of(ui).units();
    let value = fields.number(key);
    let field = craft::ui::text::NumberField::new(key, Bind::given(value))
        .codec(craft::behavior::NumberCodec::new(units.reader(None), places))
        .range(range.0..=range.1)
        .step(step)
        .id_salt(("pen-cell", key, id.to_owned()));
    let edited = field.show(ui);
    match edited.edit.value().cloned() {
        Some(Some(v)) => fields.set(key, FieldValue::Number(v)),
        Some(None) if optional => {
            fields.remove(key);
        }
        _ => {}
    }
}

/// One pen's row: its colour, then every parameter in its own column, each edited in place.
fn pen_row(ui: &mut Ui, pen: &Value, fields: &mut DialogFields, selected: bool) -> (egui::Rect, Vec<f32>) {
    let id = doc_pens::id(pen).to_owned();
    // The selection band goes behind the row's widgets: its place is taken before them, filled after.
    let band = ui.painter().add(egui::Shape::Noop);
    let mut lefts = Vec::new();
    let row = ui.horizontal(|ui| {
        ui.spacing_mut().item_spacing.x = GAP;
        lefts.push(cell(ui, COLUMNS[0].1, |ui| {
            Swatch::new("Pen colour", shown_color(&pen_of(pen, fields))).show(ui);
        }));
        lefts.push(cell(ui, COLUMNS[1].1, |ui| {
            let name = fields.text("name").unwrap_or("").to_owned();
            let shown = TextField::new("Name", Bind::given(name)).id_salt(("pen-name", id.as_str())).show(ui);
            if let Some(typed) = shown.events.committed() {
                fields.set("name", FieldValue::Text(typed.clone()));
            }
        }));
        lefts.push(cell(ui, COLUMNS[2].1, |ui| {
            let hex = fields.text("color").unwrap_or("#26241f").to_owned();
            let picked = ui.push_id(("pen-well", id.as_str()), |ui| ColorPopover::new("Pen colour", Bind::given(PickedColor::rgb(crate::layer_form::hex(Some(&hex))))).show(ui)).inner;
            if let Some(color) = picked.events.value() {
                let to = color.color.to_hex();
                if to != hex && to.len() == 7 {
                    fields.set("color", FieldValue::Text(to));
                }
            }
            let shown = TextField::new("Hex", Bind::given(hex.clone())).id_salt(("pen-hex", id.as_str())).show(ui);
            if let Some(typed) = shown.events.committed()
                && let Some(to) = hex_of(typed)
            {
                fields.set("color", FieldValue::Text(to));
            }
        }));
        lefts.push(cell(ui, COLUMNS[3].1, |ui| number_cell(ui, fields, &id, "line_diameter_mm", (0.03, 10.0), 0.05, 2, false)));
        lefts.push(cell(ui, COLUMNS[4].1, |ui| number_cell(ui, fields, &id, "opacity", (0.05, 1.0), 0.05, 2, false)));
        lefts.push(cell(ui, COLUMNS[5].1, |ui| number_cell(ui, fields, &id, "barrel_diameter_mm", (1.0, 30.0), 0.5, 2, false)));
        lefts.push(cell(ui, COLUMNS[6].1, |ui| number_cell(ui, fields, &id, "pen_pos_down", (0.0, 100.0), 1.0, 0, true)));
        lefts.push(cell(ui, COLUMNS[7].1, |ui| number_cell(ui, fields, &id, "pen_pos_up", (0.0, 100.0), 1.0, 0, true)));
        lefts.push(cell(ui, COLUMNS[8].1, |ui| number_cell(ui, fields, &id, "pen_z_down", (0.0, 12.0), 0.1, 1, true)));
        lefts.push(cell(ui, COLUMNS[9].1, |ui| number_cell(ui, fields, &id, "pen_z_up", (0.0, 12.0), 0.1, 1, true)));
    });
    let rect = row.response.rect.expand2(egui::vec2(6.0, 2.0));
    if selected {
        let fill = ui.visuals().selection.bg_fill.gamma_multiply(0.45);
        ui.painter().set(band, egui::epaint::RectShape::filled(rect, 3.0, fill));
    }
    (rect, lefts)
}

/// Shows the Pens dialog while it is open: the machine's pens as a list, one row per pen with its parameters in the
/// row (Z1: "more like a list, kinda spreadsheety/databasey"), New, Duplicate and Delete under it.
pub fn show(ui: &mut Ui, scene: &mut Scene) {
    if std::mem::take(&mut scene.library.wanted) {
        scene.open_pens();
    }
    let Some(mut editor) = scene.library.editor.take() else { return };
    let ctx = ui.ctx().clone();
    let mut action: Option<&'static str> = None;
    let mut pick: Option<String> = None;
    let mut edits: Vec<Value> = Vec::new();
    let mut open = editor.open;
    let library = &scene.library;
    let writing = library.writing;
    let pressed = ctx.input(|i| if i.pointer.primary_pressed() { i.pointer.interact_pos() } else { None });
    let _ = Dialog::new("Pens")
        .opened(Bind::bound(&mut open))
        .close_on_enter(false)
        .initial_focus(Initial::Keep)
        .buttons([FooterButton::new("Close", DialogRole::Cancel)])
        .show(ui, |ui, _| {
            // The headings' line; each heading is painted over its column once the first row says where it is.
            // As narrow as can be: the rows, not the headings, set the dialog's width.
            let (head, _) = ui.allocate_exact_size(egui::vec2(1.0, 20.0), egui::Sense::hover());
            let mut lefts: Option<Vec<f32>> = None;
            ui.separator();
            if library.pens.is_empty() {
                Text::new("No pens yet: New pen makes one.").shade(Shade::Muted).show(ui);
            }
            for pen in &library.pens {
                let id = doc_pens::id(pen).to_owned();
                let shown = editor.row(pen).clone();
                let mut fields = fields_of(&shown);
                let selected = editor.selected.as_deref() == Some(id.as_str());
                let (rect, at) = pen_row(ui, &shown, &mut fields, selected);
                lefts.get_or_insert(at);
                if pressed.is_some_and(|at| rect.contains(at)) && !selected {
                    pick = Some(id.clone());
                }
                let edited = pen_of(&shown, &fields);
                if edited != shown {
                    edits.push(edited);
                }
            }
            // Without a pen the headings stand at the cells' own widths.
            let lefts = lefts.unwrap_or_else(|| COLUMNS.iter().scan(head.left(), |x, (_, w)| { let at = *x; *x += w + GAP; Some(at) }).collect());
            let (font, colour) = (egui::FontId::proportional(12.0), ui.visuals().weak_text_color());
            for ((title, _), x) in COLUMNS.iter().zip(lefts) {
                ui.painter().text(egui::pos2(x + 2.0, head.center().y), egui::Align2::LEFT_CENTER, *title, font.clone(), colour);
            }
            ui.add_space(8.0);
            ui.horizontal(|ui| {
                if crate::look::main_button("New pen").id_salt("pen-new").show(ui).clicked() {
                    action = Some("new");
                }
                if Button::new("Duplicate").id_salt("pen-duplicate").enabled(editor.selected.is_some()).show(ui).clicked() {
                    action = Some("duplicate");
                }
                let delete = if editor.confirm_delete { "Delete: click again" } else { "Delete" };
                if Button::new(delete).id_salt("pen-delete").enabled(editor.selected.is_some()).show(ui).clicked() {
                    action = Some("delete");
                }
            });
            if editor.confirm_delete {
                Text::new("Documents whose layers use this pen keep it in their own pens.").shade(Shade::Muted).show(ui);
            }
            let line = match (writing, library.last.as_str()) {
                (n, _) if n > 0 => "saving…".to_owned(),
                (_, "") => String::new(),
                (_, last) if last.starts_with("not saved") => last.to_owned(),
                _ => "saved".to_owned(),
            };
            if !line.is_empty() {
                ui.add_space(4.0);
                Text::new(line).shade(Shade::Faint).show(ui);
            }
        });
    editor.open = open;
    let wake = Scene::wake_fn(&ctx);
    for pen in edits {
        let id = doc_pens::id(&pen).to_owned();
        editor.unstored.insert(id.clone());
        editor.shown.insert(id.clone(), pen);
        editor.selected = Some(id);
        editor.confirm_delete = false;
    }
    if let Some(id) = pick {
        let pen = scene.library.get(&id).cloned();
        editor.select(pen.as_ref());
    }
    let held = editor.selected.as_deref().and_then(|id| scene.library.get(id)).map(|p| editor.row(p).clone());
    match action {
        Some("new") => {
            let pen = doc_pens::completed(&json!({ "id": axibridge_document::ops::random_id(), "name": "new pen" })).expect("a default pen");
            editor.select(Some(&pen));
            scene.library.write(Change::Upsert(pen), wake.clone());
        }
        Some("duplicate") => {
            if let Some(mut pen) = held {
                pen["id"] = json!(axibridge_document::ops::random_id());
                pen["name"] = json!(format!("{} copy", pen["name"].as_str().unwrap_or("pen")));
                editor.select(Some(&pen));
                scene.library.write(Change::Upsert(pen), wake.clone());
            }
        }
        Some("delete") if editor.confirm_delete => {
            if let Some(id) = editor.selected.clone() {
                scene.library.write(Change::Delete(id.clone()), wake.clone());
                editor.shown.remove(&id);
                editor.unstored.remove(&id);
                let next = scene.library.pens.iter().find(|p| doc_pens::id(p) != id).cloned();
                editor.select(next.as_ref());
            }
        }
        Some("delete") => editor.confirm_delete = true,
        _ => {}
    }
    // An edit is stored once the pointer is up: one write per gesture. Typed values reach the fields only when they
    // commit (Enter, Tab, a click away), so a field that keeps the focus after Enter does not hold the write back.
    if !ctx.input(|i| i.pointer.any_down()) {
        for id in std::mem::take(&mut editor.unstored) {
            let Some(pen) = editor.shown.get(&id).cloned() else { continue };
            match doc_pens::completed(&pen) {
                Ok(pen) => {
                    editor.shown.insert(id, pen.clone());
                    scene.library.write(Change::Upsert(pen), wake.clone());
                }
                Err(why) => {
                    // Not stored; the row goes back to the pen as the library has it.
                    scene.library.last = format!("not saved: {why}");
                    editor.shown.remove(&id);
                }
            }
        }
        // A stored row shows the library again once it holds what was stored.
        let pens = &scene.library.pens;
        editor.shown.retain(|id, pen| pens.iter().find(|p| doc_pens::id(p) == id).is_none_or(|p| p != pen));
    }
    if editor.open {
        scene.library.editor = Some(editor);
    }
}

// -- pen registration (the Plot dialog's pass list) ----------------------------------------------------------------
//
// The web app's holder calibration (`stores.py` `HolderCalibration`, `plotting.py` `pen_offsets`): the V-cradle holder
// seats every barrel on the vee's bisector, so a pen's nib sits off by one fixed vector per mm of barrel diameter.
// The engine moves each layer's paths by the negative of `vector × barrel` before plotting; a zero vector turns it
// off. The vector is measured with the web app's two-pen wizard, which plots a registration mark with each pen
// (`POST /api/calibration/holder/mark`, motion) and takes the calipered displacement (`.../compute`). This app shows
// what the engine will do and builds nothing that moves the machine; see `PENS-RESULTS.md` for what a native wizard
// would need.

/// The holder calibration in the engine's settings (`settings.holder_calibration`): `(dx, dy)` per mm of barrel.
pub fn calibration(settings: &Value) -> (f64, f64) {
    let cal = &settings["holder_calibration"];
    (cal["dx_per_mm"].as_f64().unwrap_or(0.0), cal["dy_per_mm"].as_f64().unwrap_or(0.0))
}

/// A pass's pen barrel and the offset its nib gets (none when calibration is off or unknown, or the pass has no pen).
pub fn pass_registration(calibration: Option<(f64, f64)>, pen: Option<&Value>) -> (Option<f64>, Option<(f64, f64)>) {
    let barrel = pen.and_then(|p| p.get("barrel_diameter_mm")).and_then(Value::as_f64);
    let offset = match (calibration, barrel) {
        (Some((dx, dy)), Some(b)) if dx != 0.0 || dy != 0.0 => Some(doc_pens::nib_offset(dx, dy, b)),
        _ => None,
    };
    (barrel, offset)
}

fn signed(v: f64) -> String {
    let text = format!("{v:+.2}");
    if text == "-0.00" { "+0.00".to_owned() } else { text }
}

/// The dialog's line on pen registration.
pub fn registration_line(calibration: Option<(f64, f64)>) -> String {
    match calibration {
        None => "Pen registration: the engine's holder calibration could not be read".to_owned(),
        Some((dx, dy)) if dx == 0.0 && dy == 0.0 => "Pen registration: off (holder calibration is zero); no pass is shifted".to_owned(),
        Some((dx, dy)) => format!(
            "Pen registration: on, nib offset {}, {} mm per mm of barrel; each pass is shifted against its pen's offset",
            signed(dx),
            signed(dy)
        ),
    }
}

/// A pass's part of its line: its barrel, and the shift the engine applies (the negative of the nib offset).
pub fn shift_text(calibration: Option<(f64, f64)>, barrel: Option<f64>, offset: Option<(f64, f64)>) -> String {
    match (barrel, offset) {
        (Some(b), Some((dx, dy))) => format!(" · barrel {} mm, shifted {}, {} mm", crate::layer_form::short(b, 2), signed(-dx), signed(-dy)),
        (Some(b), None) if calibration.is_some() => format!(" · barrel {} mm, not shifted", crate::layer_form::short(b, 2)),
        _ => String::new(),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::{BufRead as _, BufReader, Read as _, Write as _};

    #[test]
    fn registration_reads_the_settings_and_shifts_against_the_offset() {
        let on = json!({ "holder_calibration": { "dx_per_mm": 0.02, "dy_per_mm": -0.01 } });
        let off = json!({ "holder_calibration": { "dx_per_mm": 0.0, "dy_per_mm": 0.0 } });
        let red = pen("red", "#c03030");
        let cal = Some(calibration(&on));
        assert_eq!(pass_registration(cal, Some(&red)), (Some(10.0), Some((0.2, -0.1))));
        assert_eq!(shift_text(cal, Some(10.0), Some((0.2, -0.1))), " · barrel 10 mm, shifted -0.20, +0.10 mm");
        assert_eq!(pass_registration(Some(calibration(&off)), Some(&red)), (Some(10.0), None));
        assert_eq!(shift_text(Some((0.0, 0.0)), Some(10.0), None), " · barrel 10 mm, not shifted");
        assert_eq!(pass_registration(cal, None), (None, None));
        assert!(registration_line(Some((0.0, 0.0))).contains("off"));
        assert!(registration_line(cal).contains("on, nib offset +0.02, -0.01 mm"));
        assert_eq!(calibration(&json!({})), (0.0, 0.0));
    }
    use std::sync::Mutex;

    fn pen(id: &str, color: &str) -> Value {
        doc_pens::completed(&json!({ "id": id, "name": id, "color": color })).unwrap()
    }

    fn temp(name: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!("axn-pens-{name}-{}-{}", std::process::id(), axibridge_document::ops::random_id()));
        std::fs::create_dir_all(&dir).unwrap();
        dir.join("pens.json")
    }

    /// A stand-in for the Python engine's pen routes with its store's behaviour: the library read from the file at
    /// start, kept in memory, the whole file rewritten on each change (`stores.py` `PenLibrary`).
    fn fake_engine(path: PathBuf) -> (u16, Arc<Mutex<Vec<Value>>>) {
        let listener = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let port = listener.local_addr().unwrap().port();
        let memory = Arc::new(Mutex::new(axibridge_document::import::read_pen_library(&path)));
        let held = memory.clone();
        std::thread::spawn(move || {
            for conn in listener.incoming() {
                let Ok(mut conn) = conn else { continue };
                let mut reader = BufReader::new(conn.try_clone().unwrap());
                let mut first = String::new();
                reader.read_line(&mut first).unwrap();
                let mut length = 0;
                loop {
                    let mut line = String::new();
                    if reader.read_line(&mut line).unwrap_or(0) == 0 || line == "\r\n" {
                        break;
                    }
                    if let Some(n) = line.to_ascii_lowercase().strip_prefix("content-length:") {
                        length = n.trim().parse().unwrap_or(0);
                    }
                }
                let mut body = vec![0; length];
                reader.read_exact(&mut body).unwrap();
                let mut parts = first.split_whitespace();
                let (method, target) = (parts.next().unwrap_or(""), parts.next().unwrap_or(""));
                let mut lib = memory.lock().unwrap();
                let answer = match (method, target) {
                    ("GET", "/api/state") => json!({ "machine": {} }),
                    ("GET", "/api/pens") => json!(*lib),
                    ("POST", "/api/pens") => {
                        let pen: Value = serde_json::from_slice(&body).unwrap();
                        *lib = doc_pens::applied(lib.clone(), &Change::Upsert(pen.clone()));
                        std::fs::write(&path, doc_pens::file_text(&lib)).unwrap();
                        pen
                    }
                    ("DELETE", t) if t.starts_with("/api/pens/") => {
                        let id = t.trim_start_matches("/api/pens/").to_owned();
                        *lib = doc_pens::applied(lib.clone(), &Change::Delete(id.clone()));
                        std::fs::write(&path, doc_pens::file_text(&lib)).unwrap();
                        json!({ "deleted": id })
                    }
                    _ => json!({}),
                };
                drop(lib);
                let text = answer.to_string();
                let _ = write!(conn, "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{text}", text.len());
            }
        });
        (port, held)
    }

    fn free_port() -> u16 {
        std::net::TcpListener::bind("127.0.0.1:0").unwrap().local_addr().unwrap().port()
    }

    #[test]
    fn with_no_engine_the_file_is_written_and_the_watcher_sees_an_outside_change() {
        let path = temp("file");
        let port = free_port();
        let done = store(&path, port, &Change::Upsert(pen("a", "#2050c0"))).unwrap();
        assert!(done.starts_with("written to"), "{done}");
        let mut lib = Library::new(path.clone());
        assert_eq!(lib.pens.len(), 1);
        // The web app (or anyone) rewrites the file: the next look re-reads it.
        std::thread::sleep(Duration::from_millis(20));
        let list = doc_pens::applied(lib.pens.clone(), &Change::Upsert(pen("b", "#c02050")));
        std::fs::write(&path, doc_pens::file_text(&list)).unwrap();
        lib.checked = Instant::now() - WATCH_EVERY;
        assert!(lib.tick());
        assert_eq!(lib.pens.iter().map(|p| doc_pens::id(p)).collect::<Vec<_>>(), ["a", "b"]);
        lib.checked = Instant::now() - WATCH_EVERY;
        assert!(!lib.tick(), "an unchanged file is not a change");
        // Bounds are refused before anything is written.
        assert!(store(&path, port, &Change::Upsert(json!({ "id": "c", "barrel_diameter_mm": 40.0 }))).is_err());
        assert_eq!(axibridge_document::import::read_pen_library(&path).len(), 2);
    }

    #[test]
    fn with_an_engine_the_change_goes_through_it_and_its_memory_and_the_file_agree() {
        let path = temp("engine");
        std::fs::write(&path, doc_pens::file_text(&[pen("a", "#2050c0")])).unwrap();
        let (port, memory) = fake_engine(path.clone());
        let done = store(&path, port, &Change::Upsert(pen("b", "#c02050"))).unwrap();
        assert!(done.starts_with("saved through the engine"), "{done}");
        let mut changed = pen("a", "#000000");
        changed["line_diameter_mm"] = json!(1.5);
        store(&path, port, &Change::Upsert(changed.clone())).unwrap();
        store(&path, port, &Change::Delete("b".into())).unwrap();
        let file = axibridge_document::import::read_pen_library(&path);
        assert_eq!(file, vec![changed.clone()]);
        assert_eq!(*memory.lock().unwrap(), file, "the engine's memory is the file");
        // Why not the file beside a running engine: its next change rewrites the file from its memory.
        doc_pens::write_change(&path, &Change::Upsert(pen("beside", "#00ff00"))).unwrap();
        // ... and this app then refuses to go through an engine whose library is no longer the file.
        let refused = store(&path, port, &Change::Upsert(pen("c", "#123456"))).unwrap_err();
        assert!(refused.contains("different pen library"), "{refused}");
        // The engine's own next change (a web app edit) rewrites the file from its memory: the pen written beside
        // it is gone.
        agent().post(&format!("http://127.0.0.1:{port}/api/pens")).send_json(pen("d", "#654321")).unwrap();
        let file = axibridge_document::import::read_pen_library(&path);
        assert!(!file.iter().any(|p| doc_pens::id(p) == "beside"));
        assert_eq!(file.iter().map(|p| doc_pens::id(p)).collect::<Vec<_>>(), ["a", "d"]);
    }

    #[test]
    fn an_engine_with_another_library_is_refused_and_nothing_is_written() {
        let ours = temp("ours");
        let theirs = temp("theirs");
        std::fs::write(&theirs, doc_pens::file_text(&[pen("real", "#2050c0")])).unwrap();
        let (port, memory) = fake_engine(theirs.clone());
        let refused = store(&ours, port, &Change::Upsert(pen("test", "#c02050"))).unwrap_err();
        assert!(refused.contains("different pen library"), "{refused}");
        assert!(!ours.exists());
        assert_eq!(memory.lock().unwrap().len(), 1, "the other library is untouched");
    }

    #[test]
    fn the_editor_round_trips_every_field_and_reads_hex() {
        let mut p = pen("a", "#2050c0");
        p["pen_pos_down"] = json!(30.0);
        let fields = fields_of(&p);
        assert_eq!(pen_of(&p, &fields), p);
        let mut fields = fields;
        fields.remove("pen_pos_down");
        fields.set("pen_pos_up", FieldValue::Number(70.0));
        fields.set("name", FieldValue::Text("  ".into()));
        let edited = pen_of(&p, &fields);
        assert_eq!(edited["pen_pos_down"], Value::Null);
        assert_eq!(edited["pen_pos_up"], json!(70.0));
        assert_eq!(edited["name"], json!("unnamed pen"));
        // The Z heights (mm, optional) follow the same way: set, cleared to null, and bounded 0..12.
        let mut z = p.clone();
        z["pen_z_down"] = json!(2.5);
        let mut zf = fields_of(&z);
        assert_eq!(pen_of(&z, &zf), z);
        assert_eq!(zf.number("pen_z_down"), Some(2.5));
        zf.set("pen_z_up", FieldValue::Number(7.5));
        zf.remove("pen_z_down");
        let zed = pen_of(&z, &zf);
        assert_eq!(zed["pen_z_down"], Value::Null);
        assert_eq!(zed["pen_z_up"], json!(7.5));
        assert_eq!(summary(&zed), "line 0.4 mm · barrel 10 mm · down 30 · Z up 7.5 mm");
        for k in ["pen_z_down", "pen_z_up"] {
            assert!(doc_pens::completed(&json!({ "id": "p", k: -0.1 })).is_err(), "{k} below 0");
            assert!(doc_pens::completed(&json!({ "id": "p", k: 12.1 })).is_err(), "{k} above 12");
            assert!(doc_pens::completed(&json!({ "id": "p", k: 12.0 })).is_ok(), "{k} = 12");
            assert!(doc_pens::completed(&json!({ "id": "p", k: null })).is_ok(), "{k} = null");
        }
        assert_eq!(hex_of("#C02050").as_deref(), Some("#c02050"));
        assert_eq!(hex_of("abc").as_deref(), Some("#aabbcc"));
        assert_eq!(hex_of("#c0205080"), None);
        assert_eq!(hex_of("red"), None);
        assert_eq!(summary(&edited), "line 0.4 mm · barrel 10 mm · up 70");
    }
}
