# Diktat

**Sprechen statt tippen, lokal auf dem eigenen Rechner.** Taste halten, sprechen, loslassen: Der Text steht dort, wo der Cursor ist, in jedem Programm. Die Spracherkennung läuft mit [Whisper](https://github.com/openai/whisper) über [faster-whisper](https://github.com/SYSTRAN/faster-whisper) auf dem eigenen Rechner. Was man sagt, verlässt ihn nicht.

> Ein kleines Werkzeug zum Ausprobieren, entstanden in ein paar Tagen. Ohne Gewähr. Derzeit nur für **Windows 10 und 11**. Wer es für Linux oder Mac umbauen möchte, findet in [LINUX.md](LINUX.md) eine Anleitung, die man auch einer KI geben kann.

*English: Push-to-talk dictation for Windows. Hold a key, speak, release: the text is typed where your cursor is, in any app. Speech recognition (Whisper via faster-whisper) runs fully on your own computer. Also transcribes audio/video files, writes subtitles (SRT/VTT), works with MIDI pads, and can file recordings as Obsidian notes using a local LLM (Ollama). The interface is in German. MIT licensed. See [LINUX.md](LINUX.md) for porting notes.*

## Herunterladen

- **Fertiges Programm:** unter [Releases](../../releases) die ZIP laden, entpacken, `Diktat.exe` starten. Oder über [pugge.eu/diktat](https://pugge.eu/diktat).
- Beim ersten Start lädt Diktat einmal das Sprachmodell (etwa 480 MB). Danach geht alles ohne Internet.
- Windows warnt beim ersten Start („Der Computer wurde durch Windows geschützt“), weil das Programm nicht kostenpflichtig signiert ist: „Weitere Informationen“ → „Trotzdem ausführen“.

## Was es kann

| | |
|---|---|
| **Strg + Ä** halten | sprechen, loslassen: Text am Cursor. Satzzeichen von selbst, dazu „neue Zeile“ und „neuer Absatz“ |
| **Strg + Ö** halten | wie oben, der Text wird vorher von einer lokalen KI ([Ollama](https://ollama.com)) geglättet. Eine Schutzprüfung verhindert, dass Verneinungen, Zahlen oder „ich glaube“ verloren gehen |
| **Strg + Ü** | letztes Diktat zurücknehmen |
| **MIDI-Pads** | ein Pad statt der Tasten (Reiter „MIDI“) |
| **Begriffe, Ersetzungen** | Namen und Fachwörter richtig schreiben, feste Ersetzungen `falsch => richtig` |
| **Audiodatei** | Ton- oder Videodatei ins Fenster ziehen: Text, Untertitel (SRT/VTT), Überarbeiten |
| **Alle Dateien** | ganzer Ordner als Liste, viele Dateien auf einmal: Texte, Untertitel, Notizen in Obsidian |
| **Grafikkarte** | mit NVIDIA-Karte lädt ein Knopf die nötigen Bibliotheken nach. Dann gibt es das genauere Modell, meist unter einer Sekunde je Satz |

Die Tastenkürzel lassen sich im Fenster ändern.

## Aus dem Quellcode starten

```
pip install -r requirements.txt
python oberflaeche.py
```

Ohne Fenster: `python diktat.py`. Die Geräteliste zeigt `python diktat.py --geraete`.

Die `.exe` baut `bau/bauen.py` mit PyInstaller, am besten in einer eigenen venv (siehe Kopf der Datei).

## Aufbau

| Datei | Inhalt |
|---|---|
| `diktat.py` | Kern: Mikrofon, Tasten, Whisper, Einfügen, Ersetzungen, lokale KI, Dateien, Untertitel |
| `oberflaeche.py` | Fenster (tkinter) |
| `stapel.py` | Reiter „Alle Dateien“ |
| `aufnahmen.py` | Recorder-Ordner auswerten, Notizen, Themenkarte (Canvas) für Obsidian |
| `midi.py` | MIDI-Eingang über die Windows-Schnittstelle (winmm) |
| `bau/` | Paket bauen, Symbol, Anleitung und Lizenzhinweise für das Paket |
| `tests/` | Tests |

Einstellungen, Begriffe und Modelle liegen beim fertigen Programm in `%APPDATA%\Diktat`, beim Start aus dem Quellcode im Programmordner.

## Datenschutz

- Die Spracherkennung und die Überarbeitung laufen lokal.
- Ins Internet geht nur, was man selbst auslöst, jeweils einmal: das Sprachmodell (Hugging Face) und auf Wunsch die NVIDIA-Bibliotheken (pypi.org).
- Diktat lauscht auf seine Tastenkürzel, merkt sich aber keine Tastendrücke. Diktierte Texte stehen nie im Protokoll.

## Lizenz

MIT, siehe [LICENSE](LICENSE). Whisper (OpenAI) und faster-whisper stehen ebenfalls unter MIT. Die Lizenzen aller Bausteine liegen im fertigen Paket im Ordner `Lizenzen`.
