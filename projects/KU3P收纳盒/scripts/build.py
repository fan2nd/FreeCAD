"""Run in FreeCAD via Build.FCMacro. Dimensions in mm, lid built in print orientation."""
from pathlib import Path
import math
import json
import FreeCAD as App
import FreeCADGui as Gui
import Part, Sketcher, MeshPart
from PySide import QtCore

root = Path(__file__).resolve().parents[1]
for folder in ('models', 'previews', 'print', 'reports'):
    (root / folder).mkdir(exist_ok=True)
doc = App.newDocument('KU3P')
doc.Label = 'KU3P收纳盒'
V = App.Vector
sheet = doc.addObject('Spreadsheet::Sheet', 'Dimensions')
sheet.Label = '驱动参数'
rows = [
    ('Length','外长',190,'确认'), ('Width','外宽',90,'确认'),
    ('Height','总高',32.6,'确认'), ('Cap','上盖高度',7,'设计'),
    ('BaseH','下盒高度','=K_Height-K_Cap','分合面'),
    ('Wall','外壁和面板厚',1.2,'设计'), ('Rib','筋及围壁厚',0.8,'设计'),
    ('Corner','外角半径',2,'原外形'),
    ('Inside','内腔半径','=K_Corner-K_Wall','与外角同心'),
    ('Turn','围壁小圆角',0.8,'大圆角加围壁厚度'),
    ('BoardZ','板底标高',10,'外底为零'), ('BoardT','PCB 厚',1.6,'假设'),
    ('Hood','罩高',14,'实测'), ('Head','普通螺头突出',1,'实测'),
    ('Mount','挡板螺头突出',2,'实测'), ('HeadD','螺头直径',5.6,'照片估值'),
    ('Post','托柱直径',5,'设计'), ('Mag','磁铁直径',4,'指定'),
    ('Thick','磁铁厚',2,'指定'), ('Bore','磁铁孔径','=K_Mag+0.2','胶粘余量'),
    ('Depth','磁铁孔深','=K_Thick+0.2','整层'),
    ('Slot','线槽净宽',8.5,'两座之间'), ('Ear','折耳高出挡板',3.58,'标准参考'),
    ('EarW','折耳宽',18.59,'标准参考'), ('Rise','挡板高出罩面',1,'实测'),
    ('SeatY','磁铁横向偏距',40.7,'相对盒中心'),
    ('SeatSpan','磁铁座根宽',10,'含两侧过渡，保留线槽'),
    ('RootR','磁铁座根圆角',1.2,'接外壁'),
    ('SeatW','磁铁座身宽','=K_SeatSpan-2*K_RootR','不含根部过渡'),
    ('NoseR','磁铁座前圆角',3,'朝内腔'),
    ('Reach','盖筋伸出量','=K_Height-K_Wall-K_BoardZ-K_BoardT-K_Hood','贴罩'),
    ('Layer','层高',0.2,'打印校验'), ('Plug','双排壳厚',5.6,'假设，不含键'),
    ('KeyT','凸键高度',1.2,'假设'), ('PlugW','双排壳宽',13.5,'假设'),
    ('Single','单排壳厚',2.6,'假设'), ('SingleW','单排壳宽',15.5,'假设'),
    ('PlugL','插壳长度',15,'两壳暂按相同长度估算'),
    ('TieH','线槽筋高',2.4,'自槽底起，保留上方走线空间'),
    ('CapTie','上盖加强筋高',2.4,'自顶板内面起，避开罩面'),
    ('FrameL','盖框外长',140,'沿盒长居中'),
    ('FrameR','盖框外圆角',6,'内圆角扣除筋厚'),
    ('StopY','限位筋中心偏移',-5.1,'打印方向两限位面中线'),
    ('StopPitch','限位筋中心距',49,'对应金属罩实边')]
for col, label, width in zip('ABCD', ['参数','数值','单位','说明'], [160,100,65,190]):
    sheet.set(col+'1',label)
    sheet.setColumnWidth(col,width)
cells = {}
for i,(key,label,val,note) in enumerate(rows,2):
    cells[key] = 'B'+str(i)
    for col, value in zip('ABCD',[label,val,'mm',note]):
        sheet.set(col+str(i),str(value))
    sheet.setAlias(cells[key],'K_'+key)
doc.recompute()

def expr(value):
    import re
    return re.sub(r'[A-Za-z]+',lambda m:'Dimensions.K_'+m[0],str(value))

def number(value):
    return float(sheet.evalExpression(expr(value)))

def bind(obj,prop,value):
    if isinstance(value,str):
        obj.setExpression(prop,'('+expr(value)+') * 1 mm')

def body(name,label,color):
    item = doc.addObject('PartDesign::Body',name)
    item.Label = label
    item.ViewObject.ShapeColor = color
    return item

def profile(item,label,z):
    sk = item.newObject('Sketcher::SketchObject','Sketch')
    sk.Label = label+'轮廓'
    sk.Placement = App.Placement(V(0,0,number(z)),App.Rotation())
    bind(sk,'Placement.Base.z',z)
    return sk

def dimension(sk,kind,args,val):
    n = sk.addConstraint(Sketcher.Constraint(kind,*args,number(val)))
    bind(sk,'Constraints[%d]'%n,val)

def polygon(sk,points):
    start = sk.GeometryCount
    verts = [V(number(x),number(y),0) for x,y in points]
    for a,b in zip(verts,verts[1:]+verts[:1]):
        sk.addGeometry(Part.LineSegment(a,b),False)
    for j,(x,y) in enumerate(points):
        i = start+j
        sk.addConstraint(Sketcher.Constraint('Coincident',i,2,start+(j+1)%len(points),1))
        dimension(sk,'DistanceX',(i,1),x)
        dimension(sk,'DistanceY',(i,1),y)

def rect(sk,x,y,u,v):
    polygon(sk,[(x,y),(u,y),(u,v),(x,v)])

def circle(sk,x,y,d):
    i = sk.addGeometry(Part.Circle(V(number(x),number(y),0),V(0,0,1),number(d)/2))
    dimension(sk,'DistanceX',(i,3),x)
    dimension(sk,'DistanceY',(i,3),y)
    dimension(sk,'Diameter',(i,),d)

def finish(item,sk,label,length,cut=False):
    doc.recompute()
    kind = 'Pocket' if cut else 'Pad'
    old = item.Tip
    obj = item.newObject('PartDesign::'+kind,kind)
    obj.Label = label
    obj.Profile = sk
    obj.Length = number(length)
    bind(obj,'Length',length)
    doc.recompute()
    if old:
        old.Visibility = False
    sk.Visibility = False
    obj.Visibility = True
    obj.ViewObject.ShapeColor = item.ViewObject.ShapeColor
    obj.ViewObject.LineWidth = 1.0
    assert obj.isValid() and not obj.Shape.isNull(), (label,obj.State)
    return obj

def round_vertical(item,label,corners,radius):
    """Choose vertical edges by their sketch vertices, independent of edge order."""
    src = item.Tip
    points = [(number(x),number(y)) for x,y in corners]
    edges = []
    for i,edge in enumerate(src.Shape.Edges,1):
        box = edge.BoundBox
        if box.ZLength>1 and box.XLength<1e-6 and box.YLength<1e-6:
            if any(math.hypot(box.XMin-x,box.YMin-y)<1e-5 for x,y in points):
                edges.append('Edge%d'%i)
    if len(edges)!=len(points):
        raise ValueError((label,points,edges))
    fil = item.newObject('PartDesign::Fillet','Fillet')
    fil.Label = label
    fil.Base = (src,edges)
    fil.Radius = number(radius)
    bind(fil,'Radius',radius)
    doc.recompute()
    src.Visibility = False
    fil.ViewObject.LineWidth = 1.0
    if not fil.isValid() or fil.Shape.isNull():
        raise ValueError(label)

base = body('Tray','下盒',(0.36,0.57,0.68))
lid = body('CapBody','上盖',(0.78,0.86,0.89))
centers = [('-Length/2+30','SeatY'),('Length/2-14','SeatY'),
           ('-Length/2+30','-SeatY'),('Length/2-14','-SeatY')]
for item,h in [(base,'BaseH'),(lid,'Cap')]:
    sk = profile(item,'外形',0)
    rect(sk,'-Length/2','-Width/2','Length/2','Width/2')
    finish(item,sk,'外形',h)
    round_vertical(item,'外角',[(x,y) for x in ('-Length/2','Length/2')
                                for y in ('-Width/2','Width/2')],'Corner')
    sk = profile(item,'内腔',h)
    rect(sk,'-Length/2+Wall','-Width/2+Wall','Length/2-Wall','Width/2-Wall')
    finish(item,sk,'内腔',h+'-Wall',True)
    round_vertical(item,'内角',[(x,y) for x in ('-Length/2+Wall','Length/2-Wall')
                                for y in ('-Width/2+Wall','Width/2-Wall')],'Inside')
    sk = profile(item,'磁铁座','Wall')
    nose,roots = [],[]
    for x,y in centers:
        sign = '-' if y.startswith('-') else ''
        sides = (x+'-SeatW/2',x+'+SeatW/2')
        front = sign+'(SeatY-Bore/2-Wall)'
        rect(sk,sides[0],front,sides[1],sign+'(Width/2-Wall/2)')
        for side in sides:
            nose.append((side,front))
            roots.append((side,sign+'(Width/2-Wall)'))
    finish(item,sk,'磁铁座',h+'-Wall')
    round_vertical(item,'座前圆角',nose,'NoseR')
    round_vertical(item,'座根圆角',roots,'RootR')
    sk = profile(item,'磁铁孔',h)
    for x,y in centers:
        circle(sk,x,y,'Bore')
    finish(item,sk,'磁铁孔','Depth',True)

# The upper divider doubles as the cable channel wall.
top = 'Width/2-Wall-Slot'
sk = profile(base,'板边','Wall')
contour = [(-92,top+'-Rib'),(-92,-41),(-78,-41),(-78,-31),(-64,-31),
           (-64,-23),(-48,-23),(-48,-36.45),(18.5,-36.45),(18.5,-23),
           (90,-23),(90,top+'-Rib')]
outer = [('-92-Rib',top),('-92-Rib','-41-Rib'),('-78+Rib','-41-Rib'),
         ('-78+Rib','-31-Rib'),('-64+Rib','-31-Rib'),('-64+Rib','-23-Rib'),
         ('-48-Rib','-23-Rib'),('-48-Rib','-36.45-Rib'),
         ('18.5+Rib','-36.45-Rib'),('18.5+Rib','-23-Rib'),
         ('90+Rib','-23-Rib'),('90+Rib',top)]
polygon(sk,contour)
polygon(sk,outer[::-1])
finish(base,sk,'板边限位','BaseH-Wall')
small,large = [],[]
for i,point in enumerate(contour):
    a,b = contour[i-1],contour[(i+1)%len(contour)]
    x,y = map(number,point)
    turn = (x-number(a[0]))*(number(b[1])-y)-(y-number(a[1]))*(number(b[0])-x)
    inner,external = (small,large) if turn>0 else (large,small)
    inner.append(point)
    external.append(outer[i])
round_vertical(base,'围壁小圆角',small,'Turn')
round_vertical(base,'围壁大圆角',large,'Turn+Rib')

# Tie the ring into the end walls, long wall and solid sides of the magnet seats.
sk = profile(base,'外围直筋','Wall')
seat_edge = 'SeatY-Bore/2-Wall'
for x in ('-Length/2+30','Length/2-14'):
    rect(sk,x+'-Rib/2',top+'-Rib/2',x+'+Rib/2',seat_edge+'+Rib/2')
    y = -31 if x.startswith('-') else -23
    rect(sk,x+'-Rib/2',f'{y}-Rib/2',x+'+Rib/2','-('+seat_edge+')-Rib/2')
for x,y in [(-85,-41),(-24.5,-36.45),(10,-36.45),(37.5,-23),(61,-23)]:
    rect(sk,f'{x}-Rib/2','-Width/2+Wall/2',f'{x}+Rib/2',f'{y}-Rib/2')
for start,end,positions in [('-Length/2+Wall/2','-92-Rib/2',[-31,-10,10,28.45]),
                            ('90+Rib/2','Length/2-Wall/2',[-17.55,5,28.45])]:
    for y in positions:
        rect(sk,start,f'{y}-Rib/2',end,f'{y}+Rib/2')
finish(base,sk,'外围直筋','BaseH-Wall')
posts = [(86,28.45),(37.5,28.45),(-24.5,28.45),
         (86,-17.55),(37.5,-17.55),(-24.5,-17.55),(-71,28.45),(-71,-26.05)]
sk = profile(base,'线槽横筋','Wall')
# Continue the two middle post ribs across the divider, keeping both plug bays clear.
ties = [x for x,y in posts if y>0 and -60<x<76]
for x in [-50,min(ties),sum(ties)/len(ties),max(ties),63]:
    rect(sk,f'{x}-Rib/2',top+'-Rib/2',f'{x}+Rib/2','Width/2-Wall/2')
finish(base,sk,'线槽横筋','TieH')
for group,key,label in [(posts[:6],'Head','普通托柱'),(posts[6:],'Mount','挡板托柱')]:
    sk = profile(base,label,'Wall')
    for x,y in group:
        circle(sk,x,y,'Post')
    finish(base,sk,label,'BoardZ-Wall-'+key)
sk = profile(base,'柱根直筋','Wall')
for x,y in posts:
    end = top if y>0 else (-31.5 if x==-71 else -36.9 if x==-24.5 else -23.5)
    rect(sk,f'{x}-Rib/2',y,f'{x}+Rib/2',end)
finish(base,sk,'柱根直筋','BoardZ-Mount-Wall-1')

# Keep both contact strips on the existing cover lands; offset the frame about them.
sk = profile(lid,'盖框','Wall')
frame_corners = []
for inset in ('','-Rib'):
    half_x = '(FrameL/2'+inset+')'
    half_y = '((StopPitch+Rib)/2'+inset+')'
    xs = ('-'+half_x,half_x)
    ys = ('StopY-'+half_y,'StopY+'+half_y)
    rect(sk,xs[0],ys[0],xs[1],ys[1])
    frame_corners.append([(x,y) for x in xs for y in ys])
finish(lid,sk,'盖框','CapTie')
round_vertical(lid,'盖框外角',frame_corners[0],'FrameR')
round_vertical(lid,'盖框内角',frame_corners[1],'FrameR-Rib')

sk = profile(lid,'十字筋','Wall')
xl,xr = '-Length/2+Wall/2','Length/2-Wall/2'
yb,yt = '-Width/2+Wall/2','Width/2-Wall/2'
lo,hi = 'StopY-Rib/2','StopY+Rib/2'
a,b = '-Rib/2','Rib/2'
polygon(sk,[(xl,lo),(a,lo),(a,yb),(b,yb),(b,lo),(xr,lo),
            (xr,hi),(b,hi),(b,yt),(a,yt),(a,hi),(xl,hi)])
finish(lid,sk,'十字筋','CapTie')
sk = profile(lid,'罩面限位','Wall+CapTie')
for center in ('StopY-StopPitch/2','StopY+StopPitch/2'):
    rect(sk,-20,center+'-Rib/2',4,center+'+Rib/2')
finish(lid,sk,'罩面限位','Reach-CapTie')
lid.Placement = App.Placement(V(0,0,number('Height')),App.Rotation(V(1,0,0),180))
bind(lid,'Placement.Base.z','Height')
doc.recompute()

refs = []
def reference(name,label,z,h,points,color=(0.61,0.66,0.71)):
    item = body(name,label,color)
    sk = profile(item,label,z)
    if len(points)==4:
        rect(sk,*points)
    else:
        polygon(sk,points)
    finish(item,sk,label,h)
    refs.append(item)
    return item

pcb = reference('Board','板卡','BoardZ','BoardT',
    [(-77,33.45),(89,33.45),(89,-22),(16,-22),(16,-35.45),(-22,-35.45),
     (-22,-28),(-24,-28),(-24,-35.45),(-35,-35.45),(-35,-22),(-40,-22),
     (-40,-30),(-47,-30),(-47,-22),(-65,-22),(-65,-30),(-77,-30)],(0.13,0.47,0.36))
hood = reference('Hood','金属罩包络','BoardZ+BoardT','Hood',(-77,-21.8,89,33.2))
bracket = reference('Bracket','挡板','BoardZ-2','BoardT+Hood+Rise+2',(-80,-40,-79,33.45))
sk = profile(bracket,'折耳','BoardZ+BoardT+Hood+Rise+Ear-EarW')
rect(sk,-91,32.45,-79,33.45)
finish(bracket,sk,'折耳','EarW')
for i,y in enumerate([-20,-5],1):
    reference('Port','接口包络'+str(i),'BoardZ+BoardT',11.5,(-82.5,y,-80,y+14))
for i,(x,y) in enumerate(posts):
    screw = body('Head','螺头'+str(i+1),(0.37,0.4,0.42))
    key = 'Head' if i<6 else 'Mount'
    sk = profile(screw,'螺头','BoardZ-'+key)
    circle(sk,x,y,'HeadD')
    finish(screw,sk,'螺头',key)
    refs.append(screw)
plug = reference('Plug','双排母壳',3,'PlugW',(-44,top+'+0.7','-44+PlugL',top+'+0.7+Plug'),(0.22,0.25,0.32))
sk = profile(plug,'定位键','3+PlugW/2-2')
rect(sk,-44,top+'+0.7+Plug',-35,top+'+0.7+Plug+KeyT')
finish(plug,sk,'定位键',4)
single = reference('Single','单排壳',2,'SingleW',(-19,top+'+0.7','-19+PlugL',top+'+0.7+Single'),(0.3,0.34,0.4))
doc.recompute()


report = {}
def check(condition,*details):
    if not condition:
        raise ValueError(details)

def clear(a,b,label):
    overlap = a.common(b).Volume
    check(overlap<1e-5,label,overlap)

def validate():
    doc.recompute()
    for item in [base,lid]+refs:
        check(item.Shape.isValid() and len(item.Shape.Solids)==1,item.Label)
    for obj in doc.Objects:
        check(obj.isValid(),obj.Label,obj.State)
        if obj.TypeId=='Sketcher::SketchObject':
            check(obj.FullyConstrained,obj.Label)
    clear(base.Shape,lid.Shape,'分合面')
    for item in refs:
        clear(base.Shape,item.Shape,item.Label+'下盒')
        clear(lid.Shape,item.Shape,item.Label+'上盖')
    for a,b in [(plug,single),(plug,pcb),(single,pcb)]:
        clear(a.Shape,b.Shape,'插壳')
    bb = Part.makeCompound([base.Shape,lid.Shape]).BoundBox
    report['size'] = [bb.XLength,bb.YLength,bb.ZLength]
    check(all(abs(a-b)<1e-6 for a,b in zip(report['size'],[190,90,32.6])),bb)
    report['contact_mm2'] = []
    for x,y in posts:
        z = number('BoardZ-Mount' if x==-71 else 'BoardZ-Head')
        probe = Part.makeCylinder(number('HeadD')/2,.01,V(x,y,z-.01))
        area = base.Shape.common(probe).Volume/.01
        check(abs(area-math.pi*number('Post')**2/4)<.001,x,y,area)
        report['contact_mm2'].append(area)
    report['ear_top_clearance'] = number('Height-Wall')-bracket.Shape.BoundBox.ZMax
    report['key_clearance'] = number('Width/2-Wall')-plug.Shape.BoundBox.YMax
    for part in [base,lid]:
        local = part.Tip.Shape
        # A full annulus at every bore must remain inside the seat after rounding.
        height = number('BaseH' if part==base else 'Cap')
        radius = number('Bore/2')
        for x,y in centers:
            start = V(number(x),number(y),height-number('Depth'))
            rim = Part.makeCylinder(radius+number('Wall'),number('Depth'),start).cut(
                Part.makeCylinder(radius,number('Depth'),start))
            check(rim.cut(local).Volume<1e-5,part.Label,x,y,'孔周余厚')
        levels = sorted({round(face.BoundBox.ZMin,6) for face in local.Faces if face.BoundBox.ZLength<1e-6})
        report[part.Name] = levels
        for z in levels:
            check(abs(z/number('Layer')-round(z/number('Layer')))<1e-5,part.Name,z)

validate()
for key,test,item in [('NoseR',3.1,base),('RootR',1.3,lid),
                      ('FrameR',7,lid),('FrameL',142,lid),('CapTie',2.6,lid),('TieH',2.6,base),
                      ('Corner',2.2,base),('Turn',0.9,base),('Post',4.8,base),
                      ('BoardT',1.8,lid),('Slot',8.3,base),('KeyT',1.4,plug)]:
    old = number(key)
    vol = item.Shape.Volume
    sheet.set(cells[key],str(test))
    doc.recompute()
    check(item.Shape.isValid() and abs(item.Shape.Volume-vol)>0.01,key)
    sheet.set(cells[key],str(old))
    doc.recompute()
    check(abs(item.Shape.Volume-vol)<1e-4,key,'restore')
validate()
channel = Part.makeBox(136,number('Slot'),number('BaseH-Wall-TieH'),
                       V(-60,number(top),number('Wall+TieH')))
clear(channel,base.Shape,'横筋上方连续走线空间')
clear(channel,lid.Shape,'合盖走线空间')
report['lid_tie_gap'] = number('Cap-Wall-CapTie')
check(report['lid_tie_gap']>0,'横筋超出分合面')
report['slot_clear_height'] = channel.BoundBox.ZLength
for item in refs:
    # Sweep each underside to above the tray for vertical insertion.
    for face in item.Shape.Faces:
        if face.BoundBox.ZLength<1e-6 and face.normalAt(0,0).z<-.99:
            path = face.extrude(V(0,0,number('BaseH')))
            clear(path,base.Shape,item.Label+'装取')
            if item in (plug,single):
                for other in refs:
                    if other != item:
                        clear(path,other.Shape,item.Label+'独立取放')
for face in lid.Shape.Faces:
    if face.BoundBox.ZLength<1e-6 and face.normalAt(0,0).z<-.99:
        path = face.extrude(V(0,0,number('Cap')))
        for item in refs:
            clear(path,item.Shape,'合盖'+item.Label)
report['vertical_travel'] = True
for item in refs:
    item.Visibility = False
for item in [base,lid]:
    item.Visibility = True
    Part.export([item],str(root/'models'/(item.Label+'.step')))
    mesh = MeshPart.meshFromShape(Shape=item.Tip.Shape,LinearDeflection=.025,AngularDeflection=.15,Relative=False)
    check(mesh.isSolid(),item.Label,'mesh')
    mesh.write(str(root/'print'/(item.Label+'.stl')))
Part.export([base,lid],str(root/'models'/'装配.step'))
(root/'reports'/'geometry.json').write_text(json.dumps(report,indent=2))
view = Gui.activeDocument().activeView()
Gui.Selection.clearSelection()
def shot(name,direction):
    loop = QtCore.QEventLoop()
    rotation = App.Rotation(V(1,0,0),180 if direction[2]<0 else 0) if direction[:2]==(0,0) else App.Rotation(
        V(1,-.28,0),V(0,0,1 if direction[2]>0 else -1),V(*direction),'ZXY')
    view.setCameraOrientation(rotation.Q)
    Gui.updateGui()
    QtCore.QTimer.singleShot(1500,loop.quit)
    loop.exec_()
    view.fitAll()
    QtCore.QTimer.singleShot(400,loop.quit)
    loop.exec_()
    view.zoomIn()
    Gui.updateGui()
    view.saveImage(str(root/'previews'/(name+'.png')),1400,900,'White')

lid.Visibility = False
shot('下盒俯视',(0,0,1))
shot('下盒',(-.28,-1,1.8))
for item in refs:
    item.Visibility = True
shot('板位',(-.28,-1,2.7))
for item in refs:
    item.Visibility = False
base.Visibility = False
lid.Visibility = True
shot('上盖俯视',(0,0,-1))
shot('上盖内侧',(.28,1,-1.8))
base.Visibility = True
shot('装配',(-.28,-1,1.15))
doc.recompute()
doc.saveAs(str(root/'models'/'KU3P收纳盒.FCStd'))
