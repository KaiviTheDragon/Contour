import ctypes as c
from ctypes import wintypes as w
user=c.windll.user32
user.SetProcessDpiAwarenessContext(c.c_void_p(-4))

class Display(c.Structure):
    _fields_=[('size',w.DWORD),('name',w.WCHAR*32),('label',w.WCHAR*128),('flags',w.DWORD),('id',w.WCHAR*128),('key',w.WCHAR*128)]

class Monitor(c.Structure):
    _fields_=[('size',w.DWORD),('rect',w.RECT),('work',w.RECT),('flags',w.DWORD),('name',w.WCHAR*32)]

def screens():
    result={}
    @c.WINFUNCTYPE(w.BOOL,w.HANDLE,w.HDC,c.POINTER(w.RECT),w.LPARAM)
    def visit(handle,*args):
        m=Monitor(c.sizeof(Monitor))
        if user.GetMonitorInfoW(w.HANDLE(handle),c.byref(m)):
            d=Display(c.sizeof(Display))
            user.EnumDisplayDevicesW(m.name,0,c.byref(d),0)
            r=m.rect
            result[m.name]=(r.left,r.top,r.right-r.left,r.bottom-r.top,d.id)
        return True
    user.EnumDisplayMonitors(None,None,visit,0)
    return result

def project(x,y,screen,origin):
    left,top,width,height=screen[:4]
    return (left+round(x*(width-1)/17920)-origin[0],
            top+round(y*(height-1)/10240)-origin[1])

if __name__=='__main__':
    print(screens())

def fit(samples):
    # Four corners in clockwise order, starting at the top left.
    src, dst = zip(*samples)
    def basis(points):
        a,b,c,d=points
        return [(sum(v)/4,(-v[0]+v[1]+v[2]-v[3])/4,
                 (-v[0]-v[1]+v[2]+v[3])/4) for v in zip(a,b,c,d)]
    (x,a,b),(y,c,d)=basis(src)
    det=a*d-b*c
    if abs(det)<10000: raise ValueError
    coeff=[]
    for center,u,v in basis(dst):
        m,n=(u*d-v*c)/det,(v*a-u*b)/det
        coeff.append((m,n,center-m*x-n*y))
    if any(abs(actual-target)>25 for point,goal in samples
           for actual,target in zip(adjust(point,coeff),goal)):
        raise ValueError
    return coeff

def adjust(point,coeff):
    x,y=point
    return tuple(round(m*x+n*y+t) for m,n,t in coeff) if coeff else point
