"""Read every packet clock, test decoded chart transitions, compare against fine keys."""
from observer import Journey,ROOT,np
import json,sys,subprocess
from pathlib import Path
from fractions import Fraction
import cv2
cv2.setNumThreads(1)
def inspect_streams(movie):
    stream=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json',movie]))['streams']
    vid=stream[0]
    fps=Fraction(vid['avg_frame_rate'])
    assert fps in (6,30) and len(stream) in (1,2)
    for s in stream:
        assert abs(float(s['duration'])-120)<.001
        packets=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams',str(s['index']),'-show_entries','packet=pts,dts,duration','-of','json',movie]))['packets']
        assert all(p['dts']<q['dts'] for p,q in zip(packets,packets[1:]))
        clocks=sorted(p['pts']for p in packets)
        tb=Fraction(s['time_base'])
        if s['codec_type']=='video':
            assert len(clocks)==120*fps and all(pts*tb==i/fps for i,pts in enumerate(clocks))
            assert all(p['duration']*tb==1/fps for p in packets)
            print(movie.name,len(clocks),'video frames, exact PTS and durations, ordered DTS',fps,'fps')
        else:
            assert s['sample_rate']=='48000' and s['channels']==2
            assert all(p['pts']+p['duration']==q['pts']for p,q in zip(packets,packets[1:]))
            assert (packets[-1]['pts']+packets[-1]['duration'])*tb==120
            print('Contiguous stereo',s['codec_name'],s['sample_rate'],'Hz, endpoint 120 s')
def ssim(a,b):
    blur=lambda x:cv2.GaussianBlur(x,(11,11),1.5)
    u,v=blur(a),blur(b)
    return np.mean(((2*u*v+6.5025)*(2*(blur(a*b)-u*v)+58.5225))/((u*u+v*v+6.5025)*(blur(a*a)+blur(b*b)-u*u-v*v+58.5225)))
def compare_keys(keys):
    root=ROOT/'renders/descent'
    settings=json.loads((root/keys/'manifest.json').read_bytes())
    pairs=list(enumerate(settings['times'])) if settings['times'] else [(int(f.stem),int(f.stem)/30) for f in sorted((root/keys).glob('*.png'))]
    for k,t in pairs:
        def read(name,i):
            return cv2.imread(str(root/name/f'{i:05}.png'),cv2.IMREAD_GRAYSCALE).astype(np.float32)
        frame=round(t*30)
        if abs(frame/30-t)>.00001:continue
        src=read('final',frame)
        truth=cv2.resize(read(keys,k),src.shape[::-1],interpolation=cv2.INTER_AREA)
        mae=np.abs(src-truth).mean()
        print(keys,'comparison',t,'s  MAE %.4f PSNR %.3f SSIM %.5f'%(mae,cv2.PSNR(src,truth),ssim(src,truth)))
    stats=np.loadtxt(ROOT/'evidence/descent/the-last-light-motion.csv',delimiter=',',skiprows=1)
    for frame in [1591,1950,2590,2721,3211,3540]:
        print('transition frame',frame,'adjacent luma MAE',stats[frame-2:frame+3,3])
    joins=np.arange(120,3600,120)
    print('segment joins, max excess vs adjacent deltas',np.max(stats[joins,3]-.5*(stats[joins-1,3]+stats[joins+1,3])))
for name in sys.argv[1:]:
    if name.endswith('.mp4'):inspect_streams(Path(name))
    else:compare_keys(name)
