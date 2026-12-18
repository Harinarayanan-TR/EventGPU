# EventIR 2 and EventISA 2 · CPU profile

## Wire input and static validation

The trusted Python entry point `Device.run(program, inputs, cancel=None, timeout=2.0)` takes a dict. For bytes use `parse` followed by `compile_ir`. Files are JSON, limited to 65,536 bytes with no duplicate keys. The parser alone does not establish semantic validity. The four required keys are `version` (integer 2), `inputs` (1–16 named types), `ops` (0–128 ordered definitions) and `output` (one existing name). Unknown keys and versions fail closed.

An identifier matches `[a-zA-Z_][a-zA-Z_0-9]{0,31}`. Types encode as `["f32",m,n]` or `["i8",k]` and either primitive permits one or two dimensions. Each extent is an integer from 1 to 4096. A value may contain at most 65,536 elements. Every definition has the form `[destination, operation, source, ...]`. A source must already exist. Redefinition is forbidden. No implicit casts, strides, broadcasting, control flow, indirect addressing, recursion, calls, barriers or I/O. A graph with no definitions may return an input.

Work before pruning is limited to 500,000 units. Charge one per element for elementwise operations and sum, two per pair for dot and two per scalar product component for matrix multiply. These are admission units, unrelated to cycles or throughput. Reject invalid unreachable code too. The complete input map must match, including unused inputs. Inputs are flat lists or tuples of exactly the declared size. Reject bool, out-of-range bytes and nonfinite or out-of-range floating values.

## Instruction representation and evaluation

A plan holds ordered input declarations, typed instructions, the output slot and the work ceiling. In process each instruction is `(numeric opcode, tuple of source slots, (dtype, shape))`. Input indexes start at zero in declaration order. Each instruction defines the next slot. Only the JSON source format is exchanged. Plans and native pointers are never deserialized from callers. See [dense.json](../examples/dense.json) and [compiler](../eventgpu/isa.py).

| Code | Name | Input contract | Output |
|---|---|---|---|
| 1 | add | two equal f32 shapes | elementwise a + b |
| 2 | sub | same | a − b |
| 3 | mul | same | a × b |
| 4 | relu | one f32 shape | retain strictly positive values, else +0 |
| 5 | sum | one f32 shape | flat ordered sum, f32[1] |
| 6 | dot | equal f32 vectors | ordered inner product, f32[1] |
| 7 | matmul | f32[m,k], f32[k,n] | f32[m,n] |
| 8 | qmm | i8[m,k], i8[k,n] | exact i32[m,n] |

Elements are contiguous, row-major and native-endian inside the heap. Products are rounded to binary32 before addition, accumulation starts at +0 and follows ascending index order. The profile requires IEEE binary32, nearest-even, gradual underflow and default floating environment. No FMA contraction or fast math. The oracle converts through binary32 after each operation. Reject nonfinite arithmetic results and discard a failed dispatch. No instruction consumes i32 in this profile. The worst signed-byte absolute sum is at most 4096 × 128², below INT32_MAX. Packed Q4_0 is an explicit input adapter outside the ISA. FP64, BF16, general FP16, FP8 and raw 4-bit arithmetic are unavailable.

The reference path eliminates dead definitions, then interprets. Unreachable arithmetic has no effects, including traps. The compiled-kernel path additionally merges identical pure operations with identical ordered sources and result types. No reassociation. A last-use counter frees intermediates after their final consumer. Each dispatch is synchronous, serial and single-caller. Completion makes the copied output visible before return. Slots are immutable, with no in-place writes or cross-dispatch sharing. A virtual lane is a logical element. No subgroup width or concurrent progress is promised.

`Invalid` covers schema, type, data and descriptor errors. `CapacityError` covers quota and mapping refusal. `ArithmeticError` covers overflow. `TimeoutError` covers cancellation or deadline checks at boundaries. Partial results are never returned. Execution frees live temporary mappings in a finally block. Callers should close their own arena on exit. Direct Python calls and raw native calls require trusted callers.

## Native SDK boundary

[The C header](../native/eventgpu.h) has C++ linkage guards. `eg_kernel` accepts a numeric opcode, three pointer and byte-count pairs and unsigned m, k, n. Use (1, element count, 1) for vectors and flat elementwise work. Unary B is null with length zero. Sum and dot write four bytes. Matrix dimensions follow the table. The function validates sizes and shape bounds. It cannot verify whether arbitrary pointers refer to appropriate storage. Inputs must be finite, contiguous, naturally aligned and live throughout the call. Output must be separate. A nonzero status invalidates all output. Keep Python dispatch as the checked graph boundary. A future Rust wrapper should borrow immutable input slices and an exclusive mutable output slice, check element counts before FFI and keep pointers private.

## EventVRAM

`Heap(budget=None, cap=32<<20, reserve=2048<<20)` reads Linux MemTotal and MemAvailable, with best-effort current cgroup v2 limit and usage where visible. The maximum equals the smaller of requested bytes and half the detected total. For hypothetical 8, 16, 32 and 64 GiB hosts the policy ceilings are 4, 8, 16 and 32 GiB. The session cap is separately clamped to 32 MiB. Each admission recomputes

```text
room = floor_to_page(max(0, min(session_cap, available - reserve) - charged))
charge = ceil_to_page(requested)
```

Charge the whole mapping immediately even when no pages have been written. This conservative policy may count resident pages twice. Maximum 256 handles per heap. The opaque token belongs to one heap and owner PID. Access checks the requested byte range, including the final partial page. Private anonymous mappings start zero-filled. Closing removes the mapping and invalidates the handle. A failed new allocation keeps old buffers usable. Accounting distinguishes requested, charged, peak charged and pages written through the API. Written bytes rounded by page do not measure resident set, OS commitment, physical bandwidth or swap. See [Linux memory concepts](https://docs.kernel.org/admin-guide/mm/concepts.html) and [cgroup v2](https://docs.kernel.org/admin-guide/cgroup-v2.html).

These limits apply per heap. Process overhead, copies, Python objects, the Q4 decoder and reference temporaries also consume RAM. The parent guard supplies another limit during production. Global admission, fairness, safe eviction, pressure-triggered reclamation and device sharing are open work. Process exit reclaims private mappings. OS overcommit and an external OOM kill remain possible. There is no deliberate oversubscription, persistent spill or allocation of the advertised maximum.
