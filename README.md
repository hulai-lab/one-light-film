# one-light-film

把一个 SVG 标志做成「一束光」短片：光线跨镜头连续描出标志的每一笔，最后合成完整标志。

A Claude Code skill (plus standalone Python scripts) that turns an SVG logo into a short film where a single light traces the logo across shots.

![demo](docs/demo.gif)

## 工作原理

![构图草图、生成图、合成结果](docs/pipeline.jpg)

上：构图草图　中：生成的底图　下：合成结果

生图模型很难把线条画在指定坐标上，所以底图和光线分开处理：

1. 把 SVG 轮廓拆成若干笔，每个镜头对应一笔。
2. 按笔画坐标生成构图草图，作为参考图交给生图模型，让主体边缘落在笔画上。
3. 光线由脚本按 SVG 轮廓逐帧绘制，叠加在底图上。上一镜的终点就是下一镜的起点。

## 依赖

- Python 3.10+
- ffmpeg
- 生图服务（可选）：设置 `OPENAI_API_KEY` 后可自动出图；不设置则导出提示词，用其他支持参考图的工具生成

## 安装

```sh
git clone https://github.com/hulai-lab/one-light-film ~/.claude/skills/one-light-film
cd ~/.claude/skills/one-light-film
pip install -r requirements.txt
```

其他支持 `SKILL.md` 的编程助手，克隆到对应的 skills 目录即可。

## 快速开始

仓库自带示例和底图，不需要 API key：

```sh
cd examples/moon-hill
python ../../scripts/render.py film out.mp4
```

输出 1920×1080、30 fps、约 16 秒的无声视频。Apple Silicon 上约需 1 分钟。

## 使用

### 作为 skill

在 Claude Code 里提供 SVG 文件并说明需求，例如：

> 用 one-light-film 把 logo.svg 做成短片

助手会按 [SKILL.md](SKILL.md) 的步骤执行，每步完成后等待确认。

### 单独使用脚本

在包含 `film.json` 的目录下运行，`S` 为本仓库的 `scripts/` 路径：

| 命令 | 作用 | 输出 |
|---|---|---|
| `python $S/strokes.py logo.svg` | 标出每条轮廓的编号和 0–1 位置 | `strokes.png` |
| `python $S/guides.py` | 生成构图草图 | `guides/*.png` |
| `python $S/images.py` | 调用 OpenAI 接口生成底图（产生费用） | `images/*.png` |
| `python $S/images.py --print` | 只打印提示词，不联网 | 终端 |
| `python $S/render.py check` | 把笔画叠到底图上，检查对齐 | `check.jpg` |
| `python $S/beats.py music.mp3` | 分析音乐速度和起始位置 | 终端 |
| `python $S/render.py still 2.5 6` | 渲染指定时间（秒）的画面 | `still.jpg` |
| `python $S/render.py film out.mp4` | 渲染成片 | `out.mp4` |

`strokes.png` 示例，标注格式为 `轮廓编号:位置`：

<img src="docs/strokes.png" width="560" alt="strokes.png 示例">

## 配置

一条片子由一个 `film.json` 描述，完整示例见 [examples/moon-hill/film.json](examples/moon-hill/film.json)。单个镜头：

```json
{
  "image": "images/1.jpg",
  "stroke": [[0, 0, 0.5]],
  "beats": 6,
  "fx": ["fog"],
  "guide": [{"circle": [960, 470, 360], "fill": "#e8e2d0"}],
  "prompt": "A gigantic full moon rising just above a calm black sea at night"
}
```

`stroke` 的格式是 `[轮廓编号, 起点, 终点]`。全部字段见 [SKILL.md](SKILL.md#filmjson)。

## 已知限制

- 标志需要是矢量图；位图要先转成 SVG。
- 生成图和草图可能有几个像素的偏差，用 `align` 微调；偏差较大时需要重新生成。
- 使用视频素材时机位必须固定，否则光线会和主体错位。
- 仓库不含音乐，示例没有配乐。

## 版权说明

- 代码使用 [MIT](LICENSE) 许可。
- 示例标志为本项目绘制，示例底图由 AI 生成。
- 使用他人商标前请确认授权。国旗、国徽等标志的使用受相关法律限制。
- 这种表现形式并非本项目首创，已有汽车广告等先例。
