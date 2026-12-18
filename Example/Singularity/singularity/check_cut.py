"""Compare the actual encoded cut to the filtered native plates at matching times."""
from pathlib import Path
import subprocess, json, hashlib, math
import numpy as np,cv2
cv2.setNumThreads(1)
root=Path(__file__).resolve().parents[1]
out=root/'renders/singularity'
q=out/'queue/screen'
e=root/'evidence/v4'
def decode(index,count):
    stem=q/f'{index//150*150:06}'
    f=stem.with_suffix('.mp4')
    assert hashlib.sha256(f.read_bytes()).hexdigest()==json.loads(stem.with_suffix('.json').read_bytes())['sha256']
    raw=subprocess.check_output(['ffmpeg','-nostdin','-v','error','-xerror','-ss',str((index%150)/30),'-threads','1','-i',f,'-frames:v',str(count),'-filter_threads','1','-pix_fmt','bgr24','-f','rawvideo','pipe:1'])
    return np.frombuffer(raw,np.uint8).reshape(count,320,608,3)
def y(a):
    return cv2.cvtColor(a,cv2.COLOR_BGR2GRAY).astype(np.float64)
def metrics(a,b):
    def blur(x):return cv2.GaussianBlur(x,(11,11),1.5)
    aa=blur(a);bb=blur(b)
    dev_a=blur(a*a)-aa**2;dev_b=blur(b*b)-bb**2
    cov=blur(a*b)-aa*bb
    c1=2.55**2;c2=7.65**2
    ssim=((2*aa*bb+c1)*(2*cov+c2))/((aa**2+bb**2+c1)*(dev_a+dev_b+c2))
    return 10*math.log10(255**2/np.mean((a-b)**2)),ssim[5:-5,5:-5].mean()
def run():
    frames=decode(4951,12)
    print('indices 4951–4962, consecutive luma MAE',np.round(np.abs(np.diff(np.stack(list(map(y,frames))),axis=0)).mean(axis=(1,2)),4))
    assert cv2.imwrite(str(e/'screen-boundary.jpg'),np.vstack([np.hstack(frames[k:k+2])for k in (3,5,7)]))
    for i,name in [(450,'silence'),(1290,'approach'),(2610,'abyss'),(3840,'last-view'),(4956,'crossing'),(6180,'beyond'),(6840,'last-light')]:
        if not (q/f'{i//150*150:06}.json').exists():continue
        a=decode(i,1)[0]
        b=cv2.imread(str(out/'plates'/(name+'.png')),cv2.IMREAD_COLOR)
        # Camera footprints match when the 1.8963 frame is padded to 1.90.
        b=cv2.copyMakeBorder(b,0,0,4,4,cv2.BORDER_REPLICATE)
        b=cv2.resize(b,(608,320),interpolation=cv2.INTER_AREA)
        print(name,i,'Y PSNR dB %.3f SSIM %.5f'%metrics(y(a),y(b)),flush=True)
if __name__=='__main__':run()
