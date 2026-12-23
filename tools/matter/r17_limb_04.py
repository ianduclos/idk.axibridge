from r17_limb_lib import *
N=121
a=curve([(214,20),(118,30),(44,84),(40,152),(104,204),(150,254),(128,312),(66,352),(58,398)],step=.1)[0]
b=curve([(540,143),(549,151),(541,162),(552,173)],step=.02)[0]
ya=np.linspace(24,394,N); ia=A([np.argmin(np.abs(a[:,1]-y)) for y in ya]); PA=a[ia]; u=np.linspace(0,1,N)
hold=np.zeros(N,bool); hold[[int(x) for x in np.r_[np.linspace(14,60,22),np.linspace(63,108,17)]]]=1     # the lines that reach the other end
H=np.flatnonzero(hold); ib=A([np.argmin(np.abs(b[:,1]-y)) for y in np.linspace(143,173,len(H))]); PB=np.zeros((N,2)); PB[H]=b[ib]
for j in range(N):
    if not hold[j]: PB[j]=[np.interp(j,H,PB[H][:,k]) for k in (0,1)]
base=noise(N,2.2,6); jit=noise((N,16),.1,4); print("pitch at B",along(b)[-1]/len(H))
LA=np.interp(u,[0,.08,.25,.42,.55,.68,.82,.93,1],[24,60,150,205,120,46,66,120,40])*(.78+.44*base)
S=[]; W_=[3.,2.,1.5,1.,.7,.4,.2]
for j in range(N):
    k=np.hypot(*(PB[j]-PA[j])); d=(PB[j]-PA[j])/k; P=A([PA[j],PA[j]+A([1,.0])*k*.30,PA[j]+d*k*.62,PB[j]]); e=np.linspace(0,1,900)[:,None]
    q=(1-e)**3*P[0]+3*(1-e)**2*e*P[1]+3*(1-e)*e*e*P[2]+e**3*P[3]; q=res(q,.25); s=along(q); L0=s[-1]
    cut=LA[j]*A([1,1.16,1.36,1.62,1.95,2.4])*(1+.10*(jit[j,:6]-.5)); cut=np.minimum(cut,L0*(.70+.03*np.arange(6)+.08*jit[j,10]))
    end=L0 if hold[j] else min(L0*(.86+.09*jit[j,11]),cut[5]+40*jit[j,9]**2)
    bk=L0-(14+44*jit[j,8]**2) if hold[j] else 1e9
    e1=np.r_[0,cut]; e2=np.r_[cut,end]
    for n,w in enumerate(W_):
        x0,x1=e1[n],min(e2[n],bk)
        if x1-x0>.5: S.append(line(q[(s>=x0)&(s<=x1)],w,K))
    if hold[j]: S.append(line(q[s>=bk],.7,K))
if __name__=="__main__": print(show("04c",S,T,boxes=[(150,130,120,85),(500,130,60,55)]))
if "save" in sys.argv: L.save("a02-tendon",S,"121 lines leave one huge black contour, 3 mm wide; along the way ever finer pens take over; a third of them hold on and crowd into a small black at the other end.",T)
