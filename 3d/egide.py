"""
Armadura ÉGIDE — capacete 3D original, realista, gerado proceduralmente (Cycles).
Uso:
  blender -b -P egide.py -- <pasta_saida> teste
  blender -b -P egide.py -- <pasta_saida> full
"""
import bpy, bmesh, math, json, os, sys
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = argv[0] if argv else os.path.join(os.getcwd(), "saida_egide")
MODO = argv[1] if len(argv) > 1 else "teste"
QUADROS_TESTE = [int(x) for x in argv[2].split(",")] if len(argv) > 2 else [1, 30, 52, 66, 120]
os.makedirs(OUT, exist_ok=True)

FPS, FIM = 24, 120
W, H = 900, 1100

bpy.ops.wm.read_factory_settings(use_empty=True)
scn = bpy.context.scene
col = scn.collection


# ================================================================ forma base
def shape(u):
    x, y, z = u
    t = min(max((-z - 0.3) / 0.7, 0.0), 1.0)      # região da mandíbula
    x *= 0.90 * (1 - 0.12 * t)
    y *= (1 + 0.03 * t) if y < 0 else (1 - 0.15 * t)
    z *= 1 + 0.18 * t
    return Vector((x, y, z))


def esfera(k, res=(160, 80)):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=res[0], v_segments=res[1], radius=1.0)
    for v in bm.verts:
        v.co = shape(v.co.normalized()) * k
    return bm


def limpar(bm, cortes):
    """Remove o lado positivo de cada plano (co, normal)."""
    for co, no in cortes:
        bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], dist=1e-6,
                               plane_co=Vector(co), plane_no=Vector(no).normalized(), clear_outer=True)


def furar(bm, planos):
    """Abre um buraco: remove as faces que estão dentro de todos os planos."""
    for co, no in planos:
        bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], dist=1e-6,
                               plane_co=Vector(co), plane_no=Vector(no).normalized())
    dentro = lambda p: all((p - Vector(co)).dot(Vector(no).normalized()) < 0 for co, no in planos)
    faces = [f for f in bm.faces if dentro(f.calc_center_median())]
    verts = [v.co.copy() for f in faces for v in f.verts]
    bmesh.ops.delete(bm, geom=faces, context="FACES")
    return verts


def espelhar(cortes):
    return [((-c[0], c[1], c[2]), (-n[0], n[1], n[2])) for c, n in cortes]


def objeto(nome, bm, mats, solid=0.04, sub=2):
    me = bpy.data.meshes.new(nome)
    bm.to_mesh(me)
    bm.free()
    me.shade_smooth()
    ob = bpy.data.objects.new(nome, me)
    col.objects.link(ob)
    for m in mats:
        ob.data.materials.append(m)
    if solid:
        md = ob.modifiers.new("solid", "SOLIDIFY")
        md.thickness, md.offset, md.use_even_offset = solid, -1, True
        if len(mats) > 1:
            md.material_offset = 1
            md.material_offset_rim = 1
    if sub:
        md = ob.modifiers.new("sub", "SUBSURF")
        md.levels = md.render_levels = sub
    return ob


# ================================================================ materiais
def no(nt, tipo, **kw):
    n = nt.nodes.new(tipo)
    for k, v in kw.items():
        setattr(n, k, v)
    return n


def pintura(nome, cor, metal=0.85, rough=0.32, coat=0.6, desgaste=True, arranhoes=True):
    m = bpy.data.materials.new(nome)
    m.use_nodes = True
    nt = m.node_tree
    L = nt.links.new
    b = nt.nodes["Principled BSDF"]
    b.inputs["Coat Weight"].default_value = coat
    b.inputs["Coat Roughness"].default_value = 0.08
    tc = no(nt, "ShaderNodeTexCoord")

    # rugosidade irregular
    nz = no(nt, "ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 60; nz.inputs["Detail"].default_value = 8
    L(tc.outputs["Object"], nz.inputs["Vector"])
    mr = no(nt, "ShaderNodeMapRange")
    mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = 0.35, 0.65
    mr.inputs["To Min"].default_value, mr.inputs["To Max"].default_value = rough - 0.035, rough + 0.035
    L(nz.outputs["Fac"], mr.inputs["Value"])

    # arranhões finos (ruído esticado)
    fac_arr = None
    if arranhoes:
        mp = no(nt, "ShaderNodeMapping")
        mp.inputs["Scale"].default_value = (1.0, 1.0, 30.0)
        mp.inputs["Rotation"].default_value = (0.3, 0.6, 0.2)
        L(tc.outputs["Object"], mp.inputs["Vector"])
        ns = no(nt, "ShaderNodeTexNoise"); ns.inputs["Scale"].default_value = 9; ns.inputs["Detail"].default_value = 12
        L(mp.outputs["Vector"], ns.inputs["Vector"])
        rs = no(nt, "ShaderNodeValToRGB")
        rs.color_ramp.elements[0].position = 0.68
        rs.color_ramp.elements[1].position = 0.69
        L(ns.outputs["Fac"], rs.inputs["Fac"])
        fac_arr = rs.outputs["Color"]
        bump = no(nt, "ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.025
        bump.inputs["Distance"].default_value = 0.002
        L(fac_arr, bump.inputs["Height"])
        L(bump.outputs["Normal"], b.inputs["Normal"])
        rmix = no(nt, "ShaderNodeMix"); rmix.data_type = "FLOAT"
        L(fac_arr, rmix.inputs[0]); L(mr.outputs["Result"], rmix.inputs[2]); rmix.inputs[3].default_value = rough * 0.7
        L(rmix.outputs[0], b.inputs["Roughness"])
    else:
        L(mr.outputs["Result"], b.inputs["Roughness"])

    # desgaste nas quinas: aparece o titânio por baixo da pintura
    if desgaste:
        geo = no(nt, "ShaderNodeNewGeometry")
        rp = no(nt, "ShaderNodeValToRGB")
        rp.color_ramp.elements[0].position = 0.53
        rp.color_ramp.elements[1].position = 0.58
        L(geo.outputs["Pointiness"], rp.inputs["Fac"])
        cm = no(nt, "ShaderNodeMix"); cm.data_type = "RGBA"
        L(rp.outputs["Color"], cm.inputs[0])
        cm.inputs[6].default_value = (*cor, 1)
        cm.inputs[7].default_value = (0.55, 0.55, 0.57, 1)
        L(cm.outputs[2], b.inputs["Base Color"])
        mm = no(nt, "ShaderNodeMix"); mm.data_type = "FLOAT"
        L(rp.outputs["Color"], mm.inputs[0]); mm.inputs[2].default_value = metal; mm.inputs[3].default_value = 1.0
        L(mm.outputs[0], b.inputs["Metallic"])
    else:
        b.inputs["Base Color"].default_value = (*cor, 1)
        b.inputs["Metallic"].default_value = metal
    return m


def simples(nome, cor, metal, rough, coat=0.0, emis=None, transm=0.0):
    m = bpy.data.materials.new(nome)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*cor, 1)
    b.inputs["Metallic"].default_value = metal
    b.inputs["Roughness"].default_value = rough
    b.inputs["Coat Weight"].default_value = coat
    if transm:
        b.inputs["Transmission Weight"].default_value = transm
        b.inputs["IOR"].default_value = 1.5
    if emis:
        b.inputs["Emission Color"].default_value = (*emis, 1)
        b.inputs["Emission Strength"].default_value = 0.0
    return m


M_GRAF = pintura("GrafitePintado", (0.030, 0.032, 0.036), metal=0.8, rough=0.34, coat=0.5)
M_ESC = pintura("Escarlate", (0.36, 0.006, 0.012), metal=0.55, rough=0.28, coat=1.0)
M_TIT = pintura("Titanio", (0.42, 0.42, 0.44), metal=1.0, rough=0.24, coat=0.0, desgaste=False)
M_BORR = simples("Borracha", (0.012, 0.012, 0.013), 0.0, 0.72)
M_FORRO = pintura("Forro", (0.018, 0.018, 0.02), metal=0.0, rough=0.85, coat=0.0, desgaste=False, arranhoes=False)
M_LENTE = simples("Lente", (0.02, 0.02, 0.025), 0.0, 0.03, coat=1.0, transm=0.85)
M_LUZ = simples("LuzVisor", (0.1, 0.1, 0.1), 0.0, 0.5, emis=(1.0, 0.93, 0.88))
M_LED = simples("LedEscarlate", (0.1, 0.0, 0.0), 0.0, 0.4, emis=(1.0, 0.06, 0.03))
M_HOLD = bpy.data.materials.new("Recorte")
M_HOLD.use_nodes = True
M_HOLD.node_tree.nodes.clear()
_h = M_HOLD.node_tree.nodes.new("ShaderNodeHoldout")
_o = M_HOLD.node_tree.nodes.new("ShaderNodeOutputMaterial")
M_HOLD.node_tree.links.new(_h.outputs[0], _o.inputs["Surface"])

# ================================================================ casco (fixo)
ABERTURA = [((0, -0.36, 0), (0, 1, 0)), ((0, 0, 0.44), (0, 0, 1)),
            ((0.60, 0, 0), (1, 0, 0)), ((-0.60, 0, 0), (-1, 0, 0)),
            ((0.62, 0, -0.1), (1, 0, -0.3)), ((-0.62, 0, -0.1), (-1, 0, -0.3))]
BASE = ((0, 0, -0.98), (0, 0.25, -1))
CROWN = ((0, 0, 0.38), (0, 0.2, 1))         # lado positivo = acima da linha da coroa


def casco_peca(nome, k, cortes, mats):
    bm = esfera(k)
    limpar(bm, [BASE])
    verts = furar(bm, ABERTURA)
    limpar(bm, cortes)
    return objeto(nome, bm, mats, solid=0.045, sub=1), verts


def inverter(c):
    (co, n) = c
    return (co, (-n[0], -n[1], -n[2]))


gap = 0.012
coroa, _ = casco_peca("Coroa", 1.0, [((0, 0, 0.38 - gap), (0, -0.2, -1))], [M_GRAF, M_FORRO])
_, abertura_pts = casco_peca("Laterais", 1.012, [((0, 0, 0.38 + gap), (0, 0.2, 1)), ((0, 0.24, 0), (0, 1, 0))],
                             [M_GRAF, M_FORRO])
casco_peca("Nuca", 1.006, [((0, 0, 0.38 + gap), (0, 0.2, 1)), ((0, 0.26, 0), (0, -1, 0))], [M_GRAF, M_FORRO])

# faixa escarlate central na coroa
bm = esfera(1.009)
limpar(bm, [((0.06, 0, 0), (1, 0, 0)), ((-0.06, 0, 0), (-1, 0, 0)), ((0, 0, 0.36), (0, -0.2, -1)),
            ((0, -0.30, 0), (0, -1, 0))])
objeto("FaixaCoroa", bm, [M_ESC], solid=0.012, sub=2)

# camada interna (aparece pelas frestas)
bm = esfera(0.955)
limpar(bm, [BASE])
furar(bm, ABERTURA)
objeto("Interno", bm, [M_BORR], solid=0.01, sub=1)

# recorte do rosto
bm = esfera(0.93)
limpar(bm, [((0, -0.22, 0), (0, 1, 0)), ((0, 0, 0.56), (0, 0, 1)), ((0, 0, -1.2), (0, 0, -1)),
            ((0.78, 0, 0), (1, 0, 0)), ((-0.78, 0, 0), (-1, 0, 0))])
objeto("Recorte", bm, [M_HOLD], solid=0, sub=1)

# ================================================================ helpers de detalhe
def sobre(alvo, x, z, afastar=0.006):
    ok, loc, nor, _ = alvo.ray_cast(Vector((x, -6, z)), Vector((0, 1, 0)))
    return (loc + nor * afastar, nor) if ok else (None, None)


def parafuso(loc, nor, pecas, r=0.022):
    for raio, prof, mat, d in ((r * 1.45, 0.006, M_TIT, 0.0), (r, 0.016, M_TIT, 0.006)):
        bpy.ops.mesh.primitive_cylinder_add(vertices=6 if d else 24, radius=raio, depth=prof,
                                            location=loc + nor * d)
        o = bpy.context.active_object
        o.rotation_mode = "QUATERNION"
        o.rotation_quaternion = nor.to_track_quat("Z", "Y")
        bv = o.modifiers.new("bev", "BEVEL"); bv.width, bv.segments = 0.003, 2
        o.data.materials.append(mat)
        pecas.append(o)


def lamina(loc, nor, tam, ang, mat, pecas):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.active_object
    o.scale = tam
    o.rotation_mode = "QUATERNION"
    o.rotation_quaternion = (-nor).to_track_quat("Y", "Z")
    o.rotation_mode = "XYZ"
    o.rotation_euler.rotate_axis("Y", math.radians(ang))
    bv = o.modifiers.new("bev", "BEVEL"); bv.width, bv.segments = 0.004, 3
    o.data.materials.append(mat)
    o.data.shade_smooth()
    pecas.append(o)


def pivo(nome, loc, pecas):
    e = bpy.data.objects.new(nome, None)
    col.objects.link(e)
    e.location = loc
    bpy.context.view_layer.update()
    for p in pecas:
        mw = p.matrix_world.copy()
        p.parent = e
        p.matrix_world = mw
    return e


# ================================================================ placa superior (testa + visor)
LENTE = [((0, -0.40, 0), (0, 1, 0)), ((0.56, 0, 0), (1, 0, 0)), ((-0.56, 0, 0), (-1, 0, 0)),
         ((0, 0, 0.17), (0.04, 0, 1)), ((0, 0, 0.17), (-0.04, 0, 1)),
         ((0, 0, 0.0), (0.12, 0, -1)), ((0, 0, 0.0), (-0.12, 0, -1))]
bm = esfera(1.05)
limpar(bm, [((0, -0.30, 0), (0, 1, 0)), ((0, 0, 0.58), (0, 0, 1)), ((0, 0, -0.26), (0, 0, -1)),
            ((0.70, 0, 0), (1, 0, 0)), ((-0.70, 0, 0), (-1, 0, 0))])
furar(bm, LENTE)
placaA = objeto("PlacaSuperior", bm, [M_GRAF, M_BORR], solid=0.035, sub=2)
pecasA = [placaA]

bm = esfera(1.072)          # sobrancelha escarlate em V
limpar(bm, [((0, -0.25, 0), (0, 1, 0)), ((0, 0, 0.56), (0, 0, 1)), ((0.60, 0, 0), (1, 0, 0)),
            ((-0.60, 0, 0), (-1, 0, 0)), ((0, 0, 0.24), (0.10, 0, -1)), ((0, 0, 0.24), (-0.10, 0, -1))])
pecasA.append(objeto("Sobrancelha", bm, [M_ESC, M_GRAF], solid=0.025, sub=2))

bm = esfera(1.058)          # lente escura
limpar(bm, [inverter(c) for c in LENTE[:1]] and [((0, -0.38, 0), (0, 1, 0))] +
       [((0.575, 0, 0), (1, 0, 0)), ((-0.575, 0, 0), (-1, 0, 0)),
        ((0, 0, 0.185), (0.04, 0, 1)), ((0, 0, 0.185), (-0.04, 0, 1)),
        ((0, 0, -0.015), (0.12, 0, -1)), ((0, 0, -0.015), (-0.12, 0, -1))])
pecasA.append(objeto("Lente", bm, [M_LENTE], solid=0.008, sub=2))

bm = esfera(1.026)          # luz atrás da lente
limpar(bm, [((0, -0.40, 0), (0, 1, 0)), ((0.55, 0, 0), (1, 0, 0)), ((-0.55, 0, 0), (-1, 0, 0)),
            ((0, 0, 0.16), (0.04, 0, 1)), ((0, 0, 0.16), (-0.04, 0, 1)),
            ((0, 0, 0.01), (0.12, 0, -1)), ((0, 0, 0.01), (-0.12, 0, -1))])
pecasA.append(objeto("LuzVisor", bm, [M_LUZ], solid=0.005, sub=1))

for x, z in ((-0.55, 0.40), (0.55, 0.40), (-0.6, -0.15), (0.6, -0.15)):
    loc, nor = sobre(placaA, x, z, 0.004)
    if loc:
        parafuso(loc, nor, pecasA, 0.018)

# ================================================================ placas inferiores (bochechas/queixo)
PLACA_INF_E = [((0, -0.22, 0), (0, 1, 0)), ((0, 0, -0.24), (0, 0, 1)), ((0, 0, -1.07), (0, 0, -1)),
               ((-0.006, 0, 0), (1, 0, 0)), ((-0.74, 0, -0.1), (-1, 0, -0.3))]


def placa_inferior(sinal, nome):
    cortes = PLACA_INF_E if sinal < 0 else espelhar(PLACA_INF_E)
    bm = esfera(1.036)
    limpar(bm, cortes)
    pl = objeto("PlacaInf" + nome, bm, [M_GRAF, M_BORR], solid=0.035, sub=2)
    pecas = [pl]
    # filete escarlate ao longo do queixo
    bm = esfera(1.05)
    limpar(bm, cortes + [((0, 0, -0.80), (0, 0, 1)), ((0, 0, -0.90), (0, 0, -1))])
    pecas.append(objeto("Filete" + nome, bm, [M_ESC], solid=0.01, sub=2))
    # respiradouro lateral: base de borracha + lâminas de titânio
    loc, nor = sobre(pl, sinal * 0.36, -0.55, 0.004)
    if loc:
        lamina(loc, nor, (0.2, 0.01, 0.2), -sinal * 18, M_BORR, pecas)
    for i in range(4):
        loc, nor = sobre(pl, sinal * (0.35 - i * 0.012), -0.45 - i * 0.065, 0.014)
        if loc:
            lamina(loc, nor, (0.19, 0.014, 0.022), -sinal * 18, M_TIT, pecas)
    for x, z in ((0.6, -0.32), (0.2, -0.98)):
        loc, nor = sobre(pl, sinal * x, z, 0.004)
        if loc:
            parafuso(loc, nor, pecas, 0.016)
    return pecas


pecasE = placa_inferior(-1, "E")
pecasD = placa_inferior(1, "D")

# ================================================================ orelhas (mecanismo)
for s in (-1, 1):
    base_x = s * 0.905
    rot = (0, math.radians(90), 0)
    for raio, prof, mat, dx in ((0.19, 0.05, M_GRAF, 0.0), (0.15, 0.03, M_ESC, 0.03),
                                (0.09, 0.03, M_TIT, 0.05)):
        bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=raio, depth=prof,
                                            location=(base_x + s * dx, 0.02, -0.02), rotation=rot)
        o = bpy.context.active_object
        bv = o.modifiers.new("bev", "BEVEL"); bv.width, bv.segments = 0.01, 3
        o.data.materials.append(mat); o.data.shade_smooth()
    bpy.ops.mesh.primitive_torus_add(major_radius=0.12, minor_radius=0.008,
                                     location=(base_x + s * 0.047, 0.02, -0.02), rotation=rot)
    o = bpy.context.active_object
    o.data.materials.append(M_LED); o.data.shade_smooth()

# ================================================================ pescoço, gola e ombros
bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=0.43, depth=0.7, location=(0, 0.05, -1.05))
pesc = bpy.context.active_object
pesc.data.materials.append(M_BORR); pesc.data.shade_smooth()
for z in (-0.95, -1.03, -1.11):
    bpy.ops.mesh.primitive_torus_add(major_radius=0.44, minor_radius=0.022, location=(0, 0.05, z))
    bpy.context.active_object.data.materials.append(M_BORR)
    bpy.context.active_object.data.shade_smooth()
bpy.ops.mesh.primitive_torus_add(major_radius=0.56, minor_radius=0.045, location=(0, 0.05, -1.24))
bpy.context.active_object.data.materials.append(M_TIT); bpy.context.active_object.data.shade_smooth()

# ================================================================ pivôs e animação
pivA = pivo("PivoSuperior", (0, 0, 0), pecasA)
pivE = pivo("PivoInfE", (0, 0, 0), pecasE)
pivD = pivo("PivoInfD", (0, 0, 0), pecasD)


def chaves(obj, lista):
    """lista de (quadro, loc, rot_graus_xyz)"""
    for f, loc, rot in lista:
        obj.location = loc
        obj.rotation_euler = [math.radians(r) for r in rot]
        obj.keyframe_insert("location", frame=f)
        obj.keyframe_insert("rotation_euler", frame=f)


chaves(pivA, [(1, (0, 0, 0), (0, 0, 0)), (38, (0, 0, 0), (0, 0, 0)),
              (41, (0, -0.025, 0.004), (0, 0, 0)), (54, (0, -0.025, 0.004), (-3, 0, 0)),
              (78, (0, 0, 0.0), (-108, 0, 0)), (84, (0, 0, 0.0), (-103, 0, 0)),
              (90, (0, 0, 0.0), (-105, 0, 0))])
for piv, s in ((pivE, -1), (pivD, 1)):
    for f, loc, rot, esc in ((1, (0, 0, 0), 0, 1.0), (38, (0, 0, 0), 0, 1.0),
                             (41, (s * 0.01, -0.022, -0.008), 0, 1.0),
                             (46, (s * 0.025, -0.02, -0.015), 0, 1.02),
                             (66, (0, 0, -0.015), s * 104, 1.03),
                             (72, (0, 0, -0.015), s * 99, 1.03),
                             (78, (0, 0, -0.015), s * 101, 1.03)):
        piv.location = loc
        piv.rotation_euler = (0, 0, math.radians(rot))
        piv.scale = (esc, esc, esc)
        for pr_ in ("location", "rotation_euler", "scale"):
            piv.keyframe_insert(pr_, frame=f)


def emis(mat, pares):
    sock = mat.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"]
    for f, v in pares:
        sock.default_value = v
        sock.keyframe_insert("default_value", frame=f)


emis(M_LUZ, [(1, 0), (16, 0), (18, 25), (19, 2), (21, 30), (22, 4), (26, 40), (60, 40), (80, 6), (FIM, 6)])
emis(M_LED, [(1, 0), (24, 0), (32, 18), (FIM, 18)])

scn.frame_start, scn.frame_end = 1, FIM
scn.render.fps = FPS

# ================================================================ mundo e luzes de estúdio
world = bpy.data.worlds.new("Estudio")
scn.world = world
world.use_nodes = True
wn, wl = world.node_tree.nodes, world.node_tree.links
wn.clear()
tc = wn.new("ShaderNodeTexCoord")
sep = wn.new("ShaderNodeSeparateXYZ"); wl.new(tc.outputs["Generated"], sep.inputs[0])
rz = wn.new("ShaderNodeValToRGB"); e = rz.color_ramp.elements
e[0].position, e[0].color = 0.0, (0.003, 0.003, 0.003, 1)
e[1].position, e[1].color = 1.0, (1.4, 1.38, 1.35, 1)
for pos, v in ((0.12, 0.003), (0.20, 0.9), (0.30, 0.006), (0.80, 0.006), (0.92, 1.4)):
    el = e.new(pos); el.color = (v, v * 0.98, v * 0.96, 1)
wl.new(sep.outputs["Z"], rz.inputs[0])
ab = wn.new("ShaderNodeMath"); ab.operation = "ABSOLUTE"; wl.new(sep.outputs["X"], ab.inputs[0])
rx = wn.new("ShaderNodeValToRGB"); e = rx.color_ramp.elements
e[0].position, e[0].color = 0.84, (0, 0, 0, 1)
e[1].position, e[1].color = 0.93, (0.9, 0.88, 0.86, 1)
wl.new(ab.outputs[0], rx.inputs[0])
mix = wn.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.blend_type = "ADD"
mix.inputs["Factor"].default_value = 1.0
wl.new(rz.outputs["Color"], mix.inputs[6]); wl.new(rx.outputs["Color"], mix.inputs[7])
bg = wn.new("ShaderNodeBackground"); bg.inputs["Strength"].default_value = 0.8
wl.new(mix.outputs[2], bg.inputs["Color"])
wo = wn.new("ShaderNodeOutputWorld"); wl.new(bg.outputs[0], wo.inputs["Surface"])


def luz(nome, loc, energia, cor, tam=3.0):
    d = bpy.data.lights.new(nome, "AREA")
    d.energy, d.color, d.size = energia, cor, tam
    o = bpy.data.objects.new(nome, d)
    col.objects.link(o)
    o.location = loc
    o.rotation_euler = (Vector((0, 0, -0.3)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()


luz("Principal", (-3.5, -4.5, 3.8), 1000, (1, 0.96, 0.92), 3.5)
luz("ContornoD", (4.0, 2.8, 1.6), 1400, (0.85, 0.9, 1.0), 2.0)
luz("ContornoE", (-4.0, 2.8, 1.0), 1100, (1, 0.2, 0.15), 2.0)
luz("Topo", (0, 1.5, 5.0), 500, (1, 1, 1), 3.0)
luz("Preenchimento", (2.5, -5.0, -1.5), 120, (0.9, 0.92, 1.0), 4.0)

# ================================================================ câmera
alvo = bpy.data.objects.new("Alvo", None); col.objects.link(alvo)
alvo.location = (0, 0, -0.22)
cd = bpy.data.cameras.new("Camera")
cd.lens, cd.sensor_fit, cd.sensor_height = 62, "VERTICAL", 24
cd.dof.use_dof = True
cd.dof.focus_object = None
cd.dof.focus_distance = 7.75
cd.dof.aperture_fstop = 0.9
cam = bpy.data.objects.new("Camera", cd); col.objects.link(cam)
cam.location = (0, -8.8, -0.05)
c = cam.constraints.new("TRACK_TO"); c.target = alvo
c.track_axis, c.up_axis = "TRACK_NEGATIVE_Z", "UP_Y"
scn.camera = cam

# ================================================================ render (Cycles + GPU)
scn.render.engine = "CYCLES"
try:
    pr = bpy.context.preferences.addons["cycles"].preferences
    for tipo in ("OPTIX", "CUDA"):
        try:
            pr.compute_device_type = tipo
            pr.get_devices()
            if any(d.type == tipo for d in pr.devices):
                break
        except Exception:
            pass
    for d in pr.devices:
        d.use = d.type != "CPU"
    scn.cycles.device = "GPU"
except Exception as ex:
    print("GPU indisponível:", ex)
scn.cycles.samples = 24 if MODO == "teste" else 40
scn.cycles.use_adaptive_sampling = True
scn.cycles.adaptive_threshold = 0.02
scn.cycles.use_denoising = True
scn.cycles.max_bounces = 8
scn.render.use_motion_blur = MODO != "teste"
scn.render.motion_blur_shutter = 0.45
scn.render.resolution_x, scn.render.resolution_y = W, H
scn.render.resolution_percentage = 100
scn.render.film_transparent = True
try:
    scn.view_settings.view_transform = "AgX"
    scn.view_settings.look = "AgX - Medium High Contrast"
except Exception:
    pass

bpy.context.view_layer.update()
scn.frame_set(FIM)
pts = [world_to_camera_view(scn, cam, p) for p in abertura_pts]
xs = [p.x for p in pts]; ys = [1 - p.y for p in pts]
info = {"frames": FIM, "fps": FPS, "w": W, "h": H,
        "rosto": {"x0": min(xs), "x1": max(xs), "y0": min(ys), "y1": max(ys)}}
with open(os.path.join(OUT, "info.json"), "w") as fh:
    json.dump(info, fh, indent=2)
print("INFO", info)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "capacete_egide.blend"))

if MODO == "teste":
    scn.render.image_settings.file_format = "PNG"
    for f in QUADROS_TESTE:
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
    ims.quality = 85
    scn.render.filepath = os.path.join(OUT, "frames", "f_")
    bpy.ops.render.render(animation=True)
print("PRONTO")
