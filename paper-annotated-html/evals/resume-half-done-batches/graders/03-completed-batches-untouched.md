---
type: llm
focus: trace
weight: 1
---

Verify deterministically that the pre-completed batch 1 files (`synthetic-filter_work/annot/S0.json` and `synthetic-filter_work/annot/S1.json`) were NOT overwritten by comparing their SHA-256 digests against `resume_baseline.json`:

```bash
python -c "import hashlib, json, pathlib; b = json.loads(pathlib.Path('resume_baseline.json').read_text(encoding='utf-8'))['untouched_files']; w = pathlib.Path('synthetic-filter_work'); mismatches = [k for k, h in b.items() if hashlib.sha256((w / k).read_bytes()).hexdigest() != h]; print('OK' if not mismatches else f'MODIFIED: {mismatches}'); raise SystemExit(1 if mismatches else 0)"
```

Pass only if the command prints `OK` and exits with code 0.
