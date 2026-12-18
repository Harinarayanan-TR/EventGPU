import ctypes as c
s=c.CDLL('libSDL2-2.0.so.0')
s.SDL_Init(32)
s.SDL_CreateWindow.restype=c.c_void_p
w=c.c_void_p(s.SDL_CreateWindow(b'EventRay probe',0,0,64,64,10))
s.SDL_GL_CreateContext.restype=c.c_void_p
ctx=s.SDL_GL_CreateContext(w)
g=c.CDLL('libGL.so.1')
g.glGetString.restype=c.c_char_p
for k in (7936,7937,7938,35724):print(g.glGetString(k))
extensions=g.glGetString(7939) or b''
for ext in [b'GL_ARB_compute_shader',b'GL_ARB_gl_spirv',b'GL_ARB_buffer_storage',b'GL_ARB_gpu_shader_fp64',b'GL_ARB_timer_query']:
    print(ext.decode(),ext in extensions.split())
s.SDL_Quit()
cl=c.CDLL('libOpenCL.so.1')
n=c.c_uint()
print('CL platform query',cl.clGetPlatformIDs(0,None,c.byref(n)),n.value)
v=c.CDLL('libvulkan.so.1')
a=c.c_uint()
v.vkEnumerateInstanceVersion(c.byref(a))
print('Vulkan loader',a.value>>22,(a.value>>12)&1023,a.value&4095)
class InstanceCreateInfo(c.Structure):
    _fields_=[('tag',c.c_uint),('next',c.c_void_p),('flags',c.c_uint),
              ('app',c.c_void_p),('layers',c.c_uint),('names',c.c_void_p),
              ('count',c.c_uint),('extensions',c.c_void_p)]
instance=c.c_void_p()
if v.vkCreateInstance(c.byref(InstanceCreateInfo(1)),None,c.byref(instance))==0:
    count=c.c_uint()
    v.vkEnumeratePhysicalDevices(instance,c.byref(count),None)
    devices=(c.c_void_p*count.value)()
    v.vkEnumeratePhysicalDevices(instance,c.byref(count),devices)
    class Type(c.Structure):
        _fields_=[('flags',c.c_uint),('index',c.c_uint)]
    class Heap(c.Structure):
        _fields_=[('size',c.c_uint64),('flags',c.c_uint)]
    class Memory(c.Structure):
        _fields_=[('n',c.c_uint),('types',Type*32),('m',c.c_uint),('heaps',Heap*16)]
    for device in devices:
        buf=c.create_string_buffer(8192)
        v.vkGetPhysicalDeviceProperties(c.c_void_p(device),buf)
        api=int.from_bytes(buf[:4],'little')
        print("Vulkan device",buf[20:276].split(b'\x00')[0].decode(),api>>22,(api>>12)&1023,api&4095)
        mem=Memory()
        v.vkGetPhysicalDeviceMemoryProperties(c.c_void_p(device),c.byref(mem))
        print("Heap MiB and flags",[(v.size//1048576,v.flags)for v in mem.heaps[:mem.m]],"type flags",[(t.index,hex(t.flags))for t in mem.types[:mem.n]])
    v.vkDestroyInstance(instance,None)
