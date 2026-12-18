# EventGPU 1.0 · Operation Genesis

Private engineering preview for Linux x86-64. EventGPU exposes one process-local compute device, `eventgpu:cpu:0`. Pass a typed graph and flat arrays to a scalar interpreter or a C11 CPU backend. Both run the same eight instructions. The hardware probe reads CPU features, memory information and graphics PCI IDs without opening a GPU device.

The current scope is small enough to audit. The project has no operating system driver, GPU dispatch, full model execution or connection to the active film. No public license has been selected.

## While the film is running

From the root of this independent checkout, use only the guarded actions below. Run one at a time. Exit 75 means leave the work for a cooler interval. A missing or stale queue keeps the guard closed. The wrapper requires local Linux telemetry, Bubblewrap and ionice. Read [isolation and measurement](docs/OPERATIONS.md) first.

```sh
./tools/guard status
./tools/guard isolation
./tools/guard build
./tools/guard test
./tools/guard info
./tools/guard memory
./tools/guard validate
./tools/guard demo
```

## Reproduce on an idle development host

Use Python 3.10+, GCC with C11 support, glibc, binutils and a POSIX shell. No pip dependencies or downloads. Run from the checkout root. Use a clean, trusted checkout since the native library runs in process.

```sh
./tools/build
python3 -B -m unittest discover -s tests -v
./bin/eventgpu info
./bin/eventgpu devices
./bin/eventgpu capabilities
./bin/eventgpu diagnose
./bin/eventgpu --budget-mib 16 memory
./bin/eventgpu validate examples/dense.json
./bin/eventgpu --backend reference demo
./bin/eventgpu --backend cpu demo
```

The demo returns `[5,7,9]` for addition, `[0,28,0,64]` for dense multiplication followed by ReLU and `[-22,28,-49,64]` for signed byte multiplication. A fresh host can run the reference path before building. Explicit `cpu` requires the shared object. Only an explicit `./bin/eventgpu benchmark` runs the five-call timing example. It is excluded from the production guard.

## SDK example

```python
from eventgpu import Device, parse
from pathlib import Path

device = Device("auto", budget=16 << 20)
with device.heap as arena:
    handle = arena.allocate(16)
    arena.write(handle, 0, b"safe")
    assert arena.read(handle, 0, 4) == b"safe"
    arena.free(handle)
    graph = parse(Path("examples/dense.json").read_bytes())
    assert device.supports(graph)
    result = device.run(graph, {"a":[1,2,3,4,5,6], "b":[-1,2,-3,4,-5,6]})
    assert result == [0,28,0,64]
```

Start with [the findings and open work](FINAL_REPORT.md). See the [ISA and interfaces](docs/SPEC.md), [architecture decisions](docs/ARCHITECTURE.md), [EventRay audit](docs/AUDIT.md), [technology comparison](docs/RESEARCH.md), [AI integration](docs/AI.md), [roadmap and future cinema](docs/ROADMAP.md), [licensing and release](docs/RELEASE.md), [security](SECURITY.md) and [contribution guide](CONTRIBUTING.md). Evidence lives in [evidence](evidence/).
