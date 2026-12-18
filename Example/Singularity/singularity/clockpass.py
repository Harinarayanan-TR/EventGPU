"""Doran time quadrature. Carry the exact previous endpoint in a register."""
def specialize(s):
    s=s.replace('bool distant=false;', '''bool distant=false;
    float edgeD=doranD(u,v,E,L,a,C);''')
    s=s.replace('if(v>0.0||u>1.0/p[10]){','''float dt0=0.0,dt1=0.0;
        if(v>0.0||u>1.0/p[10]){''')
    s=s.replace('if(p[19]>2.5 && un>0.0){','if(p[19]>1.5 && un>0.0){')
    s=s.replace('float d0=doranD(u,v,E,L,a,C),d1=doranD(un,vn,E,L,a,C);','''float d0=edgeD,d1=doranD(un,vn,E,L,a,C);
                edgeD=d1;''')
    s=s.replace('float dt0=(', 'dt0=(').replace('float dt1=(', 'dt1=(')
    s=s.replace('time+dt*f','time+hitDt').replace('p[13]-time-dt*f','p[13]-time-hitDt')
    s=s.replace('float alpha;\n                    float ds=g', '''float alpha;
                    float hitDt=dt*f;
                    if(p[19]>1.5 && un>0.0)
                        hitDt=f*(h*dt0+f*(3.0*dt-h*(2.0*dt0+dt1)+f*(h*(dt0+dt1)-2.0*dt)));
                    float ds=g''')
    s=s.replace('float az=atan2(pos.y,pos.x)+psi+f*azimuth;',"""float phaseHit=f*azimuth;
                    if(p[19]>1.5 && un>0.0){
                        float p0=h*a*(E+prevD),p1=h*a*(E+edgeD);
                        phaseHit=f*(p0+f*(3.0*azimuth-(2.0*p0+p1)+f*(p0+p1-2.0*azimuth)));
                    }
                    float az=atan2(pos.y,pos.x)+psi+phaseHit;""")
    s=s.replace('float dt0=0.0,dt1=0.0;', 'float prevD=edgeD,dt0=0.0,dt1=0.0;')
    return s
