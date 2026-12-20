"""Run in background on an existing Blender model. Never change the source file."""

import bpy
import re
import sys
import json
import hashlib
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from plan_lib import load_views
from shots import preview, render, snapshot

if not bpy.app.background or not bpy.data.filepath or "--disable-autoexec" not in sys.argv:
    raise ValueError("仅允许后台载入模型副本，需 --disable-autoexec")
args = sys.argv[sys.argv.index("--") + 1 :]
mode, arg, folder = [a for a in args if a != "--wide-approved"]
root = Path(bpy.data.filepath).parent
out = Path(folder).resolve()
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.use_denoising = True
scene.render.resolution_percentage = 100
scene.render.pixel_aspect_x = scene.render.pixel_aspect_y = 1


def checksum(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


if mode == "preview":
    views = load_views(arg)
    if any(v["lens_mm"] < 28 for v in views) and "--wide-approved" not in sys.argv:
        raise ValueError("广角需设计师先同意")
    scene.render.resolution_x, scene.render.resolution_y = 640, 400
    scene.cycles.samples = 4
    out.mkdir(parents=True, exist_ok=False)
    preview(scene, views, out, scene.collection)
    saved = out / "机位.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(saved), relative_remap=True)
    (out / "approval-source.txt").write_text(
        checksum(saved) + " " + checksum(out / "views.json"), encoding="ascii"
    )
elif mode == "confirmed":
    stamp = checksum(Path(bpy.data.filepath)) + " " + checksum(root / "views.json")
    if stamp != (root / "approval-source.txt").read_text(encoding="ascii"):
        raise ValueError("模型或相机记录已变，请先重出预览")
    views = {v["name"]: v for v in json.loads((root / "views.json").read_text(encoding="utf-8"))}
    requested = list(dict.fromkeys(arg.split(",")))
    if not requested or not all(re.fullmatch(r"V[0-9]{2,5}", n) and n in views for n in requested):
        raise ValueError("只可精渲已确认的预览编号")
    reference = json.loads((root / "scene.json").read_text(encoding="utf-8"))
    current = snapshot(scene)
    # Texture paths may be remapped when saving a copy. Compare stable texture identities.
    if (
        reference["objects"] != current["objects"]
        or reference["colors"] != current["colors"]
        or set(reference["textures"]) != set(current["textures"])
        or reference["exposure"] != current["exposure"]
        or reference["transform"] != current["transform"]
    ):
        raise ValueError("场景对象、材质或曝光发生变化，请重新检查预览")
    scene.cycles.samples = 48
    scene.render.resolution_x, scene.render.resolution_y = 1920, 1200
    out.mkdir(parents=True, exist_ok=False)
    for name in requested:
        scene.camera = scene.objects[views[name]["camera"]]
        render(scene, out, name)
    (out / "confirmed.json").write_text(
        json.dumps([views[n] for n in requested], ensure_ascii=False), encoding="utf-8"
    )
    (out / "scene.json").write_text(json.dumps(snapshot(scene), ensure_ascii=False), encoding="utf-8")
else:
    raise ValueError("先 preview，待设计师选定后再 confirmed")
