"""校验 plan.json，并生成复测记录。

用法：python check_plan.py plan.json --out 输出目录 [--cad] [--views views.json]
退出码：0 = 无阻塞；1 = 校验错误；二维模式下 2 = 平面信息待确认。
"""
from __future__ import annotations

import argparse
from geometry import dimensions, revision
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import plan_lib as pl  # noqa: E402


def check(data, views=None, tol=5.0, *, plan_only=False):
    from shapely import LineString, Point, Polygon

    errors, warnings, questions = [], [], []
    ws = pl.walls(data)
    if not ws:
        return ["没有可绘制的墙线，请先核对手稿和比例基准。"], [], []
    ids = [w["id"] for w in data["walls"]]
    if len(ids) != len(set(ids)):
        errors.append("墙编号有重复。")

    # 1. 墙端是否接到别的墙上（悬空墙端多半是读漏了一段墙）
    rects = {k: Polygon(w.rect(0, w.length, extend=True)) for k, w in ws.items()}
    for k, w in ws.items():
        for end_name, p in (("起点", w.s), ("终点", w.e)):
            if w.raw.get("free_end") in (True, end_name):
                continue
            touching = [o for o, r in rects.items() if o != k and r.buffer(tol).contains(Point(p))]
            if not touching:
                warnings.append(f"墙 {k} 的{end_name} {tuple(round(v) for v in p)} 没有接到其他墙。是否漏读了一段墙？确认是独立墙端的话，在该墙加 \"free_end\": true。")

    # 2. 洞口是否在墙长范围内、是否互相重叠、是否穿过别的墙
    by_wall = {}
    for o in data["openings"]:
        if o["wall"] not in ws:
            errors.append(f"洞口 {o['id']} 指向不存在的墙 {o['wall']}。")
            continue
        w = ws[o["wall"]]
        a, b = o["offset"], o["offset"] + o["width"]
        if a < 0 or b > w.length + tol:
            errors.append(f"洞口 {o['id']} 超出墙 {w.id} 的长度（墙长 {w.length:.0f}，洞口位于 {a:.0f}–{b:.0f}）。")
        if not plan_only:
            if o["head"] <= o["sill"]:
                errors.append(f"洞口 {o['id']} 的洞顶高度不高于窗台高度。")
            if o["head"] > data["defaults"]["wall_height"]:
                errors.append(f"洞口 {o['id']} 的洞顶 {o['head']} 高于层高 {data['defaults']['wall_height']}。")
        span = LineString([w.point(a + 1), w.point(b - 1)])
        for other, r in rects.items():
            if other != w.id and span.intersects(r):
                errors.append(f"洞口 {o['id']} 穿过了墙 {other}，位置可能读错了。")
        by_wall.setdefault(w.id, []).append((a, b, o["id"]))
    for k, spans in by_wall.items():
        spans.sort()
        for (a1, b1, n1), (a2, b2, n2) in zip(spans, spans[1:]):
            if a2 < b1 - tol:
                errors.append(f"墙 {k} 上的洞口 {n1} 和 {n2} 重叠。")

    # 3. 实测尺寸与几何是否吻合（这是「精确」的关键检查）
    failures, notes = dimensions(data, tol)
    errors.extend(failures)
    warnings.extend(notes)
    for m in data["measurements"]:
        label, value = m.get("label", "?"), m.get("value")
        if m.get("status", "read") not in pl.STATUS:
            errors.append(f"尺寸「{label}」来源状态无效。")
        if m.get("status", "read") in pl.PRIORITY:
            questions.append((m.get("status"), f"尺寸「{label}」记为 {value}（{pl.STATUS[m['status']][0]}）。{m.get('note', '')}请复核实际读数。"))

    # 4. 汇总需要测绘者确认的项
    d = data["defaults"]
    if not plan_only and d["wall_height_status"] in pl.PRIORITY:
        questions.append((d["wall_height_status"], f"层高暂按 {d['wall_height']} mm（{pl.STATUS[d['wall_height_status']][0]}）。请告知实测层高；有梁的话，梁底高度和位置也请标一下。"))
    groups = {}
    for k, w in ws.items():
        raw = w.raw
        if raw["thickness_status"] in pl.PRIORITY:
            groups.setdefault((raw["thickness_status"], w.t), []).append(k)
    for (s, t), ks in groups.items():
        questions.append((s, f"墙 {'、'.join(ks)}：厚度暂按 {t:.0f} mm（{pl.STATUS[s][0]}）。请量一下实际墙厚。"))
    for k, w in ws.items():
        raw = w.raw
        if raw["position_status"] in pl.PRIORITY:
            questions.append((raw["position_status"], f"墙 {k}{raw.get('name', '')}：位置（{pl.STATUS[raw['position_status']][0]}）。{raw.get('note', '')}"))
    heights = {}
    for o in data["openings"]:
        name = f"{pl.OPENING_TYPES.get(o['type'], '洞口')} {o['id']}"
        if o["offset_status"] in pl.PRIORITY:
            face, ref = pl.nearest_face(data, o["wall"], o["offset"])
            where = f"从墙 {ref} 的墙面量到洞口边 {o['offset'] - face:.0f} mm" if ref else f"从墙 {o['wall']} 端头量到洞口边 {o['offset'] + ws[o['wall']].t / 2:.0f} mm"
            questions.append((o["offset_status"], f"{name}（在墙 {o['wall']} 上）：{where}（{pl.STATUS[o['offset_status']][0]}）。{o.get('note', '')}请实量这个距离。"))
        if o["width_status"] in pl.PRIORITY:
            questions.append((o["width_status"], f"{name}：宽度 {o['width']:.0f} mm（{pl.STATUS[o['width_status']][0]}）。请复量洞口净宽。"))
        if not plan_only and o["height_status"] in pl.PRIORITY:
            what = f"窗台高 {o['sill']:.0f}、窗顶高 {o['head']:.0f}" if o["type"] == "window" else f"洞口高 {o['head']:.0f}"
            heights.setdefault((o["height_status"], o["type"], what), []).append(o["id"])
    for (s, typ, what), names in heights.items():
        questions.append((s, f"{pl.OPENING_TYPES.get(typ, '洞口')} {'、'.join(names)}：{what} mm（{pl.STATUS[s][0]}）。请核对手稿口径或补量。"))
    for issue in data["issues"]:
        if plan_only and issue.get("scope") == "model":
            continue
        if issue.get("status") == "confirmed":
            continue
        questions.append((issue.get("status", "doubtful"), issue["text"]))

    # Check supplied room boundaries against the wall faces, including door spans.
    solid = pl.wall_polygon(data, cut_openings=False)
    seen = []
    for room in data["rooms"]:
        name = room["name"]
        poly = Polygon(room["polygon"])
        if not poly.is_valid or poly.area <= 0:
            errors.append(f"{name} 轮廓相交或无面积。")
            continue
        if poly.intersection(solid.buffer(-tol)).area > tol**2:
            warnings.append(f"{name} 地面与实墙重叠，核对房间轮廓。")
        if poly.boundary.difference(solid.buffer(tol)).length > tol and not room.get("open_plan"):
            warnings.append(f"{name} 边界未贴合墙体，核对是否为开放区域。")
        for other, shape in seen:
            if poly.intersection(shape).area > tol**2:
                errors.append(f"{name} 与 {other} 地面重复。")
        seen.append((name, poly))

    # 5. 视角位置检查（可选）
    if views:
        rooms = [(r["name"], Polygon(r["polygon"])) for r in data["rooms"]]
        from shapely import union_all
        for v in views:
            height = v.get("eye_height", pl.EYE_HEIGHT_MM)
            if not 0 < height < d["wall_height"]:
                errors.append(f"机位 {v['name']} 视高超出房间范围。")
            if v.get("height_override") is not True and height != pl.EYE_HEIGHT_MM:
                errors.append(f"机位 {v['name']} 视高应为 {pl.EYE_HEIGHT_MM} mm。")
            p = Point(v["position"])
            ray = LineString([v["position"], v["look_at"]])
            holes = []
            for o in data["openings"]:
                if o["sill"] <= height <= o["head"]:
                    wall = ws[o["wall"]]
                    holes.append(Polygon(wall.rect(o["offset"], o["offset"]+o["width"])).buffer(1))
            # Ignore the target wall at the far end of the ray.
            hit = ray.intersection(solid.difference(union_all(holes)))
            if not hit.is_empty and p.distance(hit) < ray.length - max(w.t for w in ws.values()):
                warnings.append(f"机位 {v['name']} 到主体之间有墙遮挡。")
            inside = [n for n, poly in rooms if poly.contains(p)]
            if rooms and not inside:
                warnings.append(f"视角 {v['name']} 的站位不在任何房间里。")
            if solid.distance(p) < 300:
                warnings.append(f"视角 {v['name']} 的站位离墙不到 300 mm，画面会被墙挡住。")
            if tuple(v["position"]) == tuple(v["look_at"]):
                errors.append(f"视角 {v['name']} 的站位和看向的点重合。")

    questions.sort(key=lambda q: pl.PRIORITY.get(q[0], 3))
    return errors, warnings, questions


def awaiting_plan_confirmation(warnings, questions):
    return bool(warnings) or any(status in ("doubtful", "estimated") for status, _ in questions)


def write_reports(data, errors, warnings, questions, out, *, plan_only=False):
    out.mkdir(parents=True, exist_ok=False)
    (out / "revision.txt").write_text(revision(data), encoding="ascii")
    counts = {}
    for s, _ in questions:
        counts[s] = counts.get(s, 0) + 1
    lines = [f"# 校验报告｜{data.get('project', '未命名')}", ""]
    lines.append(f"- 错误：{len(errors)} 项（必须先改）")
    lines.append(f"- 提醒：{len(warnings)} 项")
    lines.append("- 待确认：" + ("、".join(f"{pl.STATUS[s][0]} {n} 项" for s, n in counts.items()) or "0 项"))
    if plan_only:
        blocked = bool(errors) or awaiting_plan_confirmation(warnings, questions)
        if errors:
            lines.append("- 二维 CAD：修正几何错误后再出图")
        elif blocked:
            lines.append("- 二维 CAD：正式版待复核，可导出标注估值的内部草稿")
        else:
            lines.append("- 二维 CAD：平面校验通过")
    else:
        blocked = bool(errors) or counts.get("doubtful", 0) > 0
        lines.append("- 建模前复核：" + ("先处理错误和存疑项" if blocked else "查阅估绘和推算项"))
    for title, items in (("错误", errors), ("提醒", warnings)):
        if items:
            lines += ["", f"## {title}", *[f"{i}. {t}" for i, t in enumerate(items, 1)]]
    (out / "校验报告.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    q = [f"# 待确认问题｜{data.get('project', '未命名')}", "",
         f"测绘人：{data.get('surveyor', '待填')}　量房日期：{data.get('survey_date', '待填')}", "",
         "现场复测时记录位置、测点和实测值。", ""]
    if plan_only and (errors or warnings):
        q += ["## 先查这些平面问题", "", *[f"- {text}" for text in errors + warnings], ""]
    current = None
    for i, (s, text) in enumerate(questions, 1):
        if s != current:
            current = s
            q += ["", f"## {pl.STATUS.get(s, ('其他',))[0]}", ""]
        q.append(f"{i}. {text}")
    if not questions:
        q.append("没有待确认项。")
    (out / "待确认问题.md").write_text("\n".join(q) + "\n", encoding="utf-8")
    return blocked


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--out", required=True)
    ap.add_argument("--views")
    ap.add_argument("--cad", action="store_true", help="核对二维平面，暂不检查高度")
    ap.add_argument("--tol", type=float, default=5.0, help="尺寸允许误差，mm")
    args = ap.parse_args()
    data = pl.load(args.plan)
    views = pl.load_views(args.views) if args.views else None
    errors, warnings, questions = check(data, views, args.tol, plan_only=args.cad)
    blocked = write_reports(data, errors, warnings, questions, Path(args.out), plan_only=args.cad)
    print(f"错误 {len(errors)}，提醒 {len(warnings)}，待核 {len(questions)}。"
          + ("请先核对报告。" if blocked else "校验通过。"))
    for e in errors:
        print("  错误：", e)
    sys.exit(1 if errors else 2 if blocked else 0)


if __name__ == "__main__":
    main()
