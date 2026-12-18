"""Run one process group under a dynamic duty cap. Never signal unrelated jobs."""
import os,sys,signal,time,subprocess as sp,shutil,psutil,json
from pathlib import Path
root=Path(__file__).resolve().parents[1]
out=root/'renders/theatrical-edition'
sys.path.insert(0,str(root/'cinematic'))
from render_power import Supply
sys.path.pop(0)
def save(p,d):
    t=p.with_suffix(p.suffix+'.tmp');t.write_text(json.dumps(d,indent=2));t.replace(p)
def engine(pid):
    total=0
    try:
        for proc in [psutil.Process(pid),*psutil.Process(pid).children(recursive=True)]:
            for f in Path(f'/proc/{proc.pid}/fdinfo').glob('*'):
                try: lines=f.read_text().splitlines()
                except OSError:continue
                val=next((int(s.split()[1]) for s in lines if s.startswith('drm-engine-render:')),None)
                if val is not None:
                    total+=val
                    break
    except (psutil.Error,ValueError):pass
    return total/1e9

def main():
    supply=Supply()
    zone=next(x for x in Path('/sys/class/thermal').glob('thermal_zone*') if (x/'type').read_text().strip()=='x86_pkg_temp')
    def th(): return int(Path('/sys/devices/system/cpu/cpu0/thermal_throttle/package_throttle_count').read_text())
    old=th(); duty=.48; cooldown=0; start=time.monotonic(); child=None; last=0; peak=0; eng=0; period=.33
    def stop(*a): raise SystemExit(1)
    signal.signal(signal.SIGTERM,stop)
    try:
        while True:
            if child and child.poll()!=None: return child.returncode
            now=time.monotonic(); ram=psutil.virtual_memory().available//1048576; free=shutil.disk_usage(out).free/2**30
            power=supply.read()
            try: temp=int((zone/'temp').read_text())/1000; count=th()
            except (OSError,ValueError): temp=0;count=old
            peak=max(peak,temp)
            if temp>=79 or count>old: cooldown=now+10;duty=.18
            old=count
            if temp>74: duty=max(.10,duty-(.095 if temp>=77 else .028))
            elif 0<temp<=72 and now>=cooldown: duty=min(1,duty+(.009 if temp<=70 else .003))
            if ram<1900:duty=min(duty,.35)
            reason=('sensor' if not 0<temp<110 else 'cooling' if now<cooldown or (cooldown and temp>71)
                    else power.reason or ('RAM' if ram<1300 else 'disk' if free<10 else 'paused' if (out/'pause').exists() else ''))
            if not reason: cooldown=0
            if now-last>3 or not last:
                info=dict(temp=temp,duty=round(duty,2) if not reason else 0,throttles=count,free_GiB=round(free,2),ram_MiB=ram,cpu=psutil.cpu_percent(),state=reason or 'running',elapsed=round(now-start),time=time.strftime('%F %T'))
                current=engine(child.pid) if child else 0
                info.update(peak_C=peak,render_engine_pct=round(max(0,current-eng)*100/(now-last),1))
                peak=0;eng=current
                save(out/'guard.json',info)
                with (out/'logs/thermal.jsonl').open('a') as f:print(json.dumps(info),file=f)
                last=now
            if not reason:
                if not child: child=sp.Popen(sys.argv[1:],start_new_session=True)
                os.killpg(child.pid,signal.SIGCONT)
                try: return child.wait(timeout=duty*period)
                except sp.TimeoutExpired: pass
            if reason or duty<1:
                if child and child.poll() is None: os.killpg(child.pid,signal.SIGSTOP)
                time.sleep(1 if reason else period*(1-duty))
    finally:
        if child and child.poll() is None:
            os.killpg(child.pid,signal.SIGTERM);os.killpg(child.pid,signal.SIGCONT)
if __name__=='__main__':sys.exit(main())
