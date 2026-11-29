#!/usr/bin/env python
"""Build the simple f-evaluation deck and summary CSV.

Run from the repo root or from this folder:
    py reports/presentation-f-2026-11-29/make_presentation.py
"""

from __future__ import annotations

import csv
import statistics
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
ASSETS = HERE / "assets"
ASSETS.mkdir(parents=True, exist_ok=True)

NAVY = RGBColor(0x0F, 0x17, 0x2A)
DARK = RGBColor(0x1E, 0x29, 0x3B)
BLUE = RGBColor(0x15, 0x65, 0xC0)
GREEN = RGBColor(0x2E, 0x7D, 0x32)
ORANGE = RGBColor(0xEF, 0x6C, 0x00)
RED = RGBColor(0xC6, 0x28, 0x28)
GRAY = RGBColor(0x60, 0x7D, 0x8B)
LIGHT = RGBColor(0xF1, 0xF5, 0xF9)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
PALE_BLUE = RGBColor(0xEF, 0xF6, 0xFF)
PALE_GREEN = RGBColor(0xEC, 0xF8, 0xEE)
PALE_ORANGE = RGBColor(0xFF, 0xF7, 0xED)
PALE_RED = RGBColor(0xFD, 0xEC, 0xEC)


def _font(p, size, bold=False, color=DARK, name="Calibri"):
    p.font.size = Pt(size)
    p.font.bold = bold
    p.font.color.rgb = color
    p.font.name = name


def add_text(slide, text, left, top, width, height, size=18, bold=False,
             color=DARK, align=PP_ALIGN.LEFT, name="Calibri"):
    box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = 0
    tf.margin_right = 0
    tf.margin_top = 0
    tf.margin_bottom = 0
    p = tf.paragraphs[0]
    p.text = text
    p.alignment = align
    _font(p, size, bold, color, name)
    return box


def add_bullets(slide, items, left, top, width, height, size=16):
    box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = 0
    tf.margin_right = 0
    tf.margin_top = 0
    tf.margin_bottom = 0
    for i, item in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = "•  " + item
        p.space_after = Pt(9)
        _font(p, size, False, DARK)
    return box


def add_title(slide, title, kicker="SVLD-3D · EVALUASI f"):
    add_text(slide, kicker, 0.6, 0.22, 12.1, 0.26, size=10, bold=True, color=BLUE)
    add_text(slide, title, 0.6, 0.48, 12.1, 0.62, size=29, bold=True, color=NAVY)
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.6), Inches(1.14), Inches(1.1), Inches(0.045))
    bar.fill.solid()
    bar.fill.fore_color.rgb = BLUE
    bar.line.fill.background()


def add_callout(slide, text, left, top, width, height, color=ORANGE, pale=PALE_ORANGE):
    shape = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, Inches(left), Inches(top), Inches(width), Inches(height)
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = pale
    shape.line.color.rgb = color
    shape.line.width = Pt(1.0)
    tf = shape.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = Inches(0.18)
    tf.margin_right = Inches(0.18)
    tf.margin_top = Inches(0.04)
    tf.margin_bottom = Inches(0.04)
    p = tf.paragraphs[0]
    p.text = text
    _font(p, 13, True, DARK)
    return shape


def add_table(slide, rows, left, top, width, height, col_widths=None,
              font_size=11, header_color=NAVY):
    shape = slide.shapes.add_table(
        len(rows), len(rows[0]), Inches(left), Inches(top), Inches(width), Inches(height)
    )
    table = shape.table
    if col_widths:
        for i, w in enumerate(col_widths):
            table.columns[i].width = Inches(w)
    for r, row in enumerate(rows):
        table.rows[r].height = Inches(height / len(rows))
        for c, value in enumerate(row):
            cell = table.cell(r, c)
            cell.text = str(value)
            cell.margin_left = Inches(0.08)
            cell.margin_right = Inches(0.08)
            cell.margin_top = Inches(0.02)
            cell.margin_bottom = Inches(0.02)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = cell.text_frame.paragraphs[0]
            _font(p, font_size, (r == 0 or c == 0), WHITE if r == 0 else DARK)
            cell.fill.solid()
            cell.fill.fore_color.rgb = header_color if r == 0 else (WHITE if r % 2 else LIGHT)
    return table


def add_footer(slide, page):
    add_text(slide, "SVLD-3D · evaluasi f · 29 November 2026", 0.6, 7.08, 9.0, 0.24,
             size=8, color=GRAY)
    add_text(slide, str(page), 12.2, 7.08, 0.5, 0.24, size=8, color=GRAY, align=PP_ALIGN.RIGHT)


def add_image(slide, path, left, top, width=None):
    if width is not None:
        return slide.shapes.add_picture(str(path), Inches(left), Inches(top), width=Inches(width))
    return slide.shapes.add_picture(str(path), Inches(left), Inches(top))


def style_axes(ax):
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#CBD5E1")
    ax.grid(axis="x", color="#E2E8F0", linewidth=0.8)
    ax.set_axisbelow(True)


def chart_accuracy():
    methods = [
        "3D box GT",
        "3D box realistic",
        "GeoCalib",
        "AnyCalib",
        "Vertical VP + gravity",
        "Lane fit + width",
    ]
    errors = [0.01, 1.86, 14.9, 18.2, 20.2, 62.0]
    colors = ["#2E7D32", "#2E7D32", "#EF6C00", "#EF6C00", "#C62828", "#C62828"]
    fig, ax = plt.subplots(figsize=(7.4, 4.2), dpi=200)
    y = list(range(len(methods)))
    bars = ax.barh(y, errors, color=colors, height=0.62)
    ax.set_yticks(y)
    ax.set_yticklabels(methods, fontsize=10.5)
    ax.invert_yaxis()
    ax.set_xscale("log")
    ax.set_xlim(0.008, 110)
    ax.axvline(5, color="#C62828", linestyle="--", linewidth=1.1)
    ax.text(5.4, -0.55, "gate 5%", color="#C62828", fontsize=8.5)
    for bar, value in zip(bars, errors):
        label = f"{value:g}%"
        ax.text(value * 1.14, bar.get_y() + bar.get_height() / 2, label,
                va="center", fontsize=9.5, color="#1E293B")
    ax.set_xlabel("Error f vs GT (%) — skala log", fontsize=9.5)
    style_axes(ax)
    fig.tight_layout()
    path = ASSETS / "accuracy_ladder.png"
    fig.savefig(path, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return path


def chart_pose():
    labels = ["VP + f GT", "VP + f GeoCalib"]
    values = [95, 47]
    colors = ["#2E7D32", "#EF6C00"]
    fig, ax = plt.subplots(figsize=(6.2, 4.0), dpi=200)
    bars = ax.bar(labels, values, color=colors, width=0.5)
    ax.set_ylim(0, 105)
    ax.set_ylabel("Lulus pose <2° (dari 100 citra)", fontsize=9.5)
    for bar, value in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, value + 2, str(value),
                ha="center", fontsize=12, fontweight="bold", color="#1E293B")
    style_axes(ax)
    ax.grid(axis="y", color="#E2E8F0", linewidth=0.8)
    fig.tight_layout()
    path = ASSETS / "pose.png"
    fig.savefig(path, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return path


def chart_sensitivity():
    labels = ["GT", "1 px", "Dim 3%", "Combined\nmedian", "Combined\np90"]
    values = [0.08, 0.37, 1.27, 1.86, 4.30]
    colors = ["#2E7D32", "#1565C0", "#1565C0", "#EF6C00", "#C62828"]
    fig, ax = plt.subplots(figsize=(6.2, 4.0), dpi=200)
    bars = ax.bar(labels, values, color=colors, width=0.6)
    ax.set_ylim(0, 5.6)
    ax.set_ylabel("Error f (%)", fontsize=9.5)
    ax.axhline(5, color="#C62828", linestyle="--", linewidth=1.0)
    ax.text(3.8, 5.1, "gate 5%", color="#C62828", fontsize=8, ha="right")
    for bar, value in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, value + 0.12, f"{value:g}%",
                ha="center", fontsize=9, color="#1E293B")
    style_axes(ax)
    ax.grid(axis="y", color="#E2E8F0", linewidth=0.8)
    fig.tight_layout()
    path = ASSETS / "sensitivity.png"
    fig.savefig(path, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return path


def load_box_summary():
    path = ROOT / "out/svld_box_calib/images.csv"
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    by_scene: dict[str, list[float]] = {}
    for row in rows:
        err = abs(float(row["f_est"]) - float(row["f_gt"])) / float(row["f_gt"]) * 100.0
        by_scene.setdefault(row["scene"], []).append(err)
    summary = {}
    for scene, values in by_scene.items():
        values = sorted(values)
        n = len(values)
        summary[scene] = {
            "n": n,
            "median": statistics.median(values),
            "p90": values[min(n - 1, round((n - 1) * 0.9))],
            "max": values[-1],
            "pass1": sum(v < 1.0 for v in values),
        }
    all_values = sorted(v for values in by_scene.values() for v in values)
    summary["*"] = {
        "n": len(all_values),
        "median": statistics.median(all_values),
        "p90": all_values[min(len(all_values) - 1, round((len(all_values) - 1) * 0.9))],
        "max": all_values[-1],
        "pass1": sum(v < 1.0 for v in all_values),
    }
    return summary


def write_csv():
    rows = [
        ["kelompok", "metode", "error_f_median", "pass_rate", "status", "catatan"],
        ["Model f", "GeoCalib", "14,9%", "20/100", "Gagal", "Hanya session0_centre; 0cam 1.810 vs 3.744 px"],
        ["Model f", "AnyCalib", "18,2%", "6/100", "Gagal", "Lebih buruk dari GeoCalib"],
        ["Model f", "Fusion Geo+Any", "17,0%", "17/100", "Gagal", "Bias searah; anchor per kamera 4,28%"],
        ["VP", "VP jalan + f GT", "0,20° pitch", "95/100 pose", "Untuk pose", "Bukan estimator f; Δyaw 0,05°"],
        ["VP", "VP jalan + f GeoCalib", "2,46° pitch", "47/100 pose", "Gagal", "48/53 kegagalan murni f"],
        ["VP", "VP vertikal otomatis", "77,6% / 9,0%", "0/2; 4/18", "Gagal", "0cam; 1cam; sudut 35–43°"],
        ["VP", "Gravitasi + VP", "20,2%", "20/100", "Gagal", "Hanya session0_centre 20/20"],
        ["VP", "GlobustVP", "—", "0 inlier", "Gagal", "Vertikal 24–35°"],
        ["VP", "Stop line / crosswalk", "—", "0/14.592", "Tidak feasible", "Tidak ada crosswalk di SVLD"],
        ["Anchor", "Lane fit + lebar lajur", "60–64%", "0/45", "Gagal", "RMS 11–139 px"],
        ["Anchor", "Lebar lajur", "2,7–3,56 m", "—", "Tidak universal", "3,6 m hanya asumsi"],
        ["Box", "3D box GT world-space", "0,0103%", "50/50 <1%", "Batas atas", "Box GT = self-consistency"],
        ["Box", "3D box realistic noise", "1,86%", "140/150 <5%", "Target", "Dim 3%, pos 0,3 m, yaw 2°, 2D 1 px"],
        ["Detector", "CenterLoc3D epoch 13", "vertex 5,5–9,1 px", "—", "Belum layak", "2D IoU 0,80–0,88; box 3D meleset"],
        ["Detector", "yolo3Dbbox", "H20/W7/L15", "—", "Belum layak", "Dimensi box buruk"],
        ["Anchor", "Kontainer 20 ft Cawang", "0,2%", "—", "Terbukti", "6,046 vs 6,058 m"],
    ]
    path = HERE / "ringkasan-f.csv"
    with path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.writer(fh)
        writer.writerows(rows)
    return path


def build():
    accuracy = chart_accuracy()
    pose = chart_pose()
    sensitivity = chart_sensitivity()
    box = load_box_summary()
    csv_path = write_csv()

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # ---------------------------------------------------------------- slide 1
    slide = prs.slides.add_slide(blank)
    bg = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, prs.slide_width, prs.slide_height)
    bg.fill.solid()
    bg.fill.fore_color.rgb = NAVY
    bg.line.fill.background()
    add_text(slide, "SVLD-3D · EVALUASI KALIBRASI", 0.9, 1.05, 11.5, 0.35,
             size=11, bold=True, color=RGBColor(0x93, 0xC5, 0xFD))
    add_text(slide, "Mendapatkan f dari CCTV", 0.9, 1.55, 11.5, 1.0,
             size=42, bold=True, color=WHITE)
    add_text(slide, "Apa yang bekerja, apa yang gagal, dan seberapa jauh", 0.9, 2.55, 11.5, 0.5,
             size=20, color=RGBColor(0xCB, 0xD5, 0xE1))
    cards = [
        ("20/100", "GeoCalib"),
        ("95/100", "VP pose dengan f GT"),
        ("99,99%", "3D box GT"),
    ]
    for i, (number, label) in enumerate(cards):
        left = 0.9 + i * 4.05
        card = slide.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE, Inches(left), Inches(3.65), Inches(3.65), Inches(1.35)
        )
        card.fill.solid()
        card.fill.fore_color.rgb = RGBColor(0x1E, 0x29, 0x3B)
        card.line.color.rgb = RGBColor(0x33, 0x41, 0x55)
        tf = card.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        tf.margin_left = Inches(0.2)
        p = tf.paragraphs[0]
        p.text = number
        _font(p, 26, True, WHITE)
        p2 = tf.add_paragraph()
        p2.text = label
        _font(p2, 11, False, RGBColor(0xCB, 0xD5, 0xE1))
    add_text(slide, "29 November 2026 · 5 scene · 14.592 frame", 0.9, 6.55, 11.5, 0.3,
             size=11, color=RGBColor(0x94, 0xA3, 0xB8))

    # ---------------------------------------------------------------- slide 2
    slide = prs.slides.add_slide(blank)
    add_title(slide, "Satu VP tidak cukup")
    eq = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.6), Inches(1.55), Inches(5.9), Inches(2.55)
    )
    eq.fill.solid()
    eq.fill.fore_color.rgb = LIGHT
    eq.line.color.rgb = RGBColor(0xCB, 0xD5, 0xE1)
    tf = eq.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0.25)
    tf.margin_top = Inches(0.18)
    p = tf.paragraphs[0]
    p.text = "pitch = atan((cy − v) / f)"
    _font(p, 17, False, DARK, "Consolas")
    p2 = tf.add_paragraph()
    p2.text = "yaw   = atan((u − cx) · cos(pitch) / f)"
    _font(p2, 17, False, DARK, "Consolas")
    add_text(slide, "2 persamaan  ·  3 unknown: f, pitch, yaw", 0.6, 4.3, 5.9, 0.35,
             size=14, bold=True, color=BLUE)
    add_text(slide, "VP jalan memberi arah/pose. Tanpa f, skala tidak teridentifikasi.",
             0.6, 4.7, 5.9, 0.7, size=13, color=DARK)

    gt_rows = [["Scene", "f GT (px)", "Pitch GT"]]
    for scene, f, pitch in [
        ("0cam", "3.743,8", "6,43°"),
        ("1cam", "1.142,3", "19,12°"),
        ("session0_centre", "2.878,1", "10,24°"),
        ("session0_right", "3.994,2", "9,01°"),
        ("session6_right", "3.384,3", "15,07°"),
    ]:
        gt_rows.append([scene, f, pitch])
    add_table(slide, gt_rows, 6.85, 1.55, 5.85, 2.95,
              col_widths=[2.4, 1.7, 1.75], font_size=11)
    add_text(slide, "GT dari Calib XML; reproyeksi 8.142 objek: median 0,74 px.",
             6.85, 4.6, 5.85, 0.4, size=10, color=GRAY)
    add_callout(slide, "VP jalan = estimator pose, bukan estimator f.",
                0.6, 5.65, 12.1, 0.85, color=ORANGE, pale=PALE_ORANGE)
    add_footer(slide, 2)

    # ---------------------------------------------------------------- slide 3
    slide = prs.slides.add_slide(blank)
    add_title(slide, "Model f: hanya 1 scene yang cocok")
    add_image(slide, accuracy, 0.45, 1.4, width=7.35)
    add_bullets(slide, [
        "GeoCalib 20/100 · median Δf 14,9%",
        "AnyCalib 6/100 · median Δf 18,2%",
        "Fusion Geo+Any 17/100 · tidak membantu",
        "0cam: f 1.810 vs GT 3.744 px",
        "Hanya session0_centre yang <5%",
    ], 8.0, 1.55, 4.7, 4.0, size=14)
    add_callout(slide, "Model f buta tidak cukup untuk 4/5 scene.",
                0.6, 6.05, 12.1, 0.75, color=RED, pale=PALE_RED)
    add_footer(slide, 3)

    # ---------------------------------------------------------------- slide 4
    slide = prs.slides.add_slide(blank)
    add_title(slide, "VP jalan: pose bagus kalau f benar")
    add_image(slide, pose, 0.55, 1.55, width=6.35)
    add_bullets(slide, [
        "f GT: 95/100 · Δpitch 0,20° · Δyaw 0,05°",
        "f GeoCalib: 47/100 · Δpitch 2,46°",
        "48/53 kegagalan murni karena f",
        "5 outlier VP; median temporal 5/5",
        "VP identik di 99/100 citra",
    ], 7.15, 1.55, 5.55, 4.0, size=14)
    add_callout(slide, "VP bukan bottleneck. f yang bottleneck.",
                0.6, 6.05, 12.1, 0.75, color=GREEN, pale=PALE_GREEN)
    add_footer(slide, 4)

    # ---------------------------------------------------------------- slide 5
    slide = prs.slides.add_slide(blank)
    add_title(slide, "VP kedua & anchor: gagal di SVLD")
    rows = [
        ["Metode", "Hasil", "Status"],
        ["VP vertikal otomatis", "0cam 2/20 · 1cam 4/18", "Gagal"],
        ["Gravitasi + VP", "20/100 · hanya centre", "Gagal"],
        ["GlobustVP", "0 inlier · 24–35°", "Gagal"],
        ["Vehicle VP / deep_vp", "rasio f 0,12–1,10", "Gagal"],
        ["Stop line / crosswalk", "0 / 14.592 frame", "Tidak feasible"],
        ["Lane fit + lebar lajur", "0/45 · Δf 60–64%", "Gagal"],
        ["Lebar lajur", "2,7–3,56 m", "3,6 m tidak universal"],
    ]
    add_table(slide, rows, 0.6, 1.45, 12.1, 4.25,
              col_widths=[3.1, 5.3, 3.7], font_size=12)
    add_callout(slide, "Tidak ada arah ortogonal yang andal di SVLD.",
                0.6, 6.0, 12.1, 0.8, color=RED, pale=PALE_RED)
    add_footer(slide, 5)

    # ---------------------------------------------------------------- slide 6
    slide = prs.slides.add_slide(blank)
    add_title(slide, "3D box PnP: jalur paling akurat")
    rows = [["Scene", "Median error", "p90", "Lulus <1%"]]
    labels = {
        "0cam": "0cam",
        "1cam": "1cam",
        "session0_centre": "session0_centre",
        "session0_right": "session0_right",
        "session6_right": "session6_right",
        "*": "Overall",
    }
    for key in ["0cam", "1cam", "session0_centre", "session0_right", "session6_right", "*"]:
        item = box[key]
        rows.append([
            labels[key],
            f"{item['median']:.4f}%",
            f"{item['p90']:.4f}%",
            f"{item['pass1']}/{item['n']}",
        ])
    add_table(slide, rows, 0.6, 1.45, 5.85, 3.55,
              col_widths=[2.3, 1.45, 1.2, 0.9], font_size=10.5)
    add_text(slide, "50 citra · 5 scene · box GT world-space",
             0.6, 5.15, 5.85, 0.3, size=10, color=GRAY)
    add_image(slide, sensitivity, 6.7, 1.4, width=6.0)
    add_callout(slide, "99,99% = batas atas box GT. 1,86% = target detektor realistis.",
                0.6, 5.95, 12.1, 0.8, color=GREEN, pale=PALE_GREEN)
    add_footer(slide, 6)

    # ---------------------------------------------------------------- slide 7
    slide = prs.slides.add_slide(blank)
    add_title(slide, "Detektor 3D belum siap")
    overlay = ROOT / "out/centerloc3d_test/overlays/d_worst1.jpg"
    if overlay.exists():
        add_image(slide, overlay, 0.5, 1.45, width=6.55)
        add_text(slide, "Merah: prediksi CenterLoc3D. Hijau: GT/base point.",
                 0.5, 5.25, 6.55, 0.3, size=9, color=GRAY)
    add_bullets(slide, [
        "Checkpoint epoch 13 — paper 100 epoch",
        "Vertex error 5,5–9,1 px",
        "2D IoU 0,80–0,88; box 3D meleset",
        "yolo3Dbbox: H20 / W7 / L15",
        "Belum layak untuk PnP f",
    ], 7.35, 1.5, 5.3, 4.0, size=13.5)
    add_callout(slide, "2D IoU tinggi ≠ box 3D akurat.",
                0.6, 5.9, 12.1, 0.75, color=RED, pale=PALE_RED)
    add_footer(slide, 7)

    # ---------------------------------------------------------------- slide 8
    slide = prs.slides.add_slide(blank)
    add_title(slide, "Kesimpulan")
    cards = [
        ("20/100", "GeoCalib", RED, PALE_RED),
        ("95/100", "VP pose dengan f GT", GREEN, PALE_GREEN),
        ("99,99% / 1,86%", "3D box GT / realistis", BLUE, PALE_BLUE),
    ]
    for i, (number, label, color, pale) in enumerate(cards):
        left = 0.6 + i * 4.15
        card = slide.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE, Inches(left), Inches(1.45), Inches(3.75), Inches(1.35)
        )
        card.fill.solid()
        card.fill.fore_color.rgb = pale
        card.line.color.rgb = color
        tf = card.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        tf.margin_left = Inches(0.18)
        p = tf.paragraphs[0]
        p.text = number
        _font(p, 22, True, color)
        p2 = tf.add_paragraph()
        p2.text = label
        _font(p2, 10.5, False, DARK)
    add_bullets(slide, [
        "Tidak ada f buta yang konsisten <5%.",
        "VP: pose, bukan f.",
        "f dari anchor / 3D box / spesifikasi.",
        "Lalu VP untuk pitch/yaw.",
    ], 0.75, 3.25, 6.0, 2.4, size=15)
    add_callout(slide, "Produksi: f dari anchor / 3D box / spec → VP untuk pose.",
                6.95, 3.25, 5.75, 1.15, color=GREEN, pale=PALE_GREEN)
    add_text(slide, "Rujukan: reports/svld-vehicle-vp · reports/svld-vp · reports/centerloc3d-eval-2026-11-29",
             0.75, 6.2, 11.8, 0.35, size=9, color=GRAY)
    add_footer(slide, 8)

    pptx_path = HERE / "presentasi-f.pptx"
    prs.save(pptx_path)
    print("wrote", pptx_path)
    print("wrote", csv_path)
    for p in (accuracy, pose, sensitivity):
        print("wrote", p)


if __name__ == "__main__":
    build()
