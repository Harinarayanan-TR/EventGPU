"""Serial shot queue. Re-run to continue. Never invokes a shell."""
from pathlib import Path
import hashlib,json,subprocess,sys,re,shutil,os
os.chdir(Path(__file__).resolve().parents[1])
if len(sys.argv)!=2:sys.exit("Usage: python3 scripts/queue.py shots/proof.json")
jobs=json.loads(Path(sys.argv[1]).read_text())
assert isinstance(jobs,list) and jobs
names=set()
Path('renders').mkdir(exist_ok=True)
for args in jobs:
    if not isinstance(args,list) or len(args)<2 or not all(isinstance(x,str) for x in args):sys.exit('Invalid job')
    kind,name,*flags=args
    if (kind not in ('render','movie') or not re.fullmatch(r'renders/[A-Za-z0-9_-]+\.'+('png' if kind=='render' else 'mp4'),name)
        or name in names or '--resume' in flags):sys.exit('Invalid or duplicate output '+name)
    names.add(name)
for i,args in enumerate(jobs):
    kind,name,*flags=args
    out=Path(name)
    stamp=Path(name+'.done')
    digest=hashlib.sha256(json.dumps(args).encode()).hexdigest()
    if out.exists():
        if stamp.exists() and stamp.read_text()==digest and out.stat().st_size>0:
            print('Verified job settings, skipping',name,flush=True)
            continue
        sys.exit('Existing output, choose another name: '+name)
    if shutil.disk_usage('renders').free<2**31:sys.exit('Below 2 GiB free, queue paused')
    checkpoint=any(Path(name+ext).exists() for ext in ('.tiles','.ehr','.frames'))
    print('Shot',i+1,'of',len(jobs),name,'resume' if checkpoint else 'start',flush=True)
    subprocess.run(['./run.sh',*args]+(['--resume'] if checkpoint else []),check=True)
    if not out.is_file() or not out.stat().st_size:sys.exit('No output')
    stamp.write_text(digest)
