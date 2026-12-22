"""r13 photo: read a fixed-camera film once and keep only what moves.
For each frame: how much dark there is in every column (xt) and in every row (yt) of the frame, the floor point under the figure, and the figure's own small patch.
The figure is never drawn; these are its traffic. python r13_photo_film.py  -> .local/matter/out/r13-photo/work/film_*.npz"""
import subprocess, sys
import numpy as np
from pathlib import Path
from scipy import ndimage as nd
ROOT = Path(__file__).resolve().parents[2]; D = ROOT / ".local/gesture/corpus/dance/mb-hay-front"; WORK = ROOT / ".local/matter/out/r13-photo/work"
FILMS = dict(a="D02T03_Ros_sync_Center_Small.mp4", b="D05T03_Janine_sync_Center_Small.mp4"); W, H = 720, 406
def frames(f, fps=None, n=None):
    c = ["ffmpeg", "-v", "error", "-threads", "2", "-i", str(f)] + (["-vf", f"fps={fps}"] if fps else []) + ["-f", "rawvideo", "-pix_fmt", "gray", "-"]
    p = subprocess.Popen(c, stdout=subprocess.PIPE)
    while True:
        b = p.stdout.read(W * H)
        if len(b) < W * H: break
        yield np.frombuffer(b, np.uint8).reshape(H, W)
def read(k):
    f = D / FILMS[k]; bg = np.median(np.stack(list(frames(f, "1/8"))), 0).astype(np.float32)
    top = 60; xt, yt, at = [], [], []
    for im in frames(f, "12.5"):
        d = bg - im; d[:top] = 0; d[395:] = 0; m = nd.uniform_filter(d, 3) > 28; lab, n = nd.label(m)
        if n:
            s = nd.sum(m, lab, range(1, n + 1)); i = int(np.argmax(s)) + 1; o = nd.find_objects(lab)[i - 1]
            if s[i - 1] > 40:
                y0, x0, y1, x1 = max(top, o[0].start - 8), max(0, o[1].start - 12), min(395, o[0].stop + 8), min(W, o[1].stop + 12); v = np.zeros_like(d); v[y0:y1, x0:x1] = np.clip(d[y0:y1, x0:x1] - 14, 0, 120) * m[y0:y1, x0:x1]
                foot = o[0].stop; fx = np.nonzero(m[foot - 4:foot, o[1]].any(0))[0].mean() + o[1].start
                xt.append(v.sum(0)); yt.append(v.sum(1)); at.append((fx, foot, s[i - 1], o[1].start, o[1].stop, o[0].start)); continue
        xt.append(np.zeros(W)); yt.append(np.zeros(H)); at.append((np.nan,) * 6)
    np.savez_compressed(WORK / f"film_{k}.npz", xt=np.array(xt, np.float32), yt=np.array(yt, np.float32), at=np.array(at, np.float32), bg=bg)
    print(k, len(xt), "frames; seen in", np.isfinite(np.array(at)[:, 0]).mean())
if __name__ == "__main__":
    for k in sys.argv[1:] or FILMS: read(k)
