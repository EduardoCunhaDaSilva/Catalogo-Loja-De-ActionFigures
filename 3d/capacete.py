"""
Armadura VANTA — capacete 3D original, gerado proceduralmente.
Uso:
  blender -b -P capacete.py -- <pasta_saida> teste   (renderiza alguns quadros em PNG)
  blender -b -P capacete.py -- <pasta_saida> full    (renderiza a sequência em WEBP)
"""
import bpy, bmesh, math, json, os, sys
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = argv[0] if argv else os.path.join(os.getcwd(), "saida")
MODO = argv[1] if len(argv) > 1 else "teste"
os.makedirs(OUT, exist_ok=True)

FPS, FIM = 24, 96
W, H = 900, 1100

bpy.ops.wm.read_factory_settings(use_empty=True)
scn = bpy.context.scene
col = scn.collection

# ---------------------------------------------------------------- forma
def shape(u):
    """Deforma a esfera unitária no formato da cabeça/capacete."""
    x, y, z = u
    t = min(max((-z - 0.2) / 0.8, 0.0), 1.0)      # parte de baixo (mandíbula)
    x *= 1 - 0.30 * t
    if y < 0:
        y *= 1 + 0.10 * t                          # queixo levemente à frente
    return Vector((x * 0.84, y * 0.98, z * 1.12))


def sphere_bm(k, res=(96, 48)):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=res[0], v_segments=res[1], radius=1.0)
    for v in bm.verts:
        v.co = shape(v.co.normalized()) * k
    return bm


def cut(bm, cuts):
    for co, no in cuts:
        geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
        bmesh.ops.bisect_plane(bm, geom=geom, dist=1e-6, plane_co=Vector(co),
                               plane_no=Vector(no).normalized(), clear_outer=True)


def to_obj(name, bm, mat, solid=0.035, subsurf=2):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.shade_smooth()
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    ob.data.materials.append(mat)
    if solid:
        m = ob.modifiers.new("solid", "SOLIDIFY")
        m.thickness = solid
        m.offset = -1
        m.use_even_offset = True
    if subsurf:
        m = ob.modifiers.new("sub", "SUBSURF")
        m.levels = subsurf
        m.render_levels = subsurf
    return ob


def mirror_cuts(cuts):
    return [((-c[0], c[1], c[2]), (-n[0], n[1], n[2])) for c, n in cuts]

# ---------------------------------------------------------------- materiais
def principled(name, base, metal=1.0, rough=0.2, coat=0.0, emit=None, strength=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*base, 1)
    b.inputs["Metallic"].default_value = metal
    b.inputs["Roughness"].default_value = rough
    if coat:
        b.inputs["Coat Weight"].default_value = coat
        b.inputs["Coat Roughness"].default_value = 0.04
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = strength
    return m

M_RED = principled("VermelhoMetalico", (0.55, 0.015, 0.025), 1.0, 0.24, coat=1.0)
M_CHROME = principled("Cromo", (0.92, 0.92, 0.95), 1.0, 0.07)
M_DARK = principled("GrafiteInterno", (0.03, 0.03, 0.035), 1.0, 0.45)
M_VISOR = principled("Visor", (0.9, 0.95, 1.0), 0.0, 0.15, emit=(0.88, 0.94, 1.0), strength=0.0)
M_SEAM = principled("Costura", (0.1, 0.1, 0.1), 0.0, 0.5, emit=(1.0, 0.95, 0.9), strength=0.0)
M_HOLD = bpy.data.materials.new("Recorte")
M_HOLD.use_nodes = True
nt = M_HOLD.node_tree
nt.nodes.clear()
hold = nt.nodes.new("ShaderNodeHoldout")
outn = nt.nodes.new("ShaderNodeOutputMaterial")
nt.links.new(hold.outputs[0], outn.inputs["Surface"])

# ---------------------------------------------------------------- casco
bm = sphere_bm(1.0, (192, 96))
cut(bm, [((0, 0, -0.92), (0, 0, -1))])
PLANOS = [((0, -0.30, 0), (0, 1, 0)), ((0, 0, 0.40), (0, 0, 1)),
          ((0.62, 0, 0), (1, 0, -0.35)), ((-0.62, 0, 0), (-1, 0, -0.35))]
for co, no in PLANOS:
    bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], dist=1e-6,
                           plane_co=Vector(co), plane_no=Vector(no))
def dentro(p):
    return all((p - Vector(co)).dot(Vector(no)) < 0 for co, no in PLANOS)
faces = [f for f in bm.faces if dentro(f.calc_center_median())]
abertura = [v.co.copy() for f in faces for v in f.verts]
bmesh.ops.delete(bm, geom=faces, context="FACES")
casco = to_obj("Casco", bm, M_RED, solid=0.04, subsurf=1)
casco.data.materials.append(M_DARK)
casco.modifiers["solid"].material_offset = 1
casco.modifiers["solid"].material_offset_rim = 1

# testa (aro saliente em V)
bm = sphere_bm(1.045)
cut(bm, [((0, -0.05, 0), (0, 1, 0)), ((0, 0, 0.64), (0, 0, 1)),
         ((0, 0, 0.40), (0.10, 0, -1)), ((0, 0, 0.40), (-0.10, 0, -1))])
to_obj("Testa", bm, M_RED, solid=0.035)

# crista cromada
bm = sphere_bm(1.03)
cut(bm, [((0.055, 0, 0), (1, 0, 0)), ((-0.055, 0, 0), (-1, 0, 0)),
         ((0, 0, 0.45), (0, 0, -1)), ((0, 0.75, 0), (0, 1, 0))])
to_obj("Crista", bm, M_CHROME, solid=0.05)

# recorte (área do rosto fica transparente no render)
bm = sphere_bm(0.97)
cut(bm, [((0, -0.15, 0), (0, 1, 0)), ((0, 0, 0.5), (0, 0, 1)), ((0, 0, -1.02), (0, 0, -1)),
         ((0.8, 0, 0), (1, 0, 0)), ((-0.8, 0, 0), (-1, 0, 0))])
to_obj("Recorte", bm, M_HOLD, solid=0, subsurf=1)

# costura luminosa entre as placas
bm = sphere_bm(1.012)
cut(bm, [((0.014, 0, 0), (1, 0, 0)), ((-0.014, 0, 0), (-1, 0, 0)),
         ((0, -0.3, 0), (0, 1, 0)), ((0, 0, 0.45), (0, 0, 1)), ((0, 0, -0.97), (0, 0, -1))])
costura = to_obj("Costura", bm, M_SEAM, solid=0.02, subsurf=1)
for f, h in ((1, False), (60, False), (61, True)):
    costura.hide_render = h
    costura.keyframe_insert("hide_render", frame=f)

# ---------------------------------------------------------------- placas faciais
PLACA_L = [((0, -0.25, 0), (0, 1, 0)), ((0, 0, 0.44), (0, 0, 1)), ((0, 0, -0.97), (0, 0, -1)),
           ((-0.70, 0, 0), (-1, 0, -0.35)), ((-0.006, 0, 0), (1, 0, 0))]
VISOR_L = [((0, -0.3, 0), (0, 1, 0)), ((-0.006, 0, 0), (1, 0, 0)), ((-0.68, 0, 0), (-1, 0, 0)),
           ((0, 0, 0.20), (0.05, 0, 1)), ((0, 0, 0.04), (-0.16, 0, -1))]

def lado(sinal, nome):
    pc = PLACA_L if sinal < 0 else mirror_cuts(PLACA_L)
    vc = VISOR_L if sinal < 0 else mirror_cuts(VISOR_L)
    bm = sphere_bm(1.03)
    cut(bm, pc)
    placa = to_obj("Placa" + nome, bm, M_RED, solid=0.035)
    placa.data.materials.append(M_DARK)
    placa.modifiers["solid"].material_offset = 1
    bm = sphere_bm(1.05)
    cut(bm, vc)
    visor = to_obj("Visor" + nome, bm, M_VISOR, solid=0.015)

    # aletas cromadas na bochecha (raycast na malha base da placa)
    pecas = [placa, visor]
    for i, z in enumerate((-0.28, -0.38, -0.48)):
        x = sinal * (0.40 - i * 0.02)
        ok, loc, nor, _ = placa.ray_cast(Vector((x, -5, z)), Vector((0, 1, 0)))
        if not ok:
            continue
        bpy.ops.mesh.primitive_cube_add(size=1, location=loc + nor * 0.012)
        b = bpy.context.active_object
        b.name = f"Aleta{nome}{i}"
        b.scale = (0.17, 0.012, 0.02)
        b.rotation_mode = "QUATERNION"
        q = (-nor).to_track_quat("Y", "Z")
        b.rotation_quaternion = q
        b.rotation_mode = "XYZ"
        b.rotation_euler.rotate_axis("Y", math.radians(-sinal * 18))
        bv = b.modifiers.new("bev", "BEVEL")
        bv.width, bv.segments = 0.006, 3
        b.data.materials.append(M_CHROME)
        b.data.shade_smooth()
        pecas.append(b)

    dob = bpy.data.objects.new("Dobradica" + nome, None)
    col.objects.link(dob)
    dob.location = (0, 0.05, -0.05)
    bpy.context.view_layer.update()
    for p in pecas:
        mw = p.matrix_world.copy()
        p.parent = dob
        p.matrix_world = mw
    return dob

dobE = lado(-1, "E")
dobD = lado(1, "D")

# ---------------------------------------------------------------- orelhas, pescoço, peito
for s in (-1, 1):
    bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=0.21, depth=0.09,
                                        location=(s * 0.83, 0.02, -0.02), rotation=(0, math.radians(90), 0))
    o = bpy.context.active_object
    o.data.materials.append(M_CHROME)
    bv = o.modifiers.new("bev", "BEVEL"); bv.width, bv.segments = 0.02, 4
    o.data.shade_smooth()
    bpy.ops.mesh.primitive_torus_add(major_radius=0.14, minor_radius=0.014,
                                     location=(s * 0.88, 0.02, -0.02), rotation=(0, math.radians(90), 0))
    t = bpy.context.active_object
    t.name = f"AnelLuz{s}"
    t.data.materials.append(M_VISOR)
    t.data.shade_smooth()

bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=0.42, depth=0.6, location=(0, 0.05, -1.05))
bpy.context.active_object.data.materials.append(M_DARK)
bpy.context.active_object.data.shade_smooth()

bpy.ops.mesh.primitive_torus_add(major_radius=0.57, minor_radius=0.035, location=(0, 0, -1.25))
bpy.context.active_object.data.materials.append(M_CHROME)
bpy.context.active_object.data.shade_smooth()

bpy.ops.mesh.primitive_cone_add(vertices=96, radius1=1.6, radius2=0.56, depth=1.15, location=(0, 0, -1.825))
peito = bpy.context.active_object
peito.data.materials.append(M_RED)
peito.data.shade_smooth()
bv = peito.modifiers.new("bev", "BEVEL"); bv.width, bv.segments = 0.03, 4

# emblema hexagonal
r_em = 0.56 + (1.6 - 1.25) / 1.15 * 1.04
n = Vector((0, -1.15, 1.04)).normalized()
for raio, prof, mat, desl in ((0.17, 0.03, M_CHROME, 0.0), (0.12, 0.04, M_VISOR, 0.012)):
    bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=raio, depth=prof,
                                        location=Vector((0, -r_em, -1.6)) + n * (0.01 + desl))
    e = bpy.context.active_object
    e.rotation_mode = "QUATERNION"
    e.rotation_quaternion = n.to_track_quat("Z", "Y")
    e.data.materials.append(mat)

# ---------------------------------------------------------------- mundo (reflexos de estúdio)
world = bpy.data.worlds.new("Estudio")
scn.world = world
world.use_nodes = True
wn = world.node_tree.nodes
wl = world.node_tree.links
wn.clear()
tc = wn.new("ShaderNodeTexCoord")
sep = wn.new("ShaderNodeSeparateXYZ")
wl.new(tc.outputs["Generated"], sep.inputs[0])

rz = wn.new("ShaderNodeValToRGB")
e = rz.color_ramp.elements
e[0].position, e[0].color = 0.0, (0.004, 0.003, 0.003, 1)
e[1].position, e[1].color = 1.0, (1.6, 1.55, 1.5, 1)
for pos, v in ((0.14, 0.004), (0.22, 1.2), (0.33, 0.01), (0.78, 0.01), (0.9, 1.6)):
    el = e.new(pos); el.color = (v, v * 0.97, v * 0.95, 1)
wl.new(sep.outputs["Z"], rz.inputs[0])

ab = wn.new("ShaderNodeMath"); ab.operation = "ABSOLUTE"
wl.new(sep.outputs["X"], ab.inputs[0])
rx = wn.new("ShaderNodeValToRGB")
e = rx.color_ramp.elements
e[0].position, e[0].color = 0.86, (0, 0, 0, 1)
e[1].position, e[1].color = 0.93, (1.0, 0.95, 0.92, 1)
wl.new(ab.outputs[0], rx.inputs[0])

mix = wn.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.blend_type = "ADD"
mix.inputs["Factor"].default_value = 1.0
wl.new(rz.outputs["Color"], mix.inputs[6])
wl.new(rx.outputs["Color"], mix.inputs[7])
bg = wn.new("ShaderNodeBackground")
bg.inputs["Strength"].default_value = 1.0
wl.new(mix.outputs[2], bg.inputs["Color"])
wo = wn.new("ShaderNodeOutputWorld")
wl.new(bg.outputs[0], wo.inputs["Surface"])

# ---------------------------------------------------------------- luzes
def luz(nome, loc, energia, cor, tam=3.0):
    d = bpy.data.lights.new(nome, "AREA")
    d.energy, d.color, d.size = energia, cor, tam
    o = bpy.data.objects.new(nome, d)
    col.objects.link(o)
    o.location = loc
    o.rotation_euler = (Vector((0, 0, -0.2)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()

luz("Principal", (-3.2, -4.5, 4.0), 900, (1, 0.97, 0.94))
luz("ContornoD", (3.8, 2.5, 1.8), 1100, (1, 0.9, 0.85), 2.0)
luz("ContornoE", (-3.8, 2.5, 1.2), 900, (1, 0.25, 0.2), 2.0)
luz("Baixo", (0, -4.5, -3.0), 160, (1, 0.9, 0.9), 4.0)

# ---------------------------------------------------------------- câmera
alvo = bpy.data.objects.new("Alvo", None); col.objects.link(alvo)
alvo.location = (0, 0, -0.35)
cd = bpy.data.cameras.new("Camera")
cd.lens, cd.sensor_fit, cd.sensor_height = 60, "VERTICAL", 24
cam = bpy.data.objects.new("Camera", cd); col.objects.link(cam)
cam.location = (0, -9, 0.15)
c = cam.constraints.new("TRACK_TO"); c.target = alvo
c.track_axis, c.up_axis = "TRACK_NEGATIVE_Z", "UP_Y"
scn.camera = cam

# ---------------------------------------------------------------- animação
def key_emit(mat, pares):
    s = mat.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"]
    for f, v in pares:
        s.default_value = v
        s.keyframe_insert("default_value", frame=f)

key_emit(M_VISOR, [(1, 0), (12, 0), (14, 7), (16, 0.4), (18, 9), (20, 1), (24, 10), (46, 10), (54, 2.5), (FIM, 2.5)])
key_emit(M_SEAM, [(1, 0), (44, 0), (47, 18), (49, 4), (51, 18), (60, 18), (68, 0)])

for dob, s in ((dobE, -1), (dobD, 1)):
    for f, loc, rot, esc in ((1, (0, 0.05, -0.05), 0, 1.0),
                             (54, (0, 0.05, -0.05), 0, 1.0),
                             (58, (s * 0.03, -0.04, -0.05), 0, 1.0),
                             (64, (s * 0.07, -0.02, 0.0), -4, 1.07),
                             (76, (s * 0.07, 0.02, 0.0), -80, 1.17),
                             (90, (s * 0.04, 0.18, -0.08), -178, 0.90)):
        dob.location = loc
        dob.rotation_euler = (math.radians(rot), 0, 0)
        dob.scale = (esc, esc, esc)
        for prop in ("location", "rotation_euler", "scale"):
            dob.keyframe_insert(prop, frame=f)

scn.frame_start, scn.frame_end = 1, FIM
scn.render.fps = FPS

# ---------------------------------------------------------------- render
for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
    try:
        scn.render.engine = eng
        break
    except TypeError:
        pass
try:
    scn.eevee.taa_render_samples = 48
    scn.eevee.use_raytracing = True
except Exception:
    pass
scn.render.resolution_x, scn.render.resolution_y = W, H
scn.render.resolution_percentage = 100
scn.render.film_transparent = True
try:
    scn.view_settings.view_transform = "AgX"
    scn.view_settings.look = "AgX - Punchy"
except Exception:
    pass

# posição do buraco do rosto na imagem (para o site encaixar a foto)
bpy.context.view_layer.update()
pts = [world_to_camera_view(scn, cam, p) for p in abertura]
xs = [p.x for p in pts]; ys = [1 - p.y for p in pts]
info = {"frames": FIM, "fps": FPS, "w": W, "h": H,
        "rosto": {"x0": min(xs), "x1": max(xs), "y0": min(ys), "y1": max(ys)}}
with open(os.path.join(OUT, "info.json"), "w") as fh:
    json.dump(info, fh, indent=2)
print("INFO", info)

bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "capacete_vanta.blend"))

if MODO == "teste":
    scn.render.image_settings.file_format = "PNG"
    for f in (FIM,):
        scn.frame_set(f)
        scn.render.filepath = os.path.join(OUT, f"teste_{f:03d}.png")
        bpy.ops.render.render(write_still=True)
else:
    ims = scn.render.image_settings
    try:
        ims.media_type = "IMAGE"
    except Exception:
        pass
    ims.file_format = "WEBP"
    ims.color_mode = "RGBA"
    ims.quality = 82
    scn.render.filepath = os.path.join(OUT, "frames", "f_")
    bpy.ops.render.render(animation=True)
print("PRONTO")
