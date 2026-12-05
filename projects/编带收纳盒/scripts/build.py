from pathlib import Path
import json, math
import FreeCAD as A, Part, Sketcher, MeshPart
ROOT=Path(__file__).resolve().parents[1]
for n in ('models','print','previews','reports'): (ROOT/n).mkdir(exist_ok=True)
if 'TapeBox' in A.listDocuments(): A.closeDocument('TapeBox')
d=A.newDocument('TapeBox'); d.Label='编带收纳盒'
p=d.addObject('Spreadsheet::Sheet','Params'); p.Label='参数'
rows=[
('编带宽度',8,'TapeWidth','mm','设计初值；决定竖直收纳高度'),
('编带总厚',2,'TapeThickness','mm','含元件口袋的最大总厚；决定估算卷径'),
('收纳长度',500,'TapeLength','mm','设计初值；容量估算，不是实测保证'),
('卷绕内径',20,'CoreDiameter','mm','中心柱直径；最小弯曲半径需按编带实物确认'),
('圈间余量',0.3,'TurnGap','mm','设计假设；每圈径向节距的附加余量'),
('外圈径向余量',2,'RadialClearance','mm','设计假设；补偿松卷及公式近似'),
('高度余量',0.8,'HeightClearance','mm','宽度方向总余量'),
('盒壁厚',1.6,'Wall','mm','圆腔至外壁最薄截面；0.4喷嘴名义4道'),
('盒底厚',1.6,'Floor','mm','8层'),
('盖顶厚',1.6,'LidTop','mm','8层'),
('套盖深度',4,'Overlap','mm','20层；取放式防尘盖，无锁扣'),
('套盖单侧间隙',0.3,'Fit','mm','XY配合设计值，待打印试装'),
('层高',0.2,'Layer','mm','首层相同；不使用可变层高'),
('卷绕节距','=B3+B6','Pitch','mm','总厚加圈间余量；非载带送料孔节距'),
('估算卷外径','=2*sqrt((B5/2)^2+B4*B15/pi)','RollDiameter','mm','环形面积近似；不保证实物容量'),
('腔净高','=ceil((B2+B8)/B14)*B14','Depth','mm','宽度加余量，向上补足整层'),
('盒外宽','=B16+2*B7+2*B9','OuterWidth','mm','圆腔外侧保留最小壁厚'),
('盒外长','=B18','OuterLength','mm','保持正方形'),
('盒总高','=B17+B10','Height','mm','推导'),
('盖外宽','=B18+2*(B13+B9)','LidWidth','mm','推导'),
('盖外长','=B21','LidLength','mm','保持正方形'),
('装配总高','=B20+B11','TotalHeight','mm','推导')]
for c,t in zip('ABCD',['参数','数值','单位','说明']): p.set(c+'1',t)
for r,(label,value,alias,unit,note) in enumerate(rows,2):
 for c,v in zip('ABCD',[label,str(value),unit,note]):p.set(c+str(r),v)
 p.setAlias('B'+str(r),alias)
p.set('A25','驱动方式');p.set('D25','数值与公式直接驱动草图、拉伸及套盖位置；修改后重算，并运行validate_export.py重新校验与导出。')
for c,w in [('A',145),('B',95),('C',60),('D',480)]:p.setColumnWidth(c,w)
p.setStyle('A1:D1','bold','add');d.recompute()
V=A.Vector
# Fully constrained centered rectangles; no external topology/face indexing.
def rectangle(name,label,wx,hy,z):
 s=d.addObject('Sketcher::SketchObject',name);s.Label=label
 w,h=10.,6.
 pts=[(-w/2,-h/2),(w/2,-h/2),(w/2,h/2),(-w/2,h/2)]
 for i in range(4):s.addGeometry(Part.LineSegment(V(*pts[i],0),V(*pts[(i+1)%4],0)),False)
 for i in range(4):
  s.addConstraint(Sketcher.Constraint('Coincident',i,2,(i+1)%4,1))
  s.addConstraint(Sketcher.Constraint('Horizontal' if i%2==0 else 'Vertical',i))
 for con,ex in [(Sketcher.Constraint('Distance',0,w),wx),(Sketcher.Constraint('Distance',1,h),hy),(Sketcher.Constraint('DistanceX',0,1,-w/2),'-('+wx+')/2'),(Sketcher.Constraint('DistanceY',0,1,-h/2),'-('+hy+')/2')]:
  idx=s.addConstraint(con);s.setExpression('Constraints[%d]'%idx,'('+ex+') * 1 mm')
 s.setExpression('Placement.Base.z','('+z+') * 1 mm');d.recompute();return s
def extrude(name,label,s,height):
 f=d.addObject('Part::Extrusion',name);f.Label=label;f.Base=s;f.DirMode='Normal';f.Solid=True;f.setExpression('LengthFwd','('+height+') * 1 mm');d.recompute();return f
def cut(name,label,base,tool):
 f=d.addObject('Part::Cut',name);f.Label=label;f.Base=base;f.Tool=tool;f.Refine=True;d.recompute();return f
blank=extrude('Blank','盒坯',rectangle('BoxOutline','盒外形','Params.OuterWidth','Params.OuterLength','0'),'Params.Height')
ring=d.addObject('Sketcher::SketchObject','SlotOutline');ring.Label='卷带腔'
for radius,ex in [(20,'Params.RollDiameter / 2 + Params.RadialClearance'),(10,'Params.CoreDiameter / 2')]:
 i=ring.addGeometry(Part.Circle(V(0,0,0),V(0,0,1),radius),False)
 ring.addConstraint(Sketcher.Constraint('Coincident',i,3,-1,1))
 c=ring.addConstraint(Sketcher.Constraint('Radius',i,radius));ring.setExpression('Constraints[%d]'%c,'('+ex+') * 1 mm')
ring.setExpression('Placement.Base.z','Params.Floor * 1 mm')
void=extrude('Cavity','卷带腔切除体',ring,'Params.Depth + 1')
box=cut('Box','盒体',blank,void)
lidblank=extrude('LidBlank','盖坯',rectangle('LidOutline','盖外形','Params.LidWidth','Params.LidLength','Params.Height - Params.Overlap'),'Params.Overlap + Params.LidTop')
lidvoid=extrude('LidCavity','盖切除体',rectangle('LidInner','盖内腔','Params.OuterWidth + 2*Params.Fit','Params.OuterLength + 2*Params.Fit','Params.Height - Params.Overlap - 1'),'Params.Overlap + 1')
lid=cut('Lid','上盖',lidblank,lidvoid)
box.ViewObject.ShapeColor=(0.24,0.53,0.64);lid.ViewObject.ShapeColor=(0.83,0.85,0.88)
for f in (box,lid):f.ViewObject.LineColor=(0.14,0.19,0.22)
# Exercise both requested driving dimensions, then restore delivered dimensions.
v0=box.Shape.Volume
for cell,value in [('B2','12'),('B3','3.1')]:
 old=p.getContents(cell);p.set(cell,value);d.recompute()
 assert box.Shape.isValid() and lid.Shape.isValid() and abs(box.Shape.Volume-v0)>1
 if cell=='B2':assert abs(box.Shape.BoundBox.ZLength-14.4)<1e-6
 if cell=='B3':assert float(p.RollDiameter)>50
 assert box.Shape.common(lid.Shape).Volume<1e-6
 p.set(cell,old);d.recompute()
assert abs(box.Shape.Volume-v0)<1e-6
exec(compile((ROOT/'scripts/validate_export.py').read_text(),str(ROOT/'scripts/validate_export.py'),'exec'))
if A.GuiUp:
 exec(compile((ROOT/'scripts/final_view.py').read_text(),str(ROOT/'scripts/final_view.py'),'exec'))
else:d.saveAs(str(ROOT/'models/编带收纳盒.FCStd'))
print('BUILD_OK',ROOT)
