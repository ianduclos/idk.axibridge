"""r13 photo, 5: back and forth. The lines of one translation are read as a picture and translated again, the other way across, until something else is there."""
from r13_photo_lib import *
def dark(q, W, H, step=.5, w=.3, blur=1.2): return nd.gaussian_filter(np.minimum(lines_in(q, W, H, step) * w / step ** 1 , 2.), blur / step)
def again(m, W, H, n, times, floor=.04, slow=2., blur=1.5, power=1.3, keepall=False):
    "Across, then down, then across... each time from the drawing and no longer from the photograph."
    o = []; q = traffic(m, n[0], floor=floor, slow=slow)
    for i in range(times):
        o.append((q if i % 2 == 0 else flip(q))); d = dark(o[-1], W, H, blur=blur) ** power; q = traffic(d.T if i % 2 == 0 else d, n[(i + 1) % 2], floor=floor, slow=slow)
    return o
def test():
    a = photo("lightning-02"); W, H = 600., 400.; m = np.clip(lay(a, W, H) - .15, 0, 1) ** 2.2; o = again(m, W, H, (200, 300), 9); ims = [draw(ink(q, .3), (W, H), 700) for q in o]; s = Image.new("RGB", (2100, 3 * ims[0].size[1]))
    for i, im in enumerate(ims): s.paste(im, (i % 3 * 700, i // 3 * im.size[1]))
    s.save(WORK / "again.jpg")
def n10_sixth_telling():
    "Lightning told across, then the drawing told downwards, then that drawing across, six times. The storm is gone; it has become rooms."
    a = photo("lightning-02"); W, H = 750., 500.; m = np.clip(lay(a, W, H) - .15, 0, 1) ** 2.2; return ink(flip(spare(flip(again(m, W, H, (240, 360), 6)[-1]))), .3), (W, H)
def n11_told_by_two():
    "An eaten bark told back and forth by two crews, red across and black down, each only ever seeing what the other drew last. Their last two tellings on one sheet."
    a = photo("insect-08", (.12, .15, .9, .85)); W, H = 700., 560.; m = np.clip(.62 - lay(a, W, H), 0, 1) ** 2; o = again(m, W, H, (130, 160), 5, floor=.03, slow=3., blur=2.5, power=1.6); return ink(spare(o[4], .4, 1.2), .4, RED) + ink(flip(spare(flip(o[3]), .4, 1.2)), .4, INK), (W, H)
if __name__ == "__main__":
    if "test" in sys.argv: test()
    run(globals())
