#!/bin/bash
# The demonstration frames and the complete master use one resumable queue.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
mkdir -p renders/descent
exec 9>renders/descent/uhd.lock
flock -w 12 9 || { echo "Another master job is active" >&2; exit 2; }
args=(python3 cinematic/production.py uhd --height 2020 --fps 30 --mode master --samples 4 --shutter 0.68)
case "${1:-keys}" in
  keys)
    mkdir -p renders/chapter
    for n in 300 930 1470 2010 2590 3270 3450; do
      "${args[@]}" --start "$n" --end "$((n+1))"
      printf -v name '%05d' "$n"
      cp "renders/descent/uhd/$name.png" "renders/chapter/$name.png"
    done
    ;;
  range)
    "${args[@]}" --start "${2:?Start frame}" --end "${3:?End frame exclusive}"
    ;;
  all)
    "${args[@]}"
    python3 cinematic/pace.py --duty .84 python3 cinematic/assemble.py uhd --height 2020 --crf 14 --output last-light-uhd
    ;;
  *) echo 'Choose keys, range START END, or all' >&2; exit 2;;
esac
