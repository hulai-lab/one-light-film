"""共用：读 film.json、把 SVG 标志变成屏幕上的点。"""
import json, math, os, re, sys
import xml.etree.ElementTree as ET
import numpy as np
from svgpathtools import parse_path
from svgpathtools.path import transform as path_transform
from svgpathtools.parser import parse_transform

W, H = 1920, 1080


def _shape_d(tag, a):
    f = lambda k, d=0.0: float(re.match(r"-?[\d.]+(?:e-?\d+)?", a.get(k, str(d))).group())
    if tag == "path":
        return a.get("d", "")
    if tag in ("circle", "ellipse"):
        cx, cy = f("cx"), f("cy")
        rx, ry = (f("r"), f("r")) if tag == "circle" else (f("rx"), f("ry"))
        return f"M{cx - rx},{cy}A{rx},{ry} 0 1 1 {cx + rx},{cy}A{rx},{ry} 0 1 1 {cx - rx},{cy}Z"
    if tag == "rect":
        x, y, w, h = f("x"), f("y"), f("width"), f("height")
        return f"M{x},{y}H{x + w}V{y + h}H{x}Z"
    if tag == "line":
        return f"M{f('x1')},{f('y1')}L{f('x2')},{f('y2')}"
    if tag in ("polygon", "polyline"):
        n = re.findall(r"-?[\d.]+(?:e-?\d+)?", a.get("points", ""))
        p = " L".join(f"{x},{y}" for x, y in zip(n[::2], n[1::2]))
        return f"M{p}" + ("Z" if tag == "polygon" else "")
    return ""


def load_contours(svg):
    """SVG → 若干条轮廓，每条是等距采样的 (n, 2)。支持 path 和基本图形、嵌套 transform。"""
    out = []

    def walk(el, m):
        if el.get("transform"):
            m = m @ parse_transform(el.get("transform"))
        tag = el.tag.split("}")[-1]
        if tag in ("defs", "clipPath", "mask", "symbol"):
            return
        d = _shape_d(tag, el.attrib)
        if d.strip():
            for sub in path_transform(parse_path(d), m).continuous_subpaths():
                pts = []
                for s in sub:
                    n = max(2, int(math.ceil(s.length() * 4)))
                    n = min(n, 4000)
                    pts += [s.point(t) for t in np.linspace(0, 1, n, endpoint=False)]
                pts.append(sub[-1].end)
                p = np.array(pts)
                p = np.c_[p.real, p.imag]
                step = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
                if step[-1] <= 0:
                    continue
                q = np.linspace(0, step[-1], 1200)
                out.append(np.c_[np.interp(q, step, p[:, 0]), np.interp(q, step, p[:, 1])])
        for c in el:
            walk(c, m)

    walk(ET.parse(svg).getroot(), np.eye(3))
    if not out:
        sys.exit(f"{svg} 里没找到轮廓。文字要先转曲，位图要先描成矢量。")
    return out


def to_screen(contours, center=(960, 500), height=680):
    a = np.concatenate(contours)
    lo, hi = a.min(0), a.max(0)
    k = height / max(hi[1] - lo[1], 1e-6)
    k = min(k, 1500 / max(hi[0] - lo[0], 1e-6))
    mid = (lo + hi) / 2
    return [(c - mid) * k + np.array(center, float) for c in contours]


def is_closed(c):
    size = np.ptp(c, axis=0).max()
    return np.hypot(*(c[0] - c[-1])) < size * 0.01


def cut(contour, a, b):
    """取轮廓上 a→b 的一段。闭合轮廓 b 可以大于 1；a > b 表示反着画。"""
    n = max(2, int(abs(b - a) * 1200))
    q = np.linspace(a, b, n)
    q = q % 1.0 if is_closed(contour) else np.clip(q, 0, 1)
    i = np.linspace(0, 1, len(contour))
    return np.c_[np.interp(q, i, contour[:, 0]), np.interp(q, i, contour[:, 1])]


def load_film(path="film.json"):
    if not os.path.exists(path):
        sys.exit("当前目录没有 film.json。照 examples/moon-hill/film.json 写一份。")
    f = json.load(open(path, encoding="utf-8"))
    lg = f["logo"]
    f["_contours"] = to_screen(load_contours(lg["svg"]), lg.get("center", (960, 500)), lg.get("height", 680))
    f["_center"] = tuple(lg.get("center", (960, 500)))
    beat = f.get("beat", 0.5)
    t = 0.0
    for i, s in enumerate(f["shots"]):
        s["_i"], s["_t0"], s["_d"] = i + 1, t, s.get("beats", 4) * beat
        t += s["_d"]
        for c, _, _ in s["stroke"]:
            if not 0 <= c < len(f["_contours"]):
                sys.exit(f"第 {i + 1} 镜用了轮廓 {c}，但标志只有 {len(f['_contours'])} 条（从 0 数）。")
        s["_pts"] = [cut(f["_contours"][c], a, b) for c, a, b in s["stroke"]]
    f["_reveal"], f["_total"] = t, t + f.get("end_seconds", 5)
    return f


def rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
