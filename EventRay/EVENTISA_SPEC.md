# EventISA 1, EventIR and EventBridge

The implemented instruction set specializes one high-use operation, thermal emission in a moving frame. In [the compiler](singularity/isa.rs), a program is a sequence of at most 16,384 scalar definitions plus three result indices. Every destination is its zero-based instruction index. Every input to a calculation must have a smaller index. A program has no loops, aliasing, indirect addressing, memory stores or dispatch privileges. The exchange file `target/v4/thermal.eisa` is a readable dump. Programs are built in Rust and the dump is not parsed as executable user input.

| Operation | Reference meaning |
|---|---|
| Arg(k) | Either temperature in kelvin at k=0 or observer/emitter frequency ratio at k=1 |
| Lit(bits) | A finite IEEE binary64 value stored by its bit pattern |
| Add, Sub, Mul, Div | Ordered binary arithmetic on prior scalar definitions |
| Exp | Natural exponential |
| Positive | Maximum of the input and zero |
| return [r,g,b] | Three indices in linear color space relative to a 6000 K reference |

Arguments must be finite and positive with a product in [500, 48000] K for the VM. All reference intermediates must be finite. The compiler accepts trusted graph builders only. The live subset is scalar and branch-free. Domain-specific ray, tensor, Stokes, filtering and scheduling instructions remain research proposals. The Kerr solver is hand-authored.

## Translation

The SSA vector is the EventIR. Reverse liveness starts at RGB. A forward remap evaluates constant operations, reuses structurally identical expressions and removes unreachable work. Passes repeat after shrinkage. The implementation keeps operand order, performs no unsafe reassociation and does not approximate a reciprocal using fast math. The test checks canonical sharing and idempotence. Rust emits a C-like straight-line function for each version. The CPU library compiles that same text with double scalars, and Mesa compiles GLSL floats at runtime. The C++ cache key includes generated sources, native files, flags and compiler version. Changing the trusted GLSL template requires rerunning the build. The native cache is local to a compatible environment.

The optimized VM preintegrates spectra at 4,097 temperatures in the background of the build. Production interpolates two RGB values in a 49,164 byte table. The scalar CPU path computes the same interpolation. The GPU uses linear filtering. Out-of-table cases call the emitted expression, with no guarantee of accuracy at extreme temperatures. The table is valid only for this spectrum, observer curve, normalization and wavelength grid. Thermal emission and a gray optical depth allow collapsing the frequency shift into a single temperature. A spectral line, scattering model or frequency-dependent transmission would invalidate this reduction.

## Cost and numerical agreement

See the [VM and physics log](evidence/v4/physics3.log) and [translation measurements](evidence/v4/tune.log). The graph shrank from 813 to 634 instructions. One instrumented build measured 1.49 ms for graph generation, 16.05 ms for table generation and 5.31 s for C++ compilation. The timing includes the diagnostic dead slot. Other runs varied with temperature. The benchmark uses 32,768 RGB calls with 20,000 integer temperatures repeating from 1,000 K and a unit shift.

| Variant | ns/RGB | Maximum absolute log(1+channel) error vs direct |
|---|---:|---:|
| Raw interpreter | 8614 | matching checksum |
| Optimized interpreter | 5035 | matching checksum |
| Direct CPU expm1 | 1794 | reference |
| Raw native translation | 968 | 3.56e−15 |
| Optimized native translation | 1053 | 3.56e−15 |
| Native lookup | 13.07 | 4.91e−6 |
| Mesa translated expression | 63.21 | 1.89e−6 |
| GL lookup | 36.78 | 1.38e−5 |

The VM times are separate loops. The other rows are warmed medians of seven batches. GL includes dispatch, synchronization, readback and finite checks. The isolated GL test initialized in 324 ms including upload. A smaller graph lost to raw native code on this sample. Table evaluation won on both devices. The small kernel ratios cannot predict whole-frame acceleration. Mesa handles hardware JIT. No independent CPU JIT or hardware tensor core is present.

Run `./run.sh eventisa`, then `./run.sh tune4 thermal` and `./run.sh tune4` while other renders are idle. See [EventRay 4](EVENTRAY_4.md) for prior setup, device assumptions and replay.
