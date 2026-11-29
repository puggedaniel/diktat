"""Recorder-Aufnahmen (DJI Mic: TX01_MIC001_20261125_192136_orig.wav) automatisch auswerten und in Obsidian ablegen.

Je Aufnahme: Doppelte (_orig/_edit) zusammenfassen, mit Whisper mitschreiben, mit der lokalen KI (Ollama)
Titel, Zusammenfassung, Art, Themen, Stichworte und Aufgaben bestimmen, eine Notiz im Tresor anlegen
(dazu eine kleine Opus-Kopie zum Anhören). Danach Übersicht, Themen-Notizen und Canvas neu schreiben.
Die Tondateien im Eingangsordner werden nie verändert, verschoben oder gelöscht.

Was schon erledigt ist, steht in aufnahmen-stand.json im Datenordner von Diktat. Ausgelassene Aufnahmen
(z. B. andere Stimme) stehen dort unter "ausgelassen" und werden nicht bearbeitet, bis man sie freigibt.
"""

import datetime
import json
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

import diktat

THEMEN = ["Ernährung", "Sport", "Psychologie", "Gehirn", "Politik", "Kommunikation", "Miteinander",
          "Gesundheit", "Projekte & Arbeit", "Technik", "Alltag", "Sonstiges"]
ARTEN = ["Idee", "Gedanke", "Aufgabe", "Videoskript", "Trainingsnotiz", "Notiz", "Gespräch", "Test"]
# Canvas-Farben (Obsidian: "1" rot, "2" orange, "3" gelb, "4" grün, "5" cyan, "6" lila) oder Hex
FARBEN = {"Ernährung": "4", "Sport": "2", "Psychologie": "6", "Gehirn": "#C678DD", "Politik": "1",
          "Kommunikation": "5", "Miteinander": "#E5C07B", "Gesundheit": "#98C379", "Projekte & Arbeit": "#61AFEF",
          "Technik": "#7F848E", "Alltag": "3", "Sonstiges": "#5C6370"}
MUSTER = re.compile(r"(TX\d+)_(MIC\d+)_(\d{8})_(\d{6})_(orig|edit)\.wav$", re.I)
STAND = diktat.DATEN / "aufnahmen-stand.json"

ANALYSE_ANWEISUNG = """Du ordnest eine deutsche Sprachaufnahme ein (Mitschrift eines Diktiergeräts, kann Hörfehler enthalten).
Antworte nur mit JSON nach dem Schema. Regeln:
- titel: 3 bis 7 Wörter, worum es geht, keine Anführungszeichen.
- zusammenfassung: 1 bis 3 kurze Sätze, sachlich, in der Ich-Form des Sprechers, nichts erfinden.
- art: eine aus der Liste. Idee = ein Vorschlag, was man machen oder bauen könnte. Gedanke = Überlegung, Haltung, Erkenntnis.
  Videoskript = der Sprecher spricht ein Publikum an („ihr“, „euch“) wie in einem Video. Aufgabe = vor allem To-dos.
  Trainingsnotiz = Training, Lauf, Leistung. Notiz = sonstige kurze Info. Gespräch = NUR wenn mehrere Personen sprechen.
  Test = Mikrofontest, fast leer.
- themen: 1 bis 3 aus der Liste, das wichtigste zuerst. Nur „Sonstiges“, wenn nichts passt.
  Gesundheit nur bei Körper, Krankheit, Schlaf oder Medizin. Gehirn bei Denken, Lernen, Nervensystem.
  Psychologie bei Gefühlen, Verhalten, Motivation. Miteinander bei Gemeinschaft, Beziehungen, Helfen.
- stichworte: 2 bis 6 kurze Begriffe (Substantive) aus dem Inhalt.
- aufgaben: Dinge, die der Sprecher selbst noch tun will oder muss, je als kurzer Satz. Sonst leere Liste.
Ist die Aufnahme nur ein Test oder fast leer, nimm art „Test“, themen ["Sonstiges"]."""


def schema():
    return {"type": "object", "required": ["titel", "zusammenfassung", "art", "themen", "stichworte", "aufgaben"],
            "properties": {"titel": {"type": "string"}, "zusammenfassung": {"type": "string"},
                           "art": {"type": "string", "enum": ARTEN},
                           "themen": {"type": "array", "items": {"type": "string", "enum": THEMEN}, "minItems": 1, "maxItems": 3},
                           "stichworte": {"type": "array", "items": {"type": "string"}, "maxItems": 6},
                           "aufgaben": {"type": "array", "items": {"type": "string"}}}}


# ---------------- Stand ----------------

def themen_notiz(thema: str) -> str:
    """Eigener Name, damit es keine Verwechslung mit vorhandenen Notizen wie „Sport“ im Tresor gibt."""
    return f"{thema} (Aufnahmen)"


def lade_stand() -> dict:
    if STAND.exists():
        try:
            return json.loads(STAND.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"fertig": {}, "ausgelassen": {}}


def speichere_stand(s: dict):
    tmp = STAND.with_suffix(".neu")
    tmp.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, STAND)


# ---------------- Finden ----------------

def aufnahmen(ordner: str) -> dict:
    """{schluessel: {"orig": pfad, "edit": pfad, "tx", "mic", "zeit": datetime}}.
    DJI-Dateien (TX.._MIC.._Datum_Zeit_orig/edit.wav) werden paarweise zusammengefasst; jede andere
    Ton- oder Videodatei im Ordner wird einzeln aufgenommen (Zeit = Änderungsdatum der Datei)."""
    gruppen = {}
    if not ordner or not Path(ordner).is_dir():
        return gruppen
    for p in sorted(Path(ordner).iterdir()):
        if not p.is_file() or not p.name.lower().endswith(diktat.AUDIO_ENDUNGEN):
            continue
        m = MUSTER.match(p.name)
        if m:
            tx, mic, d, t, art = m.groups()
            k = f"{tx}_{mic}_{d}_{t}"
            g = gruppen.setdefault(k, {"tx": tx.upper(), "mic": mic.upper(),
                                       "zeit": datetime.datetime.strptime(d + t, "%Y%m%d%H%M%S")})
            g[art.lower()] = str(p)
        else:
            k = "DATEI_" + re.sub(r"[^\w-]+", "_", p.stem)[:80]
            gruppen[k] = {"tx": "", "mic": "", "orig": str(p),
                          "zeit": datetime.datetime.fromtimestamp(p.stat().st_mtime).replace(microsecond=0)}
    return gruppen


def dauer_sekunden(pfad: str) -> float:
    """Länge laut Dateikopf (schnell, ohne den Ton zu lesen)."""
    try:
        import av
        with av.open(pfad) as c:
            return float(c.duration or 0) / 1_000_000
    except Exception:
        return 0.0


def auslassen(schluessel: str, grund: str = "von Hand ausgelassen"):
    s = lade_stand()
    s["ausgelassen"][schluessel] = grund
    speichere_stand(s)


def freigeben(schluessel: str):
    s = lade_stand()
    s["ausgelassen"].pop(schluessel, None)
    speichere_stand(s)


def zuruecksetzen(schluessel: str, ziel: str):
    """Für „Neu auswerten“: Eintrag aus dem Stand nehmen und die alte Notiz löschen (die Tondateien bleiben)."""
    s = lade_stand()
    e = s["fertig"].pop(schluessel, None)
    speichere_stand(s)
    if e and ziel:
        alt = Path(ziel) / "Aufnahmen" / (e["notiz"] + ".md")
        if alt.exists():
            alt.unlink()


def ist_fertig_kopiert(pfad: str, warten: float = 3.0) -> bool:
    """Wird die Datei noch kopiert? Größe zweimal messen."""
    try:
        a = os.path.getsize(pfad)
        time.sleep(warten)
        return a > 0 and os.path.getsize(pfad) == a
    except OSError:
        return False


# ---------------- Auswerten ----------------

def analysieren(text: str, e: dict, timeout: float = 180) -> dict:
    diktat.ki_sicherstellen(e)                        # Ollama notfalls selbst starten
    modell = e.get("ki_modell") or (diktat.ki_modelle(e["ki_adresse"]) or [None])[0]
    if not modell:
        raise RuntimeError("Keine lokale KI (Ollama) gefunden.")
    daten = {"model": modell, "stream": False, "think": False, "keep_alive": "30m", "format": schema(),
             "options": {"temperature": 0, "seed": 1, "num_ctx": 16384},
             "messages": [{"role": "system", "content": ANALYSE_ANWEISUNG},
                          {"role": "user", "content": "Themenliste: " + ", ".join(THEMEN) + "\n\nMitschrift:\n" + text[:40000]}]}
    anfrage = urllib.request.Request(e["ki_adresse"].rstrip("/") + "/api/chat", data=json.dumps(daten).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(anfrage, timeout=timeout) as r:
        a = json.loads(json.load(r)["message"]["content"])
    a["themen"] = [t for t in a.get("themen", []) if t in THEMEN][:3] or ["Sonstiges"]
    a["art"] = a.get("art") if a.get("art") in ARTEN else "Notiz"
    a["titel"] = re.sub(r'[\\/:*?"<>|#^\[\]]', "", a.get("titel", "")).strip()[:70] or "Aufnahme"
    return a


def opus_kopie(quelle: str, ziel: Path) -> bool:
    """Kleine Kopie zum Anhören in Obsidian (Opus 32 kbit/s, etwa 30-mal kleiner als WAV)."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return False
    ziel.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", quelle, "-ac", "1", "-c:a", "libopus", "-b:a", "32k", str(ziel)],
                       capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return r.returncode == 0 and ziel.exists()


def dateiname(eintrag: dict) -> str:
    z = datetime.datetime.fromisoformat(eintrag["zeit"])
    return f"{z:%Y-%m-%d %H%M} {eintrag['titel']}"


def notiz_schreiben(ziel: Path, e: dict):
    """Eine Notiz je Aufnahme."""
    z = datetime.datetime.fromisoformat(e["zeit"])
    themen_tags = " ".join("#thema/" + re.sub(r"\W+", "-", t.lower()).strip("-") for t in e["themen"])
    fm = ["---", "type: sprachaufnahme", f"datum: {z:%Y-%m-%d}", f"uhrzeit: \"{z:%H:%M}\"", f"dauer_min: {e['dauer_min']}",
          f"sender: {e['tx']}", f"art: {e['art']}", "themen: [" + ", ".join(json.dumps(t, ensure_ascii=False) for t in e["themen"]) + "]",
          "stichworte: [" + ", ".join(json.dumps(s, ensure_ascii=False) for s in e["stichworte"]) + "]",
          f"quelle: \"{e['quelle'].replace(chr(92), '/')}\"", "tags: [sprachaufnahme]", "---", ""]
    teile = [f"# {e['titel']}", "",
             f"**{z:%d.%m.%Y, %H:%M} Uhr** · {e['dauer_min']} min · {e['art']} · " + " · ".join(f"[[{themen_notiz(t)}|{t}]]" for t in e["themen"]), "",
             "> [!summary] Kurz", "> " + e["zusammenfassung"].replace("\n", "\n> "), ""]
    if e.get("ton"):
        teile += [f"![[{e['ton']}]]", ""]
    if e["aufgaben"]:
        teile += ["## Aufgaben", *[f"- [ ] {a}" for a in e["aufgaben"]], ""]
    teile += ["## Mitschrift", "", e["text"], "", "---", themen_tags + " " + " ".join("#" + re.sub(r"\W+", "-", s.lower()).strip("-")
                                                                                   for s in e["stichworte"] if s.strip()), ""]
    ziel.parent.mkdir(parents=True, exist_ok=True)
    ziel.write_text("\n".join(fm + teile), encoding="utf-8")


# ---------------- Übersichten ----------------

def uebersichten_schreiben(wurzel: Path, stand: dict):
    """Übersicht, eine Notiz je Thema und das Canvas aus allen fertigen Einträgen neu schreiben."""
    wurzel.mkdir(parents=True, exist_ok=True)
    eintraege = sorted(stand["fertig"].values(), key=lambda e: e["zeit"], reverse=True)
    eintraege = [e for e in eintraege if e.get("art") != "Test"] + [e for e in eintraege if e.get("art") == "Test"]
    jetzt = datetime.datetime.now()

    # Themen-Notizen
    for thema in THEMEN:
        liste = [e for e in eintraege if thema in e["themen"] and e.get("art") != "Test"]
        p = wurzel / "Themen" / f"{themen_notiz(thema)}.md"
        if not liste:
            if p.exists():
                p.unlink()
            continue
        zeilen = ["---", "type: thema-sprachaufnahmen", f"updated: {jetzt:%Y-%m-%d}", "tags: [sprachaufnahme]", "---", "",
                  f"# {thema}", "", f"{len(liste)} Aufnahmen, zuletzt am {datetime.datetime.fromisoformat(liste[0]['zeit']):%d.%m.%Y}. "
                  "Zurück zur [[Sprachaufnahmen|Übersicht]].", ""]
        for e in liste:
            z = datetime.datetime.fromisoformat(e["zeit"])
            zeilen += [f"### [[{e['notiz']}|{e['titel']}]]", f"*{z:%d.%m.%Y %H:%M} · {e['dauer_min']} min · {e['art']}*", "", e["zusammenfassung"], ""]
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("\n".join(zeilen), encoding="utf-8")

    # Übersicht
    z = ["---", "type: index", f"updated: {jetzt:%Y-%m-%d}", "tags: [sprachaufnahme]", "---", "", "# 🎙️ Sprachaufnahmen", "",
         "Automatisch aus dem Recorder-Ordner erstellt (Diktat). Zum Anschauen: [[Sprachaufnahmen.canvas|Themenkarte]].", ""]
    echte = [e for e in eintraege if e.get("art") != "Test"]
    # Mindmap (Obsidian zeichnet Mermaid selbst): Themen mit ihren Aufnahmen
    def knoten(t):
        return re.sub(r"[()\[\]{}<>\"'`:;|#]", "", t).strip() or "Aufnahme"
    mm = ["```mermaid", "mindmap", "  root((Sprachaufnahmen))"]
    for thema in THEMEN:
        liste = [e for e in echte if e["themen"][0] == thema]
        if liste:
            mm.append(f"    {knoten(thema)}")
            mm += [f"      {knoten(e['titel'])}" for e in liste[:12]]
    mm.append("```")
    z += ["## Auf einen Blick", ""] + mm + [""]
    z += ["## Themen", "", "| Thema | Aufnahmen | Minuten | zuletzt |", "|---|---:|---:|---|"]
    for thema in THEMEN:
        liste = [e for e in echte if thema in e["themen"]]
        if liste:
            z.append(f"| [[{themen_notiz(thema)}\\|{thema}]] | {len(liste)} | {sum(e['dauer_min'] for e in liste):.0f} | "
                     f"{datetime.datetime.fromisoformat(liste[0]['zeit']):%d.%m.} |")
    offen = [(e, a) for e in echte for a in e["aufgaben"]]
    if offen:
        z += ["", "## Aufgaben aus den Aufnahmen", ""] + [f"- [ ] {a} ([[{e['notiz']}|{e['titel']}]])" for e, a in offen]
    z += ["", "## Alle Aufnahmen", "", "| Datum | Titel | Art | Themen | min |", "|---|---|---|---|---:|"]
    for e in eintraege:
        d = datetime.datetime.fromisoformat(e["zeit"])
        z.append(f"| {d:%d.%m. %H:%M} | [[{e['notiz']}\\|{e['titel']}]] | {e['art']} | {', '.join(e['themen'])} | {e['dauer_min']} |")
    if stand.get("ausgelassen"):
        z += ["", "## Nicht bearbeitet", "", "Diese Aufnahmen wurden bewusst ausgelassen (z. B. andere Stimme). "
              "Freigeben: Eintrag in `aufnahmen-stand.json` unter „ausgelassen“ löschen.", ""]
        for k, grund in sorted(stand["ausgelassen"].items()):
            z.append(f"- `{k}`: {grund}")
    (wurzel / "Sprachaufnahmen.md").write_text("\n".join(z) + "\n", encoding="utf-8")

    canvas_schreiben(wurzel, echte)


def canvas_schreiben(wurzel: Path, eintraege: list):
    """Themenkarte: je Thema eine farbige Gruppe, darin die Aufnahmen (Hauptthema) als Karten."""
    knoten, kanten = [], []
    KB, KH, LUECKE, SPALTEN = 400, 240, 30, 2
    gruppen = [(t, [e for e in eintraege if e["themen"][0] == t]) for t in THEMEN]
    gruppen = [(t, l) for t, l in gruppen if l]
    x = 0
    reihe_y, reihe_h, je_reihe, i = 0, 0, 4, 0
    for thema, liste in gruppen:
        spalten = min(SPALTEN, len(liste))
        zeilen = (len(liste) + spalten - 1) // spalten
        gb = spalten * KB + (spalten + 1) * LUECKE
        gh = zeilen * KH + (zeilen + 1) * LUECKE + 70
        gid = "g-" + re.sub(r"\W+", "", thema.lower())
        knoten.append({"id": gid, "type": "group", "x": x, "y": reihe_y, "width": gb, "height": gh,
                       "label": f"{thema} ({len(liste)})", "color": FARBEN.get(thema, "")})
        knoten.append({"id": gid + "-link", "type": "file", "file": rel(wurzel, wurzel / "Themen" / (themen_notiz(thema) + ".md")),
                       "x": x + LUECKE, "y": reihe_y + 10, "width": gb - 2 * LUECKE, "height": 50, "color": FARBEN.get(thema, "")})
        for n, e in enumerate(liste):
            sx, sy = n % spalten, n // spalten
            knoten.append({"id": "n-" + e["schluessel"], "type": "file", "file": rel(wurzel, wurzel / "Aufnahmen" / (e["notiz"] + ".md")),
                           "x": x + LUECKE + sx * (KB + LUECKE), "y": reihe_y + 70 + LUECKE + sy * (KH + LUECKE),
                           "width": KB, "height": KH, "color": FARBEN.get(thema, "")})
        # Nebenthemen als Linie zur Themengruppe
        reihe_h = max(reihe_h, gh)
        x += gb + 120
        i += 1
        if i % je_reihe == 0:
            x, reihe_y, reihe_h = 0, reihe_y + reihe_h + 120, 0
    ids = {k["id"] for k in knoten}
    for e in eintraege:
        for t in e["themen"][1:]:
            gid = "g-" + re.sub(r"\W+", "", t.lower())
            if gid in ids:
                kanten.append({"id": f"k-{e['schluessel']}-{gid}", "fromNode": "n-" + e["schluessel"], "fromSide": "right",
                               "toNode": gid, "toSide": "left", "color": FARBEN.get(t, "")})
    (wurzel / "Sprachaufnahmen.canvas").write_text(json.dumps({"nodes": knoten, "edges": kanten}, ensure_ascii=False, indent=1),
                                                   encoding="utf-8")


def rel(wurzel: Path, pfad: Path) -> str:
    """Pfad relativ zur Tresor-Wurzel (Canvas braucht das). Die Tresor-Wurzel ist der Ordner mit .obsidian."""
    t = tresor_wurzel(wurzel)
    return pfad.relative_to(t).as_posix() if t else pfad.name


def tresor_wurzel(p: Path):
    for q in [p, *p.parents]:
        if (q / ".obsidian").is_dir():
            return q
    return None


# ---------------- Ablauf ----------------

def bearbeiten(kern, schluessel: str, g: dict, wurzel: Path, melden=lambda a, w: None) -> dict:
    """Eine Aufnahme: mitschreiben, analysieren, Opus-Kopie, Notiz. Liefert den Eintrag für den Stand."""
    quelle = g.get("orig") or g.get("edit")
    text, _ = diktat.datei_umwandeln(kern, quelle, melden, threading.Event())
    dauer = round(len(diktat.lese_ton(quelle)) / 16000 / 60, 1)
    if len(text.split()) < 4:
        a = {"titel": "Kurzer Test", "zusammenfassung": "Fast keine Sprache.", "art": "Test", "themen": ["Sonstiges"],
             "stichworte": [], "aufgaben": []}
    else:
        a = analysieren(text, kern.e)
    e = {"schluessel": schluessel, "zeit": g["zeit"].isoformat(), "tx": g["tx"], "quelle": quelle, "dauer_min": dauer,
         "text": text or "(keine Sprache erkannt)", **a}
    e["notiz"] = dateiname(e)
    ton_rel = f"Ton/{schluessel}.opus"
    if opus_kopie(quelle, wurzel / ton_rel):
        e["ton"] = ton_rel if not tresor_wurzel(wurzel) else rel(wurzel, wurzel / ton_rel)
    notiz_schreiben(wurzel / "Aufnahmen" / (e["notiz"] + ".md"), e)
    e.pop("text")                                       # der Text steht in der Notiz, nicht im Stand
    return e


ARBEIT = threading.Lock()      # Beobachter und Stapel bearbeiten nie gleichzeitig


def runde(kern, ordner: str, ziel: str, melden=lambda a, w: None, nur=None, warten=3.0, abbruch=None) -> int:
    """Alle neuen Aufnahmen bearbeiten. nur: Menge von Schlüsseln (Auswahl im Stapel)."""
    with ARBEIT:
        return _runde(kern, ordner, ziel, melden, nur, warten, abbruch)


def _runde(kern, ordner, ziel, melden, nur, warten, abbruch) -> int:
    wurzel = Path(ziel)
    stand = lade_stand()
    neu = [(k, g) for k, g in sorted(aufnahmen(ordner).items(), key=lambda x: x[1]["zeit"])
           if k not in stand["fertig"] and k not in stand["ausgelassen"] and (nur is None or k in nur)]
    fertig = 0
    for i, (k, g) in enumerate(neu, 1):
        if abbruch is not None and abbruch.is_set():
            break
        quelle = g.get("orig") or g.get("edit")
        if not ist_fertig_kopiert(quelle, warten):
            continue
        melden("aufnahmen", (f"Aufnahme {i} von {len(neu)}: {g['zeit']:%d.%m. %H:%M} …", True))
        try:
            eintrag = bearbeiten(kern, k, g, wurzel)
            stand = lade_stand()               # frisch lesen: Auslassen/Freigeben können dazwischen kommen
            stand["fertig"][k] = eintrag
            speichere_stand(stand)
            fertig += 1
            melden("aufnahme_fertig", k)
        except Exception as fehler:
            melden("aufnahmen", (f"Fehler bei {k}: {fehler}"[:160], False))
    if fertig or not (wurzel / "Sprachaufnahmen.md").exists():
        uebersichten_schreiben(wurzel, lade_stand())
    melden("aufnahmen", (f"{fertig} neue Aufnahme{'n' if fertig != 1 else ''} · {time.strftime('%H:%M')}", False))
    return fertig


class Beobachter:
    """Schaut alle zwei Minuten in den Recorder-Ordner, solange eingeschaltet."""

    def __init__(self, kern, melden):
        self.kern, self.melden = kern, melden
        self.jetzt = threading.Event()
        self.sperre = threading.Lock()
        threading.Thread(target=self._schleife, daemon=True).start()

    def pruefen(self):
        self.jetzt.set()

    def _schleife(self):
        time.sleep(15)
        while True:
            e = self.kern.e
            if (e.get("aufnahmen_aktiv") or self.jetzt.is_set()) and e.get("aufnahmen_ordner") and e.get("aufnahmen_ziel"):
                self.jetzt.clear()
                if self.sperre.acquire(blocking=False):
                    try:
                        while self.kern.modell is None:
                            time.sleep(1)
                        runde(self.kern, e["aufnahmen_ordner"], e["aufnahmen_ziel"], self.melden)
                    except Exception as fehler:
                        self.melden("aufnahmen", (f"Fehler: {fehler}"[:160], False))
                    finally:
                        self.sperre.release()
            self.jetzt.wait(120)
