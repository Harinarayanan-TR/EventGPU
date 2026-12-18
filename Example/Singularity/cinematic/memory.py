"""Sample whole-host memory headroom during a run. Reads kernel counters only."""
import time
from pathlib import Path
import sys
root=Path(__file__).resolve().parents[1]
folder=root/'renders/descent'/sys.argv[1]
log=root/'evidence/descent'/(sys.argv[1]+'-pressure.csv')
if not log.exists():log.write_text('time_unix,frame,available_MiB,swap_free_MiB,swap_in_pages,swap_out_pages,mem_some_avg10,package_C\n')
sensor=next((f.with_name('temp') for f in Path('/sys/class/thermal').glob('thermal_zone*/type') if f.read_text().strip()=='x86_pkg_temp'),None)
begin=time.monotonic()
while time.monotonic()-begin<3*3600:
    if (folder/'timing.csv').exists():
        frame=int((folder/'timing.csv').read_text().splitlines()[-1].split(',')[0])
        mem={k:int(v.split()[0]) for k,v in (x.split(':') for x in Path('/proc/meminfo').read_text().splitlines())}
        counters=dict(x.split() for x in Path('/proc/vmstat').read_text().splitlines())
        pressure=Path('/proc/pressure/memory').read_text().split()[1].split('=')[1]
        temp=float(sensor.read_text())/1000 if sensor else 0
        with log.open('a') as out:
            print(round(time.time()),frame,mem['MemAvailable']//1024,mem['SwapFree']//1024,counters['pswpin'],counters['pswpout'],pressure,temp,file=out,sep=',')
        if frame==3599:break
    time.sleep(10)
