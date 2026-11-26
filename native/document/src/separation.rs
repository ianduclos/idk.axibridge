//! Colour separation (`Session.add_separation_stack`, `docs/plans/channel-separation.md`): one image into N plates,
//! one ordinary generator layer each, a pen each, in one undo step. A plate is `{name, generator?, params, pen_id?}`:
//! a params override merged over the base params (`{"channel": "c"}` for an ink plate, `{"tone_from", "tone_to"}`
//! for a tone band), optionally with its own generator (params carried across keep only the fields that generator
//! declares). Everything is generated before anything changes; a plate whose generator only Python has goes through
//! the door, as a new layer of that generator would. Misregistration nudges each plate's placement by up to the
//! given millimetres, seeded per (seed, plate) exactly as Python's `random.Random(f"misregistration:{seed}:{i}")`.
//!
//! A child module of `ops`, so it reaches the document's private parts without widening them.

use super::*;
use crate::door::{self, GenOptions};

/// `SeparateBody`'s bounds (the route validates them; the operation does too, so an agent gets the same refusal).
const MAX_PLATES: usize = 8;
const MAX_SLOP_MM: f64 = 3.0;
const MAX_SEED: i64 = 9999;

/// The plate sets the web app's Separate row offers (`compose.js` `SEPARATION_MODES`, `TONE_BANDS`): name, params.
pub fn mode_plates(mode: &str) -> Option<Vec<(&'static str, Value)>> {
    let ch = |list: &[(&'static str, &str)]| list.iter().map(|(n, c)| (*n, json!({ "channel": c }))).collect();
    Some(match mode {
        "cmyk" => ch(&[("yellow", "y"), ("magenta", "m"), ("cyan", "c"), ("black", "k")]),
        "cmy" => ch(&[("yellow", "y"), ("magenta", "m"), ("cyan", "c")]),
        "rgb" => ch(&[("red", "r"), ("green", "g"), ("blue", "b")]),
        "hsl" => ch(&[("hue", "h"), ("saturation", "s"), ("lightness", "l")]),
        "tone" => vec![
            ("lights", json!({"tone_from": 0, "tone_to": 0.34})),
            ("mids", json!({"tone_from": 0.34, "tone_to": 0.67})),
            ("darks", json!({"tone_from": 0.67, "tone_to": 1})),
        ],
        _ => return None,
    })
}

/// Python's `repr(str)` for a label (single quotes unless the text holds one and no double quote).
fn py_repr(s: &str) -> String {
    if s.contains('\'') && !s.contains('"') {
        format!("\"{s}\"")
    } else {
        format!("'{}'", s.replace('\\', "\\\\").replace('\'', "\\'"))
    }
}

/// `Session._misregister(transform, amount_mm, seed, index)`.
pub fn misregister(t: Affine, amount_mm: f64, seed: i64, index: usize) -> Affine {
    let text = format!("misregistration:{seed}:{index}");
    // `random.Random(str)` (version 2): the integer of the text's bytes followed by their SHA-512.
    let mut key = text.as_bytes().to_vec();
    key.extend_from_slice(&sha512(text.as_bytes()));
    let mut rng = axibridge_engine::pyrandom::PyRandom::from_be_bytes(&key);
    let angle = rng.uniform(0.0, 2.0 * std::f64::consts::PI);
    let radius = amount_mm * rng.random().sqrt();
    Affine { e: t.e + radius * angle.cos(), f: t.f + radius * angle.sin(), ..t }
}

impl Document {
    /// `add_separation_stack(generator_id, params, plates, misregistration_mm, seed)`.
    pub fn add_separation_stack(&mut self, generator: &str, params: &Obj, plates: &[Value], misregistration_mm: f64, seed: i64) -> Result<Applied, String> {
        if plates.is_empty() {
            return Err("pick at least one plate to separate into".into());
        }
        if plates.len() > MAX_PLATES {
            return Err(format!("at most {MAX_PLATES} plates"));
        }
        if !(0.0..=MAX_SLOP_MM).contains(&misregistration_mm) {
            return Err(format!("misregistration_mm: between 0 and {MAX_SLOP_MM}"));
        }
        if !(0..=MAX_SEED).contains(&seed) {
            return Err(format!("seed: between 0 and {MAX_SEED}"));
        }
        let base = SourceInfo::get(generator).ok_or_else(|| format!("unknown source module: '{generator}'"))?;
        if !base.has_field("channel") {
            return Err(format!("{} has no channel to separate — pick an image-based generator", py_repr(base.label())));
        }
        let mut plate_list = Vec::new();
        for p in plates {
            let name = p.get("name").and_then(Value::as_str).unwrap_or("");
            if name.is_empty() || name.chars().count() > 40 {
                return Err("a plate's name: 1 to 40 characters".into());
            }
            let over = match p.get("params") {
                None | Some(Value::Null) => Map::new(),
                Some(Value::Object(m)) => m.clone(),
                Some(_) => return Err("a plate's params: an object".into()),
            };
            let gen = p.get("generator").and_then(Value::as_str).filter(|g| !g.is_empty()).unwrap_or(generator).to_string();
            let pen = p.get("pen_id").and_then(Value::as_str).filter(|g| !g.is_empty()).map(String::from);
            plate_list.push((name.to_string(), gen, over, pen));
        }
        // One seed for the whole separation: the plates are one artwork in several inks.
        let mut params = params.clone();
        if let Some(top) = base.seed_top() {
            if !params.contains_key("seed") {
                let s = (self.seeds)(0, top);
                params.insert("seed".into(), json!(s));
            }
        }
        // Generate everything before anything changes: a failure mid-stack leaves no partial separation.
        let view = self.state.view().to_string();
        let mut made = Vec::new();
        for (i, (name, gen, over, pen)) in plate_list.into_iter().enumerate() {
            let info = SourceInfo::get(&gen).ok_or_else(|| format!("unknown source module: '{gen}'"))?;
            let mut merged = params.clone();
            for (k, v) in over {
                merged.insert(k, v);
            }
            if gen != generator {
                merged.retain(|k, _| info.has_field(k));
            }
            let mv = Value::Object(merged.clone());
            let (paths, mut placement, follow, made_with) = if source_ported(&gen) {
                let doc = Self::generate(&gen, &mv, self.state.bed())?;
                let (w, h) = (doc.width, doc.height);
                let paths = Self::flatten(doc);
                let placement = self.placement_transform(&info, &merged, w, h, &paths);
                (paths, placement, sequence_driven(&info, &merged), None)
            } else {
                let options = GenOptions { keep: true, no_roll: true, view: view.clone(), assets: Some(self.door_assets()?), ..Default::default() };
                let g = door::generate(&gen, &mv, &options).map_err(|e| super::door_layer::refused(info.label(), e))?;
                let placement = Affine::from_json(g.transform.as_ref().ok_or("the Python door gave no placement")?)?;
                let follow = g.frame_follow.unwrap_or(false);
                (Self::flatten(g.doc), placement, follow, Some(made_with_python(&gen, g.rev)))
            };
            if misregistration_mm > 0.0 {
                placement = misregister(placement, misregistration_mm, seed, i);
            }
            made.push((format!("{} · {name}", info.label()), gen, mv, paths, placement, follow, pen, made_with));
        }
        let mut p = self.state.clone();
        let mut ids = Vec::new();
        let mut layers = Vec::new();
        for (name, gen, mv, paths, placement, follow, pen, made_with) in made {
            let id = self.new_id();
            let layer = complete_layer(
                &json!({
                    "id": id,
                    "name": name,
                    "source": {"type": "generator", "generator": gen, "params": mv},
                    "transform": placement.to_json(),
                    "pen_id": pen,
                    "frame_follow": follow,
                }),
                None,
            )?;
            p.layers.push(Arc::new(layer.clone()));
            let block = match made_with {
                Some(m) => Block::made(paths, Some(m)),
                None => Block::generated(paths, &gen),
            };
            p.geometry.insert(id.clone(), block);
            self.snapshot_pen(&mut p, pen.as_deref());
            ids.push(id);
            layers.push(Value::Object(layer));
        }
        self.commit(p, None);
        Ok(Applied { what: "separated", select: Some(ids), answer: json!({ "layers": layers }) })
    }
}

/// SHA-512 (FIPS 180-4), for Python's string seeding; nothing here is secret.
pub fn sha512(data: &[u8]) -> [u8; 64] {
    const K: [u64; 80] = [
        0x428a2f98d728ae22, 0x7137449123ef65cd, 0xb5c0fbcfec4d3b2f, 0xe9b5dba58189dbbc, 0x3956c25bf348b538, 0x59f111f1b605d019,
        0x923f82a4af194f9b, 0xab1c5ed5da6d8118, 0xd807aa98a3030242, 0x12835b0145706fbe, 0x243185be4ee4b28c, 0x550c7dc3d5ffb4e2,
        0x72be5d74f27b896f, 0x80deb1fe3b1696b1, 0x9bdc06a725c71235, 0xc19bf174cf692694, 0xe49b69c19ef14ad2, 0xefbe4786384f25e3,
        0x0fc19dc68b8cd5b5, 0x240ca1cc77ac9c65, 0x2de92c6f592b0275, 0x4a7484aa6ea6e483, 0x5cb0a9dcbd41fbd4, 0x76f988da831153b5,
        0x983e5152ee66dfab, 0xa831c66d2db43210, 0xb00327c898fb213f, 0xbf597fc7beef0ee4, 0xc6e00bf33da88fc2, 0xd5a79147930aa725,
        0x06ca6351e003826f, 0x142929670a0e6e70, 0x27b70a8546d22ffc, 0x2e1b21385c26c926, 0x4d2c6dfc5ac42aed, 0x53380d139d95b3df,
        0x650a73548baf63de, 0x766a0abb3c77b2a8, 0x81c2c92e47edaee6, 0x92722c851482353b, 0xa2bfe8a14cf10364, 0xa81a664bbc423001,
        0xc24b8b70d0f89791, 0xc76c51a30654be30, 0xd192e819d6ef5218, 0xd69906245565a910, 0xf40e35855771202a, 0x106aa07032bbd1b8,
        0x19a4c116b8d2d0c8, 0x1e376c085141ab53, 0x2748774cdf8eeb99, 0x34b0bcb5e19b48a8, 0x391c0cb3c5c95a63, 0x4ed8aa4ae3418acb,
        0x5b9cca4f7763e373, 0x682e6ff3d6b2b8a3, 0x748f82ee5defb2fc, 0x78a5636f43172f60, 0x84c87814a1f0ab72, 0x8cc702081a6439ec,
        0x90befffa23631e28, 0xa4506cebde82bde9, 0xbef9a3f7b2c67915, 0xc67178f2e372532b, 0xca273eceea26619c, 0xd186b8c721c0c207,
        0xeada7dd6cde0eb1e, 0xf57d4f7fee6ed178, 0x06f067aa72176fba, 0x0a637dc5a2c898a6, 0x113f9804bef90dae, 0x1b710b35131c471b,
        0x28db77f523047d84, 0x32caab7b40c72493, 0x3c9ebe0a15c9bebc, 0x431d67c49c100d4c, 0x4cc5d4becb3e42b6, 0x597f299cfc657e2a,
        0x5fcb6fab3ad6faec, 0x6c44198c4a475817,
    ];
    let mut h: [u64; 8] = [
        0x6a09e667f3bcc908, 0xbb67ae8584caa73b, 0x3c6ef372fe94f82b, 0xa54ff53a5f1d36f1, 0x510e527fade682d1, 0x9b05688c2b3e6c1f,
        0x1f83d9abfb41bd6b, 0x5be0cd19137e2179,
    ];
    let mut msg = data.to_vec();
    msg.push(0x80);
    while msg.len() % 128 != 112 {
        msg.push(0);
    }
    msg.extend_from_slice(&((data.len() as u128) * 8).to_be_bytes());
    for block in msg.chunks(128) {
        let mut w = [0u64; 80];
        for (i, c) in block.chunks(8).enumerate() {
            w[i] = u64::from_be_bytes(c.try_into().unwrap());
        }
        for i in 16..80 {
            let s0 = w[i - 15].rotate_right(1) ^ w[i - 15].rotate_right(8) ^ (w[i - 15] >> 7);
            let s1 = w[i - 2].rotate_right(19) ^ w[i - 2].rotate_right(61) ^ (w[i - 2] >> 6);
            w[i] = w[i - 16].wrapping_add(s0).wrapping_add(w[i - 7]).wrapping_add(s1);
        }
        let mut v = h;
        for i in 0..80 {
            let s1 = v[4].rotate_right(14) ^ v[4].rotate_right(18) ^ v[4].rotate_right(41);
            let ch = (v[4] & v[5]) ^ (!v[4] & v[6]);
            let t1 = v[7].wrapping_add(s1).wrapping_add(ch).wrapping_add(K[i]).wrapping_add(w[i]);
            let s0 = v[0].rotate_right(28) ^ v[0].rotate_right(34) ^ v[0].rotate_right(39);
            let maj = (v[0] & v[1]) ^ (v[0] & v[2]) ^ (v[1] & v[2]);
            let t2 = s0.wrapping_add(maj);
            v = [t1.wrapping_add(t2), v[0], v[1], v[2], v[3].wrapping_add(t1), v[4], v[5], v[6]];
        }
        for (a, b) in h.iter_mut().zip(v) {
            *a = a.wrapping_add(b);
        }
    }
    let mut out = [0u8; 64];
    for (i, x) in h.iter().enumerate() {
        out[i * 8..i * 8 + 8].copy_from_slice(&x.to_be_bytes());
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn sha512_known_answer() {
        let hex: String = sha512(b"abc").iter().map(|b| format!("{b:02x}")).collect();
        assert_eq!(&hex[..32], "ddaf35a193617abacc417349ae204131");
        assert_eq!(&hex[120..], "a54ca49f");
    }

    #[test]
    fn misregistration_matches_python() {
        // python: random.Random("misregistration:7:1"); a = uniform(0, 2*pi); r = 2.0 * sqrt(random())
        let t = misregister(Affine::IDENTITY, 2.0, 7, 1);
        let (e, f) = PY_7_1;
        assert!((t.e - e).abs() < 1e-12 && (t.f - f).abs() < 1e-12, "{} {}", t.e, t.f);
    }

    /// Filled in from Python (see the test above).
    const PY_7_1: (f64, f64) = (-1.2990778693240284, -0.06373500880185802);
}
