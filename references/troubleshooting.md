# 故障排查

## 1. 素材替换 `target_not_found`

- 先确认素材文件真的在输入目录中：`find /input -iname "*<asset>*"`。找不到时脚本无法替换，会在 `asset_map.json.placements` 标记 `asset_missing`，此时不要伪造素材，保持原图并如实记录。
- 找到素材但目标没命中：检查 SVG 中该对象是怎么写的：
  - 有 `id` / `class` / `data-object` / `aria-label` 与对象名或别名一致（忽略大小写、`-`/`_`/空格）；
  - 或对象名作为可见文字标签位于图标 `<g>` 内（仅当该分组是“小图标容器”：≤24 个图形子元素、≤30 个直接子节点时才会命中，避免误替换整张画布）；
  - 或 `<use>` / `<image>` 的 href 引用了素材文件名。
- 补充手段：在输入副本的 `assets_map.json` 中为对象添加精确选择器或落位，例如：

```json
{
  "assets": [
    {"object": "incubator", "asset": "incubator.svg",
     "targets": ["#icon-incubator", ".icon.incubator"],
     "placement": {"x": 224, "y": 140, "width": 112, "height": 100}}
  ]
}
```

`targets` 支持 `#id`、`.class`、`[data-x=y]`、`tag#id` 或纯 id 字符串；`placement` 给出目标局部坐标系的 `x,y,width,height`（或仅 `width,height` 居中于原图形包围盒）。改完重跑 `run` 并检查 `asset_map.json.placements` 的状态。

- 如果对象在图里只是普通几何图形、没有可识别标识，且题面有明确坐标/位置说明，可用 `placement` 直接指定；或让题面指定的“对象数量”与已落位数量比对，缺失的需人工补 `targets` 后重跑。

## 2. 术语 0 命中或误替换

- 看 `terms_map.json.mapping_mode` 与 `entries`：
  - `column variant -> canonical`、`canonical column with variant columns`、`headerless: col0 -> col1`、`generic: first column -> second column`。
  - 若方向反了（例如表头是 `canonical,alias` 却落到 generic），把 CSV 复制到工作目录并整理成 `variant,canonical` 两列后重跑。
- 替换对英文按词边界、忽略大小写并保留首字母大写/全大写；对中文直接子串、不区分大小写；多个变体按最长优先一次扫描，避免替换结果被再次替换。
- 术语只作用于文字节点（`text/tspan/title/desc`）与 `aria-label/data-label/title` 属性，不改其它科学内容。

## 3. PNG 渲染失败

脚本按顺序尝试：Python `cairosvg` → `rsvg-convert` → `inkscape` → ImageMagick(`magick`/`convert`) → 无头 chromium/chrome/msedge → 临时 `pip install --target ... cairosvg` 后重试。全部失败时：

- 单张排查：`python3 scripts/unify_series.py preview --svg /app/output/figures/x.svg --png /tmp/x.png` 查看错误信息；
- 常见原因：容器里缺少 cairo 动态库或浏览器；可尝试 `pip install cairosvg`（或 `pip install reportlab svglib` 不适用本脚本）、`apt-get install -y librsvg2-bin`（若允许）、设置 `CHROME_PATH` 指向浏览器；
- 若确实无法渲染：保留 SVG（主交付），确保 `result.json.limitations` 如实写明 `PNG preview rendering failed ...`；不要用空白/伪造 PNG 充数。

## 4. `style.json` 看似未生效

- 查看 `/app/output/style_guide.md` 和 `style_config.json.tokens`：色板/字体/字号是否符合预期？
- 若 `style.json` 字段名特殊（例如 `{"brand":{"mainColor":"#..."}}`），脚本可能只识别部分；把 `style.json` 副本改写为标准结构（见 `style_schema.md`）后重跑。
- 若题面文字要求与 `style.json` 冲突，以题面为准，并把题面要求写入标准 `style.json` 后重跑。
- 若使用参考图模式（`"reference_figure":"series_a.svg"`），参考图里若同时有 grid 浅灰与面板浅灰，提取的角色可能把 surface/grid 对调；可在 `style.json` 里显式覆盖 `palette.surface` / `palette.grid` 后重跑。

## 5. 复杂 CSS / 字体未统一

- 简单 `.class { ... }` / `#id { ... }` / `tag.class` 规则会被内联或改写；含后代/伪类/@media 的规则会原样保留但声明值仍被重写（颜色/字体/字号/线宽）。
- 若 `<style>` 里使用 `var(--x)` 颜色变量：脚本不会改写变量值；应把变量定义改为目标色，或在工作副本中替换所有 `var(--...)` 为具体颜色后重跑。
- 字体统一按 `font-family` 字符串写入；若设备缺少该字体，渲染器会回退到 sans-serif，这是正常现象，SVG 仍保留规范字体声明。

## 6. 位图输入（降级路径）

若某张“图稿”是 PNG/JPG 而非 SVG，SVG 脚本无法处理：使用可用的图像生成/编辑工具，把 `style_config.json` 的色板、字体、描边规则作为编辑约束，要求保持文字与布局不变；结果作为补充产物记录在 `result.json`，并在 `limitations` 说明该图走的是位图降级路径。绝不可用它替代已有矢量科学图中对文字/数值的保留。

## 7. 清理与打包

提交前删除 `__pycache__`、临时输出与任何二进制预览（平台测试阶段生成的图片不受限制，但提交包只允许文本文件）。使用 `python3 -m py_compile` 检查语法是本地行为，也会生成 `__pycache__`，记得清理。
