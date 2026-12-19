"""Measure axis-aligned sections of the binary print meshes, in mm."""
from pathlib import Path
from struct import iter_unpack
from math import isclose, cos, sin, radians, sqrt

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

def ring(tris,z):
    for x in (-65,81):
        bridge(tris,1,x,z,34.8,37.7)
        bridge(tris,1,x,z,-37.7,-31.3 if x<0 else -23.3)
    for x,y in [(-85,-41),(-24.5,-36.45),(10,-36.45),(37.5,-23),(61,-23)]:
        bridge(tris,1,x,z,-44,y-.3)
    for y in (-31,-10,10,28.45):
        bridge(tris,0,y,z,-94,-92.3)
    for y in (-17.55,5,28.45):
        bridge(tris,0,y,z,90.3,94)
    for x,y,sx,sy in [(-91.2,33.7,-1,1),(-91.2,-40.2,-1,-1),(-78.8,-40.2,1,-1),
                      (-76.4,-32.6,-1,1),(-64.8,-30.2,1,-1),(-62.4,-24.6,-1,1),
                      (-49.6,-24.6,1,1),(-47.2,-35.65,-1,-1),(17.7,-35.65,1,-1),
                      (20.1,-24.6,-1,1),(89.2,-22.2,1,-1),(89.2,33.7,1,1)]:
        arcs(tris,x,y,sx,sy,z,.8,1.6)

for name,h in [('下盒',25.6),('上盖',7)]:
    tris = mesh(name)
    assert section(tris,2,12.1,10.2)==[0,1.2]
    for x in (-65,81):
        for y in (-40.7,40.7):
            assert section(tris,2,x,y)==[0,round(h-2.2,2)]
            expect(section(tris,0,y,h-.7),x-2.1,x+2.1)
    for z in (1.3,h/2,h-.1):
        for sx in (-1,1):
            for sy in (-1,1):
                arcs(tris,93*sx,43*sy,sx,sy,z,.8,2)
                for x in (-65,81):
                    arcs(tris,x+.8*sx,40.4*sy,sx,-sy,z,3)
                    arcs(tris,x+5*sx,42.6*sy,-sx,sy,z,1.2)
        hits = section(tris,1,z,-10.3)
        expect(hits,-45,-43.8,43.8,45)
        if name=='下盒':
            ring(tris,z)
            expect(hits,34.5,35.3,-36.45,-37.25)
        else:
            expect(hits,-30,-29.2,19,19.8)
    if name=='上盖':
        for z in (1.3,2.4,3.5):
            bridge(tris,1,0,z,-44,44)
            bridge(tris,0,-5.1,z,-94,94)
            # The seat centreline crosses the frame arcs 1 mm from their centres.
            hits = section(tris,1,z,-65)
            assert len(hits)==10, hits
            expect(hits,-45,-37.4,-5.5,-4.7,37.4,45)
            for radius in (6,5.2):
                offset = sqrt(radius**2-1)
                expect(hits,-24-offset,13.8+offset)
            for x in (-59.9,-19.6,3.6,60):
                assert section(tris,1,z,x)==[-45,-43.8,-30,-29.2,-5.5,-4.7,19,19.8,43.8,45]
            for y in (-21,10):
                assert section(tris,0,y,z)==[-95,-93.8,-70,-69.2,-.4,.4,69.2,70,93.8,95]
            for sx in (-1,1):
                for sy in (-1,1):
                    arcs(tris,64*sx,-5.1+18.9*sy,sx,sy,z,5.2,6)
        for z in (3.7,6.9):
            for y in (-29.6,19.4):
                assert section(tris,0,y,z)==[-95,-93.8,-20,4,93.8,95]
            assert section(tris,0,-5.1,z)==[-95,-93.8,93.8,95]
            assert section(tris,1,z,0)==[-45,-43.8,-30,-29.2,19,19.8,43.8,45]
    if name=='下盒':
        for x in (-50,-24.5,6.5,37.5,63):
            assert section(tris,2,x,39.5)==[0,3.6]
            for z in (1.3,2.4,3.5):
                bridge(tris,1,x,z,34.8,44)
                expect(section(tris,0,39.5,z),x-.4,x+.4)
        for z in (3.7,12.8,25.5):
            for y in (35.4,39.5,43.7):
                assert not any(-60<x<76 for x in section(tris,0,y,z)),(y,z)
        for x,y in [(86,28.45),(37.5,28.45),(-24.5,28.45),(-71,28.45),(86,-17.55),(37.5,-17.55),(-24.5,-17.55),(-71,-26.05)]:
            assert section(tris,2,x,y)==[0,8 if x==-71 else 9]
            for z in (1.3,4.1,6.9):
                expect(section(tris,0,y+(3.5 if y>0 else -3.5),z),x-.4,x+.4)
    print(name,'OK')
