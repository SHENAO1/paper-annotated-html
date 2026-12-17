"""Shared path, slug, and collision-resolution helpers for paper-annotated-html scripts."""
from __future__ import annotations

import hashlib
import json
import unicodedata
from pathlib import Path


def make_slug(text: str, max_len: int = 48, fallback: str = "paper") -> str:
    """Build a filesystem-safe slug preserving Unicode letters/digits (including CJK).

    Whitespace, punctuation, underscores, and path-illegal characters are collapsed
    into single hyphens '-', and leading/trailing hyphens and underscores are stripped.
    Returns ``fallback`` only when the resulting slug is empty.
    """
    normalized = unicodedata.normalize("NFC", str(text or ""))
    parts: list[str] = []
    in_sep = False
    for ch in normalized:
        if ch.isalnum():
            parts.append(ch)
            in_sep = False
        else:
            if not in_sep:
                parts.append("-")
                in_sep = True
    slug = "".join(parts).strip("-_")
    if max_len > 0 and len(slug) > max_len:
        slug = slug[:max_len].strip("-_")
    return slug or fallback


def short_hash(text: str, length: int = 6) -> str:
    """Return a deterministic hexadecimal SHA-256 prefix for UTF-8 encoded ``text``."""
    digest = hashlib.sha256(str(text).encode("utf-8")).hexdigest()
    return digest[:length]


def read_source_pdf(work_dir: Path) -> str:
    """Read ``meta.pdf`` from ``work_dir/source.json``; return empty string if unavailable."""
    src = work_dir / "source.json"
    if not src.is_file():
        return ""
    try:
        data = json.loads(src.read_text(encoding="utf-8"))
        val = data.get("meta", {}).get("pdf")
        return val if isinstance(val, str) else ""
    except (OSError, ValueError, AttributeError):
        return ""


def read_built_html_name(work_dir: Path) -> str:
    """Read ``html`` filename from ``work_dir/built.json``; return empty string if unavailable."""
    marker = work_dir / "built.json"
    if not marker.is_file():
        return ""
    try:
        data = json.loads(marker.read_text(encoding="utf-8"))
        val = data.get("html")
        return val if isinstance(val, str) else ""
    except (OSError, ValueError, AttributeError):
        return ""


def resolve_work_dir(pdf: Path) -> Path:
    """Resolve the default work directory for ``pdf`` with three-zone awareness and collision disambiguation."""
    parent = pdf.parent if pdf.parent.name else pdf.resolve().parent
    if parent.name.lower() == "pdf":
        work_root = parent.parent / ".work"
    elif (parent / ".work").is_dir():
        work_root = parent / ".work"
    else:
        work_root = parent

    slug = make_slug(pdf.stem, max_len=40)
    cand = work_root / f"{slug}_work"
    if cand.exists():
        recorded = read_source_pdf(cand)
        if recorded and recorded != pdf.name:
            return work_root / f"{slug}-{short_hash(pdf.name)}_work"
    return cand


def _sibling_claimed_htmls(work_resolved: Path) -> set[str]:
    """Return lowercase HTML filenames claimed by sibling ``*_work/built.json`` directories."""
    claimed: set[str] = set()
    work_parent = work_resolved.parent
    if not work_parent.is_dir():
        return claimed
    for sibling in work_parent.iterdir():
        if not sibling.is_dir() or not sibling.name.endswith("_work"):
            continue
        if sibling.resolve() == work_resolved:
            continue
        name = read_built_html_name(sibling)
        if name:
            claimed.add(Path(name).name.lower())
    return claimed


def resolve_default_html(work: Path, title: str) -> Path:
    """Resolve the default ``.annotated.html`` path for ``work`` with three-zone and collision support."""
    work_resolved = work.resolve()
    work_parent = work_resolved.parent
    if work_parent.name == ".work":
        html_dir = work_parent.parent / "html"
    else:
        html_dir = work_parent

    title_slug = make_slug(title, max_len=50)
    cand_name = f"{title_slug}.annotated.html"
    cand = html_dir / cand_name

    if cand.exists():
        claimed = _sibling_claimed_htmls(work_resolved)
        if cand_name.lower() in claimed:
            raw_work_name = work_resolved.name
            stem = raw_work_name[:-5] if raw_work_name.endswith("_work") else raw_work_name
            work_slug = make_slug(stem, max_len=24, fallback=short_hash(raw_work_name))
            alt_name = f"{title_slug}-{work_slug}.annotated.html"
            if alt_name.lower() in claimed:
                alt_name = f"{title_slug}-{short_hash(raw_work_name)}.annotated.html"
            return html_dir / alt_name
    return cand
