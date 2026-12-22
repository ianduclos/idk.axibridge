from r4_empty_q10 import *
P,ro=chambers(T,size); S=[q for s in T for q in lines(LineString(s).difference(body)) if LineString(q).length>4]
pick={31:1.0,22:2.2,33:.95,30:1.8,11:3.4,15:1.2,32:1.5,21:1.1}
F=[]
for i,g in pick.items():
    r=P[i].difference(body); r=r if r.geom_type=="Polygon" else max(r.geoms,key=lambda a:a.area); F+=echo(r,own(r,S),g)
K=cutaway(S,[P[i] for i in pick]); K,_=shorten(K,size,share=.4,touch=2.)
# shortening must not pull lines off the unseen edge: only drawn neighbours count, so nothing to undo
save("r4-empty","q10-one-body-under-four",F+K,size=size,seed=5,px=3200,params=dict(fills=pick,cloths="8,14,30,3",body="cloth 5, never drawn")); print(len(F),len(K))
