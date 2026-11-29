"""Diktat – Fenster mit Status, Einstellungen, Begriffen und Verlauf.

Starten: Doppelklick auf „Diktat starten.bat“ (oder pythonw oberflaeche.py).
Jede Änderung gilt sofort und wird in einstellungen.json gespeichert.
"""

import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import ttk

from tkinter import filedialog

import keyboard
import pyperclip

import diktat
import midi

try:                                    # Dateien ins Fenster ziehen
    from tkinterdnd2 import DND_FILES, TkinterDnD
except Exception:                       # ohne geht es auch, dann nur „Datei wählen …“
    TkinterDnD = None

HALTETASTEN = {"Strg": "ctrl", "Alt": "alt", "Umschalt": "shift", "Win": "windows"}
MODELLE = {
    "Automatisch (empfohlen)": "auto",
    "Genau (large-v3-turbo, mit Grafikkarte schnell)": "large-v3-turbo",
    "Leicht, weniger genau (small)": "small",
}
SPRACHEN = {"Deutsch": "de", "Englisch": "en", "Automatisch erkennen": ""}
STANDARD_MIKRO = "Windows-Standard"
MIDI_AUS = "Aus"
FARBEN = {"bereit": "#2e9d5b", "aufnahme": "#d93a3a", "erkennt": "#e0a020",
          "laedt": "#8a8a8a", "pause": "#8a8a8a", "fehler": "#d93a3a"}


def schluessel(d: dict, wert):
    return next((k for k, v in d.items() if v == wert), next(iter(d)))


class Fenster:
    def __init__(self):
        self.nachrichten: queue.Queue = queue.Queue()
        self.kern = diktat.Diktat(lambda art, wert: self.nachrichten.put((art, wert)))
        e = self.kern.e

        self.root = root = TkinterDnD.Tk() if TkinterDnD else tk.Tk()
        root.title(f"Diktat {diktat.VERSION}")
        root.geometry("640x700")
        root.minsize(600, 620)
        symbol = diktat.RESSOURCEN / "diktat.ico"
        if symbol.exists():
            root.iconbitmap(str(symbol))
        stil = ttk.Style()
        stil.configure("Klein.TLabel", foreground="#666")
        stil.configure("Status.TLabel", font=("Segoe UI", 11, "bold"))

        # --- Kopf: Status, Pegel, An/Aus ---
        kopf = ttk.Frame(root, padding=(12, 10, 12, 4))
        kopf.pack(fill="x")
        self.punkt = tk.Canvas(kopf, width=14, height=14, highlightthickness=0)
        self.punkt.grid(row=0, column=0, padx=(0, 8))
        self.kreis = self.punkt.create_oval(2, 2, 13, 13, fill=FARBEN["laedt"], outline="")
        self.status = ttk.Label(kopf, text="Starte …", style="Status.TLabel")
        self.status.grid(row=0, column=1, sticky="w")
        self.aktiv = tk.BooleanVar(value=e["aktiv"])
        ttk.Checkbutton(kopf, text="Diktat an", variable=self.aktiv,
                        command=self.uebernehmen).grid(row=0, column=2, sticky="e")
        kopf.columnconfigure(1, weight=1)

        self.hinweis = ttk.Label(kopf, style="Klein.TLabel")
        self.hinweis.grid(row=1, column=1, columnspan=2, sticky="w")
        ttk.Label(kopf, text="Pegel", style="Klein.TLabel").grid(row=2, column=0, columnspan=2,
                                                                  sticky="w", pady=(6, 0))
        self.pegel = ttk.Progressbar(kopf, maximum=100)
        self.pegel.grid(row=3, column=0, columnspan=3, sticky="ew")
        # Fortschritt für Downloads (nur sichtbar, solange einer läuft)
        self.fortschritt_text = ttk.Label(kopf, style="Klein.TLabel")
        self.fortschritt = ttk.Progressbar(kopf, maximum=100)
        self._fortschritt_zeile = 4

        reiter = ttk.Notebook(root)
        reiter.pack(fill="both", expand=True, padx=12, pady=(8, 12))

        # --- Reiter Einstellungen ---
        ein = ttk.Frame(reiter, padding=12)
        reiter.add(ein, text="Einstellungen")
        ein.columnconfigure(1, weight=1)
        ein.columnconfigure(0, minsize=140)

        z = 0                                     # laufende Zeile im Raster
        ttk.Label(ein, text="Haltetaste").grid(row=z, column=0, sticky="w", pady=4)
        self.haltetaste = tk.StringVar(value=schluessel(HALTETASTEN, e["haltetaste"]))
        cb = ttk.Combobox(ein, textvariable=self.haltetaste, values=list(HALTETASTEN),
                          state="readonly", width=9)
        cb.grid(row=z, column=1, sticky="w")
        cb.bind("<<ComboboxSelected>>", lambda _: self.uebernehmen())
        # Drei Tasten, jeweils zusammen mit der Haltetaste
        self.tasten = {"taste": e["taste"], "taste_glatt": e.get("taste_glatt", ""),
                       "taste_zurueck": e.get("taste_zurueck", "")}
        self.tasten_knoepfe = {}
        for feld, text in (("taste", "Diktieren"), ("taste_glatt", "Diktieren + überarbeiten"),
                           ("taste_zurueck", "Letztes Diktat zurück")):
            z += 1
            ttk.Label(ein, text=text).grid(row=z, column=0, sticky="w", pady=2)
            k = ttk.Button(ein, width=12, command=lambda f=feld: self.taste_aufnehmen(f))
            k.grid(row=z, column=1, sticky="w")
            self.tasten_knoepfe[feld] = k
        self.tasten_beschriften()

        z += 1
        ttk.Label(ein, text="Mikrofon").grid(row=z, column=0, sticky="w", pady=(10, 4))
        self.mikro = tk.StringVar(value=e["mikrofon"] or STANDARD_MIKRO)
        self.mikro_box = ttk.Combobox(ein, textvariable=self.mikro, state="readonly",
                                      values=[STANDARD_MIKRO, *diktat.mikrofone()])
        self.mikro_box.grid(row=z, column=1, sticky="ew", pady=(10, 4))
        self.mikro_box.bind("<<ComboboxSelected>>", lambda _: self.uebernehmen())

        z += 1
        ttk.Label(ein, text="Modell").grid(row=z, column=0, sticky="w", pady=4)
        self.modell = tk.StringVar(value=schluessel(MODELLE, e["modell"]))
        cb = ttk.Combobox(ein, textvariable=self.modell, values=list(MODELLE), state="readonly")
        cb.grid(row=z, column=1, sticky="ew")
        cb.bind("<<ComboboxSelected>>", lambda _: self.uebernehmen())

        z += 1
        ttk.Label(ein, text="Sprache").grid(row=z, column=0, sticky="w", pady=4)
        self.sprache = tk.StringVar(value=schluessel(SPRACHEN, e["sprache"]))
        cb = ttk.Combobox(ein, textvariable=self.sprache, values=list(SPRACHEN), state="readonly")
        cb.grid(row=z, column=1, sticky="ew")
        cb.bind("<<ComboboxSelected>>", lambda _: self.uebernehmen())

        z += 1
        ttk.Label(ein, text="Lokale KI").grid(row=z, column=0, sticky="w", pady=4)
        ki = ttk.Frame(ein)
        ki.grid(row=z, column=1, sticky="ew")
        self.ki_modell = tk.StringVar(value=e.get("ki_modell") or "")
        self.ki_box = ttk.Combobox(ki, textvariable=self.ki_modell, state="readonly", width=24)
        self.ki_box.pack(side="left")
        self.ki_box.bind("<<ComboboxSelected>>", lambda _: self.uebernehmen())
        self.ki_text = ttk.Label(ki, style="Klein.TLabel")
        self.ki_text.pack(side="left", padx=(8, 0))
        self.ki_pruefen()

        # Optionale private Erweiterung putrack.py (Sprachmemos aus einer eigenen App abholen).
        # Sie ist nicht Teil des öffentlichen Codes; fehlt die Datei, gibt es diese Zeile einfach nicht.
        try:
            import putrack
        except ImportError:
            putrack = None
        self.abholer = None
        self.putrack_an = tk.BooleanVar(value=bool(e.get("putrack_aktiv")))
        self._putrack_vorher = self.putrack_an.get()
        if putrack and (not diktat.GEPACKT or e.get("putrack_schluessel")):
            z += 1
            ttk.Label(ein, text="PuTrack").grid(row=z, column=0, sticky="w", pady=4)
            pt = ttk.Frame(ein)
            pt.grid(row=z, column=1, sticky="ew")
            ttk.Checkbutton(pt, text="Sprachmemos mitschreiben", variable=self.putrack_an,
                            command=self.uebernehmen).pack(side="left")
            ttk.Button(pt, text="Jetzt prüfen", command=lambda: self.abholer.pruefen()).pack(
                side="left", padx=(8, 0))
            z += 1
            self.putrack_text = ttk.Label(ein, style="Klein.TLabel", wraplength=330)
            self.putrack_text.grid(row=z, column=1, sticky="w")
            pt_datei = e.get("putrack_schluessel") or ""
            self.putrack_text.config(
                text=("aus" if not self.putrack_an.get() else "an, erste Runde nach dem Start …")
                if os.path.isfile(pt_datei) else
                f"Schlüsseldatei fehlt ({pt_datei or 'putrack_schluessel in einstellungen.json'})")
            self.abholer = putrack.Abholer(self.kern, lambda a, w: self.nachrichten.put((a, w)))

        # Recorder-Aufnahmen → Obsidian (nur, wenn ein Eingangsordner eingetragen ist)
        self.beobachter = None
        self.aufnahmen_an = tk.BooleanVar(value=bool(e.get("aufnahmen_aktiv")))
        if e.get("aufnahmen_ordner"):
            import aufnahmen
            z += 1
            ttk.Label(ein, text="Recorder").grid(row=z, column=0, sticky="w", pady=4)
            rf = ttk.Frame(ein)
            rf.grid(row=z, column=1, sticky="ew")
            ttk.Checkbutton(rf, text="Aufnahmen auswerten (Obsidian)", variable=self.aufnahmen_an,
                            command=self.uebernehmen).pack(side="left")
            ttk.Button(rf, text="Jetzt prüfen", command=lambda: self.beobachter.pruefen()).pack(
                side="left", padx=(8, 0))
            z += 1
            self.aufnahmen_text = ttk.Label(ein, style="Klein.TLabel", wraplength=330,
                                            text="an" if self.aufnahmen_an.get() else "aus")
            self.aufnahmen_text.grid(row=z, column=1, sticky="w")
            self.beobachter = aufnahmen.Beobachter(self.kern, lambda a, w: self.nachrichten.put((a, w)))

        self.toene = tk.BooleanVar(value=e["toene"])
        self.leerzeichen = tk.BooleanVar(value=e["leerzeichen"])
        self.einfuegen = tk.BooleanVar(value=e["einfuegen"])
        for i, (var, text) in enumerate([
            (self.toene, "Ton bei Start und Ende"),
            (self.leerzeichen, "Leerzeichen nach jedem Diktat"),
            (self.einfuegen, "Direkt einfügen (aus: nur in die Zwischenablage)"),
        ]):
            z += 1
            ttk.Checkbutton(ein, text=text, variable=var, command=self.uebernehmen).grid(
                row=z, column=0, columnspan=2, sticky="w", pady=(8 if i == 0 else 2, 0))

        z += 1
        ttk.Label(ein, text="Grafikkarte").grid(row=z, column=0, sticky="w", pady=(10, 0))
        gk = ttk.Frame(ein)
        gk.grid(row=z, column=1, sticky="w", pady=(10, 0))
        self.gk_text = ttk.Label(gk)
        self.gk_text.pack(side="left")
        self.gk_knopf = ttk.Button(gk, text="Aktivieren (lädt einmalig ca. 2,8 GB)",
                                   command=self.grafikkarte_aktivieren)
        self.grafik_anzeigen()

        z += 1
        ttk.Label(ein, text="Sprachbefehle: „neue Zeile“, „neuer Absatz“",
                  style="Klein.TLabel").grid(row=z, column=0, columnspan=2, sticky="w", pady=(10, 0))
        z += 1
        fuss = ttk.Frame(ein)
        fuss.grid(row=z, column=0, columnspan=2, sticky="ew", pady=(4, 0))
        ttk.Label(fuss, text=f"Version {diktat.VERSION} · läuft komplett auf diesem Rechner",
                  style="Klein.TLabel").pack(side="left")
        ttk.Button(fuss, text="Datenordner öffnen",
                   command=lambda: os.startfile(diktat.DATEN)).pack(side="right")

        # --- Reiter MIDI ---
        mi = ttk.Frame(reiter, padding=12)
        reiter.add(mi, text="MIDI")
        mi.columnconfigure(1, weight=1)
        mi.columnconfigure(0, minsize=170)
        ttk.Label(mi, text="Ein Pad oder eine Taste einer MIDI-Tastatur halten statt Strg+Ä. "
                           "Gerät wählen, dann bei einer Aktion auf das Feld klicken und das Pad drücken.",
                  style="Klein.TLabel", wraplength=560).grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Label(mi, text="Gerät").grid(row=1, column=0, sticky="w", pady=(10, 4))
        self.midi_geraet = tk.StringVar(value=e.get("midi_geraet") or MIDI_AUS)
        self.midi_box = ttk.Combobox(mi, textvariable=self.midi_geraet, state="readonly")
        self.midi_box.grid(row=1, column=1, sticky="ew", pady=(10, 4))
        self.midi_box.bind("<<ComboboxSelected>>", lambda _: self.uebernehmen())
        ttk.Button(mi, text="Neu suchen", command=self.midi_suchen).grid(row=1, column=2, padx=(6, 0),
                                                                        pady=(10, 4))
        self.midi_status = ttk.Label(mi, style="Klein.TLabel")
        self.midi_status.grid(row=2, column=1, columnspan=2, sticky="w")
        self.midi_signale = {f: e.get(f, "") for f in ("midi_diktieren", "midi_glatt", "midi_zurueck")}
        self.midi_knoepfe = {}
        for i, (feld, text) in enumerate((("midi_diktieren", "Diktieren (halten)"),
                                          ("midi_glatt", "Diktieren + überarbeiten (halten)"),
                                          ("midi_zurueck", "Letztes Diktat zurück (drücken)"))):
            ttk.Label(mi, text=text).grid(row=3 + i, column=0, sticky="w", pady=4)
            k = ttk.Button(mi, width=26, command=lambda f=feld: self.midi_lernen(f))
            k.grid(row=3 + i, column=1, sticky="w")
            ttk.Button(mi, text="Entfernen", command=lambda f=feld: self.midi_setzen(f, "")).grid(
                row=3 + i, column=2, padx=(6, 0))
            self.midi_knoepfe[feld] = k
        self.midi_suchen(still=True)
        self.midi_beschriften()

        # --- Reiter Audiodatei ---
        self.reiter = reiter
        aud = ttk.Frame(reiter, padding=12)
        reiter.add(aud, text="Audiodatei")
        self.reiter_audio = aud
        oben = ttk.Frame(aud)
        oben.pack(fill="x")
        ttk.Button(oben, text="Datei wählen …", command=self.datei_waehlen).pack(side="left")
        self.datei_name = ttk.Label(oben, style="Klein.TLabel",
                                    text="oder Datei ins Fenster ziehen" if TkinterDnD else "")
        self.datei_name.pack(side="left", padx=(10, 0))
        rahmen = ttk.Frame(aud)
        rahmen.pack(fill="both", expand=True, pady=(8, 0))
        self.datei_text = tk.Text(rahmen, wrap="word", font=("Segoe UI", 10), undo=True, height=8)
        leiste = ttk.Scrollbar(rahmen, command=self.datei_text.yview)
        self.datei_text.config(yscrollcommand=leiste.set)
        leiste.pack(side="right", fill="y")
        self.datei_text.pack(side="left", fill="both", expand=True)
        unten = ttk.Frame(aud)
        unten.pack(fill="x", pady=(8, 0))
        self.abbruch_knopf = ttk.Button(unten, text="Abbrechen", command=self.datei_abbrechen)
        ttk.Button(unten, text="Kopieren", command=self.datei_kopieren).pack(side="left")
        ttk.Button(unten, text="Als Text speichern", command=self.datei_speichern).pack(
            side="left", padx=(6, 0))
        ttk.Button(unten, text="Untertitel speichern", command=self.untertitel_speichern).pack(
            side="left", padx=(6, 0))
        ttk.Button(unten, text="Überarbeiten", command=self.datei_glaetten).pack(
            side="left", padx=(6, 0))
        self.studio_knopf = ttk.Button(unten, text="Ans Studio senden", command=self.ans_studio)
        if e.get("studio_adresse"):
            self.studio_knopf.pack(side="right")
        self.datei_pfad = None
        self.datei_woerter = []
        self.datei_abbruch = threading.Event()
        self.datei_laeuft = False
        if TkinterDnD:
            root.drop_target_register(DND_FILES)
            root.dnd_bind("<<Drop>>", self.datei_fallen)

        # --- Reiter Begriffe ---
        beg = ttk.Frame(reiter, padding=12)
        reiter.add(beg, text="Begriffe")
        # Zwei Listen: Begriffe (Hinweis an Whisper) und Ersetzungen (falsch => richtig, immer)
        self.listen = {}
        self._speicher_timer = None
        for datei, titel, erklaerung in (
                (diktat.BEGRIFFE, "Begriffe",
                 "Namen und Fachwörter, eins pro Zeile. Hilft bei der Schreibweise."),
                (diktat.ERSETZUNGEN, "Ersetzungen",
                 "Was trotzdem falsch kommt, eine Zeile je Fall:  falsch => richtig  "
                 "(ganze Wörter, Groß/Klein egal; gilt auch für Dateien und Untertitel)")):
            ttk.Label(beg, text=titel, font=("Segoe UI", 10, "bold")).pack(
                anchor="w", pady=(0 if titel == "Begriffe" else 10, 0))
            ttk.Label(beg, text=erklaerung, style="Klein.TLabel", wraplength=470).pack(anchor="w")
            feld = tk.Text(beg, height=6, font=("Segoe UI", 10), undo=True)
            feld.pack(fill="both", expand=True, pady=(4, 0))
            if datei.exists():
                feld.insert("1.0", datei.read_text(encoding="utf-8"))
            feld.edit_modified(False)
            feld.bind("<<Modified>>", lambda ev, d=datei: self.begriffe_geaendert(ev, d))
            self.listen[datei] = feld
        self.begriffe_hinweis = ttk.Label(beg, text="Wird automatisch gespeichert.",
                                          style="Klein.TLabel")
        self.begriffe_hinweis.pack(anchor="w", pady=(4, 0))

        # --- Reiter Verlauf ---
        ver = ttk.Frame(reiter, padding=12)
        reiter.add(ver, text="Verlauf")
        ttk.Label(ver, text="Doppelklick kopiert den Text in die Zwischenablage.",
                  style="Klein.TLabel").pack(anchor="w")
        self.verlauf = tk.Listbox(ver, font=("Segoe UI", 10), activestyle="none")
        self.verlauf.pack(fill="both", expand=True, pady=(6, 0))
        self.verlauf.bind("<Double-Button-1>", self.verlauf_kopieren)
        self.verlauf_texte: list[str] = []

        root.protocol("WM_DELETE_WINDOW", self.schliessen)
        # Reiter „Alle Dateien“ (Stapel) direkt nach „Audiodatei“
        import stapel
        self.stapel = stapel.Stapel(self, reiter)
        reiter.insert(reiter.index(self.reiter_audio) + 1, self.stapel.rahmen)

        self.kern.starten()
        # Datei auf Diktat.exe gezogen oder „Öffnen mit → Diktat“
        if len(sys.argv) > 1 and os.path.isfile(sys.argv[1]):
            root.after(300, lambda: self.datei_starten(sys.argv[1]))
        root.after(100, self.nachrichten_lesen)
        root.after(80, self.pegel_zeigen)

    # --- Einstellungen ---
    def uebernehmen(self):
        mikro = self.mikro.get()
        self.kern.anwenden({
            "haltetaste": HALTETASTEN[self.haltetaste.get()],
            **self.tasten,
            "ki_modell": self.ki_modell.get(),
            "putrack_aktiv": self.putrack_an.get(),
            "aufnahmen_aktiv": self.aufnahmen_an.get(),
            "midi_geraet": "" if self.midi_geraet.get() == MIDI_AUS else self.midi_geraet.get(),
            **self.midi_signale,
            "mikrofon": "" if mikro == STANDARD_MIKRO else mikro,
            "modell": MODELLE[self.modell.get()],
            "sprache": SPRACHEN[self.sprache.get()],
            "toene": self.toene.get(),
            "leerzeichen": self.leerzeichen.get(),
            "einfuegen": self.einfuegen.get(),
            "aktiv": self.aktiv.get(),
        })
        self.kombi_hinweis()
        if self.abholer and self.putrack_an.get() != self._putrack_vorher:
            self._putrack_vorher = self.putrack_an.get()
            if self._putrack_vorher:
                self.putrack_text.config(text="an, prüfe …")
                self.abholer.pruefen()
            else:
                self.putrack_text.config(text="aus")

    def kombi_hinweis(self):
        h, t = self.haltetaste.get(), self.tasten
        text = f"{h} + {t['taste'].upper()} halten, sprechen, loslassen"
        if t.get("taste_glatt"):
            text += f" · + {t['taste_glatt'].upper()}: überarbeitet"
        if t.get("taste_zurueck"):
            text += f" · + {t['taste_zurueck'].upper()}: zurück"
        self.hinweis.config(text=text)

    def tasten_beschriften(self):
        for feld, k in self.tasten_knoepfe.items():
            k.config(text=(self.tasten[feld] or "–").upper())

    def ki_pruefen(self):
        """Welche Modelle hat Ollama? Läuft im Hintergrund, damit das Fenster nicht hängt."""
        def lauf():
            self.nachrichten.put(("ki_modelle", diktat.ki_modelle(self.kern.e["ki_adresse"])))
        threading.Thread(target=lauf, daemon=True).start()

    def taste_aufnehmen(self, feld):
        self.tasten_feld = feld
        self.tasten_knoepfe[feld].config(text="Taste drücken …")
        self.root.bind("<KeyPress>", self.taste_gedrueckt)
        self.root.focus_force()

    def taste_gedrueckt(self, ev):
        if ev.keysym == "Escape":
            neu = None
        elif ev.keysym in ("BackSpace", "Delete") and self.tasten_feld != "taste":
            neu = ""                                 # Zusatztaste abschalten
        elif ev.char and len(ev.char) == 1 and ev.char.isprintable() and not ev.char.isspace():
            neu = ev.char.lower()
        elif ev.keysym.startswith("F") and ev.keysym[1:].isdigit():
            neu = ev.keysym.lower()
        else:
            return                                   # Strg/Alt allein usw. ignorieren
        self.root.unbind("<KeyPress>")
        andere = [v for f, v in self.tasten.items() if f != self.tasten_feld]
        if neu == "":
            self.tasten[self.tasten_feld] = ""
        elif neu and neu not in andere:
            try:
                keyboard.key_to_scan_codes(neu)
                self.tasten[self.tasten_feld] = neu
            except ValueError:
                pass
        self.tasten_beschriften()
        self.uebernehmen()
        return "break"

    # --- MIDI ---
    def midi_suchen(self, still=False):
        namen = midi.geraete()
        self.midi_box.config(values=[MIDI_AUS, *namen])
        if not still:
            self.kern.midi_oeffnen()
            if not namen:
                self.midi_status.config(text="Kein MIDI-Gerät gefunden. Anschließen, dann „Neu suchen“.")

    def midi_beschriften(self):
        for feld, k in self.midi_knoepfe.items():
            k.config(text=midi.lesbar(self.midi_signale[feld]))

    def midi_lernen(self, feld):
        if self.midi_geraet.get() == MIDI_AUS:
            self.midi_status.config(text="Erst oben ein Gerät wählen.")
            return
        self.midi_knoepfe[feld].config(text="Pad drücken …")
        self.kern.midi_lernen(lambda signal: self.nachrichten.put(("midi_gelernt", (feld, signal))))

    def midi_setzen(self, feld, signal):
        # Ein Signal gehört nur zu einer Aktion
        for f in self.midi_signale:
            if signal and self.midi_signale[f] == signal:
                self.midi_signale[f] = ""
        self.midi_signale[feld] = signal
        self.midi_beschriften()
        self.uebernehmen()

    # --- Grafikkarte ---
    def grafik_anzeigen(self):
        zustand = diktat.grafikkarte()
        if zustand == "aktiv":
            self.gk_text.config(text="NVIDIA, aktiv")
            self.gk_knopf.pack_forget()
        elif zustand == "nachladbar":
            self.gk_text.config(text="NVIDIA gefunden  ")
            self.gk_knopf.pack(side="left")
        else:
            self.gk_text.config(text="keine NVIDIA-Karte – läuft auf dem Prozessor")
            self.gk_knopf.pack_forget()

    def grafikkarte_aktivieren(self):
        self.gk_knopf.config(state="disabled")

        def lauf():
            try:
                diktat.cuda_nachladen(lambda a, w: self.nachrichten.put((a, w)))
                self.nachrichten.put(("neustart", None))
            except Exception as fehler:
                self.nachrichten.put(("fehler", f"Grafikkarte: Download fehlgeschlagen ({fehler})"))
                self.nachrichten.put(("gk_knopf", None))
        threading.Thread(target=lauf, daemon=True).start()

    def neu_starten(self):
        self.kern.beenden()
        if diktat.GEPACKT:
            subprocess.Popen([sys.executable])
        else:
            subprocess.Popen([sys.executable, os.path.abspath(__file__)])
        self.root.destroy()

    # --- Audiodatei ---
    def datei_waehlen(self):
        pfad = filedialog.askopenfilename(
            title="Audiodatei wählen",
            filetypes=[("Ton und Video", " ".join("*" + x for x in diktat.AUDIO_ENDUNGEN)),
                       ("Alle Dateien", "*.*")])
        if pfad:
            self.datei_starten(pfad)

    def datei_fallen(self, ev):
        pfade = self.root.tk.splitlist(ev.data)
        if pfade:
            self.datei_starten(pfade[0])

    def datei_starten(self, pfad):
        if self.datei_laeuft:
            self.hinweis.config(text="Es wird schon eine Datei umgewandelt.")
            return
        if not pfad.lower().endswith(diktat.AUDIO_ENDUNGEN):
            self.hinweis.config(text="Das geht mit Ton- und Videodateien (WAV, MP3, M4A, WebM …).")
            self.root.after(3000, self.kombi_hinweis)
            return
        if self.datei_text.get("1.0", "end-1c").strip():
            from tkinter import messagebox
            if not messagebox.askyesno("Diktat", "Im Feld steht schon Text. Ersetzen?"):
                return
        self.reiter.select(self.reiter_audio)
        self.datei_pfad = pfad
        self.datei_name.config(text=os.path.basename(pfad))
        self.datei_text.delete("1.0", "end")
        self.datei_abbruch.clear()
        self.datei_laeuft = True
        self.abbruch_knopf.pack(side="left", padx=(0, 6), before=self.abbruch_knopf.master.winfo_children()[1])
        post = lambda a, w: self.nachrichten.put((a, w))  # noqa: E731

        def lauf():
            try:
                text, woerter = diktat.datei_umwandeln(self.kern, pfad, post, self.datei_abbruch)
                self.datei_woerter = woerter
                post("datei_fertig", text)
            except Exception as fehler:
                post("fortschritt", ("", 100))
                post("datei_fertig", None)
                post("fehler", f"Datei ließ sich nicht umwandeln: {fehler}")
        threading.Thread(target=lauf, daemon=True).start()

    def datei_abbrechen(self):
        self.datei_abbruch.set()

    def datei_kopieren(self):
        pyperclip.copy(self.datei_text.get("1.0", "end-1c").strip())
        self.hinweis.config(text="Text kopiert.")
        self.root.after(1500, self.kombi_hinweis)

    def datei_speichern(self):
        text = self.datei_text.get("1.0", "end-1c").strip()
        if not text:
            return
        vorschlag = (os.path.splitext(os.path.basename(self.datei_pfad))[0] + ".txt"
                     if self.datei_pfad else "Mitschrift.txt")
        ziel = filedialog.asksaveasfilename(
            title="Als Text speichern", defaultextension=".txt", initialfile=vorschlag,
            initialdir=os.path.dirname(self.datei_pfad) if self.datei_pfad else None,
            filetypes=[("Text", "*.txt")])
        if ziel:
            with open(ziel, "w", encoding="utf-8") as f:
                f.write(text + "\n")
            self.hinweis.config(text=f"Gespeichert: {os.path.basename(ziel)}")
            self.root.after(2500, self.kombi_hinweis)

    def untertitel_speichern(self):
        if not self.datei_woerter or self.datei_laeuft:
            self.hinweis.config(text="Erst eine Datei umwandeln, dann Untertitel speichern.")
            self.root.after(2500, self.kombi_hinweis)
            return
        stamm = os.path.splitext(os.path.basename(self.datei_pfad))[0]
        ziel = filedialog.asksaveasfilename(
            title="Untertitel speichern", defaultextension=".srt", initialfile=stamm + ".srt",
            initialdir=os.path.dirname(self.datei_pfad),
            filetypes=[("SubRip (YouTube, Schnittprogramme)", "*.srt"), ("WebVTT (Web)", "*.vtt")])
        if not ziel:
            return
        art = "vtt" if ziel.lower().endswith(".vtt") else "srt"
        with open(ziel, "w", encoding="utf-8") as f:
            f.write(diktat.untertitel(self.datei_woerter, art))
        self.hinweis.config(text=f"Untertitel gespeichert: {os.path.basename(ziel)} "
                                 "(aus der Erkennung; Änderungen im Feld fließen nicht ein)")
        self.root.after(5000, self.kombi_hinweis)

    def datei_glaetten(self):
        """Text im Feld mit der lokalen KI überarbeiten, Absatz für Absatz."""
        text = self.datei_text.get("1.0", "end-1c").strip()
        if not text or self.datei_laeuft:
            return
        self.datei_laeuft = True
        post = lambda a, w: self.nachrichten.put((a, w))  # noqa: E731

        def lauf():
            absaetze = [a for a in text.split("\n\n")]
            fertig = []
            try:
                for i, a in enumerate(absaetze, 1):
                    post("fortschritt", (f"Überarbeite Absatz {i} von {len(absaetze)} …",
                                         100 * (i - 1) / len(absaetze)))
                    fertig.append(diktat.glaetten(a, self.kern.e, timeout=180) if a.strip() else a)
                post("fortschritt", ("", 100))
                post("datei_fertig", "\n\n".join(fertig))
            except Exception as fehler:
                post("fortschritt", ("", 100))
                post("datei_fertig", None)
                post("fehler", f"Überarbeiten ging nicht: {fehler}")
        threading.Thread(target=lauf, daemon=True).start()

    def ans_studio(self):
        text = self.datei_text.get("1.0", "end-1c").strip()
        if not self.datei_pfad or not text or self.datei_laeuft:
            self.hinweis.config(text="Erst eine Datei umwandeln, dann ans Studio senden.")
            self.root.after(2500, self.kombi_hinweis)
            return
        adresse = self.kern.e.get("studio_adresse", "")
        self.studio_knopf.config(state="disabled")
        self.hinweis.config(text="Sende ans Studio …")
        post = lambda a, w: self.nachrichten.put((a, w))  # noqa: E731

        def lauf():
            try:
                if not diktat.studio_laeuft(adresse):
                    raise RuntimeError("Das Studio läuft nicht. Bitte „Lagebild Studio.bat“ starten.")
                post("studio_offen", diktat.studio_senden(adresse, self.datei_pfad, text))
            except Exception as fehler:
                post("fehler", f"Studio: {fehler}")
            post("studio_knopf", None)
        threading.Thread(target=lauf, daemon=True).start()

    # --- Begriffe ---
    def begriffe_geaendert(self, _, datei):
        feld = self.listen[datei]
        if not feld.edit_modified():
            return
        feld.edit_modified(False)
        self.begriffe_hinweis.config(text="…")
        if self._speicher_timer:
            self.root.after_cancel(self._speicher_timer)
        self._speicher_timer = self.root.after(600, self.begriffe_speichern)

    def begriffe_speichern(self):
        for datei, feld in self.listen.items():
            text = feld.get("1.0", "end-1c")
            datei.write_text(text.rstrip("\n") + "\n", encoding="utf-8")
        self.begriffe_hinweis.config(text="Gespeichert.")

    # --- Verlauf ---
    def verlauf_kopieren(self, _):
        auswahl = self.verlauf.curselection()
        if auswahl:
            pyperclip.copy(self.verlauf_texte[auswahl[0]])
            self.hinweis.config(text="Kopiert.")
            self.root.after(1500, self.kombi_hinweis)

    # --- Meldungen vom Kern ---
    def nachrichten_lesen(self):
        while not self.nachrichten.empty():
            art, wert = self.nachrichten.get()
            if art == "status":
                zustand, text = wert
                self.punkt.itemconfig(self.kreis, fill=FARBEN.get(zustand, "#8a8a8a"))
                self.status.config(text=text)
            elif art == "text":
                text, dauer = wert
                self.verlauf_texte.insert(0, text)
                self.verlauf.insert(0, f"{text.replace(chr(10), ' ⏎ ')}   ({dauer:.1f} s)")
                if len(self.verlauf_texte) > 100:
                    self.verlauf_texte.pop()
                    self.verlauf.delete("end")
            elif art == "fortschritt":
                text, prozent = wert
                if not text:
                    self.fortschritt_text.grid_remove()
                    self.fortschritt.grid_remove()
                else:
                    z = self._fortschritt_zeile
                    self.fortschritt_text.config(text=text)
                    self.fortschritt_text.grid(row=z, column=0, columnspan=3, sticky="w",
                                               pady=(6, 0))
                    self.fortschritt.grid(row=z + 1, column=0, columnspan=3, sticky="ew")
                    if prozent is None:
                        self.fortschritt.config(mode="indeterminate")
                        self.fortschritt.start(15)
                    else:
                        self.fortschritt.stop()
                        self.fortschritt.config(mode="determinate", value=prozent)
            elif art == "aufnahmen":
                text, laeuft = wert
                if hasattr(self, "aufnahmen_text"):
                    self.aufnahmen_text.config(text=text)
                if laeuft:
                    self.punkt.itemconfig(self.kreis, fill=FARBEN["erkennt"])
                    self.status.config(text="Recorder: " + text)
                else:
                    self.kern._status_bereit()
            elif art == "putrack":
                text, laeuft = wert
                if hasattr(self, "putrack_text"):
                    self.putrack_text.config(text=text)
                if laeuft:
                    self.punkt.itemconfig(self.kreis, fill=FARBEN["erkennt"])
                    self.status.config(text="PuTrack: " + text)
                else:
                    self.kern._status_bereit()
            elif art == "midi":
                self.midi_status.config(text=wert)
            elif art == "midi_gelernt":
                self.midi_setzen(*wert)
            elif art == "ki_modelle":
                namen = wert
                self.ki_box.config(values=namen)
                if namen and self.ki_modell.get() not in namen:
                    self.ki_modell.set(namen[0])
                    self.uebernehmen()
                self.ki_text.config(text="bereit (Ollama)" if namen else
                                    "nicht gefunden – „überarbeiten“ fügt den Rohtext ein")
            elif art == "teil":
                self.datei_text.insert("end", wert)
                self.datei_text.see("end")
            elif art == "datei_fertig":
                self.datei_laeuft = False
                self.abbruch_knopf.pack_forget()
                if wert is not None:
                    self.datei_text.delete("1.0", "end")
                    self.datei_text.insert("1.0", wert)
                    abgebrochen = self.datei_abbruch.is_set()
                    self.hinweis.config(text=("Abgebrochen – Text bis dahin steht im Feld."
                                              if abgebrochen else
                                              ("Fertig. Text durchsehen, dann kopieren, speichern "
                                               "oder ans Studio senden." if
                                               self.kern.e.get("studio_adresse") else
                                               "Fertig. Text durchsehen, dann kopieren oder speichern.")))
            elif art == "studio_offen":
                os.startfile(wert)
                self.hinweis.config(text="Im Studio geöffnet: Karte „Aus einer Sprachnotiz“.")
                self.root.after(4000, self.kombi_hinweis)
            elif art == "studio_knopf":
                self.studio_knopf.config(state="normal")
            elif art == "neustart":
                self.status.config(text="Grafikkarte bereit – starte neu …")
                self.root.after(800, self.neu_starten)
            elif art == "gk_knopf":
                self.gk_knopf.config(state="normal")
            elif art == "fehler":
                self.punkt.itemconfig(self.kreis, fill=FARBEN["fehler"])
                self.hinweis.config(text=wert, wraplength=440)
            elif art == "info" and wert.startswith(("Nichts", "Grafikkarte", "Letztes Diktat",
                                                     "Seit dem Diktat", "Überarbeiten ging")):
                self.hinweis.config(text=wert, wraplength=470)
                self.root.after(4000, self.kombi_hinweis)
        self.root.after(100, self.nachrichten_lesen)

    def pegel_zeigen(self):
        # Wurzel streckt leise Pegel, damit man Sprache gut sieht
        self.pegel["value"] = min(100, (self.kern.pegel ** 0.5) * 100)
        self.root.after(80, self.pegel_zeigen)

    def schliessen(self):
        self.kern.beenden()
        self.root.destroy()

    def los(self):
        self.kombi_hinweis()
        self.root.mainloop()


if __name__ == "__main__":
    Fenster().los()
