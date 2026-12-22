from r4_empty_q07b import *
from r4_empty_q02b import held
size=(700,480); S=cloth(3,(165,120),2.35,(300,215))+cloth(11,(150,110),1.5,(560,330),.5); P,ro=chambers(S,size)
pick={9:1.0,19:.8,23:2.3,13:1.5,12:.9,18:3.2}
F=[]
for i,g in pick.items(): F+=echo(P[i],own(P[i],S),g)
T=cutaway(S,[P[i] for i in pick]); T,_=shorten(T,size,share=.5)
print(len(F),len(T),held(F+T,size))
save("r4-empty","q07-fill-as-stranger",F+T,size=size,px=3200,params=dict(filled=pick,rule="echo of the room's longest line, stops at undrawn doors; the room's lines removed"))
