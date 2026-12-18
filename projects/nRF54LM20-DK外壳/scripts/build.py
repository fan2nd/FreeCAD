"""Run in FreeCAD GUI with runpy.run_path, using PCA10184 rev 0.7.0 coordinates."""
from pathlib import Path
import csv
import math
import json
import runpy

import FreeCAD as App
import FreeCADGui as Gui
import MeshPart
import Part
import Sketcher
from PySide import QtCore

root = Path(__file__).resolve().parents[1]
for folder in ('models', 'print', 'previews', 'reports'):
    (root / folder).mkdir(exist_ok=True)
doc = App.newDocument('Nrf54LM20DK')
doc.Label = 'nRF54LM20 DK 外壳'
V = App.Vector
with (root / 'references/400861_Pick_And_Place.csv').open(encoding='latin1') as source:
    centers = {r[0]: (float(r[4]), float(r[5])) for r in csv.reader(source)
               if len(r) == 8 and r[2] == 'TopLayer'}
mount_refs = ('H1','H3','H5')
pin_refs = ('H2','H4','H6')
mounts = [centers[h] for h in mount_refs]
locators = [centers[h] for h in pin_refs]
params = doc.addObject('Spreadsheet::Sheet', 'Dims')
params.Label = '外壳参数'
rows = [
    ('外壳高度', 20, 'Height', '含上盖'),
    ('最高排针高度', 9.906, 'HeaderH', 'P17 由官方板内模型量取'),
    ('针尖最小下沉', .4, 'TipMin', '向下整层确定底厚'),
    ('打印层高', .2, 'LayerH', '含首层'),
    ('脚垫高度', 2.6, 'FootH', '实测'),
    ('板厚', 1.6, 'BoardT', '官方标称'),
    ('脚垫槽底厚', '=floor((Height-FootH-BoardT-HeaderH-TipMin)/LayerH)*LayerH', 'FloorT', '底座外面为零'),
    ('板底高度', '=FloorT+FootH', 'BoardZ', '底座分型面'),
    ('板面高度', '=BoardZ+BoardT', 'FaceZ', '上盖柱端面'),
    ('USB 净高', 4.0, 'UsbH', '板面至内顶，设计值'),
    ('盖内高度', '=FaceZ+UsbH', 'Ceiling', '相对底座外面'),
    ('针尖下沉', '=Height-FaceZ-HeaderH', 'TipGap', '最高排针至壳面'),
    ('顶厚', '=Height-Ceiling', 'RoofT', '上盖外面朝下打印'),
    ('承压厚度', 1.2, 'SeatT', '螺丝头至板底'),
    ('沉孔深', '=BoardZ-SeatT', 'SeatD', '至第一层桥接承压面'),
    ('螺丝直径', 2.6, 'ScrewD', 'HB2.6 平尾自攻'),
    ('螺丝头下长', 6, 'ScrewL', '按头下长计算，需实测'),
    ('头径', 4.5, 'HeadD', 'Vault 237CEAF2'),
    ('头高', 1.8, 'HeadH', 'Vault 237CEAF2'),
    ('旋入长度', '=ScrewL-SeatT-BoardT', 'Engage', '名义值'),
    ('导孔深', 4.2, 'PilotDepth', '由柱端向上盖内'),
    ('导孔直径', 2.1, 'PilotD', '试配初值'),
    ('螺杆过孔直径', 2.9, 'ThroughD', '底座'),
    ('沉孔直径', 5.2, 'HeadClear', '两层交错桥接'),
    ('定位销直径', 2.9, 'PinD', '、'.join(pin_refs)),
    ('定位销高度', 1.4, 'PinH', '自板底起'),
    ('外壳长度', 154, 'CaseL', '记录值，见轮廓草图'),
    ('外壳宽度', 69, 'CaseW', '记录值，见轮廓草图'),
    ('纸盒内长', 155, 'BoxL', '用户提供'),
    ('纸盒内宽', 70, 'BoxW', '用户提供'),
    ('排线上净空', 2, 'FlexAbove', '板面至槽顶，设计值'),
    ('纸盒内高', 21, 'BoxH', '用户提供'),
]
for col, label in zip('ABCD', ['参数', '数值', '单位', '说明']):
    params.set(col+'1', label)
for i, (label, value, alias, note) in enumerate(rows, 2):
    for col, content in zip('ABCD', [label, str(value), 'mm', note]):
        params.set(col+str(i), content)
    params.setAlias('B'+str(i), alias)
params.setColumnWidth('A', 160)
params.setColumnWidth('D', 340)
doc.recompute()


def body(name, label):
    item = doc.addObject('PartDesign::Body', name)
    item.Label = label
    return item


def dimension(item, field, value):
    if isinstance(value, str):
        item.setExpression(field, '(' + value + ') * 1 mm')
    else:
        setattr(item, field, value)


def profile(owner, name, label, z):
    sk = owner.newObject('Sketcher::SketchObject', name)
    sk.Label = label
    if isinstance(z, str):
        dimension(sk, 'Placement.Base.z', z)
    else:
        sk.Placement = App.Placement(V(0, 0, z), App.Rotation())
    return sk


def polygon(sk, points):
    for a, b in zip(points, points[1:] + points[:1]):
        idx = sk.addGeometry(Part.LineSegment(V(*a, 0), V(*b, 0)))
        sk.addConstraint(Sketcher.Constraint('Block', idx))


def rectangle(sk, x1, y1, x2, y2):
    polygon(sk, [(x1,y1), (x2,y1), (x2,y2), (x1,y2)])


def rounded_outline(sk, vertices):
    """Round selected right-angle corners in the sketch, including concave exits."""
    corners = []
    for index, (x, y, radius) in enumerate(vertices):
        point = V(x, y, 0)
        before = V(*vertices[index-1][:2], 0) - point
        after = V(*vertices[(index+1) % len(vertices)][:2], 0) - point
        assert abs(before.dot(after)) < 1e-6
        incoming = before.normalize() * radius
        outgoing = after.normalize() * radius
        mid = point + (incoming+outgoing) * (1-1/math.sqrt(2))
        corners.append((point+incoming, mid, point+outgoing))
    for index, (start, mid, end) in enumerate(corners):
        previous = corners[index-1][2]
        edges = []
        if (previous-start).Length > 1e-6:
            edges.append(Part.LineSegment(previous, start))
        if (start-end).Length > 1e-6:
            edges.append(Part.Arc(start,mid,end))
        for edge in edges:
            number = sk.addGeometry(edge)
            sk.addConstraint(Sketcher.Constraint('Block', number))


def window(sk, x1, y1, x2, y2, radius):
    assert 0 < 2*radius < min(x2-x1, y2-y1)
    rounded_outline(sk, [(x1,y1,radius),(x2,y1,radius),(x2,y2,radius),(x1,y2,radius)])


def circles(sk, points, diameter):
    for x, y in points:
        radius = float(getattr(params, diameter))/2 if isinstance(diameter, str) else diameter/2
        i = sk.addGeometry(Part.Circle(V(x,y,0), V(0,0,1), radius))
        for axis, val in [('DistanceX', x), ('DistanceY', y)]:
            sk.addConstraint(Sketcher.Constraint(axis, i, 3, val))
        c = sk.addConstraint(Sketcher.Constraint('Radius', i, radius))
        if isinstance(diameter, str):
            dimension(sk, 'Constraints[%d]' % c, 'Dims.'+diameter+'/2')


def extrude(owner, sk, label, depth, cut=False, down=False):
    kind = 'Pocket' if cut else 'Pad'
    f = owner.newObject('PartDesign::'+kind, sk.Name+kind)
    f.Label = label
    f.Profile = sk
    f.Reversed = cut != down
    f.Refine = True
    dimension(f, 'Length', depth)
    doc.recompute()
    assert not f.Shape.isNull() and f.Shape.isValid() and len(f.Shape.Solids)==1, (label, f.getStatusString())
    for obj in owner.Group:
        obj.Visibility = obj == f
    return f


def round_feature(owner, name, label, z, points, diameter, depth, **kwargs):
    sk = profile(owner, name, label+'轮廓', z)
    circles(sk, points, diameter)
    return extrude(owner, sk, label, depth, **kwargs)


def panel(owner, name, label, z, depth):
    sk = profile(owner, name, label+'轮廓', z)
    rounded_outline(sk, perimeter)
    return extrude(owner, sk, label, depth)


# Keep the USB end and inner walls fixed; center the extra width about the PCB.
case_end = float(params.CaseL)
front = (63.5-float(params.CaseW))/2
back = 63.5-front
perimeter = [(0,front,1.1),(case_end,front,2.6),(case_end,back,2.6),(0,back,1.1)]
base = body('Base', '底座')
panel(base, 'FloorOutline', '平底座', 0, 'Dims.BoardZ')
# The full-width bed encloses all four foot seats.
# Back photo, USB left: H4-H6 are at the top (low Y), H1-H3 at the bottom.
# Rectified centers in PCB coordinates, left column then right, top to bottom.
foot_centers = [(24.6,18.2),(17.4,48.3),(129.0,5.6),(128.7,57.0)]
foot_diameter = 8
seat_r = foot_diameter/2 + 2.5
usb_rows = [centers[ref][1] for ref in ('J3','J4')]

sk = profile(base, 'UnderRelief', '脚垫槽轮廓', 'Dims.BoardZ')
circles(sk, foot_centers, 2*seat_r)
extrude(base, sk, '脚垫槽', 'Dims.FootH', cut=True, down=True)
round_feature(base, 'Pins', '定位销', 'Dims.BoardZ', locators, 'PinD', 'Dims.PinH')
round_feature(base, 'Seats', '螺头沉孔', 0, mounts, 'HeadClear', 'Dims.SeatD', cut=True)


def bridge_profile(sk, center, square):
    """Clip the first slot to the counterbore, then close its ends on layer two."""
    x,y = center
    half = float(params.ThroughD)/2
    radius = float(params.HeadClear)/2
    assert radius > math.sqrt(2)*half
    reach = half if square else math.sqrt(radius**2-half**2)
    edges = []
    for sign in (1,-1):
        start = V(x-sign*reach,y-sign*half,0)
        corner = V(x+sign*reach,y-sign*half,0)
        end = V(x+sign*reach,y+sign*half,0)
        line = sk.addGeometry(Part.LineSegment(start,corner))
        sk.addConstraint(Sketcher.Constraint('Horizontal',line))
        c = sk.addConstraint(Sketcher.Constraint('DistanceY',line,1,start.y))
        dimension(sk, 'Constraints[%d]' % c, f'{y} - ({sign}) * Dims.ThroughD / 2')
        if square:
            side = sk.addGeometry(Part.LineSegment(corner,end))
            sk.addConstraint(Sketcher.Constraint('Vertical',side))
            c = sk.addConstraint(Sketcher.Constraint('DistanceX',side,1,corner.x))
            dimension(sk, 'Constraints[%d]' % c, f'{x} + ({sign}) * Dims.ThroughD / 2')
        else:
            side = sk.addGeometry(Part.Arc(corner,V(x+sign*radius,y,0),end))
            sk.addConstraint(Sketcher.Constraint('DistanceX',side,3,x))
            sk.addConstraint(Sketcher.Constraint('DistanceY',side,3,y))
            c = sk.addConstraint(Sketcher.Constraint('Radius',side,radius))
            dimension(sk, 'Constraints[%d]' % c, 'Dims.HeadClear / 2')
        edges.extend((line,side))
    for i,edge in enumerate(edges):
        sk.addConstraint(Sketcher.Constraint('Coincident',edges[i-1],2,edge,1))


for index,(name,label) in enumerate([('BridgeSlot','桥接长槽'),('BridgeSquare','桥接方孔')]):
    sk = profile(base,name,label+'轮廓', 'Dims.SeatD' if index==0 else 'Dims.SeatD+Dims.LayerH')
    for center in mounts:
        bridge_profile(sk,center,square=index==1)
    extrude(base,sk,label,'Dims.LayerH',cut=True)
round_feature(base, 'Shafts', '螺杆过孔', 'Dims.SeatD+2*Dims.LayerH', mounts, 'ThroughD',
              'Dims.SeatT-2*Dims.LayerH', cut=True)

lid = body('Cover', '上盖')
panel(lid, 'RoofOutline', '顶板', 'Dims.Ceiling', 'Dims.RoofT')
sk = profile(lid, 'Rim', '侧壁轮廓', 'Dims.Ceiling')
rounded_outline(sk, perimeter + [(0,63.85,0),(150.4,63.85,1.1),
                                  (150.4,-.35,1.1),(0,-.35,0)])
extrude(lid, sk, '三面侧壁', 'Dims.Ceiling-Dims.BoardZ', down=True)
# The central bearing surface reaches both long walls. Recess pockets split it
# into connected rails wherever a connector, label or component occupies the PCB.
sk = profile(lid, 'Lands', '承托框轮廓', 'Dims.Ceiling')
polygon(sk, [(40.7,-.35),(109.1,-.35),(109.1,26.9),(115.4,26.9),
             (115.4,63.85),(40.7,63.85)])
rectangle(sk, 9.6,58.5,15.6,63.85)
extrude(lid, sk, '一体承托框', 'Dims.Ceiling-Dims.FaceZ', down=True)
round_feature(lid, 'Pillars', '固定柱', 'Dims.Ceiling', mounts, 6, 'Dims.Ceiling-Dims.FaceZ', down=True)
sk = profile(lid, 'Relief', '元件避让轮廓', 'Dims.FaceZ')
# Clear the separators through the bearing frame as well as through the roof.
rectangle(sk,39.5,45.7,76.8,55.9)
rectangle(sk,79.1,45.7,116.0,55.9)
rectangle(sk,39.5,33,76.8,43.2)
rectangle(sk,39.5,7.6,47.5,17.8)
rectangle(sk,49.35,7.6,84.5,17.8)
polygon(sk, [(39.5,20.3),(90,20.3),(90,22),(108.7,22),(108.7,33),(116,33),(116,43.2),
             (79.1,43.2),(79.1,32.4),(76.1,32.4),(76.1,30.5),(39.5,30.5)])
extrude(lid, sk, '焊盘与器件避让', 'Dims.UsbH', cut=True)
round_feature(lid, 'Pilots', '自攻导孔', 'Dims.FaceZ', mounts, 'PilotD', 'Dims.PilotDepth', cut=True)

# Each 2x2 header shares the opening of its adjacent 2x10 header.
header_cols = {**{'P'+str(i):10 for i in range(1,6)},
               **{'P'+str(i):2 for i in range(6,11)}, 'P14':3, 'P16':3, 'P17':13, 'P18':2}
pairs = [('P6','P1'), ('P7','P2'), ('P8','P3'), ('P9','P4'), ('P10','P5')]
sk = profile(lid, 'PortRows', '排针窗口轮廓', 'Dims.Height')
for left, right in pairs + [(ref,ref) for ref in ('P14','P16','P17','P18')]:
    x, y = centers[left]
    end_x, end_y = centers[right]
    assert abs(y-end_y) < .001
    dy = 3.2 if header_cols[left]==3 else 4.5
    window(sk, x-header_cols[left]*1.27-.8, y-dy,
           end_x+header_cols[right]*1.27+.8, y+dy, 1.1)
extrude(lid, sk, '排针与跳线窗口', 'Dims.RoofT', cut=True, down=True)

sk = profile(lid, 'Access', '操作窗口轮廓', 'Dims.Height')
# The H4 locating pin ends inside the PCB, leaving the space above it free.
rounded_outline(sk, [(-2,-1,0),(0,-1,0),(0,2.7,2.2),
                     (10.1,2.7,2),(10.1,9.5,1.5),(15,9.5,3.4),
                     (15,17.8,4.9),(0,17.8,.8),(0,20,0),(-2,20,0)])
window(sk, 11.6, -.3, 20.0, 7.9, 1.0)
window(sk, 21.6, -.3, 28.9, 5.8, 1.0)
window(sk, 23.1, 8.5, 28.5, 12.8, 1.0)
window(sk, 116.9, 53.6, 132.4, 63.3, 1.2)
window(sk, 117.0, 41.7, 128.4, 50.9, 1.6)
x,y = centers['J1']
circles(sk, [(x,y)], 10.0)
extrude(lid, sk, '接口与复位窗口', 'Dims.RoofT', cut=True, down=True)

sk = profile(lid, 'OpenEdges', '按键轮廓', 'Dims.Height')
rounded_outline(sk, [(107,-4,0),(107,front,0),(109.1,front,1),
                     (109.1,23,3),(135.5,23,3),(135.5,front,1),(137.5,front,0),(137.5,-4,0)])
extrude(lid, sk, '按键开口', 'Dims.Height-Dims.BoardZ', cut=True, down=True)

nx, ny = centers['J5']
sk = profile(lid, 'FlexSlot', '排线槽轮廓', 'Dims.BoardZ')
rectangle(sk,nx-4.8,63,nx+4.8,back+1)
extrude(lid, sk, '天线排线槽', 'Dims.FaceZ+Dims.FlexAbove-Dims.BoardZ', cut=True)

# Top view, USB edge at X=0. Use the routed profile from 400861.GM1.
board = body('Board', '开发板')
sk = profile(board, 'PcbOutline', '板框', 'Dims.BoardZ')
def point(x,y):
    return V(x*.00254, y*.00254, 0)

def route(a, b, center=None):
    start, end = point(*a), point(*b)
    if center is None:
        geom = Part.LineSegment(start,end)
    else:
        origin = point(*center)
        bisector = (start-origin)+(end-origin)
        mid = origin+bisector.normalize()*(start-origin).Length
        geom = Part.Arc(start, mid, end)
    index = sk.addGeometry(geom)
    sk.addConstraint(Sketcher.Constraint('Block', index))

route((394,0),(55789,0))
route((55789,0),(56299,510),(55789,510))
route((56299,510),(56299,2246))
route((56299,2246),(56660,3117),(57531,2246))
route((56660,3117),(57087,3543))
route((57087,3543),(57087,24606))
route((57087,24606),(56693,25000),(56693,24606))
route((56693,25000),(394,25000))
route((394,25000),(0,24606),(394,24606))
route((0,24606),(0,394))
route((0,394),(394,0),(394,394))
circles(sk, mounts+locators, 3.2)
extrude(board, sk, '板厚', 'Dims.BoardT')

# Estimate pad footprints from the underside photo; they sit on a continuous floor.
feet = []
for number, center in enumerate(foot_centers,1):
    foot = body('Foot'+str(number), '脚垫'+str(number))
    round_feature(foot, 'PadCircle'+str(number), '橡胶垫', 'Dims.FloorT', [center], foot_diameter, 'Dims.FootH')
    feet.append(foot)

screws = []
for number, center in enumerate(mounts,1):
    screw = body('Screw'+str(number), '螺丝'+str(number))
    round_feature(screw, 'Head'+str(number), '薄头', 'Dims.SeatD-Dims.HeadH', [center], 'HeadD', 'Dims.HeadH')
    round_feature(screw, 'Thread'+str(number), '螺纹外径', 'Dims.SeatD', [center], 'ScrewD', 'Dims.ScrewL')
    screws.append(screw)

doc.recompute()
parts = [base, lid, board] + feet + screws
for item in parts:
    assert item.Shape.isValid() and len(item.Shape.Solids) == 1, item.Label
for i, item in enumerate(parts):
    for other in parts[i+1:]:
        if item == lid and other in screws:
            continue  # Intentional self-tapping engagement in the pilot bore.
        volume = item.Shape.common(other.Shape).Volume
        assert volume < 1e-6, (item.Label, other.Label, volume)

def close(a, b):
    assert abs(a-b) < 1e-5, (a,b)

for screw in screws:
    close(screw.Shape.distToShape(board.Shape)[0], .3)
    close(screw.Shape.BoundBox.ZMax-board.Shape.BoundBox.ZMax, 3.2)
    close(screw.Shape.BoundBox.ZMin, float(params.SeatD)-float(params.HeadH))
for item in (base, lid):
    close(item.Shape.BoundBox.XLength, float(params.CaseL))
    close(item.Shape.BoundBox.YLength, float(params.CaseW))
close(board.Shape.BoundBox.XMin, base.Shape.BoundBox.XMin)
close(lid.Shape.BoundBox.ZMax, float(params.Height))
assert params.BoxH > params.Height and params.BoxL > params.CaseL and params.BoxW > params.CaseW
assert params.PilotDepth > params.Engage
report = {'screw_pcb_radial_mm':.3, 'engagement_mm':float(params.Engage),
          'pilot_end_mm':float(params.PilotDepth)-float(params.Engage),
          'case_mm':[float(params.CaseL),float(params.CaseW),float(params.Height)]}
# Verify the cross sections inside the printed layers and the actual head contact.
layer = float(params.LayerH)
seat = float(params.SeatD)
clearance = float(params.HeadClear)/2
half = float(params.ThroughD)/2
head = float(params.HeadD)/2
assert float(params.SeatT) > 2*layer
def caps(r):
    return 2*(r*r*math.acos(half/r)-half*math.sqrt(r*r-half*half))

for x,y in mounts:
    for offset,expected in enumerate([0, caps(clearance), math.pi*clearance**2-4*half**2,
                                      math.pi*(clearance**2-half**2)]):
        z = seat+(offset-0.5)*layer
        face = Part.Face(Part.Wire([Part.makeCircle(clearance,V(x,y,z))]))
        close(face.common(base.Shape).Area,expected)
    contact = Part.Face(Part.Wire([Part.makeCircle(head,V(x,y,seat))]))
    close(contact.common(base.Shape).Area,caps(head))
report['head_bearing_mm2'] = caps(head)
report['bridge_planes_mm'] = [seat+i*layer for i in range(3)]
# Check lateral placement tolerance around the estimated rubber feet.
# Check the photographed handedness independently of the shared seat/foot geometry.
near_h4, near_h1 = foot_centers[:2]
assert near_h4[0] > near_h1[0] and near_h4[1] < near_h1[1]
for pt, ref in zip(foot_centers, ('H4','H1','H6','H3')):
    assert min(('H1','H3','H4','H6'), key=lambda h: math.dist(pt, centers[h])) == ref
for x,y in foot_centers:
    envelope = Part.makeCylinder(seat_r,float(params.FootH),V(x,y,float(params.FloorT)))
    assert envelope.common(base.Shape).Volume < 1e-6, (x,y)
report['foot_margin_checked_mm'] = seat_r-foot_diameter/2
# Test access from above at installed contact centers. J3/J4 also require lateral access.
windows = ['P'+str(i) for i in range(1,19) if i != 15]
windows += ['SW'+str(i) for i in (1,2,3,4,6)] + ['LD'+str(i) for i in range(1,6)]
windows += ['J1','J2']
for ref in windows:
    x,y = centers[ref]
    radius = 2.4 if ref.startswith('SW') else .5
    tool = Part.makeCylinder(radius, 16, V(x,y,float(params.FaceZ)))
    assert tool.common(lid.Shape).Volume < 1e-6, ref
# A finger can approach SW6 from the open USB edge or over the former H4 boss.
rx, ry = centers['SW6']
hx, hy = centers['H4']
for gauge in (Part.makeCylinder(6.6,12,V(rx-2.6,ry-.6,float(params.FaceZ)+2.5)),
              Part.makeBox(10,13,12,V(-1,4,float(params.FaceZ))),
              Part.makeCylinder(1.8,12,V(hx,hy,float(params.FaceZ)))):
    assert gauge.common(lid.Shape).Volume < 1e-6
report['reset_probe_diameter_mm'] = 13.2
report['screw_positions'] = mount_refs
report['pin_positions'] = pin_refs
for x,y in locators:
    pin = Part.makeCylinder(float(params.PinD)/2,float(params.PinH),V(x,y,float(params.BoardZ)))
    close(pin.common(base.Shape).Volume,pin.Volume)
    close(pin.distToShape(board.Shape)[0],.15)
    close(board.Shape.BoundBox.ZMax-pin.BoundBox.ZMax,.2)
for x,y in mounts:
    sleeve = Part.makeCylinder(2.5,float(params.Engage),V(x,y,float(params.FaceZ)))
    bore = Part.makeCylinder(float(params.PilotD)/2,float(params.Engage),V(x,y,float(params.FaceZ)))
    close(sleeve.common(lid.Shape).Volume,sleeve.Volume-bore.Volume)
for ref in ('J3','J4'):
    x,y = centers[ref]
    tunnel = Part.makeBox(17,12,float(params.UsbH),V(-7,y-6,float(params.FaceZ)))
    assert tunnel.common(lid.Shape).Volume < 1e-6
    roof = Part.makeBox(9,11,float(params.RoofT),V(.1,y-5.5,float(params.Ceiling)))
    close(roof.common(lid.Shape).Volume, roof.Volume)
# SW5 slides along the left edge. Keep its full stroke accessible under a solid roof.
face_z = float(params.FaceZ)
switch_clearance = Part.makeBox(13, 10.0, 3.8, V(-5,52.9,face_z))
assert switch_clearance.common(lid.Shape).Volume < 1e-6
roof = Part.makeBox(8,10,float(params.RoofT),V(.1,52.9,float(params.Ceiling)))
close(roof.common(lid.Shape).Volume,roof.Volume)
# J5 and the outward travel of the flared NFC tail (6.2 mm wide at the neck).
tail = Part.makeBox(9,16,2.4,V(nx-4.5,ny-2,face_z-.4))
roof = Part.makeBox(11,12,float(params.RoofT),V(nx-5.5,53,float(params.Ceiling)))
close(roof.common(lid.Shape).Volume, roof.Volume)
# Full wall opening down to the flat base, outside the PCB edge.
slot = Part.makeBox(9.6,back-63.85,3.6,V(nx-4.8,63.85,float(params.BoardZ)))
for shell in (base, lid):
    assert slot.common(shell.Shape).Volume < 1e-6
report['nfc_slot_height_mm'] = slot.BoundBox.ZLength
assert Part.makeBox(4.6,4.25,1.2,V(139.6,55.6,face_z)).common(lid.Shape).Volume < 1e-6
assert tail.common(base.Shape).Volume < 1e-6
seam = float(params.BoardZ)
close(lid.Shape.BoundBox.ZMin, seam)
for x,y,w,d in [(1.1,front,148,.8),(1.1,back-.8,148,.8),(145,0,case_end-146,63),(0,1,.4,61)]:
    strip = Part.makeBox(w,d,float(params.FootH),V(x,y,float(params.FloorT)))
    close(strip.common(base.Shape).Volume, strip.Volume)
end_wall = Part.makeBox(case_end-150.5,12,12,V(150.45,50,seam))
close(end_wall.common(lid.Shape).Volume, end_wall.Volume)
for access in (tail,
               Part.makeBox(24,6,12,V(110.4,-4,seam))):
    assert access.common(lid.Shape).Volume < 1e-6
for left,right in pairs:
    x, y = centers[left]
    span = Part.makeBox(centers[right][0]-x,6.08,14,V(x,y-3.04,face_z))
    assert span.common(lid.Shape).Volume < 1e-6, left
report['combined_headers'] = pairs
report['switch_clearance_mm'] = float(params.UsbH)
report['nfc_access_width_mm'] = 9
report['nfc_exit'] = '+Y'
report['usb_clearance_height_mm'] = float(params.UsbH)
for ref, columns in header_cols.items():
    x, y = centers[ref]
    width = columns*2.54 + 1.0
    length = 3.54 if ref in ('P14','P16') else 6.08
    plug = Part.makeBox(width, length, 16, V(x-width/2,y-length/2,float(params.FaceZ)))
    assert plug.common(lid.Shape).Volume < 1e-6, ref
# Test component locations against the full contact height, including low SMD parts.
for ref, (x, y) in centers.items():
    if ref.startswith('H') or x < 0 or y < 0:
        continue
    if ref.startswith('SW') and ref != 'SW5':
        width, length, height = 6.2, 6.3, 2.5
    elif ref in ('J3', 'J4'):
        width, length, height = 7.72, 8.96, 3.26
        x = 3.98
    else:
        width, length, height = .5, .5, .6
    probe = Part.makeBox(width,length,height,V(x-width/2,y-length/2,float(params.FaceZ)))
    assert probe.common(lid.Shape).Volume < 1e-7, ref
# In the board's STEP placements, the 2x10 and 2x2 headers have
# Ymin -8.50345 rotated about X by 270 degrees, with a 1.2 mm offset.
report['header_recess_mm'] = {}
for ref, columns in header_cols.items():
    height = {13:float(params.HeaderH), 3:8.8+1.016}.get(columns, 8.50345+1.2)
    gap = lid.Shape.BoundBox.ZMax-board.Shape.BoundBox.ZMax-height
    assert .4 <= gap <= .8, (ref,gap)
    report['header_recess_mm'][ref] = round(gap,5)
report['access_centers'] = windows
# Sum planar PCB interfaces only. The through-holes carry no bearing load.
check_mask = runpy.run_path(str(root/'scripts/check_contacts.py'))['check_mask']
for item, height, side in [(base, float(params.BoardZ), 'GBS'), (lid, float(params.FaceZ), 'GTS')]:
    faces = [f for f in item.Shape.Faces if f.BoundBox.ZLength < 1e-6
             and abs(f.BoundBox.ZMin-height) < 1e-6]
    report[side] = check_mask(side, faces, height, usb_rows)
    board_face = max((f for f in board.Shape.Faces if f.BoundBox.ZLength < 1e-6
                      and abs(f.BoundBox.ZMin-height) < 1e-6), key=lambda f:f.Area)
    area = sum(f.common(board_face).Area for f in faces)
    report[item.Name+'_bearing_mm2'] = round(area, 2)
    report[item.Name+'_bearing_percent'] = round(100*area/board_face.Area, 1)
    assert area > (8457.34 if item == base else 0)

# Check that the paired support faces track the foot-height parameter.
cell = params.getCellFromAlias('FootH')
params.set(cell, '2.8')
doc.recompute()
close(float(params.FootH), 2.8)
close(float(params.FloorT), 5.2)
close(board.Shape.BoundBox.ZMin, 8.0)
close(base.Shape.BoundBox.ZMax, 9.4)
close(lid.Shape.BoundBox.ZMin, 8.0)
close(doc.Pillars.Placement.Base.z - doc.PillarsPad.Length.Value, 9.6)
params.set(cell, '2.6')
doc.recompute()
close(board.Shape.BoundBox.ZMin, 8.0)
close(doc.Pillars.Placement.Base.z - doc.PillarsPad.Length.Value, 9.6)
assert not [obj.Name for obj in doc.Objects if 'Invalid' in obj.State]
for item in (base, lid):
    shape = item.Shape.copy()
    if item == lid:
        shape.rotate(V(), V(1,0,0), 180)
        shape.translate(V(0,63.5,float(params.Height)))
    close(shape.BoundBox.ZMin, 0)
    levels = sorted({round(face.BoundBox.ZMin,5) for face in shape.Faces if face.BoundBox.ZLength < 1e-6})
    for z in levels:
        close(z/float(params.LayerH), round(z/float(params.LayerH)))
    report[item.Name+'_print_planes_mm'] = levels
    mesh = MeshPart.meshFromShape(Shape=shape, LinearDeflection=.035, AngularDeflection=.12, Relative=False)
    assert mesh.isSolid()
    mesh.write(str(root/'print'/(item.Label+'.stl')))
    Part.export([item], str(root/'models'/(item.Label+'.step')))
Part.export([base,lid], str(root/'models/外壳.step'))
(root/'reports/check.json').write_text(json.dumps(report,indent=2))
Gui.activateWorkbench('PartWorkbench')
Gui.Selection.clearSelection()
view = Gui.activeDocument().activeView()
for item in parts:
    for feature in item.Group:
        feature.Visibility = feature == item.Tip
    item.Visibility = item in (base,lid) or item in screws
    color = (.75,.81,.86) if item == lid else (.24,.32,.42)
    if item == board:
        color = (.08,.22,.5)
    if item in screws or item in feet:
        color = (.28,.29,.31)
    item.ViewObject.ShapeColor = color
    item.Tip.ViewObject.ShapeColor = color

def shot(name):
    Gui.updateGui()
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(1500,loop.quit)
    loop.exec_()
    view.fitAll()
    QtCore.QTimer.singleShot(300,loop.quit)
    loop.exec_()
    Gui.updateGui()
    view.saveImage(str(root/'previews'/(name+'.png')),1500,1000,'White')

Gui.updateGui()
view.setCameraOrientation(App.Rotation(V(1,-.4,0), V(0,0,1), V(-.4,-1,1.65),'ZXY').Q)
lid.Visibility = False
shot('底座')
base.Visibility = False
for screw in screws:
    screw.Visibility = False
lid.Visibility = True
shot('上盖')
view.setCameraOrientation(App.Rotation(V(1,-.4,0), V(0,0,-1), V(.4,1,-1.65),'ZXY').Q)
shot('上盖内侧')
base.Visibility = True
for screw in screws:
    screw.Visibility = True
board.Visibility = True
for foot in feet:
    foot.Visibility = True
view.setCameraOrientation(App.Rotation().Q)
Gui.updateGui()
shot('板位')
for item in [base,lid]+screws:
    item.Visibility = False
view.setCameraOrientation(App.Rotation(V(1,0,0),180).Q)
shot('板底脚垫')
for item in [base,lid]+screws:
    item.Visibility = True
board.Visibility = False
for foot in feet:
    foot.Visibility = False
view.setCameraOrientation(App.Rotation(V(-1,.45,0), V(0,0,1), V(.45,1,.38),'ZXY').Q)
shot('天线侧')
view.setCameraOrientation(App.Rotation(V(1,-.4,0), V(0,0,1), V(-.4,-1,1.65),'ZXY').Q)
Gui.Selection.clearSelection()
shot('装配')
doc.recompute()
doc.saveAs(str(root/'models/nRF54LM20-DK.FCStd'))
