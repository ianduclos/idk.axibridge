from r17_limb_body import *
W,H=594,420; Y,G,Rr,D_="#DC9C45","#8FA58A","#B0452F","#39406F"
P=place(group(112,.55),2.95,-104,(300,216)); page=shapely.box(9,9,W-9,H-9); P=[g.intersection(page) for g in P]; P=[g for g in P if g.area>50]
D=[SD(g,(W,H),.5) for g in P]; big,mid,fine=Noise(60,1),Noise(20,2),Noise(4,3); lost_=Noise(45,9)
S=[]; cl=lambda x: np.clip(x,0,1)
#      base ink; red at rest, under pressure; dark at rest, under pressure
MIX=[(Y,.22,.95,.04,.95),(G,.03,.75,.30,.95),(Y,.85,.4,.10,.95),(Rr,.5,.5,.9,.1)]
for i,(g,sd) in enumerate(zip(P,D)):
    oth=[d for k,d in enumerate(D) if k!=i]
    pr=lambda q: np.exp(-(np.maximum(0,-np.max([d(q) for d in oth],axis=0))/62.)**1.3)          # 1 where a neighbour touches
    rim=lambda q: np.exp(-np.maximum(0,sd(q))/9.)
    lost=lambda q: cl((lost_(q)-.62)*4)*np.exp(-np.maximum(0,sd(q))/30)*(1-cl(2.5*pr(q)))          # where the contour goes missing
    al=away(sd); way=lambda q: al(q)+1.5*(big(q)-.5)+1.1*(mid(q)-.5)
    soft=lambda q: 9*cl((big(q[:,::-1])-.5)*4)*(1-cl(pr(q)*1.8))
    ln=lambda q: 5+11*(1-pr(q))*(.35+.65*mid(q))
    b,r0,r1,d0,d1=MIX[i]
    S+=patches(sd,1.35,lambda q: 1-lost(q),way,lambda q: 1.5*ln(q),1.5,b,100+i,gap=1.02,turn=.25,edge=soft,size=14)
    f=lambda q,a,z,k,t0: cl((a+(z-a)*pr(q)+.30*(mid(q[:,::-1]+t0)-.5)+.12*rim(q))*(.45+1.1*fine(q)))*(1-.8*lost(q))
    S+=patches(sd,2.2,lambda q: f(q,r0,r1,1,0),lambda q: way(q)+.45,ln,.7,Rr,200+i,gap=1.5,edge=soft)
    S+=patches(sd,2.7,lambda q: f(q,d0,d1,1,37)**1.3,lambda q: way(q)-.35,lambda q:.8*ln(q),.4,D_,300+i,gap=1.8,edge=soft,count=(5,11),size=8.)
S=L.crop(S,(9,9,W-18,H-18)); print(len(S))
if __name__=="__main__": print(show("13c",S,T,size=(W,H),boxes=[(130,140,60,45),(270,190,60,45),(400,260,60,45)]))
