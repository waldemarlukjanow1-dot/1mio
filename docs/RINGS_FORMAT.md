# Format 2: ESCAPE THE RINGS

`python3 render_rings.py rings_solo rings_duel rings_grow` → `output/<preset>_s<seed>.mp4` (+ `.json`, `_caption.txt`)

## Idee
Ein Ball (oder zwei) startet in der Mitte von 11–12 konzentrischen Ringen. Jeder Ring dreht sich
(abwechselnd links/rechts, nach außen schneller) und hat genau eine Lücke. Bounce am Ring = nächster
Ton einer Melodie. Durch die Lücke = Ring zerspringt, Zähler „rings left“ springt runter.
Letzter Ring = „ESCAPED!“ / „RED WINS!“ / „IT FIT!“ + Konfetti + Arpeggio.

Hypothesen, warum das funktionieren kann (keine Performance-Daten): Ziel ab Frame 0 sichtbar,
eingebauter Fortschrittsbalken (Zähler), Belohnung ~jede Sekunde (Ring zerspringt), steigende
Schwierigkeit (Lücken kleiner, Drehung schneller), Musik entsteht aus der Physik.

## Varianten (Presets)
| Preset | Mechanik | Ton |
|---|---|---|
| rings_solo | 1 Ball, 12 Regenbogen-Ringe | Für Elise, 1 Ton pro Bounce |
| rings_duel | Rot vs Blau, gleiche Ringe, wer den letzten Ring knackt gewinnt | Bergkönig, Blau 1 Oktave tiefer |
| rings_grow | Ball wächst bei jedem Bounce → jede Lücke schwerer | Feel-Good-Melodie (transkribiert) |

## Gemessene Startwerte (Tuning-Scan, 2026-11-29)
Schwerkraft 1.2 R/s², Startgeschwindigkeit 3.0 R/s, Lücke 70° innen → 60° außen, Drehung
1.3 rad/s + 0.1 pro Ring. Mit 44°-Lücken/0.8 rad/s schaffte der Ball in 15 s nur 2 von 14 Ringen.
Der Director prüft 1200 Startrichtungen: 1. Ring nach 0.3–1.6 s, letzter Ring bei 12–13.7 s,
keine Pause > 3.2 s, Pausen werden nach außen länger (Eskalation).
