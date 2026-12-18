## EventRay 4.0 · Singularity

[Updated machine, memory, thermal and scheduling evidence](EVENTRAY_4.md)

---

# Hardware profile

## EventRay 3.0 • 16 December 2026

[Local probe](evidence/v3/hardware.log) and [baseline](evidence/v3/baseline.log) reconfirm the four-core, four-thread Intel Pentium Silver N6000, 0.8–3.3 GHz reported range, 1.5 MiB L2, 4 MiB L3, SSSE3 and SSE4.2 without AVX2. The laptop has Mesa 23.2.1 Intel UHD JSL with GL 4.6, i915 and a Vulkan device. No usable OpenCL platform was identified. Physical memory reported 7,830,496 KiB. Memory channels and peak hardware bandwidth were not established. The 32 MiB single-thread memcpy sample reached 5.808 GB/s median payload. It measures copying under the current workload.

The package temperature sensor, package throttle counter, CPU frequency, Linux memory availability, pressure and DRM process counters provide feedback. A later check found AC connected and the battery full. Clock speeds vary widely during combined rendering. No privileged counter access or power adjustments were used. A zero throttle delta does not imply a fixed clock.

---

## Archived version 2 notes

The following section records the earlier implementation. Current behavior and measurements appear above or in [the release report](FINAL_REPORT.md). Media paths in this archive refer to the original v2 workspace.


The launch system is a local HP laptop running Ubuntu 22.04.5 LTS, Linux 6.8.0-149-generic, x86-64. Its X11 desktop is 1366 × 768. All higher resolutions in this report refer to computed images or video files. No 1080p or 4K physical monitor was measured.

| Component | Observation | Engineering choice |
|---|---|---|
| Intel Pentium Silver N6000 | 4 cores, 4 threads, one NUMA node. 128 KiB total L1D, 256 KiB L1I, 1.5 MiB L2 and 4 MiB L3. | Dynamic 32 × 8 CPU tiles and four tuned workers under Overdrive. |
| CPU instructions | SSE to SSE4.2, SSSE3, AES, SHA, GFNI, PCLMULQDQ, RDRAND and RDSEED. No AVX or AVX2 reported. | Rust SSSE3 display conversion with a scalar fallback. Double C++ integrator. |
| Intel UHD Jasper Lake 8086:4e71 | i915 with Mesa 23.2.1. GL 4.6, GLSL 4.60. Compute, GL SPIR-V, storage, FP64 and timer query extensions advertised. | Surfaceless EGL, GLSL 4.30 compute tested on the Intel device. Float GPU arithmetic. |
| Alternative compute | Vulkan loader 1.3.204 and Intel device 1.3.255. Also llvmpipe using LLVM 15.0.7. OpenCL platform query −1001, zero platforms. | No Vulkan kernel timing, OpenCL backend or custom LLVM JIT. The driver compiled GLSL directly. |
| Memory | 7,830,496 KiB physical, 2 GiB swap, about 5.1 GiB available on entry. Intel Vulkan reports one 5735 MiB heap including host-visible memory types. | Shared system memory. The heap cannot be added to physical RAM. Limit table storage to 100 MiB, batch image area to 16,777,216 pixels. |
| Storage | 234 GiB NVMe filesystem, 45 GiB initially free, 44 GiB free during second phase. | Retain numbered PNGs locally to restart encoding. Check available space before longer films. |

See [initial API probe](evidence/hardware.log) and [second probe and memory experiment](evidence/research/hardware.log). Run `python3 scripts/probe.py` and `python3 scripts/memory.py`. The eight 32 MiB copies had a median 2.506 GB/s payload at a sampled 610 MHz under load. This is a host copy measurement. No peak bandwidth, DIMM speed, memory channel count or separate GPU temperature was established.

## Interpreting low utilization

The CPU readout uses deltas across all cores in /proc/stat. One occupied core can therefore account for only about 25%. GPU uses the change in the process's i915 render-engine time divided by elapsed time, deduplicating DRM clients in fdinfo. This metric excludes other clients and cannot report SIMD occupancy. Host RSS omits some driver storage and is sampled at boundaries. Intervals can include idle time, I/O and unrelated CPU work. A completed still stops requesting frames.

The [stage measurements](evidence/research/scale2.log) show that a 13.46 ms low-resolution trace can be followed by a 12.27 ms reconstruction stage. The GPU synchronizes with the host for band readback. CPU display conversion, buffer copies, UI drawing and presentation add serial work. The [playback experiment](evidence/research/playback.log) changes throughput considerably by reducing repeated work. These results identify costs outside integration. They do not isolate driver wait time, divergent lanes, DRAM saturation or a particular power limit.

## Thermal policy

The machine uses intel_pstate with the powersave governor. Nominal range was 800–3300 MHz. Sustained readings varied down to about 400 MHz. The [calibration](evidence/research/tune.log) sampled a 97°C package peak and throttle events even with cooldowns. Thermal readings can change faster than a pass. Batch admission pauses at 89°C until at most 82°C. The UI worker checks for package throttle increments or 86°C and limits CPU work to two threads while hot. Batch preflight reserves 768 MiB beyond its estimate. The logind inhibitor is best effort. No fan, firmware, clock, voltage, security or OS service changes were made. The installed toolchain sufficed without elevation.
