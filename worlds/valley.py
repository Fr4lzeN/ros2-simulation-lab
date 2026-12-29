"""Generate a deterministic 300 m flight range without remote terrain assets."""
from math import hypot, sin, cos, pi, sqrt
from pathlib import Path
import random
import xml.etree.ElementTree as ET

ROOT = Path(__file__).parent
GREEN = ".31 .48 .29"
CHARCOAL = ".145 .18 .21"
WHITE = ".96 .95 .83"
ORANGE = ".97 .29 .07"


def part(link, name, xyz, size, color, solid=True, angle=0, mesh=None):
    for tag in ("visual", "collision") if solid else ("visual",):
        piece = ET.SubElement(link, tag, name=name if tag == 'visual' else name + '_collision')
        ET.SubElement(piece, "pose").text = " ".join(f"{n:.4f}" for n in (*xyz, 0, angle, 0))
        geom = ET.SubElement(piece, "geometry")
        if mesh:
            ET.SubElement(ET.SubElement(geom, "mesh"), "uri").text = mesh
        elif len(size) == 2:
            cyl = ET.SubElement(geom, "cylinder")
            ET.SubElement(cyl, "radius").text = str(size[0])
            ET.SubElement(cyl, "length").text = str(size[1])
        else:
            ET.SubElement(ET.SubElement(geom, "box"), "size").text = " ".join(map(str, size))
        if tag == "visual":
            material = ET.SubElement(piece, "material")
            for key in ("ambient", "diffuse"):
                ET.SubElement(material, key).text = color + " 1"


def height(x, y):
    edge = min(1., max(0., (hypot(x, y) - 48) / 85))
    return edge ** 1.3 * (20 + 7*cos(x/10) + 6*sin(y/15) + 3*sin((x+y)/5))


def terrain(path):
    # The collision mesh shares the exact vertices of the visible slopes.
    with path.open("w") as out:
        for i, x in enumerate(range(-150, 151, 5)):
            for j, y in enumerate(range(-150, 151, 5)):
                out.write(f"v {x} {y} {height(x,y):.4f}\n")
                nx = (height(x-1, y)-height(x+1, y))/2
                ny = (height(x, y-1)-height(x, y+1))/2
                length = sqrt(1 + nx*nx + ny*ny)
                out.write(f"vn {nx/length:.6f} {ny/length:.6f} {1/length:.6f}\n")
                if i and j:
                    v = i * 61 + j + 1
                    for triangle in ((v-62, v-1, v), (v-62, v, v-61)):
                        out.write("f " + " ".join(f"{n}//{n}" for n in triangle) + "\n")


def create(folder=ROOT):
    scene = ET.parse(ROOT / "empty.sdf")
    world = scene.find("world")
    world.set("name", "drone_valley")
    link = world.find("model/link")
    for item in list(link):
        link.remove(item)
    terrain(folder / "ridge.obj")
    part(link, "hills", (0, 0, 0), (), GREEN, mesh="file:///lab/worlds/ridge.obj")
    part(link, "tarmac", (0, 0, .002), (78, 7, .004), CHARCOAL, False)
    for x in range(-36, 39, 3):
        part(link, f"line{x}", (x, 0, .006), (1.3, .09, .004), WHITE, False)
    for x in (0, 35):
        part(link, f"pad{x}", (x, 0, .01), (2.6, .01), ORANGE, False)
        part(link, f"ring{x}", (x, 0, .017), (2.4, .01), CHARCOAL, False)
        for i, dx in enumerate((-.65, 0, .65)):
            size = (.22, 2.2, .01) if dx else (1.3, .22, .01)
            part(link, f"H{x}_{i}", (x+dx, 0, .024), size, WHITE, False)
    for i, (x, z) in enumerate(((9, 3), (18, 5), (28, 4))):
        for side in (-1, 1):
            part(link, f"post{i}_{side}", (x, side*2, (z+2)/2), (.22, .22, z+2), WHITE)
            part(link, f"bar{i}_{side}", (x, 0, z+side*2), (.25, 4.3, .25), ORANGE)
    for x in (-24, -10, 4):
        for sign in (-1, 1):
            part(link, f"wall{x}_{sign}", (x+sign*5, 16, 3), (.25, 12, 6), WHITE)
            part(link, f"roof{x}_{sign}", (x+sign*2.5, 16, 6.7),
                 (5.6, 12.5, .25), ".16 .27 .35", angle=sign*.29)
        part(link, f"rear{x}", (x, 22, 3), (10, .25, 6), WHITE)
        part(link, f"lintel{x}", (x, 10, 5.7), (10, .35, .6), ORANGE)
    rng = random.Random(58)
    for i in range(90):
        a, radius = rng.uniform(-pi, pi), rng.uniform(40, 105)
        x, y = radius*cos(a), radius*sin(a)
        z, h = height(x, y), rng.uniform(3, 10)
        part(link, f"trunk{i}", (x, y, z+h*.2), (.24, h*.6), ".3 .18 .10")
        tint = rng.choice((".08 .27 .19", ".13 .35 .19", ".18 .39 .25"))
        part(link, f"crown{i}", (x, y, z+h*.64), (.16*h, .65*h), tint)
    ET.indent(scene)
    scene.write(folder / "drone_valley.sdf", encoding="utf-8", xml_declaration=True)


if __name__ == "__main__":
    create()
