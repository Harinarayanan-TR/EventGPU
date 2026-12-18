"""Read aggregate system counters and only the requested EventRay process."""
import csv,sys,os,time
from pathlib import Path
pid=int(sys.argv[1])
p=Path('/proc')/str(pid)
assert b'singularity/produce.py' in (p/'cmdline').read_bytes()
sensor=next(f.with_name('temp') for f in Path('/sys/class/thermal').glob('thermal_zone*/type')if f.read_text().strip()=='x86_pkg_temp')
power=next(Path('/sys/class/power_supply').glob('BAT*'))
th=Path('/sys/devices/system/cpu/cpu0/thermal_throttle/package_throttle_count')
proof=None
if len(sys.argv)>2:
    from proof import Proof
    proof=Proof(sys.argv[2])
    ac=next(Path('/sys/class/power_supply').glob('ADP*/online'))
    os.nice(8)
def read():
    gpu=None
    for f in (p/'fdinfo').glob('*'):
        try:data=f.read_text()
        except FileNotFoundError:continue
        if 'drm-engine-render:' in data:
            gpu={line.split(':')[0]:line.split(':')[1].strip().split()[0] for line in data.splitlines() if line.startswith('drm-')}
            break
    if gpu is None:return
    return (time.monotonic(),sum(map(int,(p/'stat').read_text().split()[13:15]))/os.sysconf('SC_CLK_TCK'),int(gpu['drm-engine-render'])*1.e-9,int(gpu['drm-resident-system0'])/1024,int((p/'statm').read_text().split()[1])/256)
w=csv.writer(sys.stdout,lineterminator='\n')
w.writerow('elapsed_s package_C throttle_counter available_MiB cpu_cores render_engine_fraction drm_resident_MiB RSS_MiB battery_pct watts'.split())
start=time.monotonic()
a=None
while p.exists():
    try:b=read()
    except FileNotFoundError:break
    if b and a:
        dt=b[0]-a[0]
        temp=int(sensor.read_text())/1000
        available=int(Path('/proc/meminfo').read_text().split('MemAvailable:')[1].split()[0])//1024
        engine=(b[2]-a[2])/dt
        w.writerow([round(b[0]-start,2),temp,int(th.read_text()),available,round((b[1]-a[1])/dt,4),round(engine,4),round(b[3],2),round(b[4],2),int((power/'capacity').read_text()),int((power/'power_now').read_text())/1.e6])
        if proof and engine>0:
            try:
                proof.poll(temp,available,ac.read_text().strip()=='1')
            except OSError as e:
                print('Proof unavailable:',e,file=sys.stderr)
    a=b
    time.sleep(4)
