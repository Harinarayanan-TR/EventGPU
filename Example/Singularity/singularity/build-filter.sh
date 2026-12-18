#!/bin/bash
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
mkdir -p target/v4/speed
grep -q 'sse4_1' /proc/cpuinfo
out=target/v4/speed/filter.so
g++ -O3 -fno-fast-math -fno-math-errno -ffp-contract=off -msse4.1 -std=c++17 -fPIC -shared singularity/filter.cpp -o "$out.part"
mv "$out.part" "$out"
sha256sum "$out"
