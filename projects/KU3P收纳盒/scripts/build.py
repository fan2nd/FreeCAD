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
    ('Length','外长',180,'确认'), ('Width','外宽',88,'确认'),
    ('Height','总高',35,'确认'), ('CenterX','外壳长向中心偏移',-1,'右侧 PCB 端 x=89，左挂耳端 x=-91'),
    ('Cap','上盖高度',7,'保留原上盖'),
    ('BaseH','下盒高度','=K_Height-K_Cap','分合面'),
    ('Wall','外壁和面板厚',1.2,'设计'), ('Rib','筋及围壁厚',0.8,'设计'),
    ('Corner','外角半径',2,'原外形'),
    ('Inside','内腔半径','=K_Corner-K_Wall','与外角同心'),
    ('Turn','围壁小圆角',0.8,'大圆角加围壁厚度'),
    ('BoardZ','板底标高','=K_BaseH-20','板底低于盒口 20，保留上盖净空'), ('BoardT','G PCB 厚',1.6,'实测值，误差 ±0.5'),
    ('BoardL','PCB 长',166,'实测记录'), ('BoardW','F PCB 最大宽',68.5,'实测值，误差 ±0.5'),
    ('BoardShift','板位上移',2.9,'相对原板位，联动托柱、围壁及开口'),
    ('BoardTop','PCB 上边坐标','=33.45+K_BoardShift','原上边坐标取自照片'),
    ('BoardBottom','PCB 下边坐标','=K_BoardTop-K_BoardW','由最大宽度推导'),
    ('BoardRight','PCB 右端坐标','=K_Length/2+K_CenterX','与右侧外壳齐平'),
    ('BoardLeft','PCB 左端坐标','=K_BoardRight-K_BoardL','PCB 右端减实测板长'),
    ('A','A 长金手指右端距 PCB 右边',71,'实测值，误差 ±0.5'),
    ('B','B 长金手指左端距 PCB 右边',109,'实测值，误差 ±0.5'),
    ('C','C 短金手指右端距 PCB 右边',111,'实测值，误差 ±0.5'),
    ('ShortEnd','短金手指左端距 PCB 右边',122.5,'实测值，误差 ±0.5'),
    ('D','D 小舌片左端距 PCB 右边',134.5,'实测值，误差 ±0.5'),
    ('FingerARight','长金手指右端坐标','=K_BoardRight-K_A','以 PCB 右端为基准'),
    ('FingerALeft','长金手指左端坐标','=K_BoardRight-K_B','以 PCB 右端为基准'),
    ('FingerBRight','短金手指右端坐标','=K_BoardRight-K_C','以 PCB 右端为基准'),
    ('FingerBLeft','短金手指左端坐标','=K_BoardRight-K_ShortEnd','以 PCB 右端为基准'),
    ('NotchDepth','E PCIe 缺口深度',8,'实测值，误差 ±0.5'),
    ('NotchBottom','PCIe 缺口底坐标','=K_BoardBottom+K_NotchDepth','由板边和缺口深度推导'),
    ('EdgeY','常规下边坐标','=K_BoardTop-55.45','沿用历史估值'),
    ('TongueLength','小舌片长向长度',8,'照片估算'),
    ('TongueReach','小舌片向下伸出量',8,'照片估算'),
    ('TongueLeft','小舌片左端坐标','=K_BoardRight-K_D','右侧基准'),
    ('TongueRight','小舌片右端坐标','=K_TongueLeft+K_TongueLength','由估算长度推导'),
    ('TongueTip','小舌片末端坐标','=K_EdgeY-K_TongueReach','由估算伸出量推导'),
    ('Hood','罩高',14,'实测'), ('Head','普通螺头突出',1,'实测'),
    ('Mount','挡板螺头突出',2,'实测'), ('HeadD','螺头直径',5.6,'照片估值'),
    ('Post','托柱直径',5,'设计'), ('Mag','磁铁直径',4,'指定'),
    ('Thick','磁铁厚',3,'指定 D4×3'), ('Bore','梅花孔接触直径','=K_Mag','六处与磁铁等径'),
    ('Relief','瓣间径向让位',0.1,'接触圆至最大圆的单侧距离'),
    ('Petal','梅花孔最大直径','=K_Bore+2*K_Relief','瓣间让位'),
    ('LugR','接触圆角',0.45,'内凸弧半径，设计值'),
    ('LugOffset','接触弧心距','=K_Bore/2+K_LugR','相对孔心'),
    ('PetalOffset','瓣弧心距','=((K_Petal/2+K_LugR)^2-K_LugOffset^2)/(2*(K_Petal/2+K_LugR-K_LugOffset*0.8660254037844386))','相邻弧相切，夹角 30°'),
    ('PetalR','瓣弧半径','=K_Petal/2-K_PetalOffset','外凸弧'),
    ('Depth','磁铁孔深',3.2,'指定，0.2 mm 整层；每侧面间隙 0.2 mm'),
    ('EdgeGap','板边间隙',1.05,'设计'),
    ('FreeGap','金手指避让量',1.5,'设计'),
    ('FreeLeft','避让左界','=K_TongueLeft-K_FreeGap','舌片外侧'),
    ('FreeRight','避让右界','=K_FingerARight+K_FreeGap','长指外侧'),
    ('FreeY','避让下界','=K_BoardBottom-K_FreeGap','指尖外侧'),
    ('RailY','线仓内壁坐标','=K_EdgeY-K_EdgeGap','靠板一面'),
    ('EarRun','挂耳端至挡板外面',11.5,'实测，挂耳最左端到挡板外表面'),
    ('BracketX','挡板外表面','=K_CenterX-K_Length/2+K_EarRun','挂耳端与左端齐平'),
    ('BracketT','挡板厚度',1,'沿用包络估值'),
    ('PortOut','SFP 外伸',2.5,'实测，从挡板外表面量起'),
    ('PortGap','SFP 净距',1,'设计，接口不承重'),
    ('PortFace','SFP 外端坐标','=K_BracketX-K_PortOut','接口包络'),
    ('PortWall','SFP 围壁坐标','=K_PortFace-K_PortGap','面向接口'),
    ('EndGap','挡板与挂耳侧隙',0.8,'单项测量误差 0.5，另留 0.3'),
    ('EndWall','挡板上段围壁坐标','=K_BracketX-K_EndGap','面向挡板'),
    ('EarEdge','挂耳开口下沿','=K_BoardTop-K_BracketT-K_EndGap','围壁折回边界'),
    ('PortLow','接口围壁下沿','=K_BoardTop-57.45','原接口避让范围'),
    ('PortHigh','接口围壁上沿','=K_BoardTop-20.45','原接口避让范围'),
    ('PortTie','接口横筋中心','=(K_PortLow+K_PortHigh)/2','两道横壁间居中'),
    ('SlotTie','槽侧横筋中心','=(K_PortLow-K_Width/2+K_Wall)/2','下横壁与外壁间居中'),
    ('TabSpan','PCB 上边至挡板下端',79.5,'用户实测，误差 ±0.5'),
    ('TabRoot','折弯避让起点','=K_BoardTop-63.45','挡板侧台阶下边，照片估值'),
    ('StepEdge','板卡台阶 X',-65,'沿用板卡轮廓估值'),
    ('StepShift','台阶竖壁右移',2,'相对原围壁，挡板槽不动'),
    ('StepX','台阶围壁 X','=K_StepEdge+1+K_StepShift','靠板面，原侧隙 1'),
    ('StepY','台阶围壁 Y','=K_TabRoot-1','板边让位'),
    ('TabTip','挡板下端坐标','=K_BoardTop-K_TabSpan','下端不得越过壳边'),
    ('TipSpan','末端 H + T',2,'用户提供近似值，从挡板外平面向板内量'),
    ('TipRun','末端直段长度',5,'尺照估算，按直段较短侧保守取值'),
    ('TipJoin','直段与折弯分界','=K_TabTip+K_TipRun','折弯终点，斜段按片厚估算'),
    ('SlotLeft','外壁槽左界','=K_BracketX-K_EndGap','与挂耳共用侧隙'),
    ('SlotRight','外壁槽右界','=K_BracketX+K_TipSpan+K_EndGap','末端包络右侧留隙'),
    ('TabFloor','下端槽底标高','=K_BoardZ-K_Mount-2','低于挡板参考底面 2'),
    ('Ear','折耳高出挡板',3.58,'标准参考'),
    ('EarW','折耳宽',18.59,'标准参考'), ('Rise','挡板高出罩面',1,'实测'),
    ('SeatY','磁铁横向偏距',40.7,'相对盒中心'),
    ('SeatFront','磁铁座前端距孔心',3.3,'按最大孔径留 1.2'),
    ('SeatSpan','磁铁座根宽',10,'含两侧过渡，保留线槽'),
    ('RootR','磁铁座根圆角',1.2,'接外壁'),
    ('SeatW','磁铁座身宽','=K_SeatSpan-2*K_RootR','不含根部过渡'),
    ('NoseR','磁铁座前圆角',3,'朝内腔'),
    ('StackMax','普通螺头至罩顶上限',17,'用户实测上限，六颗普通螺头外侧起算'),
    ('HoodGap','罩顶上限净距',0.6,'设计，按普通托面起算'),
    ('Reach','框及网格高度','=K_Height-K_Wall-(K_BoardZ-K_Head+K_StackMax)-K_HoodGap','自盖内面起'),
    ('FitGap','止口单侧间隙',0.2,'两轴各自居中至单侧的平移量'),
    ('FitDepth','止口伸入量',2,'从分合面起算'),
    ('FitLead','止口导入倒角',0.4,'端部 45 度'),
    ('Layer','层高',0.2,'打印校验'),
    ('Bend','散线弯曲半径',6,'假设'),
    ('BundleW','线束包络宽',15.5,'含插壳，估算，仅用于检查'),
    ('BundleH','线束包络高','=4*K_Bend+4.7','含插壳及凸键，估算，仅用于检查'),
    ('WireL','含壳总长',170,'用户指定'),
    ('Run','每段直线长度','=(K_WireL-2*pi*K_Bend)/3','上下三段含壳'),
    ('BayWall','线仓外壁厚',2.4,'右下外壁向内加厚'),
    ('WireX','左回弯中心',26.8,'设计'),
    ('WireY','线仓中心','=(K_RailY-K_Rib-K_Width/2+K_BayWall)/2','两侧净空居中'),
    ('CapTie','框外接筋高度',2.4,'自顶板内面起，避开罩面'),
    ('FrameL','盖框外长',140,'沿盒长居中'),
    ('FrameR','盖框外圆角',6,'内圆角扣除筋厚'),
    ('StopY','盖框中心偏移',-5.1,'打印方向 Y'),
    ('StopPitch','盖框长边中心距',49,'沿用原盖框位置')]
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

def flower(sk,x,y):
    """Six convex relief arcs tangent to six concave contact arcs."""
    def radial(k,r):
        a = k*math.pi/6
        return [f'({r})*({round(t,14)})' for t in (math.cos(a),math.sin(a))]
    def absolute(offset):
        return [f'({c})+({d})' for c,d in zip((x,y),offset)]
    def point(pair):
        return V(number(pair[0]),number(pair[1]),0)
    # Each shared point divides the line between arc centres in the ratio of the radii.
    centres = [radial(k,'PetalOffset' if k%2 else 'LugOffset') for k in range(12)]
    joins = []
    for k in range(12):
        lug,petal = (centres[k],centres[(k+1)%12])
        if k%2:
            lug,petal = petal,lug
        joins.append(absolute([f'(({a})*PetalR+({b})*LugR)/(PetalR+LugR)' for a,b in zip(lug,petal)]))
    ids = []
    for k in range(12):
        a,b = point(joins[k-1]),point(joins[k])
        mid = point(absolute(radial(k,'Petal/2' if k%2 else 'Bore/2')))
        ids.append(sk.addGeometry(Part.Arc(a,mid,b) if k%2 else Part.Arc(b,mid,a),False))
    for k,i in enumerate(ids):
        end = 2 if k%2 else 1
        sk.addConstraint(Sketcher.Constraint('Coincident',i,end,ids[(k+1)%12],end))
        dimension(sk,'DistanceX',(i,end),joins[k][0])
        dimension(sk,'DistanceY',(i,end),joins[k][1])
        dimension(sk,'Radius',(i,),'PetalR' if k%2 else 'LugR')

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
centers = [('-65','SeatY'),('81','SeatY'),
           ('-65','-SeatY'),('81','-SeatY')]
def rounded_profile(sk,points,radii):
    # Dimension arc centres and constrain the two radii to the coordinate axes.
    # This avoids references to generated edge numbers when the slot moves.
    nodes = []
    for i,(x,y) in enumerate(points):
        if not radii[i]:
            nodes.append((x,y))
            continue
        def direction(p,q):
            return tuple(round((number(b)-number(a))/abs(number(b)-number(a))) if number(b)!=number(a)
                         else 0 for a,b in zip(p,q))
        u = direction(points[i-1],points[i])
        v = direction(points[i],points[(i+1)%len(points)])
        ccw = u[0]*v[1]-u[1]*v[0]>0
        radius = radii[i]
        def shift(coord,d):
            return f'({coord})'+('+' if d>0 else '-')+f'({radius})'
        cx,cy = shift(x,v[0]-u[0]),shift(y,v[1]-u[1])
        a,b = (-v[0],-v[1]),u
        if not ccw:
            a,b = b,a
        angle = math.atan2(a[1],a[0])
        arc = Part.Circle(V(number(cx),number(cy),0),V(0,0,1),number(radius))
        idx = sk.addGeometry(Part.ArcOfCircle(arc,angle,angle+math.pi/2),False)
        dimension(sk,'DistanceX',(idx,3),cx)
        dimension(sk,'DistanceY',(idx,3),cy)
        dimension(sk,'Radius',(idx,),radius)
        for end,axis in enumerate((a,b),1):
            sk.addConstraint(Sketcher.Constraint('Horizontal' if axis[0] else 'Vertical',idx,3,idx,end))
        nodes.append((idx,1 if ccw else 2,2 if ccw else 1))
    for j,node in enumerate(nodes):
        nxt = nodes[(j+1)%len(nodes)]
        def point(n,end):
            return sk.getPoint(n[0],n[end]) if len(n)==3 else V(number(n[0]),number(n[1]),0)
        line = sk.addGeometry(Part.LineSegment(point(node,2),point(nxt,1)),False)
        for end,n in [(1,node),(2,nxt)]:
            if len(n)==3:
                sk.addConstraint(Sketcher.Constraint('Coincident',line,end,n[0],n[3-end]))
            else:
                dimension(sk,'DistanceX',(line,end),n[0])
                dimension(sk,'DistanceY',(line,end),n[1])

def tray_seat(sk,x,sign):
    # Overlap the outer wall beyond the tangency points at both roots.
    inside = sign+'(Width/2-Wall)'
    back = sign+'(Width/2-Wall/2)'
    front = sign+'(SeatY-SeatFront)'
    left,right = x+'-SeatW/2',x+'+SeatW/2'
    a,b = x+'-SeatSpan/2-Wall/2',x+'+SeatSpan/2+Wall/2'
    rounded_profile(sk,[(a,back),(a,inside),(left,inside),(left,front),
                        (right,front),(right,inside),(b,inside),(b,back)],
                    [None,None,'RootR','NoseR','NoseR','RootR',None,None])

for item,h in [(base,'BaseH'),(lid,'Cap')]:
    for label,cut,radius in [('外形',False,'Corner'),('内腔',True,'Inside')]:
        sk = profile(item,label,h if cut else 0)
        x,y = 'CenterX-Length/2','-Width/2'
        u,v = 'CenterX+Length/2','Width/2'
        if cut:
            x,y,u,v = x+'+Wall',y+'+Wall',u+'-Wall',v+'-Wall'
        if item==base:
            rounded_profile(sk,[(x,y),(u,y),(u,v),(x,v)],[radius]*4)
        else:
            rect(sk,x,y,u,v)
        finish(item,sk,label,h+'-Wall' if cut else h,cut)
        if item==lid:
            round_vertical(item,'内角' if cut else '外角',[(x,y),(x,v),(u,y),(u,v)],radius)
    sk = profile(item,'磁铁座','Wall')
    nose,roots = [],[]
    for x,y in centers:
        sign = '-' if y.startswith('-') else ''
        if item==base:
            tray_seat(sk,x,sign)
            continue
        sides = (x+'-SeatW/2',x+'+SeatW/2')
        front = sign+'(SeatY-SeatFront)'
        rect(sk,sides[0],front,sides[1],sign+'(Width/2-Wall/2)')
        for side in sides:
            nose.append((side,front))
            roots.append((side,sign+'(Width/2-Wall)'))
    finish(item,sk,'磁铁座',h+'-Wall')
    if item==lid:
        round_vertical(item,'座前圆角',nose,'NoseR')
        round_vertical(item,'座根圆角',roots,'RootR')
    sk = profile(item,'六瓣磁铁孔',h)
    for x,y in centers:
        flower(sk,x,y)
    finish(item,sk,'六瓣磁铁孔','Depth',True)

# The end walls close the two rails. Offset each step toward the outer wall.
top = 'BoardTop+EdgeGap'
left = 'CenterX-Length/2+Wall/2'
right = 'CenterX+Length/2-Wall/2'
sk = profile(base,'板边','Wall')
rect(sk,left,top,right,top+'+Rib')
# Return the stepped rail along the inner bend relief, leaving no crosswall under the tab.
contour = [('SlotRight','-Width/2+Wall/2'),('SlotRight','StepY'),('StepX','StepY'),('StepX','RailY'),
           ('FreeLeft','RailY'),('FreeLeft','FreeY'),('FreeRight','FreeY'),
           ('FreeRight','RailY'),(right,'RailY')]
outer = [('SlotRight+Rib','-Width/2+Wall/2'),('SlotRight+Rib','StepY-Rib'),
         ('StepX+Rib','StepY-Rib'),('StepX+Rib','RailY-Rib'),
         ('FreeLeft-Rib','RailY-Rib'),('FreeLeft-Rib','FreeY-Rib'),
         ('FreeRight+Rib','FreeY-Rib'),('FreeRight+Rib','RailY-Rib'),(right,'RailY-Rib')]
# Leave T junctions square and offset the five rounded bends by the rib thickness.
inner_radii = [None,'Turn+Rib','Turn','Turn+Rib','Turn+Rib',None,None,'Turn+Rib',None]
outer_radii = [None,'Turn','Turn+Rib','Turn','Turn',None,None,'Turn',None]
rounded_profile(sk,contour+outer[::-1],inner_radii+outer_radii[::-1])
finish(base,sk,'板边限位','BaseH-Wall')

sk = profile(base,'线仓加厚','Wall')
rect(sk,'FreeRight','-Width/2+Wall/2','81-SeatW/2+Rib','-Width/2+BayWall')
finish(base,sk,'线仓外壁','BaseH-Wall')

sk = profile(base,'外围直筋','Wall')
seat_edge = 'SeatY-SeatFront'
# The upper rail now meets the magnet seats directly.
for x,start in [('-65','StepY-Rib/2'),('81','RailY-Rib/2')]:
    rect(sk,x+'-Rib/2',start,x+'+Rib/2','-('+seat_edge+'+Rib/2)')
for x,y in [(-24.5,'FreeY'),(10,'FreeY')]:
    rect(sk,f'{x}-Rib/2','-Width/2+Wall/2',f'{x}+Rib/2',f'{y}-Rib/2')
for x in [-50,-24.5,6.5,37.5,63]:
    rect(sk,f'{x}-Rib/2',top+'+Rib/2',f'{x}+Rib/2','Width/2-Wall/2')
finish(base,sk,'外围直筋','BaseH-Wall')

# The two horizontal returns form straight T joints with the SFP wall.
sk = profile(base,'挂耳围壁','Wall')
def ear_return(sk):
    # Constrain the four arcs in the sketch so changing the ear gap never
    # requires finding the new edge numbers after a fusion.
    cx = 'EndWall-Turn-Rib'
    low,high = 'PortHigh+Turn','EarEdge-Turn-Rib'
    def line(a,b):
        pts = [V(number(u),number(v),0) for u,v in (a,b)]
        i = sk.addGeometry(Part.LineSegment(*pts),False)
        for n,(u,v) in enumerate((a,b),1):
            dimension(sk,'DistanceX',(i,n),u)
            dimension(sk,'DistanceY',(i,n),v)
        return i
    ends = []
    for x,y0,y1,radius in [('EndWall','PortHigh-Rib','EarEdge','Turn+Rib'),
                            ('EndWall-Rib','PortHigh','EarEdge-Rib','Turn')]:
        lower = line((left,y0),(cx,y0))
        side = line((x,low),(x,high))
        upper = line((cx,y1),(left,y1))
        ends.append((lower,upper))
        for y,angle,start,end in [(low,-math.pi/2,lower,side),(high,0,side,upper)]:
            circ = Part.Circle(V(number(cx),number(y),0),V(0,0,1),number(radius))
            arc = sk.addGeometry(Part.ArcOfCircle(circ,angle,angle+math.pi/2),False)
            sk.addConstraint(Sketcher.Constraint('Coincident',arc,1,start,2))
            sk.addConstraint(Sketcher.Constraint('Coincident',arc,2,end,1))
            dimension(sk,'Radius',(arc,),radius)
    for n,(i,j) in enumerate(zip(*ends),1):
        idx = sk.addGeometry(Part.LineSegment(sk.getPoint(i,n),sk.getPoint(j,n)),False)
        sk.addConstraint(Sketcher.Constraint('Coincident',idx,1,i,n))
        sk.addConstraint(Sketcher.Constraint('Coincident',idx,2,j,n))

ear_return(sk)
finish(base,sk,'挂耳围壁','BaseH-Wall')

# Keep the return to the SFP wall square, in line with the other T junctions.
sk = profile(base,'槽侧围壁','Wall')
polygon(sk,[(left,'PortLow+Rib'),('SlotLeft','PortLow+Rib'),('SlotLeft','-Width/2+Wall/2'),
            ('SlotLeft-Rib','-Width/2+Wall/2'),('SlotLeft-Rib','PortLow'),(left,'PortLow')])
finish(base,sk,'槽侧围壁','BaseH-Wall')
sk = profile(base,'接口围壁','Wall')
rect(sk,'PortWall-Rib','PortLow+Rib/2','PortWall','PortHigh-Rib/2')
finish(base,sk,'接口围壁','BaseH-Wall')

sk = profile(base,'侧壁加强筋','Wall')
for y,face in [('PortTie','PortWall'),('SlotTie','SlotLeft')]:
    rect(sk,left,y+'-Rib/2',face+'-Rib/2',y+'+Rib/2')
# Overlap each straight rail by half its thickness.
for x in ['FreeLeft-Rib','FreeRight']:
    rect(sk,x,'-Width/2+Wall/2',x+'+Rib','FreeY-Rib/2')
finish(base,sk,'侧壁加强筋','BaseH-Wall')

sk = profile(base,'挡板槽','BaseH')
rect(sk,'SlotLeft','-Width/2-1','SlotRight','-Width/2+Wall+1')
finish(base,sk,'挡板槽','BaseH-TabFloor',True)

# Remove the sidewall before adding the two nearby posts, retaining full bearing faces.
sk = profile(base,'卡尾开口','BaseH')
rect(sk,'BoardRight-Wall-0.2','EdgeY-0.8','BoardRight+0.2','BoardTop+0.8')
finish(base,sk,'卡尾开口','BaseH-BoardZ+Head+Layer',True)
for part,z,depth,sign in [(base,'BaseH','BaseH-BoardZ-1',''),(lid,'Cap',0.8,'-')]:
    sk = profile(part,'挂耳开口',z)
    rect(sk,'CenterX-Length/2-0.2',sign+'(EarEdge)',
         'CenterX-Length/2+Wall+0.2',sign+'(BoardTop+EndGap)')
    finish(part,sk,'挂耳开口',depth,True)

# Measured screw offsets from the PCB top, in the same order as the head groups.
posts = [(x,'BoardTop-'+str(offset)) for offset in (5,51) for x in (86,37.5,-24.5)]
posts += [(-71,'BoardTop-5'),(-71,'BoardTop-59.5')]
for group,key,label in [(posts[:6],'Head','普通托柱'),(posts[6:],'Mount','挡板托柱')]:
    sk = profile(base,label,'Wall')
    for x,y in group:
        circle(sk,x,y,'Post')
    finish(base,sk,label,'BoardZ-Wall-'+key)
sk = profile(base,'柱根直筋','Wall')
for x,y in posts:
    if y=='BoardTop-5':
        end = top+'+Rib/2'
    elif x==-71:
        end = 'StepY-Rib/2'
    else:
        end = ('FreeY' if x==-24.5 else 'RailY')+'-Rib/2'
    rect(sk,f'{x}-Rib/2',y,f'{x}+Rib/2',end)
finish(base,sk,'柱根直筋','BoardZ-Mount-Wall-1')

# The whole grid clears the maximum measured stack above the six normal posts.
sk = profile(lid,'盖框','Wall')
frame_corners = []
for inset in ('','-Rib'):
    half_x = '(FrameL/2'+inset+')'
    half_y = '((StopPitch+Rib)/2'+inset+')'
    xs = ('CenterX-'+half_x,'CenterX+'+half_x)
    ys = ('StopY-'+half_y,'StopY+'+half_y)
    rect(sk,xs[0],ys[0],xs[1],ys[1])
    frame_corners.append([(x,y) for x in xs for y in ys])
finish(lid,sk,'盖框','Reach')
round_vertical(lid,'盖框外角',frame_corners[0],'FrameR')
round_vertical(lid,'盖框内角',frame_corners[1],'FrameR-Rib')

grid_x = ('CenterX-FrameL/4','CenterX','CenterX+FrameL/4')
xl,xr = 'CenterX-(FrameL-Rib)/2','CenterX+(FrameL-Rib)/2'
yb,yt = 'StopY-StopPitch/2','StopY+StopPitch/2'
lo,hi = 'StopY-Rib/2','StopY+Rib/2'
sk = profile(lid,'纵筋','Wall')
rect(sk,xl,lo,xr,hi)
finish(lid,sk,'纵筋','Reach')
sk = profile(lid,'横筋','Wall')
for x in grid_x:
    rect(sk,x+'-Rib/2',yb,x+'+Rib/2',yt)
finish(lid,sk,'横筋','Reach')

sk = profile(lid,'外框接筋','Wall')
rect(sk,left,lo,xl,hi)
rect(sk,xr,lo,right,hi)
for x in grid_x:
    rect(sk,x+'-Rib/2','-Width/2+Wall/2',x+'+Rib/2',yb)
    rect(sk,x+'-Rib/2',yt,x+'+Rib/2','Width/2-Wall/2')
finish(lid,sk,'外框接筋','CapTie')

# Locations along each wall in assembly coordinates. Flip Y for lid printing.
locators = [
    ('左',0,-1,[(-31,-25),(19,25)]),
    ('右',0, 1,[(-32,-26),(39,41.5)]),
    ('上',1, 1,[(-83,-75),(66,74)]),
    ('下',1,-1,[(-58,-50),(11,19)])]
for label,axis,sign,spans in locators:
    side = sign if axis==0 else -sign
    origin = 'CenterX' if axis==0 else '0'
    half = 'Length/2' if axis==0 else 'Width/2'
    def radial(inset):
        return origin+('+' if side>0 else '-')+'('+half+'-Wall-('+inset+'))'
    # Each upright section is supported from the lid skin. Only the tip
    # projects through the seam, the bearing face is parallel to the wall.
    root_x = radial('-Wall/2')
    seat = radial('FitGap')
    inner = radial('FitGap+Wall')
    tip = 'Cap+FitDepth'
    for i,(start,end) in enumerate(spans,1):
        name = label+'止口'+str(i)
        sk = profile(lid,name,0)
        if axis==0:
            sk.Placement = App.Placement(V(0,-start,0),App.Rotation(V(1,0,0),90))
        else:
            sk.Placement = App.Placement(V(start,0,0),App.Rotation(V(1,1,1),120))
        polygon(sk,[(root_x,'Wall'),(inner,'Wall'),(inner,tip),
                    (radial('FitGap+FitLead'),tip),(seat,tip+'-FitLead'),
                    (seat,'Cap'),(root_x,'Cap')])
        finish(lid,sk,name,end-start)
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
    [('BoardLeft','BoardTop'),('BoardRight','BoardTop'),
     ('BoardRight','EdgeY'),('FingerARight','EdgeY'),('FingerARight','BoardBottom'),
     ('FingerALeft','BoardBottom'),('FingerALeft','NotchBottom'),
     ('FingerBRight','NotchBottom'),('FingerBRight','BoardBottom'),
     ('FingerBLeft','BoardBottom'),('FingerBLeft','EdgeY'),
     ('TongueRight','EdgeY'),('TongueRight','TongueTip'),('TongueLeft','TongueTip'),
     ('TongueLeft','EdgeY'),('StepEdge','EdgeY'),('StepEdge','TabRoot'),('BoardLeft','TabRoot')],(0.13,0.47,0.36))
hood = reference('Hood','金属罩包络','BoardZ+BoardT','Hood',('BoardLeft','EdgeY+0.2','BoardRight','BoardTop-0.25'))
# Display a sheet with a schematic offset. Wider clearance volumes exist only in validate().
bracket = reference('Bracket','挡板','BoardZ-Mount','BoardT+Hood+Rise+Mount',
    [('BracketX','BoardTop'),('BracketX','TipJoin+BracketT'),
     ('BracketX+TipSpan-BracketT','TipJoin'),('BracketX+TipSpan-BracketT','TabTip'),
     ('BracketX+TipSpan','TabTip'),('BracketX+TipSpan','TipJoin'),
     ('BracketX+BracketT','TipJoin+BracketT'),('BracketX+BracketT','BoardTop')])
sk = profile(bracket,'折耳','BoardZ+BoardT+Hood+Rise+Ear-EarW')
rect(sk,'CenterX-Length/2','BoardTop-BracketT','BracketX+BracketT','BoardTop')
finish(bracket,sk,'折耳','EarW')
ports = []
for i,y in enumerate(['EdgeY+2','EdgeY+17'],1):
    ports.append(reference('Port','接口包络'+str(i),'BoardZ+BoardT',11.5,
                           ('PortFace',y,'BracketX',y+'+14')))
for i,(x,y) in enumerate(posts):
    screw = body('Head','螺头'+str(i+1),(0.37,0.4,0.42))
    key = 'Head' if i<6 else 'Mount'
    sk = profile(screw,'螺头','BoardZ-'+key)
    circle(sk,x,y,'HeadD')
    finish(screw,sk,'螺头',key)
    refs.append(screw)
doc.recompute()


report = {}
def check(condition,*details):
    if not condition:
        raise ValueError(details)

def clear(a,b,label):
    overlap = a.common(b).Volume
    check(overlap<1e-5,label,overlap)

def check_step(x):
    for pos,y in [(x,-24),(-76.7,-37)]:
        for delta,inside in [(-.05,False),(.05,True),(.75,True),(.85,False)]:
            check(base.Shape.isInside(V(pos+delta,y,15),1e-6,False)==inside,'台阶及槽壁',pos,y,delta)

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
    bb = Part.makeCompound([base.Shape,lid.Shape]).BoundBox
    report['size'] = [bb.XLength,bb.YLength,bb.ZLength]
    check(all(abs(a-b)<1e-6 for a,b in zip(report['size'],[180,88,35])),bb)
    report['bounds_mm'] = [bb.XMin,bb.XMax,bb.YMin,bb.YMax,bb.ZMin,bb.ZMax]
    check(all(abs(a-b)<1e-6 for a,b in zip(report['bounds_mm'],[-91,89,-44,44,0,35])),bb)
    board_box = pcb.Shape.BoundBox
    report['board_mm'] = {'length':board_box.XLength,'width':board_box.YLength,
                          'x': [board_box.XMin,board_box.XMax],
                          'y': [board_box.YMin,board_box.YMax],
                          'thickness':board_box.ZLength}
    check(abs(board_box.XLength-166)<1e-6 and abs(board_box.YLength-68.5)<1e-6,board_box)
    check(abs(board_box.XMax-89)<1e-6 and abs(board_box.XMin+77)<1e-6,board_box)
    measured = {k:number(k) for k in ('A','B','C','ShortEnd','D','NotchDepth')}
    report['distances_from_right_and_depth_mm'] = measured
    check(list(measured.values())==[71,109,111,122.5,134.5,8],measured)
    tips = sorted(round(board_box.XMax-v.X,4) for v in pcb.Shape.Vertexes
                  if abs(v.Y-board_box.YMin)<1e-6 and abs(v.Z-board_box.ZMin)<1e-6)
    check(tips==[71,109,111,122.5],'金手指边界',tips)
    check(abs(board_box.ZLength-1.6)<1e-6 and abs(bracket.Shape.BoundBox.XMin-bb.XMin)<1e-6)
    report['photo_estimated_tongue'] = {'length':number('TongueLength'),
        'reach':number('TongueReach'),'distance_from_right':[number('D-TongueLength'),number('D')]}
    check(any(abs(v.X+45.5)<1e-5 and abs(v.Y-number('TabRoot'))<1e-5 for v in pcb.Shape.Vertexes),'小舌片左端')
    # Enlarge the contact region by the stated measurement uncertainty, including the notch.
    keepout = Part.makeBox(number('D-A+1'),number('EdgeY-BoardBottom+0.5'),number('BaseH'),
                           V(number('TongueLeft-0.5'),number('BoardBottom-0.5'),number('BoardZ')))
    report['contact_region_clearance_mm'] = keepout.distToShape(base.Shape)[0]
    check(report['contact_region_clearance_mm']>0.5,'避让不足')
    for part in (base,lid):
        clear(part.Shape,Part.makeBox(1.5,2,19.6,V(-91,number('BoardTop-BracketT-0.5'),number('BoardZ+1.09'))),'挂耳开口')
    clear(base.Shape,Part.makeBox(1.2,56.45,20,V(87.8,number('EdgeY-0.5'),number('BoardZ'))),'卡尾开口')
    foot = bracket.Shape.BoundBox.YMin
    check(abs(board_box.YMax-foot-79.5)<1e-6,'挡板下端',foot)
    check(abs(number('BracketX')-bb.XMin-11.5)<1e-6,'挂耳外伸')
    check(all(abs(port.Shape.BoundBox.XMin-bb.XMin-9)<1e-6 for port in ports),'SFP 外端')
    # Probe the two faces independently, away from the bracket's bent ends.
    report['end_gaps_mm'] = []
    for label,pos in [('挡板上段',('BracketX',22,15)),('挂耳折回',(-86,'BoardTop-BracketT',15))]:
        probe = Part.Vertex(V(*(number(v) for v in pos)))
        gap = probe.distToShape(base.Shape)[0]
        check(abs(gap-number('EndGap'))<1e-6,label,gap)
        report['end_gaps_mm'].append(gap)
    for x,y,w,h in [('BracketX-0.5','PortHigh','BracketT+1','BoardTop-PortHigh'),
                    ('CenterX-Length/2','BoardTop-BracketT-0.5','EarRun+BracketT','BracketT+1')]:
        start_z = number('BoardZ+1.09' if x.startswith('CenterX') else 'BoardZ-Mount-0.5')
        travel = Part.makeBox(number(w),number(h),number('Height'),V(number(x),number(y),start_z))
        clear(travel,base.Shape,'挡板上段与挂耳扩大装取')
    report['tab_inset_mm'] = foot-bb.YMin
    report['tab_inset_longest_mm'] = foot-.5-bb.YMin
    check(report['tab_inset_longest_mm']>=0 and abs(foot-bb.YMin-.85)<1e-6,'挡板越界',foot)
    report['post_centers_mm'] = [[x,number(y)] for x,y in posts]
    report['bay_width_mm'] = number('RailY-Rib+Width/2-BayWall')
    for x in (-65,81):
        join = Part.makeBox(number('Rib'),number('SeatY-Petal/2-BoardTop-EdgeGap-0.05'),
                            number('BaseH-Wall'),V(x-number('Rib/2'),number('BoardTop+EdgeGap'),number('Wall')))
        check(join.cut(base.Shape).Volume<1e-6,'上围壁与磁铁座',x)
    check_step(-62)
    report['step_wall_x_mm'] = [number('StepX'),number('StepX+Rib')]
    report['tab_slot_mm'] = [number('SlotLeft'),number('SlotRight'),number('TabFloor')]
    report['tab_slot_width_mm'] = number('SlotRight-SlotLeft')
    check(abs(report['tab_slot_width_mm']-3.6)<1e-6,'外壁槽宽')
    report['sfp_gaps_mm'] = [port.Shape.distToShape(base.Shape)[0] for port in ports]
    check(all(abs(gap-1)<1e-6 for gap in report['sfp_gaps_mm']),'SFP',report['sfp_gaps_mm'])
    for port in ports:
        box = port.Shape.BoundBox
        path = Part.makeBox(box.XLength+1,box.YLength+1,number('Height'),
                            V(box.XMin-.5,box.YMin-.5,box.ZMin-.5))
        clear(path,base.Shape,'SFP 扩大装取')
        check(path.distToShape(base.Shape)[0]>.4999,'接口侧壁')
    # H + T bounds the entire jog. Check the full height and both edges,
    # including 0.5 mm uncertainty at each face, independently of the thin display sheet.
    origin = V(number('BracketX-0.5'),foot-.5,number('BoardZ-Mount-0.5'))
    dx,dy = number('TipSpan+1'),number('TabRoot-TabTip+1')
    expanded = Part.makeBox(dx,dy,number('BoardT+Hood+Rise+Mount+1'),origin)
    path = Part.makeBox(dx,dy,number('Height'),origin)
    clear(path,base.Shape,'挡片装取')
    clear(expanded,lid.Shape,'挡片合盖')
    report['tab_sweep_gap_mm'] = path.distToShape(base.Shape)[0]
    report['tab_cap_gap_mm'] = expanded.distToShape(lid.Shape)[0]
    check(report['tab_sweep_gap_mm']>=number('EndGap')-.500001,'挡片槽边')
    report['contact_mm2'] = []
    for x,y in posts:
        z = number('BoardZ-Mount' if x==-71 else 'BoardZ-Head')
        probe = Part.makeCylinder(number('HeadD')/2,.01,V(x,number(y),z-.01))
        area = base.Shape.common(probe).Volume/.01
        check(abs(area-math.pi*number('Post')**2/4)<.001,x,y,area)
        report['contact_mm2'].append(area)
    report['ear_top_clearance'] = number('Height-Wall')-bracket.Shape.BoundBox.ZMax
    report['ear_lip_clearance'] = number('BaseH+0.8')-bracket.Shape.BoundBox.ZMax
    nominal = hood.Shape.BoundBox.ZMax
    limit = number('BoardZ-Head+StackMax')
    check(nominal<=limit+1e-6,'普通螺头至罩顶',nominal)
    report['hood_top_limit_mm'] = limit
    report['hood_nominal_gap_mm'] = lid.Shape.distToShape(hood.Shape)[0]
    report['hood_limit_gap_mm'] = lid.Shape.BoundBox.ZMin-limit
    check(abs(report['hood_limit_gap_mm']-.6)<1e-6 and
          abs(report['hood_nominal_gap_mm']-1)<1e-6,'罩面净空')
    report['magnet_bores_mm'] = []
    for part in [base,lid]:
        local = part.Tip.Shape
        # A full annulus at every bore must remain inside the seat after rounding.
        height = number('BaseH' if part==base else 'Cap')
        radius = number('Petal/2')
        for x,y in centers:
            start = V(number(x),number(y),height-number('Depth'))
            hole_faces = [f for f in local.Faces if isinstance(f.Surface,Part.Cylinder)
                          and math.hypot(f.CenterOfMass.x-start.x,f.CenterOfMass.y-start.y)<radius+.01
                          and abs(f.BoundBox.ZMax-height)<1e-6]
            check(len(hole_faces)==12,part.Label,x,y,'梅花孔弧数',len(hole_faces))
            widths = []
            for f in hole_faces:
                c = f.Surface.Center
                d = math.hypot(c.x-start.x,c.y-start.y)
                widths.append(2*(d+f.Surface.Radius if d<radius else d-f.Surface.Radius))
                check(abs(f.BoundBox.ZLength-3.2)<1e-6,'孔深',x,y)
            check(all(abs(a-b)<1e-5 for a,b in zip(sorted(widths),[4.0]*6+[4.2]*6)),
                  part.Label,x,y,'接触和让位直径',widths)
            report['magnet_bores_mm'].append([part.Name,start.x,start.y,min(widths),max(widths),
                                               hole_faces[0].BoundBox.ZLength])
            rim = Part.makeCylinder(radius+number('Wall'),number('Depth'),start).cut(
                Part.makeCylinder(radius,number('Depth'),start))
            check(rim.cut(local).Volume<1e-5,part.Label,x,y,'孔周余厚')
        levels = sorted({round(face.BoundBox.ZMin,6) for face in local.Faces if face.BoundBox.ZLength<1e-6})
        report[part.Name] = levels
        for z in levels:
            check(abs(z/number('Layer')-round(z/number('Layer')))<1e-5,part.Name,z)

validate()
for key,test,item in [('Height',37,base),('StepShift',1,base),('EndGap',1,base),('PortGap',1.2,base),('TabSpan',80,bracket),
                      ('TipSpan',2.2,base),('TipRun',5.2,bracket),('NoseR',3.1,base),('RootR',1.3,lid),
                      ('FrameR',7,lid),('FrameL',142,lid),('CapTie',2.6,lid),('A',70.8,pcb),('BayWall',2.6,base),
                      ('Corner',2.2,base),('Turn',0.9,base),('Post',4.8,base),
                      ('BoardT',1.8,pcb),('StackMax',17.2,lid),('FitGap',.25,lid),('FitDepth',2.2,lid),('B',108.5,pcb),('C',111.5,pcb),('ShortEnd',123,pcb),('D',135,pcb),('BoardShift',2.8,base),('Relief',.08,base),('Mag',3.98,lid)]:
    old = number(key)
    vol = item.Shape.Volume
    sheet.set(cells[key],str(test))
    doc.recompute()
    invalid = [o.Label for o in doc.Objects if not o.isValid()]
    check(item.Shape.isValid() and not invalid,key,invalid)
    if key=='Height':
        check(abs(base.Shape.BoundBox.ZMax-30)<1e-6 and abs(pcb.Shape.BoundBox.ZMin-10)<1e-6,key)
        check(abs(lid.Shape.BoundBox.ZMax-test)<1e-6 and abs(lid.Tip.Shape.BoundBox.ZLength-10.4)<1e-6,key)
    elif key=='StepShift':
        check_step(-64+test)
    elif key=='BoardT':
        check(abs(hood.Shape.BoundBox.ZMax-number('BoardZ+Hood')-test)<1e-6,key)
    elif key=='FitGap':
        check(abs(Part.Vertex(V(-89.8,-28,number('BaseH-FitDepth/2'))).distToShape(lid.Shape)[0]-test)<1e-6,key)
    elif key=='EndGap':
        for x,y in [(-79.5,22),(-86,number('BoardTop-BracketT'))]:
            check(abs(Part.Vertex(V(x,y,15)).distToShape(base.Shape)[0]-test)<1e-6,key)
    elif key=='BoardShift':
        check(abs(bracket.Shape.BoundBox.YMin+46.05-test)<1e-6,key)
        for x,y in posts:
            check(any(abs(f.CenterOfMass.x-x)<1e-5 and abs(f.CenterOfMass.y-number(y))<1e-5
                      and abs(f.Area-math.pi*number('Post')**2/4)<1e-5 for f in base.Shape.Faces),key,x,y)
    elif key=='TipRun':
        check(any(abs(v.Y-number('TabTip')-test)<1e-6 for v in item.Shape.Vertexes),key)
    elif key=='TipSpan':
        y = number('-Width/2+Wall/2')
        check(abs(Part.Vertex(V(number('BracketX')+test,y,15)).distToShape(base.Shape)[0]
                  -number('EndGap'))<1e-6,key)
        check(abs(max(v.X for v in bracket.Shape.Vertexes if abs(v.Y-number('TabTip'))<1e-6)
                  -number('BracketX')-test)<1e-6,key)
    elif key=='PortGap':
        check(all(abs(port.Shape.distToShape(base.Shape)[0]-test)<1e-6 for port in ports),key)
    elif key=='D':
        edge = min(v.X for v in pcb.Shape.Vertexes
                   if abs(v.Y-number('TongueTip'))<1e-5 and v.X>-60)
        check(abs(edge-(number('BoardRight')-test))<1e-6,key,edge)
    else:
        check(abs(item.Shape.Volume-vol)>0.01,key)
    if key in ('A','D'):
        # Moving a step can preserve the wall volume. Check the actual face position.
        x = number('BoardRight')-test+(1.5 if key=='A' else -1.5)
        sign = 1 if key=='A' else -1
        for delta,expected in [(-.05,False),(.05,True)]:
            check(base.Shape.isInside(V(x+sign*delta,-28,15),1e-6,False)==expected,key,x)
    sheet.set(cells[key],str(old))
    doc.recompute()
    check(abs(item.Shape.Volume-vol)<1e-4,key,'restore')
validate()
# The cable volume includes the housings and key but adds no objects to the assembly.
channel = Part.makeBox(number('Run+2*Bend'),number('BundleW'),number('BundleH'),
                       V(number('WireX-Bend'),number('WireY-BundleW/2'),number('Wall+0.2')))
clear(channel,lid.Shape,'合盖走线空间')
sweep = Part.makeBox(channel.BoundBox.XLength,channel.BoundBox.YLength,number('Height'),
                     V(channel.BoundBox.XMin,channel.BoundBox.YMin,channel.BoundBox.ZMin))
for item in [base]+refs:
    clear(sweep,item.Shape,'整束取放 '+item.Label)
report['cable_envelope_mm'] = [channel.BoundBox.XLength,channel.BoundBox.YLength,channel.BoundBox.ZLength]
report['bay_gap_to_lid_mm'] = channel.distToShape(lid.Shape)[0]
for item in refs:
    # Sweep each underside to above the tray for vertical insertion.
    for face in item.Shape.Faces:
        if face.BoundBox.ZLength<1e-6 and face.normalAt(0,0).z<-.99:
            path = face.extrude(V(0,0,number('BaseH')))
            clear(path,base.Shape,item.Label+'装取')
for face in lid.Shape.Faces:
    if face.BoundBox.ZLength<1e-6 and face.normalAt(0,0).z<-.99:
        path = face.extrude(V(0,0,number('Cap')))
        for item in refs:
            clear(path,item.Shape,'合盖'+item.Label)
# Check lateral travel with magnets absent. The normal heads stay seated.
limit_hood = Part.makeBox(166,55,number('StackMax-Head-BoardT'),V(hood.Shape.BoundBox.XMin,hood.Shape.BoundBox.YMin,number('BoardZ+BoardT')))
gap = number('FitGap')
report['locator_gaps_mm'] = []
for label,axis,sign,spans in locators:
    for start,end in spans:
        pt = [0,0,number('BaseH-FitDepth/2')]
        pt[axis] = (number('CenterX') if axis==0 else 0)+sign*number('Length/2-Wall' if axis==0 else 'Width/2-Wall')
        pt[1-axis] = (start+end)/2
        probe = Part.Vertex(V(*pt))
        measured = probe.distToShape(lid.Shape)[0]
        check(probe.distToShape(base.Shape)[0]<1e-6 and abs(measured-gap)<1e-6,label,measured)
        report['locator_gaps_mm'].append(measured)
report['offset_checks_mm'] = []
for dx in (-gap,0,gap):
    for dy in (-gap,0,gap):
        shifted = lid.Shape.copy()
        shifted.translate(V(dx,dy,0))
        clear(shifted,base.Shape,'止口极限')
        for obstacle in (limit_hood,bracket.Shape,channel):
            clear(shifted,obstacle,'合盖偏移')
        report['offset_checks_mm'].append([dx,dy,channel.distToShape(shifted)[0]])
for dx,dy in ((1,0),(-1,0),(0,1),(0,-1)):
    shifted = lid.Shape.copy()
    shifted.translate(V(dx,dy,0)*(gap+.02))
    check(shifted.common(base.Shape).Volume>.01,'止口未限位',dx,dy)
report['vertical_travel'] = True
for item in refs:
    item.Visibility = False
def export_step(items,name):
    target = root/'models'/(name+'.step')
    Part.export(items,str(target))
    lines = target.read_bytes().splitlines()
    target.write_bytes(b'\n'.join(line.rstrip() for line in lines)+b'\n')

for item in [base,lid]:
    item.Visibility = True
    export_step([item],item.Label)
    mesh = MeshPart.meshFromShape(Shape=item.Tip.Shape,LinearDeflection=.025,AngularDeflection=.15,Relative=False)
    check(mesh.isSolid(),item.Label,'mesh')
    mesh.write(str(root/'print'/(item.Label+'.stl')))
export_step([base,lid],'装配')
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
shot('挡板俯视',(0,0,1))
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
