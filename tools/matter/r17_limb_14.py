from r17_limb_body import *
from r17_limb_shapes2 import squeeze
W,H=594,420; Y,F,Rr,D_="#DB9A48","#D9A38F","#A93F2E","#3B2B4B"; cl=lambda x: np.clip(x,0,1)
P=place(squeeze(37,.55),3.5,-62,(318,196)); page=shapely.box(9,9,W-9,H-9); full=P; P=[g.intersection(page) for g in P]
for i,g in enumerate(P): print(i,round(g.area),np.round(g.bounds))
if "plain" in sys.argv: S=sum((solid(g,2.,K,.3) for g in P if g.area>9),[]); print(show("14p",S,T)); sys.exit()
D=[SD(g,(W,H),.5) for g in full]; big,mid,fine=Noise(70,1),Noise(20,2),Noise(4,3); lost_=Noise(50,9); S=[]
r0=full[0].minimum_rotated_rectangle; c0=A(r0.exterior.coords); e0=max((c0[1]-c0[0],c0[2]-c0[1]),key=lambda v:np.hypot(*v)); ab=np.arctan2(e0[1],e0[0])
def near(i,reach):
    oth=[d for k,d in enumerate(D) if k!=i]; return lambda q: np.exp(-(np.maximum(0,-np.max([d(q) for d in oth],axis=0))/reach)**1.4)
# the big one: matted, lit on its far side, crushed towards the bar
for i in (1,2):
    sd=D[i]; pr=near(i,75 if i==1 else 55); al=away(sd); way=lambda q: al(q)+1.3*(big(q)-.5)+.9*(mid(q)-.5); lost=lambda q: cl((lost_(q)-.6)*4)*np.exp(-np.maximum(0,sd(q))/34)*(1-cl(2.2*pr(q))); soft=lambda q: 8*cl((big(q[:,::-1])-.45)*4)*(1-cl(1.8*pr(q)))
    f=lambda q,a,z,t0: cl((a+(z-a)*pr(q)+.5*(mid(q[:,::-1]+t0)-.5))*(.5+1.*fine(q)))*(1-.85*lost(q)); ln=lambda q: 5+10*(1-pr(q))
    if i==1:
        S+=patches(sd,1.75,lambda q:1-lost(q),way,lambda q:1.6*ln(q),2.,Y,100,gap=.98,turn=.2,edge=soft,size=14)
        S+=patches(sd,2.3,lambda q: f(q,.12,1.0,0),lambda q:way(q)+.5,ln,.7,Rr,200,gap=1.45,edge=soft)
        S+=patches(sd,2.7,lambda q: f(q,-.12,.95,37),lambda q:way(q)-.4,lambda q:.8*ln(q),.4,D_,300,gap=1.7,edge=soft,count=(5,11),size=8.)
    else:
        S+=patches(sd,1.7,lambda q:1-lost(q),way,lambda q:1.6*ln(q),2.,F,110,gap=.98,turn=.2,edge=soft,size=14)
        S+=curls(sd,.8,lambda q: f(q,.35,.9,11),way,lambda q: 1.2+2.6*(1-pr(q)),.7,Rr,210,edge=soft)
        S+=curls(sd,.95,lambda q: f(q,.02,1.1,51),way,lambda q: 1.+1.8*(1-pr(q)),.4,D_,310,edge=soft)
# the bar: scraped along its length, the dark first, brick caught in it
sd=D[0]; one=lambda q: np.full(len(q),.85); worn=lambda q: cl(.35+.9*mid(q))
S+=scrape(sd,ab,1.0,one,1.,Rr,400,dry=.35); S+=scrape(sd,ab,1.7,worn,.7,D_,401,dry=.42)
if len(P)>3: S+=patches(D[3],1.8,lambda q:np.ones(len(q)),lambda q:big(q)*6,lambda q:np.full(len(q),6.),.7,D_,500,gap=1.3)
S=L.crop(S,(9,9,W-18,H-18)); print(len(S))
if __name__=="__main__": print(show("14",S,T,size=(W,H),boxes=[(250,150,60,45),(120,120,60,45),(400,260,60,45)]))
