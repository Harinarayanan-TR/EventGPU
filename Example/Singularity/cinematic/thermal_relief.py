"""Temporary, process-owned Power Profiles holds for repeated thermal stops."""
import os
import signal
import sys
import time
from collections import deque
from pathlib import Path
from datetime import datetime

APP = 'eventray-render'
PROFILE = 'net.hadess.PowerProfiles'
LIMIT = 120


def recent(log, now, since):
    """Count transitions, not the governor's periodic idle log messages."""
    with log.open('rb') as f:
        offset = max(0, os.fstat(f.fileno()).st_size - 32768)
        if offset:
            f.seek(offset - 1)
            f.readline()
        lines = f.read().decode(errors='ignore').splitlines()
    cooling = False
    events = 0
    last = 0
    throttle = None
    repeated = False
    phase = ''
    for line in lines:
        parts = line.split()
        if len(parts) < 7 or parts[3] != 'duty':
            continue
        if len(line) < 19 or line[4:5] != '-':
            continue
        try:
            stamp = datetime.fromisoformat(line[:19]).timestamp()
        except ValueError:
            continue
        phase = parts[4]
        if phase == 'start':
            events = 0
            throttle = None
            repeated = False
        if stamp > since and now-60 <= stamp <= now:
            if phase == 'cooling' and not cooling:
                events += 1
            if len(parts) >= 9 and parts[7] == 'thr' and parts[8].isdigit():
                count = int(parts[8])
                if throttle is None:
                    throttle = count
                if count - throttle >= 3:
                    repeated = True
        cooling = phase == 'cooling'
        last = stamp
    return events, 0 <= now - last <= 18 and phase not in ('sensor', 'battery'), repeated


def release_reason(elapsed, stable, running):
    if not running:
        return 'queue inactive'
    if elapsed >= LIMIT:
        return 'time limit'
    if elapsed >= 30 and stable >= 20:
        return 'cooled'
    return ''


def run(folder, parent):
    from gi.repository import Gio, GLib
    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)

    def proxy(interface):
        obj = Gio.DBusProxy.new_sync(bus, Gio.DBusProxyFlags.NONE, None, PROFILE,
                                    '/net/hadess/PowerProfiles', interface, None)
        obj.set_default_timeout(2500)
        return obj

    props = proxy('org.freedesktop.DBus.Properties')
    daemon = proxy(PROFILE)
    sensor = next(p.with_name('temp') for p in Path('/sys/class/thermal').glob('thermal_zone*/type')
                  if p.read_text().strip() == 'x86_pkg_temp')
    cookie = None
    counter = Path('/sys/devices/system/cpu/cpu0/thermal_throttle/package_throttle_count')
    samples = deque()
    history = folder/'relief.log'
    since = time.time()
    next_try = 0
    if history.exists() and history.stat().st_size:
        since = history.stat().st_mtime
        next_try = time.monotonic() + max(0, 30 - (time.time() - since))
    cool_start = None

    def note(text):
        with (folder/'relief.log').open('a') as f:
            print(time.strftime('%F %T'), text, file=f)

    def release(reason):
        nonlocal cookie
        if cookie is not None:
            daemon.ReleaseProfile('(u)', cookie)
            cookie = None
            note('OFF  ' + reason)

    def stop(*_):
        raise SystemExit

    signal.signal(signal.SIGTERM, stop)
    try:
        while Path(f'/proc/{parent}').exists() and not (folder/'stop').exists():
            now = time.monotonic()
            try:
                events, running, repeated = recent(folder/'governor.log', time.time(), since)
                temp = int(sensor.read_text()) / 1000
                samples.append((now, int(counter.read_text())))
                while now - samples[0][0] > 60:
                    samples.popleft()
                repeated = repeated or samples[-1][1] - samples[0][1] >= 3
                running = running and temp > 0 and not (folder/'pause').exists()
            except (OSError, ValueError):
                events, running, temp, repeated = 0, False, 0, False
            if cookie is not None:
                holds = props.Get('(ss)', PROFILE, 'ActiveProfileHolds')
                if not any(h.get('ApplicationId') == APP for h in holds):
                    cookie = None
                    note('OFF  external change, automatic holds disabled for this run')
                    return
                cool_start = (cool_start or now) if temp <= 73 else None
                reason = release_reason(now-start, now-(cool_start or now), running)
                if reason:
                    release(reason)
                    samples.clear()
                    since = time.time()
                    next_try = now + 30
            elif running and (events >= 3 or repeated) and now >= next_try:
                next_try = now + 30
                if (props.Get('(ss)', PROFILE, 'ActiveProfile') == 'balanced'
                        and not props.Get('(ss)', PROFILE, 'ActiveProfileHolds')):
                    cookie = daemon.HoldProfile('(sss)', 'power-saver',
                                                'Repeated 4K render cooling stops', APP)
                    start = now
                    cool_start = None
                    why = 'hardware throttling' if repeated else f'{events} cooling stops in 60s'
                    note(f'ON   {why}, max {LIMIT}s')
            wait = min(3, max(0, start + LIMIT - time.monotonic())) if cookie is not None else 3
            time.sleep(wait)
    except GLib.Error as exc:
        note(f'Power Profiles service unavailable: {exc}')
    finally:
        release('worker exit')


if __name__ == '__main__':
    run(Path(sys.argv[1]), int(sys.argv[2]))
