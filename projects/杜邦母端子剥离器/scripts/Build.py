"""Generate an editable single-piece stripper in FreeCAD. Z is pull and print direction."""
import json
import math
import re
from pathlib import Path
import FreeCAD as App
import FreeCADGui as Gui
import Part, Sketcher, MeshPart, Mesh
from PySide import QtCore

root = Path(__file__).resolve().parents[1]
for directory in ('models', 'previews', 'print', 'reports'):
    (root / directory).mkdir(exist_ok=True)
doc = App.newDocument('Stripper')
doc.Label = '杜邦端子剥离器'
V = App.Vector
sheet = doc.addObject('Spreadsheet::Sheet', 'Dimensions')
sheet.Label = '驱动参数'
rows = [
    ('Band','料带宽',2.4,'mm','照片估算，外边至折轴'),
    ('Gauge','料厚',0.2,'mm','假设，实测后修改'),
    ('Pitch','端子节距',6.2,'mm','照片估算，沿送料方向'),
    ('Reach','端子伸出',12,'mm','照片估算，折轴至端头'),
    ('Opening','对插端槽宽',5.6,'mm','试制值，沿截面切向量取'),
    ('Nozzle','喷嘴直径',0.4,'mm','打印校核'),
    ('Play','导槽单面间隙',0.16,'mm','试制值，垂直端子平背'),
    ('Span','端子最大宽',2.8,'mm','假设，沿送料方向'),
    ('WingEnd','压线翼终点',3.0,'mm','假设，自折轴量取'),
    ('Wing','压线翼高度',2.6,'mm','假设，自带中面向下'),
    ('Start','接触起点',4.6,'mm','假设，沿端子自折轴量起'),
    ('Land','接触宽度',1.8,'mm','假设，所选受力段长度'),
    ('Depth','受力段下缘深度',1.7,'mm','假设，带中面向开口侧量'),
    ('Back','受力段背高',0.10,'mm','假设，带中面向平背面量'),
    ('Peak','最大折角',160,'°','试制值，朝平背面'),
    ('End','回掰终角',0,'°','原始伸直为零'),
    ('Rise','翻折节距数',9,'1','决定翻折长度'),
    ('Fall','回掰节距数',9,'1','决定回掰长度'),
    ('Gap','料带单面间隙',0.18,'mm','假设，厚度方向'),
    ('Side','侧向间隙',0.18,'mm','外边贴靠方向'),
    ('Clear','旋转净空',2.0,'mm','端头外侧余量'),
    ('Wall','壳壁厚',3.2,'mm','手持外框'),
    ('Corner','底角半径',2,'mm','握持架'),
    ('Relief','对插端退让','=(P_Opening-P_Depth-P_Back)/2+0.4','mm','工作面至根部'),
    ('Root','内壁根厚',2.4,'mm','轨面退让后至背面'),
    ('Layer','层高',0.2,'mm','含首层，固定'),
    ('Up','翻折行程','=ceil(P_Pitch * P_Rise / (2 * P_Layer)) * (2 * P_Layer)','mm','中点也落整层'),
    ('Down','回掰行程','=ceil(P_Pitch * P_Fall / (2 * P_Layer)) * (2 * P_Layer)','mm','中点也落整层'),
    ('Dwell','换向行程','=ceil((P_Span + 0.6) / P_Layer) * P_Layer','mm','保持峰值角，双侧连续'),
    ('Lead','入口导向长','=ceil(P_Pitch / P_Layer) * P_Layer','mm','入口直段'),
    ('Length','总长','=P_Lead + P_Up + P_Down + P_Dwell','mm','直穿长度'),
    ('Grip','预留捏持长',12,'mm','起拉估算，可按手感修改'),
    ('Tail','建议引带长','=P_Length + P_Grip','mm','保守按贯穿全长计'),
    ('Count','手剥颗数估计','=ceil(P_Tail / P_Pitch)','1','忽略原有空带'),
    ('Half','槽半高','=P_Gauge / 2 + P_Gap','mm','以带中面为零'),
    ('Edge','远边定位','=P_Band + P_Side','mm','距折轴'),
    ('Room','回转空间','=P_Reach + P_Clear','mm','上方及背侧'),
    ('Floor','底座深度','=P_Wing + P_Wall + P_Clear','mm','避让压线翼'),
    ('Throat','回程起点','=P_Lead + P_Up + P_Dwell','mm','沿送料方向量取'),
    ('LipEdge','压边内缘','=P_Side+0.35','mm','避让折轴'),
    ('Ramp','出口压边过渡','=ceil((P_Edge-P_LipEdge+P_Nozzle) / P_Layer) * P_Layer','mm','逐层伸出压边'),
    ('Join','内壁搭接半径','=P_Room + P_Wall / 5','mm','伸入回转腔壁'),
    ('Outer','拱顶外半径','=P_Room + P_Wall','mm','两侧对称'),
]
cells = {}
for col, label, width in zip('ABCD', ('参数','数值','单位','说明'), (174,104,68,295)):
    sheet.set(col+'1',label)
    sheet.setColumnWidth(col,width)
for i,(key,label,val,unit,note) in enumerate(rows,2):
    cells[key] = 'B'+str(i)
    for col,value in zip('ABCD',(label,val,unit,note)):
        sheet.set(col+str(i),str(value))
    sheet.setAlias(cells[key],'P_'+key)
    sheet.setBackground('B%d:B%d'%(i,i), (0.87,0.93,0.96) if str(val).startswith('=') else (1.,0.94,0.76))
sheet.setBackground('A1:D1',(0.56,0.81,0.79))
doc.recompute()

def expression(value):
    return re.sub(r'[A-Z][A-Za-z]*',lambda m:'Dimensions.P_'+m[0],str(value))

def n(value):
    return float(sheet.evalExpression(expression(value)))

def bind(obj,prop,value,unit='mm'):
    if isinstance(value,str):
        obj.setExpression(prop,'('+expression(value)+') * 1 '+unit)

def require(condition,*args):
    if not condition:
        raise ValueError(args)

def parameters():
    for key in cells:
        if key!='End':
            require(n(key)>0,key)
    require(n('Layer')==0.2,'层高')
    require(n('WingEnd')<n('Start'),'翼部进入受力段')
    require(n('Span')<n('Pitch'),'相邻端子重叠')
    require(n('Start')>n('Edge') and n('Start+Land')<n('Reach'),'接触区越界')
    require(n('Peak')<180 and n('Peak')>n('End')>=0,'角度')
    require(n('Room')>math.hypot(n('Reach'),n('Wing')),'端头空间')
    require(n('Depth+Play+Relief+Root')<n('Floor'),'轨背超出底壁')
    require(math.hypot(n('Join'),n('Depth+Play+Relief+Root'))<n('Outer'),'内壁超出外形')
    require(n('Nozzle')==0.4 and min(n(k) for k in ('Wall','Root','Land','Wall/2'))>=3*n('Nozzle'),'喷嘴与壁厚')
    require(n('Opening')>n('Depth+Back+2*Play'),'对插端开口不足')
    require(n('(Opening+Depth-Back)/2')<n('Floor-Corner'),'槽边超出底角')
    require(n('Span')<min(n('Lead'),n('Down'),n('Up')),'端子宽度与行程')
    require(n('Edge')>n('LipEdge') and n('Ramp')<n('Down/2'),'压边过渡')
    require(n('Corner')<n('Wall'),'圆角超过壁厚')

parameters()
def profile(label,z,points,angle=0):
    sk = doc.addObject('Sketcher::SketchObject','Sketch')
    sk.Label = label
    sk.Placement = App.Placement(V(0,0,n(z)),App.Rotation(V(0,0,1),n(angle)))
    bind(sk,'Placement.Base.z',z)
    if angle and angle!='0':
        bind(sk,'Placement.Rotation.Angle',angle,'deg')
    verts = [V(n(x),n(y),0) for x,y,*_ in points]
    for point,a,b in zip(points,verts,verts[1:]+verts[:1]):
        if len(point)==2:
            sk.addGeometry(Part.LineSegment(a,b),False)
        else:
            center = V(n(point[2]),n(point[3]),0)
            mid = V(0,n(point[0]),0) if len(point)==5 else center + (a+b-2*center).normalize()*n('Corner')
            sk.addGeometry(Part.Arc(a,mid,b),False)
    for i,point in enumerate(points):
        sk.addConstraint(Sketcher.Constraint('Coincident',i,2,(i+1)%len(points),1))
        if len(point)==5:
            sk.addConstraint(Sketcher.Constraint('DistanceY',i,3,0.0))
        elif len(point)==4:
            index = sk.addConstraint(Sketcher.Constraint('Radius',i,n('Corner')))
            bind(sk,'Constraints[%d]'%index,'Corner')
        for axis,value in zip(('DistanceX','DistanceY'),point):
            index = sk.addConstraint(Sketcher.Constraint(axis,i,1,n(value)))
            bind(sk,'Constraints[%d]'%index,value)
    sk.Visibility = False
    return sk

def prism(label,z,length,points,angle=0):
    sk = profile(label+'轮廓',z,points,angle)
    obj = doc.addObject('Part::Extrusion','Extrude')
    obj.Label = label
    obj.Base = sk
    obj.DirMode = 'Normal'
    obj.LengthFwd = n(length)
    bind(obj,'LengthFwd',length)
    obj.Solid = True
    obj.Visibility = False
    return obj

def rectangle(x,y,u,v):
    return [(x,y),(u,y),(u,v),(x,v)]

# The concentric half-round vault gives each bearing face the same
# radial distance to the wall, including the sweep across the top.
outer = prism('拱形壳坯',0,'Length',[
    ('-Outer+Corner','-Floor'),('Outer-Corner','-Floor','Outer-Corner','-Floor+Corner'),
    ('Outer','-Floor+Corner'),('Outer',0,0,0,'vault'),('-Outer',0),
    ('-Outer','-Floor+Corner','-Outer+Corner','-Floor+Corner')])
cavity = prism('端子回转腔',-1,'Length+2',[
    ('-Side','Wall-Floor'),('Room','Wall-Floor'),('Room',0,0,0,'vault'),('-Room',0),
    ('-Room','-Half'),('-Side','-Half')])

def cut(label,base,cutter):
    obj = doc.addObject('Part::Cut','Cut')
    obj.Label = label
    obj.Base = base
    obj.Tool = cutter
    obj.Refine = True
    obj.Visibility = False
    doc.recompute()
    require(obj.isValid() and not obj.Shape.isNull() and obj.Shape.isValid(),label,obj.State)
    return obj

shell = cut('回转内腔',outer,cavity)
shelf = prism('料带定位边',0,'Length',rectangle('-Room-Wall/2','-Wall','-Edge','Half'))
frame = doc.addObject('Part::Fuse','Frame')
frame.Label = '带槽壳体'
frame.Base = shell
frame.Tool = shelf
frame.Refine = True
frame.Visibility = False
doc.recompute()

# A rigid terminal spans [z,z+Span] in leading-edge coordinates. The two
# guide walls follow the minimum and maximum of that interval's angles.
# The opening tracks its midpoint. Cubic easing makes both ends tangent.
def stations(offset):
    lead = 'Lead-('+offset+')'
    throat = 'Throat-(Span-('+offset+'))'
    yield '0','0'
    for i in range(17):
        t = i/16
        f = t*t*(3-2*t)
        yield f'({lead})+Up*{t}', f'Peak*{f}'
    for i in range(17):
        t = i/16
        f = t*t*(3-2*t)
        yield f'({throat})+Down*{t}', f'Peak-(Peak-End)*{f}'
    if offset!='Span':
        yield 'Length','End'

def sweep(label,points,offset):
    sections = [profile(label+'截面%02d'%i,z,points,angle)
                for i,(z,angle) in enumerate(stations(offset))]
    # Shared end sketches keep straight runs straight and the walls unbroken.
    spans = [('导入',0,1),('翻折',1,17),('换向',17,18),('回掰',18,34)]
    if offset!='Span':
        spans.append(('出带',34,35))
    pieces = []
    for name,i,j in spans:
        part = doc.addObject('Part::Loft','Loft')
        part.Label = label+name
        part.Sections = sections[i:j+1]
        part.Solid = True
        part.Ruled = j==i+1
        part.MaxDegree = 3
        part.Visibility = False
        pieces.append(part)
    obj = doc.addObject('Part::MultiFuse','Guide')
    obj.Label = label
    obj.Shapes = pieces
    obj.Refine = True
    obj.Visibility = False
    doc.recompute()
    require(obj.isValid() and obj.Shape.isValid(),label,obj.State)
    return obj

def wall_section(upper):
    face = 'Back+Play' if upper else '-Depth-Play'
    recess = face + ('+Relief' if upper else '-Relief')
    rear = recess + ('+Root' if upper else '-Root')
    points = [('Start',face),('Start+Land',face),('Start+Land',recess),
              ('Join',recess),('Join',rear),('Start',rear)]
    return points if upper else points[::-1]

lower = sweep('翼侧导壁',wall_section(False),'0')
upper = sweep('背侧导壁',wall_section(True),'Span')
lip = rectangle('-Edge-Wall','Half','-LipEdge','Half+Wall/2')
inlet = prism('入口压边',0,'Lead+Up/2',lip)
# Grow the exit lip from the shelf instead of printing a cantilever into the band slot.
lip_start = 'Throat+Down/2'
lip_end = lip_start+'+Ramp'
outlet = doc.addObject('Part::Loft','Outlet')
outlet.Label = '出口压边'
outlet.Sections = [
    profile('压边起点',lip_start,rectangle('-Edge-Wall','Half','-Edge','Half+Wall/2')),
    profile('压边过渡',lip_end,lip),
    profile('压边端面','Length',lip)]
outlet.Ruled = True
outlet.Solid = True
outlet.Visibility = False
opening = sweep('对插端槽',rectangle('Reach','(Back-Depth-Opening)/2',
                                  'Outer+1','(Back-Depth+Opening)/2'),'Span/2')
slotted = cut('对插端开槽',frame,opening)
tool = doc.addObject('Part::MultiFuse','Stripper')
tool.Label = '剥离器'
tool.Shapes = [slotted,inlet,outlet,lower,upper]
tool.Refine = True
doc.recompute()

def check_rails():
    for obj,offset in [(lower,'0'),(upper,'Span'),(opening,'Span/2')]:
        sections = [obj.Shapes[0].Sections[0]] + [sk for piece in obj.Shapes for sk in piece.Sections[1:]]
        for sk,(z,angle) in zip(sections,stations(offset)):
            axis = sk.Placement.Rotation.multVec(V(1,0,0))
            actual = math.degrees(math.atan2(axis.y,axis.x))
            require(abs(actual-n(angle))<1e-5 and abs(sk.Placement.Base.z-n(z))<1e-5,sk.Label,actual,angle)
    for wall in (lower,upper):
        require(wall.Shape.common(slotted.Shape).Volume>1,wall.Label,'与壳体无搭接')

def solid(s):
    require(not s.isNull() and s.isValid() and len(s.Solids)==1,'实体',len(s.Solids),s.isValid())


def inspect():
    parameters()
    doc.recompute()
    for obj in doc.Objects:
        require(obj.isValid(),obj.Label,obj.State)
        if obj.TypeId=='Sketcher::SketchObject':
            require(obj.FullyConstrained,obj.Label)
    s = tool.Shape
    solid(s)
    check_rails()
    # Verify a continuous floor inside both rounded edges.
    floor = Part.makeBox(n('2*(Outer-Corner)'),n('Wall/2'),n('Length'),
                         V(-n('Outer-Corner'),-n('Floor'),0))
    missing = floor.cut(s).Volume
    require(abs(missing)<1e-5,'底壁被切穿',missing)
    levels = sorted({round(face.BoundBox.ZMin,5) for face in s.Faces if face.BoundBox.ZLength<1e-6})
    for z in levels:
        require(abs(z/0.2-round(z/0.2))<1e-4,'整层',z,levels)
    require(abs(s.BoundBox.ZLength-n('Length'))<0.001,'总长')
    band = Part.makeBox(n('Band'),n('Gauge'),n('Length+2'),V(-n('Band'),-n('Gauge/2'),-1))
    require(band.common(s).Volume<1e-6,'带槽')
    # At the exit the terminal translates along +Z and its rear edge clears the sleeve.
    for start,stop,depth in [(0,n('WingEnd'),n('Wing')),(n('WingEnd'),n('Reach'),n('Depth'))]:
        discharge = Part.makeBox(stop-start,depth+n('Back'),n('Span*2'),
                                 V(start,-depth,n('Length-Span')))
        discharge.rotate(V(),V(0,0,1),n('End'))
        require(discharge.common(s).Volume<1e-6,'端面出料',start,stop)
    return dict(levels=levels,missing_floor=missing,volume=s.Volume,band_clearance=band.distToShape(s)[0],
                dimensions={key:n(key) for key in cells})

report = {'default':inspect()}
before = tool.Shape.copy()
trial = dict(Band=2.7,Gauge=0.25,Pitch=5.8,Reach=13,Span=3.0,Wing=2.8,
             Start=4.8,Land=2.0,Depth=1.8,Back=0.125,Peak=155,End=1,Opening=5.8)
original = {key:n(key) for key in trial}
for group,values in [('trial',trial),('restore',original)]:
    for key,v in values.items():
        sheet.set(cells[key],str(v))
    doc.recompute()
    report[group] = inspect()
require(abs(report['default']['volume']-report['trial']['volume'])>1,'换型')
# Trimmed BSpline volume integration can vary with the intersection p-curves.
# Compare the actual surfaces bidirectionally as well as the volume.
after = tool.Shape
def surface_delta(a,b):
    require(len(a.Faces)==len(b.Faces) and len(a.Vertexes)==len(b.Vertexes),'拓扑变化')
    worst = 0
    count = 0
    for face,ref in zip(a.Faces,b.Faces):
        u,v,w,x = face.ParameterRange
        points = [p.Point for p in face.Vertexes]
        for j in (0.25,0.5,0.75):
            for k in (0.25,0.5,0.75):
                point = face.valueAt(u+(v-u)*j,w+(x-w)*k)
                if face.isInside(point,1e-6,True):
                    points.append(point)
        for point in points:
            dist = Part.Vertex(point).distToShape(ref)[0]
            if dist>1e-5:
                dist = Part.Vertex(point).distToShape(b.Solids[0].OuterShell)[0]
            worst = max(worst,dist)
            count += 1
    return count,worst
report['surface_check'] = [surface_delta(a,b) for a,b in [(before,after),(after,before)]]
report['volume_delta'] = abs(before.Volume-after.Volume)
def triangulate(s):
    m = MeshPart.meshFromShape(Shape=s.cleaned(),LinearDeflection=.001,AngularDeflection=.025,Relative=False)
    require(m.isSolid() and m.countComponents()==1,'三角化',m.isSolid(),m.countComponents())
    return m

baseline,mesh = triangulate(before),triangulate(after)
def signed_volume(m):
    vertices, triangles = m.Topology
    return math.fsum(vertices[i].dot(vertices[j].cross(vertices[k])) for i,j,k in triangles)/6

report['mesh_volumes'] = [signed_volume(m) for m in (baseline,mesh)]
report['mesh_delta'] = abs(report['mesh_volumes'][0]-report['mesh_volumes'][1])
report['sketch_count'] = sum(obj.TypeId=='Sketcher::SketchObject' for obj in doc.Objects)
(root/'reports'/'delta.json').write_text(json.dumps(report,indent=2))
require(max(v for _,v in report['surface_check'])<1e-5 and report['mesh_delta'] < report['mesh_volumes'][0]*1e-6,'恢复',report['surface_check'],report['mesh_delta'])
for obj in doc.Objects:
    obj.Visibility = obj==tool
tool.ViewObject.ShapeColor = (0.32,0.65,0.72)
tool.ViewObject.LineWidth = 1.0
tool.ViewObject.LineColor = (0.11,0.21,0.26)
tool.ViewObject.Deviation = 0.12
doc.recompute()
path = root/'models'/'剥离器.step'
Part.export([tool],str(path))
solid(Part.read(str(path)))

stl = root/'print'/'剥离器.stl'
mesh.write(str(stl))
m = Mesh.Mesh(str(stl))
require(m.isSolid() and m.countComponents()==1,'网格',m.isSolid(),m.countComponents())
report['facets'] = m.CountFacets
(root/'reports'/'geometry.json').write_text(json.dumps(report,indent=2))
view = Gui.activeDocument().activeView()
Gui.Selection.clearSelection()
def shot(name,direction):
    loop = QtCore.QEventLoop()
    view.setCameraOrientation((App.Rotation(V(1,0,0),V(0,1,0),V(*direction),'ZYX') if name=='导轨' else App.Rotation(V(0,0,-1),V(0,1,0),V(*direction),'ZXY')).Q)
    Gui.updateGui()
    for delay in (1500,400):
        QtCore.QTimer.singleShot(delay,loop.quit)
        loop.exec_()
        view.fitAll()
    for _ in range(4 if name=='导轨' else 1):
        view.zoomIn()
    Gui.updateGui()
    view.saveImage(str(root/'previews'/(name+'.png')),1440,920,'White')

shot('导轨',(0.08,0.14,1.8))
# Temporary longitudinal section for inspecting the integral walls. Never saved in the model.
preview = doc.addObject('Part::Feature','SectionView')
preview.Shape = tool.Shape.common(Part.makeBox(n('Outer*2'),n('Outer+Floor+2'),n('Length+2'),
                                               V(-n('Outer*2'),-n('Floor+1'),-1)))
preview.ViewObject.ShapeColor = tool.ViewObject.ShapeColor
preview.ViewObject.LineWidth = 1.0
tool.Visibility = False
doc.recompute()
shot('内壁剖视',(1,0.18,0.36))
doc.removeObject(preview.Name)
tool.Visibility = True
doc.recompute()
shot('底部',(0,-1,-0.25))
shot('剥离器',(1,0.85,0.85))
doc.recompute()
model = str(root/'models'/'剥离器.FCStd')
doc.saveAs(model)
App.closeDocument(doc.Name)
doc = App.openDocument(model)
doc.recompute()
require([o.Label for o in doc.Objects if o.Visibility]==['剥离器'],'重开可见性')
solid(doc.getObjectsByLabel('剥离器')[0].Shape)
require(all(o.isValid() for o in doc.Objects),'重开依赖')
