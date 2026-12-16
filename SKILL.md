---
name: series-figure-style-unifier
description: 为论文或汇报制作/修订系列科研插图时使用：依据给定的 style/style.json、参考图、素材表 assets_map.json 与术语表 terms.csv，把一组 SVG 图稿统一到同一套配色、字体、线宽、图标素材与术语，完整保留科学内容与布局，并交付可编辑 SVG、PNG 预览、可复用的 style_config.json / asset_map.json / terms_map.json 以及符合案例 output_contract 的 result.json。Use when a task asks to unify the visual style of a series of scientific figures, reuse provided icon assets and terminology, and deliver reusable style configuration plus result.json.
---

# Series Figure Style Unifier（系列图素材与风格统一）

## 0. 这个 Skill 解决什么

输入是同一套系列图稿的原始 SVG、`style.json`（或参考图/样式规则）、可能的 `assets_map.json` + 素材 SVG、`terms.csv`。输出是：

- 风格统一后的**可编辑 SVG**（保持 viewBox、布局、文字和科学数值不变）与对应 PNG 预览；
- 可复用的 `style_config.json`（设计 token + 源色→语义角色的映射 + 字号/线宽映射 + 复用步骤）；
- 可复用的 `asset_map.json`（对象→素材→每张图的落位记录与计数）；
- 可复用的 `terms_map.json`（术语变体→规范词及替换次数）；
- 符合平台约定的 `result.json`（含 `case_id`、`outputs`、`validation` 等）。

核心实现是一个**确定性 SVG 重排/重着色脚本**：它不改文字语义、不重画科学图形，只统一视觉属性并替换明确指定的图标素材。这比让图像生成模型重绘整张图更能保证“原有科学内容完整准确”。

## 1. 工作流程（按顺序执行）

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

### 第 2 步：运行主流水线

```bash
SKILL_DIR=""
for d in /app/submission /skills/weekly-skill "$(pwd)"; do
  if [ -f "$d/scripts/unify_series.py" ]; then SKILL_DIR="$d"; break; fi
done
echo "SKILL_DIR=$SKILL_DIR"

python3 "$SKILL_DIR/scripts/unify_series.py" run \
  --input /input --output /app/output --work /app/work
```

（也可直接写脚本绝对路径，例如 `python3 /app/submission/scripts/unify_series.py run --input /input --output /app/output --work /app/work`。默认输出目录就是 `/app/output`。）

脚本会自动：识别 `series_*.svg` 等图稿、`style.json`（含参考图/常见字段变体）、`assets_map.json`、素材 SVG、`terms.csv`、`output_contract`；解析目标风格 token；按语义角色统一配色/字体/字号/线宽/圆角/透明度；按 `terms.csv` 替换文字与无障碍标签；按素材表嵌入规范化后的素材；渲染 PNG；写出配置与 `result.json`；最后运行自检。

### 第 3 步：核对交付物（关键，不要跳过）

```bash
python3 "$SKILL_DIR/scripts/unify_series.py" validate --output /app/output
python3 -c "
import json; r=json.load(open('/app/output/result.json',encoding='utf-8'))
print(r['status'], r['validation']['passed'], r['validation']['summary'])
print('limitations:', r['limitations'])
print('unfilled_contract_fields:', r['unfilled_contract_fields'])
print('files:', r['files'])
"
ls -R /app/output
```

逐项确认：

- `status == "success"` 且 `validation.passed == true`；
- `output_contract` 要求的每个文件都存在于 `/app/output`（脚本按契约模板生成 `figures/{figure}.svg/.png` 等；若契约用了别的路径而解析器没有命中，**把产物复制/改名到契约要求的路径，并同步更新 `result.json` 的 `outputs` 与 `files`**）；
- `result.json` 含 `case_id` 与契约要求的全部字段；若 `unfilled_contract_fields` 非空，根据 `case.json` / `task.md` 的真实信息补全这些字段（值必须来自实际产物与检查，不能臆造）；
- 每个图稿都有 SVG 与 PNG（若案例要求 PNG）；
- 有素材表时：`asset_map.json` 中 `placements` 状态为 `replaced`/`inserted`，对象计数符合题面；`target_not_found` 必须排查（见 §3）；
- 有术语表时：`terms_map.json` 中 `applied_total > 0` 且仅替换了术语变体；
- `limitations` 为空或已理解并接受；若存在问题（例如无 PNG 渲染后端），先按 §4 修复，修不好要如实说明，不要写虚假通过。

### 第 4 步：目视检查（有看图能力时应做）

查看 `/app/output/figures/*.png`（或用 `python3 "$SKILL_DIR/scripts/unify_series.py" preview --svg <svg> --png <png>` 重新渲染后查看）：

- 同一系列图的配色、字体、字号层级、线宽、圆角、网格/面板底色是否一致；
- 文字、数字、坐标轴、图例内容是否完整无误；
- 图标素材是否替换到位、位置/大小合理、没有遮挡文字；
- 出现明显问题时，按 §3 调整后重跑，而不是手动修改最终 SVG 破坏一致性（手动修补仅限局部且必须重新通过校验）。

## 2. 脚本做了什么（判断规则）

- **颜色角色化**：收集所有源图颜色，按“色值接近 + 色相同族 + 上下文线索（id/class 含 axis/grid/highlight/primary 等）”聚类，再映射到风格 token 的语义角色（background / surface / text / muted / grid / axis / primary / secondary / accent / highlight / icon / extra_*）。所有 fill、stroke、stop-color、CSS 颜色声明、内联 style 都被改写；渐变 stop 同步；`none`/`url(...)`/`currentColor` 保持不变。
- **字体与字号**：统一 `font-family`（含 CSS 规则与内联 style）；字号按语义角色线索（`.title`、`.tick`、`axis-label` 等）优先吸附到目标字号体系，其余按最近规范字号吸附；字重归一为 normal/strong。
- **线宽/线端/连接/虚线/透明度/圆角**：吸附到目标 token（thin/regular/bold、round/butt、统一 dash）。
- **科学内容保护**：不改 viewBox、画布尺寸、坐标、路径、节点数量；不改任何文字（除非 `terms.csv` 明确要求）；不删除原有文本（替换图标时保留分组内的文字标签）。
- **素材替换**：读取 `assets_map.json` 支持多种写法（扁平 `{"sample_tube":"sample_tube.svg"}`、`{"assets":[...]}`、按图映射、带 `targets/selector` 等）。定位目标的优先级：显式选择器/ID → id/class/data-object/aria-label 与对象名/别名匹配 → 图内文字标签所属的“小图标分组” → `<use>/<image>` 引用。找到后保留分组变换与文字，仅把图形内容替换为规范化后的素材（自动按目标包围盒缩放、保留宽高比、ID 加前缀避免冲突、CSS 内联并去 class 避免污染）。素材统一重着色到 `icon` 角色（深色描边→icon 色，浅色→surface/background，彩色→对应语义角色）。同时输出 `assets/*.svg` 规范化素材库。
- **术语统一**：解析 `terms.csv` 的常见表头（variant/from/wrong/term ↔ canonical/to/correct 等；也支持 canonical 列 + 多语言/多variant 列、无表头两列、`|;` 分隔多 variant），对 `<text>/<tspan>/<title>/<desc>`、`aria-label/data-label/title` 做一次扫描替换，保留首字母大小写与全大写，记录每条替换次数。
- **验证**（写入 `result.json.validation`）：文本集合一致、形状计数一致（仅允许素材替换导致的计数变化）、调色板合规、字体族唯一、字号/线宽/线端/连接合规、viewBox 合法、PNG 有效、必需文件齐全、素材落位与计数检查。

## 3. 常见问题的处理

- **素材 `target_not_found`**：查看对应 SVG 里对象真实的容器写法（`grep -n "incubator\\|sample" /input/...svg`）。可在 `assets_map.json` 副本中为对象补充 `targets`（如 `"#icon-1"`、`.my-class`、`[data-object=...]`）或 `placement: {"x":..,"y":..,"width":..,"height":..}`，或修改脚本 `--input` 指向含修订后的目录；若没有素材表但题面明确要求复用某些素材，可在工作目录新建 `assets_map.json` 并在输入目录放置素材副本，再重跑。不要用图像模型重画已有矢量素材。
- **术语 0 命中**：检查 `terms.csv` 列方向与大小写/连字符；确认 `terms_map.json` 的 `mapping_mode` 是否符合预期；若表头不规范，可在工作副本中整理为标准 `variant,canonical` 两列后重跑。
- **PNG 渲染失败**：脚本会依次尝试 cairosvg、rsvg-convert、inkscape、ImageMagick、无头 Chromium/Edge，并尝试临时 `pip install cairosvg`。仍失败时可用 `preview --svg ... --png ...` 单张重试；若环境有网络可 `pip install cairosvg` 或 `pip install resvg-py` 等；实在不可用则交付 SVG 并在 `result.json.limitations` 如实写明（但先尽力修复）。
- **style.json 字段不规范或只有自然语言规则**：脚本内置多种字段名/嵌套解析与默认 token；查阅 `/app/output/style_guide.md` 与 `style_config.json`，若发现目标色/字体未按题面设置，可直接在 `/app/work/` 副本中把 `style.json` 改成标准结构（如 `{"palette":{"primary":"#..."}, "font_family":"...", "font_sizes":{"label":12}, "stroke":{"regular":1.5}}`）后重跑；若 `style.json` 给了参考 SVG，会从参考图提取 token。
- **确需新增/替换一张图**：把新 SVG 放入输入目录后重跑 `run`；或对单张新图复用已有配置：`python3 "$SKILL_DIR/scripts/unify_series.py" apply-style --style-config /app/output/style_config.json --input new.svg --output new.unified.svg --png new.png`，并把结果登记到 `result.json.outputs`。
- **输入是位图而非 SVG（本数据集未出现，仅作降级）**：不要硬套 SVG 脚本；以 `style_config.json` token 作为提示词驱动可用的生图/编辑模型，要求只改视觉风格、不改文字与布局，保留原图作为对照，并在结果中如实说明限制。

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
| 平台结果元数据 | `/app/output/result.json`（根目录固定名称） |
| 运行日志/详细校验 | `/app/work/run_log.json`、`/app/work/validation_report.json` |

`result.json` 的 `outputs` 列出每个产物的 `role`、`relative_path`、绝对 `path`、尺寸与说明；`figures` 给出每张图的源文件、SVG/PNG 路径、尺寸与逐项校验；`style_config` 内联核心 token 与映射，并指向 `style_config.json` 可复用文件。

## 5. 复用已有配置（新增/替换图稿）

```bash
python3 "$SKILL_DIR/scripts/unify_series.py" apply-style \
  --style-config /app/output/style_config.json \
  --input new_figure.svg --output new_figure.unified.svg --png new_figure.png
```

无需修改脚本：同一套 token、字体/字号/线宽规则继续生效；新图中未见过的新颜色会按明度/饱和度自动归入最接近的语义角色，并在返回 JSON 的 `new_colors` 中列出，便于复核。

## 6. 参考文档与自测

- `references/style_schema.md`：token 结构、`style.json` 可接受写法、如何调整/扩展风格。
- `references/output_contract_and_result.md`：`output_contract` 解析规则与 `result.json` 字段说明、如何补全字段。
- `references/troubleshooting.md`：素材/术语/渲染/字体等故障排查。
- 自测：`python3 "$SKILL_DIR/scripts/self_test.py"`（使用 `examples/demo_input`，覆盖素材替换、术语替换、PNG 渲染与 `apply-style` 复用）。

## 7. 硬性纪律

- 不修改 `/input` 下的原始材料；所有产物写到 `/app/output`，日志/中间文件写 `/app/work`。
- 不编造科学数据、不篡改文字/数值/图表语义；术语替换仅限 `terms.csv` 指定的变体。
- 不伪造验证结果；`validation.passed` 必须由脚本真实检查得出。若失败，先修复；无法修复就在 `limitations` 如实说明。
- 不在任何提交文件或输出里写入账号、口令、令牌或 API Key。
- 提交包仅包含文本文件（.md/.json/.py/.svg 等）；不要提交 `__pycache__`、图片二进制或临时文件。
