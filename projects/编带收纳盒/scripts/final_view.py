from pathlib import Path
import FreeCAD as A, FreeCADGui as Gui
ROOT=Path(__file__).resolve().parents[1]
d=A.getDocument('TapeBox');A.setActiveDocument(d.Name)
for o in d.Objects:o.Visibility=False
d.Box.Visibility=True;d.Lid.Visibility=True
Gui.Selection.clearSelection();v=Gui.activeDocument().activeView()
v.viewAxonometric();v.fitAll();Gui.updateGui()
v.saveImage(str(ROOT/'previews/装配.png'),1200,900,'White')
# Alternate inspection image only; restore closed assembly before saving.
d.Lid.Visibility=False;v.fitAll();Gui.updateGui()
v.saveImage(str(ROOT/'previews/收纳槽.png'),1200,900,'White')
d.Lid.Visibility=True;v.fitAll();Gui.Selection.clearSelection();Gui.updateGui()
d.recompute();d.saveAs(str(ROOT/'models/编带收纳盒.FCStd'))
