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
doc.Label = 'nRF54LM20 DK 外壳 v2'
V = App.Vector
with (root / 'references/400861_Pick_And_Place.csv').open(encoding='latin1') as source:
    centers = {r[0]: (float(r[4]), float(r[5])) for r in csv.reader(source)
               if len(r) == 8 and r[2] == 'TopLayer'}
mount_refs = ('H1','H3','H5')
pin_refs = ('H2','H4','H6')
board_mounts = [centers[h] for h in mount_refs]
corner_mounts = [(150,4.3),(150,59.2)]
mounts = board_mounts + corner_mounts
locators = [centers[h] for h in pin_refs]
params = doc.addObject('Spreadsheet::Sheet', 'Dims')
params.Label = '外壳参数'
rows = [
    ('外壳高度', 20, 'Height', '含上盖'),
    ('最高排针高度', 9.906, 'HeaderH', 'P17 由官方板内模型量取'),
    ('针尖最小下沉', .4, 'TipMin', '向下整层确定底厚'),
    ('打印层高', .2, 'LayerH', '含首层'),
    ('脚垫直径', 8, 'FootD', '照片估算，待实测'),
    ('脚垫单边余量', 1.5, 'FootGap', '设计值，待试装'),
    ('围框内径', '=FootD+2*FootGap', 'FootID', '脚垫避让'),
    ('围框外径', '=FootID+2*Wall', 'FootOD', '与侧壁等厚'),
    ('脚垫高度', 2.6, 'FootH', '实测'),
    ('板厚', 1.6, 'BoardT', '官方标称'),
    ('板底高度', '=floor((Height-BoardT-HeaderH-TipMin)/LayerH)*LayerH', 'BoardZ', '底座分型面'),
    ('脚垫底面高度', '=BoardZ-FootH', 'FootZ', '相对外底面，脚垫悬空'),
    ('板面高度', '=BoardZ+BoardT', 'FaceZ', '上盖柱端面'),
    ('壁厚', 1.2, 'Wall', '上下板厚驱动值，侧壁由重建时的草图确定'),
    ('按键窗右移', 1.5, 'KeyShift', '相对原左边 X=109.1，重建时生成'),
    ('支撑筋宽', .8, 'RibW', '承托、柱根筋及排针围壁，重建时生成'),
    ('USB 净高', 4, 'UsbH', '板面至侧窗顶部，实测接口高 3.2 mm'),
    ('USB 净宽', 10, 'UsbW', '实测接口宽 9 mm，两侧各留 0.5 mm，重建时生成'),
    ('围壁净空', 4.0, 'RimGap', '辅助窗和开关净空，排针围壁局部避让'),
    ('盖内高度', '=Height-Wall', 'Ceiling', '相对底座外面'),
    ('针尖下沉', '=Height-FaceZ-HeaderH', 'TipGap', '最高排针至壳面'),
    ('顶厚', '=Wall', 'RoofT', '上盖外面朝下打印'),
    ('上柱外径', 6, 'BossD', '自攻柱局部加厚'),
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
    ('底柱外径', '=HeadClear+2*Wall', 'SeatOD', '沉孔周围留一圈壁厚'),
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


# Keep the USB end flush and center the case about the PCB.
case_end = float(params.CaseL)
front = (63.5-float(params.CaseW))/2
back = 63.5-front
perimeter = [(0,front,1.1),(case_end,front,2.6),(case_end,back,2.6),(0,back,1.1)]
base = body('Base', '底座')
wall = float(params.Wall)
rib_width = float(params.RibW)
low,high = front+wall,back-wall
end_inner = case_end-wall
near,far = centers['H5'][1],centers['H1'][1]
mid = (near+far)/2
base_depth = 'Dims.BoardZ-Dims.Wall'
cover_depth = 'Dims.Ceiling-Dims.FaceZ'
short_depth = 'Dims.Ceiling-Dims.FaceZ-Dims.RimGap'


def ribs(owner, name, label, lines, depth, width=rib_width):
    """Extrude a set of nonintersecting strips from the inside of the print bed."""
    sk = profile(owner,name,label+'轮廓','Dims.Wall' if owner == base else 'Dims.Ceiling')
    for x1,y1,x2,y2 in lines:
        scale = width/(2*math.hypot(x2-x1,y2-y1))
        dx,dy = (y1-y2)*scale,(x2-x1)*scale
        polygon(sk,[(x1+dx,y1+dy),(x1-dx,y1-dy),(x2-dx,y2-dy),(x2+dx,y2+dy)])
    return extrude(owner,sk,label,depth,down=owner != base)


def lid_braces(owner):
    """Pad the lid's triangular gussets from its inner panel."""
    radius = float(params.BossD)/2
    height = float(params.Ceiling)-float(params.FaceZ)
    for index,(x,y) in enumerate(mounts,1):
        sign = 1 if y > mid else -1
        outward = (high-y if sign>0 else y-low)+.4
        # H3 and H5 meet the header rims. Corner posts meet the end wall.
        along_y = [(sign,outward,height)]
        if (x,y) not in (centers['H3'],centers['H5']):
            along_y.append((-sign,6,height-rim_gap))
        along_x = [(-1,6,height-rim_gap)]
        if (x,y) not in corner_mounts and (x,y) != centers['H3']:
            along_x.append((1,6,height-rim_gap))
        for axis,arms,direction in [('X',along_x,V(1,0,0)),('Y',along_y,V(0,1,0))]:
            normal = direction.cross(V(0,0,1))
            sk = profile(owner,owner.Name+'Gusset'+axis+str(index),'三角筋轮廓','Dims.Ceiling')
            sk.Placement = App.Placement(V(x,y,sk.Placement.Base.z)-normal*(rib_width/2),
                                         App.Rotation(direction,V(0,0,1),normal,'XYZ'))
            for side,reach,rise in arms:
                root_x = side*(radius-.12)
                polygon(sk,[(root_x,0),(side*reach,0),(root_x,-rise)])
            extrude(owner,sk,'三角筋 '+axis+str(index),rib_width)


panel(base,'FloorOutline','底板',0,'Dims.Wall')
sk = profile(base,'BaseRim','底座边框轮廓','Dims.Wall')
rounded_outline(sk,perimeter)
window(sk,wall,low,end_inner,high,1.4)
extrude(base,sk,'底座边框',base_depth)
# Back photo, USB left: H4-H6 are at the top (low Y), H1-H3 at the bottom.
# Rectified centers in PCB coordinates, left column then right, top to bottom.
foot_centers = [(24.6,18.2),(17.4,48.3),(129.0,5.6),(128.7,57.0)]
foot_diameter = float(params.FootD)
seat_r = float(params.FootID)/2
usb_rows = [centers[ref][1] for ref in ('J3','J4')]

# Open the circular recesses after all rails so no rib crosses a foot.
round_feature(base,'FootRims','脚垫围框','Dims.Wall',foot_centers,'FootOD',base_depth)
round_feature(base,'PostSeats','沉孔柱','Dims.Wall',mounts,'SeatOD',base_depth)
round_feature(base,'PinSeats','定位柱座','Dims.Wall',locators,6,base_depth)
# Change rail alignment inside the circular cutouts, keeping each end
# centered on the corresponding corner post and continuous across X=143.
long_rails = [(.8,mid,case_end-.8,mid)]
for row,(fx,fy),(cx,cy) in zip((near,far),foot_centers[2:],corner_mounts):
    long_rails.extend([(.8,row,fx-wall,row),(fx+wall,cy,cx,cy)])
ribs(base,'LongRails','纵向承托',long_rails,base_depth)
# H1 enters the foot ring on the post axis. Continue from the ring center
# toward the middle rail, leaving the inside of the ring clear.
h1x,h1y = centers['H1']
left_far_x,left_far_y = foot_centers[1]
post_rails = [(h1x,h1y,h1x,left_far_y),
              (centers['H3'][0],far,centers['H3'][0],mid),
              (centers['H5'][0],near,centers['H5'][0],high+.4),
              (*corner_mounts[0],*corner_mounts[1])]
ribs(base,'PostRails','柱间直筋',post_rails,base_depth)
left_near_x = foot_centers[0][0]
ribs(base,'CrossRails','横向承托',[
    (8,low-.4,8,near),(left_near_x,near,left_near_x,mid),
    (left_far_x,left_far_y,left_far_x,mid),
    (76,low-.4,76,high+.4),(106,low-.4,106,mid),
    (129,near,129,far),(6.656,near,6.656,far)],base_depth)
round_feature(base,'FootRecess','脚垫避让','Dims.BoardZ',foot_centers,'FootID',base_depth,cut=True,down=True)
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
rounded_outline(sk,perimeter+[(0,high,0),(end_inner,high,1.4),(end_inner,low,1.4),(0,low,0)])
extrude(lid,sk,'三面侧壁','Dims.Ceiling-Dims.BoardZ',down=True)
# Full-height left wall, with separate apertures cut normal to the board edge.
ribs(lid,'UsbLip','接口端壁',[(wall/2,low-.2,wall/2,high+.2)],cover_depth,width=wall)
sk = profile(lid,'SidePorts','侧面接口轮廓','Dims.FaceZ')
sk.Placement = App.Placement(sk.Placement.Base,App.Rotation(V(1,1,1),120))
usb_height = float(params.UsbH)
y4,y3 = sorted(usb_rows)
usb_half = float(params.UsbW)/2
usb_radius = 1.1
rim_gap = float(params.RimGap)
divider_end = 16.9
assert y4-usb_half-divider_end >= wall
assert y3-y4-2*usb_half >= wall
def usb_top(y):
    return [(y+usb_half,usb_height,usb_radius),(y-usb_half,usb_height,usb_radius)]

rounded_outline(sk,[(y4-usb_half,-1,0),(y4+usb_half,-1,0),*usb_top(y4)])
# Retain the SW5 roof and R23 clearance independently of the taller sockets.
rounded_outline(sk,[(y3-usb_half,-1,0),(63.4,-1,0),(63.4,rim_gap,.6),
                    (52.4,rim_gap,.6),(52.4,1.6,.8),(y3+usb_half,1.6,.8),
                    *usb_top(y3)])
extrude(lid,sk,'双 USB-C 与电源开关','Dims.Wall',cut=True)

round_feature(lid,'Pillars','固定柱','Dims.Ceiling',mounts,'BossD',cover_depth,down=True)
# Trim near the two adjacent header pad rows.
sk = profile(lid,'Relief','柱边避让轮廓','Dims.FaceZ')
rectangle(sk,39.5,7.6,47.5,17.8)
rectangle(sk,79.1,45.7,116.0,55.9)
extrude(lid,sk,'焊盘避让',cover_depth,cut=True)
lid_braces(lid)
# Outside the right edge the lid spans the PCB thickness with an integral clearance sleeve.
round_feature(lid,'CornerSeat','缺口对接柱','Dims.FaceZ',corner_mounts,'BossD','Dims.BoardT',down=True)
round_feature(lid,'CornerBore','缺口过孔','Dims.BoardZ',corner_mounts,'ThroughD','Dims.BoardT',cut=True)
round_feature(lid, 'Pilots', '自攻导孔', 'Dims.FaceZ', mounts, 'PilotD', 'Dims.PilotDepth', cut=True)

# Each 2x2 header shares its row with the adjacent 2x10 or 2x13 header.
header_cols = {**{'P'+str(i):10 for i in range(1,6)},
               **{'P'+str(i):2 for i in range(6,11)}, 'P14':3, 'P16':3, 'P17':13, 'P18':2}
pairs = [('P6','P1'), ('P7','P2'), ('P8','P3'), ('P9','P4'), ('P10','P5'), ('P18','P17')]
header_windows = []
for left, right in pairs + [(ref,ref) for ref in ('P14','P16')]:
    x, y = centers[left]
    end_x, end_y = centers[right]
    assert abs(y-end_y) < .001
    dy = 3.2 if header_cols[left]==3 else 4.5
    header_windows.append((x-header_cols[left]*1.27-.8,y-dy,
                           end_x+header_cols[right]*1.27+.8,y+dy,1.1))

aux_windows = [(116.9,53.6,132.4,63.3,1.2),
               (117,41.7,128.4,50.9,1.6)]
# The outside and cut profiles share the same arc centers. Close pairs fuse
# at their edges. Keep their outer contours in separate sketches.
outlines = header_windows + aux_windows
def offset_window(sk, rect, offset):
    x0,y0,x1,y1,r = rect
    window(sk,x0-offset,y0-offset,x1+offset,y1+offset,r+offset)

collars = [('A',header_windows,rib_width),('B',aux_windows,wall)]
for suffix,group,thickness in collars:
    sk = profile(lid,'Collar'+suffix,'围壁外轮廓 '+suffix,'Dims.Ceiling')
    for rect in group:
        offset_window(sk,rect,thickness)
    extrude(lid,sk,'接口围壁 '+suffix,cover_depth if group is header_windows else short_depth,down=True)

round_feature(lid,'RfCollar','射频围壁','Dims.Ceiling',[centers['J1']],10+2*wall,short_depth,down=True)
key_left = 109.1 + float(params.KeyShift)
key_right = key_left + 26.4
def key_top(offset):
    return [(key_left-offset,23+offset,3+offset),(key_right+offset,23+offset,3+offset)]

sk = profile(lid,'KeyRim','按键围壁轮廓','Dims.Ceiling')
rounded_outline(sk,[(key_left-wall,low-.3,0),*key_top(wall),(key_right+wall,low-.3,0)])
extrude(lid,sk,'按键围壁',short_depth,down=True)
# One concentric sweep surrounds SW6, P13, J2 and LD5.
corner_x, corner_y, corner_r = 29.1, 17.8, 7.5
def reset_debug_corner(offset):
    return (corner_x+offset, corner_y+offset, corner_r+offset)

sk = profile(lid,'ResetRim','复位与调试围壁轮廓','Dims.Ceiling')
rounded_outline(sk,[(0,low-.3,0),(corner_x+wall,low-.3,0),
                    reset_debug_corner(wall),(0,corner_y+wall,0)])
extrude(lid,sk,'复位与调试围壁',short_depth,down=True)

opening_depth = 'Dims.Height-Dims.FaceZ'
sk = profile(lid,'PortRows','排针与接口内轮廓','Dims.Height')
for rect in outlines:
    offset_window(sk,rect,0)
circles(sk,[centers['J1']],10)
extrude(lid,sk,'排针与接口开窗',opening_depth,cut=True,down=True)
# Preserve the full top outline but lift only the wall feet over mask apertures.
# P6: R51/R44, P4: R32, P16: exposed pad below the jumper.
rim_reliefs = [(39.2,46.7,41.1,49.2),(114.8,47.1,116.8,49.1),(20.3,55.2,22.7,57)]
sk = profile(lid,'HeaderRelief','窗脚避让轮廓','Dims.FaceZ')
for rect in rim_reliefs:
    rectangle(sk,*rect)
extrude(lid,sk,'窗脚避让','Dims.RimGap',cut=True)
sk = profile(lid,'Access','复位与调试入口轮廓','Dims.Height')
# Keep a rounded divider between RESET and J4.
rounded_outline(sk,[(-2,front-2,0),(31,front-2,0),(31,front,0),
                    (corner_x,front,2),reset_debug_corner(0),
                    (1.65,corner_y,.45),(1.65,divider_end,.45),(-2,divider_end,0)])
extrude(lid,sk,'复位与调试共窗','Dims.Height-Dims.BoardZ',cut=True,down=True)

sk = profile(lid, 'OpenEdges', '按键轮廓', 'Dims.Height')
rounded_outline(sk, [(key_left-2,-4,0),(key_left-2,front,0),(key_left,front,1),
                     *key_top(0),(key_right,front,1),(key_right+2,front,0),(key_right+2,-4,0)])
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
circles(sk, board_mounts+locators, 3.2)
extrude(board, sk, '板厚', 'Dims.BoardT')

# Estimate pad footprints from the underside photo; the rubber feet hang below the PCB.
feet = []
for number, center in enumerate(foot_centers,1):
    foot = body('Foot'+str(number), '脚垫'+str(number))
    round_feature(foot, 'PadCircle'+str(number), '橡胶垫', 'Dims.FootZ', [center], 'FootD', 'Dims.FootH')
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

corner_gaps = []
for screw,position in zip(screws,mounts):
    gap = screw.Shape.distToShape(board.Shape)[0]
    if position in corner_mounts:
        assert gap > 2
        corner_gaps.append(gap)
    else:
        close(gap,.3)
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
for (x,y),foot in zip(foot_centers,feet):
    height = float(params.BoardZ)-wall
    origin = V(x,y,wall)
    cavity = Part.makeCylinder(seat_r,height,origin)
    assert cavity.common(base.Shape).Volume < 1e-6
    ring = Part.makeCylinder(seat_r+wall,height,origin).cut(cavity)
    close(ring.common(base.Shape).Volume,ring.Volume)
    floor = Part.makeCylinder(seat_r,wall,V(x,y,0))
    close(floor.common(base.Shape).Volume,floor.Volume)
    close(foot.Shape.BoundBox.ZMin-wall,4.2)
report['foot_floor_gap_mm'] = float(params.FootZ)-wall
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
# Verify the shifted opening at the fixed board coordinates of all four buttons.
for ref in ('SW1','SW2','SW3','SW4'):
    x,y = centers[ref]
    gauge = Part.makeCylinder(6.6,12,V(x,y,float(params.FaceZ)+2.5))
    assert gauge.common(lid.Shape).Volume < 1e-6, ref
report['button_window_x_mm'] = [key_left,key_right]
report['button_probe_diameter_mm'] = 13.2
# A finger can approach SW6 from the open USB edge or over the former H4 boss.
rx, ry = centers['SW6']
hx, hy = centers['H4']
for gauge in (Part.makeCylinder(6.6,12,V(rx-2.6,ry-1.2,float(params.FaceZ)+2.5)),
              Part.makeBox(10,13,12,V(-1,3.8,float(params.FaceZ))),
              Part.makeCylinder(1.8,12,V(hx,hy,float(params.FaceZ)))):
    assert gauge.common(lid.Shape).Volume < 1e-6, gauge.common(lid.Shape).BoundBox
# Gauge both arms of the shared opening from the board to the outer surface.
px,py = centers['P13']
for gauge in (Part.makeBox(px-rx,4.8,12,V(rx,3,float(params.FaceZ))),
              Part.makeBox(6,ry-3,12,V(rx,3,float(params.FaceZ))),
              Part.makeBox(7.8,7.3,12,V(px-3.9,py-3.65,float(params.FaceZ)))):
    assert gauge.common(lid.Shape).Volume < 1e-6, 'SW6 / P13'
# Include the former P13/J2 divider and the whole lower lip, down to the seam.
for gauge in (Part.makeBox(28,5.5-front,12,V(0,front,float(params.BoardZ))),
              Part.makeBox(6.9,5.6,12,V(21.7,0,float(params.FaceZ)))):
    assert gauge.common(lid.Shape).Volume < 1e-6, 'P13 / J2'
# Verify the former LED divider and stepped shoulder are clear through the lid.
for x,y,w,h in [(23.1,5.5,5.4,7.3),(12,7.6,11.2,8)]:
    gauge = Part.makeBox(w,h,12,V(x,y,float(params.FaceZ)))
    assert gauge.common(lid.Shape).Volume < 1e-6, 'LD5 / SW6'
for angle in (10,30,45,60,80):
    rad = math.radians(angle)
    for delta,inside in [(-.1,False),(wall/2,True),(wall+.1,False)]:
        point = V(corner_x-corner_r+(corner_r+delta)*math.cos(rad),
                  corner_y-corner_r+(corner_r+delta)*math.sin(rad),float(params.Ceiling)-1)
        assert lid.Shape.isInside(point,1e-6,False) == inside, (angle,delta)
report['shared_reset_debug'] = ['SW6','P13','J2','LD5']
report['reset_corner_radius_mm'] = corner_r
report['reset_probe_diameter_mm'] = 13.2
report['screw_positions'] = mount_refs
report['corner_mounts'] = []
for center,gap in zip(corner_mounts,corner_gaps):
    origin = V(*center,float(params.BoardZ))
    ring = Part.makeCylinder(float(params.BossD)/2,float(params.BoardT),origin).cut(
        Part.makeCylinder(float(params.ThroughD)/2,float(params.BoardT),origin))
    close(ring.common(lid.Shape).Volume,ring.Volume)
    clearance_to_board = ring.distToShape(board.Shape)[0]
    assert clearance_to_board > 1
    contact_face = min(ring.Faces,key=lambda f:f.CenterOfMass.z)
    close(contact_face.common(base.Shape).Area,contact_face.Area)
    report['corner_mounts'].append(dict(xy_mm=center,screw_gap_mm=gap,
        post_gap_mm=clearance_to_board,contact_mm2=contact_face.Area))
report['pin_positions'] = pin_refs
report['rib_width_mm'] = rib_width
# Keep the base rail. Check the full empty spans between the local gussets
# and the windows, including the former link at the H6 end of the lid.
probe = Part.makeBox(1,2,1,V(60,near-1,3))
close(probe.common(base.Shape).Volume,rib_width)
for x,y,w,h in [(50,near-.5,57,1),(41,far-.5,66,1),(105.5,low,1,near-low)]:
    gap = Part.makeBox(w,h,float(params.Ceiling)-float(params.FaceZ),V(x,y,float(params.FaceZ)))
    assert gap.common(lid.Shape).Volume < 1e-6, (x,y)
# Both new arms must fall away from the post and leave the PCB clear.
for ref,side in [('H3',-1),('H5',1)]:
    x,y = centers[ref]
    for offset,inside in [(3.5,True),(5.5,False)]:
        pt = V(x+side*offset,y,float(params.Ceiling)-2.6)
        assert lid.Shape.isInside(pt,1e-6,False) == inside, ref
# Full-height continuity from each right foot rim to the screw seat.
for (fx,fy),(cx,cy) in zip(foot_centers[2:],corner_mounts):
    start = fx+seat_r+.1
    span = cx-float(params.SeatOD)/2+.2-start
    link = Part.makeBox(span,rib_width,float(params.BoardZ)-wall,V(start,cy-rib_width/2,wall))
    close(base.Shape.common(link).Volume,link.Volume)
# Verify the inner USB rail from end to end and clear space beside it.
for y0,y1 in ((near+1,mid-1),(mid+1,far-1)):
    for x,retained in [(2.7,False),(6.656,True)]:
        strip = Part.makeBox(rib_width,y1-y0,float(params.BoardZ)-wall,V(x-rib_width/2,y0,wall))
        close(base.Shape.common(strip).Volume,strip.Volume if retained else 0)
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
    # Check full width below the corner arcs and the full height at the center.
    for width,height in [(10,2.9),(7.8,4),(9,3.26),(9.6,3.5)]:
        tunnel = Part.makeBox(17,width,height,V(-7,y-width/2,float(params.FaceZ)))
        assert tunnel.common(lid.Shape).Volume < 1e-6, ref
    roof = Part.makeBox(9,11,float(params.RoofT),V(.1,y-5.5,float(params.Ceiling)))
    close(roof.common(lid.Shape).Volume, roof.Volume)
# Check the bridge separating the sockets and the full length of each inner rim.
separator = Part.makeBox(wall,wall,usb_height,V(0,(y3+y4-wall)/2,float(params.FaceZ)))
close(separator.common(lid.Shape).Volume,separator.Volume)
reset_divider = Part.makeBox(wall,wall,usb_height,V(0,divider_end+.01,float(params.FaceZ)))
close(reset_divider.common(lid.Shape).Volume,reset_divider.Volume)
report['usb_separator_mm'] = round(y3-y4-2*usb_half,4)
report['header_depth_mm'] = float(params.Ceiling)-float(params.FaceZ)
report['aux_collar_depth_mm'] = float(params.Ceiling)-float(params.FaceZ)-rim_gap
report['rectangular_collars'] = len(outlines)
for _,group,thickness in collars:
    for x0,y0,x1,y1,r in group:
        # Check all four sides near both ends of the vertical rim.
        half_width = thickness/2
        for x,y in [((x0+x1)/2,y0-half_width),((x0+x1)/2,y1+half_width),
                    (x0-half_width,(y0+y1)/2),(x1+half_width,(y0+y1)/2)]:
            for z in (float(params.FaceZ)+rim_gap+.1,float(params.Ceiling)-.1):
                assert lid.Shape.isInside(V(x,y,z),1e-6,False), (x,y,z)
        if group is header_windows:
            probe = Part.makeBox(1,1.5,1,V((x0+x1)/2-.5,y1-.1,float(params.Ceiling)-2))
            close(lid.Shape.common(probe).Volume,thickness)
            # Check full-height contact along each side, excluding the local pad clearances.
            for x,y in [((x0+x1)/2,y1+half_width),(x0-half_width,(y0+y1)/2),
                        (x1+half_width,(y0+y1)/2),(x0+2.5,y0-half_width)]:
                assert lid.Shape.isInside(V(x,y,float(params.FaceZ)+.05),1e-6,False),(x,y)
for x0,y0,x1,y1 in rim_reliefs:
    pocket = Part.makeBox(x1-x0,y1-y0,rim_gap,V(x0,y0,float(params.FaceZ)))
    assert pocket.common(lid.Shape).Volume < 1e-6
for y in (36,43,51,61):
    gap = Part.makeCylinder(.25,float(params.Ceiling)-float(params.FaceZ),
                            V(77.95,y,float(params.FaceZ)))
    assert gap.common(lid.Shape).Volume < 1e-6
report['header_collar_width_mm'] = rib_width
# SW5 slides along the left edge. Keep its full stroke accessible under a solid roof.
face_z = float(params.FaceZ)
pad_space = Part.makeBox(2,1.6,1.6,V(0,46.3,face_z))
assert pad_space.common(lid.Shape).Volume < 1e-6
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
for x,y,w,d in [(1.1,front,148,.8),(1.1,back-.8,148,.8),(end_inner,0,wall,63),(0,1,.4,61)]:
    strip = Part.makeBox(w,d,seam-wall,V(x,y,wall))
    close(strip.common(base.Shape).Volume, strip.Volume)
end_wall = Part.makeBox(wall,12,12,V(end_inner,50,seam))
close(end_wall.common(lid.Shape).Volume, end_wall.Volume)
for access in (tail,
               Part.makeBox(24,6,12,V(key_left+1.2,-4,seam))):
    assert access.common(lid.Shape).Volume < 1e-6
# Check every shared row through the full depth, including the former divider.
assert {left for left,right in pairs} == {ref for ref,n in header_cols.items() if n == 2}
for left,right in pairs:
    x, y = centers[left]
    span = Part.makeBox(centers[right][0]-x,6.08,14,V(x,y-3.04,face_z))
    assert span.common(lid.Shape).Volume < 1e-6, left
report['combined_headers'] = pairs
report['switch_clearance_mm'] = rim_gap
report['usb_clearance_width_mm'] = 2*usb_half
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
    assert area > 0
    report[item.Name+'_volume_mm3'] = round(item.Shape.Volume,2)
    # Check unobstructed side-wall sections for full thickness and an open cavity.
    for x0,y0,w,d in [(60,front,2,3),(60,back-3,2,3),(case_end-3,20,3,2)]:
        z = 3 if item==base else 11
        section = Part.makeBox(w,d,2,V(x0,y0,z))
        close(section.common(item.Shape).Volume,2*2*wall)
    for x,y in [(61,14),(94,28),(135,39)] if item==base else [(21,24),(65,59.8),(139,24)]:
        z0 = 0 if item==base else float(params.FaceZ)
        gauge = Part.makeCylinder(.3,12,V(x,y,z0))
        close(gauge.common(item.Shape).Volume,math.pi*.3**2*wall)

# Check each straight run to the center, allowing the H1 foot ring
# to transfer the connection between the two different centerlines.
web_height = float(params.BoardZ)-wall
def check_web(x,ya,yb,expected=True):
    web = Part.makeBox(rib_width,abs(yb-ya),web_height,V(x-rib_width/2,min(ya,yb),wall))
    close(web.common(base.Shape).Volume,web.Volume if expected else 0)

for x,y in mounts:
    sign = 1 if y>mid else -1
    start_y = y-sign*(float(params.SeatOD)/2-.2)
    if (x,y) == centers['H1']:
        # Terminate inside the annular wall, beyond the inner cutout.
        dx = abs(left_far_x-x)-rib_width/2
        check_web(x,start_y,left_far_y+math.sqrt(seat_r**2-dx**2)+.1)
        check_web(left_far_x,mid,left_far_y-seat_r)
        check_web(x,mid+rib_width,left_far_y-seat_r-wall,expected=False)
    else:
        check_web(x,start_y,mid)
    outside = V(x,y+sign*(float(params.SeatOD)/2+.5),wall+.2)
    assert not base.Shape.isInside(outside,1e-6,False), (x,y)
report['base_straight_posts'] = len(mounts)

# The lid retains four connections per post and a tapered outer gusset.
z0 = float(params.Ceiling)
radius = float(params.BossD)/2
for x,y in mounts:
    sign = 1 if y>mid else -1
    for dx,dy in [(1,0),(-1,0),(0,1),(0,-1)]:
        r = radius+.12
        assert lid.Shape.isInside(V(x+r*dx,y+r*dy,z0-.2),1e-6,False),(x,y,dx,dy)
    length = (high-y if sign>0 else y-low)-radius
    for fraction in (.25,.75):
        y_probe = y+sign*(radius+fraction*length)
        for level,expected in [(.12,True),(.5,fraction<.5),(.9,False)]:
            point = V(x,y_probe,z0-(z0-face_z)*level)
            assert lid.Shape.isInside(point,1e-6,False) == expected,point
report['Cover_cross_posts'] = len(mounts)

# Confirm that both edges of the foot rings follow the radial clearance.
gap_cell = params.getCellFromAlias('FootGap')
nominal_gap = float(params.FootGap)
for delta in (.2,0):
    params.set(gap_cell,str(nominal_gap+delta))
    doc.recompute()
    for x,y in foot_centers:
        for r,expected in [(seat_r+.1,not delta),(seat_r+wall+.1,bool(delta))]:
            assert base.Shape.isInside(V(x+r/math.sqrt(2),y+r/math.sqrt(2),3),1e-6,False)==expected,(x,y,r)
# Changing the rubber height must move only the underside of the feet.
cell = params.getCellFromAlias('FootH')
params.set(cell, '2.8')
doc.recompute()
close(float(params.FootH), 2.8)
close(float(params.FootZ), 5.2)
for foot in feet:
    close(foot.Shape.BoundBox.ZMin,5.2)
    close(foot.Shape.BoundBox.ZMax,8)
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
view.setCameraOrientation(App.Rotation(V(.25,-1,0), V(0,0,1), V(-1,-.25,.24),'ZXY').Q)
shot('接口侧')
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
