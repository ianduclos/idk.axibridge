//! The plotting handoff (DOCUMENT.md section G, stage 5): what the document hands the Python
//! engine to plot, in the wire format of `axibridge/plot_handover.py`
//! (`docs/reviews/plot-handoff-2026-11-22.md`): the request body of `POST /api/plan/document`
//! and `POST /api/plot/document`.
//!
//! * [`encode_geometry`]: one layer's resolved paths as standard padded base64 of the paths
//!   encoding (`axibridge_engine::io::write_paths`, the twin of `door.encode_paths`): `u64`
//!   count, then per path `u8 filled`, `u64 n`, `n x (f64 x, f64 y)`, little endian, raw
//!   IEEE-754 bits. The Python decoder takes the coordinates bit for bit.
//! * [`request`]: the body for the open document: every layer in drawing order (bottom first)
//!   with its id, name, pen and visibility, the geometry of each layer the drawing holds, the
//!   document's `pens_used`, `plot_options`, `backend_params`, `guide` and `view`, and the target.
//!
//! The drawing given must be the EXACT resolved drawing of the state given (never the fast one):
//! [`crate::host::Published::exact_current`] is the one to take.
//!
//! Python skips a layer it has no geometry for and a hidden one, numbers the plotted layers by
//! their position in `layers` (hidden ones included), and its `pass_order` asks for geometry
//! that is non-empty. Every layer of the state is therefore sent, in order, and a layer gets a
//! geometry exactly when the resolved drawing has an entry for it (an empty entry, a region or a
//! layer that does not draw, is sent empty, as `Session.resolved()` has it), so the document
//! Python builds is the one `Session.plot_document()` builds on the same project.

use std::collections::HashMap;

use axibridge_engine::Path;
use serde_json::{json, Value};

use crate::model::{get_str, id_of, State};
use crate::resolve::Drawing;

const ALPHABET: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

/// RFC 4648 standard base64, padded, no line breaks.
pub fn base64(bytes: &[u8]) -> String {
    let mut out = String::with_capacity(bytes.len().div_ceil(3) * 4);
    for chunk in bytes.chunks(3) {
        let b = [chunk[0], *chunk.get(1).unwrap_or(&0), *chunk.get(2).unwrap_or(&0)];
        let n = (u32::from(b[0]) << 16) | (u32::from(b[1]) << 8) | u32::from(b[2]);
        out.push(ALPHABET[(n >> 18) as usize & 63] as char);
        out.push(ALPHABET[(n >> 12) as usize & 63] as char);
        out.push(if chunk.len() > 1 { ALPHABET[(n >> 6) as usize & 63] as char } else { '=' });
        out.push(if chunk.len() > 2 { ALPHABET[n as usize & 63] as char } else { '=' });
    }
    out
}

/// The paths encoding of `paths`, as bytes. A path with no points is left out: the decoder
/// refuses one, and a pointless path draws nothing.
pub fn geometry_bytes(paths: &[Path]) -> Vec<u8> {
    let kept: Vec<Path>;
    let paths = if paths.iter().any(|p| p.points.is_empty()) {
        kept = paths.iter().filter(|p| !p.points.is_empty()).cloned().collect();
        &kept[..]
    } else {
        paths
    };
    let mut out = Vec::with_capacity(8 + paths.iter().map(|p| 9 + 16 * p.points.len()).sum::<usize>());
    axibridge_engine::io::write_paths(&mut out, paths);
    out
}

/// One layer's `geometry` field: base64 of [`geometry_bytes`].
pub fn encode_geometry(paths: &[Path]) -> String {
    base64(&geometry_bytes(paths))
}

/// The request body for `target` ("all", a layer id, or "pen:<pen id>") from `state` and its
/// exact resolved `drawing`.
pub fn request(state: &State, drawing: &Drawing, target: &str) -> Value {
    let by_id: HashMap<&str, &std::sync::Arc<Vec<Path>>> = drawing.layers.iter().map(|(id, p)| (id.as_str(), p)).collect();
    let layers: Vec<Value> = state
        .layers
        .iter()
        .map(|l| {
            let id = id_of(l);
            json!({
                "id": id,
                "name": get_str(l, "name").unwrap_or("layer"),
                "pen_id": l.get("pen_id").cloned().unwrap_or(Value::Null),
                "visible": crate::groups::visible(state, l).unwrap_or(false),
                "geometry": by_id.get(id).map(|paths| encode_geometry(paths)),
            })
        })
        .collect();
    let meta = |k: &str, default: Value| state.meta.get(k).cloned().filter(|v| !v.is_null()).unwrap_or(default);
    json!({
        "name": get_str(&state.meta, "name").unwrap_or("untitled"),
        "layers": layers,
        "pens_used": meta("pens_used", json!({})),
        "plot_options": meta("plot_options", json!({})),
        "backend_params": meta("backend_params", json!({})),
        "guide": meta("guide", Value::Null),
        "view": state.view(),
        "bed": crate::model::bed_json(state.bed()),
        "target": target,
    })
}

/// The pens a plot of `state` needs, by id, from its `pens_used` with the machine `library`
/// over it (`Session.pens()`): for naming the passes before the engine answers.
pub fn pens(state: &State, library: &[Value]) -> HashMap<String, Value> {
    let mut out: HashMap<String, Value> = HashMap::new();
    for (id, p) in state.meta.get("pens_used").and_then(Value::as_object).into_iter().flatten() {
        out.insert(id.clone(), p.clone());
    }
    for p in library {
        if let Some(id) = p.get("id").and_then(Value::as_str) {
            out.insert(id.to_owned(), p.clone());
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::model::State;
    use crate::Document;
    use axibridge_engine::compose::{ResolveOptions, Resolver};
    use axibridge_engine::context::Exactness;
    use std::io::Write as _;
    use std::process::{Command, Stdio};

    #[test]
    fn base64_matches_rfc_4648() {
        for (raw, want) in [("", ""), ("f", "Zg=="), ("fo", "Zm8="), ("foo", "Zm9v"), ("foob", "Zm9vYg=="), ("fooba", "Zm9vYmE="), ("foobar", "Zm9vYmFy")] {
            assert_eq!(base64(raw.as_bytes()), want);
        }
        assert_eq!(base64(&[0xff, 0xfe, 0xfd]), "//79");
    }

    #[test]
    fn the_bytes_are_the_paths_encoding() {
        let paths = vec![Path { points: vec![(1.0, 2.0)], filled: true }, Path { points: vec![], filled: false }];
        let b = geometry_bytes(&paths);
        // the empty path is left out
        assert_eq!(b.len(), 8 + 9 + 16);
        assert_eq!(u64::from_le_bytes(b[0..8].try_into().unwrap()), 1);
        assert_eq!(b[8], 1);
        assert_eq!(u64::from_le_bytes(b[9..17].try_into().unwrap()), 1);
        assert_eq!(f64::from_le_bytes(b[17..25].try_into().unwrap()).to_bits(), 1.0f64.to_bits());
        assert_eq!(f64::from_le_bytes(b[25..33].try_into().unwrap()).to_bits(), 2.0f64.to_bits());
        assert_eq!(encode_geometry(&[]), base64(&[0u8; 8]));
    }

    fn repo() -> std::path::PathBuf {
        std::path::PathBuf::from(concat!(env!("CARGO_MANIFEST_DIR"), "/../.."))
    }

    /// Runs `script` with the checkout's Python on `input` (stdin), in an isolated config dir;
    /// `None` when the checkout has no `.venv`.
    fn python(script: &str, input: &str) -> Option<String> {
        let py = repo().join(".venv/bin/python");
        if !py.is_file() {
            eprintln!("no .venv: skipped");
            return None;
        }
        let config = std::env::temp_dir().join(format!("axdoc-plot-test-{}", std::process::id()));
        let _ = std::fs::create_dir_all(&config);
        let mut child = Command::new(py)
            .args(["-c", script])
            .current_dir(repo())
            .env("AXIBRIDGE_CONFIG_DIR", &config)
            .env("AXIBRIDGE_NO_AUTOCONNECT", "1")
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .spawn()
            .expect("python");
        child.stdin.take().unwrap().write_all(input.as_bytes()).unwrap();
        let out = child.wait_with_output().unwrap();
        assert!(out.status.success(), "python failed: {}", String::from_utf8_lossy(&out.stderr));
        Some(String::from_utf8(out.stdout).unwrap())
    }

    /// The Rust encoder against `axibridge.plot_handover.decode_geometry`, bit for bit, both ways:
    /// every coordinate Python decodes has the bits Rust sent, and Python's own encoder of what it
    /// decoded gives the very same text.
    #[test]
    fn python_decodes_the_rust_bytes_bit_for_bit() {
        let tricky = [
            0.1 + 0.2,
            1.0 / 3.0,
            std::f64::consts::PI,
            f64::from_bits(1), // the smallest subnormal
            299.99999999999994,
            -0.0,
            -3.8e-14,
            300.00000000000006,
            f64::MAX,
            f64::MIN_POSITIVE,
            123456.789e-300,
        ];
        let mut paths = Vec::new();
        for (i, chunk) in tricky.chunks(3).enumerate() {
            let points: Vec<(f64, f64)> = chunk.iter().map(|&x| (x, -x * 0.5)).collect();
            paths.push(Path { points, filled: i % 2 == 1 });
        }
        paths.push(Path { points: vec![(7.0, 8.0)], filled: false });
        let text = encode_geometry(&paths);
        let script = r#"
import sys, json, struct
from axibridge.plot_handover import decode_geometry, encode_geometry
t = sys.stdin.read().strip()
ps = decode_geometry(t)
bits = lambda v: struct.unpack('<Q', struct.pack('<d', v))[0]
print(json.dumps({'paths': [{'filled': p.filled, 'bits': [[bits(x), bits(y)] for x, y in p.points]} for p in ps], 'again': encode_geometry(ps)}))
"#;
        let Some(out) = python(script, &text) else { return };
        let v: Value = serde_json::from_str(out.trim()).unwrap();
        let got = v["paths"].as_array().unwrap();
        assert_eq!(got.len(), paths.len());
        for (p, g) in paths.iter().zip(got) {
            assert_eq!(g["filled"].as_bool().unwrap(), p.filled);
            let bits = g["bits"].as_array().unwrap();
            assert_eq!(bits.len(), p.points.len());
            for (&(x, y), b) in p.points.iter().zip(bits) {
                assert_eq!(b[0].as_u64().unwrap(), x.to_bits(), "x {x:e}");
                assert_eq!(b[1].as_u64().unwrap(), y.to_bits(), "y {y:e}");
            }
        }
        assert_eq!(v["again"].as_str().unwrap(), text, "Python's encoder of the decoded paths gives the same text");
    }

    fn obj(v: Value) -> crate::model::Obj {
        v.as_object().cloned().unwrap()
    }

    fn corner(x: f64, y: f64) -> Value {
        json!({"x": x, "y": y, "in_handle": null, "out_handle": null, "join": "corner"})
    }

    /// A document of three pen layers, two pens and a hidden layer, resolved exactly.
    fn three_layers() -> (Document, Drawing) {
        let mut d = Document::new(State::from_python_json(&json!({"name": "handover"})).unwrap());
        let mut ids = Vec::new();
        for (x, y) in [(20.0, 20.0), (60.0, 40.0), (100.0, 80.0)] {
            let sub = json!({"anchors": [corner(x, y), corner(x + 30.0, y), corner(x + 30.0, y + 25.0)], "closed": false});
            let added = d.add_generator_layer("pen", &obj(json!({"subpaths": [sub]}))).unwrap();
            ids.push(added.select.unwrap()[0].clone());
        }
        d.update_project(&obj(json!({"plot_options": {"sort": false, "merge": false, "reloop": false}}))).unwrap();
        let mut state = d.state().clone();
        let mut meta = (*state.meta).clone();
        meta.insert("pens_used".into(), json!({
            "red": {"id": "red", "name": "Red", "color": "#c03030", "barrel_diameter_mm": 9.0, "line_diameter_mm": 0.3, "opacity": 1.0, "pen_pos_down": 30.0, "pen_pos_up": 60.0},
            "blue": {"id": "blue", "name": "Blue", "color": "#3030c0", "barrel_diameter_mm": 11.0, "line_diameter_mm": 0.5, "opacity": 1.0, "pen_pos_down": null, "pen_pos_up": null}
        }));
        state.meta = std::sync::Arc::new(meta);
        state.layer_mut(0).insert("pen_id".into(), json!("blue"));
        state.layer_mut(1).insert("pen_id".into(), json!("red"));
        state.layer_mut(1).insert("visible".into(), json!(false));
        state.layer_mut(2).insert("pen_id".into(), json!("blue"));
        let d = Document::new(state);
        let mut resolver = Resolver::new(ResolveOptions::fast()).unwrap();
        resolver.opts.exactness = Exactness::Exact;
        let drawing = crate::resolve::resolve(d.state(), &[], &[], &mut resolver, None).unwrap().unwrap();
        (d, drawing)
    }

    #[test]
    fn the_request_lists_every_layer_in_drawing_order() {
        let (d, drawing) = three_layers();
        let r = request(d.state(), &drawing, "all");
        let layers = r["layers"].as_array().unwrap();
        assert_eq!(layers.len(), 3);
        for (l, s) in layers.iter().zip(&d.state().layers) {
            assert_eq!(l["id"].as_str().unwrap(), id_of(s));
        }
        assert_eq!(layers[1]["visible"], json!(false));
        assert!(layers[1]["geometry"].is_null(), "a hidden layer has no resolved geometry");
        assert!(layers[0]["geometry"].is_string() && layers[2]["geometry"].is_string());
        assert_eq!(r["pens_used"]["red"]["pen_pos_down"], json!(30.0));
        assert_eq!(r["plot_options"]["sort"], json!(false));
        assert_eq!(r["view"], json!("portrait"));
        assert!(r["guide"].is_object());
        assert_eq!(r["bed"], json!({"width": 300.0, "height": 218.0}));
    }

    /// The body is accepted by the Python models, and the plot document Python builds from it
    /// holds exactly the Rust drawing's coordinates (sort, merge and reloop off; no holder
    /// calibration, so no offsets), for every target.
    #[test]
    fn python_accepts_the_request_and_plots_the_rust_coordinates() {
        let (d, drawing) = three_layers();
        let bodies: Vec<Value> = ["all", "pen:blue", "pen:red"].iter().map(|t| request(d.state(), &drawing, t)).collect();
        let script = r#"
import sys, json, struct
from axibridge.plot_handover import PlotHandover, Handover
bits = lambda v: struct.unpack('<Q', struct.pack('<d', v))[0]
out = []
for body in json.load(sys.stdin):
    h = Handover(PlotHandover.model_validate(body))
    doc = h.document()
    out.append({'target': h.target, 'passes': h.passes(), 'layers': [{'id': l.id, 'name': l.name, 'points': [[bits(x), bits(y)] for p in l.paths for x, y in p.points]} for l in doc.layers]})
print(json.dumps(out))
"#;
        let Some(out) = python(script, &serde_json::to_string(&bodies).unwrap()) else { return };
        let v: Value = serde_json::from_str(out.trim()).unwrap();
        let by_id: HashMap<&str, &std::sync::Arc<Vec<Path>>> = drawing.layers.iter().map(|(id, p)| (id.as_str(), p)).collect();
        let rust_bits = |i: usize| -> Vec<Value> {
            by_id[id_of(&d.state().layers[i])].iter().flat_map(|p| p.points.iter().map(|&(x, y)| json!([x.to_bits(), y.to_bits()]))).collect()
        };
        let all = &v[0];
        // pass order: blue (layer 1) first, red is hidden; layers numbered by position (1 and 3)
        assert_eq!(all["passes"].as_array().unwrap().iter().map(|p| p["target"].as_str().unwrap()).collect::<Vec<_>>(), vec!["pen:blue"]);
        let plotted = all["layers"].as_array().unwrap();
        assert_eq!(plotted.iter().map(|l| l["id"].as_i64().unwrap()).collect::<Vec<_>>(), vec![1, 3]);
        assert_eq!(plotted[0]["points"].as_array().unwrap(), &rust_bits(0));
        assert_eq!(plotted[1]["points"].as_array().unwrap(), &rust_bits(2));
        assert_eq!(v[1]["layers"].as_array().unwrap().len(), 2, "the blue pass is layers 1 and 3");
        assert_eq!(v[2]["layers"].as_array().unwrap().len(), 0, "the red pass has only a hidden layer");
    }
}
