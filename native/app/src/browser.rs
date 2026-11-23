//! New Layer (Z3, one catalogue): New Layer opens the Module Library's generator browser as its catalogue, with
//! pictures, stars and presets, the drawn kinds (Pen, Freehand, Shape) at its top and the search field focused, so
//! typing, the arrows and Enter add a layer (`library.rs`). The + of the Layers footer makes an empty drawing layer at
//! once; a second button there opens the catalogue (`layers.rs`).

use crate::Scene;

impl Scene {
    /// New Layer…: the catalogue, on its generators, the search field focused. Document mode starts the Python door
    /// behind it, for the generators only Python has.
    pub fn open_browser(&mut self) {
        if matches!(self.worker, crate::backend::Backend::Document(_)) {
            axibridge_document::door::start();
        }
        self.modlib_new_layer = true;
        self.modlib.wanted = Some(axibridge_document::library::SOURCE);
    }

    /// The + of the Layers footer: an empty drawing layer at once, selected, with Draw taken (one undo step).
    pub fn new_empty_layer(&mut self) {
        self.new_drawn_layer("Freehand");
    }
}

impl Scene {
    /// New Layer > Pen, Freehand or Shape: an empty layer of that kind (one undo step), selected, and its tool taken
    /// (Pen, Draw, Rectangle), so the next press on the paper draws into it. A layer never drawn into stays empty;
    /// Delete removes it.
    pub fn new_drawn_layer(&mut self, label: &str) {
        let (module, params, tool) = match label {
            "Pen" => ("pen", serde_json::json!({"subpaths": []}), crate::pen::Tool::Pen),
            "Freehand" => ("drawing", serde_json::json!({"strokes": []}), crate::pen::Tool::Draw),
            _ => ("shape", serde_json::json!({"ops": []}), crate::pen::Tool::Shape(crate::pen::ShapeKind::Rect)),
        };
        self.call("POST", "/api/layers/generate", serde_json::json!({"module": module, "params": params}), "empty layer", crate::server::Pick::Layer);
        self.set_tool(tool);
        self.status = format!("a new empty {label} layer: draw on the paper into it (Delete removes it)");
    }
}
