from pathlib import Path
import math,json
import FreeCAD as A, FreeCADGui as Gui, Part, Sketcher, MeshPart
ROOT=Path(__file__).resolve().parents[1]
for n in ('models','previews','print','reports'): (ROOT/n).mkdir(exist_ok=True)
if 'BedTube' in A.listDocuments(): A.closeDocument('BedTube')
d=A.newDocument('BedTube'); d.Label='床头管托'
p=d.addObject('Spreadsheet::Sheet','Params');p.Label='参数'
rows=[('管道外径',70,'Diameter','用户提供；按外径理解'),('床缝',2,'Gap','用户提供'),('直径间隙',1,'Clearance','设计假设'),('托壁厚',4,'Wall','用户要求卡弧最小壁厚4 mm；入口端部圆角除外'),('插片厚',3,'Blade','用户最新指定；大于此前2 mm床缝，需撑开床缝试装'),('插入长度',30,'Depth','用户指定；加强过渡以下的等厚插入段'),('沿管道高度',30,'Width','用户指定3 cm，按管轴方向理解'),('层高',0.2,'Layer','首层及后续层固定'),('槽内半径','=(B2+B4)/2','Radius','由管径及间隙推导'),('入口高度',60,'Opening','设计假设；比70 mm管径小10 mm，需弹性试装'),('根部高度','=B10+B15+B13-B11/2','RootHeight','平底至入口及R4过渡推导'),('过渡半径',4,'BlendRadius','设计值；与平底和插片直边相切'),('入口圆角',1.8,'LipRadius','设计值；原生圆角Edges可编辑，表中记录供重建'),('底部壁厚','=B5','BottomWall','用户要求最小4 mm；跟随托壁厚，平底只加厚不削薄')]
for c,t in zip('ABCD',['参数','数值','单位','说明']):p.set(c+'1',t)
for i,(name,val,alias,note) in enumerate(rows,2):
 p.set('A'+str(i),name);p.set('B'+str(i),str(val));p.setAlias('B'+str(i),alias);p.set('C'+str(i),'mm');p.set('D'+str(i),note)
p.set('A17','驱动方式');p.set('D17','除入口圆角在Edges内编辑、表中记录供重建外，尺寸表达式驱动几何；平底与插片采用相切圆弧。')
p.setColumnWidth('A',145);p.setColumnWidth('B',90);p.setColumnWidth('C',65);p.setColumnWidth('D',440)
d.recompute();V=A.Vector
R=float(p.Radius)+float(p.Wall); half=float(p.Opening)/2; width=float(p.Width)
s=d.addObject('Sketcher::SketchObject','CradleProfile');s.Label='圆环轮廓'
for rad,ex in [(37,'Params.Radius + Params.Wall'),(33,'Params.Radius')]:
 i=s.addGeometry(Part.Circle(V(0,0,0),V(0,0,1),rad),False)
 s.addConstraint(Sketcher.Constraint('Coincident',i,3,-1,1))
 c=s.addConstraint(Sketcher.Constraint('Radius',i,rad));s.setExpression('Constraints[%d]'%c,'('+ex+') * 1 mm')
def extrude(sk,name,label):
 f=d.addObject('Part::Extrusion',name);f.Label=label;f.Base=sk;f.DirMode='Normal';f.Solid=True;f.setExpression('LengthFwd','Params.Width * 1 mm');d.recompute();return f
bowl=extrude(s,'Cradle','圆环')
def rect(name,label,x,y,w,h,ex,ey,ew,eh):
 s=d.addObject('Sketcher::SketchObject',name);s.Label=label
 pts=[(x,y),(x+w,y),(x+w,y+h),(x,y+h)]
 for i in range(4):
  a,b=pts[i],pts[(i+1)%4];s.addGeometry(Part.LineSegment(V(*a,0),V(*b,0)),False)
 for i in range(4):
  s.addConstraint(Sketcher.Constraint('Coincident',i,2,(i+1)%4,1));s.addConstraint(Sketcher.Constraint('Horizontal' if i%2==0 else 'Vertical',i))
 for c,expr in [(Sketcher.Constraint('DistanceX',0,1,x),ex),(Sketcher.Constraint('DistanceY',0,1,y),ey),(Sketcher.Constraint('Distance',0,w),ew),(Sketcher.Constraint('Distance',1,h),eh)]:
  if expr=='0':
   s.addConstraint(Sketcher.Constraint('PointOnObject',0,1,-2))
  else:
   n=s.addConstraint(c);s.setExpression('Constraints[%d]'%n,'('+expr+') * 1 mm')
 return s
opening=rect('EntryProfile','入口轮廓',1,-30,45,60,'1','-Params.Opening / 2','Params.Radius + Params.Wall + 8','Params.Opening')
tool=extrude(opening,'EntryTool','入口切除体')
clip=d.addObject('Part::Cut','Clip');clip.Label='管卡';clip.Base=bowl;clip.Tool=tool;clip.Refine=True;d.recompute()
edge_ids=[]
for n,e in enumerate(clip.Shape.Edges,1):
 bb=e.BoundBox
 if bb.XLength<1e-6 and bb.YLength<1e-6 and abs(bb.ZLength-width)<1e-6 and abs(abs(bb.YMin)-half)<1e-6 and bb.XMin>1:edge_ids.append(n)
assert len(edge_ids)==4,edge_ids
f=d.addObject('Part::Fillet','EntryRound');f.Label='入口圆角';f.Base=clip;f.Edges=[(n,float(p.LipRadius),float(p.LipRadius)) for n in edge_ids]
d.recompute()
# Flatten the cradle underside; retain BottomWall beneath the bore.
floor=float(p.Radius)+float(p.BottomWall)
floor_ex='Params.Radius + Params.BottomWall'
trim_sk=rect('TrimProfile','平底切除轮廓',-R-5,-floor-10,2*R+10,10,'-Params.Radius - Params.Wall - 5','-('+floor_ex+') - 10','2 * (Params.Radius + Params.Wall) + 10','10')
trim_tool=extrude(trim_sk,'TrimTool','平底切除体')
flat_clip=d.addObject('Part::Cut','FlatClip');flat_clip.Label='平底管卡';flat_clip.Base=d.EntryRound;flat_clip.Tool=trim_tool;flat_clip.Refine=True
edge='sqrt((Params.Radius + Params.Wall)^2 - (Params.Opening / 2)^2)'
x=math.sqrt(R**2-half**2)-float(p.Blade)
r=float(p.BlendRadius);h=floor+r;cx=x-r
depth=float(p.Depth)
blade=rect('BladeProfile','插片轮廓',x,-h-depth,float(p.Blade),h+depth-half,edge+' - Params.Blade','-Params.Opening / 2 - Params.RootHeight - Params.Depth','Params.Blade','Params.Depth + Params.RootHeight')
plate=extrude(blade,'Blade','插片')
flat_sk=rect('FlatProfile','平底轮廓',0,-floor,x+float(p.Blade),floor-half,'0','-('+floor_ex+')',edge,floor_ex+' - Params.Opening / 2')
flat=extrude(flat_sk,'Flat','平底')
root_sk=rect('RootProfile','过渡轮廓',cx,-h,r+float(p.Blade),r,edge+' - Params.Blade - Params.BlendRadius','-('+floor_ex+') - Params.BlendRadius','Params.BlendRadius + Params.Blade','Params.BlendRadius')
root_piece=extrude(root_sk,'RootPiece','过渡块')
root_blank=d.addObject('Part::MultiFuse','RootBlank');root_blank.Label='底座';root_blank.Shapes=[flat,root_piece];root_blank.Refine=True
blend=d.addObject('Sketcher::SketchObject','BlendProfile');blend.Label='过渡圆弧'
i=blend.addGeometry(Part.Circle(V(cx,-h,0),V(0,0,1),r),False)
for con,ex in [(Sketcher.Constraint('DistanceX',i,3,cx),edge+' - Params.Blade - Params.BlendRadius'),(Sketcher.Constraint('DistanceY',i,3,-h),'-('+floor_ex+') - Params.BlendRadius'),(Sketcher.Constraint('Radius',i,r),'Params.BlendRadius')]:
 c=blend.addConstraint(con);blend.setExpression('Constraints[%d]'%c,'('+ex+') * 1 mm')
blend_tool=extrude(blend,'BlendTool','过渡切除体')
round_root=d.addObject('Part::Cut','RoundRoot');round_root.Label='圆滑根部';round_root.Base=root_blank;round_root.Tool=blend_tool;round_root.Refine=True
bore=d.addObject('Sketcher::SketchObject','BoreProfile');bore.Label='内腔轮廓'
i=bore.addGeometry(Part.Circle(V(0,0,0),V(0,0,1),33),False)
bore.addConstraint(Sketcher.Constraint('Coincident',i,3,-1,1))
c=bore.addConstraint(Sketcher.Constraint('Radius',i,33));bore.setExpression('Constraints[%d]'%c,'Params.Radius * 1 mm')
bore_tool=extrude(bore,'BoreTool','内腔切除体')
root=d.addObject('Part::Cut','Root');root.Label='根部';root.Base=round_root;root.Tool=bore_tool;root.Refine=True
joined=d.addObject('Part::MultiFuse','Joined');joined.Label='连接';joined.Shapes=[flat_clip,plate,root];joined.Refine=True
d.recompute()
# Round the lower outer entrance after joining: sketch-driven quarter-circle cut.
lip=float(p.LipRadius)
corner_sk=rect('CornerProfile','下口圆角范围',x+float(p.Blade)-lip,-half-lip,lip,lip,edge+' - Params.LipRadius','-Params.Opening / 2 - Params.LipRadius','Params.LipRadius','Params.LipRadius')
corner_blank=extrude(corner_sk,'CornerBlank','下口切块')
corner_arc=d.addObject('Sketcher::SketchObject','CornerArc');corner_arc.Label='下口圆角'
i=corner_arc.addGeometry(Part.Circle(V(x+float(p.Blade)-lip,-half-lip,0),V(0,0,1),lip),False)
for con,ex in [(Sketcher.Constraint('DistanceX',i,3,x+float(p.Blade)-lip),edge+' - Params.LipRadius'),(Sketcher.Constraint('DistanceY',i,3,-half-lip),'-Params.Opening / 2 - Params.LipRadius'),(Sketcher.Constraint('Radius',i,lip),'Params.LipRadius')]:
 c=corner_arc.addConstraint(con);corner_arc.setExpression('Constraints[%d]'%c,'('+ex+') * 1 mm')
corner_circle=extrude(corner_arc,'CornerCircle','下口保留体')
corner_tool=d.addObject('Part::Cut','CornerTool');corner_tool.Label='下口切除体';corner_tool.Base=corner_blank;corner_tool.Tool=corner_circle;corner_tool.Refine=True
f=d.addObject('Part::Cut','Holder');f.Label='管托';f.Base=joined;f.Tool=corner_tool;f.Refine=True
d.recompute()
assert float(p.BottomWall)>=float(p.Wall)>=4
assert flat_clip.Shape.cut(d.EntryRound.Shape).Volume<1e-6
assert d.EntryRound.Shape.cut(flat_clip.Shape).Volume<1e-6
assert abs(h-r-floor)<1e-7
assert abs(cx+r-x)<1e-7
assert not f.Shape.isInside(V(-1,-40,width/2),1e-6,True)
assert f.Shape.isValid() and len(f.Shape.Solids)==1
assert f.Shape.common(bore_tool.Shape).Volume<1e-6
assert f.Shape.isInside(V(x-1,-floor-1,width/2),1e-6,True)
assert abs(f.Shape.common(Part.makeBox(100,depth,width,V(-40,-h-depth,0))).Volume - float(p.Blade)*depth*width)<1e-4
assert float(p.Opening)<float(p.Diameter)
assert not f.Shape.isInside(V(R-2,0,width/2),1e-6,True)
vol=f.Shape.Volume
p.set('B8','30.2');d.recompute();assert abs(f.Shape.BoundBox.ZLength-30.2)<1e-6 and f.Shape.Volume>vol
p.set('B8','30');p.set('B2','71');d.recompute();assert f.Shape.isValid() and abs(f.Shape.Volume-vol)>1
p.set('B2','70');d.recompute();assert abs(f.Shape.Volume-vol)<1e-5
# Printing on the profile end face: all planar layer boundaries at 0 and Width.
# User explicitly overrides blade thickness; retain measured gap and report mismatch.
fit_clearance=float(p.Gap)-float(p.Blade)
for z in (0,float(p.Width)):assert abs(z/float(p.Layer)-round(z/float(p.Layer)))<1e-7
shape=f.Shape.copy();assert abs(shape.BoundBox.ZMin)<1e-7
mesh=MeshPart.meshFromShape(Shape=shape,LinearDeflection=0.05,AngularDeflection=0.1,Relative=False);assert mesh.isSolid()
mesh.write(str(ROOT/'print/管托.stl'))
for sk in d.Objects:
 if sk.TypeId=='Sketcher::SketchObject':sk.Placement=A.Placement(V(0,0,0),A.Rotation(V(1,0,0),90))
d.recompute()
assert f.Shape.isValid() and len(f.Shape.Solids)==1
assert abs(f.Shape.Volume-vol)<1e-4
Part.export([f],str(ROOT/'models/管托.step'))
for o in d.Objects:o.Visibility=False
f.Visibility=True;f.ViewObject.ShapeColor=(0.78,0.83,0.88);f.ViewObject.LineColor=(0.15,0.19,0.23)
Gui.Selection.clearSelection()
d.recompute();d.saveAs(str(ROOT/'models/床头管托.FCStd'))

(ROOT/'reports/check.json').write_text(json.dumps({'valid':f.Shape.isValid(),'solids':len(f.Shape.Solids),'volume_mm3':vol,'bottom_wall_mm':float(p.BottomWall),'cradle_wall_mm':float(p.Wall),'flattening_removed_volume_mm3':d.EntryRound.Shape.cut(flat_clip.Shape).Volume,'blade_mm':float(p.Blade),'gap_mm':float(p.Gap),'nominal_fit_clearance_mm':fit_clearance,'parameter_test':True,'layer_test':True,'print_size_mm':[shape.BoundBox.XLength,shape.BoundBox.YLength,shape.BoundBox.ZLength]},indent=2))
print('BUILD_OK',ROOT)
exec(compile((ROOT/'scripts/final_view.py').read_text(),str(ROOT/'scripts/final_view.py'),'exec'))
