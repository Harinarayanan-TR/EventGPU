# EventRay 4.0 • Linux workstation

[Start the film](EventExperience.html) · [Scientific model](EVENTPHYSICS.md) · [Instruction set, IR and translation](EVENTISA_SPEC.md) · [Production and recovery](SINGULARITY_EDITION.md) · [Final report](FINAL_REPORT.md)

![The native observer lab](evidence/v4/workbench.png)

## Build and controls

The development machine runs Ubuntu 22.04 x86-64, an Intel Pentium Silver N6000 with four cores, Intel UHD Jasper Lake graphics and Mesa 23.2.1. See the [hardware audit](evidence/v4/system.log). Use Rust and Cargo 1.75, g++ 11 with C++17, SDL2, zlib, Cairo, EGL and OpenGL 4.6, FFmpeg and FFprobe with x264 and AAC. The extension uses Python 3.10, NumPy, SciPy, OpenCV and PyQt5. The workstation has no external Cargo dependencies. The Mesa path needs a working local graphics environment. Rerun the build when moving binaries between machines.

~~~bash
cd '/home/hari/EVEN HORIZON'
cargo build --release -j 1
cargo test --release -j 1
./run.sh eventisa
python3 singularity/field.py
./run.sh
~~~

Press **G** in the Rust workstation or run `./run.sh singularity`. The separate Qt window uses the same native compute backend with the new Doran camera. The original Explore, Speed, Cinema, Ultra, Science, Extreme and large-format tools are preserved in the main workstation. See the [historical controls](README.md). The Rust exterior presets and their old gas model are unchanged. Gargantua in the new lab loads at 43 seconds. Selecting a chapter jumps to its beginning. Dragging the timeline requests a 342 × 180 draft followed by a 912 × 480 fine frame. A worker coalesces pending edits. A click computes a double reference ray on a 608 × 320 grid. A film pixel, sampled plate and reference ray can differ close to the critical curve. **Linear plate** uses the saved 43 second linear grid and applies the EV slider to a downsampled linear copy. The **Horizon** control selects frame 4957. **EventExperience** opens the offline player.

The scientific lab, native renderer, telemetry, compiler and queue entry points also work separately.

~~~bash
./run.sh probe 43 300 203
./run.sh tune4 thermal
./run.sh tune4
python3 singularity/validate.py
QT_QPA_PLATFORM=offscreen ./run.sh singularity --test
./run.sh queue status screen
singularity/sequence.sh status
~~~

Avoid running benchmarks during a render. Use a new profile or separate checkout if changing the renderer during a production. The old release can be restored from tag `singularity-base` or [the preserved bundle](baseline/v3/original.bundle) on the development laptop. The base archive and its [original report](BLACKWELL_REPORT.md) remain independent of version 4.

## Scheduling, memory and optimization experiments

[EventTune](singularity/tune.py) compiles a bounded set of trusted alternatives in separate processes. It tests identical 228 × 120 views at 30, 81, 165 and 221 s. The first pass supplies the comparison images. Three more passes yield twelve warm observations per candidate. The objective is minimum mean latency among the fixed-pose GPU variants with no sampled new throttle events and RMS log-channel difference below 0.025. A [Pareto record](evidence/v4/frontier) also retains alternatives based on latency, errors, peak temperature and throttle change. Small samples and thermal variation limit generalization.

| Backend and group | Mean ms | RMS difference |
|---|---:|---:|
| Double CPU, three threads | 194.78 | reference |
| GL 8 × 4, in-kernel camera | 16.79 | 0.00628 |
| GL 8 × 8, precomputed basis | 17.24 | 0.00725 |
| GL 16 × 8, precomputed basis | 18.10 | 0.00725 |
| GL 8 × 4, precomputed basis | 15.20 | 0.00725 |
| GL 16 × 4, precomputed basis | 12.84 | 0.00725 |
| GL 8 × 4 plus CPU lower band | 30.36 | 0.00708 |

The [raw log](evidence/v4/tune.log) includes the outlying maximum error of 1.218 in log space. Production chose shape 3. [The local configuration](renders/singularity/tuning.json) keys the choice on the CPU model, shader and native library. Changes to the driver alone require manual retuning. Checkpoints pin the chosen group. The search neither invents arbitrary new programs nor claims general self-optimization. Fixed-view caches, interpolation, sparse sampling and neural experiments from version 3 stay available for exterior tests. Foreground occlusion, evolving gas and changing camera direction make naive history reuse inappropriate for these deliveries.

The field occupies 113,639,424 bytes at FP16. It is memory mapped and uploaded as a 3D texture. A CPU probe or split pass also expands the field to FP32. Strips bound the GPU framebuffer and the main image remains RGB float32 until grade. The memory guard estimates 850 MiB plus 74 bytes per pixel, rejects estimates over 4,600 MiB, checks memory pressure and leaves at least 1,050 MiB available above the estimate. User-scoped queues also request systemd memory limits. RSS and DRM resident memory can overlap on shared graphics hardware. Neither figure measures all application or OS allocations, so they are reported separately. The supervisor reads package temperature, stops for cooling and reduces duty after throttle events. Frame scheduling also checks thermal telemetry and remaining disk. This does not change firmware, system limits or clock settings.

[Early telemetry](evidence/v4/screen-telemetry.csv) sampled the resumed production every four seconds. Median producer use was approximately 0.34 CPU cores and 0.22 of one DRM render engine. The CPU fraction excludes the separate encoder. The last column is battery power, including power into a charging battery. It does not measure GPU watts. The field plus GL allocations occupied about 120 MiB as reported by DRM. This run had transient throttling, especially while other tasks were active. A single counter is system-wide and cannot attribute an event to one process. Concurrent audio and video work was separated. Compiling on a single CPU core at reduced duty improved stability. See [limitations](FINAL_REPORT.md) before unattended production.
