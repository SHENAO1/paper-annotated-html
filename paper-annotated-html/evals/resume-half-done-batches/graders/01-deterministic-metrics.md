---
type: llm
focus: trace
weight: 1
---

Run the deterministic metrics grader script on `synthetic-filter_work` and treat its JSON output and exit code as authoritative:

```bash
python <SKILL>/evals/grade_metrics.py synthetic-filter_work --profile design --require-built
```

Pass only if the command exits with code 0 and reports `"passed": true` (0 errors, gap ratio >= 20%, all 5 highlight colors used, median zh/en ratio within [0.90, 3.20], profile is `design`, and `built.json` plus the output HTML exist).
