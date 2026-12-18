"""Glass, pressure and a receding fifth. Deterministic original stereo score."""
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
from pathlib import Path
import numpy as np
from scipy import signal
from scipy.io import wavfile
import time
from backend import Guard
start=time.monotonic()
guard=Guard()
guard.memory(640<<20)
rate=48000
n=120*rate
rng=np.random.default_rng(53371)
dry=np.zeros((2,n),np.float32)
def note(at,span,midi,level,pan=0.,attack=2.,tail=4.,timbre='veil'):
    guard.poll()
    k=round(at*rate)
    t=np.arange(min(round(span*rate),n-k))/rate
    f=440*2**((midi-69)/12)
    env=np.sin(np.minimum(t/attack,1)*np.pi/2)**2*np.sin(np.clip((span-t)/tail,0,1)*np.pi/2)**2
    angle=(1+pan)*np.pi/4
    if timbre=='pulse':
        phase=2*np.pi*f*(t-.028*np.exp(-17*t))
        v=np.sin(phase)+.38*np.sin(phase*2)+.095*np.sin(phase*3)
        env*=np.exp(-2.5*t)
    elif timbre=='glass':
        v=sum(amp*np.sin(t*2*np.pi*f*part)*np.exp(-damp*t) for part,amp,damp in
              [(1,1,.31),(2.013,.31,.67),(3.962,.17,.91),(5.36,.09,1.1)])
    else:
        v=np.zeros_like(t)
        for h,gain in [(1,1),(2,.38),(3,.2),(4.002,.062),(6,.028)]:
            phase=t*2*np.pi*f*h+rng.uniform(0,6.28)
            phase+=.52*np.sin(t*rng.uniform(.47,1.6)+h)
            v+=gain*np.sin(phase)*(.88+.12*np.sin(t*.71+h))
    v*=env*level
    dry[0,k:k+len(t)]+=np.cos(angle)*v
    dry[1,k:k+len(t)]+=np.sin(angle)*v
# Long overlapping chords. The second octave opens only during the look back.
for at,span,pitch,amp in [(0,28,[29,48,55,62],.66),(19,24,[26,45,53,60],.77),
        (33,23,[27,46,53,62,67],.83),(47,22,[24,43,50,55,63],.87),
        (59,24,[31,50,58,65,69],.57),(72,29,[29,48,55,62,64,72],.76),
        (91,20,[25,44,55,60,65],.85),(101,17,[24,43,50,56,63],1.),
        (110,10,[29,48,55],.74)]:
    for k,key in enumerate(pitch):
        side=(-1)**k*(.18+.11*k)
        note(at+.14*k,span-.14*k,key,amp*[.46,.24,.18,.16,.105,.066][k],side if k else 0,span*.33,span*.46)
        if k:note(at+.12*k,span-.12*k,key+.046,amp*.078,-side,span*.38,span*.41)
for at,key,pan in [(5,72,.4),(11.6,74,.08),(14.4,67,-.31),(27,69,-.5),
    (32,65,-.31),(40,67,.2),(43.4,74,.53),(54.2,75,.39),(60.8,77,-.1),
    (65,74,-.4),(69.7,81,-.56),(76.8,79,-.3),(81.1,74,-.05),
    (90.4,72,.31),(93,79,.5),(97.1,77,.33),(104,75,-.15),(111,67,-.4),(114.8,72,.35)]:
    note(at,10,key,.146,pan,.082,3,'glass')
at=17.
while at<114:
    level=np.interp(at,[17,50,64,80,104,114],[.055,.45,.12,.19,.55,.02])
    note(at,2.9,29 if at<60 or 73<at<93 else 24,level,0,.057,1.4,'pulse')
    at+=np.interp(at,[17,57,71,114],[3.8,1.77,3.16,.86])
# Shaped air and independent diffuse room impulse responses.
t=np.arange(n,dtype=np.float32)/rate
for i in range(2):
    guard.poll()
    air=rng.standard_normal(n,dtype=np.float32)
    for lo,hi,amp in [(77,230,.026),(350,1470,.009),(1700,4400,.002)]:
        x=signal.sosfilt(signal.butter(2,[lo,hi],'bandpass',fs=rate,output='sos'),air).astype('f')
        dry[i]+=x*(amp/x.std())*np.interp(t,[0,29,53,64,89,111,118],[.04,.28,1,.075,.34,1,.03])
    d=np.arange(round(rate*6))/rate
    ir=signal.sosfilt(signal.butter(2,3450,fs=rate,output='sos'),rng.standard_normal(len(d)))
    ir*=(1-np.exp(-30*d))*np.exp(-1.04*d)
    ir[:1480]=0
    ir=(ir/np.linalg.norm(ir)).astype('f')
    wet=signal.oaconvolve(.65*dry[i]+.35*dry[1-i],ir)[:n]
    dry[i]+=wet*.244
dry=signal.sosfilt(signal.butter(2,25,'highpass',fs=rate,output='sos'),dry).astype('f')
dry*=np.sin(np.pi*.5*np.clip(np.minimum(t/3.,(120-t)/5.3),0,1))**2
mix=.776*np.tanh(dry*1.21)
dest=Path(__file__).resolve().parents[1]/'renders/last-light.wav'
wavfile.write(dest.with_suffix('.part.wav'),rate,np.rint(mix.T*32767).astype('<i2'))
dest.with_suffix('.part.wav').replace(dest)
print('PCM',mix.shape,rate,'peak dBFS',20*np.log10(abs(mix).max()),'RMS dBFS',10*np.log10(np.mean(mix**2)),'corr',np.corrcoef(mix)[0,1],'seconds',time.monotonic()-start)
