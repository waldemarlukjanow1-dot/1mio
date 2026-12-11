# Format 6 – Pendulum Wave (Pendelwelle)

**Konzept:** 16 leuchtende Glaskugeln an V-Fäden unter einer Messingschiene. Jedes Pendel ist etwas kürzer als
das vorige → schwingt etwas schneller. Pendel *k* macht in genau `cycle` = 42 s exakt `n0 + k` volle Schwingungen
(16 … 31). Dadurch entstehen von selbst Schlange → zwei Reihen → drei Reihen → Chaos → und nach 42 s wieder eine
perfekte Linie. Das Video ist **ein** Zyklus = nahtlose Endlosschleife ohne Trick.

**Musik:** Unter der Schiene liegt eine Lichtschranke. Jede Kugel, die die Mitte (in −x-Richtung) kreuzt,
leuchtet auf und spielt ihren Ton (C-Dur-Pentatonik G3 … G6, langes Pendel = tiefer Ton).
Die Pendel „komponieren“ den Song selbst: Linie = Akkord, zwei Reihen = Wechselrhythmus, Chaos = Glitzern.
Darunter nur ein sehr leiser Pad-Teppich (Cmaj9 → Am7 → Fmaj7 → G6). Alles synthetisiert, keine Samples.

## Physik (echt, keine Kleinwinkel-Näherung)
- Alle Kugeln werden mit derselben horizontalen Auslenkung `release` (0,26 m) losgelassen → kurze Pendel starten
  mit großem Winkel (bis 37°), lange mit kleinem (8°).
- Exakte Periode: `T = 4 K(m) / sqrt(g/L)`, `m = sin²(θ0/2)` (vollständiges elliptisches Integral).
- Länge je Pendel per Fixpunkt-Iteration so gelöst, dass diese exakte Periode `cycle / (n0+k)` ergibt.
- Bewegung geschlossen: `θ(t) = 2·asin(√m · cd(ω0 t | m))` (Jacobi-Funktionen, scipy).
- Lichtschranken-Zeiten analytisch: `t = P·(j + 1/4)` bzw. `P·(j + 3/4)`.
- `verify()`: unabhängige RK4-Integration von `θ'' = −(g/L) sin θ` (dt 0,2 ms) über den ganzen Zyklus.

## Dateien
- `butterfly/pendulum/wave.py` – Physik, Konfiguration, Verifikation
- `butterfly/pendulum/film.py` – moderngl-Renderer (Schattenkarte, Bloom, ACES, Leuchtspuren) + Audio
- `render_pendulum.py [name] [preset] [--frames N]`
- `presets/pendulum_wave.json` – alle Parameter

## Parameter (Preset)
| Schlüssel | Bedeutung |
|---|---|
| `cycle` | Zykluslänge = Videolänge (s) |
| `n`, `n0` | Anzahl Pendel, Schwingungen des längsten |
| `release`, `spacing`, `bob_r`, `bifilar` | Auslenkung, Abstand, Kugelradius, V-Aufhängung |
| `g` | Schwerkraft |
| `notes`, `gate_dir` | Ton je Pendel, Richtung der Lichtschranke |
| `start` | Videostart relativ zur perfekten Linie (−1,25 s → Hook: sie laufen sofort zusammen) |
| `camera.*` | Kamerabahn (nur Ganzperioden-Sinus → Bild N = Bild 0) |
| `light_dir`, `hue0/hue1`, `reflection` | Licht, Farbverlauf der Kugeln, Bodenspiegelung |

## Qualitätsbericht
