# Contribution guide

This checkout is private, pending ownership and license review. Do not publish patches or invite outside contributions until approval. A future contribution policy should preserve contributor ownership, require provenance and use the approved outbound terms for inbound contributions.

Keep changes scoped to one backend, pass, math contract or adapter. Include a failing synthetic case, reference result, rejection tests, resource bounds and the behavior on unsupported hardware. Extend [the specification](docs/SPEC.md) first for semantic changes. Preserve a scalar oracle. Keep optional backends removable and avoid linking driver dependencies into the reference path.

Follow [the setup instructions](README.md) and record the compiler, flags, architecture, revision, commands and numerical comparison. Use the guard on the production host. Run automated checks on an isolated idle runner before review. Performance patches require raw samples, equal work and correctness gates. Never submit personal paths, tokens, production data or third-party assets. A second reviewer should verify native safety, license provenance and any numerical change. See [release gates](docs/RELEASE.md).
