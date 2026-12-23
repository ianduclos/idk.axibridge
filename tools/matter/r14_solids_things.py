"""r14 solids: the things. Each is a node about 2 units across; faces have their own numbers."""
from r14_solids_lib import *
def annulus(R, r, h, n=0): return cyl(R, h) - cyl(r, h * 2)
def block_L(): return poly([[-1, -.75], [1, -.75], [1, -.1], [.45, -.1], [.45, .35], [1, .35], [1, .8], [-1, .8]], .32) - cyl(.24, 1).at((-.45, -.3, 0))
def wedge(): return poly([[-1, -.5], [1, -.5], [.55, .1], [-.2, .15], [-.5, .75], [-1, .6]], .42)
def comb(): return poly([[-1, -.5], [1, -.5], [1, .6], [.72, .6], [.72, -.1], [.3, -.1], [.3, .6], [0, .6], [0, -.1], [-.42, -.1], [-.42, .6], [-1, .6]], .22)
def stair(): return poly([[-1, -.8], [1, -.8], [1, -.35], [.4, -.35], [.4, .1], [-.2, .1], [-.2, .55], [-.6, .55], [-.6, 1], [-1, 1]], .45)
def slab_hole(): return box(1.1, .7, .13) - box(.3, .18, 1).at((.35, .2, 0), rotm(.4)) - cyl(.2, 1).at((-.55, -.25, 0))
def star(): 
    a = np.linspace(0, 2 * np.pi, 10, endpoint=False); r = np.where(np.arange(10) % 2, .42, 1.); return poly(np.c_[r * np.cos(a), r * np.sin(a) * .85], .2)
def cone(): return cyl(.75, .8, .18)
def spool(): return cyl(.8, .14).at((0, 0, -.6)) | cyl(.3, .6) | cyl(.6, .14).at((0, 0, .6))
def plank(): return box(1.3, .2, .09)
def cube(a=.7): return box(a, a, a)
def bite(): return box(.9, .7, .5) - cyl(.55, 2).at((.7, .5, 0))
def bentbar(): return box(.32, .2, 1.2).warp(bend(.9))
