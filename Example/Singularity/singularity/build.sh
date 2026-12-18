#!/bin/bash
cd -- "$(dirname -- "$0")/.."
mkdir -p target/v4 renders/singularity evidence/v4
set -e
rustc --edition 2021 -O singularity/isa.rs -o target/v4/isa
rustc --edition 2021 --test singularity/isa.rs -o target/v4/isa-test
target/v4/isa-test
target/v4/isa
python3 singularity/generate.py
