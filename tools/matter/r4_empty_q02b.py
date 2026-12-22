from r4_empty_q02 import *
from r4_empty_q01c import hold
def held(strokes,size):
    m=raster([np.clip(s,-5,max(size)+5) for s in strokes],size); lab,_=ndi.label(m,np.ones((3,3))); D=dist(m); s=min(m.shape); o=[]
    for q in rooms(D)[:40]:
        if 2*q["r"]/s<.1: continue
        h,v=hold(m,q,lab); c=np.bincount(h)[1:]; c=c[c>=5]
        if len(c) and (h>0).mean()>.8: o.append((round(2*q["r"]/s,2),round(q["m"]/q["r"],2),round(1/np.sum((c/c.sum())**2),1)))
    return o
if __name__=="__main__":
    size=(700,460); rng=np.random.default_rng(23); T=loose(rng,size,190,lo=12,hi=420)
    S=[(430,215,150,0),(150,330,92,.05),(90,90,46,.2),(610,420,70,.1),(300,60,30,.3),(655,80,38,.25),(262,215,15,.5),(560,60,9,.6),(300,400,22,.4)]
    print("before",held(T,size)); out,mem=run(size,S,T,steps=600); print("after",held(out,size))
    print(save("r4-empty","q02-nine-blanks",out,size=size,seed=23,px=3200,params=dict(blanks=S,threads=190)))
