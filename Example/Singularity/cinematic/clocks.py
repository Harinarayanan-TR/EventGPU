"""Bake a local-file-friendly data track for the synchronized viewer."""
from observer import ROOT,Journey,np
import json
j=Journey()
track=np.loadtxt(ROOT/'evidence/descent/trajectory.csv',delimiter=',',skiprows=1)
assert track.shape==(3600,8)
extra=np.array([120.,*j.state(120.)])
track=np.vstack((track,extra))
track[:,2]*=j.unit
tides=np.loadtxt(ROOT/'evidence/descent/tides.csv',delimiter=',',skiprows=1)
assert np.allclose(tides[:,0],track[:,0])
data=dict(tides=tides[:,3].tolist(),mass=j.cfg['mass_solar'],a=j.a,outer=j.rplus,inner=j.rminus,cross=j.cross,rows=track[:,1:].round(7).tolist())
(ROOT/'evidence/descent/clocks.js').write_text('const descent='+json.dumps(data,separators=(',',':'))+';\n')
