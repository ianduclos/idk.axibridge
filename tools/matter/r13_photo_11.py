"""r13 photo, 11: avoidance, and conversation."""
from r13_photo_lib import *
from r13_photo_5 import dark
from r13_photo_6 import film, seats
def n23_nobody_wants_to_be_in_the_picture():
    "The crew again, but now each line would do anything not to be where the light was. A discharge in a block of plastic opens the sheet."
    W, H = 640., 640.; a = nd.gaussian_filter(lay(photo("lichtenberg-02", (.03, .03, .97, .97)), W, H), 1.2); v = (a - a.min()) / np.ptp(a); m = np.exp(-6.5 * v); return ink(spare(traffic(m, 230, floor=.0, slow=1.5), .4, 1.4), .4), (W, H)
def n24_two_films_in_conversation():
    "One performer's forty minutes run across, the other's run down. Each crew hears its own film and, louder every round, what the other crew drew last. After five rounds they still do not agree."
    S = 680.; st = .5; N = int(S / st); m = {}
    for k in "ab": z = nd.gaussian_filter1d(seats(film(k)[0], S, N), 5, axis=1); z = np.maximum(nd.zoom(z[:, 60:680], (1, N / 620), order=1), 0).T; m[k] = z / z.mean()
    d = None; o = []
    for i in range(5):
        k = "ab"[i % 2]; w = m[k] if d is None else m[k] / (1 + i * .5) + (d if i % 2 == 0 else d.T) * (.8 + .5 * i); q = traffic(w, 120, floor=.35, slow=3.); q = q if i % 2 == 0 else flip(q); o.append(q); d = dark(q, S, S, blur=2.5) ** 1.4; d /= d.mean()
    return full(ink(spare(o[-1], .5, 1.3), .5, BLUE) + ink(flip(spare(flip(o[-2]), .5, 1.3)), .5, INK), (S, S), 3.), (S, S)
if __name__ == "__main__": run(globals())
