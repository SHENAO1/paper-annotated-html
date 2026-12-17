# paper-annotated-html

把一篇或多篇学术论文 PDF 做成**双栏批注精读 HTML**与**离线文献书架**的 Agent 技能：

- **左栏**：英文原文，按五类论证维度彩色高亮，附带原 PDF 页码锚点，每段下面附中文意译；
- **右栏**：逐段中文批注，包括段落功能、逻辑角色、论证技巧或潜在漏洞，以及骨架阶段标签；
- **页尾**：论证结构总览，包括五步逻辑骨架、一句话核心主张、最强处与最弱处、主张—证据对照和术语表；
- **离线精读交互**：支持深色护眼模式与本地视图偏好记忆（`localStorage`）、“只看潜在漏洞”与骨架阶段组合筛选、一二级章节导航、图表点击全屏灯箱放大、按需嵌入正文指定位置的可折叠交互图解（`annot/widgets.json`），以及返回文献库 `index.html` 书架页入口。

生成的 HTML 是单个文件，断网也能完整显示：图表截图、公式渲染器 KaTeX 及其字体都内嵌在页面里；网页字体联网时才加载，断网时换成系统字体。支持四种体裁：人文论证型、实证型、工程设计验证型、定理证明型。

> **English.** An agent skill that turns academic papers (PDF) into offline two-column HTML close-reading pages—with colour-coded argument highlights, Chinese translations, margin notes, argument overviews, dark mode, lightbox figure previews, and gap/stage filters—plus an offline library bookshelf (`index.html`). It uses the standard `SKILL.md` format and works across `~/.agents/skills`, Claude Code, Codex, WorkBuddy, and other agents that load skills from a folder.

## 安装

需要 Python 3.9+。

```bash
git clone https://github.com/SHENAO1/paper-annotated-html.git
cd paper-annotated-html
pip install -r paper-annotated-html/requirements.txt
python install.py
```

`install.py` 会找出本机装了哪些 Agent，把技能链接进它们的技能目录。用的是链接而不是复制，所以以后 `git pull` 一次，所有 Agent 就都更新了。装好后重启 Agent。

| Agent | 技能目录 | 只装这一个 |
|---|---|---|
| 通用 `.agents`（如 Antigravity 等） | `~/.agents/skills/` | `python install.py --agent agents` |
| Claude Code | `~/.claude/skills/` | `python install.py --agent claude` |
| Codex | `$CODEX_HOME/skills/`（默认 `~/.codex/skills/`） | `python install.py --agent codex` |
| WorkBuddy | `~/.workbuddy/skills/` | `python install.py --agent workbuddy` |
| 其他 Agent | 它的技能目录 | `python install.py --dest <目录>` |

其他选项：

- `--list`：查看各 Agent 的安装状态；
- `--copy`：复制而不是链接，适用于不认链接的 Agent；
- `--uninstall`：卸载；
- `--dry-run`：只打印，不改动。

脚本不会删除它没装过的目录。那个位置已经有别的同名目录时，脚本会跳过；加 `--force` 则先把旧目录改名备份，再安装。

**不想用 git**：在 [Releases](https://github.com/SHENAO1/paper-annotated-html/releases) 下载 `paper-annotated-html-<版本>.zip`，解压到 Agent 的技能目录。也可以在支持上传技能的 Agent（比如 WorkBuddy 的技能页面）里直接上传这个 zip。

**不支持技能目录的 Agent**：在本仓库里打开它。根目录的 `AGENTS.md` 会告诉它按 `paper-annotated-html/SKILL.md` 的流程做。

## 使用

对 Agent 说一句话就行：

```
用 paper-annotated-html 技能把 papers/pdf/<论文.pdf> 做成双栏批注精读 HTML，一次做完。
```

如果文件夹里放了多篇 PDF，也可以直接指定目录让 Agent 批量整理并逐篇精读（支持子 Agent 的环境会自动按“一篇论文一个独立子 Agent”分派，完成后统一刷新 `index.html` 书架页）。

可以顺便告诉它课程信息（例如"课程：脉冲功率技术 · 第 6 周"），课程会显示在单篇页头和书架卡片上。技能会自己分批批注，并记录进度：中途断了，再说一次就从断点接着做。一篇二三十页的论文通常要写几十到上百段批注，所以最好用上下文较长、能连续工作的模型。

## 论文库

```
papers/
  index.html                      离线文献书架总览页（按体裁过滤、实时搜索、展示核心主张与进度）
  pdf/<paper>.pdf                 原始 PDF 文献
  html/<标题>.annotated.html      已完成精读的双栏网页成果
  .work/<slug>_work/              中间抽取、校对与批注缓存（含 built.json）
```

新论文放进 `papers/pdf/`（或直接散放在任意目标文件夹顶层）。在文献库或普通多篇 PDF 目录中做完后，技能会自动运行整理并刷新 `index.html`。也可以手动整理：

```bash
python paper-annotated-html/scripts/organize_papers.py papers
python paper-annotated-html/scripts/organize_papers.py papers --clean-pages   # 清理已完成论文的整页渲染图缓存
python paper-annotated-html/scripts/organize_papers.py papers --migrate       # 从旧版 todo/ 与 done/ 目录无损迁移
```

**"已完成"的判定**：正式构建成功过，即 `.work/<slug>_work/built.json` 存在且它记录的 `.annotated.html` 位于 `html/`（或与 PDF / 工作目录同级）。用 `--allow-partial` 或 `--sections` 生成的预览不算完成。加 `--dry-run` 只预览移动或清理计划，加 `--no-index` 跳过生成 `index.html`。

## 版权

论文原文受版权保护，生成的 HTML 包含全文和图表，**只供个人学习**：

- 不要把 PDF、`.work/` 或生成的 HTML 公开发布，或提交到公开仓库。`.gitignore` 已经排除了这些文件；
- 要分享，就只分享批注和总览，或者用开放获取（OA）论文。

## 手动运行脚本

```bash
S=paper-annotated-html/scripts
python $S/organize_papers.py papers                                 # 归拢三分区并刷新 index.html
python $S/extract_pdf.py papers/pdf/paper.pdf                       # 抽取到 papers/.work/<slug>_work/
python $S/build_html.py papers/.work/<slug>_work --status           # 进度、分批方案和下一步
python $S/build_html.py papers/.work/<slug>_work --outline          # 全文提纲（通读用）
python $S/build_html.py papers/.work/<slug>_work --merge-annot S1 patch.json  # 增量合并分批批注（"-" 走 stdin）
python $S/build_html.py papers/.work/<slug>_work --check            # 只校验
python $S/build_html.py papers/.work/<slug>_work                    # 正式构建 → papers/html/<标题>.annotated.html
python $S/organize_papers.py papers --clean-pages                   # 清理已完成论文的 pages/*.png 缓存
```

## 开发

```
paper-annotated-html/   技能本体（SKILL.md、scripts/、assets/、references/、evals/），可以单独分发
install.py              安装到各 Agent
tools/package.py        打包成 dist/paper-annotated-html-<版本>.zip（不含 evals）
tests/                  冒烟与单元测试，使用的是自编的示例论文
papers/                 论文库（只有 pdf/ 与 html/ 目录占位入库）
```

```bash
python -m unittest discover -s tests -v
python tools/package.py
```

`paper-annotated-html/evals/` 包含 7 个评测用例与确定性评分脚本 `evals/grade_metrics.py`（解析 `build_html.py --check` 的错误数、`stats:` 指标行与可选的 `built.json` / `widgets.json` 检查，输出机器可读 JSON 与退出码），所有用例均同时配备 LLM 评分项与确定性评分项：

| 用例目录 | 考察重点 | 运行准备 |
|---|---|---|
| `resume-half-done-batches` | 断点续做（从 `NEXT:` 续标且不改写已完成批次） | **可直接运行**（`setup_fixture.py` 自动生成合成工作目录） |
| `library-two-synthetic-papers` | 多篇文献库三分区整理、逐篇构建与 `index.html` 生成 | **可直接运行**（`setup_fixture.py` 用 PyMuPDF 生成 2 篇合成短 PDF） |
| `interactive-widgets-placement` | 按用户要求制作离线 SVG 交互图解并校验 `after` 放置原则 | **可直接运行**（`setup_fixture.py` 自动生成合成工作目录） |
| `control-paper-theory-profile` | `theory` 定理证明型（arXiv:2411.06288v1，CC BY 4.0，6 页） | **先运行 `download.py`**（自动下载并校验 SHA-256；PDF 不入库） |
| `philosophy-paper-argument-profile` | `argument` 论证型（arXiv:2304.14577v1，CC BY 4.0，正文 12 页） | **先运行 `download.py`**（自动下载并校验 SHA-256；PDF 不入库） |
| `engineering-paper-design-profile` | `design` 设计验证型（IEEE TPS 2023，有版权） | **需自行下载 PDF** 放入 `files/marx-generator.pdf` |
| `humanities-paper-empirical-profile` | `empirical` 实证型（JDMDH 2024） | **需自行下载 PDF** 放入 `files/fairy-tale-values.pdf` |

两篇手动下载用例的文献信息如下：

- `marx-generator.pdf`：*Fast and Flexible, Arbitrary Waveform, 20-kV, Solid-State, Impedance-Matched Marx Generator*，IEEE Transactions on Plasma Science，2023，DOI [10.1109/TPS.2023.3235418](https://doi.org/10.1109/TPS.2023.3235418)；
- `fairy-tale-values.pdf`：*Values That Are Explicitly Present in Fairy Tales: Comparing Samples from German, Italian and Portuguese Traditions*，Journal of Data Mining and Digital Humanities，2024。

手动运行确定性评分脚本示例：

```bash
python paper-annotated-html/evals/grade_metrics.py <WORK_DIR> --profile design --require-built
```

发版步骤见 `AGENTS.md`，改动记录见 [CHANGELOG.md](CHANGELOG.md)。

## 许可证

代码以 [MIT](LICENSE) 许可发布。依赖 [PyMuPDF](https://pymupdf.readthedocs.io/) 采用 AGPL-3.0 许可，由用户自行安装，本仓库不包含它。
