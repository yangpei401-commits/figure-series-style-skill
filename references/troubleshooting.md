# 故障排查

## 0. 先跑 `doctor`

```bash
python3 scripts/unify_series.py doctor
```

输出 Python/平台、各 PNG 后端是否可用（`cairosvg_module`、`rsvg_convert`、`inkscape`、`imagemagick`、`browser`）以及 `any_png_backend`，用于判断是否需要修复渲染环境。

## 1. 素材替换 `target_not_found`

- 先确认素材文件真的在输入目录中：`find /input -iname "*<asset>*"`。找不到时脚本会在 `asset_map.json.placements` 标记 `asset_missing`，此时不要伪造素材，保持原图并如实记录。
- 找到素材但目标没命中：检查 SVG 中该对象是怎么写的，脚本按以下优先级寻找：
  1. 显式 `targets` / `selector`（支持 `#id`、`.class`、`[data-x=y]`、`tag#id` 以及 `.panel > g.icon` 这类后代/子组合器）；
  2. `id` / `class` / `data-object` / `aria-label` 与对象名或别名精确匹配（忽略大小写、`-`/`_`/空格）；
  3. 保守的标识子串模糊匹配（长度 ≥5 且长度差 ≤1.6 倍，如 `sampletube` ↔ `sample-tube-icon`）；
  4. 对象名作为可见文字标签位于“小图标容器” `<g>` 内（≤24 个图形子元素、≤30 个直接子节点，避免误替换整张画布）；
  5. `<use>` / `<image>` 的 href 引用素材文件名；
  6. `placement.bbox: [x,y,w,h]` 或 `placement.cx/cy` 最近的几何分组（距离阈值约 40–60px），适用于无任何标识的图标。
- 补充手段：在输入副本的 `assets_map.json` 中为对象添加精确选择器或落位提示：

```json
{
  "assets": [
    {"object": "incubator", "asset": "incubator.svg",
     "targets": ["#icon-incubator", ".icon.incubator"],
     "placement": {"bbox": [224, 140, 112, 100]}}
  ]
}
```

- `placement` 两种用途：
  - 给出 `x, y, width, height`：目标已找到时按该坐标缩放替换；目标找不到时在画布根层新增嵌入（`status: inserted`）；
  - 给出 `bbox` 或 `cx, cy`：仅作为几何定位提示，找到最接近的小分组后替换其内容（`method: geometric-nearest`）。
- 若对象只是普通几何图形、既无标识也无位置信息，会如实报 `target_not_found`；补充 `targets` / `bbox` 后重跑，不要猜位置强行替换。

## 2. 术语 0 命中或误替换

- 看 `terms_map.json.mapping_mode` 与 `entries`：`column variant -> canonical`、`canonical column with variant columns`、`headerless: col0 -> col1`、`generic: first column -> second column`。若方向反了，把 CSV 复制到工作目录整理成 `variant,canonical` 两列后重跑。
- 替换规则：英文按词边界、忽略大小写并保留首字母大写/全大写；多词变体容忍空格/连字符/下划线/斜杠/中点差异；全角/兼容字符变体（如 `ｉｎｃｕｂａｔｏｒ`）按原始兼容字符直接匹配，并额外提供 NFKC 折叠匹配以覆盖混合宽度写法，但只对确实包含兼容字符的匹配计数；中文直接子串替换；多个变体按最长优先一次扫描，避免替换结果被二次替换。
- 术语只作用于文字节点（`text/tspan/title/desc`）与 `aria-label/data-label/title` 属性，不改其它科学内容。
- 若全角字符混合出现且无法命中，在 `terms.csv` 中补充对应变体或把工作副本的文本规范为标准宽度后重跑。

## 3. PNG 渲染失败

脚本按顺序尝试：Python `cairosvg` → `rsvg-convert` → `inkscape` → ImageMagick(`magick`/`convert`) → 无头 chromium/chrome/msedge。**默认不会尝试网络安装**（评分容器常离线），只有显式传入 `--allow-pip` 才会临时 `pip install --target ... cairosvg` 后重试。

- 单张排查：`python3 scripts/unify_series.py preview --svg /app/output/figures/x.svg --png /tmp/x.png` 查看返回 JSON（`ok`、`backend`、`error`、`pip_fallback`）；
- 常见修复：`pip install cairosvg`（若允许联网/已有缓存）、`apt-get install -y librsvg2-bin`、设置 `CHROME_PATH` 指向浏览器；
- 若确实无法渲染：保留 SVG（主交付），`result.json.limitations` 会写明 PNG 失败原因，状态为 `partial`；不要用空白/伪造 PNG 充数。

## 4. `style.json` 看似未生效

- 查看 `/app/output/style_guide.md`、`style_config.json.tokens` 与 `validation_report.html`：色板/字体/字号是否符合预期？
- 若 `style.json` 字段名特殊（例如 `{"brand":{"mainColor":"#..."}}`），脚本可能只识别部分；把 `style.json` 副本改写为标准结构（见 `style_schema.md`）后重跑。
- 若题面文字要求与 `style.json` 冲突，以题面为准，并把题面要求写入标准 `style.json` 后重跑。
- 若使用参考图模式（`"reference_figure":"series_a.svg"`），参考图里若同时有 grid 浅灰与面板浅灰，提取的角色可能把 surface/grid 对调；可在 `style.json` 里显式覆盖 `palette.surface` / `palette.grid` 后重跑。

## 5. 复杂 CSS / 字体未统一

- `<style>` 中由 tag / `#id` / `.class` / `[attr=value]` 组成的复合选择器，以及后代（空格）与子（`>`）组合器规则，会被内联为属性样式并移除已内联规则；兄弟组合器（`+`/`~`）、伪类、`@media` 等仍保留在 `<style>` 中，但其中的颜色/字体/字号/线宽声明仍会被重写。
- CSS 自定义属性 `var(--x)` 会从 `<style>` 与内联 `style` 的 `--x: value` 定义中收集并解析（支持简单变量引用与 fallback）；解析结果写入 `style_config.json.css_variables`。定义在外部 CSS 文件或由 JS 注入的变量无法收集，需先把定义移入 SVG 工作副本；`calc()` 颜色需手工展开。
- 字体统一按 `font-family` 字符串写入；若设备缺少该字体，渲染器会回退到 sans-serif，这是正常现象，SVG 仍保留规范字体声明。

## 6. 位图输入（降级路径）

若某张“图稿”是 PNG/JPG 而非 SVG，SVG 脚本无法处理：使用可用的图像生成/编辑工具，把 `style_config.json` 的色板、字体、描边规则作为编辑约束，要求保持文字与布局不变；结果作为补充产物记录在 `result.json`，并在 `limitations` 说明该图走的是位图降级路径。绝不可用它替代已有矢量科学图中对文字/数值的保留。

## 7. 结果复现与清理

- 确定性：同一输入与配置重复运行，SVG 输出字节与 `style_config.json` 映射表、`validation_report.html` 一致；仅 `result.json` 的 `generated_at`、`duration_seconds` 与日志时间不同。若需比对请以 SVG 哈希与配置映射为准。
- 批量自测：`python3 scripts/self_test.py` 会临时生成 fixture 并在成功时自动清理临时目录。
- 提交前删除 `__pycache__`、`*.pyc`、临时输出与任何位于提交包内的二进制预览（平台测试阶段生成的图片不受限制，但提交包只允许文本文件）。`python3 -m py_compile` 也会生成 `__pycache__`，记得清理。
