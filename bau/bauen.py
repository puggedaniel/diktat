"""Baut das Download-Paket: download/Diktat-<Version>.zip

Aufruf (aus dem Ordner bau):  venv\\Scripts\\python bauen.py
Die venv enthält nur, was Diktat braucht – einmal anlegen mit:
    python -m venv venv
    venv\\Scripts\\pip install -r ..\\requirements.txt pyinstaller pip-licenses
"""
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

BAU = Path(__file__).parent
QUELLE = BAU.parent
VERSION = re.search(r'VERSION = "([^"]+)"', (QUELLE / "diktat.py").read_text(encoding="utf-8"))[1]
DIST = BAU / "dist" / "Diktat"
ZIEL = QUELLE / "download" / f"Diktat-{VERSION}.zip"

# 1) Programm bauen
subprocess.run([
    sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed",
    "--name", "Diktat",
    "--icon", str(QUELLE / "diktat.ico"),
    "--add-data", f"{QUELLE / 'diktat.ico'};.",
    "--paths", str(QUELLE),
    "--collect-data", "faster_whisper",          # Silero-VAD (Stille-Erkennung)
    "--collect-binaries", "ctranslate2",
    "--collect-binaries", "onnxruntime",
    "--collect-all", "tkinterdnd2",              # Drag-and-drop (tkdnd-Bibliothek)
    "--exclude-module", "torch",
    # Optionale private Erweiterungen (putrack.py) brauchen Firebase – das kommt nie ins Paket
    "--exclude-module", "firebase_admin", "--exclude-module", "google.cloud",
    "--distpath", str(BAU / "dist"), "--workpath", str(BAU / "build"),
    "--specpath", str(BAU),
    str(QUELLE / "oberflaeche.py"),
], check=True)

# 2) Anleitung und Lizenzen dazulegen
shutil.copy(BAU / "LIESMICH-PAKET.txt", DIST / "LIESMICH.txt")
lizenzen = DIST / "Lizenzen"
lizenzen.mkdir(exist_ok=True)
subprocess.run([
    sys.executable, "-m", "piplicenses", "--with-license-file", "--no-license-path",
    "--with-urls", "--format=plain-vertical", "--ignore-packages",
    "pyinstaller", "pyinstaller-hooks-contrib", "pip-licenses", "prettytable", "wcwidth",
    "altgraph", "pefile", "pip", "setuptools", "packaging",
    "--output-file", str(lizenzen / "Drittanbieter.txt"),
], check=True)
shutil.copy(BAU / "LIZENZ-WHISPER.txt", lizenzen / "Whisper-Modelle.txt")

# 3) Zippen (Ordner „Diktat“ im ZIP)
ZIEL.parent.mkdir(exist_ok=True)
ZIEL.unlink(missing_ok=True)
with zipfile.ZipFile(ZIEL, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    for f in sorted(DIST.rglob("*")):
        if f.is_file():
            z.write(f, Path("Diktat") / f.relative_to(DIST))

groesse = sum(f.stat().st_size for f in DIST.rglob("*") if f.is_file())
print(f"\nFertig: {ZIEL}")
print(f"  entpackt {groesse / 2**20:.0f} MB, ZIP {ZIEL.stat().st_size / 2**20:.0f} MB")
