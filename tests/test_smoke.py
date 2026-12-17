"""Smoke and unit tests: every script runs end to end on synthetic papers (no copyrighted text).

    python -m unittest discover -s tests -v
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "paper-annotated-html" / "scripts"
FIXTURE = Path(__file__).resolve().parent / "fixture" / "sample_work"

if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
import _common  # noqa: E402
import build_html  # noqa: E402

try:
    import fitz  # noqa: F401
    HAVE_FITZ = True
except ImportError:
    HAVE_FITZ = False


def run(*args, ok=True, input_text=None):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    r = subprocess.run(
        [sys.executable, *map(str, args)],
        input=input_text,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
    )
    if ok and r.returncode != 0:
        raise AssertionError(f"{args} exited {r.returncode}\n{r.stdout}\n{r.stderr}")
    return r


def make_synthetic_pdf(path: Path, title: str = "A Generated Test Paper") -> None:
    import fitz
    doc = fitz.open()
    for n in range(2):
        page = doc.new_page()
        page.insert_text((72, 80), title if n == 0 else "II. METHOD", fontsize=16)
        body = ("This page holds a few sentences of made-up body text so that the extractor "
                "has a paragraph to find. It continues on a second line to form a block. ")
        page.insert_textbox(fitz.Rect(72, 110, 520, 400), body * 3, fontsize=10)
    doc.save(path)
    doc.close()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="pah-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def library_with_sample(self) -> Path:
        lib = self.tmp / "papers"
        (lib / "pdf").mkdir(parents=True)
        (lib / "html").mkdir()
        (lib / ".work").mkdir()
        (lib / "pdf" / "sample.pdf").write_bytes(b"%PDF-1.4 placeholder\n")
        shutil.copytree(FIXTURE, lib / ".work" / "sample_work")
        return lib


class BuildTests(Base):
    def test_check_status_dump(self):
        r = run(SCRIPTS / "build_html.py", FIXTURE, "--check")
        self.assertIn("0 error(s)", r.stdout)
        self.assertIn("NEXT:", run(SCRIPTS / "build_html.py", FIXTURE, "--status").stdout)
        self.assertIn("[S1.P1]", run(SCRIPTS / "build_html.py", FIXTURE, "--dump", "S1").stdout)

    def test_full_build_marks_done_and_organizer_reports_it(self):
        lib = self.library_with_sample()
        work = lib / ".work" / "sample_work"
        run(SCRIPTS / "build_html.py", work)
        marker = json.loads((work / "built.json").read_text(encoding="utf-8"))
        html = lib / "html" / marker["html"]
        self.assertTrue(html.is_file())
        page = html.read_text(encoding="utf-8")
        self.assertIn("一种自适应死区控制的示例变换器", page)
        self.assertIn('id="overview"', page)

        out = run(SCRIPTS / "organize_papers.py", lib).stdout
        self.assertIn("== 已完成（html/）==", out)
        self.assertIn("sample.pdf", out)
        self.assertIn(f"html/{marker['html']}", out)
        self.assertIn("完成 1 篇，未完成 0 篇", out)
        self.assertIn("没有需要移动的论文", out)

    def test_preview_is_not_done(self):
        lib = self.library_with_sample()
        work = lib / ".work" / "sample_work"
        run(SCRIPTS / "build_html.py", work)
        run(SCRIPTS / "build_html.py", work, "--allow-partial", "--sections", "S0")   # overwrites the full build
        self.assertFalse((work / "built.json").exists())
        out = run(SCRIPTS / "organize_papers.py", lib).stdout
        self.assertIn("== 未完成（pdf/）==", out)
        self.assertIn("完成 0 篇，未完成 1 篇", out)

    def test_loose_pdf_goes_to_pdf_dir(self):
        lib = self.tmp / "papers"
        lib.mkdir()
        (lib / "new paper.pdf").write_bytes(b"%PDF-1.4 placeholder\n")
        out = run(SCRIPTS / "organize_papers.py", lib).stdout
        self.assertTrue((lib / "pdf" / "new paper.pdf").is_file())
        self.assertFalse((lib / "new paper.pdf").exists())
        self.assertIn("未开始", out)
        self.assertIn("完成 0 篇，未完成 1 篇", out)

    def test_three_zone_full_workflow_and_loose_sorting(self):
        lib = self.tmp / "loose_lib"
        lib.mkdir()
        (lib / "sample.pdf").write_bytes(b"%PDF-1.4 placeholder\n")
        (lib / "unstarted.pdf").write_bytes(b"%PDF-1.4 placeholder\n")
        loose_work = lib / "sample_work"
        shutil.copytree(FIXTURE, loose_work)

        # Build while files are still loose at library root
        run(SCRIPTS / "build_html.py", loose_work)
        marker_before = json.loads((loose_work / "built.json").read_text(encoding="utf-8"))
        html_name = marker_before["html"]
        self.assertTrue((lib / html_name).is_file())

        # Organize into pdf/, .work/, html/
        out = run(SCRIPTS / "organize_papers.py", lib).stdout
        self.assertTrue((lib / "pdf" / "sample.pdf").is_file())
        self.assertTrue((lib / "pdf" / "unstarted.pdf").is_file())
        self.assertTrue((lib / ".work" / "sample_work" / "source.json").is_file())
        self.assertTrue((lib / "html" / html_name).is_file())
        self.assertFalse((lib / "sample.pdf").exists())
        self.assertFalse((lib / "unstarted.pdf").exists())
        self.assertFalse((lib / "sample_work").exists())
        self.assertFalse((lib / html_name).exists())
        marker_after = json.loads((lib / ".work" / "sample_work" / "built.json").read_text(encoding="utf-8"))
        self.assertEqual(marker_after["html"], html_name)
        self.assertIn("完成 1 篇，未完成 1 篇", out)

        # Rebuilding directly from .work/ writes automatically into html/ and updates built.json
        (lib / ".work" / "sample_work" / "built.json").unlink()
        (lib / "html" / html_name).unlink()
        run(SCRIPTS / "build_html.py", lib / ".work" / "sample_work")
        self.assertTrue((lib / "html" / html_name).is_file())
        self.assertFalse((lib / ".work" / html_name).exists())
        marker_rebuilt = json.loads((lib / ".work" / "sample_work" / "built.json").read_text(encoding="utf-8"))
        self.assertEqual(marker_rebuilt["html"], html_name)

    def test_same_title_html_no_overwrite(self):
        lib = self.tmp / "same_title_lib"
        (lib / "pdf").mkdir(parents=True)
        (lib / "html").mkdir()
        (lib / ".work").mkdir()

        work_a = lib / ".work" / "paper_a_work"
        work_b = lib / ".work" / "paper_b_work"
        shutil.copytree(FIXTURE, work_a)
        shutil.copytree(FIXTURE, work_b)

        # Give each work dir a distinct PDF name and distinct Chinese title, while keeping identical English title
        for work, pdf_name, zh_title in (
            (work_a, "paper_a.pdf", "论文甲的独特中文标题"),
            (work_b, "paper_b.pdf", "论文乙的独特中文标题"),
        ):
            (lib / "pdf" / pdf_name).write_bytes(b"%PDF-1.4 placeholder\n")
            sp = work / "source.json"
            src = json.loads(sp.read_text(encoding="utf-8"))
            src["meta"]["pdf"] = pdf_name
            sp.write_text(json.dumps(src, ensure_ascii=False, indent=1), encoding="utf-8")
            mp = work / "annot" / "meta.json"
            meta = json.loads(mp.read_text(encoding="utf-8"))
            meta["title_zh"] = zh_title
            mp.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")

        run(SCRIPTS / "build_html.py", work_a)
        run(SCRIPTS / "build_html.py", work_b)

        name_a = json.loads((work_a / "built.json").read_text(encoding="utf-8"))["html"]
        name_b = json.loads((work_b / "built.json").read_text(encoding="utf-8"))["html"]
        self.assertNotEqual(name_a, name_b)

        html_a = lib / "html" / name_a
        html_b = lib / "html" / name_b
        self.assertTrue(html_a.is_file())
        self.assertTrue(html_b.is_file())
        self.assertIn("论文甲的独特中文标题", html_a.read_text(encoding="utf-8"))
        self.assertIn("论文乙的独特中文标题", html_b.read_text(encoding="utf-8"))

        # Rebuilding paper B is idempotent and does not touch paper A's HTML
        run(SCRIPTS / "build_html.py", work_b)
        self.assertEqual(json.loads((work_b / "built.json").read_text(encoding="utf-8"))["html"], name_b)
        self.assertIn("论文甲的独特中文标题", html_a.read_text(encoding="utf-8"))

    def test_migrate_legacy_todo_and_done(self):
        lib = self.tmp / "legacy_lib"
        todo = lib / "todo"
        done_sample = lib / "done" / "sample"
        todo.mkdir(parents=True)
        done_sample.mkdir(parents=True)

        # Pending paper in legacy todo/
        (todo / "pending.pdf").write_bytes(b"%PDF-1.4 placeholder\n")
        pending_work = todo / "pending_work"
        pending_work.mkdir()
        (pending_work / "source.json").write_text(
            json.dumps({"proofread": False, "meta": {"pdf": "pending.pdf", "title": "Pending Paper"}, "sections": []},
                       ensure_ascii=False),
            encoding="utf-8",
        )

        # Finished paper in legacy done/sample/
        (done_sample / "sample.pdf").write_bytes(b"%PDF-1.4 placeholder\n")
        done_work = done_sample / "sample_work"
        shutil.copytree(FIXTURE, done_work)
        run(SCRIPTS / "build_html.py", done_work)
        html_name = json.loads((done_work / "built.json").read_text(encoding="utf-8"))["html"]
        self.assertTrue((done_sample / html_name).is_file())

        # Migrate to pdf/, html/, .work/
        out = run(SCRIPTS / "organize_papers.py", lib, "--migrate").stdout
        self.assertTrue((lib / "pdf" / "sample.pdf").is_file())
        self.assertTrue((lib / "pdf" / "pending.pdf").is_file())
        self.assertTrue((lib / ".work" / "sample_work" / "built.json").is_file())
        self.assertTrue((lib / ".work" / "pending_work" / "source.json").is_file())
        self.assertTrue((lib / "html" / html_name).is_file())
        self.assertFalse((lib / "todo").exists())
        self.assertFalse((lib / "done").exists())
        self.assertIn("待校对", out)
        self.assertIn("完成 1 篇，未完成 1 篇", out)

    def test_bookshelf_index_generation_and_flags(self):
        lib = self.tmp / "bookshelf_lib"
        (lib / "pdf").mkdir(parents=True)
        (lib / "html").mkdir()
        (lib / ".work").mkdir()

        # Finished paper with Chinese + spaces in PDF name and title
        pdf_name = "脉冲功率 综述 (v1).pdf"
        (lib / "pdf" / pdf_name).write_bytes(b"%PDF-1.4 placeholder\n")
        work_done = lib / ".work" / "脉冲功率-综述-v1_work"
        shutil.copytree(FIXTURE, work_done)
        sp = work_done / "source.json"
        src = json.loads(sp.read_text(encoding="utf-8"))
        src["meta"]["pdf"] = pdf_name
        src["meta"]["title"] = "Pulsed Power 综述 Review"
        sp.write_text(json.dumps(src, ensure_ascii=False, indent=1), encoding="utf-8")
        mp = work_done / "annot" / "meta.json"
        meta = json.loads(mp.read_text(encoding="utf-8"))
        meta["course"] = "电力电子专题"
        mp.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
        run(SCRIPTS / "build_html.py", work_done)
        html_name = json.loads((work_done / "built.json").read_text(encoding="utf-8"))["html"]

        # Orphan finished paper (no PDF in pdf/)
        orphan_work = lib / ".work" / "orphan_paper_work"
        shutil.copytree(FIXTURE, orphan_work)
        osp = orphan_work / "source.json"
        osrc = json.loads(osp.read_text(encoding="utf-8"))
        osrc["meta"]["pdf"] = "missing.pdf"
        osrc["meta"]["title"] = "Orphan Finished Study"
        osp.write_text(json.dumps(osrc, ensure_ascii=False, indent=1), encoding="utf-8")
        run(SCRIPTS / "build_html.py", orphan_work)
        orphan_html = json.loads((orphan_work / "built.json").read_text(encoding="utf-8"))["html"]

        # Unfinished paper in pdf/
        pending_pdf = "待读 论文.pdf"
        (lib / "pdf" / pending_pdf).write_bytes(b"%PDF-1.4 placeholder\n")
        pending_work = lib / ".work" / "待读-论文_work"
        pending_work.mkdir()
        (pending_work / "source.json").write_text(
            json.dumps({"proofread": False, "meta": {"pdf": pending_pdf, "title": "Pending Draft"}, "sections": []},
                       ensure_ascii=False),
            encoding="utf-8",
        )

        # --dry-run and --no-index must NOT write index.html
        run(SCRIPTS / "organize_papers.py", lib, "--dry-run")
        self.assertFalse((lib / "index.html").exists())
        run(SCRIPTS / "organize_papers.py", lib, "--no-index")
        self.assertFalse((lib / "index.html").exists())

        # Default run generates offline index.html
        out = run(SCRIPTS / "organize_papers.py", lib).stdout
        idx = lib / "index.html"
        self.assertTrue(idx.is_file())
        self.assertIn("index.html", out)
        page = idx.read_text(encoding="utf-8")
        self.assertNotIn("https://", page)
        self.assertNotIn("<script src=", page)
        self.assertIn("Pulsed Power 综述 Review", page)
        self.assertIn("一种自适应死区控制的示例变换器", page)
        self.assertIn("设计验证型", page)
        self.assertIn("电力电子专题", page)
        self.assertIn("逐周期自适应死区能提高小型降压变换器的效率。", page)
        self.assertIn("损耗机理与公式 (1) 直接对应，改进点明确。", page)
        self.assertIn("只有一台样机、一个温度点，结论外推性弱。", page)
        self.assertIn(f'href="html/{quote(html_name, safe="")}"', page)
        self.assertIn(f'href="pdf/{quote(pdf_name, safe="")}"', page)
        self.assertIn(f'href="html/{quote(orphan_html, safe="")}"', page)
        self.assertIn("Orphan Finished Study", page)
        self.assertIn("待读 论文.pdf", page)
        self.assertIn("待校对", page)
        self.assertIn(f'href="pdf/{quote(pending_pdf, safe="")}"', page)

        # Running organize_papers.py again never moves index.html into html/
        run(SCRIPTS / "organize_papers.py", lib)
        self.assertTrue(idx.is_file())
        self.assertFalse((lib / "html" / "index.html").exists())

    def test_clean_pages_only_cleans_finished_and_preserves_rebuild(self):
        lib = self.library_with_sample()
        done_work = lib / ".work" / "sample_work"
        (done_work / "pages").mkdir()
        (done_work / "pages" / "page-01.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 512)
        (done_work / "figures").mkdir()
        (done_work / "figures" / "F1.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"1" * 128)
        run(SCRIPTS / "build_html.py", done_work)

        # Unfinished paper with pages/ cache that must NOT be deleted
        (lib / "pdf" / "wip.pdf").write_bytes(b"%PDF-1.4 placeholder\n")
        wip_work = lib / ".work" / "wip_work"
        (wip_work / "pages").mkdir(parents=True)
        (wip_work / "pages" / "page-01.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"2" * 512)
        (wip_work / "source.json").write_text(
            json.dumps({"proofread": False, "meta": {"pdf": "wip.pdf", "title": "WIP Paper"}, "sections": []},
                       ensure_ascii=False),
            encoding="utf-8",
        )

        # --dry-run --clean-pages reports without deleting anything
        dry_out = run(SCRIPTS / "organize_papers.py", lib, "--dry-run", "--clean-pages").stdout
        self.assertIn("dry-run", dry_out)
        self.assertTrue((done_work / "pages" / "page-01.png").is_file())
        self.assertTrue((wip_work / "pages" / "page-01.png").is_file())

        # Formal --clean-pages deletes finished pages/ only, keeps wip pages/ and finished figures/
        clean_out = run(SCRIPTS / "organize_papers.py", lib, "--clean-pages").stdout
        self.assertIn("已清理", clean_out)
        self.assertFalse((done_work / "pages").exists())
        self.assertTrue((done_work / "figures" / "F1.png").is_file())
        self.assertTrue((done_work / "source.json").is_file())
        self.assertTrue((done_work / "built.json").is_file())
        self.assertTrue((wip_work / "pages" / "page-01.png").is_file())

        # Rebuilding the cleaned finished work dir still succeeds with 0 error(s)
        rebuild = run(SCRIPTS / "build_html.py", done_work)
        self.assertIn("0 error(s)", rebuild.stdout)

    def test_interactive_html_features(self):
        lib = self.library_with_sample()
        work = lib / ".work" / "sample_work"

        # Add a level-2 subsection (with page 2, stage "evidence", and no gap) into source.json & annot/
        src_path = work / "source.json"
        src = json.loads(src_path.read_text(encoding="utf-8"))
        src["sections"].insert(
            2,
            {
                "id": "S1b",
                "title": "1.1 Circuit Topology",
                "level": 2,
                "items": [
                    {
                        "id": "S1b.P1",
                        "kind": "para",
                        "page": 2,
                        "text": "The half-bridge stage uses two low-resistance switches and a fast gate driver to minimize conduction loss.",
                    }
                ],
            },
        )
        src_path.write_text(json.dumps(src, ensure_ascii=False, indent=1), encoding="utf-8")

        s1b_annot = {
            "section": "S1b",
            "title_zh": "电路拓扑",
            "items": {
                "S1b.P1": {
                    "hl": [["half-bridge stage", "red"], ["minimize conduction loss", "blue"]],
                    "zh": "该半桥级采用两颗低导通电阻开关管与高速栅极驱动器，以尽量降低导通损耗。",
                    "note": {
                        "func": "交代硬件拓扑参数",
                        "role": "为后文实测效率提供电路实现依据",
                        "craft": "把器件选型直接锚定到降低导通损耗的目标上",
                        "stage": "evidence",
                    },
                }
            },
        }
        (work / "annot" / "S1b.json").write_text(json.dumps(s1b_annot, ensure_ascii=False, indent=2), encoding="utf-8")

        # Build in three-zone library (.work/ -> html/)
        r = run(SCRIPTS / "build_html.py", work)
        self.assertIn("0 error(s)", r.stdout)
        html_name = json.loads((work / "built.json").read_text(encoding="utf-8"))["html"]
        page = (lib / "html" / html_name).read_text(encoding="utf-8")

        # 1. Back-to-bookshelf link present in library html/ build
        self.assertIn('href="../index.html"', page)
        self.assertIn("← 文献书架", page)

        # 2. Original PDF page numbers on paragraph anchors
        self.assertIn('<span class="pno">p.1</span>', page)
        self.assertIn('<span class="pno">p.2</span>', page)

        # 3. Level-2 section nav link and scrollspy attribute
        self.assertIn('<a class="sub" href="#S1b">1.1 电路拓扑</a>', page)
        self.assertIn('<section class="sec" id="S1b" data-spy="">', page)

        # 4. Row-level data-stage & data-gap attributes (present when gap exists, absent when no gap)
        self.assertIn('<div class="row" id="S1.P1" data-stage="problem" data-gap="1">', page)
        self.assertIn('<div class="row" id="S1b.P1" data-stage="evidence">', page)
        self.assertNotIn('<div class="row" id="S1b.P1" data-stage="evidence" data-gap="1">', page)
        self.assertIn('<div class="row" id="S0.K1">', page)

        # 5. Profile-specific stage options injected cleanly
        self.assertIn('<option value="evidence">设计与验证</option>', page)
        self.assertNotIn("%%STAGE_OPTIONS%%", page)

        # 6. Lightbox, gap/stage filters, dark mode CSS/button, and localStorage persistence
        self.assertIn('id="lightbox"', page)
        self.assertIn('id="filter-gap"', page)
        self.assertIn('id="filter-stage"', page)
        self.assertIn('id="toggle-dark"', page)
        self.assertIn("body.dark", page)
        self.assertIn("localStorage", page)

        # 7. Standalone build outside library html/ must NOT include ../index.html
        standalone = self.tmp / "standalone.html"
        run(SCRIPTS / "build_html.py", work, "--out", standalone)
        standalone_html = standalone.read_text(encoding="utf-8")
        self.assertNotIn("../index.html", standalone_html)

        # 8. Level-2 missing title_zh warning is preserved
        s1b_annot["title_zh"] = ""
        (work / "annot" / "S1b.json").write_text(json.dumps(s1b_annot, ensure_ascii=False, indent=2), encoding="utf-8")
        warn_check = run(SCRIPTS / "build_html.py", work, "--check")
        self.assertIn("annot/S1b.json: title_zh missing", warn_check.stdout)


class SlugAndCollisionTests(Base):
    def test_chinese_and_long_prefix_resolve_work_dir_no_collision(self):
        pdf_dir = self.tmp / "lib" / "pdf"
        pdf_dir.mkdir(parents=True)

        # Pure Chinese filenames retain readable Chinese names and never collide
        zh1 = pdf_dir / "脉冲功率综述.pdf"
        zh2 = pdf_dir / "卡尔曼滤波推导.pdf"
        zh1.write_bytes(b"%PDF-1.4\n")
        zh2.write_bytes(b"%PDF-1.4\n")

        w1 = _common.resolve_work_dir(zh1)
        w2 = _common.resolve_work_dir(zh2)
        self.assertEqual(w1.parent, self.tmp / "lib" / ".work")
        self.assertEqual(w2.parent, self.tmp / "lib" / ".work")
        self.assertEqual(w1.name, "脉冲功率综述_work")
        self.assertEqual(w2.name, "卡尔曼滤波推导_work")
        self.assertNotEqual(w1, w2)

        # Two PDFs sharing the first 45 ASCII characters get distinct work dirs once the first exists
        prefix = "AdaptiveDeadTimeControllerDesignForConverters"  # 45 chars
        self.assertEqual(len(prefix), 45)
        long1 = pdf_dir / f"{prefix}_v1.pdf"
        long2 = pdf_dir / f"{prefix}_v2.pdf"
        long1.write_bytes(b"%PDF-1.4\n")
        long2.write_bytes(b"%PDF-1.4\n")

        wl1 = _common.resolve_work_dir(long1)
        wl1.mkdir(parents=True, exist_ok=True)
        (wl1 / "source.json").write_text(
            json.dumps({"meta": {"pdf": long1.name}}, ensure_ascii=False), encoding="utf-8"
        )

        wl2 = _common.resolve_work_dir(long2)
        self.assertNotEqual(wl1, wl2)
        self.assertEqual(wl2.parent, self.tmp / "lib" / ".work")
        self.assertIn(_common.short_hash(long2.name), wl2.name)
        # Re-resolving long1 still maps back to wl1
        self.assertEqual(_common.resolve_work_dir(long1), wl1)

        # Empty/punctuation-only slug falls back cleanly
        self.assertEqual(_common.make_slug("  ---___!!!  "), "paper")


class BatchAndGlyphTests(Base):
    def work_copy(self) -> Path:
        work = self.tmp / "paper_work"
        shutil.copytree(FIXTURE, work)
        return work

    def edit_source(self, work: Path, fn):
        p = work / "source.json"
        src = json.loads(p.read_text(encoding="utf-8"))
        fn(src)
        p.write_text(json.dumps(src, ensure_ascii=False, indent=1), encoding="utf-8")

    def test_item_ranges_in_dump_and_check(self):
        out = run(SCRIPTS / "build_html.py", FIXTURE, "--dump", "S0.K1-S1.P1").stdout
        self.assertIn("[S0.K1]", out)
        self.assertIn("[S1.P1]", out)
        self.assertNotIn("[S0.P1]", out)
        self.assertNotIn("[S1.E1]", out)
        self.assertIn("[S1.E1]", run(SCRIPTS / "build_html.py", FIXTURE, "--dump", "S1.P1-S1").stdout)
        self.assertIn("0 error(s)", run(SCRIPTS / "build_html.py", FIXTURE, "--check", "--sections", "S1.P1-S2").stdout)
        self.assertNotEqual(run(SCRIPTS / "build_html.py", FIXTURE, "--dump", "S9", ok=False).returncode, 0)
        r = run(SCRIPTS / "build_html.py", FIXTURE, "--check", "--sections", "S2-S0", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("runs backwards", r.stdout + r.stderr)

    def test_long_section_is_split_into_item_batches(self):
        work = self.work_copy()
        words = "the converter keeps a short dead time at every load step"

        def grow(src):
            sec = next(s for s in src["sections"] if s["id"] == "S1")
            sec["items"] = [dict(id=f"S1.P{n}", kind="para", page=1, text=f"{words} {n}.") for n in range(1, 21)]
        self.edit_source(work, grow)
        out = run(SCRIPTS / "build_html.py", work, "--status").stdout
        self.assertIn("S1.P1-S1.P12", out)
        self.assertIn("S1.P13-S1.P20", out)
        nxt = out.split("NEXT:", 1)[1]
        self.assertIn("--dump S1.P1-S1.P12", nxt)
        self.assertIn("--merge-annot S1", nxt)
        self.assertIn("--check --sections S1.P1-S1.P12", nxt)

    def test_merge_annot_incremental_file_stdin_and_validation(self):
        work = self.work_copy()
        s1_path = work / "annot" / "S1.json"
        orig_s1 = json.loads(s1_path.read_text(encoding="utf-8"))
        s1_path.unlink()

        # Batch 1: patch file with standard section object (title_zh + first item S1.P1)
        patch1 = self.tmp / "s1_batch1.json"
        patch1.write_text(
            json.dumps(
                {
                    "section": "S1",
                    "title_zh": orig_s1["title_zh"],
                    "items": {"S1.P1": orig_s1["items"]["S1.P1"]},
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        r1 = run(SCRIPTS / "build_html.py", work, "--merge-annot", "S1", patch1)
        self.assertIn("+1 added", r1.stdout)
        merged1 = json.loads(s1_path.read_text(encoding="utf-8"))
        self.assertEqual(merged1["title_zh"], orig_s1["title_zh"])
        self.assertIn("S1.P1", merged1["items"])

        # Batch 2: stdin "-" with pure item-mapping dict (S1.E1)
        patch2_text = json.dumps({"S1.E1": orig_s1["items"]["S1.E1"]}, ensure_ascii=False)
        r2 = run(SCRIPTS / "build_html.py", work, "--merge-annot", "S1", "-", input_text=patch2_text)
        self.assertIn("+1 added", r2.stdout)
        merged2 = json.loads(s1_path.read_text(encoding="utf-8"))
        self.assertEqual(merged2["title_zh"], orig_s1["title_zh"])
        self.assertIn("S1.P1", merged2["items"])
        self.assertIn("S1.E1", merged2["items"])

        # Full check passes with 0 errors
        chk = run(SCRIPTS / "build_html.py", work, "--check")
        self.assertIn("0 error(s)", chk.stdout)

        # Snapshot before error tests to verify target file is untouched on validation failures
        before_bytes = s1_path.read_bytes()

        # Non-existent section id -> non-zero exit
        bad_sec = run(SCRIPTS / "build_html.py", work, "--merge-annot", "S99", "-", input_text="{}", ok=False)
        self.assertNotEqual(bad_sec.returncode, 0)
        self.assertEqual(s1_path.read_bytes(), before_bytes)

        # Item id belonging to another section (S0.P1) -> non-zero exit & file untouched
        bad_item_payload = json.dumps({"S0.P1": {"zh": "越界条目"}}, ensure_ascii=False)
        bad_item = run(SCRIPTS / "build_html.py", work, "--merge-annot", "S1", "-", input_text=bad_item_payload, ok=False)
        self.assertNotEqual(bad_item.returncode, 0)
        self.assertEqual(s1_path.read_bytes(), before_bytes)

    def test_fix_glyph_groups_and_replaces(self):
        work = self.work_copy()

        def damage(src):
            for sec in src["sections"]:
                for it in sec["items"]:
                    if it.get("id") in ("S0.P1", "S1.P1"):
                        it["text"] += " Load ⟨?ABCDEF:02⟩ and ⟨?ABCDEF:02⟩."
        self.edit_source(work, damage)
        r = run(SCRIPTS / "build_html.py", work, "--check", ok=False)
        self.assertIn("⟨?ABCDEF:02⟩", r.stdout + r.stderr)
        self.assertNotIn("0 error(s)", r.stdout)
        self.assertIn("fix-glyph", run(SCRIPTS / "build_html.py", work, "--status").stdout.split("NEXT:", 1)[1])
        listed = run(SCRIPTS / "extract_pdf.py", "fix-glyph", work, "--list").stdout
        self.assertIn("ABCDEF:02", listed)
        self.assertIn("x4", listed)
        self.assertNotEqual(run(SCRIPTS / "extract_pdf.py", "fix-glyph", work, "ABCDEF:03", "Ω", ok=False).returncode, 0)
        self.assertIn("replaced 4", run(SCRIPTS / "extract_pdf.py", "fix-glyph", work, "abcdef:2", "Ω").stdout)
        text = (work / "source.json").read_text(encoding="utf-8")
        self.assertNotIn("⟨?", text)
        self.assertIn("Load Ω and Ω.", text)
        self.assertIn("0 error(s)", run(SCRIPTS / "build_html.py", work, "--check").stdout)

    def test_katex_is_inlined_and_out_elsewhere_is_not_done(self):
        work = self.work_copy()
        page = self.tmp / "elsewhere" / "page.html"
        page.parent.mkdir()
        run(SCRIPTS / "build_html.py", work, "--out", page)
        html = page.read_text(encoding="utf-8")
        self.assertIn("data:font/woff2;base64,", html)
        self.assertIn("renderMathInElement", html)
        self.assertNotIn("cdnjs.cloudflare.com", html)
        self.assertFalse((work / "built.json").exists())
        run(SCRIPTS / "build_html.py", work, "--out", page, "--cdn")
        html = page.read_text(encoding="utf-8")
        self.assertIn("cdnjs.cloudflare.com/ajax/libs/KaTeX", html)
        self.assertNotIn("data:font/woff2", html)

    def test_theory_profile(self):
        work = self.work_copy()
        p = work / "annot" / "meta.json"
        meta = json.loads(p.read_text(encoding="utf-8"))
        meta["profile"] = "theory"
        p.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        page = self.tmp / "theory.html"
        r = run(SCRIPTS / "build_html.py", work, "--out", page)
        self.assertIn("0 error(s)", r.stdout)
        html = page.read_text(encoding="utf-8")
        self.assertIn("定理与主要结论", html)
        self.assertIn("证明与仿真", html)


@unittest.skipUnless(HAVE_FITZ, "pymupdf not installed")
class ExtractTests(Base):
    def test_extract_generated_pdf(self):
        pdf = self.tmp / "generated.pdf"
        make_synthetic_pdf(pdf)
        run(SCRIPTS / "extract_pdf.py", pdf)
        work = self.tmp / "generated_work"
        src = json.loads((work / "source.json").read_text(encoding="utf-8"))
        self.assertTrue(src["sections"])
        self.assertEqual(src["meta"]["pdf"], "generated.pdf")
        self.assertTrue(list((work / "pages").glob("*.png")))

    def test_extract_chinese_and_long_prefix_pdfs_no_collision(self):
        pdf_dir = self.tmp / "extract_lib" / "pdf"
        pdf_dir.mkdir(parents=True)

        zh1 = pdf_dir / "脉冲功率综述.pdf"
        zh2 = pdf_dir / "卡尔曼滤波推导.pdf"
        prefix = "AdaptiveDeadTimeControllerDesignForConverters"  # 45 identical ASCII chars
        long1 = pdf_dir / f"{prefix}_part1.pdf"
        long2 = pdf_dir / f"{prefix}_part2.pdf"

        for pdf, title in (
            (zh1, "Pulsed Power Review"),
            (zh2, "Kalman Filter Derivation"),
            (long1, "Long Prefix Paper One"),
            (long2, "Long Prefix Paper Two"),
        ):
            make_synthetic_pdf(pdf, title=title)
            run(SCRIPTS / "extract_pdf.py", pdf)

        work_root = self.tmp / "extract_lib" / ".work"
        work_dirs = sorted(p for p in work_root.iterdir() if p.is_dir())
        self.assertEqual(len(work_dirs), 4)
        self.assertTrue((work_root / "脉冲功率综述_work" / "source.json").is_file())
        self.assertTrue((work_root / "卡尔曼滤波推导_work" / "source.json").is_file())

        recorded_pdfs = {
            json.loads((d / "source.json").read_text(encoding="utf-8"))["meta"]["pdf"]
            for d in work_dirs
        }
        self.assertEqual(recorded_pdfs, {zh1.name, zh2.name, long1.name, long2.name})

    def test_extract_chinese_generated_pdf(self):
        import fitz
        pdf = self.tmp / "chinese_paper.pdf"
        doc = fitz.open()
        page = doc.new_page()
        page.insert_text((72, 72), "基于折叠滤波器的示例系统研究", fontsize=16, fontname="china-s")
        page.insert_text((72, 115), "一、引言", fontsize=13, fontname="china-s")
        page.insert_text((72, 140), "现代通信系统在复杂信道下需要快速捕获信号以降低", fontsize=10, fontname="china-s")
        page.insert_text((72, 155), "系统延迟并提升抗干扰能力。这里采用抗干扰-", fontsize=10, fontname="china-s")
        page.insert_text((72, 170), "低复杂度架构来实现稳健检测。", fontsize=10, fontname="china-s")
        page.insert_text((72, 210), "1 系统模型", fontsize=13, fontname="china-s")
        page.insert_text((72, 235), "本节建立基带接收信号的离散数学模型并分析噪声。", fontsize=10, fontname="china-s")
        doc.save(pdf)
        doc.close()

        run(SCRIPTS / "extract_pdf.py", pdf)
        work = self.tmp / "chinese-paper_work"
        src = json.loads((work / "source.json").read_text(encoding="utf-8"))
        titles = [s["title"] for s in src["sections"]]
        self.assertIn("一、引言", titles)
        self.assertIn("1 系统模型", titles)

        s_intro = next(s for s in src["sections"] if s["title"] == "一、引言")
        joined = " ".join(it.get("text", "") for it in s_intro["items"])
        self.assertIn("降低系统延迟", joined)
        self.assertNotIn("降低 系统延迟", joined)
        self.assertIn("抗干扰-低复杂度架构", joined)
        self.assertNotIn("抗干扰- 低复杂度", joined)

        # Direct join_lines checks for Chinese and English hyphenation
        import extract_pdf
        self.assertEqual(extract_pdf.join_lines("需要快速捕获", "以降低延迟"), "需要快速捕获以降低延迟")
        self.assertEqual(extract_pdf.join_lines("抗干扰-", "低复杂度"), "抗干扰-低复杂度")
        self.assertEqual(extract_pdf.join_lines("抗干扰-", "abc"), "抗干扰-abc")
        self.assertEqual(extract_pdf.join_lines("con-", "nection"), "connection")
        self.assertEqual(extract_pdf.join_lines("20-", "kV"), "20-kV")

    def test_extract_two_column_trailing_float_after_references(self):
        import fitz
        pdf = self.tmp / "trailing_float.pdf"
        doc = fitz.open()
        page = doc.new_page()  # width 595, mid ~297.5
        page.insert_text((150, 55), "Synthetic Two Column Float Paper", fontsize=15)

        # Left column (x: 48..275): body section followed by REFERENCES near column bottom
        page.insert_text((48, 95), "I. SIMULATION", fontsize=12)
        left_prose = (
            "Synthetic simulation prose fills the left column so the layout detector "
            "recognises a true two-column page with body font size ten points. "
        ) * 5
        page.insert_textbox(fitz.Rect(48, 110, 275, 420), left_prose, fontsize=10)
        page.insert_text((48, 450), "REFERENCES", fontsize=12)
        page.insert_textbox(
            fitz.Rect(48, 468, 275, 560),
            "[1] First synthetic reference entry that must be skipped by the extractor.",
            fontsize=10,
        )

        # Right column (x: 315..545): top float graphic + Fig. 1 caption, then remaining references
        shape = page.new_shape()
        shape.draw_rect(fitz.Rect(325, 95, 535, 195))
        shape.draw_line(fitz.Point(330, 180), fitz.Point(530, 110))
        shape.finish(color=(0, 0, 0), width=1.2)
        shape.commit()
        page.insert_text((320, 212), "Fig. 1. Synthetic trailing control plot.", fontsize=9)
        right_refs = (
            "[2] Second synthetic reference entry continuing in the right column below the float. "
        ) * 6
        page.insert_textbox(fitz.Rect(315, 240, 545, 620), right_refs, fontsize=10)
        doc.save(pdf)
        doc.close()

        run(SCRIPTS / "extract_pdf.py", pdf)
        work = self.tmp / "trailing-float_work"
        src = json.loads((work / "source.json").read_text(encoding="utf-8"))
        report = (work / "extract_report.txt").read_text(encoding="utf-8")

        self.assertTrue((work / "figures" / "F1.png").is_file())
        fig_ids = [it.get("id") for s in src["sections"] for it in s["items"] if it.get("kind") == "figure"]
        self.assertIn("F1", fig_ids)
        sim_sec = next(s for s in src["sections"] if "SIMULATION" in s["title"])
        self.assertIn("F1", [it.get("id") for it in sim_sec["items"]])
        all_prose = " ".join(it.get("text", "") for s in src["sections"] for it in s["items"])
        self.assertNotIn("Second synthetic reference entry", all_prose)
        self.assertIn("F1: floated into references region", report)


class PackagingTests(Base):
    def test_package(self):
        r = run(ROOT / "tools" / "package.py", "--out", self.tmp)
        zips = list(self.tmp.glob("paper-annotated-html-*.zip"))
        self.assertEqual(len(zips), 1, r.stdout)
        names = zipfile.ZipFile(zips[0]).namelist()
        self.assertIn("paper-annotated-html/SKILL.md", names)
        self.assertIn("paper-annotated-html/scripts/_common.py", names)
        self.assertIn("paper-annotated-html/scripts/organize_papers.py", names)
        self.assertIn("paper-annotated-html/assets/library_template.html", names)
        self.assertIn("paper-annotated-html/assets/katex/katex.min.js", names)
        self.assertFalse([n for n in names if "/evals/" in n or "__pycache__" in n])

    def test_install_link_and_copy(self):
        listed = run(ROOT / "install.py", "--list").stdout
        self.assertIn("agents", listed)
        skills = self.tmp / "skills"
        target = skills / "paper-annotated-html"
        # runs before the temp dir is deleted, so a leftover junction is never followed into the repo
        self.addCleanup(run, ROOT / "install.py", "--dest", skills, "--uninstall", ok=False)
        run(ROOT / "install.py", "--dest", skills)
        self.assertTrue((target / "SKILL.md").is_file())
        self.assertIn("已是最新", run(ROOT / "install.py", "--dest", skills).stdout)
        run(ROOT / "install.py", "--dest", skills, "--copy")
        self.assertTrue((target / ".installed-by-paper-annotated-html").is_file())
        self.assertFalse((target / "evals").exists())
        run(ROOT / "install.py", "--dest", skills, "--uninstall")
        self.assertFalse(target.exists())
        self.assertTrue((ROOT / "paper-annotated-html" / "SKILL.md").is_file())


class QualityCheckTests(Base):
    def work_copy(self) -> Path:
        work = self.tmp / "qc_work"
        shutil.copytree(FIXTURE, work)
        return work

    def _edit_json(self, path: Path, fn):
        data = json.loads(path.read_text(encoding="utf-8"))
        fn(data)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def test_missing_numbers_warning_trigger_and_clean(self):
        work = self.work_copy()
        self._edit_json(
            work / "source.json",
            lambda s: s["sections"][0]["items"][0].__setitem__(
                "text",
                "This synthetic paper tests 1,200 cycles at 98.1% peak efficiency with 1.5e-3 ripple and 0.05 error.",
            ),
        )
        # Missing 1,200 and 98.1% -> warning triggers
        self._edit_json(
            work / "annot" / "S0.json",
            lambda a: a["items"]["S0.P1"].update(
                hl=[["peak efficiency", "blue"]],
                zh="这篇示例论文在纹波为 1.5e-3、误差为 0.05 的条件下完成了多轮循环测试并取得了较高的峰值效率。",
            ),
        )
        r = run(SCRIPTS / "build_html.py", work, "--check")
        self.assertIn("0 error(s)", r.stdout)
        self.assertIn("translation misses number(s)", r.stdout)
        self.assertIn("1200", r.stdout)
        self.assertIn("98.1%", r.stdout)

        # Fullwidth digits, scientific LaTeX, and normalised % -> no missing-number warning
        self._edit_json(
            work / "annot" / "S0.json",
            lambda a: a["items"]["S0.P1"].__setitem__(
                "zh",
                r"这篇示例论文完成了 １２００ 次循环测试，在纹波为 \(1.5 \times 10^{-3}\)、误差为 0.05 的条件下达到 98.1％ 峰值效率。",
            ),
        )
        r_ok = run(SCRIPTS / "build_html.py", work, "--check")
        self.assertNotIn("translation misses number(s)", r_ok.stdout)

    def test_hedging_warning_trigger_and_clean(self):
        work = self.work_copy()
        self._edit_json(
            work / "source.json",
            lambda s: s["sections"][1]["items"][0].__setitem__(
                "text",
                "These preliminary measurements suggest that adaptive dead time may reduce light-load conduction loss.",
            ),
        )
        # Dropped hedging -> warning triggers
        self._edit_json(
            work / "annot" / "S1.json",
            lambda a: a["items"]["S1.P1"].update(
                hl=[["adaptive dead time", "red"], ["reduce light-load conduction loss", "purple"]],
                zh="这些测量结果证明自适应死区时间能够显著降低轻载时的导通损耗，并改善整体变换器效率表现。",
            ),
        )
        r = run(SCRIPTS / "build_html.py", work, "--check")
        self.assertIn("English uses hedging", r.stdout)

        # Hedging preserved -> no hedging warning
        self._edit_json(
            work / "annot" / "S1.json",
            lambda a: a["items"]["S1.P1"].__setitem__(
                "zh",
                "这些初步测量结果表明，自适应死区时间可能降低轻载时的导通损耗，并改善整体变换器效率表现。",
            ),
        )
        r_ok = run(SCRIPTS / "build_html.py", work, "--check")
        self.assertNotIn("English uses hedging", r_ok.stdout)

        # Month "May 2026" alone must not trigger hedging warning
        self._edit_json(
            work / "source.json",
            lambda s: s["sections"][1]["items"][0].__setitem__(
                "text",
                "In May 2026 the prototype ran continuously for ten hours at full load without thermal shutdown.",
            ),
        )
        self._edit_json(
            work / "annot" / "S1.json",
            lambda a: a["items"]["S1.P1"].update(
                hl=[["thermal shutdown", "red"], ["ran continuously", "purple"]],
                zh="2026 年 5 月，该样机在满载条件下连续运行了十小时，期间未发生过热关断。",
            ),
        )
        r_may = run(SCRIPTS / "build_html.py", work, "--check")
        self.assertNotIn("English uses hedging", r_may.stdout)

    def test_glossary_consistency_warning_trigger_and_threshold(self):
        work = self.work_copy()
        # Ensure all 3 paragraphs contain "dead time" and only 2 miss "死区时间" -> no warning (threshold > 2)
        self._edit_json(
            work / "source.json",
            lambda s: (
                s["sections"][0]["items"][0].__setitem__(
                    "text", "This paper proposes a dead time controller for a small buck converter."
                ),
                s["sections"][1]["items"][0].__setitem__(
                    "text", "Fixed dead time wastes energy because the body diode conducts longer than needed."
                ),
                s["sections"][2]["items"][0].__setitem__(
                    "text", "Adaptive dead time improves efficiency on one prototype, but lacks temperature testing."
                ),
            ),
        )
        self._edit_json(
            work / "annot" / "S0.json",
            lambda a: a["items"]["S0.P1"].update(
                hl=[["dead time controller", "yellow"], ["small buck converter", "blue"]],
                zh="本文为小型降压变换器提出了一种间隔控制器，用于提升轻载工况下的运行表现。",
            ),
        )
        self._edit_json(
            work / "annot" / "S1.json",
            lambda a: a["items"]["S1.P1"].update(
                hl=[["body diode conducts longer", "red"], ["wastes energy", "purple"]],
                zh="固定关断间隔会浪费能量，因为体二极管导通时间过长，增加了额外损耗。",
            ),
        )
        self._edit_json(
            work / "annot" / "S2.json",
            lambda a: a["items"]["S2.P1"].update(
                hl=[["lacks temperature testing", "green"]],
                zh="自适应死区时间在一台样机上提高了效率，但仍缺少不同温度下的对比测试。",
            ),
        )
        r_two = run(SCRIPTS / "build_html.py", work, "--check")
        self.assertNotIn("inconsistently translated", r_two.stdout)

        # Make the 3rd paragraph also drop "死区时间" -> 3 misses (> 2) triggers warning
        self._edit_json(
            work / "annot" / "S2.json",
            lambda a: a["items"]["S2.P1"].__setitem__(
                "zh", "自适应间隔控制在一台样机上提高了效率，但仍缺少不同温度下的对比测试。"
            ),
        )
        r_three = run(SCRIPTS / "build_html.py", work, "--check")
        self.assertIn("glossary term 'dead time'", r_three.stdout)
        self.assertIn("inconsistently translated in 3 paragraphs", r_three.stdout)

    def test_low_gap_ratio_warning_trigger_and_clean(self):
        work = self.work_copy()
        # Default fixture has 1/3 = 33.3% gap -> no warning
        r_ok = run(SCRIPTS / "build_html.py", work, "--check")
        self.assertNotIn("paragraphs have a gap note", r_ok.stdout)

        # Remove the only gap (keep craft so note is valid) -> 0/3 = 0% < 20% warns
        self._edit_json(
            work / "annot" / "S1.json",
            lambda a: a["items"]["S1.P1"]["note"].update(
                gap="",
                craft="用体二极管导通时长直接引出逐周期测量开关节点的动机。",
            ),
        )
        r_low = run(SCRIPTS / "build_html.py", work, "--check")
        self.assertIn("0 error(s)", r_low.stdout)
        self.assertIn("only 0/3 (0%) paragraphs have a gap note (< 20%)", r_low.stdout)

    def test_cliche_warning_trigger_and_clean(self):
        work = self.work_copy()
        r_ok = run(SCRIPTS / "build_html.py", work, "--check")
        self.assertNotIn("uses generic cliché", r_ok.stdout)

        self._edit_json(
            work / "annot" / "S0.json",
            lambda a: a["items"]["S0.P1"]["note"].__setitem__("craft", "本段逻辑清晰，论证有力，数据充分。"),
        )
        r_bad = run(SCRIPTS / "build_html.py", work, "--check")
        self.assertIn("0 error(s)", r_bad.stdout)
        self.assertIn("uses generic cliché", r_bad.stdout)
        self.assertIn("逻辑清晰", r_bad.stdout)

    def test_later_batches_shorter_warning_trigger_and_clean(self):
        work = self.work_copy()
        # Expand S1 into 20 paragraphs -> splits into 2 batches (12 + 8)
        def grow_src(src):
            sec = next(s for s in src["sections"] if s["id"] == "S1")
            sec["items"] = [
                {
                    "id": f"S1.P{n}",
                    "kind": "para",
                    "page": 1,
                    "text": f"The adaptive converter stage measures switching node ringing during interval {n} to shorten conduction loss.",
                }
                for n in range(1, 21)
            ] + [sec["items"][1]]  # keep S1.E1
        self._edit_json(work / "source.json", grow_src)

        long_role = "通过测量开关节点振铃并按周期缩短体二极管导通时间，为后续第 2 节效率测试建立损耗模型基础。"
        long_craft = "把硬件开关波形特征与轻载导通损耗直接挂钩，避免空泛描述控制收益。"
        short_role = "补充说明。"
        short_craft = "承接上文。"

        def write_s1(short_later: bool):
            items = {
                "S1.E1": {
                    "latex": "P_{loss} = V_f \\, I \\, t_d \\, f_s",
                    "zh": "死区损耗与二极管压降、电流、死区时长和开关频率成正比。",
                }
            }
            for n in range(1, 21):
                is_later = short_later and n > 12
                note = {
                    "func": "说明损耗机理",
                    "role": short_role if is_later else f"{long_role}（步骤 {n}）",
                    "craft": f"{short_craft}（{n}）" if is_later else f"{long_craft}（条目 {n}）",
                    "stage": "evidence",
                }
                if n % 4 == 1:
                    note["gap"] = "未交代寄生电感波动对测量精度的影响。" if not is_later else "缺误差分析。"
                items[f"S1.P{n}"] = {
                    "hl": [["switching node ringing", "red"], ["shorten conduction loss", "purple"]],
                    "zh": f"该自适应变换器级在区间 {n} 内测量开关节点振铃，以缩短体二极管导通损耗。",
                    "note": note,
                }
            (work / "annot" / "S1.json").write_text(
                json.dumps({"section": "S1", "title_zh": "引言", "items": items}, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

        write_s1(short_later=True)
        r_bad = run(SCRIPTS / "build_html.py", work, "--check")
        self.assertIn("0 error(s)", r_bad.stdout)
        self.assertIn("later batches have shorter notes", r_bad.stdout)

        write_s1(short_later=False)
        r_ok = run(SCRIPTS / "build_html.py", work, "--check")
        self.assertIn("0 error(s)", r_ok.stdout)
        self.assertNotIn("later batches have shorter notes", r_ok.stdout)

    def test_note_unknown_item_id_error_trigger_and_clean(self):
        work = self.work_copy()
        # Valid reference + F1 score + inline math \(F9\) -> 0 errors
        self._edit_json(
            work / "annot" / "S1.json",
            lambda a: a["items"]["S1.P1"]["note"].__setitem__(
                "gap", r"没有说明测量延迟，作者在 S2.P1 部分回应；若看 F1 分数或公式 \(F9\) 亦未给出量化。"
            ),
        )
        r_ok = run(SCRIPTS / "build_html.py", work, "--check")
        self.assertIn("0 error(s)", r_ok.stdout)

        # Invalid reference S9.P9 and F99 -> errors (exit code 1)
        self._edit_json(
            work / "annot" / "S1.json",
            lambda a: a["items"]["S1.P1"]["note"].__setitem__(
                "gap", "作者在 S9.P9 和 F99 讨论了该问题，但缺少量化数据。"
            ),
        )
        r_err = run(SCRIPTS / "build_html.py", work, "--check", ok=False)
        self.assertNotEqual(r_err.returncode, 0)
        self.assertIn("references unknown item id 'S9.P9'", r_err.stdout)
        self.assertIn("references unknown item id 'F99'", r_err.stdout)

    def test_outline_and_stats_summary_line(self):
        work = self.work_copy()
        # Make S0.P1 have a >25-word first sentence and add a synthetic figure caption to test --outline
        long_sent = " ".join(f"word{i}" for i in range(1, 35)) + ". Second sentence should not appear."
        self._edit_json(
            work / "source.json",
            lambda s: (
                s["sections"][0]["items"][0].__setitem__("text", long_sent),
                s["sections"][1]["items"].append(
                    {"id": "F1", "kind": "figure", "page": 1, "image": "figures/F1.png", "caption": "Fig. 1. Measured efficiency curve."}
                ),
            ),
        )
        out = run(SCRIPTS / "build_html.py", work, "--outline").stdout
        self.assertIn("## [S0] Abstract", out)
        self.assertIn("word25…", out)
        self.assertNotIn("word26", out)
        self.assertNotIn("Second sentence", out)
        self.assertIn("[F1] (figure) Fig. 1. Measured efficiency curve.", out)
        self.assertIn("[S1.E1] (equation) (1)", out)

        # Stats summary line on --check
        chk = run(SCRIPTS / "build_html.py", FIXTURE, "--check").stdout
        self.assertIn("stats: paras=3 gap=33.3% (1/3) colors=yellow:1,red:1,blue:1,green:1,purple:1 zh_ratio_median=", chk)

    def test_p1fix_citation_numbers_merged_no_warning(self):
        work = self.work_copy()
        self._edit_json(
            work / "source.json",
            lambda s: s["sections"][0]["items"][0].__setitem__(
                "text",
                "In [14], [15], [16], [17], and [18], fault detectors monitor actuator health for a small converter.",
            ),
        )
        self._edit_json(
            work / "annot" / "S0.json",
            lambda a: a["items"]["S0.P1"].update(
                hl=[["fault detectors", "blue"]],
                zh="在 [14]–[18] 中，故障检测器用于监测小型变换器的执行器健康状态。",
            ),
        )
        r = run(SCRIPTS / "build_html.py", work, "--check")
        self.assertIn("0 error(s)", r.stdout)
        self.assertNotIn("translation misses number(s)", r.stdout)

    def test_p1fix_math_garble_numbers_no_warning(self):
        work = self.work_copy()
        self._edit_json(
            work / "source.json",
            lambda s: s["sections"][1]["items"][0].__setitem__(
                "text",
                "With sum Pij−=11 (∂αi−1)/(∂xj) and statistic PNk=−01, the converter reaches 94.5% at 120 Hz.",
            ),
        )
        self._edit_json(
            work / "annot" / "S1.json",
            lambda a: a["items"]["S1.P1"].update(
                hl=[["94.5% at 120 Hz", "blue"]],
                zh=r"结合求和式 \(\sum_{j=1}^{i-1} \partial\alpha_{i-1}/\partial x_j\) 与统计量 \(\sum_{k=0}^{N-1}\)，变换器在 \(120\text{ Hz}\) 下达到 \(94.5\%\) 效率。",
            ),
        )
        r = run(SCRIPTS / "build_html.py", work, "--check")
        self.assertIn("0 error(s)", r.stdout)
        self.assertNotIn("translation misses number(s)", r.stdout)

    def test_p1fix_may_could_passive_and_we_may_no_warning(self):
        work = self.work_copy()
        self._edit_json(
            work / "source.json",
            lambda s: s["sections"][1]["items"][0].__setitem__(
                "text",
                "Down-converted signals may be generated by a mixer, the two estimates may, however, be optimally combined, and a loop could, in principle, be adopted. We may also note that the filter stays stable.",
            ),
        )
        self._edit_json(
            work / "annot" / "S1.json",
            lambda a: a["items"]["S1.P1"].update(
                hl=[["Down-converted signals", "red"], ["stays stable", "purple"]],
                zh="下变频信号由混频器生成，该曲线按线性方式近似，并采用闭环结构。还需指出，该滤波器保持稳定。",
            ),
        )
        r = run(SCRIPTS / "build_html.py", work, "--check")
        self.assertIn("0 error(s)", r.stdout)
        self.assertNotIn("English uses hedging", r.stdout)

    def test_p1fix_tight_hedge_zh_catches_ordinary_words(self):
        work = self.work_copy()
        self._edit_json(
            work / "source.json",
            lambda s: s["sections"][1]["items"][0].__setitem__(
                "text",
                "This modification might degrade stability under sudden load changes.",
            ),
        )
        # Uses ordinary words (提出、建议、通常、可用于) that must NOT satisfy hedging check
        self._edit_json(
            work / "annot" / "S1.json",
            lambda a: a["items"]["S1.P1"].update(
                hl=[["degrade stability", "green"]],
                zh="本文提出并建议该方法通常可用于突发负载变化，但会导致稳定性下降。",
            ),
        )
        r = run(SCRIPTS / "build_html.py", work, "--check")
        self.assertIn("0 error(s)", r.stdout)
        self.assertIn("English uses hedging", r.stdout)

    def test_p1fix_true_positive_seems_satisfactory_still_warns(self):
        work = self.work_copy()
        self._edit_json(
            work / "source.json",
            lambda s: s["sections"][2]["items"][0].__setitem__(
                "text",
                "Tracking performance in noise and multipath seems satisfactory on this prototype.",
            ),
        )
        self._edit_json(
            work / "annot" / "S2.json",
            lambda a: a["items"]["S2.P1"].update(
                hl=[["seems satisfactory", "green"]],
                zh="该样机在噪声与多径环境下的跟踪性能令人满意。",
            ),
        )
        r = run(SCRIPTS / "build_html.py", work, "--check")
        self.assertIn("0 error(s)", r.stdout)
        self.assertIn("English uses hedging", r.stdout)

    def test_p1fix_true_positive_decimal_302_vs_30_still_warns(self):
        work = self.work_copy()
        self._edit_json(
            work / "source.json",
            lambda s: s["sections"][0]["items"][0].__setitem__(
                "text",
                "Under the narrowband assumption, the variance bound scales by a factor of 3.02 relative to the baseline.",
            ),
        )
        self._edit_json(
            work / "annot" / "S0.json",
            lambda a: a["items"]["S0.P1"].update(
                hl=[["factor of 3.02", "blue"]],
                zh="在窄带假设下，方差下界相对基准方案按 3.0 的因子缩放。",
            ),
        )
        r = run(SCRIPTS / "build_html.py", work, "--check")
        self.assertIn("0 error(s)", r.stdout)
        self.assertIn("translation misses number(s)", r.stdout)
        self.assertIn("3.02", r.stdout)

    def test_p4fix_sentence_final_numbers_detected(self):
        miss = build_html.missing_numbers(
            "COVID-19 cases rose by 35% in 2021.",
            "该疾病病例数量在当年大幅上升。",
        )
        self.assertIn("2021", miss)
        self.assertIn("35%", miss)

        miss_p = build_html.missing_numbers(
            "The difference was statistically significant at p = 0.03.",
            "该差异具有统计学显著性。",
        )
        self.assertIn("0.03", miss_p)

        # Dotted version/section numbers like 1.2.3 must still not be split into partial numbers
        self.assertEqual(
            build_html.missing_numbers("See version 1.2.3 for details.", "详见该版本说明。"),
            [],
        )

    def test_p4fix_garble_prefix_requires_two_operators(self):
        for expr, expected in (
            ("We tested N=1200 samples.", "1200"),
            ("The test yielded p=0.03 across runs.", "0.03"),
            ("We set K=2.5 in the filter.", "2.5"),
            ("The bandwidth is B=8 MHz for this channel.", "8"),
        ):
            miss = build_html.missing_numbers(expr, "该段译文省略了对应的参数取值。")
            self.assertIn(expected, miss, f"{expr!r} should report missing {expected!r}")

        # Garble with two consecutive operators (normalized − -> -) must still be ignored
        garble_miss = build_html.missing_numbers(
            "With sum Pij−=11 and statistic PNk=−01, the converter stays stable.",
            "结合求和式与统计量，变换器保持稳定。",
        )
        self.assertEqual(garble_miss, [])

    def test_p4fix_non_hedge_modal_uses_procedural_whitelist(self):
        for expr in (
            "The drift may be caused by temperature changes.",
            "The estimator may be biased under multipath.",
            "This discrepancy could be explained by quantization noise.",
            "The offset may be attributed to clock jitter.",
        ):
            self.assertTrue(build_html.find_en_hedges(expr), f"{expr!r} must be detected as hedging")

        for expr in (
            "Down-converted signals may be generated by a mixer.",
            "The spectrum could be computed via an FFT.",
            "We may also note that the filter stays stable.",
            "As may be seen from the waveform, the loop locks cleanly.",
        ):
            self.assertEqual(build_html.find_en_hedges(expr), [], f"{expr!r} must remain excluded")

        # End-to-end check: epistemic passive triggers warning when Chinese drops hedging
        work = self.work_copy()
        self._edit_json(
            work / "source.json",
            lambda s: s["sections"][1]["items"][0].__setitem__(
                "text",
                "This residual error may be caused by thermal drift and could be explained by gate delay.",
            ),
        )
        self._edit_json(
            work / "annot" / "S1.json",
            lambda a: a["items"]["S1.P1"].update(
                hl=[["residual error", "red"], ["thermal drift", "purple"]],
                zh="该残余误差由热漂移引起，并由栅极延迟解释。",
            ),
        )
        r = run(SCRIPTS / "build_html.py", work, "--check")
        self.assertIn("0 error(s)", r.stdout)
        self.assertIn("English uses hedging", r.stdout)

    def test_p5pre_procedural_whitelist_and_existential_there_may_be(self):
        for expr in (
            "A dual-loop architecture may be employed to track the subcarrier.",
            "The receiver may be structured as two coupled stages.",
            "A tighter bound could, in principle, be established using this lemma.",
            "The correlation matrix may be expanded into four sub-blocks.",
            "There may be 'sine-BOC' or 'cosine-BOC'.",
            "In high-order modulation, there may be several secondary peaks.",
        ):
            self.assertEqual(build_html.find_en_hedges(expr), [], f"{expr!r} must not trigger hedging")

        # Existing true positives must remain detected
        for expr in (
            "The drift may be caused by temperature changes.",
            "Tracking performance in noise seems satisfactory.",
            "This discrepancy could be explained by quantization noise.",
        ):
            self.assertTrue(build_html.find_en_hedges(expr), f"{expr!r} must still trigger hedging")

    def test_p5pre_hedge_zh_principle_and_benke(self):
        # 1. "原则上" satisfies HEDGE_ZH even when English hedging is detected
        en_princ = "This method could, in principle, outperform the conventional correlator."
        self.assertTrue(build_html.find_en_hedges(en_princ))
        errors, warnings = [], []
        build_html.check_zh("该方法原则上优于传统相关器。", en_princ, "S1/S1.P1", errors, warnings)
        self.assertFalse(any("hedging" in w for w in warnings), warnings)

        # Also check the exact "could, in principle, be established" + "原则上" pair
        errors, warnings = [], []
        build_html.check_zh(
            "原则上可通过分段构造实现该界限。",
            "This bound could, in principle, be established by piecewise construction.",
            "S1/S1.P1",
            errors,
            warnings,
        )
        self.assertFalse(any("hedging" in w for w in warnings), warnings)

        # 2. "本可" satisfies HEDGE_ZH for counterfactual "could otherwise"
        en_exploit = "The loop could otherwise exploit the extra bandwidth to reduce jitter."
        self.assertTrue(build_html.find_en_hedges(en_exploit))
        errors, warnings = [], []
        build_html.check_zh("环路本可利用额外带宽来降低抖动。", en_exploit, "S1/S1.P1", errors, warnings)
        self.assertFalse(any("hedging" in w for w in warnings), warnings)

        # Dropping "本可" / hedging must still trigger warning
        errors, warnings = [], []
        build_html.check_zh("环路利用额外带宽来降低抖动。", en_exploit, "S1/S1.P1", errors, warnings)
        self.assertTrue(any("hedging" in w for w in warnings), warnings)

    def test_inline_math_variables_deducted_from_length_ratio(self):
        en_math = (
            "where x_i in R represents the system states, u in R is the control input, "
            "and y = x_1 is the system output. The functions f_i and g_i are assumed to be known and smooth."
        )
        zh_full = (
            r"其中 \( x_i \in \mathbb{R} \) 表示系统状态，\( u \in \mathbb{R} \) 为控制输入，"
            r"\( y = x_1 \) 为系统输出。函数 \( f_i \) 与 \( g_i \) 假设为已知且光滑。"
        )
        errors, warnings = [], []
        build_html.check_zh(zh_full, en_math, "S2/S2.P2", errors, warnings)
        self.assertEqual(errors, [])
        self.assertFalse(any("translation looks short" in w for w in warnings), warnings)

        # Genuine omission in the same math-heavy sentence must still warn
        zh_omitted = r"其中 \( x_i \in \mathbb{R} \) 表示状态。"
        errors2, warnings2 = [], []
        build_html.check_zh(zh_omitted, en_math, "S2/S2.P2", errors2, warnings2)
        self.assertTrue(any("translation looks short" in w for w in warnings2), warnings2)


class WidgetTests(Base):
    def work_with_min_widget(self) -> Path:
        work = self.tmp / "widget_work"
        shutil.copytree(FIXTURE, work)
        wdir = work / "annot" / "widgets"
        wdir.mkdir(parents=True)
        (wdir / "shared.css").write_text(".w-demo-svg { border: 1px solid var(--rule); }\n", encoding="utf-8")
        (wdir / "shared.js").write_text("window.PAH_TEST_SHARED = true;\n", encoding="utf-8")
        (wdir / "lab-1.html").write_text(
            '<div class="widget-main">'
            '<div class="widget-controls"><button type="button" id="lab-1-btn">Toggle</button></div>'
            '<svg id="lab-1-svg" class="w-demo-svg" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 40">'
            '<rect id="lab-1-bar" x="10" y="10" width="40" height="20" fill="currentColor" /></svg>'
            '</div>'
            '<div class="widget-notes"><p>该图演示公式 \\(P_{loss}\\) 与死区时长 \\(t_d\\) 的线性关系。</p></div>',
            encoding="utf-8",
        )
        (wdir / "lab-1.js").write_text(
            "var btn = document.getElementById('lab-1-btn');\n"
            "var bar = document.getElementById('lab-1-bar');\n"
            "if (btn && bar) btn.addEventListener('click', function () { bar.setAttribute('width', '90'); });\n",
            encoding="utf-8",
        )
        manifest = [
            {
                "id": "lab-1",
                "after": "S1.E1",
                "title": "死区损耗线性演示",
                "refs": ["S1.P1", "S1.E1"],
                "color": "blue",
                "html": "widgets/lab-1.html",
                "js": "widgets/lab-1.js",
                "notes_layout": "side",
            }
        ]
        (work / "annot" / "widgets.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return work

    def test_minimal_widget_insertion_links_and_isolation(self):
        work = self.work_with_min_widget()
        r = run(SCRIPTS / "build_html.py", work)
        self.assertIn("0 error(s), 0 warning(s)", r.stdout)

        marker = json.loads((work / "built.json").read_text(encoding="utf-8"))
        page = (work.parent / marker["html"]).read_text(encoding="utf-8")

        # Inserted immediately after S1.E1 row and before S2 section
        pos_e1 = page.index('id="S1.E1"')
        pos_w1 = page.index('<article class="widget-row c-blue" id="lab-1" data-after="S1.E1">')
        pos_s2 = page.index('<section class="sec" id="S2"')
        self.assertLess(pos_e1, pos_w1)
        self.assertLess(pos_w1, pos_s2)

        # Bidirectional links: jump pills on S1.P1 and S1.E1, plus back-links in widget header
        self.assertIn('class="widget-jump" href="#lab-1">▶ 交互图解：死区损耗线性演示</a>', page)
        self.assertIn('<span class="widget-refs">对应原文：<a href="#S1.P1">S1.P1</a><a href="#S1.E1">S1.E1</a></span>', page)

        # Top nav dropdown present
        self.assertIn('id="widget-nav-btn"', page)
        self.assertIn('<a href="#lab-1">死区损耗线性演示</a>', page)

        # Shared CSS/JS + IIFE isolated widget JS + layout-side
        self.assertIn(".w-demo-svg", page)
        self.assertIn("window.PAH_TEST_SHARED = true;", page)
        self.assertIn('data-widget="lab-1"', page)
        self.assertIn("layout-side", page)
        self.assertNotIn("%%WIDGET_CSS%%", page)
        self.assertNotIn("%%WIDGET_JS%%", page)
        self.assertNotIn("%%WIDGET_NAV%%", page)

        # Status does not count widgets as pending items
        st = run(SCRIPTS / "build_html.py", work, "--status").stdout
        self.assertIn("annotated: 4/4 items", st)

    def test_widget_validation_errors(self):
        work = self.work_with_min_widget()
        mp = work / "annot" / "widgets.json"
        # Bad after + bad ref + missing html + duplicate id
        bad_manifest = [
            {
                "id": "lab-1",
                "after": "S9.P9",
                "title": "坏挂靠",
                "refs": ["S9.P1"],
                "html": "widgets/missing.html",
            },
            {
                "id": "lab-1",
                "after": "S1.E1",
                "title": "重复 ID",
                "refs": [],
                "html": "widgets/lab-1.html",
            },
        ]
        mp.write_text(json.dumps(bad_manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        r = run(SCRIPTS / "build_html.py", work, "--check", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("'after' references unknown item id 'S9.P9'", r.stdout)
        self.assertIn("'refs' references unknown id 'S9.P1'", r.stdout)
        self.assertIn("html file missing (widgets/missing.html)", r.stdout)
        self.assertIn("duplicate widget id 'lab-1'", r.stdout)

    def test_widget_warnings_external_url_dom_conflict_and_crowded_after(self):
        work = self.work_with_min_widget()
        wdir = work / "annot" / "widgets"
        # Add an external CDN script link in lab-2.html and duplicate DOM id "lab-1-btn", plus 3 widgets on S1.E1
        (wdir / "lab-2.html").write_text(
            '<div class="widget-main"><button id="lab-1-btn">Dup</button>'
            '<img src="https://example.com/chart.png" alt="ext"></div>',
            encoding="utf-8",
        )
        (wdir / "lab-3.html").write_text('<div class="widget-main"><p>静态卡片</p></div>', encoding="utf-8")
        manifest = [
            {"id": "lab-1", "after": "S1.E1", "title": "图一", "refs": ["S1.E1"], "html": "widgets/lab-1.html", "js": "widgets/lab-1.js"},
            {"id": "lab-2", "after": "S1.E1", "title": "图二", "refs": [], "html": "widgets/lab-2.html", "notes_layout": "below"},
            {"id": "lab-3", "after": "S1.E1", "title": "图三", "refs": [], "html": "widgets/lab-3.html", "notes_layout": "below"},
        ]
        (work / "annot" / "widgets.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        r = run(SCRIPTS / "build_html.py", work, "--check")
        self.assertIn("0 error(s)", r.stdout)
        self.assertIn("contains external URL (https://example.com/chart.png)", r.stdout)
        self.assertIn("DOM id 'lab-1-btn'", r.stdout)
        self.assertIn("3 widgets attached after 'S1.E1'", r.stdout)
        # Standard SVG namespace http://www.w3.org/2000/svg in lab-1.html must NOT trigger external URL warning
        self.assertNotIn("w3.org", r.stdout)


class EvalMetricsTests(Base):
    EVALS = ROOT / "paper-annotated-html" / "evals"
    GRADER = EVALS / "grade_metrics.py"

    def test_grade_metrics_pass_and_require_built(self):
        work = self.tmp / "grade_work"
        shutil.copytree(FIXTURE, work)

        # Passes on fixture with matching profile
        r = run(self.GRADER, work, "--profile", "design")
        data = json.loads(r.stdout)
        self.assertTrue(data["passed"])
        self.assertEqual(data["errors"], 0)
        self.assertEqual(data["stats"]["paras"], 3)
        self.assertTrue(data["checks"]["zero_errors"]["passed"])
        self.assertTrue(data["checks"]["gap_ratio"]["passed"])
        self.assertTrue(data["checks"]["all_colors_used"]["passed"])
        self.assertTrue(data["checks"]["zh_ratio_median"]["passed"])
        self.assertTrue(data["checks"]["profile"]["passed"])

        # --require-built fails before building, passes after full build
        r_nobuild = run(self.GRADER, work, "--require-built", ok=False)
        self.assertEqual(r_nobuild.returncode, 1)
        self.assertFalse(json.loads(r_nobuild.stdout)["checks"]["built"]["passed"])

        run(SCRIPTS / "build_html.py", work)
        r_built = run(self.GRADER, work, "--profile", "design", "--require-built")
        self.assertTrue(json.loads(r_built.stdout)["passed"])

    def test_grade_metrics_fail_conditions_and_widget_placement(self):
        work = self.tmp / "grade_fail_work"
        shutil.copytree(FIXTURE, work)

        # Wrong profile -> fails
        r_prof = run(self.GRADER, work, "--profile", "theory", ok=False)
        self.assertEqual(r_prof.returncode, 1)
        self.assertFalse(json.loads(r_prof.stdout)["checks"]["profile"]["passed"])

        # Missing gap (< 20%) and missing green color -> both fail
        s1_p = work / "annot" / "S1.json"
        s1 = json.loads(s1_p.read_text(encoding="utf-8"))
        s1["items"]["S1.P1"]["note"].update(gap="", craft="用体二极管导通时长引出控制需求。")
        s1_p.write_text(json.dumps(s1, ensure_ascii=False, indent=2), encoding="utf-8")

        s2_p = work / "annot" / "S2.json"
        s2 = json.loads(s2_p.read_text(encoding="utf-8"))
        s2["items"]["S2.P1"]["hl"] = []
        s2_p.write_text(json.dumps(s2, ensure_ascii=False, indent=2), encoding="utf-8")

        r_fail = run(self.GRADER, work, ok=False)
        self.assertEqual(r_fail.returncode, 1)
        d_fail = json.loads(r_fail.stdout)
        self.assertFalse(d_fail["passed"])
        self.assertFalse(d_fail["checks"]["gap_ratio"]["passed"])
        self.assertFalse(d_fail["checks"]["all_colors_used"]["passed"])

        # Allowing missing colors + 0 min gap passes
        r_relaxed = run(self.GRADER, work, "--min-gap-ratio", "0", "--allow-missing-colors")
        self.assertTrue(json.loads(r_relaxed.stdout)["passed"])

        # Widget placement check: after="S0.P1" precedes first ref "S1.P1" -> fails; after="S1.E1" -> passes
        wdir = work / "annot" / "widgets"
        wdir.mkdir(parents=True)
        (wdir / "lab-1.html").write_text('<div class="widget-main"><svg viewBox="0 0 10 10"></svg></div>', encoding="utf-8")
        mp = work / "annot" / "widgets.json"
        mp.write_text(
            json.dumps([{"id": "lab-1", "after": "S0.P1", "title": "示例", "refs": ["S1.P1", "S1.E1"], "html": "widgets/lab-1.html"}]),
            encoding="utf-8",
        )
        r_wbad = run(self.GRADER, work, "--min-gap-ratio", "0", "--allow-missing-colors", "--require-widgets", ok=False)
        self.assertEqual(r_wbad.returncode, 1)
        self.assertFalse(json.loads(r_wbad.stdout)["checks"]["widgets_placement"]["passed"])

        mp.write_text(
            json.dumps([{"id": "lab-1", "after": "S1.E1", "title": "示例", "refs": ["S1.P1", "S1.E1"], "html": "widgets/lab-1.html"}]),
            encoding="utf-8",
        )
        r_wok = run(self.GRADER, work, "--min-gap-ratio", "0", "--allow-missing-colors", "--require-widgets")
        self.assertTrue(json.loads(r_wok.stdout)["checks"]["widgets_placement"]["passed"])

    def test_p4fix_widget_placement_rules(self):
        work = self.tmp / "grade_widget_rules_work"
        shutil.copytree(FIXTURE, work)
        wdir = work / "annot" / "widgets"
        wdir.mkdir(parents=True)
        (wdir / "lab-1.html").write_text('<div class="widget-main"><svg viewBox="0 0 10 10"></svg></div>', encoding="utf-8")
        mp = work / "annot" / "widgets.json"

        # 1. after is in refs and earlier than the last item in refs -> passes
        mp.write_text(
            json.dumps([{"id": "lab-1", "after": "S1.P1", "title": "示例", "refs": ["S1.P1", "S1.E1", "S2.P1"], "html": "widgets/lab-1.html"}]),
            encoding="utf-8",
        )
        r_mid = run(self.GRADER, work, "--require-widgets")
        self.assertTrue(json.loads(r_mid.stdout)["checks"]["widgets_placement"]["passed"])

        # 2. after is NOT in refs (after all refs) -> fails
        mp.write_text(
            json.dumps([{"id": "lab-1", "after": "S2.P1", "title": "示例", "refs": ["S1.P1", "S1.E1"], "html": "widgets/lab-1.html"}]),
            encoding="utf-8",
        )
        r_notin_after = run(self.GRADER, work, "--require-widgets", ok=False)
        self.assertEqual(r_notin_after.returncode, 1)
        self.assertFalse(json.loads(r_notin_after.stdout)["checks"]["widgets_placement"]["passed"])

        # 3. after is NOT in refs (even when between first and last ref) -> fails
        mp.write_text(
            json.dumps([{"id": "lab-1", "after": "S1.E1", "title": "示例", "refs": ["S1.P1", "S2.P1"], "html": "widgets/lab-1.html"}]),
            encoding="utf-8",
        )
        r_notin_mid = run(self.GRADER, work, "--require-widgets", ok=False)
        self.assertEqual(r_notin_mid.returncode, 1)
        self.assertFalse(json.loads(r_notin_mid.stdout)["checks"]["widgets_placement"]["passed"])

        # 4. after precedes the first item in refs -> fails
        mp.write_text(
            json.dumps([{"id": "lab-1", "after": "S0.P1", "title": "示例", "refs": ["S1.P1", "S1.E1"], "html": "widgets/lab-1.html"}]),
            encoding="utf-8",
        )
        r_before = run(self.GRADER, work, "--require-widgets", ok=False)
        self.assertEqual(r_before.returncode, 1)
        self.assertFalse(json.loads(r_before.stdout)["checks"]["widgets_placement"]["passed"])

    def test_synthetic_eval_setup_scripts(self):
        # 1. resume-half-done-batches
        res_dir = self.tmp / "eval_resume"
        run(self.EVALS / "resume-half-done-batches" / "setup_fixture.py", res_dir)
        st = run(SCRIPTS / "build_html.py", res_dir / "synthetic-filter_work", "--status").stdout
        self.assertIn("batch 1 [done] S0-S1", st)
        self.assertIn("batch 2 [todo] S2-S3", st)
        self.assertIn("--dump S2-S3", st.split("NEXT:", 1)[1])
        self.assertTrue((res_dir / "resume_baseline.json").is_file())

        # 2. interactive-widgets-placement
        wid_dir = self.tmp / "eval_widget"
        run(self.EVALS / "interactive-widgets-placement" / "setup_fixture.py", wid_dir)
        r_w = run(self.GRADER, wid_dir / "rc-filter-widget_work", "--profile", "design")
        self.assertTrue(json.loads(r_w.stdout)["passed"])

        # 3. library-two-synthetic-papers (requires pymupdf)
        if HAVE_FITZ:
            lib_dir = self.tmp / "eval_lib"
            run(self.EVALS / "library-two-synthetic-papers" / "setup_fixture.py", lib_dir)
            pdfs = sorted((lib_dir / "library").glob("*.pdf"))
            self.assertEqual(len(pdfs), 2)


class NonEnglishSupportTests(Base):
    GRADER = ROOT / "paper-annotated-html" / "evals" / "grade_metrics.py"

    def _make_zh_work(self, name: str = "zh_work", with_rewrite: bool = False, explicit_lang: str | None = None) -> Path:
        work = self.tmp / name
        (work / "annot").mkdir(parents=True)
        src = {
            "proofread": True,
            "meta": {
                "title": "基于辅助矢量的示例捕获方法",
                "authors": "甲某某，乙某某",
                "venue": "示例电子学报",
                "year": "2026",
                "doi": "10.1000/zh-example",
                "pdf": "zh.pdf",
                "front_text": "",
            },
            "sections": [
                {
                    "id": "S0",
                    "title": "摘要",
                    "level": 1,
                    "items": [
                        {
                            "id": "S0.P1",
                            "kind": "para",
                            "page": 1,
                            "text": "针对高阶导航信号多峰模糊难题，本文提出一种基于BOC辅助矢量的无模糊捕获算法，并在统一仿真平台上与既有方法进行系统对比。实验结果表明，在低信噪比条件下该算法的检测概率达到 92%，且运算复杂度保持在可控范围。",
                        },
                        {
                            "id": "S0.K1",
                            "kind": "keywords",
                            "page": 1,
                            "text": "关键词：辅助矢量；捕获算法；低信噪比",
                        },
                    ],
                },
                {
                    "id": "S1",
                    "title": "1 引言",
                    "level": 1,
                    "items": [
                        {
                            "id": "S1.P1",
                            "kind": "para",
                            "page": 1,
                            "text": "传统相关算法存在多峰模糊问题，可能导致误锁副峰！本文通过移位相减构造局部辅助矢量消除副峰。",
                        }
                    ],
                },
                {
                    "id": "S2",
                    "title": "2 结论",
                    "level": 1,
                    "items": [
                        {
                            "id": "S2.P1",
                            "kind": "para",
                            "page": 2,
                            "text": "综合仿真数据来看，该方法在单一加性高斯白噪声模型下运行稳健且实现简洁，但尚未在多径衰落信道中开展实测验证，后续仍需补充硬件平台实验。",
                        }
                    ],
                },
            ],
        }
        (work / "source.json").write_text(json.dumps(src, ensure_ascii=False, indent=2), encoding="utf-8")
        meta = {
            "profile": "design",
            "title_zh": "基于辅助矢量的示例捕获方法",
            "course": "",
            "overview_final": True,
            "glossary": [
                {"term": "辅助矢量", "aliases": ["局部辅助矢量"], "zh": "辅助矢量", "def": "用于消除相关副峰的本地序列。"},
                {"term": "SOC", "aliases": [], "zh": "荷电状态", "def": "电池剩余电量比例。"},
            ],
            "overview": {
                "skeleton": {
                    "problem": {"text": "传统相关器存在多峰误锁。", "refs": ["S1.P1"]},
                    "claim": {"text": "辅助矢量可消除副峰模糊。", "refs": ["S0.P1"]},
                    "evidence": {"text": "仿真检测概率达到 92%。", "refs": ["S0.P1"]},
                    "rebuttal": {"text": "作者承认尚未验证多径信道。", "refs": ["S2.P1"]},
                    "conclusion": {"text": "方案有效但泛化范围待检验。", "refs": ["S2"]},
                },
                "thesis": {"zh": "利用局部辅助矢量消除相关副峰，可提升低信噪比捕获可靠性。"},
                "strongest": {"text": "算法构造与多峰痛点直接对应。", "refs": ["S1.P1"]},
                "weakest": {"text": "缺少多径信道下的实测验证。", "refs": ["S2.P1"]},
            },
        }
        if explicit_lang is not None:
            meta["source_lang"] = explicit_lang
        (work / "annot" / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

        def item_entry(hl, note, rewrite=""):
            d = {"hl": hl, "note": note}
            if with_rewrite and rewrite:
                d["zh"] = rewrite
            return d

        (work / "annot" / "S0.json").write_text(
            json.dumps(
                {
                    "section": "S0",
                    "items": {
                        "S0.P1": item_entry(
                            [["BOC辅助矢量", "red"], ["无模糊捕获算法", "yellow"], ["检测概率达到 92%", "blue"]],
                            {
                                "func": "给出方法与核心结果",
                                "role": "开篇交代提出算法及低信噪比下的检测率收益。",
                                "craft": "将方法名称与 92% 量化指标并列呈现。",
                                "stage": "claim",
                            },
                            rewrite="这篇文章用 BOC 辅助矢量做无模糊捕获，在弱信号下检测率达到 92%。",
                        )
                    },
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        (work / "annot" / "S1.json").write_text(
            json.dumps(
                {
                    "section": "S1",
                    "items": {
                        "S1.P1": item_entry(
                            [["移位相减构造局部辅助矢量", "purple"]],
                            {
                                "func": "指出多峰痛点并引出方案",
                                "role": "衔接背景问题与本文辅助矢量构造思路。",
                                "craft": "先点出误锁风险再给出移位相减的操作机制。",
                                "gap": "未交代移位步长对主峰信噪比损耗的影响。",
                                "stage": "problem",
                            },
                            rewrite="旧办法容易锁错副峰，本文用移位相减造出辅助矢量把副峰消掉。",
                        )
                    },
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        (work / "annot" / "S2.json").write_text(
            json.dumps(
                {
                    "section": "S2",
                    "items": {
                        "S2.P1": item_entry(
                            [["尚未在多径衰落信道中开展实测验证", "green"]],
                            {
                                "func": "限定适用边界",
                                "role": "总结有效范围并承认多径实测缺口。",
                                "craft": "主动交代未覆盖的信道条件。",
                                "stage": "rebuttal",
                            },
                            rewrite="目前只在单一噪声模型下有效，还没在多径衰落信道里实测。",
                        )
                    },
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        return work

    def _make_ko_work(self, name: str = "ko_work", include_zh: bool = True) -> Path:
        work = self.tmp / name
        (work / "annot").mkdir(parents=True)
        src = {
            "proofread": True,
            "meta": {"title": "실시간 위성항법 수신기 설계", "authors": "홍길동", "venue": "JPNT", "year": "2026", "doi": ""},
            "sections": [
                {
                    "id": "S0",
                    "title": "초록",
                    "level": 1,
                    "items": [
                        {
                            "id": "S0.P1",
                            "kind": "para",
                            "page": 1,
                            "text": "본 논문은 실시간 다중 위성항법 신호 처리를 위한 병렬 수신기 구조를 제안한다. 실험 결과 95% 확률로 위치 오차 12.5 m 이내를 달성하였으며 이는 기존 방식과 비교해 안정적이다.",
                        }
                    ],
                },
                {
                    "id": "S1",
                    "title": "1. 서론",
                    "level": 1,
                    "items": [
                        {
                            "id": "S1.P1",
                            "kind": "para",
                            "page": 1,
                            "text": "기존 하드웨어 수신기는 고정된 아날로그 및 디지털 회로 구조 때문에 새로운 위성 신호 규격에 유연하게 대응하기 어렵다. 따라서 다양한 주파수 대역과 변조 방식을 동시에 수용하기 위해서는 소프트웨어 기반 병렬 처리가 필요하다.",
                        }
                    ],
                },
            ],
        }
        (work / "source.json").write_text(json.dumps(src, ensure_ascii=False, indent=2), encoding="utf-8")
        meta = {
            "profile": "design",
            "title_zh": "实时卫星导航接收机设计",
            "course": "",
            "overview_final": True,
            "glossary": [{"term": "병렬 수신기", "aliases": [], "zh": "并行接收机", "def": "利用多线程或 GPU 并行处理导航信号的接收机。"}],
            "overview": {
                "skeleton": {
                    "problem": {"text": "传统硬接收机难以适配新信号。", "refs": ["S1.P1"]},
                    "claim": {"text": "软件并行接收机可实现实时处理。", "refs": ["S0.P1"]},
                    "evidence": {"text": "实验在 95% 概率下误差小于 12.5 m。", "refs": ["S0.P1"]},
                    "rebuttal": {"text": "仅测试了开阔场景。", "refs": ["S0.P1"]},
                    "conclusion": {"text": "架构满足实时定位需求。", "refs": ["S0.P1"]},
                },
                "thesis": {"zh": "软件并行接收机架构可在多星座下满足 12.5 m 精度要求。"},
                "strongest": {"text": "架构灵活且达到 12.5 m 实测精度。", "refs": ["S0.P1"]},
                "weakest": {"text": "缺少遮挡环境实测。", "refs": ["S1.P1"]},
            },
        }
        (work / "annot" / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

        s0_item = {
            "hl": [["병렬 수신기 구조", "red"], ["95% 확률로 위치 오차 12.5 m", "blue"], ["실시간 다중 위성항법", "yellow"]],
            "note": {
                "func": "概述并行架构与实测指标",
                "role": "交代核心设计与 12.5 m 精度证据。",
                "craft": "把设计目标与 95% 概率指标紧凑串联。",
                "gap": "未交代测试环境遮挡情况。",
                "stage": "claim",
            },
        }
        s1_item = {
            "hl": [["유연하게 대응하기 어렵다", "green"], ["소프트웨어 기반 병렬 처리", "purple"]],
            "note": {
                "func": "交代硬件局限与软件动机",
                "role": "由硬接收机僵化引出软件并行处理需求。",
                "craft": "从可扩展性痛点切入架构选择。",
                "stage": "problem",
            },
        }
        if include_zh:
            s0_item["zh"] = "本文提出面向实时多星座卫星导航信号处理的并行接收机架构。实验在 95% 概率下将定位误差控制在 12.5 m 以内，相较既有方案更为稳定。"
            s1_item["zh"] = "传统硬件接收机难以灵活适配新型卫星信号，因此需要采用基于软件的并行处理架构。"
        (work / "annot" / "S0.json").write_text(
            json.dumps({"section": "S0", "title_zh": "摘要", "items": {"S0.P1": s0_item}}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        (work / "annot" / "S1.json").write_text(
            json.dumps({"section": "S1", "title_zh": "引言", "items": {"S1.P1": s1_item}}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return work

    def test_auto_detect_and_manual_override_source_lang(self):
        zh_work = self._make_zh_work("zh_auto")
        ko_work = self._make_ko_work("ko_auto")

        # Auto-detect zh, ko, en
        zh_status = run(SCRIPTS / "build_html.py", zh_work, "--status").stdout
        self.assertIn("source_lang: zh (auto)", zh_status)
        self.assertIn("annotated: 3/3 items", zh_status)

        ko_status = run(SCRIPTS / "build_html.py", ko_work, "--status").stdout
        self.assertIn("source_lang: ko (auto)", ko_status)

        en_status = run(SCRIPTS / "build_html.py", FIXTURE, "--status").stdout
        self.assertIn("source_lang: en (auto)", en_status)

        # Manual override via meta.json source_lang
        zh_override = self._make_zh_work("zh_override", explicit_lang="ja")
        ov_status = run(SCRIPTS / "build_html.py", zh_override, "--status").stdout
        self.assertIn("source_lang: ja (meta.json)", ov_status)
        # Because overridden to 'ja' (not 'zh'), missing zh must now error
        r_err = run(SCRIPTS / "build_html.py", zh_override, "--check", ok=False)
        self.assertNotEqual(r_err.returncode, 0)
        self.assertIn("missing Chinese translation", r_err.stdout)
        self.assertIn("lang=ja", r_err.stdout)

    def test_chinese_source_builds_without_zh_and_with_collapsed_rewrite(self):
        # 1. Without zh: 0 errors, 0 warnings, lang-zh serif class, no zh toggle button
        work_nozh = self._make_zh_work("zh_nozh", with_rewrite=False)
        out_nozh = self.tmp / "zh_nozh.html"
        r = run(SCRIPTS / "build_html.py", work_nozh, "--out", out_nozh)
        self.assertIn("0 error(s), 0 warning(s)", r.stdout)
        self.assertIn("zh_ratio_median=n/a lang=zh", r.stdout)
        page_nozh = out_nozh.read_text(encoding="utf-8")
        self.assertIn('<body class="lang-zh no-zh">', page_nozh)
        self.assertIn("body.lang-zh .en", page_nozh)
        self.assertNotIn("中文译文", page_nozh)
        self.assertNotIn("白话改写", page_nozh)
        # Chinese glossary tooltip matched on "BOC辅助矢量" (adjacent ASCII 'C')
        self.assertIn('data-tip="辅助矢量', page_nozh)

        # 2. With rewrite zh: renders rewrite, header toggle is "白话改写" and collapsed by default
        work_rw = self._make_zh_work("zh_rw", with_rewrite=True)
        out_rw = self.tmp / "zh_rw.html"
        r2 = run(SCRIPTS / "build_html.py", work_rw, "--out", out_rw)
        self.assertIn("0 error(s), 0 warning(s)", r2.stdout)
        page_rw = out_rw.read_text(encoding="utf-8")
        self.assertIn('<body class="lang-zh no-zh">', page_rw)
        self.assertIn('data-pref-key="zh_rewrite" aria-pressed="false">白话改写</button>', page_rw)
        self.assertIn("这篇文章用 BOC 辅助矢量做无模糊捕获", page_rw)

    def test_korean_source_checks_and_grade_metrics(self):
        # Missing zh -> errors
        ko_missing = self._make_ko_work("ko_missing", include_zh=False)
        r_err = run(SCRIPTS / "build_html.py", ko_missing, "--check", ok=False)
        self.assertNotEqual(r_err.returncode, 0)
        self.assertIn("missing Chinese translation", r_err.stdout)

        # Complete ko work -> 0 errors, 0 warnings, skips ratio & hedging, prints n/a + lang=ko
        ko_ok = self._make_ko_work("ko_ok", include_zh=True)
        r_ok = run(SCRIPTS / "build_html.py", ko_ok, "--check")
        self.assertIn("0 error(s), 0 warning(s)", r_ok.stdout)
        self.assertIn("zh_ratio_median=n/a lang=ko", r_ok.stdout)

        # Missing number in Korean source is STILL caught; English residue in zh is STILL caught
        s0p = ko_ok / "annot" / "S0.json"
        s0 = json.loads(s0p.read_text(encoding="utf-8"))
        s0["items"]["S0.P1"]["zh"] = "本文提出并行接收机架构，experimental 表现优于既有方案。"
        s0p.write_text(json.dumps(s0, ensure_ascii=False, indent=2), encoding="utf-8")
        r_warn = run(SCRIPTS / "build_html.py", ko_ok, "--check")
        self.assertIn("0 error(s)", r_warn.stdout)
        self.assertIn("translation misses number(s)", r_warn.stdout)
        self.assertIn("12.5", r_warn.stdout)
        self.assertIn("keeps English words untranslated", r_warn.stdout)
        self.assertNotIn("translation looks", r_warn.stdout)

        # grade_metrics.py parses zh_ratio_median=n/a & lang=ko and skips ratio check with reason
        ko_clean = self._make_ko_work("ko_clean", include_zh=True)
        gr = run(self.GRADER, ko_clean, "--profile", "design")
        gdata = json.loads(gr.stdout)
        self.assertTrue(gdata["passed"])
        self.assertEqual(gdata["stats"]["lang"], "ko")
        self.assertIsNone(gdata["stats"]["zh_ratio_median"])
        self.assertTrue(gdata["checks"]["zh_ratio_median"]["passed"])
        self.assertTrue(gdata["checks"]["zh_ratio_median"]["skipped"])
        self.assertIn("lang=ko", gdata["checks"]["zh_ratio_median"]["detail"])

        # grade_metrics.py also passes on Chinese paper without zh
        zh_clean = self._make_zh_work("zh_clean", with_rewrite=False)
        gr_zh = run(self.GRADER, zh_clean, "--profile", "design")
        gdata_zh = json.loads(gr_zh.stdout)
        self.assertTrue(gdata_zh["passed"])
        self.assertEqual(gdata_zh["stats"]["lang"], "zh")
        self.assertTrue(gdata_zh["checks"]["zh_ratio_median"]["skipped"])

    def test_non_english_item_words_outline_and_glossary_tip(self):
        # 1. item_words conversion for en, zh, ko, and mixed
        self.assertEqual(build_html.item_words({"text": "one two three four five"}), 5)
        self.assertEqual(build_html.item_words({"text": "一二三四五六七八九十" * 16}), 100)  # 160 Hanzi / 1.6 = 100
        self.assertEqual(build_html.item_words({"text": "가나다라마바사아자차카" * 20}), 100)  # 220 Hangul / 2.2 = 100
        self.assertEqual(build_html.item_words({"text": "USRP 신호처리" + "가" * 18}), round(1 + 22 / 2.2))

        # 2. _first_sentence handles Chinese sentence punctuation 。！？
        self.assertEqual(
            build_html._first_sentence("本文提出一种快速捕获算法。第二句不应出现在提纲里。"),
            "本文提出一种快速捕获算法。",
        )
        self.assertEqual(
            build_html._first_sentence("传统方案容易误锁副峰！本文用移位相减消除副峰。"),
            "传统方案容易误锁副峰！",
        )
        self.assertEqual(
            build_html._first_sentence("如何在低信噪比下消除副峰？这是本文的核心问题。"),
            "如何在低信噪比下消除副峰？",
        )
        # --outline end-to-end on Chinese work dir
        zh_work = self._make_zh_work("zh_outline")
        out_ol = run(SCRIPTS / "build_html.py", zh_work, "--outline").stdout
        self.assertIn("针对高阶导航信号多峰模糊难题，本文提出一种基于BOC辅助矢量的无模糊捕获算法", out_ol)
        self.assertNotIn("检测概率达到 92%", out_ol)

        # 3. glossary_tip matches Chinese terms even next to ASCII chars, while keeping ASCII whole-word boundaries
        tips = {"辅助矢量": "辅助矢量\n定义", "soc": "荷电状态\n定义", "b1c信号": "北斗信号\n定义"}
        self.assertEqual(build_html.glossary_tip("可配置辅助矢量构造", tips), "辅助矢量\n定义")
        self.assertEqual(build_html.glossary_tip("基于BOC辅助矢量2", tips), "辅助矢量\n定义")
        self.assertEqual(build_html.glossary_tip("北斗B1C信号捕获", tips), "北斗信号\n定义")
        self.assertIsNone(build_html.glossary_tip("social support", tips))
        self.assertEqual(build_html.glossary_tip("state of charge (SOC)", tips), "荷电状态\n定义")


class NotesOnlyTests(Base):
    # Minimal valid 1x1 PNG bytes for synthetic figure/table testing
    TINY_PNG = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
        b"\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82"
    )

    def _work_with_media_and_widget(self, lib: Path) -> Path:
        work = lib / ".work" / "sample_work"
        (work / "figures").mkdir(exist_ok=True)
        (work / "figures" / "F3.png").write_bytes(self.TINY_PNG)
        (work / "figures" / "TI.png").write_bytes(self.TINY_PNG)

        src_p = work / "source.json"
        src = json.loads(src_p.read_text(encoding="utf-8"))
        src["meta"]["doi"] = "10.1000/synthetic-doi"
        src["sections"][1]["items"].extend(
            [
                {
                    "id": "F3",
                    "kind": "figure",
                    "page": 2,
                    "image": "figures/F3.png",
                    "caption": "Fig. 3. Measured efficiency versus output current across the full load range.",
                },
                {
                    "id": "TI",
                    "kind": "table",
                    "page": 2,
                    "image": "figures/TI.png",
                    "caption": "TABLE I CONVERTER OPERATING PARAMETERS FOR BENCH PROTOTYPE",
                },
            ]
        )
        src_p.write_text(json.dumps(src, ensure_ascii=False, indent=2), encoding="utf-8")

        s1_p = work / "annot" / "S1.json"
        s1 = json.loads(s1_p.read_text(encoding="utf-8"))
        s1["items"]["F3"] = {
            "zh": "图 3　满载范围内测得的效率随输出电流变化曲线。",
            "note": {
                "func": "展示实测效率曲线",
                "role": "为摘要中的 94% 效率声明提供直观测量证据。",
                "craft": "将固定死区与自适应死区绘在同一坐标轴便于对比。",
                "stage": "evidence",
            },
        }
        s1["items"]["TI"] = {
            "zh": "表 I　实验样机的变换器工作参数。",
            "table": {"header": ["参数", "额定数值"], "rows": [["母线电压", "400 V"]]},
        }
        s1_p.write_text(json.dumps(s1, ensure_ascii=False, indent=2), encoding="utf-8")

        # Add overview.thesis.en quoting original text to verify notes-only strips it too
        meta_p = work / "annot" / "meta.json"
        meta = json.loads(meta_p.read_text(encoding="utf-8"))
        meta["overview"]["thesis"]["en"] = src["sections"][0]["items"][0]["text"]
        meta_p.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

        # Add a minimal widget
        wdir = work / "annot" / "widgets"
        wdir.mkdir(exist_ok=True)
        (wdir / "lab-1.html").write_text(
            '<div class="widget-main"><svg id="lab-1-svg" viewBox="0 0 80 30"></svg></div>'
            '<div class="widget-notes"><p>交互演示死区损耗关系。</p></div>',
            encoding="utf-8",
        )
        (wdir / "lab-1.js").write_text("window.PAH_NOTES_WIDGET = 1;\n", encoding="utf-8")
        (work / "annot" / "widgets.json").write_text(
            json.dumps(
                [
                    {
                        "id": "lab-1",
                        "after": "S1.E1",
                        "title": "死区损耗演示",
                        "refs": ["S1.P1", "S1.E1"],
                        "html": "widgets/lab-1.html",
                        "js": "widgets/lab-1.js",
                    }
                ],
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        return work

    def test_notes_only_strips_copyrighted_content_preserves_notes_and_ignores_built_and_organizer(self):
        lib = self.library_with_sample()
        work = self._work_with_media_and_widget(lib)
        src = json.loads((work / "source.json").read_text(encoding="utf-8"))

        # 1. Default --notes-only build writes .notes.html into html/ and does NOT create built.json
        r = run(SCRIPTS / "build_html.py", work, "--notes-only")
        self.assertIn("0 error(s)", r.stdout)
        self.assertFalse((work / "built.json").exists())
        notes_files = list((lib / "html").glob("*.notes.html"))
        self.assertEqual(len(notes_files), 1)
        notes_html = notes_files[0]
        page = notes_html.read_text(encoding="utf-8")

        # 2. Every sentence's first 40 chars from fixture source must NOT appear in output
        import re
        for sec in src["sections"]:
            for it in sec["items"]:
                raw_txt = it.get("text") or it.get("caption") or ""
                for sent in re.split(r"(?<=[.!?])\s+", raw_txt.strip()):
                    prefix = sent.strip()[:40]
                    if len(prefix) >= 15:
                        self.assertNotIn(prefix, page, f"source prefix leaked into notes-only: {prefix!r}")

        # 3. No figure/table base64 images, no table data, no equation LaTeX, no highlights/zh
        self.assertNotIn("data:image/", page)
        self.assertNotIn("400 V", page)
        self.assertNotIn('data-latex="', page)
        self.assertNotIn("P_{loss}", page)
        self.assertNotIn('<mark class="hl', page)
        self.assertNotIn('<p class="zh">', page)

        # Figure & table retain ONLY number labels, without caption prose
        self.assertIn('<p class="notes-stub">图 3</p>', page)
        self.assertIn('<p class="notes-stub">表 I</p>', page)
        self.assertIn('<p class="notes-stub">公式 (1)</p>', page)
        self.assertNotIn("Measured efficiency versus output", page)
        self.assertNotIn("CONVERTER OPERATING PARAMETERS", page)

        # 4. Header banner, DOI, footer, section titles, IDs/pages, notes, widgets, overview, glossary are ALL present
        self.assertIn("本页只含批注与论证总览，原文请通过 DOI 查阅", page)
        self.assertIn("10.1000/synthetic-doi", page)
        self.assertIn("本页为个人批注，原论文版权归原作者与出版方所有", page)
        self.assertIn("I. INTRODUCTION", page)
        self.assertIn('id="S1.P1"', page)
        self.assertIn('<span class="pno">p.1</span>', page)
        self.assertIn("展示实测效率曲线", page)
        self.assertIn("逐周期自适应死区能提高小型降压变换器的效率。", page)
        self.assertIn("死区损耗演示", page)
        self.assertIn("window.PAH_NOTES_WIDGET = 1;", page)
        self.assertIn("上下管同时关断的间隔。", page)

        # 5. organize_papers.py leaves .notes.html in place (both in html/ and loose at lib root) & does not count it done
        loose_notes = lib / "loose-share.notes.html"
        loose_notes.write_text("<html>notes</html>", encoding="utf-8")
        org_out = run(SCRIPTS / "organize_papers.py", lib).stdout
        self.assertTrue(notes_html.is_file())
        self.assertTrue(loose_notes.is_file())
        self.assertFalse((lib / "html" / "loose-share.notes.html").exists())
        self.assertIn("完成 0 篇，未完成 1 篇", org_out)
        self.assertNotIn(notes_html.name, (lib / "index.html").read_text(encoding="utf-8"))

        # 6. Pre-existing built.json is NOT modified by --notes-only
        marker_path = work / "built.json"
        sentinel = json.dumps({"html": "existing.annotated.html", "built_at": "2026-01-01T00:00:00"}, indent=2)
        marker_path.write_text(sentinel, encoding="utf-8")
        run(SCRIPTS / "build_html.py", work, "--notes-only")
        self.assertEqual(marker_path.read_text(encoding="utf-8"), sentinel)

        # 7. Validation errors block writing output in --notes-only mode too
        s2_p = work / "annot" / "S2.json"
        s2 = json.loads(s2_p.read_text(encoding="utf-8"))
        s2["items"]["S2.P1"]["note"]["stage"] = "invalid_stage"
        s2_p.write_text(json.dumps(s2, ensure_ascii=False, indent=2), encoding="utf-8")
        err_out = self.tmp / "should_not_exist.notes.html"
        r_err = run(SCRIPTS / "build_html.py", work, "--notes-only", "--out", err_out, ok=False)
        self.assertNotEqual(r_err.returncode, 0)
        self.assertFalse(err_out.exists())


if __name__ == "__main__":
    unittest.main()
