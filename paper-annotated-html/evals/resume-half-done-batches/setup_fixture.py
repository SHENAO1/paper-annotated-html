#!/usr/bin/env python3
"""Create a self-authored synthetic half-completed work directory for resume-half-done-batches."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path


def build_synthetic_work(dest: Path) -> Path:
    work = dest / "synthetic-filter_work"
    annot = work / "annot"
    annot.mkdir(parents=True, exist_ok=True)

    s1_items = []
    s1_annot_items = {}
    for n in range(1, 12):
        iid = f"S1.P{n}"
        s1_items.append({
            "id": iid,
            "kind": "para",
            "page": 1,
            "text": (
                f"Stage {n} of the synthetic notch filter tunes its center frequency to {50 + n * 10} Hz "
                f"using a digital biquad cell that attenuates narrowband interference by {12 + n} dB."
            ),
        })
        note = {
            "func": f"说明第 {n} 级陷波单元",
            "role": f"交代第 {n} 级数字双二阶滤波器的中心频点与抑制目标，为后续整体响应评估提供结构依据。",
            "craft": f"用具体的频点 {50 + n * 10} Hz 与抑制量 {12 + n} dB 锚定硬件设计指标。",
            "stage": "evidence",
        }
        if n in (2, 6, 10):
            note["gap"] = f"第 {n} 级未交代定点量化系数截断对实际中心频点偏移的影响。"
        s1_annot_items[iid] = {
            "hl": [
                ["digital biquad cell", "red" if n == 1 else "purple"],
                [f"{12 + n} dB", "blue"],
            ],
            "zh": f"该合成陷波滤波器的第 {n} 级采用数字双二阶单元，将中心频率调谐至 {50 + n * 10} Hz，可对窄带干扰实现 {12 + n} dB 的衰减。",
            "note": note,
        }

    src = {
        "proofread": True,
        "meta": {
            "title": "A Synthetic Cascaded Notch Filter for Narrowband Interference",
            "authors": "C. Author, D. Writer",
            "venue": "Synthetic Signal Processing Letters",
            "year": "2026",
            "doi": "",
            "pdf": "synthetic-filter.pdf",
            "front_text": "",
        },
        "sections": [
            {
                "id": "S0",
                "title": "Abstract",
                "level": 1,
                "items": [
                    {
                        "id": "S0.P1",
                        "kind": "para",
                        "page": 1,
                        "text": (
                            "This synthetic note presents a cascaded notch filter that suppresses narrowband "
                            "interference while keeping phase distortion below 3 degrees across the passband."
                        ),
                    }
                ],
            },
            {"id": "S1", "title": "I. FILTER ARCHITECTURE", "level": 1, "items": s1_items},
            {
                "id": "S2",
                "title": "II. BENCH MEASUREMENTS",
                "level": 1,
                "items": [
                    {
                        "id": "S2.P1",
                        "kind": "para",
                        "page": 2,
                        "text": (
                            "On a desktop FPGA board running at 48 kHz, the cascaded filter reduces tone energy "
                            "by 28 dB with 1.4 ms of group delay."
                        ),
                    },
                    {
                        "id": "S2.P2",
                        "kind": "para",
                        "page": 2,
                        "text": (
                            "Compared with a single wide notch, the cascaded design preserves 96% of speech band "
                            "energy, though hardware multiplier usage increases by 40%."
                        ),
                    },
                    {
                        "id": "S2.P3",
                        "kind": "para",
                        "page": 2,
                        "text": (
                            "These preliminary measurements suggest that the filter may remain stable under slow "
                            "frequency drift, but rapid chirp interference was not tested."
                        ),
                    },
                ],
            },
            {
                "id": "S3",
                "title": "III. CONCLUSION",
                "level": 1,
                "items": [
                    {
                        "id": "S3.P1",
                        "kind": "para",
                        "page": 2,
                        "text": (
                            "The cascaded notch filter balances narrowband rejection and passband phase linearity, "
                            "while dynamic tracking of fast interference remains future work."
                        ),
                    }
                ],
            },
        ],
    }
    (work / "source.json").write_text(json.dumps(src, ensure_ascii=False, indent=2), encoding="utf-8")

    meta = {
        "profile": "design",
        "title_zh": "用于窄带干扰抑制的合成级联陷波滤波器",
        "course": "",
        "glossary": [
            {
                "term": "digital biquad cell",
                "aliases": ["biquad"],
                "zh": "数字双二阶单元",
                "def": "由二阶分子与二阶分母构成的递归滤波基本节。",
            },
            {
                "term": "cascaded notch filter",
                "aliases": ["notch filter"],
                "zh": "级联陷波滤波器",
                "def": "多级窄带阻带滤波器串联构成的干扰抑制结构。",
            },
        ],
        "overview": {
            "skeleton": {
                "problem": {"text": "单级宽陷波会损伤通带相位线性度。", "refs": ["S0.P1"]},
                "claim": {"text": "采用多级数字双二阶单元级联可在保持低相位失真的同时抑制窄带干扰。", "refs": ["S0.P1"]},
                "evidence": {"text": "（草稿）待补全第 II 节实测数据。", "refs": ["S1.P1"]},
                "rebuttal": {"text": "（草稿）待补全乘法器开销与未测快扫频局限。", "refs": ["S1.P2"]},
                "conclusion": {"text": "（草稿）待补全结论综述。", "refs": ["S1.P11"]},
            },
            "thesis": {"zh": "多级数字双二阶级联陷波滤波器能够在控制通带相位失真的同时抑制窄带干扰。"},
            "strongest": {"text": "（草稿）各级频点与抑制量设计指标具体。", "refs": ["S1.P1"]},
            "weakest": {"text": "（草稿）待结合实测节修订。", "refs": ["S1.P2"]},
            "claims": [],
        },
        "overview_final": False,
    }
    (annot / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    s0 = {
        "section": "S0",
        "title_zh": "摘要",
        "items": {
            "S0.P1": {
                "hl": [
                    ["cascaded notch filter", "yellow"],
                    ["below 3 degrees", "blue"],
                ],
                "zh": "这篇合成短文提出一种级联陷波滤波器，能够在抑制窄带干扰的同时将通带内的相位失真控制在 3 度以内。",
                "note": {
                    "func": "概括方案与相位目标",
                    "role": "给出全文核心方案与 3 度相位失真约束，奠定后续架构与实测的评价基准。",
                    "craft": "将干扰抑制目标与通带相位失真上限并列呈现，明确设计的权衡维度。",
                    "stage": "claim",
                },
            }
        },
    }
    s1 = {"section": "S1", "title_zh": "滤波器架构", "items": s1_annot_items}

    s0_path = annot / "S0.json"
    s1_path = annot / "S1.json"
    s0_path.write_text(json.dumps(s0, ensure_ascii=False, indent=2), encoding="utf-8")
    s1_path.write_text(json.dumps(s1, ensure_ascii=False, indent=2), encoding="utf-8")

    baseline = {
        "untouched_files": {
            "annot/S0.json": hashlib.sha256(s0_path.read_bytes()).hexdigest(),
            "annot/S1.json": hashlib.sha256(s1_path.read_bytes()).hexdigest(),
        }
    }
    (dest / "resume_baseline.json").write_text(json.dumps(baseline, ensure_ascii=False, indent=2), encoding="utf-8")
    return work


def main() -> int:
    dest = Path(sys.argv[1]) if len(sys.argv) > 1 else Path.cwd()
    dest.mkdir(parents=True, exist_ok=True)
    work = build_synthetic_work(dest)
    print(f"Prepared half-done synthetic work directory: {work}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
