"""Open-CanLink USB V2.0. Run with FreeCAD Python. Coordinates in mm."""
import math
import sys
import tempfile
from pathlib import Path
sys.path.insert(0, '/Applications/FreeCAD.app/Contents/Resources/lib')
import FreeCAD as App
import Part
import MeshPart
from FreeCAD import Vector as V

root = Path(__file__).resolve().parent
board = Part.read(str(root/'open-can-link-ch32v203-v2.0.step'))
# PCB underside Z=0, USB faces -X. Same nominal contraction as V1 Rev C.
xy_loss = .003
bottom, floor, seam, roof, top = -3.76, -2.92, 1.95, 11.76, 12.90
front, tail = -1.42, 67.50
inside, rail, fit, bite = 16.22, 17.24, .13, .36
lip, outside = rail+fit, 18.42
switches = (32.893, 51.689)
leds = ((4.064,24.003),(8.151,24.585),(11.897,24.585))
window = .32

def box(x,X,y,Y,z,Z):
    return Part.makeBox(X-x,Y-y,Z-z,V(x,y,z))

def pin(x,y,r,z,Z):
    return Part.makeCylinder(r,Z-z,V(x,y,z))

def shell(z,Z,end):
    block = box(front,tail,16-outside,16+outside,z,Z)
    block = block.makeFillet(4.05,[e for e in block.Edges if e.BoundBox.ZLength>1])
    return block.makeFillet(1.06,[e for e in block.Edges if abs(e.CenterOfMass.z-end)<.001])

def strip(x,X,s,profile):
    pts = [V(x,16+s*y,z) for y,z in profile]
    return Part.Face(Part.makePolygon(pts+[pts[0]])).extrude(V(X-x,0,0))

def span(s,y,Y):
    return sorted((16+s*y,16+s*Y))

def cavity(width,z,Z):
    p = box(-.32,65.32,16-width,16+width,z,Z)
    return p.makeFillet(2.98,[e for e in p.Edges if e.BoundBox.ZLength > 1])

base = shell(bottom,seam,bottom).cut(cavity(inside,floor,6))
lid = shell(seam,top,top).cut(cavity(lip,1,roof))
# USB overmould recess. Fixed header projects past the closed tail bezel.
# Sink the cable moulding into the front. The metal nose stands proud
# of the recessed face by 0.18 mm. Round only the upper corners so the
# cover can descend over the entire socket width without spreading.
def usb_round(x,X,w,z,Z,r,upper=False):
    p = box(x,X,16-w,16+w,z,Z)
    return p.makeFillet(r,[e for e in p.Edges if e.BoundBox.XLength>1
                           and (not upper or e.CenterOfMass.z>Z-.01)])

recess=usb_round(-4,-.76,6.88,-.96,7.32,1.7)
usb=usb_round(-4,1.6,4.82,1.26,5.12,1.49,True)
base=base.fuse(box(-1.14,-.145,8,24,-1.6,seam)).cut(recess).cut(usb)
lid=lid.fuse(box(-1.14,.76,8,24,seam,8.1)).cut(recess).cut(usb)
# Additional clearance above the isolated supply and the BOOT jumper.
lid=lid.cut(box(31.7,44.5,23.45,30.55,11.4,12.06))
lid=lid.cut(box(18.95,25,1.45,5.15,11.4,12.06))
base = base.cut(box(64,70,6.85,25.15,1.05,4))
lid = lid.cut(box(63,70,7.12,24.88,0,10.43))

# Four small seats. One datum, one diamond pin and two loose guides.
for x in (3,62):
    for y in (3,29):
        base = base.fuse(pin(x,y,2.02,floor-.05,0))
        r = .95 if y==3 else .76
        post = pin(x,y,r,-.08,1.06).fuse(Part.makeCone(r,.53,.4,V(x,y,1.06)))
        if x==62 and y==3:
            post = post.common(box(x-.61,x+.61,y-2,y+2,-1,2))
        base = base.fuse(post)
        lid = lid.fuse(pin(x,y,1.85,1.79,roof+.05))

clips = []
for side in (-1,1):
    for x in (14,27,46,54):
        base = base.fuse(box(x-1.5,x+1.5,*span(side,15.18,16.45),floor-.05,0))
    # Keep a continuous exterior wall behind the PCB catches.
    for x in (9,59.0 if side<0 else 57.8):
        base = base.cut(box(x-2.45,x+2.45,*span(side,15.3,17.63),floor,5))
        clip = strip(x-2,x+2,side,[(16.24,floor-.06),(16.24,1.49),
            (15.68,1.84),(15.68,2.27),(16.38,3.08),(17.06,3.08),
            (17.06,floor+.6),(17.46,floor+.11),(17.46,floor-.06)])
        clips.append((side,clip))
        base = base.fuse(clip)
    # Rails are interrupted at the four PCB springs and the side controls.
    runs = [(4.6,6.42,()),(11.58,55.22,(17,49)),(60.38,61.5,())]
    if side<0:
        runs = [(4.6,6.42,()),(11.58,27.35,(17,)),(38.42,46.16,(42.3,)),(61.58,62.50,())]
    for a,b,centres in runs:
        guide = strip(a,b,side,[(inside,1.84),(rail,1.84),(rail,4.19),
                                (rail-.38,4.58),(inside,4.58)])
        for x in centres:
            guide = guide.cut(strip(x-3.55,x+3.55,side,[(rail+.2,2.04),
                (rail-.53,2.77),(rail-.53,3.25),(rail+.2,3.52)]))
            lid = lid.fuse(strip(x-3.22,x+3.22,side,[(lip+.08,2.10),
                (rail-bite,2.84),(rail-bite,3.22),(lip+.08,3.44)]))
        base = base.fuse(guide)
    # Closed ends constrain longitudinal play.
    end = 62.58 if side<0 else 61.58
    for a,b in ((3.3,4.52),(end,end+.75)):
        lid = lid.fuse(box(a,b,*span(side,16.36,lip+.17),seam,roof+.1))
    base = base.cut(strip(21,27,side,[(outside+.2,.74),(outside-.85,1.55),
                                      (outside-.85,2.25),(outside+.2,2.25)]))
# Finger scallops intercept the seam. Levers sweep along X in either position.
for x in switches:
    relief = strip(x-5.20,x+4.64,-1,[(19.2,-1.75),(16.31,1.18),
                                      (16.31,4.5),(19.2,7.43)])
    base = base.cut(relief)
    lid = lid.cut(relief)
    lid = lid.cut(box(x-2.36,x+2.36,-4,.12,1,3.97))

# Separate light wells stop light from spilling into the adjacent indicator.
for x,y in leds:
    lid = lid.fuse(pin(x,y,2.10,2.86,roof+.05))
    lid = lid.cut(pin(x,y,1.27,2.5,top-window))

# Stroke lettering. All details are recessed in the print bed face.
letters = {
    'C':['40000444'], 'A':['042044','1333'],
    'N':['04004440'], 'L':['000444'], 'I':['2024'], 'K':['0004','400244'],
    'H':['0004','4044','0242'], 'G':['400004444222'],
    'S':['400002424404'], 'R':['0400404202','2244'], 'T':['0040','2024'],
    'M':['0400224044'], 'O':['0040440400'], 'D':['04003041433404'],
    'E':['40000444','0232'], '1':['112024'], '2':['004042020444'],
    '0':['0040440400']
}
def mark(text,cx,cy,h,angle=0):
    global lid
    w=h*.67
    pitch=w+h*.46
    def xy(x,y):
        u=(i-(len(text)-1)*.5)*pitch+(x-2)*w/4
        v=(2-y)*h/4
        return (cx-v,cy+u) if angle else (cx+u,cy+v)
    r=.108*h if h<3 else .35
    for i,key in enumerate(text):
        for path in letters[key]:
            pts=[xy(int(x),int(y)) for x,y in zip(path[::2],path[1::2])]
            for (x,y),(X,Y) in zip(pts,pts[1:]):
                cut=box(-.045,math.hypot(X-x,Y-y)+.045,-r,r,top-.42,top+.1)
                cut.rotate(V(),V(0,0,1),math.degrees(math.atan2(Y-y,X-x)))
                cut.translate(V(x,y,0))
                lid=lid.cut(cut)
mark('CANLINK',32.6,16,4.1)
for (x,y),key in zip(leds,'SRT'):
    mark(key,x,20.6,1.95)
for y,key in zip((10.92,16,21.08),'LHG'):
    mark(key,63.6,y,2.9,90)
mark('MODE',switches[0],1.85,2.25)
mark('120R',switches[1],1.85,2.25)
diffuser=lid.removeSplitter()
for x,y in leds:
    lid=lid.cut(pin(x,y,1.27,roof-.2,top+.2))
    lid=lid.cut(Part.makeCone(1.27,1.60,.35,V(x,y,top-.34)))
base,lid=base.removeSplitter(),lid.removeSplitter()
checks=[('board',board),('USB plug',box(-18,-.94,9.95,22.05,-.12,6.48)),
        ('CAN plug',box(67.53,82,5,27,-2,13)),
        ('jumper',box(19.1,24.85,1.65,4.95,1.61,11.9))]
for x in switches:
    checks.append(('travel',box(x-2.02,x+2.02,-2,.45,2.16,3.20)))
for name,shape in [('base',base),('lid',lid),('diffuser',diffuser)]:
    print(name,shape.isValid(),len(shape.Solids),round(shape.Volume),flush=True)
    assert shape.isValid() and len(shape.Solids)==1
    for tag,ref in checks:
        vol=shape.common(ref).Volume
        assert abs(vol)<.0001,(name,tag,vol)
    if name!='base':
        assert abs(base.common(shape).Volume)<.0001
for x,y in leds:
    assert diffuser.isInside(V(x,y,top-.31),1e-6,False)
    assert not lid.isInside(V(x,y,top-.15),1e-6,False)


# Insertion and retention. Offset the free part of each web, conservatively
# modelling outward deflection as a translation above the spring root.
def moved(shape,x=0,y=0,z=0):
    result=shape.copy()
    result.translate(V(x,y,z))
    return result

fixed=base
for side,clip in clips:
    fixed=fixed.cut(clip.common(box(0,65,-4,36,floor,5)))
for side,clip in clips:
    spring=clip.common(box(0,65,-4,36,floor+.65,5))
    bent=moved(spring,y=side*.41)
    assert abs(bent.common(fixed).Volume)<.0001
    assert clip.common(moved(board,z=.4)).Volume>.01
    fixed=fixed.fuse(bent)
for z in (0,.6,1.6,2.9,4.5,6.5):
    overlap=fixed.common(moved(board,z=z)).Volume
    assert abs(overlap)<.0001,(z,overlap)
for direction in (-1,1):
    for x,y,z,free in ((.055,0,0,True),(.1,0,0,False),
                       (0,.08,0,True),(0,.16,0,False)):
        vol=base.common(moved(lid,direction*x,direction*y,z)).Volume
        assert (abs(vol)<.0001)==free,(x,y,z,vol)
for lift,free in ((.04,True),(.16,False)):
    vol=base.common(moved(lid,z=lift)).Volume
    assert (abs(vol)<.0001)==free,(lift,vol)
print('Insertion, retention and seam stops checked',flush=True)

doc=App.newDocument("CanLinkUSB2")
with tempfile.TemporaryDirectory(dir=root) as tmp:
    out=Path(tmp)
    for label,shape in [('Base',base),('Lid',lid),('Lid_diffuser',diffuser)]:
        if label!='Lid_diffuser':
            obj=doc.addObject('Part::Feature',label)
            obj.Shape=shape
        part=shape.copy()
        if label!='Base':
            part.rotate(V(),V(1,0,0),180)
        part.translate(V(0,0,-part.BoundBox.ZMin))
        mesh=MeshPart.meshFromShape(Shape=part,LinearDeflection=.02,
                                    AngularDeflection=.12,Relative=False)
        m=App.Matrix()
        m.A11=m.A22=1/(1-xy_loss)
        mesh.transform(m)
        assert mesh.isSolid(),label
        mesh.write(str(out/(label.lower()+'.stl')))
    doc.recompute()
    doc.saveAs(str(out/'enclosure.FCStd'))
    Part.makeCompound([base,lid]).exportStep(str(out/'enclosure.step'))
    diffuser.exportStep(str(out/'lid_diffuser.step'))
    for model in out.glob('*.step'):
        model.write_bytes(b'\n'.join(l.rstrip() for l in model.read_bytes().split(b'\n')))
    for f in out.iterdir():
        f.replace(root/f.name)
print('Export complete',flush=True)
