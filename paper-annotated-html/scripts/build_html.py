#!/usr/bin/env python3
"""Build the annotated two-column HTML from a work directory.

    python build_html.py WORK_DIR [--out paper.html] [--allow-partial] [--sections S0,S1,S3-S5] [--check]
    python build_html.py WORK_DIR --notes-only [--out paper.notes.html]
    python build_html.py WORK_DIR --status          progress per batch + the next action
    python build_html.py WORK_DIR --outline         full-paper outline (headings, first sentences, captions, equations)
    python build_html.py WORK_DIR --dump S4-S6      proofread text of these sections, with item ids
    python build_html.py WORK_DIR --dump S8.P1-S8.P30   ... or of a run of items inside one big section
    python build_html.py WORK_DIR --merge-annot S8 patch.json   incrementally merge items into annot/S8.json ("-" = stdin)

Inputs (all inside WORK_DIR):
    source.json          proofread source text (from extract_pdf.py, then corrected)
    figures/*.png        figure / table crops referenced by source.json
    annot/meta.json      profile, Chinese title, course, glossary, overview
    annot/S<n>.json      one file per section: highlights, translation and note per item
    annot/widgets.json   optional interactive widgets manifest (files in annot/widgets/)

--check          validate only, write nothing
--cdn            load KaTeX from the CDN instead of inlining it (smaller file, needs a network to show maths)
--allow-partial  items without annotation render as English + a "pending" card (for previews)
--sections       render/check only these sections or items: ids or ranges in document order,
                 e.g. S0-S2, S8.P1-S8.P30, S3,S5.P2-S6 (a section id at a range end reaches its last item)
Exit code 1 when validation finds errors (see references/data-format.md for the format).
"""
from __future__ import annotations

import argparse
import base64
import html
import io
import json
import re
import statistics
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
from _common import resolve_default_html

ASSETS = HERE.parent / "assets"
MISSING = "⟨?⟩"
MISSING_RE = re.compile(r"⟨\?[^⟩]*⟩")   # ⟨?⟩, or ⟨?FONT:code⟩ as written by extract_pdf.py
CJK = re.compile(r"[㐀-鿿]")
HANGUL = re.compile(r"[\uac00-\ud7a3]")
EN_WORD = re.compile(r"[A-Za-z]+(?:[-'][A-Za-z]+)*")
CAP_PREFIX = re.compile(r"^((?:Fig\.|Figure|Fig|TABLE|Table|Scheme|Chart|图|表)\s*(?:[0-9]+|[IVXL]+)\s*[.:|]?)\s*", re.I)
SEC_NUM = re.compile(r"^((?:[IVXL]+|[0-9]+(?:\.[0-9]+)*|[A-Z])\.?)\s+")


def detect_source_lang(src: dict, meta: dict | None = None) -> str:
    """Resolve the source paper language: explicit meta.source_lang first, else auto-detect from body paragraphs."""
    if isinstance(meta, dict):
        explicit = str(meta.get("source_lang") or "").strip().lower()
        if explicit:
            return explicit
    para_text = "".join(
        str(it.get("text", "") or "")
        for s in (src.get("sections") or [])
        if isinstance(s, dict)
        for it in (s.get("items") or [])
        if isinstance(it, dict) and it.get("kind") == "para"
    )
    non_ws = re.sub(r"\s+", "", para_text)
    if not non_ws:
        return "en"
    total = len(non_ws)
    if len(CJK.findall(non_ws)) / total >= 0.30:
        return "zh"
    if len(HANGUL.findall(non_ws)) / total >= 0.30:
        return "ko"
    return "en"


def _term_boundary_pattern(term: str) -> str:
    """Apply ASCII alphanumeric word boundaries only on edges that start/end with ASCII alphanumerics."""
    left = r"(?<![A-Za-z0-9])" if term and term[0].isascii() and term[0].isalnum() else ""
    right = r"(?![A-Za-z0-9])" if term and term[-1].isascii() and term[-1].isalnum() else ""
    return left + re.escape(term) + right


def esc(s) -> str:
    return html.escape(str(s or ""), quote=True)


# ------------------------------------------------------------------ loading
def load_json(p: Path, errors: list, required=True):
    if not p.exists():
        if required:
            errors.append(f"missing file: {p}")
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        errors.append(f"{p.name}: invalid JSON at line {e.lineno} col {e.colno}: {e.msg}")
        return None


def select(sections, spec: str | None):
    """Pick sections and items by a spec such as "S0-S2", "S8.P1-S8.P30" or "S3,S5.P2-S6".

    Parts are comma-separated: a section id, an item id, or a range a-b in document order.
    A section id at the end of a range reaches to that section's last item.
    Returns (picked, bad): picked is a list of section dicts whose "items" are cut down to the
    selection (copies; the originals are untouched), bad lists the parts that name no id."""
    if not spec:
        return sections, []
    flat, sec_pos, where = [], [], {}
    for si, s in enumerate(sections):
        sec_pos.append(len(flat))
        where.setdefault(s["id"], ("sec", len(flat), si))
        flat.append((si, -1))
        for ii, it in enumerate(s["items"]):
            if it.get("id"):
                where.setdefault(it["id"], ("item", len(flat), si))
            flat.append((si, ii))

    def sec_end(si):
        return (sec_pos[si + 1] if si + 1 < len(sec_pos) else len(flat)) - 1

    chosen, bad = set(), []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        a, _, b = part.partition("-")
        a, b = a.strip(), (b.strip() or a.strip())
        if a not in where or b not in where:
            bad.append(part)
            continue
        start = where[a][1]
        end = sec_end(where[b][2]) if where[b][0] == "sec" else where[b][1]
        if start > end:
            bad.append(part)
            continue
        chosen.update(flat[start:end + 1])
    picked = []
    for si, s in enumerate(sections):
        if (si, -1) in chosen or any(c[0] == si for c in chosen):
            items = [it for ii, it in enumerate(s["items"]) if (si, ii) in chosen]
            picked.append(s if len(items) == len(s["items"]) else dict(s, items=items))
    return picked, bad


# ------------------------------------------------------------------ highlights
_NORM = {"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-", "‐": "-", " ": " "}


def _normalise(s: str):
    """Collapse whitespace and unify quotes/dashes; return text + map back to original indices."""
    out, idx = [], []
    prev_space = False
    for i, ch in enumerate(s):
        ch = _NORM.get(ch, ch)
        if ch.isspace():
            if prev_space:
                continue
            ch, prev_space = " ", True
        else:
            prev_space = False
        out.append(ch.lower())
        idx.append(i)
    return "".join(out), idx


def find_spans(text: str, hls, where: str, errors: list):
    """[[phrase, color, (optional) tip], ...] -> sorted non-overlapping (start, end, color, phrase)."""
    spans = []
    norm, idx = _normalise(text)

    def free(a, b):
        return all(b <= s or a >= e for s, e, *_ in spans)

    for h in hls:
        if not isinstance(h, list) or len(h) < 2:
            errors.append(f"{where}: highlight must be [phrase, color]: {h!r}")
            continue
        phrase, color = h[0], h[1]
        found = None
        start = 0
        while True:  # exact match first
            i = text.find(phrase, start)
            if i < 0:
                break
            if free(i, i + len(phrase)):
                found = (i, i + len(phrase))
                break
            start = i + 1
        if not found:
            pn, _ = _normalise(phrase)
            pn = pn.strip()
            start = 0
            while pn:
                i = norm.find(pn, start)
                if i < 0:
                    break
                a, b = idx[i], idx[i + len(pn) - 1] + 1
                if free(a, b):
                    found = (a, b)
                    break
                start = i + 1
        if not found:
            errors.append(f"{where}: highlight not found verbatim in the English text: {phrase!r}")
            continue
        spans.append((found[0], found[1], color, phrase))
    return sorted(spans)


def glossary_tip(phrase: str, tips: dict):
    """Exact glossary term first, else the longest term/alias occurring in the phrase (whole-word on ASCII edges)."""
    p = phrase.lower().strip()
    if p in tips:
        return tips[p]
    for term in sorted(tips, key=len, reverse=True):
        if re.search(_term_boundary_pattern(term), p, re.I):
            return tips[term]
    return None


def render_en(text: str, spans, tips: dict, runin: int = 0) -> str:
    """runin > 0 bolds text[:runin] (a run-in heading); a highlight crossing that boundary ends the bold early."""
    k = runin
    for a, b, *_ in spans:
        if a < k < b:
            k = a
    out = ['<b class="runin">'] if k > 0 else []
    open_b = k > 0

    def plain(x, y):
        nonlocal open_b
        if open_b and x <= k <= y:
            open_b = False
            return esc(text[x:k]) + "</b>" + esc(text[k:y])
        return esc(text[x:y])

    pos = 0
    for a, b, color, phrase in spans:
        out.append(plain(pos, a))
        tip = glossary_tip(phrase, tips) if color == "red" else None
        attrs = f' data-tip="{esc(tip)}" tabindex="0"' if tip else ""
        out.append(f'<mark class="hl {esc(color)}"{attrs}>{esc(text[a:b])}</mark>')
        pos = b
    out.append(plain(pos, len(text)))
    return "".join(out)


# ------------------------------------------------------------------ images
def embed_image(path: Path, warnings: list) -> str:
    data = path.read_bytes()
    mime = "image/png"
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(data))
        im.load()
        if im.width > 1500:
            im = im.resize((1500, round(im.height * 1500 / im.width)), Image.LANCZOS)
        buf = io.BytesIO()
        if im.convert("RGB").getcolors(maxcolors=6000) is None:  # photo-like -> JPEG
            im.convert("RGB").save(buf, "JPEG", quality=84, optimize=True)
            mime = "image/jpeg"
        else:
            im.save(buf, "PNG", optimize=True)
        if len(buf.getvalue()) < len(data):
            data = buf.getvalue()
        else:
            mime = "image/png"
    except ImportError:
        pass
    except Exception as e:  # keep the original bytes
        warnings.append(f"{path.name}: could not optimise image ({e})")
    return f"data:{mime};base64," + base64.b64encode(data).decode()


# ------------------------------------------------------------------ maths
KATEX_DIR = ASSETS / "katex"
KATEX_CDN = "https://cdnjs.cloudflare.com/ajax/libs/KaTeX/0.16.9"
FONT_SRC = re.compile(r'src:url\(fonts/([^)]+?\.woff2)\) format\("woff2"\)(?:,url\([^)]*\) format\("[^"]*"\))*')


def katex_assets(has_math: bool, cdn: bool, warnings: list):
    """(head html, body html) that load KaTeX. Inlined with its fonts unless cdn, so maths renders offline."""
    if not has_math:
        return "", ""
    files = [KATEX_DIR / "katex.min.css", KATEX_DIR / "katex.min.js", KATEX_DIR / "contrib" / "auto-render.min.js"]
    if not cdn and not all(f.exists() for f in files):
        warnings.append(f"KaTeX files not found in {KATEX_DIR} - loading maths from the CDN (needs a network)")
        cdn = True
    if cdn:
        return (f'<link rel="stylesheet" href="{KATEX_CDN}/katex.min.css">',
                f'<script defer src="{KATEX_CDN}/katex.min.js"></script>\n'
                f'<script defer src="{KATEX_CDN}/contrib/auto-render.min.js"></script>')

    def font(m):
        p = KATEX_DIR / "fonts" / m.group(1)
        if not p.exists():
            return m.group(0)
        return f'src:url(data:font/woff2;base64,{base64.b64encode(p.read_bytes()).decode()}) format("woff2")'

    css = FONT_SRC.sub(font, files[0].read_text(encoding="utf-8"))
    js = [f.read_text(encoding="utf-8").replace("</script", "<\\/script") for f in files[1:]]
    return f"<style>{css}</style>", "".join(f"<script>{x}</script>\n" for x in js).rstrip("\n")


# ------------------------------------------------------------------ validation helpers
RESIDUE_SKIP = re.compile(r"（[^）]*）|\([^)]*\)|“[^”]*”|\"[^\"]*\"|‘[^’]*’|「[^」]*」|《[^》]*》|\\\(.*?\\\)|\[[^\]]*\]")
RESIDUE_WORD = re.compile(r"(?<![A-Za-z0-9\-_/.])[a-z]{3,}(?![A-Za-z0-9\-_/])")
RESIDUE_OK = {"etc", "via", "http", "https", "www", "com", "org", "pdf", "html"}
RESIDUE_FIX = ("translate them; English words discussed as words (corpus items, keywords) go in quotes “faith”; "
               "a term that must stay goes in （） after the Chinese or into the glossary")
ZH_NUMBERED = re.compile(r"^\s*(?:[一二三四五六七八九十]+[、.．]|第[一二三四五六七八九十百0-9]+[章节部分篇]|"
                         r"(?:[IVXL]+|[0-9]+(?:\.[0-9]+)*)(?:[.、．]|\s))")

FW_TRANS = str.maketrans("０１２３４５６７８９．％－−–—", "0123456789.%----")
THOUSAND_RE = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")
BRACKET_CITE_RE = re.compile(r"\[[1-9]\d*(?:\s*(?:,|[-–—])\s*(?:§\s*)?[1-9]\d*(?:\.\d+)?)*\]")
ZH_BRACKET_RANGE_RE = re.compile(r"\[([1-9]\d*)\]\s*-\s*\[([1-9]\d*)\]|\[([1-9]\d*)\s*-\s*([1-9]\d*)\]")
LEADING_ZERO_INT_RE = re.compile(r"^0\d+$")
MATH_SYM_RE = re.compile(r"[∂∑∏∫√∇∞∀∃∈∉⊂⊆∪∩≈≠≤≥≪≫∼∝±×÷·¯ˆ˙˜α-ωΑ-Ωϑφψ]")
GARBLE_NUM_PREFIX_RE = re.compile(r"[A-Za-zα-ωΑ-Ω∂∑∏∫√][-=+]{2}$")
EN_NUM_RE = re.compile(
    r"(?<![A-Za-z0-9_.])"
    r"(?:\d+(?:\.\d+)?(?:[eE][+-]?\d+|\s*[×xX]\s*10\^?\{?[+-]?\d+\}?)|(?:\d+(?:\.\d+)?|\.\d+))%?"
    r"(?![A-Za-z0-9_]|\.\d)"
)
CN_DIGITS = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "兩": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
CN_NUM_RE = re.compile(r"[零〇一二两兩三四五六七八九十百千]+(?:点[零〇一二三四五六七八九]+)?")
CN_PERCENT_RE = re.compile(r"百分之([零〇一二两兩三四五六七八九十百千点]+)")
ZH_SCI_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:\\times|×|x)\s*10\^\{?([+-]?\d+)\}?")

_PROCEDURAL_PP = (
    "generated|computed|calculated|obtained|used|applied|adopted|implemented|realised|realized|"
    "performed|approximated|extended|expressed|written|rewritten|defined|chosen|selected|"
    "described|derived|combined|replaced|constructed|designed|evaluated|formulated|"
    "modeled|modelled|represented|simplified|solved|specified|substituted|transformed|"
    "employed|structured|established|expanded"
)
NON_HEDGE_MODAL_RE = re.compile(
    rf"\bwe\s+may\b|\bas\s+may\s+be\b|\bthere\s+may\s+be\b|"
    rf"\b(?:may|could)(?:\s*,\s*[^,]{{1,24}},\s*|\s+(?:(?:also|then|not|only|easily|directly|further|simply|conveniently|readily|even|still|now)\s+)*)"
    rf"be\s+(?:[a-z]+ly\s+)?(?:{_PROCEDURAL_PP})\b",
    re.I,
)
HEDGE_EN_CS = re.compile(r"\bmay\b")
HEDGE_EN_CI = re.compile(
    r"\b(?:might|could|suggests?|suggested|suggesting|appears?\s+to|appeared\s+to|"
    r"preliminary|likely|unlikely|perhaps|possibly|probably|seems?|seemed|presumably|tentatively|potentially)\b",
    re.I,
)
HEDGE_ZH = re.compile(
    r"可能|或许|也许|似乎|看来|显得|好像|初步|大概|大致|未必|不一定|有望|推测|预计|倾向|潜在|表明|提示|暗示|原则上|本可"
)

CLICHE_PHRASES = (
    "逻辑清晰", "论证有力", "论证充分", "数据充分", "结构完整",
    "具有重要意义", "具有重要的意义", "条理清晰", "层次分明", "内容详实",
    "内容充实", "分析深入", "分析透彻", "说服力强", "很有说服力",
    "令人信服", "表达清晰", "语言精炼", "简洁明了", "论述充分",
)

NOTE_REF_MATH_RE = re.compile(r"\\\(.*?\\\)|\\\[.*?\\\]")
NOTE_REF_RE = re.compile(r"(?<![A-Za-z0-9_])(S\d+[a-z]?\.[PEKF]\d+[a-z]?|F\d+[a-z]?)(?![A-Za-z0-9_])")
F_SCORE_FOLLOW = re.compile(r"^\s*(?:-?\s*score|分数|值|指标)", re.I)

WIDGET_EXT_URL_RE = re.compile(r"https?://(?!(?:www\.)?w3\.org/)[^\s\"'<>)]+", re.I)
WIDGET_DOM_ID_RE = re.compile(r"""\bid\s*=\s*(?:"([^"]+)"|'([^']+)')""")
TEMPLATE_RESERVED_IDS = frozenset({
    "overview", "filter-gap", "filter-stage", "filter-empty", "reset-filters",
    "toggle-dark", "lightbox", "lightbox-img", "lightbox-cap", "lightbox-close",
    "widget-nav-btn", "widget-menu",
})

_ABBREV_END = re.compile(r"(?:\b(?:Fig|Figs|Eq|Eqs|Sec|Secs|Ref|Refs|No|Dr|Mr|Ms|Prof|vs|al|e\.g|i\.e|etc)|[A-Z])\.$")


def _cn_to_num(s: str) -> str | None:
    if "点" in s:
        ip, fp = s.split("点", 1)
        iv = _cn_to_num(ip) if ip else "0"
        if iv is None:
            return None
        fd = "".join(str(CN_DIGITS[c]) for c in fp if c in CN_DIGITS)
        return f"{iv}.{fd}" if fd else iv
    total, cur, unit_seen = 0, 0, False
    for ch in s:
        if ch in CN_DIGITS:
            cur = CN_DIGITS[ch]
        elif ch == "十":
            unit_seen = True
            total += (cur if cur else 1) * 10
            cur = 0
        elif ch == "百":
            unit_seen = True
            total += (cur if cur else 1) * 100
            cur = 0
        elif ch == "千":
            unit_seen = True
            total += (cur if cur else 1) * 1000
            cur = 0
    total += cur
    if not unit_seen and len(s) > 1:
        return "".join(str(CN_DIGITS[c]) for c in s if c in CN_DIGITS)
    return str(total)


def _norm_num_text(text: str) -> str:
    return THOUSAND_RE.sub("", text.translate(FW_TRANS))


def _canonical_num(tok: str) -> str:
    s = tok.replace(" ", "").lower()
    m = re.match(r"^(\d+(?:\.\d+)?)(?:×|x)10\^?\{?([+-]?\d+)\}?$", s)
    if m:
        return f"{m.group(1)}e{int(m.group(2))}"
    m = re.match(r"^(\d+(?:\.\d+)?)e([+-]?\d+)$", s)
    if m:
        return f"{m.group(1)}e{int(m.group(2))}"
    if s.startswith("."):
        s = "0" + s
    return s


def find_en_hedges(en: str) -> list[str]:
    """Return English epistemic hedging words, excluding procedural 'we may', 'as may be', and 'may/could be <procedural verb>'."""
    cleaned = NON_HEDGE_MODAL_RE.sub(" ", en)
    return HEDGE_EN_CS.findall(cleaned) + HEDGE_EN_CI.findall(cleaned)


def missing_numbers(en: str, zh: str) -> list[str]:
    """Return numeric tokens present in ``en`` that cannot be found in ``zh`` after normalisation."""
    math_syms = MATH_SYM_RE.findall(en)
    if len(math_syms) >= 8 and len(math_syms) / max(1, len(en)) >= 0.04:
        return []
    en_norm = BRACKET_CITE_RE.sub(" ", _norm_num_text(en))
    zh_norm = _norm_num_text(zh).replace(r"\%", "%")
    zh_nums: set[str] = set()
    for m in re.finditer(r"(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?%?", zh_norm):
        tok = _canonical_num(m.group(0))
        zh_nums.add(tok)
        zh_nums.add(tok.rstrip("%"))
    for m in ZH_BRACKET_RANGE_RE.finditer(zh_norm):
        a, b = int(m.group(1) or m.group(3)), int(m.group(2) or m.group(4))
        if a < b and b - a <= 50:
            for k in range(a, b + 1):
                zh_nums.add(str(k))
    for m in ZH_SCI_RE.finditer(zh_norm):
        zh_nums.add(f"{m.group(1)}e{int(m.group(2))}")
        zh_nums.add(m.group(1))
    for m in CN_NUM_RE.finditer(zh_norm):
        val = _cn_to_num(m.group(0))
        if val is not None:
            zh_nums.add(val)
    for m in CN_PERCENT_RE.finditer(zh_norm):
        val = _cn_to_num(m.group(1))
        if val is not None:
            zh_nums.add(val + "%")
            zh_nums.add(val)

    has_pct_zh = ("%" in zh) or ("％" in zh) or ("百分" in zh)
    missing: list[str] = []
    seen: set[str] = set()
    for m in EN_NUM_RE.finditer(en_norm):
        raw = m.group(0)
        if LEADING_ZERO_INT_RE.match(raw):
            continue
        prefix = en_norm[max(0, m.start() - 4):m.start()]
        if GARBLE_NUM_PREFIX_RE.search(prefix):
            continue
        cn = _canonical_num(raw)
        if cn in zh_nums:
            continue
        if cn.endswith("%") and cn[:-1] in zh_nums and has_pct_zh:
            continue
        if raw not in seen:
            seen.add(raw)
            missing.append(raw)
    return missing


def _is_glossary_acronym(t: str) -> bool:
    return " " not in t and sum(1 for c in t if c.isupper()) >= 2 and re.fullmatch(r"[A-Za-z0-9\-/]+", t) is not None


def _is_math_symbol_alias(t: str) -> bool:
    return bool(re.search(r"[α-ωΑ-Ω_\\^()]", t))


def _prepare_glossary_checks(glossary: list) -> list[dict]:
    entries = []
    for g in glossary or []:
        zh_raw = str(g.get("zh") or "").strip()
        if not zh_raw:
            continue
        zh_opts = {zh_raw.replace(" ", "")}
        stripped = re.sub(r"[（(][^）)]*[）)]", "", zh_raw).strip()
        if stripped:
            zh_opts.add(stripped.replace(" ", ""))
            for part in re.split(r"[/、；;]", stripped):
                part = part.strip().replace(" ", "")
                if len(part) >= 2:
                    zh_opts.add(part)
        raw_terms = [t.strip() for t in [g.get("term", "")] + list(g.get("aliases") or []) if t and t.strip()]
        match_patterns = []
        for t in raw_terms:
            if _is_glossary_acronym(t):
                zh_opts.add(t)
                if t.lower().endswith("-like"):
                    zh_opts.add(t[:-5])
            if not _is_math_symbol_alias(t):
                flags = 0 if (t.isupper() and len(t) <= 5) else re.I
                match_patterns.append(re.compile(_term_boundary_pattern(t), flags))
        if match_patterns:
            entries.append({"term": g.get("term", ""), "zh": zh_raw, "patterns": match_patterns,
                            "zh_opts": zh_opts, "misses": []})
    return entries


def residue_words(zh: str, allow: set) -> list:
    """Lowercase English words left in a translation, outside brackets, quotes, citations and inline maths."""
    bare = RESIDUE_SKIP.sub(" ", zh)
    return sorted({w for w in RESIDUE_WORD.findall(bare) if w not in allow and w not in RESIDUE_OK})


def check_zh(zh: str, en: str, where: str, errors: list, warnings: list, allow: set = frozenset(),
             source_lang: str = "en"):
    if source_lang == "zh":
        return
    if not zh or not zh.strip():
        errors.append(f"{where}: missing Chinese translation (zh)")
        return
    if re.search(r"<[a-zA-Z/]|\*\*|^#", zh):
        errors.append(f"{where}: zh must be plain text (no HTML/Markdown)")
    m = MISSING_RE.search(zh)
    if m:
        errors.append(f"{where}: zh still contains {m.group()}")
    if source_lang == "en":
        en_toks = EN_WORD.findall(en)
        words = len(en_toks)
        zh_math = " ".join(m.group(0) for m in NOTE_REF_MATH_RE.finditer(zh))
        if zh_math:
            zh_math_clean = re.sub(r"\\[A-Za-z]+", " ", zh_math)
            zh_math_toks = EN_WORD.findall(zh_math_clean)
            matched_math = sum((Counter(en_toks) & Counter(zh_math_toks)).values())
            words = max(0, words - matched_math)
        han = len(CJK.findall(zh))
        if words >= 25:
            ratio = han / words
            if ratio < 0.9:
                warnings.append(f"{where}: translation looks short ({han} 汉字 for {words} English words) - something omitted?")
            elif ratio > 3.2:
                warnings.append(f"{where}: translation looks long ({han} 汉字 for {words} English words) - padded?")
    if re.search(r"(?:\b[A-Za-z]{2,}\b[ ,;]+){9,}", zh):
        warnings.append(f"{where}: zh contains a long untranslated English run")
    stray = residue_words(zh, allow)
    if stray:
        warnings.append(f"{where}: zh keeps English words untranslated ({', '.join(stray[:8])}) - {RESIDUE_FIX}")
    miss_nums = missing_numbers(en, zh)
    if miss_nums:
        warnings.append(f"{where}: translation misses number(s) from source ({', '.join(miss_nums[:8])}) - keep all values and percentages")
    if source_lang == "en":
        en_hedges = find_en_hedges(en)
        if en_hedges and not HEDGE_ZH.search(zh):
            uniq_h = sorted({h.lower() for h in en_hedges})
            warnings.append(f"{where}: English uses hedging ({', '.join(uniq_h[:5])}) but zh has no hedging expression - preserve the author's certainty")


def glyph_fix(marker: str) -> str:
    key = marker[2:-1]
    if key:
        return (f"look it up on the page image, then fix every one at once: "
                f"python extract_pdf.py fix-glyph WORK_DIR {key} <char>")
    return "fix it from the page image"


def check_note(note, where, stages, errors, warnings, valid_ids=None):
    if not isinstance(note, dict):
        errors.append(f"{where}: note missing")
        return
    for k in ("func", "role"):
        if not str(note.get(k, "")).strip():
            errors.append(f"{where}: note.{k} is empty")
    if not (str(note.get("craft", "")).strip() or str(note.get("gap", "")).strip()):
        errors.append(f"{where}: note needs craft (技巧) and/or gap (漏洞)")
    if note.get("stage") not in stages:
        errors.append(f"{where}: note.stage must be one of {', '.join(stages)} (got {note.get('stage')!r})")
    if len(str(note.get("func", ""))) > 16:
        warnings.append(f"{where}: note.func should be a short label (≤16 chars), put explanation in role/craft")
    for k in ("role", "craft", "gap"):
        txt = str(note.get(k, "") or "")
        hits = [c for c in CLICHE_PHRASES if c in txt]
        if hits:
            warnings.append(f"{where}: note.{k} uses generic cliché ({', '.join(hits)}) - replace with paper-specific analysis")
    if valid_ids is not None:
        for k in ("func", "role", "craft", "gap"):
            txt = NOTE_REF_MATH_RE.sub(" ", str(note.get(k, "") or ""))
            for m in NOTE_REF_RE.finditer(txt):
                ref = m.group(1)
                if ref.startswith("F") and F_SCORE_FOLLOW.match(txt[m.end():]):
                    continue
                if ref not in valid_ids:
                    errors.append(f"{where}: note.{k} references unknown item id {ref!r}")


# ------------------------------------------------------------------ widgets
def _check_widget_ext_urls(text: str, label: str, warnings: list):
    urls = sorted(set(WIDGET_EXT_URL_RE.findall(text)))
    if urls:
        warnings.append(f"{label}: contains external URL ({', '.join(urls[:3])}) - may fail offline")


def load_widgets(work: Path, item_ids: set, section_ids: set, colors: list, errors: list, warnings: list) -> dict:
    """Load and validate optional ``annot/widgets.json`` and ``annot/widgets/*`` assets."""
    empty = {"by_after": {}, "by_ref": {}, "list": [], "shared_css": "", "shared_js": ""}
    annot_dir = work / "annot"
    manifest = annot_dir / "widgets.json"
    if not manifest.exists():
        return empty
    raw = load_json(manifest, errors, required=True)
    if raw is None:
        return empty
    if isinstance(raw, dict) and isinstance(raw.get("widgets"), list):
        items = raw["widgets"]
    elif isinstance(raw, list):
        items = raw
    else:
        errors.append("annot/widgets.json: must be a JSON array (or object with 'widgets' array)")
        return empty

    widgets_dir = annot_dir / "widgets"
    shared_css = ""
    shared_js = ""
    css_path = widgets_dir / "shared.css"
    if css_path.is_file():
        shared_css = css_path.read_text(encoding="utf-8")
        _check_widget_ext_urls(shared_css, "annot/widgets/shared.css", warnings)
    js_path = widgets_dir / "shared.js"
    if js_path.is_file():
        shared_js = js_path.read_text(encoding="utf-8")
        _check_widget_ext_urls(shared_js, "annot/widgets/shared.js", warnings)

    seen_wids: set[str] = set()
    after_counts: Counter = Counter()
    dom_id_owner: dict[str, str] = {}
    parsed = []

    for idx, entry in enumerate(items):
        where = f"annot/widgets.json[{idx}]"
        if not isinstance(entry, dict):
            errors.append(f"{where}: widget entry must be an object")
            continue
        wid = str(entry.get("id", "") or "").strip()
        if not wid:
            errors.append(f"{where}: widget 'id' is required")
            continue
        where = f"annot/widgets.json ({wid})"
        if wid in seen_wids:
            errors.append(f"{where}: duplicate widget id {wid!r}")
            continue
        if wid in item_ids or wid in section_ids or wid in TEMPLATE_RESERVED_IDS:
            errors.append(f"{where}: widget id {wid!r} collides with an existing page or item id")
            continue
        seen_wids.add(wid)

        after = str(entry.get("after", "") or "").strip()
        if not after or after not in item_ids:
            errors.append(f"{where}: 'after' references unknown item id {after!r}")

        refs_raw = entry.get("refs", [])
        if refs_raw is None:
            refs_raw = []
        if not isinstance(refs_raw, list):
            errors.append(f"{where}: 'refs' must be a list of item ids")
            refs = []
        else:
            refs = []
            for r in refs_raw:
                rs = str(r or "").strip()
                if not rs:
                    continue
                if rs not in item_ids and rs not in section_ids:
                    errors.append(f"{where}: 'refs' references unknown id {rs!r}")
                else:
                    refs.append(rs)

        title = str(entry.get("title", "") or "").strip() or wid
        color = str(entry.get("color", "") or "").strip()
        if color and color not in colors:
            errors.append(f"{where}: unknown color {color!r} (use {', '.join(colors)})")
            color = ""
        layout = str(entry.get("notes_layout", "side") or "side").strip()
        if layout not in ("side", "below"):
            errors.append(f"{where}: notes_layout must be 'side' or 'below' (got {layout!r})")
            layout = "side"

        html_rel = str(entry.get("html", "") or "").strip()
        html_content = ""
        if not html_rel:
            errors.append(f"{where}: 'html' path is required")
        else:
            hp = annot_dir / html_rel
            if not hp.is_file():
                errors.append(f"{where}: html file missing ({html_rel})")
            else:
                html_content = hp.read_text(encoding="utf-8")
                _check_widget_ext_urls(html_content, f"annot/{html_rel}", warnings)
                for m in WIDGET_DOM_ID_RE.finditer(html_content):
                    dom_id = m.group(1) or m.group(2)
                    if not dom_id:
                        continue
                    if dom_id in TEMPLATE_RESERVED_IDS or dom_id in item_ids or dom_id in section_ids:
                        warnings.append(f"{where}: DOM id {dom_id!r} in {html_rel} collides with page/item id")
                    elif dom_id in dom_id_owner and dom_id_owner[dom_id] != wid:
                        warnings.append(
                            f"{where}: DOM id {dom_id!r} in {html_rel} conflicts with widget {dom_id_owner[dom_id]!r} "
                            "- prefix widget DOM ids with the widget id"
                        )
                    else:
                        dom_id_owner[dom_id] = wid

        js_rel = str(entry.get("js", "") or "").strip()
        js_content = ""
        if js_rel:
            jp = annot_dir / js_rel
            if not jp.is_file():
                errors.append(f"{where}: js file missing ({js_rel})")
            else:
                js_content = jp.read_text(encoding="utf-8")
                _check_widget_ext_urls(js_content, f"annot/{js_rel}", warnings)

        if after:
            after_counts[after] += 1
        parsed.append({
            "id": wid,
            "after": after,
            "title": title,
            "refs": refs,
            "color": color,
            "layout": layout,
            "html": html_content,
            "js": js_content,
        })

    for after_id, cnt in sorted(after_counts.items()):
        if cnt >= 3:
            warnings.append(f"annot/widgets.json: {cnt} widgets attached after {after_id!r} (>= 3) - consider spreading them across items")

    for w in parsed:
        if w["id"] in dom_id_owner and dom_id_owner[w["id"]] != w["id"]:
            warnings.append(f"annot/widgets.json ({w['id']}): widget id collides with inner DOM id of {dom_id_owner[w['id']]!r}")

    by_after: dict[str, list] = {}
    by_ref: dict[str, list] = {}
    for w in parsed:
        by_after.setdefault(w["after"], []).append(w)
        for r in w["refs"]:
            by_ref.setdefault(r, []).append(w)
    return {"by_after": by_after, "by_ref": by_ref, "list": parsed, "shared_css": shared_css, "shared_js": shared_js}


def render_widget(w: dict) -> str:
    cls = f" c-{esc(w['color'])}" if w["color"] else ""
    refs_html = ""
    if w["refs"]:
        links = "".join(f'<a href="#{esc(r)}">{esc(r)}</a>' for r in w["refs"])
        refs_html = f'<span class="widget-refs">对应原文：{links}</span>'
    tag = "交互图解" if w["js"] else "速查卡片"
    return (
        f'<article class="widget-row{cls}" id="{esc(w["id"])}" data-after="{esc(w["after"])}">\n'
        f'  <div class="widget-head">\n'
        f'    <button type="button" class="widget-toggle" aria-expanded="true">'
        f'<span class="widget-chev" aria-hidden="true">▾</span>'
        f'<span class="widget-tag">{tag}</span>'
        f'<span>{esc(w["title"])}</span></button>\n'
        f'    {refs_html}\n'
        f'  </div>\n'
        f'  <div class="widget-body layout-{esc(w["layout"])}">\n'
        f'{w["html"]}\n'
        f'  </div>\n'
        f'</article>'
    )


# ------------------------------------------------------------------ build
def format_stats(stats: dict, colors: list[str]) -> str:
    n_paras = stats.get("paras", 0)
    n_gap = stats.get("gap_count", 0)
    gap_pct = (n_gap / n_paras) if n_paras else 0.0
    col_str = ",".join(f"{c}:{stats.get('colors', {}).get(c, 0)}" for c in colors)
    med = stats.get("zh_ratio_median")
    med_str = f"{med:.2f}" if isinstance(med, (int, float)) else "n/a"
    lang = stats.get("lang", "en")
    return (f"stats: paras={n_paras} gap={gap_pct:.1%} ({n_gap}/{n_paras}) "
            f"colors={col_str} zh_ratio_median={med_str} lang={lang}")


def _media_number_label(it: dict) -> str:
    """Return a copyright-safe figure/table number label such as '图 3' or '表 I' without caption prose."""
    kind = it.get("kind", "")
    prefix = "表" if kind == "table" else "图"
    iid = str(it.get("id") or "").strip()
    m_id = re.match(r"^[FfTt]\s*([0-9]+|[IVXL]+)$", iid)
    if m_id:
        return f"{prefix} {m_id.group(1)}"
    cap = str(it.get("caption") or "").strip()
    m_cap = re.match(r"^(?:Fig\.|Figure|Fig|TABLE|Table|Scheme|Chart|图|表)\s*([0-9]+|[IVXL]+)", cap, re.I)
    if m_cap:
        return f"{prefix} {m_cap.group(1)}"
    return prefix


def build(work: Path, out: Path | None, allow_partial: bool, sections_spec: str | None, check_only: bool,
          cdn: bool = False, stats_out: dict | None = None, notes_only: bool = False):
    errors, warnings = [], []
    profiles = json.loads((ASSETS / "profiles.json").read_text(encoding="utf-8"))
    colors, stages = profiles["colors"], profiles["stages"]

    src = load_json(work / "source.json", errors)
    meta = load_json(work / "annot" / "meta.json", errors, required=not allow_partial) or {}
    if src is None:
        return errors, warnings, None
    prof_key = meta.get("profile")
    if prof_key not in profiles["profiles"]:
        (warnings if allow_partial else errors).append(
            f"meta.json: profile must be one of {', '.join(profiles['profiles'])} (got {prof_key!r})")
        prof_key = prof_key if prof_key in profiles["profiles"] else "argument"
    prof = profiles["profiles"][prof_key]
    source_lang = detect_source_lang(src, meta)
    need_entry = ("para",) if source_lang == "zh" else ("para", "keywords", "figure", "table")

    all_sections = src["sections"]
    full = {s["id"]: s for s in all_sections}
    sections, bad = select(all_sections, sections_spec)
    for part in bad:
        errors.append(f"--sections: {part!r} names no section or item id, or runs backwards")
    partial_view = (len(sections) != len(all_sections)
                    or any(s is not full[s["id"]] for s in sections))
    item_ids = {it.get("id") for s in all_sections for it in s["items"] if it.get("id")}
    section_ids = {s["id"] for s in all_sections if s.get("id")}
    widgets = load_widgets(work, item_ids, section_ids, colors, errors, warnings)
    included_widgets: list[dict] = []

    # glossary tooltips for red highlights
    tips = {}
    for g in meta.get("glossary", []) or []:
        tip = g.get("zh", "")
        if g.get("def"):
            tip = f"{tip}\n{g['def']}" if tip else g["def"]
        for t in [g.get("term", "")] + list(g.get("aliases", []) or []):
            if t:
                tips[t.lower().strip()] = tip
    allow = {w for t in tips for w in re.findall(r"[a-z]+", t)}

    color_use = Counter()
    no_hl = 0
    n_paras = 0
    n_gap = 0
    zh_ratios: list[float] = []
    para_note_len: dict[str, int] = {}
    glossary_checks = [] if source_lang == "zh" else _prepare_glossary_checks(meta.get("glossary", []) or [])
    seen_craft = Counter()
    body_parts, nav = [], []
    first_l1 = None
    has_zh_content = False

    for sec in sections:
        sid = sec["id"]
        ann = load_json(work / "annot" / f"{sid}.json", errors, required=not allow_partial) or {}
        ann_items = ann.get("items", {}) or {}
        unknown = set(ann_items) - {it.get("id") for it in full[sid]["items"]}
        for u in sorted(unknown):
            errors.append(f"annot/{sid}.json: item {u!r} does not exist in section {sid} of source.json")

        level = sec.get("level", 1)
        title = sec.get("title", "")
        title_zh = ann.get("title_zh", "")
        if level != 1 and not title_zh and not allow_partial and source_lang != "zh":
            warnings.append(f"annot/{sid}.json: title_zh missing")
        if level in (1, 2):
            m = SEC_NUM.match(title)
            numbered_zh = bool(title_zh and ZH_NUMBERED.match(title_zh))
            label = (m.group(1) + " " if m and not numbered_zh else "") + (title_zh or title)
            max_chars = 26 if level == 1 else 18
            label = label if len(label) <= max_chars else label[:max_chars - 1] + "…"
            cls = ' class="sub"' if level == 2 else ""
            nav.append(f'<a{cls} href="#{esc(sid)}">{esc(label)}</a>')
            if level == 1:
                first_l1 = first_l1 or sid
        spy = ' data-spy=""' if level in (1, 2) else ""
        head = (f'<section class="sec" id="{esc(sid)}"{spy}>\n<div class="sec-head l{level}">'
                f'<h2>{esc(title)}</h2>' + (f'<span class="h-zh">{esc(title_zh)}</span>' if title_zh else "") + "</div>")
        if ann.get("summary"):
            stray = residue_words(ann["summary"], allow)
            if stray:
                warnings.append(f"annot/{sid}.json: summary keeps English words untranslated "
                                f"({', '.join(stray[:8])}) - {RESIDUE_FIX}")
            head +=f'\n<p class="sec-summary">{esc(ann["summary"])}</p>'
        rows = [head]
        if full[sid]["items"] and all(it.get("kind") == "keywords" for it in full[sid]["items"]):
            warnings.append(f"{sid}: section holds only keywords - move them into the abstract's section "
                            "and delete this one (step 2), before annotating it")

        for it in sec["items"]:
            iid = it.get("id") or ""
            kind = it["kind"]
            a = ann_items.get(iid)
            where = f"{sid}/{iid}"
            if a is None and kind in need_entry and not allow_partial:
                errors.append(f"{where}: no annotation entry in annot/{sid}.json")
            a = a or {}
            note = a.get("note")
            left = ""
            if kind in ("para", "keywords"):
                text = it.get("text", "")
                m = MISSING_RE.search(text)
                if m:
                    errors.append(f"{where}: source text still contains {m.group()} - {glyph_fix(m.group())}")
                spans = find_spans(text, a.get("hl", []) or [], where, errors)
                for s in spans:
                    if s[2] not in colors:
                        errors.append(f"{where}: unknown colour {s[2]!r} (use {', '.join(colors)})")
                if kind == "para":
                    n_paras += 1
                    if a:
                        if not spans:
                            no_hl += 1
                        if len(spans) > 5:
                            warnings.append(f"{where}: {len(spans)} highlights - keep to the 2-4 that carry the argument")
                        cover = sum(b - x for x, b, *_ in spans) / max(1, len(text))
                        if cover > 0.4:
                            warnings.append(f"{where}: {cover:.0%} of the paragraph highlighted - too much, select")
                for s in spans:
                    color_use[s[2]] += 1
                en_cls = "en kw" if kind == "keywords" else "en"
                runin = it.get("runin") or ""
                if runin and not text.startswith(runin):
                    errors.append(f"{where}: runin {runin!r} must be the exact start of text")
                    runin = ""
                left = f'<p class="{en_cls}">{render_en(text, spans, tips, len(runin))}</p>' if not notes_only else (
                    '<p class="notes-stub">关键词</p>' if kind == "keywords" else ""
                )
                if a:
                    check_zh(a.get("zh", ""), text, where, errors, warnings, allow, source_lang=source_lang)
                    if kind == "para":
                        zh_text = a.get("zh", "") or ""
                        if source_lang == "en":
                            en_words = len(EN_WORD.findall(text))
                            if en_words > 0 and zh_text.strip():
                                zh_ratios.append(len(CJK.findall(zh_text)) / en_words)
                        if zh_text.strip() and glossary_checks:
                            zh_ns = zh_text.replace(" ", "")
                            for gchk in glossary_checks:
                                if any(pat.search(text) for pat in gchk["patterns"]):
                                    if not any(opt in zh_ns for opt in gchk["zh_opts"]):
                                        gchk["misses"].append(iid)
                if a.get("zh"):
                    has_zh_content = True
                    if not notes_only:
                        left += f'\n<hr class="split"><p class="zh">{esc(a["zh"])}</p>'
                if kind == "para" and a and not allow_partial or (kind == "para" and note is not None):
                    check_note(note, where, stages, errors, warnings, valid_ids=item_ids)
                if kind == "para" and isinstance(note, dict):
                    if str(note.get("gap", "") or "").strip():
                        n_gap += 1
                    para_note_len[iid] = sum(len(str(note.get(k, "") or "").strip()) for k in ("role", "craft", "gap"))
                dominant = Counter()
                for x, b, color, _ in spans:
                    dominant[color] += b - x
                card_color = dominant.most_common(1)[0][0] if dominant else ""
            elif kind in ("figure", "table"):
                cap = it.get("caption", "")
                m = MISSING_RE.search(cap)
                if m:
                    errors.append(f"{where}: caption still contains {m.group()} - {glyph_fix(m.group())}")
                m = CAP_PREFIX.match(cap)
                cap_html = (f"<b>{esc(m.group(1))}</b> {esc(cap[m.end():])}" if m else esc(cap))
                img_html = ""
                img = it.get("image")
                if img and (work / img).exists():
                    if not notes_only:
                        uri = embed_image(work / img, warnings)
                        img_html = f'<img src="{uri}" alt="{esc(cap[:120])}" loading="lazy">'
                elif kind == "figure" or not a.get("table"):
                    errors.append(f"{where}: image file missing ({img})")
                tbl = a.get("table")
                if tbl and not notes_only:
                    thead = "".join(f"<th>{esc(c)}</th>" for c in tbl.get("header", []))
                    tbody = "".join("<tr>" + "".join(f"<td>{esc(c)}</td>" for c in r) + "</tr>" for r in tbl.get("rows", []))
                    media = (f'<div class="tablewrap"><table class="data"><thead><tr>{thead}</tr></thead>'
                             f"<tbody>{tbody}</tbody></table></div>")
                    if img_html:
                        media += f'<details class="orig"><summary>原表截图</summary>{img_html}</details>'
                else:
                    media = img_html
                zh = a.get("zh", "")
                if a and not zh and source_lang != "zh":
                    errors.append(f"{where}: caption translation (zh) missing")
                if zh:
                    has_zh_content = True
                if notes_only:
                    left = f'<p class="notes-stub">{esc(_media_number_label(it))}</p>'
                else:
                    caption = (f'<figcaption><p class="cap-en">{cap_html}</p>'
                               + (f'<hr class="split"><p class="zh">{esc(zh)}</p>' if zh else "") + "</figcaption>")
                    # tables are captioned above (IEEE/APA convention), figures below
                    left = f'<figure>{caption}{media}</figure>' if kind == "table" else f'<figure>{media}{caption}</figure>'
                card_color = "blue" if prof_key != "argument" else ""
                if note is not None:
                    check_note(note, where, stages, errors, warnings, valid_ids=item_ids)
            elif kind == "equation":
                latex = a.get("latex") or it.get("latex") or ""
                num = it.get("number", "")
                if not latex:
                    warnings.append(f"{where}: equation has no LaTeX - showing raw text")
                if notes_only:
                    eq_lbl = f"公式 ({num})" if str(num).strip() else "公式"
                    left = f'<p class="notes-stub">{esc(eq_lbl)}</p>'
                else:
                    if not latex:
                        left = f'<div class="eq"><span class="raw">{esc(it.get("raw", ""))}</span></div>'
                    else:
                        tex = latex + (f" \\tag{{{num}}}" if num and "\\tag" not in latex else "")
                        left = f'<div class="eq" data-latex="{esc(tex)}"><span class="raw">{esc(tex)}</span></div>'
                    if a.get("zh"):
                        has_zh_content = True
                        left += f'<p class="zh">{esc(a["zh"])}</p>'
                card_color = "purple"
            else:
                continue

            wlinks_html = ""
            if iid and iid in widgets["by_ref"]:
                wlinks = "".join(
                    f'<a class="widget-jump" href="#{esc(w["id"])}">▶ 交互图解：{esc(w["title"])}</a>'
                    for w in widgets["by_ref"][iid]
                )
                wlinks_html = f'<div class="widget-links">{wlinks}</div>'
            if note:
                if note.get("craft"):
                    seen_craft[note["craft"].strip()] += 1
                stage = note.get("stage", "")
                dl = [f'<dt>逻辑角色</dt><dd>{esc(note.get("role", ""))}</dd>']
                if note.get("craft"):
                    dl.append(f'<dt>论证技巧</dt><dd>{esc(note["craft"])}</dd>')
                if note.get("gap"):
                    dl.append(f'<dt>潜在漏洞</dt><dd class="gap">{esc(note["gap"])}</dd>')
                stage_html = (f'<span class="stage {esc(stage)}">{esc(prof["stages"].get(stage, stage))}</span>'
                              if stage else "")
                right = (f'<aside class="note {esc(card_color)}"><div class="head"><span class="func">'
                         f'{esc(note.get("func", ""))}</span>{stage_html}</div><dl>{"".join(dl)}</dl>{wlinks_html}</aside>')
            elif kind == "para" and not a:
                right = f'<aside class="note pending">尚未批注{wlinks_html}</aside>'
            elif wlinks_html:
                right = f'<aside class="note widget-only">{wlinks_html}</aside>'
            else:
                right = '<aside class="note" aria-hidden="true" style="visibility:hidden"></aside>'
            page_no = it.get("page")
            if iid:
                if page_no is not None and str(page_no).strip():
                    anchor = (f'<a class="pid" href="#{esc(iid)}" title="链接到此段（原 PDF 第 {esc(page_no)} 页）">'
                              f'<span>{esc(iid)}</span><span class="pno">p.{esc(page_no)}</span></a>')
                else:
                    anchor = f'<a class="pid" href="#{esc(iid)}" title="链接到此段">{esc(iid)}</a>'
            else:
                anchor = ""
            row_attrs = f' id="{esc(iid)}"'
            if isinstance(note, dict):
                note_stage = str(note.get("stage", "") or "").strip()
                if note_stage:
                    row_attrs += f' data-stage="{esc(note_stage)}"'
                if str(note.get("gap", "") or "").strip():
                    row_attrs += ' data-gap="1"'
            rows.append(f'<div class="row"{row_attrs}><div class="src">{anchor}{left}</div>{right}</div>')
            if iid and iid in widgets["by_after"]:
                for w in widgets["by_after"][iid]:
                    rows.append(render_widget(w))
                    included_widgets.append(w)
        rows.append("</section>")
        body_parts.append("\n".join(rows))

    # ---- document-wide checks
    if not partial_view and not allow_partial:
        for c in colors:
            if not color_use[c]:
                warnings.append(f"colour {c} ({prof['labels'][c]}) is never used - check the paper really has none")
        if n_paras and no_hl / n_paras > 0.35:
            warnings.append(f"{no_hl}/{n_paras} paragraphs have no highlight")
        if n_paras and n_gap / n_paras < 0.20:
            warnings.append(f"only {n_gap}/{n_paras} ({n_gap / n_paras:.0%}) paragraphs have a gap note (< 20%) - check for unexamined weaknesses")
        batches = plan_batches(src, work / "annot", source_lang=source_lang)
        batch_avgs = []
        for b in batches:
            lens = [para_note_len[c["id"]] for u in b["units"] for c in u["cells"]
                    if c["kind"] == "para" and c["id"] in para_note_len]
            if lens:
                batch_avgs.append(sum(lens) / len(lens))
        if len(batch_avgs) >= 2:
            mid = len(batch_avgs) // 2
            first_avg = sum(batch_avgs[:mid]) / mid
            second_avg = sum(batch_avgs[mid:]) / (len(batch_avgs) - mid)
            if first_avg > 0 and second_avg < 0.7 * first_avg:
                warnings.append(
                    f"later batches have shorter notes (second half avg {second_avg:.0f} chars vs "
                    f"first half {first_avg:.0f} chars, {second_avg / first_avg:.0%}) - keep later batches thorough"
                )
    for gchk in glossary_checks:
        if len(gchk["misses"]) > 2:
            sample = ", ".join(gchk["misses"][:5]) + ("…" if len(gchk["misses"]) > 5 else "")
            warnings.append(
                f"glossary term {gchk['term']!r} ({gchk['zh']}) inconsistently translated in "
                f"{len(gchk['misses'])} paragraphs ({sample})"
            )
    for craft, n in seen_craft.items():
        if n > 1 and len(craft) > 6:
            warnings.append(f"same craft note repeated {n}x: {craft[:40]!r} - make each note specific")
    if stats_out is not None:
        stats_out.clear()
        stats_out.update(
            paras=n_paras,
            gap_count=n_gap,
            gap_ratio=(n_gap / n_paras) if n_paras else 0.0,
            colors={c: color_use[c] for c in colors},
            zh_ratio_median=(statistics.median(zh_ratios) if zh_ratios else 0.0) if source_lang == "en" else None,
            lang=source_lang,
            color_order=list(colors),
        )

    # ---- overview
    ov = meta.get("overview") or {}

    def refs_html(refs, where):
        out = []
        for r in refs or []:
            if r not in item_ids and r not in {s["id"] for s in all_sections}:
                errors.append(f"meta.json overview {where}: unknown ref {r!r}")
                continue
            out.append(f'<a href="#{esc(r)}">{esc(r)}</a>')
        return f'<div class="refs">{"".join(out)}</div>' if out else ""

    if ov:
        sk = ov.get("skeleton") or {}
        steps = []
        for st in stages:
            node = sk.get(st)
            if not node or not str(node.get("text", "")).strip():
                errors.append(f"meta.json overview.skeleton.{st} missing")
                node = {"text": "—"}
            steps.append(f'<div class="step {st}"><div class="label">{esc(prof["stages"][st])}</div>'
                         f'<div>{esc(node.get("text", ""))}</div>{refs_html(node.get("refs"), "skeleton." + st)}</div>')
        th = ov.get("thesis") or {}
        if not str(th.get("zh", "")).strip():
            errors.append("meta.json overview.thesis.zh missing")
        parts = [f'<section class="overview" id="overview" data-spy=""><h2>论证结构总览</h2>',
                 '<h3>全文逻辑骨架</h3>', f'<div class="flow">{"".join(steps)}</div>',
                 '<h3>作者核心主张（一句话）</h3>',
                 f'<div class="thesis">{esc(th.get("zh", ""))}'
                 + (f'<div class="en">{esc(th["en"])}</div>' if th.get("en") and not notes_only else "") + "</div>"]
        sv = []
        for key, cls, label in (("strongest", "strong", "▲ 论证最强处"), ("weakest", "weak", "▼ 论证最弱处")):
            node = ov.get(key) or {}
            if not str(node.get("text", "")).strip():
                errors.append(f"meta.json overview.{key} missing")
            sv.append(f'<div class="card {cls}"><div class="t">{label}</div><div>{esc(node.get("text", ""))}</div>'
                      f'{refs_html(node.get("refs"), key)}</div>')
        parts += ['<h3>最强处 vs 最弱处</h3>', f'<div class="versus">{"".join(sv)}</div>']
        claims = ov.get("claims") or []
        if claims:
            strength = {"strong": "强", "medium": "中", "weak": "弱"}
            trs = "".join(
                f'<tr><td>{esc(c.get("claim", ""))}</td><td>{esc(c.get("evidence", ""))}</td>'
                f'<td><span class="pill s-{esc(c.get("strength", "medium"))}">{strength.get(c.get("strength"), "中")}</span></td>'
                f'<td>{refs_html(c.get("refs"), "claims")}</td></tr>' for c in claims)
            parts += ['<h3>主张 — 证据对照</h3>',
                      f'<div class="tablewrap"><table class="grid"><thead><tr><th>主张</th><th>支撑证据</th><th>证据强度</th>'
                      f'<th>位置</th></tr></thead><tbody>{trs}</tbody></table></div>']
        gl = meta.get("glossary") or []
        if gl:
            trs = "".join(f'<tr><td class="term">{esc(g.get("term", ""))}</td><td>{esc(g.get("zh", ""))}</td>'
                          f'<td>{esc(g.get("def", ""))}</td></tr>' for g in gl)
            parts += ['<h3>术语表</h3>', f'<div class="tablewrap"><table class="grid"><thead><tr><th>术语</th><th>中文</th>'
                      f'<th>释义</th></tr></thead><tbody>{trs}</tbody></table></div>']
        parts.append("</section>")
        overview_html = "\n".join(parts)
        overview_nav = '<a class="overview" href="#overview">论证总览</a>'
    else:
        if not allow_partial:
            errors.append("meta.json: overview missing")
        overview_html = ""
        overview_nav = ""

    if check_only:
        return errors, warnings, None

    # ---- page chrome
    smeta = src.get("meta", {})
    title_en = smeta.get("title", "") or "Untitled"
    used_default_out = out is None
    if out is None:
        default_out = resolve_default_html(work, title_en)
        if notes_only:
            if default_out.name.endswith(".annotated.html"):
                out = default_out.with_name(default_out.name[:-len(".annotated.html")] + ".notes.html")
            else:
                out = default_out.with_suffix(".notes.html")
        else:
            out = default_out
    work_parent = work.resolve().parent
    out_parent = out.resolve().parent
    show_back_link = (
        out_parent.name.lower() == "html"
        and (
            work_parent.name == ".work"
            or (out_parent.parent / "index.html").is_file()
            or (out_parent.parent / "pdf").is_dir()
        )
    )
    kicker = []
    if show_back_link:
        kicker.append('<a class="back-link" href="../index.html">← 文献书架</a>')
    if meta.get("course"):
        kicker.append(esc(meta["course"]))
    kicker.append(f'<span class="badge">{esc(prof["name"])}论文 · 五维批注</span>')
    byline = " · ".join(esc(x) for x in (meta.get("authors") or smeta.get("authors"),
                                          meta.get("venue") or smeta.get("venue"),
                                          meta.get("year") or smeta.get("year")) if x)
    if smeta.get("doi"):
        byline += (" · " if byline else "") + f'DOI <a href="https://doi.org/{esc(smeta["doi"])}">{esc(smeta["doi"])}</a>'
    if notes_only:
        legend_block = ""
        notes_banner = '<div class="notes-banner">本页只含批注与论证总览，原文请通过 DOI 查阅</div>'
        footer = ("本页为个人批注，原论文版权归原作者与出版方所有。"
                  + (" · 仅预览部分章节" if partial_view else ""))
    else:
        legend = "".join(
            f'<button type="button" data-cat="{c}" aria-pressed="true" title="点击隐藏/显示这一类高亮">'
            f'<span class="sw" style="background:var(--{c}-bg);box-shadow:inset 0 -3px 0 var(--{c})"></span>'
            f'{esc(prof["labels"][c])}</button>' for c in colors)
        legend_block = f'<div class="legend" role="group" aria-label="高亮维度（点击开关）">{legend}</div>'
        notes_banner = ""
        footer = ("原文版权归原作者与出版方所有。本页为个人学习用的批注与译文，请勿公开传播。"
                  + (" · 仅预览部分章节" if partial_view else ""))
    stage_options = "".join(
        f'<option value="{esc(st)}">{esc(prof["stages"][st])}</option>' for st in stages)
    widget_nav = ""
    if included_widgets:
        menu_items = "".join(
            f'<a href="#{esc(w["id"])}">{esc(w["title"])}</a>' for w in included_widgets
        )
        widget_nav = (
            '<div class="widget-nav">'
            '<button type="button" class="widget-nav-btn" id="widget-nav-btn" aria-expanded="false" aria-controls="widget-menu">图解 ▾</button>'
            f'<div class="widget-menu" id="widget-menu" hidden>{menu_items}</div>'
            '</div>'
        )
    widget_css = ""
    if included_widgets and widgets["shared_css"]:
        widget_css = widgets["shared_css"].replace("</style", "<\\/style")
    widget_js_parts = []
    if included_widgets:
        if widgets["shared_js"]:
            safe_shared = widgets["shared_js"].replace("</script", "<\\/script")
            widget_js_parts.append(f"<script>\n{safe_shared}\n</script>")
        for w in included_widgets:
            if w["js"]:
                safe_js = w["js"].replace("</script", "<\\/script")
                widget_js_parts.append(
                    f'<script data-widget="{esc(w["id"])}">\n'
                    f'(function (WIDGET_ROOT) {{\n'
                    f'try {{\n{safe_js}\n}} catch (e) {{ if (window.console) console.error("widget {esc(w["id"])}:", e); }}\n'
                    f'}})(document.getElementById({json.dumps(w["id"])}));\n'
                    f'</script>'
                )
    widget_js = "\n".join(widget_js_parts)

    lang_cls = "lang-" + (re.sub(r"[^a-z0-9_-]", "", source_lang) or "en")
    body_classes = [lang_cls]
    if notes_only:
        body_classes.append("notes-only")
        zh_toggle = ""
        notes_toggle = ""
        col1_head = "条目"
    elif source_lang == "zh":
        body_classes.append("no-zh")
        notes_toggle = '<button type="button" data-view="notes" aria-pressed="true">批注栏</button>'
        if has_zh_content:
            zh_toggle = '<button type="button" data-view="zh" data-pref-key="zh_rewrite" aria-pressed="false">白话改写</button>'
            col1_head = "原文 · 改写"
        else:
            zh_toggle = ""
            col1_head = "原文"
    else:
        zh_toggle = '<button type="button" data-view="zh" aria-pressed="true">中文译文</button>'
        notes_toggle = '<button type="button" data-view="notes" aria-pressed="true">批注栏</button>'
        col1_head = "原文 · 译文"

    body_html = "\n".join(body_parts)
    has_math = any(x in body_html + overview_html for x in ('data-latex="', "\\(", "\\["))
    katex_css, katex_js = katex_assets(has_math, cdn, warnings)
    tpl = (ASSETS / "template.html").read_text(encoding="utf-8")
    doc_suffix = " · 批注笔记" if notes_only else " · 批注精读"
    page = (tpl.replace("%%DOC_TITLE%%", esc((meta.get("title_zh") or title_en)[:80]) + doc_suffix)
            .replace("%%BODY_CLASS%%", " ".join(body_classes))
            .replace("%%KICKER%%", " ".join(kicker))
            .replace("%%TITLE_EN%%", esc(title_en))
            .replace("%%TITLE_ZH%%", f'<div class="title-zh">{esc(meta["title_zh"])}</div>' if meta.get("title_zh") else "")
            .replace("%%BYLINE%%", byline)
            .replace("%%NOTES_BANNER%%", notes_banner)
            .replace("%%LEGEND_BLOCK%%", legend_block)
            .replace("%%ZH_TOGGLE%%", zh_toggle)
            .replace("%%NOTES_TOGGLE%%", notes_toggle)
            .replace("%%COL1_HEAD%%", col1_head)
            .replace("%%STAGE_OPTIONS%%", stage_options)
            .replace("%%SECNAV%%", "".join(nav))
            .replace("%%WIDGET_NAV%%", widget_nav)
            .replace("%%OVERVIEW_NAV%%", overview_nav)
            .replace("%%FOOTER%%", footer)
            .replace("%%KATEX_CSS%%", katex_css)
            .replace("%%KATEX_JS%%", katex_js)
            .replace("%%WIDGET_CSS%%", widget_css)
            .replace("%%WIDGET_JS%%", widget_js)
            .replace("%%OVERVIEW%%", overview_html)
            .replace("%%BODY%%", body_html))  # paper text last, so a %%...%% inside it is never substituted
    if not errors or allow_partial:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(page, encoding="utf-8")
    if not notes_only:
        marker = work / "built.json"
        valid_parents = {work_parent}
        if work_parent.name == ".work":
            valid_parents.add((work_parent.parent / "html").resolve())
        else:
            valid_parents.add((work_parent / "html").resolve())
        in_result_dir = used_default_out or (out_parent in valid_parents)
        if not errors and not allow_partial and not sections_spec and in_result_dir:
            # a full, error-free build in the library output location counts as finished
            marker.write_text(json.dumps({"html": out.name, "built_at": datetime.now().isoformat(timespec="seconds")},
                                         ensure_ascii=False, indent=2), encoding="utf-8")
        elif allow_partial and in_result_dir and marker.exists():
            try:
                recorded_html = json.loads(marker.read_text(encoding="utf-8")).get("html")
            except (OSError, ValueError):
                recorded_html = None
            if recorded_html == out.name:
                marker.unlink()   # the preview just overwrote the finished build
    return errors, warnings, out


BATCH_WORDS = 1800   # one annotation batch ≈ what fits comfortably in one working pass
BATCH_ITEMS = 12     # paragraphs, keywords, figures, tables; an equation counts as half
NEED = ("para", "keywords", "figure", "table")


def _quote(s) -> str:
    s = str(s)
    return f'"{s}"' if (" " in s or not s) else s


# Equivalent English word counts for batch sizing (BATCH_WORDS = 1800):
# - Chinese: 1 English word ≈ 1.6 Hanzi (midpoint of translation.md's 1.2–2.2 range,
#   matching 1.2–1.7 zh/en medians across the 11 English reference papers).
# - Korean: 1 English word ≈ 2.2 Hangul syllables (calibrated on real Korean paper
#   2021-Yoo-RealTimeAGNSS-GPGPU-JPNT: median 1.37 Hangul syllables per Hanzi × 1.6 ≈ 2.2).
CJK_PER_EN_WORD = 1.6
KO_PER_EN_WORD = 2.2


def item_done(it: dict, a: dict, source_lang: str = "en") -> bool:
    if it["kind"] == "equation":
        return bool(a.get("latex") or it.get("latex"))
    if source_lang == "zh":
        if it["kind"] == "para":
            return bool(a.get("note"))
        return True
    ok = bool(a.get("zh"))
    if it["kind"] == "para":
        ok = ok and bool(a.get("note"))
    return ok


def item_words(it: dict) -> int:
    text = it.get("text", "") or it.get("caption", "") or it.get("raw", "")
    en = len(EN_WORD.findall(text))
    zh = len(CJK.findall(text))
    ko = len(HANGUL.findall(text))
    return round(en + zh / CJK_PER_EN_WORD + ko / KO_PER_EN_WORD)


def plan_batches(src: dict, annot: Path, source_lang: str | None = None) -> list:
    """Split the paper into annotation batches, each with a spec usable with --dump / --sections.

    A unit is a whole section, or - when one section alone is over the limits - a run of its items.
    Consecutive whole sections are packed greedily into one batch; a run of items is a batch on its own."""
    if source_lang is None:
        meta_p = annot / "meta.json"
        meta = {}
        if meta_p.exists():
            try:
                meta = json.loads(meta_p.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                meta = {}
        source_lang = detect_source_lang(src, meta)
    need_kinds = ("para",) if source_lang == "zh" else NEED
    order = [s["id"] for s in src["sections"]]
    units = []
    for sec in src["sections"]:
        sid = sec["id"]
        p = annot / f"{sid}.json"
        ann = json.loads(p.read_text(encoding="utf-8")).get("items", {}) if p.exists() else {}
        cells = []
        for it in sec["items"]:
            if it["kind"] not in NEED + ("equation",):
                continue
            a = ann.get(it.get("id"), {}) or {}
            cells.append(dict(id=it.get("id", ""), kind=it["kind"], words=item_words(it),
                              weight=0.5 if it["kind"] == "equation" else 1, done=item_done(it, a, source_lang)))
        base = dict(sid=sid, level=sec.get("level", 1), title=sec.get("title", ""))
        tot_w, tot_i = sum(c["words"] for c in cells), sum(c["weight"] for c in cells)
        if (tot_w <= BATCH_WORDS and tot_i <= BATCH_ITEMS) or len(cells) < 2:
            units.append(dict(base, cells=cells, start=sid, end=sid, whole=True))
            continue
        chunk, cw, ci = [], 0, 0
        for c in cells:
            if chunk and (cw + c["words"] > BATCH_WORDS or ci + c["weight"] > BATCH_ITEMS):
                units.append(dict(base, cells=chunk, start=chunk[0]["id"], end=chunk[-1]["id"], whole=False))
                chunk, cw, ci = [], 0, 0
            chunk.append(c)
            cw += c["words"]
            ci += c["weight"]
        units.append(dict(base, cells=chunk, start=chunk[0]["id"], end=chunk[-1]["id"], whole=False))

    for u in units:
        need = [c for c in u["cells"] if c["kind"] in need_kinds]
        eqs = [c for c in u["cells"] if c["kind"] == "equation"]
        u.update(need=len(need), done=sum(c["done"] for c in need), eqs=len(eqs),
                 eq_todo=sum(not c["done"] for c in eqs), words=sum(c["words"] for c in u["cells"]),
                 weight=sum(c["weight"] for c in u["cells"]))

    groups, cur, cw, ci = [], [], 0, 0
    for u in units:
        if cur and (not u["whole"] or not cur[-1]["whole"]
                    or cw + u["words"] > BATCH_WORDS or ci + u["weight"] > BATCH_ITEMS):
            groups.append(cur)
            cur, cw, ci = [], 0, 0
        cur.append(u)
        cw += u["words"]
        ci += u["weight"]
    if cur:
        groups.append(cur)
    batches = []
    for g in groups:
        spec = g[0]["start"] if g[0]["start"] == g[-1]["end"] else f"{g[0]['start']}-{g[-1]['end']}"
        batches.append(dict(units=g, spec=spec, need=sum(u["need"] for u in g), done=sum(u["done"] for u in g),
                            eqs=sum(u["eqs"] for u in g), eq_todo=sum(u["eq_todo"] for u in g),
                            words=sum(u["words"] for u in g),
                            files=sorted({u["sid"] for u in g}, key=order.index)))
    return batches


def status(work: Path, script: str = "build_html.py") -> int:
    """Print progress and the single next action, with exact commands. Lets an agent resume after a context reset."""
    src = json.loads((work / "source.json").read_text(encoding="utf-8"))
    annot = work / "annot"
    meta_p = annot / "meta.json"
    meta = json.loads(meta_p.read_text(encoding="utf-8")) if meta_p.exists() else {}
    source_lang = detect_source_lang(src, meta)
    lang_origin = "meta.json" if str(meta.get("source_lang") or "").strip() else "auto"
    batches = plan_batches(src, annot, source_lang=source_lang)
    total_items = sum(b["need"] for b in batches)
    total_done = sum(b["done"] for b in batches)

    glyphs = Counter(m for s in src["sections"] for it in s["items"]
                     for m in MISSING_RE.findall(it.get("text", "") + it.get("caption", "")))
    no_latex = sum(b["eq_todo"] for b in batches)

    print(f"paper: {src.get('meta', {}).get('title', '')}")
    print(f"source_lang: {source_lang} ({lang_origin})")
    print(f"proofread: {'yes' if src.get('proofread') else 'NO'}   ⟨?⟩ left: {sum(glyphs.values())}"
          f"   equations without latex: {no_latex}")
    print(f"meta.json: {'profile=' + str(meta.get('profile')) if meta else 'MISSING'}"
          f"   overview final: {'yes' if meta.get('overview_final') else 'no'}")
    print(f"annotated: {total_done}/{total_items} items\n")
    for k, b in enumerate(batches, 1):
        mark = "done" if b["done"] == b["need"] else ("partial" if b["done"] else "todo")
        eq = ""
        if b["eqs"]:
            eq = f", {b['eqs']} equations" + (f" ({b['eq_todo']} without latex)" if b["eq_todo"] else "")
        print(f"batch {k} [{mark}] {b['spec']}  {b['done']}/{b['need']} items{eq}, {b['words']} words")
        for u in b["units"]:
            part = "" if u["whole"] else f"  [items {u['start']} .. {u['end']}]"
            print(f"    {u['sid']:>4} {'  ' * (u['level'] - 1)}{u['title'][:56]}{part}  ({u['done']}/{u['need']})")

    w, py = _quote(work), _quote(script)
    if not src.get("proofread") or glyphs:
        nxt = 'proofread source.json against pages/*.png (SKILL.md step 2), then set "proofread": true at its top level'
        if glyphs:
            top = ", ".join(f"{m} ×{n}" for m, n in glyphs.most_common(5))
            ext = _quote(Path(script).with_name("extract_pdf.py"))
            nxt += (f"\n  missing glyphs: {top}"
                    f"\n  list them by font and code:  python {ext} fix-glyph {w} --list"
                    f"\n  fix one group everywhere:    python {ext} fix-glyph {w} FONT:code <char>")
    elif not meta.get("profile"):
        nxt = (f"read the full outline, write annot/meta.json with profile, glossary and draft overview (step 3):"
               f"\n  python {py} {w} --outline")
    elif total_done < total_items:
        k, b = next((k, b) for k, b in enumerate(batches, 1) if b["done"] < b["need"])
        files = ", ".join(f"annot/{f}.json" for f in b["files"])
        merge_sids = [
            sid for sid in b["files"]
            if (annot / f"{sid}.json").exists()
            or any(u["sid"] == sid and not u["whole"] for u in b["units"])
        ]
        merge_hint = ""
        if merge_sids:
            merge_hint = (
                f"\n  or merge entries safely without overwriting previous batches:"
                f"\n  python {py} {w} --merge-annot {merge_sids[0]} patch.json   (use \"-\" to read JSON from stdin)"
            )
        nxt = (f"annotate batch {k} of {len(batches)} (step 4):"
               f"\n  python {py} {w} --dump {b['spec']}"
               f"\n  write the entries into {files} (if the file exists, add to it and keep the entries already there)"
               f"{merge_hint}"
               f"\n  python {py} {w} --check --sections {b['spec']}")
    elif not meta.get("overview_final"):
        nxt = 'revise overview in meta.json (step 5), then set "overview_final": true'
    else:
        nxt = f"build the final HTML and clear all errors (step 6):\n  python {py} {w}"
    print(f"\nNEXT: {nxt}")
    return 0


def _first_sentence(text: str, max_words: int = 25) -> str:
    clean = " ".join(str(text or "").split())
    if not clean:
        return ""
    sent = clean
    for m in re.finditer(r"[。！？]|[.!?](?:\s+|$)", clean):
        end = m.start() + 1
        prefix = clean[:end]
        if clean[m.start()] == "." and _ABBREV_END.search(prefix):
            continue
        sent = prefix
        break
    words = sent.split()
    if len(words) > max_words:
        return " ".join(words[:max_words]) + "…"
    max_cjk = max_words * 2
    if len(sent) > max_cjk and (len(CJK.findall(sent)) + len(HANGUL.findall(sent))) >= max_cjk:
        return sent[:max_cjk].rstrip() + "…"
    return sent


def outline(work: Path) -> int:
    """Print a compact paper outline: section headings, first sentences (~25 words), captions, and equation numbers."""
    src_path = work / "source.json"
    if not src_path.is_file():
        print(f"ERROR --outline: missing source.json in {work}", file=sys.stderr)
        return 1
    src = json.loads(src_path.read_text(encoding="utf-8"))
    sections = src.get("sections", [])
    counts = Counter(it.get("kind", "") for s in sections for it in s.get("items", []))
    print(f"paper: {src.get('meta', {}).get('title', '')}")
    print(f"outline: {len(sections)} sections, {counts['para']} paras, {counts['figure']} figures, "
          f"{counts['table']} tables, {counts['equation']} equations")
    for sec in sections:
        print(f"\n{'#' * (sec.get('level', 1) + 1)} [{sec['id']}] {sec.get('title', '')}")
        for it in sec.get("items", []):
            iid = it.get("id", "")
            kind = it.get("kind", "")
            if kind in ("para", "keywords"):
                snippet = _first_sentence(it.get("text", ""), max_words=25)
                tag = " (keywords)" if kind == "keywords" else ""
                print(f"  [{iid}]{tag} {snippet}")
            elif kind in ("figure", "table"):
                cap = " ".join(str(it.get("caption", "")).split())
                print(f"  [{iid}] ({kind}) {cap}")
            elif kind == "equation":
                num = str(it.get("number", "") or "").strip()
                if num:
                    print(f"  [{iid}] (equation) ({num})")
                else:
                    raw = " ".join(str(it.get("raw", "")).split())[:60]
                    print(f"  [{iid}] (equation) {raw}")
    return 0


def dump(work: Path, spec: str | None) -> int:
    """Print the proofread text of some sections or items, with ids - the input for one annotation batch."""
    src = json.loads((work / "source.json").read_text(encoding="utf-8"))
    picked, bad = select(src["sections"], spec)
    for part in bad:
        print(f"ERROR --dump: {part!r} names no section or item id, or runs backwards", file=sys.stderr)
    for sec in picked:
        print(f"\n{'#' * (sec.get('level', 1) + 1)} [{sec['id']}] {sec.get('title', '')}\n")
        for it in sec["items"]:
            body = it.get("text") or it.get("caption") or it.get("raw") or ""
            extra = f"  latex: {it['latex']}" if it.get("latex") else ""
            print(f"[{it.get('id', '')}] ({it['kind']}) {body}{extra}\n")
    return 1 if bad else 0


def merge_annot(work: Path, section_id: str, patch_source: str) -> int:
    """Incrementally merge annotation items into ``work/annot/<section_id>.json``."""
    src_path = work / "source.json"
    if not src_path.is_file():
        print(f"ERROR --merge-annot: missing source.json in {work}", file=sys.stderr)
        return 1
    try:
        src = json.loads(src_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        print(f"ERROR --merge-annot: failed to read {src_path}: {e}", file=sys.stderr)
        return 1

    sections = src.get("sections", []) if isinstance(src, dict) else []
    sec = next((s for s in sections if isinstance(s, dict) and s.get("id") == section_id), None)
    if sec is None:
        valid_secs = ", ".join(s.get("id", "") for s in sections if isinstance(s, dict) and s.get("id"))
        print(f"ERROR --merge-annot: unknown section id {section_id!r} (valid: {valid_secs})", file=sys.stderr)
        return 1

    valid_ids = {it.get("id") for it in (sec.get("items") or []) if isinstance(it, dict) and it.get("id")}

    if patch_source == "-":
        raw_text = (sys.stdin.buffer.read().decode("utf-8")
                    if hasattr(sys.stdin, "buffer") else sys.stdin.read())
    else:
        patch_path = Path(patch_source)
        if not patch_path.is_file():
            print(f"ERROR --merge-annot: patch file not found: {patch_path}", file=sys.stderr)
            return 1
        try:
            raw_text = patch_path.read_text(encoding="utf-8")
        except OSError as e:
            print(f"ERROR --merge-annot: cannot read {patch_path}: {e}", file=sys.stderr)
            return 1

    try:
        patch = json.loads(raw_text)
    except json.JSONDecodeError as e:
        print(f"ERROR --merge-annot: invalid patch JSON at line {e.lineno} col {e.colno}: {e.msg}", file=sys.stderr)
        return 1
    if not isinstance(patch, dict):
        print("ERROR --merge-annot: patch JSON must be an object", file=sys.stderr)
        return 1

    section_meta_keys = {"items", "section", "title_zh", "summary"}
    if section_meta_keys & set(patch.keys()):
        if patch.get("section") and patch.get("section") != section_id:
            print(
                f"ERROR --merge-annot: patch section {patch.get('section')!r} does not match {section_id!r}",
                file=sys.stderr,
            )
            return 1
        patch_items = patch.get("items", {})
        if patch_items is None:
            patch_items = {}
        if not isinstance(patch_items, dict):
            print("ERROR --merge-annot: patch 'items' must be a JSON object", file=sys.stderr)
            return 1
        title_zh = patch.get("title_zh")
        summary = patch.get("summary")
    else:
        patch_items = patch
        title_zh = None
        summary = None

    invalid_ids = sorted(iid for iid in patch_items if iid not in valid_ids)
    if invalid_ids:
        print(
            f"ERROR --merge-annot: item id(s) not in section {section_id}: {', '.join(invalid_ids)}",
            file=sys.stderr,
        )
        return 1
    bad_vals = sorted(iid for iid, val in patch_items.items() if not isinstance(val, dict))
    if bad_vals:
        print(
            f"ERROR --merge-annot: item value(s) must be JSON objects: {', '.join(bad_vals)}",
            file=sys.stderr,
        )
        return 1

    annot_dir = work / "annot"
    target = annot_dir / f"{section_id}.json"
    if target.is_file():
        try:
            existing = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            print(f"ERROR --merge-annot: failed to read existing {target}: {e}", file=sys.stderr)
            return 1
        if not isinstance(existing, dict):
            print(f"ERROR --merge-annot: existing {target} is not a JSON object", file=sys.stderr)
            return 1
        existing.setdefault("section", section_id)
        if not isinstance(existing.get("items"), dict):
            existing["items"] = {}
    else:
        existing = {"section": section_id, "items": {}}

    if isinstance(title_zh, str) and title_zh.strip():
        existing["title_zh"] = title_zh
    if isinstance(summary, str) and summary.strip():
        existing["summary"] = summary

    added, updated = 0, 0
    for iid, entry in patch_items.items():
        if iid in existing["items"]:
            updated += 1
        else:
            added += 1
        existing["items"][iid] = entry

    annot_dir.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(existing, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"merged {section_id} into {target}: +{added} added, {updated} updated, {len(existing['items'])} total items")
    return 0


def main():
    argv = sys.argv[1:]
    if "--status" in argv or "--outline" in argv or "--dump" in argv or "--merge-annot" in argv:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
        if "--status" in argv:
            sys.exit(status(Path(argv[0]), sys.argv[0]))
        if "--outline" in argv:
            sys.exit(outline(Path(argv[0])))
        if "--dump" in argv:
            i = argv.index("--dump")
            spec = argv[i + 1] if i + 1 < len(argv) else None
            sys.exit(dump(Path(argv[0]), spec))
        i = argv.index("--merge-annot")
        work_arg = argv[0] if i > 0 else (argv[i + 3] if i + 3 < len(argv) else None)
        if not work_arg or i + 2 >= len(argv):
            print("usage: build_html.py WORK_DIR --merge-annot SECTION_ID PATCH_SOURCE", file=sys.stderr)
            sys.exit(1)
        sys.exit(merge_annot(Path(work_arg), argv[i + 1], argv[i + 2]))
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("work", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--allow-partial", action="store_true")
    ap.add_argument("--sections")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--cdn", action="store_true")
    ap.add_argument("--notes-only", action="store_true",
                    help="build a copyright-safe .notes.html with notes, widgets and overview only (no source/translation/images)")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    stats: dict = {}
    errors, warnings, out = build(a.work, a.out, a.allow_partial, a.sections, a.check, a.cdn,
                                  stats_out=stats, notes_only=a.notes_only)
    for w in warnings:
        print("WARN ", w)
    for e in errors:
        print("ERROR", e)
    print(f"{len(errors)} error(s), {len(warnings)} warning(s)")
    if stats:
        print(format_stats(stats, stats.get("color_order", ["yellow", "red", "blue", "green", "purple"])))
    if out and (not errors or a.allow_partial):
        size = out.stat().st_size / 1024
        print(f"wrote {out} ({size:.0f} KB)")
    elif not a.check:
        print("nothing written - fix the errors above (or use --allow-partial for a preview)")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
