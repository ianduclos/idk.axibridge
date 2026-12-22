import sys
from fold_hand import *
def grow(seed,W,H,rounds,ns,shape=hermite,first=2,every=0,ws=(.35,),fold=(1,4),kf=4):
    rng=np.random.default_rng(seed); sh=Sheet(W,H); tot=0
    for r in range(rounds):
        pk=packet(rng,int(rng.integers(*fold)),W,H)
        if r<first or (every and r%every==0): sh.draw(pk,sweep(pk,rng,kf,.05),float(rng.choice(ws)))
        tot+=repair(sh,pk,rng,ns,shape=shape)
    print(seed,"repairs",tot); return sh
def elbow(p,u,q,v,**k):
    # go straight on from each end until the two lines meet, if they do
    M=np.stack([u,-v],1)
    if abs(np.linalg.det(M))>.15:
        a,b=np.linalg.solve(M,q-p); D=np.hypot(*(q-p))
        if 0<a<2.5*D and 0<b<2.5*D: return np.array([p,p+u*a,q])
    D=np.hypot(*(q-p))*.3
    return np.array([p,p+u*D,q+v*D,q])
P={
 "07-repair":lambda:grow(7,300,218,30,2,ws=(.4,)),
 "08-repair-elbow":lambda:grow(8,300,218,30,2,shape=elbow,kf=2,ws=(.4,)),
 "09-repair-weights":lambda:grow(9,218,300,40,2,every=8,ws=(.3,.3,.6,2.4)),
 "10-repair-long":lambda:grow(10,300,300,90,1,every=30,ws=(.3,1.2),fold=(2,6)),
}
if __name__=="__main__":
    for k in sys.argv[1:]:
        s=P[k](); go(k,s.L,(s.W,s.H),seed=int(k[:2]))
