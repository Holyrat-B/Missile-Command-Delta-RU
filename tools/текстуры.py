# -*- coding: utf-8 -*-
"""
Текстуры с надписями: перерисованные картинки -> в файлы игры.

Где они: текстуры экранов, табличек и вывесок. Часть из них — в файлах, которые
уже в патче (sharedassets2, 6, 7), часть — в файлах, которых в патче не было
(sharedassets3 — экраны, sharedassets5 — грязные таблички). Эти два берём из
игры как есть и добавляем в патч.

Важно: картинки текстур лежат не в .assets, а в .resS (64–85 МБ каждый).
В патч их не положить, поэтому данные переносим внутрь .assets: текстура
становится «встроенной» (m_StreamData пустой, данные в m_ImageData).
Формат и число уровней (DXT1/DXT5, 11 уровней) оставляем как были.

Запуск (из папки «02 Интеграция в игру»):
    uv run --isolated --python 3.11 --with UnityPy --with pillow python инструменты/текстуры.py

Куда пишет:  патч\\2 ПОЛНЫЙ\\<файл>.assets  (и добавляет туда sharedassets3/5)
"""
import os
import struct
import sys

import UnityPy
from PIL import Image
from UnityPy.export import Texture2DConverter
from UnityPy.enums import TextureFormat as TF

ЗДЕСЬ = os.path.dirname(os.path.abspath(__file__))
ПРОЕКТ = os.path.dirname(ЗДЕСЬ)
ПАТЧ = os.path.join(ПРОЕКТ, "патч", "2 ПОЛНЫЙ")
КАРТИНКИ = os.path.join(ПРОЕКТ, "картинки с текстом", "перерисованные")
ИГРА = r"G:\Soft\Steam\steamapps\common\Missile Command Delta\Missile Command Delta_Data"

# файл -> [(имя текстуры, файл картинки), ...]
ЧТО_МЕНЯЕМ = {
    "sharedassets2.assets": [("generalSignsText", "generalSignsText.png"),
                             ("hallway_signText", "hallway_signText.png")],
    "sharedassets5.assets": [("generalSignsTextDirty", "generalSignsTextDirty.png")],
    "sharedassets6.assets": [("hallway_signTextB1", "hallway_signText.png"),
                             ("Projector Screen Missiles", "Projector_Screen_Missiles.png")],
    "sharedassets7.assets": [("prop_StairSign", "prop_StairSign.png"),
                             ("hallway_signTextB2", "hallway_signText.png")],
    "sharedassets3.assets": [("Warning Screen", "Warning_Screen.png"),
                             ("Warning Screen 2", "Warning_Screen_2.png")],
}

# сколько уровней (mip) у текстур в игре
УРОВНЕЙ = 11


def блоки(картинка, формат, уровней=УРОВНЕЙ):
    """Сжимает картинку в DXT и добавляет уменьшенные копии (как у Unity).
    Картинка может быть не квадратной (плакат 1024x512)."""
    части = []
    и = картинка
    ш, в = картинка.size
    for i in range(уровней):
        данные, _ = Texture2DConverter.image_to_texture2d(и, формат)
        части.append(данные)
        if ш <= 1 and в <= 1:
            break
        ш = max(1, ш // 2)
        в = max(1, в // 2)
        и = картинка.resize((ш, в), Image.LANCZOS)
    return b"".join(части)


def обработать(имя, список):
    путь = os.path.join(ПАТЧ, имя)
    if not os.path.exists(путь):
        # берём оригинал из игры (файлы, которых раньше не было в патче)
        источник = os.path.join(ИГРА, имя)
        if not os.path.exists(источник):
            print(f"  {имя}: нет ни в патче, ни в игре — пропускаю")
            return False
        open(путь, "wb").write(open(источник, "rb").read())
        print(f"  {имя}: взят из игры (новый файл патча)")

    env = UnityPy.load(путь)
    найдено = {}
    for о in env.objects:
        if о.type.name != "Texture2D":
            continue
        д = о.read()
        найдено[д.m_Name] = д

    изменили = False
    for имя_текстуры, файл_картинки in список:
        д = найдено.get(имя_текстуры)
        if д is None:
            print(f"    ! {имя_текстуры}: текстура не найдена")
            continue
        кп = os.path.join(КАРТИНКИ, файл_картинки)
        картинка = Image.open(кп)
        fmt = TF(д.m_TextureFormat)
        # DXT1 — без прозрачности (RGB), DXT5 — с прозрачностью (RGBA)
        картинка = картинка.convert("RGB" if fmt == TF.DXT1 else "RGBA")
        if картинка.size != (д.m_Width, д.m_Height):
            картинка = картинка.resize((д.m_Width, д.m_Height), Image.LANCZOS)
        данные = блоки(картинка, fmt)
        было = len(д.image_data) if д.image_data else д.m_StreamData.size
        д.image_data = данные
        д.m_CompleteImageSize = len(данные)
        if д.m_StreamData is not None:
            д.m_StreamData.path = ""
            д.m_StreamData.offset = 0
            д.m_StreamData.size = 0
        д.save()
        изменили = True
        print(f"    {имя_текстуры}: {fmt.name} {д.m_Width}x{д.m_Height}, "
              f"{было} -> {len(данные)} байт, уровней {д.m_MipCount}")

    if изменили:
        raw = env.file.save()
        open(путь, "wb").write(raw)
        print(f"  {имя}: сохранён, {len(raw)} байт")
    return изменили


def main():
    if not os.path.isdir(КАРТИНКИ):
        print("нет папки с картинками:", КАРТИНКИ)
        return 1
    всего = 0
    for имя, список in ЧТО_МЕНЯЕМ.items():
        print(имя)
        if обработать(имя, список):
            всего += 1
    print(f"\nобработано файлов: {всего} из {len(ЧТО_МЕНЯЕМ)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
