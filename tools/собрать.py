# -*- coding: utf-8 -*-
"""
Сборка патча одной командой: от текста до готовых папок.

Зачем: раньше сборка шла четырьмя шагами, и между ними надо было вручную
копировать файлы. На этом ручном шаге 24 октября собранный файл не попал
в папку варианта, и в игру уехал старый патч.

Что делает по порядку:
    1. собирает sharedassets0.assets из ИТОГ\\ИТОГ.json (через ru.json)
    2. вшивает шрифты с кириллицей — получаются cyr0, cyr1, cyr2
    3. раскладывает простой вариант:  1 ТОЛЬКО ТЕКСТ\\  (0, 1, 2 — без имён)
    4. заменяет Skye на Скай в сценах — получаются cyr0, cyr2, cyr6…cyr12
    5. раскладывает полный вариант:   2 ПОЛНЫЙ\\      (0, 1, 2, 6, 7, 8, 9, 12)

Всё техническое лежит в патч\\_сборка\\ — там промежуточные файлы, руками их
трогать не нужно.

Запуск (из папки «02 Интеграция в игру»):
    uv run --isolated --python 3.11 --with UnityPy --with pillow --with fonttools \
        python инструменты/собрать.py

После сборки поставить в игру:
    python mcd_install.py install text    — простой вариант
    python mcd_install.py install full    — полный вариант
"""
import hashlib
import os
import shutil
import subprocess
import sys

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
ПРОЕКТ = os.path.dirname(ЗДЕСЬ)
КОРЕНЬ = os.path.dirname(ПРОЕКТ)
ПАТЧ = os.path.join(ПРОЕКТ, "патч")
СБОРКА = os.path.join(ПАТЧ, "_сборка")

ТЕКСТ = ("sharedassets0.assets", "sharedassets1.assets", "sharedassets2.assets")
ПОЛНЫЙ = ("sharedassets0.assets", "sharedassets1.assets", "sharedassets2.assets",
          "sharedassets6.assets", "sharedassets7.assets", "sharedassets8.assets",
          "sharedassets9.assets", "sharedassets12.assets",
          # уровни: экран запуска терминала ПВО (bios.py)
          "level2", "level5", "level6", "level7", "level8",
          "level9", "level10", "level11", "level12", "level13")

# номер файла → какой cyr его заменяет
СООТВЕТСТВИЕ = {"sharedassets0.assets": "cyr0.assets",
                "sharedassets1.assets": "cyr1.assets",
                "sharedassets2.assets": "cyr2.assets",
                "sharedassets6.assets": "cyr6.assets",
                "sharedassets7.assets": "cyr7.assets",
                "sharedassets8.assets": "cyr8.assets",
                "sharedassets9.assets": "cyr9.assets",
                "sharedassets12.assets": "cyr12.assets",
                # уровни bios.py кладёт в _сборку под тем же именем
                "level2": "level2", "level5": "level5", "level6": "level6",
                "level7": "level7", "level8": "level8", "level9": "level9",
                "level10": "level10", "level11": "level11",
                "level12": "level12", "level13": "level13"}


def h12(путь):
    return hashlib.sha256(open(путь, "rb").read()).hexdigest()[:12]


def шаг(номер, что, команда):
    print()
    print("─" * 66)
    print(f"{номер}. {что}")
    print("─" * 66)
    r = subprocess.run(команда, cwd=ПРОЕКТ, capture_output=True, text=True,
                       env={k: v for k, v in os.environ.items()
                            if k not in ("VIRTUAL_ENV", "PYTHONHOME", "PYTHONPATH")})
    вывод = (r.stdout or "").strip()
    if вывод:
        print("\n".join(вывод.splitlines()[-12:]))
    if r.returncode != 0:
        print("ОШИБКА:")
        print((r.stderr or "").strip()[-1500:])
        return False
    return True


def разложить(папка, файлы):
    цель = os.path.join(ПАТЧ, папка)
    os.makedirs(цель, exist_ok=True)
    for имя in файлы:
        источник = os.path.join(СБОРКА, СООТВЕТСТВИЕ[имя])
        if not os.path.exists(источник):
            print(f"   НЕТ ФАЙЛА: {источник}")
            return False
        готовый = os.path.join(цель, имя)
        было = h12(готовый) if os.path.exists(готовый) else "—"
        shutil.copy2(источник, готовый)
        print(f"   {имя:24} {было} -> {h12(готовый)}")
    return True


def main():
    os.makedirs(СБОРКА, exist_ok=True)
    питон = ["uv", "run", "--isolated", "--python", "3.11",
             "--with", "UnityPy", "--with", "pillow", "--with", "fonttools", "python"]

    if not шаг(1, "сборка текста из ИТОГ.json", питон + ["инструменты/mcd.py", "build"]):
        return 1
    # файл для вшивания шрифтов: тот же текст, другое имя (исторически так сложилось)
    shutil.copy2(os.path.join(СБОРКА, "sharedassets0.assets"),
                 os.path.join(СБОРКА, "s0_text.assets"))
    print("   s0_text.assets обновлён")

    if not шаг(2, "вшивание шрифтов с кириллицей", питон + ["инструменты/cyr_pack.py", "build"]):
        return 1

    if not шаг(3, "названия ракет (13 строк, кириллическая М)", питон + ["инструменты/raketi.py"]):
        return 1

    print()
    print("─" * 66)
    print("4. простой вариант: 1 ТОЛЬКО ТЕКСТ\\ (0, 1, 2 — без имён)")
    print("─" * 66)
    if not разложить("1 ТОЛЬКО ТЕКСТ", ТЕКСТ):
        return 1

    if not шаг(5, "замена Skye на Скай в сценах", питон + ["инструменты/imena.py"]):
        return 1

    if not шаг(6, "экран запуска терминала ПВО в уровнях", питон + ["инструменты/bios.py"]):
        return 1

    print()
    print("─" * 66)
    print("7. полный вариант: 2 ПОЛНЫЙ\\ (0, 1, 2, 6, 7, 8, 9, 12 + 8 уровней)")
    print("─" * 66)
    if not разложить("2 ПОЛНЫЙ", ПОЛНЫЙ):
        return 1

    print()
    print("═" * 66)
    print("ГОТОВО")
    print("═" * 66)
    print("Поставить в игру:")
    print("   python mcd_install.py install text   — простой (только текст)")
    print("   python mcd_install.py install full   — полный (с именами в «Истории»)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
