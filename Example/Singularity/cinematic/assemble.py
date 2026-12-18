"""Verify PNG checkpoints, encode restartable closed GOPs, mux the lossless score."""
import argparse, json, zlib, time, subprocess, hashlib, os, shutil
from pathlib import Path
from backend import ROOT,Guard
ap=argparse.ArgumentParser()
ap.add_argument('version',nargs='?',default='final')
ap.add_argument('--height',type=int,default=1080,help='SDR output height, 2020 for 3840 wide')
ap.add_argument('--output',default='the-last-light')
ap.add_argument('--test',type=int,help='encode the first N four-second groups only')
ap.add_argument('--crf',type=int,default=15)
ap.add_argument('--threads',type=int,choices=[1,2,3],default=2)
ap.add_argument('--silent',action='store_true')
args=ap.parse_args()
for word in (args.version,args.output):
    if not word.replace('-','').isalnum():ap.error('invalid name')
src=ROOT/'renders/descent'/args.version
settings=(src/'manifest.json').read_bytes()
meta=json.loads(settings)
fps=meta['fps']
n=fps*120
assert meta['frames']==n and meta['times'] is None
h=args.height
w={2020:3840,4042:7680}.get(h,round(h*1.90/2)*2)
assert 64<=h<=4042 and not h%2 and 0<=args.crf<=35
audio=ROOT/'renders/last-light.wav'
if not args.silent and not audio.exists():ap.error('Run score.py first')
target=ROOT/'renders'/(args.output+'.mp4')
seg=src/f'encode-{h}-{args.crf}'
seg.mkdir(exist_ok=True)
base=['ffmpeg','-nostdin','-hide_banner','-v','error','-xerror','-y']
guard=Guard()
start=time.monotonic()
def valid_png(i):
    path=src/f'{i:05}.png'
    data=path.read_bytes()
    if zlib.crc32(data)!=json.loads(path.with_suffix('.crc').read_bytes())['png']:
        raise RuntimeError(f'Bad checkpoint {path}. Rerun production with the same parameters.')
    return data
def digest(path):
    check=hashlib.sha256()
    with path.open('rb') as f:
        while block:=f.read(1048576):check.update(block)
    return check.hexdigest()
def inspect(path,frames):
    s=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_entries',
        'stream=width,height,nb_frames,duration,avg_frame_rate','-of','json',path]))['streams'][0]
    assert (int(s['nb_frames']),s['width'],s['height'],s['avg_frame_rate'])==(frames,w,h,f'{fps}/1'),s
    assert abs(float(s['duration'])-frames/fps)<.0001
def room():
    guard.memory(384*1024**2)
    if shutil.disk_usage(seg).free<2**31:raise RuntimeError('Low disk space')
groups=[]
saved=0
config=['-f','image2pipe','-framerate',str(fps),'-c:v','png','-threads','1','-i','pipe:0',
        '-an','-filter_threads','1','-vf',f'scale={w}:{h}:flags=lanczos+accurate_rnd:out_color_matrix=bt709,format=yuv420p,setsar=1',
        '-color_primaries','bt709','-color_trc','bt709','-colorspace','bt709','-c:v','libx264',
        '-threads',str(args.threads),'-preset','veryfast','-crf',str(args.crf),'-g',str(fps*2),
        '-x264-params','open-gop=0:scenecut=0:rc-lookahead=8','-video_track_timescale','90000']
for k in range(0,n,4*fps):
    if args.test is not None and len(groups)>=args.test:break
    room()
    begin=time.monotonic()
    dest=seg/f'{k:05}.mp4'
    tmp=dest.with_suffix('.part.mp4')
    stamp=dest.with_suffix('.sha256')
    checks=hashlib.sha256(settings+json.dumps(config).encode())
    interval=range(k,k+4*fps)
    for i in interval:
        checks.update(valid_png(i))
    key=checks.hexdigest()
    if dest.exists() and stamp.exists() and stamp.read_text()==key+' '+digest(dest):
        saved+=1
    else:
        proc=subprocess.Popen(base+config+[tmp],stdin=subprocess.PIPE)
        try:
            for i in interval:
                guard.poll()
                proc.stdin.write(valid_png(i))
            proc.stdin.close()
            if proc.wait():raise RuntimeError(f'encoder failed at {k}')
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait()
        inspect(tmp,len(interval))
        tmp.replace(dest)
        stamp.write_text(key+' '+digest(dest))
        print(f'{k//fps:03}–{k//fps+4:03}s   {time.monotonic()-begin:.2f}s   peak {guard.peak} C   THR +{guard.last-guard.base}   total {time.monotonic()-start:.1f}s',flush=True)
    groups.append("file '"+dest.name+"'")
print('groups verified',len(groups),'reused',saved,flush=True)
if args.test is None:
    assert len(groups)==30
    index=seg/'list.txt'
    index.write_text('\n'.join(groups)+'\n')
    temp=target.with_suffix('.part.mp4')
    mux=base+['-f','concat','-safe','1','-i',index]
    if not args.silent:mux+=['-i',audio,'-map','0:v:0','-map','1:a:0','-af','volume=-3.8dB','-c:a','aac','-b:a','224k','-threads:a','1']
    room()
    subprocess.run(mux+['-c:v','copy','-t','120','-metadata','title='+meta['title'],'-movflags','+faststart',temp],check=True)
    inspect(temp,n)
    temp.replace(target)
    print(target.name,digest(target),time.monotonic()-start,'s')
