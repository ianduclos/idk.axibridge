from r17_limb_lib import *
W,H=594,420; w=.5; pitch=3.3; R=np.random.default_rng(3)
p,l,r=spine([(392,-40,5,5),(420,30,7,8),(462,100,18,20),(478,180,46,44),(446,262,74,66),(356,318,66,58),(256,336,34,34),(168,326,13,15),(96,312,2,2)]); G=Spine(p,l,r)
a=np.radians(6); u=A([np.cos(a),np.sin(a)]); n=A([-u[1],u[0]]); c=A([W/2,H/2]); S=[]; ks=np.arange(-250,250,pitch); lo=noise(len(ks),2.5,4); hi=noise(len(ks),2.5,8); d=.05
for j,k in enumerate(ks):
    s=np.arange(-380,380,d); q=c+n*k+u*s[:,None]; v,e,i=G(q[::20]); e=np.interp(np.arange(len(s)),np.arange(len(e))*20,np.where(v,-e,-e)); v=np.repeat(v,20)[:len(s)]
    # depth: from the left flank it starts at once, towards the right flank it is let go over 70 mm
    ins=np.flatnonzero(e>0)
    if len(ins)==0: continue
    s0,s1=s[ins[0]],s[ins[-1]]; L1=s1-s0; t=ease((s1-s)/3.)*(1-ease(((s0+.42*L1)-s)/(.42*L1+30*lo[j]+14)))
    amp=t*1.72; wl=np.interp(t,[0,.2,.6,1],[5.5,3.,1.4,.98])*(1+.12*gaussian_filter1d(R.normal(size=len(s)),60)*7)
    ph=np.cumsum(d/wl)*2*np.pi; y=amp*np.sin(ph)*(1+.10*gaussian_filter1d(R.normal(size=len(s)),25)*8)
    m=(s>s0-46-170*lo[j]**1.8)&(s<s1+10+44*hi[j]**2.6)
    P=(q+n*y[:,None])[m]; S.append(line(P,w,K,.015))
S=L.crop(S,(10,10,W-20,H-20))
if __name__=="__main__": print(show("09b",S,T,boxes=[(300,180,110,82),(440,120,110,82)]))
if "save" in sys.argv: L.save("a07-calm-rows-that-shake",S,"Ruled rows, each one unlifted line. Where the hook passes they start to tremble, wider and faster, until they close into black; at its outer flank they stop at once.",T)
