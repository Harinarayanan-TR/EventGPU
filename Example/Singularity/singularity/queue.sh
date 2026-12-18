#!/bin/bash
# Transient, user-scoped supervisors. Nothing installed at boot.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
job=${2:-four}
rows=${3:-}
extra=()
if [[ -n "$rows" ]]; then
  if [[ "$job" != four || ( "$rows" != 32 && "$rows" != 64 ) ]]; then echo 'Batch height must be 32 or 64 for the four profile';exit 2;fi
  test -s target/v4/speed/filter.so || { echo 'Build the host filter first';exit 1; }
  extra=(--batch-rows "$rows")
fi
case "$job" in pilot|science|screen|four|eight) ;; *) echo "Unknown profile $job"; exit 2;; esac
dir="renders/singularity/queue/$job"
mkdir -p "$dir"
unit="eventray-$job"
case "${1:-status}" in
 watch|progress)
  exec python3 singularity/dashboard.py "$dir" "--$1"
  ;;
 status)
  systemctl --user show "$unit" -p ActiveState -p SubState -p Result 2>/dev/null || true
  if [[ -e "$dir/progress" ]]; then cat "$dir/progress"; echo; fi
  if [[ -s "$dir/governor.log" ]]; then tail -1 "$dir/governor.log"; fi
  if [[ -s "$dir/proof.log" ]]; then tail -1 "$dir/proof.log"; fi
  if [[ -s "$dir/relief.log" ]]; then tail -1 "$dir/relief.log"; fi
  printf 'Verified group records: '; find "$dir" -maxdepth 1 -name '[0-9]*.json' |wc -l
  df -h . | tail -1
  ;;
 pause) touch "$dir/pause";;
 stop) touch "$dir/stop";;
 start|resume)
  rm -f "$dir/stop" "$dir/pause"
  if systemctl --user is-active --quiet "$unit"; then exit 0; fi
  systemd-run --user --collect --unit="$unit" --working-directory="$PWD" -p Nice=10 -p TimeoutStopSec=120 -p MemoryHigh=4300M -p MemoryMax=4700M "$PWD/singularity/queue.sh" foreground "$job" "$rows"
  ;;
 foreground)
  test -s target/v4/library && test -s renders/singularity/field.f16 || { echo 'Build the v4 library and field first';exit 1; }
  test "$job" = science || test -s renders/singularity/score.wav
  exec 8>renders/singularity/queue/run.lock
  flock -n 8 || { echo 'Another queue is active'; exit 1; }
  exec >>"$dir/run.log" 2>&1
  date
  # Wait at negligible CPU cost, before starting Mesa or the temperature governor.
  if [[ "$job" = four || "$job" = eight ]]; then
   while true; do
    [[ ! -e "$dir/stop" ]] || exit 0
    if [[ -f "$dir/pause" ]]; then
     reason=paused
    elif reason=$(python3 cinematic/render_power.py); then
     break
    fi
    echo "${reason:-Power telemetry unavailable}" > "$dir/progress"
    sleep 5
   done
  fi
  [[ ! -e "$dir/stop" ]] || exit 0
  export OPENBLAS_NUM_THREADS=1
  pace=(--duty .81)
  monitor=()
  if [[ "$job" = four || "$job" = eight ]]; then
   pace=(--adaptive "$dir")
  fi
  if [[ "$job" = four ]]; then
   export MALLOC_ARENA_MAX=2
   monitor=("$dir")
  fi
  python3 cinematic/pace.py "${pace[@]}" python3 -u singularity/produce.py "$job" "${extra[@]}" &
  supervisor=$!
  trap 'kill -TERM "$supervisor" 2>/dev/null || true; wait "$supervisor" || true' TERM INT
  if [[ "$job" = four ]]; then
   /usr/bin/python3 cinematic/thermal_relief.py "$dir" "$supervisor" >>"$dir/relief.log" 2>&1 &
  fi
  sleep 2
  for pid in $(pgrep -P "$supervisor" || true);do
   if grep -q 'singularity/produce.py' "/proc/$pid/cmdline" && ! grep -q 'cinematic/pace.py' "/proc/$pid/cmdline";then
    python3 -u singularity/monitor.py "$pid" "${monitor[@]}" > "$dir/telemetry-$(date +%s).csv" &
   fi
  done
  wait "$supervisor"
  ;;
 *) echo "Usage: $0 start|pause|resume|stop|status|watch|progress|foreground [four|eight|screen|science|pilot]";exit 2;;
esac
