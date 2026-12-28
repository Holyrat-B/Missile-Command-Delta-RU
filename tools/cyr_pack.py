"""Упаковка: родные шрифты игры заменяются на собранные кириллические версии.

Что делает для каждого файла игры:
  1. находит связку «шрифтовой объект TMP -> файл шрифта»;
  2. подменяет файл шрифта на собранный в fonts/cyr/<имя>.ttf (тот же родной
     шрифт, но с достроенной кириллицей);
  3. разрешает движку создавать дополнительные страницы холста — места под
     новые буквы. Размер и картинка холста не трогаются: расстановка уже
     нарисованных букв должна остаться на месте.

Запуск:
  uv run --python 3.11 --with UnityPy --with fonttools python tools/cyr_pack.py build
  uv run --python 3.11 --with UnityPy --with fonttools python tools/cyr_pack.py check
"""
import argparse
import io
import os
import struct
import sys

import UnityPy
from fontTools.ttLib import TTFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Корень проекта; рабочие папки — внутри «02 Интеграция в игру».
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PROJ = os.path.join(ROOT, "02 Интеграция в игру")
CYR = os.path.join(PROJ, "шрифты", "cyr")
SRC = {
    0: os.path.join(PROJ, "патч", "_сборка", "s0_text.assets"),                  # русский текст уже внутри
    1: os.path.join(PROJ, "оригиналы игры", "sharedassets1.assets.orig"),
    2: os.path.join(PROJ, "оригиналы игры", "sharedassets2.assets.orig"),
}
OUT = os.path.join(PROJ, "патч", "_сборка")
SIGS = (b"\x00\x01\x00\x00", b"OTTO", b"true")
CYR_SET = set(range(0x410, 0x450)) | {0x401, 0x451}


def i32(b, o):
    return struct.unpack_from("<i", b, o)[0]


def rd_str(b, o):
    n = i32(b, o)
    if n < 0 or n > 400 or o + 4 + n > len(b):
        raise ValueError
    return b[o + 4:o + 4 + n].decode("utf-8", "replace"), (o + 4 + n + 3) & ~3


def find_fontdata(raw):
    for sig in SIGS:
        i = raw.find(sig)
        while i > 0:
            if i % 4 == 0:
                L = i32(raw, i - 4)
                if 2000 < L < 3_000_000 and i + L <= len(raw):
                    return i, L
            i = raw.find(sig, i + 1)
    return None, None


def swap_ttf(raw, newttf):
    off, L = find_fontdata(raw)
    if off is None:
        return None
    pad = (4 - (len(newttf) % 4)) % 4
    return raw[:off - 4] + struct.pack("<i", len(newttf)) + newttf + b"\x00" * pad + raw[off + L:]


# ── разбор шрифтового объекта. Взято из transplant5 (он ушёл в архив),
#    чтобы инструмент был самодостаточным и не зависел от архивных файлов.
GLYPH = 52
CHAR = 16


def _i32(b, o):
    return struct.unpack_from("<i", b, o)[0]


def _f32(b, o):
    return struct.unpack_from("<f", b, o)[0]


def _rd_str(b, o):
    n = _i32(b, o)
    if n < 0 or n > 400 or o + 4 + n > len(b):
        raise ValueError("str@%d" % o)
    return b[o + 4:o + 4 + n].decode("utf-8", "replace"), (o + 4 + n + 3) & ~3


def locate_font(raw):
    """Таблицы глифов и символов внутри шрифтового объекта. None — разметка не сошлась."""
    o = 28
    name, o = _rd_str(raw, o)
    o += 4 + 12 + 4
    _ver, o = _rd_str(raw, o)
    _guid, o = _rd_str(raw, o)
    o += 12
    mode = _i32(raw, o)
    o += 4
    face_at = o
    o += 4
    _fam, o = _rd_str(raw, o)
    _sty, o = _rd_str(raw, o)
    o += 4 * 18
    glyph_at = o
    ng = _i32(raw, glyph_at)
    if not (0 <= ng <= 8000):
        return None
    char_at = glyph_at + 4 + ng * GLYPH
    if char_at + 4 > len(raw):
        return None
    nc = _i32(raw, char_at)
    if not (0 <= nc <= 8000) or char_at + 4 + nc * CHAR > len(raw):
        return None
    for i in range(min(nc, 12)):
        et = _i32(raw, char_at + 4 + CHAR * i)
        un = _i32(raw, char_at + 8 + CHAR * i)
        gi = _i32(raw, char_at + 12 + CHAR * i)
        sc = _f32(raw, char_at + 16 + CHAR * i)
        if et not in (0, 1) or not (0 < un < 0x11000) or not (0 <= gi < 60000):
            return None
        if not (0.0 < sc <= 10.0):
            return None
    return dict(name=name, mode=mode, face_at=face_at, glyph_at=glyph_at, ng=ng,
                char_at=char_at, nc=nc, tail=char_at + 4 + nc * CHAR)


def char_table(raw):
    """Таблица символов: смещение, число знаков и конец таблицы."""
    info = locate_font(raw)
    if not info:
        return None, 0, 0
    end = info["char_at"] + 4 + info["nc"] * CHAR
    return info["char_at"], info["nc"], end


def source_pid(raw):
    """Точная ссылка на файл шрифта: PPtr сразу после строки GUID.

    Искать объект перебором нельзя — попадаются соседние ссылки, и подмена
    уходит в чужой объект (так и вышло с Charge Vector).
    """
    o = 28
    _name, o = rd_str(raw, o)
    o += 4 + 12 + 4
    _ver, o = rd_str(raw, o)
    _guid, o = rd_str(raw, o)
    _file_id, path_id = struct.unpack_from("<iq", raw, o)
    return path_id


def cmd_build(_args):
    total_fonts = total_flag = skipped = 0
    for idx, src in SRC.items():
        if not os.path.exists(src):
            print(f"файл {idx}: нет исходника {src}")
            continue
        env = UnityPy.load(src)
        objects = list(env.objects)
        font_objs = {o.path_id: o for o in objects if o.type.name == "Font"}
        done, nofile, flagged = [], [], []
        for o in objects:
            if o.type.name != "MonoBehaviour":
                continue
            raw = o.get_raw_data()
            if len(raw) < 60:
                continue
            try:
                nm, _ = rd_str(raw, 28)
            except Exception:
                continue
            if not nm or "SDF" not in nm:
                continue
            path = None
            for candidate in (nm, nm.replace(" SDF", "").strip()):
                for form in (candidate, candidate.replace(" ", "_")):
                    p = os.path.join(CYR, form + ".ttf")
                    if os.path.exists(p):
                        path = p
                        break
                if path:
                    break
            if path is None:
                nofile.append(nm)
                skipped += 1
                continue
            # 1. файл шрифта — по точной ссылке внутри объекта
            try:
                src_pid = source_pid(raw)
            except Exception:
                src_pid = None
            if src_pid and src_pid in font_objs:
                newttf = open(path, "rb").read()
                nraw = swap_ttf(font_objs[src_pid].get_raw_data(), newttf)
                if nraw:
                    font_objs[src_pid].set_raw_data(nraw)
                    done.append(nm)
            # 2. разрешаем дополнительные страницы холста (только если разметка сошлась)
            p, nch, end = char_table(raw)
            if p is not None and 0 < nch <= 5000 and end + 32 <= len(raw):
                pages = i32(raw, end) or 1
                flag_at = end + 8 + 12 * pages        # пропуск массива холстов и их номера
                if 28 <= flag_at < len(raw) and raw[flag_at] == 0:
                    b = bytearray(raw)
                    b[flag_at] = 1
                    o.set_raw_data(bytes(b))
                    flagged.append(nm)
        out_path = os.path.join(OUT, f"cyr{idx}.assets")
        open(out_path, "wb").write(bytes(env.file.save()))
        total_fonts += len(done)
        total_flag += len(flagged)
        print(f"файл {idx}: шрифтов подменено {len(done)}, страницы холста разрешены у {len(flagged)}, "
              f"пропущено {len(nofile)} -> {os.path.basename(out_path)}")
        if nofile:
            print("   без собранной версии:", ", ".join(sorted(set(nofile))[:8]),
                  "..." if len(set(nofile)) > 8 else "")
    print(f"\nвсего: файлов шрифта подменено {total_fonts}, флагов холста {total_flag}")


def cmd_check(_args):
    for idx in (0, 1, 2):
        path = os.path.join(OUT, f"cyr{idx}.assets")
        if not os.path.exists(path):
            print(f"файл {idx}: не собран")
            continue
        env = UnityPy.load(path)
        good = bad = 0
        for o in env.objects:
            if o.type.name != "Font":
                continue
            raw = o.get_raw_data()
            off, L = find_fontdata(raw)
            if not off:
                bad += 1
                continue
            try:
                f = TTFont(io.BytesIO(raw[off:off + L]), fontNumber=0, lazy=True)
                cmap = set(f.getBestCmap())
                f.close()
                if CYR_SET <= cmap:
                    good += 1
                else:
                    bad += 1
                    print(f"   без полной кириллицы: {o.read().m_Name}")
            except Exception:
                bad += 1
        print(f"файл {idx}: шрифтов с полной кириллицей {good}, без неё {bad}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build")
    sub.add_parser("check")
    a = ap.parse_args()
    {"build": cmd_build, "check": cmd_check}[a.cmd](a)


if __name__ == "__main__":
    main()
