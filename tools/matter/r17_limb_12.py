from r17_limb_lib import *
W,H=594,420; C="#8E3B5E"; PENS=[3.,2.,1.5,1.,.7,.4,.2]; TH=A([.10,.22,.35,.49,.65,.82,1.])
pitch=3.1; Y=np.arange(11.6,408,pitch); base=noise(len(Y),7,2)
# creases, straight: x at the top, x at the bottom, and how much of a step is left at each height (1 = a full step, 0 = healed)
cr=[(-150,74,lambda y:1.),(150,246,lambda y:1.),(520,330,lambda y:float(np.clip((y-96)/270,0,1))**.8)]
end=lambda y: 575-70*(y/420)
S=[]
for j,y in enumerate(Y):
    x=np.arange(-130,584,.25); X=[(a+(b-a)*y/420,h(y)) for a,b,h in cr]; X=[c for c in X if c[1]>.0]; e=end(y); T_=np.full(len(x),9.)
    for i,(x0,h) in enumerate(X):
        x1=X[i+1][0] if i+1<len(X) else e; m=(x>=x0)&(x<x1)
        # what it would have been without this crease, and what the full crease makes of it
        full=(x-x0)/(x1-x0)
        T_[m]=full[m] if h>=1 else (T_[m]*(1-h)+full[m]*h if T_[m].max()<8 else full[m])
        if i+1<len(X) and X[i+1][1]<1:                                             # the row before a healing crease is stretched to run on beyond it
            hn=X[i+1][1]; xe=e; m2=(x>=x0)&(x<xe); long=(x-x0)/(xe-x0); T_[m2]=np.where(x[m2]<x1,(x[m2]-x0)/((x1-x0)*hn+(xe-x0)*(1-hn)),long[m2])
    k=np.searchsorted(TH*(.9+.2*base[j]),T_); 
    for n,w in enumerate(PENS):
        for a,b in runs(k==n,2):
            xa,xb=x[a],x[b-1]; first=a==0 or k[a-1]>n; xa+=w/2 if first else 0; xb+=(-w/2+.35 if w>.4 else .1)
            if xb-xa>.6: S.append(dict(p=A([[xa,y],[xb,y]]),w=w,c=C))
S=L.crop(S,(10,10,W-20,H-20))
if __name__=="__main__": print(show("12c",S,T,boxes=[(300,310,120,90),(420,90,120,90)]))
if "save" in sys.argv: L.save("a10-a-crease-heals",S,"Folds in one colour, made by seven pens that take over from each other along every row. The third crease loses its step on the way up and closes.",T)
