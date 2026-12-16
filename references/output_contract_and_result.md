# `output_contract` 解析与 `result.json` 字段

## 1. 脚本如何读取输出契约

脚本在 `case.json` 中按以下顺序/位置寻找契约（不区分大小写）：`output_contract`、`deliverables`、`expected_outputs`、`required_outputs`、`outputs_spec`、`output_files`、`delivery_contract`，并会递归搜索嵌套字典中的 `output_contract`。

- **文件路径**：提取所有形如 `*.svg` / `*.png` / `*.json` / `*.md` 的纯路径字符串。含 `{figure}`、`{name}`、`{stem}`、`{id}` 等占位符的模板会按每张图展开；直接写图名的路径会对应到该图；`*.svg` / `figures/` 会作为目录提示；其余未知额外路径会记录到 `result["limitations"]`，JSON 路径会生成占位文件，文本报告会生成占位说明。
- **result.json 必填字段**：从 `result_json` / `result_fields` / `required_fields` 等结构中收集字段名。脚本内置别名会自动填充（`case_id`、`status`、`summary`、`outputs`、`files`、`figures`、`style_config`、`asset_map`、`terms_map`、`validation`、`limitations` 等）；无法自动推导的字段写入 `result.json.unfilled_contract_fields`（值为 `null`），由阅读 Skill 的 AI 根据真实信息补全。
- 未提供契约时使用默认布局：`figures/<stem>.svg`、`figures/<stem>.png`、根目录各配置 JSON、`result.json`、`style_guide.md`。

## 2. `result.json` 主要字段

| 字段 | 含义 |
|---|---|
| `schema` | 固定 `series-unify-result/v1` |
| `skill` | 名称与版本 |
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
| `case_inputs` | 记录读取到的输入文件与图稿清单 |
| `provenance` | 输入列表、Python 版本、耗时 |
| `limitations[]` | 真实限制/未覆盖项 |
| `unfilled_contract_fields[]` | 契约要求但脚本无法自动推导的字段 |

`outputs[].role` 取值：`figure_svg`、`figure_png_preview`、`style_config`、`asset_map`、`terms_map`、`style_guide`。

## 3. 校验项（`validation.checks`）

每张图会检查：`text_preserved`（文本集合一致，术语替换按替换后预期比较）、`shape_count_unchanged`（无素材替换时形状数不变）或 `shape_count_accounted`（有替换时）、`palette_compliant`、`font_family_unified`、`font_sizes_unified`、`stroke_widths_unified`、`stroke_linecaps_unified`、`stroke_linejoins_unified`、`viewbox_valid`、`png_preview_valid`；全局检查：`asset:<object>`（落位数/预期数）、`asset_placements_complete`、`required_files_present`。

任何检查失败都会使 `status` 变为 `partial`/`error` 且 `validation.passed=false`。

## 4. 阅读 Skill 的 AI 在运行后的动作清单

1. 如 `unfilled_contract_fields` 非空：读 `case.json`/`task.md` 与脚本产物，用真实值补全这些字段（可编辑 `result.json` 后重写；不要编造）。
2. 如契约提到的文件路径不是脚本默认路径且未被解析：把对应文件复制到契约路径，并把新路径加入 `result.json.outputs` 与 `files`。
3. 如 `limitations` 含 “extra paths not generated automatically”：按题面要求核实这些文件是否真的需要，需要则基于真实产物补充。
4. 如契约要求 PNG 而 `png_preview_valid` 失败：按 troubleshooting 修复渲染后重跑。
5. 最后再运行 `validate --output /app/output` 并确认 `valid: true`。
