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

- 颜色：`palette` / `colors` / `colour` 等嵌套字典中按角色名命名的颜色；支持 hex 3/4/6/8、`rgb()/rgba()`、`hsl()/hsla()` 与常见 CSS 命名色。也支持调色板列表（`["#...", ...]`，自动按 background/primary/secondary/... 顺序分配）。
- 自定义属性：`css_variables` 记录从输入 SVG 的 `<style>` / `style` 属性中收集并解析后的 `--name` 值；颜色类变量统一存为 `#rrggbb`，方便直接复用。
- 字体：`font_family` / `fonts.family` / `typeface` / `fontFamily`；输出统一写入第一个族名/完整字体栈（`fonts.family`）。
- 字号：`font_sizes` / `font_size` / `typography.sizes` 等，键名含 title/subtitle/label/tick/annotation/legend/small；输入 SVG 中的 `pt`、`pc`、`in`、`cm`、`mm`、`em`、`rem`、`%` 字号会换算为 px（`em/rem/%` 约定 12px 基准，可在文档中说明该假定）。
- 线宽：`stroke.thin/regular/bold`、`stroke_width`、`line_width` 等；源 SVG 中的 `thin/hairline/light/medium/regular/normal/bold/thick/heavy` 关键字与 `pt` 线宽会被换算/吸附到目标三档。
- 线端/连接/虚线/透明度/圆角：`stroke-linecap`、`stroke-linejoin`、`stroke-dasharray`、`opacity`、`corner_radius` 等同理。
- 规则文本：`rules` / `guidelines` / `requirements` / `notes` 等字符串数组（原样写入 `style_config.rules` 与 `style_guide.md`）。
- 参考图：`reference` / `reference_figure` / `anchor` / `source_figure` / `source` 指向同目录或输入目录下的 `.svg`；结构化字段缺省时从参考图提取色板、字体与字号。
- 显式颜色映射：`role_map` / `color_map` / `semantic_colors`，例如 `{"#1f77b4":"#2f6fed"}`（`explicit_color_map` 中的映射优先级最高）。

## 3. 自动推导规则

- **聚类**：源色按 RGB 与 CIE Lab 感知距离阈值合并为同色族；带 id/class 线索（如 `grid-lines`、`axis`、`highlight`、`warning`）的像素有更强角色投票；中性色取 Lab 最近的目标中性色角色；彩色按上下文投票或按稳定频次顺序占据 primary → secondary → accent → highlight → extra_*。
- **字号**：带 `.title` / `.tick` / `axis-label` / `legend` 等线索的字号先按语义角色吸附到对应目标字号，其余按最近规范字号吸附；所有图共享同一映射，保证跨图一致。
- **线宽/透明度**：线宽吸附到 thin/regular/bold 三档；透明度吸附到 `opacity` 四档（接近则不补齐为奇数值）；`stroke-linecap/linejoin` 统一；虚线统一为 `stroke.dash`。
- **CSS**：`<style>` 内的简单/复合选择器、后代与子组合器规则会被内联为属性样式；复杂选择器（兄弟、伪类、`@media`）原样保留但声明值仍被重写。素材内规则用 ID 作用域。
- **确定性**：同一输入、同一配置重复运行，SVG 输出字节一致，`style_config.json` 的映射表与 `validation_report.html` 一致（`result.json` 的 `generated_at`、`duration_seconds` 为运行信息会变化，不参与内容一致性判断）。
- **自回灌幂等**：把某次 `run` 产出的 `figures/*.svg` 与 `style_config.json` 放回输入目录再次 `run`，脚本按 `schema: series-style-config/v1` 只读 `tokens`（不读 `color_role_map`/`font_size_map`/`stroke_width_map`/`rules` 等诊断段），并把与调色板相同的颜色、已归一的字号/线宽视作规范值，输出 SVG 逐字节不变；内嵌素材 `<svg data-asset-id=...>` 不再被二次改动。

## 4. 手动调整风格

若题面给的是文字描述（如“主色 #1F4E79，字体 Helvetica，线宽 1.25”），而 `style.json` 不在或字段不规范：

1. 不要把 `style_config.json` 当成普通 `style.json` 手工改字段后假装重跑；应构造规范的 `style.json` 到工作目录的输入副本中，再执行 `run`（脚本虽能识别自身 `series-style-config/` 结构并只读取 `tokens`，但手改配置仍以标准 `style.json` 为准）。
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

3. 重跑后再次执行 `validate` 并核对 `style_guide.md` 与 `validation_report.html` 中的色板/字体/检查表。

## 5. 复用模式下的新颜色

`apply-style` 对配置里未出现的新颜色：近白 → background/surface，深灰/黑 → icon（素材）或 text，低饱和灰 → muted，彩色 → Lab 距离 + 色相代价最接近的 primary/secondary/accent/highlight/extra_*。结果 JSON 的 `new_colors_mapped` 会列出这些自动决定，供复核（若语义明显不对，应把新色补进配置的 `color_role_map` 后重跑）。
