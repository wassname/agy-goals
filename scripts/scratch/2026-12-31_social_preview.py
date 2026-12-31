#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow"]
# ///
"""Generate 1280x640 GitHub social preview for agy-goals."""

from __future__ import annotations

import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs" / "assets" / "social_preview.png"
W, H = 1280, 640


def find_font(pattern: str, fallback: str = "DejaVu Sans") -> str:
    for q in (pattern, fallback):
        p = subprocess.run(["fc-match", "-f", "%{file}", q], text=True, capture_output=True)
        if p.returncode == 0 and p.stdout.strip() and Path(p.stdout.strip()).is_file():
            return p.stdout.strip()
    raise RuntimeError(f"No font found for {pattern}")


def load_font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size)


def draw_check(draw: ImageDraw.ImageDraw, x: int, y: int, size: int, color: str) -> None:
    w = max(2, size // 7)
    pts = [
        (x + int(size * 0.14), y + int(size * 0.56)),
        (x + int(size * 0.42), y + int(size * 0.82)),
        (x + int(size * 0.86), y + int(size * 0.22)),
    ]
    draw.line(pts, fill=color, width=w, joint="curve")


def draw_triangle(draw: ImageDraw.ImageDraw, x: int, y: int, size: int, color: str) -> None:
    pts = [
        (x + int(size * 0.24), y + int(size * 0.20)),
        (x + int(size * 0.82), y + int(size * 0.50)),
        (x + int(size * 0.24), y + int(size * 0.80)),
    ]
    draw.polygon(pts, fill=color)


def draw_box(draw: ImageDraw.ImageDraw, x: int, y: int, size: int, color: str) -> None:
    pad = int(size * 0.18)
    w = max(2, size // 9)
    draw.rounded_rectangle([x + pad, y + pad, x + size - pad, y + size - pad], radius=3, outline=color, width=w)


def draw_glyph(draw: ImageDraw.ImageDraw, kind: str, x: int, y: int, size: int) -> None:
    if kind == "done":
        draw_check(draw, x, y, size, "#94A3B8")
    elif kind == "active":
        draw_triangle(draw, x, y, size, "#F8FAFC")
    else:
        draw_box(draw, x, y, size, "#64748B")


def main() -> None:
    mono_bold = find_font("JetBrainsMono Nerd Font Mono:style=Bold", "DejaVu Sans Mono:style=Bold")
    mono_reg = find_font("JetBrainsMono Nerd Font Mono:style=Regular", "DejaVu Sans Mono")
    sans_bold = find_font("JetBrainsMonoNL Nerd Font Propo:style=ExtraBold", "DejaVu Sans:style=Bold")
    sans_reg = find_font("DejaVu Sans:style=Book", "DejaVu Sans")

    img = Image.new("RGB", (W, H), "#0B1120")
    draw = ImageDraw.Draw(img)

    # Subtle monochrome top rule
    draw.rectangle([0, 0, W, 6], fill="#CBD5E1")

    f_title = load_font(sans_bold, 80)
    f_sub = load_font(sans_reg, 31)
    f_bar = load_font(mono_reg, 19)
    f_hdr_b = load_font(mono_bold, 25)
    f_hdr_r = load_font(mono_reg, 25)
    f_row_b = load_font(mono_bold, 23)
    f_row_r = load_font(mono_reg, 23)
    f_note = load_font(mono_reg, 21)
    f_note_b = load_font(mono_bold, 21)

    margin_x = 64
    draw.text((margin_x, 48), "agy-goals", font=f_title, fill="#F8FAFC")
    draw.text(
        (margin_x, 148),
        "Session goals, edit locks & read-only verifier for Antigravity CLI",
        font=f_sub,
        fill="#94A3B8",
    )

    # Terminal widget card
    card = [margin_x, 220, W - margin_x, H - 48]
    draw.rounded_rectangle(card, radius=18, fill="#0F172A", outline="#334155", width=2)

    # Window header
    draw.rounded_rectangle([card[0], card[1], card[2], card[1] + 44], radius=18, fill="#1E293B")
    draw.rectangle([card[0], card[1] + 22, card[2], card[1] + 44], fill="#1E293B")
    for idx in range(3):
        cx = card[0] + 26 + idx * 22
        cy = card[1] + 22
        draw.ellipse([cx - 6, cy - 6, cx + 6, cy + 6], fill="#475569")
    draw.text((card[0] + 102, card[1] + 10), "agy  ·  statusLine", font=f_bar, fill="#94A3B8")

    # 5-line monochrome statusLine
    x0 = card[0] + 32
    y = card[1] + 72

    # Line 1: 4664ac-v1.md  ✓▸◻  1/3  │  Find metastable layer-16 steering states
    x = x0
    label = "4664ac-v1.md"
    draw.text((x, y), label, font=f_hdr_b, fill="#F8FAFC")
    lw = draw.textlength(label, font=f_hdr_b)
    draw.line([x, y + 32, x + lw, y + 32], fill="#64748B", width=2)
    x += int(lw) + 24

    for kind in ("done", "active", "open"):
        draw_glyph(draw, kind, x, y + 3, 24)
        x += 26
    x += 14
    draw.text((x, y), "1/3", font=f_hdr_r, fill="#94A3B8")
    x += 62
    draw.line([x, y + 3, x, y + 29], fill="#475569", width=2)
    x += 18
    draw.text((x, y), "Find metastable layer-16 steering states", font=f_hdr_r, fill="#E2E8F0")

    # Line 2: ▸ 2. Metastable states separate cleanly  ✓▸◻ 1/3
    y += 58
    draw_glyph(draw, "active", x0 + 22, y + 3, 22)
    draw.text((x0 + 52, y), "2.", font=f_row_r, fill="#94A3B8")
    g_title = "Metastable states separate cleanly"
    draw.text((x0 + 88, y), g_title, font=f_row_b, fill="#F8FAFC")
    gx = x0 + 88 + int(draw.textlength(g_title, font=f_row_b)) + 26
    for kind in ("done", "active", "open"):
        draw_glyph(draw, kind, gx, y + 3, 22)
        gx += 24
    draw.text((gx + 10, y), "1/3", font=f_row_r, fill="#94A3B8")

    # Line 3: ▸ Sweep layer 16 steering alpha
    y += 48
    draw_glyph(draw, "active", x0 + 52, y + 3, 22)
    draw.text((x0 + 82, y), "Sweep layer 16 steering alpha", font=f_row_b, fill="#E2E8F0")

    # Line 4: ? Needs you: ...
    y += 54
    prefix = "? Needs you:"
    draw.text((x0 + 22, y), prefix, font=f_note_b, fill="#F8FAFC")
    pw = int(draw.textlength(prefix, font=f_note_b))
    draw.text((x0 + 22 + pw + 12, y), "include layer 20 too? (default: finish layer 16 first)", font=f_note, fill="#CBD5E1")

    # Line 5: i You should know: ...
    y += 44
    draw.text(
        (x0 + 22, y),
        "i You should know: baseline used greedy decoding; sweep used temp 0.7",
        font=f_note,
        fill="#94A3B8",
    )

    OUT.parent.mkdir(parents=True, exist_ok=True)
    img.save(OUT, format="PNG", optimize=True)
    thumb = img.resize((320, 160), Image.Resampling.LANCZOS)
    thumb.save("/tmp/agy_goals_social_320.png", format="PNG", optimize=True)
    print(f"Saved {OUT} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
