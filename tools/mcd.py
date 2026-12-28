#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Missile Command Delta RU — разбор и сборка файла локализации.

Игра: Unity (Mono), издатель Atari, разработчик 13AM Games / Mighty Yell.
Весь текст лежит в ОДНОМ объекте: LocalizationDictionary, path_id 1388,
файл Missile Command Delta_Data/sharedassets0.assets.

Формат объекта (проверен round-trip'ом байт-в-байт):
    MonoBehaviour header (PPtr m_GameObject, m_Enabled, PPtr m_Script, m_Name)
    int32  count            — число записей (3235)
    повтор count раз:
        string  key
        int32   n           — число языковых слотов (всегда 5)
        string  translations[n]
Языковые слоты: 0=EN, 1=FR, 2=IT (пустой), 3=DE, 4=ES.
Русский кладём в слот 4: меню игры показывает только 4 языка (EN/FR/DE/ES),
их список задан в коде, поэтому взят слот, который меню реально предлагает.
Строки: int32 длина в байтах UTF-8 + байты + выравнивание до 4 байт.

Запуск (UnityPy в изолированном окружении через uv):
    uv run --python 3.11 --with UnityPy python tools/mcd.py extract
    uv run --python 3.11 --with UnityPy python tools/mcd.py build
    uv run --python 3.11 --with UnityPy python tools/mcd.py verify <файл>
    uv run --python 3.11 --with UnityPy python tools/mcd.py qa
"""
import argparse
import json
import os
import re
import struct
import sys

import UnityPy

# Корень проекта; рабочие папки — внутри «02 Интеграция в игру».
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PROJ = os.path.join(ROOT, "02 Интеграция в игру")
GAME_DATA = r"G:\Soft\Steam\steamapps\common\Missile Command Delta\Missile Command Delta_Data"
SOURCE = os.path.join(PROJ, "оригиналы игры", "sharedassets0.assets.orig")
TARGET_ASSET = "sharedassets0.assets"
# Какой язык отдаём под русский. Ищем по НАЗВАНИЮ, а не по номеру: если игра
# обновится и порядок языков изменится (например, добавят новый язык), номер уедет,
# а название останется — и патч попадёт в нужную ячейку.
TARGET_LANG_NAME = "Español"
RU_SLOT_FALLBACK = 4        # если название не нашлось
LANG_COUNT = 5
OBJ_PATH_ID = 1388

TERMS_JSON = os.path.join(PROJ, "текст", "terms.json")
RU_JSON = os.path.join(PROJ, "текст", "ru.json")
PATCH_OUT = os.path.join(PROJ, "патч", "_сборка", TARGET_ASSET)


# ─────────────────────────── формат объекта ───────────────────────────
def _rd_str(b, o):
    n = struct.unpack_from("<i", b, o)[0]
    if n < 0 or o + 4 + n > len(b):
        raise ValueError(f"плохая длина строки {n} по смещению {o}")
    return b[o + 4:o + 4 + n].decode("utf-8"), (o + 4 + n + 3) & ~3


def _wr_str(buf, s):
    d = s.encode("utf-8")
    buf += struct.pack("<i", len(d)) + d
    while len(buf) % 4:
        buf += b"\x00"


def parse_object(raw):
    """→ (header_bytes, name, [(key, [values])])"""
    name, o = _rd_str(raw, 28)
    head_end = o
    count = struct.unpack_from("<i", raw, head_end)[0]
    o = head_end + 4
    terms = []
    for _ in range(count):
        k, o = _rd_str(raw, o)
        n = struct.unpack_from("<i", raw, o)[0]
        o += 4
        vals = []
        for _ in range(n):
            s, o = _rd_str(raw, o)
            vals.append(s)
        terms.append((k, vals))
    if o != len(raw):
        raise ValueError(f"разбор не сошёлся: {o} != {len(raw)}")
    return raw[:head_end + 4], name, terms


def serialize_object(header, terms):
    buf = bytearray(header)
    for k, vals in terms:
        _wr_str(buf, k)
        buf += struct.pack("<i", len(vals))
        for s in vals:
            _wr_str(buf, s)
    return bytes(buf)


# ─────────────────────────── доступ к ассету ───────────────────────────
def resolve_ru_slot(terms):
    """Номер языковой ячейки, которую отдаём под русский — по названию языка.

    Первый прогон находит «Italiano». После того как в этой ячейке уже стоит
    «Русский», повторная сборка идёт по запасному номеру — иначе патч,
    собранный дважды, попал бы в чужой язык.
    """
    for k, v in terms:
        if k == "language":
            for i, s in enumerate(v):
                if s.strip().lower() == TARGET_LANG_NAME.lower():
                    return i
            for i, s in enumerate(v):
                if s.strip().lower() == "русский":
                    print(f"язык уже переименован в «Русский» — пишу в ячейку {i}")
                    return i
    print(f"ВНИМАНИЕ: язык {TARGET_LANG_NAME!r} не найден, беру ячейку {RU_SLOT_FALLBACK}")
    return RU_SLOT_FALLBACK


def load_object(asset_path):
    env = UnityPy.load(asset_path)
    f = env.file
    for o in f.objects.values():
        if o.path_id == OBJ_PATH_ID:
            return env, o
    raise SystemExit(f"объект {OBJ_PATH_ID} не найден в {asset_path}")


# ─────────────────────────── команды ───────────────────────────
def cmd_extract(_):
    env, obj = load_object(SOURCE)
    header, name, terms = parse_object(obj.get_raw_data())
    out = [{"i": i, "key": k, "v": v} for i, (k, v) in enumerate(terms)]
    os.makedirs(os.path.dirname(TERMS_JSON), exist_ok=True)
    json.dump(out, open(TERMS_JSON, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print(f"объект: {name!r}, заголовок {len(header)} байт")
    print(f"записей: {len(terms)}  →  {TERMS_JSON}")
    tot = [0] * LANG_COUNT
    ne = [0] * LANG_COUNT
    for _, v in terms:
        for i, s in enumerate(v[:LANG_COUNT]):
            tot[i] += len(s)
            if s.strip():
                ne[i] += 1
    for i, nm in enumerate(["EN", "FR", "IT", "DE", "ES"]):
        print(f"  {nm}: знаков {tot[i]:>7}  непустых {ne[i]}")
    print(f"  EN всего знаков к переводу: {tot[0]}")


ИТОГ_JSON = os.path.join(ROOT, "ИТОГ", "ИТОГ.json")


def сверить_с_итогом(ru_path):
    """Сверяет ru.json с главным файлом ИТОГ.json.

    Главный источник перевода — ИТОГ\\ИТОГ.json. ru.json из него получается,
    decisions.json — тоже. Если они разошлись, сборка останавливается:
    иначе в игру уедет текст, которого нет в согласованном варианте.
    Возвращает список расхождений [(ключ, в ИТОГ, в ru.json)].
    """
    if not os.path.exists(ИТОГ_JSON):
        return []
    итог = {з.get("id"): (з.get("text_raw") or "")
            for з in json.load(open(ИТОГ_JSON, encoding="utf-8"))["translations"]}
    ру = {e.get("key"): (e.get("ru") or "") for e in json.load(open(ru_path, encoding="utf-8"))}
    return [(i, т, ру[i]) for i, т in итог.items() if i in ру and ру[i] != т]


def cmd_build(args):
    разн = сверить_с_итогом(args.ru)
    if разн:
        print(f"ВНИМАНИЕ: ru.json расходится с ИТОГ.json в {len(разн)} строках:")
        for i, т, р in разн[:10]:
            print(f"   {i}")
            print(f"      ИТОГ:    {т[:90]}")
            print(f"      ru.json: {р[:90]}")
        if not getattr(args, "force", False):
            print("\nСборка остановлена. Привести к одному виду: python инструменты/sync.py")
            print("Собрать насильно, не глядя: --force")
            return 1
        print("продолжаю по --force\n")
    ru = json.load(open(args.ru, encoding="utf-8"))
    # ключ → список (en, ru); поддерживаем дубликаты ключей
    table = {}
    for e in ru:
        if not e.get("ru"):
            continue
        table.setdefault(e["key"], []).append((e["en"], e["ru"]))

    env, obj = load_object(args.src or SOURCE)
    header, name, terms = parse_object(obj.get_raw_data())
    slot = resolve_ru_slot(terms)
    print(f"русский пишем в ячейку {slot} (язык {TARGET_LANG_NAME!r})")

    applied, missed, ambiguous = 0, [], []
    new_terms = []
    used = set()
    for idx, (k, vals) in enumerate(terms):
        v = list(vals)
        cands = table.get(k, [])
        hit = [r for (en, r) in cands if en == (v[0] if v else "")]
        if not hit and len(cands) == 1:
            hit = [cands[0][1]]
        elif not hit and len(cands) > 1:
            ambiguous.append((idx, k, v[0]))
        if hit:
            while len(v) < LANG_COUNT:
                v.append("")
            v[slot] = hit[0]
            applied += 1
            used.add((k, v[0]))
        new_terms.append((k, v))

    for k, lst in table.items():
        for (en, _r) in lst:
            if (k, en) not in used and not any(k == kk for kk, _ in used):
                if not any(kk == k for kk, _ in used):
                    missed.append((k, en))

    newraw = serialize_object(header, new_terms)
    obj.set_raw_data(newraw)
    data = env.file.save()

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    open(args.out, "wb").write(data)

    print(f"подставлено переводов: {applied} из {sum(len(x) for x in table.values())}")
    if missed:
        print(f"НЕ найдено в словаре ({len(missed)}):")
        for k, en in missed[:20]:
            print(f"   {k!r} → {en!r}")
    if ambiguous:
        print(f"неоднозначных ключей ({len(ambiguous)}): {[(i, k) for i, k, _ in ambiguous[:10]]}")
    print(f"объект: {len(obj.get_raw_data())} байт (было 1046016)")
    print(f"файл:   {len(data)} байт  →  {args.out}")


def cmd_verify(args):
    env, obj = load_object(args.path)
    header, name, terms = parse_object(obj.get_raw_data())
    print(f"{args.path}")
    print(f"  объект: {name!r}, записей {len(terms)}, размер {len(obj.get_raw_data())}")
    d = {}
    for k, v in terms:
        d.setdefault(k, []).append(v)
    for probe in ["start_game", "settings", "language", "quit_game", "new_game"]:
        if probe in d:
            print(f"  {probe}: {d[probe][0]}")


TAG_RE = re.compile(r"<[^<>]{1,24}>|</>|\[\%\]|\\n|\{[^}]{0,24}\}|%[sd]")


def cmd_qa(args):
    """Сверяет теги и подстановки: оригинал (EN) против перевода (RU)."""
    ru = json.load(open(args.ru, encoding="utf-8"))
    terms = json.load(open(TERMS_JSON, encoding="utf-8"))
    by_key_en = {}
    for t in terms:
        by_key_en.setdefault((t["key"], t["v"][0]), t)

    bad = 0
    for e in ru:
        if not e.get("ru"):
            continue
        t = by_key_en.get((e["key"], e["en"]))
        if not t:
            print(f"  [?] нет в словаре: {e['key']!r}")
            bad += 1
            continue
        tags_en = sorted(TAG_RE.findall(e["en"]))
        tags_ru = sorted(TAG_RE.findall(e["ru"]))
        if tags_en != tags_ru:
            print(f"  [теги] {e['key']!r}\n     EN: {tags_en}\n     RU: {tags_ru}")
            bad += 1
        if e["en"].count("[%]") != e["ru"].count("[%]"):
            print(f"  [%]   {e['key']!r}: EN {e['en'].count('[%]')} / RU {e['ru'].count('[%]')}")
            bad += 1
        if len(e["ru"]) > max(24, len(e["en"]) * 2):
            print(f"  [длина] {e['key']!r}: EN {len(e['en'])} → RU {len(e['ru'])}")
    print(f"проверено: {sum(1 for e in ru if e.get('ru'))}, замечаний: {bad}")


def main():
    ap = argparse.ArgumentParser(description="Missile Command Delta RU — инструмент локализации")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("extract", help="выгрузить весь текст в text/terms.json")

    b = sub.add_parser("build", help="собрать патч из text/ru.json")
    b.add_argument("--ru", default=RU_JSON)
    b.add_argument("--out", default=PATCH_OUT)
    b.add_argument("--src", default=None, help="исходный ассет (по умолчанию — бэкап оригинала)")
    b.add_argument("--force", action="store_true", help="собирать, даже если ru.json разошёлся с ИТОГ.json")

    v = sub.add_parser("verify", help="прочитать собранный ассет")
    v.add_argument("path", nargs="?", default=PATCH_OUT)

    q = sub.add_parser("qa", help="сверить теги/подстановки/длины")
    q.add_argument("--ru", default=RU_JSON)

    args = ap.parse_args()
    {"extract": cmd_extract, "build": cmd_build, "verify": cmd_verify, "qa": cmd_qa}[args.cmd](args)


if __name__ == "__main__":
    main()
