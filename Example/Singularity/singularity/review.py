"""Review the actual decodes. Measure frame clocks, image changes and audio endpoints."""
from pathlib import Path
import subprocess,json,sys,hashlib
import cv2,numpy as np
cv2.setNumThreads(1)
base=Path(__file__).resolve().parents[1]
evid=base/'evidence/v4'
def review(label):
    path=base/'renders/singularity'/(label+'.mp4')
    ff=['ffprobe','-v','error','-of','json']
    info=json.loads(subprocess.check_output(ff+['-show_streams',path]))['streams']
    v=info[0];fps=int(v['avg_frame_rate'].split('/')[0]);n=240*fps
    packets=json.loads(subprocess.check_output(ff+['-select_streams','v:0','-show_entries','packet=pts_time,duration_time',path]))['packets']
    stamps=np.sort([float(p['pts_time'])for p in packets])
    err=np.abs(stamps-np.arange(n)/fps)
    assert len(stamps)==n and len(np.unique(stamps))==n and err.max()<.000002
    assert int(v['nb_frames'])==n and abs(float(v['duration'])-240)<.0001
    print(label,[(s['codec_name'],s.get('sample_rate'),s['duration'],s.get('channels')) for s in info],v['width'],v['height'],n,'frames, max PTS discrepancy',err.max())
    if label not in ('science','pilot'):
        assert len(info)==2 and info[1]['channels']==2 and info[1]['sample_rate']=='48000' and abs(float(info[1]['duration'])-240)<.002
    w,h=342,180
    ff=['ffmpeg','-nostdin','-v','error','-xerror','-threads','1','-filter_threads','1','-i',path,'-map','0:v','-vf',f'scale={w}:{h}:flags=area','-pix_fmt','bgr24','-f','rawvideo','pipe:1']
    if len(info)==2:ff+=['-map','0:a','-f','null','/dev/null']
    board=[];cross=[];data=[];prev=None;last=None
    k=round(165.20372214*fps)
    with subprocess.Popen(ff,stdout=subprocess.PIPE)as proc:
        for i in range(n):
            a=np.frombuffer(proc.stdout.read(w*h*3),np.uint8).reshape(h,w,3)
            if i%(fps*10)==0:board.append(a)
            if -3<=i-k<3:cross.append(a)
            q=cv2.cvtColor(a,cv2.COLOR_BGR2GRAY)
            diff=cv2.absdiff(q,prev).mean() if prev is not None else 0
            # A second difference in mean luma highlights isolated exposure jumps.
            data.append((i,i/fps,q.mean(),diff,float(np.count_nonzero(q>=254))/q.size))
            prev=q
        assert proc.stdout.read()==b'' and proc.wait()==0
    def sheet(images,cols,name):
        a=np.vstack([np.hstack(images[k:k+cols])for k in range(0,len(images),cols)])
        assert cv2.imwrite(str(evid/(label+name+'.jpg')),a,[cv2.IMWRITE_JPEG_QUALITY,95])
    sheet(board,4,'-contact');sheet(cross,3,'-cross')
    ar=np.array(data);body=ar[fps*6:-fps*7]
    np.savetxt(evid/(label+'-decode.csv'),ar,delimiter=',',fmt='%.7g',comments='',header='frame,seconds,meanY,meanAbsDelta,nearWhiteShare')
    print('non-fade Y range',body[:,2].min(),body[:,2].max(),'meanAbsDelta p50/p95/max',np.percentile(body[:,3],[50,95,100]),'largest at',body[np.argmax(body[:,3]),1])
    print('crossing mean deltas',ar[k-3:k+3,3],'peak near-white share',ar[:,4].max(),'zero difference within body',np.sum(body[:,3]==0))
    assert body[:,2].min()>1 and np.all(body[:,3]>0)
if __name__=='__main__':
    for label in sys.argv[1:]:review(label)
