"""Independent binary STL regression for the supplied F103 tray, in mm."""
from collections import defaultdict
from math import isfinite, pi, sqrt
from pathlib import Path
import struct


STL = Path(__file__).resolve().parents[1] / "print" / "底盒.stl"
TOL = 1e-4  # STL coordinates are single precision.
LAYER = 0.2
HEIGHT = 15.2
HALF_TAB = 2.04
SLOT = 1.0
ROOT_R = 0.45


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_mesh(path):
    data = path.read_bytes()
    require(len(data) >= 84, "STL 文件头不完整")
    count, = struct.unpack_from("<I", data, 80)
    require(count and len(data) == 84 + 50 * count, "二进制 STL 三角面数错误")
    return [(r[3:6], r[6:9], r[9:12]) for r in struct.iter_unpack("<12fH", data[84:])]


def check_shell(mesh):
    edges = defaultdict(list)
    volume6 = bottom_area = 0.0
    for i, (a, b, c) in enumerate(mesh):
        require(all(map(isfinite, a + b + c)), f"三角面 {i} 含无效坐标")
        x, y, z = a
        u, v, w = b[0]-x, b[1]-y, b[2]-z
        p, q, r = c[0]-x, c[1]-y, c[2]-z
        nx, ny, nz = v*r-w*q, w*p-u*r, u*q-v*p
        require((nx, ny, nz) != (0, 0, 0), f"三角面 {i} 退化")
        volume6 += x*nx + y*ny + z*nz
        if w == r == 0:
            require(abs(z - round(z/LAYER)*LAYER) < TOL, f"水平面 Z={z} 未落在整层")
            if abs(z) < TOL:
                bottom_area -= nz/2
            else:
                require(nz > 0, f"底板上方存在向下的水平面 {a}")
        for start, end in ((a, b), (b, c), (c, a)):
            edges[min(start, end), max(start, end)].append((i, start < end))

    adjacent = [[] for _ in mesh]
    for edge, faces in edges.items():
        require(len(faces) == 2 and faces[0][1] != faces[1][1], f"非封闭或方向错误的边 {edge}")
        i, j = faces[0][0], faces[1][0]
        adjacent[i].append(j)
        adjacent[j].append(i)
    todo, seen = [0], {0}
    while todo:
        for j in adjacent[todo.pop()]:
            if j not in seen:
                todo.append(j)
                seen.add(j)
    require(len(seen) == len(mesh) and volume6 > 0, "网格分离或有向体积非正")
    axes = zip(*(p for triangle in mesh for p in triangle))
    limits = [coord for axis in axes for coord in (min(axis), max(axis))]
    target = (-28.2, 28.2, -13, 13, 0, HEIGHT)
    require(all(abs(a-b) < TOL for a, b in zip(limits, target)), f"打印范围异常 {limits}")
    # Allow chord error on the four R1.5 arcs of the bed contact.
    require(abs(bottom_area - (56.4*26 - (4-pi)*1.5**2)) < 0.25, "外底面未完整贴台")
    return volume6/6


def section(mesh, z):
    """Horizontal intersection segments, sampled between layer boundaries."""
    lines = []
    for a, b, c in mesh:
        if min(a[2], b[2], c[2]) <= z < max(a[2], b[2], c[2]):
            line = []
            for p, q in ((a, b), (b, c), (c, a)):
                if (p[2] > z) != (q[2] > z):
                    t = (z-p[2]) / (q[2]-p[2])
                    line.append((p[0]+t*(q[0]-p[0]), p[1]+t*(q[1]-p[1])))
            lines.append(line)
    return lines


def check_line(lines, z, axis, station, expected, tol=TOL):
    """Compare all material entry and exit positions on one cross-section."""
    hits = []
    for p, q in lines:
        if (p[axis] > station) != (q[axis] > station):
            t = (station-p[axis]) / (q[axis]-p[axis])
            hits.append(p[1-axis] + t*(q[1-axis]-p[1-axis]))
    hits.sort()
    require(len(hits) == len(expected) and all(abs(a-b) < tol for a, b in zip(hits, expected)),
            f"Z={z} {'XY'[axis]}={station} 截线异常，实测 {hits}，目标 {expected}")
    return hits


def check_sections(mesh):
    for z in (0.1, 1.1):
        lines = section(mesh, z)
        check_line(lines, z, 0, 0, (-13, 13))
        check_line(lines, z, 1, 0, (-28.2, 28.2))
    wall = (-13, -11.8, 11.8, 13)
    for z in (1.3, 6.3, 11.1, 11.3, 12.5):
        lines = section(mesh, z)
        # Each loop has a clear core, a longitudinal rail and two wall returns.
        rails = (-13, -11.8, -10.9, -10.1, 10.1, 10.9, 11.8, 13)
        ends = (-25.4, -24.6, -11.6, -10.8, 10.8, 11.6, 24.6, 25.4)
        for sign in (-1, 1):
            check_line(lines, z, 0, sign*18, rails if z < 11.2 else wall)
            returns = ends if z < 11.2 else ()
            check_line(lines, z, 1, sign*11.4, (-28.2, -27, *returns, 27, 28.2))
    # Check both concentric R1.5/R0.3 arcs above the seat.
    rim = section(mesh, 12.5)
    outer = 26.7 + sqrt(1.5**2 - 0.18**2)
    inner = 26.7 + sqrt(0.3**2 - 0.18**2)
    for side in (-11.68, 11.68):
        check_line(rim, 12.5, 1, side, (-outer, -inner, inner, outer), 0.03)
    for z in (8.3, 8.5, 8.7, 9.5, 9.7, 12.5):
        lines = section(mesh, z)
        usb = (-28.2, -27) if z < 8.4 else ()
        swd = (27, 28.2) if z < 9.6 else ()
        check_line(lines, z, 1, 0, usb+swd)
        for x in (-5.5, 5.5):
            check_line(lines, z, 0, x, wall if z < 8.6 else ())
    # Pass through each opening above the lower arcs and below the upper arcs.
    corner = sqrt(1.5**2 - 0.9**2)
    y, x = 11.5 + corner, 26.7 + corner
    for axis, pos, bound, half, z, radius in (
        (0, -27.6, y, 9, 10.3, 1), (0, 27.6, y, 7.2, 11.3, 1),
        (1, -12.4, x, 9, 10.9, 1.6), (1, 12.4, x, 9, 10.9, 1.6),
    ):
        tab = (-HALF_TAB, HALF_TAB) if axis == 1 else ()
        check_line(section(mesh, z), z, axis, pos, (-bound, -half, *tab, half, bound), 0.03)
        # Both top radii must flare away from the opening at the rim.
        lip = half + radius - sqrt(radius**2 - (radius-0.1)**2)
        check_line(rim, 12.5, axis, pos, (-bound, -lip, *tab, lip, bound), 0.03)


def check_tabs(mesh):
    """Check both root fillets, free spring arms and 45-degree hook faces."""
    for z in (1.3, 1.9, 2.1, 2.3, 2.5, 5.3, 8.5):
        lines = section(mesh, z)
        gaps = ()
        if z > 2:
            offset = ROOT_R - sqrt(ROOT_R**2 - max(0, 2 + ROOT_R - z)**2)
            a, b = HALF_TAB + offset, HALF_TAB + SLOT - offset
            gaps = (-b, -a, a, b)
        for y in (-12.9, -12.4, -11.9, 11.9, 12.4, 12.9):
            end = 26.7 + sqrt(1.5**2 - (abs(y)-11.5)**2)
            check_line(lines, z, 1, y, (-end, *gaps, end), 0.02)

    # The narrowest part of each release slot is the 0.1 mm flat at its root.
    for left, right in ((HALF_TAB, HALF_TAB+SLOT), (-HALF_TAB-SLOT, -HALF_TAB)):
        check_clear(mesh, "卡扣根部槽底", ((left+ROOT_R, right-ROOT_R), (-14, 14), (2, HEIGHT)))
        check_clear(mesh, "卡扣断缝", ((left, right), (-14, 14), (2+ROOT_R, HEIGHT)))
    for span in ((-6.9, -HALF_TAB), (HALF_TAB, 6.9)):
        check_clear(mesh, "卡扣两侧取板口", (span, (-14, 14), (8.6, HEIGHT)))

    # Sample every layer from the bottom panel through the top chamfer.
    for layer in range(6, round(HEIGHT/LAYER)):
        z = (layer+0.5)*LAYER
        reach = max(0, min(z-13, 1, HEIGHT-z))
        inside = 11.8 - reach
        lines = section(mesh, z)
        for x in (-2, 0, 2):
            hits = check_line(lines, z, 0, x, (-13, -inside, inside, 13))
            if 14 < z < 14.2:
                # Even with 0.37 mm lateral board travel both hooks must overlap.
                overlap = 22.86/2 - max(-hits[1], hits[2])
                require(overlap-0.37 >= 0.26-TOL, f"卡扣最小搭接不足，X={x}")
        if z > 12.6:
            for y in (-12.4, 12.4):
                check_line(lines, z, 1, y, (-HALF_TAB, HALF_TAB))
    check_clear(mesh, "PCB 装板间隙", ((-2, 2), (-11.8, 11.8), (11.2, 13)))


def check_clear(mesh, label, bounds):
    """Clip every facet to the open clearance box, including between sample layers."""
    for triangle in mesh:
        poly = triangle
        for axis, (low, high) in enumerate(bounds):
            for sign, edge in ((1, low), (-1, high)):
                clipped = []
                prev = poly[-1]
                u = sign*(prev[axis]-edge)-TOL
                for point in poly:
                    v = sign*(point[axis]-edge)-TOL
                    if (u > 0) != (v > 0):
                        clipped.append(tuple(a+(b-a)*u/(u-v) for a, b in zip(prev, point)))
                    if v > 0:
                        clipped.append(point)
                    prev, u = point, v
                poly = clipped
                if not poly:
                    break
            if not poly:
                break
        require(not poly, f"{label} 有残留材料 {poly}")


def main():
    mesh = read_mesh(STL)
    volume = check_shell(mesh)
    check_sections(mesh)
    check_clear(mesh, "排针区", ((-25.4, 25.4), (-9.5, 9.5), (1.2, 11.2)))
    check_clear(mesh, "Type-C 口", ((-29, -26.9), (-7.5, 7.5), (8.4, 13)))
    check_clear(mesh, "SWD 口", ((26.9, 29), (-5.7, 5.7), (9.6, 13)))
    check_tabs(mesh)
    print(f"{STL.name}  {len(mesh)} 面，{volume:.2f} mm³，单一闭壳，"
          f"{round(HEIGHT/LAYER)} 层，承托、卡扣与通道检查通过")


if __name__ == "__main__":
    main()
