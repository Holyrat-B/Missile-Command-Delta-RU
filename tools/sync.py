# -*- coding: utf-8 -*-
"""
Приведение файлов перевода к одному виду.

Главный файл перевода — ИТОГ\\ИТОГ.json. Из него получаются два других:

    ИТОГ.json        главный. Здесь принимаются решения, отсюда собирается игра
      ↓
    текст\\ru.json   рабочий файл сборки: ключ, английский, русский.
                     Его читает mcd.py build
      ↓
    decisions.json   выгрузка для программы Localization Workbench

Если три файла разошлись, сборка (mcd.py build) останавливается и говорит,
в каких строках расхождение. Этот скрипт расхождение убирает: берёт текст
из ИТОГ.json и записывает в остальные два.

Запуск (из папки «02 Интеграция в игру»):
    python инструменты/sync.py            — привести к одному виду
    python инструменты/sync.py --проверить — только показать расхождения

Что делает с decisions.json: обновляет текст и помечает решение как принятое
24.10, чтобы программа не откатила его при следующей выгрузке.
"""
import json
import os
import sys

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
ПРОЕКТ = os.path.dirname(ЗДЕСЬ)              # 02 Интеграция в игру
КОРЕНЬ = os.path.dirname(ПРОЕКТ)             # папка проекта

ИТОГ = os.path.join(КОРЕНЬ, "ИТОГ", "ИТОГ.json")
РУ = os.path.join(ПРОЕКТ, "текст", "ru.json")
РЕШЕНИЯ = os.path.join(КОРЕНЬ, "01 Перевод", "decisions.json")

МЕТКА = "приведено к ИТОГ 24.10"


def прочитать_итог():
    j = json.load(open(ИТОГ, encoding="utf-8"))
    return {з["id"]: (з.get("text_raw") or "") for з in j["translations"]}


def расхождения_ру(итог):
    ру = json.load(open(РУ, encoding="utf-8"))
    return [(e.get("key"), итог.get(e.get("key")), e.get("ru"))
            for e in ру if e.get("key") in итог and e.get("ru") != итог[e["key"]]]


def расхождения_решений(итог):
    j = json.load(open(РЕШЕНИЯ, encoding="utf-8"))
    return [(з.get("id"), итог.get(з.get("id")), з.get("text_raw"))
            for з in j["decisions"] if з.get("id") in итог and з.get("text_raw") != итог[з["id"]]]


def показать(что, список):
    if not список:
        print(f"  {что}: расхождений нет")
        return
    print(f"  {что}: расхождений {len(список)}")
    for ключ, в_итоге, было in список[:10]:
        print(f"     {ключ}")
        print(f"        ИТОГ:  {str(в_итоге)[:90]}")
        print(f"        было:  {str(было)[:90]}")
    if len(список) > 10:
        print(f"     … ещё {len(список) - 10}")


def привести_ру(итог):
    путь = РУ
    ру = json.load(open(путь, encoding="utf-8"))
    n = 0
    for e in ру:
        к = e.get("key")
        if к in итог and e.get("ru") != итог[к]:
            e["ru"] = итог[к]
            n += 1
    if n:
        json.dump(ру, open(путь, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return n


def привести_решения(итог):
    путь = РЕШЕНИЯ
    j = json.load(open(путь, encoding="utf-8"))
    n = 0
    for з in j["decisions"]:
        и = з.get("id")
        if и in итог and з.get("text_raw") != итог[и]:
            з["text_raw"] = итог[и]
            з["text"] = итог[и]
            з["note"] = ((з.get("note") or "") + " | " + МЕТКА).strip(" |")
            з["updatedAt"] = "2026-10-24T23:30:00.000Z"
            n += 1
    if n:
        json.dump(j, open(путь, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return n


def main(argv):
    только_проверить = "--проверить" in argv or "--check" in argv
    for путь, имя in ((ИТОГ, "ИТОГ"), (РУ, "ru.json"), (РЕШЕНИЯ, "decisions.json")):
        if not os.path.exists(путь):
            print(f"нет файла: {путь}")
            return 2
        print(f"{имя:16} {os.path.getsize(путь):>9} байт  {путь}")
    print()

    итог = прочитать_итог()
    print(f"строк в главном файле: {len(итог)}\n")

    п_ру = расхождения_ру(итог)
    п_реш = расхождения_решений(итог)
    показать("ru.json", п_ру)
    показать("decisions.json", п_реш)

    if только_проверить:
        print("\nэто только проверка, файлы не тронуты")
        return 1 if (п_ру or п_реш) else 0

    if not п_ру and not п_реш:
        print("\nвсё сходится, править нечего")
        return 0

    print()
    n1 = привести_ру(итог)
    n2 = привести_решения(итог)
    print(f"записано: ru.json — {n1} строк, decisions.json — {n2} строк")

    # контроль
    осталось = len(расхождения_ру(итог)) + len(расхождения_решений(итог))
    print(f"после приведения расхождений: {осталось}")
    return 0 if осталось == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
