from r13_stats_lib import *
def lines(n): 
    d=json.loads(next((OUT/n.split('/')[0]).rglob(n.split('/')[1]+'.json')).read_text()); return [A(s['p'],float) for s in d['strokes'] if len(s['p'])>1], d['size']
N=["fill/fill_poured_gen-s106","context/f-r-swap-g","errand/p09-back-1","liquid/b-melt","contraption/run-108","fill/fill_silt_gen-s112","outsider/gen-0301-generations-2.0-object-mast","fold/50-restrained"]
for i,n in enumerate(N):
    l,(W,H)=lines(n); s=Seen(l,W,H,step=1.2 if i!=5 else 1.); L=len(s.F); t0=time.time()
    a=s.go(min(L,14000),seed=1); b=Seen(l,W,H,step=1.2 if i!=5 else 1.,place=0.).go(min(L,14000),seed=2,loyal=1.1,at=(W/2,H/2)); 
    S=pen(l,INK,.3)+[{**q,'p':q['p']+[W+10,0]} for q in pen(a,INK,.3)]+[{**q,'p':q['p']+[2*W+20,0]} for q in pen(b,INK,.3)]
    print(n,L,round(time.time()-t0,1),"jumps in memory",(np.diff(s.X[:,2])!=1).mean().round(3)); look(f"g{i}",S,(3*W+20,H),2400)
