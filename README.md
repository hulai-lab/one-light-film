# one-light-film · 一束光

一束光从一个画面跑进下一个画面，每个镜头只画标志的一笔，最后合成完整的标志。

给一个 SVG 标志，这个 skill 带着你的 AI 编程助手一步步做完：拆笔画 → 画构图草图 → 写提示词出图 → 把光画上去 → 踩着音乐出片。

## 为什么线能对上
**光不让 AI 画。** AI 只出底下的实景，光是代码按标志的矢量轮廓画的。生图前先给 AI 一张灰底草图，写明圆在哪、多大，月亮、车轮、屋顶才会正好压在线上。

## 装
下载到你的 skills 目录（下面是 Claude Code 的位置，用别的助手就换成它的目录），再装依赖：

```sh
git clone https://github.com/hulai-lab/one-light-film ~/.claude/skills/one-light-film
cd ~/.claude/skills/one-light-film
pip install -r requirements.txt   # Python 3.10+，另外要有 ffmpeg
```

然后对它说：「用 one-light-film，把这个 logo.svg 做成一束光宣传片。」

## 先跑一遍示例
图已经放好了，不用任何 key：

```sh
cd examples/moon-hill
python ../../scripts/render.py film out.mp4
```

## 要花钱吗
代码免费。出图要用你自己的生图账号：设了 `OPENAI_API_KEY` 就自动出；没有就 `python images.py --print`，把提示词和草图贴进你常用的工具。

## 说明
- 创意不是我们首创，较早的一条是奔驰的广告片；这里分享的是做法。
- 标志多半是别人的商标，国旗、国徽等有专门的法律规定，用之前先弄清楚能不能用。别让人误以为是官方出品。
- 示例标志是为演示自己画的，示例图由 AI 生成。
- 代码用 MIT 许可，随便拿去改。
