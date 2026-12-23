"""第 1 步：python strokes.py logo.svg → strokes.png，标出每条轮廓的编号和 0–1 刻度。"""
import sys
import cv2
import numpy as np
from common import H, W, is_closed, load_contours, to_screen

cs = to_screen(load_contours(sys.argv[1]), (960, 540), 860)
im = np.full((H, W, 3), 24, np.uint8)
col = [(112, 206, 255), (96, 150, 255), (255, 170, 110), (140, 230, 140), (255, 140, 196), (220, 220, 96)]
for i, c in enumerate(cs):
    k = col[i % len(col)]
    cv2.polylines(im, [np.int32(c * 16)], False, k, 3, cv2.LINE_AA, 4)
    mid = c.mean(0)
    for j in range(20 if is_closed(c) else 21):
        p = c[min(int(j / 20 * (len(c) - 1)), len(c) - 1)]
        big = j % 5 == 0
        cv2.circle(im, tuple(np.int32(p)), 7 if big else 3, k, -1, cv2.LINE_AA)
        if big:
            d = p - mid
            q = p + d / (np.hypot(*d) + 1e-6) * 30
            cv2.putText(im, f"{i}:{j / 20:.2f}", (int(q[0]) - 30, int(q[1]) + 6), 0, .62, (255, 255, 255), 2, cv2.LINE_AA)
    print(f"轮廓 {i}：{'闭合' if is_closed(c) else '开口'}，起点在 ({c[0][0]:.0f}, {c[0][1]:.0f})")
cv2.imwrite("strokes.png", im)
print("看 strokes.png：标的是「轮廓:位置」，照着写 film.json 里的 stroke。")
