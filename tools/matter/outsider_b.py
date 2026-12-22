"""B: first shutter probes, differences of kind."""
from outsider_shutter import *
C = cam(.5, .35)
def sv(name, st, seed=0, **par): save(T, name, st, S, seed, par, pen=.3)

# b01 one cube, spinning on a vertical axis while a slit crosses the sheet
sv("b01-cube-slit", expose([Body(*box(110, 110, 110), axis=(0, 1, 0), turns=1.5, at=(150, 109, 0))], slit(), C))
# b02 wheel in its own plane
sv("b02-wheel-slit", expose([Body(*wheel(90, 12), turns=2.5, at=(150, 109, 0))], slit()))
# b03 five equal boxes, each turning a little faster
bs = [Body(*box(34, 60, 34), axis=(0, 1, 0), turns=i * 3., at=(40 + i * 55, 109, 0)) for i in range(5)]
sv("b03-five-boxes", expose(bs, slit(), cam(.4, .4)))
# b04 a recorded line (wild a05) as a flat wire, turning in the plane under the slit
p = resample(r1("wild/a05-reads-itself", 0), n=1500); p = (p - p.mean(0)) * .8
sv("b04-recorded-line-turning", expose([Body(*poly(p), turns=.6, at=(150, 109, 0))], slit()), seed=5)
# b05 the same line, turning about a vertical axis (3D) three times
sv("b05-recorded-line-revolving", expose([Body(*poly(p), axis=(0, 1, 0), turns=3, at=(150, 109, 0))], slit(), cam(0, .3)), seed=5)
# b06 radar: the exposure sweeps round a centre; a frame tumbles
sv("b06-box-radar", expose([Body(*box(150, 100, 80), axis=(1, 1, .3), turns=2, at=(150, 109, 0))], radar(150, 109), C))
# b07 ripple: exposure spreads from a point; wheel turns
sv("b07-wheel-ripple", expose([Body(*wheel(95, 16), turns=1.2, at=(150, 109, 0))], ripple(110, 90, 190)))
# b08 a box that runs along with the slit, tumbling: photo-finish
sv("b08-box-runs-with-slit", expose([Body(*box(30, 50, 40), axis=(.3, 1, .2), turns=9, at=(-10, 109, 0), vel=(300, 0, 0))], slit(), C))
# b09 the box runs against the slit: many thin copies
sv("b09-box-swings", expose([Body(*box(60, 90, 60), axis=(0, 1, .2), turns=4, at=(150, 109, 0), move=lambda t: np.c_[110 * np.sin(2 * np.pi * 9 * t), 0 * t, 0 * t])], slit(), C))
