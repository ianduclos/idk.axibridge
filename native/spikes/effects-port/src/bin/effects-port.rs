//! CLI for the effects-port spike.
//!
//!   effects-port run <freehand|coherent_jitter> <in.bin> <out.bin> <iters> [threads]
//!       Times ONLY the effect call (no file I/O / parsing); prints JSON.
//!       threads > 1 splits the path list into contiguous chunks on std
//!       threads (per-path work is independent and seeded by path index).
//!   effects-port hypot <pairs.bin> <out.bin>
//!       math.hypot port check: n*(f64,f64) in -> n*f64 out.
//!   effects-port json <in.bin> <iters>
//!       Rust side of a JSON boundary: serialise + parse the input paths.
//!
//! in.bin: b"AXEP0001", u32 len + params JSON, i64 ctx.seed, f64 tx, f64 ty, paths
//! paths : u64 count, per path: u8 filled, u64 n, n*(f64 x, f64 y)   (LE)

use effects_port::{coherent_jitter, freehand, io, pyfloat, EffectContext, Path};
use std::hint::black_box;
use std::time::Instant;

fn run_effect<'a>(effect: &str, paths: &'a [Path], params_json: &str, ctx: &EffectContext,
              threads: usize) -> Result<Box<dyn Fn() -> Vec<Path> + Sync + 'a>, String> {
    match effect {
        "freehand" => {
            let p: freehand::FreehandParams =
                serde_json::from_str(params_json).map_err(|e| e.to_string())?;
            p.validate()?;
            let ctx = *ctx;
            Ok(Box::new(move || {
                if threads <= 1 {
                    return freehand::apply(paths, &p, &ctx);
                }
                // same seeding as apply(): seed depends on the GLOBAL index
                let base_seed = (p.seed * 31 + ctx.seed) & 0x7FFF_FFFF;
                par_map(paths, threads, |idx, path| {
                    freehand::draw(path, &p, (base_seed + idx as i64 * 7919) & 0x7FFF_FFFF)
                })
            }))
        }
        "coherent_jitter" => {
            let p: coherent_jitter::CoherentJitterParams =
                serde_json::from_str(params_json).map_err(|e| e.to_string())?;
            p.validate()?;
            let ctx = *ctx;
            Ok(Box::new(move || {
                if threads <= 1 {
                    return coherent_jitter::apply(paths, &p, &ctx);
                }
                let seed = (p.seed * 31 + ctx.seed) & 0x7FFF_FFFF;
                let (tx, ty) = ctx.translation;
                let inv_wl = 1.0 / p.wavelength;
                par_map(paths, threads, |_, path| {
                    coherent_jitter::jitter_one(path, &p, seed, tx, ty, inv_wl)
                })
            }))
        }
        other => Err(format!("unknown effect {other}")),
    }
}

/// Order-preserving parallel map over contiguous chunks, balanced by vertex count.
fn par_map<F>(paths: &[Path], threads: usize, f: F) -> Vec<Path>
where
    F: Fn(usize, &Path) -> Path + Sync,
{
    let total: usize = paths.iter().map(|p| p.points.len()).sum();
    let target = total / threads + 1;
    let mut bounds = vec![0usize];
    let mut acc = 0usize;
    for (i, p) in paths.iter().enumerate() {
        acc += p.points.len();
        if acc >= target * bounds.len() && bounds.len() < threads {
            bounds.push(i + 1);
        }
    }
    bounds.push(paths.len());
    bounds.dedup();
    let f = &f;
    let parts: Vec<Vec<Path>> = std::thread::scope(|s| {
        let hs: Vec<_> = bounds
            .windows(2)
            .map(|w| {
                let (a, b) = (w[0], w[1]);
                s.spawn(move || (a..b).map(|i| f(i, &paths[i])).collect::<Vec<Path>>())
            })
            .collect();
        hs.into_iter().map(|h| h.join().unwrap()).collect()
    });
    parts.into_iter().flatten().collect()
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    match args.get(1).map(String::as_str) {
        Some("run") => {
            let effect = &args[2];
            let data = std::fs::read(&args[3]).expect("read input");
            let iters: usize = args[5].parse().unwrap();
            let threads: usize = args.get(6).map(|s| s.parse().unwrap()).unwrap_or(1);
            let mut r = io::Reader::new(&data);
            assert_eq!(r.bytes(8), b"AXEP0001", "bad magic");
            let n = r.u32() as usize;
            let params_json = std::str::from_utf8(r.bytes(n)).unwrap().to_string();
            let seed = r.i64();
            let tx = r.f64();
            let ty = r.f64();
            let paths = io::read_paths(&mut r);
            let ctx = EffectContext { translation: (tx, ty), seed };
            let f = match run_effect(effect, &paths, &params_json, &ctx, threads) {
                Ok(f) => f,
                Err(e) => {
                    eprintln!("error: {e}");
                    std::process::exit(2);
                }
            };
            let mut times = Vec::with_capacity(iters);
            let mut last = Vec::new();
            for _ in 0..iters {
                let t0 = Instant::now();
                let out = f();
                let dt = t0.elapsed().as_secs_f64();
                times.push(dt);
                last = black_box(out);
            }
            let mut buf = Vec::new();
            io::write_paths(&mut buf, &last);
            std::fs::write(&args[4], buf).expect("write output");
            let min = times.iter().cloned().fold(f64::INFINITY, f64::min);
            let verts: usize = last.iter().map(|p| p.points.len()).sum();
            println!("{{\"min_s\": {min}, \"times_s\": {times:?}, \"out_paths\": {}, \"out_vertices\": {verts}}}",
                     last.len());
        }
        Some("hypot") => {
            let data = std::fs::read(&args[2]).expect("read");
            let mut r = io::Reader::new(&data);
            let mut out = Vec::with_capacity(data.len() / 2);
            while r.pos < data.len() {
                let x = r.f64();
                let y = r.f64();
                out.extend_from_slice(&pyfloat::py_hypot2(x, y).to_le_bytes());
            }
            std::fs::write(&args[3], out).expect("write");
        }
        Some("json") => {
            let data = std::fs::read(&args[2]).expect("read input");
            let iters: usize = args[3].parse().unwrap();
            let mut r = io::Reader::new(&data);
            assert_eq!(r.bytes(8), b"AXEP0001");
            let n = r.u32() as usize;
            r.bytes(n);
            r.i64();
            r.f64();
            r.f64();
            let paths = io::read_paths(&mut r);
            #[derive(serde::Serialize, serde::Deserialize)]
            struct JPath { points: Vec<(f64, f64)>, filled: bool }
            let jp: Vec<JPath> = paths.iter()
                .map(|p| JPath { points: p.points.clone(), filled: p.filled }).collect();
            let (mut ser, mut de) = (f64::INFINITY, f64::INFINITY);
            for _ in 0..iters {
                let t0 = Instant::now();
                let s = black_box(serde_json::to_string(&jp).unwrap());
                ser = ser.min(t0.elapsed().as_secs_f64());
                let t1 = Instant::now();
                let back: Vec<JPath> = black_box(serde_json::from_str(&s).unwrap());
                de = de.min(t1.elapsed().as_secs_f64());
                assert_eq!(back.len(), jp.len());
            }
            println!("{{\"serialize_min_s\": {ser}, \"parse_min_s\": {de}}}");
        }
        _ => {
            eprintln!("usage: effects-port run|hypot|json ...");
            std::process::exit(1);
        }
    }
}
