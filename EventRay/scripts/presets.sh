#!/bin/bash
set -eu
for name in realism cosmic science cinema; do
    ./run.sh render "renders/preset-$name.png" --mode cinema --style "$name" --samples 3 --size 720x405 --spin 0.65 --lat 8
done
montage renders/preset-{realism,cosmic,science,cinema}.png -background black -geometry 600x338+2+2 -tile 2x2 evidence/presets.png
