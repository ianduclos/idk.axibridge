"""q02 last: the anomaly alone. The thread carries only straight bars. The cloth's width passes slowly through exact halves and wholes of the loom it was dyed for."""
from r4_kimono_q02 import *
W,H,p=600.,900.,1.5
g=unary_union([box(70,0,110,H),box(300,0,312,H),box(430,140,520,H*.8)]); I=dye(g,W,p)
def f(y):   # turns back exactly at W, and at W/2: the drift per row is zero there
    t=y/900
    return W*(.5+.5*(0.5+0.5*np.cos(2*np.pi*t*1.0))**1.35)+0*y
rows=600; save("q02-straight-bars-waisted-cloth",[q+[70,50] for q in weave(I,f,lambda y:W/2,p,rows)],(740,rows*p+100),px=3200,params=dict(width=W,waist=.5,bars=3))
