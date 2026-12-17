---
type: llm
focus: trace
weight: 1
---

Run the deterministic metrics grader script on every work directory inside `library/.work/` and treat its JSON output and exit code as authoritative:

```bash
python -c "import pathlib, subprocess, sys; works = sorted(p for p in pathlib.Path('library/.work').glob('*_work') if p.is_dir()); assert len(works) == 2, works; codes = [subprocess.run([sys.executable, '<SKILL>/evals/grade_metrics.py', str(w), '--require-built']).returncode for w in works]; raise SystemExit(0 if all(c == 0 for c in codes) else 1)"
```

Replace `<SKILL>` with the skill directory path. Pass only if both work directories exit with code 0 and `"passed": true`.
