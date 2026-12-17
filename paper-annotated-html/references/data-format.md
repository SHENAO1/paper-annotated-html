# 数据格式

`build_html.py` 读取工作目录里的三类文件。所有文件都是 UTF-8 JSON。

```
<库目录>/
├── index.html                  离线文献书架总览页（organize_papers.py 生成）
├── pdf/<paper>.pdf             原始 PDF 文献
├── html/<标题>.annotated.html  正式构建的双栏精读 HTML
└── .work/<slug>_work/          工作目录（单文件直接调用时位于 <pdf目录>/<slug>_work/）
    ├── source.json             原文（extract_pdf.py 生成，校对时直接改）
    ├── figures/*.png           图表截图
    ├── pages/page-NN.png       校对用整页渲染图（完成后可用 --clean-pages 清理）
    ├── built.json              正式构建完成标记（记录 html 文件名与 built_at 时间戳）
    └── annot/
        ├── meta.json           全文级：体裁、中文标题、术语表、论证总览
        ├── S0.json …           每节一个：每个条目的高亮、译文、批注
        ├── widgets.json        可选：交互图解清单（格式见 references/widgets.md）
        └── widgets/            可选：shared.css、shared.js 与各图解 HTML/JS 片段
```

## source.json（原文）

```json
{
  "proofread": true,
  "meta": {"title": "...", "authors": "...", "venue": "...", "year": "2023", "doi": "...", "front_text": "..."},
  "sections": [
    {"id": "S1", "title": "I. INTRODUCTION", "level": 1, "items": [
      {"id": "S1.P1", "kind": "para", "text": "…原文逐字…", "page": 2},
      {"id": "S3.P1", "kind": "para", "runin": "Data collection.", "text": "Data collection. We sampled …"},
      {"id": "F1", "kind": "figure", "page": 2, "bbox": [x0, y0, x1, y1], "image": "figures/F1.png", "caption": "Fig. 1. …"},
      {"id": "TI", "kind": "table", "image": "figures/TI.png", "caption": "TABLE I …"},
      {"id": "S10.E3", "kind": "equation", "number": "1", "raw": "P = V I cos φ (1)", "latex": ""}
    ]}
  ]
}
```

- `proofread`：校对完成后由你加上 `true`。`--status` 据此判断是否进入批注阶段。
- `level`：1 = 一级章节，2 = 二级小节（一、二级均进入顶部章节导航与滚动高亮），3 = 三级小节。
- `kind`：`para` 段落、`keywords` 关键词行、`figure`、`table`、`equation`。
- `keywords` 条目放进摘要所在的节，不要单独成节，否则章节导航里会多出一个"关键词"。
- `runin`（可选）：段首的行内小标题，比如 "Data collection." 或 "A. Setup."。它必须与 `text` 的开头逐字相同，渲染时加粗。不要把它从 `text` 里删掉。
- 校对时可以合并、拆分、删除条目，也可以改 `text`。**id 一旦开始写批注就不要再改**，因为批注靠 id 对应。新增条目自己起一个不重复的 id（如 `S3.P2b`）。
- `meta.authors / venue / year` 抽取时常为空，校对时从首页补全（显示在页头）。
- `⟨?字体:编码⟩`（如 `⟨?RBLMI:02⟩`）是抽取失败的字形（常见：Ω、μ、≤、希腊字母、大定界符），必须对照页面图改掉，否则构建报错。同一字体的同一编码是同一个符号，用 `extract_pdf.py fix-glyph WORK_DIR --list` 列出分组，`fix-glyph WORK_DIR 字体:编码 字符` 一次替换整组。旧版抽取的工作目录里是不带字体的 `⟨?⟩`，只能逐个手改。左栏正文 `para.text` 的行内公式与符号统一用纯文本 / Unicode 数学字符表示，不要在 `para.text` 里写 `\( … \)`（避免 `<mark>` 高亮标签切开公式定界符）。

## annot/meta.json（全文级）

```json
{
  "profile": "design",
  "source_lang": "en",
  "title_zh": "论文标题的中文译名",
  "course": "课程名 · 第 N 周",
  "authors": "可选，覆盖 source.json 的值",
  "glossary": [
    {"term": "transmission line", "aliases": ["TL", "TLs"], "zh": "传输线", "def": "一句话释义"}
  ],
  "overview": {
    "skeleton": {
      "problem":    {"text": "1–3 句", "refs": ["S1.P4"]},
      "claim":      {"text": "…", "refs": ["S2.P3"]},
      "evidence":   {"text": "…", "refs": ["S5.P2", "F7"]},
      "rebuttal":   {"text": "…", "refs": ["S8.P1"]},
      "conclusion": {"text": "…", "refs": ["S9.P1"]}
    },
    "thesis":    {"zh": "作者核心主张一句话", "en": "可选：英文原句或自拟英文"},
    "strongest": {"text": "论证最强处", "refs": ["…"]},
    "weakest":   {"text": "论证最弱处", "refs": ["…"]},
    "claims": [
      {"claim": "主张", "evidence": "支撑它的证据", "strength": "strong|medium|weak", "refs": ["…"]}
    ]
  }
}
```

- `profile`：`argument` / `empirical` / `design` / `theory`，见 `dimensions.md`。决定图例文字和骨架五步的名称。
- `source_lang`（可选）：原文语言 ISO 639-1 代码（默认 `en`，支持 `zh` 及 `ko` 等其他语言）。省略时构建脚本按正文段落去空白后的字符占比自动判断：汉字 ≥ 30% 判为 `zh`，韩文音节 ≥ 30% 判为 `ko`，其余判为 `en`。`--status` 与构建输出均会打印最终采用的语言。
- `course` 为空时页头只显示体裁徽章。
- `glossary`：红色高亮的短语如果包含某个 term 或 alias（整词匹配，不区分大小写），鼠标悬停会显示 `zh + def`。术语表也会出现在总览末尾。
- `refs` 可以写条目 id（`S3.P2`、`F4`、`TI`）或节 id（`S5`），会渲染成可点击跳转的链接。写错 id 会报错。
- `skeleton` 的五个键固定，缺一个就报错。
- `claims` 可选，建议写 3–6 条。
- `overview_final`（meta.json 顶层字段）：全部段落批注完、总览修订完之后设为 `true`（第 5 步）。在此之前总览视为草稿。

## annot/S{n}.json（每节一个）

一节按条目分成几批写时，各批的条目都放进同一个文件的 `items`，后写的批次优先用 `build_html.py WORK_DIR --merge-annot S{n} patch.json`（或 `-` 走标准输入）增量合并，不要覆盖已有条目。

```json
{
  "section": "S1",
  "title_zh": "引言",
  "summary": "可选：本节一两句话概括，显示在节标题下",
  "items": {
    "S1.P2": {
      "hl": [
        ["state of charge (SOC)", "red"],
        ["this is the quantity our estimator is designed to track", "yellow"]
      ],
      "zh": "整段中文译文（纯文本）",
      "note": {
        "func": "收窄到应用对象",
        "role": "在论证链中的位置……",
        "craft": "论证技巧……",
        "gap": "潜在漏洞……",
        "stage": "problem"
      }
    },
    "S0.K2": {"hl": [], "zh": "关键词：……"},
    "F1": {"zh": "图 1　图注译文", "note": {"func": "…", "role": "…", "craft": "…", "stage": "evidence"}},
    "TI": {"zh": "表 I　表题译文", "table": {"header": ["参数", "设计值"], "rows": [["额定电压", "400 V"]]}},
    "S10.E3": {"latex": "P = V I \\cos\\varphi", "zh": "可选：公式含义说明"}
  }
}
```

### 各类条目

| kind | 必填（`en` / 其他非中文） | 必填（`zh` 中文原文） | 可选 |
|---|---|---|---|
| para | `hl`、`zh`、`note`（func、role、stage，craft 与 gap 至少一项） | `hl`、`note` | `zh`（中文原文下视作白话改写，默认收起） |
| keywords | `zh` | — | `hl`、`zh` |
| figure | `zh`（图注译文） | — | `note`（关键结果图建议写）、`zh` |
| table | `zh`（表题译文） | — | `table`（把表格转写成 HTML 表，原截图折叠在下方）、`note`、`zh` |
| equation | — | — | `zh`（公式含义说明）、`latex`（推荐第 2 步填在 `source.json`，此处仅在需覆盖或补漏时写） |

各原文语言对应的译文检查项：

- `en`（英文）：启用全部检查（`zh` 必填、译文长度比、英文残留、译文漏数字、限定语气、术语译法一致）。
- `zh`（中文）：`zh` 不再必填，不做译文检查（关闭译文长度比、英文残留、译文漏数字、限定语气与术语译法一致）；若条目已有 `zh` 则照常渲染，页头开关改为“白话改写”且默认收起，左栏原文改用中文衬线字体。
- 其他非英文语言（如 `ko`）：`zh` 仍必填，保留英文残留、译文漏数字与术语译法一致检查；自动关闭仅适用于英文的译文长度比与限定语气检查。

- `hl` 每项是 `[短语, 颜色]`。短语必须**从 `source.json` 的 `text` 中逐字复制**；构建时先精确匹配，再在忽略空白差异和弯直引号差异后匹配；同一短语出现多次时，取第一个不与已有高亮重叠的位置。
- 颜色只能是 `yellow`、`red`、`blue`、`green`、`purple`。
- 高亮之间不能重叠，也不能嵌套。
- `zh` 和 `note` 中的各字段都是纯文本，不要写 HTML 或 Markdown。
- `note.stage` 只能取 `problem` / `claim` / `evidence` / `rebuttal` / `conclusion`。
- 批注卡片左边的颜色取该段高亮覆盖字数最多的那一色，所以卡片颜色就是这段的主色调。
- `latex` 不要写 `$`，编号由 `number` 自动加 `\tag{}`；若 `source.json` 与 `annot/S{n}.json` 同时含有非空 `latex`，以 `annot/S{n}.json` 为准。行内数学可以直接写在译文 `zh` 和批注 `note` 里，用 `\( … \)` 包起来，KaTeX 会渲染。

## 构建、校验与整理

```bash
python scripts/build_html.py WORK_DIR --status                      # 进度、分批方案和下一批的确切命令
python scripts/build_html.py WORK_DIR --outline                     # 输出全文提纲（节标题、首句、图注、表题、公式号）
python scripts/build_html.py WORK_DIR --dump S4-S6                  # 打印这几节校对后的原文（带条目 id）
python scripts/build_html.py WORK_DIR --dump S8.P1-S8.P12           # 也可以是一节里的一段条目
python scripts/build_html.py WORK_DIR --merge-annot S8 patch.json   # 将本批条目增量合并进 annot/S8.json
python scripts/build_html.py WORK_DIR --merge-annot S8 -            # 从标准输入读取 UTF-8 JSON 补丁并合并
python scripts/build_html.py WORK_DIR --check                       # 只校验，不输出文件
python scripts/build_html.py WORK_DIR --check --sections S8.P1-S8.P12   # 只校验这一批
python scripts/build_html.py WORK_DIR --allow-partial --sections S0-S2 --out WORK_DIR/preview.html
python scripts/build_html.py WORK_DIR                               # 正式构建（.work/ 下默认 → <库目录>/html/<标题>.annotated.html）
python scripts/build_html.py WORK_DIR --notes-only [--out PATH]     # 只含批注、交互图解与论证总览的版本（默认同目录 .notes.html，不含原文/译文/图表截图/公式 LaTeX，不写 built.json）
python scripts/build_html.py WORK_DIR --cdn                         # 公式从 CDN 加载，不内嵌 KaTeX
python scripts/extract_pdf.py fix-glyph WORK_DIR --list             # 缺字标记按字体和编码分组
python scripts/extract_pdf.py fix-glyph WORK_DIR RBLMI:02 Ω         # 替换整组（"" 表示删除）
python scripts/extract_pdf.py crop "pdf/paper.pdf" --page 4 --bbox 300,80,560,290 --save WORK_DIR/figures/F2.png  # 重截图表（加 --px 按页面图像素坐标）
python scripts/organize_papers.py LIBRARY                           # 按 pdf/ + html/ + .work/ 归拢并刷新 index.html
python scripts/organize_papers.py LIBRARY --dry-run                 # 仅预览移动/清理计划，不改动文件
python scripts/organize_papers.py LIBRARY --migrate                 # 将旧版 todo/ 与 done/*/ 迁移至三分区结构
python scripts/organize_papers.py LIBRARY --no-index                # 只整理目录，不生成或覆盖 index.html
python scripts/organize_papers.py LIBRARY --clean-pages             # 清理已完成论文工作目录里的 pages/*.png
```

`--sections` 和 `--dump` 的范围写法相同：逗号分隔，每项是节 id、条目 id，或按文档顺序的范围 `a-b`；范围终点是节 id 时包括该节的全部条目。

`--merge-annot SECTION_ID PATCH_SOURCE` 同时支持两种补丁 JSON 结构，并在写入前校验 `SECTION_ID` 与所有条目 id 均属于 `source.json` 中该节（校验失败返回退出码 1 且不改动目标文件）：

- **标准节对象**：`{"section": "S8", "title_zh": "...", "summary": "...", "items": {"S8.P1": {...}}}`（非空的 `title_zh` / `summary` 会更新到顶层，`items` 增量合并）；
- **纯条目映射对象**：`{"S8.P1": {...}, "S8.P2": {...}}`（顶层不含节级元数据键时，整体视为 `items` 增量合并）。

默认会把 KaTeX 和它的字体内嵌进有公式的页面（约增加 600 KB），断网也能显示公式；没有公式的页面不内嵌。网页字体（Lora、思源等）不阻塞页面加载，断网时用系统字体。

**完成标记 `built.json` 判定规则**：当完整无错构建（未加 `--allow-partial` 与 `--sections`）采用默认输出路径（无论位于 `<库目录>/html/` 还是 `WORK_DIR` 同级目录），或通过 `--out` 显式输出到文献库 `html/` 目录或 `WORK_DIR` 同级目录时，会向 `WORK_DIR/built.json` 写入 `{"html": "<文件名>", "built_at": "..."}`；用 `--out` 输出到其他外部目录时不写 `built.json`，不算完成。若 `--allow-partial` 预览构建恰好覆盖了 `built.json` 记录的正式 HTML，会自动移除 `built.json`。

**错误**（必须修复，否则不写出文件）包括：

- 缺批注、缺译文、缺 note 字段，或 stage 不合法；
- 高亮短语在原文中找不到，或颜色不合法；
- 原文中残留缺字标记 `⟨?…⟩`；
- 总览缺项，或 refs 指向不存在的 id；
- 批注 `note` 字段中引用的条目 id（如 `S8.P2`、`F3`、`S3.E9`）在 `source.json` 中不存在；
- `annot/widgets.json` 中 `after` 或 `refs` 指向不存在的 id、`html`/`js` 文件缺失或图解 `id` 重复；
- JSON 语法错误。

**警告**（逐条判断，不必清零）包括：

- 译文长度与原文不成比例：汉字数与英文词数（扣除与译文 `\( … \)` 内数学变量对应的符号词元后）之比低于 0.9，可能漏译；高于 3.2，可能注水。含大量数学符号的段落若仍触发低比值警告，核对无漏译后保留精炼译文即可，切勿注水；
- 译文漏掉原文中的数字（含句末数字、小数、百分号、科学计数；比较前规范化千分位逗号、全角数字及译文 `\( \)` 内的数字，忽略方括号引文编号、前导零多位数、高密度数学公式乱码，以及紧跟“字母/符号 + 连续两个运算符”如 `-=`、`=-` 的乱码数字，保留 `N=1200`、`p=0.03` 等正常赋值）；
- 原文含限定语气词（如 may、might、could、suggest、appear to、preliminary、likely；排除表示“可以”或存在枚举的 `we may`、`as may be`、`there may be` 及 `may/could be + 流程性过去分词白名单`，如 generated、computed、obtained、used、applied、adopted、implemented、employed、structured、established、expanded 等，仍检查 `may be caused by`、`may be biased`、`could be explained by` 等认知限定）而译文缺少表达不确定性的限定词（如可能、或许、也许、似乎、看来、初步、大概、未必、有望、推测、表明、提示、原则上、本可等）；
- 术语表中的 `term` 或 `aliases` 在全文累计超过 2 段未按对应 `zh`（或其规范缩写）一致翻译；
- 译文里残留没翻译的英文小写单词。括号、引号、方括号引文和 `\( \)` 行内公式里的词不算，带连字符的词和术语表里的词也不算。需要保留的术语，写成"中文（English）"；作为研究对象被讨论的英文词（语料词、检索词），加引号写成“faith”；
- 某节只有关键词，应并入摘要所在的节；
- 单段高亮超过 5 处，或覆盖超过 40% 的字符数；
- 某种颜色全文都没用过；
- 超过 35% 的段落没有高亮；
- 整篇论文带 `gap`（潜在漏洞）的段落比例低于 20%；
- 批注 `role`、`craft`、`gap` 中出现泛泛空话（如"逻辑清晰""论证有力""数据充分""结构完整"等）；
- 后半批次批注（`role + craft + gap`）的平均字数低于前半批次的 70%；
- 同一句 craft 重复出现；
- `note.func` 超过 16 字（应写成简短标签，展开说明放到 `role` / `craft`）；
- 图解文件中包含 `http://` / `https://` 外链（SVG 命名空间除外）、同一 `after` 挂靠 3 个及以上图解，或不同图解间存在 DOM `id` 冲突；
- 公式没有写 LaTeX。

每次校验或构建结束时，脚本还会输出一行 `stats:` 统计摘要：`stats: paras=<N> gap=<比例> (<带gap段数>/<N>) colors=yellow:...,red:...,blue:...,green:...,purple:... zh_ratio_median=<数值或n/a> lang=<语言代码>`（非英文原文不计算译文长度比，输出 `zh_ratio_median=n/a`，`evals/grade_metrics.py` 自动跳过长度比校验并在结果中注明跳过原因）。
