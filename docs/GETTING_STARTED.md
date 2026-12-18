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

## Rendering examples

The [EventRay workstation](../EventRay/) contains the Rust, C++ and GLSL renderer. The optional [EventGPU OpenGL compute grid](GENESIS-II.md) requires NumPy, EGL and an OpenGL implementation with compute shader support.

The [Singularity example](../Example/Singularity/) includes the 7,200-frame sequence configuration and its renderer. The [Star Explosion example](../Example/Star%20Explosion/) includes the shock-breakout model and its shader. Both preserve their production source layout. Their original workflows also require local build products, generated assets and host-specific paths.
