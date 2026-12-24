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
    ("Inset", "止口伸入量", 1.6, "连续圆角环，驱动止口和底盒让位槽"),
    ("LipGap", "止口侧隙", .2, "单侧，轮廓尺寸记录"),
    ("WebGap", "盖筋端隙", .4, "避免与底盒分隔壁顶死"),
    ("TrayGap", "托盘顶隙", .6, "限制翻转时的上下移动"),
    ("Deck", "托盘止动面", "=Height-FaceT-TrayGap", "相对于盒底外面"),
    ("MotorZ", "五金盘底", 28.2, "驱动齿轮盘和五金盘承面"),
    ("SpringWeb", "弹簧隔板厚", .8, "大簧槽底与可取小簧盘底，均为四个打印层"),
    ("LargeDia", "大簧外径", 8, "BB016 标称值，驱动承托高度"),
    ("SmallDia", "小簧外径", 5, "BB007 标称值，驱动小簧台阶"),
    ("SpringGap", "弹簧层间余量", .4, "下层弹簧上方和上盘围壁到盒盖的间隙"),
    ("SpringSeat", "弹簧盘承面", "=SpringWeb+LargeDia+SpringGap", "从五金盘底起算"),
    ("SpringZ", "弹簧盘底", "=MotorZ+SpringSeat", "从底盒外底面起算"),
    ("SpringRim", "弹簧盘高", "=Height-FaceT-SpringGap-SpringZ", "含隔板及围边"),
    ("DiffZ", "线盘底", 24.2, "独立电机盘上方"),
    ("CellZ", "电池托底", 20.8, "电池引线留在端部"),
    ("RadioZ", "收发托底", 18.6, "下层为 AAA 电池盒"),
    ("ServoTrayZ", "舵机托底", 13.6, "下舵机与独立舵机托承面"),
    ("ServoZ", "按钮托底", 27.6, "上舵机托承面"),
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
        if isinstance(profile,tuple):
            x,d,r=profile
            g=sk.addGeometry(Part.Circle(xy(b,x,d),V(0,0,1),r))
            sk.addConstraint(Sketcher.Constraint("Block",g))
        else:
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

def frames(b,label,boxes,top,start="FaceT"):
    """Each pair of concentric rounded loops is one closed wall."""
    profiles=[]
    for x,d,u,v,r in boxes:
        assert r>rib
        profiles.extend((rect(x,d,u,v,r),rect(x+rib,d+rib,u-rib,v-rib,r-rib)))
    return pad(b,label,profiles,start,top)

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
returns = [(61,106.8,61.8,idp),(115.8,87.2,116.6,119.6),(100.9,120.4,101.7,idp)]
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


feet("CellZ","电池托边",[(0,72.6,66.6,74.4),(0,104.2,66.6,106)])
# Return the battery stops towards the wire bay. The 16.6 mm opening
# between them stays clear, with both shoulders tied into the tray ledges.
frames(base,"下层电池挡框",[(10.8,74.4,14.4,81,1),(10.8,97.6,14.4,104.2,1)],10.2)
feet("RadioZ","电池盒托角",[(94.4,0,100.4,8),(127.6,7,132.6,12),
                         (94.4,83,100.4,86.4),(126,83,132.6,86.4)])
# Lower servo and removable carrier share the mounting-ear seats. Keep the
# narrow gap at each ear open to the edge of the tray, with no thin return
# between the tab and the tray perimeter. The two leads coil separately.
def servo_seat(b,top):
    cradle(b,"舵机轴肩",[(67.75,87.55,2),(86.75,87.55,0),(86.75,90.7,.7),
           (80.2,90.7,.9),(80.2,95,1),(72.45,95,.8),(72.45,99.7,.8),(67.75,99.7,0)],top)
    frames(b,"舵机耳槽",[(67.75,103.05,72.45,119.25,2),(92.75,87.55,96.35,90.7,.9)],top)
    frames(b,"舵机线挡",[(96.35,87.55,101.35,99.7,1),
                        (96.35,103.05,101.35,109.5,1),(96.35,116,101.35,119.25,1),
                        (110,115.1,115.45,119.25,2)],top)
    bars(b,"舵机线仓前沿",[(100,119.25-rib,112.5,119.25)],top)
    frames(b,"舵机线仓",[(101.35,87.55,115.45,109.5,2)],top)
    # 8.4 mm entrance to the winding bay. Leave a four-layer sill.
    pad(b,"舵机过线口",[rect(104.2,108,112.6,110.2,.45)],top,
        f"({top})-FaceT-Rib",cut=True)

servo_seat(base,"ServoTrayZ")


def power_seat(b,top,ledge):
    # Keep the central switch tongue clear and carry the PCB by its underside.
    frames(b,"开关板承框",[(x,122.8,x+5,135,1) for x in (71,92.3)],ledge)
    frames(b,"挂耳挡框",[(x,136.65,x+12.7,142.2 if b==base else 140.85,1.35) for x in (67.8,87.8)],top)

power_seat(base,"SwitchZ",6)
bars(base,"开关托后沿",[(67.4,120.4,100.9,121.1)],"SwitchZ")

# Isolate the cable bays from the rigid parts. Lead ends pass between stops.

# Both stops share the original contact plane. The AAA lead runs to
# their right, and the 9 mm gap in the middle stays open for its return.
frames(base,"电池盒挡框",[(94.4,15.2,104,18.8,1),(113,15.2,119,18.8,1)],12)
bars(base,"电池承面",[(x,74.4,x+3,104.2) for x in (21,56)],3.2)
bars(base,"轮胎分隔",[(x,106.8,x+rib,idp) for x in (14.65,30.10,45.55)],22.6)
# Two straight and two single horns beside the tyres. The cross arms share
# the front accessory bay with the remaining unmodelled small parts.
bars(base,"直臂隔墙",[(61.8,d,66.6,d+rib) for d in (115.15,124.3,133.45)],38.4)
bars(base,"长臂承台",[(61.8,106.8,66.6,124.3)],10.6)
bars(base,"短臂承台",[(61.8,125.1,66.6,idp)],22.8)
bars(base,"十字臂围边",[(112.1,120.4,112.9,idp)],40.4)
bars(base,"十字臂分隔",[(106.5,120.4,107.3,138.1)],38.4)
bars(base,"舵臂止挡",[(101.7,138.1,112.1,138.9)],40.4)
bars(base,"十字臂承台",[(101.7,120.4,112.1,138.1)],8.4)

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
    # One continuous loop surrounds each 1.7 x 6 mm ear. The opening
    # is 2.7 x 7.2 mm and the ring ends below the joystick housing.
    half_x,half_d=1.35+rib,3.6+rib
    frames(base,"摇杆耳框"+str(n),
           [(c-half_x,d+shaft-half_d,c+half_x,d+shaft+half_d,rib+.35)],5.4)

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
# Return the shoulders to the transverse seats below each LED board.
# Recess these walls 0.6 mm below the seats for the solder joints;
# keep both open lead paths (118.25..122 and 125.8..129.6) full depth.
bars(base,"灯座回边",[(x,d,x+rib,v) for x in (118.25-rib,122,125.8-rib,129.6)
                    for d,v in ((95.4,99.65),(113.75,118))],36.4)

# A continuous locating step replaces the four tongues. The exterior stays
# unchanged. Rebate the *inside* of the last two millimetres of the base,
# including every divider end. All three arcs have the same corner centre.
def inset_profile(offset):
    return rect(offset,offset,iw-offset,idp-offset,inner_radius-offset)

step=rib-wall
land=step+mm("LipGap")
pad(base,"止口配合槽",[inset_profile(step),inset_profile(land+rib+mm("WebGap"))],
    "BaseH","Inset+WebGap",cut=True)
lip=pad(lid,"整圈止口",[inset_profile(land),inset_profile(land+rib)],
        "FaceT","LidH+Inset")

# Retain the top ear on each stick. Both horizontal returns sit above
# the same PCB ear and leave the stem itself unobstructed.
frames(lid,"摇杆限位框",[(69,d-1.75,76.5,d+1.75,1.2) for d in (11.6,40.6,69.7)],9)
# The core boards remain plugged into their shields. Close each contact
# loop independently so even the tallest part of the rim has both returns.
# Join them below the cores on the print side (clear of the connectors).
frames(lid,"接收板围框",[(102.8,8.2,125.2,36.8,1.15)],4.6)
frames(lid,"接收板限位框",[(102.8,d,125.2,d+2.65,1.15) for d in (8.2,34.15)],13.2)
frames(lid,"发射板围框",[(97.8,44.7,129.2,74.3,1.3)],7.8)
frames(lid,"发射板限位框",[(x,d,x+4,d+4.5,1.3) for x in (97.8,125.2)
                       for d in (44.7,69.8)],16.2)
frames(lid,"轮胎限位框",[(1.4,122.7,59.9,126.7,1.5)],9.4)
frames(lid,"电池限位框",[(33.4,73.2,37.4,105.4,1.4)],5.8)
frames(lid,"按钮限位框",[(101.3,95.6,106.5,111.2,1.25)],2.4)
frames(lid,"拨键耳框",[(x,109.6,x+4.2,113.4,1.1) for x in (69.9,91)],7.2)
frames(lid,"灯板限位框",[(121.8,88,127.4,92,1.2)],15)
frames(lid,"灯珠限位框",[(117.1,d,130.75,d+6.1,1.1) for d in (94.25,113.05)],6.2)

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
    frames(b,"提框",boxes,"Deck-"+b.Seat)

# The two groups share a removable tray. Its rim bears the hardware tray,
# so the small parts cannot reach the neighbouring well when the box turns.
gear_rows=(0,23)
gear_seats=[]
def gear_pockets(b,label,profiles,depth):
    pad(b,label,profiles,"MotorZ-FaceT",depth,cut=True)

def gear_seat(key,x,d,depth,axes):
    gear_seats.append((key,x,d,mm("MotorZ")-depth,axes))

def bores(b,label,rows,diameter,depth,axes):
    gear_pockets(b,label,[(x,d,diameter/2) for key,x,d in rows],depth)
    for key,x,d in rows:
        gear_seat(key,x,d,depth,axes)

reducer=tray("ReductionTray","减速齿轮盘",(.42,.66,.84),"FaceT",
             rect(.35,.35,45.05,47.05,1.45))
pad(reducer,"减速组托面",[rect(.35,.35,45.05,47.05,1.45)],"FaceT","MotorZ-FaceT")
# Upright discs. Separate cutting depths keep the tooth tips clear of the
# tray above. X is the shaft axis. The two original screw sets have open bins.
for key,left,width,d,length,depth,label in (
        ("R0",1.35,7.8,12.75,14.9,14.8,"端面齿槽"),
        ("R1",9.95,6.8,12.4,19.9,19.8,"大复合齿槽"),
        ("R2",17.55,6.5,12.4,15.9,15.8,"小复合齿槽"),
        ("R3",24.85,3.6,12.4,15.6,15.6,"输出齿槽")):
    gear_pockets(reducer,label,[rect(left,d+dy-length/2,left+width,d+dy+length/2,.6)
                                 for dy in gear_rows],depth)
    for dy in gear_rows:
        gear_seat(key,left+width/2,d+dy,depth,(2,1,3))
bores(reducer,"光轴孔",[(key,x,2.9+dy) for dy in gear_rows
                      for key,x in (("R5",3.7),("R6",7.35))],2.9,18.8,(1,3,2))
bores(reducer,"小齿孔",[("R9",32.15,4.35+dy) for dy in gear_rows],5.8,5.8,(1,-2,3))
bores(reducer,"离合轴孔",[("R4",36.75,15.95+dy) for dy in gear_rows],13.2,13,(1,3,2))
gear_pockets(reducer,"附件格",[rect(35.85,1.35+dy,44.2,8.5+dy,.7) for dy in gear_rows],16)
# A localized notch exposes the teeth at the tray edge when lifted out.
gear_pockets(reducer,"取齿口",[rect(-.2,8.75+dy,2.5,16.75+dy,.6) for dy in gear_rows],4)

diff=tray("DifferentialTray","差速齿轮盘",(.24,.63,.68),"FaceT",
          rect(45.65,.35,66.25,47.05,1.15))
pad(diff,"差速组托面",[rect(45.65,.35,66.25,47.05,1.15)],"FaceT","MotorZ-FaceT")
gear_pockets(diff,"复合齿槽",[rect(46.65,2.25+dy,53.05,22.15+dy,.65)
                              for dy in gear_rows],19.8)
for i,dy in enumerate(gear_rows):
    gear_seat("D"+str(6+i),49.85,12.2+dy,19.8,(3,-2,-1))
bores(diff,"行星齿孔",[("D"+str(i+1),57.15,d) for i,d in enumerate((6,18,29,41))],
      5.8,5.8,(1,-2,3))
bores(diff,"滚花轴孔",[("D"+str(8+i),63.15,12.2+dy) for i,dy in enumerate(gear_rows)],
      3.1,24.4,(1,-2,3))
gear_pockets(diff,"取齿口",[rect(45.1,8.2+dy,47.7,16.2+dy,.6) for dy in gear_rows],4)

# Two bare motors face one another, their shafts passing in separate channels.
# Each lead folds through a wide return at the back of its own motor.
motor_outline=rect(.35,48.55,66.25,71.45,1.2)
motors=tray("MotorTray","电机盘",(.32,.69,.81),"FaceT",motor_outline)
pad(motors,"电机承台",[motor_outline],"FaceT","DiffZ-FaceT")
# Motor tip at x36.6. Shaft clear width 3.2, shoulder clear width 6.2.
# The opposed L-shaped pockets include the full winding area at each end.
motor_void=[(1.35,49.55,.6),(28.65,49.55,.6),(28.65,52.95,.55),
            (30.3,52.95,.55),(30.3,54.25,.45),(37.15,54.25,.65),
            (37.15,57.45,.65),(30.3,57.45,.45),(30.3,58.95,.55),
            (28.65,58.95,.55),(28.65,62.25,.6),(9.5,62.25,.55),
            (9.5,65.25,.35),(26.9,65.25,.6),(26.9,70.45,.6),(1.35,70.45,.6)]
pad(motors,"轴槽与线仓",[motor_void,[(66.6-x,120-d,r) for x,d,r in motor_void]],
    "DiffZ-FaceT",16.2,cut=True)


# Close the two wire stops back onto the sidewall of each motor channel.
pad(motors,"线仓回边",[rect(10.4,63.05,26.1,64.45,.45),
                     rect(40.5,55.55,56.2,56.95,.45)],"DiffZ-FaceT",16.2,cut=True)

# Both rear trays follow the inner corner of the case with a constant gap.
tray_gap = .35
rear_radius = inner_radius-tray_gap
outer=[(tray_gap,tray_gap,rear_radius),(66.25,tray_gap,1),(66.25,47.05,1),(tray_gap,47.05,1)]
hardware = tray("HardwareTray","五金盘",blue,"MotorZ",outer)
# The full floor locates the tray. Set back the two tall outside walls
# to clear the lid ring, retaining an uninterrupted rim for loose screws.
# A lower seat at the back of the spring cassette retains the removable tray.
screw_left,screw_back,screw_right,screw_front=2.,8.45,36.2,46.25
rim=[(1.2,1.2,1),(36.2,1.2,0),(36.2,.35,0),(66.25,.35,1),
     (66.25,47.05,1),(1.2,47.05,1)]
pad(hardware,"五金围框",[rim,rect(screw_left,2,screw_right,screw_front,.2),
                          rect(37,1.15,65.45,46.25,.2)],"FaceT","Deck-MotorZ")
bars(hardware,"磁铁分隔",[(screw_left,screw_back-rib,screw_right,screw_back)],"Deck-MotorZ")
pad(hardware,"弹簧盘后肩",[rect(35.9,0,66.6,1.15)],"Deck-MotorZ",
    "Deck-BaseH+Inset+WebGap",cut=True)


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
pad(wire,"线仓",[rect(1.2,48.55,66.25,71.45,1),rect(2,49.35,65.45,70.65,.2)],
    "FaceT","Deck-DiffZ")
cell_outline=rect(.35,72.95,66.25,105.65,1.2)
cell=tray("CellTray","电池托",gold,"CellZ",cell_outline)
# Close the far end while leaving the 16.6 mm throat of the lead bay clear.
# The pack is centred between the two end stops with 0.45 mm end clearance.
pad(cell,"电池围框",[cell_outline,rect(1.15,74.65,65.45,103.95,.4)],"FaceT",10)
frames(cell,"电池端框",[(.35,72.95,13.35,81,1.2),(.35,97.6,13.35,105.65,1.2)],10)
grip(cell,[(1.2,72.95,13.35,76.8,1.2),(1.2,101.8,13.35,105.65,1.2)])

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
grip(radio,[(104,38.25,123,42.75,1.4),(104,76.25,123,81.4,1.4)])
button_outline=rect(67.75,87.55,115.45,119.25,2)
servo=tray("ServoTray","舵机托",gold,"ServoTrayZ",button_outline)
servo_seat(servo,"ServoZ-ServoTrayZ")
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
grip(buttons,[(68.55,91,72.55,106.5,1.3),(110.65,89.5,114.65,97.5,1.3)])
switches=tray("PowerTray","开关托",lime,"SwitchZ",rect(67.75,120.75,100.55,142.25,1.6))
power_seat(switches,"Deck-SwitchZ",6)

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
    bearing={hardware:(reducer,diff),spring:(hardware,),wire:(motors,),buttons:(servo,)}
    for t in parts[2:]:
        seats=bearing.get(t,(base,))
        foot=move(t.Shape,z=-.02)
        areas=[engaged(seat.Shape,foot)/.02 for seat in seats]
        assert min(areas)>4,(t.Label,areas)
        result["contacts_mm2"][t.Label]=round(sum(areas),3)
        assert abs(t.Shape.BoundBox.ZMin-mm(t.Seat))<1e-6
        for delta in (.5,6,16):
            lifted=move(t.Shape,z=delta)
            for seat in (base,)+seats if t in bearing else seats:
                assert engaged(seat.Shape,lifted)<1e-5,(t.Label,seat.Label,delta)
    assert mm("SpringRim-SpringWeb") >= mm("SmallDia")
    assert mm("SpringGap") < .5  # thinnest winding wire
    for dx,dy in ((.29,.29),(-.29,.29),(.29,-.29),(-.29,-.29)):
        assert engaged(hardware.Shape,move(spring.Shape,x=dx,y=dy))<1e-5
    # With the lid seated, the continuous lip registers against all four walls.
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
        for x,d in ((.3,118),(132.3,100),(82,.3),(30,142.3)):
            tip=xy(lid,x,d)
            for delta in (-.05,.05):
                tip.z=reach+delta
                assert lid.Tip.Shape.isInside(tip,1e-6,False)==(delta<0)
        log(f"止口伸入 {inset} mm，四边端面检查通过")
    params.set(cells["DiffZ"],"24.4")
    doc.recompute()
    assert abs(wire.Shape.BoundBox.ZMin-24.4)<1e-5
    assert abs(motors.Shape.BoundBox.ZMax-24.4)<1e-5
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
    elif name == "收发插接":
        view.setCameraOrientation(App.Rotation(V(0,1,0),V(0,0,1),V(*direction),"ZYX").Q)
    else:
        view.setCameraOrientation(rotation.Q)
    Gui.updateGui()
    view.fitAll()
    Gui.updateGui()
    if direction[:2] == (0,0) and name not in ("弹簧盘俯视","传动散件"):
        view.zoomIn()
    loop=QtCore.QEventLoop()
    QtCore.QTimer.singleShot(320,loop.quit)
    loop.exec_()
    if name == "收发插接":
        from pivy import coin
        bounds=radio.Shape.BoundBox
        node=view.getCameraNode()
        position=bounds.Center+view.getCameraOrientation().multVec(V(0,0,200))
        node.position.setValue(coin.SbVec3f(*position))
        node.focalDistance.setValue(200)
        node.nearDistance.setValue(100)
        node.farDistance.setValue(300)
        node.height.setValue(bounds.YLength*1.12)
        Gui.updateGui()
    view.saveImage(str(root/"previews"/(name+".png")),1400,1220,"White")

(reports/"steps.txt").write_text("built\n")
check_parameters()
log("parameters checked")
geometry=shape_checks()
save_report("geometry.json",geometry)
log("geometry checked")
samples,fit=runpy.run_path(str(root/"scripts/CheckParts.py"))["inspect_parts"](
    root,[b.Shape for b in parts],doc,mm("MotorZ+FaceT"),(screw_left,screw_back,screw_right,screw_front),spring_layout(),
    mm("SpringZ"),mm("Height-FaceT"),gear_seats)
save_report("placement.json",fit)
log("placement checked")
placed=list(zip(samples,fit["placements"]))
def group(test):
    return [s for s,row in placed if test(row)]
gear_models=group(lambda row: row["group"]=="gear")
motor_models=group(lambda row: row["model"]=="SH1.0-LA024.stl")
bottom=group(lambda row: row["group"]=="gear" or row["min_xdz"][2]<14 or "arm" in row["model"])
lower=[base,reducer,diff,motors]+bottom
upper_servo=group(lambda row: row["part"]=="舵机二")
upper_coils=[s for s,row in placed if row["model"]=="BB007" and row["min_xdz"][2]>=mm("SpringZ")]
lower_coils=[s for s,row in placed if row["model"] in ("BB007","BB016") and s not in upper_coils]
fasteners=[s for s,row in placed if row["model"] in ("CA001","AA050")]
assert len(lower_coils)==7 and len(upper_coils)==8
open_case=[base]+parts[2:]+samples
shot("底层料位",lower,(0,0,1))
shot("舵机分托",lower+[servo]+upper_servo,(0,0,1))
shot("传动散件",[reducer,diff,motors]+gear_models+motor_models,(0,0,1))
shot("散件盘",[reducer,diff,motors],(.35,-1,1.85))
shot("中层料位",[o for o in open_case if o!=spring and o not in upper_coils],(0,0,1))
shot("上层料位",open_case,(0,0,1))
shot("五金盘俯视",[hardware]+fasteners+lower_coils,(0,0,1))
shot("弹簧盘俯视",[spring]+upper_coils,(0,0,1))
shot("收发插接",[radio]+[obj for obj,row in placed if row["model"] in ("XA004","XA005")],(1,-.46,1.15))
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
