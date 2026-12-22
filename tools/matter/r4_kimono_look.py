"""measure Hokusai's cloth pattern: angle of each pattern patch, distance to the outline"""
import sys, numpy as np
from PIL import Image
from skimage import filters
from scipy import ndimage as nd
C=".local/gesture/corpus/hokusai/";W=".local/matter/out/r4-kimono/work/"
def crop(n,b,out,s=1400):
    i=Image.open(C+n+".jpg").convert("RGB");w,h=i.size;i=i.crop((int(b[0]*w),int(b[1]*h),int(b[2]*w),int(b[3]*h)));i.thumbnail((s,s));i.save(W+out);return i
def angles(im,boxes):
    g=np.asarray(im.convert("L"),float);g=nd.gaussian_filter(g,1.2);gx=nd.sobel(g,1);gy=nd.sobel(g,0);m=np.hypot(gx,gy);a=np.degrees(np.arctan2(gy,gx))%180
    for k,(x0,y0,x1,y1) in boxes.items():
        A=(a[y0:y1,x0:x1]+90)%180;M=m[y0:y1,x0:x1];h=np.histogram(A,36,(0,180),weights=M)[0];h=nd.gaussian_filter1d(h,1,mode="wrap");p=[i for i in range(36) if h[i]>=h[i-1] and h[i]>h[(i+1)%36]];p=sorted(p,key=lambda i:-h[i])[:2]
        print(k,[(i*5+2.5,round(h[i]/h.mean(),2)) for i in p])
if __name__=="__main__":
    a=crop("57265",(.12,.05,.68,.6),"z65.jpg");b=crop("57272",(.12,.25,.95,.9),"z72.jpg");c=crop("57283",(.1,.25,.9,.6),"z83.jpg")
    for i in (a,b,c):print(i.size)
    print("lying figure, crosshatch patches");angles(a,dict(back=(735,350,920,440),crown=(990,325,1090,380),sleeve=(500,490,650,590),under=(735,520,890,620),dark=(690,620,800,700),rshoulder=(1235,500,1300,620),relbow=(1220,690,1310,800),rcuff=(1160,780,1260,870)))
    print("hexagon cloth");angles(c,dict(lsleeve=(70,320,230,540),front=(320,290,385,390),rshoulder=(930,10,1110,210)))
