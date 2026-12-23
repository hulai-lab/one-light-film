"""第 4 步：python images.py [--print] [--only 2,3] [--n 2] [--force] → images/1.png…
要环境变量 OPENAI_API_KEY（会产生费用）；--print 只打印提示词，不联网。模型用 IMG_MODEL 换。"""
import argparse, base64, io, json, os, sys, urllib.error, urllib.request, uuid
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
from common import load_film

BASE = ("Photorealistic cinematic film still, documentary realism, dark moody low-key lighting, deep shadows, volumetric haze, rich natural detail, 16:9. "
        "The attached image is only a rough LAYOUT GUIDE made of flat shapes: match the position, size and shape of its main elements exactly, but render everything as a real photographed place. "
        "The light grey thick line in the guide marks an edge or contour that must belong to a real object in the scene; do not draw it as a line. "
        "No text, no letters, no numbers, no logos, no emblems, no glowing outlines, no watermark. ")
ap = argparse.ArgumentParser()
ap.add_argument("--print", action="store_true", dest="show")
ap.add_argument("--only", default="")
ap.add_argument("--n", type=int, default=1)
ap.add_argument("--force", action="store_true")
a = ap.parse_args()
f = load_film()
only = {int(x) for x in a.only.split(",") if x}
todo = [s for s in f["shots"] if "prompt" in s and (not only or s["_i"] in only)]
if a.show:
    for s in todo:
        print(f"\n===== 第 {s['_i']} 镜：参考图 guides/{s['_i']}.png，存成 images/{s['_i']}.png =====\n{BASE}{s['prompt']}")
    sys.exit()
key = os.environ.get("OPENAI_API_KEY") or sys.exit("没有 OPENAI_API_KEY。用 --print 把提示词打出来，贴到你常用的生图工具里。")
os.makedirs("images", exist_ok=True)


SIZE = os.environ.get("IMG_SIZE", "1536x1024")


def guide_png(i):
    """生图尺寸不是 16:9 时，把草图上下（或左右）补边，出片时居中裁回来，位置就不会变。"""
    im = Image.open(f"guides/{i}.png").convert("RGB")
    w, h = map(int, SIZE.split("x"))
    W2, H2 = max(im.width, round(im.height * w / h)), max(im.height, round(im.width * h / w))
    x, y = (W2 - im.width) // 2, (H2 - im.height) // 2
    out = Image.new("RGB", (W2, H2))
    if y:
        out.paste(im.crop((0, 0, im.width, 1)).resize((W2, y + 1)), (0, 0))
        out.paste(im.crop((0, im.height - 1, im.width, im.height)).resize((W2, H2 - y - im.height + 1)), (0, y + im.height - 1))
    if x:
        out.paste(im.crop((0, 0, 1, im.height)).resize((x + 1, H2)), (0, 0))
        out.paste(im.crop((im.width - 1, 0, im.width, im.height)).resize((W2 - x - im.width + 1, H2)), (x + im.width - 1, 0))
    out.paste(im, (x, y))
    b = io.BytesIO()
    out.save(b, "PNG")
    return b.getvalue()


def gen(s):
    i = s["_i"]
    names = [f"images/{i}.png"] if a.n == 1 else [f"images/{i}-{k + 1}.png" for k in range(a.n)]
    if not a.force and all(os.path.exists(x) for x in names):
        return f"第 {i} 镜已有图，跳过（重出加 --force）"
    if not os.path.exists(f"guides/{i}.png"):
        return f"第 {i} 镜没有草图，先跑 guides.py"
    b = uuid.uuid4().hex
    body = b""
    for k, v in dict(model=os.environ.get("IMG_MODEL", "gpt-image-1"), prompt=BASE + s["prompt"], n=a.n, size=SIZE, quality="high").items():
        body += f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
    body += f'--{b}\r\nContent-Disposition: form-data; name="image[]"; filename="guide.png"\r\nContent-Type: image/png\r\n\r\n'.encode() + guide_png(i) + f"\r\n--{b}--\r\n".encode()
    q = urllib.request.Request("https://api.openai.com/v1/images/edits", body, {"Authorization": f"Bearer {key}", "Content-Type": f"multipart/form-data; boundary={b}"})
    try:
        r = json.load(urllib.request.urlopen(q, timeout=600))
    except urllib.error.HTTPError as e:
        return f"第 {i} 镜失败：{e.code} {e.read().decode()[:300]}"
    except Exception as e:
        return f"第 {i} 镜失败：{e}"
    for x, d in zip(names, r["data"]):
        open(x, "wb").write(base64.b64decode(d["b64_json"]))
    return f"第 {i} 镜 → {', '.join(names)}"


with ThreadPoolExecutor(6) as P:
    res = list(P.map(gen, todo))
print("\n".join(res))
sys.exit(any("失败" in r or "没有草图" in r for r in res))
