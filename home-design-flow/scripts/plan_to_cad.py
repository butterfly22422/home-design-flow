"""plan.json → CAD（DXF）+ 预览图。

用法：python plan_to_cad.py plan.json --out 输出目录 [--draft] [--views views.json]
输出：
  平面图.dxf        墙体填充、门窗、外墙三道尺寸、房间名、待确认说明
  平面图_预览.png   DXF 的渲染预览
传入 --views 时另存选点底图和视角示意。
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import plan_lib as pl  # noqa: E402

FONT_CANDIDATES = ["PingFang SC", "Hiragino Sans GB", "Heiti SC", "Arial Unicode MS", "Noto Sans CJK SC", "Microsoft YaHei"]


def build_dxf(data, path, *, include_height=True):
    import ezdxf
    from ezdxf import units
    from ezdxf.enums import TextEntityAlignment

    doc = ezdxf.new("R2013", setup=True, units=units.MM)
    doc.header["$MEASUREMENT"] = 1
    msp = doc.modelspace()
    doc.styles.new("PLAN-TEXT", dxfattribs={"font": "msyh.ttc" if sys.platform == "win32" else "Arial Unicode.ttf"})
    for name, color, lw in [("A-WALL", 7, 30), ("A-WALL-FILL", 254, 5), ("A-WINDOW", 5, 18),
                            ("A-DOOR", 3, 18), ("A-OPENING", 8, 15), ("A-DIM", 7, 13),
                            ("A-TEXT", 7, 13), ("A-VERIFY", 30, 15)]:
        doc.layers.new(name, dxfattribs={"color": color, "lineweight": lw})
    style = doc.dimstyles.new("SURVEY-MM", dxfattribs={
        "dimtxsty": "PLAN-TEXT", "dimtxt": 150, "dimexo": 80, "dimexe": 70, "dimasz": 70,
        "dimgap": 50, "dimtad": 1, "dimdec": 0, "dimzin": 8})
    style.set_arrows(blk=ezdxf.ARROWS.architectural_tick)

    def text(value, xy, size=150, layer="A-TEXT", rotation=0.0):
        t = msp.add_text(value, dxfattribs={"layer": layer, "style": "PLAN-TEXT", "height": size, "rotation": rotation})
        t.set_placement(xy, align=TextEntityAlignment.MIDDLE_CENTER)

    # 墙体：合并后扣掉洞口，填充 + 轮廓
    shape = pl.wall_polygon(data, cut_openings=True)
    polys = shape.geoms if shape.geom_type == "MultiPolygon" else [shape]
    for poly in polys:
        hatch = msp.add_hatch(color=254, dxfattribs={"layer": "A-WALL-FILL"})
        for ring, flag in [(poly.exterior, 1), *((h, 0) for h in poly.interiors)]:
            coords = list(ring.coords)[:-1]
            hatch.paths.add_polyline_path(coords, is_closed=True, flags=flag)
            msp.add_lwpolyline(coords, close=True, dxfattribs={"layer": "A-WALL"})

    ws = pl.walls(data)
    for o in data["openings"]:
        w = ws[o["wall"]]
        a, b = o["offset"], o["offset"] + o["width"]
        unsure = pl.worst(o["offset_status"], o["width_status"]) in pl.PRIORITY
        h = w.t / 2
        if o["type"] == "window":
            layer = "A-VERIFY" if unsure else "A-WINDOW"
            for across in (-h, -h / 3, h / 3, h):
                msp.add_line(w.point(a, across), w.point(b, across), dxfattribs={"layer": layer})
        elif o["type"] == "door" and o.get("swing"):
            # swing: {"hinge": "start"|"end", "side": 1|-1}，side 为门扇开向墙的哪一侧（沿法向）
            hinge_at = a if o["swing"]["hinge"] == "start" else b
            free_at = b if hinge_at == a else a
            side = o["swing"].get("side", 1)
            hinge = w.point(hinge_at, side * h)
            leaf_end = w.point(hinge_at, side * (h + o["width"]))
            msp.add_line(hinge, leaf_end, dxfattribs={"layer": "A-DOOR"})
            ang_leaf = math.degrees(math.atan2(leaf_end[1] - hinge[1], leaf_end[0] - hinge[0]))
            free = w.point(free_at, side * h)
            ang_free = math.degrees(math.atan2(free[1] - hinge[1], free[0] - hinge[0]))
            start, end = sorted([ang_leaf, ang_free])
            if end - start > 180:
                start, end = end, start + 360
            msp.add_arc(hinge, o["width"], start, end, dxfattribs={"layer": "A-DOOR"})
        else:
            msp.add_line(w.point(a), w.point(b), dxfattribs={"layer": "A-OPENING", "linetype": "DASHED"})
        label_side = -1 if w.raw.get("exterior") and pl.outward(w, pl.plan_centroid(data)) == 1 else 1
        angle = math.degrees(math.atan2(w.u[1], w.u[0]))
        if angle > 90 or angle <= -90:
            angle -= 180
        text(o["id"], w.point((a + b) / 2, label_side * (h + 260)), 120, rotation=angle)

    # 外墙尺寸：第一道 = 墙段与洞口，第二道 = 外包总长
    center = pl.plan_centroid(data)
    for w in ws.values():
        if not w.raw.get("exterior"):
            continue
        side = pl.outward(w, center)
        face = side * w.t / 2
        spans = sorted((o["offset"], o["offset"] + o["width"], o) for o in data["openings"] if o["wall"] == w.id)
        marks, statuses = [-w.t / 2], []
        for a, b, o in spans:
            marks += [a, b]
            statuses += [o["offset_status"], o["width_status"]]
        marks.append(w.length + w.t / 2)
        statuses.append(spans[-1][2]["offset_status"] if spans else w.raw["position_status"])
        # 第二道：按相交墙的墙面切开，得到各房间净尺寸
        faces = pl.crossing_faces(data, w.id)
        net = []
        for (_, hi, ka), (lo, _, kb) in zip(faces, faces[1:]):
            m = next((m for m in data["measurements"] if m["type"] == "clear" and set(m["walls"]) == {ka, kb}), None)
            net.append((hi, lo, m.get("status", "read") if m else w.raw["position_status"]))
        tiers = [list(zip(marks, marks[1:], statuses)), net, [(marks[0], marks[-1], w.raw["position_status"])]]
        tiers = [t for t in tiers if t]
        # 墙朝左或朝下时把尺寸起止点对调，保证文字正向
        flip = w.u[0] < -1e-6 or (abs(w.u[0]) <= 1e-6 and w.u[1] < 0)
        for level, pairs in enumerate(tiers, 1):
            for a, b, status in pairs:
                if b - a < 1:
                    continue
                prefix = pl.tag(pl.worst(status,w.raw["position_status"],w.raw["thickness_status"]))
                p1, p2 = w.point(a, face), w.point(b, face)
                dist = side * 480 * level
                if flip:
                    p1, p2, dist = p2, p1, -dist
                dim = msp.add_aligned_dim(
                    p1=p1, p2=p2, distance=dist, text=prefix + "<>", dimstyle="SURVEY-MM",
                    dxfattribs={"layer": "A-VERIFY" if prefix else "A-DIM"})
                dim.render()

    for r in data["rooms"]:
        text(r["name"], pl.centroid(r["polygon"]), 300)

    # 图名与说明
    xs = [p[0] for w in ws.values() for p in (w.s, w.e)]
    ys = [p[1] for w in ws.values() for p in (w.s, w.e)]
    left, top, bottom = min(xs) - 2000, max(ys) + 2200, min(ys) - 2400
    t = msp.add_text(f"{data.get('project', '量房平面图')}", dxfattribs={"layer": "A-TEXT", "style": "PLAN-TEXT", "height": 360})
    t.set_placement((left, top), align=TextEntityAlignment.LEFT)
    survey_info = f"测绘：{data.get('surveyor', '待填')}　量房日期：{data.get('survey_date', '待填')}"
    if include_height:
        survey_info += f"　层高：{pl.tag(data['defaults']['wall_height_status'])}{data['defaults']['wall_height']}"
    notes = ["单位 mm。尺寸前缀：+ 推算值，~ 估绘或暂定，? 存疑；无前缀为草图读数或已确认。",
             "棕色线为待核内容。门扇开向未标注的只画洞口虚线。", survey_info]
    for i, n in enumerate(notes):
        t = msp.add_text(n, dxfattribs={"layer": "A-TEXT", "style": "PLAN-TEXT", "height": 150})
        t.set_placement((left, bottom - i * 280), align=TextEntityAlignment.LEFT)

    auditor = doc.audit()
    if auditor.has_errors:
        raise RuntimeError(f"DXF 自检有错误：{auditor.errors}")
    doc.saveas(path)
    return path


def font():
    from matplotlib import font_manager, rcParams

    names = {f.name for f in font_manager.fontManager.ttflist}
    for n in FONT_CANDIDATES:
        if n in names:
            rcParams["font.sans-serif"] = [n]
            break
    rcParams["axes.unicode_minus"] = False


def draw_base(ax, data):
    from matplotlib.patches import Polygon as MplPolygon

    shape = pl.wall_polygon(data, cut_openings=True)
    for poly in (shape.geoms if shape.geom_type == "MultiPolygon" else [shape]):
        ax.add_patch(MplPolygon(list(poly.exterior.coords), closed=True, fc="#c9ccd1", ec="#3a4048", lw=0.8))
        for hole in poly.interiors:
            ax.add_patch(MplPolygon(list(hole.coords), closed=True, fc="white", ec="#3a4048", lw=0.8))
    ws = pl.walls(data)
    for o in data["openings"]:
        w = ws[o["wall"]]
        p = w.point(o["offset"] + o["width"] / 2)
        ax.annotate(o["id"], p, fontsize=7, color="#28537a", ha="center", va="center",
                    bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.8))
    for r in data["rooms"]:
        cx, cy = pl.centroid(r["polygon"])
        ax.text(cx, cy, r["name"], fontsize=16, ha="center", va="center", color="#9aa3ad", weight="bold")


def picker(data, out, views=None):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Wedge

    font()
    ws = pl.walls(data).values()
    xs = [p[0] for w in ws for p in (w.s, w.e)]
    ys = [p[1] for w in ws for p in (w.s, w.e)]
    x0, x1 = math.floor((min(xs) - 600) / 1000) * 1000, math.ceil((max(xs) + 600) / 1000) * 1000
    y0, y1 = math.floor((min(ys) - 600) / 1000) * 1000, math.ceil((max(ys) + 600) / 1000) * 1000
    w_in = 14
    fig, ax = plt.subplots(figsize=(w_in, w_in * (y1 - y0) / (x1 - x0) + 1.2), dpi=170)
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    ax.set_aspect("equal")
    ax.set_xticks(range(x0, x1 + 1, 1000))
    ax.set_yticks(range(y0, y1 + 1, 1000))
    ax.set_xticklabels([f"{v / 1000:g}" for v in range(x0, x1 + 1, 1000)], fontsize=8)
    ax.set_yticklabels([f"{v / 1000:g}" for v in range(y0, y1 + 1, 1000)], fontsize=8)
    ax.grid(True, color="#e6e0d4", lw=0.6)
    ax.set_axisbelow(True)
    draw_base(ax, data)
    if views:
        for v in views:
            (px, py), (tx, ty) = v["position"], v["look_at"]
            heading = math.degrees(math.atan2(ty - py, tx - px))
            fov = math.degrees(2 * math.atan(36 / (2 * v["lens_mm"])))
            ax.add_patch(Wedge((px, py), 2200, heading - fov / 2, heading + fov / 2, fc="#d98b2b", alpha=0.18, ec="#d98b2b"))
            ax.plot([px], [py], "o", color="#b8611a", ms=7)
            ax.annotate("", xy=(tx, ty), xytext=(px, py), arrowprops=dict(arrowstyle="->", color="#b8611a", lw=1.2))
            ax.text(px, py - 260, v["name"], fontsize=9, color="#7a3e0c", ha="center", va="top", weight="bold")
        title = "视角示意：橙点是站位，箭头指向看的方向，扇形是大致视野"
    else:
        title = "选点底图：网格 1 m，坐标单位 m。说「站在 (x, y)，看向 (x, y)」或「站在 C 间南侧中间看向北」"
    ax.set_title(f"{data.get('project', '')}  {title}", fontsize=11, loc="left")
    fig.tight_layout()
    fig.savefig(out, facecolor="white")
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--out", required=True)
    ap.add_argument("--views")
    ap.add_argument("--draft", action="store_true", help="绘制带估值及待复测标记的内部草稿")
    args = ap.parse_args()
    out = Path(args.out)
    data = pl.load(args.plan)
    import check_plan

    errors, warnings, questions = check_plan.check(data, plan_only=True)
    if not args.draft and (data.get("approved_revision") != check_plan.revision(data) or not data.get("measurements") or data.get("designer_approved") is not True):
        raise SystemExit("非草稿版需有核对尺寸和设计师明确确认。")
    if errors:
        raise SystemExit("平面校验有错误。运行 check_plan.py --cad 查看报告。")
    if check_plan.awaiting_plan_confirmation(warnings, questions) and not args.draft:
        raise SystemExit("平面信息待复核。运行 check_plan.py --cad 查看报告，或加 --draft 导出内部草稿。")
    out.mkdir(parents=True, exist_ok=False)
    suffix = "_草稿" if args.draft else ""
    if args.draft:
        data["project"] = f"{data.get('project', '量房平面图')}（内部草稿）"
    dxf = build_dxf(data, out / f"平面图{suffix}.dxf", include_height=False)

    import ezdxf
    from ezdxf.addons.drawing import matplotlib as ezmpl
    from ezdxf.addons.drawing.config import Configuration

    font()
    doc = ezdxf.readfile(dxf)
    if doc.audit().has_errors or not len(doc.modelspace()):
        raise ValueError("DXF 回读失败")
    preview = out / f"平面图{suffix}_预览.png"
    ezmpl.qsave(doc.modelspace(), preview, bg="#FFFFFF", fg="#202830", dpi=200,
                size_inches=(15, 9.5), config=Configuration(lineweight_scaling=1.4, min_lineweight=0.2))
    files = [preview.name]
    if args.views:
        picker_base = out / f"选点底图{suffix}.png"
        views = out / f"视角示意{suffix}.png"
        picker(data, picker_base)
        picker(data, views, pl.load_views(args.views))
        files.extend([picker_base.name, views.name])
    dims = len(doc.modelspace().query("DIMENSION"))
    print(f"已生成 {dxf}（{dims} 个尺寸标注）、" + "、".join(files))


if __name__ == "__main__":
    main()
