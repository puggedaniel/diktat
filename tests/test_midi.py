"""Test der MIDI-Pads: Nachrichten zerlegen, Kern mit nachgestellten Pads, echtes Öffnen eines Eingangs.

Aufruf:  python -X utf8 tests\\test_midi.py <Datenordner mit Modell>
"""
import os
import sys
import threading
import time

os.environ["DIKTAT_DATEN"] = sys.argv[1]
os.environ["DIKTAT_TROCKEN"] = "1"
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import diktat  # noqa: E402
import midi    # noqa: E402

fehler = []


def pr(ok, text):
    print(("OK   " if ok else "FEHL ") + text, flush=True)
    if not ok:
        fehler.append(text)


# 1) Zerlegen: Note an/aus auf Kanal 1 und 10, Note an mit Anschlag 0, Controller, Sonstiges
pr(midi.zerlegen(0x90 | (36 << 8) | (100 << 16)) == ("note:36", True), "Note an")
pr(midi.zerlegen(0x89 | (36 << 8) | (64 << 16)) == ("note:36", False), "Note aus auf Kanal 10")
pr(midi.zerlegen(0x99 | (36 << 8) | (0 << 16)) == ("note:36", False), "Note an mit Anschlag 0 = aus")
pr(midi.zerlegen(0xB0 | (20 << 8) | (127 << 16)) == ("cc:20", True), "Controller gedrückt")
pr(midi.zerlegen(0xB3 | (20 << 8) | (0 << 16)) == ("cc:20", False), "Controller losgelassen")
pr(midi.zerlegen(0xF8) is None and midi.zerlegen(0xE0 | (1 << 8)) is None, "Takt und Pitchbend werden ignoriert")
pr(midi.lesbar("note:36") == "Note 36 (C1)" and midi.lesbar("cc:20") == "Controller 20" and midi.lesbar("") == "–",
   "lesbare Namen")

# 2) Kern mit nachgestellten Pads
gemeldet = []
k = diktat.Diktat(lambda a, w: gemeldet.append((a, w)))
k.e.update(midi_diktieren="note:36", midi_glatt="note:37", midi_zurueck="cc:20", aktiv=True)
threading.Thread(target=k._lade_modell).start()
while k.modell is None:
    time.sleep(0.3)
k._oeffne_mikrofon()
threading.Thread(target=k._arbeiter, daemon=True).start()

k._midi_ereignis("note:36", True)
pr(k.nimmt_auf.is_set() and not k.glatt, "Pad 36 gedrückt: Aufnahme läuft (roh)")
k._midi_ereignis("note:37", False)
pr(k.nimmt_auf.is_set(), "anderes Pad loslassen beendet nicht")
time.sleep(0.6)
k._midi_ereignis("note:36", False)
time.sleep(0.4)
pr(not k.nimmt_auf.is_set(), "Pad 36 losgelassen: Aufnahme beendet")
time.sleep(1.5)

k._midi_ereignis("note:37", True)
pr(k.nimmt_auf.is_set() and k.glatt, "Pad 37 gedrückt: Aufnahme mit Überarbeiten")
time.sleep(0.4)
k._midi_ereignis("note:37", False)
time.sleep(0.4)
pr(not k.nimmt_auf.is_set(), "Pad 37 losgelassen: beendet")
time.sleep(1.0)

gelernt = []
k.midi_lernen(lambda s: gelernt.append(s))
k._midi_ereignis("note:36", True)
pr(gelernt == ["note:36"] and not k.nimmt_auf.is_set(), "Lernmodus: Pad wird gemerkt, nicht ausgeführt")
k._midi_ereignis("note:36", False)
k._midi_ereignis("note:36", True)
pr(k.nimmt_auf.is_set(), "nach dem Lernen wieder normal")
k._midi_ereignis("note:36", False)
time.sleep(1.5)

gemeldet.clear()
k.letzter_text = ""
k._midi_ereignis("cc:20", True)
time.sleep(0.6)
pr(any(a == "info" and "Nichts zum Zurücknehmen" in w for a, w in gemeldet), "Controller 20: Zurück wird ausgelöst")

k.e["aktiv"] = False
k._midi_ereignis("note:36", True)
pr(not k.nimmt_auf.is_set(), "pausiert: Pad löst nichts aus")

# 3) Echtes Gerät öffnen und schließen (ohne Pad-Druck)
namen = midi.geraete()
print("     Geräte:", namen)
if namen:
    ein = midi.Eingang(lambda s, g: None)
    pr(ein.oeffnen(namen[0]) and ein.name == namen[0], "echter Eingang öffnet: " + namen[0])
    ein.schliessen()
    pr(not ein.griff and ein.oeffnen(namen[0]), "schließt sauber und lässt sich wieder öffnen")
    ein.schliessen()
pr(midi.Eingang(lambda s, g: None).oeffnen("Gibt es nicht") is False, "unbekanntes Gerät: False statt Absturz")
k.beenden()
print("\n%d Fehler" % len(fehler))
sys.exit(1 if fehler else 0)
