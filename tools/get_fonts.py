#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Получение свободных шрифтов с кириллицей (SIL OFL) для патча.

Google Fonts отдаёт Roboto / Roboto Condensed только как вариативные шрифты
(один файл на все начертания). Игровой движок вариативные не понимает, поэтому
скачиваем вариативные и нарезаем из них статические начертания нужных весов,
плюс обрезаем до нужных символов (латиница + кириллица), чтобы не раздувать патч.

Результат: fonts/ttf/*.ttf
Запуск: uv run --python 3.11 --with fonttools python tools/get_fonts.py
"""
import os
import urllib.request

from fontTools.ttLib import TTFont
from fontTools.varLib import instancer
from fontTools import subset

# Корень проекта; рабочие папки — внутри «02 Интеграция в игру».
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PROJ = os.path.join(ROOT, "02 Интеграция в игру")
SRC = os.path.join(PROJ, "шрифты", "src")
OUT = os.path.join(PROJ, "шрифты", "ttf")
os.makedirs(SRC, exist_ok=True)
os.makedirs(OUT, exist_ok=True)

BASE = "https://raw.githubusercontent.com/google/fonts/main/ofl/"
REMOTE = {
    "RobotoCondensed[wght].ttf":        "robotocondensed/RobotoCondensed%5Bwght%5D.ttf",
    "RobotoCondensed-Italic[wght].ttf": "robotocondensed/RobotoCondensed-Italic%5Bwght%5D.ttf",
    "Roboto[wdth,wght].ttf":            "roboto/Roboto%5Bwdth%2Cwght%5D.ttf",
    "RobotoMono[wght].ttf":             "robotomono/RobotoMono%5Bwght%5D.ttf",
}

WEIGHT_NAMES = {
    100: "Thin", 200: "ExtraLight", 300: "Light", 400: "Regular",
    500: "Medium", 600: "SemiBold", 700: "Bold", 800: "ExtraBold", 900: "Black",
}

# что оставляем в шрифте: латиница, кириллица, пунктуация, символы игры
KEEP = (
    list(range(0x20, 0x7F))            # ASCII
    + list(range(0xA0, 0x180))         # Latin-1, Latin Extended-A
    + list(range(0x400, 0x460))        # кириллица
    + list(range(0x2010, 0x2030))      # тире, кавычки, многоточие
    + [0x2039, 0x203A, 0x20AC, 0x2122, 0x2190, 0x2192, 0x25A0, 0x25A1,
       0x2022, 0x2026, 0x00B7, 0x00A9, 0x00AE, 0x00B0, 0x00BD, 0x00BC, 0x00BE]
)


def download():
    for name, rel in REMOTE.items():
        dst = os.path.join(SRC, name)
        if os.path.exists(dst):
            print(f"  уже есть: {name} ({os.path.getsize(dst)} б)")
            continue
        url = BASE + rel
        print(f"  качаю: {name}")
        urllib.request.urlretrieve(url, dst)
        print(f"     {os.path.getsize(dst)} б")


def make(src_name, out_name, axes):
    f = TTFont(os.path.join(SRC, src_name))
    inst = instancer.instantiateVariableFont(f, axes, inplace=False)
    # обрезка до нужных символов
    opts = subset.Options()
    opts.layout_features = ["*"]
    opts.name_IDs = ["*"]
    opts.notdef_outline = True
    opts.recalc_bounds = True
    s = subset.Subsetter(options=opts)
    s.populate(unicodes=KEEP)
    s.subset(inst)
    dst = os.path.join(OUT, out_name)
    inst.save(dst)
    return os.path.getsize(dst)


def main():
    print("=== скачивание источников ===")
    download()
    print()
    print("=== нарезка начертаний ===")
    made = []
    for w, nm in WEIGHT_NAMES.items():
        n1 = make("RobotoCondensed[wght].ttf", f"RobotoCondensed-{nm}.ttf", {"wght": w})
        n2 = make("RobotoCondensed-Italic[wght].ttf", f"RobotoCondensed-{nm}Italic.ttf", {"wght": w})
        made.append((f"RobotoCondensed-{nm}", n1))
        made.append((f"RobotoCondensed-{nm}Italic", n2))
    for w in (300, 400, 500, 700, 900):
        nm = WEIGHT_NAMES[w]
        n = make("Roboto[wdth,wght].ttf", f"Roboto-{nm}.ttf", {"wdth": 100, "wght": w})
        made.append((f"Roboto-{nm}", n))
    for w in (400, 700):
        nm = WEIGHT_NAMES[w]
        n = make("RobotoMono[wght].ttf", f"RobotoMono-{nm}.ttf", {"wght": w})
        made.append((f"RobotoMono-{nm}", n))

    print(f"{'шрифт':<36} {'размер':>10}")
    total = 0
    for nm, sz in made:
        total += sz
        print(f"{nm:<36} {sz:>10}")
    print(f"{'ИТОГО':<36} {total:>10} б  ({total/1024/1024:.1f} МБ)")

    # проверка кириллицы
    print()
    RU = [0x410 + i for i in range(32)] + [0x430 + i for i in range(32)] + [0x401, 0x451]
    bad = []
    for nm, _ in made:
        f = TTFont(os.path.join(OUT, nm + ".ttf"), lazy=True)
        cm = f.getBestCmap()
        n = sum(1 for c in RU if c in cm)
        f.close()
        if n < 66:
            bad.append((nm, n))
    print("шрифтов с неполной кириллицей:", bad if bad else "нет, во всех 66 букв")


if __name__ == "__main__":
    main()
