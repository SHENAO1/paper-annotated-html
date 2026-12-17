# 更新记录

格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## [0.3.0] - 2026-12-17

### 新增

- **`--notes-only` 纯批注构建模式（P5）**：`build_html.py` 新增 `--notes-only` 参数，默认在正式 HTML 同目录输出 `.notes.html`；保留页头（含版权提示条与 DOI）、章节标题、条目 ID 与页码、批注卡片、交互图解、论证总览与术语表，彻底移除原文、译文、高亮、图表 base64 截图、表格转写数据、公式 LaTeX 与 `overview.thesis.en`（图注表题仅保留编号，如“图 3”）；校验与正式构建一致，有错误不输出；不创建也不修改 `built.json`，`organize_papers.py` 不挪动也不收录 `.notes.html`；`.gitignore` 新增排除 `*.notes.html`。
- **非英文原文支持（P5）**：`build_html.py` 新增 `source_lang` 自动判定与 `annot/meta.json` 手动覆盖（正文去空白后汉字 ≥ 30% 判为 `zh`、韩文音节 ≥ 30% 判为 `ko`，其余判为 `en`），`--status` 与 `stats:` 统计行均输出最终语言；中文原文（`zh`）下 `zh` 字段不再必填且关闭译文检查，已有 `zh` 改写时页头开关改为“白话改写”并默认收起，页面通过 `body.lang-zh` 切换中文衬线字体；韩文等其他非英文语言保留 `zh` 必填、英文残留与漏数字检查，自动关闭仅适用于英文的长度比与限定语气检查；`item_words` 新增中韩等效词数换算（汉字 ÷ 1.6、韩文音节 ÷ 2.2），`_first_sentence` 支持中文句末标点“。！？”，`glossary_tip` 修复中英混排边界的中文术语悬停匹配；`stats:` 行新增 `lang=<代码>` 并在非英文下输出 `zh_ratio_median=n/a`，`evals/grade_metrics.py` 同步解析并在非英文下跳过长度比检查；`extract_pdf.py` 优化中文行拼接（不插入多余空格、正确处理行尾连字符）并识别“一、引言”“1 引言”等中文标题。
- **评测体系补强与确定性评分脚本（P4）**：新增独立确定性评分脚本 `paper-annotated-html/evals/grade_metrics.py`（运行 `build_html.py --check`，解析错误数与 `stats:` 统计行，支持 `--profile`、`--require-built` 与 `--require-widgets` 放置校验，输出机器可读 JSON 与退出码）；新增 2 个 CC BY 4.0 开放获取用例（`control-paper-theory-profile` 对应 arXiv:2411.06288v1、`philosophy-paper-argument-profile` 对应 arXiv:2304.14577v1，均附带 SHA-256 校验下载脚本）与 3 个自编合成用例（`resume-half-done-batches`、`library-two-synthetic-papers`、`interactive-widgets-placement`），并为全部 7 个评测用例同时配置 LLM 评分项与确定性评分项。
- **交互图解正式集成（P3）**：`build_html.py` 与 `assets/template.html` 原生支持 `annot/widgets.json` 与 `annot/widgets/`，实现图解就地插入指定条目之后、`side`/`below` 双布局、折叠状态 `localStorage` 记忆、正文批注卡片与图解标题条双向跳转、顶部“图解 ▾”导航下拉菜单、与“只看潜在漏洞”及骨架阶段筛选的联动隐藏、深色模式自适应（含 `pah:themechange` 事件）、独立 IIFE 作用域隔离与打印自动展开；新增 `after`/`refs`/文件缺失/重名 ID 错误校验及外链/跨图解 DOM ID 冲突/同位置堆叠警告；新增规范文档 `references/widgets.md`，并完成 Hodgart 2007 论文 6 个交互图解与 2 张速查卡片的正式迁移。
- **质量检查脚本化与全文提纲（P1）**：`build_html.py` 新增 7 项批注与译文质量检查（译文漏数字、丢限定语气、术语译法不一致、带 `gap` 段落比例低于 20%、批注空话黑名单、后半批次批注字数骤降均产生警告；批注引用不存在的条目 ID 产生错误），新增 `--outline` 全文提纲命令，并在每次校验/构建结束时输出可解析的 `stats:` 统计摘要行。

### 变更

- **文档精简与规范统一（P2 & 发版前验收补强）**：精简 `SKILL.md` 的 `description`、页面视觉细节与重复命令表（正文行数由 219 行精简至 109 行，缩减 50.2%），将完整命令参数集中维护在 `references/data-format.md`；统一 `note.func` 长度限制为 ≤16 字（`references/annotation.md` 与脚本一致），统一无高亮段落比例上限为 35%（`references/dimensions.md` 与脚本一致），并将第 3 步通读流程切换为 `--outline`；补充明示左栏 `para.text` 行内公式用 Unicode 数学字符表示、紧接公式前短引导句保留规则与 40% 字符覆盖率口径、`equation.latex` 在 `source.json` 与 `annot/S{n}.json` 的分工覆盖优先级以及跨栏浮动图校对核查项。
- 仓库收尾（P0）：纳入 `_common.py`、`library_template.html`、`papers/pdf/.gitkeep` 与 `papers/html/.gitkeep` 的版本跟踪，删除旧版 `todo/`、`done/` 占位文件，并验证 0.2.0 发行包在干净目录中构建通过。

### 修复

- **双栏文末浮动图抽取与行内公式长度比误报修正**：修复 `extract_pdf.py` 在双栏版式下遇到左栏提前进入 `References` 时，将同页右栏顶部浮动图表静默丢弃出 `source.json` 的缺陷（现自动挂入末尾正文节并在 `extract_report.txt` 提示核查章节归属）；修复 `build_html.py` 的 `check_zh` 在数学符号密集段落中将单字母变量计入英文词数分母导致误报 `translation looks short` 的问题（计算长度比前自动扣除与译文 `\( … \)` 内数学变量匹配的词元，同时保留真实漏译检出）。

- **限定语气检查零散误报修正（P5-pre）**：`build_html.py` 在 `NON_HEDGE_MODAL_RE` 的流程性动词白名单中补充 `employed`、`structured`、`established`、`expanded`，将存在句 `there may be` 排除出限定语气误报，并在 `HEDGE_ZH` 补充“原则上”“本可”，同时保留 `may be caused by`、`seems satisfactory` 等真阳性检出。
- **质量检查边界与图解放置规则修正（P4-fix）**：`build_html.py` 的数字正则 `EN_NUM_RE` 放行后接非数字句点以捕获句末数字（如 `in 2021.`、`p = 0.03.`），`GARBLE_NUM_PREFIX_RE` 收紧为要求字母/数学符号后紧跟连续两个运算符（如 `-=`、`=-`）以免漏检 `N=1200`、`p=0.03`、`K=2.5`、`B=8 MHz` 等正常赋值，`NON_HEDGE_MODAL_RE` 将被动语态排除由任意过去分词收窄为流程性动词白名单（保留 `may be caused by`、`may be biased`、`could be explained by` 等认知限定检出）；`evals/grade_metrics.py` 的 `_check_widgets` 改为校验 `refs` 非空时 `after` 须为 `refs` 中的一项且不早于 `refs` 首个条目，并同步更新 `references/widgets.md`、`references/data-format.md` 与 `evals/interactive-widgets-placement/` 评分说明。
- **P1 质量检查误报与漏报修正（P1-fix）**：数字检查跳过方括号引文编号、前导零多位数与 PDF 抽取的高密度数学乱码，同时支持译文 `\( \)` 内的数字与百分号；限定语气检查排除 `we may`、`as may be` 与 `may/could be + 过去分词` 等程序性情态表达，并收紧中文限定词表 `HEDGE_ZH` 移除“提出、建议、通常、可用于、可被”等普通词。

## [0.2.0] - 2026-12-17

### 新增

- **三分区文献库与离线书架总览页**：`organize_papers.py` 升级为 `pdf/`（原始文献）+ `html/`（精读网页）+ `.work/`（中间缓存）隔离结构，并基于 `assets/library_template.html` 自动生成 100% 离线可用的 `<LIBRARY>/index.html` 书架页（支持按体裁过滤、实时关键词搜索、一句话核心主张展示、最强/最弱处折叠卡片、中文/空格路径编码链接及待处理进度列表；新增 `--no-index` 可跳过生成）。
- **旧版目录迁移与缓存瘦身**：`organize_papers.py` 新增 `--migrate`（将旧版 `todo/` 与 `done/*/` 无损迁移至三分区结构并清理空目录）与 `--clean-pages`（仅清理已完成论文工作目录的 `pages/*.png` 渲染图，保留未完成论文缓存与已完成论文的 `figures/`，支持 `--dry-run` 预览）。
- **增量批注合并工具**：`build_html.py` 新增 `--merge-annot SECTION_ID PATCH_SOURCE`（支持补丁文件与 `-` 标准输入，兼容标准节对象与纯条目字典两种结构，写入前严格校验节与条目 ID），并在 `--status` 的 `NEXT:` 指引中自动提示用法。
- **双栏精读网页交互升级**：单篇精读页新增深色护眼模式与本地视图偏好记忆（`localStorage` 仅记住深色模式、中文译文与批注栏开关）、“只看潜在漏洞”与骨架阶段组合筛选（含空结果重置提示）、一二级章节导航与滚动高亮、原 PDF 页码锚点标记（`p.N`）、图表点击全屏灯箱（Lightbox）以及文献库模式下的返回 `../index.html` 书架入口。
- **跨 Agent 通用安装与批量工作流规范**：`install.py` 新增对 `~/.agents/skills/`（`--agent agents`）的自动检测与安装支持；`SKILL.md` 新增多篇 PDF 批量处理规范（有子 Agent 时按篇独立委派、无子 Agent 时逐篇串行落盘）。
- `theory` 定理证明型体裁：适合控制、优化、信息论等以定理—证明为主、仿真为辅的论文，有自己的五色定义、骨架名称和 gap 检查项；这类论文的证明附录默认保留并批注。
- 长节按条目分批：一节超过批次上限时，`--status` 把它切成 `S8.P1-S8.P12` 这样的条目范围；公式按半个条目计入批次。`--dump` 和 `--sections` 都接受条目 id 和条目范围。
- `--status` 的 `NEXT:` 给出下一批的确切命令：`--dump`、要写入的文件、`--check --sections`；还有缺字时给出 `fix-glyph` 命令。
- 缺字标记改为 `⟨?字体:编码⟩`，抽取报告按字体和编码分组列出缺字及第一次出现的位置；新增 `extract_pdf.py fix-glyph WORK --list` 和 `fix-glyph WORK 字体:编码 字符`，一次替换整组。旧的 `⟨?⟩` 仍然识别。
- `build_html.py --cdn`：公式改从 CDN 加载 KaTeX。

### 变更

- 新增共享辅助模块 `scripts/_common.py`，统一管理 Unicode `slug`、短哈希消解与三分区路径解析；`papers/` 目录占位从 `todo/`、`done/` 升级为 `pdf/`、`html/`。
- `build_html.py` 解除 HTML 必须与工作目录同级才写 `built.json` 的限制，在默认路径、文献库 `html/` 或 `work.parent` 完整构建成功时均写入完成标记。
- KaTeX 0.16.9（MIT）随技能分发在 `assets/katex/`，有公式的页面默认内嵌 KaTeX 及其 woff2 字体，断网也能渲染公式（页面约增大 600 KB）；没有公式的页面不内嵌。
- 网页字体改为不阻塞渲染的方式加载，断网时直接用系统字体；打印样式在深色模式下也强制恢复白底黑字干净排版。
- 构建时最后才替换原文和总览，原文里出现 `%%…%%` 也不会被当作模板占位符。

### 修复

- **双栏文末浮动图抽取与行内公式长度比误报修正**：修复 `extract_pdf.py` 在双栏版式下遇到左栏提前进入 `References` 时，将同页右栏顶部浮动图表静默丢弃出 `source.json` 的缺陷（现自动挂入末尾正文节并在 `extract_report.txt` 提示核查章节归属）；修复 `build_html.py` 的 `check_zh` 在数学符号密集段落中将单字母变量计入英文词数分母导致误报 `translation looks short` 的问题（计算长度比前自动扣除与译文 `\( … \)` 内数学变量匹配的词元，同时保留真实漏译检出）。

- 修复纯中文 PDF 文件名或前 40+ 字符相同的长前缀文件名共用同一 `<slug>_work` 导致碰撞的问题，以及两篇不同论文英文标题相同时后构建 HTML 覆盖前一篇 HTML 的问题。
- 用 `--out` 输出到文献库 `html/` 和工作目录同级目录以外时不再写 `built.json`，以免覆盖已完成论文的完成标记。
- 缺字检查覆盖图注和公式原文，不只是正文段落。

## [0.1.0] - 2026-11-11

首个公开版本。

### 新增

- `paper-annotated-html` 技能：把论文 PDF 做成双栏批注精读 HTML（英文原文五色高亮 + 中文意译 + 逐段批注 + 论证结构总览），支持人文论证型、实证型、工程设计验证型三套维度。
- `extract_pdf.py`：抽取 PDF 文本、页面图和图表截图，支持单栏和双栏版式，可单独重截某张图。
- `build_html.py`：分批进度（`--status`）、按节打印原文（`--dump`）、校验（`--check`）、预览（`--allow-partial --sections`）和正式构建；正式构建成功后写 `built.json` 作为完成标记。
- `organize_papers.py`：把论文库分成 `done/`（已完成）和 `todo/`（未完成）。
- `install.py`：一条命令把技能装到 Claude Code、Codex、WorkBuddy 的技能目录。
- `tools/package.py`：打包成可上传的 zip。
- 冒烟测试与 GitHub Actions（Windows / macOS / Linux）。

[0.3.0]: https://github.com/SHENAO1/paper-annotated-html/releases/tag/v0.3.0
[0.2.0]: https://github.com/SHENAO1/paper-annotated-html/releases/tag/v0.2.0
[0.1.0]: https://github.com/SHENAO1/paper-annotated-html/releases/tag/v0.1.0
