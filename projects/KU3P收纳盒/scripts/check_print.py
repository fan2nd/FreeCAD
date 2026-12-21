"""Measure axis-aligned sections of the binary print meshes, in mm."""
from pathlib import Path
from struct import iter_unpack
from math import isclose, cos, sin, radians

root = Path(__file__).resolve().parents[1]

def mesh(name):
    data = (root/'print'/(name+'.stl')).read_bytes()
    return [(t[3:6],t[6:9],t[9:12]) for t in iter_unpack('<12fH', data[84:])]

def section(tris, axis, p, q):
    # Intersect a line with each triangle using projected barycentric coordinates.
    i, j = (axis+1)%3, (axis+2)%3
    hits = set()
    for a,b,c in tris:
        x,y = p-a[i],q-a[j]
        u,v = b[i]-a[i],b[j]-a[j]
        s,t = c[i]-a[i],c[j]-a[j]
        det = u*t-v*s
        if abs(det)<1e-10:
            continue
        r,k = (x*t-y*s)/det,(u*y-v*x)/det
        if min(r,k,1-r-k)>=-1e-8:
            hits.add(round(a[axis]*(1-r-k)+b[axis]*r+c[axis]*k,4))
    return sorted(hits)

def expect(hits,*values):
    for value in values:
        assert any(isclose(v,value,abs_tol=.012) for v in hits),(hits,values)

def arcs(tris,cx,cy,sx,sy,z,*radii):
    # Rotate mesh axes so the sample line crosses both arcs radially.
    for angle in (18,45,72):
        x,y = sx*cos(radians(angle)),sy*sin(radians(angle))
        rotated = [tuple(((a-cx)*x+(b-cy)*y,(b-cy)*x-(a-cx)*y,c)
                         for a,b,c in tri) for tri in tris]
        hits = section(rotated,0,0,z)
        expect(hits,*radii)

def bridge(tris,axis,fixed,z,start,end):
    hits = section(tris,axis,fixed,z) if axis==0 else section(tris,axis,z,fixed)
    assert any(a<=start and b>=end for a,b in zip(hits[::2],hits[1::2])),(axis,fixed,z,hits)

def bracket_slot(tris):
    # Both rails continue along the 3.6 mm slot to the outer wall.
    for y in (-43.95,-43.4,-42.85):
        for x in (-81.4,-80.4,-80.2,-78.5,-76.8,-76.6,-71.6):
            height = 4 if -80.3<x<-76.7 else 28
            assert section(tris,2,x,y)==[0,height],(x,y,height)
        for z in (4.1,14,27.9):
            hits = section(tris,0,y,z)
            assert hits[1:3]==[-80.3,-76.7],(hits,y,z)
    for z in (4.1,14,27.9):
        for y in (-42.7,-41,-37,-31):
            expect(section(tris,0,y,z),-81.1,-80.3,-76.7,-75.9)
        for x in (-80,-78.5,-77):
            hits = section(tris,1,z,x)
            assert hits[0]>-27.6,(hits,x,z)
        for x in (-80.7,-76.3):
            bridge(tris,1,x,z,-44,-30)
        arcs(tris,-75.1,-29.7,-1,1,z,.8,1.6)
    for z in (1.3,3.1,4.9):
        bridge(tris,1,-71,z,-28.8,-23.15)

def flower(tris,x,y,h):
    assert section(tris,2,x,y)==[0,round(h-3.2,2)]
    nearby = [t for t in tris if any(abs(a-x)<3 and abs(b-y)<3 and c>h-3.3 for a,b,c in t)]
    for angle in range(0,180,30):
        u,v = cos(radians(angle)),sin(radians(angle))
        rotated = [tuple(((a-x)*u+(b-y)*v,(b-y)*u-(a-x)*v,c) for a,b,c in t) for t in nearby]
        radius = 2.1 if angle%60 else 2.0
        for z in (h-3.1,h-1.6,h-.1):
            hits = section(rotated,0,0,z)
            expect(hits,-radius,radius)
            assert all(abs(r)>=radius-.012 for r in hits),(x,y,angle,hits)

def tray(tris,z):
    for x in (-65,81):
        bridge(tris,1,x,z,37.45,38.45)
        bridge(tris,1,x,z,-37.7,-28.5 if x<0 else -20.55)
    for x in (-24.5,10):
        bridge(tris,1,x,z,-44,-34.05)
    expect(section(tris,0,-37,z),-76.7,-75.9)
    for y in (-27,-24,-22):
        hits = section(tris,0,y,z)
        assert [x for x in hits if -65<x<-60]==[-62,-61.2],(y,z,hits)
    bridge(tris,0,-28.5,z,-75,-62.9)
    for y in (-13,2):
        expect(section(tris,0,y,z),-83.8,-83)
    # Check the full width of every join, including the two stepped returns.
    for y,end in [(34.15,-81.9),(15.5,-81.9),(-20.7,-80.3),
                  (-2.6,-83),(-31.95,-80.3)]:
        for offset in (-.37,0,.37):
            bridge(tris,0,y+offset,z,-91,end)
        expect(section(tris,1,z,-87),y-.4,y+.4)
    expect(section(tris,0,22,z),-81.1,-80.3)
    expect(section(tris,0,-37,z),-81.1,-80.3)
    bridge(tris,1,-80.7,z,-44,-22)
    for x in (-47.4,19.9):
        for offset in (-.37,0,.37):
            bridge(tris,1,x+offset,z,-44,-34)
        expect(section(tris,0,-39,z),x-.4,x+.4)
    # Both sides of the T stems must stay straight right up to the joint.
    for offset in (.02,.3,.7):
        for y in (-33.65+offset,-34.45-offset):
            expect(section(tris,0,y,z),-47.8,-47,19.5,20.3)
        expect(section(tris,0,-21.1-offset,z),-81.1,-80.3)
        for y in (-20.3+offset,15.1-offset):
            expect(section(tris,0,y,z),-83.8,-83)
    for x in (-50,-24.5,6.5,37.5,63):
        bridge(tris,1,x,z,37.8,44)
        expect(section(tris,0,39.5,z),x-.4,x+.4)
    for x,y,sx,sy in [(-81.9,32.95,1,1),(-81.9,16.7,1,-1),
                      (-62.8,-27.3,1,-1),(-60.4,-21.75,-1,1),
                      (-48.6,-21.75,1,1),(21.1,-21.75,-1,1)]:
        arcs(tris,x,y,sx,sy,z,.8,1.6)
    for x in (22,36,61,75):
        expect(section(tris,1,z,x),-44,-41.6,-20.95,-20.15)
    for y in (-40.5,-32,-25):
        hits = section(tris,0,y,z)
        assert not any(20.8<=x<=76.9 for x in hits),(hits,y,z)
    expect(section(tris,1,z,-10.3),37.4,38.2,-33.65,-34.45)

for name,h in [('下盒',28),('上盖',7)]:
    tris = mesh(name)
    coords = list(zip(*(v for t in tris for v in t)))
    peak = 10.4 if name=='上盖' else h
    assert [(round(min(c),4),round(max(c),4)) for c in coords]==[(-91,89),(-44,44),(0,peak)]
    assert section(tris,2,88.5,39)==[0,h]
    assert section(tris,2,12.1,10.2)==[0,1.2]
    for x in (-65,81):
        for y in (-40.7,40.7):
            flower(tris,x,y,h)
    for z in (1.3,h/2,h-.1):
        for sx in (-1,1):
            for sy in (-1,1):
                arcs(tris,-1+88*sx,42*sy,sx,sy,z,.8,2)
                for x in (-65,81):
                    if name=='上盖' or sy<0:
                        arcs(tris,x+.8*sx,40.4*sy,sx,-sy,z,3)
                    if name=='下盒' and (x,sx,sy)==(81,-1,-1):
                        bridge(tris,0,-41.7,z,75.9,78)
                        expect(section(tris,1,z,76.6),-41.6)
                    else:
                        arcs(tris,x+5*sx,41.6*sy,-sx,sy,z,1.2)
        hits = section(tris,1,z,-10.3)
        expect(hits,-44,-42.8,42.8,44)
        if name=='下盒':
            tray(tris,z)
        else:
            expect(hits,-30,-29.2,19,19.8)
    if name=='上盖':
        assert section(tris,2,-90.5,-36)==[0,6.2]
        for z in (1.3,2.4,3.5,3.7,6.9,10.3):
            for x in (-36,-1,34):
                bridge(tris,1,x,z,*((-44,44) if z<3.6 else (-30,19.8)))
            bridge(tris,0,-5.1,z,*((-91,89) if z<3.6 else (-71,69)))
            for x in (-59.9,-19.6,3.6,60):
                hits = section(tris,1,z,x)
                assert hits==([-44,-42.8] if z<7 else [])+[-30,-29.2,-5.5,-4.7,19,19.8]+([42.8,44] if z<7 else []),hits
            for y in (-15,10):
                hits = section(tris,0,y,z)
                assert hits==([-91,-89.8] if z<7 else [])+[-71,-70.2,-36.4,-35.6,-1.4,-.6,33.6,34.4,68.2,69]+([87.8,89] if z<7 else []),hits
            for sx in (-1,1):
                for sy in (-1,1):
                    arcs(tris,-1+64*sx,-5.1+18.9*sy,sx,sy,z,5.2,6)
        for x in (-36,-1,34):
            for y in (-29.6,-5.1,19.4):
                assert section(tris,2,x,y)==[0,10.4]
            for y in (-35,32):
                assert section(tris,2,x,y)==[0,3.6]
        # The lid is flipped about X for printing. Read the mating wall
        # from the tray mesh at each locator, including both ends.
        lower = mesh('下盒')
        for axis,side,spans in [(0,-1,[(-31,-25),(19,25)]),(0,1,[(-32,-26),(39,41.5)]),
                                (1,1,[(-83,-75),(66,74)]),(1,-1,[(-58,-50),(11,19)])]:
            for a,b in spans:
                for pos in (a+.1,(a+b)/2,b-.1):
                    for z,clearance in [(7.1,.2),(8.5,.2),(8.9,.5)]:
                        ref = section(lower,axis,pos,35-z) if not axis else section(lower,axis,35-z,pos)
                        edge = ref[1 if side<0 else -2]
                        hits = section(tris,axis,-pos,z) if not axis else section(tris,axis,z,pos)
                        flip = -1 if axis else 1
                        expect(hits,flip*(edge-side*clearance),flip*(edge-side*1.4))
                    mid = edge-side*.9
                    assert section(tris,2,*((mid,-pos) if not axis else (pos,-mid)))==[0,9]
    else:
        bracket_slot(tris)
        assert section(tris,2,-90.5,36)==[0,9]
        assert section(tris,2,88.5,0)==[0,6.8]
        for x,y in [(86,31.35),(37.5,31.35),(-24.5,31.35),(86,-14.65),(37.5,-14.65),(-24.5,-14.65),(-71,31.35),(-71,-23.15)]:
            assert section(tris,2,x,y)==[0,6 if x==-71 else 7]
            for z in (1.3,3.1,4.9):
                expect(section(tris,0,y+(3.5 if y>0 else -3.5),z),x-.4,x+.4)
    print(name,'OK')
