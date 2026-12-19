"""Check the bearing faces against PCA10184 rev 0.7.0 mask apertures."""
import math
import re
from pathlib import Path

import FreeCAD as App
import Part


def mask_boxes(path):
    # The two rotated rounded-rectangle macros are bounded by these inch sizes.
    sizes = {93: (.0315, .013), 95: (.013, .0315)}
    region = None
    x = y = 0
    data = path.read_text()
    assert '%FSLAX24Y24*%' in data and '%MOIN*%' in data
    for line in data.splitlines():
        aperture = re.match(r'%ADD(\d+)[CRO],([\d.]+)(?:X([\d.]+))?', line)
        if aperture:
            sizes[int(aperture[1])] = float(aperture[2]), float(aperture[3] or aperture[2])
            continue
        if re.fullmatch(r'D[1-9]\d+\*', line):
            tool = int(line[1:-1])
        if line == 'G36*':
            region = []
        if line == 'G37*':
            xs, ys = zip(*region)
            yield min(xs), min(ys), max(xs), max(ys)
            region = None
        op = re.fullmatch(r'(?:X(-?\d+))?(?:Y(-?\d+))?(?:I(-?\d+)J(-?\d+))?D0([123])\*', line)
        if not op:
            continue
        if op[1]:
            x = int(op[1])*.00254
        if op[2]:
            y = int(op[2])*.00254
        if region is not None:
            region.append((x, y))
        elif op[5] == '3' and tool != 137:  # D137 is the six mounting holes.
            dx, dy = (v*12.7 for v in sizes[tool])
            yield x-dx, y-dy, x+dx, y+dy
        elif op[5] == '1':
            # Outside the filled regions, this artwork only draws circular strokes.
            assert op[3] and op[4], line
            dx, dy = int(op[3])*.00254, int(op[4])*.00254
            radius = math.hypot(dx,dy) + max(sizes[tool])*12.7
            yield x+dx-radius, y+dy-radius, x+dx+radius, y+dy+radius


def check_mask(side, faces, height, usb_rows):
    source = Path(__file__).resolve().parents[1] / 'references' / ('400861.' + side)
    boxes = list(mask_boxes(source))
    assert len(boxes) == {'GTS': 1153, 'GBS': 41}[side], 'Check mask revision'
    if side == 'GBS':
        # The inner USB row is supported. Keep the outer row clear of the base.
        boxes = [b for b in boxes if b[2] < 9 and any(abs((b[1]+b[3])/2-y) < 5 for y in usb_rows)]
        assert len(boxes) == 12
        supported = [box for box in boxes if box[0] > 5]
        assert len(supported) == 8
        for left,bottom,right,top in supported:
            pad = Part.makePlane(.2,.2,App.Vector((left+right)/2-.1,(bottom+top)/2-.1,height))
            assert abs(sum(face.common(pad).Area for face in faces)-pad.Area) < 1e-7
        boxes = [box for box in boxes if box not in supported]
    for left, bottom, right, top in boxes:
        for face in faces:
            bounds = face.BoundBox
            if left > bounds.XMax or right < bounds.XMin or bottom > bounds.YMax or top < bounds.YMin:
                continue
            pad = Part.makePlane(right-left, top-bottom, App.Vector(left,bottom,height))
            assert face.common(pad).Area < 1e-7, (side, left, bottom, right, top)
    if side == 'GBS':
        return {'supported_centers':len(supported),'clear_apertures':len(boxes)}
    return len(boxes)
