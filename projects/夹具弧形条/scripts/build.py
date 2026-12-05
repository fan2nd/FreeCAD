"""Build print-oriented arc strips from the supplied fixture triangle mesh (mm)."""
from bisect import bisect_left
from collections import Counter
from math import isclose, pi, sin, sqrt
from pathlib import Path
import struct

ROOT = Path(__file__).resolve().parents[1]
FACE = struct.Struct('<12fH')
DECK = 13.5
BODY = 13.6
DROP = 2.0
GAP = 0.2
FOOT = 2.0
LAYER = 0.2


def read_mesh(path):
    data = path.read_bytes()
    assert len(data) == 84 + FACE.size * struct.unpack_from('<I', data, 80)[0]
    return [[r[i:i+3] for i in (3, 6, 9)] for r in FACE.iter_unpack(data[84:])]


def edge_x(edge, y):
    (x0, y0), (x1, y1) = edge
    return x0 + (x1 - x0) * (y - y0) / (y1 - y0)


def fixture_profile():
    mesh = read_mesh(ROOT / 'references/fixture.stl')
    edges = set()
    for tri in mesh:
        if max(p[2] for p in tri) <= DECK:
            continue
        assert min(p[2] for p in tri) >= DECK
        for a, b in zip(tri, tri[1:] + tri[:1]):
            if a[1] != b[1]:
                edges.add(tuple(sorted((a[:2], b[:2]), key=lambda p: p[1])))
    def boundary(y):
        return min(edge_x(e, y) for e in edges if e[0][1] <= y <= e[1][1])

    half = max(p[1] for tri in mesh for p in tri)
    assert half == -min(p[1] for tri in mesh for p in tri) == 30
    # Continue the working arc tangent across the fixture's relieved end corners.
    inner = [i / 10 for i in range(-260, 261)]
    profile = [(y, boundary(y) - GAP) for y in inner]
    for sign in (-1, 1):
        y = sign * 26
        slope = (boundary(y) - boundary(y-sign*0.1)) / (sign*0.1)
        for d in (half+GAP, half+GAP+FOOT):
            profile.append((sign*d, boundary(y)-GAP + slope*(sign*d-y)))
    profile.sort()
    # For each projected triangle edge, clearance is piecewise linear. Test
    # both endpoints of every overlapping interval, including interior knots.
    ys = [p[0] for p in profile]
    clearance = float('inf')
    for e in edges:
        lo, hi = e[0][1], e[1][1]
        for i in range(max(0,bisect_left(ys,lo)-1), bisect_left(ys,hi)):
            a,b = profile[i:i+2]
            for y in (max(lo,a[0]), min(hi,b[0])):
                x = a[1]+(b[1]-a[1])*(y-a[0])/(b[0]-a[0])
                clearance = min(clearance,edge_x(e,y)-x)
    assert clearance >= GAP - 0.002, clearance
    print('Minimum horizontal clearance (mm):', round(clearance, 5))
    return profile


def rounded_sections(profile, width):
    end = profile[-1][0]
    stop = end - FOOT
    join = 26.0
    boundary = dict(profile)
    sections = [(y, x-width, x) for y, x in profile if abs(y) <= join]
    for sign in (-1, 1):
        arc_x = boundary[sign*join]
        slope = (boundary[sign*end]-arc_x)/(end-join)
        normal_length = sqrt(1+slope*slope)
        radius = width/(2*normal_length)
        # Tangency points are opposite ends of the common normal. Keep both
        # outside the stop plane, and retain the previous minimum foot depth.
        dy = -radius*slope/normal_length
        center = max(end-radius, stop+abs(dy))
        cap_x = arc_x+slope*(center-join)-width/2
        tip = center+radius
        right_join, left_join = center+dy, center-dy
        stations = {round(y,9) for y in (stop,left_join,right_join,tip)}
        start = min(left_join,right_join)
        for i in range(1,96):
            stations.add(round(start+(tip-start)*sin(pi*i/192),9))
        for y in sorted(stations):
            outer = arc_x+slope*(y-join)
            half = sqrt(max(0, radius**2-(y-center)**2))
            left = outer-width if y < left_join else cap_x-half
            right = outer if y < right_join else cap_x+half
            if abs(y-tip)<1e-8:
                left = right = cap_x
            assert right <= outer+1e-8 and left >= outer-width-1e-8
            sections.append((sign*y,left,right))
        print(f'{sign:+}Y cap R{radius:.4f}, tip {tip:.4f} mm')
    return sorted(sections)


def export(profile, width):
    sections = rounded_sections(profile, width)
    stop = round(profile[-1][0]-FOOT, 9)
    faces = []
    # Build adjacent cells, omitting internal faces. Rotate about X to place
    # the assembled top face on the print bed; each ring goes counterclockwise.
    def quad(a,b,c,d):
        for triangle in ((a,b,c),(a,c,d)):
            if len(set(triangle)) == 3:
                faces.append(triangle)
    for a,b in zip(sections,sections[1:]):
        def ring(z):
            return [(b[1],-b[0],z),(b[2],-b[0],z),
                    (a[2],-a[0],z),(a[1],-a[0],z)]
        bottom, shoulder = ring(0), ring(BODY)
        quad(*reversed(bottom))
        def walls(low,high,indices):
            for j in indices:
                k = (j+1)%4
                quad(low[j],low[k],high[k],high[j])
        walls(bottom,shoulder,[1,3])
        if b[0] <= -stop or a[0] >= stop:
            top = ring(BODY+DROP)
            walls(shoulder,top,[1,3])
            if b[0] == -stop:
                walls(shoulder,top,[0])
            if a[0] == stop:
                walls(shoulder,top,[2])
            quad(*top)
        else:
            quad(*shoulder)
    path = ROOT/'print'/f'弧形条-{width}mm.stl'
    with path.open('wb') as out:
        out.write(bytes(80)+struct.pack('<I',len(faces)))
        for a,b,c in faces:
            u,v = [tuple(p[j]-a[j] for j in range(3)) for p in (b,c)]
            n = [u[(j+1)%3]*v[(j+2)%3]-u[(j+2)%3]*v[(j+1)%3] for j in range(3)]
            length = sqrt(sum(t*t for t in n))
            out.write(FACE.pack(*(t/length for t in n),*a,*b,*c,0))
    mesh = read_mesh(path)
    edges = Counter((a,b) for tri in mesh for a,b in zip(tri,tri[1:]+tri[:1]))
    assert all(n == edges[b,a] == 1 for (a,b),n in edges.items())
    verts = {p for tri in mesh for p in tri}
    assert len(verts)-len(edges)//2+len(mesh) == 2
    for z in {p[2] for p in verts}:
        assert isclose(z/LAYER,round(z/LAYER),abs_tol=1e-5)
    for y,left,right in sections:
        xs = [p[0] for p in verts if abs(p[1]+y)<2e-6 and p[2]==0]
        assert isclose(max(xs)-min(xs),right-left,abs_tol=0.00003)
    foot_y = {round(p[1],5) for p in verts if p[2]>BODY+1}
    assert max(foot_y) >= 32.2 and min(foot_y) <= -32.2
    print(f"Length {max(foot_y)-min(foot_y):.3f} mm")
    assert min(y for y in foot_y if y>0) == -max(y for y in foot_y if y<0) == 30.2
    print(path.name, len(mesh), 'triangles verified')


if __name__ == '__main__':
    profile = fixture_profile()
    for width in (10,5,2,1):
        export(profile,width)
