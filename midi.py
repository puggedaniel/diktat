"""MIDI-Pads als Taste für Diktat – direkt über die Windows-Schnittstelle (winmm), ohne Zusatzbibliothek.

Ein Pad sendet beim Drücken „Note an“ (oder einen Controller-Wert > 0) und beim Loslassen „Note aus“
(oder Wert 0). Diktat ordnet jeder Aktion ein Signal zu, gespeichert als Text:
  "note:36"  = Note 36 auf beliebigem Kanal      "cc:20" = Controller 20 auf beliebigem Kanal
Aktionen: "diktieren" (halten), "glatt" (halten, mit KI überarbeiten), "zurueck" (drücken).
"""

import ctypes
import threading
from ctypes import wintypes

_winmm = ctypes.windll.winmm
CALLBACK_FUNCTION = 0x00030000
MIM_DATA = 0x3C3

_Rueckruf = ctypes.WINFUNCTYPE(None, wintypes.HANDLE, wintypes.UINT, ctypes.c_size_t,
                               ctypes.c_size_t, ctypes.c_size_t)


class _Caps(ctypes.Structure):
    _fields_ = [("wMid", wintypes.WORD), ("wPid", wintypes.WORD), ("vDriverVersion", wintypes.UINT),
                ("szPname", wintypes.WCHAR * 32), ("dwSupport", wintypes.DWORD)]


def geraete() -> list[str]:
    """Namen aller MIDI-Eingänge."""
    namen = []
    for i in range(_winmm.midiInGetNumDevs()):
        c = _Caps()
        if _winmm.midiInGetDevCapsW(i, ctypes.byref(c), ctypes.sizeof(c)) == 0:
            namen.append(c.szPname)
    return namen


def zerlegen(daten: int):
    """MIDI-Kurznachricht → (signal, gedrueckt) oder None. Signal: "note:N" / "cc:N"."""
    status, d1, d2 = daten & 0xFF, (daten >> 8) & 0x7F, (daten >> 16) & 0x7F
    art = status & 0xF0
    if art == 0x90:                                   # Note an (Anschlag 0 = aus)
        return f"note:{d1}", d2 > 0
    if art == 0x80:                                   # Note aus
        return f"note:{d1}", False
    if art == 0xB0:                                   # Controller (Pads im CC-Modus)
        return f"cc:{d1}", d2 > 0
    return None


def lesbar(signal: str) -> str:
    """"note:36" → "Note 36 (C1)" (C3 = 60, wie bei den meisten Pad-Controllern)"""
    if not signal:
        return "–"
    art, _, nr = signal.partition(":")
    if art == "note" and nr.isdigit():
        n = int(nr)
        return f"Note {n} ({'C C# D D# E F F# G G# A A# H'.split()[n % 12]}{n // 12 - 2})"
    return f"Controller {nr}" if art == "cc" else signal


class Eingang:
    """Hört auf einen MIDI-Eingang. ereignis(signal, gedrueckt) wird für jedes Pad aufgerufen
    (aus einem Thread von Windows – dort nur Kurzes tun)."""

    def __init__(self, ereignis):
        self.ereignis = ereignis
        self.griff = wintypes.HANDLE()
        self.name = ""
        self._rueckruf = _Rueckruf(self._empfangen)  # Verweis halten, sonst räumt Python ihn weg
        self._sperre = threading.Lock()

    def _empfangen(self, griff, nachricht, instanz, p1, p2):
        if nachricht != MIM_DATA:
            return
        try:
            erg = zerlegen(int(p1))
            if erg:
                self.ereignis(*erg)
        except Exception:
            pass

    def oeffnen(self, name: str) -> bool:
        """Gerät nach Namen öffnen ("" = keins). True, wenn es offen ist."""
        with self._sperre:
            self._schliessen()
            if not name:
                return False
            namen = geraete()
            if name not in namen:
                return False
            nr = namen.index(name)
            if _winmm.midiInOpen(ctypes.byref(self.griff), nr, self._rueckruf, 0, CALLBACK_FUNCTION) != 0:
                self.griff = wintypes.HANDLE()
                return False
            _winmm.midiInStart(self.griff)
            self.name = name
            return True

    def _schliessen(self):
        if self.griff:
            _winmm.midiInStop(self.griff)
            _winmm.midiInReset(self.griff)
            _winmm.midiInClose(self.griff)
            self.griff = wintypes.HANDLE()
            self.name = ""

    def schliessen(self):
        with self._sperre:
            self._schliessen()
