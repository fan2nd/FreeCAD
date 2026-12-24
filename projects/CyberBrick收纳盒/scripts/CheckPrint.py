"""Read the binary print STLs independently of FreeCAD. Coordinates in mm."""
from collections import defaultdict
from math import isfinite
from pathlib import Path
import struct


PRINT = Path(__file__).resolve().parents[1] / "print"
TRAY_HEIGHTS = {"五金盘": 15, "弹簧盘": 6, "线盘": 19, "电池托": 22.4, "收发托": 24.6,
                "按钮托": 17.2, "开关托": 21.4}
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


def check_web(mesh, axis, center, start, end, station, height):
    """Check connection to adjacent walls, width and open space at one station."""
    along, across = ((1, 0), (0, 1)) if axis == "x" else ((0, 1), (1, 0))
    for z in (PANEL + 0.1, PANEL + int((height - PANEL) / (2 * LAYER)) * LAYER + 0.1,
              height - 0.1):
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


def check_case(mesh, dimensions, lid):
    # d runs from the back inner wall towards the front. The lid is flipped.
    def y(d):
        return PANEL + d if lid else 145 - PANEL - d

    rim = 4.6 if lid else 40.4
    web_top = 4.2 if lid else rim
    require(dimensions[:2] == (135, 145), f"壳体平面尺寸异常 {dimensions}")
    require(dimensions[2] == (16.2 if lid else rim), f"高度异常 {dimensions}")
    # Probe the full height of each former closure seat, including the
    # offset one beside the tyre bays. Only the flat panel may remain.
    for x, d in ((2.3, 2.3), (130.3, 2.3), (62.2, 140.3), (130.3, 140.3)):
        check_clearance(mesh, (PANEL+x, y(d)), rim)
        inward = 1 if x < 100 else -1
        check_clearance(mesh, (PANEL+x+2.6*inward, y(d)), rim)
    # Cross both T-junctions. The probe extends from one wall centre to the next.
    main_x = PANEL + 67
    station_x = PANEL + 72.77
    check_web(mesh, "y", main_x, 0.6, 144.4, y(60), web_top)
    check_web(mesh, "x", y(28.6), main_x, PANEL + 94, station_x, web_top)
    check_clearance(mesh, (station_x, y(14)), dimensions[2])
    if not lid:
        for d, centre in ((11.6, 72.77), (40.6, 72.77), (69.7, 73.87)):
            check_slot(mesh, 5.3, d, centre-1.35, centre+1.35)
            check_clearance(mesh, (PANEL+89, y(d)), 26.6)
        for x in (0, 29.3):
            check_slot(mesh, 17.9, 124.7, x, x+28.5)
        check_slot(mesh, 38.3, 97, 116.6, 123.5)
        check_slot(mesh, 38.3, 116, 124.3, 131.1)
        check_clearance(mesh, (PANEL+125, y(106)), rim)
        # The motor tray is carried by a 1.2 mm ledge on the left of the divider.
        for z in (1.3, 14.7, 28.1, 28.3):
            spans = intervals(section(mesh, z), (0, y(14)), (1, 0))
            left = main_x - RIB / 2 - (1.2 if z < 28.2 else 0)
            require(any(abs(a - left) < TOL and abs(b - main_x - RIB / 2) < TOL
                        for a, b in spans), f"电机托边 Z={z:g} 宽度异常 {spans}")

    # Probe all four locating lips at their root, middle and tip. Origins
    # are on the nominal inner walls, with positive distances into the box.
    forward = 1 if lid else -1
    probes = [((1.2, y(118)), (1, 0)), ((133.8, y(100)), (-1, 0)),
              ((82, y(0)), (0, forward)), ((30, y(142.6)), (0, -forward))]
    for depth in (0.1, 0.9, 1.5):
        segments = section(mesh, rim + forward * depth)
        for origin, direction in probes:
            spans = intervals(segments, origin, direction)
            start, end = (0.2, 1.0) if lid else (-PANEL, 0)
            require(any(abs(a - start) < TOL and abs(b - end) < TOL for a, b in spans),
                    f"止口配合异常 {origin} 伸入 {depth} mm {spans}")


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


def check_tray(mesh, name, dimensions):
    height = dimensions[2]
    require(height == TRAY_HEIGHTS[name], f"托盘打印高度异常 {height}")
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
            check_slot(mesh, z, 2.3, 1.15, 36.2)
        check_web(mesh, "y", x + 36.25, y + 0.4, y + 46.3, y + 20, height)
        check_spring_seats(mesh)
    if name == "线盘":
        check_web(mesh, "x", y + 0.4, x + 0.9, x + 65, x + 30, height)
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
