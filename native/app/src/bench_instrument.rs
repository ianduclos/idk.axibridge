//! An instrument of its own inside the generic bench: what a generator needs beyond its schema's rows (the Mosca
//! recording browser and its transport, Second Reading's interventions and branches). The bench shell
//! (`bench.rs`) keeps everything it does for every generator: the drawing on its own thread (Rust or the Python
//! door), the strip of tries, the veil and badge while a drawing is made, Keep as one undo step, Close. An instrument
//! adds a part at the top of the column, may draw and take the pointer on the paper, may replace the time axis's
//! transport with a band of its own under the paper, and may shape Keep's request.
//!
//! An instrument edits the recipe by answering [`Asked`]: `Edited` changes the current try in place (its thumbnail
//! follows), `Jump` makes a new try, as the bench's own controls do. The bench calls it each pass with [`At`], the
//! state it can read.

use egui::{Rect, Ui};
use serde_json::Value;
use std::thread::ThreadId;

/// What an instrument asks of the bench.
pub enum Asked {
    Nothing,
    /// The current try changes in place.
    Edited(Value),
    /// A new try (a jump).
    Jump(Value),
    /// Draw the recipe now, even though [`Instrument::ready`] held it back (Linedraw's Redraw with automatic redraw off).
    Redraw,
}

/// What the bench shows now.
pub struct At<'a> {
    /// The recipe the controls show (the full params).
    pub recipe: &'a Value,
    /// The drawing on the paper is this recipe's and nothing is being drawn.
    pub landed: bool,
    /// A drawing is being made.
    pub waiting: bool,
    /// The drawing on the paper, as strokes on the bed (an instrument may count or measure it).
    pub strokes: Option<&'a [Vec<[f64; 2]>]>,
}

pub trait Instrument {
    /// The column's own part, above the schema's rows.
    fn column(&mut self, ui: &mut Ui, at: &At) -> Asked;
    /// The column's part under the schema's rows (Linedraw's components and guides, after its Image, Drawing and
    /// Shading groups, in the web bench's order).
    fn column_after(&mut self, _ui: &mut Ui, _at: &At) -> Asked {
        Asked::Nothing
    }
    /// On the paper under the drawing, before it is painted (Linedraw: the source image).
    fn underlay(&mut self, _ui: &mut Ui, _paper: Rect, _at: &At) {}
    /// Edit › Undo and Redo while the bench is open: `Some` when the instrument keeps its own history (Linedraw's
    /// guides), so the document's is not touched; `None` leaves them to the document, as before.
    fn undo(&mut self, _at: &At) -> Option<Asked> {
        None
    }
    fn redo(&mut self, _at: &At) -> Option<Asked> {
        None
    }
    /// Edit › Delete (Delete, Backspace) while the bench is open: `Some` when the instrument took it (a guide removed).
    fn delete(&mut self, _at: &At) -> Option<Asked> {
        None
    }
    /// On the paper over the drawing: pointer input and overlays (`paper` is the bed, 300 × 218 mm).
    fn stage(&mut self, _ui: &mut Ui, _paper: Rect, _at: &At) -> Asked {
        Asked::Nothing
    }
    /// The height of the band under the paper this instrument draws instead of the time axis's transport (0: none).
    fn band_height(&self) -> f32 {
        0.0
    }
    fn band(&mut self, _ui: &mut Ui, _rect: Rect, _at: &At) -> Asked {
        Asked::Nothing
    }
    /// Each pass before anything is drawn (play, an answer of its own thread).
    fn tick(&mut self, _ctx: &egui::Context, _at: &At) -> Asked {
        Asked::Nothing
    }
    /// Whether the schema's rows show under the instrument (false: it shows all its generator needs).
    fn rows(&self) -> bool {
        true
    }
    /// Whether `recipe` can be drawn at all (Mosca: a recording chosen); the bench asks for nothing until it can.
    fn ready(&self, _recipe: &Value) -> bool {
        true
    }
    /// Whether the seed buttons and Surprise apply (none: as the schema says).
    fn seeded(&self) -> Option<bool> {
        None
    }
    /// Why Keep is off now, beyond the bench's own reasons (a recording not chosen, a stroke being drawn).
    fn keep_blocked(&self, _at: &At) -> Option<String> {
        None
    }
    /// Keep's request body, when the instrument's keep carries more than module and params (Mosca: its recording).
    fn keep_body(&self, _module: &str, _recipe: &Value) -> Option<Value> {
        None
    }
    /// A task of its own pending (reading the recordings, preparing one): its label, its seconds, the thread whose
    /// Python request it is.
    fn task(&self) -> Option<(String, f64, Option<ThreadId>)> {
        None
    }
    /// Cancel or Escape: stops what the instrument has pending (a task, a stroke being drawn); whether it had any.
    fn cancel(&mut self) -> bool {
        false
    }
    /// The status line, when the instrument says more than the bench's readout.
    fn readout(&self, _at: &At, _base: &str) -> Option<String> {
        None
    }
    /// What `ui.inspect`'s `workbench.instrument` reports.
    fn report(&self, at: &At) -> Value;
}

/// The instrument of `module`, on a kept layer's `params` or a new bench.
pub fn for_module(module: &str, params: Option<&Value>, recipe: &Value) -> Option<Box<dyn Instrument>> {
    match module {
        "mosca" => Some(Box::new(super::mosca::Mosca::new(recipe))),
        "second_reading" => Some(Box::new(super::second_reading::SecondReading::new(recipe, params.is_some()))),
        "linedraw" | "linedraw_v3" => Some(Box::new(super::linedraw::Linedraw::new(module, recipe))),
        _ => None,
    }
}
