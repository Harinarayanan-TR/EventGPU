#!/bin/bash
set -eu
cd -- "$(dirname -- "$0")"
mkdir -p renders
case "${1:-}" in
    experience)
        exec xdg-open "$PWD/EventExperience.html"
        ;;
    singularity-film)
        file=renders/singularity/screen.mp4
        if ! test -s "$file"; then file=renders/singularity/pilot.mp4; fi
        exec ffplay -v error -autoexit -window_title "The Last Light · Singularity Edition" "$file"
        ;;
    queue)
        shift; exec singularity/queue.sh "$@"
        ;;
    eventisa)
        exec singularity/build.sh
        ;;
    singularity|probe|tune4)
        case "$1" in
          singularity) tool=studio ;;
          probe) tool=lab ;;
          tune4) tool=tune ;;
        esac
        if ! test -s target/v4/library || ! test -s "target/v4/$(cat target/v4/library)"; then singularity/build.sh; fi
        export OPENBLAS_NUM_THREADS=1
        if ! test -s renders/singularity/field.f16; then python3 singularity/field.py; fi
        shift; exec python3 singularity/"$tool".py "$@"
        ;;
    last-light)
        exec xdg-open "$PWD/Last-Light.html"
        ;;
    film)
        exec ffplay -v error -autoexit -window_title "Event Horizon · The Last Light" renders/the-last-light.mp4
        ;;
esac
if [ ! -x target/release/event-horizon ]; then
    cargo build --release
fi
exec target/release/event-horizon "$@"
