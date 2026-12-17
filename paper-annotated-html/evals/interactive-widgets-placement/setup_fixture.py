#!/usr/bin/env python3
"""Create a self-authored annotated work directory for interactive-widgets-placement."""
from __future__ import annotations

import json
import sys
from pathlib import Path


def build_widget_eval_work(dest: Path) -> Path:
    work = dest / "rc-filter-widget_work"
    annot = work / "annot"
    annot.mkdir(parents=True, exist_ok=True)

    src = {
        "proofread": True,
        "meta": {
            "title": "A Synthetic First-Order RC Low-Pass Filter Design Note",
            "authors": "G. Author",
            "venue": "Synthetic Circuits Primer",
            "year": "2026",
            "doi": "",
            "pdf": "rc-filter-note.pdf",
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
                            "This synthetic design note reviews how resistor and capacitor values set the "
                            "-3 dB cutoff frequency of a passive first-order RC low-pass filter."
                        ),
                    }
                ],
            },
            {
                "id": "S1",
                "title": "I. TRANSFER FUNCTION AND CUTOFF FREQUENCY",
                "level": 1,
                "items": [
                    {
                        "id": "S1.P1",
                        "kind": "para",
                        "page": 1,
                        "text": (
                            "A series resistor R and shunt capacitor C form a voltage divider whose transfer "
                            "magnitude drops by 3 dB at the corner frequency f_c given by (1)."
                        ),
                    },
                    {
                        "id": "S1.E1",
                        "kind": "equation",
                        "page": 1,
                        "number": "1",
                        "raw": "f_c = 1 / (2 pi R C) (1)",
                        "latex": r"f_c = \frac{1}{2\pi R C}",
                    },
                    {
                        "id": "S1.P2",
                        "kind": "para",
                        "page": 1,
                        "text": (
                            "Above the cutoff frequency, the magnitude rolls off at 20 dB per decade, "
                            "though parasitic source impedance shifts the effective corner downward."
                        ),
                    },
                ],
            },
            {
                "id": "S2",
                "title": "II. CONCLUSION",
                "level": 1,
                "items": [
                    {
                        "id": "S2.P1",
                        "kind": "para",
                        "page": 2,
                        "text": (
                            "Selecting R and C trades input impedance against thermal noise, and higher-order "
                            "stages are needed when steeper stopband attenuation is required."
                        ),
                    }
                ],
            },
        ],
    }
    (work / "source.json").write_text(json.dumps(src, ensure_ascii=False, indent=2), encoding="utf-8")

    meta = {
        "profile": "design",
        "title_zh": "一阶 RC 低通滤波器合成设计笔记",
        "course": "",
        "glossary": [
            {
                "term": "cutoff frequency",
                "aliases": ["corner frequency"],
                "zh": "截止频率",
                "def": "滤波器幅频响应下降 3 dB 时对应的频率点。",
            }
        ],
        "overview": {
            "skeleton": {
                "problem": {"text": "需要明确无源 RC 元件取值对截止频率的定量影响。", "refs": ["S0.P1"]},
                "claim": {"text": "由电阻与电容乘积即可直接确定 -3 dB 截止频率并预测高频滚降。", "refs": ["S1.P1", "S1.E1"]},
                "evidence": {"text": "式 (1) 给出解析截止频率，高于该频率后幅频按每十倍频程 20 dB 衰减。", "refs": ["S1.E1", "S1.P2"]},
                "rebuttal": {"text": "寄生源阻抗会使实际截止频率下移。", "refs": ["S1.P2"]},
                "conclusion": {"text": "一阶 RC 需在输入阻抗与热噪声间权衡，高陡度需求应改用高阶拓扑。", "refs": ["S2.P1"]},
            },
            "thesis": {"zh": "一阶无源 RC 低通滤波器的 -3 dB 截止频率由 RC 时间常数唯一决定，但实际性能受寄生阻抗与一阶滚降斜率限制。"},
            "strongest": {"text": "式 (1) 直接将元件参数 R、C 与频域转折点建立解析对应。", "refs": ["S1.E1"]},
            "weakest": {"text": "未量化源阻抗与负载阻抗耦合对实际 -3 dB 点偏移的影响。", "refs": ["S1.P2"]},
            "claims": [
                {
                    "claim": "一阶 RC 截止频率由 1/(2πRC) 决定",
                    "evidence": "电压分压传递函数解析推导（式 1）",
                    "strength": "strong",
                    "refs": ["S1.P1", "S1.E1"],
                }
            ],
        },
        "overview_final": True,
    }
    (annot / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    s0 = {
        "section": "S0",
        "title_zh": "摘要",
        "items": {
            "S0.P1": {
                "hl": [["-3 dB cutoff frequency", "yellow"], ["passive first-order RC low-pass filter", "red"]],
                "zh": "这篇合成设计笔记回顾了电阻与电容取值如何决定无源一阶 RC 低通滤波器的 -3 dB 截止频率。",
                "note": {
                    "func": "交代研究对象与目标",
                    "role": "界定全文讨论范围为一阶无源 RC 低通滤波器的截止频率关系。",
                    "craft": "直接把元件参数与 -3 dB 截止频率锚定为全文主线。",
                    "stage": "claim",
                },
            }
        },
    }
    s1 = {
        "section": "S1",
        "title_zh": "传递函数与截止频率",
        "items": {
            "S1.P1": {
                "hl": [["voltage divider", "purple"], ["drops by 3 dB", "blue"]],
                "zh": "串联电阻 R 与并联电容 C 构成一个分压网络，其传递幅值在式 (1) 给出的截止频率 f_c 处下降 3 dB。",
                "note": {
                    "func": "引出截止频率定义",
                    "role": "把 RC 串联-并联结构映射到式 (1) 的 -3 dB 转折点。",
                    "craft": "用分压电路直觉快速引出频域转折频率，减少推导冗余。",
                    "stage": "evidence",
                },
            },
            "S1.E1": {
                "latex": r"f_c = \frac{1}{2\pi R C}",
                "zh": "截止频率与电阻 R 和电容 C 的乘积成反比。",
            },
            "S1.P2": {
                "hl": [["20 dB per decade", "blue"], ["parasitic source impedance", "green"]],
                "zh": "高于截止频率后，幅频响应以每十倍频程 20 dB 的斜率滚降，但寄生源阻抗会使有效截止频率向下偏移。",
                "note": {
                    "func": "说明滚降斜率与寄生偏差",
                    "role": "补充高于截止频率后的衰减特性，并指出理想模型在非理想源阻抗下的偏差。",
                    "gap": "未给出寄生源阻抗与电阻 R 之比对截止频率偏移量的定量误差边界。",
                    "stage": "rebuttal",
                },
            },
        },
    }
    s2 = {
        "section": "S2",
        "title_zh": "结论",
        "items": {
            "S2.P1": {
                "hl": [["trades input impedance against thermal noise", "green"]],
                "zh": "电阻 R 与电容 C 的选型需要在输入阻抗和热噪声之间权衡；当需要更陡峭的阻带衰减时，必须采用更高阶的滤波级。",
                "note": {
                    "func": "总结设计权衡与局限",
                    "role": "点出元件选型的噪声与阻抗折中，收束一阶拓扑的适用边界。",
                    "craft": "用具体工程权衡收尾，避免泛泛总结。",
                    "stage": "conclusion",
                },
            }
        },
    }
    (annot / "S0.json").write_text(json.dumps(s0, ensure_ascii=False, indent=2), encoding="utf-8")
    (annot / "S1.json").write_text(json.dumps(s1, ensure_ascii=False, indent=2), encoding="utf-8")
    (annot / "S2.json").write_text(json.dumps(s2, ensure_ascii=False, indent=2), encoding="utf-8")
    return work


def main() -> int:
    dest = Path(sys.argv[1]) if len(sys.argv) > 1 else Path.cwd()
    dest.mkdir(parents=True, exist_ok=True)
    work = build_widget_eval_work(dest)
    print(f"Prepared widget eval work directory: {work}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
