"""Reiter „Alle Dateien“: alle Aufnahmen eines Ordners als Liste, mehrere auswählen und auf einmal bearbeiten.

Aktionen für die Auswahl: in Obsidian auswerten, neu auswerten, Texte speichern (.txt), Untertitel speichern
(.srt), auslassen, freigeben. Doppelklick öffnet eine Datei im Reiter „Audiodatei“.
Die Tondateien selbst werden nie verändert.
"""

import os
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import aufnahmen
import diktat

FILTER = ["Alle", "Neu", "Ausgewertet", "Ausgelassen"]


class Stapel:
    def __init__(self, fenster, notebook):
        self.f = fenster
        self.kern = fenster.kern
        self.q: queue.Queue = queue.Queue()
        self.abbruch = threading.Event()
        self.laeuft = False
        self.zeilen = {}                      # schlüssel → (gruppe, dauer)

        rahmen = ttk.Frame(notebook, padding=12)
        notebook.add(rahmen, text="Alle Dateien", sticky="nsew")
        self.rahmen = rahmen

        oben = ttk.Frame(rahmen)
        oben.pack(fill="x")
        ttk.Button(oben, text="Ordner …", command=self.ordner_waehlen).pack(side="left")
        self.ordner = tk.StringVar(value=self.kern.e.get("aufnahmen_ordner") or "")
        ttk.Label(oben, textvariable=self.ordner, style="Klein.TLabel").pack(side="left", padx=(8, 0))
        ttk.Button(oben, text="Aktualisieren", command=self.laden).pack(side="right")
        self.filter = tk.StringVar(value="Alle")
        cb = ttk.Combobox(oben, textvariable=self.filter, values=FILTER, state="readonly", width=12)
        cb.pack(side="right", padx=(0, 6))
        cb.bind("<<ComboboxSelected>>", lambda _: self.laden())

        tabelle = ttk.Frame(rahmen)
        tabelle.pack(fill="both", expand=True, pady=(8, 0))
        spalten = ("datum", "dauer", "status", "titel", "themen")
        self.baum = ttk.Treeview(tabelle, columns=spalten, show="headings", selectmode="extended")
        for s, text, breite, dehnen in (("datum", "Datum", 105, False), ("dauer", "Dauer", 55, False),
                                        ("status", "Status", 95, False), ("titel", "Titel / Datei", 220, True),
                                        ("themen", "Themen", 140, True)):
            self.baum.heading(s, text=text)
            self.baum.column(s, width=breite, stretch=dehnen, anchor="w")
        leiste = ttk.Scrollbar(tabelle, command=self.baum.yview)
        self.baum.config(yscrollcommand=leiste.set)
        leiste.pack(side="right", fill="y")
        self.baum.pack(side="left", fill="both", expand=True)
        self.baum.tag_configure("neu", foreground="#1f6f43")
        self.baum.tag_configure("aus", foreground="#999999")
        self.baum.bind("<Double-1>", self.oeffnen)
        self.baum.bind("<Control-a>", lambda _: (self.baum.selection_set(self.baum.get_children()), "break")[1])
        self.baum.bind("<<TreeviewSelect>>", lambda _: self.auswahl_zeigen())

        self.info = ttk.Label(rahmen, style="Klein.TLabel",
                              text="Mehrere wählen: Strg/Umschalt + Klick, alle: Strg+A. Doppelklick öffnet eine Datei.")
        self.info.pack(anchor="w", pady=(6, 0))

        knoepfe = ttk.Frame(rahmen)
        knoepfe.pack(fill="x", pady=(6, 0))
        self.knoepfe = []
        for text, befehl in (("In Obsidian auswerten", self.auswerten), ("Neu auswerten", self.neu_auswerten),
                             ("Texte speichern", lambda: self.speichern("txt")),
                             ("Untertitel speichern", lambda: self.speichern("srt")),
                             ("Auslassen", self.auslassen), ("Freigeben", self.freigeben)):
            k = ttk.Button(knoepfe, text=text, command=befehl)
            k.pack(side="left", padx=(0, 5))
            self.knoepfe.append(k)
        self.abbruch_knopf = ttk.Button(knoepfe, text="Abbrechen", command=self.abbruch.set)

        self.laden()
        fenster.root.after(150, self._lesen)

    # ---------- Liste ----------
    def ordner_waehlen(self):
        o = filedialog.askdirectory(title="Ordner mit Aufnahmen", initialdir=self.ordner.get() or None)
        if o:
            self.ordner.set(o)
            self.laden()

    def laden(self):
        """Liste neu füllen; die Dauer wird im Hintergrund nachgetragen."""
        auswahl = set(self.baum.selection())
        self.baum.delete(*self.baum.get_children())
        self.zeilen.clear()
        stand = aufnahmen.lade_stand()
        gruppen = aufnahmen.aufnahmen(self.ordner.get())
        filt = self.filter.get()
        for k, g in sorted(gruppen.items(), key=lambda x: x[1]["zeit"], reverse=True):
            if k in stand["fertig"]:
                e = stand["fertig"][k]
                status, titel, themen, tag = "ausgewertet", e["titel"], ", ".join(e["themen"]), ""
            elif k in stand["ausgelassen"]:
                status, titel, themen, tag = "ausgelassen", self._dateiname(g), "", "aus"
            else:
                status, titel, themen, tag = "neu", self._dateiname(g), "", "neu"
            if filt != "Alle" and {"Neu": "neu", "Ausgewertet": "ausgewertet", "Ausgelassen": "ausgelassen"}[filt] != status:
                continue
            self.baum.insert("", "end", iid=k, values=(f"{g['zeit']:%d.%m.%y %H:%M}", "…", status, titel, themen),
                             tags=(tag,))
            self.zeilen[k] = g
        self.baum.selection_set([k for k in auswahl if k in self.zeilen])
        self.auswahl_zeigen()
        threading.Thread(target=self._dauern, args=(dict(self.zeilen),), daemon=True).start()

    @staticmethod
    def _dateiname(g):
        p = g.get("orig") or g.get("edit")
        name = os.path.basename(p)
        return name + ("  (+ edit)" if g.get("orig") and g.get("edit") else "")

    def _dauern(self, zeilen):
        for k, g in zeilen.items():
            s = aufnahmen.dauer_sekunden(g.get("orig") or g.get("edit"))
            self.q.put(("dauer", (k, f"{int(s // 60)}:{int(s % 60):02d}")))

    def auswahl(self):
        return [k for k in self.baum.selection() if k in self.zeilen]

    def auswahl_zeigen(self):
        n = len(self.auswahl())
        if not self.laeuft:
            gesamt = len(self.zeilen)
            self.info.config(text=f"{n} von {gesamt} ausgewählt" if n else
                             f"{gesamt} Aufnahmen. Mehrere wählen: Strg/Umschalt + Klick, alle: Strg+A. "
                             "Doppelklick öffnet eine Datei.")

    def oeffnen(self, _):
        k = self.baum.focus()
        if k in self.zeilen:
            g = self.zeilen[k]
            self.f.datei_starten(g.get("orig") or g.get("edit"))

    # ---------- Aktionen ----------
    def _pruefe(self, mit_ziel=False):
        if self.laeuft:
            return False
        if not self.auswahl():
            self.info.config(text="Erst eine oder mehrere Aufnahmen auswählen.")
            return False
        if self.kern.modell is None:
            self.info.config(text="Das Sprachmodell lädt noch, gleich noch einmal versuchen.")
            return False
        if mit_ziel and not self.kern.e.get("aufnahmen_ziel"):
            ziel = filedialog.askdirectory(title="Wohin sollen die Notizen? (z. B. ein Ordner in deinem Obsidian-Tresor)")
            if not ziel:
                return False
            self.kern.anwenden({"aufnahmen_ziel": ziel})
        return True

    def _start(self, arbeit):
        self.laeuft = True
        self.abbruch.clear()
        for k in self.knoepfe:
            k.config(state="disabled")
        self.abbruch_knopf.pack(side="right")

        def lauf():
            try:
                arbeit()
            except Exception as fehler:
                self.q.put(("info", f"Fehler: {fehler}"[:200]))
            self.q.put(("fertig", None))
        threading.Thread(target=lauf, daemon=True).start()

    def auswerten(self, neu=False):
        if not self._pruefe(mit_ziel=True):
            return
        keys = set(self.auswahl())
        stand = aufnahmen.lade_stand()
        aus = [k for k in keys if k in stand["ausgelassen"]]
        if aus and not messagebox.askyesno("Diktat", f"{len(aus)} der gewählten Aufnahmen sind ausgelassen. "
                                                     "Trotzdem auswerten (freigeben)?"):
            keys -= set(aus)
        ziel = self.kern.e["aufnahmen_ziel"]

        def arbeit():
            for k in aus:
                if k in keys:
                    aufnahmen.freigeben(k)
            if neu:
                for k in keys:
                    aufnahmen.zuruecksetzen(k, ziel)
            n = aufnahmen.runde(self.kern, self.ordner.get(), ziel, lambda a, w: self.q.put((a, w)),
                                nur=keys, warten=0.3, abbruch=self.abbruch)
            self.q.put(("info", f"{n} Aufnahme{'n' if n != 1 else ''} in Obsidian ausgewertet."))
        self._start(arbeit)

    def neu_auswerten(self):
        n = len(self.auswahl())
        if n and messagebox.askyesno("Diktat", f"{n} Aufnahme{'n' if n != 1 else ''} neu auswerten? "
                                               "Die bisherigen Notizen dazu werden ersetzt."):
            self.auswerten(neu=True)

    def speichern(self, art):
        if not self._pruefe():
            return
        keys = self.auswahl()
        erste = self.zeilen[keys[0]]
        ziel = filedialog.askdirectory(title="Wohin sollen die Dateien?",
                                       initialdir=os.path.dirname(erste.get("orig") or erste.get("edit")))
        if not ziel:
            return

        def arbeit():
            for i, k in enumerate(keys, 1):
                if self.abbruch.is_set():
                    break
                g = self.zeilen[k]
                quelle = g.get("orig") or g.get("edit")
                self.q.put(("info", f"{i} von {len(keys)}: {os.path.basename(quelle)} …"))
                text, woerter = diktat.datei_umwandeln(self.kern, quelle, lambda a, w: None, self.abbruch)
                stamm = Path(quelle).stem
                if art == "txt":
                    Path(ziel, stamm + ".txt").write_text(text.strip() + "\n", encoding="utf-8")
                else:
                    Path(ziel, stamm + ".srt").write_text(diktat.untertitel(woerter, "srt"), encoding="utf-8")
            self.q.put(("info", f"Fertig: {len(keys)} Datei{'en' if len(keys) != 1 else ''} gespeichert in {ziel}"))
        self._start(arbeit)

    def auslassen(self):
        for k in self.auswahl():
            if k not in aufnahmen.lade_stand()["fertig"]:
                aufnahmen.auslassen(k, "im Stapel ausgelassen")
        self.laden()

    def freigeben(self):
        for k in self.auswahl():
            aufnahmen.freigeben(k)
        self.laden()

    # ---------- Meldungen ----------
    def _lesen(self):
        while not self.q.empty():
            art, wert = self.q.get()
            if art == "dauer":
                k, d = wert
                if self.baum.exists(k):
                    self.baum.set(k, "dauer", d)
            elif art in ("info", "aufnahmen"):
                text = wert[0] if isinstance(wert, tuple) else wert
                self.info.config(text=text)
            elif art == "aufnahme_fertig":
                stand = aufnahmen.lade_stand()
                e = stand["fertig"].get(wert)
                if e and self.baum.exists(wert):
                    self.baum.item(wert, values=(self.baum.set(wert, "datum"), self.baum.set(wert, "dauer"),
                                                 "ausgewertet", e["titel"], ", ".join(e["themen"])), tags=("",))
            elif art == "fertig":
                self.laeuft = False
                self.abbruch_knopf.pack_forget()
                for k in self.knoepfe:
                    k.config(state="normal")
                self.kern._status_bereit()
        self.f.root.after(150, self._lesen)
