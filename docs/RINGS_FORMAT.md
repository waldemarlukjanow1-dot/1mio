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

## Hex Battle `hex_battle` (2026-11-30, „TikTok soll merken, es ist was anderes“)
Bewusst anders als die Kreis-Duelle (Aufrufe fielen von 4000+ auf 100–200; Ursache unbekannt –
eine mögliche ist, dass sehr ähnliche Videos hintereinander als Wiederholung gewertet werden):
* **Rotierende Sechsecke** (`rings.sides: 6`): gerade Wände, Abprall relativ zur bewegten Wand
  (Ecken/Kanten geben dem Ball Kicks). Sechsecke müssen ineinander passen (Ecken ragen sonst über die
  Kanten des nächsten → Sofort-Durchbruch): Radien von außen nach innen R_i = R_{i+1}·cos(π/k) − 0.085
  → 6 Ringe (0.16 … 1.0).
* Dunkelblauer Radialverlauf (`style.bg`), flache Bälle mit weißem Rand (`style.ball_style: flat`),
  Titel „CYAN or GOLD?“, Endtext „GOLD ESCAPES!“, neue Melodie Menuett in G (gemeinfrei) mit Plop.
* Story Seed 8: Gold, Cyan, Gold, Cyan, Cyan, Gold – Gold entkommt bei 39.9 s (Video 44.3 s).

## Kreis-Duell `circle_coral_mint` (2026-12-02)
Variation nach der Abwechslungs-Regel: Koralle × Mint (flache Bälle), dunkler Pflaumen-Verlauf,
statische Türkis→Blau-Ringe, Titel „CORAL x MINT“, Melodie Twinkle Twinkle (gemeinfrei) mit Plop.
**Ende sped up**: `audio.winner_speed: 1.3` → Gewinner-Sound 1,3× schneller und höher (gemessen 4,09 s → 3,14 s),
Nachlauf `video.tail` 3.6 s. Story Seed 9: Koralle 4 Ringe in Folge, Mint kämpft sich zurück und holt den letzten (38.6 s).

## Weihnachts-Achteck `xmas_octagon` (2026-12-03)
Rotierende Achtecke (`rings.sides: 8`, 7 Ringe 0.20…1.0), Rot vs Grün (glänzend), Gold/Creme-Ringe,
tiefgrüner Verlauf mit Schneefall (`style.snow`: Anzahl Flocken), Jingle Bells (1857, gemeinfrei) mit Plop,
Gewinner-Sound sped up 1.3×. Story Seed 10: perfekter Wechsel R G R G R G R, Rot gewinnt bei 39.2 s.

## Kreis-Rush `circle_rush` (2026-12-03): schnell rein, spannend raus
Nur Kreise. Lücken 75° → 24° (innen fast offen, außen eng), `gap_open_time` 0.8 s.
Director-Tempoprofil `director.interval_ramp` (Ziel-Abstände 0.8 → 7.2 s) + `min_gap_from: 5`
(erst ab Ring 6 müssen ≥ 1.5 s zwischen Brüchen liegen). Ergebnis Seed 11: Abstände
1.3 2.4 1.3 1.2 1.7 3.8 2.9 1.6 | 6.8 5.8 7.6 s. Gelb vs Violett, Spektrum-Ringe, Can-can (1858) mit Plop.
**Fix für alle Verlauf-Hintergründe**: der Verlauf wird jetzt gedithert vorberechnet – vorher zeigte
der dunkle cairo-Verlauf 8-Bit-Stufen, die wie zusätzliche schwache Ringe aussahen.
