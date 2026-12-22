"""q11: one unbroken line rules the left and middle of a sheet. Blunt things of different size are pushed through. Nothing is added, cut or torn."""
from r4_kimono_lib import *; from r4_kimono_push import *
r=np.random.default_rng(40); W,H=1100,760; g=blob(r,(500,390),300,5,.22,sq=.95); rows=scan(g,6.5,78); L=[]
for j,(y,l) in enumerate(rows): L+=list(l if j%2==0 else l[::-1])
S=[np.array(L)]; l0=np.hypot(*np.diff(S[0],axis=0).T).sum()
walks=[((120,560),-.35,620,46,.5),((820,60),2.0,420,24,.2),((430,760),-1.4,470,70,.6),((700,640),-2.6,520,15,0.),((300,90),.9,330,34,.9)]
for p,h,n,R,gr in walks: S=push(S,*wander(r,p,h,n,R,.02,grow=gr))
print(len(S),len(S[0]),l0,np.hypot(*np.diff(S[0],axis=0).T).sum()); save("q11-one-line-pushed-aside",S,(W,H),seed=40,px=3200,params=dict(pushes=len(walks)))
