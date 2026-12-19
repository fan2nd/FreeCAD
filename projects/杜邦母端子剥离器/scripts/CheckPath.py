"""Check sampled rigid terminal envelopes against the exported STL using SAT."""
from pathlib import Path
import json
import numpy as np

root = Path(__file__).resolve().parents[1]
d = json.loads((root/'reports'/'geometry.json').read_text())['default']['dimensions']
mesh = np.fromfile(root/'print'/'剥离器.stl', offset=84,
                   dtype=[('normal','3f'),('points','(3,3)f'),('attr','u2')])['points'].astype(float)
low, high = mesh[:,:,2].min(1), mesh[:,:,2].max(1)

def hits(tri, lower, upper):
    # Separating axes for triangle / axis-aligned box, excluding touch within 0.02 mm.
    half = (np.array(upper)-lower)*0.5 - 0.02
    t = tri - (np.array(upper)+lower)*0.5
    t = t[((t.min(1)<half)&(t.max(1)>-half)).all(1)]
    if not len(t):
        return False
    edges = t - np.roll(t,1,axis=1)
    normal = np.cross(edges[:,0],edges[:,1])
    axes = np.stack([normal]+[np.cross(e,axis) for e in edges.transpose(1,0,2) for axis in np.eye(3)],axis=1)
    proj = axes @ t.transpose(0,2,1)
    r = np.abs(axes) @ half
    return bool(((proj.min(2)<=r+1e-10)&(proj.max(2)>=-r-1e-10)).all(1).any())

# Radial limits and opening-side depths. Intermediate boundaries are assumptions.
parts = [('颈',0,0.55,d['Gauge']/2),('翼',0.55,d['WingEnd'],d['Wing']),
         ('过渡',d['WingEnd'],d['Start'],d['Depth']),('受力段',d['Start'],d['Start']+d['Land'],d['Depth']),
         ('前段',d['Start']+d['Land'],d['Reach'],d['Depth'])]
# Slice the exported mesh through the middle of every layer. Work in a local
# coordinate system with x pointing towards the mating end of the terminal.
def section(z, angle):
    triangles = mesh[(low<=z)&(high>z)]
    a,b = triangles.reshape(-1,3), np.roll(triangles,-1,axis=1).reshape(-1,3)
    cross = (a[:,2]>z)!=(b[:,2]>z)
    a,b = a[cross],b[cross]
    pts = a+(b-a)*((z-a[:,2])/(b[:,2]-a[:,2]))[:,None]
    c,s = np.cos(np.radians(angle)),np.sin(np.radians(angle))
    return (pts[:,:2] @ np.array([[c,-s],[s,c]])).reshape(-1,2,2)

def boundaries(lines,y):
    a,b = lines[:,0],lines[:,1]
    sel = (a[:,1]>y)!=(b[:,1]>y)
    a,b = a[sel],b[sel]
    return np.sort(a[:,0]+(b[:,0]-a[:,0])*(y-a[:,1])/(b[:,1]-a[:,1]))



def theta(front):
    def ease(t):
        t = min(1.,max(0.,t))
        return t*t*(3-2*t)
    return (d['Peak']*ease((front-d['Lead'])/d['Up'])
            -(d['Peak']-d['End'])*ease((front-d['Throat'])/d['Down']))

def motion():
    # A terminal that stays flat while entering the rising rail must collide.
    z = d['Lead'] + d['Up'] / 4
    if not hits(mesh,[d['Start'],-d['Depth'],z-d['Span']],[d['Start']+d['Land'],d['Back'],z]):
        raise RuntimeError('未检出漏折时的碰撞')
    print('漏折对照已检出碰撞')
    results = {label:[] for label,*_ in parts}
    for i in range(round(10*(d['Length']+d['Span']))+1):
        front = i/10
        rear = front-d['Span']
        a = theta(front)
        c,s = np.cos(np.radians(a)),np.sin(np.radians(a))
        tri = mesh[(high>=rear)&(low<=front)] @ np.array([[c,-s,0],[s,c,0],[0,0,1]])
        for label,x,u,depth in parts:
            if hits(tri,[x,-depth,rear],[u,d['Back'],front]):
                results[label].append(front)
    print({k:(min(v),max(v),len(v)) if v else None for k,v in results.items()})
    if any(results.values()):
        raise RuntimeError('包络与网格相交')
    return dict(poses=i+1,collisions=results)

def guides(z):
    ends = theta(z),theta(z+d['Span'])
    return min(ends),max(ends)

def layers():
    count = round(d['Length']/d['Layer'])
    gaps = [[],[]]
    lip_start = d['Throat']+d['Down']/2
    slot_gaps = []
    for i in range(count):
        z = (i+0.5)*d['Layer']
        fixed = section(z,0)
        edges = boundaries(fixed[:,:,::-1],-(d['Band']+d['LipEdge'])/2)
        if np.any(abs(edges)<d['Half']-.005):
            raise RuntimeError(('料带净空不足',z,edges))
        if z<d['Lead']+d['Up']/2 or z>lip_start+d['Ramp']:
            slot_gaps.append(min(edges[edges>0])-max(edges[edges<0]))
            if abs(slot_gaps[-1]-2*d['Half'])>.005:
                raise RuntimeError(('直槽高度',z,edges))
        if lip_start<z<lip_start+d['Ramp']:
            edge = -d['Edge']+(d['Edge']-d['LipEdge'])*(z-lip_start)/d['Ramp']
            x = boundaries(fixed,d['Half']+d['Wall']/4)
            if abs(max(x[x<0])-edge)>.005:
                raise RuntimeError(('出口压边伸出量',z,x))
        lines = section(z,theta(z+d['Span']/2))
        for t in (0.03,0.25,0.5,0.75,0.97):
            x = boundaries(lines,(d['Back']-d['Depth'])/2+(t-0.5)*d['Opening'])
            if np.any(x>d['Reach']+0.05):
                raise RuntimeError(('对插端槽受阻',z,t,x))
        for side,angle in enumerate(guides(z)):
            lines = section(z,angle)
            sign = 1 if side else -1
            base = d['Back'] if side else d['Depth']
            for t in (0.06,0.5,0.94):
                y = sign*(base+d['Play']+d['Relief']+t*d['Root'])
                x = boundaries(lines,y)
                if not any(a<=d['Start']+.2 and b>=d['Room'] for a,b in x.reshape(-1,2)):
                    raise RuntimeError(('内壁未连续接壳',side,z,t,x))
            for t in (0.1,0.5,0.9):
                y = sign*boundaries(lines[:,:,::-1],d['Start']+t*d['Land'])
                # First boundary from the terminal mid-plane toward this wall.
                gap = min(y[y>0])-base
                if abs(gap-d['Play'])>.05:
                    raise RuntimeError(('导壁偏差',side,z,t,gap,y))
                gaps[side].append(gap)
    return dict(layers=count,slot=[min(slot_gaps),max(slot_gaps)],clearances=[[min(g),max(g)] for g in gaps])

if __name__=='__main__':
    report = layers()
    print(report,flush=True)
    report.update(motion())
    (root/'reports'/'path.json').write_text(json.dumps(report,indent=2,ensure_ascii=False))
