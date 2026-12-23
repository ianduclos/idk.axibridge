from r17_limb_lib import *
W,H=420,594; w=1.; RD="#C8553D"
# the wedge: cut by the top of the paper, its point low and off to one side
a0,a1,tip=A([-150.,10.]),A([352.,10.]),A([378.,583.])
xl=lambda y: a0[0]+(tip[0]-a0[0])*(y-10)/(tip[1]-10); xr=lambda y: a1[0]+(tip[0]-a1[0])*(y-10)/(tip[1]-10)
bar=(92.,236.,322.,286.,17.)                                                # x0,y0,x1,y1, thickness: the lower edge the ribs lie on
x=np.arange(10,410,.5); pitch=2.55; Y0=np.arange(10.6,tip[1]-6,pitch); drop=74.; S=[]
yb0=bar[1]; k0=int(np.searchsorted(Y0,yb0-drop)); prev=None; ys=[]
for j,y in enumerate(Y0):
    f=np.full(len(x),y)
    if j>=k0:
        l,r=xl(y),xr(y); t=np.interp(x,[l,bar[0],bar[2],r],[y,max(y,bar[1]),max(y,bar[3]),y]) if j==k0 else f
        prev=t if prev is None else np.maximum(t,prev+w*1.0)
        f=gaussian_filter1d(prev,3) if j==k0 else prev
        prev=f
    ys.append(f); i=(x>=np.maximum(xl(f),10)+w/2)&(x<=xr(f)-w/2)
    for a,b in runs(i,4): S.append(line(np.c_[x[a:b],f[a:b]],w,K))
d=A([bar[2]-bar[0],bar[3]-bar[1]]); d/=np.hypot(*d); n=A([d[1],-d[0]]); p0,p1=A(bar[:2]),A(bar[2:4]); B=shapely.Polygon([p0+n*1.3+d*3,p1+n*1.3-d*3,p1+n*(bar[4])-d*3,p0+n*(bar[4])+d*3])
S+=solid(B,1.,RD,np.arctan2(d[1],d[0]))
if __name__=="__main__": print(show("11b",S,T,size=(W,H),boxes=[(60,200,120,90),(250,240,120,90)]))
if "save" in sys.argv: L.save("a09-something-lies-in-the-wedge",S,"A stiff wedge strung with straight ribs. A small bar lies in it; the ribs under it give, touch and jam to black, and below that the wedge has noticed nothing.",T,size=(W,H))
