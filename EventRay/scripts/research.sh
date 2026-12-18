#!/bin/bash
# Run from the checkout root, on an otherwise idle machine. Do not replace
# the user's local calibration. Run ./run.sh tune separately to recalibrate.
set -euo pipefail
mkdir -p evidence/research renders target/measurements
cargo build --release
for task in reuse-test playback-test scale-test sparse-test frame-demo; do
    ./run.sh "$task" 2>&1 | tee "target/measurements/$task.log"
done
scripts/aot.sh 2>&1 | tee target/measurements/aot.log
