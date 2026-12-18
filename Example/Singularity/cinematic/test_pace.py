"""An interrupted controller must not leave a stopped child behind."""
import subprocess,sys,os,tempfile,time
from pathlib import Path
with tempfile.TemporaryDirectory(dir='target') as work:
    flag=Path(work)/'child'
    command=['python3','cinematic/pace.py','--duty','.45']
    subprocess.run(command+['true'],check=True)
    proc=subprocess.Popen(command+[sys.executable,'-c','import sys,os,time;open(sys.argv[1],"w").write(str(os.getpid()));time.sleep(20)',str(flag)])
    for _ in range(100):
        if flag.exists() and flag.stat().st_size:break
        time.sleep(.05)
    child=int(flag.read_text())
    assert os.getpgid(child)==child
    proc.kill()
    proc.wait()
    for _ in range(90):
        path=Path(f'/proc/{child}/stat')
        if not path.exists() or path.read_text().split()[2]=='Z':
            print('After forced controller loss, the synthetic job exited.')
            break
        time.sleep(.05)
    else:raise AssertionError('Synthetic job still alive')
