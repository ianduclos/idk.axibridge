//! Polygon geometry: GEOS 3.13.1 (statically linked, see `build.rs`), called
//! exactly as shapely 2.1.2 calls it.
//!
//! The rule of this module: one function per shapely call the Python engine
//! makes, issuing the SAME GEOS C-API call shapely's C extension issues, on
//! geometry built the same way (same coordinate order, same ring closure).
//! GEOS then does the rest bit for bit. What each shapely call is:
//!
//! | shapely | GEOS |
//! |---|---|
//! | `LineString(pts)` | `GEOSCoordSeq_copyFromBuffer` (2-D) + `GEOSGeom_createLineString` |
//! | `Polygon(pts)` | ring auto-closed if first != last, `createLinearRing` + `createPolygon` |
//! | `Point(x, y)` | `GEOSGeom_createPointFromXY` |
//! | `box(x0, y0, x1, y1)` | ring (x1,y0) (x1,y1) (x0,y1) (x0,y0) (x1,y0) (ccw=True) |
//! | `g.buffer(d, quad_segs, cap_style, join_style, mitre_limit)` | `GEOSBufferParams_*` + `GEOSBufferWithParams` (method default quad_segs=16, function 8: [`Buffer`]) |
//! | `a.union/difference/intersection/symmetric_difference(b)` | `GEOSUnion` / `GEOSDifference` / `GEOSIntersection` / `GEOSSymDifference` |
//! | `g.simplify(tol)` / `(.., preserve_topology=False)` | `GEOSTopologyPreserveSimplify` / `GEOSSimplify` |
//! | `unary_union(gs)` / `union_all` | clone into a GEOMETRYCOLLECTION, `GEOSUnaryUnion` |
//! | `is_valid`, `is_empty`, `area`, `length` | `GEOSisValid`, `GEOSisEmpty`, `GEOSArea`, `GEOSLength` |
//! | `representative_point()` | `GEOSPointOnSurface` |
//! | `shapely.convex_hull(g)` | `GEOSConvexHull` |
//! | `a.covers/contains/intersects(b)` | prepared variant iff `a` was `shapely.prepare`d |
//! | `line.project(p)` / `interpolate(t, normalized=True)` | `GEOSProject` / `GEOSInterpolateNormalized` |
//!
//! Shapely 2 prepares a geometry IN PLACE (`shapely.prepare`) and from then on
//! every predicate with that geometry first uses the prepared engine; [`Geom`]
//! carries the same state ([`Geom::prepare`]) so a port can replay it.
//! Prepared and plain predicates should agree, but replaying the state means
//! the question never arises.
//!
//! Errors: a GEOS exception (e.g. a TopologyException) makes shapely raise
//! `GEOSException`; here the call returns `Err(message)`.

use std::cell::RefCell;
use std::ffi::{c_char, c_double, c_int, c_uint, c_void, CStr};
use std::ptr;

use crate::geom::Pt;

#[repr(C)]
pub struct GEOSContextHandle {
    _p: [u8; 0],
}
#[repr(C)]
pub struct GEOSGeometry {
    _p: [u8; 0],
}
#[repr(C)]
pub struct GEOSCoordSequence {
    _p: [u8; 0],
}
#[repr(C)]
pub struct GEOSPrepared {
    _p: [u8; 0],
}
#[repr(C)]
pub struct GEOSBufParams {
    _p: [u8; 0],
}
#[repr(C)]
pub struct GEOSWKBWriter {
    _p: [u8; 0],
}

type H = *mut GEOSContextHandle;
type G = *mut GEOSGeometry;
type CG = *const GEOSGeometry;

#[allow(non_snake_case)]
extern "C" {
    fn GEOSversion() -> *const c_char;
    fn GEOS_init_r() -> H;
    fn GEOSContext_setErrorMessageHandler_r(h: H, f: Option<unsafe extern "C" fn(*const c_char, *mut c_void)>,
                                            user: *mut c_void) -> *mut c_void;
    fn GEOSFree_r(h: H, p: *mut c_void);
    fn GEOSGeom_destroy_r(h: H, g: G);
    fn GEOSGeom_clone_r(h: H, g: CG) -> G;
    fn GEOSCoordSeq_copyFromBuffer_r(h: H, buf: *const c_double, size: c_uint, has_z: c_int, has_m: c_int)
                                     -> *mut GEOSCoordSequence;
    fn GEOSCoordSeq_copyToBuffer_r(h: H, s: *const GEOSCoordSequence, buf: *mut c_double, has_z: c_int,
                                   has_m: c_int) -> c_int;
    fn GEOSCoordSeq_getSize_r(h: H, s: *const GEOSCoordSequence, size: *mut c_uint) -> c_int;
    fn GEOSGeom_getCoordSeq_r(h: H, g: CG) -> *const GEOSCoordSequence;
    fn GEOSGeom_createLineString_r(h: H, s: *mut GEOSCoordSequence) -> G;
    fn GEOSGeom_createLinearRing_r(h: H, s: *mut GEOSCoordSequence) -> G;
    fn GEOSGeom_createPolygon_r(h: H, shell: G, holes: *mut G, nholes: c_uint) -> G;
    fn GEOSGeom_createPointFromXY_r(h: H, x: c_double, y: c_double) -> G;
    fn GEOSGeom_createCollection_r(h: H, t: c_int, geoms: *mut G, n: c_uint) -> G;
    fn GEOSisValid_r(h: H, g: CG) -> c_char;
    fn GEOSisEmpty_r(h: H, g: CG) -> c_char;
    fn GEOSArea_r(h: H, g: CG, out: *mut c_double) -> c_int;
    fn GEOSLength_r(h: H, g: CG, out: *mut c_double) -> c_int;
    fn GEOSPointOnSurface_r(h: H, g: CG) -> G;
    fn GEOSCovers_r(h: H, a: CG, b: CG) -> c_char;
    fn GEOSContains_r(h: H, a: CG, b: CG) -> c_char;
    fn GEOSIntersects_r(h: H, a: CG, b: CG) -> c_char;
    fn GEOSPrepare_r(h: H, g: CG) -> *const GEOSPrepared;
    fn GEOSPreparedGeom_destroy_r(h: H, p: *const GEOSPrepared);
    fn GEOSPreparedCovers_r(h: H, p: *const GEOSPrepared, b: CG) -> c_char;
    fn GEOSPreparedContains_r(h: H, p: *const GEOSPrepared, b: CG) -> c_char;
    fn GEOSPreparedIntersects_r(h: H, p: *const GEOSPrepared, b: CG) -> c_char;
    fn GEOSUnion_r(h: H, a: CG, b: CG) -> G;
    fn GEOSDifference_r(h: H, a: CG, b: CG) -> G;
    fn GEOSIntersection_r(h: H, a: CG, b: CG) -> G;
    fn GEOSUnaryUnion_r(h: H, g: CG) -> G;
    fn GEOSSymDifference_r(h: H, a: CG, b: CG) -> G;
    fn GEOSTopologyPreserveSimplify_r(h: H, g: CG, tol: c_double) -> G;
    fn GEOSSimplify_r(h: H, g: CG, tol: c_double) -> G;
    fn GEOSBufferParams_create_r(h: H) -> *mut GEOSBufParams;
    fn GEOSBufferParams_destroy_r(h: H, p: *mut GEOSBufParams);
    fn GEOSBufferParams_setEndCapStyle_r(h: H, p: *mut GEOSBufParams, s: c_int) -> c_int;
    fn GEOSBufferParams_setJoinStyle_r(h: H, p: *mut GEOSBufParams, s: c_int) -> c_int;
    fn GEOSBufferParams_setMitreLimit_r(h: H, p: *mut GEOSBufParams, l: c_double) -> c_int;
    fn GEOSBufferParams_setQuadrantSegments_r(h: H, p: *mut GEOSBufParams, q: c_int) -> c_int;
    fn GEOSBufferParams_setSingleSided_r(h: H, p: *mut GEOSBufParams, s: c_int) -> c_int;
    fn GEOSBufferWithParams_r(h: H, g: CG, p: *const GEOSBufParams, width: c_double) -> G;
    fn GEOSOffsetCurve_r(h: H, g: CG, width: c_double, quadsegs: c_int, join: c_int, mitre: c_double) -> G;
    fn GEOSGeomTypeId_r(h: H, g: CG) -> c_int;
    fn GEOSGetNumGeometries_r(h: H, g: CG) -> c_int;
    fn GEOSGetGeometryN_r(h: H, g: CG, n: c_int) -> CG;
    fn GEOSGetExteriorRing_r(h: H, g: CG) -> CG;
    fn GEOSGetNumInteriorRings_r(h: H, g: CG) -> c_int;
    fn GEOSGetInteriorRingN_r(h: H, g: CG, n: c_int) -> CG;
    fn GEOSGeom_getXMin_r(h: H, g: CG, v: *mut c_double) -> c_int;
    fn GEOSGeom_getYMin_r(h: H, g: CG, v: *mut c_double) -> c_int;
    fn GEOSGeom_getXMax_r(h: H, g: CG, v: *mut c_double) -> c_int;
    fn GEOSGeom_getYMax_r(h: H, g: CG, v: *mut c_double) -> c_int;
    fn GEOSProject_r(h: H, line: CG, p: CG) -> c_double;
    fn GEOSInterpolateNormalized_r(h: H, g: CG, d: c_double) -> G;
    fn GEOSInterpolate_r(h: H, g: CG, d: c_double) -> G;
    fn GEOSOrientPolygons_r(h: H, g: G, exterior_cw: c_int) -> c_int;
    fn GEOSGeom_createEmptyPoint_r(h: H) -> G;
    fn GEOSGetCentroid_r(h: H, g: CG) -> G;
    fn GEOSMakeValid_r(h: H, g: CG) -> G;
    fn GEOSBoundary_r(h: H, g: CG) -> G;
    fn GEOSConvexHull_r(h: H, g: CG) -> G;
    fn GEOSProjectNormalized_r(h: H, line: CG, p: CG) -> c_double;
    fn GEOSDistance_r(h: H, a: CG, b: CG, d: *mut c_double) -> c_int;
    fn GEOSWKBWriter_create_r(h: H) -> *mut GEOSWKBWriter;
    fn GEOSWKBWriter_destroy_r(h: H, w: *mut GEOSWKBWriter);
    fn GEOSWKBWriter_setOutputDimension_r(h: H, w: *mut GEOSWKBWriter, d: c_int);
    fn GEOSWKBWriter_setByteOrder_r(h: H, w: *mut GEOSWKBWriter, o: c_int);
    fn GEOSWKBWriter_write_r(h: H, w: *mut GEOSWKBWriter, g: CG, size: *mut usize) -> *mut u8;
    fn GEOSGeom_getCoordinateDimension_r(h: H, g: CG) -> c_int;
    fn GEOSPolygonize_r(h: H, geoms: *const CG, n: c_uint) -> G;
    fn GEOSHausdorffDistance_r(h: H, a: CG, b: CG, d: *mut c_double) -> c_int;
}

/// GEOS geometry type ids (`GEOSGeomTypeId`, = shapely `get_type_id`).
pub const POINT: i32 = 0;
pub const LINESTRING: i32 = 1;
pub const LINEARRING: i32 = 2;
pub const POLYGON: i32 = 3;
pub const MULTIPOINT: i32 = 4;
pub const MULTILINESTRING: i32 = 5;
pub const MULTIPOLYGON: i32 = 6;
pub const GEOMETRYCOLLECTION: i32 = 7;

/// shapely `BufferCapStyle`: round=1, flat=2, square=3 (GEOS's numbering).
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Cap {
    Round = 1,
    Flat = 2,
    Square = 3,
}

/// shapely `BufferJoinStyle`: round=1, mitre=2, bevel=3.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Join {
    Round = 1,
    Mitre = 2,
    Bevel = 3,
}

/// `buffer` keyword arguments. Shapely has TWO sets of defaults, and they
/// differ: the METHOD `geom.buffer(d)` defaults to `quad_segs=16`
/// ([`Buffer::METHOD`]), the FUNCTION `shapely.buffer(g, d)` to `quad_segs=8`
/// ([`Buffer::FUNCTION`]). Every other default is shared (round cap, round
/// join, mitre limit 5, two-sided). There is deliberately no `Default`.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Buffer {
    pub quad_segs: i32,
    pub cap: Cap,
    pub join: Join,
    pub mitre_limit: f64,
    pub single_sided: bool,
}

impl Buffer {
    /// `BaseGeometry.buffer(distance)` defaults (shapely 2.1: quad_segs=16)
    pub const METHOD: Buffer = Buffer { quad_segs: 16, cap: Cap::Round, join: Join::Round, mitre_limit: 5.0,
                                        single_sided: false };
    /// `shapely.buffer(geometry, distance)` defaults (quad_segs=8)
    pub const FUNCTION: Buffer = Buffer { quad_segs: 8, ..Buffer::METHOD };
}

struct Ctx {
    h: H,
}

thread_local! {
    static CTX: Ctx = unsafe {
        let h = GEOS_init_r();
        GEOSContext_setErrorMessageHandler_r(h, Some(on_error), ptr::null_mut());
        Ctx { h }
    };
    static LAST_ERROR: RefCell<String> = const { RefCell::new(String::new()) };
}

unsafe extern "C" fn on_error(msg: *const c_char, _user: *mut c_void) {
    let s = if msg.is_null() { String::from("GEOS error") } else { CStr::from_ptr(msg).to_string_lossy().into_owned() };
    LAST_ERROR.with(|e| *e.borrow_mut() = s);
}

fn h() -> H {
    CTX.with(|c| c.h)
}

fn take_error(what: &str) -> String {
    let e = LAST_ERROR.with(|e| std::mem::take(&mut *e.borrow_mut()));
    format!("GEOSException: {what}: {e}")
}

/// The linked GEOS's version string (`GEOSversion()`): "3.13.1-CAPI-1.19.2".
pub fn geos_version() -> String {
    unsafe { CStr::from_ptr(GEOSversion()).to_string_lossy().into_owned() }
}

/// An owned GEOS geometry (+ its prepared form once [`Geom::prepare`]d).
pub struct Geom {
    g: G,
    prepared: *const GEOSPrepared,
}

// Threads (PORTING.md "Two modes"): every thread has its own GEOS context
// (the thread-local `CTX`); a geometry is not bound to the context that made
// it, so OWNERSHIP may move between threads (`Send`). A `Geom` is NOT `Sync`:
// its prepared form builds its indexes lazily on first use, so two threads
// must never query one prepared geometry. Read-only sharing of an UNPREPARED
// geometry goes through [`ReadOnly`].
unsafe impl Send for Geom {}

/// A read-only view of an unprepared geometry that worker threads may use at
/// once: GEOS computes every envelope at construction and constructive ops
/// and plain predicates only read their inputs. The one lazily set field
/// (`CoordinateSequence::m_hasdim`) is settled before sharing ([`Geom::read_only`]
/// asks for the coordinate dimension, which walks every sequence).
#[derive(Clone, Copy)]
pub struct ReadOnly<'a> {
    g: CG,
    _owner: std::marker::PhantomData<&'a Geom>,
}
unsafe impl Send for ReadOnly<'_> {}
unsafe impl Sync for ReadOnly<'_> {}

/// A geometry that is never prepared, so `&Frozen` may be shared by threads
/// (every `&self` predicate then takes the plain, stateless GEOS call). The
/// compositor's cache holds masks this way.
pub struct Frozen(Geom);
unsafe impl Sync for Frozen {}

impl Frozen {
    pub fn new(mut g: Geom) -> Frozen {
        if !g.prepared.is_null() {
            unsafe { GEOSPreparedGeom_destroy_r(h(), g.prepared) };
            g.prepared = ptr::null();
        }
        Frozen(g)
    }
    pub fn get(&self) -> &Geom {
        &self.0
    }
}

/// A prepared form made for one caller (`GEOSPrepare` of a geometry that
/// itself stays unmarked): the predicates of a geometry that Python would
/// have prepared in place, when the geometry here is shared.
pub struct PreparedRef<'a> {
    p: *const GEOSPrepared,
    own: bool,
    _owner: std::marker::PhantomData<&'a Geom>,
}

impl Drop for PreparedRef<'_> {
    fn drop(&mut self) {
        if self.own {
            unsafe { GEOSPreparedGeom_destroy_r(h(), self.p) };
        }
    }
}

impl PreparedRef<'_> {
    pub fn covers(&self, other: &impl GeomLike) -> Result<bool, String> {
        pred(unsafe { GEOSPreparedCovers_r(h(), self.p, other.raw()) }, "covers")
    }
}

impl<'a> ReadOnly<'a> {
    /// the geometry as a borrowed GEOS handle on the calling thread
    pub fn get(&self) -> GeomRef<'a> {
        GeomRef { g: self.g, _owner: Default::default() }
    }
}

impl Drop for Geom {
    fn drop(&mut self) {
        unsafe {
            if !self.prepared.is_null() {
                GEOSPreparedGeom_destroy_r(h(), self.prepared);
            }
            GEOSGeom_destroy_r(h(), self.g);
        }
    }
}

impl Clone for Geom {
    /// A clone is a new shapely object: never prepared.
    fn clone(&self) -> Self {
        Geom::own(unsafe { GEOSGeom_clone_r(h(), self.g) }, "clone").expect("GEOS clone")
    }
}

/// A borrowed sub-geometry (a part, a ring) living inside a [`Geom`].
#[derive(Clone, Copy)]
pub struct GeomRef<'a> {
    g: CG,
    _owner: std::marker::PhantomData<&'a Geom>,
}

fn flat(pts: &[Pt]) -> Vec<f64> {
    let mut v = Vec::with_capacity(pts.len() * 2);
    for &(x, y) in pts {
        v.push(x);
        v.push(y);
    }
    v
}

fn seq(pts: &[Pt]) -> *mut GEOSCoordSequence {
    let b = flat(pts);
    unsafe { GEOSCoordSeq_copyFromBuffer_r(h(), b.as_ptr(), pts.len() as c_uint, 0, 0) }
}

fn pred(r: c_char, what: &str) -> Result<bool, String> {
    match r {
        0 => Ok(false),
        1 => Ok(true),
        _ => Err(take_error(what)),
    }
}

/// Read-only queries shared by owned and borrowed geometries.
pub trait GeomLike {
    fn raw(&self) -> CG;

    fn type_id(&self) -> i32 {
        unsafe { GEOSGeomTypeId_r(h(), self.raw()) }
    }
    fn is_empty(&self) -> bool {
        unsafe { GEOSisEmpty_r(h(), self.raw()) == 1 }
    }
    fn is_valid(&self) -> Result<bool, String> {
        pred(unsafe { GEOSisValid_r(h(), self.raw()) }, "is_valid")
    }
    fn area(&self) -> f64 {
        let mut v = 0.0;
        unsafe { GEOSArea_r(h(), self.raw(), &mut v) };
        v
    }
    fn length(&self) -> f64 {
        let mut v = 0.0;
        unsafe { GEOSLength_r(h(), self.raw(), &mut v) };
        v
    }
    /// shapely `bounds` (NaN x4 when empty).
    fn bounds(&self) -> (f64, f64, f64, f64) {
        if self.is_empty() {
            return (f64::NAN, f64::NAN, f64::NAN, f64::NAN);
        }
        let (mut a, mut b, mut c, mut d) = (0.0, 0.0, 0.0, 0.0);
        unsafe {
            GEOSGeom_getXMin_r(h(), self.raw(), &mut a);
            GEOSGeom_getYMin_r(h(), self.raw(), &mut b);
            GEOSGeom_getXMax_r(h(), self.raw(), &mut c);
            GEOSGeom_getYMax_r(h(), self.raw(), &mut d);
        }
        (a, b, c, d)
    }
    /// `geom.geoms` for a multi-part / collection; shapely `get_parts` order.
    fn num_geometries(&self) -> usize {
        unsafe { GEOSGetNumGeometries_r(h(), self.raw()).max(0) as usize }
    }
    fn part(&self, i: usize) -> GeomRef<'_> {
        GeomRef { g: unsafe { GEOSGetGeometryN_r(h(), self.raw(), i as c_int) }, _owner: Default::default() }
    }
    /// shapely `get_parts`: the parts of a multi-geometry / collection, or the
    /// geometry itself for a single one (even an empty one).
    fn parts(&self) -> Vec<GeomRef<'_>> {
        match self.type_id() {
            MULTIPOINT | MULTILINESTRING | MULTIPOLYGON | GEOMETRYCOLLECTION => {
                (0..self.num_geometries()).map(|i| self.part(i)).collect()
            }
            _ => vec![GeomRef { g: self.raw(), _owner: Default::default() }],
        }
    }
    fn exterior(&self) -> GeomRef<'_> {
        GeomRef { g: unsafe { GEOSGetExteriorRing_r(h(), self.raw()) }, _owner: Default::default() }
    }
    fn interiors(&self) -> Vec<GeomRef<'_>> {
        let n = unsafe { GEOSGetNumInteriorRings_r(h(), self.raw()) }.max(0);
        (0..n).map(|i| GeomRef { g: unsafe { GEOSGetInteriorRingN_r(h(), self.raw(), i) }, _owner: Default::default() })
            .collect()
    }
    /// `.coords` of a point / linestring / linearring (2-D).
    fn coords(&self) -> Vec<Pt> {
        unsafe {
            let s = GEOSGeom_getCoordSeq_r(h(), self.raw());
            if s.is_null() {
                return Vec::new();
            }
            let mut n: c_uint = 0;
            GEOSCoordSeq_getSize_r(h(), s, &mut n);
            let mut b = vec![0.0f64; 2 * n as usize];
            if n > 0 {
                GEOSCoordSeq_copyToBuffer_r(h(), s, b.as_mut_ptr(), 0, 0);
            }
            b.chunks_exact(2).map(|c| (c[0], c[1])).collect()
        }
    }
    /// little-endian 2-D WKB, as `shapely.to_wkb(g, byte_order=1, output_dimension=2)`.
    fn wkb(&self) -> Vec<u8> {
        unsafe {
            let w = GEOSWKBWriter_create_r(h());
            GEOSWKBWriter_setOutputDimension_r(h(), w, 2);
            GEOSWKBWriter_setByteOrder_r(h(), w, 1);
            let mut n = 0usize;
            let p = GEOSWKBWriter_write_r(h(), w, self.raw(), &mut n);
            let v = std::slice::from_raw_parts(p, n).to_vec();
            GEOSFree_r(h(), p as *mut c_void);
            GEOSWKBWriter_destroy_r(h(), w);
            v
        }
    }
    /// an owned copy (`GEOSGeom_clone`)
    fn to_owned_geom(&self) -> Geom {
        Geom::own(unsafe { GEOSGeom_clone_r(h(), self.raw()) }, "clone").expect("GEOS clone")
    }
}

impl GeomLike for Geom {
    fn raw(&self) -> CG {
        self.g
    }
}
impl GeomLike for GeomRef<'_> {
    fn raw(&self) -> CG {
        self.g
    }
}
impl<T: GeomLike> GeomLike for &T {
    fn raw(&self) -> CG {
        (**self).raw()
    }
}

impl Geom {
    fn own(g: G, what: &str) -> Result<Geom, String> {
        if g.is_null() {
            Err(take_error(what))
        } else {
            Ok(Geom { g, prepared: ptr::null() })
        }
    }

    /// `LineString(pts)`; shapely raises for fewer than 2 points.
    pub fn line_string(pts: &[Pt]) -> Result<Geom, String> {
        if pts.len() == 1 {
            return Err("ValueError: LineStrings must have at least 2 coordinate tuples".into());
        }
        Geom::own(unsafe { GEOSGeom_createLineString_r(h(), seq(pts)) }, "LineString")
    }

    /// `LinearRing(pts)` as shapely's C `linearrings` builds it: fewer than 3
    /// points raise; the first point is repeated at the end when it is not
    /// already last, AND always for exactly 3 points (measured:
    /// `[(0,0), (1,0), (0,0)]` becomes 4 coordinates).
    pub fn linear_ring(pts: &[Pt]) -> Result<Geom, String> {
        let mut v = pts.to_vec();
        if v.len() < 3 {
            return Err("ValueError: A linearring requires at least 4 coordinates.".into());
        }
        if v.len() == 3 || v[0] != v[v.len() - 1] {
            v.push(v[0]);
        }
        Geom::own(unsafe { GEOSGeom_createLinearRing_r(h(), seq(&v)) }, "LinearRing")
    }

    /// `Polygon(shell)` (no holes).
    pub fn polygon(shell: &[Pt]) -> Result<Geom, String> {
        Geom::polygon_with_holes(shell, &[])
    }

    /// `Polygon(shell, holes)`.
    pub fn polygon_with_holes(shell: &[Pt], holes: &[Vec<Pt>]) -> Result<Geom, String> {
        let s = Geom::linear_ring(shell)?;
        let mut hs = Vec::with_capacity(holes.len());
        for hole in holes {
            hs.push(Geom::linear_ring(hole)?);
        }
        unsafe {
            let shell_raw = s.g;
            std::mem::forget(s);
            let mut raw: Vec<G> = hs.into_iter().map(|g| { let r = g.g; std::mem::forget(g); r }).collect();
            Geom::own(GEOSGeom_createPolygon_r(h(), shell_raw, raw.as_mut_ptr(), raw.len() as c_uint), "Polygon")
        }
    }

    /// `Point(x, y)`.
    pub fn point(x: f64, y: f64) -> Geom {
        Geom::own(unsafe { GEOSGeom_createPointFromXY_r(h(), x, y) }, "Point").expect("GEOS point")
    }

    /// `shapely.geometry.box(x0, y0, x1, y1)` (ccw=True).
    pub fn rect(x0: f64, y0: f64, x1: f64, y1: f64) -> Geom {
        Geom::polygon(&[(x1, y0), (x1, y1), (x0, y1), (x0, y0), (x1, y0)]).expect("box")
    }

    /// `GEOMETRYCOLLECTION EMPTY`
    pub fn empty_collection() -> Geom {
        Geom::own(unsafe { GEOSGeom_createCollection_r(h(), GEOMETRYCOLLECTION, ptr::null_mut(), 0) }, "collection")
            .expect("GEOS collection")
    }

    /// shapely `create_collection` of clones (the first step of `union_all`).
    pub fn collection<I>(geoms: I) -> Geom where I: IntoIterator, I::Item: GeomLike {
        let mut raw: Vec<G> = geoms.into_iter().map(|g| unsafe { GEOSGeom_clone_r(h(), g.raw()) }).collect();
        Geom::own(unsafe { GEOSGeom_createCollection_r(h(), GEOMETRYCOLLECTION, raw.as_mut_ptr(), raw.len() as c_uint) },
                  "collection").expect("GEOS collection")
    }

    /// a borrowed view (to treat a whole geometry like one of its parts)
    pub fn view(&self) -> GeomRef<'_> {
        GeomRef { g: self.g, _owner: Default::default() }
    }

    /// the prepared engine for predicates: the geometry's own when it is
    /// prepared, else a fresh one that lives as long as the returned value
    pub fn prepared_ref(&self) -> PreparedRef<'_> {
        if self.prepared.is_null() {
            PreparedRef { p: unsafe { GEOSPrepare_r(h(), self.g) }, own: true, _owner: Default::default() }
        } else {
            PreparedRef { p: self.prepared, own: false, _owner: Default::default() }
        }
    }

    /// share this geometry read-only with worker threads (see [`ReadOnly`]).
    /// The borrow is shared, so nothing can `prepare` it meanwhile; its
    /// prepared form, if any, is never used through the view.
    pub fn read_only(&self) -> ReadOnly<'_> {
        unsafe { GEOSGeom_getCoordinateDimension_r(h(), self.g) };
        ReadOnly { g: self.g, _owner: Default::default() }
    }

    /// a multi-geometry (`MULTIPOLYGON`, ...) that takes ownership of `parts`
    pub fn multi(type_id: i32, parts: Vec<Geom>) -> Result<Geom, String> {
        let mut raw: Vec<G> = parts.into_iter().map(|g| {
            let r = g.g;
            if !g.prepared.is_null() {
                unsafe { GEOSPreparedGeom_destroy_r(h(), g.prepared) };
            }
            std::mem::forget(g);
            r
        }).collect();
        Geom::own(unsafe { GEOSGeom_createCollection_r(h(), type_id, raw.as_mut_ptr(), raw.len() as c_uint) },
                  "collection")
    }

    /// a polygon from already closed rings, taken as they are (no shapely
    /// ring rule): for rings that came out of GEOS or i_overlay
    pub fn polygon_from_rings(shell: &[Pt], holes: &[Vec<Pt>]) -> Result<Geom, String> {
        unsafe {
            let s = GEOSGeom_createLinearRing_r(h(), seq(shell));
            if s.is_null() {
                return Err(take_error("LinearRing"));
            }
            let mut hs: Vec<G> = Vec::with_capacity(holes.len());
            for r in holes {
                let g = GEOSGeom_createLinearRing_r(h(), seq(r));
                if g.is_null() {
                    GEOSGeom_destroy_r(h(), s);
                    for g in hs {
                        GEOSGeom_destroy_r(h(), g);
                    }
                    return Err(take_error("LinearRing"));
                }
                hs.push(g);
            }
            Geom::own(GEOSGeom_createPolygon_r(h(), s, hs.as_mut_ptr(), hs.len() as c_uint), "Polygon")
        }
    }

    /// `shapely.prepare(g)` (idempotent, in place).
    pub fn prepare(&mut self) {
        if self.prepared.is_null() {
            self.prepared = unsafe { GEOSPrepare_r(h(), self.g) };
        }
    }

    pub fn is_prepared(&self) -> bool {
        !self.prepared.is_null()
    }

    pub fn covers(&self, other: &impl GeomLike) -> Result<bool, String> {
        pred(unsafe {
            if self.prepared.is_null() { GEOSCovers_r(h(), self.g, other.raw()) }
            else { GEOSPreparedCovers_r(h(), self.prepared, other.raw()) }
        }, "covers")
    }

    pub fn contains(&self, other: &impl GeomLike) -> Result<bool, String> {
        pred(unsafe {
            if self.prepared.is_null() { GEOSContains_r(h(), self.g, other.raw()) }
            else { GEOSPreparedContains_r(h(), self.prepared, other.raw()) }
        }, "contains")
    }

    pub fn intersects(&self, other: &impl GeomLike) -> Result<bool, String> {
        pred(unsafe {
            if self.prepared.is_null() { GEOSIntersects_r(h(), self.g, other.raw()) }
            else { GEOSPreparedIntersects_r(h(), self.prepared, other.raw()) }
        }, "intersects")
    }
}

/// Constructive operations (on owned or borrowed geometry).
pub trait GeomOps: GeomLike {
    fn buffer(&self, distance: f64, b: &Buffer) -> Result<Geom, String> {
        unsafe {
            let p = GEOSBufferParams_create_r(h());
            GEOSBufferParams_setEndCapStyle_r(h(), p, b.cap as c_int);
            GEOSBufferParams_setJoinStyle_r(h(), p, b.join as c_int);
            GEOSBufferParams_setMitreLimit_r(h(), p, b.mitre_limit);
            GEOSBufferParams_setQuadrantSegments_r(h(), p, b.quad_segs);
            GEOSBufferParams_setSingleSided_r(h(), p, b.single_sided as c_int);
            let r = GEOSBufferWithParams_r(h(), self.raw(), p, distance);
            GEOSBufferParams_destroy_r(h(), p);
            Geom::own(r, "buffer")
        }
    }
    /// `line.offset_curve(d, quad_segs=, join_style=, mitre_limit=)`
    /// (`GEOSOffsetCurve`), with the method's guards: a zero mitre limit and
    /// a non-finite distance raise before GEOS is called.
    fn offset_curve(&self, distance: f64, quad_segs: i32, join: Join, mitre_limit: f64) -> Result<Geom, String> {
        if mitre_limit == 0.0 {
            return Err("ValueError: Cannot compute offset from zero-length line segment".into());
        }
        if !distance.is_finite() {
            return Err("ValueError: offset_curve distance must be finite".into());
        }
        Geom::own(unsafe { GEOSOffsetCurve_r(h(), self.raw(), distance, quad_segs, join as c_int, mitre_limit) },
                  "offset_curve")
    }
    fn union(&self, other: &impl GeomLike) -> Result<Geom, String> {
        Geom::own(unsafe { GEOSUnion_r(h(), self.raw(), other.raw()) }, "union")
    }
    fn difference(&self, other: &impl GeomLike) -> Result<Geom, String> {
        Geom::own(unsafe { GEOSDifference_r(h(), self.raw(), other.raw()) }, "difference")
    }
    fn intersection(&self, other: &impl GeomLike) -> Result<Geom, String> {
        Geom::own(unsafe { GEOSIntersection_r(h(), self.raw(), other.raw()) }, "intersection")
    }
    fn symmetric_difference(&self, other: &impl GeomLike) -> Result<Geom, String> {
        Geom::own(unsafe { GEOSSymDifference_r(h(), self.raw(), other.raw()) }, "symmetric_difference")
    }
    /// `g.simplify(tol)` (preserve_topology=True: `GEOSTopologyPreserveSimplify`)
    fn simplify(&self, tol: f64) -> Result<Geom, String> {
        Geom::own(unsafe { GEOSTopologyPreserveSimplify_r(h(), self.raw(), tol) }, "simplify")
    }
    /// `g.simplify(tol, preserve_topology=False)` (`GEOSSimplify`, Douglas-Peucker)
    fn simplify_dp(&self, tol: f64) -> Result<Geom, String> {
        Geom::own(unsafe { GEOSSimplify_r(h(), self.raw(), tol) }, "simplify")
    }
    /// plain (unprepared) predicate on a borrowed geometry
    fn intersects_plain(&self, other: &impl GeomLike) -> Result<bool, String> {
        pred(unsafe { GEOSIntersects_r(h(), self.raw(), other.raw()) }, "intersects")
    }
    fn covers_plain(&self, other: &impl GeomLike) -> Result<bool, String> {
        pred(unsafe { GEOSCovers_r(h(), self.raw(), other.raw()) }, "covers")
    }
    fn contains_plain(&self, other: &impl GeomLike) -> Result<bool, String> {
        pred(unsafe { GEOSContains_r(h(), self.raw(), other.raw()) }, "contains")
    }
    fn representative_point(&self) -> Result<Geom, String> {
        Geom::own(unsafe { GEOSPointOnSurface_r(h(), self.raw()) }, "representative_point")
    }
    /// `shapely.make_valid(g)` (method "linework": `GEOSMakeValid`)
    fn make_valid(&self) -> Result<Geom, String> {
        Geom::own(unsafe { GEOSMakeValid_r(h(), self.raw()) }, "make_valid")
    }
    /// `g.boundary` (`GEOSBoundary`; a GeometryCollection raises)
    fn boundary(&self) -> Result<Geom, String> {
        Geom::own(unsafe { GEOSBoundary_r(h(), self.raw()) }, "boundary")
    }
    /// `shapely.convex_hull(g)` (`GEOSConvexHull`)
    fn convex_hull(&self) -> Result<Geom, String> {
        Geom::own(unsafe { GEOSConvexHull_r(h(), self.raw()) }, "convex_hull")
    }
    /// `line.project(point, normalized=True)` (`GEOSProjectNormalized`, with
    /// shapely's guard: an empty point gives NaN)
    fn project_normalized(&self, point: &impl GeomLike) -> Result<f64, String> {
        if point.is_empty() {
            return Ok(f64::NAN);
        }
        let v = unsafe { GEOSProjectNormalized_r(h(), self.raw(), point.raw()) };
        if v == -1.0 { Err(take_error("project")) } else { Ok(v) }
    }
    /// `g.centroid` (`GEOSGetCentroid`)
    fn centroid(&self) -> Result<Geom, String> {
        Geom::own(unsafe { GEOSGetCentroid_r(h(), self.raw()) }, "centroid")
    }
    /// `a.distance(b)` (`GEOSDistance`)
    fn distance(&self, other: &impl GeomLike) -> Result<f64, String> {
        let mut d = 0.0;
        if unsafe { GEOSDistance_r(h(), self.raw(), other.raw(), &mut d) } == 0 {
            return Err(take_error("distance"));
        }
        Ok(d)
    }
    /// `shapely.affinity.affine_transform(g, (a, b, d, e, xoff, yoff))`: the
    /// same structure with every coordinate mapped by `x' = a*x + b*y + xoff`,
    /// `y' = d*x + e*y + yoff` (numpy element-wise, unfused). Points, lines,
    /// rings, polygons and their collections; an empty geometry is returned
    /// as is (`affinity` returns it untouched).
    fn affine(&self, m: [f64; 6]) -> Result<Geom, String> {
        let [a, b, d, e, xoff, yoff] = m;
        let map = |pts: Vec<Pt>| -> Vec<Pt> {
            pts.into_iter().map(|(x, y)| (a * x + b * y + xoff, d * x + e * y + yoff)).collect()
        };
        if self.is_empty() {
            return Ok(self.to_owned_geom());
        }
        match self.type_id() {
            POINT => {
                let c = map(self.coords());
                Ok(Geom::point(c[0].0, c[0].1))
            }
            LINESTRING => Geom::own(unsafe { GEOSGeom_createLineString_r(h(), seq(&map(self.coords()))) }, "LineString"),
            LINEARRING => Geom::own(unsafe { GEOSGeom_createLinearRing_r(h(), seq(&map(self.coords()))) }, "LinearRing"),
            POLYGON => {
                let shell = Geom::own(unsafe { GEOSGeom_createLinearRing_r(h(), seq(&map(self.exterior().coords()))) },
                                      "LinearRing")?;
                let mut holes = Vec::new();
                for r in self.interiors() {
                    holes.push(Geom::own(unsafe { GEOSGeom_createLinearRing_r(h(), seq(&map(r.coords()))) },
                                         "LinearRing")?);
                }
                unsafe {
                    let shell_raw = shell.g;
                    std::mem::forget(shell);
                    let mut raw: Vec<G> = holes.into_iter().map(|g| { let r = g.g; std::mem::forget(g); r }).collect();
                    Geom::own(GEOSGeom_createPolygon_r(h(), shell_raw, raw.as_mut_ptr(), raw.len() as c_uint), "Polygon")
                }
            }
            t => {
                let parts = self.parts().iter().map(|p| p.affine(m)).collect::<Result<Vec<_>, _>>()?;
                let mut raw: Vec<G> = parts.into_iter().map(|g| { let r = g.g; std::mem::forget(g); r }).collect();
                Geom::own(unsafe { GEOSGeom_createCollection_r(h(), t, raw.as_mut_ptr(), raw.len() as c_uint) },
                          "collection")
            }
        }
    }
    /// `shapely.affinity.rotate(g, angle_deg, origin=(x0, y0))`
    fn rotate_deg(&self, angle_deg: f64, x0: f64, y0: f64) -> Result<Geom, String> {
        if self.is_empty() {
            return Ok(self.to_owned_geom());
        }
        let angle = angle_deg * std::f64::consts::PI / 180.0;
        let mut cosp = crate::pyfloat::cos(angle);
        let mut sinp = crate::pyfloat::sin(angle);
        if cosp.abs() < 2.5e-16 {
            cosp = 0.0;
        }
        if sinp.abs() < 2.5e-16 {
            sinp = 0.0;
        }
        self.affine([cosp, -sinp, sinp, cosp, x0 - x0 * cosp + y0 * sinp, y0 - x0 * sinp - y0 * cosp])
    }
    /// `g.interpolate(d)` (not normalized; `shapely.line_interpolate_point`),
    /// with the same guard as [`GeomOps::interpolate_normalized`].
    fn interpolate(&self, d: f64) -> Result<Geom, String> {
        let empty_point = || Geom::own(unsafe { GEOSGeom_createEmptyPoint_r(h()) }, "Point");
        match self.type_id() {
            LINESTRING | LINEARRING => if self.is_empty() { return empty_point() },
            MULTILINESTRING => if self.num_geometries() == 0 || self.part(0).is_empty() { return empty_point() },
            _ => return Err("GEOSException: interpolate: geometry type not supported".into()),
        }
        Geom::own(unsafe { GEOSInterpolate_r(h(), self.raw(), d) }, "interpolate")
    }
    /// `shapely.orient_polygons(g, exterior_cw=...)` (= `polygon.orient(g,
    /// sign)` with `exterior_cw = sign < 0`): a clone, oriented in place by
    /// `GEOSOrientPolygons` (GEOS >= 3.12, as shapely 2.1 calls it).
    fn orient_polygons(&self, exterior_cw: bool) -> Result<Geom, String> {
        let g = self.to_owned_geom();
        if unsafe { GEOSOrientPolygons_r(h(), g.g, exterior_cw as c_int) } != 0 {
            return Err(take_error("orient_polygons"));
        }
        Ok(g)
    }
    /// `line.project(point)` (not normalized). shapely's `GEOSProjectWrapped`
    /// guard: an empty point gives NaN (GEOS would crash), -1 is an error.
    fn project(&self, point: &impl GeomLike) -> Result<f64, String> {
        if point.is_empty() {
            return Ok(f64::NAN);
        }
        let v = unsafe { GEOSProject_r(h(), self.raw(), point.raw()) };
        if v == -1.0 { Err(take_error("project")) } else { Ok(v) }
    }
    /// `g.interpolate(t, normalized=True)` with shapely's
    /// `geos_interpolate_checker` guard: an empty line (or a multilinestring
    /// whose first part is empty) gives an empty point, as GEOS would crash;
    /// a non-lineal geometry raises.
    fn interpolate_normalized(&self, t: f64) -> Result<Geom, String> {
        let empty_point = || Geom::own(unsafe { GEOSGeom_createEmptyPoint_r(h()) }, "Point");
        match self.type_id() {
            LINESTRING | LINEARRING => if self.is_empty() { return empty_point() },
            MULTILINESTRING => if self.num_geometries() == 0 || self.part(0).is_empty() { return empty_point() },
            _ => return Err("GEOSException: interpolate: geometry type not supported".into()),
        }
        Geom::own(unsafe { GEOSInterpolateNormalized_r(h(), self.raw(), t) }, "interpolate")
    }
    /// `g.interpolate(d)` (not normalized; `GEOSInterpolate`), the same guard.
    fn interpolate(&self, d: f64) -> Result<Geom, String> {
        let empty_point = || Geom::own(unsafe { GEOSGeom_createEmptyPoint_r(h()) }, "Point");
        match self.type_id() {
            LINESTRING | LINEARRING => if self.is_empty() { return empty_point() },
            MULTILINESTRING => if self.num_geometries() == 0 || self.part(0).is_empty() { return empty_point() },
            _ => return Err("GEOSException: interpolate: geometry type not supported".into()),
        }
        Geom::own(unsafe { GEOSInterpolate_r(h(), self.raw(), d) }, "interpolate")
    }
}

impl GeomOps for Geom {}
impl GeomOps for GeomRef<'_> {}

impl<'a> GeomRef<'a> {
    /// share this sub-geometry read-only with worker threads (see [`ReadOnly`])
    pub fn read_only(&self) -> ReadOnly<'a> {
        unsafe { GEOSGeom_getCoordinateDimension_r(h(), self.g) };
        ReadOnly { g: self.g, _owner: Default::default() }
    }
}

/// `shapely.ops.unary_union(geoms)` = `union_all`: clones into a
/// GEOMETRYCOLLECTION, then `GEOSUnaryUnion`. An empty list gives
/// `GEOMETRYCOLLECTION EMPTY`, as shapely does.
pub fn unary_union<I>(geoms: I) -> Result<Geom, String> where I: IntoIterator, I::Item: GeomLike {
    let c = Geom::collection(geoms);
    Geom::own(unsafe { GEOSUnaryUnion_r(h(), c.g) }, "unary_union")
}

/// `shapely.polygonize(geoms)` (what `shapely.ops.polygonize` calls on the parts of its input):
/// `GEOSPolygonize`, a GEOMETRYCOLLECTION of the faces the lines enclose (the Fill tool).
pub fn polygonize<T: GeomLike>(geoms: &[T]) -> Result<Geom, String> {
    let raw: Vec<CG> = geoms.iter().map(|g| g.raw()).collect();
    Geom::own(unsafe { GEOSPolygonize_r(h(), raw.as_ptr(), raw.len() as c_uint) }, "polygonize")
}

/// `a.hausdorff_distance(b)` (`GEOSHausdorffDistance`, the discrete one shapely calls).
pub fn hausdorff_distance(a: &impl GeomLike, b: &impl GeomLike) -> Result<f64, String> {
    let mut d = 0.0;
    if unsafe { GEOSHausdorffDistance_r(h(), a.raw(), b.raw(), &mut d) } == 0 {
        return Err(take_error("hausdorff_distance"));
    }
    Ok(d)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn version_is_the_wheels() {
        assert_eq!(geos_version(), "3.13.1-CAPI-1.19.2");
    }

    #[test]
    fn basics() {
        let sq = Geom::polygon(&[(0.0, 0.0), (2.0, 0.0), (2.0, 2.0), (0.0, 2.0)]).unwrap();
        assert_eq!(sq.area(), 4.0);
        assert_eq!(Geom::rect(0.0, 0.0, 1.0, 2.0).exterior().coords(),
                   vec![(1.0, 0.0), (1.0, 2.0), (0.0, 2.0), (0.0, 0.0), (1.0, 0.0)]);
        let l = Geom::line_string(&[(-1.0, 1.0), (3.0, 1.0)]).unwrap();
        let d = l.difference(&sq).unwrap();
        assert_eq!(d.type_id(), MULTILINESTRING);
        assert_eq!(d.parts().len(), 2);
        assert!(Geom::line_string(&[(0.0, 0.0)]).is_err());
        let b = Geom::point(0.0, 0.0).buffer(1.0, &Buffer::FUNCTION).unwrap();
        assert_eq!(b.exterior().coords().len(), 33);
        assert_eq!(Geom::point(0.0, 0.0).buffer(1.0, &Buffer::METHOD).unwrap().exterior().coords().len(), 65);
        let mut m = sq.clone();
        m.prepare();
        assert!(m.covers(&Geom::point(1.0, 1.0)).unwrap());
        assert!(unary_union(std::iter::empty::<&Geom>()).unwrap().is_empty());
    }
}
