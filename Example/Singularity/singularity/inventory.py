"""Hash only finished deliveries. Never include the live spool in an archive."""
from pathlib import Path
import hashlib,sys,subprocess,json
root=Path(__file__).resolve().parents[1]
out=root/'renders/singularity'
def sha(path):
    h=hashlib.sha256()
    with path.open('rb')as file:
        while b:=file.read(1024**2):h.update(b)
    return h.hexdigest()
def add(path):
    assert path.is_file()
    key=str(path.relative_to(root));item={'bytes':path.stat().st_size,'sha256':sha(path)}
    if path.suffix in ['.mp4','.flac','.wav','.png']:
        item['streams']=json.loads(subprocess.check_output(['ffprobe','-loglevel','error','-of','json','-show_entries','stream=codec_name,width,height,nb_frames,pix_fmt,avg_frame_rate,channels,duration,sample_rate,bits_per_raw_sample',path]))['streams']
    assets[key]=item
assets={};jobs={}
for profile in ['pilot','screen','science','four','eight']:
    job=out/'queue'/profile;stamp=job/'completed.json'
    file=out/(profile+'.mp4')
    if stamp.exists() and file.is_file():
        info=json.loads(stamp.read_bytes());add(file)
        assert info['sha256']==assets[str(file.relative_to(root))]['sha256']
        jobs[profile]=dict(output=info,settings=json.loads((job/'manifest.json').read_bytes()))
    elif job.exists():jobs[profile]={'state':'no verified final file at snapshot','groups':len(list(job.glob('[0-9]*.mp4')))}
for name in ['score.wav','surround.flac','field.json','field.f16','tuning.json']:add(out/name)
for path in sorted((out/'plates').iterdir()):
    if '.part' not in path.name and path.suffix in ('.json','.png','.f16'):add(path)
for name in ['EventExperience.html','singularity/edition.json','singularity/samples.json','evidence/v4/cues.csv','evidence/v4/track.csv','evidence/v4/experience.js','evidence/v4/notes.csv']:add(root/name)
for path in sorted((out/'stems').glob('*.wav')):add(path)
for path in sorted((out/'orchestra').iterdir()):add(path)
assert 'output' in jobs['pilot']
for plate in (out/'plates').glob('*.json'):
    obj=json.loads(plate.read_bytes())
    assert assets[str(plate.with_suffix('.png').relative_to(root))]['sha256']==obj['sha']
manifest=root/'SINGULARITY_MANIFEST.json'
tmp=manifest.with_suffix('.part')
tmp.write_text(json.dumps(dict(jobs=jobs,assets=assets,base='4e184f3',clock='seconds from cut in, 240 seconds',pilot='First pass at be82e1e, remuxed with final score. Latest track describes revised camera.',screen='Extra samples in [50,106) and [214,231).',linear='approach-linear.f16 is 2160 rows by 4096 pixels of RGB little-endian IEEE binary16'),indent=2)+'\n')
tmp.replace(manifest)
print('Verified',len(assets),'files',sum(item['bytes'] for item in assets.values()),'bytes')
