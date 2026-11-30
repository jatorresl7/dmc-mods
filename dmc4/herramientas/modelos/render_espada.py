# blender -b -P render_espada.py -- modelo.obj textura.png salida.png [alambre]
import sys, math, bpy
from mathutils import Vector
a = sys.argv[sys.argv.index("--") + 1:]
obj_path, tex, out = a[0], a[1], a[2]; wire = len(a) > 3 and a[3] == "1"; zoom = len(a) > 4 and a[4] == "1"
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.obj_import(filepath=obj_path, forward_axis='Y', up_axis='Z')
objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
mat = bpy.data.materials.new("m"); mat.use_nodes = True
nt = mat.node_tree; bsdf = nt.nodes["Principled BSDF"]
img = nt.nodes.new("ShaderNodeTexImage"); img.image = bpy.data.images.load(tex)
nt.links.new(img.outputs["Color"], bsdf.inputs["Base Color"])
bsdf.inputs["Metallic"].default_value = 0.6; bsdf.inputs["Roughness"].default_value = 0.35
for o in objs:
    o.data.materials.clear(); o.data.materials.append(mat)
    bpy.context.view_layer.objects.active = o; o.select_set(True)
    bpy.ops.object.shade_smooth_by_angle(angle=math.radians(35))
    if wire:
        m = o.modifiers.new("w", "WIREFRAME"); m.thickness = 0.02 if zoom else 0.06; m.use_replace = False; m.material_offset = 1
        wm = bpy.data.materials.new("w"); wm.use_nodes = True; wm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0, 0.9, 1, 1)
        o.data.materials.append(wm)
pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))); mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
c = (mn + mx) / 2; r = (mx - mn).length / 2
if zoom:
    c = Vector((c.x, c.y, mn.z + (mx.z - mn.z) * 0.2)); r = r * 0.22
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); bpy.context.scene.collection.objects.link(cam)
cam.data.type = 'ORTHO'; cam.data.ortho_scale = r * 2.1
import os
cd = Vector(tuple(map(float, os.environ.get("CAM", "0.9,-3.0,0.4").split(","))))
cam.location = c + cd * r; cam.rotation_euler = (c - cam.location).to_track_quat('-Z', 'Y').to_euler()
bpy.context.scene.camera = cam
for loc, e in [((r * 3, -r * 2, r * 3), 4.0), ((-r * 3, -r, r), 1.5)]:
    l = bpy.data.objects.new("l", bpy.data.lights.new("l", "SUN")); l.data.energy = e; l.location = c + Vector(loc)
    l.rotation_euler = (c - l.location).to_track_quat('-Z', 'Y').to_euler(); bpy.context.scene.collection.objects.link(l)
w = bpy.data.worlds.new("w"); w.use_nodes = True; w.node_tree.nodes["Background"].inputs[0].default_value = (0.08, 0.08, 0.09, 1); bpy.context.scene.world = w
RES = 1800
s = bpy.context.scene; s.render.engine = 'BLENDER_EEVEE'; s.eevee.taa_render_samples = 16
s.render.resolution_x, s.render.resolution_y = RES, RES; s.render.filepath = out
bpy.ops.render.render(write_still=True)
