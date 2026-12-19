"""Flush legends for the optional two-material Rev C lid (FreeCAD)."""
from pathlib import Path
import os
import Part
from FreeCAD import Vector as V

FONT = Path(os.getenv('CANLINK_FONT', '/System/Library/Fonts/Supplemental/Arial Bold.ttf'))
DEPTH = .40


def make_inlay(top, ports, switches):
    glyphs = []

    def label(text, x, y, height, rotate=False):
        # Centre each glyph by its ink bounds, with fixed clear spacing.
        outlines = []
        for char in text:
            wires = Part.makeWireString(char, str(FONT.parent) + os.sep,
                                        FONT.name, 10)[0]
            face = Part.makeFace(wires, 'Part::FaceMakerBullseye')
            assert face.isValid() and len(face.Faces) == 1, char
            outlines.append(face)
        scale = height / max(f.BoundBox.YLength for f in outlines)
        gap = .62 if height < 4 else .78
        width = sum(f.BoundBox.XLength for f in outlines)*scale + gap*(len(text)-1)
        left = -width/2
        for f in outlines:
            f.scale(scale)
            b = f.BoundBox
            f.translate(V(left-b.XMin,-b.Center.y,top-DEPTH))
            left += b.XLength+gap
            if rotate:
                f.rotate(V(),V(0,0,1),90)
            f.translate(V(x,y,0))
            glyphs.append(f.extrude(V(0,0,DEPTH)))

    label('CANLINK',32.6,16,4.65)
    for (x,_,_),ch in zip(ports,'SRT'):
        label(ch,x,19.95,3.25)
    for y,ch in zip((10.92,16,21.08),'LHG'):
        label(ch,63.55,y,3.35,True)
    label('MODE',switches[0],2.45,3.65)
    label('120R',switches[1],2.45,3.65)
    result = Part.makeCompound(glyphs)
    assert result.isValid() and len(result.Solids) == 21
    return result
