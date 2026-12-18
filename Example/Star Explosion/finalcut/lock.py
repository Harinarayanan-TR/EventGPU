from guard import *
import hashlib
from fractions import Fraction
src=root/'renders/singularity/four.mp4'
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for chunk in iter(lambda:f.read(1<<20),b''):h.update(chunk)
    return h.hexdigest()
def verify(p,n,audio=1):
    def probe(*arg):return json.loads(sp.check_output(['ffprobe','-v','error',*arg,'-of','json',p]))
    streams=probe('-show_streams')['streams']
    v=streams[0]
    assert (v['width'],v['height'],v['avg_frame_rate'],int(v['nb_frames']),v['pix_fmt'])==(4096,2160,'30/1',n,'yuv420p10le')
    assert len(streams)==1+audio
    for i,s in enumerate(streams):
        assert float(s['start_time'])==0 and abs(float(s['duration'])-n/30)<.001
        packets=probe('-select_streams',str(i),'-show_entries','packet=pts,dts,duration')['packets']
        assert all(x['dts']<y['dts'] for x,y in zip(packets,packets[1:]))
        if i==0:assert sorted(x['pts'] for x in packets)==[k*int(Fraction(1,30)/Fraction(s['time_base'])) for k in range(n)]
        else:
            assert s['sample_rate']=='48000' and s['channels']==2
            assert all(x['pts']+x['duration']==y['pts'] for x,y in zip(packets,packets[1:]))
    return streams
if __name__=='__main__':
    digest=sha(src)
    assert digest==json.loads((src.parent/'queue/four/completed.json').read_text())['sha256']
    report=dict(source=str(src),sha256=digest,streams=verify(src,7200))
    b=out/'recovery/four.mp4'
    if not b.exists():
        t=b.with_suffix('.copy');shutil.copyfile(src,t);t.chmod(0o444);t.replace(b)
    assert sha(b)==digest and not b.samefile(src)
    report.update(backup=str(b),decode='in progress')
    save(out/'principal.json',report)
    sel='+'.join('eq(n\\,%d)'%(30*t) for t in [7,29,54,71,98,113,136,150,167,194,221,233])
    sp.run(['ffmpeg','-nostdin','-xerror','-v','error','-threads','2','-i',src,'-filter_threads','1','-map','0:v','-vf','select='+sel+',scale=480:-2,tile=3x4','-threads','1','-update','1','-y',out/'qc/principal.png','-map','0:a','-f','null','-','-progress',out/'logs/decode.log'],check=True)
    report.update(decode='complete');save(out/'principal.json',report)
