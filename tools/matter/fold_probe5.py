import sys
from fold_hand import *
def cum(seed,W,H,g,n,flap=0,ws=(.4,),want=.25,dlo=5,dhi=22,brk=1e9,shift=(0,0)):
    rng=np.random.default_rng(seed); pk=Packet(W,H); S=[]
    for i in range(n):
        for p in one(pk,g+np.array(shift)*i,brk=brk): S.append(dict(p=p,w=ws[i%len(ws)]))
        pk=more(pk,rng,dlo,dhi,flap,want=want)
    return S
def p21(k):
    g=spline([[20,150],[90,40],[170,150],[215,60],[285,90]],900); go(k,cum(21,300,218,g,14),(300,218),seed=21)
def p22(k):
    rng=np.random.default_rng(22); g=spline(rng.uniform(.1,.9,(8,2))*[218,300],1500); go(k,cum(22,218,300,g,9,ws=(.35,.35,1.6)),(218,300),seed=22)
def p23(k):
    rng=np.random.default_rng(23); S=[]; W=H=300
    for j,(pts,o,w) in enumerate([([[-.05,.3],[.3,.75],[.7,.2],[1.05,.6]],[-40,-37,-20,-3,0,4,30,55],.45),([[.4,-.05],[.6,.35],[.3,.7],[.6,1.05]],[-25,-21,9,12,40],.45)]):
        pk=mixed(rng,W,H,6,0,8,26); a,b=pk.box(); g=spline(a+(b-a)*np.array(pts),800)
        for r in rake(g,o): S+=[dict(p=p,w=w) for p in one(pk,r)]
    go(k,S,(W,H),seed=23)
def p24(k):
    rng=np.random.default_rng(24); S=[]; W,H=300,218
    pk=mixed(rng,W,H,3,2,8,26); a,b=pk.box(); g=spline(a+(b-a)*np.array([[0,.1],[.4,.8],[.6,.2],[1,.9]]),800)
    for r in rake(g,[-30,-26,-22,-9,-5,14,17,20,42]): S+=[dict(p=p,w=.4) for p in one(pk,r)]
    go(k,S,(W,H),seed=24)
def p25(k):
    g=np.array([[30,109],[270,109]]); go(k,cum(25,300,218,g,26,flap=.12,ws=(.3,)),(300,218),seed=25)
def p26(k):
    th=np.linspace(0,2*np.pi,500); g=np.stack([150+95*np.cos(th),150+95*np.sin(th)],1); go(k,cum(26,300,300,g,12,flap=.0,ws=(.35,),dlo=4,dhi=16),(300,300),seed=26)
F={"21-folding-once-more":p21,"22-folding-more-loops":p22,"23-two-geographies":p23,"24-rake-flaps":p24,"25-straight-line-refolded":p25,"26-circle-refolded":p26}
if __name__=="__main__":
    for k in sys.argv[1:]: F[k](k)
