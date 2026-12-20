"""plan.json 的读取与几何计算。CAD、校验、选点底图共用这一份逻辑。

坐标约定：单位 mm，平面 x 向右、y 向上。墙用中心线 start→end + 厚度表示。
洞口 offset 指从墙中心线起点 start 沿墙方向量到洞口起边的距离。
"""
from __future__ import annotations

import json
import math
from pathlib import Path

STATUS = {
    "confirmed": ("测绘者已确认", ""),
    "read": ("草图清楚读数", ""),
    "calc": ("推算值", "+"),
    "estimated": ("估绘 / 暂定", "~"),
    "doubtful": ("字迹或数值存疑", "?"),
}
# 待确认问题的优先级：存疑 > 估绘 > 推算
PRIORITY = {"doubtful": 0, "estimated": 1, "calc": 2}
OPENING_TYPES = {"door": "门", "window": "窗", "opening": "洞口"}


def load(path):
    path = Path(path)
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if data.get("units") != "mm":
        raise ValueError("未核比例。请使用 draft.py 生成无单位草图。")
    from draft import validate
    validate(data)
    data.setdefault("defaults", {})
    d = data["defaults"]
    measured_keys = set(d)
    if "wall_height" not in measured_keys:
        d["wall_height_status"] = "estimated"
    d.setdefault("wall_height", 2800)
    d.setdefault("wall_height_status", "estimated")
    d.setdefault("door_head", 2100)
    d.setdefault("window_sill", 900)
    d.setdefault("window_head", 2400)
    d.setdefault("height_status", "estimated")
    for w in data.get("walls", []):
        w.setdefault("thickness_status", "estimated")
        w.setdefault("position_status", "estimated")
        w.setdefault("exterior", False)
    for o in data.get("openings", []):
        o.setdefault("offset_status", "estimated")
        o.setdefault("width_status", "estimated")
        # A general status cannot certify a value that was not supplied.
        win = o.get("type") == "window"
        missing = "head" not in o and ("window_head" if win else "door_head") not in measured_keys
        if win and "sill" not in o and "window_sill" not in measured_keys:
            missing = True
        if missing and o.get("height_status") != "doubtful":
            o["height_status"] = "estimated"
        if win:
            o.setdefault("sill", d["window_sill"])
            o.setdefault("head", d["window_head"])
        else:
            o.setdefault("sill", 0)
            o.setdefault("head", d["door_head"])
        # 草图上量了洞口高度时，在 plan.json 里把 height_status 写成 read 或 confirmed
        o.setdefault("height_status", d["height_status"])
    data.setdefault("rooms", [])
    data.setdefault("measurements", [])
    data.setdefault("issues", [])
    return data


class Wall:
    def __init__(self, raw):
        self.raw = raw
        self.id = raw["id"]
        self.s = tuple(map(float, raw["start"]))
        self.e = tuple(map(float, raw["end"]))
        self.t = float(raw["thickness"])
        dx, dy = self.e[0] - self.s[0], self.e[1] - self.s[1]
        self.length = math.hypot(dx, dy)
        if self.length <= 0:
            raise ValueError(f"墙 {self.id} 起点和终点重合")
        self.u = (dx / self.length, dy / self.length)
        self.n = (-self.u[1], self.u[0])

    def point(self, along, across=0.0):
        """墙上一点：沿中心线 along，横向偏移 across（沿法向）。"""
        return (self.s[0] + self.u[0] * along + self.n[0] * across,
                self.s[1] + self.u[1] * along + self.n[1] * across)

    def rect(self, a, b, extend=False):
        """墙上 [a, b] 段的矩形（四个角点）。extend=True 时两端各外延半个墙厚，用来补齐转角。"""
        h = self.t / 2
        if extend:
            a, b = a - h, b + h
        return [self.point(a, -h), self.point(b, -h), self.point(b, h), self.point(a, h)]


def walls(data):
    return {w["id"]: Wall(w) for w in data["walls"]}


def wall_polygon(data, cut_openings=True):
    """所有墙体合并后的平面多边形（shapely），可选择扣掉门窗洞口。"""
    from shapely import Polygon, union_all

    ws = walls(data)
    shape = union_all([Polygon(w.rect(0, w.length, extend=True)) for w in ws.values()])
    if cut_openings:
        cuts = []
        for o in data["openings"]:
            w = ws[o["wall"]]
            a, b = o["offset"], o["offset"] + o["width"]
            h = w.t / 2 + 5
            cuts.append(Polygon([w.point(a, -h), w.point(b, -h), w.point(b, h), w.point(a, h)]))
        if cuts:
            shape = shape.difference(union_all(cuts))
    return shape


def centroid(points):
    from shapely import Polygon

    c = Polygon(points).centroid
    return (c.x, c.y)


def plan_centroid(data):
    ws = walls(data).values()
    xs = [p[0] for w in ws for p in (w.s, w.e)]
    ys = [p[1] for w in ws for p in (w.s, w.e)]
    return ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)


def outward(wall, center):
    """外墙法向中朝向平面外侧的那一个（+1 或 -1）。"""
    mx, my = wall.point(wall.length / 2)
    return 1 if (mx - center[0]) * wall.n[0] + (my - center[1]) * wall.n[1] >= 0 else -1


def tag(status):
    return STATUS.get(status, ("未知状态", "?"))[1]


def worst(*statuses):
    order = ["doubtful", "estimated", "calc", "read", "confirmed"]
    found = [s for s in statuses if s]
    return min(found, key=order.index) if found else "read"


EYE_HEIGHT_MM = 1200


def load_views(path):
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    views = data["views"] if isinstance(data, dict) else data
    for v in views:
        if v.get("height_override") is not True:
            v["eye_height"] = EYE_HEIGHT_MM
        if not math.isfinite(v.get("eye_height", 0)) or v["eye_height"] <= 0:
            raise ValueError("相机视高应为正数，单位为毫米")
        v.setdefault("floor_z_mm", 0)
        lens = v.setdefault("lens_mm", 32)
        if not math.isfinite(lens) or not 20 <= lens <= 200:
            raise ValueError("请核对全画幅焦距，常规正面建议 28–35 mm")
        if lens < 28 and v.get("wide_approved") is not True:
            raise ValueError("优先后退或移轴。局促空间短于 28 mm 时须先问设计师，获准再设 wide_approved")
        if not math.isfinite(v.get("floor_z_mm", 0)) or not math.isfinite(v.get("shift_y", 0)):
            raise ValueError("完成面或移轴数值无效")
        mode = v.setdefault("perspective", "front")
        if mode not in ("front", "oblique"):
            raise ValueError("perspective 应为 front 或 oblique")
        px, py = v["position"]
        tx, ty = v["look_at"]
        dx, dy = tx - px, ty - py
        if not all(map(math.isfinite, (px, py, tx, ty))) or not (dx or dy):
            raise ValueError("机位和看向需为不同的有效平面坐标")
        # Horizontal optical axis: shift framing, never tilt the camera.
        if not v.get("composition_locked"):
            v["shift_y"] = min(.04, max(.015, v.get("shift_y") or .025))
        else:
            v.setdefault("shift_y", 0.)
        if mode == "oblique":
            if not v.get("front_normal") and (abs(dx)<1e-6 or abs(dy)<1e-6):
                raise ValueError("正交空间斜向机位应同时改变 X、Y。正对墙时用 front，斜墙请给 front_normal")
            continue
        normal = v.get("front_normal")
        if normal is None:
            normal = (1, 0) if abs(dx) > abs(dy) else (0, 1)
        nx, ny = normal
        length_sq = nx * nx + ny * ny
        if not math.isfinite(length_sq) or not length_sq:
            raise ValueError("正面法线不能为零或无效")
        projection = (dx * nx + dy * ny) / length_sq
        if not projection:
            raise ValueError("看向与正面法线垂直，请重新定位机位")
        v["look_at"] = [px + nx * projection, py + ny * projection]
    return views


def nearest_face(data, wall_id, along):
    """沿墙 wall_id 方向，找 along 之前最近的一道相交墙的墙面。返回 (墙面位置, 相交墙编号)。
    给测绘者提问时用「从某面墙量到洞口边」，比「距中心线起点」好量。"""
    from shapely import Polygon

    ws = walls(data)
    w = ws[wall_id]
    mine = Polygon(w.rect(0, w.length, extend=True)).buffer(1)
    best = (-w.t / 2, None)
    for k, o in ws.items():
        if k == wall_id or abs(o.u[0] * w.u[0] + o.u[1] * w.u[1]) > 0.999:
            continue
        if not Polygon(o.rect(0, o.length, extend=True)).intersects(mine):
            continue
        # 两条中心线的交点在 w 上的位置
        den = w.u[0] * o.u[1] - w.u[1] * o.u[0]
        rx, ry = o.s[0] - w.s[0], o.s[1] - w.s[1]
        t = (rx * o.u[1] - ry * o.u[0]) / den
        face = t + o.t / 2
        if face <= along + 1 and face > best[0]:
            best = (face, k)
    return best


def crossing_faces(data, wall_id):
    """与墙 wall_id 相交的各道墙，在这面墙轴向上的两侧墙面位置，按位置排序：[(近面, 远面, 墙编号)]。"""
    from shapely import Polygon

    ws = walls(data)
    w = ws[wall_id]
    mine = Polygon(w.rect(0, w.length, extend=True)).buffer(1)
    out = []
    for k, o in ws.items():
        if k == wall_id or abs(o.u[0] * w.u[0] + o.u[1] * w.u[1]) > 0.999:
            continue
        if not Polygon(o.rect(0, o.length, extend=True)).intersects(mine):
            continue
        den = w.u[0] * o.u[1] - w.u[1] * o.u[0]
        rx, ry = o.s[0] - w.s[0], o.s[1] - w.s[1]
        t = (rx * o.u[1] - ry * o.u[0]) / den
        out.append((t - o.t / 2, t + o.t / 2, k))
    return sorted(out)
