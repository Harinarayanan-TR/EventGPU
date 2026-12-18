"""Build the offline EventExperience data from observer and orchestral events."""
import csv,json,math
from pathlib import Path
root=Path(__file__).resolve().parents[1]
e=root/'evidence/v4'
cfg=json.loads((root/'singularity/edition.json').read_text())
track=list(csv.reader((e/'track.csv').open()))[1:]
notes=list(csv.DictReader((e/'notes.csv').open()))
fired=[(float(row['seconds']),float(row['level']))for row in notes if row['instrument'] in ('timp','drum')]
rows=[];prev=None
for sample,record in enumerate(track[::3]):
    t,r,proper,yaw,pitch,roll,fov,ev,lo,mid,hi=map(float,record)
    energy=min(1,sum(v*.55*math.exp(-4.1*(t-s))for s,v in fired if 0<=t-s<2))
    turn=0 if prev is None else (yaw-prev)*10
    prev=yaw
    # Artistic simulator channels only. They are neither accelerations nor motor commands.
    wind=.46*math.sin(math.pi*t/240)**2
    warm=(.14+.43*math.exp(-((t-80)/42)**2)+.27*math.exp(-((t-209)/20)**2))
    cutoff=min(1,t/7,(240-t)/10)
    fx=[.43*math.tanh(pitch/11),.42*math.tanh(roll/10),.47*math.tanh(turn/4),.37*energy,.61*energy,wind,warm]
    rows.append([round(t,1),round(r,7),round(proper*cfg['mass_solar']*4.92549095e-6/3600,9),round(yaw,4),round(hi,13)]+[round(x*cutoff,4)for x in fx])
keys='s r_M proper_h yaw_deg tidal_stretch_s2 seat_pitch seat_roll seat_yaw vibration bass wind amber'.split()
with (e/'cues.csv').open('w')as f:
    w=csv.writer(f,lineterminator='\n');w.writerow(keys);w.writerows(rows)
cfg=dict(chapters=cfg['chapters'],keys=keys,samples=rows,spin=cfg['spin'],unit='artistic normalized fractions, signed seat channels. Preview only.',plates=['silence','approach','abyss','last-view','crossing','beyond','last-light'])
(e/'experience.js').write_text('const flight='+json.dumps(cfg,separators=(',',':'))+';\n')
assert len(rows)==2401 and all(abs(x)<=1 for row in rows for x in row[5:])
print(len(rows),'cues',len(fired),'scored low-frequency events',max(r[4] for r in rows))
