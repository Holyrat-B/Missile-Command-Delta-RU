"""Кириллица на скелете родного шрифта игры.

Идея: не подсовывать чужой шрифт целиком, а достроить родной.
  * буквы-двойники (А В Е К М Н О Р С Т Х) берутся из СОБСТВЕННОЙ латиницы игры
    (A B E K M H O P C T X) — форма, вес и ширина родные на 100%;
  * остальные русские буквы берутся у свободного шрифта-донора (PT Sans Narrow /
    Fira Sans Condensed, лицензия SIL OFL), масштабируются под высоту прописных
    игры;
  * служебные поля шрифта (единицы em, метрики, кернинг латиницы) остаются родными.

Запуск:
  uv run --python 3.11 --with fonttools python tools/cyr_fonts.py build \
      --base fonts/game_ttf/<родной>.ttf --donor fonts/candidates/<донор>.ttf \
      --out fonts/cyr/<имя>.ttf [--report]
"""
import argparse
import os
import sys

from fontTools.misc.transform import Transform
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont, newTable

# Корень проекта; рабочие папки — внутри «02 Интеграция в игру».
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PROJ = os.path.join(ROOT, "02 Интеграция в игру")

# Русские буквы, у которых форма совпадает с латинской (двойники).
# У «У» хвост другой, поэтому она берётся у донора.
TWINS = {
    0x0410: "A", 0x0412: "B", 0x0415: "E", 0x041A: "K", 0x041C: "M",
    0x041D: "H", 0x041E: "O", 0x0420: "P", 0x0421: "C", 0x0422: "T",
    0x0425: "X",
}
CYR_RANGE = list(range(0x410, 0x450)) + [0x401, 0x451]


def cap_height(font):
    if "OS/2" in font and getattr(font["OS/2"], "sCapHeight", None):
        return font["OS/2"].sCapHeight
    cmap = font.getBestCmap()
    g = font["glyf"][cmap["H"]]
    return g.yMax - g.yMin


def copy_glyph(src, order, name, scale=1.0, dx=0.0, dy=0.0):
    """Копирует контур глифа из другого шрифта, при необходимости масштабируя.

    Составные буквы (Й, Ё) разбираются на контуры: иначе они тянут за собой
    чужие куски, которых в родном шрифте игры нет, и буква выходит пустой.
    """
    pen = TTGlyphPen(order)
    gs = src.getGlyphSet()
    rec = DecomposingRecordingPen(gs)
    gs[name].draw(rec)
    t = Transform(scale, 0, 0, scale, dx, dy)
    rec.replay(TransformPen(pen, t))
    return pen.glyph()


def build(base_path, donor_path, out_path, report=False):
    base = TTFont(base_path)
    donor = TTFont(donor_path)

    if "glyf" not in base or "glyf" not in donor:
        raise SystemExit("нужен шрифт в формате TrueType (glyf), а не CFF")

    base_cap, donor_cap = cap_height(base), cap_height(donor)
    scale = base_cap / donor_cap
    base_cmap = base.getBestCmap()
    donor_cmap = donor.getBestCmap()
    order = base.getGlyphOrder()
    hmtx = base["hmtx"]
    glyf = base["glyf"]
    cmap_tables = base["cmap"]

    added, missed = [], []
    for code in CYR_RANGE:
        ch = chr(code)
        name = "uni%04X" % code
        if code in TWINS and TWINS[code] in base_cmap:
            src_name = TWINS[code]
            glyph = copy_glyph(base, order, src_name)
            adv = hmtx[src_name][0]
            source = f"родная {src_name}"
        elif code in donor_cmap:
            src_name = donor_cmap[code]
            glyph = copy_glyph(donor, order, src_name, scale=scale)
            adv = round(donor["hmtx"][src_name][0] * scale)
            source = f"донор {src_name} (x{scale:.3f})"
        else:
            missed.append(ch)
            continue
        if name not in order:
            order.append(name)
            glyf.glyphs[name] = glyph
            hmtx.metrics[name] = (adv, 0)
        for table in cmap_tables.tables:
            if table.isUnicode():
                table.cmap[code] = name
        added.append((ch, source, adv))

    base["maxp"].numGlyphs = len(order)
    if "post" in base:
        base["post"].formatType = 2.0
        base["post"].glyphOrder = order
    base.setGlyphOrder(order)

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    base.save(out_path)

    if report:
        print(f"вход: {os.path.basename(base_path)} + {os.path.basename(donor_path)}")
        print(f"высота прописных: игра {base_cap}, донор {donor_cap}, масштаб {scale:.3f}")
        print(f"добавлено букв: {len(added)}")
        for ch, source, adv in added:
            print(f"   {ch}  ←  {source:<28} ширина {adv}")
        if missed:
            print("не найдено у донора:", "".join(missed))
    return out_path


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--base", required=True)
    b.add_argument("--donor", required=True)
    b.add_argument("--out", required=True)
    b.add_argument("--report", action="store_true")
    a = ap.parse_args()
    if a.cmd == "build":
        build(a.base, a.donor, a.out, a.report)


if __name__ == "__main__":
    sys.exit(main())
