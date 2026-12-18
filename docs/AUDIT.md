# EventRay 4.0 source audit and migration

Read-only inspection at `f374be7601b7a64021a016ec0bc8dfd735ea672c`. Paths in this table refer to that separate tree. Classification measures general-purpose reuse. The renderer is running, but no production tests were rerun. Finding test code alone does not establish full validation.

| Component | Classification | Observed implementation and migration decision |
|---|---|---|
| EventISA | Implemented with limitations | `singularity/isa.rs` Op, Program.valid, run, optimized, emit and tests invalid/sharing. Indexed acyclic scalar values, exp, positive and arithmetic for two inputs and thermal RGB. Keep validation and equivalence patterns. Version 2 uses typed operands and separate conformance fixtures. |
| EventIR | Partial | Same file graph and instruction-index SSA. No generic external type or effect system. Keep dependency ordering. Separate pure nodes from future resource effects. |
| EventBridge | Implemented with limitations | `singularity/core.py` Bridge, `singularity/bridge.cpp` init4/probe4/trace4/bench4, `native/compute.hpp` and `native/engine.cpp` bind native and EGL work. Preserve host dispatch and probe ideas, isolate GL context and field layout from the SDK. |
| EventCompiler | Implemented with limitations | `singularity/build.sh` builds and tests Rust, `isa.rs` emits specializations, `generate.py` splices Doran source by unique strings and hashes inputs, flags and compiler. Use structured lowering and content keys. Keep Doran rewriting domain-local. |
| EventTensor | Missing | Array operations in Python and field buffers lack a general typed tensor backend or inference plugin. Start with the explicit matrix and packing contracts. |
| EventMemory | Partial | `singularity/core.py` Safety, mapped field, `src/compute.rs` evict and group disk checks. Reuse admission ideas. No independent virtual GPU address space or per-client heap was established. |
| EventScheduler | Implemented with limitations | `singularity/produce.py` group and frame queue, `cinematic/governor.py` safety feedback and `src/worker.rs` cancellation. Preserve checkpoint patterns and reason logs. Treat OS controls as separate production policy. |
| EventTune | Implemented with limitations | `singularity/tune.py` thermal, trial, tune and `frontier.py` retain, `src/compute.rs` tune. Reuse validated comparisons and nondomination. Results for thermal lookup and workgroups cannot be transferred to arbitrary kernels. |
| EventCache | Implemented with limitations | `src/cache.rs` restore with 24-value key and `singularity/generate.py` hashed artifact. Generalize key schema, provenance and invalidation, never import production cache entries. |
| EventField | Implemented with limitations | `singularity/field.py` evolve and `core.py` mapped 289 × 128 × 384 × 4 data. Seeded, specialized plasma coordinates. Abstract layout and boundary checks. Retain evolution laws with physics. |
| EventGraph | Partial | `singularity/isa.rs` optimized removes unused work and shares expressions, `src/sparse.rs` Plan and `cinematic/reuse.py` study reuse. No general persistent incremental graph scheduler found. |
| EventScale | Experimental | `src/scaling.rs` History, score, lab and `native/scale.glsl` implement scaling experiments. Keep native comparisons and rejection tests separate from master rendering. |
| EventFrame | Experimental | `src/scaling.rs` interpolation_demo. Evaluate occlusion, exposure and motion errors offline. No basis for describing interpolated frames as native samples. |
| EventReconstruct | Partial | History and quality scoring in `src/scaling.rs` plus sparse planning in `src/sparse.rs`. No independent general reconstruction pipeline established. Export test methodology before algorithms. |
| EventPhysics | Implemented with limitations | `cinematic/observer.py`, `cinematic/doran.glsl`, `singularity/gas.glsl`, `validate.py` validate_path/validate_pixels. Keep observer, geodesic, spectral and material constraints in the scientific application. No general GRMHD validation inferred. |
| EventExperience | Implemented with limitations | `EventExperience.html`, `singularity/cues.py` and `experience-test.sh` support authored timed presentation and testing. Separate the cue schema from playback and the specific score. |

`singularity/speed.py` FastMaster and `filter.cpp` contain specialized host postprocessing, including strip processing and SSE4.1. The new backend does not require these binaries. The production four profile in `singularity/produce.py` requests 4096 × 2160, 30 fps, four samples, 16-bit intermediate data, one-second groups and CRF 12. Intermediate precision and an encoded stream's bit depth are different properties.

After verification of the final movie, freeze independent reference fixtures with permission, record the provenance of each dependency, port a single pure operation, compare ordered outputs and memory high-water marks, then test a disposable scene outside the production checkout. Retain production execution until the replacement passes full scene, restart and quality tests. No source, binaries, assets or production caches were imported. See [rights review](RELEASE.md).
