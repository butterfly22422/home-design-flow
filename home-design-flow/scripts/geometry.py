"""Common checks for CAD and Blender. No third-party dependencies."""

import hashlib
import json
import math


def revision(data):
    fields = {k: v for k, v in data.items() if k not in ("designer_approved", "approved_revision")}
    return hashlib.sha256(json.dumps(fields, sort_keys=True, allow_nan=False).encode()).hexdigest()


def dimensions(data, tol=5):
    from plan_lib import walls

    ws = walls(data)
    errors, warnings = [], []
    if not math.isfinite(tol) or tol < 0:
        raise ValueError("无效的毫米公差")
    for m in data["measurements"]:
        label = str(m.get("label", "未命名"))

        def issue(msg):
            errors.append(f"尺寸「{label}」{msg}")

        def compare(actual, kind):
            if not math.isfinite(actual) or abs(actual - value) > tol:
                issue(f"记录 {value:g}，{kind} {actual:g}，相差 {actual - value:+g} mm。")

        try:
            value = float(m["value"])
            if not math.isfinite(value) or value <= 0:
                raise ValueError()
            kind = m["type"]
            if kind == "chain":
                parts = m["parts"]
                if not parts or not all(math.isfinite(n) and n > 0 for n in parts):
                    raise ValueError()
                compare(sum(parts), "分段合计")
                kind = m.get("basis")
                if not kind or not m.get("walls"):
                    warnings.append(f"尺寸「{label}」只验了加总，需关联测量墙和口径后才能出正式版。")
                    continue
            if kind not in ("clear", "overall", "center"):
                raise ValueError()
            i, j = m["walls"]
            a, b = ws[i], ws[j]
            if i == j or abs(a.u[0] * b.u[0] + a.u[1] * b.u[1]) < 0.999:
                issue("需要两面不同的平行墙。")
                continue
            gap = abs((b.s[0] - a.s[0]) * a.n[0] + (b.s[1] - a.s[1]) * a.n[1])
            compare(gap + {"clear": -1, "overall": 1, "center": 0}[kind] * (a.t + b.t) / 2, "墙体实算")
        except (TypeError, KeyError, ValueError, OverflowError):
            issue("数值、口径或墙编号无效。")
    if data.get("designer_approved") and data.get("approved_revision") != revision(data):
        warnings.append("当前平面和确认版本不一致或没有确认记录，须重新核对。")
    return errors, warnings
