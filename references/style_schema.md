# Style tokens 与 `style.json` 说明

## 1. 规范化后的 token 结构（`style_config.json.tokens`）

```json
{
  "palette": {
    "background": "#ffffff", "surface": "#f4f6f8", "text": "#1f2933",
    "muted": "#6b7280", "grid": "#d9dee5", "axis": "#4b5563",
    "primary": "#2f6fed", "secondary": "#f2994a", "accent": "#27ae60",
    "highlight": "#d64545", "icon": "#2f6fed",
    "extra_1": "#7b61ff", "extra_2": "#17a2b8", "extra_3": "#e0a100", "extra_4": "#d9538f"
  },
  "fonts": {
    "family": "Arial, Helvetica, sans-serif",
    "sizes": {"title": 18, "subtitle": 15, "label": 12, "tick": 11, "annotation": 11, "small": 10},
    "weight_normal": 400, "weight_strong": 700
  },
  "stroke": {"thin": 1, "regular": 1.5, "bold": 2, "linecap": "round", "linejoin": "round", "dash": "6 4"},
  "opacity": {"full": 1, "soft": 0.75, "muted": 0.5, "faint": 0.25},
  "geometry": {"corner_radius": 4}
}
```

角色语义：

| 角色 | 典型用途 |
|---|---|
| background | 画布/整图底色 |
| surface | 面板、图例卡片、浅色填充块 |
| text | 标题、正文、主要标签 |
| muted | 注释、次要说明、弱化标签 |
| grid | 网格线、辅助线、浅边框 |
| axis | 坐标轴线、刻度文字、深色边框 |
| primary / secondary / accent / highlight | 数据系列、强调、警示色（按语义顺序分配） |
| icon | 素材图标主描边色（默认同 primary） |
| extra_1..4 | 超过 4 种彩色时的补充色位 |

## 2. 脚本能自动识别的 `style.json` 写法

- 颜色：`palette` / `colors` / `colour` 等嵌套字典中按角色名命名的十六进制/rgb/命名色；也支持调色板列表（`["#...", ...]`，自动按 background/primary/secondary/... 顺序分配）。
- 字体：`font_family` / `fonts.family` / `typeface` / `fontFamily`。
- 字号：`font_sizes` / `font_size` / `typography.sizes` 等，键名含 title/subtitle/label/tick/annotation/legend/small。
- 线宽：`stroke.thin/regular/bold`、`stroke_width`、`line_width` 等；线端/连接/虚线/透明度/圆角同理。
- 规则文本：`rules` / `guidelines` / `requirements` / `notes` 等字符串数组（原样写入 `style_config.rules` 与 `style_guide.md`）。
- 参考图：`reference` / `reference_figure` / `anchor` / `source_figure` / `source` 指向同目录或输入目录下的 `.svg`；上述结构化字段缺省时会从参考图提取色板、字体与字号。
- 显式颜色映射：`role_map` / `color_map` / `semantic_colors`，例如 `{"#1f77b4":"primary"}` 或 `{"#1f77b4":"#2f6fed"}`。

## 3. 自动推导规则

- 源色先按距离/色相族聚类；带 id/class 线索（如 `grid-lines`、`axis`、`highlight`、`warning`）的像素有更强角色投票；中性色吸取到最接近的目标中性色角色；彩色按上下文投票或按稳定频次顺序占据 primary → secondary → accent → highlight → extra_*。
- 字号优先按语义线索（`.title` / `.tick` / `axis-label` / `legend` 等）吸附到对应目标字号，其余按最近规范字号吸附；所有图共享同一映射，保证跨图一致。
- 线宽吸附到 thin/regular/bold 三档；透明度吸附到 `opacity` 四档；`stroke-linecap/linejoin` 统一；虚线统一为 `stroke.dash`。

## 4. 手动调整风格

若题面给的是文字描述（如“主色 #1F4E79，字体 Helvetica，线宽 1.25”），而 `style.json` 不在或字段不规范：

1. 不要直接改 `style_config.json` 后假装重跑；应构造规范的 `style.json` 到工作目录的输入副本中，再执行 `run`。
2. 最小示例：

```json
{
  "palette": {"background": "#ffffff", "text": "#1a1a1a", "primary": "#1F4E79", "secondary": "#D9822B"},
  "font_family": "Helvetica, Arial, sans-serif",
  "font_sizes": {"title": 18, "label": 12, "tick": 10},
  "stroke": {"thin": 0.75, "regular": 1.25, "bold": 2},
  "rules": ["保留全部原始标注与数值"]
}
```

3. 重跑后再次执行 `validate` 并核对 `style_guide.md` 中的色板/字体表。

## 5. 复用模式下的新颜色

`apply-style` 对配置里未出现的新颜色：近白 → background/surface，深灰/黑 → icon（素材）或 text，低饱和灰 → muted，彩色 → 色相/饱和度最接近的 primary/secondary/accent/highlight/extra_*。结果 JSON 的 `new_colors` 会列出这些自动决定，供你复核（若语义明显不对，应把新色补进配置的颜色映射后重跑）。
