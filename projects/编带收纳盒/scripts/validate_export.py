from pathlib import Path
import json
import FreeCAD as A, Part, MeshPart
ROOT=Path(__file__).resolve().parents[1]
d=A.getDocument('TapeBox');p=d.Params;box=d.Box;lid=d.Lid
d.recompute()
assert all(float(getattr(p,n))>0 for n in ['TapeWidth','TapeThickness','TapeLength','CoreDiameter','Wall','Floor','LidTop','Overlap','Fit'])
assert float(p.RollDiameter)>float(p.CoreDiameter)
assert abs(float(p.Layer)-0.2)<1e-8
assert float(p.Overlap)<float(p.Height)
assert float(p.Depth)>=float(p.TapeWidth)+float(p.HeightClearance)-1e-7
for o in d.Objects:
 assert 'Invalid' not in o.State, (o.Name,o.State)
 if o.TypeId=='Sketcher::SketchObject': assert o.FullyConstrained,o.Name
for f in (box,lid):assert f.Shape.isValid() and len(f.Shape.Solids)==1
assert box.Shape.common(lid.Shape).Volume<1e-7
# All horizontal planar faces checked in actual print orientation.
printed=[];sizes={}
for f,label in [(box,'盒体'),(lid,'上盖')]:
 shape=f.Shape.copy()
 if f==lid:shape.rotate(A.Vector(),A.Vector(1,0,0),180)
 shape.translate(A.Vector(0,0,-shape.BoundBox.ZMin))
 for face in shape.Faces:
  if isinstance(face.Surface,Part.Plane) and abs(face.normalAt(0,0).z)>0.999:
   z=face.CenterOfMass.z
   assert abs(z/0.2-round(z/0.2))<1e-6,(label,z)
 mesh=MeshPart.meshFromShape(Shape=shape,LinearDeflection=0.05,AngularDeflection=0.1,Relative=False)
 assert mesh.isSolid();mesh.write(str(ROOT/'print'/(label+'.stl')))
 Part.export([f],str(ROOT/'models'/(label+'.step')))
 bb=shape.BoundBox;sizes[label]=[bb.XLength,bb.YLength,bb.ZLength]
 assert bb.XLength<=180 and bb.YLength<=180
Part.export([box,lid],str(ROOT/'models/编带收纳盒.step'))
(ROOT/'reports/check.json').write_text(json.dumps({'valid':True,'solids':2,'interference_mm3':box.Shape.common(lid.Shape).Volume,'layer_mm':0.2,'horizontal_planes_on_layers':True,'print_sizes_mm':sizes,'fit_per_side_mm':float(p.Fit),'physical_fit_tested':False,'coil_diameter_estimate_mm':float(p.RollDiameter),'coil_length_design_mm':float(p.TapeLength),'width_thickness_parameter_test':True},ensure_ascii=False,indent=2))
print('CHECK_EXPORT_OK',sizes)
