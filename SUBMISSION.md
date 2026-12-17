# SUBMISSION — 科研绘图｜G01 系列图的素材与风格统一

本提交包为可复用 Skill **`series-figure-style-unifier`**（入口 `SKILL.md`，版本 **1.2.2**，算法版本 2.0.2）。

## 好任务

**面向的任务类型。** 本 Skill 面向“系列科研插图的素材复用与风格统一”中的**既有系列图稿统一 + 新图稿/替换图稿沿用已确认样式**这一类任务：论文、汇报或实验流程中已经存在多张（2 张及以上）同主题图稿，原始图稿在配色、字体、字号层级、线宽、虚线、圆角、面板底色等方面互不一致，部分对象在图中是手绘/临时图标而非给定素材，部分术语存在拼写、连字符或同义异形写法。运行输入是 `/input/case.json` 与 `task.md`，以及它们组织的 `series_*.svg` 图稿、`style.json`（或参考图/样式规则）、可选的 `assets_map.json` + 素材 SVG、可选的 `terms.csv`。典型产出是一组**可编辑 SVG**、对应 PNG 预览、离线 HTML 验证报告、可复用的 `style_config.json` / `asset_map.json` / `terms_map.json`，以及满足 `output_contract` 的 `result.json`。

**明确不处理的情况。**

- 不负责创造新的科学内容、不推断缺失的数据点或统计值，也不改变图表类型、坐标、布局或节点数量；只做视觉规则统一、明确的素材替换与明确的术语替换。
- 不把“顶刊风格”“去 AI 味”当作目标，不重绘整张科研图，也不让生成式模型替换图中文字与数值。
- 不处理风格之外的科研逻辑审查（例如统计方法、单位换算是否正确）；仅在文本/数值原样保留层面负责。
- 位图（PNG/JPG）输入不在确定性 SVG 脚本的主路径内，仅在 `references/troubleshooting.md` 给出诚实降级说明。

**为什么值得做。** 同一系列图稿往往由不同时间、不同工具或不同作者绘制，直接拼进论文或汇报会出现“同组同色不同值、同类图标两套画法、中英术语混用”的割裂感；新增一张图或替换一张图时，作者需要再次手动对齐所有视觉细节，既耗时又难以保持一致。把“色板角色化、字号/线宽归一、素材按映射替换、术语按表规范、配置可复用”写成 AI 能稳定执行的 Skill，可以把一次性的审美调整变成可重复、可审计、可继承的工作流，并确保每次调整都保留原始科学内容。

## 好作品

**入口与文件分工。**

- `SKILL.md`：入口与操作手册（含有效 YAML frontmatter 的 `name`、`description`）。规定“读输入 → `doctor` 预检 → 运行流水线 → 核对交付物/契约诊断 → 目视检查 → 复用/排错”的顺序，并写明硬性纪律（不改原始输入、不编造验证、不写凭证）。
- `scripts/series_core.py`：核心库（仅 Python 标准库）。颜色解析（hex/命名色/rgb/hsl/`var(--x)`/alpha）、CIE Lab 感知色差聚类与角色分配、`style.json` 多形态解析与参考图 token 提取、SVG 属性与 CSS 重写、复合/后代/子选择器 CSS 内联、字号单位换算、术语表解析与最长优先替换、素材解析/规范化/嵌入（ID 前缀与引用重写）、多后端 PNG 渲染。
- `scripts/unify_series.py`：命令行入口，提供 `run` / `apply-style` / `validate` / `preview` / `doctor` / `batch` 六个子命令；`run` 完成输入发现、token 解析、映射构建、逐图内联与重写、素材替换、校验、配置/报告/`result.json` 写出。
- `scripts/self_test.py`：多段端到端回归测试（仅标准库），用真实子进程 CLI 验证。
- `references/`：`style_schema.md`（token 结构、可接受写法、CSS 变量/单位与手动调整）、`output_contract_and_result.md`（含 JSON Schema 的契约解析、`result.json` 字段、校验项与补齐步骤）、`troubleshooting.md`（素材/术语/CSS/渲染/字体/位图降级排查）。
- `examples/demo_input/`：可一键复现的自测样例（文本文件），覆盖素材替换 + 术语替换 + PNG + 配置复用。
- `CHANGELOG.md`、`LICENSE`、`SUBMISSION.md`：版本记录、许可证与本说明。

**主要步骤与判断规则。**

1. **输入发现**：递归扫描 `/input`；若存在 `series_*` 命名则只把其作为图稿候选，防止同目录素材 SVG 被误当图稿；也可读取 `case.json` 中显式的图稿列表；自动识别 `style.json`、`assets_map.json`、`terms.csv` 及内联风格对象。
2. **风格解析**：`style.json` 支持 `palette/colors` 字典或列表、`font_family/fonts.family`、`font_sizes`、`stroke.thin/regular/bold`、`linecap/linejoin/dash`、规则文本数组、`reference_figure` 指向的参考 SVG；缺省值采用一套中性、可读的默认 token，全部写入 `style_config.json` 供复用与审计。
3. **颜色角色化**：收集所有 fill/stroke/stop-color/CSS 颜色与出现次数；按 RGB + CIE Lab 距离与色相族聚类，结合 id/class/祖先分组线索投票，再映射到语义角色（background/surface/text/muted/grid/axis/primary/secondary/accent/highlight/icon/extra_*）。同一源色跨图映射到同一目标色，渐变 stop 同步改写，透明度用 `rgba()` 保留。
4. **字体与描边归一**：字体族统一；字号支持 `px/pt/pc/in/cm/mm/em/rem/%` 换算并按语义线索优先吸附；线宽支持数字、`pt` 及 `thin/hairline/medium/bold/thick` 关键字并吸附到三档；linecap/linejoin/dash/opacity 统一。
5. **CSS 与变量**：`<style>` 中 tag/#id/.class/属性选择器的复合规则与后代（空格）、子（`>`）组合器会内联为属性样式并移除已内联规则；`var(--x)` 从 `<style>`/内联 style 收集并递归解析，解析结果记入 `style_config.json.css_variables`；不支持的伪类/兄弟组合器/`@media` 规则保留但声明值仍被重写。素材内规则按 ID 作用域。
6. **内容保护**：不改变 viewBox、尺寸、坐标、路径、节点数量与所有文字（除非术语表要求）；校验新增数值 token 一致与布局包围盒稳定检查；替换图标时保留目标分组内的文字标签。
7. **素材复用**：支持扁平映射、`assets` 列表、按图映射、带 `targets/placement` 的条目。定位优先级：显式选择器（复合/后代/子组合器）→ id/class/data-object/aria-label 与对象名/别名精确匹配 → 保守的子串模糊匹配 → 图内文字标签所属的小图标容器 → `<use>/<image>` 引用 → `placement.bbox`/中心点最近的几何分组。素材 CSS 内联并去 class、所有 ID 加统一前缀（含嵌套根，且修正 `url(#id)`/`href`/`clip-path` 引用），保留 `defs` 渐变/裁剪并统一 `stop-color`；按目标包围盒等比嵌入为嵌套 `<svg>`；同时写出 `assets/*.svg`。
8. **术语统一**：解析 `terms.csv` 常见表头与多 variant 列；英文按词边界、忽略大小写并保留首字母/全大写风格，多词变体容忍空格/连字符/下划线/斜杠/中点，全角/兼容字符变体额外支持 NFKC 折叠匹配且只对实际包含兼容字符的文本计数（不把已规范文本重复计数），中文直接子串替换；最长优先一次扫描。
9. **契约与校验**：解析 `output_contract` 路径模板与必填字段（含 JSON Schema `properties`/`required` 递归）；逐图/逐素材/全局检查写入 `validation`；无法自动推导的字段进入 `unfilled_contract_fields`，并记录到 `contract_diagnostics`（字段、未填、额外路径、schema 识别、告警）；任何检查失败都会把 `status` 降为 `partial`/`error` 并在 `limitations` 如实说明。
10. **复用**：`apply-style --style-config style_config.json --input new.svg --output out.svg --png out.png` 无需修改代码即可让新增/替换图稿沿用已确认 token；未见过的新颜色按 Lab 距离与明度/饱和度归入最接近语义角色，并在 `new_colors_mapped` 中列明供人工复核。

**如何调用。** 平台测试时读取 `SKILL.md` 后运行：

```bash
python3 <skill_dir>/scripts/unify_series.py doctor
python3 <skill_dir>/scripts/unify_series.py run --input /input --output /app/output --work /app/work
python3 <skill_dir>/scripts/unify_series.py validate --output /app/output
```

（可选：`batch --input-root <cases_root> --output-root <out_root>` 批量处理多个案例目录；`--allow-pip` 显式允许离线环境外的 cairosvg 安装尝试；`--quiet` 静默摘要。）

## 好效果

以下均为本次实际执行过的本地验证，不含任何基准分数或未做过的检查。

**1. 公开材料情况。** 从 Playground 拉取的题目为 `challenge-c6011c12`；公开数据集 `paper2arm-task-challenge-c6011c12-86d907f2@1` 只包含 `public-manifest.json` 与 4 个案例的 `input_manifest.json`（文件清单），没有附带案例 SVG 正文。清单显示 4 个案例的输入形态分别为：`01-01`（2 张系列图 + `style.json`）、`01-02`（3 张系列图 + `style.json`）、`01-03`（2 张系列图 + `style.json` + `assets_map.json` + `sample_tube.svg` / `incubator.svg` / `plate_reader.svg`）、`01-04`（2 张系列图 + `style.json` + `terms.csv`）。因此我按这四种形态自建样例并在本机验证，未声称对官方隐藏样例的结果。

**2. 本地验证结果（均为脚本真实输出，v1.2.2 重新运行）。**

| 验证 | 形态 | 结果 |
|---|---|---|
| `validation/fixtures/case_a`（2 图 + `style.json` + `output_contract` 路径模板与必填字段） | 对应 `01-01` | `status=success`，25/25 项检查通过；源色蓝/橙/面板灰/轴色/弱化文字映射到对应语义角色，字号/线宽归一，两张 PNG 由无头 Edge 渲染并通过；新增数值一致与包围盒稳定检查。 |
| `validation/fixtures/case_b`（2 图 + `style.json` + `assets_map.json` + 3 个带 CSS 的素材 SVG） | 对应 `01-03` | `status=success`，29/29 项检查通过；`sample_tube` 落位 3、`incubator` 2、`plate_reader` 2，全部达到映射要求；素材 CSS 内联并去 class，深色描边统一为 `icon`、浅填充为 `surface`，分组文字保留无重复。 |
| `validation/fixtures/case_c`（2 图 + `style.json` + `terms.csv`） | 对应 `01-04` | `status=success`，25/25 项检查通过；术语表多类写法共命中 18 处，保留句首/全大写风格，`aria-label` 同步更新，文本/数值校验通过。 |
| `validation/ref_case`（`style.json` 仅给 `reference_figure`） | 备用输入形态 | `status=success`，25/25 项检查通过；从参考图提取字体/字号/主辅色并完成统一。 |
| `scripts/self_test.py` | 综合回归 | 输出 `selftest=passed`、`version=1.2.2`、`failures=[]`；demo `29/29`、素材计数 `{sample_tube:3, incubator:2, plate_reader:2}`、回灌 `roundtrip=identical`；`apply-style` 复用 SVG+PNG 成功。 |

**3. `self_test.py` 额外覆盖的场景（全部通过）。**

- **高级 fixture**：HSL 颜色、CSS `var(--brand)`、后代选择器 `.panel .series`、`13.5pt/1.2em/8.25pt` 字号、`thin` 线宽、嵌套多面板 `<svg>`、梯度 `stop-color`、术语 `incubater` / `colour` / 中文 `孵育器` / 全角 `ｉｎｃｕｂａｔｏｒ` 全部命中；JSON Schema 契约字段被收集，`unfilled_fields == ["custom_metric"]`；`validation_report.html` 生成且内容完整。
- **素材高级 fixture**：素材内 `linearGradient`/`clipPath` 的 ID 全部加前缀且引用同步改写；文本标签分组以 `text-label` 命中、无标识小分组按 `placement.bbox` 以 `geometric-nearest` 命中。
- **确定性**：同一输入连续运行两次，`series_a.svg`/`series_b.svg` 哈希一致，`style_config.json` 四类映射与 `validation_report.html` 哈希一致。
- **自回灌幂等**：把 demo（素材+术语）与素材高级 fixture 产出的 `figures/*.svg` 和 `style_config.json` 放回输入目录再次 `run`，两张 SVG 逐字节不变、校验全过；`style_config.json` 仅按 `tokens` 解析（诊断映射表不污染角色），调色板色保持自身角色、纸白与面板灰不合并、内嵌素材不被二次改写。
- **异常路径**：缺失素材返回 `partial` 且 `limitations` 说明；畸形 SVG 与空输入返回 `error` 退出码非零且 `result.json` 仍写出；`--quiet` 无 stdout 输出。
- **CLI**：`doctor` 返回后端状态；`batch` 处理两个案例目录均成功；`--version` 显示 1.2.2。
- **单元检查**：HSL/命名色解析、CSS 变量解析、hex8/rgba/hsla alpha、pt/em/% 字号换算、`thin` 线宽关键字、自有 `style_config.json` 解析与 `fonts` 复数键、诊断映射表隔离。
- **report 可读性**：`validation_report.html` 自包含离线页面，列出限制、色板、逐项检查、映射、CSS 变量、素材落位、术语与契约诊断。
- **契约别名与自定义路径**：新增 `contract_alias` 回归段——当 `case.json` 的 `output_contract` 写 `unified/{figure}.svg` 与 `style.json`（而非默认 `figures/` 与 `style_config.json`）时，SVG 按模板路径生成、`style.json` 为 `style_config.json` 的真实副本并登记进 `result.json.files`，校验通过（25/25）且不再误报“额外路径未生成”。

**4. 仍会失败或有限制的情况（真实记录）。**

- 公开数据集没有案例正文，以上验证基于自建样例；无法据此推断官方隐藏测试集的得分。
- 素材替换依赖可识别的绑定（选择器/id/class/aria-label/文字标签/`<use>`/`<image>`/几何提示）。若目标是无标识且未提供 `placement.bbox` 的任意几何形状，脚本会如实报告 `target_not_found`，不会猜测替换。
- 颜色角色分配是“聚类 + 上下文投票 + 稳定频次顺序”的启发式：多数图稿的 chromatic 源色顺序与目标 primary/secondary/accent/highlight 语义一致时效果最好；若源图只有红色警示色且频率最高、又没有 highlight/warning 类线索，可能被当作 primary。暗色主题的亮度反转未自动处理，需显式覆盖 `style.json`。
- 参考图提取 token 时，多种相近浅灰之间的 `surface`/`grid` 区分、以及同频色谁为 primary 依赖启发式，必要时需在 `style.json` 显式写明。
- CSS 变量只支持从 SVG 内部 `<style>` / 内联 `style` 收集的简单定义与 fallback；外部样式表或 JS 注入的变量、`calc()` 颜色需先手工展开。伪类/兄弟组合器/`@media` 保留在 `<style>`（声明值仍重写），不强制内联。
- 现代 CSS 颜色语法（如 `color-mix()`、`lab()`、`oklch()`）未解析，会按原值保留；建议先在工作副本转为 hex/rgb/hsl。
- 字号 `em/rem/%` 以 12px 为约定基准换算，嵌套相对字号的精确继承需要人工核对；`q`/`mm` 等物理单位按 96dpi 换算。
- PNG 预览依赖运行环境：本机通过无头 Edge 成功；脚本按 cairosvg → rsvg-convert → inkscape → ImageMagick → 无头 Chromium/Edge 依次尝试，**默认不联网安装**，仅显式 `--allow-pip` 才尝试临时 `pip install cairosvg`。若测试容器没有任何后端且未允许安装，PNG 检查会失败并把状态标为 `partial`，此时仍交付有效 SVG 并在 `limitations` 如实说明，不会伪造 PNG。
- 术语替换只处理 `terms.csv` 列出的变体（精确/词边界/分隔符变体、英文大小写不敏感、全角兼容字符）；不做未列出的翻译、词形还原或语义改写。全角变体若以混合宽度出现，可能需在表格中补充变体或规范化工作副本。
- 位图输入只提供降级说明，本次未用位图样例执行验证。
- `result.json` 中 `generated_at` 与 `duration_seconds` 属运行信息会变化；确定性验证以 SVG 哈希、`style_config.json` 映射与 `validation_report.html` 为准。
- GitHub 公开链接已写入提交目录根路径 `GITHUB_URL.txt`：`https://github.com/yangpei401-commits/figure-series-style-skill`（仓库根即本提交包内容，入口为 `SKILL.md`）；已用未登录请求确认仓库页面与该文件可公开访问。仓库另附 `docs/preview/` 预览图、样例验证报告与 CI 配置模板 `ci/github-actions.yml`（当前令牌无 `workflow` 权限，启用时复制到 `.github/workflows/`；这些仅展示/自动化用，不属于提交包）。仓库内文件与提交包一致，不含账号、密码、令牌或 API Key。
