"""Read-only terminal monitor for the EventRay film queue."""
import json
import select
import termios
import tty
from contextlib import contextmanager
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path
from statistics import mean

import premiere

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'cinematic'))
from render_power import MIN_CHARGE, Supply

REFRESH = 4
CHAPTERS = json.loads(Path(__file__).with_name("edition.json").read_bytes())["chapters"]


def tail(path, size=8192):
    try:
        with path.open('rb') as stream:
            stream.seek(max(0, os.fstat(stream.fileno()).st_size - size))
            return stream.read().decode(errors='replace').splitlines()
    except OSError:
        return []


@lru_cache(maxsize=512)
def record(path, modified):
    # The producer publishes stamps by atomic rename. Cache unchanged groups.
    return json.loads(path.read_bytes())


def stamps(folder, extension):
    for path in sorted(folder.glob('[0-9]*.json')):
        try:
            data = record(path, path.stat().st_mtime_ns)
            if path.with_suffix(extension).stat().st_size > 0:
                yield data
        except (OSError, ValueError):
            continue


def progress(folder, cfg):
    frames = {}
    costs = []
    # Read raw stamps first so a simultaneous group publication cannot lose
    # frames. Frame IDs deduplicate the brief overlap before spool cleanup.
    for frame in stamps(folder / 'work', '.raw'):
        frames[frame['i']] = frame['seconds']
    for group in stamps(folder, '.mp4'):
        costs.append(group['encode_s'])
        for frame in group['frames']:
            frames[frame['i']] = frame['seconds']
    ids = sorted(i for i in frames if 0 <= i < cfg['frames'])
    # Use the most recent frame times since launch when the log has enough
    # observations. The other profiles may log only one frame per second.
    log = tail(folder / 'run.log', 16384)
    start = max((n for n, line in enumerate(log) if 'EventRay GL:' in line), default=-1)
    pattern = re.compile(re.escape(folder.name) + r' (\d+)/\d+ ')
    recent = [int(m[1]) for line in log[start + 1:] if (m := pattern.match(line))]
    recent = [i for i in recent if i in frames][-30:]
    sample = recent if len(recent) >= 5 and cfg['bits'] == 16 else ids[-30:]
    pace = mean(frames[i] for i in sample) if sample else 0
    groups_left = (cfg['frames'] + cfg['group'] - 1) // cfg['group'] - len(costs)
    eta = pace * (cfg['frames'] - len(ids)) + max(0, groups_left) * (mean(costs[-6:]) if costs else 0)
    return len(ids), len(costs), pace, len(sample), eta, log, [frames[i] for i in sample]


def duration(seconds):
    hours, minutes = divmod(round(seconds / 60), 60)
    return f'{hours}h {minutes:02}m' if hours else f'{minutes}m' if minutes else '<1m'


def service(job):
    try:
        result = subprocess.run(['systemctl', '--user', 'is-active', 'eventray-' + job],
                                capture_output=True, text=True, timeout=2)
        return result.stdout.strip() or 'unknown'
    except (OSError, subprocess.TimeoutExpired):
        return 'unknown'


def telemetry(folder):
    """The monitor records GPU time for the producer, not the whole desktop."""
    path = max(folder.glob('telemetry-*.csv'), default=None)
    if path is None:
        return {}
    try:
        if time.time() - path.stat().st_mtime > 20:
            return {}
        for row in reversed(tail(path, 512)):
            fields = row.split(',')
            if len(fields) == 10 and fields[0] != 'elapsed_s':
                elapsed, _, _, _, _, engine, _, rss, battery, _ = map(float, fields)
                return dict(gpu=f'{engine:.0%}', rss=f'{rss:.0f} MiB',
                            battery=f'{battery:.0f}%', elapsed=duration(elapsed))
    except (OSError, ValueError):
        pass
    return {}


def job_state(folder, state, note, control, remaining, pending, group):
    if (not remaining and (folder / 'completed.json').exists()
            and (folder.parent.parent / (folder.name + '.mp4')).is_file()
            and (folder.name != 'four' or premiere.published(folder))):
        return 'complete'
    if state != 'active':
        return state
    if (folder / 'stop').exists():
        return 'stopping'
    if (folder / 'pause').exists():
        return 'paused' if note == 'paused' else 'pause requested'
    if control.startswith('0% duty '):
        return {'battery': 'waiting for AC', 'sensor': 'sensor offline'}.get(
            control.split()[2], 'cooling')
    if note and not note.startswith(folder.name + ' ') and note != 'paused':
        return 'waiting'
    if pending >= group:
        return 'encoding'
    return 'rendering' if remaining else 'finishing'


def clean(s):
    # Avoid escape sequences and wide characters in untrusted log text.
    return ''.join(c if ' ' <= c <= '~' else ' ' for c in s)


def power_label(folder, power):
    source = {1: 'AC', 0: 'Battery'}.get(power.online, 'Power unknown')
    if 0 <= power.charge <= 100:
        source += f' {power.charge}%'
    status = tail(folder / 'relief.log', 320)
    if status and status[-1][20:23] == 'ON ':
        try:
            since = datetime.strptime(status[-1][:19], '%Y-%m-%d %H:%M:%S')
            if 0 <= (datetime.now() - since).total_seconds() < 120:
                source += '  /  POWER SAVER'
        except ValueError:
            pass
    return source


def columns(cells, width):
    """Keep a gutter even at the minimum width for the overview."""
    return ''.join(cell.ljust(width // len(cells) + (i < width % len(cells)))
                   for i, cell in enumerate(cells))


def frame_row(line, width):
    match = re.fullmatch(
        r"\w+ (\d+/\d+) ([\d.]+s)\s+([\d.]+s)\s+(\d+ C)\s+\('([^']+)', (\d+)\)", line)
    if not match:
        return line
    frame, film, elapsed, temp, power, charge = match.groups()
    return columns([frame, film, elapsed, temp], width - 20) + f'{power} {charge}%'


def bar(value, total, size, unicode):
    size = max(1, size)
    count = int(size * max(0, min(value, total)) / total)
    solid, empty = ('█', '░') if unicode else ('=', '-')
    return solid * count + empty * (size - count)


def trend(values, unicode):
    levels = '▁▂▃▄▅▆▇█' if unicode else '.:~-=+#@'
    peak = max(values, default=0) or 1
    return ''.join(levels[round((len(levels) - 1) * x / peak)] for x in values)


def clock(frames, fps):
    secs, sub = divmod(frames, fps)
    return f'{secs // 60:02}:{secs % 60:02}:{sub:02}'


COLOR = {'title': '1;96', 'rule': '36', 'bar': '1;92', 'main': '1',
         'eta': '1;93', 'note': '90', 'warning': '1;93', 'good': '92'}


def dashboard(folder, width, live, rows=24, logs=False, color=False, unicode=False):
    job = folder.name
    now = datetime.now().astimezone()
    state = service(job)
    gov = tail(folder / 'governor.log', 512)
    control = clean(gov[-1][20:]) if gov else ''
    note = clean((tail(folder / 'progress') or [''])[-1])
    try:
        cfg = json.loads((folder / 'manifest.json').read_bytes())
    except (OSError, ValueError):
        return [f'EventRay  /  {job}  /  {state}', note or 'Waiting for a render manifest']
    done, groups, pace, n, eta, log, times = progress(folder, cfg)
    total, group, fps = cfg['frames'], cfg['group'], cfg['fps']
    remaining = total - done
    pending = max(0, done - groups * group)
    state = job_state(folder, state, note, control, remaining, pending, group)
    count = (total + group - 1) // group
    wide = width >= 68
    pad = ' ' if wide else ''
    span = width - len(pad) * 2
    dash = '─' if unicode else '-'
    sep = '  ·  ' if unicode else '  |  '
    lines = []

    def add(left='', right='', style='', rule=False):
        if rule:
            left = dash * 2 + ' ' + left + ' '
            right = ' ' + right if right else ''
        if right and len(left) + len(right) + 1 > span:
            right = ''
        line = left.ljust(max(0, span - len(right)), dash if rule else ' ') + right
        line = (pad + line[:span]).rstrip()
        if color and style == 'bar':
            line = re.sub(r'[░-]+', lambda m: '\033[90m' + m[0] + '\033[1;92m', line)
        if color and style:
            line = f'\033[{COLOR[style]}m{line}\033[0m'
        lines.append(line)

    w, h = cfg['size']
    title = 'EVENTRAY 4.0  /  THE LAST LIGHT' if wide else 'EVENTRAY'
    badge = state.upper()
    if unicode:
        badge = '● ' + badge
    add(f'{title}   {badge}', f'{now:%H:%M:%S %Z}',
        'warning' if state in ('cooling', 'failed', 'waiting for AC', 'sensor offline') else 'title')
    task = {'rendering': f'Frame {done+1:,}', 'encoding': f'Group {groups+1}',
            'finishing': 'Final assembly', 'complete': f'{job}.mp4'}.get(state, '')
    settings = [job.upper(), f'{w}x{h}', f'{fps} fps', f'{cfg["bits"]}-bit']
    if cfg.get('samples') and job != 'screen':
        settings.append(f'{cfg["samples"]} spp')
    if state == 'cooling':
        task = 'Cool to 75 C'
    if state == 'waiting for AC':
        task = f'Below {MIN_CHARGE}%'
    add(sep.join(settings) if wide else '  '.join(settings[:3]), task, 'main')
    at = min(done, total - 1) / fps
    number, chapter = max((i, name) for i, (start, name) in enumerate(CHAPTERS, 1)
                          if start <= at)
    add(f'{number:02}  {chapter}', f'{clock(done, fps)} / {clock(total, fps)}', 'rule', True)
    pct = f'{done / total:7.2%}'
    add(bar(done, total, span - 9, unicode), pct, 'bar')
    saved = f'{done:,} / {total:,} frames saved   |   {remaining:,} left'
    if not wide:
        saved = f'{done:,}/{total:,} saved  {remaining:,} left'
    add(saved, f'{groups}/{count} groups encoded', 'main')
    if state == 'complete':
        add(f'Finished  {job}.mp4', style='good')
    elif remaining and pace:
        eta_label = f'ETA  ~{duration(eta)}'
        if wide:
            eta_label += '  incl. encoding' if groups else '  + encoding'
        finish = ''
        if state in ('rendering', 'encoding'):
            finish = f'Finish ~{now + timedelta(seconds=eta):%d %b %H:%M %Z}'
        elif state == 'cooling':
            finish = f'If resumed now ~{now + timedelta(seconds=eta):%d %b %H:%M %Z}'
        else:
            eta_label = eta_label.replace('ETA', 'Work left')
        add(eta_label, finish, 'eta')
        pace_label = f'{pace:.1f} s/frame  (last {n})'
        tail_times = times[-min(24, max(4, span - 49)):]
        add(pace_label, f'{trend(tail_times, unicode)}   Last {times[-1]:.1f}s')
    elif not remaining:
        add('All frames saved. Final video pending.', style='eta')
    else:
        add('Collecting frame timings...', style='eta')
    if state == 'waiting':
        add(note, style='warning')

    if not logs:
        sample = telemetry(folder) if state not in ('inactive', 'complete', 'failed') else {}
        proof = tail(folder / 'proof.log', 512)
        check = clean(proof[-1][20:]) if proof else ''
        space = f'{shutil.disk_usage(folder).free / 2**30:.0f} GiB'
        if not live or rows >= 22:
            add()
        if control:
            stamp = clean(gov[-1][11:19])
            match = re.fullmatch(
                r'(\d+%) duty\s+(\w+)\s+([\d.-]+) C\s+(?:thr|throttle counter) (\d+)'
                r'(?:\s+(GPU|CPU))?(?:\s+other CPU (\d+%)\s+available (\d+) MiB)?', control)
            if match:
                duty, mode, temp, thr, device, other, ram = match.groups()
                heading = 'SYSTEM'
                if state not in ('inactive', 'complete', 'failed'):
                    heading += '  /  ' + power_label(folder, Supply().read())
                add(heading, f'{device or ""}  {mode.upper()}  /  {stamp}', 'rule', True)
                stats = [
                    ('Duty', duty, 'Other CPU', other or '--'),
                    ('GPU busy', sample.get('gpu', '--'), 'RAM avail', f'{ram}M' if ram else '--'),
                    ('Temp', f'{temp} C', 'RSS', sample.get('rss', '--')),
                    ('Throttles', thr, 'Disk free', space.replace(' ', ''))]
                for index in (0, 2):
                    if wide:
                        cells = [pair[index] + ' ' + pair[index+1] for pair in stats]
                        add(columns(cells, span))
                    else:
                        add('  '.join(pair[index] + ' ' + pair[index+1] for pair in stats[:2]))
                        add('  '.join(pair[index] + ' ' + pair[index+1] for pair in stats[2:]))
            else:
                add('SYSTEM', stamp, 'rule', True)
                add(control)
        if sample and (not live or rows >= 21):
            add(f'Monitor uptime  {sample["elapsed"]}', f'Battery  {sample["battery"]}')
        if check.startswith('CHECK'):
            add(check, style='warning')
        else:
            checked = re.search(r'(\d+) frames checked', check)
            quality = f'QC  {int(checked[1]):,} frames checked' if checked else 'QC  awaiting checks'
            if job != 'four':
                quality = f'Disk free  {space}'
            batch = f'Group {groups+1}  {bar(pending, group, 12, unicode)}  {pending}/{group}' if groups < count else ''
            add(quality, batch, 'good' if checked else '')
        if not live or rows >= 23:
            add()

    footer = 'L  Overview' if logs else 'L  Raw logs'
    if wide:
        footer += f'    Q / Ctrl+C  Close view only'
    else:
        footer += '   Q  Quit view'
    log_rows = (rows - len(lines) - 2) if live else 5
    if logs or log_rows >= 2:
        detail = not logs and wide and log_rows >= 4
        try:
            age = max(0, int(time.time() - (folder / 'progress').stat().st_mtime))
            updated = f'Last update {age}s ago' if age < 60 else f'Last update {duration(age)} ago'
        except OSError:
            updated = ''
        add('RENDER LOG   /   Zero-based IDs', updated, 'rule', True)
        if detail:
            add(columns(['ID/Total', 'Film time', 'Render', 'Temp'], span - 20) + 'Battery', style='main')
            log_rows -= 1
        for line in log[-max(1, log_rows):]:
            text = clean(line)
            add(frame_row(text, span) if detail else text)
    if live:
        lines = lines[:max(0, rows - 1)]
        add(footer, f'Auto refresh  {REFRESH}s', 'note')
    return lines


@contextmanager
def terminal():
    keys = sys.stdin.isatty()
    saved = termios.tcgetattr(sys.stdin) if keys else None
    try:
        if keys:
            tty.setcbreak(sys.stdin)
        print('\033[?1049h\033[?25l', end='', flush=True)
        yield keys
    finally:
        if saved:
            termios.tcsetattr(sys.stdin, termios.TCSADRAIN, saved)
        print('\033[?25h\033[?1049l', end='', flush=True)


def main():
    folder = Path(sys.argv[1])
    live = '--watch' in sys.argv and sys.stdout.isatty()
    if not live:
        print(*dashboard(folder, 94, False), sep='\n')
        return
    color = 'NO_COLOR' not in os.environ and os.getenv('TERM') != 'dumb'
    unicode = sys.stdout.encoding.lower().replace('-', '') == 'utf8'
    logs = False
    opened = None
    try:
        with terminal() as keys:
            while True:
                cols, rows = shutil.get_terminal_size()
                width = max(1, min((cols or 80) - 1, 112))
                delay = REFRESH
                digest = premiere.published(folder)
                if digest and (not logs or opened is None):
                    if opened is None:
                        logs = False
                        opened = time.monotonic()
                    elapsed = time.monotonic() - opened
                    lines = premiere.card(width, rows, digest, elapsed, color, unicode)
                    margin = ' ' * max(0, (cols - width) // 2)
                    lines = [margin + line for line in lines]
                    if elapsed < premiere.DURATION and color:
                        delay = .125
                else:
                    if not digest:
                        opened = None
                    lines = dashboard(folder, width, True, rows or 24, logs, color, unicode)
                print('\033[H' + '\033[K\r\n'.join(lines) + '\033[K\033[J', end='', flush=True)
                if not keys:
                    time.sleep(delay)
                elif select.select([sys.stdin], [], [], delay)[0]:
                    key = os.read(sys.stdin.fileno(), 64).lower()
                    if key in (b'q', b'', b'\x04'):
                        break
                    if key == b'l':
                        logs = not logs
                    if key == b' ' and digest and not logs:
                        opened = None
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
