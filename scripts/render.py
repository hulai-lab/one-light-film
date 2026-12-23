"""第 4、6 步：
  python render.py check            → check.jpg，每张图叠上它那一笔，看对没对齐
  python render.py still 1 3.5 8    → still.jpg，看几帧
  python render.py film out.mp4     → 出片（film.json 里有 music 就带上）"""
import functools, os, subprocess, sys
from multiprocessing import Pool, cpu_count
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from common import H, W, is_closed, load_film, rgb

cv2.setNumThreads(1)
F32 = np.float32
FILM = load_film()
FPS, SHOTS, CX, CY = FILM.get("fps", 30), FILM["shots"], *FILM["_center"]
XFADE = FILM.get("crossfade", .28)
YY, XX = np.mgrid[0:H, 0:W].astype(F32)
LINE = np.array(rgb(FILM.get("light", "#ffdea5"))[::-1], F32)


def ss(a, b, x):
    u = np.clip((x - a) / (b - a), 0, 1)
    return u * u * (3 - 2 * u)


def lerp(a, b, u):
    return a + (b - a) * u


# ---------- 素材 ----------
def cover(im):
    h, w = im.shape[:2]
    k = max(W / w, H / h)
    im = cv2.resize(im, (round(w * k), round(h * k)), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
    y, x = (im.shape[0] - H) // 2, (im.shape[1] - W) // 2
    return im[y:y + H, x:x + W]


@functools.lru_cache(8)
def picture(path, alpha=False):
    im = cv2.imread(path, cv2.IMREAD_UNCHANGED if alpha else cv2.IMREAD_COLOR)
    if im is None:
        sys.exit(f"找不到图：{path}")
    return im if alpha else cover(im)


_vid = {}


def video(path, t):
    cap = _vid.setdefault(path, cv2.VideoCapture(path))
    n = int(t * (cap.get(cv2.CAP_PROP_FPS) or 30))
    n = min(max(n, 0), max(int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) - 1, 0))
    if int(cap.get(cv2.CAP_PROP_POS_FRAMES)) != n:
        cap.set(cv2.CAP_PROP_POS_FRAMES, n)
    ok, im = cap.read()
    if not ok:
        sys.exit(f"读不了视频：{path}")
    return cover(im)


@functools.lru_cache(1)
def cloud():
    r, o = np.random.default_rng(7), np.zeros((1024, 1024), F32)
    for s, a in ((90, 1), (45, .55), (22, .3), (11, .16)):
        n = cv2.GaussianBlur(np.tile(r.normal(size=(1024, 1024)).astype(F32), (2, 2)), (0, 0), s)[512:1536, 512:1536]
        o += a * n / n.std()
    return (o - o.min()) / np.ptp(o)


def noise(dx, dy, sc):
    return cv2.remap(cloud(), ((XX * sc + dx) % 1023).astype(F32), ((YY * sc + dy) % 1023).astype(F32), cv2.INTER_LINEAR)


def particles(im, t, kind):
    n, vx, vy, size, col = {"snow": (300, -60, 260, 2, (235, 235, 235)), "rain": (420, -90, 1500, 1, (190, 180, 170)), "embers": (120, 30, -120, 2, (90, 180, 255))}[kind]
    r = np.random.default_rng(3)
    x, y, k, ph = r.random(n) * (W + 200), r.random(n) * (H + 100), .6 + .8 * r.random(n), r.random(n) * 6
    X = (x + vx * k * t + 12 * np.sin(t * 1.7 + ph)) % (W + 200) - 100
    Y = (y + vy * k * t) % (H + 100) - 50
    o = np.zeros((H, W), np.uint8)
    for a, b, c in zip(X, Y, k):
        cv2.line(o, (int(a * 8), int(b * 8)), (int((a + vx * c * .018) * 8), int((b + vy * c * .018) * 8)), int(255 * min(1, c * .75)), max(1, int(size * c)), cv2.LINE_AA, 3)
    o = cv2.GaussianBlur(o, (0, 0), .9).astype(F32)[..., None] / 255 * (.45 if kind == "rain" else .8)
    return im + (np.array(col, F32) - im) * o


def background(i, t):
    """第 i 镜在全片 t 秒的底图（不带光）。t 可以略早或略晚，给叠化用。"""
    s = SHOTS[i]
    lt = t - s["_t0"]
    u = lt / s["_d"]
    im = video(s["video"], max(lt, 0) + s.get("video_start", 0)) if "video" in s else picture(s.get("image", f"images/{i + 1}.png"))
    dx, dy, k = s.get("align", (0, 0, 1))
    z = (1 + s.get("zoom", .05) * u)
    # 先按 align 挪正（绕标志中心缩放 k，再平移 dx、dy），再整体慢推 z
    im = cv2.warpAffine(im, F32([[k * z, 0, CX - k * z * CX + dx * z], [0, k * z, CY - k * z * CY + dy * z]]), (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT).astype(F32)
    for l in s.get("layers", []):
        p = picture(l["image"], True)
        x, y = (lerp(a, b, np.clip(u, 0, 1)) for a, b in zip(l["from"], l["to"]))
        M = F32([[z, 0, CX + (x - CX) * z], [0, z, CY + (y - CY) * z]])
        a = cv2.warpAffine(p[..., 3], M, (W, H)).astype(F32)[..., None] / 255
        im = im * (1 - a) + cv2.warpAffine(p[..., :3], M, (W, H)).astype(F32) * a
    for fx in s.get("fx", []):
        if fx == "fog":
            n = noise(40 * lt, -20 * lt, .55) * noise(300 - 24 * lt, 90 + 16 * lt, 1.05)
            a = np.clip((n - .16) * 3.2, 0, 1)[..., None] * .3 * ss(300, 900, np.hypot(XX - CX, YY - CY))[..., None]
            im = im + np.array([200, 190, 170], F32) * a * (1 - im / 255)
        else:
            im = particles(im, lt + 5, fx)
    return im * np.array(s.get("tone", (1, 1, 1))[::-1], F32)


# ---------- 光 ----------
def pens(t):
    """→ 已画的线、光头位置、光头亮度"""
    if t >= FILM["_reveal"]:
        return [p for s in SHOTS for p in s["_pts"]], [], 0
    i = max(k for k, s in enumerate(SHOTS) if t >= s["_t0"])
    s = SHOTS[i]
    u = (t - s["_t0"]) / s["_d"]
    lines = [p for q in SHOTS[:i] for p in q["_pts"]]
    nxt = SHOTS[i + 1]["_pts"] if i + 1 < len(SHOTS) else None
    # 下一笔不是从这一笔的末尾起头时，留最后 16% 让光头飞过去
    jump = nxt is not None and (len(nxt) != len(s["_pts"]) or any(np.hypot(*(a[-1] - b[0])) > 12 for a, b in zip(s["_pts"], nxt)))
    a = .16 if i == 0 else 0
    b = .84 if jump or nxt is None else 1
    v = np.clip((u - a) / (b - a), 0, 1)
    v = .72 * v + .28 * v * v * (3 - 2 * v)
    heads = []
    for p in s["_pts"]:
        n = int(v * (len(p) - 1))
        lines.append(p[:n + 1])
        heads.append(p[n])
    g = float(ss(0, .1, u)) if i == 0 else 1.
    if jump and u > b:
        w = ss(b, 1, u)
        heads = [lerp(s["_pts"][min(j, len(s["_pts"]) - 1)][-1], q[0], w) + [0, -90 * np.sin(np.pi * w)] for j, q in enumerate(nxt)]
    if nxt is None:
        g *= 1 + 1.2 * np.exp(-((u - b) / .05) ** 2) - ss(.9, 1, u)
    return lines, heads, g


@functools.lru_cache(1)
def flare():
    n = 700
    y, x = np.mgrid[-n:n + 1, -n:n + 1].astype(F32)
    r = np.hypot(x, y)
    g = 1.5 * np.exp(-(r / 11) ** 2) + .75 * np.exp(-r / 16) + .24 * np.exp(-r / 70) + .7 * np.exp(-np.abs(y) / 2.2 - np.abs(x) / 100) + .3 * np.exp(-np.abs(x) / 1.8 - np.abs(y) / 40)
    g *= np.clip((n - r) / 200, 0, 1)
    c = g[..., None] * LINE * np.array([.75, .9, 1], F32) + np.exp(-(r / 12) ** 2)[..., None] * 90
    return c.astype(F32) * .75


def light(im, t):
    lines, heads, g = pens(t)
    o = np.zeros((H, W), np.uint8)
    for p in lines:
        if len(p) > 1:
            cv2.polylines(o, [np.int32(np.round(p * 16))], False, 255, FILM.get("line_width", 2), cv2.LINE_AA, 4)
    o = o.astype(F32) / 255
    sm = cv2.resize(o, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
    gl = cv2.resize(cv2.GaussianBlur(sm, (0, 0), 2.2) + cv2.GaussianBlur(sm, (0, 0), 9) * 1.5, (W, H))[..., None]
    im = im * (1 - .28 * np.clip(gl, 0, 1))
    L = cv2.GaussianBlur(o, (0, 0), .6)[..., None] * LINE * 1.15 + gl * LINE * np.array([.4, .7, 1], F32) * .28
    fl = flare()
    n = fl.shape[0] // 2
    for hx, hy in heads:
        dark = (1 - np.clip(im.max(2, keepdims=True) / 255, 0, 1)) ** 1.5   # 亮的地方少提亮，免得一片白
        im = im * (1 + g * np.exp(-((XX - hx) ** 2 + (YY - hy) ** 2) / (2 * 140 ** 2))[..., None] * dark)
        x, y = int(round(hx)), int(round(hy))
        x0, y0, x1, y1 = max(x - n, 0), max(y - n, 0), min(x + n + 1, W), min(y + n + 1, H)
        if x1 > x0 and y1 > y0:
            L[y0:y1, x0:x1] += fl[y0 - y + n:y1 - y + n, x0 - x + n:x1 - x + n] * g * (1 + .06 * np.sin(t * 53))
    im = np.clip(im, 0, 255)
    return 255 - (255 - im) * np.exp(-np.clip(L, 0, None) / 255 * 1.25)


def grade(im, t):
    v = 1 - .42 * np.clip((np.hypot((XX - CX) / 1.35, YY - 540) - 330) / 520, 0, 1) ** 1.6
    im = im * v[..., None]
    g = np.random.default_rng(int(t * FPS)).normal(0, 1, (H // 2, W // 2)).astype(F32)
    return im + cv2.resize(g, (W, H))[..., None] * 3


# ---------- 揭晓 ----------
@functools.lru_cache(1)
def emblem():
    """填色遮罩 + 倒角法线。logo.style：fill 填实（默认）/ stroke 描粗线"""
    lg, o = FILM["logo"], np.zeros((H * 2, W * 2), np.uint8)
    cs = [np.int32(c * 32) for c in FILM["_contours"]]
    if lg.get("style", "fill") == "stroke":
        for c, raw in zip(cs, FILM["_contours"]):
            cv2.polylines(o, [c], is_closed(raw), 255, int(lg.get("stroke_width", 26) * 2), cv2.LINE_AA, 4)
    else:
        cv2.fillPoly(o, cs, 255, cv2.LINE_AA, 4)
    f = cv2.resize(o, (W, H), interpolation=cv2.INTER_AREA).astype(F32) / 255
    d = np.minimum(cv2.distanceTransform((f > .5).astype(np.uint8), cv2.DIST_L2, 5), 11) / 11
    h = cv2.GaussianBlur(np.sqrt(1 - (1 - d) ** 2) * 11, (0, 0), 2)
    gx, gy = cv2.Sobel(h, cv2.CV_32F, 1, 0, ksize=3) / 8, cv2.Sobel(h, cv2.CV_32F, 0, 1, ksize=3) / 8
    nz = 1 / np.sqrt(gx * gx + gy * gy + 1)
    lam = np.clip((gx * .45 + gy * .62 + .64) * nz, 0, 1)
    return f, lam, cv2.GaussianBlur(np.roll(f, (12, 8), (0, 1)), (0, 0), 15)


FONTS = ["/System/Library/Fonts/PingFang.ttc", "/System/Library/Fonts/STHeiti Medium.ttc", "C:/Windows/Fonts/msyhbd.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"]


@functools.lru_cache(8)
def words(s, size, sp):
    path = FILM.get("font") or next((f for f in FONTS if os.path.exists(f)), None)
    if not path:
        sys.exit("没找到中文字体，在 film.json 里写 font 路径。")
    ft = ImageFont.truetype(path, size)
    im = Image.new("L", (int(sum(ft.getlength(c) + sp for c in s)) + 20, int(size * 1.5)))
    d, x = ImageDraw.Draw(im), 10
    for c in s:
        d.text((x, 0), c, font=ft, fill=255)
        x += ft.getlength(c) + sp
    return np.asarray(im, F32) / 255


def put(im, m, y, col, a):
    x = (W - m.shape[1]) // 2
    if x < 0:
        sys.exit("片尾文字太长，放不下一行。")
    q = im[y:y + m.shape[0], x:x + m.shape[1]]
    m = m[:q.shape[0]] * a
    q[:] = q * (1 - m[..., None]) + np.array(col, F32) * m[..., None]


def ending(t):
    lt, lg = t - FILM["_reveal"], FILM["logo"]
    f, lam, sh = emblem()
    k, dy = lerp(1, .8, ss(.75, 1.9, lt)), lerp(0, -70, ss(.75, 1.9, lt))
    A = F32([[k, 0, CX * (1 - k)], [0, k, CY * (1 - k) + dy]])
    sw = lerp(-900, 1300, ss(.15, 2.3, lt))
    band = np.exp(-((XX - CX + .45 * (YY - CY) - sw) / 150) ** 2)
    col = np.array(rgb(lg.get("color", "#eeb25c"))[::-1], F32)
    metal = col * (.34 + .92 * lam)[..., None] * (1.08 - .3 * ss(CY - 340, CY + 340, YY))[..., None] + np.array([190, 235, 255], F32) * (.42 * lam ** 14 + .7 * band * (.35 + .65 * lam))[..., None]
    bg = np.array(rgb(lg.get("background", "#3a090d"))[::-1], F32) * (1.35 * np.exp(-(((XX - CX) / 820) ** 2 + ((YY - 430) / 560) ** 2)) + .16)[..., None] * (1 + .35 * (noise(100, 300, 1.4) - .5))[..., None]
    a = cv2.warpAffine(f, A, (W, H), flags=cv2.INTER_AREA)[..., None]
    im = bg * (1 - .62 * cv2.warpAffine(sh, A, (W, H))[..., None]) * (1 - a) + cv2.warpAffine(metal, A, (W, H), flags=cv2.INTER_AREA) * a
    if FILM.get("title"):
        put(im, words(FILM["title"], 84, 16), 870, (120, 196, 242), float(ss(1.3, 2.1, lt)))
    if FILM.get("subtitle"):
        put(im, words(FILM["subtitle"], 26, 6), 1006, (150, 185, 215), .7 * float(ss(2.4, 3, lt)))
    return im, f


def frame(t):
    T = FILM["_reveal"]
    if t >= T:
        im, f = ending(t)
        lt = t - T
        if lt < .45:
            a = light(grade(background(len(SHOTS) - 1, t), t), T)
            u = float(ss(0, .45, lt))
            m = (u * (1 - f) + float(ss(0, .2, lt)) * f)[..., None]
            im = a + (im - a) * m
        return np.clip(im, 0, 255).astype(np.uint8)
    i = max(k for k, s in enumerate(SHOTS) if t >= s["_t0"])
    im = background(i, t)
    end = SHOTS[i]["_t0"] + SHOTS[i]["_d"]
    if i + 1 < len(SHOTS) and end - t < XFADE / 2:
        a = .5 - (end - t) / XFADE
        im = im * (1 - a) + background(i + 1, t) * a
    elif i and t - SHOTS[i]["_t0"] < XFADE / 2:
        a = .5 - (t - SHOTS[i]["_t0"]) / XFADE
        im = im * (1 - a) + background(i - 1, t) * a
    im = light(grade(im, t), t)
    return np.clip(im * float(ss(-.2, .5, t)), 0, 255).astype(np.uint8)


def seg(a):
    f, n0, n1 = a
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p", "-threads", "2", f], stdin=subprocess.PIPE)
    for n in range(n0, n1):
        p.stdin.write(frame(n / FPS).tobytes())
    p.stdin.close()
    if p.wait():
        raise RuntimeError(f"ffmpeg 编码失败：{f}")
    return f


def sheet(ims, out, cols=2):
    ims = [cv2.resize(i, (960, 540), interpolation=cv2.INTER_AREA) for i in ims]
    ims += [ims[0] * 0] * (-len(ims) % cols)
    cv2.imwrite(out, np.vstack([np.hstack(ims[i:i + cols]) for i in range(0, len(ims), cols)]))
    print("→", out)


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    jobs = max(1, min(8, cpu_count() - 2))
    if cmd == "check":
        out = []
        for i, s in enumerate(SHOTS):
            im = np.clip(background(i, s["_t0"]), 0, 255).astype(np.uint8)
            for p in s["_pts"]:
                cv2.polylines(im, [np.int32(p * 16)], False, (80, 80, 255), 5, cv2.LINE_AA, 4)
            cv2.putText(im, str(i + 1), (40, 100), 0, 3, (0, 255, 255), 6)
            out.append(im)
        sheet(out, "check.jpg")
    elif cmd == "still":
        with Pool(jobs) as P:
            sheet(P.map(frame, [float(x) for x in sys.argv[2:]], 1), "still.jpg")
    elif cmd == "film":
        out = sys.argv[2] if len(sys.argv) > 2 else "out.mp4"
        N = int(FILM["_total"] * FPS)
        os.makedirs(".parts", exist_ok=True)
        J = [(f".parts/{i:04d}.mp4", a, min(a + 24, N)) for i, a in enumerate(range(0, N, 24))]
        with Pool(jobs) as P:
            fs = P.map(seg, J, 1)
        open(".parts/list.txt", "w").write("".join(f"file '{os.path.basename(f)}'\n" for f in fs))
        c = ["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", ".parts/list.txt"]
        if FILM.get("music"):
            d = FILM["_total"]
            c += ["-ss", str(FILM.get("music_start", 0)), "-t", str(d), "-i", FILM["music"], "-map", "0:v", "-map", "1:a", "-af", f"afade=t=in:d=0.2,afade=t=out:st={d - 2:.2f}:d=2", "-c:a", "aac", "-b:a", "256k"]
        subprocess.run(c + ["-c:v", "copy", "-movflags", "+faststart", out], check=True)
        for f in fs + [".parts/list.txt"]:
            os.remove(f)
        os.rmdir(".parts")
        print(f"→ {out}，{N / FPS:.2f} 秒")
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
