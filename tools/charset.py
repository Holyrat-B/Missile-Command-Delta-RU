#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Считает набор символов, который нужен игре, из её собственного текста.

Зачем: родные шрифты игры собраны с запечённым набором символов (латиница
с акцентами для французского, немецкого, испанского). Для русского нужно
запечь кириллицу тем же способом. Набор берём не на глаз, а из словаря игры:
все пять языковых слотов плюс запас (ASCII, латиница-1, кириллица, пунктуация).

Результат: fonts/charset.txt — список уникальных символов для Unity.
"""
import json
import os

# Корень проекта; рабочие папки — внутри «02 Интеграция в игру».
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PROJ = os.path.join(ROOT, "02 Интеграция в игру")
TERMS = os.path.join(PROJ, "текст", "terms.json")
OUT = os.path.join(PROJ, "шрифты", "charset.txt")

terms = json.load(open(TERMS, encoding="utf-8"))

used = set()
for t in terms:
    for s in t["v"]:
        used |= set(s)

# выкидываем служебные теги разметки — они не рисуются как символы
for junk in ("<i>", "</i>", "<b>", "</b>", "</>"):
    for ch in junk:
        used.discard(ch)

# запас: только то, что реально может понадобиться
extra = set()
extra |= {chr(c) for c in range(0x20, 0x7F)}              # ASCII целиком
extra |= {chr(c) for c in range(0x400, 0x460)}            # кириллица целиком
extra |= set("«»—–…„“”’‘№°±×÷©®™€$£¥¢§¶†‡•‰′″←↑→↓□■▲▼")

allch = sorted(used | extra)
# убираем управляющие
allch = [c for c in allch if c.isprintable() or c == " "]

os.makedirs(os.path.dirname(OUT), exist_ok=True)
open(OUT, "w", encoding="utf-8").write("".join(allch))

print(f"символов в тексте игры: {len(used)}")
print(f"итоговый набор (с запасом): {len(allch)}")
cyr = [c for c in allch if 0x410 <= ord(c) <= 0x44F or ord(c) in (0x401, 0x451)]
print(f"из них кириллицы: {len(cyr)}")
print(f"→ {OUT}")
