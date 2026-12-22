"""q03: embroidery. Fill rows pull the cloth in along themselves; each region's outline is sewn at the planned place, after its own fill
and before the next region pulls again. In-plane linear elasticity of a sheet clamped far away, solved with FFTs."""
from r4_kimono_lib import *
from scipy.ndimage import map_coordinates
class Cloth:
    def __init__(s,W,H,h=4.,pad=240,nu=.35):
        s.h,s.pad=h,pad; s.nx,s.ny=int((W+2*pad)/h),int((H+2*pad)/h); kx=2*np.pi*np.fft.fftfreq(s.nx,h); ky=2*np.pi*np.fft.rfftfreq(s.ny,h); s.kx,s.ky=np.meshgrid(kx,ky,indexing="ij"); s.k2=s.kx**2+s.ky**2; s.k2[0,0]=1; s.sm=np.exp(-s.k2*(1.2*h)**2/2); s.nu=nu
        s.M=np.zeros((3,s.nx,s.ny)); s.u=np.zeros((2,s.nx,s.ny))
    def at(s,P,u=None):
        u=s.u if u is None else u; q=((np.asarray(P)+s.pad)/s.h).T; return np.c_[map_coordinates(u[0],q,order=1,mode="nearest"),map_coordinates(u[1],q,order=1,mode="nearest")]
    def pull(s,X,d,a):
        """a stitch of cloth points X (n,2), directions d, tension a per point: a contractile dipole"""
        i=np.round((X+s.pad)/s.h).astype(int); w=a/s.h**2
        np.add.at(s.M[0],(i[:,0],i[:,1]),w*d[:,0]**2); np.add.at(s.M[1],(i[:,0],i[:,1]),w*d[:,1]**2); np.add.at(s.M[2],(i[:,0],i[:,1]),w*d[:,0]*d[:,1])
    def solve(s):
        m=[np.fft.rfft2(q)*s.sm for q in s.M]; fx=1j*(s.kx*m[0]+s.ky*m[2]); fy=1j*(s.kx*m[2]+s.ky*m[1])   # force = div(contractile stress)
        dot=(s.kx*fx+s.ky*fy)/s.k2; c=(1+s.nu)/2; ux=(fx-c*s.kx*dot)/s.k2; uy=(fy-c*s.ky*dot)/s.k2; ux[0,0]=uy[0,0]=0
        s.u=np.array([np.fft.irfft2(ux,s=(s.nx,s.ny)),np.fft.irfft2(uy,s=(s.nx,s.ny))])
    def material(s,P):
        X=np.array(P,float)
        for _ in range(12): X=P-s.at(X)
        return X
def dens(l,d=3.):
    n=max(2,int(np.hypot(*np.diff(l,axis=0).T).sum()/d)+1); s=np.r_[0,np.cumsum(np.hypot(*np.diff(l,axis=0).T))]; t=np.linspace(0,s[-1],n); return np.c_[np.interp(t,s,l[:,0]),np.interp(t,s,l[:,1])]
def sew(C,regions,a,chunk=6,edge=True):
    """regions in sewing order: (polygon, angle, pitch, has outline). returns lists of cloth-point lines"""
    out=[]
    for g,ang,p,ol in regions:
        R=[dens(l) for _,l in scan(g,p,ang)]
        for i in range(0,len(R),chunk):
            for l in R[i:i+chunk]:
                X=C.material(l); d=np.gradient(X,axis=0); d/=np.hypot(*d.T)[:,None]+1e-9; C.pull(X,d,a*p*3.); out.append((X,0))
            C.solve()
        if ol and edge:
            for l in lines(g): out.append((C.material(dens(l)),1))
        print(np.abs(C.u).max())
    return [X+C.at(X) for X,_ in out],[k for _,k in out]
if __name__=="__main__":
    r=np.random.default_rng(8); W,H=760,560
    A=blob(r,(215,215),125,4,.3); B=box(300,90,640,200); D=af.rotate(box(430,240,520,500),-14); E=blob(r,(250,430),80,3,.25,sq=.6); G=blob(r,(615,370),62,4,.3)
    regs=[(A.difference(B),0,2.2,True),(B,90,2.6,True),(E.difference(A),25,2.,True),(D,-14+90,2.4,True),(G.difference(D),60,2.2,True)]
    C=Cloth(W,H); S,k=sew(C,regs,.62)
    save("q03-each-outline-sewn-after-its-fill",S,(W,H),seed=8,px=3200,params=dict(tension=.62,regions=len(regs)))
