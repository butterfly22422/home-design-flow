"""在 Blender 里按 plan.json 建模，并按 views.json 出白模图。

用法（不打开界面）：
  blender -b --factory-startup -P blender_build_render.py -- plan.json views.json 输出目录 [--engine eevee|cycles] [--res 1600x1000]
输出：模型.blend、可选 --glb 输出模型.glb、白模图/<视角名>.png

只用 Blender 自带的 Python，不依赖其他包。墙按洞口切成几段方块来拼，不用布尔运算，结果稳定。
"""
import json
import math
import sys
from pathlib import Path

import bpy
import re
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from draft import validate
from plan_lib import load, load_views

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
if len(argv) < 3:
    raise SystemExit("用法：blender -b --factory-startup -P blender_build_render.py -- plan.json views.json 输出目录")
plan_path, views_path, out_dir = Path(argv[0]), Path(argv[1]), Path(argv[2])
engine = "cycles"
res = (1600, 1000)
if "--engine" in argv:
    engine = argv[argv.index("--engine") + 1]
if "--res" in argv:
    res = tuple(int(v) for v in argv[argv.index("--res") + 1].split("x"))

plan = load(plan_path)
views = load_views(views_path)
if not bpy.app.background or bpy.data.filepath or "--factory-startup" not in sys.argv:
    raise ValueError("仅限独立空白后台场景")
if plan.get("units") != "mm":
    raise ValueError("建模前需校准毫米比例")
validate(plan, model=True)
if not views or not plan.get("rooms"):
    raise ValueError("请提供机位和房间轮廓")
ids=set()
for view in views:
    key=view["name"].upper()
    if not re.fullmatch(r"[A-Z0-9_-]{1,40}",key) or key in ids or re.fullmatch(r"CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9]",key):
        raise ValueError("请用 V01、V02 等不同机位名")
    ids.add(key)
    if view["position"] == view["look_at"] or not (0 < view["eye_height"] < plan.get("defaults",{}).get("wall_height",2800)):
        raise ValueError("无法确定相机方向或高度错误")
out_dir=out_dir.resolve()
out_dir.mkdir(parents=True,exist_ok=False)
(out_dir / "model-input.json").write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding="utf-8")
d = plan.get("defaults", {})
H = d.get("wall_height", 2800)
M = 0.001  # mm → m

for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
scene = bpy.context.scene


def material(name, rgb, rough=0.8, alpha=1.0, transmission=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*rgb, 1)
    bsdf.inputs["Roughness"].default_value = rough
    if transmission:
        bsdf.inputs["Transmission Weight"].default_value = transmission
        bsdf.inputs["Alpha"].default_value = alpha
        if hasattr(m, "surface_render_method"):
            m.surface_render_method = "BLENDED"
    return m


MAT_WALL = material("墙面", (0.86, 0.85, 0.82))
MAT_FLOOR = material("地面", (0.62, 0.52, 0.42), 0.6)
MAT_CEIL = material("顶面", (0.93, 0.93, 0.92))
MAT_GLASS = material("玻璃", (0.85, 0.92, 0.95), 0.05, alpha=0.25, transmission=1.0)

collection = bpy.data.collections.new("户型模型")
scene.collection.children.link(collection)


def box_object(name, corners2d, z0, z1, mat):
    """corners2d：4 个平面角点（mm），z0/z1：底和顶（mm）。"""
    verts = [(x * M, y * M, z0 * M) for x, y in corners2d] + [(x * M, y * M, z1 * M) for x, y in corners2d]
    faces = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(mat)
    collection.objects.link(obj)
    return obj


def flat_object(name, polygon, z, mat, flip=False):
    pts = polygon[::-1] if flip else polygon
    verts = [(x * M, y * M, z * M) for x, y in pts]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], [tuple(range(len(verts)))])
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(mat)
    collection.objects.link(obj)
    return obj


class W:
    def __init__(self, raw):
        self.id = raw["id"]
        self.extend = raw.get("exterior") and not raw.get("free_end")
        self.s, self.e, self.t = raw["start"], raw["end"], raw["thickness"]
        dx, dy = self.e[0] - self.s[0], self.e[1] - self.s[1]
        self.L = math.hypot(dx, dy)
        self.u = (dx / self.L, dy / self.L)
        self.n = (-self.u[1], self.u[0])

    def p(self, a, c=0.0):
        return (self.s[0] + self.u[0] * a + self.n[0] * c, self.s[1] + self.u[1] * a + self.n[1] * c)

    def rect(self, a, b, shrink=0.0):
        h = self.t / 2 - shrink
        return [self.p(a, -h), self.p(b, -h), self.p(b, h), self.p(a, h)]


walls = {w["id"]: W(w) for w in plan["walls"]}
openings = {}
for o in plan.get("openings", []):
    o = dict(o)
    if o.get("type") == "window":
        o.setdefault("sill", d.get("window_sill", 900))
        o.setdefault("head", d.get("window_head", 2400))
    else:
        o.setdefault("sill", 0)
        o.setdefault("head", d.get("door_head", 2100))
    openings.setdefault(o["wall"], []).append(o)

# 墙：沿墙长切段。洞口处只做窗下墙和过梁，其余整高。两端外延半个墙厚补齐转角。
for wid, w in walls.items():
    ops = sorted(openings.get(wid, []), key=lambda o: o["offset"])
    extension = w.t / 2 if w.extend else 0
    cursor = -extension
    for i, o in enumerate(ops):
        a, b = o["offset"], o["offset"] + o["width"]
        if a > cursor:
            box_object(f"{wid}_墙段{i}", w.rect(cursor, a), 0, H, MAT_WALL)
        if o["sill"] > 0:
            box_object(f"{wid}_{o['id']}_窗下墙", w.rect(a, b), 0, o["sill"], MAT_WALL)
        if o["head"] < H:
            box_object(f"{wid}_{o['id']}_过梁", w.rect(a, b), o["head"], H, MAT_WALL)
        if o.get("type") == "window":
            box_object(f"{o['id']}_玻璃", w.rect(a, b, shrink=w.t / 2 - 6), o["sill"], o["head"], MAT_GLASS)
        cursor = b
    end = w.L + extension
    if end > cursor:
        box_object(f"{wid}_墙段末", w.rect(cursor, end), 0, H, MAT_WALL)

# 地面和顶面：按房间多边形；没有房间时用墙的外包矩形
rooms = plan.get("rooms") or []
if not rooms:
    xs = [p[0] for w in walls.values() for p in (w.s, w.e)]
    ys = [p[1] for w in walls.values() for p in (w.s, w.e)]
    rooms = [{"name": "全部", "polygon": [[min(xs), min(ys)], [max(xs), min(ys)], [max(xs), max(ys)], [min(xs), max(ys)]]}]
for r in rooms:
    poly = r["polygon"]
    flat_object(f"{r['name']}_地面", poly, 0, MAT_FLOOR)
    flat_object(f"{r['name']}_顶面", poly, H, MAT_CEIL, flip=True)
    # 每个房间一盏顶部面光，保证白模室内看得清；这是出图用的辅助光，不代表真实灯位
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    light = bpy.data.lights.new(f"{r['name']}_顶光", "AREA")
    light.shape = "RECTANGLE"
    light.size, light.size_y = (max(xs) - min(xs)) * M * 0.7, (max(ys) - min(ys)) * M * 0.7
    light.energy = 18 * (max(xs) - min(xs)) * (max(ys) - min(ys)) * M * M
    lo = bpy.data.objects.new(light.name, light)
    lo.location = (sum(xs) / len(xs) * M, sum(ys) / len(ys) * M, (H - 40) * M)
    collection.objects.link(lo)

sun = bpy.data.lights.new("太阳", "SUN")
sun.energy = 3.0
sun_obj = bpy.data.objects.new("太阳", sun)
sun_obj.rotation_euler = (math.radians(50), 0, math.radians(plan.get("sun_azimuth_deg", 210)))
collection.objects.link(sun_obj)
world = bpy.data.worlds.new("天空")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.75, 0.82, 0.9, 1)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.8
scene.world = world

# 渲染设置
if engine == "cycles":
    scene.render.engine = "CYCLES"
    scene.cycles.samples = int(argv[argv.index("--samples")+1]) if "--samples" in argv else 32
    scene.cycles.use_denoising = True
else:
    for name in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
        try:
            scene.render.engine = name
            break
        except TypeError:
            continue
    if hasattr(getattr(scene,"eevee",None), "use_raytracing"):
        scene.eevee.use_raytracing = True
scene.render.resolution_x, scene.render.resolution_y = res
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
try:
    scene.view_settings.look = "AgX - Medium High Contrast"
except TypeError:
    pass

out_dir.mkdir(parents=True, exist_ok=True)
(out_dir / "白模图").mkdir(exist_ok=True)
for v in views:
    px, py = v["position"]
    tx, ty = v["look_at"]
    cam_data = bpy.data.cameras.new(v["name"])
    cam_data.lens = v["lens_mm"]
    cam_data.sensor_width = 36
    cam_data.shift_y = v.get("shift_y", 0.0)
    cam_data.clip_start = 0.05
    cam = bpy.data.objects.new(v["name"], cam_data)
    cam.location = (px * M, py * M, v["eye_height"] * M)
    # 正面与斜向构图均只旋转水平角，保持竖线平行。
    cam.rotation_euler = (math.radians(90), 0, math.atan2(ty - py, tx - px) - math.radians(90))
    collection.objects.link(cam)
    scene.camera = cam
    scene.render.filepath = str(out_dir / "白模图" / f"{v['name']}.png")
    bpy.ops.render.render(write_still=True)
    print(f"已渲染 {v['name']}")

bpy.ops.wm.save_as_mainfile(filepath=str(out_dir / "模型.blend"))
if "--glb" in argv:
    bpy.ops.export_scene.gltf(filepath=str(out_dir / "模型.glb"), export_format="GLB", export_lights=False, export_cameras=False)

(out_dir / "views.json").write_text(json.dumps(views, ensure_ascii=False, indent=2), encoding="utf-8")
print("完成：", out_dir)
print("下一步建议：先核对", "、".join(v["name"] for v in views), "的主体、门窗竖线和遮挡，再按确认的机位细化家具与材质。")
