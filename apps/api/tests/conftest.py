from __future__ import annotations

from pathlib import Path

import pytest
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen


def build_test_font(
    path: Path,
    family: str = "Matcher Test GBK Pro Pr6N",
    weight: int = 400,
    italic: bool = False,
    extra_codepoint: int | None = None,
) -> Path:
    builder = FontBuilder(1000, isTTF=True)
    glyph_order = [".notdef", "space", "A", "uni4E00"]
    character_map = {0x20: "space", 0x41: "A", 0x4E00: "uni4E00"}
    if extra_codepoint is not None:
        glyph_order.append(f"uni{extra_codepoint:04X}")
        character_map[extra_codepoint] = glyph_order[-1]
    builder.setupGlyphOrder(glyph_order)
    builder.setupCharacterMap(character_map)
    glyphs = {}
    for glyph_name in glyph_order:
        pen = TTGlyphPen(None)
        if glyph_name not in {".notdef", "space"}:
            pen.moveTo((50, 0))
            pen.lineTo((550, 0))
            pen.lineTo((550, 700))
            pen.lineTo((50, 700))
            pen.closePath()
        glyphs[glyph_name] = pen.glyph()
    builder.setupGlyf(glyphs)
    builder.setupHorizontalMetrics({name: (600, 0) for name in glyph_order})
    builder.setupHorizontalHeader(ascent=800, descent=-200)
    builder.setupNameTable({
        "familyName": family,
        "styleName": "Italic" if italic else ("Bold" if weight >= 600 else "Regular"),
        "uniqueFontIdentifier": f"{family}-{weight}-{int(italic)}-{extra_codepoint}",
        "fullName": family,
        "psName": family.replace(" ", ""),
        "version": "Version 1.0",
    })
    builder.setupOS2(
        sTypoAscender=800,
        sTypoDescender=-200,
        usWinAscent=800,
        usWinDescent=200,
        usWeightClass=weight,
        fsSelection=0x01 if italic else 0,
    )
    builder.setupPost(italicAngle=-12 if italic else 0)
    builder.setupMaxp()
    builder.save(path)
    return path


@pytest.fixture
def font_factory():
    return build_test_font
