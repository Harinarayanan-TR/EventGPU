#!/bin/bash
set -eu
app=target/release/event-horizon
"$app" bench --size 480x270 --samples 5 --mode explore --threads 1 --backend cpu
"$app" bench --size 480x270 --samples 8 --mode explore --overdrive
"$app" bench --size 480x270 --samples 3 --mode cinema --overdrive
"$app" bench --size 256x144 --samples 2 --mode science --style science --overdrive --backend gpu
"$app" bench --size 320x180 --samples 2 --mode extreme --overdrive
