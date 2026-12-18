#!/bin/bash
# Continue a verified 30 fps preview with diagnostic and master passes, one at a time.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
queue=renders/singularity/queue
mkdir -p "$queue"
case "${1:-status}" in
 start)
  if systemctl --user is-active --quiet eventray-next; then echo 'Sequence already active'; exit 0; fi
  rm -f "$queue/cancel-next"
  exec systemd-run --user --collect --unit=eventray-next --working-directory="$PWD" -p Nice=10 -p MemoryHigh=3900M -p MemoryMax=4500M "$PWD/singularity/sequence.sh" worker ;;
 stop)
  touch "$queue/cancel-next"
  echo 'Follow-up stages cancelled. Stop any active job separately with ./run.sh queue stop PROFILE.'
  exit 0;;
 status)
  systemctl --user show eventray-next -p ActiveState -p SubState -p Result
  tail -5 "$queue/sequence.log" 2>/dev/null || true
  exit 0;;
 worker) ;;
 *) exit 2;;
esac
exec >>"$queue/sequence.log" 2>&1
export OPENBLAS_NUM_THREADS=1
check(){
 if test -f "$queue/cancel-next" || test -f "$queue/$1/stop"; then echo 'Cancel requested';exit 0;fi
}
power(){
 if [[ "$1" = four ]]; then
  until python3 cinematic/render_power.py; do check "$1";sleep 10;done
  return
 fi
 while [[ "$(cat /sys/class/power_supply/ADP*/online 2>/dev/null || true)" != 1 ]]; do check "$1";sleep 20;done
}
wait_for_job(){
 echo "Waiting for $1"
 while systemctl --user is-active --quiet "eventray-$1";do check "$1"; sleep 20; done
 check "$1"
 test -s "$queue/$1/completed.json" && test -s "renders/singularity/$1.mp4" || { echo "Incomplete job $1. Resume that job before restarting the sequence."; exit 1; }
 python3 cinematic/pace.py --duty .7 python3 singularity/review.py "$1"
}
date
wait_for_job screen
check science;power science
singularity/queue.sh start science
wait_for_job science
check four;power four
python3 cinematic/pace.py --duty .65 python3 singularity/preflight.py four
check four;power four
singularity/queue.sh start four
echo 'Native 4K service launched'
