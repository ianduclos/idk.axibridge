import sys
from fold_hand import *
def go2(k,S,sz): go(k,S,sz,seed=int(k[:2]))
OFF=np.array([-19,-16.5,-8,-5.5,3,14,15.8])
def p11(k):
    rng=np.random.default_rng(11); pk=packet(rng,4,300,218,90); S=[]
    for i in range(3):
        for g in rake(sweep(pk,rng,4,.2),OFF): S+=[dict(p=p,w=.45) for p,f,_,_ in pk.ink(g) if f]
    go2(k,S,(300,218))
def p12(k):
    rng=np.random.default_rng(12); pk=packet(rng,4,300,218,90,axis=0); S=[]
    for i in range(2):
        for g in rake(sweep(pk,rng,4,.05),OFF): S+=nolift(pk,g,.9,.2)
    go2(k,S,(300,218))
def p13(k):
    rng=np.random.default_rng(13); pk=packet(rng,4,300,300,90,axis=0)
    go2(k,nolift(pk,sweep(pk,rng,26,0),1.,.2),(300,300))
def p14(k):
    rng=np.random.default_rng(14); pk=packet(rng,5,218,300,80,axis=.8); a,b=pk.box(); S=[]
    for i in range(16):
        y=a[1]+(b[1]-a[1])*(i+.7)/17; 
        S+=[dict(p=p,w=.35) for p,f,_,_ in pk.ink(np.array([[a[0]+6,y],[b[0]-6,y+3]])) if f]
    for x in (.1,.16,.55,.9): S+=[dict(p=p,w=1.4) for p,f,_,_ in pk.ink(np.array([[a[0]+(b-a)[0]*x,a[1]],[a[0]+(b-a)[0]*x+4,b[1]]])) if f]
    go2(k,S,(218,300))
def p15(k):
    rng=np.random.default_rng(15); pk=crumple(rng,300,218,8,4,14); print(len(pk.F),pk.box()); S=[]
    for g in rake(sweep(pk,rng,5,0),OFF*1.4): S+=[dict(p=p,w=.5 if f else .5,c=IK if f else RD) for p,f,_,_ in pk.ink(g) if f is not None]
    go2(k,S,(300,218))
def p16(k):
    rng=np.random.default_rng(16); pk=crumple(rng,300,218,9,3,18,skew=.15); print(len(pk.F),pk.box()); a,b=pk.box(); S=[]
    th=np.linspace(0,2*np.pi,400)
    for r in (.2,.23,.5,.62,.95): 
        c=(a+b)/2; S+=nolift(pk,np.stack([c[0]+r*(b-a)[0]*.5*np.cos(th),c[1]+r*(b-a)[1]*.5*np.sin(th)],1),1.,.2)
    go2(k,S,(300,218))
F={"11-rake":p11,"12-rake-nolift":p12,"13-long-nolift":p13,"14-document":p14,"15-crumple-verso":p15,"16-crumple-rings":p16}
for k in sys.argv[1:]: F[k](k)
