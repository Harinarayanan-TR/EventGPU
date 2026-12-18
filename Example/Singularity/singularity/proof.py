"""Lightweight cross-group checks for the 4K queue, run by the telemetry process."""
import hashlib
import json
import time
from pathlib import Path


class Proof:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.index = 0
        self.previous = None
        self.error = None

    def check(self, record):
        frames = record['frames']
        if len(frames) != 30:
            raise ValueError('group length')
        previous = self.previous
        for i, frame in enumerate(frames, self.index):
            if frame['i'] != i or frame['t'] != i / 30 or frame['samples'] != 4:
                raise ValueError(f'frame order, timing or samples at {i}')
            if len(frame['sha']) != 64 or not 0 <= frame['mean'] <= 65535:
                raise ValueError(f'bad source record at {i}')
            # Fade endpoints can be black by design.
            if 180 <= i < 6990 and (not frame['mean'] or frame['sha'] == previous):
                raise ValueError(f'black or repeated source at {i}')
            previous = frame['sha']
        return previous

    def poll(self, temp, available, ac):
        if not (0 < temp <= 73 and available >= 3000 and ac):
            return
        stamp = self.folder / f'{self.index:06}.json'
        if not stamp.exists():
            return
        try:
            record = json.loads(stamp.read_bytes())
            previous = self.check(record)
            path = stamp.with_suffix('.mp4')
            h = hashlib.sha256()
            with path.open('rb') as video:
                while buf := video.read(262144):
                    h.update(buf)
                    time.sleep(.002)
            if path.stat().st_size != record['bytes'] or h.hexdigest() != record['sha256']:
                raise ValueError('encoded file size or checksum')
        except (OSError, ValueError, KeyError, TypeError) as exc:
            if self.error != str(exc):
                self.error = str(exc)
                self.log(f'CHECK group {self.index:06}  {exc}')
            return
        self.error = None
        self.previous = previous
        self.index += 30
        self.log(f'PASS through frame {self.index - 1}  {self.index} frames checked')

    def log(self, line):
        with (self.folder / 'proof.log').open('a') as f:
            print(time.strftime('%F %T'), line, file=f)
