# -*- coding: utf-8 -*-
"""
Экран запуска терминала ПВО (его называют BIOS) — перевод на русский.

Где лежит: в файлах уровней, по одной копии в каждом:

    level2, level6, level7, level8, level9, level10, level11, level13

Это не таблица перевода, поэтому экран оставался английским, хотя весь
остальной текст переведён.

Формат строки: четыре байта длины, UTF-8, нули до кратности четырём.
Текст экрана — ОДНА строка на 567 байт со всеми переносами внутри.
Поэтому меняем не отдельные куски, а весь блок: находим его по началу,
собираем новый текст, ставим новую длину и новое выравнивание.

Что переводим: только слова. Ракета из символов, линии-разделители и
структура экрана остаются как есть.

Запуск (из папки «02 Интеграция в игру»):
    uv run --isolated --python 3.11 --with UnityPy python инструменты/bios.py
"""
import os
import shutil
import struct
import sys

import UnityPy

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
ПРОЕКТ = os.path.dirname(ЗДЕСЬ)
ОРИГИНАЛЫ = os.path.join(ПРОЕКТ, "оригиналы игры")
СБОРКА = os.path.join(ПРОЕКТ, "патч", "_сборка")
ВРЕМЕННО = os.path.join(СБОРКА, "_временные_биос")

ФАЙЛЫ = ["level1", "level2", "level5", "level6", "level7", "level8", "level9", "level10", "level11", "level12", "level13"]

НАЧАЛО = b"Loading system modules..."

# английское -> русское, порядок важен: длинные раньше коротких
ЗАМЕНЫ = [
    ("// Activating missile defense protocols", "// Запуск протоколов ПВО"),
    ("// Establishing secure connection", "// Защищённое соединение"),
    ("// Initializing core components", "// Инициализация компонентов"),
    ("// Checking system integrity", "// Проверка целостности"),
    ("// Verifying user privileges", "// Проверка прав доступа"),
    ("MISSILE TRAINING TERMINAL v1.0", "УЧЕБНЫЙ ТЕРМИНАЛ ПВО v1.0"),
    ("Loading system modules...", "Загрузка системных модулей"),
    ("Loading complete!", "Загрузка завершена!"),
]

# отдельные короткие строки рядом с экраном
МЕЛОЧЬ = [
    ("Intializing...", "Инициализация..."),
    # экран тревоги: в части сцен надпись зашита в сцене и таблица до неё не достаёт,
    # поэтому в игре она мигала английским «WARNING»
    ("WARNING", "ТРЕВОГА"),
    # остальные надписи тревоги в сценах: переведена была только «ТРЕВОГА» (28.12)
    ("INCOMING MISSILES DETECTED", "ОБНАРУЖЕНЫ ВРАЖЕСКИЕ РАКЕТЫ"),
    ("INCOMING MISSILES", "ОБНАРУЖЕНЫ РАКЕТЫ"),
    ("PROJECTED ENEMY ATTACK PATTERN", "ТРАЕКТОРИЯ УДАРА ВРАГА"),
    ("ADDITIONAL TARGETS ACQUIRED", "ОБНАРУЖЕНЫ НОВЫЕ ЦЕЛИ"),
    ("ARSENAL ASSEMBLY", "ВЫБОР БОЕКОМПЛЕКТА"),
    ("PLEASE STAND BY", "ОЖИДАЙТЕ"),

    # экраны Interface Canvas: Main Intro (вводная перед атакой) и Encounter Complete.
    # Тут же лежали и оставались английскими (найдено 29.12):
    ("ENEMY MISSILES DETECTED", "ОБНАРУЖЕНЫ ВРАЖЕСКИЕ РАКЕТЫ"),
    ("IMMEDIATE ACTION REQUIRED!", "ТРЕБУЕТСЯ СРОЧНОЕ ДЕЙСТВИЕ!"),
    ("SYSTEM READY", "СИСТЕМА ГОТОВА"),
    ("Estimated Time Until Impact:", "Расчётное время до удара:"),
    ("enemy payload strength", "мощность боеголовок"),
    ("Location", "Район"),
    ("Assessing radar signatures\nfor additional threats", "Оцениваю сигнатуры радара\nна новые угрозы"),

    # HUD и экраны: те же надписи лежат в сценах отдельными текстовыми объектами.
    # Где в ИТОГе есть готовая строка — взято оттуда.
    ("PAR SCORE: 3", "НОРМА ОЧКОВ: 3"),
    ("Show Log", "Показать журнал"),
    ("Missile Basics 01", "Основы ракет 01"),
    ("threat level: Alpha", "уровень угрозы: Альфа"),
    ("Waves Remaining:", "Осталось волн:"),
    ("multiple waves\ndetected", "обнаружено несколько волн"),
    ("Training Mission\nFailed", "Задание провалено"),
    ("Training Mission Failed", "Задание провалено"),
    ("Press any key to initiate\ndefensive maneuvers_", "Нажмите клавишу:\nоборона_"),
    ("Press any key to retry_", "Нажмите клавишу для повтора_"),
    ("Press any key to start_", "Нажмите клавишу для начала_"),
    ("Press any key...", "Нажмите любую клавишу..."),
    ("Press any Key", "Нажмите клавишу"),
    ("Please standby...", "Ожидайте..."),                      # ИТОГ: comms_standby
    ("ATTEMPTING CONNECTION . . .", "ПОПЫТКА ПОДКЛЮЧЕНИЯ . . ."),  # ИТОГ: comms_connection
    ("Bunker Alpha", "Бункер Альфа"),
    ("Missile B\nA good boy", "Ракета Б\nХороший мальчик"),
    ("Rahim Khan's\nPErsonal Terminal", "Личный терминал\nРахима Хана"),
    ("ID Authenticated_\n\nWelcome Missile COmmander",
     "Личность подтверждена_\n\nДобро пожаловать, командир ПВО"),
    ("Enemy Attack incoming\n\ninsert missile commander id\nto initiaate defense system",
     "Приближается вражеская атака\n\nВставьте карту доступа командира ПВО\nдля запуска системы обороны"),
]


def выравнивание(длина):
    return b"\x00" * ((-длина) % 4)


def перевод_текста(англ):
    рус = англ
    for было, стало in ЗАМЕНЫ:
        рус = рус.replace(было, стало)
    return рус


def обработать(имя):
    источник = os.path.join(ОРИГИНАЛЫ, имя + ".orig")
    if not os.path.exists(источник):
        print(f"  {имя}: нет оригинала {источник}")
        return None
    os.makedirs(ВРЕМЕННО, exist_ok=True)
    вход = os.path.join(ВРЕМЕННО, "вход")
    выход = os.path.join(ВРЕМЕННО, "выход")
    for п in (вход, выход):
        os.makedirs(п, exist_ok=True)
    рабочая = os.path.join(вход, имя)
    shutil.copy2(источник, рабочая)

    env = UnityPy.load(рабочая)
    объектов_до = len(list(env.objects))
    найдено = 0
    изменено = 0

    for obj in env.objects:
        if obj.type.name != "MonoBehaviour":
            continue
        raw = obj.get_raw_data()
        # обрабатываем объект, только если в нём есть хоть одна из наших строк
        if not any(было.encode("utf-8") in raw for было, _ in МЕЛОЧЬ) and НАЧАЛО not in raw:
            continue
        новый = raw
        # 1) большой экран
        j = новый.find(НАЧАЛО)
        if j >= 4:
            длина = struct.unpack_from("<I", новый, j - 4)[0]
            if 100 < длина < 4000:
                англ = новый[j:j + длина].decode("utf-8", "ignore")
                рус = перевод_текста(англ)
                if рус != англ:
                    б = рус.encode("utf-8")
                    блок = struct.pack("<I", len(б)) + б + выравнивание(len(б))
                    # сколько занимал старый блок вместе с выравниванием
                    старый = struct.pack("<I", длина) + новый[j:j + длина] + выравнивание(длина)
                    новый = новый[:j - 4] + блок + новый[j - 4 + len(старый):]
                    найдено += 1
        # 2) короткая строка
        for было, стало in МЕЛОЧЬ:
            б = было.encode("utf-8")
            образец = struct.pack("<I", len(б)) + б
            while True:
                k = новый.find(образец)
                if k < 0:
                    break
                с = стало.encode("utf-8")
                новый = (новый[:k] + struct.pack("<I", len(с)) + с + выравнивание(len(с))
                         + новый[k + len(образец) + len(выравнивание(len(б))):])
                найдено += 1
        # 3) размер шрифта круглого экрана тревоги (Idle ALARM на терминале).
        #    Поля TextMeshPro: 300 — размер, 304 — базовый.
        #    Тут объект с размером 1.25 — единственный, что относится к экрану
        #    Idle ALARM (круглый экран на пульте). WARNING (латиница) влезал, а
        #    «ТРЕВОГА» шире на 30-35% и не влезала в круг -> 0.7 (29.12).
        #    Два других объекта «Warning» (48 и 50) — это HUD-заставки в
        #    Interface Canvas (Main Intro, Encounter Complete), их не трогаем.
        if "ТРЕВОГА".encode("utf-8") in новый and len(новый) > 324:
            размер = struct.unpack_from("<f", новый, 300)[0]
            if 0.5 < размер < 2.0:
                # Idle ALARM — круглый экран на пульте: 1.25 -> 0.7
                новый = (новый[:300] + struct.pack("<ff", 0.7, 0.7) + новый[308:])
                найдено += 1
            elif 47 < размер < 49:
                # Interface Canvas -> Encounter Complete: 48 -> 30, подбор от 12
                новый = (новый[:300] + struct.pack("<ff", 30.0, 30.0)
                         + новый[308:316] + struct.pack("<ff", 12.0, 30.0) + новый[324:])
                найдено += 1
            elif 49 < размер < 51.5:
                # Interface Canvas -> Main Intro: 50 -> 32, подбор от 12
                новый = (новый[:300] + struct.pack("<ff", 32.0, 32.0)
                         + новый[308:316] + struct.pack("<ff", 12.0, 32.0) + новый[324:])
                найдено += 1

        if новый != raw:
            obj.set_raw_data(новый)
            изменено += 1

    if not найдено:
        print(f"  {имя}: экрана не найдено")
        return 0

    env.save(out_path=выход)
    готовый = os.path.join(выход, имя)
    if not os.path.exists(готовый):
        print(f"  {имя}: ВНИМАНИЕ, файл не сохранился")
        return None

    env2 = UnityPy.load(готовый)
    объектов_после = len(list(env2.objects))
    if объектов_после != объектов_до:
        print(f"  {имя}: ВНИМАНИЕ, объектов было {объектов_до}, стало {объектов_после}")
        return None

    готовый_файл = os.path.join(СБОРКА, имя)
    shutil.copy2(готовый, готовый_файл)
    print(f"  {имя:8} замен {найдено} в {изменено} объектах, объектов {объектов_до}, "
          f"{os.path.getsize(рабочая)} -> {os.path.getsize(готовый_файл)} байт")
    return найдено


def main():
    print("экран запуска терминала ПВО: перевод")
    print(f"файлов: {len(ФАЙЛЫ)}, замен в каждом: {len(ЗАМЕНЫ)} + {len(МЕЛОЧЬ)}")
    print()
    всего = 0
    for имя in ФАЙЛЫ:
        c = обработать(имя)
        if c:
            всего += c
    print()
    print(f"всего заменено: {всего}")
    print("Дальше: собрать.py — разложит уровни в полный вариант патча.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
