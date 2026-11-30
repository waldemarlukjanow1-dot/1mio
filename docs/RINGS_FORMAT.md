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

## Battle-Version `rings_battle` (Feedback 2026-11-30)
Duell Rot vs Blau, 38–45 s. Änderungen gegenüber den 15-s-Tests:
* **Bälle langsamer**: Start 1.8 R/s (vorher 3.0), Schwerkraft 0.85.
* **Harfe statt Mallet**: Karplus-Strong-Saite (`audio.bounce_voice: harp`), +1 Oktave, Blau eine Quarte
  tiefer, kleiner Schroeder-Hall (`audio.reverb`). Ring verschwindet = weiches „Plopp“ (`break_sound: plop`).
* **Gewinner-Sound** = Sound aus der Bildschirmaufnahme des Nutzers (`assets/sounds/winner_surprise.wav`).
* **Kein Zähler, keine Unterzeile**, Titel klein & farbig („RED“ rot, „BLUE“ blau, `style.title_parts`).
* **Spannung**: 9 Ringe, Lücken 52° → 34°. Neue Mechanik `rings.gap_open_time` = 1.5 s: äußere Ringe
  sind geschlossen, erst wenn ein Ring zerspringt öffnet sich die Lücke des nächsten (sichtbar). Ohne
  das hatten fast alle Läufe Doppelbrüche innerhalb von 0.03 s. Director: ≥ 1.5 s zwischen Brüchen,
  beide Bälle müssen Ringe knacken, Seitenwechsel werden belohnt, Partikel in der Farbe des Knackers.
* Gewählte Story (Seed 5): Rot 4 Ringe → Blau 4 Ringe in Folge → Rot knackt den letzten bei 36.1 s.
