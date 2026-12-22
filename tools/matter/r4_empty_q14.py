"""q14: strangers, some drawn, some not. The 70 pieces of q13 hold the paper up; about a fifth are drawn. Gouge ridges print wherever the paper hangs."""
from r4_empty_q05 import *; from r4_empty_q07 import lines; from shapely.geometry import LineString; from shapely.ops import unary_union
size=(1000,700); g=.5; Q=[np.array(q) for q in json.load(open(W/"q13.json"))]; rng=np.random.default_rng(4)
im=Image.new("L",(500,350),0); d=ImageDraw.Draw(im); [d.line([tuple(v*g) for v in q],fill=255,width=1) for q in Q]; u=sag(np.asarray(im)>0); q=np.percentile(u,[25,40,55,70,85,95]); print(q.round())
o=[]; y=0.
while y<720:       # long strands with the grain, spacing drifts
    x=-rng.random()*200
    while x<1000:
        l=rng.uniform(120,700); t=np.arange(0,l,.8); o.append((np.c_[x+t,y+.09*(x+t-500)+5*np.sin((x+t)/130+y/90)],np.full(len(t),rng.uniform(.55,1.05)))); x+=l+rng.uniform(1,5)
    y+=2.1+1.2*np.sin(y/60)+.5*rng.random()
S=prints(u,g,o,q[1],q[3]*1.1); drawn=sorted(range(len(Q)),key=lambda i:-LineString(Q[i]).length)[:14]
z=unary_union([LineString(Q[i]).buffer(2) for i in drawn]); S=[v for s in S for v in lines(LineString(s).difference(z)) if LineString(v).length>3]
print(len(S)); save("r4-empty","q14-some-shown",S+[Q[i] for i in drawn],size=size,seed=4,px=3200,params=dict(props=len(Q),drawn=len(drawn)))
