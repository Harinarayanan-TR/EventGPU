"""Inspect every encoded frame, including the crossing interval and final fade."""
from observer import ROOT,Journey,np
import subprocess,sys,cv2,json
from pathlib import Path
cv2.setNumThreads(1)
j=Journey()
for file in sys.argv[1:]:
    path=Path(file)
    print(path)
    probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries','stream=codec_name,avg_frame_rate,width,height,nb_frames,duration,sample_rate','-of','json',file]))
    print(probe)
    v=probe['streams'][0]
    a,b=map(float,v['avg_frame_rate'].split('/'));fps=a/b
    proc=subprocess.Popen(['ffmpeg','-nostdin','-v','error','-xerror','-threads','2','-i',file,'-filter_threads','1','-vf','scale=228:120:flags=area,format=gray','-f','rawvideo','pipe:1'],stdout=subprocess.PIPE)
    metrics=[]
    prev=None
    while buf:=proc.stdout.read(228*120):
        im=np.frombuffer(buf,dtype=np.uint8).reshape(120,228).astype(np.float32)
        step=0. if prev is None else np.abs(im-prev).mean()
        metrics.append([len(metrics)/fps,im.mean(),im.std(),step,(im>=253).mean()])
        prev=im
    assert proc.wait()==0 and len(metrics)==round(120*fps)
    arr=np.array(metrics)
    np.savetxt(ROOT/'evidence/descent'/(path.stem+'-motion.csv'),arr,delimiter=',',header='t,meanY,stdY,deltaY,saturated',comments='',fmt='%.6f')
    index=int(np.ceil(j.cross*fps))
    print('Full decode',len(arr),'frames, adjacent delta Y p50/p95/max',np.percentile(arr[1:,3],[50,95,100]),'peak at',arr[arr[:,3].argmax(),0])
    print('Crossing [-2,+2] frame delta Y',arr[index-2:index+3,3],'maximum clipped area',arr[:,4].max())
    print('Unchanged before fade',int((arr[1:int(115*fps),3]==0).sum()))
