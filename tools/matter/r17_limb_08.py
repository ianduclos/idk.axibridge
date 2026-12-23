from r17_limb_lib import *
W,H=594,420; R=np.random.default_rng(5); RD="#C03E35"
# the first stroke is decided; every next one is laid beside it from memory
q=curve([(-30,74),(90,34),(240,20),(384,48),(486,126),(532,232),(538,306)],step=1.)[0]; S=[]; edges=[]; N=38; off=q.copy(); slit=15
en=np.interp(np.arange(N),[0,2,7,15,16,23,31,37],[.90,.97,1.0,.90,.985,.85,.60,.36]); st=np.interp(np.arange(N),[0,3,5,30],[.13,.04,0,0])
for j in range(N):
    m=norm(off); m=m if m[len(m)//3,1]>0 else -m; u=np.linspace(0,1,len(off)); i=(u>=st[j])&(u<=en[j]+R.normal(0,.007))
    S.append(line(silk(off[i],3),5.,K,.02)); edges.append(off.copy())
    err=gaussian_filter1d(R.normal(size=len(off)+400),75)[200:-200]; err*=.5/.032*1.0 if False else .42/err.std()
    k=5.12+np.abs(R.normal(0,.12))+np.maximum(-.22,err)
    if j==slit: k=k+4.6*ease((u-.12)/.5)*ease((1.02-u)/.12)+.4
    p2=off+m*k[:,None]; d=cKDTree(off).query(p2)[0]; off=silk(p2[d>4.6],8,1.)
a,b=edges[slit],edges[slit+1]; kb=cKDTree(b); d,i=kb.query(a); mid=(a+b[i])/2; u=np.linspace(0,1,len(mid)); mid=mid[(u>.30)&(u<.965)]
e=mid[-1]; t=(mid[-1]-mid[-6]); t/=np.hypot(*t)
h=silk(hand("dance_thrusting",2,1.5,(150,236,250,160))[0],.6)
if np.hypot(*(h[0]-e))>np.hypot(*(h[-1]-e)): h=h[::-1]
print("exit",e,"hand",h[0],h[-1]); t2=h[6]-h[0]; t2/=np.hypot(*t2)
u=np.linspace(0,1,200)[:,None]; g=np.hypot(*(h[0]-e))*.7; br=(1-u)**3*e+3*(1-u)**2*u*(e+t*g)+3*(1-u)*u*u*(h[0]-t2*g*.6)+u**3*h[0]
red=np.vstack([mid[:-1],br,h[1:]])
S=L.crop(S,(11.6,11.6,W-23.2,H-23.2))+[line(silk(red,.6),.7,RD)]
if __name__=="__main__": print(show("08c",S,T,boxes=[(380,120,120,90),(420,250,120,90)]))
if "save" in sys.argv: L.save("a06-thirty-eight-strokes",S,"A black limb of 38 strokes with the fattest pen, each laid beside the last from memory, so that paper stays between them; a red line lies in the widest slit, gets out and loses its head.",T)
