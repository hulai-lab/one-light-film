"""第 5 步：python beats.py music.mp3 → 速度、每拍秒数、适合起头的位置。"""
import subprocess, sys
import numpy as np

SR, HOP, N = 22050, 220, 1024
r = subprocess.run(["ffmpeg", "-v", "error", "-i", sys.argv[1], "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True)
x = np.frombuffer(r.stdout, np.float32)
if len(x) < SR * 8:
    sys.exit("音频读不出来，或者不到 8 秒。" + r.stderr.decode()[:200])
w = np.hanning(N)
S = np.stack([np.abs(np.fft.rfft(x[i:i + N] * w)) for i in range(0, len(x) - N, HOP)]).astype(np.float32)
f = np.maximum(np.diff(np.log1p(20 * S), axis=0), 0).sum(1)
f = np.maximum(f - np.convolve(f, np.ones(41) / 41, "same"), 0)
ac = np.correlate(f, f, "full")[len(f) - 1:]
lo, hi = int(60 / 150 * SR / HOP), int(60 / 70 * SR / HOP)
lag = max(range(lo, hi), key=lambda k: ac[k])
# 用很多拍一起校准，每拍秒数才准
best = max(np.linspace(lag - 1, lag + 1, 401), key=lambda p: max(f[np.minimum((np.arange(0, len(f) - 1, p) + o).astype(int), len(f) - 1)].mean() for o in np.arange(0, p, 1)))
off = max(np.arange(0, best, 1), key=lambda o: f[np.minimum((np.arange(0, len(f) - 1, best) + o).astype(int), len(f) - 1)].mean())
beat = best * HOP / SR
t0 = (off * HOP + N / 2) / SR
print(f"速度约 {60 / beat:.1f} 拍/分，beat = {beat:.4f}")
sec = [float(np.sqrt((x[i * SR:(i + 1) * SR] ** 2).mean())) for i in range(len(x) // SR)]
db = 20 * np.log10(np.array(sec) + 1e-6)
jump = sorted(range(2, len(db) - 2), key=lambda i: db[i:i + 2].mean() - db[i - 2:i].mean(), reverse=True)
seen = []
for i in jump:
    if all(abs(i - j) > 6 for j in seen):
        seen.append(i)
    if len(seen) == 3:
        break
print("音乐抬起来的地方（适合放在第一个切点或揭晓处）：")
for i in sorted(seen):
    k = round((i - t0) / beat)
    print(f"  {t0 + k * beat:.2f} 秒")
print("music_start = 抬起来的秒数 − 你想让它落在片子里的秒数")
