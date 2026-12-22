"""q02 next: does the picture ever come back? The same kind of thread woven into a cloth that tapers from full width to under a third."""
from r4_kimono_q02 import *
r=np.random.default_rng(5); W,H,p=520.,560.,1.5
A=blob(r,(200,120),120,5,.35).difference(blob(r,(215,110),34,3,.2)); B=box(330,60,372,520); C=blob(r,(180,410),130,5,.4,sq=.6); g=unary_union([A,B,C])
I=dye(g,W,p); tot=W*int(H/p)
Y=940.; f=lambda y:W*(1-.70*np.clip(y/Y,0,1)**1.0)
rows=0;s=0
while s<tot and rows<2000: s+=f(rows*p);rows+=1
print(rows,rows*p,f(rows*p)/W)
save("q02-same-thread-tapering-cloth",[q+[60,50] for q in weave(I,f,lambda y:W/2+60*np.sin(y/260),p,rows)],(640,rows*p+100),seed=5,px=3200,params=dict(width=W,taper=.7))
