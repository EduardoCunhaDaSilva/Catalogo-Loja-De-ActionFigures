"""
Separa a máscara (faceplate dourada + luz dos olhos) do modelo.glb e cria a
animação "AbrirMascara" (a máscara se solta e sobe por cima do capacete).

Uso:
  blender -b -P mascara.py -- <modelo.glb> <saida.glb> [pasta_previas]
Se pasta_previas for passada, renderiza alguns quadros da animação para conferir.
"""
import bpy, bmesh, sys, math, os
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
ENTRADA, SAIDA = argv[0], argv[1]
PREVIAS = argv[2] if len(argv) > 2 else None

FPS, FIM = 24, 36          # animação de 1,5 s
DOBRADICA = Vector((0, -0.03, 1.68))   # eixo de giro da máscara (coords Blender: frente = -Y)

bpy.ops.wm.read_factory_settings(use_empty=True)
scn = bpy.context.scene
bpy.ops.import_scene.gltf(filepath=ENTRADA)
for o in list(scn.objects):
    if o.type == 'MESH':
        o.data.update()


def componentes(o, pred):
    """índices dos vértices dos pedaços soltos (coords de mundo) que satisfazem pred(min, max)"""
    M = o.matrix_world
    bm = bmesh.new(); bm.from_mesh(o.data); bm.verts.ensure_lookup_table()
    vistos, sel = set(), []
    for v in bm.verts:
        if v.index in vistos: continue
        pilha, comp = [v], []
        vistos.add(v.index)
        while pilha:
            a = pilha.pop(); comp.append(a.index)
            for e in a.link_edges:
                b = e.other_vert(a)
                if b.index not in vistos: vistos.add(b.index); pilha.append(b)
        ws = [M @ bm.verts[i].co for i in comp]
        mn = Vector((min(w.x for w in ws), min(w.y for w in ws), min(w.z for w in ws)))
        mx = Vector((max(w.x for w in ws), max(w.y for w in ws), max(w.z for w in ws)))
        if pred(mn, mx): sel += comp
    bm.free()
    return set(sel)


def apagar(o, idx, manter):
    """manter=True apaga tudo MENOS idx; manter=False apaga idx"""
    bm = bmesh.new(); bm.from_mesh(o.data); bm.verts.ensure_lookup_table()
    alvo = [v for v in bm.verts if (v.index in idx) != manter]
    bmesh.ops.delete(bm, geom=alvo, context='VERTS')
    bm.to_mesh(o.data); bm.free(); o.data.update()


def separar(o, pred, nome):
    idx = componentes(o, pred)
    if not idx: raise SystemExit("nada encontrado para " + nome)
    novo = o.copy(); novo.data = o.data.copy(); novo.name = nome
    for c in o.users_collection: c.objects.link(novo)
    apagar(novo, idx, manter=True)
    apagar(o, idx, manter=False)
    print("SEPAROU", nome, len(novo.data.vertices), "vertices")
    return novo


malhas = [o for o in scn.objects if o.type == 'MESH']
ouro = next(o for o in malhas if o.material_slots and o.material_slots[0].material
            and o.material_slots[0].material.name == 'Mat.2'
            and any((o.matrix_world @ Vector(c)).z > 1.6 for c in o.bound_box))
olhos = next(o for o in malhas if o.material_slots and o.material_slots[0].material
             and o.material_slots[0].material.name == 'material_3')

mascara = separar(ouro, lambda mn, mx: mn.z > 1.55 and mx.y < -0.09 and abs(mn.x) < 0.09, "Mascara")
luz = separar(olhos, lambda mn, mx: mn.z > 1.6 and mx.y < -0.1, "MascaraOlhos")

# ---------------------------------------------------------------- pivô + animação
pivo = bpy.data.objects.new("MascaraPivo", None)
scn.collection.objects.link(pivo)
pivo.location = DOBRADICA
bpy.context.view_layer.update()
pai = mascara.parent
if pai: pivo.parent = pai; pivo.matrix_world = __import__('mathutils').Matrix.Translation(DOBRADICA); bpy.context.view_layer.update()
for o in (mascara, luz):
    mw = o.matrix_world.copy()
    o.parent = pivo
    o.matrix_world = mw

scn.render.fps = FPS
scn.frame_start, scn.frame_end = 1, FIM
base_loc = pivo.location.copy()
base_rot = pivo.rotation_euler.copy()


def chave(f, frente=0.0, sobe=0.0, ang=0.0):
    # deslocamentos em coords de mundo convertidos para o espaço do pai
    M = pivo.parent.matrix_world.to_3x3().inverted() if pivo.parent else None
    d = Vector((0, -frente, sobe))
    if M: d = M @ d
    pivo.location = base_loc + d
    r = base_rot.copy(); r.x += math.radians(ang) if not pivo.parent else 0
    pivo.rotation_euler = r
    if pivo.parent:
        # gira em torno do X de mundo
        from mathutils import Matrix
        pm = pivo.parent.matrix_world.to_3x3()
        rot_mundo = Matrix.Rotation(math.radians(ang), 3, 'X')
        local = (pm.inverted() @ rot_mundo @ pm)
        pivo.rotation_euler = (local @ base_rot.to_matrix()).to_euler('XYZ', base_rot)
    pivo.keyframe_insert("location", frame=f)
    pivo.keyframe_insert("rotation_euler", frame=f)


chave(1)
chave(8, frente=0.02, sobe=0.004)              # destrava e sai um pouco para frente
chave(30, frente=0.006, sobe=0.004, ang=-98)    # sobe por cima do capacete
chave(FIM, frente=0.004, sobe=-0.002, ang=-95)    # assenta
for fc in pivo.animation_data.action.fcurves if hasattr(pivo.animation_data.action, "fcurves") else []:
    for k in fc.keyframe_points: k.interpolation = 'BEZIER'
pivo.animation_data.action.name = "AbrirMascara"

# ---------------------------------------------------------------- prévias
if PREVIAS:
    os.makedirs(PREVIAS, exist_ok=True)
    w = bpy.data.worlds.new("w"); scn.world = w; w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[1].default_value = 0.6
    for rot, e in [((50, 0, -30), 3), ((60, 0, 150), 2)]:
        l = bpy.data.lights.new("s", 'SUN'); l.energy = e
        lo = bpy.data.objects.new("s", l); lo.rotation_euler = [math.radians(a) for a in rot]
        scn.collection.objects.link(lo)
    cd = bpy.data.cameras.new("c"); cd.lens = 50
    cam = bpy.data.objects.new("c", cd); scn.collection.objects.link(cam); scn.camera = cam
    scn.render.resolution_x = scn.render.resolution_y = 400
    for f in (1, 8, 18, 30, FIM):
        scn.frame_set(f)
        for nome, pos in (("frente", (0, -0.8, 1.7)), ("lado", (-0.75, -0.25, 1.72))):
            cam.location = pos
            cam.rotation_euler = (Vector((0, -0.02, 1.68)) - Vector(pos)).to_track_quat('-Z', 'Y').to_euler()
            scn.render.filepath = os.path.join(PREVIAS, f"f{f:02d}_{nome}.png")
            bpy.ops.render.render(write_still=True)
    scn.frame_set(1)

# ---------------------------------------------------------------- exporta
bpy.ops.export_scene.gltf(filepath=SAIDA, export_format='GLB', export_animations=True,
                          export_frame_range=True, export_force_sampling=True,
                          export_lights=False, export_cameras=False)
print("EXPORTOU", SAIDA)
