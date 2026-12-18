# Security policy for the private preview

Only run code from a reviewed local checkout. Send suspected vulnerabilities privately to the project owner through the existing private project channel. Include version, minimal synthetic reproducer, expected and observed behavior, and impact. Omit credentials, personal data, models and production files. Do not open public issues for vulnerabilities. Before any public release establish a monitored private reporting address, assign triage and disclosure owners, and test the route.

## Boundaries

The JSON graph language has no arbitrary calls, file operations, shaders, jumps, custom binaries or pointer operands. Parsing, validation and admission are separate. Execution validates identifiers, definition order, type, dimensions, work, input lengths and finite values. Heap tokens check process ownership and requested byte ranges. CPU dispatch checks the native descriptor again. Limits and synchronous cancellation reduce risk. They do not make an in-process Python API, ctypes or native C pointers safe against hostile callers.

The local development guard is for trusted tests. A trusted parent reads telemetry and launches fixed commands. Its namespace, minimal device directory, read-only source and limits protect production paths against accidental writes. [Bubblewrap](https://github.com/containers/bubblewrap) relies on launch policy. The guard does not establish a public multi-tenant sandbox. Resource limits are per process. A child can consume time between samples. Threads sharing a heap, hostile checkout contents, arbitrary user plugins and execution of untrusted native code are outside the threat model.

## Before accepting third-party workloads

Use a separate unprivileged worker per client, bounded IPC and file sizes, explicit quotas for total memory, CPU, PIDs and time, no unnecessary devices or secrets, restricted syscalls and a killable process group. Require authenticated artifact provenance, private caches and no executable search in writable directories. Validate shader capabilities, bounds and control flow before driver submission. Fence or discard partial work after faults. Test worker crash recovery, driver loss, mapping failure, cancellation, malformed programs, descriptor mutation and repeated allocation under address and undefined-behavior sanitizers. Review transitive dependencies, pinned hashes, license changes and vulnerability advisories before release. No privileged helper is required for this prototype.
