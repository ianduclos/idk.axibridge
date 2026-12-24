//! axibridge-engine: the axibridge geometry engine in Rust.
//!
//! Modules are ported one at a time from the Python engine (`axibridge/`),
//! which stays the reference: every port must reproduce the Python output
//! bit for bit (or document, in its source, the one operation that cannot and
//! stay under 1e-9 mm), checked by `parity/parity.py`. `PORTING.md` is the map.
//!
//! * [`geom`]      the IPR: `Path`, `Layer`, `PathDocument`
//! * [`context`]   `EffectContext`
//! * [`params`]    params from the same JSON Pydantic accepts
//! * [`registry`]  run a module by its Python id
//! * [`pyfloat`]   CPython-exact float ops (`hypot`, `dist`, `//`, `sum`, `repr`)
//! * [`pyrandom`]  CPython's `random.Random` (MT19937)
//! * [`noise`]     lattice hashes / value noise / resampling shared by modules
//! * [`io`]        the binary request format of the parity CLI
//! * [`image`]     PIL-exact decoding, resampling, blur and the asset store
//! * [`marching`]  marching squares (`axibridge/marching.py`)
//! * [`fm`]        fast marching (topo / contours), NOT bit-identical, the default (`AXENGINE_RSFM=0` opts out)
//! * [`geom::poly`] GEOS 3.13.1 (static), called exactly as shapely 2.1.2 calls it
//! * [`compose`]   the compositor (`compose.resolve_project`), uncached
//! * [`svg`]       the project folder's SVG reader (`svg_io.doc_from_svg` on snapshot SVGs)
//! * [`tween`]     tween layers (`tween.materialize`, `Session._materialize_tweens`)
//! * [`project`]   a project folder: load (`project_io.load_project`) and resolve (`Session.resolved`)
//! * [`jsmath`]    JavaScript's `Math` as V8 computes it (for ports of the bench engines)
//! * [`territory`] the Territory bench's meander engine, ported from its JavaScript (checked
//!                 against node within 0.05 mm, not bit for bit: `parity/territory.py`)
//! * [`finish`]    finishes for drawn shapes (Matter's "Grown in"), native only, no Python port
//! * [`gesture`]   Gesture Studies, slice by slice (`GESTURE-PORT.md`): numpy's random
//!                 generator and reductions, the frozen library, the Hand Drift study
//!                 (`parity/gesture.py`)

pub mod cache;
pub mod compose;
pub mod context;
pub mod curvefit;
pub mod face;
pub mod fasthash;
pub mod finish;
pub mod fm;
pub mod geom;
pub mod gesture;
pub mod image;
pub mod io;
pub mod jsmath;
pub mod marching;
pub mod modules;
pub mod noise;
pub mod npblas;
pub mod params;
pub mod project;
pub mod pyfloat;
pub mod blake2b;
pub mod pyrandom;
pub mod registry;
pub mod sha256;
pub mod svg;
pub mod territory;
pub mod tolerance;
pub mod tween;
pub mod tween_geometry;

pub use context::EffectContext;
pub use geom::{Layer, Path, PathDocument, Pt};
pub use registry::{run_effect, run_source};
