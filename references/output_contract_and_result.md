# `output_contract` 解析与 `result.json` 字段

## 1. 脚本如何读取输出契约

脚本在 `case.json` 中按以下顺序/位置寻找契约（不区分大小写）：`output_contract`、`deliverables`、`expected_outputs`、`required_outputs`、`outputs_spec`、`output_files`、`delivery_contract`，并递归搜索嵌套字典中的 `output_contract`。

- **文件路径**：提取所有形如 `*.svg` / `*.png` / `*.json` / `*.md` / `*.csv` / `*.yaml` / `*.yml` / `*.txt` 的纯路径字符串。含 `{figure}`、`{name}`、`{stem}`、`{id}` 等占位符的模板会按每张图展开；直接写图名的路径会对应到该图；目录/通配符会作为目录提示；未知额外路径记录到 `result["limitations"]`，JSON/文本占位文件会按需生成。
- **result.json 必填字段**：
  - 支持 `result_json` / `result_fields` / `required_fields` 等列表与字典结构；
  - 支持 **JSON Schema 风格**：`properties` 的键、`required` 数组（含嵌套 `type: object` 属性）都会被收集；
  - 内置别名自动填充（`case_id`、`status`、`summary`、`outputs`、`files`、`figures`、`style_config`、`asset_map`、`terms_map`、`validation`、`limitations` 等）；
  - 无法自动推导的字段写入 `result.json.unfilled_contract_fields`（值为 `null`），并在 `contract_diagnostics.unfilled_fields` 中列出；阅读 Skill 的 AI 须根据真实信息补全。
- **诊断字段** `result.json.contract_diagnostics`：`found`、`required_fields`、`unfilled_fields`、`extra_paths`、`schema_detected`、`warnings`、`notes`。若契约结构未被识别，`warnings` 会提示并保留原始契约内容。
- 未提供契约时使用默认布局：`figures/<stem>.svg`、`figures/<stem>.png`、根目录各配置 JSON、`result.json`、`style_guide.md`、`validation_report.html`。

## 2. `result.json` 主要字段

| 字段 | 含义 |
|---|---|
| `schema` | 固定 `series-unify-result/v1` |
| `skill` | 名称、版本与算法版本（`algorithm_version`） |
| `case_id` | 来自 `case.json` 的 `case_id`/`id` 等，或目录名 |
| `status` | `success` / `partial` / `error` |
| `summary` | 一句话总结（图数、调色板、术语替换数、素材落位数） |
| `outputs[]` | 每个产物：`id`、`role`、`path`、`relative_path`、`format`、`source`、`width`、`height`、`description` |
| `files[]` | 产物相对路径列表（含 `result.json`） |
| `figures[]` | 每张图：`id`、`source`、`svg{path,relative_path,bytes}`、`png{...}`、`width/height`、`assets_replaced`、`validation` |
| `style_config` | 内联 token、规则、颜色角色映射、字号/线宽映射 |
| `style_config_path` / `asset_map_path` / `terms_map_path` | 可复用配置文件路径 |
| `asset_mapping` | 素材落位 `placements[]`、`counts_by_object`、`assets` |
| `terms[]` | 每条形变→规范词及替换次数 |
| `validation` | `passed`、`summary`、`figures[].checks[]`、`assets[]`、`checks[]` |
| `contract_diagnostics` | 契约字段收集/未填/告警信息 |
| `case_inputs` | 记录读取到的输入文件与图稿清单 |
| `provenance` | 输入列表、Python 版本、耗时 |
| `limitations[]` | 真实限制/未覆盖项 |
| `unfilled_contract_fields[]` | 契约要求但脚本无法自动推导的字段 |

`outputs[].role` 取值：`figure_svg`、`figure_png_preview`、`style_config`、`asset_map`、`terms_map`、`style_guide`、`validation_report`。

## 3. 校验项（`validation.checks`）

每张图会检查：

- `text_preserved`：文本集合一致（术语替换按替换后预期比较）；
- `numeric_text_preserved`：可见文本中的数值 token 完全一致；
- `shape_count_unchanged`（无素材替换时）或 `shape_count_accounted`（有替换时允许计数变化）；
- `layout_bbox_stable`：无素材替换时源图与输出图形包围盒一致（容差 0.05）；有替换时记录为跳过严格比较；
- `palette_compliant`：输出所有 fill/stroke/stop-color/CSS 颜色均在 token 色板内；
- `font_family_unified`、`font_sizes_unified`、`stroke_widths_unified`、`stroke_linecaps_unified`、`stroke_linejoins_unified`；
- `viewbox_valid`、`png_preview_valid`（存在 PNG 时）。

全局检查：`asset:<object>`（落位数/预期数）、`asset_placements_complete`、`required_files_present`。

任何检查失败都会使 `status` 变为 `partial`/`error` 且 `validation.passed=false`。

## 4. HTML 验证报告

`validation_report.html` 为自包含离线页面，含：限制列表、色板（带色块预览）、逐图/全局检查表、颜色角色映射表、CSS 变量解析表、素材落位表、术语替换表、契约诊断。它不依赖网络或脚本，可直接用浏览器打开或作为评审附件；`validate` 也会检查其存在性与内容（若结果中列出了该产物）。

## 5. 阅读 Skill 的 AI 在运行后的动作清单

1. 如 `unfilled_contract_fields` 非空：读 `case.json`/`task.md` 与脚本产物，用真实值补全这些字段（可编辑 `result.json` 后重写；不要编造）。
2. 如契约提到的文件路径不是脚本默认路径且未被解析：把对应文件复制到契约路径，并把新路径加入 `result.json.outputs` 与 `files`。
3. 如 `contract_diagnostics.warnings` 非空或 `limitations` 含额外路径提示：核对原始契约与题面，按真实产物补文件或说明。
4. 如契约要求 PNG 而 `png_preview_valid` 失败：先运行 `doctor` 查看后端，再按 troubleshooting 修复渲染后重跑（默认不会自动 `pip install`，必要时显式加 `--allow-pip`）。
5. 最后再运行 `validate --output /app/output` 并确认 `valid: true`。
