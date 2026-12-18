"""Device discovery and process-private, demand-paged shared-RAM heap."""
import mmap
import os
import platform
from pathlib import Path

MiB = 1 << 20
PAGE = mmap.PAGESIZE


def memory():
    values = {line.split(':')[0]: int(line.split()[1]) * 1024
              for line in Path('/proc/meminfo').read_text().splitlines()
              if line.startswith(('MemTotal:', 'MemAvailable:'))}
    total, free = values['MemTotal'], values['MemAvailable']
    try:
        cg = Path('/sys/fs/cgroup') / Path('/proc/self/cgroup').read_text().split('0::')[1].strip().lstrip('/')
        limit = int((cg / 'memory.max').read_text())
        free = min(free, limit - int((cg / 'memory.current').read_text()))
        total = min(limit, total)
    except (OSError, ValueError, IndexError):
        pass
    return total, max(0, free)


def hardware():
    cpu = Path('/proc/cpuinfo').read_text().split('\n\n')[0]
    data = dict(line.split(':', 1) for line in cpu.splitlines() if ':' in line)
    cpu = {k.strip(): v.strip() for k, v in data.items()}
    flags = cpu.get('flags', cpu.get('Features', '')).split()
    pci = []
    for card in sorted(Path('/sys/class/drm').glob('card[0-9]*')):
        if not card.name[4:].isdigit():
            continue
        try:
            pci.append(':'.join((card/'device'/k).read_text().strip() for k in ('vendor','device')))
        except OSError:
            continue
    total, free = memory()
    return dict(total_bytes=total, available_bytes=free, cpu=cpu.get('model name', platform.machine()), arch=platform.machine(),
                threads=len(os.sched_getaffinity(0)), drm_pci=pci,
                features=[x for x in ('sse2','sse4_1','avx','avx2','avx512f','fma','asimd') if x in flags])


class CapacityError(MemoryError):
    pass


class Buffer:
    """Opaque identity token. Only the issuing Heap can resolve it."""
    __slots__ = ()


class Heap:
    def __init__(self, budget=None, *, cap=32*MiB, reserve=2048*MiB, probe=memory):
        total, _ = probe()
        if budget is None:
            budget = total // 2
        if any(type(n) is not int or n <= 0 for n in (budget, cap, reserve)):
            raise ValueError('positive byte limits required')
        self.maximum = min(total//2, budget)
        self.cap = min(cap, self.maximum, 32*MiB)
        self.reserve, self.probe = reserve, probe
        self.pid = os.getpid()
        self._entries = {}
        self.used = self.peak = self.failures = 0

    def _owner(self):
        if self.pid != os.getpid():
            raise PermissionError('inherited heap')

    def available(self):
        self._owner()
        _, free = self.probe()
        # Reserve space even for pages that have not faulted in yet.
        return max(0, min(self.cap, free - self.reserve) - self.used) // PAGE * PAGE

    def stats(self):
        return dict(max_virtual_bytes=self.maximum, session_cap_bytes=self.cap,
                    available_bytes=self.available(), charged_bytes=self.used,
                    requested_bytes=sum(e[0] for e in self._entries.values()),
                    written_page_bytes=sum(len(e[2])*PAGE for e in self._entries.values()),
                    peak_charged_bytes=self.peak, allocations=len(self._entries), failures=self.failures)

    def allocate(self, size):
        if type(size) is not int or size <= 0:
            raise ValueError('invalid byte count')
        charge = (size + PAGE-1)//PAGE * PAGE
        if len(self._entries) >= 256 or charge > self.available():
            self.failures += 1
            raise CapacityError('allocation exceeds memory or handle budget')
        try:
            mapping = mmap.mmap(-1, charge, flags=mmap.MAP_PRIVATE | mmap.MAP_ANONYMOUS)
        except (OSError, OverflowError, MemoryError) as exc:
            self.failures += 1
            raise CapacityError('OS allocation refused') from exc
        token = Buffer()
        self._entries[token] = (size, mapping, set())
        self.used += charge
        self.peak = max(self.peak, self.used)
        return token

    def _entry(self, token, offset, length):
        self._owner()
        if type(token) is not Buffer or token not in self._entries:
            raise ValueError('stale or foreign handle')
        entry = self._entries[token]
        if any(type(i) is not int or i < 0 for i in (offset,length)) or offset+length > entry[0]:
            raise ValueError('range outside requested bytes')
        return entry

    def write(self, token, offset, data):
        if type(data) is not bytes:
            raise TypeError('write requires bytes')
        _, buf, pages = self._entry(token, offset, len(data))
        if data:
            end = offset + len(data)
            buf[offset:end] = data
            pages.update(range(offset//PAGE, (end-1)//PAGE+1))

    def read(self, token, offset, length):
        _, buf, _ = self._entry(token, offset, length)
        return buf[offset:offset+length]

    def free(self, token):
        _, buf, _ = self._entry(token, 0, 0)
        size = len(buf)
        buf.close()
        self.used -= size
        del self._entries[token]

    def close(self):
        for token in list(self._entries):
            self.free(token)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
