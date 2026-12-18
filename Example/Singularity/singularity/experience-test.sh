#!/bin/bash
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
profile="$(mktemp -d "$PWD/target/v4-browser.XXXXXXXX")"
url="$(python3 -c 'from pathlib import Path;print(Path("EventExperience.html").resolve().as_uri())')"
timeout 100s nice -n 18 firefox --headless --no-remote --profile "$profile" --screenshot "$PWD/target/v4-view.png" --window-size 1440,1040 "$url"
test -s target/v4-view.png
