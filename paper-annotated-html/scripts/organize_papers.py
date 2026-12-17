#!/usr/bin/env python3
"""Organize a paper library into three isolated zones: pdf/, html/, and .work/.

    python organize_papers.py LIBRARY [--dry-run] [--migrate] [--no-index] [--clean-pages]

Library layout:
    LIBRARY/index.html                  offline bookshelf overview page
    LIBRARY/pdf/<paper>.pdf             source PDFs
    LIBRARY/html/<title>.annotated.html built annotated reading pages
    LIBRARY/.work/<slug>_work/          extraction and annotation caches
    LIBRARY/<loose files>               loose drop-ins; sorted on the next run

A paper counts as finished when build_html.py has completed a full, error-free build:
<slug>_work/built.json exists and references an .annotated.html file present in html/
(or next to the PDF / work directory). Preview builds (--allow-partial or --sections)
do not count.

Options:
    --dry-run       print planned moves / cleanups without modifying files
    --migrate       migrate legacy todo/ and done/<slug>/ layout into pdf/, html/, .work/
    --no-index      skip generating or refreshing LIBRARY/index.html
    --clean-pages   remove pages/*.png render caches for finished papers only
"""
from __future__ import annotations

import argparse
import html as html_mod
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parent / "assets"
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
from _common import make_slug, read_built_html_name, read_source_pdf, short_hash


def esc(s) -> str:
    return html_mod.escape(str(s or ""), quote=True)


def _load_json_dict(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _href_rel(path: Path, lib: Path) -> str:
    """Return a relative URL path from ``lib`` with each segment percent-encoded."""
    rel = path.resolve().relative_to(lib.resolve())
    return "/".join(quote(part, safe="") for part in rel.parts)


def _fmt_size(num_bytes: int) -> str:
    if num_bytes >= 1024 * 1024:
        return f"{num_bytes / (1024 * 1024):.1f} MB"
    if num_bytes >= 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes} B"


def _dedup_paths(paths: list[Path]) -> list[Path]:
    seen: set[Path] = set()
    out: list[Path] = []
    for p in paths:
        rp = p.resolve()
        if rp not in seen:
            seen.add(rp)
            out.append(p)
    return out


def pdf_slug(pdf: Path) -> str:
    return make_slug(pdf.stem, max_len=40)


def find_work(pdf: Path, lib: Path | None = None) -> Path:
    """Locate the work directory for ``pdf``.

    Searches ``lib/.work`` and ``pdf.parent`` first by default ``<slug>_work`` and
    hash-disambiguated ``<slug>-<hash>_work``, then falls back to scanning every
    ``*_work/source.json`` whose ``meta.pdf`` equals ``pdf.name``.
    """
    slug = pdf_slug(pdf)
    hashed = f"{slug}-{short_hash(pdf.name)}_work"
    default_name = f"{slug}_work"

    roots: list[Path] = []
    if lib is not None:
        roots.append(lib / ".work")
    elif pdf.parent.name.lower() == "pdf":
        roots.append(pdf.parent.parent / ".work")
    elif (pdf.parent / ".work").is_dir():
        roots.append(pdf.parent / ".work")
    roots.append(pdf.parent)
    roots = _dedup_paths(roots)

    for root in roots:
        if not root.is_dir():
            continue
        for name in (default_name, hashed):
            cand = root / name
            if not cand.is_dir():
                continue
            recorded = read_source_pdf(cand)
            if not recorded or recorded == pdf.name:
                return cand

    for root in roots:
        if not root.is_dir():
            continue
        for d in sorted(root.glob("*_work")):
            if d.is_dir() and read_source_pdf(d) == pdf.name:
                return d

    fallback_root = (lib / ".work") if lib is not None else roots[0]
    return fallback_root / default_name


def built_html(pdf: Path | None, work: Path, lib: Path | None = None) -> Path | None:
    """Return the built HTML path recorded in ``work/built.json`` if the file exists."""
    name = read_built_html_name(work)
    if not name:
        return None
    fname = Path(name).name
    search_dirs: list[Path] = []
    if lib is not None:
        search_dirs.append(lib / "html")
    if work.parent.name == ".work":
        search_dirs.append(work.parent.parent / "html")
    if pdf is not None:
        search_dirs.append(pdf.parent)
    search_dirs.append(work.parent)
    for d in _dedup_paths(search_dirs):
        cand = d / fname
        if cand.is_file():
            return cand
    return None


def progress(work: Path) -> str:
    if not work.is_dir():
        return "未开始"
    src = work / "source.json"
    if not src.is_file():
        return "已抽取（缺 source.json）"
    try:
        proofread = json.loads(src.read_text(encoding="utf-8")).get("proofread")
    except (OSError, ValueError):
        proofread = False
    if not proofread:
        return "待校对"
    if (work / "built.json").is_file():
        return "已构建，但找不到 HTML"
    annot = work / "annot"
    n = len(list(annot.glob("S*.json"))) if annot.is_dir() else 0
    return f"批注中（已写 {n} 节）"


def move(src: Path, dst_dir: Path, lib: Path, dry: bool, log: list[str], dst_name: str | None = None) -> Path | None:
    name = dst_name or src.name
    dst = dst_dir / name
    if dst.exists():
        log.append(f"  跳过：{dst.relative_to(lib).as_posix()} 已存在")
        return None
    arrow_target = f"{dst_dir.relative_to(lib).as_posix()}/" + (name if dst_name and dst_name != src.name else "")
    log.append(f"  {src.relative_to(lib).as_posix()}  →  {arrow_target}")
    if not dry:
        dst_dir.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))
    return dst


def _sync_built_json_html(work: Path, html_name: str, dry: bool) -> None:
    """Ensure ``work/built.json`` records ``html_name`` when ``built.json`` exists."""
    marker = work / "built.json"
    if not marker.is_file():
        return
    try:
        data = json.loads(marker.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if not isinstance(data, dict):
        return
    if data.get("html") == html_name:
        return
    data["html"] = html_name
    if not dry:
        marker.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _disambiguate_html_name(html_dir: Path, original_name: str, work: Path) -> str:
    """Build a non-colliding ``.annotated.html`` filename in ``html_dir`` for ``work``."""
    suffix = ".annotated.html"
    base = original_name[:-len(suffix)] if original_name.endswith(suffix) else Path(original_name).stem
    wstem = work.name[:-5] if work.name.endswith("_work") else work.name
    ws = make_slug(wstem, max_len=24, fallback=short_hash(work.name))
    cand = f"{base}-{ws}{suffix}"
    if not (html_dir / cand).exists():
        return cand
    return f"{base}-{short_hash(work.name)}{suffix}"


def _migrate_legacy(lib: Path, pdf_dir: Path, html_dir: Path, work_dir: Path, dry: bool, log: list[str]) -> None:
    todo, done = lib / "todo", lib / "done"
    if todo.is_dir():
        log.append("[迁移] todo/")
        for f in sorted(todo.glob("*.pdf")):
            if f.is_file():
                move(f, pdf_dir, lib, dry, log)
        for d in sorted(todo.glob("*_work")):
            if d.is_dir():
                move(d, work_dir, lib, dry, log)
        for f in sorted(todo.glob("*.annotated.html")):
            if f.is_file():
                move(f, html_dir, lib, dry, log)
        if not dry and todo.is_dir() and not any(todo.iterdir()):
            todo.rmdir()

    if done.is_dir():
        log.append("[迁移] done/")
        for f in sorted(done.glob("*.pdf")):
            if f.is_file():
                move(f, pdf_dir, lib, dry, log)
        for f in sorted(done.glob("*.annotated.html")):
            if f.is_file():
                move(f, html_dir, lib, dry, log)
        for sub in sorted(p for p in done.iterdir() if p.is_dir()):
            if sub.name.endswith("_work"):
                move(sub, work_dir, lib, dry, log)
                continue
            for f in sorted(sub.glob("*.pdf")):
                if f.is_file():
                    move(f, pdf_dir, lib, dry, log)
            for d in sorted(sub.glob("*_work")):
                if d.is_dir():
                    move(d, work_dir, lib, dry, log)
            for f in sorted(sub.glob("*.annotated.html")):
                if f.is_file():
                    move(f, html_dir, lib, dry, log)
            if not dry and sub.is_dir() and not any(sub.iterdir()):
                sub.rmdir()
        if not dry and done.is_dir() and not any(done.iterdir()):
            done.rmdir()


def _organize_loose(lib: Path, pdf_dir: Path, html_dir: Path, work_dir: Path, dry: bool, log: list[str]) -> None:
    loose_pdfs = sorted(p for p in lib.glob("*.pdf") if p.is_file())
    loose_works = sorted(p for p in lib.glob("*_work") if p.is_dir())
    loose_htmls = sorted(p for p in lib.glob("*.annotated.html") if p.is_file())

    if not (loose_pdfs or loose_works or loose_htmls):
        return

    log.append("[归拢] 顶层散放文件")
    for pdf in loose_pdfs:
        move(pdf, pdf_dir, lib, dry, log)

    existing_claims: dict[str, Path] = {}
    if work_dir.is_dir():
        for w in sorted(work_dir.glob("*_work")):
            if w.is_dir():
                hname = read_built_html_name(w)
                if hname:
                    existing_claims[Path(hname).name.lower()] = w

    moved_works: list[tuple[Path, str]] = []
    for w in loose_works:
        hname = read_built_html_name(w)
        dst = move(w, work_dir, lib, dry, log)
        if dst is not None and hname:
            moved_works.append((w if dry else dst, Path(hname).name))

    for h in loose_htmls:
        matched_moved = [w for w, recorded in moved_works if recorded.lower() == h.name.lower()]
        dst_candidate = html_dir / h.name
        if dst_candidate.exists() and matched_moved:
            owner = matched_moved[0]
            existing_owner = existing_claims.get(h.name.lower())
            if existing_owner is not None and existing_owner.resolve() != owner.resolve():
                new_name = _disambiguate_html_name(html_dir, h.name, owner)
                moved_dst = move(h, html_dir, lib, dry, log, dst_name=new_name)
                if moved_dst is not None:
                    _sync_built_json_html(owner, moved_dst.name, dry)
                continue
        moved_dst = move(h, html_dir, lib, dry, log)
        if moved_dst is not None:
            for owner in matched_moved:
                _sync_built_json_html(owner, moved_dst.name, dry)

    if work_dir.is_dir():
        for w in sorted(work_dir.glob("*_work")):
            if not w.is_dir():
                continue
            raw_name = read_built_html_name(w)
            if raw_name and raw_name != Path(raw_name).name and (html_dir / Path(raw_name).name).is_file():
                _sync_built_json_html(w, Path(raw_name).name, dry)


def collect_library_entries(
    lib: Path,
) -> tuple[list[tuple[Path | None, Path, Path]], list[tuple[Path, Path]]]:
    """Return ``(finished, pending)`` entries across ``pdf/``, ``.work/``, and ``html/``.

    ``finished`` holds ``(pdf_or_none, work_dir, html_path)`` tuples, including orphan
    completed work directories in ``.work/`` whose ``built.json`` points to an existing
    HTML file in ``html/`` even when no matching PDF is present in ``pdf/``.
    """
    pdf_dir, html_dir, work_dir = lib / "pdf", lib / "html", lib / ".work"
    pdfs = sorted(pdf_dir.glob("*.pdf")) if pdf_dir.is_dir() else []
    finished: list[tuple[Path | None, Path, Path]] = []
    pending: list[tuple[Path, Path]] = []
    matched_works: set[Path] = set()

    for pdf in pdfs:
        work = find_work(pdf, lib)
        html_path = built_html(pdf, work, lib)
        if html_path is not None:
            finished.append((pdf, work, html_path))
            matched_works.add(work.resolve())
        else:
            pending.append((pdf, work))
            if work.is_dir():
                matched_works.add(work.resolve())

    if work_dir.is_dir():
        for w in sorted(work_dir.glob("*_work")):
            if not w.is_dir() or w.resolve() in matched_works:
                continue
            hname = read_built_html_name(w)
            if not hname:
                continue
            cand = html_dir / Path(hname).name
            if cand.is_file():
                finished.append((None, w, cand))
                matched_works.add(w.resolve())

    return finished, pending


def clean_finished_pages(
    finished: list[tuple[Path | None, Path, Path]],
    lib: Path,
    dry: bool,
) -> list[str]:
    """Delete ``pages/*.png`` caches for formally finished work directories only."""
    lines: list[str] = []
    total_files = 0
    total_bytes = 0

    for _pdf, work, html_path in finished:
        if not (work.is_dir() and html_path.is_file()):
            continue
        pages_dir = work / "pages"
        if not pages_dir.is_dir():
            continue
        pngs = sorted(p for p in pages_dir.glob("*.png") if p.is_file())
        if pngs:
            size = sum(p.stat().st_size for p in pngs)
            total_files += len(pngs)
            total_bytes += size
            rel_pages = pages_dir.resolve().relative_to(lib.resolve()).as_posix()
            if dry:
                lines.append(f"  [dry-run] 将清理 {rel_pages}/（{len(pngs)} 张页面图，预计释放 {_fmt_size(size)}）")
            else:
                for p in pngs:
                    p.unlink()
                if not any(pages_dir.iterdir()):
                    pages_dir.rmdir()
                lines.append(f"  已清理 {rel_pages}/（删除 {len(pngs)} 张页面图，释放 {_fmt_size(size)}）")
        elif not dry and not any(pages_dir.iterdir()):
            pages_dir.rmdir()

    if total_files:
        verb = "预计释放" if dry else "共释放"
        lines.append(f"  总计：{total_files} 张页面渲染图，{verb} {_fmt_size(total_bytes)}。")
    else:
        lines.append("  没有可清理的已完成论文页面渲染图。")
    return lines


def generate_index(
    lib: Path,
    finished: list[tuple[Path | None, Path, Path]],
    pending: list[tuple[Path, Path]],
) -> Path:
    """Render and write the offline bookshelf overview page ``lib/index.html``."""
    profiles_doc = _load_json_dict(ASSETS / "profiles.json")
    profiles = profiles_doc.get("profiles") if isinstance(profiles_doc.get("profiles"), dict) else {}

    filter_buttons = ['<button type="button" data-profile="all" aria-pressed="true">全部</button>']
    for key, info in profiles.items():
        name = info.get("name", key) if isinstance(info, dict) else key
        filter_buttons.append(
            f'<button type="button" data-profile="{esc(key)}" aria-pressed="false">{esc(name)}</button>'
        )

    total_count = len(finished) + len(pending)
    stats_html = (
        f'<div class="stat"><div class="num">{total_count}</div><div class="lbl">文献总数</div></div>'
        f'<div class="stat"><div class="num">{len(finished)}</div><div class="lbl">已完成精读</div></div>'
        f'<div class="stat"><div class="num">{len(pending)}</div><div class="lbl">待处理文献</div></div>'
    )

    card_blocks: list[str] = []
    for pdf, work, html_path in finished:
        src = _load_json_dict(work / "source.json")
        smeta = src.get("meta") if isinstance(src.get("meta"), dict) else {}
        meta = _load_json_dict(work / "annot" / "meta.json")
        ov = meta.get("overview") if isinstance(meta.get("overview"), dict) else {}

        prof_key = meta.get("profile") if isinstance(meta.get("profile"), str) else ""
        prof_info = profiles.get(prof_key) if isinstance(profiles.get(prof_key), dict) else {}
        prof_name = prof_info.get("name") or (prof_key or "未分类")
        prof_cls = f"profile-{prof_key}" if prof_key in profiles else "profile-other"

        title_en = str(smeta.get("title") or (pdf.stem if pdf else work.name))
        title_zh = str(meta.get("title_zh") or "")
        course = str(meta.get("course") or "")
        authors = str(meta.get("authors") or smeta.get("authors") or "")
        venue = str(meta.get("venue") or smeta.get("venue") or "")
        year = str(meta.get("year") or smeta.get("year") or "")

        stats = src.get("stats") if isinstance(src.get("stats"), dict) else {}
        sections = src.get("sections") if isinstance(src.get("sections"), list) else []
        n_paras = stats.get("paragraphs")
        if not isinstance(n_paras, int):
            n_paras = sum(
                1 for s in sections if isinstance(s, dict)
                for it in (s.get("items") or []) if isinstance(it, dict) and it.get("kind") == "para"
            )
        n_figs = stats.get("figures")
        if not isinstance(n_figs, int):
            n_figs = sum(
                1 for s in sections if isinstance(s, dict)
                for it in (s.get("items") or []) if isinstance(it, dict) and it.get("kind") in ("figure", "table")
            )

        meta_parts = [p for p in (authors, venue, year) if p]
        length_parts = []
        if n_paras:
            length_parts.append(f"{n_paras} 段")
        if n_figs:
            length_parts.append(f"{n_figs} 图表")
        if length_parts:
            meta_parts.append(" / ".join(length_parts))
        byline = " · ".join(meta_parts)

        thesis_obj = ov.get("thesis") if isinstance(ov.get("thesis"), dict) else {}
        thesis_zh = str(thesis_obj.get("zh") or "")
        thesis_en = str(thesis_obj.get("en") or "")
        thesis_text = thesis_zh or thesis_en

        strong_obj = ov.get("strongest") if isinstance(ov.get("strongest"), dict) else {}
        weak_obj = ov.get("weakest") if isinstance(ov.get("weakest"), dict) else {}
        strong_text = str(strong_obj.get("text") or "")
        weak_text = str(weak_obj.get("text") or "")

        gloss_tokens: list[str] = []
        for g in (meta.get("glossary") or []):
            if isinstance(g, dict):
                for k in ("term", "zh", "def"):
                    if g.get(k):
                        gloss_tokens.append(str(g[k]))
                for al in (g.get("aliases") or []):
                    if al:
                        gloss_tokens.append(str(al))

        search_tokens = [
            title_en, title_zh, authors, venue, year, course,
            thesis_zh, thesis_en, strong_text, weak_text, prof_name,
            pdf.name if pdf else "", html_path.name, *gloss_tokens,
        ]
        search_blob = " ".join(t for t in search_tokens if t).lower()

        badges = [f'<span class="badge {esc(prof_cls)}">{esc(prof_name)}</span>']
        if course:
            badges.append(f'<span class="badge course">{esc(course)}</span>')

        parts = [
            f'<article class="paper-card" data-profile="{esc(prof_key)}" data-search="{esc(search_blob)}">',
            f'  <div class="card-badges">{"".join(badges)}</div>',
            f'  <h3 class="card-title-en">{esc(title_en)}</h3>',
        ]
        if title_zh:
            parts.append(f'  <div class="card-title-zh">{esc(title_zh)}</div>')
        if byline:
            parts.append(f'  <div class="card-meta">{esc(byline)}</div>')
        if thesis_text:
            parts.append(
                '  <div class="thesis-box">'
                '<div class="thesis-label">一句话核心主张</div>'
                f'<div>{esc(thesis_text)}</div></div>'
            )
        if strong_text or weak_text:
            v_items = []
            if strong_text:
                v_items.append(
                    '<div class="v-item v-strong"><div class="v-head">▲ 论证最强处</div>'
                    f'<div>{esc(strong_text)}</div></div>'
                )
            if weak_text:
                v_items.append(
                    '<div class="v-item v-weak"><div class="v-head">▼ 论证最弱处</div>'
                    f'<div>{esc(weak_text)}</div></div>'
                )
            parts.append(
                '  <details class="versus-box"><summary>展开查看论证最强处与最弱处</summary>'
                f'<div class="versus-body">{"".join(v_items)}</div></details>'
            )

        actions = [
            f'<a class="btn primary" href="{esc(_href_rel(html_path, lib))}">打开双栏精读网页</a>'
        ]
        if pdf is not None and pdf.is_file():
            actions.append(
                f'<a class="btn secondary" href="{esc(_href_rel(pdf, lib))}">查看原版 PDF</a>'
            )
        parts.append(f'  <div class="card-actions">{"".join(actions)}</div>')
        parts.append("</article>")
        card_blocks.append("\n".join(parts))

    finished_cards_html = "\n".join(card_blocks) if card_blocks else '<p class="empty-hint">暂无已完成精读的论文。</p>'

    pending_blocks: list[str] = []
    for pdf, work in pending:
        prog = progress(work)
        src = _load_json_dict(work / "source.json")
        smeta = src.get("meta") if isinstance(src.get("meta"), dict) else {}
        title_en = str(smeta.get("title") or "")
        search_blob = " ".join(t for t in (pdf.name, title_en, prog) if t).lower()
        pending_blocks.append(
            f'<li class="pending-item" data-search="{esc(search_blob)}">'
            f'  <div class="pending-info">'
            f'    <span class="pending-name">{esc(pdf.name)}</span>'
            f'    <span class="status-pill">{esc(prog)}</span>'
            f'  </div>'
            f'  <a class="btn secondary" href="{esc(_href_rel(pdf, lib))}">查看原版 PDF</a>'
            f'</li>'
        )
    pending_list_html = "\n".join(pending_blocks) if pending_blocks else '<li class="empty-hint">暂无待处理文献。</li>'

    lib_name = lib.name or "文献库"
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    tpl = (ASSETS / "library_template.html").read_text(encoding="utf-8")
    page = (
        tpl.replace("%%DOC_TITLE%%", esc(f"{lib_name} · 论文精读书架"))
        .replace("%%LIB_NAME%%", esc(lib_name))
        .replace("%%STATS%%", stats_html)
        .replace("%%PROFILE_FILTERS%%", "".join(filter_buttons))
        .replace("%%FINISHED_COUNT%%", str(len(finished)))
        .replace("%%PENDING_COUNT%%", str(len(pending)))
        .replace("%%GENERATED_AT%%", esc(generated_at))
        .replace("%%FINISHED_CARDS%%", finished_cards_html)
        .replace("%%PENDING_LIST%%", pending_list_html)
    )
    out = lib / "index.html"
    out.write_text(page, encoding="utf-8")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("library", type=Path)
    ap.add_argument("--dry-run", action="store_true", help="only print what would move or clean")
    ap.add_argument("--migrate", action="store_true", help="migrate legacy todo/ and done/ layout into pdf/, html/, .work/")
    ap.add_argument("--no-index", action="store_true", help="do not generate or refresh LIBRARY/index.html")
    ap.add_argument("--clean-pages", action="store_true", help="remove pages/*.png render caches for finished papers only")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    lib = a.library.resolve()
    pdf_dir, html_dir, work_dir = lib / "pdf", lib / "html", lib / ".work"
    if not a.dry_run:
        pdf_dir.mkdir(parents=True, exist_ok=True)
        html_dir.mkdir(parents=True, exist_ok=True)
        work_dir.mkdir(parents=True, exist_ok=True)

    log: list[str] = []
    if a.migrate:
        _migrate_legacy(lib, pdf_dir, html_dir, work_dir, a.dry_run, log)
    _organize_loose(lib, pdf_dir, html_dir, work_dir, a.dry_run, log)

    for line in log:
        print(line)
    if not log:
        print("没有需要移动的论文。")
    if not a.migrate and ((lib / "todo").is_dir() or (lib / "done").is_dir()):
        print("提示：检测到旧版 todo/ 或 done/ 目录，可加 --migrate 迁移至 pdf/、html/、.work/。")

    finished, pending = collect_library_entries(lib)

    if a.clean_pages:
        print("\n[清理] 已完成论文页面渲染图（pages/*.png）")
        for line in clean_finished_pages(finished, lib, a.dry_run):
            print(line)

    print("\n== 已完成（html/）==")
    for pdf, work, html_path in finished:
        try:
            rel_html = html_path.resolve().relative_to(lib).as_posix()
        except ValueError:
            rel_html = f"html/{html_path.name}"
        label = pdf.name if pdf is not None else f"({work.name}，无原版 PDF)"
        print(f"  {label}  →  {rel_html}")
    if a.dry_run:
        print("  （--dry-run：上面将移入的论文未计入）")

    print("\n== 未完成（pdf/）==")
    for pdf, work in pending:
        print(f"  {pdf.name}   {progress(work)}")
    if a.dry_run:
        print("  （--dry-run：上面将移入的论文未计入）")

    print(f"\n完成 {len(finished)} 篇，未完成 {len(pending)} 篇")

    if not a.dry_run and not a.no_index:
        idx = generate_index(lib, finished, pending)
        print(f"已生成离线书架索引：{idx.name}")


if __name__ == "__main__":
    main()
