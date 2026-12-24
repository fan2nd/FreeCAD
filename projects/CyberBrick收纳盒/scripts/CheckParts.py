"""Place temporary meshes from the manufacturer's binary STL files. Units are mm."""
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import numpy as np


BINARY_STL = np.dtype([('normal', '<f4', 3), ('points', '<f4', (3, 3)), ('attr', '<u2')])
# Signed source axes mapped to box X, depth from the back, and Z.
# All positions give the lower bounds of the oriented mesh in this local frame.
PLACEMENTS = [
    ('减速电机一', 'Reducer', (3, -1, 2), (7.1, .65, 1.2)),
    ('减速电机二', 'Reducer', (3, -1, 2), (7.1, 24.75, 1.2)),
    ('差速器', 'LA026', (3, -1, 2), (.8, 48.895, 1.2)),
    ('锂电池一', 'PC003', (-2, -1, 3), (14.9, 75.1, 3.2)),
    ('锂电池二', 'PC003', (-2, -1, 3), (14.9, 75.1, 22)),
    *[(f'轮胎{i+1}', 'LA027', (1, -2, 3), (.44+13.92*(i%2)+29.3*(i//2), 107.9, 1.2))
      for i in range(4)],
    ('双轴一', 'XA011', (2, -3, 1), (68.83, .6, 1.2)),
    ('双轴二', 'XA011', (2, -3, 1), (68.83, 29.6, 1.2)),
    ('单轴', 'XA009', (2, -3, 1), (67.93, 58.7, 1.2)),
    ('干电池盒', 'XA012', (1, 3, 2), (94.85, .8, 1.2)),
    ('接收与主控', 'XA004', (2, 1, 3), (98.5, 8, 20.25)),
    ('发射与主控', 'XA005', (1, -2, 3), (96.5, 44, 20.35)),
    ('舵机一', 'PG002-PG001.stl', (1, 3, 2), (68.155, 87.99, 1.2)),
    # The reference mesh measures 12.00122 mm across the servo casing.
    ('舵机二', 'PG002-PG001.stl', (1, 3, 2), (68.155, 87.99, 13.202)),
    ('按钮', 'XA008', (2, 1, 3), (98, 88.9, 27.2)),
    ('三位开关', 'XA010', (1, -2, 3), (69.05, 91.4, 27.2)),
    ('电源开关一', 'XA007', (-3, 1, 2), (68.15, 121.65, 1.4)),
    ('电源开关二', 'XA007', (-3, 1, 2), (68.15, 121.65, 23.2)),
    ('灯光集线板', 'XA006', (-1, 2, 3), (121.6, 87.7, 1.2)),
    *[(f'灯珠{i*2+j+1}', 'KB003', (1, 3, 2) if i==0 else (-1, -3, 2),
       (117.1+7.6*j, 94.3+18.8*i, 36.99)) for i in range(2) for j in range(2)],
]
NOTES = {
    'AA050': '100 颗螺丝在通仓内散放，采用刚体模拟的姿态，实物堆高随装入方式而变。',
    'BB007': '小簧单根放置，下层 2 根在垫高槽中，上层 8 根在可取盘中。',
    'BB016': '大簧 5 根横放，槽底局部下沉，逐根隔离。',
    'KB003': '仅灯板与灯珠，模型省略固定引线、插头，灯板底面比焊点高 0.01 mm。',
    'Reducer': '电机与减速箱按组合件摆放，剔除原 STL 中 Z 小于 -35.6 的尾线及插头，实际需回弯。',
    'PC003': '仅检查 Y 不超过 99.75 的电池本体，线束和插头单独理线。',
    'LA027': '原 STL 厚 13.7、直径 33.6，两条一组，另按标称 13.85 校核。',
    'XA012': '模型只含一段引线，实际插头及完整线束需试放。',
    'PG002-PG001.stl': '两只舵机共用官方模型，含引线短段，未装舵臂。',
    'XA004': '主控已插在接收板上。',
    'XA005': '主控已插在发射板上。',
}


def hardware_placements(floor, archive):
    """Return entries for CheckParts.PLACEMENTS with X, depth, Z lower bounds."""
    rows = []

    # Four columns, five discs apiece. Original CA001 mesh is Ø4 x 2.
    for i in range(20):
        rows.append((f'套件磁铁{i+1}', 'CA001', (1, -2, 3),
                     (12.1 + 5 * (i // 5), 3.275, floor + 2 * (i % 5))))

    # Poses were settled in the screw bin, in mm from its front left floor
    # corner. Local Y here points towards the back, as in the FreeCAD view.
    source = Path(archive.filename).parent / 'AA050.csv'
    poses = np.loadtxt(source, delimiter=',')
    if poses.shape != (100, 7) or not np.isfinite(poses).all():
        raise ValueError('螺丝姿态表应包含 100 组中心坐标和单位四元数')
    if not np.allclose(np.linalg.norm(poses[:, 3:], axis=1), 1):
        raise ValueError('螺丝旋转四元数未归一化')
    vertices = read_part(archive, 'AA050')['points'].reshape(-1, 3).astype(float)
    vertices -= (vertices.min(0) + vertices.max(0)) / 2
    for i, (x, y, z, w, a, b, c) in enumerate(poses.tolist(), 1):
        # Unit quaternion (w,a,b,c) to world rotation.
        skew = np.array([[0, -c, b], [c, 0, -a], [-b, a, 0]])
        matrix = np.eye(3) + 2 * (w * skew + skew @ skew)
        points = vertices @ matrix.T + (x, y, z)
        xmin, ymin, zmin = points.min(0)
        xmax, ymax, zmax = points.max(0)
        if min(xmin, ymin, zmin, 35.05-xmax, 36.05-ymax, 13.8-zmax) < 0:
            raise ValueError(f'螺丝 {i} 超出散装格')
        low = (1.15+xmin, 46.25-ymax, floor+zmin)
        rows.append((f'螺丝{i}', 'AA050', matrix.tolist(), low))
    return rows


def coil_placements(archive, slots, shelf, roof):
    """Fit the manufacturer meshes in the actual lanes without compressing them."""
    result, checks = [], []
    for i, (key, left, back, right, front, z) in enumerate(slots, 1):
        w, d = right-left, front-back
        axes = (3, -1, 2) if w > d else (1, 3, 2)
        _, size = orient(read_part(archive, key), axes, (0,0,0))
        dx, dy = (w-float(size[0]))/2, (d-float(size[1]))/2
        clearance = (shelf if z < shelf else roof) - z - float(size[2])
        if min(dx,dy) < .18 or clearance < .39:
            raise ValueError(f'{key} 槽 {i} 净空不足 {dx}, {dy}, {clearance}')
        result.append((f'弹簧{i}', key, axes, (left+dx, back+dy, z)))
        checks.append(dict(slot=i, model=key, side_x=round(dx,4), side_d=round(dy,4),
                           overhead=round(clearance,4)))
    assert sum(row[1]=='BB016' for row in result)==5
    assert sum(row[1]=='BB007' for row in result)==10
    return result, checks


def read_part(archive, key):
    name, = [n for n in archive.namelist() if n.lower().endswith('.stl') and key in n]
    data = archive.read(name)
    count = int.from_bytes(data[80:84], 'little')
    if not count or len(data) != 84 + count * BINARY_STL.itemsize:
        raise ValueError(f'模型不是完整的二进制 STL：{name}')
    facets = np.frombuffer(data, BINARY_STL, offset=84)
    points = facets['points']
    if key == 'Reducer':
        facets = facets[points[:, :, 2].min(axis=1) >= -35.601]
    elif key == 'PC003':
        facets = facets[points[:, :, 1].max(axis=1) <= 99.751]
    return facets


def orient(facets, axes, low):
    # Local depth increases toward the front. World Y runs the other way.
    matrix = np.asarray(axes)
    if matrix.ndim == 1:
        matrix = np.eye(3)[np.abs(axes)-1] * np.sign(axes)[:, None]
        matrix[1] *= -1
    if np.linalg.det(matrix) < 0:
        raise ValueError(f'料位坐标发生镜像 {axes}')
    out = facets.copy()
    out['normal'] = facets['normal'] @ matrix.T
    # Rotate in double precision before rounding remote STL origins to float32.
    pts = facets['points'] @ matrix.T
    extent = np.ptp(pts, axis=(0, 1))
    x, d, z = low
    pts += np.array([1.2+x, 143.8-d-extent[1], z]) - pts.min(axis=(0, 1))
    out['points'] = pts
    return out, extent


def sample(facets):
    """Retain vertex coverage in a 0.2 mm grid and centroids of large facets."""
    vertices = facets['points']
    pts = vertices.reshape(-1, 3)
    grid = np.floor(pts / .2).astype(np.int64)
    keys = grid @ [1, 1024, 1024**2]
    _, ix = np.unique(keys, return_index=True)
    large = np.any(np.ptp(vertices, axis=1) > 1, axis=1)
    return np.vstack((pts[ix], vertices[large].mean(axis=1)))


def horizontal_faces(shape):
    """XY projections of triangles intersected by vertical rays."""
    pts, faces = shape.tessellate(.04)
    tri = np.array([(p.x, p.y, p.z) for p in pts])[np.asarray(faces)]
    u, v = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    det = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
    valid = np.abs(det) > 1e-9
    return (tri.min(axis=1)[valid], tri.max(axis=1)[valid],
            tri[valid, 0], u[valid], v[valid], det[valid])


def first_intrusion(pts, shape, surface):
    """Screen by ray parity, then confirm suspected intrusions against the BRep."""
    import FreeCAD as App
    lo, hi, origin, edge1, edge2, det = surface
    nearby = ((lo[:, :2] <= pts[:, :2].max(axis=0)).all(axis=1) &
              (hi[:, :2] >= pts[:, :2].min(axis=0)).all(axis=1))
    if not nearby.any() or hi[nearby, 2].max() <= pts[:, 2].min()+.01:
        return None
    x, y, z = pts.T.astype(float)
    # Avoid triangle seams. Points on horizontal supporting faces are contacts.
    x += .000011
    y += .000017
    inside = np.zeros(len(x), bool)
    contact = np.zeros(len(x), bool)
    for i in np.flatnonzero(nearby):
        a, b, o, u, v = lo[i], hi[i], origin[i], edge1[i], edge2[i]
        j = np.flatnonzero((x >= a[0]) & (y >= a[1]) & (x <= b[0]) &
                           (y <= b[1]) & (z <= b[2]+.01))
        if not len(j):
            continue
        dx, dy = x[j]-o[0], y[j]-o[1]
        s = (dx*v[1]-dy*v[0])/det[i]
        t = (dy*u[0]-dx*u[1])/det[i]
        hit = (s >= 0) & (t >= 0) & (s+t <= 1)
        dz = o[2] + s*u[2] + t*v[2] - z[j]
        inside[j[hit & (dz > 0)]] ^= True
        contact[j[hit & (np.abs(dz) < .01)]] = True
    for p in pts[inside & ~contact]:
        if shape.isInside(App.Vector(*p.tolist()), .01, False):
            return p.astype(float).round(3).tolist()
    return None


def inspect_parts(root, solids, doc, hardware_floor, slots, shelf, roof):
    """Return temporary preview features and a JSON-compatible placement report."""
    import Mesh
    path = Path(root)/'references'/'Cyber_Brick_Hardware_Kit_Solid_Model.zip'
    surfaces = [horizontal_faces(s) for s in solids]
    rows, objects, intrusions = [], [], []
    with ZipFile(path) as archive, TemporaryDirectory() as folder:
        file = Path(folder)/'Placed.stl'
        coils, checks = coil_placements(archive, slots, shelf, roof)
        for label, key, axes, low in PLACEMENTS + hardware_placements(hardware_floor, archive) + coils:
            placed, size = orient(read_part(archive, key), axes, low)
            points = sample(placed)
            for index, (solid, surface) in enumerate(zip(solids, surfaces)):
                hit = first_intrusion(points, solid, surface)
                if hit:
                    intrusions.append(dict(part=label, shell=index, world_xyz=hit))
            rows.append(dict(part=label, model=key, axes=axes, min_xdz=low,
                             size_xdz=np.round(size.astype(float), 3).tolist(), samples=len(points)))
            file.write_bytes(bytes(80) + len(placed).to_bytes(4, 'little') + placed.tobytes())
            obj = doc.addObject('Mesh::Feature', 'Hardware')
            obj.Label = label
            obj.Mesh = Mesh.Mesh(str(file))
            color = (.42, .46, .5) if key != "LA027" else (.17, .19, .22)
            if key in ('XA004', 'XA005'):
                color = (.15, .57, .45)
            elif key == 'PC003':
                color = (.22, .52, .89)
            elif key in ('Reducer', 'LA026'):
                color = (.80, .83, .86)
            elif key in ('KB003', 'XA006'):
                color = (.96, .69, .19)
            elif key in ('CA001', 'AA050', 'BB007', 'BB016'):
                color = (.76, .8, .85)
            obj.ViewObject.ShapeColor = color
            objects.append(obj)
    return objects, dict(placements=rows, notes=NOTES, intrusions=intrusions, spring_gaps_mm=checks,
                         method='原包 STL 顶点按 0.2 mm 方格抽样并补大三角形中心。沿竖直射线筛选，BRep 核查疑似穿入点。shell 自 0 编号。不能替代完整碰撞、装取路径和实装检查。')
