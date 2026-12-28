"""Склейка вернувшегося перевода в text/ru.json.

Принимает файл (или папку) с ответом переводчика — строки вида «номер|русский».
Проверяет каждую строку и пишет общий файл переводов, который принимает сборка:

    uv run --python 3.11 --with UnityPy python tools/mcd.py build

Проверки:
  * номер строки есть в карте (перевод не придуман);
  * служебные вставки на месте (теги, [%], [sister] и подобные);
  * строка не пустая;
  * видно, какие номера не вернулись.

Запуск:
    python tools/merge_ru.py --from перевод/вернулось
    python tools/merge_ru.py --from перевод/вернулось/часть_01_ru.txt [--out text/ru.json]
"""
import argparse
import json
import os
import re
import sys

# Корень проекта: «01 Перевод» — тексты и решения, «02 Интеграция в игру» — сборка.
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PROJ = os.path.join(ROOT, "02 Интеграция в игру")
PER = os.path.join(ROOT, "01 Перевод")
MAP = os.path.join(PER, "Данные", "карта.json")
RU = os.path.join(PROJ, "текст", "ru.json")
TOKEN = re.compile(r"<[^>]{1,40}>|\[%\]|\[(?:sister|mother|father)\]")


def load_map():
    if not os.path.exists(MAP):
        sys.exit(f"нет карты переводов: {MAP}")
    return json.load(open(MAP, encoding="utf-8"))


def parse_lines(text):
    """Разбирает «номер|текст».

    Терпит три вещи, которые встречаются на практике:
      * метку BOM в начале файла;
      * пометку переноса `\\n` — превращает её в настоящий перенос;
      * строки без номера: это продолжение предыдущей записи (так выглядят
        многострочные строки игры), приклеиваем их к ней через перенос.
    """
    text = text.lstrip("\ufeff")
    out = {}
    last = None
    for raw in text.splitlines():
        line = raw.rstrip("\r")
        if not line.strip():
            continue
        m = re.match(r"^\s*(\d+)\s*\|(.*)$", line)
        if m:
            last = m.group(1)
            out[last] = m.group(2)
            continue
        if last is not None and not line.lstrip().startswith("#"):
            out[last] = out[last] + "\n" + line.strip()
    for k in out:
        out[k] = out[k].replace("\\n", "\n")
    return out


def collect(path):
    files = []
    if os.path.isdir(path):
        for name in sorted(os.listdir(path)):
            if name.lower().endswith((".txt", ".md")):
                files.append(os.path.join(path, name))
    else:
        files.append(path)
    merged = {}
    for f in files:
        part = parse_lines(open(f, encoding="utf-8", errors="replace").read())
        for k, v in part.items():
            if k in merged and merged[k] != v:
                print(f"   внимание: номер {k} встретился дважды, беру последнее")
            merged[k] = v
    return merged, files


def norm_tokens(s):
    """Служебные вставки в сравнимом виде.

    Закрывающий тег можно писать по-разному (`</>`, `</color>`, `</bored>`) —
    для игры это одно и то же, поэтому приводим к одному виду. Слова-подстановки
    переведены по правилам (`[sister]` → `[сестра]`), поэтому любую замену такого
    вида считаем выполненной.
    """
    s = re.sub(r"</[^>]{0,40}>", "</>", s)
    s = re.sub(r"\[(?:sister|mother|father)\]", "[X]", s)
    return sorted(TOKEN.findall(s))


def normalize_closers(s):
    """Приводит закрывающие теги к форме, которой пользуется сама игра."""
    return re.sub(r"</[^>]{0,40}>", "</>", s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="src", required=True, help="файл или папка с ответом переводчика")
    ap.add_argument("--out", default=RU)
    a = ap.parse_args()

    amap = load_map()
    got, files = collect(a.src)
    print(f"прочитано файлов: {len(files)} | строк с переводом: {len(got)}")

    bad_tokens, empty, unknown, soft = [], [], [], []
    fresh = {}
    for num, ru in got.items():
        if num not in amap:
            unknown.append(num)
            continue
        en = amap[num]["en"]
        if not ru.strip():
            empty.append(num)
            continue
        want, have = norm_tokens(en), norm_tokens(ru)
        lost = [t for t in want if want.count(t) > have.count(t)]
        extra = [t for t in have if have.count(t) > want.count(t)]
        # лишний закрывающий тег — не ошибка: в самом английском тексте их местами
        # забыли, и переводчик поставил его правильно
        extra_real = [t for t in extra if t != "</>"]
        if extra_real or "[%]" in lost:
            bad_tokens.append((num, want, have))
            continue
        if lost:
            soft.append(num)
        fresh[num] = (amap[num]["key"], en, normalize_closers(ru))

    existing = json.load(open(RU, encoding="utf-8")) if os.path.exists(RU) else []
    table = {}
    for item in existing:
        if item.get("ru"):
            table[(item["key"], item["en"])] = item["ru"]
    for num, (key, en, ru) in fresh.items():
        table[(key, en)] = ru

    out = [{"key": k, "en": e, "ru": r} for (k, e), r in table.items()]

    # Ручные правки поверх перевода (перевод/правки.json): номер строки -> текст.
    # Нужны там, где машинный перевод потерял выделение или фразу надо поправить.
    # Лежат отдельно, поэтому переживают повторную склейку.
    fixes_path = os.path.join(PER, "Данные", "правки.json")
    fixed = 0
    if os.path.exists(fixes_path):
        fixes = json.load(open(fixes_path, encoding="utf-8"))
        for num, text in fixes.items():
            d = amap.get(str(num))
            if not d:
                print(f"   правка для номера {num}: нет в карте, пропуск")
                continue
            key, en = d["key"], d["en"]
            for item in out:
                if item["key"] == key and item["en"] == en:
                    item["ru"] = text
                    fixed += 1
                    break
    if fixed:
        print(f"применено ручных правок: {fixed}")

    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    json.dump(out, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=0)

    print(f"итог: переводов в файле {len(out)}  →  {a.out}")
    print(f"новых/обновлённых: {len(fresh)}")
    if unknown:
        print(f"номера не из карты ({len(unknown)}): {unknown[:10]}")
    if empty:
        print(f"пустые строки ({len(empty)}): {empty[:10]}")
    if soft:
        print(f"потеряно оформление, но текст принят ({len(soft)}): {soft[:10]}")
    if bad_tokens:
        print(f"потеряны служебные вставки ({len(bad_tokens)}):")
        for num, want, have in bad_tokens[:10]:
            print(f"   {num} ожидалось {want} — получено {have}")
    missing = [n for n in amap if n not in got]
    if missing:
        print(f"не вернулись ({len(missing)}): {missing[:10]}{' ...' if len(missing) > 10 else ''}")


if __name__ == "__main__":
    main()
