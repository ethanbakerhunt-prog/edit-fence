# SPDX-License-Identifier: GPL-3.0-or-later
"""Create an original, miniature car and two deliberate edits in an isolated process."""
from math import cos, sin, pi
from pathlib import Path
import sys
import bpy
from mathutils import Vector

if not bpy.app.background or "--" not in sys.argv:
    raise RuntimeError("Run only in a new background Blender process with -- OUTPUT_DIRECTORY")
args = sys.argv[sys.argv.index("--") + 1:]
out = Path(args[0]).resolve()
out.mkdir(parents=True, exist_ok=True)
if any((out / (name + ext)).exists() for name in ("before", "after") for ext in (".blend", ".png")):
    raise FileExistsError("Choose a fresh demo directory.")
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.name = "Pocket GT"
scene.render.engine = "CYCLES"
scene.cycles.samples = 96
scene.cycles.use_denoising = False
scene.cycles.max_bounces = 4
scene.render.resolution_x = 840
scene.render.resolution_y = 540
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.film_transparent = False
scene.world = bpy.data.worlds.new("Studio")
scene.world.color = (.28, .35, .47)
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"


def paint(name, color, metal=0.0, rough=.32):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.metallic, mat.roughness = metal, rough
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    bsdf.inputs["Metallic"].default_value = metal
    bsdf.inputs["Roughness"].default_value = rough
    return mat


blue = paint("Sapphire", (.025, .15, .58), .32, .23)
dark = paint("Tint", (.01, .024, .052), .36, .16)
rubber = paint("Rubber", (.012, .016, .024), 0, .6)
alloy = paint("Satin alloy", (.53, .59, .68), .75, .28)
amber = paint("Saffron", (1, .25, .008), .1, .25)
white = paint("Pearl", (.91, .96, 1), .2, .14)
floor = paint("Base", (.145, .172, .231), 0, .68)


def part(name, vertices, faces, material, bevel=0):
    data = bpy.data.meshes.new(name)
    data.from_pydata(vertices, [], faces)
    data.update()
    data.materials.append(material)
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    if bevel:
        mod = obj.modifiers.new("Radius", "BEVEL")
        mod.width, mod.segments = bevel, 4
    return obj


def hull(name, sections, material, radius):
    # Each station is (longitudinal position, half-width, floor, roof).
    verts = [(x, w*y, h) for x, w, low, high in sections for y, h in
             [(-1, low), (1, low), (1, high), (-1, high)]]
    last = len(verts) - 4
    faces = [(3, 2, 1, 0), (last, last+1, last+2, last+3)]
    for i in range(0, last, 4):
        for j in range(4):
            a, b = i+j, i+(j+1)%4
            faces.append((a, b, b+4, a+4))
    return part(name, verts, faces, material, radius)


def box(name, pos, size, material, radius=.03):
    dx, dy, dz = (v/2 for v in size)
    obj = hull(name, [(-dx, dy, -dz, dz), (dx, dy, -dz, dz)], material, radius)
    obj.location = pos
    return obj


hull("Shell", [(-2.14,.78,.27,.57), (-1.85,.92,.23,.73), (-.72,.92,.23,.93),
               (.35,.9,.23,.99), (1.3,.94,.27,1.05), (2.05,.87,.37,.91)], blue, .09)
hull("Canopy", [(-.97,.74,.79,.86), (-.23,.68,.89,1.39),
                (.76,.67,.93,1.44), (1.56,.74,.95,1.0)], dark, .075)
box("Roof", (.30,0,1.405), (1.1,1.31,.074), blue, .035)
box("Front lip", (-2.06,0,.25), (.32,1.72,.09), rubber, .035)
box("Intake", (-2.135,0,.396), (.049,1.01,.15), rubber, .02)
box("Splitter", (-2.223,0,.264), (.025,1.53,.028), amber, .009)
for side, tag in ((-1,"L"), (1,"R")):
    box("Sill "+tag, (0,side*.93,.25), (1.96,.092,.09), rubber)
    box("Accent "+tag, (0,side*.982,.267), (1.78,.018,.025), amber, .008)
    box("Light "+tag, (-2.119,side*.542,.536), (.069,.406,.075), white, .024)
    box("Pillar "+tag, (.58,side*.68,1.20), (.095,.05,.43), blue, .018)
    box("Stem "+tag, (-.5,side*.912,1.006), (.088,.49,.061), dark, .016)
    box("Mirror" if side < 0 else "Mirror R", (-.53,side*1.155,1.117), (.262,.342,.187), amber, 0)
    box("Taillight "+tag, (2.037,side*.552,.775), (.047,.55,.06), amber, .015)
    box("Wing support "+tag, (1.82,side*.52,1.097), (.091,.067,.285), rubber, .016)
box("Wing", (1.83,0,1.244), (.29,1.98,.083), blue)
box("Studio floor", (0,0,-.055), (60,60,.1), floor, 0)


def wheel():
    # Lathed wheel with concentric bands, each material on the same object.
    verts, faces, indices = [], [], []
    profile = [(-.18,.06),(-.176,.084),(-.148,.103),(-.146,.265),(-.17,.275),(-.17,.303),
               (-.166,.329),(-.156,.395),(-.108,.447),(.108,.447),(.156,.395),(.166,.329),
               (.17,.303),(.17,.275),(.146,.265),(.148,.103),(.176,.084),(.18,.06)]
    count = 48
    for y, r in profile:
        verts += [(r*cos(2*pi*i/count),y,r*sin(2*pi*i/count)) for i in range(count)]
    for band in range(len(profile)-1):
        for i in range(count):
            a, b = band*count+i, band*count+(i+1)%count
            faces.append((a, a+count, b+count, b))
            spoke = band in (2, 14) and i % 6 in (0, 1)
            rim = band in (0, 1, 3, 4, 12, 13, 15, 16)
            indices.append(1 if rim or spoke else 0)
    end = len(verts)-count
    faces += [tuple(range(count)), tuple(reversed(range(end, end+count)))]
    indices += [2,2]
    obj = part("Front wheel", verts, faces, rubber)
    obj.data.materials.append(alloy)
    obj.data.materials.append(amber)
    for face, index in zip(obj.data.polygons, indices):
        face.material_index = index
    return obj


front = wheel()
front.location = (-1.325,-.92,.448)
for name, x, y in (("Rear wheel",1.29,-.92),("Front wheel R",-1.325,.92),("Rear wheel R",1.29,.92)):
    obj = front.copy()
    obj.name, obj.location = name, (x,y,.448)
    scene.collection.objects.link(obj)


def orient(obj, pos, target=(0,0,.66)):
    obj.location = pos
    obj.rotation_euler = (Vector(target)-Vector(pos)).to_track_quat("-Z","Y").to_euler()


for i, (pos, energy, size) in enumerate([((-3,-4,6),690,5), ((2,4,5),880,4), ((4,-3,3),270,3)]):
    data = bpy.data.lights.new(f"Panel {i}", type="AREA")
    data.energy, data.shape, data.size = energy, "DISK", size
    obj = bpy.data.objects.new(data.name, data)
    scene.collection.objects.link(obj)
    orient(obj,pos)
cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
scene.collection.objects.link(cam)
scene.camera = cam
cam.data.type, cam.data.ortho_scale = "ORTHO", 5.82
orient(cam,(-5.6,-10,5.12),(0,-.11,.7))
mirror = bpy.data.objects["Mirror"]
mirror.select_set(True)
bpy.context.view_layer.objects.active = mirror
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type == "VIEW_3D":
            space = area.spaces.active
            space.shading.color_type = "MATERIAL"
            space.region_3d.view_distance = 6.45
            space.region_3d.view_location = (0,0,.65)
            space.region_3d.view_rotation = cam.rotation_euler.to_quaternion()
            space.overlay.show_floor = False
            space.overlay.show_extras = False
            space.overlay.show_cursor = False
            space.overlay.show_axis_x = space.overlay.show_axis_y = False


def save(name):
    bpy.context.view_layer.update()
    scene.render.filepath = "//" + name + ".png"
    bpy.ops.wm.save_as_mainfile(filepath=str(out / (name+".blend")), compress=True, relative_remap=False)
    if "--render" in args:
        bpy.ops.render.render(write_still=True)


save("before")
# Drop the near face while keeping its four edges. Move a different object.
import bmesh
bm = bmesh.new()
bm.from_mesh(mirror.data)
bm.faces.remove(min(bm.faces, key=lambda face: face.normal.y))
bm.to_mesh(mirror.data)
bm.free()
mirror.data.update()
front.location += Vector((-.32,-.42,.38))
save("after")
