#!/bin/bash
# Run after inventory.py and a local commit. Do not replace the preserved archive.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
rev=$(git rev-parse --short HEAD)
out="renders/EventRay-4-Linux-$rev.tar"
test ! -e "$out"
git diff --quiet HEAD -- src singularity native cinematic scripts Cargo.toml Cargo.lock run.sh EventExperience.html SINGULARITY_MANIFEST.json
test -s target/release/event-horizon
stage=$(mktemp -d target/v4-release.XXXXXXXX)
dest="$stage/EventRay"
mkdir -p "$dest/target/release" "$dest/target/v4" "$dest/renders"
git archive HEAD |tar -xf - -C "$dest"
git rev-parse HEAD >"$dest/REVISION"
strip -o "$dest/target/release/event-horizon" target/release/event-horizon
cp -p target/v4/{library,thermal.eisa,flight.glsl,raw.glsl,thermal.glsl,planck.bin} "target/v4/$(cat target/v4/library)" "$dest/target/v4"
python3 - "$dest" <<'PY'
import json,sys,os
from pathlib import Path
d=Path(sys.argv[1])
for f in [*json.load(open('SINGULARITY_MANIFEST.json'))['assets'],'renders/the-last-light.mp4','renders/last-light-science.mp4']:
    if not f.startswith('renders/'):continue
    path=d/f
    path.parent.mkdir(parents=True,exist_ok=True)
    os.link(f,path)
PY
(
cd "$dest"
find . -type f ! -name SHA256SUMS -print0 |sort -z|xargs -0 sha256sum >SHA256SUMS
./run.sh --help |sed -n '1,2p'
)
tar -C "$stage" -cf "$out.part" EventRay
# Verify the actual tar payload against the included checksum list without a second extraction.
python3 - "$out.part" <<'PY'
import tarfile,hashlib,sys
with tarfile.open(sys.argv[1],'r:') as t:
    entries=t.extractfile('EventRay/SHA256SUMS').read().decode().splitlines()
    for line in entries:
        h,path=line.split('  ./',1)
        with t.extractfile('EventRay/'+path) as f:
            d=hashlib.sha256()
            while b:=f.read(1048576):d.update(b)
            assert d.hexdigest()==h,path
print('verified archive payload',len(entries),'entries')
PY
mv "$out.part" "$out"
sha256sum "$out" > "$out.sha256"
cat "$out.sha256"
# Remove only this temporary staging directory and its own hard links.
python3 - "$stage" <<'PYEND'
import shutil,sys
from pathlib import Path
d=Path(sys.argv[1])
assert d.parent==Path('target') and d.name.startswith('v4-release.')
shutil.rmtree(d)
PYEND
