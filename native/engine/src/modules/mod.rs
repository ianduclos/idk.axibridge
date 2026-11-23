//! Ported modules, one file per Python module (or per small family).
//! Register a new port in [`effects`] / [`sources`] and add it to the parity
//! harness (`parity/cases.py`) in the same change.

use crate::registry::{erase_effect, erase_source, DynEffect, DynSource};

pub mod arcpoly;
pub mod bitmap;
pub mod brush;
pub mod coherent_jitter;
pub mod continue_strokes;
pub mod contract_expand;
pub mod depth_displace;
pub mod drawing;
pub mod eigen_fill;
pub mod eigensolve;
pub mod eyelets;
pub mod fast_marching;
pub mod fat_tube;
pub mod flowfield;
pub mod fontglyph;
pub mod freehand;
pub mod frozen;
pub mod glyphgram;
pub mod grammar;
pub mod hand;
pub mod hatch_fill;
pub mod hershey;
pub mod homeostat;
pub mod image_threshold;
pub mod invert;
pub mod linedraw;
pub mod lineart;
pub mod magnetic_field;
pub mod misremembered;
pub mod multipass;
pub mod offset_anchor;
pub mod offset_fill;
pub mod offset_fill_v2;
pub mod parasite_line;
pub mod pen;
pub mod ribbon;
pub mod ribbon_geometry;
pub mod ribbon_profile;
pub mod second_reading;
pub mod pixelgen;
pub mod plotterfun;
pub mod perspective;
pub mod shape;
pub mod shapes;
pub mod smoothen;
pub mod text;
pub mod text_fill;
pub mod two_hands;
pub mod venation;

pub fn effects() -> Vec<DynEffect> {
    let mut v = vec![
        erase_effect::<freehand::Freehand>(),
        erase_effect::<coherent_jitter::CoherentJitter>(),
        erase_effect::<multipass::Multipass>(),
        erase_effect::<perspective::Perspective>(),
        erase_effect::<smoothen::Smoothen>(),
        erase_effect::<continue_strokes::ContinueStrokes>(),
        erase_effect::<eyelets::Eyelets>(),
        erase_effect::<parasite_line::ParasiteLine>(),
        erase_effect::<depth_displace::DepthDisplace>(),
        erase_effect::<fat_tube::FatTube>(),
        erase_effect::<offset_fill::OffsetFill>(),
        erase_effect::<invert::Invert>(),
        erase_effect::<hatch_fill::HatchFill>(),
        erase_effect::<ribbon::Ribbon>(),
        erase_effect::<contract_expand::ContractExpand>(),
        erase_effect::<offset_fill_v2::OffsetFillV2>(),
        erase_effect::<bitmap::Bitmap>(),
    ];
    // rsfx2: hand (bit-identical) and eigen_fill (not), on by default; AXENGINE_RSFX2=0 leaves
    // both to the Python door, =exact keeps only hand (the parity harnesses' pin)
    if hand::enabled() {
        v.push(erase_effect::<hand::Hand>());
    }
    if hand::eigen_enabled() {
        v.push(erase_effect::<eigen_fill::EigenFill>());
    }
    v
}

/// `AXENGINE_RSHOMEO=0`: the homeostat is not registered, so every caller
/// (documents, the bench, the resolver) falls back to the Python door.
pub fn homeostat_enabled() -> bool {
    static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *ON.get_or_init(|| std::env::var("AXENGINE_RSHOMEO").map_or(true, |v| v.trim() != "0"))
}

pub fn sources() -> Vec<DynSource> {
    let mut v = vec![
        erase_source::<shapes::Polygon>(),
        erase_source::<glyphgram::GlyphGram>(),
        erase_source::<shapes::Rectangle>(),
        erase_source::<shapes::Grid>(),
        erase_source::<shapes::Lissajous>(),
        erase_source::<flowfield::FlowField>(),
        erase_source::<pen::Pen>(),
        erase_source::<frozen::Territory>(),
        erase_source::<frozen::Mosca2>(),
        erase_source::<drawing::Drawing>(),
        erase_source::<two_hands::TwoHands>(),
        erase_source::<grammar::Grammar>(),
        erase_source::<image_threshold::ImageThreshold>(),
        erase_source::<plotterfun::Linescan>(),
        erase_source::<plotterfun::Subline>(),
        erase_source::<plotterfun::Margins>(),
        erase_source::<plotterfun::SquiggleLR>(),
        erase_source::<plotterfun::Longwave>(),
        erase_source::<plotterfun::Polyspiral>(),
        erase_source::<plotterfun::Waves>(),
        erase_source::<plotterfun::Halftone>(),
        erase_source::<plotterfun::Dots>(),
        erase_source::<linedraw::Linedraw>(),
        erase_source::<misremembered::Misremembered>(),
        erase_source::<brush::Brush>(),
        erase_source::<shape::Shape>(),
        erase_source::<venation::Venation>(),
        erase_source::<text::Text>(),
        erase_source::<text_fill::TextFill>(),
    ];
    // Fast marching: not bit-identical (crate::fm, RESULTS-rsfm.md), registered by
    // default; AXENGINE_RSFM=0 leaves both ids to the Python door.
    if crate::fm::enabled() {
        v.push(erase_source::<fast_marching::FastMarchingTopo>());
        v.push(erase_source::<fast_marching::FastMarchingContours>());
    }
    // on by default; AXENGINE_RSMAG=0 leaves the id to the Python door
    if magnetic_field::enabled() {
        v.push(erase_source::<magnetic_field::MagneticField>());
    }
    if homeostat_enabled() {
        v.push(erase_source::<homeostat::Homeostat>());
    }
    // Second Reading: bit-identical (RESULTS-rs2r.md), on by default;
    // AXENGINE_RS2R=0 leaves it to the Python door.
    if second_reading::enabled() {
        v.push(erase_source::<second_reading::SecondReading>());
    }
    // Line art (RESULTS-rsline.md), on by default; AXENGINE_RSLINE=0 leaves both
    // ids to the Python door.
    if lineart::enabled() {
        v.push(erase_source::<lineart::LineartEdges>());
        v.push(erase_source::<lineart::LineartHatch>());
    }
    v
}

/// A time-axis source's step report (`door.py`'s `extra.process`: `turn`,
/// `telemetry`, `trace`), for the sources the engine draws that have one.
/// `None`: the source has no report here (not ported, or not a process).
pub fn process_report(id: &str, params: &serde_json::Value) -> Option<Result<serde_json::Value, String>> {
    use crate::params::FromParams;
    match id {
        "homeostat" if homeostat_enabled() => {
            Some(homeostat::HomeostatParams::from_json(params).map(|p| homeostat::process(&p)))
        }
        "second_reading" if second_reading::enabled() => Some(second_reading::process_report(params)),
        _ => None,
    }
}
