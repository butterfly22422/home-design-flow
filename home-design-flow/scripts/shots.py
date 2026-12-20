"""Blender-only helpers. Keep one scene and vary only cameras and render quality."""

import bpy
import json
import math
import re
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view


def snapshot(scene):
    objects = {}
    for o in scene.objects:
        if o.type not in {"MESH", "LIGHT", "CURVE"} or o.hide_render:
            continue
        objects[o.name] = dict(
            size=list(o.dimensions),
            world=[list(row) for row in o.matrix_world],
            materials=[s.material.name if s.material else None for s in o.material_slots],
        )
    colors = {}
    for m in bpy.data.materials:
        if m.node_tree:
            colors[m.name] = [
                list(n.inputs["Base Color"].default_value)
                for n in m.node_tree.nodes
                if n.type == "BSDF_PRINCIPLED"
            ]
    return dict(
        objects=objects,
        colors=colors,
        textures={i.name: i.filepath for i in bpy.data.images if i.filepath},
        exposure=scene.view_settings.exposure,
        transform=scene.view_settings.view_transform,
    )


def review(scene, cam, view, previous):
    warnings = []
    matrix = cam.matrix_world
    pos = matrix.translation
    forward = matrix.to_quaternion() @ Vector((0, 0, -1))
    for name, p, f in previous:
        if (p - pos).length < 0.5 and f.angle(forward) < math.radians(10):
            warnings.append("构图可能重复 " + name)
    previous.append((view["name"], pos.copy(), forward.copy()))
    if cam.data.lens < 28:
        warnings.append("广角已授权，检查画边家具拉伸")
    graph = bpy.context.evaluated_depsgraph_get()
    distance = math.dist(view["position"], view["look_at"]) / 1000
    hit, point, _, _, obj, _ = scene.ray_cast(graph, pos, forward, distance=max(0.01, distance - 0.2))
    if hit:
        warnings.append("中心视线提前遇到 " + obj.name + "，核对是否遮挡主体")
    # Check prominent foreground objects too, including those omitted from the brief.
    if not view.get("composition_locked") and view.get("shift_y") == 0:
        warnings.append("已收回上移保留主体，请检查是否需要后退或稍开广角")
    targets = set(view.get("subjects", []))
    for ob in scene.objects:
        if ob.type != "MESH" or ob.hide_render or ob.name in targets:
            continue
        if not re.search(
            r"沙发|茶几|桌|椅|柜|吊灯|床|sofa|table|chair|cabinet|pendant|bed", ob.name, re.I
        ):
            continue
        corners = [world_to_camera_view(scene, cam, ob.matrix_world @ Vector(p)) for p in ob.bound_box]
        xs, ys = [p.x for p in corners], [p.y for p in corners]
        if (
            all(p.z <= 0 for p in corners)
            or max(xs) <= 0
            or min(xs) >= 1
            or max(ys) <= 0
            or min(ys) >= 1
        ):
            continue
        if min(xs) < 0 or max(xs) > 1 or min(ys) < 0 or max(ys) > 1:
            warnings.append(ob.name + " 部分出画，请检查前景裁切")
    for name in sorted(targets):
        ob = scene.objects.get(name)
        if ob is None or ob.type != "MESH":
            continue
        center = ob.matrix_world @ (sum((Vector(p) for p in ob.bound_box), Vector()) / 8)
        delta = center - pos
        if delta.length < 0.01:
            continue
        hit, _, _, _, blocker, _ = scene.ray_cast(graph, pos, delta.normalized(), distance=delta.length)
        if hit and blocker.name != name:
            warnings.append(name + " 中心被 " + blocker.name + " 遮挡，请核对前后关系")
    for name in sorted(targets):
        ob = scene.objects.get(name)
        if not ob:
            warnings.append("未找到主体 " + name)
            continue
        pts = [world_to_camera_view(scene, cam, ob.matrix_world @ Vector(p)) for p in ob.bound_box]
        if any(p.z <= 0 or min(p.x, p.y) < 0.025 or max(p.x, p.y) > 0.975 for p in pts):
            warnings.append(name + " 靠近画边或被裁切")
    if not targets:
        warnings.append("未指定主体，需看预览核对家具裁切")
    return warnings


def preview(scene, views, out, collection):
    if not views:
        raise ValueError("至少需要一个候选机位")
    if abs(scene.unit_settings.scale_length - 1) > 1e-6:
        raise ValueError("请先在副本中校准为 1 Blender 单位等于 1 米")
    previous, used = [], set()
    for v in views:
        name = v["name"]
        if not re.fullmatch(r"V[0-9]{2,5}", name) or name in used:
            raise ValueError("请用 V01、V02 等唯一机位名")
        used.add(name)
        px, py = v["position"]
        tx, ty = v["look_at"]
        data = bpy.data.cameras.new(name)
        data.sensor_width = 36
        data.lens = v["lens_mm"]
        data.shift_y = v.get("shift_y", 0.0)
        data.clip_start = 0.05
        cam = bpy.data.objects.new(name, data)
        cam.location = (px / 1000, py / 1000, (v["floor_z_mm"] + v["eye_height"]) / 1000)
        cam.rotation_euler = (math.pi / 2, 0, math.atan2(ty - py, tx - px) - math.pi / 2)
        collection.objects.link(cam)
        scene.camera = cam
        bpy.context.view_layer.update()
        # Back off the upward shift if a key object would lose its lower edge.
        # Never shift down to disguise a shot that requires repositioning.
        if not v.get("composition_locked") and data.shift_y > 0:
            aspect = scene.render.resolution_x / scene.render.resolution_y
            bottom = 1.0
            for key in v.get("subjects", []):
                ob = scene.objects.get(key)
                if ob and ob.type == "MESH":
                    for pt in ob.bound_box:
                        q = world_to_camera_view(scene, cam, ob.matrix_world @ Vector(pt))
                        if q.z > 0:
                            bottom = min(bottom, q.y)
            if bottom < 0.03:
                data.shift_y = max(0.0, data.shift_y - (0.03 - bottom) / aspect)
                bpy.context.view_layer.update()
        v["shift_y"] = round(data.shift_y, 6)
        v["horizon_from_top"] = round(
            1 - world_to_camera_view(scene, cam, Vector((tx / 1000, ty / 1000, cam.location.z))).y, 5
        )
        v["camera"] = cam.name
        v["review"] = review(scene, cam, v, previous)
        print(name, " / ".join(v["review"]) or "请核对预览")
        render(scene, out, name)
    (out / "views.json").write_text(json.dumps(views, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "scene.json").write_text(json.dumps(snapshot(scene), ensure_ascii=False), encoding="utf-8")


def render(scene, out, name):
    scene.render.filepath = str(out / (name + ".png"))
    scene.render.image_settings.file_format = "PNG"
    scene.render.use_file_extension = True
    scene.render.use_border = False
    scene.render.use_multiview = False
    scene.render.use_compositing = False
    scene.render.use_sequencer = False
    bpy.ops.render.render(write_still=True)
