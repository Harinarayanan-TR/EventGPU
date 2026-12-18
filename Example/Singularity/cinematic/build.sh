#!/bin/bash
set -eu
cd -- "$(dirname -- "$0")/.."
mkdir -p target evidence/descent renders/descent
g++ -shared -fPIC -std=c++17 -O3 -Wall -Wextra -fno-math-errno cinematic/kernel.cpp -l:libGL.so.1 -l:libEGL.so.1 -pthread -o target/journey.new.so
mv target/journey.new.so target/journey.so
