"""Build a delivery inventory and transparent statistics from completed jobs."""
from observer import ROOT, Journey, np
import csv, hashlib, json, shutil, subprocess
from pathlib import Path
from statistics import mean
root=ROOT/'renders'
out=ROOT/'evidence/descent'
j=Journey()
def fingerprint(f):
    h=hashlib.sha256()
    with f.open('rb')as stream:
        while b:=stream.read(262144):h.update(b)
    return h.hexdigest()
def collect(ver):
    folder=root/'descent'/ver
    meta=json.loads((folder/'manifest.json').read_text())
    csvpath=folder/'timing.csv'
    raw=list(csv.DictReader(csvpath.open()))
    rows={int(x['frame']):x for x in raw}
    def values(key):return np.array([float(row[key]) for row in rows.values()])
    w,h=meta['width'],meta['height']
    times=values('elapsed_s')
    indices=values('frame').astype(int)
    samples=sum(int(x.get('spp',meta['spp'])) for x in rows.values())
    rays=samples*w*h
    cpu=values('CPU_pct')
    gpu=values('GPU_pct')
    summary=dict(width=w,height=h,fps=meta['fps'],completed=len(rows),requested=meta['frames'],mode=meta['quality'],
        rays=rays,sample_passes=samples,logged_s=times.sum(),trace_including_guard_s=values('trace_s').sum(),
        mean_s=times.mean(),p50_s=np.median(times),p95_s=np.percentile(times,95),worst_s=times.max(),
        slowest=int(indices[times.argmax()]),peak_RSS_MiB=values('RSS_MiB').max(),max_end_C=values('temp_C').max(),
        throttle_delta=int(values('throttle_increase').sum()),cooling_s=values('cooling_s').sum(),
        mean_system_cpu_pct=np.average(cpu,weights=times),mean_render_engine_pct=np.average(gpu,weights=times) if ver not in ['scout','key-one'] else None,
        rays_per_wall_s=rays/times.sum(),shader_host_digest=meta['hash'],queue=f'renders/descent/{ver}')
    if ver in ('final','uhd','apex','science'):
        shutil.copyfile(csvpath,out/(ver+'-timing.csv'))
        shutil.copyfile(folder/'manifest.json',out/(ver+'-settings.json'))
    if ver=='final':
        assert list(sorted(rows))==list(range(3600))
        print('Signal thresholds',max(gpu),max(cpu))
        for k in range(6):
            span=(indices//600==k)
            x=times[span]
            print('chapter',k+1,'sum, mean, median, p95, max, cooling',*[round(v,4)for v in (x.sum(),x.mean(),np.median(x),np.percentile(x,95),x.max(),values('cooling_s')[span].sum())])
    if ver=='uhd':
        sizes=[(folder/f'{i:05}.png').stat().st_size for i in rows]
        print('UHD frames',list(rows),'GiB extrapolated',np.mean(sizes)*3600/2**30,'hours',times.mean(),'seconds',times,'sizes',sizes)
        summary['indices']=list(rows)
    print(ver,' '.join(f'{k}={v:.4f}' for k,v in summary.items() if isinstance(v,(int,float))))
    return summary
def media(path):
    streams=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries','stream=codec_name,width,height,nb_frames,duration,avg_frame_rate,sample_rate,channels,pix_fmt','-of','json',path]))['streams']
    return dict(path=str(path.relative_to(ROOT)),size_bytes=path.stat().st_size,sha256=fingerprint(path),streams=streams)
versions=['scout','scout2','scout3','key-one','key-two','key-three','final','science','uhd','apex']
jobs={v:collect(v) for v in versions if (root/'descent'/v/'timing.csv').exists()}
files=[root/x for x in ['the-last-light.mp4','last-light-preview.mp4','last-light-science.mp4','last-light.wav','last-light-8k.png','blackwell.mp4','blackwell-8k.png','eclipse-4k.png']]+sorted((root/'chapter').glob('*.png'))
assert len(files)==15 and len(jobs)==10
info=dict(title=j.cfg['title'],release='EventRay 3.0',configuration='cinematic/last-light.json',camera='evidence/descent/trajectory.csv',
          crossing_s=j.cross,proper_s=j.proper(j.radius(120))*j.unit,delivery='2052x1080 SDR reconstructed from 912x480 fresh rays, 30 fps, 120 s',
          status='Complete film, scored preview, diagnostic, native plates and experimental still. Full UHD queue incomplete.',
          resume='cinematic/master.sh all',reproduction='THE_LAST_LIGHT.md',tests='CINEMATIC_BENCHMARKS.md',
          jobs=jobs,media=[media(f) for f in files])
(ROOT/'RENDER_MANIFEST').write_text(json.dumps(info,indent=2)+'\n')
