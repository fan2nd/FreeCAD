from pathlib import Path
import FreeCAD as A, FreeCADGui as Gui
ROOT=Path(__file__).resolve().parents[1]
d=A.getDocument('BedTube');A.setActiveDocument(d.Name)
for o in d.Objects:o.Visibility=False
d.Holder.Visibility=True
Gui.Selection.clearSelection()
v=Gui.activeDocument().activeView()
v.setCameraOrientation(A.Rotation(A.Vector(1,0,0),90).Q)
v.fitAll()
Gui.updateGui()
v.saveImage(str(ROOT/'previews/侧面.png'),1000,1000,'White')
v.setCameraOrientation(A.Rotation(A.Vector(0,0,1),30).multiply(A.Rotation(A.Vector(1,0,0),65)).Q)
v.fitAll()
Gui.updateGui()
d.recompute();d.save()
v.saveImage(str(ROOT/'previews/管托.png'),1200,1000,'White')
print('VIEW_OK')
