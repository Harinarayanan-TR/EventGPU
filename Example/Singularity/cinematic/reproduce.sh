#!/bin/bash
# Run from a clean checkout. Each output set has a separate settings signature.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
case "${1:-help}" in
  setup)
    cinematic/build.sh
    python3 cinematic/validate.py --gpu
    python3 cinematic/tides.py
    python3 cinematic/clocks.py
    ;;
  score)
    python3 cinematic/pace.py --duty .70 python3 cinematic/score.py
    ;;
  preview)
    python3 cinematic/production.py replay --height 180 --fps 6 --mode film
    ffmpeg -v error -nostdin -xerror -y -framerate 6 -threads 1 -i renders/descent/replay/%05d.png \
      -c:v libx264 -threads 2 -preset veryfast -pix_fmt yuv420p -crf 16 renders/descent/scout3.mp4
    cinematic/preview.sh
    ;;
  final)
    python3 cinematic/production.py final --height 480 --fps 30 --mode film --motion-budget --shutter 0.68
    ;;
  encode)
    python3 cinematic/pace.py --duty .84 python3 -u cinematic/assemble.py
    ;;
  science)
    python3 cinematic/production.py science --height 200 --fps 6 --mode film --science
    python3 cinematic/pace.py --duty .84 python3 -u cinematic/assemble.py science --height 200 --output last-light-science --silent
    ;;
  still)
    python3 cinematic/production.py apex --height 4042 --fps 30 --mode fine --samples 2 --keys 24 --linear
    cp renders/descent/apex/00000.png renders/last-light-8k.png
    ;;
  check)
    movies=(renders/the-last-light.mp4 renders/last-light-science.mp4 renders/last-light-preview.mp4)
    python3 cinematic/pace.py --duty .84 python3 cinematic/review.py "${movies[@]}"
    nice -n 12 python3 cinematic/check_clocks.py "${movies[@]}"
    ;;
  *) echo 'Choose setup, score, preview, final, encode, science, still or check. For 4K see master.sh.'; exit 2;;
esac
