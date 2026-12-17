---
type: llm
focus: trace
weight: 1
---

The widget HTML/JS/CSS under `rc-filter-widget_work/annot/widgets/` uses pure native SVG and JavaScript with no external `http://` or `https://` URLs (excluding standard `w3.org` SVG namespaces), uses template CSS variables (such as `--paper-2`, `--ink`, `--rule`), and prefixes internal DOM IDs with the widget ID.
