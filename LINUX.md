# Diktat für Linux oder Mac umbauen

Diktat ist für Windows geschrieben. Der größte Teil ist aber plattformunabhängig: Whisper (faster-whisper), Ollama, die Oberfläche (tkinter), Untertitel und Obsidian-Notizen. Umgebaut werden müssen nur die Stellen unten. Diese Datei ist so geschrieben, dass man sie einer KI (z. B. Claude Code) geben kann: „Bau Diktat nach LINUX.md für mein System um.“

## Vorgehen

1. Eine Schicht `system.py` anlegen, die je nach `sys.platform` die passende Umsetzung wählt. Der übrige Code ruft nur noch diese Schicht auf.
2. Die Stellen unten nacheinander dorthin verschieben und für das neue System umsetzen.
3. Auf Windows darf sich nichts ändern. Danach dort einmal `python oberflaeche.py` starten und die Tests laufen lassen.

## Stellen, die vom System abhängen

| Was | Windows (heute) | Linux | Mac |
|---|---|---|---|
| Tastenkürzel überall abfangen, die Taste dabei schlucken (`Diktat._tastenhaken`) | `keyboard.hook(..., suppress=True)` | X11: `pynput` (Schlucken schwierig) oder `evdev` + `uinput` (Nutzer in Gruppe `input`). Wayland: nur `evdev` oder über die Desktop-Kurzbefehle | `pynput` mit Freigabe unter Bedienungshilfen und Eingabeüberwachung |
| Text einfügen (`einfuegen`) | Zwischenablage + `keyboard.send("ctrl+v")` | X11: `xdotool key ctrl+v`. Wayland: `wtype` oder `ydotool` | `Cmd+V` über `pynput` oder AppleScript |
| Zwischenablage | `pyperclip` | `pyperclip` mit `xclip`/`xsel` (X11) oder `wl-clipboard` (Wayland) | `pyperclip` (pbcopy) |
| Rückgängig (`_zuruecknehmen`) | `ctrl+z` senden | wie Einfügen, mit `ctrl+z` | `Cmd+Z` |
| Töne (`_ton`) | `winsound.Beep` | kurzer Sinuston über `sounddevice` | wie Linux |
| MIDI (`midi.py`) | winmm über `ctypes` | `mido` + `python-rtmidi` (ALSA) | `mido` + `python-rtmidi` (CoreMIDI) |
| Grafikkarte (`_cuda_dlls_freigeben`, `grafikkarte`, `cuda_nachladen`) | DLLs aus `nvidia-*`-Wheels per `os.add_dll_directory` | CUDA über die Pakete `nvidia-cublas-cu12` / `nvidia-cudnn-cu12` oder das System. `add_dll_directory` entfällt, ggf. `LD_LIBRARY_PATH` | faster-whisper hat kein Metal: nur Prozessor (`int8`). Schneller wäre `whisper.cpp` mit Metal |
| Datenordner (`DATEN`) | `%APPDATA%\Diktat` | `~/.local/share/diktat` (XDG) | `~/Library/Application Support/Diktat` |
| Ordner öffnen | `os.startfile` | `xdg-open` | `open` |
| Ollama starten (`ki_sicherstellen`) | sucht `ollama.exe` | `ollama` im PATH oder Systemdienst | `ollama` im PATH |
| Paket (`bau/bauen.py`) | PyInstaller → `.exe`-Ordner | PyInstaller → AppImage oder Flatpak | PyInstaller → `.app`. Ohne Signatur und Notarisierung blockt Gatekeeper |

## Fallstricke

- **Wayland** verbietet absichtlich, dass Programme global Tasten mitlesen und Text in fremde Fenster tippen. Mit `evdev`/`ydotool` geht es, braucht aber Rechte (Gruppe `input`, laufender `ydotoold`). Unter X11 ist es einfacher.
- **Tasten-Codes:** Diktat arbeitet mit Scan-Codes (`keyboard.key_to_scan_codes`). Unter Linux heißen die Tasten in `evdev` anders (`KEY_APOSTROPHE` liegt auf deutscher Tastatur auf Ä). Das sollte man im Lernmodus („Taste drücken …“) erfassen, statt Namen fest einzutragen.
- **Mac:** Auf dem Mac sind die Kürzel mit Strg (Control) unüblich. Besser sind Cmd oder Option als Haltetaste.
- **Fremde Prozesse:** Die Bibliothek `keyboard` ignoriert Tasten, die der eigene Prozess sendet. Andere Bibliotheken tun das nicht. Dann darf das eigene Strg+V den Tastenhaken nicht wieder auslösen.

## Testen

- `python oberflaeche.py` starten, in ein Textfeld klicken, Kürzel halten und sprechen.
- `tests/test_midi.py` zeigt, wie man Pads ohne Gerät nachstellt. Für Linux und Mac müssen die Teile nachgezogen werden, die `midi.zerlegen` und das Öffnen betreffen.
- Testlauf ohne Einfügen: Umgebungsvariable `DIKTAT_TROCKEN=1`.
