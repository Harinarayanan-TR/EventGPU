"""Unprivileged capability and streaming-copy samples on Linux."""
import ctypes as C
import statistics
import time
import os

size=32*1024*1024
a=C.create_string_buffer(size)
b=C.create_string_buffer(size)
C.memset(a,137,size)
samples=[]
for _ in range(8):
    start=time.perf_counter()
    C.memmove(b,a,size)
    samples.append(size/1e9/(time.perf_counter()-start))
    time.sleep(.08)
assert b[0]==b'\x89'
print('32 MiB memcpy payload GB/s', [round(x,3) for x in samples], 'median',round(statistics.median(samples),3))
print('Identifies host copy performance under current load, not peak DRAM bandwidth')
print('CPU clock kHz',open('/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq').read().strip())
