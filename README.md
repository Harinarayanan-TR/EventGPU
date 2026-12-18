# EventGPU

EventGPU is an experimental compute and rendering toolkit for Linux x86-64. Its CPU runtime validates typed compute graphs and runs them through a Python reference interpreter or a native C11 backend. Its optional graphics path uses EGL and OpenGL compute to run GLSL kernels and read back image data.

## Project layout

| Component | What it does |
| --- | --- |
| [EventGPU runtime](eventgpu/) | Graph validation, a process-local CPU device, memory budgeting, and an optional OpenGL compute grid. The graphics path requires NumPy and a compatible EGL and OpenGL implementation. |
| [EventRay](EventRay/) | A Rust and C++ ray-tracing workstation with GLSL compute kernels, camera paths, HDR output, and offline rendering tools. |
| [EventISA](EventRay/EVENTISA_SPEC.md) | A domain-specific instruction set used by EventRay for thermal emission. The [Rust implementation](Example/Singularity/singularity/isa.rs) optimizes the scalar expression graph and emits code for the renderer. The [EventGPU graph specification](docs/SPEC.md) describes the separate CPU runtime instruction set. |

## Examples

| Example | Source |
| --- | --- |
| CPU compute | The [dense graph](examples/dense.json) and [ray–sphere intersection fixture](examples/geometry.py) show small workloads for the EventGPU runtime. |
| Singularity | The [4K black-hole rendering example](Example/Singularity/) contains the renderer and configuration for 7,200 frames at 4096 × 2160 and 30 fps. See the [scene configuration](Example/Singularity/singularity/edition.json) and [4K and 8K stills](Example/Singularity/Stills/). |
| Star Explosion | The [post-credit scene example](Example/Star%20Explosion/) includes the procedural shock-breakout [model](Example/Star%20Explosion/eventray5/model.py) and [GLSL shader](Example/Star%20Explosion/eventray5/shock.glsl) rendered through EventGPU’s OpenGL compute grid. |

The rendering examples preserve their production source layout. Their original workflows rely on local build products, generated assets, and host-specific paths. The CPU commands below are the starting point for a fresh checkout.

## Quick start

From the repository root, use Python 3.10 or newer to run the reference backend. The native backend also requires GCC with C11 support, glibc, binutils, and a POSIX shell.

```sh
./bin/eventgpu info
./bin/eventgpu validate examples/dense.json
./bin/eventgpu --backend reference demo

./tools/build
./bin/eventgpu --backend cpu demo
python3 -B -m unittest discover -s tests -v
```

## Tested hardware

Development and rendering were tested on an HP laptop with an **Intel Pentium Silver N6000** (four cores and four threads), **8 GB of RAM**, and **Intel UHD Graphics (Jasper Lake)** using shared system memory. The test system ran **Ubuntu 22.04.5 LTS** on x86-64 with the **i915** driver and **Mesa 23.2.1**. The integrated GPU exposed OpenGL 4.6, and the renderer used GLSL compute through EGL. See the [hardware profile](docs/hardware/README.md) for details.

[Runtime architecture](docs/ARCHITECTURE.md) · [OpenGL compute grid](docs/GENESIS-II.md) · [Contributing](CONTRIBUTING.md)
