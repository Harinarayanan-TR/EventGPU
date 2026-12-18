"""Recompute matched display metrics using OpenCV and the stored film logs."""
from pathlib import Path
import re
import cv2
import numpy as np
cv2.setNumThreads(1)
root=Path('evidence/v3')
def y(name):
    image=cv2.imread(str(root/(name+'.png')))
    return np.sum(image*np.array([.0722,.7152,.2126]),axis=2)/255.
def edge(img):
    return np.hypot(cv2.Sobel(img,-1,1,0)/8,cv2.Sobel(img,-1,0,1)/8)
def compare(ref,*views):
    gold=y(ref)
    eg=edge(gold)
    mask=eg>=np.percentile(eg,90.)
    for name in views:
        a=y(name)
        da=edge(a)
        print(ref,name,'luma RMS %.6f edge RMS %.6f top decile edge RMS %.6f mean Y %.5f'%
              (np.sqrt(np.mean((gold-a)**2)),np.sqrt(np.mean((eg-da)**2)),np.sqrt(np.mean((eg[mask]-da[mask])**2)),a.mean()))
compare('ground','bilinear','spatial','history-old','temporal')
compare('midpoint','held','interpolated')
compare('after','old')
for name in ['film','hero','8k','endurance','ui-motion']:
    log=(root/(name+'.log')).read_text()
    print(name)
    for metric,regex in [('host CPU %',r'CPU (\d+)%'),('process GPU %',r'GPU (\d+)%'),('RSS MiB',r'(\d+) MiB   \d+°'),('package C',r'(\d+)°C')]:
        values=[int(x)for x in re.findall(regex,log)]
        if values:print(metric,'observations',len(values),'min/median/max',min(values),np.median(values),max(values))
    print('sum sampled THR deltas',sum(map(int,re.findall(r'THR \+(\d+)',log))),'cooling calls',log.count('cooling'))
    if name=='film':
        frames=[int(f)for f in re.findall(r'frame (\d+)/600',log)]
        print('completed count',len(frames),'missing',sorted(set(range(1,601))-set(frames)))
        print('counter increments', [line for line in log.splitlines() if re.search(r'THR \+[1-9]',line)])
