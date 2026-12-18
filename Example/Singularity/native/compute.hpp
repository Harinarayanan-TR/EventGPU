// Minimal OpenGL and EGL 1.5 runtime declarations. One context per render
// thread.
#include <cstddef>
#include <string>
extern "C" {
void *eglGetPlatformDisplay(unsigned, void *, const intptr_t *);
unsigned eglInitialize(void *, int *, int *);
unsigned eglBindAPI(unsigned);
void *eglCreateContext(void *, void *, void *, const int *);
unsigned eglMakeCurrent(void *, void *, void *, void *);
unsigned eglDestroyContext(void *, void *);
unsigned eglTerminate(void *);
const unsigned char *glGetString(unsigned);
unsigned glCreateShader(unsigned);
void glShaderSource(unsigned, int, const char *const *, const int *);
void glCompileShader(unsigned);
void glGetShaderiv(unsigned, unsigned, int *);
void glGetShaderInfoLog(unsigned, int, int *, char *);
unsigned glCreateProgram();
void glAttachShader(unsigned, unsigned);
void glLinkProgram(unsigned);
void glGetProgramiv(unsigned, unsigned, int *);
void glGetProgramInfoLog(unsigned, int, int *, char *);
void glUseProgram(unsigned);
void glGenBuffers(int, unsigned *);
void glBindBuffer(unsigned, unsigned);
void glBindBufferBase(unsigned, unsigned, unsigned);
void glBufferData(unsigned, ptrdiff_t, const void *, unsigned);
void glGetBufferSubData(unsigned, ptrdiff_t, ptrdiff_t, void *);
void glUniform1f(int, float);
void glUniform1fv(int, int, const float *);
void glUniform1i(int, int);
void glDispatchCompute(unsigned, unsigned, unsigned);
void glMemoryBarrier(unsigned);
unsigned glGetError();
}
struct GPU {
  void *d = nullptr, *ctx = nullptr;
  unsigned buffer = 0;
  size_t capacity = 0, allocated = 0;
  unsigned programs[4][4] = {}, table = 0, counters = 0, missed = 0;
  string kernel;
  int shape = 0, chunk = 65536;
  int sx() const { return (shape & 1) ? 16 : 8; }
  int sy() const { return (shape & 2) ? 4 : 8; }
  ~GPU() {
    if (d) {
      eglMakeCurrent(d, nullptr, nullptr, nullptr);
      if (ctx)
        eglDestroyContext(d, ctx);
      eglTerminate(d);
    }
  }
  bool init(const char *src) {
    d = eglGetPlatformDisplay(0x31dd, nullptr, nullptr);
    if (!d || !eglInitialize(d, nullptr, nullptr) || !eglBindAPI(0x30a2))
      return false;
    // Mesa supports EGL_KHR_no_config_context and surfaceless contexts.
    ctx = eglCreateContext(d, nullptr, nullptr, nullptr);
    if (!ctx || !eglMakeCurrent(d, nullptr, nullptr, ctx))
      return false;
    fprintf(stderr, "EventRay GL: %s / %s\n", glGetString(0x1f01),
            glGetString(0x1f02));
    kernel = src;
    glGenBuffers(1, &buffer);
    glGenBuffers(1, &table);
    glGenBuffers(1, &counters);
    return select(false);
  }
  bool select(int transfer) {
    auto &saved = programs[shape][transfer];
    if (saved) {
      glUseProgram(saved);
      return true;
    }
    auto shader = glCreateShader(0x91b9);
    string preamble = "#version 430\n";
    if (transfer == 3)
      preamble += "#define ER_PACKED\n";
    if (transfer == 2)
      preamble += "#define ER_SPARSE\n";
    if (transfer == 1)
      preamble += "#define ER_TABLE\n";
    preamble += "layout(local_size_x=" + to_string(sx()) +
                ",local_size_y=" + to_string(sy()) + ") in;\n";
    preamble += R"GLSL(
#define OUT(name) out float name
#define atan2 atan
layout(location=0)uniform float p[24];
layout(location=24)uniform int ybase;

#ifdef ER_PACKED
layout(location=25) uniform float exposure;
layout(std430,binding=0)writeonly buffer Frame {uint imageOut[];};
#else
layout(std430,binding=0)writeonly buffer Image {float pixels[];};
#endif
)GLSL";
    const char *footer = R"GLSL(
#ifdef ER_SPARSE
layout(std430,binding=5)readonly buffer Locations {uint ids[];};
#endif
void main(){
#ifdef ER_SPARSE
 int slot=int(gl_WorkGroupID.x*gl_WorkGroupSize.x*gl_WorkGroupSize.y+gl_LocalInvocationIndex);
 if(slot>=ybase)return;
 int point=int(ids[slot]);
 vec3 c=pixel(point%int(p[0]),point/int(p[0]));
 int o=3*slot;
#else
 int x=int(gl_GlobalInvocationID.x),y=int(gl_GlobalInvocationID.y);
 if(x>=int(p[0])||y+ybase>=int(p[1]))return;
 vec3 c=pixel(x,y+ybase);
 int o=3*(x+y*int(p[0]));
#endif
#ifdef ER_PACKED
 c*=exposure;
 c=sqrt(clamp(c*(2.51*c+0.03)/(c*(2.43*c+0.59)+0.14),0.0,1.0));
 uvec3 v=uvec3(c*255.0);
 imageOut[o/3]=0xff000000u|(v.r<<16u)|(v.g<<8u)|v.b;
#else
 pixels[o]=c.r;pixels[o+1]=c.g;pixels[o+2]=c.b;
#endif
}
)GLSL";
    const char *parts[] = {preamble.c_str(), kernel.c_str(), footer};
    glShaderSource(shader, 3, parts, nullptr);
    glCompileShader(shader);
    int ok = 0;
    char log[4096] = {};
    glGetShaderiv(shader, 0x8b81, &ok);
    if (!ok) {
      glGetShaderInfoLog(shader, sizeof(log), nullptr, log);
      fprintf(stderr, "%s\n", log);
      return false;
    }
    auto prog = glCreateProgram();
    glAttachShader(prog, shader);
    glLinkProgram(prog);
    glGetProgramiv(prog, 0x8b82, &ok);
    if (!ok) {
      glGetProgramInfoLog(prog, sizeof(log), nullptr, log);
      fprintf(stderr, "%s\n", log);
      return false;
    }
    glUseProgram(prog);
    saved = prog;
    return glGetError() == 0;
  }
};
static thread_local GPU gpu;
extern "C" int er_start(const char *source) { return gpu.init(source); }
extern "C" int er_config(int shape, int chunk) {
  if (shape < 0 || shape > 3 || chunk < 32768 || chunk > 1048576)
    return 0;
  gpu.shape = shape;
  gpu.chunk = chunk;
  return gpu.select(false);
}
static int dispatch(const double *params, float *dst, int op, int first,
                    int count, float delta) {
  if (!gpu.buffer)
    return 0;
  if (!gpu.select(op != 0))
    return 0;
  if (op) {
    size_t needed = size_t(params[0]) * size_t(params[1]) * 160;
    if (needed > (126u << 20))
      return 0;
    glBindBuffer(0x90d2, gpu.table);
    if (needed > gpu.allocated) {
      glBufferData(0x90d2, needed, nullptr, 0x88e8);
      if (glGetError())
        return 0;
      gpu.allocated = needed;
    }
    glBindBufferBase(0x90d2, 1, gpu.table);
    if (op == 1) {
      gpu.missed = 0;
      glBindBuffer(0x90d2, gpu.counters);
      glBufferData(0x90d2, 4, &gpu.missed, 0x88e8);
      glBindBufferBase(0x90d2, 6, gpu.counters);
    }
    glUniform1i(25, op);
    glUniform1f(26, delta);
  }
  glBindBuffer(0x90d2, gpu.buffer);
  float settings[24];
  copy(params, params + 24, settings);
  glUniform1fv(0, 24, settings);
  int w = params[0], h = count;
  // Bound individual dispatches and scratch memory even at UHD.
  int band = max(8, min((h + 7) / 8 * 8, (gpu.chunk / w) / 8 * 8));
  size_t size = w * band * 3 * sizeof(float);
  if (gpu.capacity < size) {
    glBufferData(0x90d2, size, nullptr, 0x88e1);
    if (glGetError())
      return 0;
    gpu.capacity = size;
    glBindBufferBase(0x90d2, 0, gpu.buffer);
  }
  for (int y = 0; y < h; y += band) {
    int rows = min(h - y, band);
    glUniform1i(24, y + first);
    glDispatchCompute((w + gpu.sx() - 1) / gpu.sx(),
                      (rows + gpu.sy() - 1) / gpu.sy(), 1);
    glMemoryBarrier(op == 1 ? 0x2200 : 0x200);
    glGetBufferSubData(0x90d2, 0, rows * w * 3 * sizeof(float),
                       dst + y * w * 3);
    if (glGetError())
      return 0;
  }
  if (op == 1) {
    glBindBuffer(0x90d2, gpu.counters);
    glGetBufferSubData(0x90d2, 0, 4, &gpu.missed);
    if (glGetError())
      return 0;
  }
  return 1;
}
extern "C" unsigned er_overflow() { return gpu.missed; }
extern "C" int er_gpu(const double *params, float *dst) {
  return dispatch(params, dst, 0, 0, int(params[1]), 0);
}
extern "C" int er_cached(const double *params, float *dst, int op,
                         float delta) {
  return dispatch(params, dst, op, 0, int(params[1]), delta);
}
extern "C" int er_strip(const double *params, float *dst, int first,
                        int count) {
  if (first < 0 || count <= 0 || first + count > int(params[1]) || first % 8 ||
      ((count % 8) && first + count < int(params[1])))
    return 0;
  return dispatch(params, dst, 0, first, count, 0);
}
// EventScale and EventFrame share the same direction transform. Input/output
// are display-referred BGRA8. Keep these bindings separate from HDR ray data.
extern "C" int er_scale(const char *source, const float *a,
                        const uint32_t *input, const uint32_t *history,
                        uint32_t *out) {
  const bool quad = a[4] == 4;
  static thread_local unsigned programs[2] = {}, buffers[3] = {};
  auto &program = programs[quad];
  static thread_local size_t lastSize = 0;
  if (!gpu.buffer)
    return 0;
  if (!program) {
    auto shader = glCreateShader(0x91b9);
    glShaderSource(shader, 1, &source, nullptr);
    glCompileShader(shader);
    int ok = 0;
    char log[4096] = {};
    glGetShaderiv(shader, 0x8b81, &ok);
    if (!ok) {
      glGetShaderInfoLog(shader, sizeof(log), nullptr, log);
      fprintf(stderr, "%s\n", log);
      return 0;
    }
    unsigned p = glCreateProgram();
    glAttachShader(p, shader);
    glLinkProgram(p);
    glGetProgramiv(p, 0x8b82, &ok);
    if (!ok) {
      glGetProgramInfoLog(p, sizeof(log), nullptr, log);
      fprintf(stderr, "%s\n", log);
      return 0;
    }
    program = p;
    if (!buffers[0])
      glGenBuffers(3, buffers);
  }
  glUseProgram(program);
  glUniform1fv(0, 16, a);
  int w = int(a[2]), h = int(a[3]);
  const size_t bytes = w * h * 4;
  for (int i = 0; i < 3; i++) {
    glBindBuffer(0x90d2, buffers[i]);
    if (i == 0)
      glBufferData(0x90d2, int(a[0]) * int(a[1]) * 4, input, 0x88e0);
    if (i == 1)
      glBufferData(0x90d2, history ? bytes : 4, history, 0x88e0);
    if (i == 2 && lastSize != bytes) {
      glBufferData(0x90d2, bytes, nullptr, 0x88e1);
      lastSize = bytes;
    }
    glBindBufferBase(0x90d2, i + 2, buffers[i]);
  }
  if (glGetError())
    return 0;
  if (quad) {
    w = w / 4 + 1;
    h = h / 4 + 1;
  }
  glDispatchCompute((w + 15) / 16, (h + 7) / 8, 1);
  glMemoryBarrier(0x200);
  glGetBufferSubData(0x90d2, 0, bytes, out);
  return glGetError() == 0;
}

extern "C" int er_sparse(const double *settings, const uint32_t *ids, int count,
                         float *out) {
  if (!gpu.buffer || !gpu.select(2))
    return 0;
  static thread_local unsigned loc = 0;
  if (!loc)
    glGenBuffers(1, &loc);
  float block[24];
  copy(settings, settings + 24, block);
  glUniform1fv(0, 24, block);
  const int group = gpu.sx() * gpu.sy();
  for (int offset = 0; offset < count; offset += gpu.chunk) {
    int n = min(count - offset, gpu.chunk);
    glBindBuffer(0x90d2, loc);
    glBufferData(0x90d2, n * 4, ids + offset, 0x88e0);
    glBindBufferBase(0x90d2, 5, loc);
    glBindBuffer(0x90d2, gpu.buffer);
    if (gpu.capacity < size_t(n) * 12) {
      glBufferData(0x90d2, n * 12, nullptr, 0x88e1);
      if (glGetError())
        return 0;
      gpu.capacity = n * 12;
    }
    glBindBufferBase(0x90d2, 0, gpu.buffer);
    glUniform1i(24, n);
    glDispatchCompute((n + group - 1) / group, 1, 1);
    glMemoryBarrier(0x200);
    glGetBufferSubData(0x90d2, 0, n * 12, out + offset * 3);
    if (glGetError())
      return 0;
  }
  return 1;
}
extern "C" void er_selected_cpu(const double *settings, const uint32_t *ids,
                                int count, float *out) {
  p = settings;
  int w = settings[0];
  for (int i = 0; i < count; i++) {
    auto c = pixel(ids[i] % w, ids[i] / w);
    out[3 * i] = c.x;
    out[3 * i + 1] = c.y;
    out[3 * i + 2] = c.z;
  }
}

// Copy only complete, validated snapshots. Never expose a mapped buffer
// across GL dispatches or persist driver object names.
extern "C" int er_table_io(float *blob, int pixels, int upload,
                           unsigned misses) {
  if (!gpu.table || pixels < 1 || pixels > 819200)
    return 0;
  size_t bytes = size_t(pixels) * 160;
  glBindBuffer(0x90d2, gpu.table);
  if (upload) {
    glBufferData(0x90d2, bytes, blob, 0x88e8);
    if (glGetError())
      return 0;
    gpu.allocated = bytes;
    gpu.missed = misses;
    glBindBuffer(0x90d2, gpu.counters);
    glBufferData(0x90d2, 4, &gpu.missed, 0x88e8);
    glBindBufferBase(0x90d2, 6, gpu.counters);
  } else {
    if (bytes > gpu.allocated)
      return 0;
    glGetBufferSubData(0x90d2, 0, bytes, blob);
  }
  return glGetError() == 0;
}
extern "C" void er_evict() {
  if (!gpu.table || !gpu.allocated)
    return;
  glBindBuffer(0x90d2, gpu.table);
  glBufferData(0x90d2, 16, nullptr, 0x88e8);
  gpu.allocated = 0;
}
extern "C" unsigned er_device() {
  unsigned h = 2166136261u;
  for (auto name : {0x1f01, 0x1f02}) {
    auto s = glGetString(name);
    if (!s)
      return 0;
    while (*s)
      h = (h ^ *s++) * 16777619u;
  }
  return h;
}

// Direct GARGANTUA moving preview. Pack filmic color in the ray invocation,
// so the driver reads four display bytes per pixel instead of twelve HDR bytes.
extern "C" int er_packed(const double *p, float exposure, uint32_t *out) {
  if (!gpu.buffer || p[15] != 4 || p[19] != 1 || !gpu.select(3))
    return 0;
  int w = p[0], h = p[1], rows = max(8, (gpu.chunk / w) / 8 * 8);
  float block[24];
  copy(p, p + 24, block);
  glUniform1fv(0, 24, block);
  glUniform1f(25, exposure);
  glBindBuffer(0x90d2, gpu.buffer);
  size_t bytes = size_t(min(h, rows)) * w * 4;
  if (gpu.capacity < bytes) {
    glBufferData(0x90d2, bytes, nullptr, 0x88e1);
    if (glGetError())
      return 0;
    gpu.capacity = bytes;
  }
  glBindBufferBase(0x90d2, 0, gpu.buffer);
  for (int first = 0; first < h; first += rows) {
    int n = min(rows, h - first);
    glUniform1i(24, first);
    glDispatchCompute((w + gpu.sx() - 1) / gpu.sx(),
                      (n + gpu.sy() - 1) / gpu.sy(), 1);
    glMemoryBarrier(0x200);
    glGetBufferSubData(0x90d2, 0, 4 * w * n, out + w * first);
    if (glGetError())
      return 0;
  }
  return 1;
}
