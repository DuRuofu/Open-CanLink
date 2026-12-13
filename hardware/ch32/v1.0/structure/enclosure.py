"""Run with FreeCAD's Python or from its console via runpy.run_path."""
import os,sys,math
from pathlib import Path
sys.path.insert(0,'/Applications/FreeCAD.app/Contents/Resources/lib')
import FreeCAD as App, Part, MeshPart
from FreeCAD import Vector as V
root=Path(__file__).resolve().parent
name='open-can-link-ch32v203-v1.0'
xy_loss=0.003  # fractional XY shrinkage, set to 0 if compensated in slicer
z_loss=0.0
hook=0.46      # effective undercut (mm)
gap=0.32       # tongue running clearance
roof=11.4
top=13.4
split=4.2
floor=-2.65
bottom=-4.65
outer=13.65
seat=12.05
def box(x,X,y,Y,z,Z):
    return Part.makeBox(X-x,Y-y,Z-z,V(x,y,z))
def cyl(x,y,r,z,Z):
    return Part.makeCylinder(r,Z-z,V(x,y,z))
def rounded(z,Z,end):
    b=box(-2.25,52.7,-outer,outer,z,Z)
    b=b.makeFillet(2.65,[e for e in b.Edges if e.BoundBox.ZLength>1])
    return b.makeFillet(.8,[e for e in b.Edges if abs(e.CenterOfMass.z-end)<.001])
def side(x,w,side,points):
    p=[V(x-w/2,side*y,z) for y,z in points]
    return Part.Face(Part.makePolygon(p+[p[0]])).extrude(V(w,0,0))
# Shell halves, open toward the parting line. Keep connector mouths open
# at the seam so they print without a bridge across either end.
base=rounded(bottom,split,bottom).cut(box(-.45,50.9,-10.6,10.6,floor,6))
lid=rounded(split,top,top).cut(box(-.45,50.9,-10.6,10.6,3,roof))
base=base.cut(box(-4,2,-6.48,6.48,-2.14,6))
base=base.cut(box(49,54,-10.65,10.65,1.15,6))
lid=lid.cut(box(49,54,-10.65,10.65,3,roof))
for s in (-1,1):
    y=s*7.5
    base=base.fuse(cyl(38,y,1.94,floor-.1,0))
    base=base.fuse(cyl(38,y,.77,-.1,1.05)).fuse(Part.makeCone(.77,.52,.32,V(38,y,1.05)))
    lid=lid.fuse(cyl(38,y,1.82,1.93,roof+.1))
    # USB end: support the board underside, limit upward motion at the header
    base=base.fuse(cyl(6.98,4.9*s,1.04,floor-.1,0))
    lid=lid.fuse(box(6,14,*sorted((6.6*s,9.4*s)),10.64,roof+.1))
    for x in (10,36.8):
        # outer relief and latch window
        def slot(w,d,z,Z):
            return box(x-w/2,x+w/2,*sorted((s*d,s*15)),z,Z)
        base=base.cut(slot(6.9,seat,-2.95,6))
        base=base.cut(slot(6.75,9.9,-2.05,.75))
        lid=lid.cut(slot(6.9,10,3,roof))
        # narrow flexible beam, tapered detent and accessible free edge
        a=seat+gap
        b=seat-hook
        tongue=side(x,5.9,s,[(a,roof+.3),(a,.79),(b,.05),(b,-.53),
            (a,-1.53),(a,-1.92),(outer,-1.92),(outer,roof+.3)])
        lid=lid.fuse(tongue)
        # shallow grip ribs on the free end
        for z in (-1.28,-.32):
            lid=lid.fuse(side(x,5.3,s,[(outer-.1,z-.46),(outer+.35,z),(outer-.1,z+.46)]))
# access ports: LED, KEY and RESET
for x,y,r in [(21.46,7.37,2.15),(19.43,-8,1.65),(29.08,-8,1.65)]:
    lid=lid.cut(cyl(x,y,r,11,14)).cut(Part.makeCone(r,r+.55,.56,V(x,y,top-.55)))
# recessed CAN lettering in a simple stroke alphabet
letters={'C':[(2.7,4),(0,4),(0,0),(2.7,0)],'A':[(0,0),(1.45,4),(2.9,0)],
         'N':[(0,0),(0,4),(2.8,0),(2.8,4)]}
def stroke(p,q):
    x,y=p; u,v=q
    bar=box(0,math.hypot(u-x,v-y),-.38,.38,top-.48,top+.2)
    bar.rotate(V(),V(0,0,1),math.degrees(math.atan2(v-y,u-x)))
    bar.translate(V(x,y,0))
    return bar.fuse(cyl(x,y,.38,top-.48,top+.2)).fuse(cyl(u,v,.38,top-.48,top+.2))
for i,k in enumerate('CAN'):
    pts=[(19.35+4.4*i+x,y-2) for x,y in letters[k]]
    for p,q in zip(pts,pts[1:]): lid=lid.cut(stroke(p,q))
lid=lid.cut(stroke((24.26,-.62),(26.14,-.62)))
doc=App.newDocument('CanLinkV1')
parts=[]
for label,shape in [('Base',base),('Lid',lid)]:
    shape=shape.removeSplitter()
    assert shape.isValid() and len(shape.Solids)==1,label
    obj=doc.addObject('Part::Feature',label)
    obj.Shape=shape
    if App.GuiUp: obj.ViewObject.ShapeColor=(.21,.29,.35) if label=='Base' else (.78,.84,.87)
    parts.append(shape)
    print(label,shape.BoundBox,shape.Volume,flush=True)
    printshape=shape.copy()
    if label=='Lid': printshape.rotate(V(),V(1,0,0),180)
    printshape.translate(V(0,0,-printshape.BoundBox.ZMin))
    mesh=MeshPart.meshFromShape(Shape=printshape,LinearDeflection=.03,AngularDeflection=.12,Relative=False)
    m=App.Matrix()
    m.A11=m.A22=1/(1-xy_loss)
    m.A33=1/(1-z_loss)
    mesh.transform(m)
    assert mesh.isSolid(),label
    mesh.write(str(root/(label.lower()+'.stl')))
doc.recompute()
doc.saveAs(str(root/'enclosure.FCStd'))
Part.makeCompound(parts).exportStep(str(root/'enclosure.step'))
board=Part.read(str(root/(name+'.step')))
for label,a,b in [('seam',parts[0],parts[1]),('base/PCB',parts[0],board),('lid/PCB',parts[1],board)]:
    vol=a.common(b).Volume
    print(label,'intersection mm3',vol,flush=True)
    assert abs(vol)<.001,label
