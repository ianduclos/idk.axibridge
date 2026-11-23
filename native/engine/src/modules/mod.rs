//! Ported modules, one file per Python module (or per small family).
//! Register a new port in [`effects`] / [`sources`] and add it to the parity
//! harness (`parity/cases.py`) in the same change.

use crate::registry::{erase_effect, erase_source, DynEffect, DynSource};

pub mod brush;
pub mod coherent_jitter;
pub mod continue_strokes;
pub mod depth_displace;
pub mod drawing;
pub mod eyelets;
pub mod fast_marching;
pub mod fat_tube;
pub mod flowfield;
pub mod freehand;
pub mod frozen;
pub mod glyphgram;
pub mod grammar;
pub mod hatch_fill;
pub mod image_threshold;
pub mod invert;
pub mod linedraw;
pub mod magnetic_field;
pub mod misremembered;
pub mod multipass;
pub mod offset_fill;
pub mod parasite_line;
pub mod pen;
pub mod ribbon;
pub mod ribbon_geometry;
pub mod ribbon_profile;
pub mod pixelgen;
pub mod plotterfun;
pub mod perspective;
pub mod shape;
pub mod shapes;
pub mod smoothen;
pub mod two_hands;

pub fn effects() -> Vec<DynEffect> {
    vec![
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
    ]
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
    v
}
