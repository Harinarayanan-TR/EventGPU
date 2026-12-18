# Security Policy

## Report a vulnerability privately

Use [GitHub's private vulnerability reporting page](https://github.com/Harinarayanan-TR/EventGPU/security/advisories/new) if the repository offers the form. If it is unavailable, contact the maintainer using the public email listed on the [maintainer's GitHub profile](https://github.com/Harinarayanan-TR). Please keep vulnerability details out of public issues, pull requests, and discussions.

Include the affected commit or version, operating system, hardware and driver where relevant, observed impact, and the smallest synthetic reproducer you can share. Remove credentials, personal information, and production data. Please allow time to investigate before publishing vulnerability details.

## Runtime boundaries

EventGPU validates graph operations, shapes, and resource requests. The Python runtime and native backend execute inside the calling process. Use reviewed code and trusted inputs. In particular, only supply trusted GLSL to the OpenGL backend. The local development guard limits accidental interference with other workloads. It is unsuitable as an isolation boundary for third-party workloads.

Experimental examples and backends are provided as is. Warranty exclusions and limits of liability are set out in the [license](LICENSE) and apply to the extent permitted by law.
