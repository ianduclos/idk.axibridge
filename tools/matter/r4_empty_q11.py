"""q11: heavy ink. Blanks grow inside a pack of loose parallel strands that can only squeeze together. Bodies never drawn, no wall at the paper."""
from r4_empty_q02 import *; import time
size=(560,400); rng=np.random.default_rng(8); T=[]; y=70.
pt=lambda y:(110+34*np.sin(y/37)+18*np.sin(y/11.),470+30*np.sin(y/29+2)-.25*(y-70))
while y<335:
    a,b=pt(y); x=a+rng.uniform(0,20)
    while x<b:
        l=min(b-x,35*(14**rng.random())); q=np.arange(0,l,.7)
        if len(q)>14: T.append(np.c_[x+q,y+9*np.sin((x+q)/95)+.06*(x+q-280)])
        x+=l+1.6
    y+=2.5
S=[(330,235,62,0),(190,150,30,.05),(445,120,36,.1),(215,275,17,.25),(300,120,11,.3),(150,215,24,.12),(405,300,20,.2),(262,190,6,.4)]
if __name__=="__main__":
    n=sum(map(len,T)); print(len(T),n); t=time.time(); out,mem=run(size,S,T,steps=260,l=.7,dtt=.62,dtm=1.05,bend=.2,cell=1.15,m=90.); print(time.time()-t)
    from r4_empty_q02b import held; print([tuple(map(float,h)) for h in held(out,size)])
    save("r4-empty","q11-pack",out,size=size,seed=8,px=3200,params=dict(blanks=S,strands=len(T)))
