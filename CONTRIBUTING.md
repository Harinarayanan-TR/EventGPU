# Contributing to EventGPU

Public contributions are welcome. Documentation fixes, small examples, portability reports, numerical checks, and tests on different hardware are all good starting points. Follow the [Code of Conduct](CODE_OF_CONDUCT.md). Report security problems through the private routes in [SECURITY.md](SECURITY.md).

## Submit a change

1. Open an [issue](https://github.com/Harinarayanan-TR/EventGPU/issues) for a bug, proposed feature, or design change. Small fixes can go straight to a pull request.
2. Fork the repository and create a branch from `main`. Keep each pull request focused. See [Getting started](docs/GETTING_STARTED.md) for setup and example commands.
3. Add a small test or reproducible case where it helps. For rendering and compute changes, include the commands, platform, driver, expected result, and actual result. Performance comparisons should use the same workload and verify output quality.
4. Open a pull request and describe what changed and how you verified it. For changes to graph semantics, update the [runtime specification](docs/SPEC.md) alongside the implementation.

Keep credentials, personal data, production footage, and third-party media out of submissions. Use synthetic inputs for reproducers and credit dependencies or material you have permission to share.

## Contribution terms

By submitting a patch for inclusion, you agree that it may be distributed as part of EventGPU under the [PolyForm Noncommercial License 1.0.0](LICENSE). You retain copyright in your contribution and should submit only material you have the right to offer under those terms. Preserve required notices and applicable third-party terms. Commercial licensing requires separate permission from the applicable rights holders. See [NOTICE.md](NOTICE.md).
