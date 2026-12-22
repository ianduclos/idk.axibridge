"""The finished sheets through the viewer: share of the drawing's contrast (luminance, rms) still there, at a distance or beside the gaze. python r13_eye_check.py n03"""
from r13_eye_lens import *
G = dict(n03=(255, 290), n04=(330, 430))
for n in sys.argv[1:]:
    f = next((OUT / T / "all").glob(n + "*.jpg")); size = json.loads(f.with_suffix(".json").read_text())["size"]; im = Image.open(f); im.thumbnail((1300, 1300)); L = lin(np.array(im)); k = size[0] / L.shape[1]; y, x = np.mgrid[:L.shape[0], :L.shape[1]]
    c = lambda v, m=slice(None): v[..., 1][m].std(); r = [f"{d} m {c(see(L, size, d)) / c(L):.2f}" for d in (.4, 1., 3., 8.)] + [f"2 dioptres off at 1 m {c(see(L, size, 1., dioptres=2.)) / c(L):.2f}"]
    if n in G:
        far = np.hypot(x * k - G[n][0], y * k - G[n][1]) > 200
        for d in (.4, 1.): v = see(L, size, d, G[n]); r.append(f"held still at {d} m, beyond 200 mm: {c(v, far) / c(L, far):.2f}")
        show(n + "-held", v, h=700)
    print(f.stem, "|", ", ".join(r), flush=True)
