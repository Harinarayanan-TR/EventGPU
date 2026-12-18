#!/bin/bash
set -eu
mkdir -p target
g++ -O1 -g -std=c++17 -fsanitize=address,undefined -fno-omit-frame-pointer -pthread native/test.cpp -l:libGL.so.1 -l:libEGL.so.1 -o target/sanitize
ASAN_OPTIONS=detect_leaks=1 UBSAN_OPTIONS=halt_on_error=1 target/sanitize
