from core import *
import argparse
ap=argparse.ArgumentParser()
ap.add_argument('label')
ap.add_argument('--height',type=int,default=360)
ap.add_argument('--mode',default='fine')
ap.add_argument('--science',action='store_true')
ap.add_argument('--times',type=float,nargs='+',default=[12,42,80,97,127,165,206,229])
args=ap.parse_args()
j=Scene();d=Bridge()
print('GL init seconds',d.compile,'cross',j.cross,'proper',j.track[-1,1]*j.unit,flush=True)
folder=EVID/args.label;folder.mkdir(exist_ok=True)
images=[]
for k,t in enumerate(args.times):
    h=args.height;w=round(h*.95)*2
    start=time.monotonic()
    p=j.params(t,w,h,args.mode,science=args.science)
    a=d.image(p)
    frame=grade(a,j,t,args.science)
    print(t,w,h,'mean',round(frame.mean(),2),'t',round(time.monotonic()-start,4),'peak',d.guard.peak,flush=True)
    cv2.imwrite(str(folder/f'{k:02}.png'),frame)
    images.append(cv2.resize(frame,(456,240),interpolation=cv2.INTER_AREA))
if len(images)%2==0:
    cv2.imwrite(str(EVID/(args.label+'.jpg')),np.vstack([np.hstack(images[i:i+2])for i in range(0,len(images),2)]))
