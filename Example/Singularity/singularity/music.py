"""'The distance between seconds' for sampled orchestra. Bar = 4 edit seconds."""
from pathlib import Path
import numpy as np, subprocess, csv, json, time
from scipy.io import wavfile
from scipy.signal import resample_poly, oaconvolve, butter, sosfilt
from functools import lru_cache
from fractions import Fraction
root=Path(__file__).resolve().parents[1]
out=root/'renders/singularity'
stems=out/'stems';stems.mkdir(exist_ok=True)
rate=48000
N=rate*240
rng=np.random.default_rng(7731)
notes=[]
base=dict(basses=34,brass=46,cello=50,violin=69,viola=62,horn=50,pizz=57,trem=57,harp=68.9,bell=84.1,drum=35,timp=47,bow=60,cymbal=60)
# Pitch, entrance, lowest bass, two divisi voices, high answer.
harmony={'d':(38,50,57,65),'b':(34,53,58,62),'a':(33,52,57,64),'f':(29,48,57,65),
 'g':(31,50,58,67),'c':(36,52,55,62),'e':(40,50,55,64),'s':(33,50,57,62),
 'x':(33,49,55,64),'h':(39,51,58,65),'n':(38,50,57,64),'l':(34,53,60,64)}
form='ddnssn bbfcgd lcsxab dgbcdd hebsxn fclgsa nnblfc shgexa bfgcsx ddnsnn'.replace(' ','')
assert len(form)==60
def note(bus,name,t,length,key,level,pan,attack=.18,tail=.46):
    if t>236 or level<=0:return
    notes.append((bus,name,max(0,t+rng.uniform(-.023,.023)),length,key,level*rng.uniform(.94,1.06),pan,attack,tail))
def arrange():
    for bar,chord in enumerate(form):
        t=bar*4
        low,md,hi,top=harmony[chord]
        power=np.interp(t,[0,20,30,52,60,83,96,100,112,124,136,154,164,168,180,195,208,216,221,232,236],[.06,.21,.40,.56,.73,.83,1,.26,.18,.52,.62,.36,.10,.16,.38,.74,.87,1.07,.48,.18,.01])
        def add(bus,inst,delay,dur,pitch,v,pan,attack=.18,release=.48):
            note(bus,inst,t+delay,dur,pitch,v*power,pan,attack,release)
        add('strings','basses',-.16,4.77,low,.98,.34,.58,.93)
        if bar%2 or t>=16:add('strings','cello',-.24,4.91,md,.76,.16,.53,.82)
        if bar>=2:
            add('strings','viola',.02,4.65,hi,.46,-.16,.72,.69)
            add('strings','violin',.19,4.49,top,.30,-.57,.73,.65)
        if 24<=t<100 or 116<=t<152 or 176<=t<222:
            # A 3+3+2 figure shared across the stage. Remove the last beat before the turn.
            pulse=[0,1.5,3] if power<.7 else [0,.5,1.5,2,3,3.5]
            for j,off in enumerate(pulse):
                pitch=[md,hi,md,top,hi,md][j]
                add('pulse','pizz',off,1.33,pitch,.90 if off in (0,1.5,3) else .47,.52,.006,.43)
                if power>.62 and off in (0,1.5,3):
                    add('pulse','cello',off-.12,.95,low+12,.61,.07,.16,.35)
            if power>.65:
                add('strings','trem',.01,4.62,hi,.42,-.38,.6,.47)
                add('brass','brass',-.25,4.6,low+12,.64,.27,.68,.67)
                add('brass','horn',.39,4.04,md,.41,-.33,.77,.55)
            if bar%2==1 and t<214:
                add('colors','harp',2.49,2.8,hi+12,.57,-.45,.003,.6)
                add('colors','harp',3.01,2.4,top+12,.48,-.45,.003,.56)
        if t in (24,48,60,72,84,88,92,96,124,136,180,192,200,208,212,216,220):
            add('pulse','drum',0,3.7,31,1.36,0,.004,.46)
            add('pulse','timp',.04,2.68,low+12,.97,.21,.005,.67)
            if power>.72:add('pulse','timp',3,2.,low+12,.56,-.10,.006,.55)
    # Six-note call, suspended second and a descending response. Each return is reharmonized.
    for t,inst,melody,gain,spread in [
      (5,'harp',[69,74,76,69,65,64],.23,1.43),(24,'horn',[53,58,60,57,55,52],.36,1),
      (40,'violin',[67,70,72,69,64,65],.27,1),(56,'horn',[50,55,57,53,52,50],.71,1),
      (72,'violin',[69,74,76,74,70,69],.56,1),(84,'horn',[55,58,62,57,55,52],.69,1),
      (101,'harp',[69,74,76,72,70,69],.26,1.55),(118,'viola',[60,65,67,65,64,62],.47,1.2),
      (138,'horn',[57,53,52,50,53,52],.31,1.2),(165.2,'harp',[74,69,65,64,62,57],.20,1.6),
      (180,'horn',[50,55,58,57,53,52],.51,1),(192,'violin',[65,70,72,69,67,65],.58,1),
      (204,'horn',[53,58,62,60,57,55],.78,1),(206,'violin',[69,74,77,76,74,72],.39,1),
      (220,'harp',[69,74,76,69,65,62],.43,1.32)]:
        for j,(off,dur) in enumerate(zip([0,3,4,6.5,8,10],[3,1,2.5,1.5,2,2])):
            note('colors' if inst=='harp' else 'brass' if inst=='horn' else 'strings',inst,t+off*spread,dur*spread+(.53 if inst!='harp' else 1.8),melody[j],gain*[.78,.81,1,.72,.84,.58][j],-.32,.006 if inst=='harp' else .28,.54)
    for t,v in [(24,.12),(59.8,.24),(99,.34),(137,.15),(180,.19),(219,.4)]:
        note('colors','cymbal',t-3.55,10,60,v,.35,.6,1.4)
    for t in (0,95,147,210):note('colors','bow',t,15,56,.083,-.35,2,2)
    for t,p in [(10,81),(23,86),(104,81),(115,77),(164.8,74),(221,81),(230,74)]:
        note('colors','bell',t,7,p,.064,-.56,.006,.94)
@lru_cache(None)
def sample(inst):
    hz,a=wavfile.read(out/'orchestra'/(inst+'.wav'))
    a=a.astype('f');a-=a.mean(axis=0)
    return hz,a/np.abs(a).max()
@lru_cache(26)
def pitched(inst,key):
    hz,a=sample(inst)
    ratio=Fraction(float(rate/hz*2**((base[inst]-key)/12))).limit_denominator(160)
    return resample_poly(a,ratio.numerator,ratio.denominator,axis=0).astype('f')
def voice(bus):
    a=np.zeros((N,2),'f')
    for b,inst,t,dur,key,v,pan,attack,release in notes:
        if b!=bus:continue
        raw=pitched(inst,key)
        i=round(t*rate);n=min(len(raw),round(dur*rate),N-i)
        u=np.arange(n,dtype='f')/rate
        env=np.minimum(np.minimum(u/attack,(n/rate-u)/release),1)
        env=env*env*(3-2*env)
        env*=v
        a[i:i+n]+=raw[:n]*env[:,None]*np.sqrt(np.array([1-pan,1+pan],'f'))
    return a
def hall(a):
    # Sparse early reflections plus a decaying, low-pass diffuse tail.
    wet=np.empty_like(a)
    for side in range(2):
        t=np.arange(rate*4)/rate
        imp=rng.normal(size=t.size)*np.exp(-t*2.38)*(t>.043)
        imp=sosfilt(butter(2,5400,fs=rate,output='sos'),imp)
        imp*=.48/np.linalg.norm(imp)
        for offset,v in [(26,.16),(38,-.11),(63,.12),(91,.09)]:
            imp[round(rate*(offset+side*3)/1000)]+=v
        wet[:,side]=oaconvolve(.68*a[:,side]+.32*a[:,1-side],imp.astype('f'))[:N]
    return wet
def write24(path,a):
    assert np.all(np.isfinite(a))
    tmp=path.with_suffix('.tmp.wav')
    ff=['ffmpeg','-loglevel','error','-y','-f','f32le','-ar',str(rate),'-ac','2','-i','pipe:0','-c:a','pcm_s24le',tmp]
    subprocess.run(ff,input=memoryview(np.ascontiguousarray(a,dtype='f')).cast('B'),check=True)
    tmp.replace(path)
def mix():
    start=time.monotonic();arrange()
    with (root/'evidence/v4/notes.csv').open('w')as f:
        writer=csv.writer(f,lineterminator='\n');writer.writerow('bus instrument seconds duration midi level pan attack release'.split())
        writer.writerows(sorted(notes,key=lambda row:row[2]))
    print(len(notes),'notes')
    mix=np.zeros((N,2),'f')
    for b in ['strings','pulse','brass','colors']:
        a=voice(b)
        print(b,'peak',abs(a).max(),'rms',np.sqrt(np.mean(a*a)),'seconds',time.monotonic()-start,flush=True)
        write24(stems/(b+'.wav'),a*.16);mix+=a
        del a
    pitched.cache_clear()
    wet=hall(mix)
    write24(stems/'room.wav',wet*.16)
    mix+=wet;del wet
    mix=sosfilt(butter(2,26,fs=rate,btype='highpass',output='sos'),mix,axis=0).astype('f')
    # Slow gain riding preserves attacks and relative dynamics across chapters.
    rms=np.sqrt(np.mean(mix.reshape(240,rate*2)**2,axis=1))
    ctl=np.convolve(np.pad(rms,3,mode='edge'),np.hanning(7)/3,'valid')
    gain=.17/(.12+ctl)**.73
    for i in range(240):
        mix[i*rate:(i+1)*rate]*=np.linspace(gain[i],gain[min(239,i+1)],rate,dtype='f')[:,None]
    mix=.78*np.tanh(1.17*mix)
    mix[:rate*4]*=np.linspace(0.,1.,rate*4,dtype='f')[:,None]
    mix[-rate*10:]*=np.linspace(1.,0.,rate*10,dtype='f')[:,None]**2
    print('master peak',np.abs(mix).max(),'10s rms dB',np.round(10*np.log10(np.mean(mix.reshape(24,-1)**2,axis=1)),1))
    write24(out/'score.wav',mix)
    print('mix seconds',time.monotonic()-start)
if __name__=='__main__':mix()
