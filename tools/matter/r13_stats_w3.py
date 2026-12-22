from r13_stats_lib import *
import glob, random
f=[p for p in glob.glob(str(OUT/'*/all/*.json')) if 'r13' not in p and 'between' not in p and 'r11' not in p and 'r12' not in p]
random.seed(4); random.shuffle(f); C=[]
for p in f:
    if Path(p).stat().st_size>3e6: continue
    d=json.load(open(p)); L=sum(np.hypot(*np.diff(A(s['p'],float),axis=0).T).sum() for s in d['strokes'] if len(s['p'])>1); z=d['size']
    if 9000<L<60000 and 3<len(d['strokes'])<900 and max(z)<=320: C.append(p)
    if len(C)>=77: break
im=Image.new('RGB',(11*230,7*200),'#777')
for i,p in enumerate(C):
    t=Image.open(p[:-4]+'jpg').convert('RGB'); t.thumbnail((226,180)); im.paste(t,((i%11)*230,(i//11)*200)); ImageDraw.Draw(im).text(((i%11)*230+3,(i//11)*200+184),p.split('out/')[1].replace('/all','').replace('.json',''),fill='white')
im.save(WORK/'cands.jpg')
