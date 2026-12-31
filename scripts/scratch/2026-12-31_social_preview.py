#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow"]
# ///
"""Generate 1280x640 GitHub social preview for agy-tasks."""

from __future__ import annotations

import math
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs" / "assets" / "social_preview.png"
W, H = 1280, 640


def find_font(pattern: str, fallback: str = "DejaVu Sans") -> str:
    for q in (pattern, fallback):
        p = subprocess.run(
            ["fc-match", "-f", "%{file}", q],
            text=True,
            capture_output=True,
        )
        if p.returncode == 0 and p.stdout.strip() and Path(p.stdout.strip()).is_file():
            return p.stdout.strip()
    raise RuntimeError(f"No font found for {pattern}")


def load_font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size)


def draw_check(draw: ImageDraw.ImageDraw, x: int, y: int, size: int, color: str) -> None:
    w = max(3, size // 6)
    pts = [
        (x + int(size * 0.12), y + int(size * 0.54)),
        (x + int(size * 0.40), y + int(size * 0.82)),
        (x + int(size * 0.88), y + int(size * 0.22)),
    ]
    draw.line(pts, fill=color, width=w, joint="curve")


def draw_star(draw: ImageDraw.ImageDraw, x: int, y: int, size: int, color: str) -> None:
    cx = x + size / 2
    cy = y + size / 2
    r = size * 0.42
    w = max(3, size // 7)
    for deg in (0, 60, 120):
        rad = math.radians(deg)
        dx = math.cos(rad) * r
        dy = math.sin(rad) * r
        draw.line([(cx - dx, cy - dy), (cx + dx, cy + dy)], fill=color, width=w)


def draw_box(draw: ImageDraw.ImageDraw, x: int, y: int, size: int, color: str) -> None:
    pad = int(size * 0.16)
    w = max(2, size // 8)
    draw.rounded_rectangle(
        [x + pad, y + pad, x + size - pad, y + size - pad],
        radius=4,
        outline=color,
        width=w,
    )


def draw_glyph(draw: ImageDraw.ImageDraw, kind: str, x: int, y: int, size: int) -> None:
    if kind == "done":
        draw_check(draw, x, y, size, "#22C55E")
    elif kind == "active":
        draw_star(draw, x, y, size, "#EAB308")
    else:
        draw_box(draw, x, y, size, "#38BDF8")


def main() -> None:
    mono_bold = find_font("JetBrainsMono Nerd Font Mono:style=Bold", "DejaVu Sans Mono:style=Bold")
    mono_reg = find_font("JetBrainsMono Nerd Font Mono:style=Regular", "DejaVu Sans Mono")
    sans_bold = find_font("JetBrainsMonoNL Nerd Font Propo:style=ExtraBold", "DejaVu Sans:style=Bold")
    sans_reg = find_font("DejaVu Sans:style=Book", "DejaVu Sans")

    img = Image.new("RGB", (W, H), "#0B1120")
    draw = ImageDraw.Draw(img)

    # Top accent bar (>= 40 px margins everywhere)
    draw.rectangle([0, 0, W, 8], fill="#38BDF8")

    f_title = load_font(sans_bold, 82)
    f_sub = load_font(sans_reg, 34)
    f_mono_lg = load_font(mono_bold, 30)
    f_mono_md = load_font(mono_reg, 26)
    f_mono_b = load_font(mono_bold, 26)

    margin_x = 72
    draw.text((margin_x, 54), "agy-tasks", font=f_title, fill="#F8FAFC")
    draw.text(
        (margin_x, 156),
        "Clickable task.md widget & hooks for Antigravity CLI",
        font=f_sub,
        fill="#94A3B8",
    )

    # Terminal widget card
    card = [margin_x, 232, W - margin_x, H - 56]
    draw.rounded_rectangle(card, radius=20, fill="#111827", outline="#334155", width=3)

    # Window bar
    draw.rounded_rectangle([card[0], card[1], card[2], card[1] + 46], radius=20, fill="#1E293B")
    draw.rectangle([card[0], card[1] + 24, card[2], card[1] + 46], fill="#1E293B")
    for idx, col in enumerate(("#EF4444", "#EAB308", "#22C55E")):
        cx = card[0] + 28 + idx * 24
        cy = card[1] + 23
        draw.ellipse([cx - 7, cy - 7, cx + 7, cy + 7], fill=col)
    draw.text((card[0] + 108, card[1] + 10), "agy  ·  statusLine", font=load_font(mono_reg, 20), fill="#94A3B8")

    # Widget lines
    x0 = card[0] + 36
    y = card[1] + 72

    # Line 1: ● task.md  ✔✳◻  1/3  |  Verify layer 16 steering
    x = x0
    draw.ellipse([x, y + 10, x + 16, y + 26], fill="#EAB308")
    x += 30
    draw.text((x, y), "task.md", font=f_mono_lg, fill="#38BDF8")
    tw = draw.textlength("task.md", font=f_mono_lg)
    draw.line([x, y + 36, x + tw, y + 36], fill="#38BDF8", width=2)
    x += int(tw) + 26

    for kind in ("done", "active", "open"):
        draw_glyph(draw, kind, x, y + 4, 28)
        x += 32
    x += 12
    draw.text((x, y), "1/3", font=f_mono_lg, fill="#94A3B8")
    x += 72
    draw.line([x, y + 4, x, y + 34], fill="#475569", width=3)
    x += 22
    draw.text((x, y), "Verify layer 16 steering", font=f_mono_lg, fill="#CBD5E1")

    # Line 2: active goal
    y += 66
    draw_glyph(draw, "active", x0 + 26, y + 3, 24)
    draw.text((x0 + 62, y), "Map metastable directions", font=f_mono_b, fill="#F8FAFC")
    gx = x0 + 492
    for kind in ("done", "active", "open"):
        draw_glyph(draw, kind, gx, y + 3, 24)
        gx += 28
    draw.text((gx + 10, y), "1/3", font=f_mono_md, fill="#94A3B8")

    # Line 3: active subtask
    y += 50
    draw_glyph(draw, "active", x0 + 62, y + 3, 24)
    draw.text((x0 + 98, y), "Sweep layer 16 alpha grid", font=f_mono_b, fill="#E2E8F0")

    # Line 4: pending subtask
    y += 46
    draw_glyph(draw, "open", x0 + 62, y + 3, 24)
    draw.text((x0 + 98, y), "Compare against null baseline", font=f_mono_md, fill="#94A3B8")

    # Line 5: pending goal
    y += 52
    draw_glyph(draw, "open", x0 + 26, y + 3, 24)
    draw.text((x0 + 62, y), "Write demo & verify with subagent", font=f_mono_md, fill="#CBD5E1")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    img.save(OUT, format="PNG", optimize=True)
    thumb = img.resize((320, 160), Image.Resampling.LANCZOS)
    thumb.save("/tmp/agy_tasks_social_320.png", format="PNG", optimize=True)
    print(f"Saved {OUT} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
