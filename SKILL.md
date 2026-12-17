---
name: series-figure-style-unifier
description: 为论文或汇报制作/修订系列科研插图时使用：依据给定的 style/style.json、参考图、素材表 assets_map.json 与术语表 terms.csv，把一组 SVG 图稿统一到同一套配色、字体、线宽、图标素材与术语，完整保留科学内容与布局，并交付可编辑 SVG、PNG 预览、HTML 验证报告、可复用的 style_config.json / asset_map.json / terms_map.json 以及符合案例 output_contract 的 result.json。Use when a task asks to unify the visual style of a series of scientific figures, reuse provided icon assets and terminology, and deliver reusable style configuration plus result.json.
---

# Series Figure Style Unifier（系列图素材与风格统一）

## 0. 这个 Skill 解决什么

输入是同一套系列图稿的原始 SVG、`style.json`（或参考图/样式规则）、可能的 `assets_map.json` + 素材 SVG、`terms.csv`。输出是：

- 风格统一后的**可编辑 SVG**（保持 viewBox、布局、文字和科学数值不变）与对应 PNG 预览；
- 自包含的 `validation_report.html`（逐项检查、色板/映射、素材落位、术语计数与限制）；
- 可复用的 `style_config.json`（token + 源色→语义角色映射 + 字号/线宽映射 + 解析后的 CSS 变量）；
- 可复用的 `asset_map.json`、`terms_map.json`；
- 符合平台约定的 `result.json`（含 `case_id`、`outputs`、`validation`、`contract_diagnostics` 等）。

核心是一个**确定性 SVG 重排/重着色脚本**（仅 Python 标准库）：不改文字语义、不重画科学图形，只统一视觉属性并替换明确指定的图标素材和术语；同一输入重复运行得到字节一致的 SVG 与一致的映射表。

## 1. 工作流程（按顺序执行）

> **执行纪律（很重要）**：`scripts/` 下两个 `.py` 合计约 200 KB，**不要通读源码**，也不要手工重画 SVG。直接执行第 2 步的 `run` 命令即可一次产出全部标准交付物；只有 `run` 返回非零或 `status=error` 时，才读 stderr 最后 20 行和 `references/troubleshooting.md` 定位。正常情况 **2–4 次工具调用、1–2 分钟**即可完成，不要调用外部生图/编辑模型（平台模型请求预算有限，容易超时）。只有 `run` 输出 `"status": "success"` 且 `"validation_passed": true` 时才进入交付核对；若因契约路径特殊而未通过，按第 3 步修正后重跑。

### 第 1 步：读取题目输入（必须先做）

```bash
ls -R /input | head -100
cat /input/case.json
[ -f /input/task.md ] && cat /input/task.md
```

从 `case.json` / `task.md` 记下四件事：

1. `case_id`（或案例编号）与任务要求；
2. `output_contract`：要求的输出文件名/路径、`result.json` 必填字段、PNG 是否必须；
3. 指定的对象、素材、数量、必须保留的内容与任何额外规则；
4. 风格要求（`style.json`、参考图、或题面文字里指定的颜色/字体/线宽）。

> 题面和 `case.json` 是最终依据。脚本会尽力自动解析，但你必须在运行后逐条核对题面要求是否被满足；脚本没覆盖的额外要求（诸如额外报告、特殊文件名、特定说明）由你基于真实结果补齐，**不得编造**。

### 第 2 步：环境预检与运行主流水线

```bash
SKILL_DIR=""
for d in /app/submission /skills/weekly-skill "$(pwd)"; do
  if [ -f "$d/scripts/unify_series.py" ]; then SKILL_DIR="$d"; break; fi
done
echo "SKILL_DIR=$SKILL_DIR"

# 可选：查看 PNG 渲染后端是否可用（cairosvg / rsvg-convert / inkscape / ImageMagick / 无头浏览器）
python3 "$SKILL_DIR/scripts/unify_series.py" doctor

python3 "$SKILL_DIR/scripts/unify_series.py" run \
  --input /input --output /app/output --work /app/work
```

（也可直接写脚本绝对路径。默认输出目录就是 `/app/output`。`run` 末尾打印 JSON 摘要；加 `--quiet` 可静默，结果仍写入 `result.json`。）

脚本会自动：识别 `series_*.svg` 等图稿、`style.json`（含参考图/常见字段变体）、`assets_map.json`、素材 SVG、`terms.csv`、`output_contract`（含 JSON Schema 的 `properties/required`，以及 `figures/{figure}.svg` 等模板路径和 `style.json` 之类的别名路径）；解析目标风格 token；按语义角色统一配色/字体/字号/线宽/圆角/透明度（支持 `hsl()/hsla()`、`rgba()`、8 位 hex、CSS `var(--x)`、`pt/em/rem/%` 字号与 `thin/medium/thick` 线宽关键字）；内联常见 CSS 规则（含后代/子组合器）；按 `terms.csv` 替换文字与无障碍标签；按素材表嵌入规范化后的素材；渲染 PNG；写出配置、`validation_report.html` 与 `result.json`；最后运行自检。若 `run` 打印 `validation_passed: true` 且 `status: success`，通常**无需再手工改任何文件**。

**批量处理多个案例目录：**

```bash
python3 "$SKILL_DIR/scripts/unify_series.py" batch \
  --input-root /path/to/cases_root --output-root /path/to/out_root --work-root /path/to/work_root
# 可选 --skip-png；每个子目录输出 <output-root>/<case-dir>/result.json
```

### 第 3 步：核对交付物（关键，不要跳过）

```bash
python3 "$SKILL_DIR/scripts/unify_series.py" validate --output /app/output
python3 -c "
import json; r=json.load(open('/app/output/result.json',encoding='utf-8'))
print(r['status'], r['validation']['passed'], r['validation']['summary'])
print('limitations:', r['limitations'])
print('unfilled_contract_fields:', r['unfilled_contract_fields'])
print('contract_diagnostics:', r.get('contract_diagnostics'))
print('files:', r['files'])
"
ls -R /app/output
```

逐项确认：

- `status == "success"` 且 `validation.passed == true`；
- `output_contract` 要求的每个文件都存在（脚本按模板生成 `figures/{figure}.svg/.png` 等；若契约用了别的路径而解析器没有命中，**把产物复制/改名到契约要求路径，并同步更新 `result.json` 的 `outputs` 与 `files`**）；
- `result.json` 含 `case_id` 与契约要求的全部字段；查看 `contract_diagnostics`：若 `unfilled_fields` 非空，依据 `case.json` / `task.md` 真实信息补全（值必须来自实际产物与检查，不能臆造）；若 `warnings` 提示契约结构未识别，按 `raw` 字段人工确认；
- 每个图稿都有 SVG 与 PNG（若案例要求 PNG）；
- 有素材表时：`asset_map.json` 中对象计数符合题面，`target_not_found` / `asset_missing` 为空；
- 有术语表时：`terms_map.json.applied_total > 0` 且仅替换了术语变体；
- `limitations` 为空或已理解并接受；若存在问题（例如无 PNG 渲染后端），先按 §4 修复，修不好要如实说明，不要写虚假通过。

### 第 4 步：目视检查（有看图能力时应做）

查看 `/app/output/figures/*.png`（或用 `preview --svg <svg> --png <png>` 重新渲染后查看），同时可打开 `/app/output/validation_report.html` 快速浏览检查项与映射：

- 同一系列图的配色、字体、字号层级、线宽、圆角、网格/面板底色是否一致；
- 文字、数字、坐标轴、图例内容是否完整无误；
- 图标素材是否替换到位、位置/大小合理、没有遮挡文字；
- 出现明显问题时，按 §3 调整后重跑，而不是手动修改最终 SVG 破坏一致性（手动修补仅限局部且必须重新通过校验）。

## 2. 脚本做了什么（判断规则）

- **颜色角色化**：收集源图颜色（含 `hsl()/hsla()`、CSS `var(--x)`、hex4/8 透明度），以 RGB + CIE Lab 距离聚类；带 id/class/祖先分组线索的色值优先语义投票；中性色按 Lab 最近目标角色吸附；彩色按上下文投票或稳定频次顺序映射到 primary → secondary → accent → highlight → extra_*。与调色板**完全相同**的源色保持其自身角色（不参与投票重排），两种不同的调色板色（如纸白 `#ffffff` 与面板 `#f4f6f8`）不会被合并到同一簇，极深色（明度 < 0.22）按中性墨色处理——因此把已统一的图与 `style_config.json` 再次作为输入重跑时结果逐字节不变。同一源色跨图一致；fill/stroke/stop-color/CSS 声明/内联 style 全部改写；`none`/`url(...)`/`currentColor` 保持；透明度保留为 `rgba()`。
- **字体与字号**：统一 `font-family`（含 CSS 规则与内联 style）；字号支持 `px`/`pt`/`pc`/`in`/`cm`/`mm`/`em`/`rem`/`%`（`em/rem/%` 以 12px 为约定基准），按语义线索（`.title`、`.tick`、`axis-label`、`legend` 等）优先吸附，其余按最近规范字号吸附；字重归一为 normal/strong。
- **线宽/线端/连接/虚线/透明度/圆角**：吸附到 thin/regular/bold；`thin/hairline/medium/regular/bold/thick` 关键字与 `pt` 线宽可转换；统一 linecap/linejoin/dash/opacity。
- **CSS 处理**：`<style>` 中 tag/#id/.class/属性选择器的复合选择器，以及后代（空格）与子（`>`）组合器会被内联为属性样式并删除已内联规则；仍无法处理的（兄弟组合器、伪类、`@media`）保留在 `<style>` 中但颜色/字体/字号/线宽声明仍被重写；素材内的规则用 ID 作用域避免污染主图。
- **科学内容保护**：不改 viewBox、画布尺寸、坐标、路径、节点数量；不改任何文字（除非 `terms.csv` 明确要求）；不删除原有文本（替换图标时保留分组内的文字标签）。校验新增 `numeric_text_preserved`、`layout_bbox_stable` 等强约束。
- **素材替换**：支持多种 `assets_map.json` 写法（扁平字典、`assets` 列表、按图映射、`targets/placement`）。定位优先级：显式选择器（支持复合选择器与后代/子组合器）→ id/class/data-object/aria-label 精确匹配 → 保守的标识子串模糊匹配 → 图内文字标签所属的小图标分组 → `<use>/<image>` 引用 → `placement.bbox`/中心点最近的几何分组。找到后保留分组内文字，将图形内容替换为规范化素材（自动按目标包围盒等比缩放，ID 加统一前缀并修正 `url(#id)` / `clip-path` / `fill` 引用避免冲突；保留素材 `<defs>` 渐变/裁剪并统一 `stop-color`）。素材深色描边映射到 `icon`，浅色映射到 background/surface。输出 `assets/*.svg` 规范化素材库。
- **术语统一**：解析 `terms.csv` 常见表头（variant/from/wrong/term ↔ canonical/to/correct，canonical 列 + 多 variant 列，无表头两列，`|;` 分隔多 variant）；英文按词边界、忽略大小写并保留首字母/全大写风格；多词变体容忍空格/连字符/下划线/斜杠/中点差异；全角/兼容字符变体（如 `ｉｎｃｕｂａｔｏｒ`）额外生成 NFKC 折叠匹配，但只对确实包含兼容字符的文本计数，不会把已规范的普通文本重复计数；中文直接子串替换；最长优先一次扫描。
- **验证**（写入 `result.json.validation` 与 `validation_report.html`）：文本集合一致、数值 token 一致、包围盒稳定、形状计数（素材替换时按允许变化记录）、调色板合规、字体族唯一、字号/线宽/线端/连接合规、viewBox 合法、PNG 有效（存在 PNG 后端时）、必需文件齐全、素材落位与预期计数检查。

## 3. 常见问题的处理

- **素材 `target_not_found`**：查看对应 SVG 里对象真实的容器写法（`grep -n "incubator\\|sample" /input/...svg`）。可在 `assets_map.json` 副本中为对象补充 `targets`（如 `#icon-1`、`.my-class`、`.panel > g.icon`、`[data-object=...]`）、`placement` 的新增坐标（`x,y,width,height`）或定位提示（`bbox:[x,y,w,h]` / `cx,cy`），或让 `--input` 指向修订后的目录后重跑。若对象确实无任何标识、位置也未给出，脚本会如实报 `target_not_found`，不要猜一个位置强行替换。
- **术语 0 命中**：检查 `terms.csv` 列方向与大小写/连字符；确认 `terms_map.json.mapping_mode` 是否符合预期；若表头不规范，把 CSV 整理成 `variant,canonical` 两列后重跑。全角变体按原始兼容字符匹配；若发现混合宽度写法，可补充对应变体或规范字形后在副本中重跑。
- **CSS 变量 / HSL 未生效**：脚本会从 `<style>` 与内联 `style` 收集 `--x: value`（支持简单引用与 fallback），解析为具体色值后应用，并在 `style_config.json.css_variables` 中记录解析结果；若变量定义在外部 CSS 文件或由 JS 注入，先把对应变量定义放入 SVG 的工作副本中；复杂 `calc()` 仍需手工展开。
- **PNG 渲染失败**：脚本依次尝试 cairosvg、rsvg-convert、inkscape、ImageMagick、无头 Chromium/Edge；**默认不会联网安装**（沙箱评分环境常离线），只有加 `--allow-pip` 才尝试临时 `pip install cairosvg`。用 `doctor` 先查看可用后端；若确实不可用，交付 SVG 并在 `result.json.limitations` 如实写明，状态会标为 `partial`，不得伪造 PNG。
- **style.json 字段不规范或只有自然语言规则**：脚本内置多种字段名/嵌套解析与默认 token；查阅 `style_guide.md`、`style_config.json` 与 `validation_report.html`。若目标色/字体未按题面设置，可在工作副本把 `style.json` 改为标准结构（见 `references/style_schema.md`）后重跑；若 `style.json` 仅给 `reference_figure`，会从参考图提取 token。
- **确需新增/替换一张图**：把新 SVG 放入输入目录后重跑 `run`；或复用已有配置：
  `python3 "$SKILL_DIR/scripts/unify_series.py" apply-style --style-config /app/output/style_config.json --input new.svg --output new.unified.svg --png new.png`
  并把结果登记到 `result.json.outputs`。
- **输入是位图而非 SVG（降级）**：不要硬套 SVG 脚本；以 `style_config.json` token 作为约束驱动可用的图像编辑工具，要求只改视觉风格、不改文字与布局，保留原图作为对照，并在结果中如实说明限制。

## 4. 交付清单与路径约定

| 角色 | 默认路径（除非 output_contract 另行指定） |
|---|---|
| 统一后 SVG 图稿 | `/app/output/figures/<原文件名>.svg` |
| PNG 预览 | `/app/output/figures/<原文件名>.png` |
| 可复用样式配置 | `/app/output/style_config.json` |
| 可复用素材映射 | `/app/output/asset_map.json` |
| 术语映射 | `/app/output/terms_map.json` |
| 规范化素材库 | `/app/output/assets/*.svg`（仅有素材时） |
| 人类可读样式指南 | `/app/output/style_guide.md` |
| HTML 验证报告 | `/app/output/validation_report.html` |
| 平台结果元数据 | `/app/output/result.json`（根目录固定名称） |
| 运行日志/详细校验 | `/app/work/run_log.json`、`/app/work/validation_report.json` |

`result.json` 的 `outputs` 列出每个产物的 `role`、`relative_path`、绝对 `path`、尺寸与说明；`figures` 给出每张图的源文件、SVG/PNG 路径、尺寸与逐项校验；`style_config` 内联核心 token 与映射并指向可复用文件；`contract_diagnostics` 记录契约字段收集、未填字段与告警。

## 5. 复用已有配置（新增/替换图稿）

```bash
python3 "$SKILL_DIR/scripts/unify_series.py" apply-style \
  --style-config /app/output/style_config.json \
  --input new_figure.svg --output new_figure.unified.svg --png new_figure.png
```

无需修改脚本：同一套 token、字体/字号/线宽规则继续生效；新图中未见过的新颜色按 Lab 感知距离和明度/饱和度自动归入最接近的语义角色，并在返回 JSON 的 `new_colors_mapped` 中列出（若语义不对，把该色补进配置的 `color_role_map` 后重跑）。

也可以把 `style_config.json` 与已统一的 SVG 一起放回输入目录直接重跑 `run`：脚本识别自身 `series-style-config/v1` 结构，只读取 `tokens`（忽略 `color_role_map`/`font_size_map`/`stroke_width_map` 等诊断表与规则文本），且对已统一的颜色/字号/线宽/内嵌素材保持原样，输出 SVG 逐字节不变（幂等），可安全用于批量重跑与复检。

## 6. 参考文档与自测

- `references/style_schema.md`：token 结构、`style.json` 可接受写法、CSS 变量/单位、手动调整方法。
- `references/output_contract_and_result.md`：`output_contract`（含 JSON Schema）解析规则、`result.json` 字段、校验项与补齐步骤。
- `references/troubleshooting.md`：素材/术语/CSS/渲染/字体/位图降级排查。
- `CHANGELOG.md`：版本变更记录。
- 自测：`python3 "$SKILL_DIR/scripts/self_test.py"`。覆盖 demo（素材+术语+PNG+`apply-style`）、高级 fixture（HSL/CSS 变量/后代 CSS/pt-em 字号/嵌套多面板/CJK 与全角术语/JSON Schema 契约）、渐变+clipPath 素材与几何定位、缺失素材/畸形 SVG/空目录、`doctor`/`batch`、确定性 SVG 哈希与核心单元测试。

## 7. 硬性纪律

- 不修改 `/input` 下的原始材料；所有产物写到 `/app/output`，日志/中间文件写 `/app/work`。
- 不编造科学数据、不篡改文字/数值/图表语义；术语替换仅限 `terms.csv` 指定的变体。
- 不伪造验证结果；`validation.passed` 必须由脚本真实检查得出。若失败，先修复；无法修复就在 `limitations` 如实说明。
- 不在任何提交文件或输出里写入账号、口令、令牌或 API Key。
- 提交包仅包含文本文件（.md/.json/.py/.svg 等）；不要提交 `__pycache__`、图片二进制或临时文件（预览图片仅放在 GitHub 仓库的 `docs/` 下供展示，不进入提交包）。
