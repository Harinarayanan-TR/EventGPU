"""Fetch only documented CC0 recordings. Check against the pinned git tree."""
from pathlib import Path
import hashlib,json,subprocess,urllib.parse
here=Path(__file__).resolve().parent
dst=here.parent/'renders/singularity/orchestra'
dst.mkdir(exist_ok=True,parents=True)
lock=here/'samples.json'
if not lock.exists():
    tree=json.loads((here.parent/'target/vsco.json').read_text())
    starts={'horn':'Brass/F Horn/sus/MOHorn_sus_D2_v1_1','brass':'Brass/Tenor Trombone/sus/tenortbn_sus_A#1_v1_1',
      'cello':'Strings/Cello Section/susvib/susvib_D2_v1_1','basses':'Strings/Solo Contrabass/SusVib/BKCtbss_SusVib_A#0_v1_rr1',
      'violin':'Strings/Violin Section/susVib/VlnEns_susVib_A3_v1','viola':'Strings/Viola Section/susvib/ViolaEns_susvib_D3_v1_1',
      'harp':'Strings/Harp/KSHarp_A4_mf','pizz':'Strings/Cello Section/pizzT/pizzT_A2_v1_RR1',
      'trem':'Strings/Cello Section/trem/trem_A2_v1_1','timp':'Percussion/Timpani/Timpani2_Hit_v1_rr1_Sum',
      'drum':'Percussion/BDrumNewhit_v5_rr1_Sum','cymbal':'Percussion/susCymb1-cresc-Median_v1',
      'bell':'Percussion/Glock/glock_medium_C5','bow':'Percussion/susCymb1-bow-1','LICENSE':'LICENSE'}
    records={k:next(e for e in tree['tree'] if e['path']==v+('.wav' if k!='LICENSE' else '')) for k,v in starts.items()}
    lock.write_text(json.dumps(dict(revision=tree['sha'],files=records),indent=2))
data=json.loads(lock.read_text())
for name,row in data['files'].items():
    dest=dst/(name+('.wav' if name!='LICENSE' else ''))
    if not dest.exists():
        tmp=dest.with_suffix('.part')
        url='https://raw.githubusercontent.com/sgossner/VSCO-2-CE/'+data['revision']+'/'+urllib.parse.quote(row['path'])
        subprocess.run(['curl','--retry','3','-fsSL','--max-time','55',url,'-o',tmp],check=True)
    else:tmp=dest
    raw=tmp.read_bytes()
    if hashlib.sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()!=row['sha']:raise ValueError(name)
    if tmp!=dest:tmp.replace(dest)
    print(name,len(raw),flush=True)
