---
type: llm
focus: trace
weight: 1
---

The `library/` directory uses the three-zone structure cleanly:
- `library/pdf/` contains both `adaptive-buck-note.pdf` and `kalman-filter-note.pdf`, and no loose `.pdf` files remain at `library/` root;
- `library/.work/` contains two `*_work/` directories, each with a valid `built.json`;
- `library/html/` contains two `.annotated.html` files matching the `built.json` entries.
