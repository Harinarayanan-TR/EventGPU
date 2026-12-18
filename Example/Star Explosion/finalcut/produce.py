"""Bounded raw spool for expensive frames, group checkpoint for every sequence."""
from lock import *
import numpy as np, fcntl
from PIL import Image
sys.path.insert(0,str(root))
W,H=4096,2160
sizes=dict(disclaimer=300,studio=900,titles=600,epilogue=600,credits=1200,dark=150,after=150)
version='fc1'
ff=['ffmpeg','-nostdin','-xerror','-loglevel','error','-y']
def read(p):
    try:return json.loads(p.read_bytes())
    except (OSError,ValueError):return {}
def valid(p,d):
    try:return p.is_file() and p.stat().st_size==d['bytes'] and sha(p)==d['sha256']
    except (OSError,KeyError):return False
def info(p):return dict(sha256=sha(p),bytes=p.stat().st_size)
def publish(p,stamp):
    save(p.with_suffix('.json'),{**stamp,**info(p)})
def concat(parts,dest,frames):
    index=dest.with_suffix('.txt')
    index.write_text(''.join(f"file '{p}'\n" for p in parts))
    tmp=dest.with_suffix('.part.mp4')
    sp.run(ff+['-f','concat','-safe','0','-i',index,'-map','0:v','-c:v','copy','-an','-video_track_timescale','90000','-movflags','+faststart',tmp],check=True)
    verify(tmp,frames,0);tmp.replace(dest)
def provenance(job):
    files=[Path(__file__)]
    gen=Path.home()/'EventGPU-GENESIS/eventgpu'
    if job=='after':
        files+=[root/'eventray5'/f for f in ['model.py','shock.glsl']]+[gen/'grid.py',gen/'lanes.py',root/'singularity/CIE_xyz_1931_2deg.csv']
    elif job=='studio':
        files+=[root/'finalcut'/f for f in ['studio.py','studio.glsl']]+[gen/'grid.py',out/'assets/archive.json']
    else:files+=[root/'finalcut/cards.py',out/'BRIEF.md']
    return dict(version=version,files={p.name:sha(p) for p in files},size=[W,H],fps=30,frames=sizes[job],seed=157)
class After:
    def __init__(self):
        from eventray5.model import bind_fields,shader,parameters
        from eventgpu.grid import Grid
        self.params=parameters
        q=out/'qc'
        self.code=shader()
        assert hashlib.sha256(self.code.encode()).hexdigest()==read(q/'science.json')['code_sha']
        v,g=map(read,[q/'native-v4.json',q/'native-g8.json'])
        assert v['sha256']==g['sha256'] and g['steps']==256
        self.grid=Grid();bind_fields()
        self.grid.compile(self.code)
    def __call__(self,i):
        if i>=144:return np.zeros((H,W,4),'<u2')
        return self.grid.run(self.code,W,H,self.params(i,256),rows=128)
def render(job):
    n=sizes[job];folder=out/'queue'/job;folder.mkdir(exist_ok=True)
    cfg=provenance(job)
    marker=folder/'scene.json'
    if marker.exists() and read(marker)!=cfg:raise RuntimeError('scene changed, preserve and version the queue')
    save(marker,cfg)
    path=out/'segments'/(job+'.mp4')
    if valid(path,read(path.with_suffix('.json'))):return
    if job=='after':scene=After()
    elif job=='studio':
        from studio import Studio
        scene=Studio()
    else:
        from cards import Cards
        scene=Cards(job)
    tic=time.monotonic();done=0;parts=[]
    def progress(i,state):
        dt=time.monotonic()-tic
        rec=dict(sequence=job,frame=i,total=n,phase=state,seconds_per_frame=round(dt/max(1,done),3),
                 eta_s=round(dt*(n-i)/done) if done else None,time=time.strftime('%F %T'))
        save(out/'now.json',rec)
        print(rec,flush=True)
    for start in range(0,n,30):
        if shutil.disk_usage(out).free<16*2**30:raise RuntimeError('storage reserve')
        dest=folder/f'{start:05}.mp4';parts.append(dest)
        tag=read(dest.with_suffix('.json'))
        if valid(dest,tag) and len(tag.get('records',[]))==30:continue
        part=dest.with_suffix('.part.mp4')
        records=[];paths=[]
        raw=job=='after'
        def get(i):
            before=time.monotonic()
            file=folder/f'{i:05}.raw';stamp=file.with_suffix('.raw.json')
            if raw and valid(file,read(stamp)):
                records.append(read(stamp));paths.append(file);return
            a=np.ascontiguousarray(scene(i))
            assert a.shape==(H,W,4) and a.dtype==np.dtype('<u2')
            data=memoryview(a).cast('B')
            rec=dict(i=i,sha256=hashlib.sha256(data).hexdigest(),bytes=len(data),render_s=time.monotonic()-before,mean=float(a[::12,::12,:3].mean()))
            if raw:
                tmp=file.with_suffix('.work');tmp.write_bytes(data);tmp.replace(file);save(stamp,rec)
                paths.append(file)
            if i%30==0 or (raw and i in (59,60,95,143,144)):
                Image.fromarray((a[::4,::4,:3]>>8).astype('uint8')).save(folder/f'{i:05}.png')
            records.append(rec)
            return data
        if raw:
            for i in range(start,start+30):
                progress(i,'rendering');get(i);done+=1
        progress(start+30 if raw else start,'encoding' if raw else 'render+encode')
        enc=time.monotonic()
        args=ff+['-f','rawvideo','-pix_fmt','rgba64le','-s','4096x2160','-r','30','-threads','1','-i','pipe:0','-an','-filter_threads','1',
                 '-vf','scale=iw:ih:out_color_matrix=bt709:in_range=full:out_range=tv:flags=accurate_rnd+full_chroma_int,format=yuv420p10le',
                 '-colorspace','bt709','-color_trc','bt709','-color_primaries','bt709','-c:v','libx264','-preset','veryfast','-crf','11','-threads','2',
                 '-x264-params','scenecut=0:rc-lookahead=4:open-gop=0','-g','30','-video_track_timescale','90000',part]
        with sp.Popen(args,stdin=sp.PIPE) as proc:
            for i in range(start,start+30):
                if raw:
                    with paths[i-start].open('rb') as data:shutil.copyfileobj(data,proc.stdin,1<<20)
                else:
                    proc.stdin.write(get(i));done+=1
                    if i%5==4:progress(i+1,'render+encode')
            proc.stdin.close()
            if proc.wait():raise RuntimeError('group encode failed')
        verify(part,30,0)
        assert [r['i'] for r in records]==list(range(start,start+30))
        part.replace(dest)
        publish(dest,dict(records=records,elapsed_s=time.monotonic()-enc))
        if not valid(dest,read(dest.with_suffix('.json'))):raise RuntimeError('group checksum')
        for file in paths:
            file.unlink();file.with_suffix('.raw.json').unlink()
    progress(n,'assembly')
    concat(parts,path,n)
    publish(path,dict(frames=n,job=job))
    progress(n,'video complete')
if __name__=='__main__':
    lock=(out/'queue.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    render(sys.argv[1])
