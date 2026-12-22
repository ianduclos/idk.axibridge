"""q15: does emptiness need somewhere full? q13's page again: ink cut to the least that holds the blanks, except in one place where all of it stays and rooms fill."""
from r4_empty_q13 import *
P,ro=chambers(T,size); k=L/max(size); big=[q for q in ro if q["r"]/k>21]; C=np.array([[q["p"][1]/k,q["p"][0]/k] for q in big]); R_=[q["r"]/k for q in big]
Q=pieces([q for s in T for q in lines(LineString(s).intersection(box(1,1,999,699)))]); K,_=least(C,R_,Q)
place=Polygon([(505,60),(640,95),(770,150),(815,235),(760,345),(650,365),(560,300),(520,190)])
fill={51:1.0,24:1.5,25:.95,56:2.4,58:1.1,65:1.7,13:3.0}; F=[]
for i,g in fill.items(): F+=echo(P[i],own(P[i],T),g)
near=[s for s in cutaway(T,[P[i] for i in fill]) ]; near=[q for s in near for q in lines(LineString(s).intersection(place)) if LineString(q).length>3]
far=[q for i in K for q in lines(LineString(Q[i]).difference(place.buffer(6)).difference(unary_union([P[i] for i in fill]).buffer(1.5))) if LineString(q).length>14]
save("r4-empty","q15-somewhere-full",F+near+far,size=size,px=3200,params=dict(fills=fill)); print(len(F),len(near),len(far))
