"""Full decode, chronological completeness and frame-to-frame luma statistics."""
import subprocess,json
from pathlib import Path
import numpy as np
root=Path('evidence/v3')
file='renders/blackwell.mp4'
def run(*args):
    return subprocess.check_output(args)
probe=json.loads(run('ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=width,height,codec_name,avg_frame_rate,nb_frames,duration','-of','json',file))['streams'][0]
print(probe)
assert [probe[k] for k in ('width','height','nb_frames','avg_frame_rate')]==[1280,720,'600','30/1']
raw=run('ffmpeg','-v','error','-xerror','-threads','2','-i',file,'-vf','scale=160:90:flags=area,format=gray','-f','rawvideo','pipe:1')
frames=np.frombuffer(raw,dtype=np.uint8).reshape(600,-1).astype(np.int16)
dif=np.mean(np.abs(np.diff(frames,axis=0)),axis=1)
print('Adjacent mean absolute Y difference at 160x90, 8-bit, p0 p50 p95 p100',np.percentile(dif,[0,50,95,100]))
print('Largest step into zero-based frame',np.argmax(dif)+1,'identical adjacent',np.count_nonzero(dif==0))
print('Restarts',[(int(i),float(dif[i-1])) for i in (322,425,443)])
assert np.min(dif)>0
np.savetxt(root/'temporal.csv',np.column_stack((np.arange(1,600),dif)),fmt='%d,%.5f',header='frame,mean_abs_8bit_delta',comments='')
run('ffmpeg','-y','-v','error','-xerror','-threads','2','-i',file,'-vf',"select='eq(n,0)+eq(n,119)+eq(n,238)+eq(n,360)+eq(n,479)+eq(n,599)',scale=480:270,tile=2x3",'-frames:v','1','-q:v','2',str(root/'film.jpg'))
