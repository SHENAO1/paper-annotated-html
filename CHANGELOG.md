# 更新记录

格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## [Unreleased]

### 新增

- `theory` 定理证明型体裁：适合控制、优化、信息论等以定理—证明为主、仿真为辅的论文，有自己的五色定义、骨架名称和 gap 检查项；这类论文的证明附录默认保留并批注。
- 长节按条目分批：一节超过批次上限时，`--status` 把它切成 `S8.P1-S8.P12` 这样的条目范围；公式按半个条目计入批次。`--dump` 和 `--sections` 都接受条目 id 和条目范围。
- `--status` 的 `NEXT:` 给出下一批的确切命令：`--dump`、要写入的文件、`--check --sections`；还有缺字时给出 `fix-glyph` 命令。
- 缺字标记改为 `⟨?字体:编码⟩`，抽取报告按字体和编码分组列出缺字及第一次出现的位置；新增 `extract_pdf.py fix-glyph WORK --list` 和 `fix-glyph WORK 字体:编码 字符`，一次替换整组。旧的 `⟨?⟩` 仍然识别。
- `build_html.py --cdn`：公式改从 CDN 加载 KaTeX。

### 变更

- KaTeX 0.16.9（MIT）随技能分发在 `assets/katex/`，有公式的页面默认内嵌 KaTeX 及其 woff2 字体，断网也能渲染公式（页面约增大 600 KB）；没有公式的页面不内嵌。
- 网页字体改为不阻塞渲染的方式加载，断网时直接用系统字体。
- 构建时最后才替换原文和总览，原文里出现 `%%…%%` 也不会被当作模板占位符。

### 修复

- 用 `--out` 输出到 PDF 所在目录以外时不再写 `built.json`，以免覆盖已完成论文的完成标记。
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

[0.1.0]: https://github.com/SHENAO1/paper-annotated-html/releases/tag/v0.1.0
