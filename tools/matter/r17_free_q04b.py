from r17_free_q04 import *
import pickle
def soft_end(B, S, rng, a, b, side=None):
    "Ends drift slowly from line to line and each has its own unrest; the last few cm come loose in one or two shorter pieces."
    n = len(S); u = gaussian_filter1d(rng.normal(size=n), 14); u = (u - u.min()) / np.ptp(u); th = a + (b - a) * np.clip(.45 * u + .55 * rng.beta(1.3, 1.6, n), 0, 1)
    fe = LinearTriInterpolator(Triangulation(*B.R.T, B.T), np.log10(strain(B) + 1e-4)); out = []
    for q, t in zip(S, th):
        p = res(q["p"], 1.)
        if len(p) < 8: continue
        v = gaussian_filter1d(np.ma.filled(fe(*p.T), -4), 6) - (side(p) if side else 0); on = v > t
        for r in np.split(np.arange(len(p)), np.where(np.diff(on.astype(int)))[0] + 1):
            if on[r[0]] and len(r) > 22: out.append({**q, "p": p[r]})
    return out
if __name__ == "__main__":
    pk = Path(SC + "q04b.pkl")
    if pk.exists(): B = pickle.loads(pk.read_bytes())
    else: B = two(V[3], h=3.6); pk.write_bytes(pickle.dumps(B))
    rng = np.random.default_rng(5); k = 1.3
    S = inside(rows((-150, 40, 900, 560), .7, .4, "#17150F", .07), g.buffer(-.3))
    S = B.carry(soft_end(B, S, rng, -.75, .1, side=lambda p: np.clip((150 - p[:, 0]) / 160, 0, 1.5) * .5), 4.)
    S2 = place(S, np.radians(0), k, A([310, 225]), A([318, 225]))
    P = np.vstack([q["p"] for q in S2]); print(P.min(0), P.max(0))
    print(show("q04b", crop(S2, (14, 14, 566, 392)), T, boxes=[(270, 170, 90, 80), (120, 110, 90, 80)]))
    S3 = place(S, np.radians(-70), 1.25, A([310, 225]), A([210, 300])); P = np.vstack([q["p"] for q in S3]); print(P.min(0), P.max(0))
    look("q04b-st", crop(S3, (14, 14, 392, 566)), T, size=(420, 594))
