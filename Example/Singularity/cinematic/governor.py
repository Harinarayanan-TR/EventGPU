"""Feedback pacing for a single EventRay master queue on Linux."""
import os
import signal
import time
from pathlib import Path
from render_power import MIN_CHARGE, Supply


class Policy:
    def __init__(self):
        self.level = 34
        self.clear = 0
        self.cooling = False
        self.until = 0
        self.encoding = False
        self.ceiling = 100
        self.stable = 0
        self.last_hot = None

    def phase(self, encoding):
        # CPU encoding and verification can heat this package much faster than
        # the GPU. Don't pass a high GPU duty straight through to ffmpeg.
        if encoding != self.encoding:
            self.clear = 0
            self.encoding = encoding
            if encoding:
                self.level = min(34, self.level)

    def guard(self, now, temp, powered, throttled):
        """Check fast inputs before each dispatch window, independently of load."""
        if throttled or (temp >= 82 and not self.cooling):
            # Don't rush back into the load that caused a recent thermal stop.
            repeated = self.last_hot is not None and now - self.last_hot < 45
            self.last_hot = now
            self.stable = 0
            if repeated or throttled:
                self.ceiling = min(self.ceiling, max(12, int(self.level * .8)))
        if throttled:
            self.level = min(self.level, 24)
        elif temp >= 82 and not self.cooling:
            # One cut per thermal excursion. Repeated hot readings must not
            # stack cuts or shorten the minimum pause after actual throttling.
            self.level = max(6, int(self.level * (.75 if temp < 85 else .55)))
        if throttled or temp >= 82:
            self.cooling = True
            self.until = max(self.until, now + (4 if throttled else 1))
        if self.cooling and now >= self.until and 0 < temp <= 75:
            self.cooling = False
        if not powered or temp <= 0 or self.cooling:
            self.clear = 0
            if not powered or temp <= 0:
                self.level = min(self.level, 34)
            return 'battery' if not powered else 'sensor' if temp <= 0 else 'cooling'
        return None

    def adjust(self, temp, outside, available, pressure, swap, peak=0):
        """One decision per second. Use separate thresholds to avoid oscillation."""
        if temp <= 74 and peak < 79:
            self.stable += 1
            if self.stable >= 10:
                self.ceiling = min(100, self.ceiling + 8)
                self.stable = 0
        else:
            self.stable = 0
        if available < 2750 or pressure >= 1 or swap >= 256:
            reason = 'memory'
        elif outside >= .70:
            reason = 'busy'
        elif temp >= 77 or peak >= 80 or (outside >= .40 and temp >= 75):
            self.clear = 0
            self.level = max(6, self.level - (9 if temp >= 79 else 3))
            return 'warm'
        else:
            if temp <= 75.5 and peak <= 78 and outside < .53 and available >= 3000 and pressure < .5 and not swap:
                self.clear += 1
                if self.clear >= 3:
                    step = 8 if temp < 74 else 3
                    self.level = min(self.ceiling, self.level + step)
                    self.clear = 0
                return 'ramp' if self.level < self.ceiling else 'steady'
            self.clear = 0
            return 'hold'
        self.clear = 0
        self.level = max(6, self.level - 9)
        return reason


def window(encoding, level):
    # A submitted GPU strip continues executing after SIGSTOP. At low levels
    # space launches farther apart rather than waking for another strip at 10 Hz.
    return .025 if encoding else max(.095, 1.7 / level)


def counters(cpu_file):
    cpu = list(map(int, Path('/proc/stat').read_text().splitlines()[0].split()[1:9]))
    total = sum(cpu)
    busy = total - cpu[3] - cpu[4]
    own = int(cpu_file.read_text().split('usage_usec ')[1].split()[0])
    ticks = own * os.sysconf('SC_CLK_TCK') / 1e6
    swap = sum(int(line.split()[1]) for line in Path('/proc/vmstat').read_text().splitlines()
               if line.startswith(('pswpin ', 'pswpout ')))
    return total, busy - ticks, swap


def headroom(cpu_file, prev):
    current = counters(cpu_file)
    total, busy, swap = (a - b for a, b in zip(current, prev))
    available = int(Path('/proc/meminfo').read_text().split('MemAvailable:')[1].split()[0]) // 1024
    psi = float(Path('/proc/pressure/memory').read_text().split('avg10=')[1].split()[0])
    return current, (max(0, busy / max(1, total)), available, psi, swap)


def number(path):
    try:
        return int(path.read_text())
    except (OSError, ValueError):
        return -1


def run(proc, send, sensor, counter, folder):
    supply = Supply()
    power_at = 0
    cg = Path('/proc/self/cgroup').read_text().split('0::')[1].strip()
    cpu_file = Path('/sys/fs/cgroup') / cg.lstrip('/') / 'cpu.stat'
    children = Path(f'/proc/{proc.pid}/task/{proc.pid}/children')
    previous = counters(cpu_file)
    load = None
    policy = Policy()
    last = number(counter)
    tick = time.monotonic()
    temps = []
    stopped = False
    reason = 'start'
    prior = None
    log_at = 0
    with (folder / 'governor.log').open('a', buffering=1) as log:
        while proc.poll() is None:
            now = time.monotonic()
            temp = number(sensor) / 1000
            count = number(counter)
            if now >= power_at:
                power = supply.read()
                power_at = now + .5
            pause = policy.guard(now, temp if count >= 0 else 0, power.allowed,
                                 count > last >= 0)
            if pause == 'battery' and not (power.online == 0 and 0 <= power.charge < MIN_CHARGE):
                pause = 'sensor'
            last = count
            try:
                policy.phase(bool(children.read_bytes().strip()))
            except FileNotFoundError:
                if proc.poll() is not None:
                    break
                raise
            if pause:
                if not stopped:
                    send(signal.SIGSTOP)
                    stopped = True
                if (folder / 'stop').exists():
                    # Keep the existing checkpoint intact even without AC.
                    send(signal.SIGTERM)
                    send(signal.SIGCONT)
                    return proc.wait()
                reason = pause
                temps.clear()
            else:
                if prior and prior[1]:
                    reason = 'recovery'
                temps.append(temp)
            if now - tick >= 1:
                previous, load = headroom(cpu_file, previous)
                tick = now
                if not pause:
                    reason = policy.adjust(sum(temps) / len(temps), *load, peak=max(temps))
                temps.clear()
            level = 0 if pause else policy.level
            if not pause and temp >= 79:
                level = min(level, 12 if temp >= 80 else 30)
                reason = 'warm'
            if (now >= log_at or prior is None or prior[1:] != (pause, policy.encoding)
                    or (prior[0] != level and now >= log_at - 9)):
                info = '' if load is None else f'  other CPU {load[0]:.0%}  available {load[1]} MiB'
                phase = 'CPU' if policy.encoding else 'GPU'
                print(time.strftime('%F %T'), f'{level}% duty  {reason}  {temp:g} C  thr {count}  {phase}{info}', file=log)
                log_at = now + 10
                prior = (level, pause, policy.encoding)
            if pause:
                time.sleep(.5)
                continue
            if stopped:
                send(signal.SIGCONT)
                stopped = False
            # The GPU finishes submitted strips. Only pace new work in this group.
            period = window(policy.encoding, level)
            time.sleep(period * level / 100)
            if level < 100 and proc.poll() is None:
                send(signal.SIGSTOP)
                stopped = True
                time.sleep(period * (100 - level) / 100)
    return proc.returncode
