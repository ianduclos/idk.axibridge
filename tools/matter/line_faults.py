import json,sys,numpy as np
from multiprocessing import get_context
sys.path.insert(0,'tools/matter')
from pathlib import Path
N=json.load(open('tools/matter/results/all-notes.json'))
seen={};
for r in N:
    if r.get('image') and r['mark'] and '__' in r['key']: seen[r['image']]=r
def f(r):
    j=Path(r['image']).with_suffix('.json')
    try:d=json.loads(j.read_text())
    except Exception:return None
    S=[s for s in d.get('strokes') or [] if isinstance(s,dict) and len(s.get('p',[]))>1]
    if not S or not d.get('size'):return None
    W,H=sorted(map(float,d['size']));k=min(390/W,564/H);tot=fac=0.;short=0
    hot=[]
    for s in S:
        p=np.asarray(s['p'],float)*k;v=np.diff(p,axis=0);L=np.hypot(*v.T);m=L>1e-6;v=v[m];L=L[m]
        if not len(L):continue
        tot+=L.sum();w=float(s.get('w') or .3)*k;short+=L.sum()<2*w
        if len(L)<4:continue
        a=np.arctan2(v[:,1],v[:,0]);t=np.abs((np.diff(a)+np.pi)%(2*np.pi)-np.pi)
        g=(t>np.radians(6))&(t<np.radians(40))&(np.minimum(L[1:],L[:-1])>1.2)
        g2=g.copy();g2[1:]&=g[:-1]|False   # two bends in a row: a curve drawn with straight pieces, not a corner
        fac+=(L[1:][g2]).sum()
    vv=sum('v' in s for s in S)
    ws=sorted({round(float(s.get('w') or 0)*k,2) for s in S})
    return dict(round=r['round'],key=r['key'],mark=r['mark'],swell=vv>0,facet=fac/tot,dots=short/len(S),widths=len(ws),w=ws[:5])
if __name__=='__main__':
    with get_context('fork').Pool(5) as P:R=[x for x in P.map(f,seen.values(),chunksize=4) if x]
    print('sheets marked',len(seen),'measured',len(R))
    for n in range(1,14):
        q=[x for x in R if x['round']==n]
        if q:print(n,len(q),'swelling',sum(x['swell'] for x in q),'faceted>3%',sum(x['facet']>.03 for x in q),'dots>30%',sum(x['dots']>.3 for x in q))
    print('any swell',sum(x['swell'] for x in R),'facet',sum(x['facet']>.03 for x in R),'dots',sum(x['dots']>.3 for x in R),'any of the three',sum(x['swell'] or x['facet']>.03 or x['dots']>.3 for x in R))
    L=[x for x in R if x['mark'] in('love','keep')]
    print('loved',len(L),'swell',sum(x['swell'] for x in L),'facet',[(x['key'],round(x['facet'],2)) for x in L if x['facet']>.03],'dots',[(x['key']) for x in L if x['dots']>.3])
    print('meh/no with swell',[x['key'] for x in R if x['swell'] and x['mark'] in('meh','no')])
    for x in R:
        if x['key'].split('__')[1][:3] in('n12','n02','n07','n03') and x['round']==13: print(x)
