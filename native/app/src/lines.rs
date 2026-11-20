//! The canvas's line renderer: the drawing's polylines kept on the GPU and drawn by a paint callback.
//!
//! egui tessellates a `Shape::line` on the CPU every frame, which cost about 75 ms a frame at a million vertices and
//! overflowed egui's buffers near 2.5 million. Here each drawing's points are copied once, off the UI thread, into
//! flat arrays ([`Geometry::build`]), uploaded once into GPU storage buffers the first frame they are shown, and drawn
//! every frame by one instanced draw per run of visible chunks: each segment is a quad expanded in the vertex shader
//! to the pen's width on screen, and the fragment shader shades it by its distance to the segment, so the ends and
//! joins come out round and the edge is anti-aliased over one device pixel, as egui's feathering does. Pan, zoom,
//! rotation and a drag's display transform are a uniform per layer: nothing is rebuilt when the view moves.
//!
//! The pipeline needs the window's surface format, which only eframe's creation context has: `main.rs` hands its
//! render state to [`install`]. Without it (another renderer, or `AXIBRIDGE_LINES=shapes`) the canvas keeps
//! painting egui shapes, [`available`] says which.

use crate::canvas::Line;
use craft_behavior::kurbo::{Affine, Rect as DocRect};
use eframe::egui_wgpu::{self, CallbackResources, CallbackTrait, ScreenDescriptor, wgpu};
use egui::Color32;
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::{Arc, Mutex, Weak};

/// Marks the end of a polyline in the point arrays: a segment that touches it is not drawn.
const BREAK: f32 = -1.0e30;
/// About this many points per chunk, the unit that is culled against the view.
const CHUNK_POINTS: usize = 16_384;
/// At most this many points per storage buffer (32 MB), well under the binding limit of any device.
const BLOCK_POINTS: usize = 4 << 20;
/// The stride of one layer's uniforms in the dynamic uniform buffer (the usual offset alignment).
const UNIFORM_STRIDE: u64 = 256;

static READY: AtomicBool = AtomicBool::new(false);
static NEXT_ID: AtomicU64 = AtomicU64::new(1);

/// Whether the GPU renderer is installed: false before the window exists, with another renderer, and with
/// `AXIBRIDGE_LINES=shapes`.
pub fn available() -> bool {
    READY.load(Ordering::Relaxed)
}

/// A range of segments that is culled as one: instances `start..end` of its block, each the segment from point `i`
/// to point `i + 1`, inside `bounds` (millimetres).
pub struct Chunk {
    block: u32,
    start: u32,
    end: u32,
    bounds: DocRect,
}

/// One layer's lines in a geometry, in drawing order.
pub struct Run {
    pub layer: usize,
    color: Color32,
    width_mm: f64,
    chunks: Vec<Chunk>,
}

impl Run {
    pub fn width_mm(&self) -> f64 {
        self.width_mm
    }
}

/// A drawing's polylines as the GPU takes them: point arrays (each polyline followed by a break) in blocks, and the
/// layers' runs over them. Immutable once built; the GPU copy lives as long as the geometry does.
pub struct Geometry {
    id: u64,
    /// The points, until they are uploaded.
    blocks: Mutex<Option<Vec<Vec<[f32; 2]>>>>,
    pub runs: Vec<Run>,
    /// Bytes the GPU holds for it.
    pub bytes: usize,
}

impl Geometry {
    /// The geometry of `lines`, which come grouped by layer in drawing order (a run per group).
    pub fn build(lines: &[Line]) -> Arc<Geometry> {
        let mut blocks: Vec<Vec<[f32; 2]>> = vec![Vec::new()];
        let mut runs: Vec<Run> = Vec::new();
        for line in lines {
            if runs.last().is_none_or(|run| run.layer != line.layer) {
                runs.push(Run { layer: line.layer, color: line.color, width_mm: line.width_mm, chunks: Vec::new() });
            }
            let run = runs.last_mut().expect("a run was just pushed");
            // A polyline longer than a chunk is cut into pieces that share their end points.
            let mut from = 0;
            while from + 1 < line.points.len() {
                let to = (from + CHUNK_POINTS).min(line.points.len());
                let piece = &line.points[from..to];
                if blocks.last().is_some_and(|block| block.len() + piece.len() + 1 > BLOCK_POINTS) {
                    blocks.push(Vec::new());
                }
                let block_at = (blocks.len() - 1) as u32;
                let block = blocks.last_mut().expect("there is a block");
                let start = block.len() as u32;
                block.extend(piece.iter().map(|p| [p.x as f32, p.y as f32]));
                block.push([BREAK, BREAK]);
                let end = (block.len() - 1) as u32;
                let bounds = piece.iter().fold(DocRect::from_points(piece[0], piece[0]), |acc, p| acc.union_pt(*p));
                match run.chunks.last_mut() {
                    // Joined to the chunk before when it ends just before this piece and is not full yet.
                    Some(chunk) if chunk.block == block_at && chunk.end + 1 == start && ((end - chunk.start) as usize) < CHUNK_POINTS => {
                        chunk.end = end;
                        chunk.bounds = chunk.bounds.union(bounds);
                    }
                    _ => run.chunks.push(Chunk { block: block_at, start, end, bounds }),
                }
                from = to - 1;
            }
        }
        let bytes = blocks.iter().map(|block| block.len() * 8).sum();
        Arc::new(Geometry { id: NEXT_ID.fetch_add(1, Ordering::Relaxed), blocks: Mutex::new(Some(blocks)), runs, bytes })
    }
}

/// What one layer is drawn with: millimetres to device pixels, its colour, its width in device pixels.
#[derive(Clone, Copy)]
struct Look {
    to_px: [f32; 6],
    color: [f32; 4],
    width_px: f32,
}

/// One draw: instances `start..end` of a block of a geometry, with a layer's look.
struct Draw {
    geometry: usize,
    block: u32,
    start: u32,
    end: u32,
    look: usize,
}

/// A frame's lines, built on the UI thread by [`Frame::add`] and handed to egui as a paint callback.
pub struct Frame {
    geometries: Vec<Arc<Geometry>>,
    looks: Vec<Look>,
    draws: Vec<Draw>,
    srgb: bool,
}

impl Frame {
    pub fn new() -> Frame {
        Frame { geometries: Vec::new(), looks: Vec::new(), draws: Vec::new(), srgb: SRGB.load(Ordering::Relaxed) }
    }

    /// Adds `run` of `geometry` drawn through `to_px` (millimetres to device pixels) at `width_px`, keeping only the
    /// chunks whose bounds, through `shown_by` (the layer's display transform), meet `visible` (millimetres).
    pub fn add(&mut self, geometry: &Arc<Geometry>, run: &Run, to_px: Affine, width_px: f64, shown_by: Option<Affine>, visible: DocRect) {
        let at = match self.geometries.iter().position(|held| Arc::ptr_eq(held, geometry)) {
            Some(at) => at,
            None => {
                self.geometries.push(Arc::clone(geometry));
                self.geometries.len() - 1
            }
        };
        let look = self.looks.len();
        let mut added = false;
        for chunk in &run.chunks {
            let bounds = shown_by.map_or(chunk.bounds, |m| m.transform_rect_bbox(chunk.bounds));
            if !bounds.overlaps(visible) {
                continue;
            }
            added = true;
            match self.draws.last_mut() {
                // Chunks next to each other in one block go in one draw; the segment across the break is not drawn.
                Some(draw) if draw.look == look && draw.geometry == at && draw.block == chunk.block && draw.end + 1 >= chunk.start => draw.end = chunk.end,
                _ => self.draws.push(Draw { geometry: at, block: chunk.block, start: chunk.start, end: chunk.end, look }),
            }
        }
        if added {
            let [a, b, c, d, e, f] = to_px.as_coeffs().map(|v| v as f32);
            self.looks.push(Look { to_px: [a, b, c, d, e, f], color: color_of(run.color, self.srgb), width_px: width_px as f32 });
        }
    }

    pub fn is_empty(&self) -> bool {
        self.draws.is_empty()
    }

    /// The paint callback over `rect` (the canvas, in points).
    pub fn callback(self, rect: egui::Rect) -> egui::Shape {
        egui::Shape::Callback(egui_wgpu::Callback::new_paint_callback(rect, self))
    }
}

/// The run's colour as the shader writes it: egui's colours are gamma-encoded, written as they are to the usual
/// (non-sRGB) surface; an sRGB surface wants them linear.
fn color_of(color: Color32, srgb: bool) -> [f32; 4] {
    let [r, g, b, a] = color.to_array();
    if srgb {
        let rgba = egui::Rgba::from(color);
        [rgba.r(), rgba.g(), rgba.b(), rgba.a()]
    } else {
        [f32::from(r) / 255.0, f32::from(g) / 255.0, f32::from(b) / 255.0, f32::from(a) / 255.0]
    }
}

static SRGB: AtomicBool = AtomicBool::new(false);

// -- the GPU side ---------------------------------------------------------------------------------------------------

/// A geometry's storage buffers on the GPU and their bind groups.
struct Uploaded {
    id: u64,
    owner: Weak<Geometry>,
    groups: Vec<wgpu::BindGroup>,
    _buffers: Vec<wgpu::Buffer>,
}

/// What the renderer keeps in egui's callback resources.
struct Gpu {
    pipeline: wgpu::RenderPipeline,
    look_layout: wgpu::BindGroupLayout,
    points_layout: wgpu::BindGroupLayout,
    looks: wgpu::Buffer,
    looks_group: wgpu::BindGroup,
    looks_capacity: u64,
    uploaded: Vec<Uploaded>,
}

const SHADER: &str = r"
struct Look {
    m: vec4<f32>,      // a, b, c, d: millimetres to device pixels
    t: vec4<f32>,      // e, f, screen width and height in device pixels
    color: vec4<f32>,  // straight colour, as the target takes it
    width: vec4<f32>,  // width in device pixels
};

@group(0) @binding(0) var<uniform> look: Look;
@group(1) @binding(0) var<storage, read> points: array<vec2<f32>>;

struct Out {
    @builtin(position) position: vec4<f32>,
    @location(0) @interpolate(flat) a: vec2<f32>,
    @location(1) @interpolate(flat) b: vec2<f32>,
};

fn to_px(p: vec2<f32>) -> vec2<f32> {
    return vec2<f32>(look.m.x * p.x + look.m.z * p.y + look.t.x, look.m.y * p.x + look.m.w * p.y + look.t.y);
}

@vertex
fn vs_main(@builtin(vertex_index) corner: u32, @builtin(instance_index) segment: u32) -> Out {
    var out: Out;
    let p0 = points[segment];
    let p1 = points[segment + 1u];
    if (p0.x < -1.0e29 || p1.x < -1.0e29) {
        // A break: every corner at one point outside the target, nothing drawn.
        out.position = vec4<f32>(-2.0, -2.0, 0.0, 1.0);
        out.a = vec2<f32>(0.0, 0.0);
        out.b = vec2<f32>(0.0, 0.0);
        return out;
    }
    let a = to_px(p0);
    let b = to_px(p1);
    // Half the width and the one-pixel fringe the edge fades over.
    let reach = look.width.x * 0.5 + 1.0;
    let along = b - a;
    let length = length(along);
    var dir = vec2<f32>(1.0, 0.0);
    if (length > 1.0e-6) {
        dir = along / length;
    }
    let normal = vec2<f32>(-dir.y, dir.x);
    var ends = array<f32, 6>(0.0, 1.0, 1.0, 0.0, 1.0, 0.0);
    var sides = array<f32, 6>(-1.0, -1.0, 1.0, -1.0, 1.0, 1.0);
    let end = ends[corner];
    let side = sides[corner];
    var at = a - dir * reach;
    if (end > 0.5) {
        at = b + dir * reach;
    }
    at = at + normal * (reach * side);
    out.position = vec4<f32>(at.x / look.t.z * 2.0 - 1.0, 1.0 - at.y / look.t.w * 2.0, 0.0, 1.0);
    out.a = a;
    out.b = b;
    return out;
}

@fragment
fn fs_main(in: Out) -> @location(0) vec4<f32> {
    let p = in.position.xy;
    let along = in.b - in.a;
    let length2 = dot(along, along);
    var t = 0.0;
    if (length2 > 1.0e-12) {
        t = clamp(dot(p - in.a, along) / length2, 0.0, 1.0);
    }
    let distance = length(p - (in.a + along * t));
    // egui's feathering: opaque to half the width less half a pixel, nothing past half the width plus half a pixel.
    let coverage = clamp(look.width.x * 0.5 + 0.5 - distance, 0.0, 1.0);
    if (coverage <= 0.0) {
        discard;
    }
    let alpha = look.color.a * coverage;
    return vec4<f32>(look.color.rgb * alpha, alpha);
}
";

/// Builds the pipeline for the window's surface and leaves it in egui's callback resources. `msaa` and `depth` are
/// eframe's own (the canvas draws into egui's render pass).
pub fn install(state: &egui_wgpu::RenderState, msaa: u32, depth: Option<wgpu::TextureFormat>) {
    if std::env::var("AXIBRIDGE_LINES").is_ok_and(|value| value == "shapes") {
        return;
    }
    let device = &state.device;
    let format = state.target_format;
    SRGB.store(format.is_srgb(), Ordering::Relaxed);
    let module = device.create_shader_module(wgpu::ShaderModuleDescriptor { label: Some("axibridge_lines"), source: wgpu::ShaderSource::Wgsl(SHADER.into()) });
    let look_layout = device.create_bind_group_layout(&wgpu::BindGroupLayoutDescriptor {
        label: Some("axibridge_lines_look"),
        entries: &[wgpu::BindGroupLayoutEntry {
            binding: 0,
            visibility: wgpu::ShaderStages::VERTEX | wgpu::ShaderStages::FRAGMENT,
            ty: wgpu::BindingType::Buffer { ty: wgpu::BufferBindingType::Uniform, has_dynamic_offset: true, min_binding_size: std::num::NonZeroU64::new(64) },
            count: None,
        }],
    });
    let points_layout = device.create_bind_group_layout(&wgpu::BindGroupLayoutDescriptor {
        label: Some("axibridge_lines_points"),
        entries: &[wgpu::BindGroupLayoutEntry {
            binding: 0,
            visibility: wgpu::ShaderStages::VERTEX,
            ty: wgpu::BindingType::Buffer { ty: wgpu::BufferBindingType::Storage { read_only: true }, has_dynamic_offset: false, min_binding_size: None },
            count: None,
        }],
    });
    let layout = device.create_pipeline_layout(&wgpu::PipelineLayoutDescriptor {
        label: Some("axibridge_lines"),
        bind_group_layouts: &[Some(&look_layout), Some(&points_layout)],
        immediate_size: 0,
    });
    let pipeline = device.create_render_pipeline(&wgpu::RenderPipelineDescriptor {
        label: Some("axibridge_lines"),
        layout: Some(&layout),
        vertex: wgpu::VertexState { module: &module, entry_point: Some("vs_main"), buffers: &[], compilation_options: wgpu::PipelineCompilationOptions::default() },
        primitive: wgpu::PrimitiveState { topology: wgpu::PrimitiveTopology::TriangleList, cull_mode: None, ..wgpu::PrimitiveState::default() },
        depth_stencil: depth.map(|format| wgpu::DepthStencilState {
            format,
            depth_write_enabled: Some(false),
            depth_compare: Some(wgpu::CompareFunction::Always),
            stencil: wgpu::StencilState::default(),
            bias: wgpu::DepthBiasState::default(),
        }),
        multisample: wgpu::MultisampleState { count: msaa.max(1), mask: !0, alpha_to_coverage_enabled: false },
        fragment: Some(wgpu::FragmentState {
            module: &module,
            entry_point: Some("fs_main"),
            // Premultiplied, as egui blends.
            targets: &[Some(wgpu::ColorTargetState {
                format,
                blend: Some(wgpu::BlendState {
                    color: wgpu::BlendComponent { src_factor: wgpu::BlendFactor::One, dst_factor: wgpu::BlendFactor::OneMinusSrcAlpha, operation: wgpu::BlendOperation::Add },
                    alpha: wgpu::BlendComponent { src_factor: wgpu::BlendFactor::OneMinusDstAlpha, dst_factor: wgpu::BlendFactor::One, operation: wgpu::BlendOperation::Add },
                }),
                write_mask: wgpu::ColorWrites::ALL,
            })],
            compilation_options: wgpu::PipelineCompilationOptions::default(),
        }),
        multiview_mask: None,
        cache: None,
    });
    let (looks, looks_group) = looks_buffer(device, &look_layout, 64);
    let gpu = Gpu { pipeline, look_layout, points_layout, looks, looks_group, looks_capacity: 64, uploaded: Vec::new() };
    state.renderer.write().callback_resources.insert(gpu);
    READY.store(true, Ordering::Relaxed);
}

fn looks_buffer(device: &wgpu::Device, layout: &wgpu::BindGroupLayout, capacity: u64) -> (wgpu::Buffer, wgpu::BindGroup) {
    let buffer = device.create_buffer(&wgpu::BufferDescriptor {
        label: Some("axibridge_lines_looks"),
        size: capacity * UNIFORM_STRIDE,
        usage: wgpu::BufferUsages::UNIFORM | wgpu::BufferUsages::COPY_DST,
        mapped_at_creation: false,
    });
    let group = device.create_bind_group(&wgpu::BindGroupDescriptor {
        label: Some("axibridge_lines_looks"),
        layout,
        entries: &[wgpu::BindGroupEntry { binding: 0, resource: wgpu::BindingResource::Buffer(wgpu::BufferBinding { buffer: &buffer, offset: 0, size: std::num::NonZeroU64::new(64) }) }],
    });
    (buffer, group)
}

fn as_bytes<T>(values: &[T]) -> &[u8] {
    // SAFETY: only called with plain f32 arrays, which have no padding and any bit pattern is a valid u8.
    unsafe { std::slice::from_raw_parts(values.as_ptr().cast::<u8>(), std::mem::size_of_val(values)) }
}

impl CallbackTrait for Frame {
    fn prepare(&self, device: &wgpu::Device, queue: &wgpu::Queue, screen: &ScreenDescriptor, _: &mut wgpu::CommandEncoder, resources: &mut CallbackResources) -> Vec<wgpu::CommandBuffer> {
        let Some(gpu) = resources.get_mut::<Gpu>() else { return Vec::new() };
        // A geometry nobody holds any more frees its buffers.
        gpu.uploaded.retain(|uploaded| uploaded.owner.strong_count() > 0);
        for geometry in &self.geometries {
            if gpu.uploaded.iter().any(|uploaded| uploaded.id == geometry.id) {
                continue;
            }
            let Some(blocks) = geometry.blocks.lock().ok().and_then(|mut held| held.take()) else { continue };
            let mut buffers = Vec::new();
            let mut groups = Vec::new();
            for block in &blocks {
                // An empty block still binds a buffer of one point.
                let data: &[[f32; 2]] = if block.is_empty() { &[[BREAK, BREAK]] } else { block };
                let buffer = wgpu::util::DeviceExt::create_buffer_init(
                    device,
                    &wgpu::util::BufferInitDescriptor { label: Some("axibridge_lines_points"), contents: as_bytes(data), usage: wgpu::BufferUsages::STORAGE },
                );
                groups.push(device.create_bind_group(&wgpu::BindGroupDescriptor {
                    label: Some("axibridge_lines_points"),
                    layout: &gpu.points_layout,
                    entries: &[wgpu::BindGroupEntry { binding: 0, resource: buffer.as_entire_binding() }],
                }));
                buffers.push(buffer);
            }
            gpu.uploaded.push(Uploaded { id: geometry.id, owner: Arc::downgrade(geometry), groups, _buffers: buffers });
        }
        let needed = self.looks.len() as u64;
        if needed > gpu.looks_capacity {
            let capacity = needed.next_power_of_two();
            (gpu.looks, gpu.looks_group) = looks_buffer(device, &gpu.look_layout, capacity);
            gpu.looks_capacity = capacity;
        }
        let [width, height] = screen.size_in_pixels.map(|v| v as f32);
        let mut data = vec![0f32; self.looks.len() * (UNIFORM_STRIDE as usize / 4)];
        for (at, look) in self.looks.iter().enumerate() {
            let [a, b, c, d, e, f] = look.to_px;
            let values = [a, b, c, d, e, f, width, height, look.color[0], look.color[1], look.color[2], look.color[3], look.width_px, 0.0, 0.0, 0.0];
            let start = at * (UNIFORM_STRIDE as usize / 4);
            data[start..start + 16].copy_from_slice(&values);
        }
        if !data.is_empty() {
            queue.write_buffer(&gpu.looks, 0, as_bytes(&data));
        }
        Vec::new()
    }

    fn paint(&self, info: egui::PaintCallbackInfo, pass: &mut wgpu::RenderPass<'static>, resources: &CallbackResources) {
        let Some(gpu) = resources.get::<Gpu>() else { return };
        // The whole target: the shader maps to device pixels of the window, and egui's scissor clips to the canvas.
        pass.set_viewport(0.0, 0.0, info.screen_size_px[0] as f32, info.screen_size_px[1] as f32, 0.0, 1.0);
        pass.set_pipeline(&gpu.pipeline);
        let mut bound_look = None;
        let mut bound_block = None;
        for draw in &self.draws {
            let geometry = &self.geometries[draw.geometry];
            let Some(uploaded) = gpu.uploaded.iter().find(|uploaded| uploaded.id == geometry.id) else { continue };
            let Some(group) = uploaded.groups.get(draw.block as usize) else { continue };
            if bound_look != Some(draw.look) {
                pass.set_bind_group(0, &gpu.looks_group, &[(draw.look as u64 * UNIFORM_STRIDE) as u32]);
                bound_look = Some(draw.look);
            }
            if bound_block != Some((geometry.id, draw.block)) {
                pass.set_bind_group(1, group, &[]);
                bound_block = Some((geometry.id, draw.block));
            }
            pass.draw(0..6, draw.start..draw.end);
        }
    }
}
