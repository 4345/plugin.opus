"""Архив Solar2D для Android (plugins_tgz/android.tgz) из собранного AAR плагина.

Использование (из корня репозитория):
    cd android && ./gradlew :plugin:assembleRelease && cd ..
    python tools/sobrat_android_tgz.py                    -> plugins_tgz/android.tgz
    python tools/sobrat_android_tgz.py --kuda <файл.tgz>  -> в другое место
    python tools/sobrat_android_tgz.py --proverit [<файл.tgz>]
                           только проверить готовый архив на страницы 16 КБ

Что в архиве:
    plugin.opus.jar        классы из classes.jar AAR и нативные библиотеки
                           jni/<abi>/libplugin_opus.so, переложенные в lib/<abi>/ —
                           так сборщик Solar2D кладёт их в приложение;
    metadata.lua           из plugin.opus/android/ (формат 'jar');
    resources/package.txt  из plugin.opus/android/resources/ (имя пакета Java).

Проверка: все четыре ABI на месте, в jar есть plugin/opus/LuaLoader.class, а 64-битные
библиотеки поддерживают страницы памяти 16 КБ (требование Google Play; флаги — в
CMakeLists.txt) — иначе архив не собирается.
"""

import argparse
import io
import os
import struct
import sys
import tarfile
import time
import zipfile

KOREN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AAR = os.path.join(KOREN, "android", "plugin", "build", "outputs", "aar", "plugin-release.aar")
METADATA = os.path.join(KOREN, "plugin.opus", "android", "metadata.lua")
PACKAGE = os.path.join(KOREN, "plugin.opus", "android", "resources", "package.txt")
ABI = ["arm64-v8a", "armeabi-v7a", "x86", "x86_64"]
ABI_64 = ["arm64-v8a", "x86_64"]
STRANICA = 16384
PT_LOAD, PT_GNU_RELRO = 1, 0x6474E552


def beda_stranic(so):
    """Почему 64-битная библиотека не годится для страниц 16 КБ; None — годится.

    Условия — https://developer.android.com/guide/practices/page-sizes: сегменты LOAD
    выровнены по 16 КБ, а за GNU_RELRO на той же странице нет записываемых данных."""
    if so[:5] != b"\x7fELF\x02":
        return "это не 64-битная библиотека ELF"
    tablica, = struct.unpack_from("<Q", so, 32)
    razmer, skolko = struct.unpack_from("<HH", so, 54)
    segmenty = [struct.unpack_from("<IIQQQQQQ", so, tablica + i * razmer) for i in range(skolko)]
    load = [(ot, adres, adres + v_pamyati, vyr)
            for tip, _, ot, adres, _, _, v_pamyati, vyr in segmenty if tip == PT_LOAD]
    if not load:
        return "нет ни одного сегмента LOAD"
    for ot, adres, _, vyr in load:
        if vyr < STRANICA or vyr % STRANICA or (ot - adres) % STRANICA:
            return "сегмент LOAD не выровнен по 16 КБ (выравнивание %d)" % vyr
    for tip, _, _, adres, _, _, v_pamyati, _ in segmenty:
        konec = adres + v_pamyati
        if tip == PT_GNU_RELRO and konec % STRANICA and any(a <= adres < k and konec < k for _, a, k, _ in load):
            return "GNU_RELRO кончается не на границе 16 КБ, а дальше — записываемые данные"
    return None


def proverit_stranicy(jar_bytes):
    """Останавливает работу, если библиотека из plugin.opus.jar не годится для страниц 16 КБ."""
    jar = zipfile.ZipFile(io.BytesIO(jar_bytes))
    bedy = []
    for abi in ABI_64:
        beda = beda_stranic(jar.read("lib/%s/libplugin_opus.so" % abi))
        if beda:
            bedy.append("  %s: %s" % (abi, beda))
    if bedy:
        sys.exit("libplugin_opus.so не поддерживает страницы памяти 16 КБ, Google Play такую сборку не примет:\n%s\n"
                 "Флаги линковщика — в android/plugin/src/main/cpp/CMakeLists.txt; после правки — "
                 "./gradlew :plugin:clean :plugin:assembleRelease" % "\n".join(bedy))
    print("страницы 16 КБ: в порядке (%s)" % ", ".join(ABI_64))


def sobrat_jar(aar_bytes):
    aar = zipfile.ZipFile(io.BytesIO(aar_bytes))
    imena = aar.namelist()
    so = sorted(n for n in imena if n.startswith("jni/") and n.endswith("/libplugin_opus.so"))
    est_abi = sorted(n.split("/")[1] for n in so)
    if est_abi != sorted(ABI):
        sys.exit("в AAR не все ABI: %s (нужны %s)" % (est_abi, ABI))
    if "classes.jar" not in imena:
        sys.exit("в AAR нет classes.jar")
    klassy = zipfile.ZipFile(io.BytesIO(aar.read("classes.jar")))
    if "plugin/opus/LuaLoader.class" not in klassy.namelist():
        sys.exit("в classes.jar нет plugin/opus/LuaLoader.class")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as jar:
        for n in so:
            jar.writestr("lib/" + n[len("jni/"):], aar.read(n))
        for n in sorted(klassy.namelist()):
            if n.endswith(".class"):
                jar.writestr(n, klassy.read(n))
    return buf.getvalue()


def dobavit(tar, imya, dannye, mtime):
    info = tarfile.TarInfo(imya)
    info.size = len(dannye)
    info.mode = 0o644
    info.mtime = mtime
    tar.addfile(info, io.BytesIO(dannye))


def dobavit_katalog(tar, imya, mtime):
    info = tarfile.TarInfo(imya)
    info.type = tarfile.DIRTYPE
    info.mode = 0o755
    info.mtime = mtime
    tar.addfile(info)


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--kuda", default=os.path.join(KOREN, "plugins_tgz", "android.tgz"))
    p.add_argument("--proverit", nargs="?", const=os.path.join(KOREN, "plugins_tgz", "android.tgz"), metavar="ФАЙЛ",
                   help="только проверить готовый архив на страницы 16 КБ")
    a = p.parse_args()

    if a.proverit:
        with tarfile.open(a.proverit) as tar:
            proverit_stranicy(next(tar.extractfile(m).read() for m in tar if m.name.endswith("plugin.opus.jar")))
        return
    if not os.path.exists(AAR):
        sys.exit("нет %s — сначала cd android && ./gradlew :plugin:assembleRelease" % AAR)
    jar = sobrat_jar(open(AAR, "rb").read())
    proverit_stranicy(jar)
    mtime = int(time.time())
    with tarfile.open(a.kuda, "w:gz") as tar:
        dobavit_katalog(tar, "./", mtime)
        dobavit(tar, "./metadata.lua", open(METADATA, "rb").read(), mtime)
        dobavit(tar, "./plugin.opus.jar", jar, mtime)
        dobavit_katalog(tar, "./resources/", mtime)
        dobavit(tar, "./resources/package.txt", open(PACKAGE, "rb").read(), mtime)
    print("%s: %d байт (plugin.opus.jar %d байт, ABI %s)" % (a.kuda, os.path.getsize(a.kuda), len(jar), ", ".join(ABI)))


if __name__ == "__main__":
    main()
