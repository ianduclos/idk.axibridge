"""q11 again: the same rows and the same pushes, but the line has thickness, may not lie on itself, and breaks when it is stretched."""
from r4_kimono_lib import *; from r4_kimono_push import wander; from r4_kimono_beads import Field
r=np.random.default_rng(40); W,H=1100,800; g=blob(r,(500,390),300,5,.22,sq=.95); rows=scan(g,6.5,78); L=[]
for j,(y,l) in enumerate(rows): L+=list(l if j%2==0 else l[::-1])
F=Field(.9); F.add([np.array(L)+[0,25]])
for p,h,n,R,gr in [((120,585),-.35,620,46,.5),((820,85),2.0,420,24,.2),((430,785),-1.4,470,70,.6),((700,665),-2.6,520,15,0.),((300,115),.9,330,34,.9)]: F.shove(*wander(r,p,h,n,R,.02,grow=gr),W,H)
S=F.strokes(); save("q11-the-edge-must-hold-what-it-swept",S,(W,H),seed=40,px=3200,params=dict(thickness=.9,beads=len(F.P)))
