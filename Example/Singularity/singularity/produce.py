"""Verified rolling film queue. Each job is a directory of numbered video groups."""
from core import *
from render_power import Supply
supply=Supply()
import fcntl,signal,subprocess,sys,argparse,zlib
fast=None
modes={
 'pilot':(342,180,6,'film',1,8,8,16),
 'science':(380,200,6,'fine',1,8,8,15),
 'screen':(608,320,30,'film',1,8,5,14),
 'four':(4096,2160,30,'master',4,16,1,12),
 'eight':(8192,4320,30,'master',6,16,1,12)}
def atomic(file,data):
    tmp=file.with_suffix(file.suffix+'.part')
    tmp.write_bytes(data);tmp.replace(file)
def save(file,data):atomic(file,json.dumps(data,indent=1).encode())
def battery():
    f=next(Path('/sys/class/power_supply').glob('BAT*/status'),None)
    return (f.read_text().strip(),read(f.with_name('capacity'))) if f else ('unknown',100)
def sample(i,t,w,h,fps,mode,spp,bits,science):
    count=spp
    if args.profile=='screen' and (50<=t<106 or 214<=t<231):count=2
    offsets=[(.5,.5)] if count==1 else [(.25,.63),(.75,.37)] if count==2 else [(.125,.375),(.375,.875),(.625,.125),(.875,.625)] if count==4 else [(.083,.583),(.25,.083),(.417,.917),(.583,.25),(.75,.75),(.917,.417)]
    d.guard.memory(w*h)
    im=None
    for k,(dx,dy) in enumerate(offsets):
        u=max(0.,t+.58*((k+.5)/count-.5)/fps)
        p=j.params(u,w,h,mode,dx,dy,science)
        if fast is not None:
            fast.add(p,k+1)
            continue
        a=d.image(p,policy)
        if im is None:im=a
        else:im+=(a-im)/(k+1)
        del a
    if fast is not None:return fast.grade(j,t),count
    return grade(im,j,t,science,bits),count
def report(s):
    print(s,flush=True)
    atomic(folder/'progress',str(s).encode())
def check():
    while True:
        if halt or (folder/'stop').exists():raise SystemExit('stopped, checkpoints retained')
        state,q=battery()
        reason=None
        if (folder/'pause').exists():reason='paused'
        elif heavy:
            reason=supply.read().reason or None
            if not d.guard.temp():reason='thermal telemetry unavailable'
        elif state=='Discharging' and q<=24:reason=f'waiting for AC ({q}%)'
        try:d.guard.memory(w*h)
        except RuntimeError as e:reason=str(e)
        if reason is None:return
        if not (folder/'progress').exists() or (folder/'progress').read_text()!=reason:report(reason)
        time.sleep(8)
def hashes():
    files=[Path(__file__),SRC/'core.py',SRC/'edition.json',SRC/'bridge.cpp',BUILD/'flight.glsl',BUILD/'thermal.glsl',BUILD/'planck.bin',ROOT/'native/ray.glsl',ROOT/'cinematic/observer.py',ROOT/'native/compute.hpp',OUT/'field.f16']
    return {f.name:digest(f)for f in files}

def install_manifest(log,cfg):
    """Allow just the original producer to migrate. All original render inputs stay pinned."""
    if log.exists():
        old=json.loads(log.read_text())
        if old==cfg:return
        # The previous entry point is preserved in git at ca9ae41.
        prior='4aeaf39b387cc05a8188967c2d360dec5b177bce0e65a414e25ec432eb20f273'
        expected={**cfg,'hashes':{**cfg['hashes'],'produce.py':prior}}
        expected.pop('host_filter',None)
        if old!=expected:raise SystemExit('version or settings changed, use --job NEW-NAME')
        archive=log.with_name('original-manifest.json')
        if archive.exists() and json.loads(archive.read_bytes())!=old:
            raise SystemExit('prior manifest conflict')
        save(archive,old)
        print('Upgrading producer, retained original manifest and render hashes',flush=True)
    save(log,cfg)
def match(path,h):return path.exists() and digest(path)==h
def valid_group(key):
    try:
        tag=json.loads((folder/(key+'.json')).read_text())
        return tag if len(tag['frames'])==length and match(folder/(key+'.mp4'),tag['sha256']) else None
    except (ValueError,KeyError,OSError):return None
def clock_check(path,n):
    info=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=width,height,avg_frame_rate,nb_frames,duration','-of','json',path]))['streams'][0]
    assert [info['width'],info['height'],info['avg_frame_rate'],int(info['nb_frames'])]==[w,h,f'{fps}/1',n] and abs(float(info['duration'])-n/fps)<.001
def frame(i):
    path=spool/f'{i:06}.raw'
    stamp=path.with_suffix('.json')
    try:
        meta=json.loads(stamp.read_text())
        if match(path,meta['sha']):return meta
    except (ValueError,KeyError,OSError):pass
    check()
    tick=time.monotonic();t=i/fps
    old=d.guard.th;before=d.guard.wait
    for attempt in range(2):
        try:
            img,samples=sample(i,t,w,h,fps,mode,spp,bits,science)
            break
        except (RuntimeError,FloatingPointError):
            if attempt:raise
            time.sleep(3);check()
    pathpart=path.with_suffix('.work')
    img.tofile(pathpart);pathpart.replace(path)
    sha=hashlib.sha256(memoryview(img)).hexdigest()
    if digest(path)!=sha:raise IOError(path)
    entry=dict(i=i,t=t,samples=samples,mean=round(float(img.mean()),5),sha=sha,seconds=time.monotonic()-tick,temp=d.guard.temp(),throttle=d.guard.th-old,cooling=d.guard.wait-before)
    save(stamp,entry)
    if heavy or i%fps==0:report(f'{args.job} {i}/{n} {t:.2f}s  {entry["seconds"]:.3f}s  {entry["temp"]} C  {battery()}')
    return entry
def group(k):
    key=f'{k:06}'
    ready=valid_group(key)
    if ready:return ready['bytes'],True
    check()
    scratch=w*h*3*(bits//8)*length
    if shutil.disk_usage(OUT).free<2**32+2*scratch:raise SystemExit('scratch reserve reached')
    frames=[frame(i)for i in range(k,k+length)]
    check()
    tick=time.monotonic()
    tmp=folder/(key+'.part.mp4')
    paths=[spool/f'{i:06}.raw'for i in range(k,k+length)]
    ff=['ffmpeg','-nostdin','-loglevel','error','-xerror','-y','-f','rawvideo','-pix_fmt','bgr48le'if bits==16 else 'bgr24','-s',f'{w}x{h}','-r',str(fps),'-threads','1','-i','pipe:0','-an','-filter_threads','1','-vf','scale=iw:ih:out_color_matrix=bt709,format='+('yuv420p10le' if bits==16 else 'yuv420p'),'-colorspace','bt709','-color_trc','bt709','-color_primaries','bt709','-c:v','libx264','-preset','veryfast','-crf',str(crf),'-threads','2','-x264-params','scenecut=0:rc-lookahead=4:open-gop=0','-g',str(length),'-video_track_timescale','90000',tmp]
    with subprocess.Popen(ff,stdin=subprocess.PIPE)as proc:
        for f in paths:
            d.guard.poll()
            with f.open('rb') as source:shutil.copyfileobj(source,proc.stdin,1048576)
        proc.stdin.close()
        if proc.wait():raise IOError('encoder')
    clock_check(tmp,length)
    if heavy:subprocess.run(['ffmpeg','-v','error','-xerror','-threads','2','-i',tmp,'-f','null','-'],check=True)
    size=tmp.stat().st_size
    record=dict(bytes=size,sha256=digest(tmp),encode_s=time.monotonic()-tick,frames=frames)
    tmp.replace(folder/(key+'.mp4'))
    save(folder/(key+'.json'),record)
    assert valid_group(key)
    for f in paths:
        f.unlink();f.with_suffix('.json').unlink()
    return size,False
def mux():
    lines=[]
    for i in range(0,n,length):
        if not valid_group(f'{i:06}'):raise SystemExit(f'invalid group at {i}')
        lines.append(f"file '{i:06}.mp4'")
    index=folder/'film.txt';atomic(index,('\n'.join(lines)+'\n').encode())
    dest=OUT/(args.job+'.mp4');tmp=OUT/(args.job+'.part.mp4')
    ff=['ffmpeg','-nostdin','-loglevel','error','-xerror','-y','-f','concat','-safe','1','-i',index]
    if not science and (OUT/'score.wav').exists():
        ff+=['-i',OUT/'score.wav','-map','0:v','-map','1:a','-c:a','aac','-b:a','256k','-threads:a','1']
    subprocess.run(ff+['-c:v','copy','-metadata','title='+j.cfg['title'],'-t','240','-movflags','+faststart',tmp],check=True)
    clock_check(tmp,n);tmp.replace(dest)
    save(folder/'completed.json',dict(path=dest.name,sha256=digest(dest),frames=n))
    report('complete '+str(dest))
def stop(*_):
    global halt
    halt=True
if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('profile',choices=modes)
    cli.add_argument('--job')
    cli.add_argument('--backend',choices=['gpu','cpu','split'],default='gpu')
    cli.add_argument('--limit',type=int,default=0)
    cli.add_argument('--mux',action='store_true')
    cli.add_argument('--batch-rows',type=int,choices=(32,64))
    args=cli.parse_args();args.job=args.job or args.profile
    if not args.job.replace('-','').isalnum():cli.error('simple job name required')
    w,h,fps,mode,spp,bits,span,crf=modes[args.profile]
    science=args.profile=='science';heavy=bits==16
    n=240*fps;length=fps*span;policy=args.backend
    folder=OUT/'queue'/args.job;spool=folder/'work';spool.mkdir(exist_ok=True,parents=True)
    lock=(OUT/'queue/producer.lock').open('w')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    halt=False;signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
    j=Scene()
    if args.mux:
        cfg=json.loads((folder/'manifest.json').read_text())
        assert cfg['profile']==args.profile and cfg['frames']==n and cfg['fps']==fps and cfg['size']==[w,h]
        mux();sys.exit()
    shape=selected()
    previous=folder/'manifest.json'
    if previous.exists():shape=json.loads(previous.read_text()).get('shape',2)
    cfg=dict(shape=shape,profile=args.profile,mode=mode,size=[w,h],bits=bits,frames=n,fps=fps,samples=spp,group=length,backend=policy,hashes=hashes())
    log=folder/'manifest.json'
    rows=args.batch_rows
    if log.exists() and rows is None:rows=json.loads(log.read_text()).get('host_filter',{}).get('rows')
    if rows is not None:
        if args.profile!='four' or policy!='gpu' or rows not in (32,64):
            cli.error('batched filtering is for the 4K GPU master only')
        from speed import FastMaster,LIBRARY
        cfg['host_filter']=dict(rows=rows,sha256={f.name:digest(f) for f in
            (SRC/'filter.cpp',SRC/'speed.py',LIBRARY,BUILD/(BUILD/'library').read_text())})
    if heavy:
        while True:
            if halt or (folder/'stop').exists():raise SystemExit('stopped')
            msg='paused' if (folder/'pause').exists() else supply.read().reason
            if not msg:break
            if not (folder/'progress').exists() or (folder/'progress').read_text()!=msg:report(msg)
            time.sleep(10)
    d=Bridge(cpu=policy=='cpu',shape=shape)
    if rows is not None:
        fast=FastMaster(d,shape,rows)
        print('4K batch rows',rows,'native host filter',cfg['host_filter']['sha256']['filter.so'],flush=True)
    install_manifest(log,cfg)
    t0=time.monotonic()
    reused=done=size=0
    for k in range(0,n,length):
        total,hit=group(k);size+=total;reused+=int(hit)
        if hit:continue
        done+=1
        elapsed=time.monotonic()-t0
        estimate=size*n/(k+length)
        report(f'{args.job} verified {k+length}/{n} reused {reused} groups {elapsed:.1f}s ETA {(n-k-length)/length*elapsed/done:.1f}s expected {estimate/2**30:.3f} GiB peak {d.guard.peak} C THR +{d.guard.th-d.guard.initial} RSS {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024:.1f} MiB')
        if args.limit and done>=args.limit:sys.exit()
        if shutil.disk_usage(OUT).free<2.25*estimate-size+2**32:raise SystemExit('Projected group and delivery space exceeds reserve')
    mux()
