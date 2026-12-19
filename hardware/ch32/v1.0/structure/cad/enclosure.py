"""CH32 V1.0 case, revision C. Run with FreeCAD's Python or runpy.run_path."""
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
print_dir = root.parent / 'print'
print_dir.mkdir(exist_ok=True)
board = Part.read(str(root / 'open-can-link-ch32v203-v1.0.step'))
# STEP coordinates in mm. X increases from USB toward CN2, PCB underside Z = 0.
xy_loss = .003
fit = .12                  # retain the proven side clearance
end_gap = .04              # longitudinal clearance at each end stop
post_radius = .96          # 1.92 mm across the 2 mm PCB holes
bite = .39                 # radial engagement of four internal snap ribs
socket_top = 9.10          # 0.30 above the fixed socket
socket_half_width = 10.21  # 0.285 each side
front, tail = -1.9, 50.50
bottom, floor, seam = -3.2, -2.2, 2.0
roof, top = 10.4, 11.6
inner, rail, outer = 10.36, 11.50, 12.82
lip = rail + fit
first, last = 3.5, 44.0
assert 0 < fit < .24 and .30 <= bite <= .43


def box(x, X, y, Y, z, Z):
    return Part.makeBox(X-x, Y-y, Z-z, V(x,y,z))


def pin(x,y,r,z,Z):
    return Part.makeCylinder(r, Z-z, V(x,y,z))


def shell(z,Z,end):
    block = box(front,tail,-outer,outer,z,Z)
    block = block.makeFillet(1.85,[e for e in block.Edges if e.BoundBox.ZLength > 1])
    return block.makeFillet(.58,[e for e in block.Edges if abs(e.CenterOfMass.z-end)<.001])


def strip(x,X,s,profile):
    pts = [V(x,s*y,z) for y,z in profile]
    return Part.Face(Part.makePolygon(pts+[pts[0]])).extrude(V(X-x,0,0))


# Enclose the full PCB and CN2. The removable plug shoulder sits outside.
base = shell(bottom,seam,bottom).cut(box(-.32,55,-inner,inner,floor,5))
lid = shell(seam,top,top).cut(box(-.32,55,-lip,lip,1,roof))
base = base.cut(box(-3,1,-6.34,6.34,-2.03,6))
lid = lid.cut(box(-3,1,-6.34,6.34,1,3.95))
roots = [e for e in lid.Edges if e.BoundBox.XLength > 40
         and abs(e.CenterOfMass.z-roof)<.001 and abs(abs(e.CenterOfMass.y)-lip)<.001]
assert len(roots) == 2
lid = lid.makeFillet(.9,roots)

clips = []
for s in (-1,1):
    # One round and one relieved locator accommodate pitch error.
    y = 7.5*s
    base = base.fuse(pin(38,y,1.93,floor-.1,0))
    post = pin(38,y,post_radius,-.1,1.10)
    post = post.fuse(Part.makeCone(post_radius,.60,.37,V(38,y,1.10)))
    if s < 0:
        post = post.common(box(36,40,y-.65,y+.65,-1,2))
    base = base.fuse(post)
    lid = lid.fuse(pin(38,y,1.8,1.79,roof+.1))
    base = base.fuse(pin(6.98,4.9*s,1.04,floor-.1,0))

    # Closed-end lap joint. Ends arrest longitudinal motion independently of snaps.
    guide = strip(first,last,s,[(inner,1.88),(rail,1.88),(rail,4.24),
                                 (rail-.36,4.6),(inner,4.6)])
    # Entry chamfers ease alignment. Parallel lands control fore/aft play.
    for x,X,sign in ((.06,first-end_gap,1),(tail-.85,last+end_gap,-1)):
        y0,y1 = sorted((s*inner,s*(lip+.25)))
        pts = [V(a,y0,z) for a,z in ((x,seam),(X-sign*.32,seam),
               (X,seam+.42),(X,roof+.1),(x,roof+.1))]
        stop = Part.Face(Part.makePolygon(pts+[pts[0]])).extrude(V(0,y1-y0,0))
        lid = lid.fuse(stop)

    # A long entry ramp and shallow retaining shoulder make the joint
    # easier to close than to pull straight apart.
    for x in (15.7,31.9):
        guide = guide.cut(strip(x-3.65,x+3.65,s,[(rail+.2,2.04),(rail-.53,2.77),
                          (rail-.53,3.25),(rail+.2,3.52)]))
        bead = strip(x-3.35,x+3.35,s,[(lip+.08,2.10),(rail-bite,2.84),
                       (rail-bite,3.22),(lip+.08,3.44)])
        lid = lid.fuse(bead)
    base = base.fuse(guide)
    # Blind fingernail notch at the seam. The inner guide closes the opening.
    base = base.cut(strip(20,26,s,[(outer+.2,.84),(outer-.85,1.55),
                                    (outer-.85,2.25),(outer+.2,2.25)]))

    # PCB edge rests beside the through-hole solder tails. A blind pocket
    # separates each short vertical spring from the uninterrupted outer wall.
    edge = 9.894 if s == 1 else 10.082
    for x in (9.0,38.5):
        rest_x = 12.8 if x < 20 else 35.1
        base = base.fuse(box(rest_x-1.25,rest_x+1.25,
                             *sorted((s*(edge-.74),s*10.6)),floor-.02,0))
        pocket = box(x-2.53,x+2.53,*sorted((s*9.25,s*11.93)),floor,5)
        base = base.cut(pocket)
        # A 0.84 mm web (two 0.42 lines) with a reinforced root. Clearance
        # behind it allows the hook to move outward without bending the shell.
        face = edge+.24
        tip = edge-.29
        clip = strip(x-2.05,x+2.05,s,[
            (face,floor-.05),(face,1.48),(tip,1.84),(tip,2.24),
            (face+.14,3.02),(face+.84,3.02),(face+.84,floor+.47),
            (face+1.21,floor+.06),(face+1.21,floor-.05)])
        clips.append((s,clip))
        base = base.fuse(clip)

# Lower support behind the mating plane; the plug lip can slide under the PCB.
base = base.fuse(box(46.0,48.0,-10.4,10.4,floor-.05,-.23))
# Open just the last 2.4 mm inside the housing. Keep the continuous floor and roof.
mouth = box(48.10,52,-10.95,10.95,-2.46,10.26)
base = base.cut(mouth)
lid = lid.cut(mouth)
# A three-sided inner bezel closes the void over the fixed CN2. End the
# close fit just behind the mating plane. Keep the under-board plug relief.
def rim_section(x,w,h):
    v = [V(x,y,z) for y,z in ((-w,1),(w,1),(w,h),(-w,h))]
    return Part.makePolygon(v+[v[0]])

rim = box(44.8,tail-.6,-11.8,11.8,seam,roof+.1)
rim = rim.cut(box(44,51,-socket_half_width,socket_half_width,1,socket_top))
# Preserve the external corner radii and the original outside dimensions.
rim = rim.common(shell(seam,top,top))
lid = lid.fuse(rim)
flare = Part.makeLoft([rim_section(49.45,socket_half_width,socket_top),
                       rim_section(50.6,11.36,10.25)],True,True)
lid = lid.cut(flare)
# The label face is printed flat. No raised detail on the first layer.
led_x, led_y = 21.46, 7.37
window = .32   # optional two 0.16 mm layers, exterior face on the bed


def engrave(shape, paths, transform, radius):
    for path in paths:
        pts = [transform(*p) for p in path]
        for a,b in zip(pts,pts[1:]):
            dx,dy = b[0]-a[0],b[1]-a[1]
            tool = box(0,math.hypot(dx,dy),-radius,radius,top-.4,top+.1)
            tool.rotate(V(),V(0,0,1),math.degrees(math.atan2(dy,dx)))
            tool.translate(V(*a,0))
            shape = shape.cut(tool)
        for x,y in pts:
            shape = shape.cut(pin(x,y,radius,top-.4,top+.1))
    return shape


# View from the plug, USB pointing away. CN2 pads 1..5 run from Y=-7.62 to +7.62.
glyphs = {
    'L': [[(-1,1.6),(-1,-1.6),(1,-1.6)]],
    'H': [[(-1,1.6),(-1,-1.6)],[(1,1.6),(1,-1.6)],[(-1,0),(1,0)]],
    '3': [[(-1,1.6),(.65,1.6),(1,1.25),(1,.35),(.65,0),
           (1,-.35),(1,-1.25),(.65,-1.6),(-1,-1.6)],[(-.54,0),(.65,0)]],
    '5': [[(1,1.6),(-1,1.6),(-1,0),(.67,0),(1,-.33),(1,-1.25),
           (.65,-1.6),(-1,-1.6)]],
    'G': [[(1,1.28),(.68,1.6),(-.6,1.6),(-1,1.2),(-1,-1.2),(-.6,-1.6),
           (.65,-1.6),(1,-1.25),(1,-.1),(.14,-.1)]],
}
for i,key in enumerate('LH35G'):
    lid = engrave(lid,glyphs[key],lambda u,v:(47.05-v,(i-2)*3.81+u),.34)
logo = [[(2.7,4),(0,4),(0,0),(2.7,0)],[(4.4,0),(5.85,4),(7.3,0)],
        [(4.9,1.38),(6.8,1.38)],[(8.8,0),(8.8,4),(11.6,0),(11.6,4)]]
lid = engrave(lid,logo,lambda u,v:(17.5+u,v-2),.38)
# Both variants have uninterrupted material over KEY and RESET.
diffuser = lid.cut(pin(led_x,led_y,2.35,roof-.2,top-window)).removeSplitter()
lid = lid.cut(pin(led_x,led_y,1.95,roof-.2,top+.2))
lid = lid.cut(Part.makeCone(1.95,2.30,.36,V(led_x,led_y,top-.35)))
base,lid = base.removeSplitter(),lid.removeSplitter()
assert diffuser.isValid() and len(diffuser.Solids)==1
assert abs(diffuser.common(board).Volume)+abs(diffuser.common(base).Volume)<.0001
for cover in (lid,diffuser):
    for x in (19.43,29.08):
        assert cover.isInside(V(x,-8,top-.25),1e-6,False)
assert not lid.isInside(V(led_x,led_y,top-.1),1e-6,False)
assert diffuser.isInside(V(led_x,led_y,top-.31),1e-6,False)
assert not diffuser.isInside(V(led_x,led_y,top-.33),1e-6,False)
# Check all original components plus additional keep-outs absent from the STEP.
checks = [('PCB',board),('plug shoulder',box(50.51,75,-16,16,-7,17)),
          ('under-board lip',box(48.11,54,-10.9,10.9,-2.45,-.01)),
          ('socket fit',box(44.9,54,-10.16,10.16,1.61,9.05)),
          ('plug face',box(50.32,54,-10.95,10.95,-2.45,9.86)),
          ('BOOT jumper',box(32.5,35.6,1.5,9.85,1.61,10.25)),
          ('wire',box(4,30,-6.1,-2.4,2.1,6.5))]
for label,shape in [('base',base),('lid',lid)]:
    assert shape.isValid() and len(shape.Solids)==1,label
    print(label,round(shape.Volume,2),'mm3')
    for tag,keepout in checks:
        overlap = shape.common(keepout).Volume
        print(tag,overlap,flush=True)
        assert abs(overlap)<.0001,(label,tag)
assert abs(base.common(lid).Volume)<.0001
# Clearance at closure, positive stops at the travel limits.
def interference(dx,dy,dz):
    moved = lid.copy()
    moved.translate(V(dx,dy,dz))
    v = moved.common(base).Volume
    print('offset',dx,dy,dz,'intersection',v,flush=True)
    return v

for sign in (-1,1):
    assert interference(sign*(end_gap-.01),0,0) < .0001
    assert interference(sign*(end_gap+.02),0,0) > .001
    assert interference(0,sign*.045,0) < .0001
    assert interference(0,sign*(fit+.03),0) > .001
    for dx,clear in ((1-post_radius-.01,True),(1-post_radius+.02,False)):
        shifted = board.copy()
        shifted.translate(V(sign*dx,0,0))
        vol = shifted.common(base).Volume
        print('PCB offset',sign*dx,vol,flush=True)
        assert (vol < .0001) == clear
assert interference(0,0,.05) < .0001
assert interference(0,0,.12) > .001
# Check direct PCB insertion with the four lips held clear. Only the
# upper ends deflect in use. Moving the whole free web is conservative.
fixed = base
for s,clip in clips:
    fixed = fixed.cut(clip.common(box(0,50,-15,15,floor,4)))
for s,clip in clips:
    free = clip.common(box(0,50,-15,15,floor+.48,4))
    free.translate(V(0,s*.38,0))
    assert abs(free.common(fixed).Volume) < .0001
    assert abs(free.common(board).Volume) < .0001
    fixed = fixed.fuse(free)
for height in (.5,1.2,2.25,3.2):
    moved = board.copy()
    moved.translate(V(0,0,height))
    vol = moved.common(fixed).Volume
    print('insertion', height, vol, flush=True)
    assert abs(vol)<.0001
raised = board.copy()
raised.translate(V(0,0,.35))
for s,clip in clips:
    assert raised.common(clip).Volume > .01
print('XY stops, lift stops and PCB retention verified',flush=True)
doc = App.newDocument('CanLinkRevC')
with tempfile.TemporaryDirectory(dir=root) as stage:
    out = Path(stage)
    for label,shape in [('Base',base),('Lid',lid),('Lid_diffuser',diffuser)]:
        obj = doc.addObject('Part::Feature',label)
        obj.Shape = shape
        if App.GuiUp:
            obj.ViewObject.ShapeColor = (.075,.18,.23) if label=='Base' else (.77,.85,.86)
        part = shape.copy()
        if label != 'Base':
            part.rotate(V(),V(1,0,0),180)
        part.translate(V(0,0,-part.BoundBox.ZMin))
        mesh = MeshPart.meshFromShape(Shape=part,LinearDeflection=.02,
                                      AngularDeflection=.12,Relative=False)
        m = App.Matrix()
        m.A11 = m.A22 = 1/(1-xy_loss)
        mesh.transform(m)
        assert mesh.isSolid(),label
        mesh.write(str(out/(label.lower()+'.stl')))
    doc.removeObject('Lid_diffuser')
    diffuser.exportStep(str(out/'lid_diffuser.step'))
    doc.recompute()
    doc.saveAs(str(out/'enclosure.FCStd'))
    step = out/'enclosure.step'
    Part.makeCompound([base,lid]).exportStep(str(step))
    for model in out.glob('*.step'):
        model.write_bytes(b'\n'.join(line.rstrip() for line in model.read_bytes().split(b'\n')))
    for f in out.iterdir():
        target = print_dir if f.suffix == '.stl' else root
        f.replace(target / f.name)
