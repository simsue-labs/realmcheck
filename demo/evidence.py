#!/usr/bin/env python3
"""Render a captured realmcheck run as a terminal image for docs/evidence/.

Every line in the image is a line the tool printed; nothing is typed by hand.
The captured text files next to the images are the source of truth, and
docs/evidence/README.md says when and against what each one was run.
"""
from __future__ import annotations

import os
import sys

from PIL import Image, ImageDraw, ImageFont

MONO_R = "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf"
MONO_B = "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf"
SANS_B = "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"
SANS_R = "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"

BG = (11, 14, 20)
BAR = (22, 27, 36)
BORDER = (44, 55, 72)
TXT = (231, 238, 247)
MUTE = (128, 141, 160)
GREEN = (86, 227, 159)
RED = (255, 116, 108)
BLUE = (126, 178, 255)

LINE_H = 27
PAD = 34
BAR_H = 54


def colour_for(line: str) -> tuple[int, int, int]:
    s = line.strip()
    if s.startswith("ok "):
        return GREEN
    if "FAIL" in s[:24]:
        return RED
    if s.startswith("verdict: PASS"):
        return GREEN
    if s.startswith("verdict: FAIL"):
        return RED
    if s.startswith("realmcheck ·"):
        return BLUE
    if s.startswith("repository:") or s.startswith("deployed under"):
        return MUTE
    if s.startswith("- "):
        return RED
    return TXT


def render(text: str, out: str, title: str, caption: str) -> str:
    lines = text.rstrip("\n").split("\n")
    width = 1500
    height = BAR_H + PAD + len(lines) * LINE_H + PAD + 34
    img = Image.new("RGB", (width, height), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, width, BAR_H], fill=BAR)
    for i, colour in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        d.ellipse([22 + i * 26, 18, 40 + i * 26, 36], fill=colour)
    d.text((110, 16), title, font=ImageFont.truetype(SANS_B, 20), fill=MUTE)
    y = BAR_H + PAD
    mono = ImageFont.truetype(MONO_R, 17)
    for line in lines:
        d.text((PAD, y), line.rstrip(), font=mono, fill=colour_for(line))
        y += LINE_H
    d.text((PAD, y + 14), caption, font=ImageFont.truetype(SANS_R, 17), fill=MUTE)
    img.save(out)
    return out


if __name__ == "__main__":
    src, out, title = sys.argv[1], sys.argv[2], sys.argv[3]
    caption = sys.argv[4] if len(sys.argv) > 4 else ""
    with open(src, encoding="utf-8") as fh:
        render(fh.read(), out, title, caption)
    print(out)
