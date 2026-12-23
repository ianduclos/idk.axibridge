from r17_limb_body import *
W,H=594,420; P_,V,O,X_="#E3AE9C","#B3B0C6","#85803C","#7B2B36"; cl=lambda x: np.clip(x,0,1); pg=Page(W,H)
# the slip: comes in from the left, runs, breaks, falls off the lower edge
a1=curve([(-60,120),(90,92),(232,104),(352,152)])[0]; a2=curve([(352,152),(330,226),(352,330),(430,480)])[0]; path=np.vstack([a1,a2[1:]])
s=Slip(path,120.,lambda u: 4+60*np.abs(np.interp(u,[0,.25,.50,.56,.8,1],[1,.45,.03,.03,.35,1.])),200.)
A1,A2,A3,A4,mid,fine=Noise(95,41),Noise(55,42),Noise(70,43),Noise(26,44),Noise(16,45),Noise(4,46)
def geo(q):
    d,t,sg,w,e=s.at(q); u=s.u[s.k.query(q)[1]]; return d,sg,u,w
def depth(q):
    "Dark along the slip: at once on one side, letting go slowly on the other."
    d,sg,u,w=geo(q); far=np.interp(u,[0,.2,.5,.6,.85,1],[60,130,170,150,90,50]); return np.where(sg>0,np.exp(-(d/far)**1.2),.8*np.exp(-d/np.interp(u,[0,.3,.5,.6,1],[40,14,3,5,45])))
back=s.back; st=s.strain
def way(q):
    k=np.maximum(st(q),.75*depth(q)); f=5*(A1(back(q))-.5)+1.7*(mid(q)-.5); v=(1-k)**2*np.exp(2j*f)+1.5*k*np.exp(2j*s.dir(q)); return np.angle(v)/2
lil=lambda q: cl(.5+(A1(back(q))-.5)*2.6+(A4(q)-.5)*.7+np.where(geo(q)[1]>0,-.25,.25)); tx=lambda q:.3+1.25*fine(q)*(.45+1.1*A4(q))
ol=lambda q: cl((A2(back(q))-.70)*1.5*cl(1.6-q[:,0]/330)+1.1*depth(q)); ox=lambda q: cl((A3(back(q))-.80)*1.5*cl(1.6-q[:,0]/330)+1.2*depth(q)**1.5)
light=lambda q: .62+.38*A3(q[:,::-1])                                            # the felt itself is thinner in places
S=[]; ln=lambda q: 9+13*A4(q)+20*depth(q)
S+=hairs(pg,1.75,lambda q:.70*(1-lil(q))*light(q)+.08,way,ln,1.,P_,1,tuft=3,wander=.16)
S+=hairs(pg,1.75,lambda q:.70*lil(q)*light(q)+.08,lambda q:way(q)+.3,ln,1.,V,2,tuft=3,wander=.16)
S+=patches(pg,.95,lambda q:lil(q)*light(q)*(1-depth(q)),lambda q:way(q)-.7,lambda q:5+6*A4(q),.7,V,7,gap=1.5,size=9)
S+=patches(pg,.95,lambda q:(1-lil(q))*light(q)*(1-depth(q)),lambda q:way(q)+.8,lambda q:5+6*A4(q),.7,P_,8,gap=1.5,size=9)
S+=patches(pg,1.0,lambda q:cl(ol(q)*tx(q))*(1-.8*depth(q)),lambda q:way(q)+.5,lambda q:5+7*A4(q),.5,O,3,gap=1.6,size=9)
S+=patches(pg,1.1,lambda q:cl(ox(q)*tx(q))*(1-.8*depth(q)),lambda q:way(q)-.45,lambda q:4+6*(1-A4(q)),.5,X_,4,gap=1.7,count=(4,9),size=8)
S+=hairs(pg,1.1,lambda q:cl(1.3*depth(q)-.08)*(.3+.7*tx(q)),way,lambda q:14+46*depth(q),.7,O,5,tuft=3)
S+=hairs(pg,1.45,lambda q:cl(1.5*depth(q)**1.4-.12)*(.3+.7*tx(q)),way,lambda q:10+48*depth(q),.5,X_,6,tuft=4)
S=L.crop(S,(9,9,W-18,H-18)); print(len(S))
if __name__=="__main__":
    print(show(sys.argv[1] if len(sys.argv)>1 else "16b",S,T,size=(W,H),boxes=[(320,130,60,45),(200,100,60,45),(330,260,60,45)]))
    if "save" in sys.argv: L.save("t01-slipped-pelt",S,"Two parts of one matted surface have slid along a line that turns a corner. Pink and lilac are felted everywhere; along the slip olive and oxblood are drawn out over them until they make a black no pen has. No outline.",T,size=(W,H))
