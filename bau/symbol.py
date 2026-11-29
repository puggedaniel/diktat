"""Zeichnet diktat.ico: Mikrofon auf dunklem, abgerundetem Quadrat."""
from pathlib import Path

from PIL import Image, ImageDraw

G = 256
bild = Image.new("RGBA", (G, G), (0, 0, 0, 0))
d = ImageDraw.Draw(bild)
d.rounded_rectangle((8, 8, G - 8, G - 8), radius=56, fill=(28, 30, 38, 255))
weiss, rot = (245, 245, 240, 255), (217, 58, 58, 255)
d.rounded_rectangle((98, 44, 158, 150), radius=30, fill=weiss)          # Kapsel
d.arc((70, 84, 186, 184), start=0, end=180, fill=weiss, width=14)       # Bügel
d.line((128, 184, 128, 212), fill=weiss, width=14)                      # Stiel
d.line((96, 214, 160, 214), fill=weiss, width=14)                       # Fuß
d.ellipse((176, 40, 212, 76), fill=rot)                                 # Aufnahme-Punkt
ziel = Path(__file__).parent.parent / "diktat.ico"
bild.save(ziel, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
bild.save(Path(__file__).parent / "symbol_vorschau.png")
print(ziel)
