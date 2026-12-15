"""Check for the Microsoft Visual C++ Redistributable and install it if it is missing.

The Windows Simulator plugin (plugin_opus.dll) needs the Visual C++ runtime. Other
platforms need nothing: there the script only says so.

Usage (Python 3.8+):
    python setup_dependencies.py            check, install what is missing
    python setup_dependencies.py --check    check only (exit code 1 if something is missing)
"""

import argparse
import ctypes
import os
import subprocess
import sys
import tempfile
import urllib.request

URL = "https://aka.ms/vs/17/release/vc_redist.%s.exe"
ARHITEKTURY = ("x86", "x64")
KLYUCH = r"SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\%s"


def ustanovlen(arh):
    """Отметка установщика в реестре — в 64- или в 32-битной его половине."""
    import winreg

    for polovina in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, KLYUCH % arh, 0, winreg.KEY_READ | polovina) as k:
                if winreg.QueryValueEx(k, "Installed")[0] == 1:
                    return True
        except OSError:
            pass
    return False


def ustanovit(arh):
    print("Downloading Visual C++ Redistributable (%s)..." % arh, flush=True)
    with tempfile.TemporaryDirectory() as papka:
        put = os.path.join(papka, "vc_redist.%s.exe" % arh)
        with urllib.request.urlopen(URL % arh, timeout=60) as otvet, open(put, "wb") as f:
            while True:
                kusok = otvet.read(1 << 16)
                if not kusok:
                    break
                f.write(kusok)
        print("Installing (%s), please wait..." % arh, flush=True)
        kod = subprocess.run([put, "/install", "/quiet", "/norestart"]).returncode
    # 3010 — нужна перезагрузка, 1638 — уже стоит версия новее
    if kod in (0, 1638, 3010):
        print("Installed (%s)%s." % (arh, ", restart Windows to finish" if kod == 3010 else ""))
        return True
    print("ERROR: the installer (%s) exited with code %d" % (arh, kod))
    return False


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--check", action="store_true", help="check only, install nothing")
    p.add_argument("--pause", action="store_true", help=argparse.SUPPRESS)  # окно, открытое с правами администратора
    a = p.parse_args()

    if sys.platform != "win32":
        print("Nothing to do: the Visual C++ runtime is needed only on Windows.")
        return 0

    nedostayot = [arh for arh in ARHITEKTURY if not ustanovlen(arh)]
    for arh in ARHITEKTURY:
        print("[%s] Visual C++ Redistributable (%s)" % ("MISSING" if arh in nedostayot else "OK", arh))
    if a.check or not nedostayot:
        return 1 if nedostayot else 0

    # Установка требует прав администратора — тот же скрипт в новом окне с запросом UAC
    if not ctypes.windll.shell32.IsUserAnAdmin():
        print("Administrator rights are required: confirm the Windows prompt, the installation goes on in a new window.")
        argumenty = subprocess.list2cmdline([os.path.abspath(__file__), "--pause"])
        # Больше 32 — запущено; иначе ошибка или отказ в окне UAC
        if ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, argumenty, None, 1) <= 32:
            print("ERROR: administrator rights were not granted, nothing was installed.")
            return 1
        return 0

    try:
        ok = all([ustanovit(arh) for arh in nedostayot])
    except OSError as e:  # сеть, диск
        print("ERROR: %s" % e)
        ok = False
    if a.pause:
        input("Press Enter to close this window...")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
