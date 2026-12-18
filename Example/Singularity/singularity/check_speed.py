"""Verify safe version transitions and compare the SIMD stage with the reference."""
import argparse,copy,tempfile
from produce import install_manifest,Scene,Safety,OUT,Path,np,grade,json
from speed import FastMaster

def migration():
    job=OUT/'queue/four'
    path=job/'original-manifest.json'
    if not path.exists():path=job/'manifest.json'
    old=json.loads(path.read_bytes())
    new=copy.deepcopy(old)
    new['hashes']['produce.py']='new'
    new['host_filter']={'rows':32,'sha256':{'filter.so':'example'}}
    with tempfile.TemporaryDirectory() as tmp:
        log=Path(tmp)/'manifest.json';log.write_bytes(path.read_bytes())
        for key in ['samples','fps','bits','shape','mode','size','backend','group']:
            bad=copy.deepcopy(new);bad[key]=None
            try:install_manifest(log,bad)
            except SystemExit:pass
            else:raise AssertionError('accepted a settings change')
        bad=copy.deepcopy(new);bad['hashes']['flight.glsl']='modified'
        try:install_manifest(log,bad)
        except SystemExit:pass
        else:raise AssertionError('accepted a source change')
        assert json.loads(log.read_text())==old
        install_manifest(log,new);install_manifest(log,new)
        assert json.loads((Path(tmp)/'original-manifest.json').read_text())==old
        bad=copy.deepcopy(new);bad['host_filter']['sha256']['filter.so']='different'
        try:install_manifest(log,bad)
        except SystemExit:pass
        else:raise AssertionError('accepted an unverified new library')
        print('PASS settings, retained original and locked binary')

class Host:
    class Library:
        def er_config(self,*a):return 1
    guard=Safety()
    pose=True
    cpu=False
    lib=Library()

def arithmetic():
    f=FastMaster(Host(),3,32)
    rng=np.random.default_rng(405)
    scene=Scene()
    buf=np.empty_like(f.image)
    for k in range(1,5):
        rng.random(size=buf.shape,dtype=np.float32,out=buf)
        from core import ptr
        assert f.library.combine(ptr(f.image),ptr(buf),buf.size,k)
        if k==1:ref=buf.copy()
        else:ref+=(buf-ref)/k
        assert np.array_equal(f.image,ref)
    for t in [5.8,165.23333333333332,238.5]:
        f.image[:]=ref
        got=f.grade(scene,t)
        expect=grade(ref.copy(),scene,t,False,16)
        assert np.array_equal(got,expect)
        print('PASS 4K synthetic 16-bit grade',t)
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--full',action='store_true')
    opts=ap.parse_args()
    migration()
    if opts.full:arithmetic()
