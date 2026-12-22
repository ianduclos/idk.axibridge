"""r13 photo, 1: conserved lines."""
from r13_photo_lib import *
def n01_all_through_the_bolt():
    "Three hundred lines must all get past a lightning photograph without stopping or crossing."
    a = photo("lightning-02"); W, H = 600., 400.; m = np.clip(lay(a, W, H) - .15, 0, 1) ** 2.2; return ink(spare(traffic(m, 300, floor=.03)), .3), (W, H)
def n02_three_wants():
    "The colours of a photograph as three crews who each have to get everybody across. Where the picture is grey they walk together."
    a = photo("lightning-07", rgb=True); W, H = 600., 380.; o = []
    for i, c in enumerate((CYAN, MAGENTA, YELLOW)): o += ink(traffic(lay(1 - a[..., i], W, H) ** 2, 150, floor=.03), .4, c)
    return o, (W, H)
def n03_down_the_leaf():
    "Lines falling through an eaten leaf: the holes want them."
    a = photo("leaf-eaten-white-oak"); W, H = 500., 335.; m = np.clip(.45 - lay(a, W, H), 0, 1) ** 1.3; return ink(flip(spare(traffic(m.T, 260, floor=.02, slow=1.))), .3), (W, H)
if __name__ == "__main__":
    run(globals())
    if "check" in sys.argv:
        m = np.clip(lay(photo("lightning-02"), 600, 400) - .15, 0, 1) ** 2.2; q = traffic(m, 300, floor=.03); y = np.stack([p[:, 1] for p in q]); print("never cross:", (np.diff(y, axis=0) >= 0).all())
        k = 4.; g = np.zeros((100, 1200)); np.add.at(g, ((y / k).astype(int).clip(0, 99), np.broadcast_to(np.arange(1200), y.shape)), 1); w = m / m.mean() + .03; w = nd.gaussian_filter1d(w, 4, axis=1, mode="nearest"); w = w.reshape(100, 8, 1200).sum(1); w /= w.sum(0); print("lines per cell against share of the column's want, r =", np.corrcoef(g.ravel() / 300, w.ravel())[0, 1])
