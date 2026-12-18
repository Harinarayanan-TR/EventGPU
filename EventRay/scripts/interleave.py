"""Rotate the execution order of the three scripts/aot.sh programs."""
from pathlib import Path
from statistics import median
import subprocess
import time

root = Path("target/research")
temperature = next((p.parent / 'temp' for p in Path('/sys/class/thermal').glob('thermal_zone*/type')
                    if p.read_text().strip() == 'x86_pkg_temp'), None)
def degrees():
    return int(temperature.read_text()) // 1000 if temperature else 0

names = ['baseline', 'tremont', 'analytical']
results = {}
for i in range(3):
    for name in names[i:] + names[:i]:
        time.sleep(1)
        if degrees() >= 87:
            while degrees() > 81:
                time.sleep(1)
        print(i, name, degrees(), 'C before', flush=True)
        data = subprocess.check_output([root/name, root/(name + '.rgb')], text=True)
        for line in data.splitlines():
            if line.startswith('a '):
                _, spin, _, ms, _ = line.split()
                results.setdefault((name,spin), []).append(float(ms))
                print(line)
        print(degrees(), 'C after', flush=True)
for key, samples in results.items():
    print(key, len(samples), 'median ms', median(samples))
