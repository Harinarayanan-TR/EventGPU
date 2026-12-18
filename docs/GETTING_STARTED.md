# Getting started with EventGPU

## CPU reference backend

Use Python 3.10 or newer. Run these commands from the repository root.

```sh
./bin/eventgpu info
./bin/eventgpu validate examples/dense.json
./bin/eventgpu --backend reference demo
```

The demo runs sample graphs for addition, dense multiplication with ReLU, and signed byte multiplication.

## Native CPU backend

On Linux x86-64, install GCC with C11 support, glibc, binutils and a POSIX shell. Build the native library from the repository root, then run the same demo and the test suite.

```sh
./tools/build
./bin/eventgpu --backend cpu demo
python3 -B -m unittest discover -s tests -v
```

## Render one frame from each example

These walkthroughs use the checked-in shaders and scene code on Linux x86-64. They produce 640 × 336 previews on a driver with headless EGL and OpenGL 4.3 compute support. The previews use smaller dimensions and fewer samples than the published stills.

### 1. Set up a fresh clone

Install Git, Python 3.10 or later with virtual environment support, Rust, a C++17 compiler, and your system's EGL and OpenGL driver. Install the following packages on Ubuntu with Mesa.

```bash
sudo apt-get install git python3 python3-venv rustc g++ libegl1 libgl1 libegl-mesa0 libgl1-mesa-dri
```

Clone the repository and prepare a virtual environment and output directory. Run the later commands in the same shell.

```bash
git clone https://github.com/Harinarayanan-TR/EventGPU.git
cd EventGPU
python3 -m venv .local/frame-venv
source .local/frame-venv/bin/activate
python -m pip install numpy scipy opencv-python-headless Pillow
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export FRAME_DIR="$PWD/.local/frames"
mkdir -p "$FRAME_DIR"
```

### 2. Render Singularity

The build compiles EventISA and the native graphics bridge. The field generator creates the scene's roughly 109 MiB field cache. The bridge also checks for about 2 GiB of available RAM and at least 4 GiB of free disk space in the example directory.

Run the following from the repository root. The subshell keeps your working directory at the root afterward. The preview uses the camera position at 43 seconds.

```bash
(
  set -e
  cd Example/Singularity
  ./singularity/build.sh
  python singularity/field.py

  PYTHONPATH="$PWD/singularity" python - <<'PY'
import os
from pathlib import Path

import cv2
from core import Bridge, Scene, grade

scene = Scene()
renderer = Bridge()
time_seconds = 43.0
parameters = scene.params(time_seconds, 640, 336, "fine")
pixels = grade(renderer.image(parameters), scene, time_seconds, bits=16)
output = Path(os.environ["FRAME_DIR"]) / "singularity.png"
if not cv2.imwrite(str(output), pixels):
    raise OSError(f"Could not save {output}")
print(output)
PY
)
```

Open `.local/frames/singularity.png`. It is a 16-bit RGB PNG. On later runs you can reuse the build and field cache if the source and field configuration are unchanged. The [Singularity example](../Example/Singularity/) also includes the 7,200-frame sequence configuration.

### 3. Render Star Explosion

Run this from the repository root. It loads the shader directly into EventGPU's compute grid, generates the textures locally, and renders frame 75 at 2.5 seconds. It needs neither the Singularity build nor the post-credit editing pipeline.

```bash
PYTHONPATH="$PWD:$PWD/Example/Star Explosion" python - <<'PY'
import os
from pathlib import Path

from PIL import Image
from eventgpu.grid import Grid
from eventray5.model import bind_fields, parameters, shader

grid = Grid()
bind_fields()
pixels = grid.run(shader(), 640, 336, parameters(75, steps=128))
rgb8 = (pixels[..., :3] >> 8).astype("uint8")
output = Path(os.environ["FRAME_DIR"]) / "star-explosion.png"
Image.fromarray(rgb8).save(output)
print(grid.info)
print(output)
PY
```

Open `.local/frames/star-explosion.png`. It is an 8-bit RGB PNG. See the [Star Explosion source](../Example/Star%20Explosion/) and the [OpenGL compute grid notes](GENESIS-II.md) for details.

If either render fails during EGL initialization or shader compilation, check that your Linux graphics driver exposes desktop OpenGL compute through EGL. If Singularity reports a memory or disk reserve error, free resources and retry.
