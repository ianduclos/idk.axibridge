"""A synthetic stand-in for Linedraw v3's model worker (`axibridge/linedraw/worker.py`), for check.py only.

The check's isolated config names this file's wrapper as the models' `python`, so the real runtime
(`axibridge/linedraw/runtime.py`: the request, the temporary folder, progress, validation, tracing, the evidence cache)
runs unchanged around it. In place of the learned models it writes mathematical evidence of the same shapes: the
line maps are the image's own smoothed edges (whiteness, 1 = paper), the foreground is the whole image, the normals
come from the luminance as a height field, and "detection" proposes one face region near the top centre. Nothing
here is a model or a model's output, and no image or weights are read beyond the request's own input.

    python linedraw_synthetic_worker.py REQUEST.json
"""

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, sobel


def detail_crop_bounds(region, width, height):
    """`worker.detail_crop_bounds`: a 35 % context expansion around a normalized guide, clipped to the source."""
    points = np.asarray(region["polygon"], float) * [width, height]
    lo, hi = points.min(axis=0), points.max(axis=0)
    center = (lo + hi) / 2
    radius = (hi - lo) * .675
    left = np.maximum(0, np.floor(center - radius)).astype(int)
    right = np.minimum([width, height], np.ceil(center + radius)).astype(int)
    right = np.maximum(left + 1, right)
    return int(left[0]), int(left[1]), int(right[0]), int(right[1])


def main(request_path):
    request_path = Path(request_path)
    directory = request_path.parent
    request = json.loads(request_path.read_text())
    image = Image.open(directory / "input.png").convert("RGB")
    w, h = image.size
    profile = request.get("profile", "standard")

    def progress(frac, message):
        tmp = directory / "progress.tmp"
        tmp.write_text(json.dumps(dict(fraction=frac, message=message)))
        tmp.replace(directory / "progress.json")

    faces = request["faces"]
    if request["detect"]:
        progress(0.02, "Finding face regions (synthetic)")
        faces = [{"id": "synthetic-face-1", "cx": 0.5, "cy": 0.32, "rx": 0.14, "ry": 0.18, "enabled": True, "origin": "automatic"}]
    (directory / "faces.json").write_text(json.dumps(faces))
    (directory / "diagnostics.json").write_text(json.dumps({"device": "synthetic"}))

    def infer(rgb, longside):
        factor = longside / max(rgb.size)
        size = tuple(max(8, int(round(d * factor / 4) * 4)) for d in rgb.size)
        grey = np.asarray(rgb.resize(size, Image.Resampling.BICUBIC).convert("L"), dtype=np.float32) / 255
        grey = gaussian_filter(grey, 1.0)
        edge = np.hypot(sobel(grey, 0), sobel(grey, 1))
        edge = edge / (edge.max() + 1e-6)
        return np.clip(1 - 1.5 * edge, 0, 1).astype(np.float32)

    def resized(arr, size):
        return np.clip(np.asarray(Image.fromarray(arr.astype(np.float32), mode="F").resize(size, Image.Resampling.BILINEAR), dtype=np.float32), 0, 1)

    result = {}
    progress(0.1, "Reading foreground (synthetic)")
    result["foreground"] = np.ones((h, w), np.float32)
    progress(0.2, "Reading whole-image contours (synthetic)")
    result["whole_native"] = infer(image, 1536 if profile == "regional_form" else 768)
    if profile == "regional_form":
        result["base_native"] = infer(image, 768)
    result["whole_lines"] = resized(result["whole_native"], (w, h))
    acc = np.zeros((h, w))
    weight = np.zeros((h, w))
    cw, ch = max(1, round(w * 0.64)), max(1, round(h * 0.64))
    for i, (x, y) in enumerate(((x, y) for y in [0, h - ch] for x in [0, w - cw])):
        progress(0.3 + i * 0.07, f"Reading detail crop {i + 1} of 4 (synthetic)")
        result[f"tile_{i}"] = infer(image.crop((x, y, x + cw, y + ch)), 512)
        result[f"tile_box_{i}"] = np.array([x, y, x + cw, y + ch])
        acc[y:y + ch, x:x + cw] += resized(result[f"tile_{i}"], (cw, ch))
        weight[y:y + ch, x:x + cw] += 1
    result["tiled_lines"] = (acc / np.maximum(weight, 1)).astype(np.float32)
    for i, face in enumerate(faces):
        if not face["enabled"]:
            continue
        progress(0.6, "Reading face detail (synthetic)")
        x0 = max(0, int((face["cx"] - face["rx"] * 1.35) * w))
        x1 = min(w, max(x0 + 1, int(np.ceil((face["cx"] + face["rx"] * 1.35) * w))))
        y0 = max(0, int((face["cy"] - face["ry"] * 1.35) * h))
        y1 = min(h, max(y0 + 1, int(np.ceil((face["cy"] + face["ry"] * 1.35) * h))))
        result[f"face_{i}"] = infer(image.crop((x0, y0, x1, y1)), 512)
        result[f"box_{i}"] = np.array([x0, y0, x1, y1])
    if profile == "regional_form":
        for i, region in enumerate(request.get("detail_regions", [])):
            if not region.get("enabled", True):
                continue
            progress(.65, f"Reading detail region {i + 1} (synthetic)")
            bounds = detail_crop_bounds(region, w, h)
            result[f"region_{i}"] = infer(image.crop(bounds), 512)
            result[f"region_box_{i}"] = np.array(bounds)
    grey = gaussian_filter(np.asarray(image.convert("L"), dtype=np.float32) / 255, 2.0)
    gy, gx = np.gradient(grey)
    normals = np.dstack([-gx * 8, -gy * 8, np.ones_like(grey)])
    result["normals"] = (normals / np.linalg.norm(normals, axis=2, keepdims=True)).astype(np.float32)
    progress(0.9, "Preparing drawing evidence (synthetic)")
    np.savez(directory / "output.npz", **result)


if __name__ == "__main__":
    main(sys.argv[-1])
