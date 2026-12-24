"""Build the CyberBrick organizer from native PartDesign features in FreeCAD GUI."""
import json
import math
import re
import runpy
from pathlib import Path

import FreeCAD as App
import FreeCADGui as Gui
import MeshPart
import Part
import Sketcher
from PySide import QtCore

root = Path(__file__).resolve().parents[1]
for folder in ("models", "print", "previews", "reports"):
    (root / folder).mkdir(exist_ok=True)
V = App.Vector
doc = App.newDocument("CyberBrick")
doc.Label = "CyberBrick收纳盒"
params = doc.addObject("Spreadsheet::Sheet", "Dims")
params.Label = "外壳参数"
rows = [
    ("SpanX", "外宽", 135, "平面尺寸记录，轮廓在草图中编辑"),
    ("SpanY", "外深", 145, "平面尺寸记录"),
    ("Height", "合盖高度", 45, "驱动底盒和盖位置"),
    ("FaceT", "面板厚", 1.2, "驱动顶底板和托底，外墙平面厚度在草图中编辑"),
    ("Rib", "围壁厚", .8, "平面尺寸记录"),
    ("LayerH", "层高", .2, "含首层"),
    ("LidH", "上盖外高", 4.6, "盖外面至接缝"),
    ("BaseH", "底盒外高", "=Height-LidH", "盖和底盒在此对接"),
    ("FreeH", "腔高", "=Height-2*FaceT", "未扣筋壁"),
    ("Inset", "止口伸入量", 1.6, "四边分段"),
    ("WebGap", "盖筋端隙", .4, "避免与底盒分隔壁顶死"),
    ("TrayGap", "托盘顶隙", .6, "限制翻转时的上下移动"),
    ("Deck", "托盘止动面", "=Height-FaceT-TrayGap", "相对于盒底外面"),
    ("MotorZ", "五金盘底", 28.2, "驱动托盘和对应承托面"),
    ("SpringWeb", "弹簧隔板厚", .8, "大簧槽底与可取小簧盘底，均为四个打印层"),
    ("LargeDia", "大簧外径", 8, "BB016 标称值，驱动承托高度"),
    ("SmallDia", "小簧外径", 5, "BB007 标称值，驱动小簧台阶"),
    ("SpringGap", "弹簧层间余量", .4, "下层弹簧上方和上盘围壁到盒盖的间隙"),
    ("SpringSeat", "弹簧盘承面", "=SpringWeb+LargeDia+SpringGap", "从五金盘底起算"),
    ("SpringZ", "弹簧盘底", "=MotorZ+SpringSeat", "从底盒外底面起算"),
    ("SpringRim", "弹簧盘高", "=Height-FaceT-SpringGap-SpringZ", "含隔板及围边"),
    ("DiffZ", "线盘底", 24.2, "差速器上方"),
    ("CellZ", "电池托底", 20.8, "电池引线留在端部"),
    ("RadioZ", "收发托底", 18.6, "下层为 AAA 电池盒"),
    ("ServoZ", "按钮托底", 26, "含两台侧放的舵机"),
    ("SwitchZ", "开关托底", 21.8, "两块开关上下分托"),
]
for c,t,w in zip("ABCD", ("参数","数值","单位","说明"), (150,105,65,310)):
    params.set(c+"1",t)
    params.setColumnWidth(c,w)
cells = {}
for i,(key,label,val,note) in enumerate(rows,2):
    cells[key] = "B"+str(i)
    for col,value in zip("ABCD",(label,val,"mm",note)):
        params.set(col+str(i),str(value))
    params.setAlias(cells[key],key)
doc.recompute()

def mm(v):
    return float(params.evalExpression(v)) if isinstance(v,str) else float(v)

def drive(obj,prop,v):
    if isinstance(v,str):
        expression = re.sub(r"[A-Za-z]+",lambda m:"Dims."+m[0],v)
        obj.setExpression(prop,"("+expression+") * 1 mm")

# Plan coordinates (x,d) in the pockets start at the back left inner corner.
# Bodies are always built in print orientation. Their placements assemble the case.
W, D, wall, rib = map(mm, ("SpanX","SpanY","FaceT","Rib"))
iw, idp = W-2*wall,D-2*wall
parts = []
supports = {}
def body(key,label,color):
    b = doc.addObject("PartDesign::Body",key)
    b.Label = label
    b.ViewObject.ShapeColor = color
    parts.append(b)
    return b

base = body("Base","底盒",(.19,.28,.38))
lid = body("Lid","上盖",(.31,.46,.58))

def xy(b,x,d):
    return V(wall+x,wall+d if b == lid else D-wall-d,0)

def outline(s,b,vertices):
    # Lock individual planar strokes. The sketches remain editable after unlocking.
    knots = []
    for i,(x,d,r) in enumerate(vertices):
        p = xy(b,x,d)
        a = xy(b,*vertices[i-1][:2])-p
        c = xy(b,*vertices[(i+1)%len(vertices)][:2])-p
        assert a.Length > r and c.Length > r and (not r or abs(a.dot(c)) < 1e-6)
        u,v = a.normalize()*r,c.normalize()*r
        knots.append((p+u,p+(u+v)*(1-1/math.sqrt(2)),p+v))
    for i,(p,m,q) in enumerate(knots):
        prev = knots[i-1][2]
        if (prev-p).Length > 1e-7:
            g = s.addGeometry(Part.LineSegment(prev,p))
            s.addConstraint(Sketcher.Constraint("Block",g))
        if (q-p).Length > 1e-7:
            g = s.addGeometry(Part.Arc(p,m,q))
            s.addConstraint(Sketcher.Constraint("Block",g))

def rect(x,d,u,v,r=0):
    assert u-x>2*r and v-d>2*r,(x,d,u,v,r)
    return [(x,d,r),(u,d,r),(u,v,r),(x,v,r)]

def pad(b,label,profiles,z,end,cut=False):
    sk = b.newObject("Sketcher::SketchObject","Sketch")
    sk.Label = label+"轮廓"
    sk.Placement = App.Placement(V(0,0,mm(z)),App.Rotation())
    drive(sk,"Placement.Base.z",z)
    for profile in profiles:
        outline(sk,b,profile)
    old = b.Tip
    kind = "Pocket" if cut else "Pad"
    feat = b.newObject("PartDesign::"+kind,kind)
    feat.Label = label
    feat.Profile = sk
    length = end if cut else f"({end})-({z})"
    feat.Length = mm(length)
    drive(feat,"Length",length)
    feat.Refine = True
    doc.recompute()
    if not feat.isValid() or feat.Shape.isNull() or len(feat.Shape.Solids)!=1:
        raise RuntimeError((b.Label,label,feat.State,feat.getStatusString()))
    if old:
        old.Visibility=False
    sk.Visibility=False
    feat.Visibility=True
    feat.ViewObject.ShapeColor=b.ViewObject.ShapeColor
    feat.ViewObject.LineWidth=1.0
    return feat

def bars(b,label,boxes,top,start="FaceT"):
    return pad(b,label,[rect(*box) for box in boxes],start,top)

def contour(vertices, dx=0, dd=0):
    """Translate a rounded outline, keeping repeated seats on the same profile."""
    return [(x+dx,d+dd,r) for x,d,r in vertices]

def cradle(b,label,profile,height,dx=0,dd=0):
    pad(b,label,[contour(profile,dx,dd)],"FaceT",height)

# Shared plan: the lid returns above the dividers to stop small items crossing.
# All tray seats run up from the floor. No shelf projects into the air.
primary = [(66.6,-.1,67.4,idp+.1), (93.6,-.1,94.4,87.2)]
cross = [(0,47.4,66.6,48.2),(0,71.8,66.6,72.6),(0,106,66.6,106.8),
         (67.4,28.2,93.6,29),(67.4,57.2,93.6,58),(67.4,86.4,132.6,87.2),
         (67.4,119.6,132.6,120.4)]
returns = [(57.8,106.8,58.6,idp),(115.8,87.2,116.6,119.6),(100.9,120.4,101.7,idp)]
case_radius = 3
inner_radius = case_radius-wall
for b,rim in ((base,"BaseH"),(lid,"LidH")):
    top = "LidH-WebGap" if b==lid else "BaseH"
    outer=rect(-wall,-wall,iw+wall,idp+wall,case_radius)
    pad(b,"面板",[outer],0,"FaceT")
    pad(b,"外框",[outer,rect(0,0,iw,idp,inner_radius)],"FaceT",rim)
    bars(b,"纵隔板",primary,top)
    bars(b,"横隔板",cross,top)
    bars(b,"分仓",returns,top)

def feet(param,label,blocks):
    bars(base,label,blocks,param)
    supports[param]=blocks

feet("MotorZ","电机隔筋",[(0,23.3,66.6,24.1),(65.4,0,66.6,22.9),
                      (65.4,24.5,66.6,47.4),(0,40.5,4,47.4),(0,6.4,3.5,8.4)])
# The shaft channels take the wire tray load. The gear teeth remain free.
diff_cheek=[(0,48.2,0),(20.25,48.2,1.1),(20.25,56.55,1.6),(0,56.55,0)]
pad(base,"差速器轴槽",[[(66.6-x if flip else x,120-d if side else d,r)
                    for x,d,r in diff_cheek] for flip in (True,False) for side in (True,False)],
    "FaceT","DiffZ")
feet("CellZ","电池托边",[(0,72.6,66.6,74.4),(0,104.2,66.6,106)])
bars(base,"下层电池挡肩",[(13.6,74.4,14.4,81),(13.6,97.6,14.4,104.2)],10.2)
feet("RadioZ","电池盒托角",[(94.4,0,100.4,8),(127.6,7,132.6,12),
                         (94.4,83,100.4,86.4),(126,83,132.6,86.4)])
feet("ServoZ","舵机托角",[(110,87.2,115.8,92,1.4),(110,116,115.8,119.6,1.4)])
cradle(base,"舵机轴肩",[(67.4,87.2,0),(86.75,87.2,0),(86.75,90.7,.7),
       (80.2,90.7,.9),(80.2,95,1),(72.45,95,.8),(72.45,99.7,.8),(67.4,99.7,0)],"ServoZ")
bars(base,"舵机耳槽",[(67.4,103.05,72.45,119.6,1.2),(92.75,87.2,96.35,90.7,.9)],"ServoZ")
cradle(base,"舵机线槽",[(96.35,87.2,0),(101.35,87.2,0),(101.35,99.7,.6),
      (96.35,99.7,.6)],"ServoZ")
bars(base,"舵机下挡",[(96.35,103.05,101.35,109.5,1),(96.35,116,101.35,119.6,1)],"ServoZ")

def power_seat(b,top,ledge):
    # Keep the central switch tongue clear and carry the PCB by its underside.
    bars(b,"开关板承台",[(x,d,x+5,d+1.6,.45) for x in (71,92.3)
                     for d in (122.8,133.4)],ledge)
    pad(b,"挂耳槽",[
        [(67.8,136.65,.4),(80.5,136.65,.7),(80.5,142.2,1.6),(67.8,142.2,1.6)],
        [(87.8,136.65,.7),(100.5,136.65,.4),(100.5,142.2,1.6),(87.8,142.2,1.6)]],
        "FaceT",top)
power_seat(base,"SwitchZ",6)
bars(base,"开关托后沿",[(67.4,120.4,100.9,121.1)],"SwitchZ")
# Isolate the cable bays from the rigid parts. Lead ends pass between stops.
motor_stop=[(9.1,0,0),(34.6,0,0),(34.6,2.1,1),(13.1,2.1,.6),
            (13.1,3.35,.5),(10.5,3.35,.6),(10.5,5.95,.6),(9.1,5.95,.6)]
pad(base,"电机端肩", [[(x,ds+(23.3-d if side else d),r) for x,d,r in motor_stop]
                for ds in (0,24.1) for side in (False,True)],"FaceT",17.8)
bars(base,"电池盒挡肩",[(94.4,18,104,18.8),(113,18,119,18.8)],12)
bars(base,"电池承面",[(x,74.4,x+3,104.2) for x in (21,56)],3.2)
bars(base,"双胎分隔",[(28.5,106.8,29.3,idp)],22.6)

# A shallow slot locates each joystick by its lower PCB ear. Wide U openings
# around the operating stems allow the entire assembly to lift straight up.
for n,(d,c) in enumerate(((0,72.77),(29,72.77),(58,73.87)),1):
    shaft=11.7 if n==3 else 11.6
    edge=85.4 if n<3 else 86.4
    # The single-axis STL also spans the sector below the shaft. Relieve
    # that quadrant right to the wall so the curved arm passes vertically.
    if n==3:
        front=[(82,19.15,1),(93.6,19.15,0),(93.6,28.2,0),
               (77.3,28.2,0),(77.3,21.2,1.1),(82,21.2,.7)]
    else:
        front=[(edge,shaft+2.6,1.4),(93.6,shaft+2.6,0),(93.6,28.2,0),
               (74.15,28.2,0),(74.15,20,1.1),(76.4,20,.5),
               (76.4,18.8,.45),(edge,18.8,.9)]
    pad(base,"摇杆鞍座"+str(n),[
        contour([(edge,0,0),(93.6,0,0),(93.6,shaft-2.6,0),(edge,shaft-2.6,1.4)],dd=d),
        contour(front,dd=d)
    ],"FaceT",26.6)
    bars(base,"摇杆耳槽"+str(n),[(x,d+shaft-3.2,x+2,d+shaft+3.2,.65)
                              for x in (c-3.35,c+1.35)],5.4)

# The hub drops in edge first. LED boards rest on their end strips, leaving
# the solder pads and the attached leads off the supports.
bars(base,"灯板导槽",[(116.6,93,132.6,93.8),(120.3,87.2,121.1,93),
                     (128.1,87.2,128.9,93)],22.6)
bars(base,"灯座端墙",[(116.6,93,132.6,93.8)],40.4)
bars(base,"灯板承边",[(116.6,93.8,132.6,95.4),(116.6,118,132.6,119.6)],37)
bars(base,"灯线出口",[(x,d,x+w,d+2.35,.36) for x,w in ((116.6,1.65),(122,3.8),(129.6,3))
                   for d in (99.25,111.8)],37)
bars(base,"灯头侧挡",[(x,d,x+w,d+7.9) for x,w in ((123.5,.8),(131.1,1.5))
                  for d in (93.8,111.7)],38.6)
bars(base,"灯头内挡",[(x,d,x+w,d+.85,.34) for x,w in ((116.6,1.65),(122,3.8),(129.6,3))
                  for d in (100.75,111.8)],38.6)
# Keep the lip off the tray envelopes. Register against four clear wall segments.
lip = bars(lid,"侧向止口",[(.2,113,1,136),(131.6,95,132.4,114),
                     (73,.2,89,1),(12,141.6,46,142.4)],"LidH+Inset")
bars(lid,"摇杆挡筋",[(69,d-.55,76,d+.55) for d in (11.6,40.6,69.7)],9)
bars(lid,"接收板挡筋",[(x,d,x+2,d+.8) for x in (103.5,122.5) for d in (9,35.2)],13.2)
bars(lid,"发射板挡筋",[(x,d,x+.8,d+3.6) for x in (101,126.4) for d in (45.1,70)],16.2)
bars(lid,"轮胎挡筋",[(.2,123.9,57.6,125.5)],9.4)
bars(lid,"电池挡筋",[(35,73.2,35.8,84),(35,94,35.8,105.4)],5.8)
bars(lid,"按钮板挡边",[(101.3,d,102.5,d+3,.3) for d in (96,107.8)],4)
bars(lid,"拨键耳挡边",[(x,110.95,x+1.6,112.05,.3) for x in (70.8,92.4)],8.8)
bars(lid,"灯板背挡",[(122.4,88,126.8,89.2,.4)],15)
bars(lid,"灯珠边挡",[(x,d,x+4.6,d+.8,.25) for x in (117.8,125.4)
                   for d in (94.55,118.05)],6.2)

# Shelves print flat. Short grip ears run to a common height below the lid.
# Each lower tray seat is independent of the hardware it straddles.
blue=(.42,.71,.85)
lime=(.78,.86,.31)
gold=(.98,.65,.21)
def tray(key,label,color,z,profile,floor="FaceT"):
    b=body(key,label,color)
    pad(b,"托底",[profile],0,floor)
    b.Placement = App.Placement(V(0,0,mm(z)),App.Rotation())
    drive(b,"Placement.Base.z",z)
    b.addProperty("App::PropertyString","Seat","Mounting")
    b.Seat=z
    return b

def grip(b,boxes):
    bars(b,"提耳",boxes,"Deck-"+b.Seat)

# Both rear trays follow the inner corner of the case with a constant gap.
tray_gap = .35
rear_radius = inner_radius-tray_gap
outer=[(tray_gap,tray_gap,rear_radius),(66.25,tray_gap,1),(66.25,47.05,1),(tray_gap,47.05,1)]
hardware = tray("HardwareTray","五金盘",blue,"MotorZ",outer)
inner=[(x+rib if x==tray_gap else x-rib, d+rib if d==tray_gap else d-rib, r-rib)
       for x,d,r in outer]
pad(hardware,"围边",[outer,inner],"FaceT","Deck-MotorZ")
bars(hardware,"螺丝分隔",[(36.2,1.15,37,46.25)],"Deck-MotorZ")
bars(hardware,"磁铁分隔",[(1.15,9.4,36.2,10.2)],"Deck-MotorZ")

# Each slot is axis-aligned. Use the same centres for the locating walls,
# spring preview meshes and clearance checks, all in inner plan coordinates.
def slots(lo,hi,count):
    pitch=(hi-lo+rib)/count
    return [(lo+i*pitch,lo+(i+1)*pitch-rib) for i in range(count)]

bay_x, bay_end = 37,65.45
back, front_edge=1.15,46.25
split=58.6
large_rows=slots(back,front_edge,5)
small_rows=slots(back,front_edge,2)
small_floor="SpringWeb+LargeDia-SmallDia"
pad(hardware,"大簧槽底",[rect(bay_x,(a+b)/2-3,split,(a+b)/2+3)
                        for a,b in large_rows],"FaceT","FaceT-SpringWeb",cut=True)
bars(hardware,"大簧分隔",[(bay_x,b,split,b+rib) for a,b in large_rows[:-1]],"SpringSeat")
bars(hardware,"弹簧盘承边",[(split,back,split+rib,front_edge)],"SpringSeat")
bars(hardware,"小簧承台",[(split+rib,back,bay_end,front_edge)],small_floor)
bars(hardware,"小簧分隔",[(split+rib,b,bay_end,b+rib) for a,b in small_rows[:-1]],
     "SpringSeat",small_floor)
# Pinch the short ends of the cassette after lifting out the hardware tray.
pad(hardware,"取盘指口",[rect(46.5,d-1,55.5,d+1,.45) for d in (.75,46.65)],
    "Deck-MotorZ","Deck-MotorZ-SpringSeat-SpringWeb",cut=True)

play=.30
x0,y0,x1,y1=bay_x+play,back+play,bay_end-play,front_edge-play
cassette=rect(x0,y0,x1,y1,1)
spring=tray("SpringTray","弹簧盘",(.22,.62,.68),"SpringZ",cassette,"SpringWeb")
cols=slots(x0+rib,x1-rib,4)
rows_top=slots(y0+rib,y1-rib,2)
pad(spring,"小簧独立槽",[cassette]+[rect(a,c,b,d,1-rib) for a,b in cols for c,d in rows_top],
    "SpringWeb","SpringRim")

def spring_layout():
    large_z=mm("MotorZ+SpringWeb")
    small_z=mm("MotorZ+"+small_floor)
    top_z=mm("SpringZ+SpringWeb")
    spaces=[("BB016",bay_x,a,split,b,large_z) for a,b in large_rows]
    spaces.extend(("BB007",split+rib,a,bay_end,b,small_z) for a,b in small_rows)
    spaces.extend(("BB007",a,c,b,d,top_z) for c,d in rows_top for a,b in cols)
    return spaces

wire=tray("CableTray","线盘",blue,"DiffZ",rect(.35,48.55,66.25,71.45,1))
pad(wire,"线仓",[rect(.35,48.55,66.25,71.45,1),rect(1.15,49.35,65.45,70.65,.2)],
    "FaceT","Deck-DiffZ")
cell_outline=rect(.35,72.95,66.25,105.65,1.2)
cell=tray("CellTray","电池托",gold,"CellZ",cell_outline)
# The ends locate the pack. The middle of the long edges stays low for fingers.
for flipped in (False,True):
    rim=[(.35,72.95,1.2),(66.25,72.95,1.2),(66.25,74.65,.4),
         (14.4,74.65,.65),(14.4,81,.58),(13.2,81,.58),(13.2,74.65,.65),
         (1.55,74.65,.4),(1.55,80,.55),(.35,80,.55)]
    cradle(cell,"电池侧框",[(x,178.6-d if flipped else d,r) for x,d,r in rim],10)
    grip(cell,[(1,104 if flipped else 72.95,13.2,105.65 if flipped else 74.6,.8)])
radio=tray("RadioTray","收发托",lime,"RadioZ",
    [(94.75,tray_gap,1),(iw-tray_gap,tray_gap,rear_radius),(iw-tray_gap,86.05,1),(94.75,86.05,1)])
# Two R3 PCB corners, offset by the same radial clearance all around.
def pcb_frame(name,x,d,w,h,ledge,top,pads):
    gap=.45
    def offset(margin):
        return rect(x-margin,d-margin,x+w+margin,d+h+margin,3+margin)
    pad(radio,name+"围框",[offset(gap+rib),offset(gap)],"FaceT",top)
    bars(radio,name+"承台",pads,ledge)
    # Opposite low sections expose the board edges when the carrier is lifted out.
    mid=d+h/2
    notches=[rect(edge-2,mid-6.4,edge+2,mid+6.4,1.2) for edge in (x,x+w)]
    pad(radio,name+"指槽",notches,top,top-5.4,cut=True)
pcb_frame("接收板",98.5,8,30,29,10.8,14.4,
          [(x,d,x+2,d+2.5,.35) for x in (103.5,122.5) for d in (7.4,35.1)])
pcb_frame("发射板",96.5,44,34,31,7.8,11.4,
          [(x,d,x+1.4,d+5.3,.35) for x in (100.7,126.1) for d in (43.4,70.3)])
grip(radio,[(104,39.7,123,41.3,.75),(104,79.8,123,81.4,.75)])
button_outline=rect(67.75,87.55,115.45,119.25,2)
buttons=tray("ButtonTray","按钮托",gold,"ServoZ",button_outline)
# Two openings share a bearing surface. The terminals and the moving parts
# pass through the central reliefs without being used for location.
rocker=[(74.05,90.55,1.8),(91.05,90.55,1.8),(91.05,98.8,1.15),
        (88.55,98.8,.9),(88.55,110.1,.65),(96.55,110.1,.85),
        (96.55,112.82,.85),(88.55,112.82,.55),(88.55,116.15,1.3),
        (76.55,116.15,1.3),(76.55,112.82,.55),(68.55,112.82,.85),
        (68.55,110.1,.85),(76.55,110.1,.65),(76.55,98.8,.9),(74.05,98.8,1.15)]
momentary=[(100.55,88.35,.9),(103.25,88.35,.9),(103.25,96.4,.7),
           (106.8,96.4,.9),(106.8,99.35,.7),(113.55,99.35,1.35),
           (113.55,107.45,1.35),(106.8,107.45,.7),(106.8,110.4,.9),
           (103.25,110.4,.7),(103.25,118.45,.9),(100.55,118.45,.9),
           (100.55,110.5,.5),(98.85,110.5,.6),(98.85,106.2,.4),
           (97.45,106.2,.5),(97.45,100.6,.5),(98.85,100.6,.4),
           (98.85,96.3,.6),(100.55,96.3,.5)]
pad(buttons,"拨键与按钮型腔",[button_outline,rocker,momentary],"FaceT",8.6)
grip(buttons,[(68.6,91,70.2,106.5,.75),(113,89.5,114.6,97.5,.75)])
switches=tray("PowerTray","开关托",lime,"SwitchZ",rect(67.75,120.75,100.55,142.25,1.6))
power_seat(switches,10,6)
grip(switches,[(68.2,137.4,79.3,139,.75),(89,137.4,100.1,139,.75)])

lid.Placement=App.Placement(V(0,D,mm("Height")),App.Rotation(V(1,0,0),180))
drive(lid,"Placement.Base.z","Height")
doc.recompute()

reports=root/"reports"
def log(line):
    with (reports/"steps.txt").open("a") as fp:
        print(line,file=fp)

def save_report(name,data):
    (reports/name).write_text(json.dumps(data,ensure_ascii=False,indent=2))

def engaged(a,b):
    if not a.BoundBox.intersect(b.BoundBox):
        return 0
    return a.common(b).Volume

def move(shape,x=0,y=0,z=0):
    shifted=shape.copy()
    shifted.translate(V(x,y,z))
    return shifted

def shape_checks():
    result={"print":{},"contacts_mm2":{},"intersections":[],"offset_conflicts":[]}
    for b in parts:
        assert b.Shape.isValid() and len(b.Shape.Solids)==1,b.Label
        s=b.Tip.Shape
        levels=set()
        for face in s.Faces:
            if face.BoundBox.ZLength<1e-6:
                z=face.BoundBox.ZMin
                assert abs(z/mm("LayerH")-round(z/mm("LayerH")))<1e-5,(b.Label,z)
                assert z<1e-6 or face.normalAt(0,0).z>0,(b.Label,"overhang",z)
                levels.add(round(z,4))
        result["print"][b.Label]=dict(levels=sorted(levels),volume=round(s.Volume,3))
    assert abs(base.Shape.BoundBox.ZMin)<1e-6 and abs(lid.Shape.BoundBox.ZMax-45)<1e-6
    for i,a in enumerate(parts):
        for b in parts[i+1:]:
            vol=engaged(a.Shape,b.Shape)
            if vol>1e-5:
                result["intersections"].append((a.Label,b.Label,vol))
    # A small downwards shift measures actual seat contact, not rectangle area.
    for t in parts[2:]:
        foot=move(t.Shape,z=-.02)
        seat=hardware if t==spring else base
        area=engaged(seat.Shape,foot)/.02
        assert area>4,(t.Label,area)
        result["contacts_mm2"][t.Label]=round(area,3)
        assert abs(t.Shape.BoundBox.ZMin-mm(t.Seat))<1e-6
        for delta in (.5,6,16):
            lifted=move(t.Shape,z=delta)
            assert engaged(base.Shape,lifted)<1e-5,(t.Label,delta)
            if t==spring:
                assert engaged(hardware.Shape,lifted)<1e-5,(t.Label,delta)
    assert mm("SpringRim-SpringWeb") >= mm("SmallDia")
    assert mm("SpringGap") < .5  # thinnest winding wire
    for dx,dy in ((.29,.29),(-.29,.29),(.29,-.29),(-.29,-.29)):
        assert engaged(hardware.Shape,move(spring.Shape,x=dx,y=dy))<1e-5
    # With the lid seated, all four lips register against the inner walls.
    # Once lifted by the insertion depth they must release without a catch.
    for dz in (.2, mm("Inset"), 4.6, 8):
        lifted=move(lid.Shape,z=dz)
        for b in [base]+parts[2:]:
            assert engaged(lifted,b.Shape)<1e-5,(b.Label,dz)
    for dx,dy in ((1,0),(-1,0),(0,1),(0,-1)):
        test=move(lid.Shape,.19*dx,.19*dy)
        for b in [base]+parts[2:]:
            v=engaged(test,b.Shape)
            if v>1e-5:
                result["offset_conflicts"].append([dx,dy,b.Label,v,str(test.common(b.Shape).BoundBox)])
        assert engaged(move(lid.Shape,.25*dx,.25*dy),base.Shape)>.001
    return result

def check_parameters():
    old=[b.Shape.Volume for b in (base,lid)]
    # The sketch starts on the inner face of the lid. Probe the actual
    # lip tip at one station on each side, clear of the retaining ribs.
    for inset in (1.8,1.6):
        params.set(cells["Inset"],str(inset))
        doc.recompute()
        reach=mm("LidH")+inset
        assert abs(lip.Shape.BoundBox.ZMax-reach)<1e-6
        for x,d in ((.6,118),(132,100),(82,.6),(30,142)):
            tip=xy(lid,x,d)
            for delta in (-.05,.05):
                tip.z=reach+delta
                assert lid.Tip.Shape.isInside(tip,1e-6,False)==(delta<0)
        log(f"止口伸入 {inset} mm，四边端面检查通过")
    params.set(cells["DiffZ"],"24.4")
    doc.recompute()
    assert abs(wire.Shape.BoundBox.ZMin-24.4)<1e-5
    assert base.Shape.Volume>old[0]+1
    params.set(cells["DiffZ"],"24.2")
    doc.recompute()
    assert all(abs(b.Shape.Volume-v)<1e-4 for b,v in zip((base,lid),old))
    assert all(o.isValid() for o in doc.Objects)

def export_step(items,label):
    path=root/"models"/(label+".step")
    Part.export(items,str(path))
    path.write_bytes(b"\n".join(l.rstrip() for l in path.read_bytes().splitlines())+b"\n")

def export_files():
    for b in parts:
        mesh=MeshPart.meshFromShape(Shape=b.Tip.Shape,LinearDeflection=.018,AngularDeflection=.13,Relative=False)
        assert mesh.isSolid(),b.Label
        mesh.write(str(root/"print"/(b.Label+".stl")))
        export_step([b],b.Label)
    export_step(parts,"装配")
    runpy.run_path(str(root/"scripts/CheckPrint.py"))["main"]()

def show(items):
    for b in parts+samples:
        b.Visibility=b in items
    Gui.Selection.clearSelection()
    Gui.updateGui()

view=Gui.activeDocument().activeView()
def shot(name,items,direction):
    show(items)
    up=1 if direction[2]>0 else -1
    if direction[:2]==(0,0):
        rotation=App.Rotation(V(1,0,0),180 if up<0 else 0)
    else:
        rotation=App.Rotation(V(1,-.3,0),V(0,0,up),V(*direction),"ZXY")
    if name == "装配":
        view.viewAxonometric()
    elif name == "上盖内侧":
        view.setCameraOrientation(App.Rotation(V(1,0,0),180).Q)
    else:
        view.setCameraOrientation(rotation.Q)
    Gui.updateGui()
    view.fitAll()
    Gui.updateGui()
    if direction[:2] == (0,0) and name != "弹簧盘俯视":
        view.zoomIn()
    loop=QtCore.QEventLoop()
    QtCore.QTimer.singleShot(320,loop.quit)
    loop.exec_()
    view.saveImage(str(root/"previews"/(name+".png")),1400,1220,"White")

(reports/"steps.txt").write_text("built\n")
check_parameters()
log("parameters checked")
geometry=shape_checks()
save_report("geometry.json",geometry)
log("geometry checked")
samples,fit=runpy.run_path(str(root/"scripts/CheckParts.py"))["inspect_parts"](
    root,[b.Shape for b in parts],doc,mm("MotorZ+FaceT"),spring_layout(),
    mm("SpringZ"),mm("Height-FaceT"))
save_report("placement.json",fit)
log("placement checked")
placed=list(zip(samples,fit["placements"]))
bottom=[s for s,row in placed if row["min_xdz"][2]<14]
upper_coils=[s for s,row in placed if row["model"]=="BB007" and row["min_xdz"][2]>=mm("SpringZ")]
lower_coils=[s for s,row in placed if row["model"] in ("BB007","BB016") and s not in upper_coils]
fasteners=[s for s,row in placed if row["model"] in ("CA001","AA050")]
assert len(lower_coils)==7 and len(upper_coils)==8
open_case=[base]+parts[2:]+samples
shot("底层料位",[base]+bottom,(0,0,1))
shot("中层料位",[o for o in open_case if o!=spring and o not in upper_coils],(0,0,1))
shot("上层料位",open_case,(0,0,1))
shot("五金盘俯视",[hardware]+fasteners+lower_coils,(0,0,1))
shot("弹簧盘俯视",[spring]+upper_coils,(0,0,1))
shot("收纳",open_case,(.28,-1,2))
for o in samples:
    doc.removeObject(o.Name)
samples=[]
doc.recompute()
log("preview hardware removed")
shot("底盒",[base],(.22,-1,2.1))
shot("内托",[base]+parts[2:],(.22,-1,2.5))
shot("上盖内侧",[lid],(.22,1,-2.2))
shot("装配",parts,(.5,-1,1.32))
doc.recompute()
assert not geometry["intersections"],geometry["intersections"]
assert not geometry["offset_conflicts"],geometry["offset_conflicts"]
assert not fit["intrusions"],fit["intrusions"]
doc.saveAs(str(root/"models/CyberBrick收纳盒.FCStd"))
log("saved")
export_files()
log("exported")
