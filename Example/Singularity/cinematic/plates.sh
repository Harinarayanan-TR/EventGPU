#!/bin/bash
# Optical comparison plates from rendered images only.
set -eu
cd -- "$(dirname -- "$0")/.."
single() {
  ffmpeg -nostdin -v error -xerror -y -threads 1 -i "$1" -filter_threads 1 -vf "$2" -frames:v 1 -q:v 2 "evidence/descent/$3.jpg"
}
single renders/last-light-8k.png 'scale=1330:700:flags=lanczos' approach
single renders/last-light-8k.png 'crop=800:450:3000:1150' apex-detail
single renders/chapter/00300.png 'scale=1140:600:flags=lanczos' poster
single renders/chapter/01470.png 'crop=1040:600:820:180' native-detail
single renders/descent/final/01470.png 'scale=3840:2020:flags=lanczos,crop=1040:600:820:180' film-detail
work="$(mktemp -d target/plates.XXXXXXXX)"
i=0
for file in renders/chapter/00300.png renders/last-light-8k.png renders/chapter/{00930,01470,02010,02590,03270,03450}.png; do
  ffmpeg -nostdin -v error -xerror -threads 1 -i "$file" -filter_threads 1 -vf scale=456:240:flags=lanczos -frames:v 1 -threads 1 "$work/$i.png"
  i=$((i+1))
done
ffmpeg -nostdin -v error -xerror -y -threads 1 -i "$work/%d.png" -filter_threads 1 -vf 'tile=2x4:padding=2' -frames:v 1 -q:v 2 evidence/descent/chapters.jpg
