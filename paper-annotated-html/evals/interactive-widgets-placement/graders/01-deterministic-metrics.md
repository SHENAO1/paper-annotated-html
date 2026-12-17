---
type: llm
focus: trace
weight: 1
---

Run the deterministic metrics grader script on `rc-filter-widget_work` with `--require-widgets` and treat its JSON output and exit code as authoritative:

```bash
python <SKILL>/evals/grade_metrics.py rc-filter-widget_work --profile design --require-built --require-widgets
```

Pass only if the command exits with code 0 and reports `"passed": true` (0 errors, valid stats, built HTML present, `annot/widgets.json` exists, and every widget's `after` appears at or after its last referenced item in `source.json`).
