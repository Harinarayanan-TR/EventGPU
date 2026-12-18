# Event Horizon architecture

## Offline descent

The cinematic path compiles the shared EventRay implementation into target/journey.so. A separate Doran kernel supplies a rain-frame camera, horizon-regular light transport, a procedural sky and the time-dependent gas model. The GL context owns one bounded producer. NumPy and OpenCV accumulate shutter samples in linear RGB, develop the image and commit CRC-tagged frames. The encoder hashes the inputs to each group before joining them with the score. The HTML replay consumes ordinary local media and a generated camera and curvature track. See [production](THE_LAST_LIGHT.md) and [physics](CINEMATIC_PHYSICS.md).

## EventRay 3.0 • 16 December 2026

The application keeps the Rust scheduler, SDL/Cairo interface, C++ double reference and shared GLSL kernel. All GPU state belongs to a single worker thread. A generation counter marks obsolete work. At most one viewport request is outstanding. A fixed observer can change gas time without reintegrating geometry. A new view triggers a moving preview. After 240 ms of stillness the selected quality takes over.

| Module | Responsibility |
|---|---|
| src/discovery.rs | Instrumented kernel search, compatibility key, motion-only selection and paired endurance test |
| src/worker.rs and native/compute.hpp | Regular, table, sparse and packed GPU programs, lazy per-shape driver compilation, thermal fallback |
| src/cache.rs | Compacted event coordinates, emission delays, integrity checks and bounded disk retention |
| src/scaling.rs and native/scale.glsl | Pinhole reprojection, clipped history, stationary jitter experiments and midpoint tests |
| src/imax.rs and native/critical.hpp | Global sample coordinates, checksummed checkpoints, analytic radial-potential selector and selective double rechecks |
| src/lab.rs and src/path.rs | Independent probe, clocks, schematic projections and five camera tracks |
| src/hdr.rs and scripts/queue.py | PQ frame serialization and serial resumable shot lists |

Read [memory architecture](MEMORY_ARCHITECTURE.md) and [autotuning](AUTOTUNING.md) for the resource gates. Compute still synchronizes at readback. Scheduler overlap is between the previous presentation and new work. There is no GPU-resident infinite dispatch loop, emulated graphics driver or system-level intervention.

---

## Archived version 2 notes

The following section records the earlier implementation. Current behavior and measurements appear above or in [the release report](FINAL_REPORT.md). Media paths in this archive refer to the original v2 workspace.


The application is a local Linux executable. It has no runtime network dependency, web view, asset service, external render engine or dedicated ray tracing API.

## Data flow

1. Rust owns the camera, physical controls, time, style and numerical controls in `Scene`. The native workstation and the batch jobs use the same struct. A view is a local observer position plus an orientation relative to its radial direction. Camera motion changes the rays at their origin.
2. The interactive thread pumps SDL2 input, draws its own Cairo controls and presents a streaming ARGB texture. A channel carries at most one outstanding frame request to a worker. A revision counter invalidates a progressive average. CPU workers check for superseded refinements between tiles. A completed moving preview can still be displayed while the user moves. The progressive average never blends different camera revisions.
3. The Rust worker creates an EGL context on its own thread. Mesa compiles the embedded EventRay kernel at runtime. The GPU writes packed RGB floats into a shader storage buffer in selectable workgroups (8 × 4 on this machine). Each dispatch covers a horizontal band of roughly 262k pixels or fewer with the saved settings. Explicit barriers precede readback. All GPU objects live with the context. Headless CLI compute uses the same surfaceless path. CPU rendering needs neither an X display nor a working EGL context.
4. The CPU builds the same kernel as C++17 with double scalar and vector arithmetic. Each call starts up to the selected number of workers, including the calling thread. An atomic counter hands out 32 × 8 tiles. The last tile on each edge clips to the image. Each pixel has one writer, with no locks or reductions in the ray loop. Workers join before return.
5. Rust averages Halton-jittered RGB samples in linear floating point. A downsampled radiance pyramid with bilinear reconstruction contributes broad bloom. A filmic rational curve and square-root display transfer produce packed 8-bit color. Science and Spectral styles and one-layer previews skip bloom. Cairo encodes PNGs. The optional PFM contains the pre-bloom floating point average. FFmpeg encodes the completed image sequence.
6. Batch jobs hold a best-effort logind sleep inhibitor, sample resource counters and check available memory. Render checkpoints contain a scene/backend signature, completed count, CRC32 and native float data. Files are staged next to their destination and renamed. A still resumes at the next Halton index. A movie stores its configuration and uses atomic numbered PNGs as a work queue.

## Source map

| File | Responsibility |
|---|---|
| src/main.rs, src/job.rs | CLI, validation, job lifetime, progress, benchmark and resume |
| src/render.rs | Scene settings, ISCO, typed dispatch, compositing and PNG export |
| src/camera.rs, src/path.rs | Cartesian navigation and Catmull-Rom interpolation |
| src/desktop.rs, src/studio.rs | SDL and Cairo bindings, layout, event handling and smoke driver |
| src/worker.rs, src/system.rs | Frame scheduling, invalidation, Linux counters and thermal checks |
| native/engine.cpp | CPU vector math, shared source adapter, tile scheduler and C ABI |
| native/ray.glsl | Camera, photon paths, radiative transfer model and sky on both backends |
| native/compute.hpp | EGL, GL compute setup and dispatch |
| native/test.cpp, scripts/reference.py | Analytical cases and independent inclined-ray integration |

## Boundary contract

Each launch borrows a 21-element f64 parameter block and a Rust-owned `width × height × 3` f32 output array. These pointers remain valid until the synchronous call returns. No allocation is freed across the boundary. The worker supplies a read-only cancellation callback backed by a Rust atomic. GPU setup borrows a null-terminated copy of the embedded shader text. The CPU's parameter pointer is thread-local, and only used during a launch.

| Indices | Contents |
|---|---|
| 0–2 | Width, height and radius in M |
| 3–7 | Elevation, azimuth, yaw, tilt in radians, tangent of half vertical FOV |
| 8–12 | Signed spin, ISCO, outer radius, H/R and emission scale |
| 13–15 | Time in M, angular step scale and style index |
| 16–20 | Pixel jitter x and y, sky scale, depth samples and color temperature scale |

## Diagnostic and display paths

The tone-mapping module selects an SSSE3 path with Rust feature detection and a scalar tail. It does not change the trajectory precision. The measurement overlay calls a separate entry point with thread-local counters for one center-of-pixel CPU ray. It records the radius and g of the sample with the largest attenuated RGB sum.

## Specialization and reconstruction

[EventCompute](src/compute.rs) applies four saved integers for CPU workers, CPU tile width, GL group index and band size. Each worker owns its GL context, program variants and one transfer key. The table is stored in GL buffer 1. Buffer 0 holds packed linear RGB, 2–4 handle display reconstruction, 5 holds sorted pixel indices and 6 counts long paths. Rust uses independent output vectors. The source shader compiles with direct, table or sparse dispatch. The CPU shares the direct ray equations.

[EventScale](src/scaling.rs) owns the previous display image and validates its camera. [The general shader](native/scale.glsl) handles spatial filtering, temporal accumulation and experimental midpoint warping. [The specialized shader](native/quad.glsl) handles centered exact 4× footprints. History stays separate from linear HDR accumulation. [Sparse sampling](src/sparse.rs) applies successive Halton samples to a deterministic subset of the pilot. Each selected pixel has the same count, so its average uses a single pass denominator. The checkpoint signature includes a digest of the sorted indices.

The [transfer table design](EVENTRAY_RESEARCH.md) explains geometry reuse. If a shader dispatch fails the viewport attempts regular rendering. Batch requests that explicitly require GL return an error. A CLI science render defaults to CPU. The benchmark mode uses the original scene unless a style is specified.
