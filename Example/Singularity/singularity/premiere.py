"""A terminal end card for the published four-minute 4K master."""
import json
import math
import random
import re
import textwrap
from functools import lru_cache

TITLE = '''"THE LAST LIGHT: DIRECTOR'S CUT" IS NOW READY'''
DURATION = 14


# The producer atomically installs this receipt AFTER checking the final stream
# and hashing the published MP4. Never scan the multi-GB movie on a UI refresh.
def published(folder):
    if folder.name != 'four':
        return None
    marker = folder / 'completed.json'
    try:
        stamp = marker.stat()
        info = json.loads(marker.read_bytes())
        cfg = json.loads((folder / 'manifest.json').read_bytes())
        film = folder.parent.parent / 'four.mp4'
        media = film.stat()
        if (isinstance(info, dict) and isinstance(cfg, dict)
                and info.get('path') == film.name
                and info.get('frames') == cfg.get('frames') == 7200
                and cfg.get('profile') == 'four' and cfg.get('mode') == 'master'
                and cfg.get('size') == [4096, 2160] and cfg.get('fps') == 30
                and film.is_file() and media.st_size > 0
                and media.st_mtime_ns <= stamp.st_mtime_ns
                and re.fullmatch('[0-9a-f]{64}', info.get('sha256', ''))):
            return info['sha256']
    except (OSError, ValueError, TypeError):
        pass
    return None


# A cell spans two by four subpixels. Dot order is the Unicode Braille layout.
DOTS = ((1, 8), (2, 16), (4, 32), (64, 128))
INK = ('777caa', 'ad96c8', 'd28471', 'f39345', 'ffbd5f', 'ffdc96', 'fff4d2', 'fffef9')
BACKGROUND = '\033[48;2;4;6;16m'
RESET = '\033[0m'


def paint(hex_code):
    r, g, b = bytes.fromhex(hex_code)
    return f'\033[38;2;{r};{g};{b}m'


PALETTE = tuple(map(paint, INK))


@lru_cache(maxsize=2)
def sky(width, height, seed):
    """Build the ring, lensed rear disk and inclined foreground only on resize."""
    rng = random.Random(seed)
    scale = max(1, min(width / 3.85, height * 1.36))
    lines = []
    for row in range(height):
        cells = []
        for col in range(width):
            bits, peak, phase = 0, 0, 0
            for dy, masks in enumerate(DOTS):
                for dx, mask in enumerate(masks):
                    x = (col * 2 + dx + .5 - width) / scale
                    y = (row * 4 + dy + .5 - height * 2) / scale + .105 * x - .08
                    r = math.hypot(x, y)
                    # Bright thin photon ring around an empty central shadow.
                    glow = max(0, 1.35 - abs(r - .875) * scale / 1.65)
                    if r >= .9:
                        # Two images of the back edge curve around the shadow.
                        radius = math.hypot(x * .88, y * (1 if y < 0 else 1.13))
                        ridge = radius - 1.07
                        band = max(0, 1 - abs(ridge) * 3.6)
                        angle = math.atan2(y, x)
                        arc = band * (.79 + .36 * math.cos(ridge * 57 + 2 * angle))
                        arc *= (.28 + .72 * abs(y) / r) * (1 - .32 * x / r)
                        glow = max(glow, arc, .18 * max(0, 1 - (r - .9) * 2.2))
                    # An edge-on disk crosses in front of the lower shadow.
                    d = y - .28 / (1 + .75 * x * x)
                    extent = max(0, 1 - (abs(x) / 3.68) ** 2)
                    z = abs(d) / (.12 + .05 * abs(x))
                    disk = (1.35 / (1 + 5 * z * z) + .20 / (1 + z * z))
                    disk *= extent * (1.04 - .13 * x) * (.83 + .22 * math.cos(69*d + .7*x*x))
                    glow = max(glow, disk)
                    threshold = (.12, .68, .86, .37)[dx + 2 * (dy % 2)]
                    if glow > threshold + rng.uniform(-.055, .055):
                        bits |= mask
                        peak = max(peak, glow)
                        phase = x * 2 + d * 21 if disk >= glow else math.atan2(y, x) * 3
                    elif r > 1.53 and rng.random() < .003:
                        bits |= mask
            cells.append((bits, peak, phase))
        lines.append(cells)
    return lines


def picture(width, height, seed, elapsed, color, unicode):
    ramp = ' .:o+*#%@'
    moving = elapsed < DURATION
    for cells in sky(width, height, seed):
        line, previous = [], None
        for bits, peak, phase in cells:
            if not bits:
                line.append(' ')
                continue
            value = min(1, peak)
            if moving:
                value *= .94 + .22 * math.sin(phase - elapsed * 1.45)
            level = min(7, 2 + int(value * 5.6)) if peak else 0
            if color and level != previous:
                line.append(PALETTE[level])
                previous = level
            line.append(chr(0x2800 + bits) if unicode else ramp[min(8, bits.bit_count())])
        yield ''.join(line)


def card(width, rows, digest, elapsed, color, unicode):
    width, rows = max(1, width), max(1, rows)
    lines = []
    base = BACKGROUND if color else ''
    end = RESET if color else ''

    def center(text, ink=6, bold=False):
        style = (PALETTE[ink] + ('\033[1m' if bold else '')) if color else ''
        lines.append(base + style + text[:width].center(width) + end)

    title = textwrap.wrap(TITLE, width)
    if rows >= len(title) + 13 and width >= 42:
        center('E V E N T R A Y     /     0 4', 1)
        center('')
    for part in title:
        center(part, 7, True)
    room = rows - len(lines)
    footer = 4 if room >= 12 else 2 if room >= 7 else 0
    height = max(0, min(30, room - footer, max(4, round(width * .29))))
    pad = max(0, (room - footer - height) // 2)
    for _ in range(pad):
        center('')
    for line in picture(width, height, digest, elapsed, color, unicode):
        lines.append(base + line + end)
    if footer:
        if footer == 4:
            center('4K   /   7,200 FRAMES   /   04:00   /   PRINT ' + digest[:8].upper()
                   if width >= 55 else '4K   /   7,200 FRAMES   /   04:00', 5)
            center('')
        message = ('The last photon left the dark.' if elapsed < 4 else
                   'It carried four minutes of light.' if elapsed < 8 else
                   'Hari, you brought it home.')
        center(message if width >= len(message) else 'For Hari.', 6)
        center('SPACE  Replay    L  Logs    Q  Close' if width >= 36 else 'L  Logs   Q  Close', 1)
    return lines[:rows]
