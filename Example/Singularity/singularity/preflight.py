"""Preflight on actual native images. Refuse mismatched geometry or missing evidence."""
from core import *
import subprocess,tempfile
from plates import chapters
from produce import modes
def preflight(profile):
    w,h,fps,mode,spp,bits,span,crf=modes[profile]
    assert bits==16 and fps==30 and mode=='master'
    sensor=Safety()
    free=sensor.memory(w*h)
    names=[name for t,name in chapters]+['gargantua-8k']
    for name in names:
        path=OUT/'plates'/(name+'.png')
        info=json.loads(path.with_suffix('.json').read_bytes())
        assert digest(path)==info['sha'] and info['configuration']['scene']==digest(SRC/'edition.json')
        assert info['configuration']['library']==(BUILD/'library').read_text()
    image=OUT/'plates'/('approach.png' if profile=='four' else 'gargantua-8k.png')
    start=time.monotonic()
    with tempfile.TemporaryDirectory(dir=BUILD)as tmp:
        path=Path(tmp)/'test.mp4'
        subprocess.run(['ffmpeg','-nostdin','-v','error','-xerror','-threads','1','-filter_threads','1','-i',image,'-frames:v','1','-r','30','-vf','scale=iw:ih:out_color_matrix=bt709,format=yuv420p10le','-pix_fmt','yuv420p10le','-c:v','libx264','-threads','2','-preset','veryfast','-crf',str(crf),path],check=True)
        info=json.loads(subprocess.check_output(['ffprobe','-v','error','-of','json','-show_streams',path]))['streams'][0]
        assert (info['width'],info['height'],info['pix_fmt'])==(w,h,'yuv420p10le')
        subprocess.run(['ffmpeg','-v','error','-xerror','-threads','1','-i',path,'-f','null','-'],check=True)
        framebytes=path.stat().st_size
    # Budget for one raw group plus backup, video and final mux. P/B ratios unknown.
    scratch=w*h*6*fps*span
    seconds=240
    budget=2**32+2*scratch
    disk=shutil.disk_usage(OUT).free
    print(profile,w,h,'available MiB',free,'native intra-frame bytes',framebytes,'codec round-trip seconds',time.monotonic()-start)
    print('free GiB',disk/2**30,'reserved incl double scratch GiB',budget/2**30,'average video budget Mbit/s',(disk-budget)/2.25/seconds/125000)
    for f in [.15,.5,1]:
        print('hypothetical mean frame size / tested intra',f,'delivery GiB',f*framebytes*seconds*fps/2**30)
    if disk<budget+2.25*seconds*fps*framebytes*.15:raise SystemExit('Insufficient space. Re-evaluate CRF and storage before running.')
if __name__=='__main__':preflight(sys.argv[1])
