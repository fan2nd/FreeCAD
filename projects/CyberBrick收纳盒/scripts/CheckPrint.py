"""Read the binary print STLs independently of FreeCAD. Coordinates in mm."""
from collections import defaultdict
from math import cos, isfinite, pi, sin
from pathlib import Path
import struct


PRINT = Path(__file__).resolve().parents[1] / "print"
TRAY_HEIGHTS = {"五金盘": 15, "弹簧盘": 6, "线盘": 19, "电池托": 22.4, "收发托": 24.6,
                "按钮托": 15.6, "舵机托": 14,
                "减速齿轮盘": 27, "差速齿轮盘": 27, "电机盘": 23, "开关托": 21.4}
LAYER = 0.2
PANEL = 1.2
RIB = 0.8
TOL = 0.0001  # Binary STL stores 32-bit coordinates.


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_mesh(path):
    data = path.read_bytes()
    require(len(data) >= 84, "STL 文件不完整")
    count, = struct.unpack_from("<I", data, 80)
    require(count > 0 and len(data) == 84 + 50 * count, "二进制 STL 面数有误")
    return [(f[3:6], f[6:9], f[9:12]) for f in struct.iter_unpack("<12fH", data[84:])]


def check_mesh(mesh):
    # Paired edges must have opposite directions and form a single shell.
    edges = defaultdict(list)
    levels = set()
    volume6 = 0.0
    for index, (a, b, c) in enumerate(mesh):
        require(all(map(isfinite, a + b + c)), f"三角形 {index} 含无效坐标")
        x, y, z = a
        u, v, w = b[0] - x, b[1] - y, b[2] - z
        p, q, r = c[0] - x, c[1] - y, c[2] - z
        nx, ny, nz = v * r - w * q, w * p - u * r, u * q - v * p
        require((nx, ny, nz) != (0, 0, 0), f"三角形 {index} 退化")
        volume6 += x * nx + y * ny + z * nz
        if abs(w) < TOL and abs(r) < TOL:
            levels.add(z)
            require(nz >= 0 or abs(z) < TOL, f"底面以上出现朝下的水平面 {a} {b} {c}")
        for start, end in ((a, b), (b, c), (c, a)):
            edges[min(start, end), max(start, end)].append((index, start < end))

    adjacent = [[] for _ in mesh]
    for edge, faces in edges.items():
        if len(faces) != 2 or faces[0][1] == faces[1][1]:
            raise ValueError(f"不闭合、非流形或方向错误的边 {edge}")
        i, j = faces[0][0], faces[1][0]
        adjacent[i].append(j)
        adjacent[j].append(i)
    pending, seen = [0], {0}
    while pending:
        for neighbor in adjacent[pending.pop()]:
            if neighbor not in seen:
                pending.append(neighbor)
                seen.add(neighbor)
    require(len(seen) == len(mesh), "存在分离网格")
    require(volume6 > 0, "有向体积非正")

    axes = zip(*(point for face in mesh for point in face))
    bounds = [(min(values), max(values)) for values in axes]
    bottom, top = bounds[2]
    require(abs(bottom) < TOL, f"打印底面 Z={bottom}")
    for level in levels | {top}:
        require(abs(level - round(level / LAYER) * LAYER) < TOL,
                f"Z={level} 未落在 {LAYER} mm 整层")
    return tuple(round(b - a, 4) for a, b in bounds), volume6 / 6


def section(mesh, z):
    """Slice once at mid-layer. Exclude one endpoint when crossing a vertex."""
    segments = []
    for a, b, c in mesh:
        if min(a[2], b[2], c[2]) <= z < max(a[2], b[2], c[2]):
            points = []
            for p, q in ((a, b), (b, c), (c, a)):
                if (p[2] > z) != (q[2] > z):
                    t = (z - p[2]) / (q[2] - p[2])
                    points.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
            segments.append(points)
    return segments


def intervals(segments, origin, direction):
    """Material spans along a line through the XY slice, relative to origin."""
    x, y = origin
    dx, dy = direction
    hits = []
    for (a, b), (c, d) in segments:
        u = (b - y) * dx - (a - x) * dy
        v = (d - y) * dx - (c - x) * dy
        if (u > 0) != (v > 0):
            t = u / (u - v)
            hits.append((a - x + t * (c - a)) * dx + (b - y + t * (d - b)) * dy)
    hits.sort()
    require(len(hits) % 2 == 0, f"截线不闭合 {origin} {direction}")
    return list(zip(hits[::2], hits[1::2]))


def wall_sections(start, end):
    """Sample the first, middle and last printed layers, away from step faces."""
    bottom, top = round(start / LAYER), round(end / LAYER)
    return [(n + .5) * LAYER for n in (bottom, (bottom + top) // 2, top - 1)]


def check_web(mesh, axis, center, start, end, station, height):
    """Check connection to adjacent walls, width and open space at one station."""
    along, across = ((1, 0), (0, 1)) if axis == "x" else ((0, 1), (1, 0))
    for z in wall_sections(PANEL, height):
        segments = section(mesh, z)
        for delta in (-0.35, 0, 0.35):
            origin = tuple((center + delta) * k for k in across)
            spans = intervals(segments, origin, along)
            require(any(a <= start + TOL and b >= end - TOL for a, b in spans),
                    f"{axis} 向筋 {center} 偏移 {delta} Z={z:g} 未连通 {spans}")
        origin = tuple(station * k for k in along)
        spans = intervals(segments, origin, across)
        require(any(abs(a - center + RIB / 2) < TOL and abs(b - center - RIB / 2) < TOL
                    for a, b in spans), f"{axis} 向筋 {center} Z={z:g} 筋宽异常 {spans}")


def check_clearance(mesh, point, height, floor=PANEL):
    """Check panel below a bay and the absence of material up to its opening."""
    for z in (floor - 0.1, floor + 0.1, (floor + height) / 2 + 0.03, height - 0.1):
        spans = intervals(section(mesh, z), point, (1, 0))
        occupied = any(a < 0 < b for a, b in spans)
        require(occupied == (z < floor), f"面板或通道异常 {point} Z={z:g} {spans}")


def check_slot(mesh, z, lateral, start, end, depth=False):
    """Measure the two opposing locating faces, in the inner plan frame."""
    origin = (PANEL + lateral, 143.8) if depth else (PANEL, 143.8 - lateral)
    spans = intervals(section(mesh, z), origin, (0, -1) if depth else (1, 0))
    openings = [(b, c) for (_, b), (c, _) in zip(spans, spans[1:])]
    require(any(abs(a-start) < TOL and abs(b-end) < TOL for a, b in openings),
            f"料槽定位面不符 Z={z} 截面={lateral} 目标={start}..{end} 实际={openings}")


def check_rings(mesh, probes, lid=False, start=PANEL):
    """Probe inside the air cores. An even, nonzero crossing count on a
    single ray is insufficient: the *same* boundary must surround the void.
    Follow each STL contour once, then require a local inner contour.
    """
    levels = defaultdict(list)
    for x,d,end,span in probes:
        for z in wall_sections(start, end):
            levels[z].append((PANEL+x, PANEL+d if lid else 143.8-d, span))
    for z,points in levels.items():
        edges = defaultdict(list)
        for edge in section(mesh,z):
            a,b = [tuple(round(c,6) for c in p) for p in edge]
            if a != b:
                edges[a].append(b)
                edges[b].append(a)
        loops = []
        while edges:
            start = next(iter(edges))
            node = start
            loop = []
            while True:
                neighbours = edges.pop(node)
                require(len(neighbours)==2, f"墙截面分叉 Z={z:g} {node}")
                nxt = neighbours[0] if not loop or neighbours[0]!=loop[-1] else neighbours[1]
                loop.append(node)
                node = nxt
                if node == start:
                    break
            loops.append(list(zip(loop,loop[1:]+loop[:1])))
        for x,y,span in points:
            widths = []
            for loop in loops:
                hits = sum((b>y)!=(d>y) and a+(c-a)*(y-b)/(d-b)>x
                           for (a,b),(c,d) in loop)
                if hits%2:
                    xx,yy = zip(*(ab for ab,cd in loop))
                    widths.append(max(max(xx)-min(xx),max(yy)-min(yy)))
            require(len(widths)>=2 and len(widths)%2==0 and min(widths)<span,
                    f"未检出闭合内孔 {(x,y)} Z={z:g} {widths}")


def check_register(mesh, lid):
    # Straight sections include former openings and partition junctions.
    # Radial probes share the four R3 corner centres of the two shells.
    probes=[]
    for sign in (1,-1):
        for p in (5,25.3,48.2,73.4,94.6,107.6,120.3,139):
            probes.append(((1.2 if sign>0 else 133.8,p),(sign,0)))
        for p in (4.8,25.2,59.4,68.2,83,95.2,102.5,128):
            probes.append(((p,1.2 if sign>0 else 143.8),(0,sign)))
        for sy in (1,-1):
            for k in range(1,6):
                dx,dy=sign*cos(k*pi/12),sy*sin(k*pi/12)
                probes.append((((3 if sign>0 else 132)-1.8*dx,
                                (3 if sy>0 else 142)-1.8*dy),(dx,dy)))
    start,end=(-.2,.6) if lid else (-1.2,-.4)
    for depth in (.1,.9,1.5):
        z=4.6+depth if lid else 40.4-depth
        segments=section(mesh,z)
        for origin,direction in probes:
            spans=intervals(segments,origin,direction)
            require(any(abs(a-start)<.012 and abs(b-end)<.012 for a,b in spans),
                    f"整圈止口异常 {origin} {direction} Z={z:g} {spans}")


def check_case(mesh, dimensions, lid):
    # d runs from the back inner wall towards the front. The lid is flipped.
    def y(d):
        return PANEL + d if lid else 145 - PANEL - d

    rim = 4.6 if lid else 40.4
    web_top = 4.2 if lid else rim
    require(dimensions[:2] == (135, 145), f"壳体平面尺寸异常 {dimensions}")
    require(dimensions[2] == (16.2 if lid else rim), f"高度异常 {dimensions}")
    # The former corner beside the tyres now houses a short horn.
    for x, d in ((2.3, 2.3), (130.3, 2.3), (62.2, 140.3), (130.3, 140.3)):
        if x==62.2 and not lid:
            check_clearance(mesh,(PANEL+64.2,y(d)),rim,floor=22.8)
            check_clearance(mesh,(PANEL+64.2,y(110.975)),rim,floor=10.6)
            continue
        check_clearance(mesh, (PANEL+x, y(d)), rim)
        inward = 1 if x < 100 else -1
        check_clearance(mesh, (PANEL+x+2.6*inward, y(d)), rim)
    # Cross both T-junctions. The probe extends from one wall centre to the next.
    main_x = PANEL + 67
    station_x = PANEL + 72.77
    check_web(mesh, "y", main_x, 2.3, 142.7, y(60), web_top)
    check_web(mesh, "x", y(28.6), main_x, PANEL + 94, station_x, web_top)
    check_clearance(mesh, (station_x, y(14)), dimensions[2])
    if not lid:
        for d, centre in ((11.6, 72.77), (40.6, 72.77), (69.7, 73.87)):
            check_slot(mesh, 5.3, d, centre-1.35, centre+1.35)
            check_clearance(mesh, (PANEL+89, y(d)), 26.6)
        for i in range(4):
            x = 15.45*i
            check_slot(mesh, 17.9, 124.7, x, x+14.65)
            check_slot(mesh, 29.1, 64.2, 106.8+i*9.15, 115.15+i*9.15, depth=True)
        for x in (101.7,107.3):
            check_slot(mesh, 28.9, 129, x, x+4.8)
        check_servo(mesh,13.6)
        check_slot(mesh, 38.3, 97, 116.6, 123.5)
        check_slot(mesh, 38.3, 116, 124.3, 131.1)
        check_clearance(mesh, (PANEL+125, y(106)), rim)
        for level in (1.3,14.7,26.9):
            check_slot(mesh,level,14,0,66.6)
            check_slot(mesh,level,60,0,66.6)

    check_register(mesh,lid)
    if lid:
        # Beyond the seam only the complete register surrounds this empty bay.
        check_rings(mesh, [(30,60,6.2,143)], lid=True, start=rim)
        check_rings(mesh,[
            (29,124.7,9.4,58), (35.4,89.3,5.8,31), (103.9,103.4,2.4,15),
            (124.6,90,15,5),
            *((x,111.5,7.2,3) for x in (72,93.1)),
            *((72.5,d,9,6) for d in (11.6,40.6,69.7)),
            *((124,d,6.2,13) for d in (97.3,116.1)),
            *((114,d,13.2,21) for d in (9.5,35.5)),
            *((x,d,16.2,3) for x in (99.8,127.2) for d in (47,72))
        ],lid=True)
    else:
        check_rings(mesh,[
            (12.5,78,10.2,6),(12.5,101,10.2,6),(116,17,12,5),(99,17,12,9),
            (72.77,11.6,5.4,8),(72.77,40.6,5.4,8),(73.87,69.7,5.4,8),
            *((x,129,6,11) for x in (73,95)), *((x,139,21.8,12) for x in (74,94))
        ])
        for point in ((13.9,89),(120,105),(128,105),(99,113)):
            check_clearance(mesh,(PANEL+point[0],y(point[1])),10)
        # Both sides of the main divider must be recessed at the lip tip.
        for sy in (1.2,143.8):
            inward = 1 if sy<2 else -1
            for level,closed in ((38.3,True),(38.5,False)):
                spans=intervals(section(mesh,level),(main_x,sy+.4*inward),(1,0))
                require(any(a<0<b for a,b in spans)==closed, "主隔板止口槽深异常")


def check_spring_seats(mesh):
    # The centre of each Ø8 seat is recessed 0.4 mm between two flat shoulders.
    for i in range(5):
        d = 1.15 + i * (8.38 + RIB)
        check_clearance(mesh, (PANEL + 48, 143.8 - d - 4.19), 9.2, floor=0.8)
        check_slot(mesh, 0.9, 48, d + 1.19, d + 7.19, depth=True)
        for z in (1.3, 5.1, 9.1):
            check_slot(mesh, z, 48, d, d + 8.38, depth=True)
            check_slot(mesh, z, d + 4.19, 37, 58.6)
    for d in (1.15, 24.1):
        check_clearance(mesh, (PANEL + 62.4, 143.8 - d - 11), 9.2, floor=3.8)
        for z in (3.9, 6.5, 9.1):
            check_slot(mesh, z, 62.4, d, d + 22.15, depth=True)
            check_slot(mesh, z, d + 11, 59.4, 65.45)
    # Just above the supports the insert must span all seven lower slots.
    check_slot(mesh, 9.3, 12, 37, 65.45)
    check_slot(mesh, 9.3, 62.4, 1.15, 46.25, depth=True)
    check_slot(mesh, 9.9, 51, 1.15, 46.25, depth=True)
    require(not intervals(section(mesh, 10.1), (PANEL + 51, 143.8), (0, -1)),
            "弹簧盘取件口未打开")


def check_spring_insert(mesh):
    for i in range(4):
        x = 38.1 + i * (5.9625 + RIB)
        for d in (2.25, 24.1):
            check_clearance(mesh, (PANEL + x + 3, 143.8 - d - 10), 6, floor=0.8)
            for z in (0.9, 3.5, 5.9):
                check_slot(mesh, z, d + 10, x, x + 5.9625)
                check_slot(mesh, z, x + 3, d, d + 21.05, depth=True)


def check_servo(mesh, top):
    check_rings(mesh,[(99,106,top,6),(99,117.6,top,4),(70,111,top,15),
                      (99,93,top,11),(112.72,117.17,top,4)])
    for level in wall_sections(PANEL,top):
        check_slot(mesh,level,99,99.7,103.05,depth=True)
        check_slot(mesh,level,99,109.5,116,depth=True)
        check_slot(mesh,level,97,102.15,114.65)
    check_clearance(mesh,(PANEL+108.4,143.8-109.1),top,floor=2)
    check_clearance(mesh,(PANEL+99,143.8-113),top)


def check_drive(mesh,name,top):
    def floor(x,d,z):
        check_clearance(mesh,(PANEL+x,143.8-d),top,floor=z)

    def bore(x,d,dia,depth):
        floor(x,d,top-depth)
        spans=intervals(section(mesh,top-.1),(PANEL+x,143.8-d),(1,0))
        for radius in (-dia/2,dia/2):
            require(any(abs(hit-radius)<.01 for span in spans for hit in span),
                    f"轴孔或齿孔错误 {(x,d,dia)}")
    if name == "电机盘":
        for x,d in ((15,56),(51.6,64),(33,55.85),(33.6,64.15),(16,67),(50.6,53)):
            floor(x,d,6.8)
        check_rings(mesh,[(18,63.75,top,16),(48.6,56.25,top,16)],start=6.8)
        for z in wall_sections(6.8,top):
            check_slot(mesh,z,16,49.55,62.25,depth=True)
            check_slot(mesh,z,50.6,57.75,70.45,depth=True)
            check_slot(mesh,z,33.3,54.25,57.45,depth=True)
            check_slot(mesh,z,33.3,62.55,65.75,depth=True)
        return
    for offset in (0,23):
        if name == "差速齿轮盘":
            floor(49.85,12.2+offset,7.2)
            check_slot(mesh,16.1,12.2+offset,46.65,53.05)
            for d in (6,18):
                bore(57.15,d+offset,5.8,5.8)
            bore(63.15,12.2+offset,3.1,24.4)
        else:
            for x,right,z in ((1.35,9.15,12.2),(9.95,16.75,7.2),
                              (17.55,24.05,11.2),(24.85,28.45,11.4)):
                floor((x+right)/2,12.4+offset,z)
                check_slot(mesh,17.1,12.4+offset,x,right)
            for x in (3.7,7.35):
                bore(x,2.9+offset,2.9,18.8)
            bore(32.15,4.35+offset,5.8,5.8)
            bore(36.75,15.95+offset,13.2,13)
            floor(40,5+offset,11)


def check_tray(mesh, name, dimensions):
    height = dimensions[2]
    require(height == TRAY_HEIGHTS[name], f"托盘打印高度异常 {height}")
    if name in ("减速齿轮盘","差速齿轮盘","电机盘"):
        check_drive(mesh,name,height)
        return
    if name == "舵机托":
        check_servo(mesh,height)
        return
    if name == "弹簧盘":
        require(dimensions[:2] == (27.85, 44.5), f"弹簧盘外形异常 {dimensions}")
        check_spring_insert(mesh)
        return
    x = min(p[0] for f in mesh for p in f)
    y = min(p[1] for f in mesh for p in f)
    check_clearance(mesh, (x + 18, y + 16), height)
    if name == "五金盘":
        check_clearance(mesh, (PANEL+2.3, 143.8-2.3), height)
        for z in (1.3, 7.5, 14.9):
            check_slot(mesh, z, 2.3, 2, 36.2)
            check_slot(mesh, z, 22, 8.45, 46.25, depth=True)
        check_web(mesh, "y", x + 36.25, y + 0.4, y + 45.4, y + 20, height)
        check_spring_seats(mesh)
    if name == "线盘":
        check_web(mesh, "x", y + 0.4, x + 2, x + 65, x + 30, height)
    grips = {
        "电池托": [(7,75),(7,103.7)],
        "收发托": [(113,40.5),(113,79)],
        "按钮托": [(70.5,99),(112.5,93.5)],
        "开关托": [(74,139),(94,139)]
    }
    if name in grips:
        start = {"按钮托": 8.6, "电池托": 10}.get(name, PANEL)
        check_rings(mesh,[(x,d,height,18) for x,d in grips[name]],start=start)
    if name == "电池托":
        check_slot(mesh,9.9,20,74.65,103.95,depth=True)
        check_slot(mesh,9.9,10,81,97.6,depth=True)
    if name == "按钮托":
        for level in (1.3, 4.9, 8.5):
            check_slot(mesh, level, 101.9, 88.35, 118.45, depth=True)
            check_slot(mesh, level, 72, 110.1, 112.82, depth=True)
            check_slot(mesh, level, 103.4, 97.45, 113.55)
    if name == "收发托":
        check_clearance(mesh, (PANEL+130.3, 143.8-2.3), height)
        check_slot(mesh, 13.1, 14, 98.05, 128.95)
        check_slot(mesh, 10.7, 49, 96.05, 130.95)
    if name == "开关托":
        check_slot(mesh, 9.9, 139.5, 80.5, 87.8)


def main():
    paths = sorted(PRINT.glob("*.stl"))
    missing = {"底盒", "上盖", *TRAY_HEIGHTS} - {p.stem for p in paths}
    require(not missing, f"缺少打印文件 {missing}")
    for path in paths:
        try:
            mesh = read_mesh(path)
            dimensions, volume = check_mesh(mesh)
            if path.stem in {"底盒", "上盖"}:
                check_case(mesh, dimensions, path.stem == "上盖")
            elif path.stem in TRAY_HEIGHTS:
                check_tray(mesh, path.stem, dimensions)
            print(f"{path.name}  {dimensions} mm  {len(mesh)} triangles  {volume:.2f} mm³  OK")
        except ValueError as exc:
            raise ValueError(f"{path.name} {exc}") from exc


if __name__ == "__main__":
    main()
