# SUBMISSION — 科研绘图｜G01 系列图的素材与风格统一

本提交包为可复用 Skill **`series-figure-style-unifier`**（入口 `SKILL.md`，版本 1.0.0）。

## 好任务

**面向的任务类型。** 本 Skill 面向“系列科研插图的素材复用与风格统一”中的**既有系列图稿统一 + 新图稿/替换图稿沿用已确认样式**这一类任务：论文、汇报或实验流程中已经存在多张（2 张及以上）同主题图稿，原始图稿在配色、字体、字号层级、线宽、虚线、圆角、面板底色等方面互不一致，部分对象在图中是手绘/临时图标而非给定素材，部分术语存在拼写、连字符或同义异形写法。运行输入是 `/input/case.json` 与 `task.md`，以及它们组织的 `series_*.svg` 图稿、`style.json`（或参考图/样式规则）、可选的 `assets_map.json` + 素材 SVG、可选的 `terms.csv`。典型产出是一组**可编辑 SVG**、对应 PNG 预览、可复用的 `style_config.json` / `asset_map.json` / `terms_map.json`，以及满足 `output_contract` 的 `result.json`。

**明确不处理的情况。**

- 不负责创造新的科学内容、不推断缺失的数据点或统计值，也不改变图表类型、坐标、布局或节点数量；只做视觉规则统一、明确的素材替换与明确的术语替换。
- 不把“顶刊风格”“去 AI 味”当作目标，不重绘整张科研图，也不让生成式模型替换图中文字与数值。
- 不处理风格之外的科研逻辑审查（例如统计方法、单位换算是否正确）；仅在文本/数值原样保留层面负责。
- 位图（PNG/JPG）输入不在确定性 SVG 脚本的主路径内，仅在 `references/troubleshooting.md` 给出诚实降级说明。

**为什么值得做。** 同一系列图稿往往由不同时间、不同工具或不同作者绘制，直接拼进论文或汇报会出现“同组同色不同值、同类图标两套画法、中英术语混用”的割裂感；新增一张图或替换一张图时，作者需要再次手动对齐所有视觉细节，既耗时又难以保持一致。把“色板角色化、字号/线宽归一、素材按映射替换、术语按表规范、配置可复用”写成 AI 能稳定执行的 Skill，可以把一次性的审美调整变成可重复、可审计、可继承的工作流，并确保每次调整都保留原始科学内容。

## 好作品

**入口与文件分工。**

- `SKILL.md`：入口与操作手册（含有效 YAML frontmatter 的 `name`、`description`）。规定必须按“读输入 → 运行流水线 → 核对交付物/契约字段 → 目视检查 → 复用/排错”的顺序执行，并写明硬性纪律（不改原始输入、不编造验证、不写凭证）。
- `scripts/series_core.py`：核心库（仅 Python 标准库）。负责颜色解析/聚类与角色分配、`style.json` 多形态解析与参考图 token 提取、SVG 属性与 CSS 重写、简单 CSS 内联/作用域化、术语表解析与一次扫描替换、素材解析/规范化/嵌入、PNG 多后端渲染。
- `scripts/unify_series.py`：命令行入口，提供 `run` / `apply-style` / `validate` / `preview` 四个子命令；`run` 完成输入发现、token 解析、颜色/字号/线宽映射构建、逐图处理、素材替换、验证、配置与 `result.json` 写出。
- `references/`：`style_schema.md`（token 结构与可接受的 `style.json` 写法）、`output_contract_and_result.md`（契约解析规则、`result.json` 字段与补齐步骤）、`troubleshooting.md`（素材/术语/渲染/字体/位图降级排查）。
- `scripts/self_test.py` 与 `examples/demo_input/`：可一键复现的自测样例（文本文件），覆盖素材替换、术语替换、PNG 渲染与配置复用。
- `SUBMISSION.md`：本说明；按要求放在提交目录根路径。

**主要步骤与判断规则。**

1. **输入发现**：递归扫描 `/input`；若存在 `series_*` 命名则只把其作为图稿候选，防止同目录素材 SVG 被误当图稿；也可读取 `case.json` 中显式的图稿列表；自动识别 `style.json`、`assets_map.json`、`terms.csv` 及内联风格对象。
2. **风格解析**：`style.json` 支持 `palette/colors` 字典或列表、`font_family/fonts.family`、`font_sizes`、`stroke.thin/regular/bold`、`linecap/linejoin/dash`、规则文本数组、`reference_figure` 指向的参考 SVG；缺省值采用一套中性、可读的默认 token，全部写入 `style_config.json` 供复用与审计。
3. **颜色角色化**：收集所有源图的 fill/stroke/stop-color/CSS 颜色与发生次数，按色值距离与色相族聚类（并对同色族做容差合并），结合元素 id/class/祖先分组线索投票，再映射到语义角色（background/surface/text/muted/grid/axis/primary/secondary/accent/highlight/icon/extra_*）。同一源色在所有图中映射到同一目标色，保证跨图一致；所有渐变 stop 同步改写。
4. **字体与描边归一**：字体族统一为一个字符串；字号按语义线索（`.title`、`.tick`、`tick-labels`、`axis-title`、`legend` 等）优先映射，其余吸附到规范字号；线宽吸附到 thin/regular/bold 三档；linecap/linejoin/dash/opacity 统一。
5. **内容保护**：不改变 viewBox、尺寸、坐标、路径、节点数量与所有文字（除非术语表要求）；替换图标时保留目标分组原有变换与其中的文字标签，不丢失标注。
6. **素材复用**：支持扁平映射、`assets` 列表、按图映射、带 `targets/selector/placement` 的条目。目标定位优先级为：显式选择器/ID → id/class/data-object/aria-label 与对象名或别名归一化匹配 → 图内文字标签所属的小图标容器（带“小分组”约束避免误替换整张图）→ `<use>/<image>` 引用。素材 CSS 内联并去 class、ID 加前缀防止与主图冲突；按目标包围盒用嵌套 `<svg>` 等比缩放嵌入；素材描边/填充统一到 `icon` 等语义色；同时把规范化素材写入 `assets/*.svg` 并登记到 `asset_map.json`。
7. **术语统一**：解析 `terms.csv` 的常见表头（variant/from/wrong/term ↔ canonical/to/correct，canonical 列 + 多 variant 列，无表头两列，`|;` 分隔多 variant）；按最长优先一次扫描替换，英文按词边界、忽略大小写并保留首字母/全大写风格，中文直接替换；记录每条命中次数到 `terms_map.json`。
8. **契约与校验**：解析 `output_contract` 中的路径模板与必填字段（未命中时回退默认路径）；运行后产出逐图/逐素材/全局检查，任何失败都会把 `status` 降为 `partial`/`error` 并在 `limitations` 如实说明。`result.json` 列出所有产物、配置、校验与未填字段。
9. **复用**：`apply-style --style-config /app/output/style_config.json --input new.svg --output out.svg --png out.png` 无需修改代码即可让新增/替换图稿沿用已确认 token；未见过的新颜色自动归入最接近的语义角色并在返回 JSON 的 `new_colors` 中列明，供人工复核。

**如何调用。** 平台测试时读取 `SKILL.md` 后运行：

```bash
python3 <skill_dir>/scripts/unify_series.py run --input /input --output /app/output --work /app/work
python3 <skill_dir>/scripts/unify_series.py validate --output /app/output
```

## 好效果

以下均为本次实际执行过的本地验证，不含任何基准分数或未做过的检查。

**1. 公开材料情况。** 从 Playground 拉取的题目为 `challenge-c6011c12`；公开数据集 `paper2arm-task-challenge-c6011c12-86d907f2@1` 只包含 `public-manifest.json` 与 4 个案例的 `input_manifest.json`（文件清单），没有附带案例 SVG 正文。清单显示 4 个案例的输入形态分别为：`01-01`（2 张系列图 + `style.json`）、`01-02`（3 张系列图 + `style.json`）、`01-03`（2 张系列图 + `style.json` + `assets_map.json` + `sample_tube.svg` / `incubator.svg` / `plate_reader.svg`）、`01-04`（2 张系列图 + `style.json` + `terms.csv`）。因此我按这四种形态自建了对应测试样例进行验证，未声称对官方隐藏样例的结果。

**2. 自建样例验证结果（均为脚本真实输出）。**

| 验证 | 形态 | 结果 |
|---|---|---|
| `case_a`（2 图 + `style.json` + `output_contract` 路径模板与必填字段） | 对应 `01-01` | `status=success`，21/21 项检查通过；源色 `#1f77b4/#2b6cb0→primary #2f6fed`、`#ff7f0e/#e07a1f→secondary #f2994a`、`#f2f2f2→surface #f5f7fa`、`#333333→axis #4b5563`、`#888888→muted #6b7280`；字号 23/20→18、15→12、14→11、13/12→12、11→11；线宽 0.8–1.2→1、1.3/1.6→1.5、2.4/3.2→2.5；两张 PNG 由无头 Edge 渲染并目视确认字体、主辅色、线宽、面板底色一致，全部标题/刻度/图例文字与数值完整保留。 |
| `case_b`（2 图 + `style.json` + `assets_map.json` + 3 个带 CSS 的素材 SVG） | 对应 `01-03` | `status=success`，25/25 项检查通过；`sample_tube` 落位 3、`incubator` 2、`plate_reader` 2，全部达到映射要求；素材 CSS 被内联并去掉 class，素材深色描边统一为 `icon=#2f6fed`、浅填充统一为 `surface`、彩色点映射到 `secondary`；替换后各分组内的文字标签保留且未重复；目视确认两图中同一对象使用同一素材、同一配色与同一字号体系。 |
| `case_c`（2 图 + `style.json` + `terms.csv`） | 对应 `01-04` | `status=success`，21/21 项检查通过；`terms.csv` 四列组合共命中 18 处（incubater→incubator 8、sample-tube→sample tube 6、colour→color 2、plate reader→microplate reader 2），保留句首/全大写风格，`aria-label` 同步更新，文字校验按术语替换后的期望集合比较并通过。 |
| `reference_mode`（`style.json` 仅给 `reference_figure`） | 备用输入形态 | `status=success`，21/21 项检查通过；从 `series_a.svg` 提取到字体 Arial、标题 20、`primary #1f77b4`、`secondary #ff7f0e`、`text #222222`、`axis #333333`；同时观察到参考图提取对相近浅灰（如 `surface`/`grid`）只能启发式区分，已在 `troubleshooting.md` 写明可在 `style.json` 显式覆盖。 |
| `apply-style` 复用 | 新增/替换图稿 | 用 `case_a` 生成的 `style_config.json` 处理一张未见过的 21px Times New Roman、`#008b8b` 新青色、3.1 线宽的替换图：返回 `validation_passed=true`，新色自动映射 `#008b8b → extra_2 #17a2b8`，字号/字体/线宽全部吸附到已确认配置；SVG 与 PNG 均成功生成。 |
| `scripts/self_test.py` | 组合样例 `examples/demo_input` | 输出 `selftest=passed`：2 图、25/25 检查、素材计数 `{sample_tube:3, incubator:2, plate_reader:2}`、术语命中 4、复用 SVG 与 PNG 生成成功、无失败项。 |

**3. 仍会失败或有限制的情况（真实记录）。**

- 公开数据集没有案例正文，以上验证基于自建样例；无法据此推断官方隐藏测试集的得分。
- 素材替换依赖图稿中可识别的绑定（id/class/data-object/aria-label 与对象名/别名、图内小分组文字标签、`<use>/<image>` 引用，或 `assets_map.json` 显式 `targets`/`placement`）。若目标只是没有任何标识、也没有标签的任意几何形状，脚本会报告 `target_not_found`，需要补充 `targets` 或 `placement` 后重跑，不会猜测替换。
- 颜色角色分配是“聚类 + 上下文投票 + 稳定频次顺序”的启发式：多数图稿的 chromatic 源色顺序与目标 primary/secondary/accent/highlight 语义一致时效果最好；若源图只有红色警示色且出现频率最高、又没有 highlight/warning 类 id/class 线索，可能被当作 primary。暗色背景图、使用 CSS 变量 `var(--x)` 的颜色不会被自动取反或解析，需要先规范化输入。
- 参考图提取 token 时，多种相近浅灰之间的 `surface`/`grid` 区分、以及同频色谁为 primary 依赖启发式，必要时需在 `style.json` 显式写明。
- PNG 预览依赖运行环境：本机通过无头 Edge 成功；脚本按 cairosvg → rsvg-convert → inkscape → ImageMagick → 无头 Chromium/Edge → 临时 `pip install cairosvg` 依次尝试。如果测试容器所有后端与网络都不可用，PNG 检查会失败并把状态标为 `partial`，此时仍交付有效 SVG 并在 `limitations` 如实说明，不会伪造 PNG。
- 术语替换只处理 `terms.csv` 列出的变体（精确/词边界/连字符与空格变体、英文大小写不敏感），不做未列出的翻译或语义改写；`terms.csv` 若表头与列方向特殊导致 0 命中，会在 `terms_map.json` 与 `limitations` 中提示。
- 位图输入只提供降级说明，本次未用位图样例执行验证。
- GitHub 公开链接已写入提交目录根路径 `GITHUB_URL.txt`：`https://github.com/yangpei401-commits/figure-series-style-skill`（仓库根即本提交包内容，入口为 `SKILL.md`）；已用未登录请求确认仓库页面与该文件可公开访问。仓库内文件与提交包一致，不含账号、密码、令牌或 API Key。
