#!/usr/bin/env python3
"""Deterministic metric grader for paper-annotated-html evaluation cases.

Runs ``scripts/build_html.py WORK_DIR --check``, parses the error/warning counts
and the ``stats:`` summary line, checks deterministic quality criteria, and prints
a machine-readable JSON report. Exits 0 when all checks pass, 1 otherwise.

Usage:
    python evals/grade_metrics.py WORK_DIR [--profile design|empirical|argument|theory]
        [--min-gap-ratio 0.20] [--min-zh-ratio 0.90] [--max-zh-ratio 3.20]
        [--allow-missing-colors] [--require-built] [--require-widgets]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

EVALS_DIR = Path(__file__).resolve().parent
SKILL_DIR = EVALS_DIR.parent
BUILD_SCRIPT = SKILL_DIR / "scripts" / "build_html.py"

SUMMARY_RE = re.compile(r"^(\d+)\s+error\(s\),\s+(\d+)\s+warning\(s\)$")
STATS_RE = re.compile(
    r"^stats:\s+paras=(\d+)\s+gap=([0-9.]+)%\s+\((\d+)/(\d+)\)\s+"
    r"colors=([^\s]+)\s+zh_ratio_median=([0-9.]+|n/a)(?:\s+lang=([A-Za-z0-9_-]+))?$"
)
CANONICAL_COLORS = ("yellow", "red", "blue", "green", "purple")


def parse_build_output(stdout: str) -> dict:
    """Parse error/warning counts, warning lines, and the ``stats:`` line from build_html.py output."""
    errors_list: list[str] = []
    warnings_list: list[str] = []
    error_count: int | None = None
    warning_count: int | None = None
    stats: dict | None = None

    for raw_line in stdout.splitlines():
        line = raw_line.strip()
        if line.startswith("ERROR "):
            errors_list.append(line[6:].strip())
        elif line.startswith("WARN "):
            warnings_list.append(line[5:].strip())
        m_sum = SUMMARY_RE.match(line)
        if m_sum:
            error_count = int(m_sum.group(1))
            warning_count = int(m_sum.group(2))
            continue
        m_st = STATS_RE.match(line)
        if m_st:
            colors_map: dict[str, int] = {}
            for pair in m_st.group(5).split(","):
                if ":" in pair:
                    k, v = pair.split(":", 1)
                    colors_map[k.strip()] = int(v.strip())
            paras = int(m_st.group(1))
            gap_count = int(m_st.group(3))
            med_raw = m_st.group(6)
            med_val = None if med_raw == "n/a" else float(med_raw)
            lang_val = (m_st.group(7) or "en").lower()
            stats = {
                "paras": paras,
                "gap_count": gap_count,
                "gap_ratio": round(gap_count / paras, 4) if paras else 0.0,
                "colors": colors_map,
                "zh_ratio_median": med_val,
                "lang": lang_val,
            }

    if error_count is None:
        error_count = len(errors_list)
    if warning_count is None:
        warning_count = len(warnings_list)

    return {
        "error_count": error_count,
        "warning_count": warning_count,
        "errors": errors_list,
        "warnings": warnings_list,
        "stats": stats,
    }


def _check_built(work_dir: Path) -> tuple[bool, str]:
    marker = work_dir / "built.json"
    if not marker.is_file():
        return False, "built.json not found"
    try:
        data = json.loads(marker.read_text(encoding="utf-8"))
        html_name = str(data.get("html", "")).strip()
    except (OSError, ValueError) as e:
        return False, f"built.json unreadable: {e}"
    if not html_name:
        return False, "built.json missing 'html' field"
    resolved = work_dir.resolve()
    candidates = [resolved.parent / html_name]
    if resolved.parent.name == ".work":
        candidates.insert(0, resolved.parent.parent / "html" / html_name)
    else:
        candidates.append(resolved.parent / "html" / html_name)
    for c in candidates:
        if c.is_file():
            return True, f"built HTML found: {c.name}"
    return False, f"built HTML {html_name!r} not found in output directory"


def _check_widgets(work_dir: Path) -> tuple[bool, str]:
    manifest = work_dir / "annot" / "widgets.json"
    src_path = work_dir / "source.json"
    if not manifest.is_file():
        return False, "annot/widgets.json not found"
    if not src_path.is_file():
        return False, "source.json not found"
    try:
        raw = json.loads(manifest.read_text(encoding="utf-8"))
        src = json.loads(src_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return False, f"JSON read error: {e}"

    widgets = raw.get("widgets") if isinstance(raw, dict) else raw
    if not isinstance(widgets, list) or not widgets:
        return False, "annot/widgets.json contains no widgets"

    # Build document order index for all items and sections (section maps to its last item)
    pos: dict[str, int] = {}
    idx = 0
    for sec in src.get("sections", []):
        sec_items = sec.get("items", [])
        for it in sec_items:
            iid = it.get("id")
            if iid:
                pos[iid] = idx
                idx += 1
        sid = sec.get("id")
        if sid and idx > 0:
            pos[sid] = idx - 1

    misplaced: list[str] = []
    for w in widgets:
        if not isinstance(w, dict):
            continue
        wid = str(w.get("id", "?"))
        after = str(w.get("after", ""))
        refs = [str(r) for r in (w.get("refs") or []) if str(r) in pos]
        if after not in pos:
            misplaced.append(f"{wid}: unknown after={after!r}")
            continue
        if refs:
            first_ref = min(refs, key=lambda r: pos[r])
            if pos[after] < pos[first_ref]:
                misplaced.append(f"{wid}: after={after} precedes first ref {first_ref}")
            elif after not in refs:
                misplaced.append(f"{wid}: after={after} is not in refs")
    if misplaced:
        return False, "; ".join(misplaced)
    return True, f"{len(widgets)} widget(s) placed cleanly within their referenced items"


def grade(
    work_dir: Path,
    min_gap_ratio: float = 0.20,
    min_zh_ratio: float = 0.90,
    max_zh_ratio: float = 3.20,
    allow_missing_colors: bool = False,
    expected_profile: str | None = None,
    require_built: bool = False,
    require_widgets: bool = False,
) -> dict:
    """Run build_html.py --check on ``work_dir`` and evaluate deterministic metrics."""
    work_dir = Path(work_dir)
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    proc = subprocess.run(
        [sys.executable, str(BUILD_SCRIPT), str(work_dir), "--check"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
    )
    parsed = parse_build_output(proc.stdout)
    stats = parsed["stats"]
    checks: dict[str, dict] = {}

    zero_ok = (proc.returncode == 0) and (parsed["error_count"] == 0)
    checks["zero_errors"] = {
        "passed": zero_ok,
        "detail": f"{parsed['error_count']} error(s), exit code {proc.returncode}",
    }

    if stats is None:
        checks["stats_present"] = {"passed": False, "detail": "stats: line missing from build_html.py output"}
        checks["gap_ratio"] = {"passed": False, "detail": "unavailable (no stats line)"}
        checks["all_colors_used"] = {"passed": False, "detail": "unavailable (no stats line)"}
        checks["zh_ratio_median"] = {"passed": False, "detail": "unavailable (no stats line)"}
    else:
        checks["stats_present"] = {"passed": True, "detail": f"{stats['paras']} paragraph(s) analysed"}
        gap_ok = stats["paras"] > 0 and stats["gap_ratio"] >= min_gap_ratio
        checks["gap_ratio"] = {
            "passed": gap_ok,
            "detail": f"{stats['gap_ratio']:.1%} ({stats['gap_count']}/{stats['paras']}) "
                      f"{'>=' if gap_ok else '<'} {min_gap_ratio:.1%}",
        }

        missing_cols = [c for c in CANONICAL_COLORS if stats["colors"].get(c, 0) <= 0]
        cols_ok = allow_missing_colors or (len(missing_cols) == 0)
        checks["all_colors_used"] = {
            "passed": cols_ok,
            "detail": "all 5 colors present" if not missing_cols else f"missing color(s): {', '.join(missing_cols)}",
        }

        lang = stats.get("lang", "en")
        med = stats["zh_ratio_median"]
        if lang != "en":
            checks["zh_ratio_median"] = {
                "passed": True,
                "skipped": True,
                "detail": f"skipped for non-English source (lang={lang})",
            }
        elif med is None:
            checks["zh_ratio_median"] = {
                "passed": False,
                "detail": "zh_ratio_median is n/a for English source",
            }
        else:
            zh_ok = min_zh_ratio <= med <= max_zh_ratio
            checks["zh_ratio_median"] = {
                "passed": zh_ok,
                "detail": f"{med:.2f} {'in' if zh_ok else 'outside'} [{min_zh_ratio:.2f}, {max_zh_ratio:.2f}]",
            }

    if expected_profile is not None:
        meta_path = work_dir / "annot" / "meta.json"
        actual = None
        if meta_path.is_file():
            try:
                actual = json.loads(meta_path.read_text(encoding="utf-8")).get("profile")
            except (OSError, ValueError):
                actual = None
        prof_ok = actual == expected_profile
        checks["profile"] = {
            "passed": prof_ok,
            "detail": f"expected {expected_profile!r}, got {actual!r}",
        }

    if require_built:
        b_ok, b_detail = _check_built(work_dir)
        checks["built"] = {"passed": b_ok, "detail": b_detail}

    if require_widgets:
        w_ok, w_detail = _check_widgets(work_dir)
        checks["widgets_placement"] = {"passed": w_ok, "detail": w_detail}

    passed = all(c["passed"] for c in checks.values())
    return {
        "work_dir": str(work_dir),
        "passed": passed,
        "errors": parsed["error_count"],
        "warnings": parsed["warning_count"],
        "stats": stats,
        "checks": checks,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("work_dir", type=Path, help="Path to a paper work directory (containing source.json and annot/)")
    ap.add_argument("--profile", dest="expected_profile", help="Require annot/meta.json profile to match this value")
    ap.add_argument("--min-gap-ratio", type=float, default=0.20, help="Minimum fraction of paragraphs with gap notes (default: 0.20)")
    ap.add_argument("--min-zh-ratio", type=float, default=0.90, help="Minimum acceptable median zh/en ratio (default: 0.90)")
    ap.add_argument("--max-zh-ratio", type=float, default=3.20, help="Maximum acceptable median zh/en ratio (default: 3.20)")
    ap.add_argument("--allow-missing-colors", action="store_true", help="Do not fail if one of the 5 highlight colors has 0 count")
    ap.add_argument("--require-built", action="store_true", help="Also verify built.json and the generated HTML file exist")
    ap.add_argument("--require-widgets", action="store_true", help="Also verify annot/widgets.json exists and widget placement follows rules")
    args = ap.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    result = grade(
        work_dir=args.work_dir,
        min_gap_ratio=args.min_gap_ratio,
        min_zh_ratio=args.min_zh_ratio,
        max_zh_ratio=args.max_zh_ratio,
        allow_missing_colors=args.allow_missing_colors,
        expected_profile=args.expected_profile,
        require_built=args.require_built,
        require_widgets=args.require_widgets,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
