# Rights review and release checklist

## Recommendation for the original Genesis code

Consider Apache-2.0 after an ownership and dependency review. Its explicit contributor patent grant, termination terms and clear redistribution rules suit a runtime intended for integration into other applications. Commercial use is possible under the conditions of the license. No license has been granted, selected or applied. The following is engineering screening for the owner's review.

| Option | Adoption and obligations |
|---|---|
| [Apache-2.0](https://www.apache.org/licenses/LICENSE-2.0) | Retain the license and applicable notices, identify changed files and propagate required NOTICE content. Explicit patent grant within its stated scope. Review patent litigation and trademark limits. |
| [MIT](https://opensource.org/license/mit) | Simple incorporation including commercial binaries. Preserve copyright and permission text. No express patent grant in the short form. |
| [BSD-3-Clause](https://opensource.org/license/bsd-3-clause) | Permissive with attribution, disclaimer, binary notice and non-endorsement conditions. No explicit patent grant in that text. |
| [MPL-2.0](https://www.mozilla.org/en-US/MPL/2.0/FAQ/) | File-level reciprocal terms and patent provisions. Distribution of covered files with modifications requires corresponding source availability. Supports larger combinations with separately licensed files subject to the terms. |
| [GPLv3](https://opensource.org/license/gpl-3-0) and LGPL | Strong reciprocal source obligations can constrain combined distribution. GPLv3 includes patent provisions. Library-specific LGPL alternatives need version-specific review, including replacement or relinking requirements. Check [Apache's compatibility guidance](https://apache.org/licenses/GPL-compatibility.html) for the distinction between GPLv3 and GPLv2-only. Do not infer blanket compatibility. |

Contributors should retain ownership and certify their rights to submit code. Adopt explicit inbound terms and a reviewed sign-off process only after approval. Decide separately whether a contributor agreement is needed. No assignment is presumed.

## Dependency inventory and boundary

[Machine-readable development inventory](../sbom.json) lists the observed toolchain and runtime. No third-party packages were installed or vendored. The [Python standard library](https://docs.python.org/3/license.html) includes component notices. The local build uses GCC, binutils and system headers. [GCC optimization flags](https://gcc.gnu.org/onlinedocs/gcc/Optimize-Options.html) are recorded in the build script. System executables, libc, development headers, loader components, compiler runtimes and Bubblewrap have distinct terms. This source-only inventory is insufficient for shipping a binary, container or operating system. Review runtime exceptions and each packaged component before distribution.

EventRay 4.0 is outside this repository. No project-wide license grant was found at the inspected revision. Cargo.toml lacks a license field and declares no Rust dependencies. Its build.rs links C++, SDL2, OpenGL, EGL, Cairo, zlib and math libraries. The specialized generator also uses pthreads and GL/EGL. Python scientific packages, browser playback code, FFmpeg configuration, codecs and generated data need separate provenance checks before any reuse. No redistribution decision follows from availability on disk.

The original tree's `AUDIO_LICENSES.md`, `singularity/CREDITS` and `samples.json` document VSCO 2 Community Edition sample inputs at revision `440300901dfe9275fd84e0b7763af1f8443ae62e` under CC0 and the CIE 1931 2° table and derived weights under CC BY-SA 4.0, DOI `10.25039/CIE.DS.xvudnb9b`. The sample input terms do not establish ownership of the arrangement, mix or film. Keep these assets separate. Review attribution, modifications, share-alike scope and source provenance before importing any data.

## Release gates

1. Obtain explicit owner approval for rights, name, scope and destination. Resolve third-party notices and all unknown inventory entries. Establish a monitored security contact and independent conduct escalation.
2. Build from an allowlisted clean checkout on two idle workers with pinned toolchains. Use `./tools/check` for serial deterministic rebuild and tests. Validate ABI, native sanitizers, invalid-input corpus, hardware matrix and reference equivalence. Local same-host hash agreement is only an initial check.
3. Recompute dependency inventory from shipped artifacts. Scan the release tree and history for personal information, credentials, private paths, production references, host telemetry and data rights. Exclude local guard configuration and private evidence or replace with synthetic fixtures. Do not ship this development repository verbatim.
4. Document resolved issues, incompatible changes, performance methodology, known limitations, upgrade and rollback. Review checksums, signatures and a reproducible source archive. Require an independent review before tagging. No uploads, remotes, releases or automated publishing are enabled.
