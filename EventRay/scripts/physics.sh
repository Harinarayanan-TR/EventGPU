#!/bin/bash
set -eu
mkdir -p target
g++ -O3 -std=c++17 -Wall -Wextra native/test.cpp -l:libGL.so.1 -l:libEGL.so.1 -pthread -o target/physics
target/physics
