"""第 3 步：python guides.py → guides/1.png…，灰底色块草图，生图时当参考图。"""
import os
from PIL import Image, ImageDraw
from common import H, W, load_film

f = load_film()
os.makedirs("guides", exist_ok=True)
for s in f["shots"]:
    im = Image.new("RGB", (W, H), s.get("guide_bg", "#26282c"))
    d = ImageDraw.Draw(im)
    for g in s.get("guide", []):
        fill = g.get("fill", "#8c8c8c")
        if "circle" in g:
            x, y, r = g["circle"]
            d.ellipse((x - r, y - r, x + r, y + r), fill=fill)
        if "rect" in g:
            d.rectangle(tuple(g["rect"]), fill=fill)
        if "poly" in g:
            d.polygon([tuple(p) for p in g["poly"]], fill=fill)
    for p in s["_pts"]:
        d.line([tuple(q) for q in p[::4]] + [tuple(p[-1])], fill="#c8c8c8", width=10, joint="curve")
    im.save(f"guides/{s['_i']}.png")
print(f"出了 {len(f['shots'])} 张草图，在 guides/。浅灰粗线就是光要走的地方，主体的边要压在上面。")
