// Run from any directory with gmsh -0 and absolute input/output paths.
SetFactory("OpenCASCADE");
original() = ShapeFromFile(input);
leftBox = newv;
Box(leftBox) = {-25,-30,-1,25,60,31};
left() = BooleanIntersection{ Volume{original()}; }{ Volume{leftBox}; Delete; };
right() = BooleanDifference{ Volume{original()}; Delete; }{ Volume{left()}; };
Translate {-10,0,0} { Volume{left()}; }

// Insert the material webs of the stepped-slot cross section.
webs() = {};
For level In {0:1}
  radius = 2.75 + 2.25*level;
  z = 4.3*level;
  height = 4.3 + 1.4*level;
  starts() = {-27.5, -17.5+radius, 17.5+radius};
  ends() = {-17.5-radius, 17.5-radius, 27.5};
  For k In {0:2}
    v = newv;
    Box(v) = {-10,starts(k),z,10,ends(k)-starts(k),height};
    webs() += {v};
  EndFor
EndFor
result() = BooleanUnion{ Volume{right()}; Delete; }{ Volume{left(),webs()}; Delete; };
If (#result() != 1)
  Error("Expected a single fused solid");
EndIf
Save Str(output);
