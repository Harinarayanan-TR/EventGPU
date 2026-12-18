#!/bin/bash
# QA sampling for the final film, the horizon passage and the diagnostic.
set -eu
cd -- "$(dirname -- "$0")/.."
review() {
  ffmpeg -nostdin -xerror -loglevel error -y -threads 2 -filter_threads 1 "${@:1:4}" -vf "$5" -frames:v 1 -q:v 2 "evidence/descent/$6.jpg"
}
for tag in the-last-light last-light-science;do
  stride=150
  if test "$tag" = last-light-science; then stride=30; fi
  review -ss 0 -i "renders/$tag.mp4" "select='not(mod(n,$stride))',scale=342:180,tile=4x6:padding=2" "$tag"
done
review -ss 86.2 -i renders/the-last-light.mp4 'scale=380:200,tile=3x3:padding=2' crossing
review -ss 109.8 -i renders/the-last-light.mp4 'scale=380:200,tile=3x3:padding=2' turn
