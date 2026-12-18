from testgrid import *
name=sys.argv[1]
w,h=4096,2160
code=shader();param=parameters(95,256)
if name=='v4':
    loc=root/'target/v4'
    lib=c.CDLL(str(loc/(loc/'library').read_text().strip()))
    assert lib.er_start(code.encode()) and lib.er_config(3,131072)
    bind_fields()
    def render():
        p=np.zeros(24,'d');p[:7]=[w,h,*param]
        dest=np.empty((h,w,3),'f')
        assert lib.er_gpu(c.c_void_p(p.ctypes.data),c.c_void_p(dest.ctypes.data))
        return np.rint(np.clip(dest,0,1,out=dest)*65535).astype('uint16')
else:
    g=Grid();bind_fields()
    shape=(16,4) if name=='g16' else (8,8);g.compile(code,shape)
    def render():return g.run(code,w,h,param,rows=128,shape=shape)
a=stats();result=render();b=stats()
t,cpu,engine=[y-x for x,y in zip(a,b)]
digest=hashlib.sha256(result[:,:,:3].tobytes()).hexdigest()
record=dict(frame=95,steps=256,sha256=digest,seconds=t,cpu_cores=cpu/t,gpu_seconds=engine,engine_fraction=engine/t,
            temp_end=int(Path('/sys/class/thermal/thermal_zone5/temp').read_text())/1000,
            peakRSS_KiB=int(Path('/proc/self/status').read_text().split('VmHWM:')[1].split()[0]))
print(name,record)
save(out/f'qc/native-{name}.json',record)
Image.fromarray((result[:,:,:3]>>8).astype('uint8')).resize((960,506),Image.Resampling.LANCZOS).save(out/f'qc/native-{name}.png')
