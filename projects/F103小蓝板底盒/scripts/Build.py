"""Build the open Blue Pill pin guard in FreeCAD. Model and print axes coincide."""
from pathlib import Path
import json
import runpy
import math
import re

import FreeCAD as App
import FreeCADGui as Gui
import MeshPart
import Part
import Sketcher
from PySide import QtCore
from PySide6.QtGui import QImage
from pivy import coin

root = Path(__file__).resolve().parents[1]
for folder in ('reports', 'previews', 'models', 'print'):
    (root / folder).mkdir(exist_ok=True)
if 'BluePill' in App.listDocuments():
    raise RuntimeError("请先保存并关闭已打开的小蓝板底盒，再重新生成。")
V = App.Vector
doc = App.newDocument('BluePill')
doc.Label = 'F103小蓝板底盒'
sheet = doc.addObject('Spreadsheet::Sheet', 'Dims')
sheet.Label = '底盒参数'
rows = [
    ('BoardL', '板长', 53.34, '立创 Type-C 板尺寸图，驱动内腔'),
    ('BoardW', '板宽', 22.86, '立创 Type-C 板尺寸图，驱动内腔'),
    ('BoardT', '板厚', 1.6, '驱动卡扣高度，待实测'),
    ('EndGap', '端部单边余量', .33, '沿长向'),
    ('SideGap', '侧边单边余量', .37, '沿宽向'),
    ('FloorT', '底板厚', 1.2, '打印面至内底'),
    ('WallT', '侧壁厚', 1.2, '四周'),
    ('WebT', '承托筋厚', .8, '围框等厚'),
    ('WebReach', '承托内伸', 1.7, '从侧壁内面量至承框内缘'),
    ('PinSpace', '板下净高', 10, '板底至内底，按层高调整'),
    ('Locator', '挡边高', 1.4, '相对板底'),
    ('InnerR', '腔角半径', .3, '内外圆角共心'),
    ('OpeningC', 'USB 口宽', 18, '两直边间距'),
    ('OpeningD', '调试口宽', 14.4, '两直边间距'),
    ('GripW', '取板口宽', 18, '两直边间距'),
    ('RecessC', 'USB 降边', 2.8, '从板底向下量'),
    ('RecessD', '调试降边', 1.6, '从板底向下量'),
    ('RecessG', '取板降边', 2.6, '从板底向下量'),
    ('CavityL', '净长', '=BoardL+2*EndGap', '内腔直边之间'),
    ('CavityW', '净宽', '=BoardW+2*SideGap', '内腔直边之间'),
    ('OuterL', '外长', '=CavityL+2*WallT', '长向为 X 轴'),
    ('OuterW', '外宽', '=CavityW+2*WallT', '宽向为 Y 轴'),
    ('SeatZ', '承面高度', '=FloorT+PinSpace', '以打印面为零'),
    ('RimH', '挡边顶面', '=SeatZ+Locator', '不含卡扣'),
    ('PitchPin', '针距', 2.54, '开缝落在相邻两针之间'),
    ('FlexGap', '弹臂侧缝', 1, '单侧通槽宽'),
    ('FlexW', '弹臂宽', '=2*PitchPin-FlexGap', '两槽内沿之间'),
    ('FlexRoot', '槽底高度', '=FloorT+0.8', '自打印面量起'),
    ('CatchGap', '扣根余量', .2, '从板顶至斜面起点'),
    ('CatchIn', '扣头内伸', 1, '上下斜面与竖直方向成 45 度'),
    ('CatchFlat', '扣尖直段', .2, '两段斜面之间'),
    ('CatchZ', '扣根高度', '=SeatZ+BoardT+CatchGap', '下斜面起点'),
    ('Overlap', '居中搭接', '=CatchIn-SideGap', '沿每侧 PCB 板边向内量'),
    ('OverallH', '外高', '=CatchZ+2*CatchIn+CatchFlat', '含两侧卡扣'),
    ('PitchRows', '排距', 15.24, '经典板机械图，检查参考'),
    ('StripH', '胶座高度', 2.54, '参考排针贴板安装'),
    ('ContactL', '长针外露', 6, '参考排针插接段'),
    ('DropPin', '针脚下伸', '=StripH+ContactL', '从板底量至针尖'),
    ('ClearTip', '针尖净空', '=PinSpace-DropPin', '参考计算，实物需核对'),
    ('PrintStep', '打印层高', .2, '含首层，检查用'),
]
for col, title, width in zip('ABCD', ('参数','数值','单位','说明'), (155,95,65,320)):
    sheet.set(col+'1',title)
    sheet.setColumnWidth(col,width)
sheet.setBackground('A1:D1', (0.12,0.31,0.43))
sheet.setForeground('A1:D1', (1.,1.,1.))
cells = {}
for i,(key, label, value, desc) in enumerate(rows, 2):
    for c, v in zip('ABCD', (label,value,'mm',desc)):
        sheet.set(c+str(i),str(v))
    cells[key] = 'B'+str(i)
    sheet.setAlias(cells[key],key)
doc.recompute()
body = doc.addObject('PartDesign::Body','Tray')
body.Label = '底盒'
body.ViewObject.ShapeColor = (.20,.43,.51)

def num(value):
    return float(sheet.evalExpression(value)) if isinstance(value,str) else float(value)

def bind(obj, name, value):
    if isinstance(value,str):
        code = re.sub(r'[A-Za-z]+', lambda m: 'Dims.'+m[0], value)
        obj.setExpression(name, '('+code+') * 1 mm')

def rect(left, bottom, right, top, radius):
    return [(left,bottom,radius),(right,bottom,radius),
            (right,top,radius),(left,top,radius)]

def outline(sk, vertices):
    """Constrain a closed orthogonal profile by line positions and tangent fillets."""
    pts = [V(num(x),num(y),0) for x,y,_ in vertices]
    corners = []
    for i, (p,(_,_,radius)) in enumerate(zip(pts,vertices)):
        prev, nxt = pts[i-1], pts[(i+1)%len(pts)]
        a, b = (prev-p).normalize(), (nxt-p).normalize()
        r = num(radius)
        corners.append((p+r*a,p+(a+b)*(r*(1-1/math.sqrt(2))),p+r*b))
    edges, arcs, dims, cons = [], [], [], []
    def constrain(kind,index,value):
        dims.append((len(cons),value))
        cons.append(Sketcher.Constraint(kind,index,*(() if kind=='Radius' else (1,)),num(value)))
    for i,(x,y,r) in enumerate(vertices):
        p,mid,q = corners[i]
        start = corners[i-1][2]
        line = sk.addGeometry(Part.LineSegment(start,p))
        edges.append(line)
        vertical = abs(start.x-p.x)<1e-7
        cons.append(Sketcher.Constraint('Vertical' if vertical else 'Horizontal',line))
        constrain('DistanceX' if vertical else 'DistanceY',line,x if vertical else y)
        arc = None
        if num(r):
            forward = (mid-p).cross(q-mid).z>0
            k = sk.addGeometry(Part.Arc(p,mid,q) if forward else Part.Arc(q,mid,p))
            constrain('Radius',k,r)
            arc = (k,1 if forward else 2,2 if forward else 1)
        arcs.append(arc)
    for i,(line,arc) in enumerate(zip(edges,arcs)):
        nxt = edges[(i+1)%len(edges)]
        if arc:
            k,u,v=arc
            cons.extend([Sketcher.Constraint('Tangent',line,2,k,u),
                         Sketcher.Constraint('Tangent',k,v,nxt,1)])
        else:
            cons.append(Sketcher.Constraint('Coincident',line,2,nxt,1))
    offset=sk.ConstraintCount
    sk.addConstraint(cons)
    for index,value in dims:
        bind(sk,f'Constraints[{offset+index}]',value)

def polygon(sk, points):
    """Straight-sided profile with driven vertex coordinates and joined ends."""
    values=[V(num(x),num(y),0) for x,y in points]
    edges=[sk.addGeometry(Part.LineSegment(p,q))
           for p,q in zip(values, values[1:]+values[:1])]
    for i,(edge,coords) in enumerate(zip(edges,points)):
        sk.addConstraint(Sketcher.Constraint('Coincident',edges[i-1],2,edge,1))
        for axis,value in zip(('DistanceX','DistanceY'),coords):
            n=sk.addConstraint(Sketcher.Constraint(axis,edge,1,num(value)))
            bind(sk,f'Constraints[{n}]',value)

def feature(label, profiles, length, z=0, cut=False, plane=None, reverse=False, profile_fn=outline):
    sk = body.newObject('Sketcher::SketchObject','Sketch')
    sk.Label = label+'轮廓'
    pos, rotation = plane or ((0,0,z),App.Rotation())
    sk.Placement = App.Placement(V(*(num(v) for v in pos)),rotation)
    for axis,value in zip('xyz',pos):
        bind(sk,'Placement.Base.'+axis,value)
    for profile in profiles:
        profile_fn(sk,profile)
    doc.recompute()
    if not sk.FullyConstrained or not sk.isValid():
        raise ValueError((label,sk.State,sk.getStatusString()))
    previous = body.Tip
    kind = 'Pocket' if cut else 'Pad'
    f = body.newObject('PartDesign::'+kind,kind)
    f.Label,f.Profile,f.Length = label,sk,num(length)
    bind(f,'Length',length)
    f.Reversed=reverse
    f.Refine=True
    doc.recompute()
    if not f.isValid() or f.Shape.isNull() or len(f.Shape.Solids)!=1:
        raise ValueError((label,f.State,f.getStatusString()))
    if previous:
        previous.Visibility=False
    sk.Visibility=False
    f.Visibility=True
    f.ViewObject.ShapeColor = body.ViewObject.ShapeColor
    f.ViewObject.LineWidth = 1.2
    return f

outer = rect('-OuterL/2','-OuterW/2','OuterL/2','OuterW/2','InnerR+WallT')
inner = rect('-CavityL/2','-CavityW/2','CavityL/2','CavityW/2','InnerR')
feature('圆角外形',[outer],'RimH')
feature('板下空腔',[inner],'RimH-FloorT','RimH',cut=True)

def mirror(start,end,sign):
    return (start,end) if sign>0 else ('-('+end+')','-('+start+')')

# The outer return of each loop overlaps the sidewall. Both ends carry the PCB.
rails=[]
for sx in (-1,1):
    for sy in (-1,1):
        for inset in ('0','WebT'):
            x0,x1=mirror('GripW/2+1.8+'+inset,'CavityL/2-1.6-'+inset,sx)
            y0,y1=mirror('CavityW/2-WebReach+'+inset,'CavityW/2+0.9-'+inset,sy)
            rails.append(rect(x0,y0,x1,y1,'1.1-'+inset))
feature('板边承框',rails,'PinSpace','FloorT')

def mouth(width,drop,rim,foot):
    half=width+'/2'
    end='('+half+'+2)'
    floor='SeatZ-'+drop
    return [('-'+end,'RimH+1',0),('-'+end,'RimH',0),
            ('-'+half,'RimH',rim),('-'+half,floor,foot),
            (half,floor,foot),(half,'RimH',rim),
            (end,'RimH',0),(end,'RimH+1',0)]

# The sketch normal is +X at both ends. Cut only the wall nearest each sketch.
yz=App.Rotation(V(1,1,1),120)
feature('Type-C 让位',[mouth('OpeningC','RecessC',1.,1.5)],'WallT+1.2',
        plane=(('-OuterL/2-1',0,0),yz),cut=True,reverse=True)
feature('SWD 让位',[mouth('OpeningD','RecessD',1.,1.5)],'WallT+1.2',
        plane=(('OuterL/2+1',0,0),yz),cut=True)
xz=((0,'-OuterW/2-1',0),App.Rotation(V(1,0,0),90))
feature('两侧取板口',[mouth('GripW','RecessG',1.6,2.1)],'OuterW+2',plane=xz,cut=True)

# Both opposing tongues grow from the original side walls. Round the slot
# roots, keep the floor solid, and avoid cutting the four board supports.
slots=[]
hooks=[]
for sign in (-1,1):
    a,b=mirror('FlexW/2','FlexW/2+FlexGap',sign)
    slots.append(rect(a,'FlexRoot',b,'RimH','FlexGap*0.45'))
    wall='CavityW/2'
    nose=wall+'-CatchIn'
    start='SeatZ-RecessG-PrintStep'
    hook=[(wall,start),(wall,'CatchZ'),(nose,'CatchZ+CatchIn'),
          (nose,'CatchZ+CatchIn+CatchFlat'),(wall,'OverallH'),
          ('OuterW/2','OverallH'),('OuterW/2',start)]
    hooks.append([(f'-({u})' if sign<0 else u,v) for u,v in hook])
feature('弹臂开缝',slots,'OuterW+2',plane=xz,cut=True)
feature('两侧卡扣',hooks,'FlexW',plane=(('-FlexW/2',0,0),yz),profile_fn=polygon)
doc.recompute()

# Hardware is a separate hidden dimensional reference. Nothing here cuts the tray.
ref=doc.addObject('App::Part','Gauge')
ref.Label='板与排针'
def box(label,x,y,z,l,w,h):
    solid=ref.newObject('Part::Box','Box')
    solid.Label=label
    for prop,value in zip(('Length','Width','Height'),(l,w,h)):
        setattr(solid,prop,num(value))
        bind(solid,prop,value)
    solid.Placement=App.Placement(V(num(x),num(y),num(z)),App.Rotation())
    for axis,value in zip('xyz',(x,y,z)):
        bind(solid,'Placement.Base.'+axis,value)
    return solid

def combine(label,pieces,color):
    item=ref.newObject('Part::Compound','Compound')
    item.Label=label
    item.Links=pieces
    for piece in pieces:
        piece.Visibility=False
    item.ViewObject.ShapeColor=color
    item.ViewObject.LineWidth=1.0
    return item

pcb=box('PCB 外形','-BoardL/2','-BoardW/2','SeatZ','BoardL','BoardW','BoardT')
pcb.ViewObject.ShapeColor=(.13,.29,.66)
pcb.ViewObject.LineWidth=1.
strips=[]
pins=[]
for k,side in enumerate(('-PitchRows/2','PitchRows/2')):
    strips.append(box('胶座'+str(k+1),-25.25,side+'-1.25','SeatZ-StripH',50.5,2.50,'StripH'))
    for i in range(20):
        pins.append(box('针脚'+str(20*k+i+1),f'({i-9.5})*PitchPin-0.32',side+'-0.32',
                        'SeatZ-DropPin',.64,.64,'ContactL'))
seats=combine('排针胶座',strips,(.14,.16,.19))
tips=combine('排针插接段',pins,(.95,.70,.29))
doc.recompute()

def valid():
    bad=[o.Name for o in doc.Objects if not o.isValid()]
    if bad or not body.Shape.isValid() or len(body.Shape.Solids)!=1:
        raise ValueError(('重算异常',bad))
    for sketch in doc.findObjects('Sketcher::SketchObject'):
        if not sketch.FullyConstrained:
            raise ValueError(sketch.Label+' 未完全约束')

def near(a,b):
    if abs(a-b)>1e-5:
        raise ValueError((a,b))

def test_edit():
    volume=body.Shape.Volume
    for key in ('BoardL','BoardW','PinSpace','BoardT','CatchIn'):
        old=num(key)
        sheet.set(cells[key],str(old+.4))
        doc.recompute()
        valid()
        b=body.Shape.BoundBox
        for dim,expect in zip((b.XLength,b.YLength,b.ZLength),('OuterL','OuterW','OverallH')):
            near(dim,num(expect))
        near(tips.Shape.BoundBox.ZMin,num('SeatZ-DropPin'))
        near(pcb.Shape.BoundBox.ZMin,num('SeatZ'))
        near(pcb.Shape.BoundBox.XLength,num('BoardL'))
        near(pcb.Shape.BoundBox.YLength,num('BoardW'))
        # Both ends of the rails and the three pockets must follow their walls.
        for face in body.Shape.Faces:
            if face.BoundBox.ZLength<1e-6:
                z=face.BoundBox.ZMin
                if min(abs(z-num(t)) for t in (0,'FloorT','SeatZ','RimH','OverallH','FlexRoot',
                      'SeatZ-RecessC','SeatZ-RecessD','SeatZ-RecessG'))>1e-5:
                    raise ValueError((key,'台阶未随动',z))
        sheet.set(cells[key],str(old))
        doc.recompute()
        valid()
        near(volume,body.Shape.Volume)

def shifted(shape,x,y,z):
    copy=shape.copy()
    copy.translate(V(x,y,z))
    return copy

def check_hooks(part):
    # Sweep the board vertically past each catch, checking that the noses
    # obstruct lift when seated and can clear the outline when moved outward.
    half=num('BoardW')/2
    slot=num('SideGap')
    lift=num('CatchGap+SideGap')
    results=[]
    for side in (-1,1):
        window=Part.makeBox(num('FlexW')+1,6,6,
            V(-num('FlexW')/2-.5,half-3 if side>0 else -half-3,num('RimH')))
        hook=part.common(window)
        assert hook.isValid() and len(hook.Solids)==1
        edge=hook.BoundBox.YMin if side>0 else -hook.BoundBox.YMax
        cover=half-edge
        near(cover,num('Overlap'))
        assert cover>slot
        for dy in (-slot,0,slot):
            play=lift-side*dy
            before=shifted(pcb.Shape,0,dy,play-.01)
            after=shifted(pcb.Shape,0,dy,play+.05)
            assert hook.common(before).Volume<1e-6 and hook.common(after).Volume>.001
            path=Part.makeBox(num('BoardL'),2*half,8,V(-num('BoardL')/2,dy-half,num('SeatZ')))
            release=cover+side*dy+.1
            opened=shifted(hook,0,side*release,0)
            near(opened.distToShape(path)[0],.1)
            results.append([side,dy,round(cover+side*dy,3),round(play,3),round(release,3)])
    return results

def check():
    valid()
    test_edit()
    part=body.Shape
    bb=part.BoundBox
    levels=sorted({round(f.BoundBox.ZMin,6) for f in part.Faces if f.BoundBox.ZLength<1e-6})
    for h in levels:
        near(h/num('PrintStep'),round(h/num('PrintStep')))
    for a,b in zip((bb.XLength,bb.YLength,bb.ZLength,bb.ZMin),(56.4,26,15.2,0)):
        near(a,b)
    seat=num('SeatZ')
    # Sweep a solid envelope over the complete vertical loading path. This also
    # checks the void between rows and the whole specified XY float of the board.
    sx,sy=num('EndGap'),num('SideGap')
    top=num('OverallH')+1
    bottom=num('SeatZ-DropPin')
    allowance=Part.makeBox(50.85+2*sx, num('PitchRows')+2.7+2*sy,top-bottom,
                    V(-50.85/2-sx,-num('PitchRows')/2-1.35-sy,bottom))
    halo=part.distToShape(allowance)[0]
    if halo<.7 or part.common(allowance).Volume>1e-6:
        raise ValueError(('排针通道净空',halo))
    tip=bottom-num('FloorT')
    near(tip,1.46)
    # Press the model down 0.02 mm to measure bearing on each separate land.
    check_areas=[]
    # A square PCB corner first meets a round cavity at the tangent point.
    # Test both axial stops and all four 45-degree tangencies independently.
    trim=num('InnerR')*(1-1/math.sqrt(2))
    poses=[(0,0),(-sx,0),(sx,0),(0,-sy),(0,sy)]
    poses.extend((i*(sx-trim),j*(sy-trim)) for i in (-1,1) for j in (-1,1))
    for dx,dy in poses:
        flat=shifted(pcb.Shape,dx,dy,0)
        if part.common(flat).Volume>1e-6:
            raise ValueError(('板角干涉',dx,dy))
        section=part.common(shifted(flat,0,0,-.02))
        areas=[s.Volume/.02 for s in section.Solids]
        if len(areas)!=4 or min(areas)<8:
            raise ValueError(('板边承托不足',dx,dy,areas))
        check_areas.append([dx,dy,round(sum(areas),3),round(min(areas),3)])
    for i in (-1,1):
        for j in (-1,1):
            if part.common(shifted(pcb.Shape,i*sx,j*sy,0)).Volume<1e-5:
                raise ValueError('四角限位缺失')
    # Hypothetical plug envelopes start outside the tray and end at the PCB edge.
    openings={}
    for name,side,width,under in (('Type-C',-1,14,2.4),('SWD',1,12,1.0)):
        inside=num('BoardL')/2-sx
        p=Part.makeBox(10,width+2*sy,10,V(inside if side==1 else -inside-10,-width/2-sy,seat-under))
        clearance=part.distToShape(p)[0]
        if clearance<.25 or part.common(p).Volume>1e-6:
            raise ValueError((name,clearance,part.distToShape(p)[1][:2],part.common(p).Volume, p.BoundBox))
        openings[name]=round(clearance,4)
    return dict(size=[bb.XLength,bb.YLength,bb.ZLength],flat_levels=levels,
                pin_gap=round(tip,4),swept_min_gap=round(halo,4),ports=openings,
                support_xy_total_min=check_areas,clips_side_shift_cover_play_release=check_hooks(part),
                volume=part.Volume)

checks=check()
(root/'reports/geometry.json').write_text(json.dumps(checks,indent=2))
mesh=MeshPart.meshFromShape(Shape=body.Shape,LinearDeflection=.012,AngularDeflection=.09,Relative=False)
if not mesh.isSolid():
    raise ValueError('底盒网格未闭合')
mesh.write(str(root/'print/底盒.stl'))
step=root/'models/底盒.step'
Part.export([body],str(step))
step.write_bytes(b'\n'.join(line.rstrip() for line in step.read_bytes().splitlines())+b'\n')
back=Part.read(str(step))
if not back.isValid() or len(back.Solids)!=1 or abs(back.Volume-body.Shape.Volume)>.001:
    raise ValueError('STEP 回读不符')

runpy.run_path(str(root/'scripts/CheckPrint.py'))['main']()
view=Gui.activeDocument().activeView()
view.setCameraType('Orthographic')
Gui.Selection.clearSelection()

def shot(name,direction,center,height,width_px=1440,height_px=920):
    up=V(0,0,1) if direction[:2]!=(0,0) else V(0,1,0)
    rotation=App.Rotation(V(),up,V(*direction),'ZYX')
    view.setCameraOrientation(rotation.Q)
    Gui.updateGui()
    view.fitAll()
    loop=QtCore.QEventLoop()
    QtCore.QTimer.singleShot(350,loop.quit)
    loop.exec_()
    node=view.getCameraNode()
    eye=V(*center)+rotation.multVec(V(0,0,125))
    node.position.setValue(coin.SbVec3f(*eye))
    node.focalDistance.setValue(125)
    node.nearDistance.setValue(40)
    node.farDistance.setValue(210)
    node.height.setValue(height)
    Gui.updateGui()
    file=str(root/'previews'/(name+'.png'))
    # The Mac OpenGL context can return a white first frame on startup.
    for attempt in range(3):
        Gui.Selection.clearSelection()
        Gui.Selection.clearPreselection()
        view.setCameraOrientation(rotation.Q)
        node.position.setValue(coin.SbVec3f(*eye))
        node.height.setValue(height)
        view.saveImage(file,width_px,height_px,'White')
        sample=QImage(file).scaled(40,28)
        if not sample.isNull() and any(sample.pixelColor(x,y).red()<200
                                      for x in range(40) for y in range(28)):
            return
        Gui.updateGui()
        QtCore.QTimer.singleShot(400,loop.quit)
        loop.exec_()
    raise RuntimeError('预览空白 '+name)

draw=runpy.run_path(str(root/'scripts/Section.py'))['draw']
for pitch,clip in ((7.5,False),(.5,True)):
    draw(root/'previews',body.Shape,pcb.Shape,seats.Shape,tips.Shape,pitch*num('PitchPin'),
         clip=clip,expected_gap=checks['pin_gap'])

body.Visibility=True
body.Tip.Visibility=True
ref.Visibility=True
for obj in (pcb,seats,tips):
    obj.Visibility=True
doc.recompute()
view.viewAxonometric()
view.fitAll()
Gui.updateGui()
view.saveImage(str(root/'reports/initial.png'),640,400,'White')
shot('落板',(-.48,-1,.84),(0,0,6.3),47)
ref.Placement=App.Placement(V(0,0,13),App.Rotation())
doc.recompute()
shot('放入方向',(-.38,-1,.54),(0,0,13),51,1440,1050)
ref.Placement=App.Placement()
for obj in (pcb,seats,tips,ref):
    obj.Visibility=False
doc.recompute()
shot('俯视',(0,0,1),(0,0,6.3),32,1440,720)
shot('底盒',(-.5,-1,.88),(0,0,6.3),48)
Gui.Selection.clearSelection()
Gui.Selection.clearPreselection()
doc.recompute()
valid()
doc.saveAs(str(root/'models/F103小蓝板底盒.FCStd'))
