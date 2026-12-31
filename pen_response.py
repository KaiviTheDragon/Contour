"""Shared, Qt-independent pen response. All pressures are normalized to 0..1."""
LIMITS={'power':(35,240),'sens':(0,100),'dead':(0,30),'smooth':(0,95),'filter':(0,95)}
NEUTRAL=dict(power=100,sens=50,dead=0,smooth=0,filter=0)

def resolve(config):
    profiles=config.get('profiles',{})
    name=('krita.exe' if 'krita.exe' in profiles else 'Общий') if config.get('auto') else config.get('current','Общий')
    values=profiles[name]
    params={k:values[k] for k in LIMITS}
    for k,(lo,hi) in LIMITS.items():
        if type(params[k]) is not int or not lo<=params[k]<=hi:
            raise ValueError(k)
    return name,params

def pressure(value,s):
    start=s['dead']/100
    end=1.5-s['sens']/100
    return max(0,min(1,(value-start)/(end-start)))**(s['power']/100)

def blend(pos,value,prev,s):
    if prev is None:return pos,value
    a=s['smooth']/110
    b=s['filter']/110
    return prev[0]*a+pos*(1-a),prev[1]*b+value*(1-b)
