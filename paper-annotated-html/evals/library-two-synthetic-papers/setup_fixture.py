#!/usr/bin/env python3
"""Generate two short self-authored synthetic PDFs inside library/ for library-two-synthetic-papers."""
from __future__ import annotations

import sys
from pathlib import Path

import fitz  # pymupdf


PAPERS = [
    (
        "adaptive-buck-note.pdf",
        "Adaptive Dead-Time Regulation in Compact Buck Converters",
        "Abstract: This synthetic note describes a cycle-by-cycle dead-time regulator for a 12 V to 3.3 V "
        "buck converter. Measured bench efficiency reaches 95.2% at 5 A load, 1.8 points above a fixed "
        "dead-time baseline, though thermal drift across ambient temperatures was not tested.",
        "I. INTRODUCTION",
        "Fixed dead time leaves the body diode conducting during light-load transitions, which increases "
        "conduction loss. By sampling the switching node slope, the proposed controller shortens dead time "
        "from 40 ns down to 14 ns without shoot-through. However, the sensor comparator adds 3 mW of "
        "quiescent power and assumes low parasitic inductance on the power stage.",
        "II. CONCLUSION",
        "The adaptive dead-time regulator improves light-load and full-load efficiency on one laboratory "
        "prototype. Future work will verify robustness across silicon carbide switches and wider load steps.",
    ),
    (
        "kalman-filter-note.pdf",
        "Bounded-Gain Kalman Filtering for Low-Rate Inertial Tracking",
        "Abstract: This synthetic note analyzes a bounded-gain Kalman filter for low-rate inertial sensors "
        "sampled at 20 Hz. Under a bounded measurement-noise assumption, Theorem 1 guarantees mean-square "
        "error convergence within 0.15 m, while numerical examples show a 22% reduction in peak drift.",
        "I. PROBLEM FORMULATION AND THEOREM",
        "Assume that process noise covariance Q and measurement noise covariance R are positive definite "
        "and time-invariant. Theorem 1 states that clipping the Kalman gain matrix by a scalar upper bound "
        "preserves exponential stability of the estimation error dynamics. A key limitation is that "
        "time-varying sensor bias is excluded from the stability proof.",
        "II. NUMERICAL ILLUSTRATION AND CONCLUSION",
        "A 100-second synthetic trajectory confirms that the bounded-gain update tracks the nominal filter "
        "within 0.04 m during outlier spikes. Extending the proof to nonlinear attitude models remains open.",
    ),
]


def write_pdf(path: Path, title: str, abstract: str, s1_title: str, s1_body: str, s2_title: str, s2_body: str) -> None:
    doc = fitz.open()
    p1 = doc.new_page()
    p1.insert_text((72, 72), title, fontsize=15)
    p1.insert_text((72, 96), "E. Example, F. Sample — Synthetic Evaluation Series, 2026", fontsize=10)
    p1.insert_textbox(fitz.Rect(72, 120, 520, 260), abstract, fontsize=10.5)
    p1.insert_text((72, 285), s1_title, fontsize=13)
    p1.insert_textbox(fitz.Rect(72, 305, 520, 520), s1_body, fontsize=10.5)

    p2 = doc.new_page()
    p2.insert_text((72, 80), s2_title, fontsize=13)
    p2.insert_textbox(fitz.Rect(72, 105, 520, 320), s2_body, fontsize=10.5)
    doc.save(path)
    doc.close()


def main() -> int:
    dest = Path(sys.argv[1]) if len(sys.argv) > 1 else Path.cwd()
    lib = dest / "library"
    lib.mkdir(parents=True, exist_ok=True)
    for fname, title, abstract, s1_t, s1_b, s2_t, s2_b in PAPERS:
        out = lib / fname
        write_pdf(out, title, abstract, s1_t, s1_b, s2_t, s2_b)
        print(f"Generated synthetic PDF: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
