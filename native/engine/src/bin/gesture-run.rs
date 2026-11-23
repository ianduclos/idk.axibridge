//! `gesture-run`: Gesture Studies in Rust on a list of params, for `parity/gesture.py` and timing.
//!
//!   gesture-run CASES_JSON OUT_BIN
//!   gesture-run --rng SPECS_JSON OUT_BIN     (numpy random streams, for `gesture.py --rng`)
//!
//! CASES_JSON is a list of `gesture_studies` params. OUT_BIN gets, per case, a u8 status
//! (0 drawn, 1 not ported, 2 error) and, for a drawing, u64 length + the document in `io.rs`'s
//! doc encoding. stdout: one JSON line per case (`{"status", "ms", "error"?}`).

use std::io::Write;

use axibridge_engine::gesture::{self, nprandom::Rng, Outcome};
use axibridge_engine::io::write_doc;
use serde_json::{json, Value};

fn rng_streams(specs: &Value, out: &mut impl Write) {
    for s in specs.as_array().expect("a list") {
        let words: Vec<u32> = s["words"].as_array().unwrap().iter().map(|w| w.as_u64().unwrap() as u32).collect();
        let mut r = Rng::from_entropy_words(&words);
        let (st, inc) = r.raw_state();
        out.write_all(&st.to_le_bytes()).unwrap();
        out.write_all(&inc.to_le_bytes()).unwrap();
        for op in s["ops"].as_array().unwrap() {
            let o = op.as_array().unwrap();
            let v: f64 = match o[0].as_str().unwrap() {
                "random" => r.random(),
                "uniform" => r.uniform(o[1].as_f64().unwrap(), o[2].as_f64().unwrap()),
                "integers" => r.integers(o[1].as_u64().unwrap()) as f64,
                "normal" => r.normal(o[1].as_f64().unwrap(), o[2].as_f64().unwrap()),
                "choice" => {
                    let p: Vec<f64> = o[1].as_array().unwrap().iter().map(|x| x.as_f64().unwrap()).collect();
                    r.choice_p(&p) as f64
                }
                "permutation" => {
                    let perm = r.permutation(o[1].as_u64().unwrap() as usize);
                    perm.iter().fold(0.0, |a, &x| a * 31.0 + x as f64)
                }
                "choice_nr" => {
                    let c = r.choice_noreplace(o[1].as_u64().unwrap() as usize, o[2].as_u64().unwrap() as usize).unwrap();
                    c.iter().fold(0.0, |a, &x| a * 31.0 + x as f64)
                }
                "shuffle" => {
                    let mut v: Vec<usize> = (0..o[1].as_u64().unwrap() as usize).collect();
                    r.shuffle(&mut v);
                    v.iter().fold(0.0, |a, &x| a * 31.0 + x as f64)
                }
                "raw" => r.next_u64() as f64,
                other => panic!("unknown op {other}"),
            };
            out.write_all(&v.to_le_bytes()).unwrap();
        }
    }
}

/// `--pildraw`: Pillow drawing ops on blank L canvases; out = the pixels of each, in order.
fn pildraw(specs: &Value, out: &mut impl Write) {
    use axibridge_engine::gesture::pildraw::{Canvas, FUSED_EDGE_X};
    let pts = |v: &Value| -> Vec<(f64, f64)> {
        v.as_array().unwrap().iter().map(|p| (p[0].as_f64().unwrap(), p[1].as_f64().unwrap())).collect()
    };
    for s in specs.as_array().expect("a list") {
        FUSED_EDGE_X.store(s.get("fused").and_then(Value::as_bool).unwrap_or(true), std::sync::atomic::Ordering::Relaxed);
        let mut c = Canvas::new(s["w"].as_i64().unwrap() as i32, s["h"].as_i64().unwrap() as i32);
        for op in s["ops"].as_array().unwrap() {
            match op["op"].as_str().unwrap() {
                "line" => c.line(&pts(&op["xy"]), 255, op["width"].as_i64().unwrap() as i32, op["curve"].as_bool().unwrap()),
                "ellipse" => {
                    let p = pts(&op["xy"]);
                    c.ellipse_filled([p[0], p[1]], 255);
                }
                o => panic!("unknown op {o}"),
            }
        }
        out.write_all(&c.px).unwrap();
    }
}

/// `--linalg`: numpy's BLAS / LAPACK calls (`gesture::accel`) on given matrices; out = per spec
/// the SVD (u, s, vt), `a @ x` and `x.dot(x)`, as little-endian doubles.
fn linalg(specs: &Value, out: &mut impl Write) {
    use axibridge_engine::gesture::accel;
    let fl = |v: &Value| -> Vec<f64> { v.as_array().unwrap().iter().map(|x| x.as_f64().unwrap()).collect() };
    for s in specs.as_array().expect("a list") {
        let (m, n) = (s["m"].as_u64().unwrap() as usize, s["n"].as_u64().unwrap() as usize);
        let a = fl(&s["a"]);
        let x = fl(&s["x"]);
        let (u, sv, vt) = accel::svd_thin(&a, m, n).expect("svd");
        let mut vals = u;
        vals.extend(sv);
        vals.extend(vt);
        vals.extend(accel::matvec(&a, m, n, &x));
        vals.push(accel::dot(&x, &x));
        for v in vals {
            out.write_all(&v.to_le_bytes()).unwrap();
        }
    }
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    if args.len() >= 4 && args[1] == "--eigh" {
        // point clouds: per spec u64 N then N x 2 f64; out: cov (4) + w (2) + V (4) per spec
        let b = std::fs::read(&args[2]).expect("in");
        let mut out = std::io::BufWriter::new(std::fs::File::create(&args[3]).expect("out"));
        let mut pos = 0;
        while pos < b.len() {
            let n = u64::from_le_bytes(b[pos..pos + 8].try_into().unwrap()) as usize;
            pos += 8;
            let q: Vec<(f64, f64)> = (0..n).map(|i| {
                let f = |k: usize| f64::from_le_bytes(b[pos + 8 * k..pos + 8 * k + 8].try_into().unwrap());
                (f(2 * i), f(2 * i + 1))
            }).collect();
            pos += 16 * n;
            let c = gesture::accel::cov2(&q);
            let (w, v) = gesture::accel::eigh2([c[0] + 1e-12, c[1], c[2], c[3] + 1e-12]).unwrap();
            let wn = gesture::accel::eigvalsh2(c).unwrap();
            for x in c.iter().chain(&w).chain(&v).chain(&wn) {
                out.write_all(&x.to_le_bytes()).unwrap();
            }
        }
        return;
    }
    if args.len() >= 4 && (args[1] == "--argsort" || args[1] == "--edt") {
        // --argsort: per array u64 n + n f64 -> n u64 (np.argsort, quicksort)
        // --edt: per mask u64 h, u64 w, h*w u8 -> h*w f64 (distance_transform_edt), then the
        //        cross dilation (iterations 2) as h*w u8
        let b = std::fs::read(&args[2]).expect("in");
        let mut out = std::io::BufWriter::new(std::fs::File::create(&args[3]).expect("out"));
        let u = |pos: usize| u64::from_le_bytes(b[pos..pos + 8].try_into().unwrap()) as usize;
        let mut pos = 0;
        while pos < b.len() {
            if args[1] == "--argsort" {
                let n = u(pos);
                pos += 8;
                let v: Vec<f64> = (0..n).map(|i| f64::from_le_bytes(b[pos + 8 * i..pos + 8 * i + 8].try_into().unwrap())).collect();
                pos += 8 * n;
                for i in gesture::kitpros::argsort_quick(&v) {
                    out.write_all(&(i as u64).to_le_bytes()).unwrap();
                }
            } else {
                let (h, w) = (u(pos), u(pos + 8));
                pos += 16;
                let m: Vec<bool> = b[pos..pos + h * w].iter().map(|&c| c != 0).collect();
                pos += h * w;
                for d in gesture::scipy::distance_transform_edt(&m, h, w) {
                    out.write_all(&d.to_le_bytes()).unwrap();
                }
                for c in gesture::scipy::binary_dilation_cross(&m, h, w, 2) {
                    out.write_all(&[c as u8]).unwrap();
                }
            }
        }
        return;
    }
    if args.len() >= 4 && args[1] == "--kdtree" {
        // per cloud: u64 n, n x 2 f64, u64 q, q x (x, y, r) f64 -> n u64 (tree.indices), then per query
        // u64 count + the hits (query_ball_point order)
        let b = std::fs::read(&args[2]).expect("in");
        let mut out = std::io::BufWriter::new(std::fs::File::create(&args[3]).expect("out"));
        let f = |pos: usize| f64::from_le_bytes(b[pos..pos + 8].try_into().unwrap());
        let u = |pos: usize| u64::from_le_bytes(b[pos..pos + 8].try_into().unwrap()) as usize;
        let mut pos = 0;
        while pos < b.len() {
            let n = u(pos);
            pos += 8;
            let pts: Vec<(f64, f64)> = (0..n).map(|i| (f(pos + 16 * i), f(pos + 16 * i + 8))).collect();
            pos += 16 * n;
            let t = gesture::kdtree::KdOrder::new(pts);
            for &i in &t.idx {
                out.write_all(&(i as u64).to_le_bytes()).unwrap();
            }
            let q = u(pos);
            pos += 8;
            for k in 0..q {
                let (x, y, r) = (f(pos + 24 * k), f(pos + 24 * k + 8), f(pos + 24 * k + 16));
                let hits = t.ball((x, y), r);
                out.write_all(&(hits.len() as u64).to_le_bytes()).unwrap();
                for h in hits {
                    out.write_all(&(h as u64).to_le_bytes()).unwrap();
                }
            }
            pos += 24 * q;
        }
        return;
    }
    if args.len() >= 4 && args[1] == "--tanh" {
        // raw little-endian f64 in, np.tanh's port out
        let b = std::fs::read(&args[2]).expect("in");
        let mut out = std::io::BufWriter::new(std::fs::File::create(&args[3]).expect("out"));
        for c in b.chunks_exact(8) {
            let x = f64::from_le_bytes(c.try_into().unwrap());
            out.write_all(&gesture::npmath::np_tanh(x).to_le_bytes()).unwrap();
        }
        return;
    }
    if args.len() >= 4 && args[1] == "--fit" {
        // [{points, sigma, step}] in; per case: status, then the fit's numbers, reconstruct and restyle's base
        let specs: Value = serde_json::from_str(&std::fs::read_to_string(&args[2]).expect("specs")).expect("JSON");
        let mut out = std::io::BufWriter::new(std::fs::File::create(&args[3]).expect("out"));
        let put = |o: &mut dyn Write, v: &[f64]| {
            o.write_all(&(v.len() as u64).to_le_bytes()).unwrap();
            for x in v {
                o.write_all(&x.to_le_bytes()).unwrap();
            }
        };
        for s in specs.as_array().unwrap() {
            let pts: Vec<(f64, f64)> = s["points"].as_array().unwrap().iter()
                .map(|p| (p[0].as_f64().unwrap(), p[1].as_f64().unwrap())).collect();
            let step = s["step"].as_f64().unwrap();
            let sigma = gesture::clothoid::restyle_sigma(&pts, s["coarse"].as_f64().unwrap());
            match gesture::clothoid::fit_stroke(&pts, sigma) {
                Err(e) => {
                    eprintln!("fit error: {e}");
                    put(&mut out, &[f64::NAN]);
                }
                Ok(f) => {
                    let mut v = vec![f.rms_position_error, f.length, f.step];
                    v.extend(&f.corners);
                    v.extend(&f.corner_angles);
                    for g in &f.segments {
                        let k = ["line", "arc", "clothoid"].iter().position(|x| *x == g.kind).unwrap() as f64;
                        v.extend([k, g.s0, g.s1, g.k0, g.k1]);
                    }
                    put(&mut out, &v);
                    let r: Vec<f64> = gesture::clothoid::reconstruct(&f, (0.0, 0.0), 0.0, step).iter().flat_map(|p| [p.0, p.1]).collect();
                    put(&mut out, &r);
                }
            }
            let b: Vec<f64> = match gesture::clothoid::restyle_base(&pts, s["coarse"].as_f64().unwrap(), step) {
                Ok(b) => b.iter().flat_map(|p| [p.0, p.1]).collect(),
                Err(e) => {
                    eprintln!("base error: {e}");
                    vec![f64::NAN]
                }
            };
            put(&mut out, &b);
        }
        return;
    }
    if args.len() >= 4 && args[1] == "--sample" {
        // [{seed, frame, clean}] in; one JSON line per spec out: the sampled kit recipe, or {"error"}
        let specs: Value = serde_json::from_str(&std::fs::read_to_string(&args[2]).expect("specs")).expect("JSON");
        let data = gesture::library::Data::locate();
        let lib = gesture::library::FrozenLibrary::open(&data, None, &[]).expect("library");
        let mut out = std::io::BufWriter::new(std::fs::File::create(&args[3]).expect("out"));
        for s in specs.as_array().unwrap() {
            let fr = s["frame"].as_array().unwrap();
            let r = gesture::kitsampler::sample(s["seed"].as_i64().unwrap(), &lib, [fr[0].as_f64().unwrap(), fr[1].as_f64().unwrap()],
                                                s["clean"].as_bool().unwrap());
            let line = match r {
                Ok(v) => v,
                Err(e) => serde_json::json!({"error": e}),
            };
            writeln!(out, "{line}").unwrap();
        }
        return;
    }
    if args.len() >= 4 && args[1] == "--det" {
        // raw little-endian f64 sextuples (a row-major 2 x 2, b) in; det, solve (NaN when singular) out
        let b = std::fs::read(&args[2]).expect("in");
        let mut out = std::io::BufWriter::new(std::fs::File::create(&args[3]).expect("out"));
        for c in b.chunks_exact(48) {
            let f = |k: usize| f64::from_le_bytes(c[8 * k..8 * k + 8].try_into().unwrap());
            let a = [f(0), f(1), f(2), f(3)];
            let d = gesture::accel::det2(a);
            let x = gesture::accel::solve2(a, [f(4), f(5)]).unwrap_or([f64::NAN; 2]);
            for v in [d, x[0], x[1]] {
                out.write_all(&v.to_le_bytes()).unwrap();
            }
        }
        return;
    }
    if args.len() >= 4 && args[1] == "--linalg" {
        let specs: Value = serde_json::from_str(&std::fs::read_to_string(&args[2]).expect("specs")).expect("JSON");
        let mut out = std::io::BufWriter::new(std::fs::File::create(&args[3]).expect("out"));
        linalg(&specs, &mut out);
        return;
    }
    if args.len() >= 4 && args[1] == "--pildraw" {
        let specs: Value = serde_json::from_str(&std::fs::read_to_string(&args[2]).expect("specs")).expect("JSON");
        let mut out = std::io::BufWriter::new(std::fs::File::create(&args[3]).expect("out"));
        pildraw(&specs, &mut out);
        return;
    }
    if args.len() >= 4 && args[1] == "--rng" {
        let specs: Value = serde_json::from_str(&std::fs::read_to_string(&args[2]).expect("specs")).expect("JSON");
        let mut out = std::io::BufWriter::new(std::fs::File::create(&args[3]).expect("out"));
        rng_streams(&specs, &mut out);
        return;
    }
    if args.len() < 3 {
        eprintln!("usage: gesture-run CASES_JSON OUT_BIN | --rng SPECS_JSON OUT_BIN");
        std::process::exit(2);
    }
    let cases: Value = serde_json::from_str(&std::fs::read_to_string(&args[1]).expect("cases")).expect("cases JSON");
    let data = gesture::Data::locate();
    let mut out = std::io::BufWriter::new(std::fs::File::create(&args[2]).expect("out"));
    for c in cases.as_array().expect("a list") {
        let t = std::time::Instant::now();
        let res = gesture::generate(c, &data);
        let ms = t.elapsed().as_secs_f64() * 1000.0;
        match res {
            Ok(Outcome::Drawn(doc)) => {
                let mut b = Vec::new();
                write_doc(&mut b, &doc);
                out.write_all(&[0u8]).unwrap();
                out.write_all(&(b.len() as u64).to_le_bytes()).unwrap();
                out.write_all(&b).unwrap();
                println!("{}", json!({"status": "drawn", "ms": ms}));
            }
            Ok(Outcome::NotPorted(why)) => {
                out.write_all(&[1u8]).unwrap();
                println!("{}", json!({"status": "not_ported", "ms": ms, "why": why}));
            }
            Err(e) => {
                out.write_all(&[2u8]).unwrap();
                println!("{}", json!({"status": "error", "ms": ms, "error": e}));
            }
        }
    }
}
