# paper-annotated-html 优化计划

本计划汇总前两轮讨论的建议，按"先止血、再提质、后扩展"的顺序分成 6 个阶段。每个阶段写明要改的文件、具体任务和验收标准。每个阶段结束都要跑 `python -m unittest discover -s tests -v`，并在 `CHANGELOG.md` 的 `[Unreleased]` 下记一条。

## 给执行 Agent 的说明

- **先读仓库根目录的 `AGENTS.md`**，遵守其中的规则：不要提交论文内容（PDF、`*_work/`、`.work/`、`*.annotated.html`、`papers/index.html`），测试只用 `tests/fixture/` 里的自编文字；`paper-annotated-html/` 技能目录不能依赖仓库根目录的任何文件；SKILL.md 的 frontmatter 只用 `name`、`description`、`license`、`metadata`。
- **一次只做一个阶段**，按文末"建议执行顺序"推进。每个阶段完成后单独提交一次（commit message 写明阶段编号，如 `P1: add translation number check`），然后在本文件对应阶段标题后追加 `（已完成 YYYY-MM-DD）`。
- **遇到计划没写清楚的问题**，先按"默认决定"一节执行；默认决定也覆盖不到时，停下来问用户，不要自行扩大范围。
- **仓库外的相关文件**（只读参考或迁移对象，不要复制进仓库）：
  - P1 误报抽查用的已完成论文：`E:\Code\BOC_Research\.work\` 下各工作目录，以及根目录下的 `*_work` 目录；
  - P3.4 迁移对象：`E:\Code\Research_Proposal\文献原文\研究内容二\2007-Hodgart-DualEstimateReceiver_work\`，其中 `inject_interactive_lab.py` 包含现有 6 个图解的 `LAB_CSS`、`LAB_HTML`、`LAB_JS`；
  - P3.4 的副本输出位置：`E:\Code\Research_Proposal\70_汇报\_文档\15_Hodgart2007_双估计器精读笔记.html`。
- **迁移前先备份**：动 Hodgart 工作目录之前，把 `annot/`、`inject_interactive_lab.py` 和现有的 `.annotated.html` 复制一份到同级的 `_backup_YYYYMMDD/` 目录。
- 计划编写时（2026-12-16）的基线：21 个测试全部通过；0.2.0 的改动还没有提交。

## 总览

| 阶段 | 主题 | 主要改动文件 | 建议版本 | 工作量 |
|---|---|---|---|---|
| P0 | 仓库收尾，把 0.2.0 真正发出去 | git 状态、`CHANGELOG.md` | 0.2.0 | 小 |
| P1 | 把提示词里的质量要求改成脚本检查 | `build_html.py`、`references/*.md`、`tests/` | 0.3.0 | 中 |
| P2 | 精简 SKILL.md，修正前后矛盾 | `SKILL.md`、`references/*.md` | 0.3.0 | 小 |
| P3 | 交互图解成为技能的正式功能 | `build_html.py`、`template.html`、`SKILL.md`、新增 `references/widgets.md` | 0.4.0 | 大 |
| P4 | 补强评测 | `evals/`、新增评分脚本 | 0.4.x | 中 |
| P5 | 新功能（按需选做） | `build_html.py`、`extract_pdf.py` | 0.5.0+ | 中到大 |

```mermaid
flowchart LR
  P0["P0 仓库收尾"] --> P1["P1 脚本质量检查"]
  P0 --> P2["P2 精简 SKILL.md"]
  P1 --> P3["P3 交互图解"]
  P2 --> P3
  P1 --> P4["P4 评测补强"]
  P3 --> P4
  P4 --> P5["P5 新功能"]
```

P1 和 P2 互不依赖，可以并行。P3 依赖 P2，因为 SKILL.md 精简之后才好加新步骤。P4 的确定性评分脚本要复用 P1 新增的统计指标。

---

## P0 仓库收尾（已完成 2026-12-17）

**问题**：`CHANGELOG.md` 写着 0.2.0 发布于 2026-12-14，但相关改动还没有提交；`scripts/_common.py` 和 `assets/library_template.html` 两个文件 git 还没有跟踪。

| 任务 | 验收标准 |
|---|---|
| `git add` 两个未跟踪文件 `_common.py`、`library_template.html` | `git status` 里不再有 `??` 开头的技能文件 |
| 删除旧占位文件 `papers/todo/.gitkeep`、`papers/done/.gitkeep`，加入新占位文件 `papers/pdf/.gitkeep`、`papers/html/.gitkeep` | 克隆下来的仓库只有 `pdf/` 和 `html/` 两个占位目录 |
| 确认 `.gitignore` 排除了 `__pycache__/` 和 `papers/.work/` | 运行 `git status --ignored`，确认缓存目录都显示为被忽略 |
| 把 0.2.0 的发布日期改成实际提交日，运行 `python tools/package.py`，打 tag `v0.2.0` | `dist/` 生成 zip；在干净目录里解压这个 zip，用测试 fixture 跑一次构建能成功 |

---

## P1 把质量要求改成脚本检查（已完成 2026-12-17）

**目标**：模型在后半程上下文变长时最容易放松的几条要求，交给 `build_html.py` 用警告兜底。所有新检查都只产生**警告**，不产生错误，避免误报阻塞构建。

### P1.1 新增检查项

| 检查项 | 实现方法 | 对应规范 |
|---|---|---|
| 译文漏掉数字 | 用正则抽出原文中的数字（含小数、百分号、科学计数），把千分位逗号和全角数字规范化后，逐个检查译文里是否出现。缺失时警告并列出缺失的数字 | translation.md 第 1、4 条 |
| 译文丢掉限定语气 | 原文含 may、might、could、suggest、appear、preliminary、likely 等词，而译文里没有"可能、或许、表明、似乎、初步、大概"等词时警告 | translation.md 第 2 条 |
| 术语译法不一致 | 原文出现 glossary 里的 `term` 或 `aliases` 时，检查译文是否含有对应的 `zh`。全文累计不一致超过 2 次再警告，减少误报 | translation.md 第 3 条 |
| 带 gap 的段落比例过低 | 统计带 `gap` 的段落占全部段落的比例，低于 20% 时警告 | annotation.md "gap" 一节 |
| 批注写空话 | 维护一份空话黑名单（逻辑清晰、论证有力、数据充分、结构完整、具有重要意义……），craft、gap、role 命中时警告 | SKILL.md "质量底线" |
| 后半程批注变潦草 | 按 `--status` 的批次计算 role+craft+gap 的平均字数，后半批次平均值低于前半批次的 70% 时警告 | SKILL.md "后面的批次不能比前面的潦草" |
| 批注里引用的条目 id 不存在 | 扫描 note 各字段里形如 `S8.P2`、`F3`、`S3.E9` 的文本，校验这些 id 存在于 `source.json` | annotation.md "作者在 S8.P2 部分回应" |

### P1.2 新增 `--outline` 命令

`--outline` 输出全文提纲：每节的标题、每段的首句（截断到 25 词左右）、图注、表题和公式编号。SKILL.md 第 3 步"通读全文"改用 `--outline`，代替不带参数的 `--dump`，避免长论文全文一次塞进上下文。

### P1.3 构建结束打印统计摘要

构建结束时打印一行统计：段落数、gap 比例、五色分布、译文长度比的中位数。P4 的评分脚本直接解析这一行。

**验收标准**

- `tests/` 中每项新检查至少有一个触发用例和一个不触发用例，fixture 仍然只用自编文字；
- 现有 fixture 完整构建时不出现新增的误报警告；
- 用 BOC_Research 里已完成的 2–3 篇论文重新跑 `--check`，人工抽查新警告，误报率可以接受（每篇不超过 5 条明显误报）。

---

## P2 精简 SKILL.md，修正前后矛盾（已完成 2026-12-17）

| 任务 | 说明 |
|---|---|
| 压缩页面视觉描述 | SKILL.md 第 14–26 行的导航栏颜色、字体、米色底等细节压缩成 2–3 行，详细描述只留在 README |
| 命令清单只写一处 | SKILL.md 只保留流程中用到的命令；完整参数表以 `data-format.md` 为准；README 保留给人看的简版 |
| 精简 `description` | 保留触发词（精读、批注、双栏、中英对照、annotate this paper……）和核心产出，删掉书架页、深色模式等功能细节 |
| 统一 func 长度 | annotation.md 写"≤12 字"，脚本在超过 16 字时才警告。两处统一成同一个数字 |
| 统一无高亮段落比例 | dimensions.md 写"三分之一"，警告阈值是 35%。两处统一表述 |
| 第 3 步改用 `--outline` | 依赖 P1.2 |

**验收标准**：SKILL.md 正文行数减少 25% 以上；`grep` 确认同一条命令的参数说明只在一个文件里完整出现。

---

## P3 交互图解成为技能的正式功能（已完成 2026-12-17）

**问题**：现在的交互图解靠工作目录里的 `inject_interactive_lab.py` 在构建后修改 HTML，存在 4 个问题：

1. 重新运行 `build_html.py` 后图解会丢失，必须再注入一次；
2. 图解全部堆在正文末尾，离对应的原文很远；
3. 脚本里写死了绝对路径和一份副本路径；
4. 图解没有校验：挂靠的条目 id 写错时，脚本不会报错。

### P3.1 数据格式

工作目录新增：

```
annot/
├── widgets.json          图解清单（可选文件，不存在时不影响构建）
└── widgets/
    ├── shared.css        所有图解共用的样式（可选）
    ├── shared.js         所有图解共用的脚本（可选）
    ├── lab-1.html        单个图解的 HTML 片段
    └── lab-1.js          单个图解的脚本（可选）
```

`widgets.json` 每项的格式：

```json
{
  "id": "lab-1",
  "after": "S1.E4",
  "title": "多峰与误锁",
  "refs": ["S1.P3", "S1.E3", "S1.E4"],
  "color": "red",
  "html": "widgets/lab-1.html",
  "js": "widgets/lab-1.js",
  "notes_layout": "side"
}
```

- `after`：图解插在哪个条目之后，必须是 `source.json` 里存在的条目 id；
- `refs`：图解解释了哪些原文条目，会在这些条目的批注卡片底部生成"▶ 交互图解"标签；
- `notes_layout`：`side` 表示讲解要点放右栏，`below` 表示讲解要点放在 SVG 下方（用于宽表格）。

### P3.2 构建行为

| 行为 | 说明 |
|---|---|
| 插入位置 | 图解作为单独一行插在 `after` 条目之后；左栏放控件和 SVG，右栏放讲解（`notes_layout: side` 时） |
| 折叠 | 标题条可以点击折叠，默认展开；折叠状态记入 `localStorage` |
| 双向链接 | `refs` 中每个条目的批注卡片底部生成跳转到图解的标签；图解标题条列出原文链接，点击跳回原文 |
| 筛选联动 | 挂靠的原文行被"只看潜在漏洞"或阶段筛选隐藏时，图解行也一起隐藏 |
| 导航 | 有图解时，顶部导航加一个"图解 ▾"下拉菜单 |
| 校验（错误） | `after` 或 `refs` 指向不存在的 id；`html` 文件缺失；两个图解的 `id` 重复 |
| 校验（警告） | 图解文件里出现 `http://` 或 `https://` 外链，可能导致断网时失效；同一个 `after` 挂了 3 个以上图解 |
| 隔离 | 每个图解的 JS 包在独立的作用域里执行，元素 id 建议用 `lab-N-` 前缀，构建时检查各图解之间 id 冲突 |
| 公式与主题 | 图解 HTML 片段在 KaTeX 渲染之前插入，`\( \)` 公式能正常渲染；图解 CSS 使用模板的 CSS 变量，深色模式自动生效 |
| 打印 | 打印时图解保持展开，隐藏按钮和滑块，只保留当前状态的 SVG 和讲解 |

图解是可选内容：`--status` 不把图解算作未完成项，`built.json` 的判定规则不变。

### P3.3 文档

- 新增 `references/widgets.md`，写明：什么时候做图解（只在用户要求时做）；放置原则（放在所解释的最后一个原文条目之后、下一段原文之前）；控件规范（纯原生 SVG + JS、离线可用、使用 CSS 变量）。
- SKILL.md 在第 5 步和第 6 步之间加可选步骤"交互图解"，只写一句话加上 `widgets.md` 的链接。

### P3.4 迁移 Hodgart 2007 这篇论文作为第一个实例

把 `inject_interactive_lab.py` 里的 `LAB_HTML`、`LAB_CSS`、`LAB_JS` 拆进 `annot/widgets/`，按下表写 `widgets.json`：

| 图解 | `after` | `refs` |
|---|---|---|
| lab-1 多峰与误锁 | S1.E4 | S1.P3、S1.E3、S1.E4 |
| lab-2 副载波平移恒等式 | S2.E6 | S2.P1、S2.E5、S2.E6 |
| lab-3 三重环路结构与 I/Q 下标（`notes_layout: below`） | F1 | S3.P1、F1、S3.E7 |
| lab-4 门宽与鉴相曲线 | S3.E15 | S3.P2、S3.E14、S3.E15 |
| lab-5 偶对称取峰与奇对称过零 | S3.P3 | S1.E2、S3.P2、S3.P3 |
| lab-6 合成公式数轴选点 | S4.E16 | S4.P1、S4.E16 |
| lab-7a 跳峰法对比表（静态卡片） | S4.P2 | S1.P4、S4.P2 |
| lab-7b 精度表与答辩速查（静态卡片） | S6.P1 | — |

迁移完成后删除 `inject_interactive_lab.py`；那份 `70_汇报` 副本改为用 `build_html.py --out` 输出。

**验收标准**

- 重新构建 Hodgart 这篇论文后，6 个图解都出现在上表指定的位置，交互功能正常；连续构建两次，结果一致；
- 浏览器检查：深色模式、窄屏单栏、筛选联动、折叠、打印预览都正常；
- `tests/` 新增一个自编的最小图解 fixture（一个按钮加一个 SVG），覆盖插入位置、`after` 写错时报错、外链警告这三种情况。

---

## P4 补强评测

| 任务 | 说明 |
|---|---|
| 补开放获取用例 | 新增 `theory` 和 `argument` 两种体裁的用例，各选一篇 arXiv 或 OA 论文，PDF 可以直接下载，评测可以公开复现 |
| 确定性评分脚本 | 新增 `evals/grade_metrics.py`：运行 `--check`，解析 P1.3 打印的统计行，检查错误数为 0、gap 比例、五色是否齐全、译文长度比是否在合理区间 |
| 断点续做用例 | 在工作中途模拟中断（预置一个已完成一半批次的工作目录），检查 Agent 能从 `NEXT:` 指出的步骤继续，不重写已完成的批次 |
| 文献库用例 | 一个目录放 2 篇短 PDF，检查整理、逐篇构建和 `index.html` 生成 |
| 图解用例 | 用户明确要求交互图解时，检查 `widgets.json` 的挂靠位置是否符合放置原则 |

**验收标准**：每个用例都同时有 LLM 评分项和确定性评分项；在 README 里写明哪些用例可以直接运行。

---

## P5 新功能（按需选做）

| 功能 | 价值 | 要点 |
|---|---|---|
| `--notes-only` 构建模式 | 解决"只分享批注和总览"缺少工具的问题 | 输出不含原文、译文和图表截图的版本，只保留段落 id、批注卡片、交互图解和论证总览；页脚注明来源 DOI |
| arXiv 论文直接用 LaTeX 源码 | 正文和公式完全准确，省掉缺字修复和公式转写 | `extract_pdf.py` 新增 `--arxiv <id>`，优先用 arXiv 的 HTML 版或 `.tex` 源码生成 `source.json`，失败时退回 PDF 抽取 |
| 快读模式 | 降低长论文的处理时间 | `meta.json` 加 `depth: "quick"`：只给 stage 为 claim、evidence、rebuttal 的关键段落写完整批注，其余段落只写译文；校验规则相应放宽 |
| 中文论文支持 | 你的文献库里已有不少中文论文 | 原文是中文时跳过翻译，左栏只显示原文；译文长度比和英文残留两项检查自动关闭 |

---

## 建议执行顺序

1. 先做 **P0**（半小时以内），确保 0.2.0 是完整可用的版本。
2. 并行做 **P1** 和 **P2**，合并发布 0.3.0。
3. 做 **P3**，用 Hodgart 2007 这篇论文验证，发布 0.4.0。
4. 做 **P4**，之后每次修改提示词或脚本都用评测对比效果。
5. **P5** 根据实际使用需求挑选。从你的文献库组成来看，中文论文支持和 `--notes-only` 的优先级比较高。

## 默认决定

用户另有指示之前，执行 Agent 按以下决定执行：

1. **P1 新检查的级别**："批注里引用的条目 id 不存在"设为**错误**，因为这项检查几乎不会误报；其余新检查全部设为**警告**。
2. **P3 图解的触发条件**：只在用户明确要求时才做交互图解，Agent 不主动添加。`references/widgets.md` 里可以写一句：`theory`、`design` 体裁的核心公式适合做图解，Agent 可以在交付时向用户提出建议。
3. **P5 的优先级**：先做"中文论文支持"，再做 `--notes-only`；arXiv 源码抽取和快读模式暂不做，等用户确认后再开始。
