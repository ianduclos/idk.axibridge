"""q01: the measurement as a drawing. No ink of the source is drawn.
Each blank is its largest disc, drawn only on the sides where ink holds it; a door is a straight bar
across the narrowest place between two blanks, from ink to ink; a thread runs room - door - room."""
from r4_empty_lib import *
from r4_empty_q01b import look
import sys; from ink import save
def plan(m,ox,oy,k,minr=9):
    H,Wd=m.shape; D=dist(m); S=[]; q0=np.pad(m,1,constant_values=True)
    _,ind=ndi.distance_transform_edt(~q0,return_indices=True); ys,xs=np.nonzero(m)
    P=lambda y,x:(ox+x*k,oy+y*k)
    for q in rooms(D,minr=minr):
        y,x=q["p"]; r=q["r"]; v=look(m,q,240); a=np.linspace(0,2*np.pi,240,endpoint=False)
        on=(v[:,0]<1.9*r)&(v[:,1]==0); run=[]
        st=0 if on.all() else int(np.argmin(on))
        for i in range(st,st+241):
            j=i%240
            if on[j] and i<st+240+(1 if on.all() else 0): run.append(P(y+np.sin(a[j])*r,x+np.cos(a[j])*r))
            else:
                if len(run)>3: S.append(np.array(run))
                run=[]
        if len(run)>3: S.append(np.array(run))
        if q["d"]:
            dy,dx=q["d"]; n=np.array([ind[0][dy+1,dx+1]-1-dy,ind[1][dy+1,dx+1]-1-dx],float); n/=np.hypot(*n)+1e-9
            e=[]
            from r4_empty_lib import _ray
            for s in(1,-1): t,_=_ray(m,dy,dx,s*n[0],s*n[1],0); e.append(P(dy+s*n[0]*t,dx+s*n[1]*t))
            S.append({"p":np.array(e),"w":.6})
            ty,tx=q["to"]; S.append({"p":np.array([P(y,x),P(dy,dx),P(ty,tx)]),"w":.3})
    return S
if __name__=="__main__":
    m=scan("matisse/KKS1971-93"); k=.36
    save("r4-empty","q01-doors-of-a-room",plan(m,30,30,k),size=(m.shape[1]*k+60,m.shape[0]*k+60),params=dict(source="KKS1971-93",rule="blanks, doors, threads; source ink not drawn"))
    fs=json.load(open(W/"q01c.json")); f=[x for g,x,o in fs if "p07-moved-b" in x or "o-d12_crumpled_whole" in x]; print(f)
