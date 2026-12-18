#!/bin/bash
set -eu
cargo build --release
cargo test --release
scripts/physics.sh
target/release/event-horizon ui-test
