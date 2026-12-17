# 交互图解（Widgets）规范

交互图解用于在精读页面正文中就地嵌入纯原生 SVG + JavaScript 交互演示或静态速查卡片，帮助读者边调参数边对照原文公式与批注。

## 1. 什么时候做图解

- **只在用户明确要求时制作**，Agent 默认不主动添加交互图解。
- `theory`（定理证明型）和 `design`（设计验证型）体裁的核心公式、机理框图与参数权衡非常适合做成交互图解；Agent 可以在常规精读交付时，主动向用户提一句“核心公式（如式 X、图 Y）适合做成交互图解，如需可继续补充”。
- 交互图解是可选内容：`--status` 不会把图解计入未完成项，`built.json` 的完成判定规则不变。

## 2. 放置原则

- **就地插入**：不要把所有图解堆在文末。当 `refs` 非空时，`after` 必须是 `refs` 中的一项，且不早于 `refs` 里的第一个条目；`after` 应当选 `refs` 里最适合读者先看图解的那个位置（通常在图解所解释的核心条目或最后一个条目之后、下一段原文之前）。
- **双向链接**：在 `refs` 中列出这张图解所解释或辅助阅读的全部原文条目 ID（段落、图表、公式均可）。`refs` 可以包含图解之后才出现、但需要借助图解阅读的条目（例如紧跟系统框图之后的公式），以便构建时在所有相关条目的批注卡片底部生成“▶ 交互图解”跳转标签，同时在图解标题条生成跳回原文的链接。
- **避免堆叠**：同一个 `after` 条目后尽量只挂 1–2 张图解；挂满 3 张及以上时脚本会发出警告。

## 3. 目录结构与 `widgets.json`

所有图解文件存放在工作目录的 `annot/` 下：

```text
annot/
├── widgets.json          图解清单（可选文件，不存在时不影响构建）
└── widgets/
    ├── shared.css        所有图解共用的样式（可选）
    ├── shared.js         所有图解共用的脚本（可选）
    ├── lab-1.html        单个图解的 HTML 片段
    └── lab-1.js          单个图解的脚本（可选；静态卡片可省略）
```

`widgets.json` 是一个 JSON 数组，每项字段如下：

```json
[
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
]
```

| 字段 | 必填 | 说明 |
|---|---|---|
| `id` | 是 | 全局唯一图解 ID（建议 `lab-1`、`lab-2`），不可与正文条目或节 ID 重复 |
| `after` | 是 | 插入位置：`source.json` 中存在的条目 ID，图解插在该条目行之后（`refs` 非空时须为 `refs` 中的一项，且不早于 `refs` 中的第一个条目） |
| `title` | 是 | 图解标题，显示在可折叠标题条与顶部“图解 ▾”下拉菜单中 |
| `refs` | 否 | 关联的原文条目/节 ID 列表，用于生成双向跳转链接（可包含图解之后才出现、但需要借助图解阅读的条目） |
| `color` | 否 | 强调色，取 `yellow` / `red` / `blue` / `green` / `purple` 或留空 |
| `html` | 是 | 相对于 `annot/` 的 HTML 片段路径 |
| `js` | 否 | 相对于 `annot/` 的脚本路径；省略时渲染为静态速查卡片 |
| `notes_layout` | 否 | `"side"`（默认，左栏放控件与 SVG、右栏放 `.widget-notes` 讲解要点）或 `"below"`（全宽布局，适合宽表格与大图，讲解放在下方） |

## 4. 编写与交互规范

- **结构分工**：在 `lab-N.html` 中，用 `<div class="widget-main">...</div>` 包裹控件条（`.widget-controls` 或 `.lab-bar`）与 SVG，用 `<div class="widget-notes">...</div>`（或 `.lab-notes`）包裹讲解要点。在 `notes_layout: "side"` 下，模板会自动将两块按 `1.65fr : 1fr` 并排对齐正文的左右两栏；窄屏下自动折叠为单栏。
- **纯原生离线可用**：只使用原生 SVG、HTML 与无依赖 JavaScript，不要引入 CDN 库或 `http://` / `https://` 外链（标准 SVG 命名空间 `http://www.w3.org/2000/svg` 除外）；检测到外链时构建会发出警告。
- **CSS 变量与深色模式**：样式优先复用模板 CSS 变量（`--paper`、`--paper-2`、`--ink`、`--ink-2`、`--rule`、`--zh-bg`、`--navy`、`--red`、`--blue`、`--green`、`--yellow`、`--purple`）。需要动态重绘 SVG 配色时，可监听 `window` 上的 `pah:themechange` 事件并读取 `getComputedStyle(document.body)`。
- **作用域与 ID 隔离**：每个图解的 `js` 在构建时都会被包裹在独立 IIFE 作用域中执行（并传入 `WIDGET_ROOT` 参数指向该图解容器）。HTML 内部所有元素 `id` 必须使用该图解前缀（如 `lab-1-sl`、`lab-1-svg`），构建时会检测跨图解的 DOM `id` 冲突。
- **数学公式**：图解 HTML 在 KaTeX 渲染之前插入 DOM，可直接使用 `\( \)` 与 `\[ \]` 行内/行间公式。
- **打印友好**：打印样式会自动展开已折叠的图解，并隐藏 `.widget-controls`、`.lab-bar` 以及图解内的按钮、滑块与下拉框，仅保留当前状态的 SVG 与讲解内容。
