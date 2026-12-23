from r17_limb_hide import *
import hashlib
W,H=594,420; BO,VE,RU,AU="#DEC49A","#9FB5AA","#AE5733","#40395A"; cl=lambda x: np.clip(x,0,1)
seed,k,turn,at=int(sys.argv[1]),float(sys.argv[2]),float(sys.argv[3]),A([float(sys.argv[4]),float(sys.argv[5])]); name=sys.argv[6]
if "rose" in sys.argv: BO,VE,RU,AU="#DDB0A2","#B3B0C6","#85803C","#7B2B36"
if "tall" in sys.argv: W,H=H,W
gs,pegs,segs=hide(seed); c0=A(gs[0].centroid.coords[0]); cs,sn=np.cos(turn),np.sin(turn); M=A([[cs,sn],[-sn,cs]])*k; T_=lambda p:(p-c0)@M+at
full=shapely.Polygon(T_(A(gs[0].exterior.coords))).buffer(0); pegs=T_(pegs); sd=SD(full,(W,H),.5); print(np.round(full.bounds),round(full.area))
KS={n:cKDTree(np.vstack([res(T_(p),1.) for m,p in segs if m==n])) if any(m==n for m,_ in segs) else None for n in ("taut","slack","cut","dry")}
def dk(n): return (lambda q: KS[n].query(q)[0]) if KS[n] else (lambda q: np.full(len(q),1e3))
taut,slack,cut_,dry_=[dk(n) for n in ("taut","slack","cut","dry")]; big,mid,fine,low=Noise(75,seed+1),Noise(18,seed+2),Noise(4,seed+3),Noise(40,seed+4); tp=cKDTree(pegs)
v_=lambda t: np.exp(2j*t); al=away(sd)
pull=lambda q: np.exp(-tp.query(q)[0]/16.)                                       # at a peg
hold=lambda q: np.exp(-(taut(q)/46.)**1.2)                                       # along a taut side
bag=lambda q: np.exp(-(slack(q)/70.)**1.5)*(1-.7*hold(q)); shr=lambda q: np.exp(-(dry_(q)/20.)**1.3)
def way(q):
    "Every peg pulls the grain towards itself, taut sides comb it along, the belly lies as it likes."
    d=q[:,None]-pegs[None]; L_=np.hypot(d[...,0],d[...,1])+4; g=(np.exp(2j*np.arctan2(d[...,1],d[...,0]))/L_**1.7).sum(1); g=g/(1/L_**1.7).sum(1)
    f=5.*(big(q)-.5)+2.2*(mid(q)-.5)*(.4+bag(q)+1.6*shr(q)); return np.angle(1.5*g*(1-.6*bag(q))+1.2*hold(q)*v_(al(q))+(.25+.9*bag(q)+.9*shr(q))*v_(f))/2
soft=lambda q: 9*cl(1.6-slack(q)/7)*cl((low(q)-.3)*3); gone=lambda q: cl((low(q[:,::-1])-.62)*4)*np.exp(-np.maximum(0,sd(q))/30)*np.exp(-slack(q)/18)
tx=lambda q: .35+1.15*fine(q)*(.45+1.1*mid(q)); VB=.24 if "rose" in sys.argv else 0.; ve=lambda q: cl(.5+VB+(big(q[:,::-1])-.5)*2.4+.35*bag(q)-.5*shr(q)); ru=lambda q: cl(.10+.55*(low(q)-.35)+.65*hold(q)+1.0*shr(q)+.5*pull(q)); au=lambda q: cl(-.05+.45*(mid(q)-.55)+.85*hold(q)**1.8+1.25*pull(q)+.55*shr(q)*mid(q)+.35*cutt(q))
ln=lambda q: 7+9*mid(q)+30*hold(q)*(1-shr(q))-3*shr(q); S=[]; ok=lambda q: 1-gone(q)
thin=lambda q: 1-.72*np.exp(-(tp.query(q)[0]/9.)**1.5)                             # where all hairs meet, few are enough
way,soft,gone,ve,hold,shr,pull,bag=[Table(f_,W,H,angle=f_ is way) for f_ in (way,soft,gone,ve,hold,shr,pull,bag)]; cutt=Table(lambda q:np.exp(-cut_(q)/12),W,H)
S+=hairs(sd,1.8,lambda q:(.12+.68*(1-ve(q)))*ok(q)*thin(q),way,ln,1.,BO,1,tuft=3,wander=.13)
S+=hairs(sd,1.8,lambda q:(.12+.68*ve(q))*ok(q)*thin(q),lambda q:way(q)+.25,ln,1.,VE,2,tuft=3,wander=.13)
S+=patches(sd,.9,lambda q:(1-ve(q))*ok(q),lambda q:way(q)-.6,lambda q:5+6*mid(q),.7,BO,3,gap=1.5,edge=soft,size=9)
S+=patches(sd,.9,lambda q:ve(q)*ok(q),lambda q:way(q)+.7,lambda q:5+6*mid(q),.7,VE,4,gap=1.5,edge=soft,size=9)
S+=patches(sd,1.05,lambda q:cl(ru(q)*tx(q))*ok(q)*thin(q),lambda q:way(q)+.45*(1+shr(q)),lambda q:4+6*mid(q)*(1-.6*shr(q)),.5,RU,5,gap=1.6,edge=soft,size=8)
S+=hairs(sd,1.25,lambda q:cl(ru(q)*tx(q)*(hold(q)+.6*pull(q)+.15)*1.3)*thin(q),way,ln,.5,RU,6,tuft=3)
S+=patches(sd,1.,lambda q:cl(au(q)*tx(q))*ok(q)*thin(q),lambda q:way(q)-.4*(1+shr(q)),lambda q:4+5*mid(q),.5,AU,7,gap=1.7,edge=soft,size=8)
S+=hairs(sd,1.2,lambda q:cl(au(q)*tx(q)*1.1)*thin(q),way,ln,.5,AU,8,tuft=4)
# what the pegs hold on to: a few strands leave the hide, taut, and end on something
for (i,x,y) in [tuple(map(float,a.split(","))) for a in sys.argv if a.count(",")==2]:
    p=pegs[int(i)]; q=A([x,y]); r=np.random.default_rng(int(i)+5); d=(q-p)/np.hypot(*(q-p)); n=A([-d[1],d[0]])
    for m in range(7):
        a=p-d*r.uniform(8,40)+n*r.normal(0,2.4); b=q+n*r.normal(0,.25)-d*abs(r.normal(0,1))*(0 if m<4 else 30); sag=r.normal(0,.5); S.append(line(np.vstack([a+(b-a)*t+n*(sag*np.sin(np.pi*t)) for t in np.linspace(0,1,30)]),.5,[AU,RU,AU,BO][m%4]))
    t=np.linspace(0,15,160); S.append(line(q+np.c_[np.cos(t),np.sin(t)]*(1.1+1.5*np.abs(np.sin(t*.37)))[:,None],.5,AU))
S=L.crop(S,(9,9,W-18,H-18)); print(len(S))
if __name__=="__main__":
    bx=[(*np.clip(pegs[int(j)]-[30,22],[10,10],[W-72,H-57]),60,45) for j in (0,2,4)]
    if "save" in sys.argv: L.save(name,S,sys.argv[sys.argv.index("save")+1],T,size=(W,H))
    else: print(show(name,S,T,size=(W,H),boxes=bx)); [print(i,np.round(p)) for i,p in enumerate(pegs)]
