#!/bin/bash
# Assemble from the current committed tree. Select explicit finished media.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
cargo build --release
git diff --quiet HEAD -- src native build.rs Cargo.lock Cargo.toml cinematic scripts run.sh Gallery.html Last-Light.html RENDER_MANIFEST
out="renders/Event-Horizon-Blackwell-Linux.tar.gz"
if test -e "$out"; then echo "Keep existing archive. Choose a new name for a new release."; exit 2; fi
stage="$(mktemp -d target/dist.XXXXXXXX)"
dest=$stage/event-horizon
mkdir -p "$dest"/{target/release,renders}
git archive HEAD |tar -xf - -C "$dest"
git rev-parse HEAD >"$dest/REVISION"
strip -o "$dest/target/release/event-horizon" target/release/event-horizon
cp -a baseline "$dest"
cp renders/{blackwell-8k.png,blackwell-1080.png,blackwell-4k.png,eclipse-4k.png,blackwell.mp4,blackwell-frame.mp4,eclipse-pq.mp4} "$dest/renders"
cp renders/{the-last-light.mp4,last-light-preview.mp4,last-light-science.mp4,last-light.wav,last-light-8k.png} "$dest/renders/"
mkdir "$dest/renders/chapter"
cp renders/chapter/{00300,00930,01470,02010,02590,03270,03450}.png "$dest/renders/chapter"
cinematic/build.sh
cp target/journey.so "$dest/target/"
(
cd "$dest"
find . -type f ! -name SHA256SUMS -print0 |sort -z|xargs -0 sha256sum >SHA256SUMS
sha256sum --quiet -c SHA256SUMS
./run.sh --help |sed -n '1,3p'
)
tar -C "$stage" -cf - event-horizon |gzip -1 >"$out.part"
gzip -t "$out.part"
mv "$out.part" "$out"
sha256sum "$out" >"$out.sha256"
echo "Built $out from $stage"
