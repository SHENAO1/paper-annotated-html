---
name: paper-annotated-html
description: 把学术论文（PDF）做成离线双栏批注精读 HTML：左栏英文原文五色高亮加中文意译，右栏逐段批注（段落功能、逻辑角色、论证技巧或漏洞），底部论证结构总览，支持论证型、实证型、设计验证型、定理证明型四套维度。用户给出论文 PDF 或论文目录并提到精读、批注、双栏、论证结构、逐段分析、中英对照、论文翻译成网页、读书报告、课程阅读材料、"annotate this paper"、"bilingual close reading" 或"帮我读这篇论文并做成 HTML"时使用此技能。
license: MIT
metadata:
  version: "0.3.0"
  repository: https://github.com/SHENAO1/paper-annotated-html
---

# 论文双栏批注 HTML

输入一篇或多篇学术论文 PDF，生成可离线打开的单文件双栏精读 `.annotated.html`（左栏英文五色高亮 + 原 PDF 页码 + 中文意译，右栏逐段批注卡片，底部五步论证结构总览；文献库模式下同步生成离线书架页 `index.html`）。

页面版式、交互功能（深色模式、筛选、灯箱、离线内嵌 KaTeX）已封装在 `assets/template.html` 与 `assets/library_template.html` 中。你要做的是**校对原文、编写批注 JSON**，再由脚本构建；不要手写 HTML。

## 一次做完，自己分批

用户通常只说一句"把这篇论文做成双栏批注 HTML"。这就是完整指令，按流程**从头做到尾**：

- **不要中途停下来问用户**：不问"要不要继续""先看预览吗"，也不问可用默认值解决的问题（课程留空，体裁自判）；只有找不到 PDF 或 PDF 为扫描图抽不出文字时才问。
- **分批由脚本给出**：`build_html.py WORK --status` 会把全文切成若干批（每批约 1800 词、不超过 12 个条目，公式按半个算），并在 `NEXT:` 行给出确切命令。严格按 `NEXT:` 逐批推进，不要一次读入全文写完，也不要自行分批。
- **每完成一步就落盘**：批注写入 `annot/S{n}.json`，进度写入 `source.json`（`"proofread": true`）与 `meta.json`（`"overview_final": true`）。中断后运行 `--status` 即可续做，不要重写已完成批次。
- **每批之间只汇报一行进度**（如"第 3/8 批完成（S7）"），随后直接进入下一批。

## 目录与参考文件

本技能目录（下文记作 `$SKILL`）包含：

- `scripts/`：
  - `extract_pdf.py`：抽取 PDF 为 `source.json`、页面图和图表截图，支持重新截图表和按组修缺字；
  - `build_html.py`：分批进度、全文提纲、按批导出原文、增量合并批注、校验与正式构建；
  - `organize_papers.py`：按 `pdf/`、`.work/`、`html/` 三分区整理论文库并刷新离线书架页 `index.html`；
  - `_common.py`：共享路径解析与 Unicode `slug` 辅助模块。
- `assets/`：体裁配置 `profiles.json`、单篇与书架 HTML 模板、内嵌版 KaTeX。
- `references/`（在开始第一批批注前读一遍即可，后续批次不必重读）：
  - `dimensions.md`：选体裁与五色高亮规则，**标高亮前必读**；
  - `translation.md`：译文风格规范，**写译文前必读**；
  - `annotation.md`：批注与论证总览写法，**写批注前必读**；
  - `data-format.md`：JSON 格式、校验规则与**全部脚本命令完整参数表**，**写 JSON 前必读**；
  - `widgets.md`：交互图解格式与放置规范，**仅在用户要求做图解时读**。

依赖 Python 3.9+、`pymupdf`（及可选 `pillow`）；缺少时运行 `pip install -r $SKILL/requirements.txt`。

## 工作流程

### 0. 确认输入与目录初始化

- **文献库或多篇 PDF 目录**：先运行 `python $SKILL/scripts/organize_papers.py <目标目录>`，将顶层散放文件归拢至 `pdf/`、`.work/`、`html/` 并查看进度（旧版 `todo/`、`done/` 迁移参数见 `references/data-format.md`）。
- **单文件输入**：直接处理该 PDF；只给文件名时在当前目录或 `papers/pdf/` 查找。
- **续做优先**：工作目录已存在时先跑 `--status`，按 `NEXT:` 续做，不要重新抽取以免覆盖校对结果。
- **范围与课程**：课程信息未给则留空。默认处理正文全部章节；参考文献、致谢、基金与作者简介校对时删掉；附录默认删掉，但 `theory` 体裁的证明附录默认保留并批注。
- **非英文原文**：脚本按正文自动判定语言（`en`/`zh`/`ko` 等），也可在 `annot/meta.json` 用 `source_lang` 手动指定。原文为中文（`zh`）时不写 `zh` 译文，只写高亮 `hl` 与批注 `note`；原文为其他非英文语言（如 `ko`）时仍须写 `zh` 译文，脚本自动关闭仅适用于英文的长度比与限定语气检查。

### 1. 抽取

```bash
python $SKILL/scripts/extract_pdf.py "pdf/paper.pdf"
```

先读 `extract_report.txt` 和 `source.md`，重点查看版式判断、未拼接段落、按字体分组的缺字标记 `⟨?字体:编码⟩` 以及被丢弃的行。

### 2. 校对（质量的一半在这里）

对照 `pages/page-NN.png` 逐页修正 `source.json`：

- **段落与层级**：合并被分页/插图截断的段落（紧接独立公式前的短引导句保留为独立 `para`，不要跨公式合并），拆分误合并段落；检查 `title` 与 `level`（一、二级进入章节导航）；将 Keywords 改为 `kind: "keywords"` 并入摘要节；段首行内小标题保留在 `text` 中并同步填入 `runin`。
- **缺字与公式**：用 `extract_pdf.py fix-glyph` 按组替换 `⟨?字体:编码⟩`（用法见 `references/data-format.md`）；每个独立 `equation` 对照页面图在 `source.json` 中填写标准 `latex`；正文 `para.text` 中的行内公式乱码统一修正为清晰的 Unicode 数学字符（不要在 `para.text` 中改写为 `\( … \)`，以免高亮标签切碎公式定界符）。
- **图表与元数据**：核对 `figures/*.png` 文件数与 `source.json` 图表条目一致，并将跨页/跨栏浮动到其他章节或参考文献区的图表移回逻辑所属章节；逐个检查截图，截歪或裁断时用 `extract_pdf.py crop` 重截并更新 `bbox`；在 `meta` 中补全 `authors`、`venue`、`year`；将误丢弃的正文小字（脚注等）补回。

校对完成后，在 `source.json` 顶层加 `"proofread": true`。此后 `source.json` 中的 `text` 即为最终原文，`source.md` 不再使用。

### 3. 通读、定体裁、写总览草稿

1. 运行 `python $SKILL/scripts/build_html.py WORK --outline` 通读全文提纲（需要核对某节细节时再按节 `--dump`），按 `references/dimensions.md` 选定 `profile`（`argument` / `empirical` / `design` / `theory`）。
2. 写 `WORK/annot/meta.json`：包含 `profile`、`title_zh`、`course`、`glossary`（8–20 个术语）和 `overview` 草稿，先明确全文论证链，作为后续分批批注的全局参照。

### 4. 分批批注

循环执行直到 `--status` 不再提示批注：

1. 运行 `python $SKILL/scripts/build_html.py WORK --status`，按 `NEXT:` 给出的命令执行。
2. 用 `NEXT:` 中的 `--dump` 命令读本批原文；必要时回看 `meta.json` 保持术语与论证链一致。
3. 每节写入 `WORK/annot/S{n}.json`（格式见 `references/data-format.md`）。同一节分多批写入时，优先使用 `build_html.py WORK --merge-annot S{n} patch.json`（或 `-` 走标准输入）增量合并，避免覆盖前序批次。每段必须具备 `hl`（2–4 处逐字短语）、`zh`（遵循 `translation.md`）、`note`（`func`/`role`/`craft`/`gap`/`stage`，遵循 `annotation.md`）；图注表题均需翻译，公式补充含义说明 `zh`（若第 2 步未在 `source.json` 填 `latex`，也可在此处补齐或覆盖）。
4. 按 `NEXT:` 运行 `--check --sections <本批>`，清零本批错误后再进入下一批。

### 5. 修订总览

全部段落完成后，修订 `meta.json` 的 `overview`：核对骨架 `refs` 指向真实条目、最强/最弱处与段落 `craft`/`gap` 呼应、`claims` 写 3–6 条。完成后在 `meta.json` 顶层加 `"overview_final": true`。

### 5.5 交互图解（可选）

仅在用户明确要求时，按 `references/widgets.md` 在 `annot/widgets.json` 与 `annot/widgets/` 下编写交互图解并就地挂靠到对应原文条目之后。

### 6. 构建与检查

```bash
python $SKILL/scripts/build_html.py WORK
```

正式构建无错误时自动输出到默认路径并写入 `built.json`（完成标记与可选参数见 `references/data-format.md`）。

- **错误**必须清零（存在错误时不输出文件）。
- **警告**逐条核查：补全漏译或缺失数字、保留原文限定语气、统一术语译法、处理英文残留、精简过多高亮、检查空话与低 `gap` 比例，以及重复 `craft`。
- 有浏览器工具时打开页面抽查：高亮分布、图表清晰度与灯箱放大、公式渲染、章节导航/总览链接/筛选/深色模式、窄屏单栏布局。

### 7. 整理、刷新书架与交付

在文献库或多篇 PDF 目录下构建完成后，运行 `python $SKILL/scripts/organize_papers.py <目标目录>` 归拢文件并刷新 `index.html`（清理已完成页面缓存等选项见 `references/data-format.md`）。

向用户交付时说明：输出 HTML（及 `index.html`）路径、所选体裁及理由、篇幅统计（段数与图数）、2–3 条关键发现（如最弱处），以及剩余不确定之处（如存疑符号、截图或跳过章节）。

## 多篇 PDF 批量处理

1. **先盘点**：运行 `organize_papers.py <目标目录>` 归拢文件并获取每篇进度。
2. **如果有子 Agent 工具就用**：按"一篇论文一个独立子 Agent"并行或分批委派，让每个子 Agent 独立完成第 1–6 步，全部完成后由主 Agent 统一运行一次 `organize_papers.py <目标目录>` 刷新 `index.html`。
3. **没有子 Agent 工具时**：严格逐篇串行完成第 6 步并落盘后再开始下一篇，全部结束后统一刷新书架页。

## 版权与质量底线

- **版权**：生成的 HTML 含原文与图表，仅作个人本地学习，切勿公开发布或提交到公开仓库；用户要求分享时，可用 `build_html.py WORK --notes-only` 生成只含批注、图解与论证总览的 `.notes.html`（不含原文、译文与图表截图），或使用开放获取（OA）论文。
- **原文不可改动**：校对只修正抽取错误，不润色原文，高亮必须逐字匹配。
- **全程保持深度**：每段都要有完整译文与批注，不能写"同上"，后半批次不能比前半批次潦草。
- **批注具体且公允**：杜绝"论证清晰""数据充分"等空话；`gap` 须先确认作者后文是否回应，已回应须注明段落 ID。
