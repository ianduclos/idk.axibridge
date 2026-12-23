"""Q3: pens that refuse each other. A pen lifts wherever it would land on ink that is already there: the moire decides the breaks."""
from r14_fields_lib import *
from scipy import ndimage as nd
def ink(S, w, size, ppmm=10):
    "Distance (mm) from every place to the middle of the nearest stroke in S."
    from PIL import Image, ImageDraw
    im = Image.new("L", (size[0] * ppmm, size[1] * ppmm), 255); d = ImageDraw.Draw(im)
    for s in S: d.line([tuple(v) for v in s["p"] * ppmm - .5], fill=0, width=1)
    a = nd.distance_transform_edt(np.array(im)).astype(np.float32) / ppmm; a = nd.gaussian_filter(a, 1.8)   # else the pixels make the pen stutter where it only just fits
    return lambda q: nd.map_coordinates(a, [q[:, 1] * ppmm - .5, q[:, 0] * ppmm - .5], order=1, mode="nearest")
def a03():
    "Red lies whole. Blue, bent a little differently by a hidden drawing, is laid only where it does not touch red; yellow only where it touches neither. No dash was planned: every break is a place where two pens would have met."
    W, H = L.A2; w = weather(5, W, H, 55); v = weather(21, W, H, 40); Z = hand("matisse", 11, 2.4, (70, 40, 450, 340)); g = haze(Z, W, H, 16, 7)
    bend = lambda q: np.c_[0 * q[:, 0], 22 * w.at(q)]
    F = Field(-.22, 2.6, bend); S = F.lay("#D8412F", .7, 3.5 * F.at(v.at)); 
    a = F.moved(6.5 * F.at(g.at) + 1.0); d = ink(S, .7, L.A2); B = F.lay("#2B63B0", .7, a, F.at(d, a) - .74, least=.6)
    G = Field(-.19, 2.6, bend); a = G.moved(-5 * G.at(g.at) + 6 * G.at(v.at)); e = ink(B, .7, L.A2); Y = G.lay("#E8B21C", .7, a, np.minimum(G.at(d, a), G.at(e, a)) - .74, least=.6)
    return S + B + Y
if __name__ == "__main__": S = a03(); show("q3", S, boxes=[(200, 120, 110, 80), (420, 260, 110, 80)])
