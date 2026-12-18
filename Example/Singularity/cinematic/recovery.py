"""Exercise damaged and missing checkpoints in a fresh synthetic queue."""
from observer import ROOT
import json,subprocess,sys,secrets
name='recovery-'+secrets.token_hex(4)
folder=ROOT/'renders/descent'/name
def run(extra=(),ok=True):
    cmd=[sys.executable,'cinematic/production.py',name,'--height','80','--end','3','--linear',*extra]
    result=subprocess.run(cmd,capture_output=True,text=True,cwd=ROOT)
    print(result.stdout,result.stderr)
    assert (result.returncode==0)==ok
    return result.stdout
assert 'remaining 3 of' in run()
assert 'remaining 0 of' in run()
before=[(f,f.read_bytes()) for f in folder.iterdir() if f.suffix in ('.pfm','.png','.crc')]
(folder/'00000.png').write_bytes(b'bad')
(folder/'00001.pfm').write_bytes(b'bad')
(folder/'00002.crc').write_bytes(b'{}')
assert 'remaining 3 of' in run()
assert all(f.read_bytes()==original for f,original in before)
run(['--samples','2'],ok=False)
print('Damaged PNG, PFM, CRC recovered, byte match, changed settings rejected.')
