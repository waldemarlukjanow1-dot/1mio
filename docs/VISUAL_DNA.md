# Visual DNA – „Butterfly Effect of a Bouncing Ball“

Analyse der 3 Referenzvideos und das daraus abgeleitete Regelwerk.
**Diese Datei ist die Grundlage für jedes zukünftige Video.** Alle Zahlen stehen
1:1 in `butterfly/config.py` (`DEFAULTS`) bzw. in `presets/*.json`.

Einheiten: **R** = Außenradius des Rings (Ringmitte = 0,0, +y nach unten),
Zeiten in Sekunden, Winkel im Uhrzeigersinn ab 3 Uhr.

---

## 0. Wie gemessen wurde

* Alle 3 Videos (576×1024, 30 fps, 41.9 s / 42.9 s / 48.2 s, **ohne Tonspur**)
  wurden **vollständig Frame für Frame** dekodiert (1257 + 1287 + 1446 Frames).
* Ring: Kreis-Fit (Least Squares) auf den äußersten hellen Pixel pro Winkel,
  Winkel mit Lücke werden verworfen → Mitte, Radius, Lücken, Spike-Anzahl.
* Ball: pro Frame größter gesättigter Blob im Ring → Position, Farbe.
  Daraus: Spawnpunkt, Todeszeitpunkte (= Teleport zum Spawn), Lebensdauern,
  Farbreihenfolge, Schwerkraft (Parabel-Fit des freien Falls nach jedem Spawn),
  Energieerhaltung bei Abprallern.
* Ringfarbe: HSV an festen Ringpunkten über alle Frames → Farbzyklus-Periode.
* Werkzeug dafür liegt im Repo: `tools/analyze_reference.py` (für neue Referenzen).

Ergebnis von `tools/analyze_reference.py` auf den Originalen:

| | Ring-Ø / Breite | Spawn (R) | Schwerkraft | 1. Tod | Ballfarben (Hue) |
|---|---|---|---|---|---|
| Ref 1 | 0.885 | (+0.46, −0.28) | 3.34 R/s² | 0.83 s | 359, 38, 60, 112, 175, 205, 276, 298, 325 |
| Ref 2 | 0.884 | (−0.09, −0.29) | 3.36 R/s² | 0.90 s | 356, 31, 59, 117, 179, 208, 273, 296, 324 |
| Ref 3 | 0.899 | (−0.17, −0.33) | 3.54 R/s² | 0.67 s | 359, 29, 53, (120), 180, 211, 270, 300, 330 |

---

## 1. Die drei Videos einzeln

### Referenz 1 – „Neon Trails“ (Preset `neon_trails`)
* Ring: **einfarbig, Farbe rotiert kontinuierlich** durch den Farbkreis
  (gemessen: exakt 360° in 90 Frames = **3.0 s pro Umlauf**, S≈0.55–0.70, V≈0.95).
  Spikes haben dieselbe Farbe wie das Band.
* **2 Lücken** links und rechts (je ~26°) → Ring sieht aus wie ein „Maul“ mit Zähnen.
* Bälle **glänzend** (radialer Verlauf, heller Kern, helle Kontur) mit **Glow**.
* Tote Bälle: **grau-metallische Kugeln** mit heller Kontur.
* **Persistente Pastell-Spuren** (~3 px bei R=252 → 0.0115 R): weißer Kern,
  pastellfarbener Rand, Farbton wandert entlang der Bahn. Spuren bleiben bis zum Ende.
  Die übereinanderliegenden Spuren der ersten Bälle bilden die markante
  **weiße Doppel-Senkrechte** unter dem Spawnpunkt.
* Story: Tode bei 0.83 / 1.77 / 4.30 / 7.27 / 9.90 / 14.07 / 19.73 / 25.87 / ~32.3 / ~39.4 s,
  Ball #10 ist **weiß**, danach beginnt die Farbreihe neu (rot), Ball #11 entkommt
  bei ~41 s durch die linke Lücke → Ring verschwindet, Spuren + Leichen bleiben.

### Referenz 2 – „Mono Gear“ (Preset `mono_gear`)
* Gleiche Mechanik, gleiche Physik, gleiche Farbreihe.
* Ring **reinweiß**, **4 Lücken** à ~18° (≈ alle 90°, leicht gedreht) → Zahnrad-Look.
* Spuren etwas dicker/kräftiger, Ball-Glow stärker (auf Weiß nötig für Kontrast).
* Story: Tode bei 0.90 / 2.17 / 3.93 / 7.00 / 13.3 / 19.97 / 26.83 / 34.40 s
  (Clip endet bei 42.9 s, bevor der Ausbruch zu sehen ist).

### Referenz 3 – „Rainbow Ring“ (Preset `rainbow_ring`)
* Ring = **Regenbogen-Verlauf entlang des Winkels** (1 kompletter Farbkreis
  rundherum), der **mit 3.0 s pro Umlauf rotiert** (gleiche Periode wie Ref 1!).
  Spikes haben eigene Farben pro Zahn (Farbe springt von Zahn zu Zahn).
* **1 Lücke** unten links (~28°, 33 Spikes).
* **Flacher Look**: Bälle ohne Glanz/Glow, Leichen flach grau, **keine Spuren**.
  → Fokus liegt komplett auf Ring + Ball; die Leichen bilden sichtbar einen
  „Boden“ über den Stacheln.
* Story: Tode 0.67 / 1.87 / 5.07 / 9.90 / 16.37 / 23.07 / 30.60 / 38.87 s,
  Ball #9 (pink) entkommt bei ~46.8 s → **Ring zerspringt in hunderte bunte
  Partikel**, danach ~1.4 s Schwarz mit Leichen.

---

## 2. Gemeinsame DNA (in allen drei identisch)

**Beobachtungen (gemessen):**

1. **Arena**: Ring mit nach innen zeigenden Dreieck-Stacheln, **ein Zahn alle 10°
   (36 Slots)**, Spitzen bei 0.857 R, Band 0.958–1.0 R. Mindestens eine Lücke.
   Ring exakt mittig im 9:16-Frame, **Außendurchmesser ≈ 88.5 % der Bildbreite**.
2. **Hintergrund**: reines Schwarz. Keine Deko, kein Verlauf, kein Rauschen.
3. **Ein einziger aktiver Ball** zur Zeit. Start **in Ruhe**, fällt senkrecht.
4. **Physik**: Schwerkraft **3.37 R/s²**, Spitzentempo ~3 R/s, Abpraller an
   Leichen **elastisch** (Energie erhalten, minimal steigend) → Bewegung erlahmt nie.
5. **Tod**: Berührt der Ball einen Stachel, **friert er als graue Leiche ein**,
   eine Partikelwolke in Ballfarbe hängt ~1 s in der Luft, und **im selben Frame**
   spawnt der nächste Ball am **exakt gleichen Spawnpunkt**.
6. **Leichen sind solide Hindernisse** – sie liegen auf den Stacheln und werden zu
   sicheren Plattformen. Jeder Tod verändert die Zukunft → *Butterfly Effect*.
7. **Der Auslöser**: Nur **Ball #1 startet um ~½ Ballradius seitlich versetzt**
   (gemessen 5–7 px ≈ 0.02–0.028 R in allen drei Videos). Ohne diese winzige
   Asymmetrie würde Ball #2 senkrecht auf Leiche #1 fallen und ewig auf der Stelle
   hüpfen. Genau diese Mini-Abweichung ist der „Schmetterlingsflügelschlag“.
8. **Feste Farbreihenfolge der Bälle**: Hue 0 → 30 → 60 → 120 → 180 → 210 → 270 →
   300 → 330 → **weiß** → (wieder von vorn). Sehr gesättigt (S≈0.9).
9. **Farbzyklus 3.0 s** für alle animierten Farben (Ring bzw. Regenbogen-Rotation).
10. **Dramaturgie** (identisch in allen 3):
    * **Hook**: 1. Tod nach **0.67–0.90 s**, 2. Tod ~1 s später.
    * **Eskalation**: Lebensdauer wächst monoton von ~1 s auf ~7–8 s.
    * **8–10 Tode**, Ausbruch durch eine Lücke bei **41–47 s**.
    * **Finale**: Ring verschwindet/zerspringt, danach 1–1.5 s Ruhe, Ende.
11. **Text**: oben Titel (weiß, ~3.3 % der Breite, bei ~15 % Höhe),
    unten Frage „Did you recognize the music?“ (~88 % Höhe), mittig ein sehr
    dunkler Watermark-Schriftzug (eigener Handle!).

**Hypothesen zur Wirkung (keine Performance-Daten vorhanden):**

* **Sofortiger Payoff in <1 s** + zweites Ereignis nach ~2 s → kein Wegwischen in
  der kritischen ersten Sekunde.
* **Wachsende Lebensdauer = wachsende Spannung**: „schafft es dieser?“. Jeder Ball
  kommt weiter als der vorherige, der Zuschauer will das Ende sehen.
* **Klares Ziel** (die Lücke ist ständig sichtbar) → Hoffnung bei jedem Ball,
  Erlösung beim Ausbruch.
* **Sichtbares Gedächtnis**: Leichen (und Spuren) akkumulieren. Das Bild wird
  über die Zeit komplexer → das letzte Frame ist ein „Kunstwerk“ aus allen Versuchen.
* **Farbreihe als Fortschrittsbalken**: man erkennt intuitiv, wie weit man ist;
  der weiße Ball #10 markiert „eine Runde geschafft“.
* **Musik aus der Physik** (Bildunterschrift „Did you recognize the music?“):
  jede Kollision spielt die nächste Note einer bekannten Melodie → Kommentare
  („Für Elise!“) und Re-Watch, um die Melodie zu hören. *Annahme – die gelieferten
  Aufnahmen haben keinen Ton.*
* **Replay**: Das Ende (leerer Ring weg, Leichen bleiben) und der Anfang (voller
  Ring, ein Ball) sind maximal verschieden → das Video „startet neu“, wenn TikTok
  loopt; der Zuschauer will den Weg noch einmal mit Wissen um das Ende sehen.
* **Hypnotisch**: konstante Farbrotation (3 s), endlose elastische Bewegung,
  keine Kamerabewegung, kein Schnitt.

---

## 3. Regelwerk (verbindlich für neue Videos)

### Komposition / Kamera
| Regel | Wert |
|---|---|
| Format | 1080×1920 (9:16), 60 fps, H.264 yuv420p, CRF 17, AAC 192k |
| Kamera | **statisch**, orthografisch, keine Zooms, keine Schnitte |
| Ringmitte | exakt Bildmitte (x = 50 %, y = 50 %) |
| Ring-Außendurchmesser | 88.5 % der Breite (`ring_diameter_frac`) |
| Titel | y = 15.2 %, Größe 3.25 % der Breite, weiß, fett |
| Unterzeile | y = 87.8 %, Größe 2.65 % der Breite, weiß, normal |
| Hintergrund | #000000 |
| Zeichenreihenfolge | Hintergrund → Watermark → Spuren → Leichen → Ring → Partikel → Ball → Text |

### Geometrie (R-Einheiten)
| Element | Wert |
|---|---|
| Band | 0.958 … 1.0 (Ref 3: 0.968 … 1.0) |
| Spike-Spitzen | 0.857, Basisbreite 82 % des 10°-Slots, gleichschenklig |
| Slots | 36 (10°), Spikes nur dort, wo der ganze Fuß auf festem Ring liegt |
| Lücken | Ref 1: 2×26° bei 0°/180° · Ref 2: 4×18° · Ref 3: 1×28° bei 130° |
| Ballradius | 0.050 (Ref 3: 0.056) |

### Bewegung / Physik
| Regel | Wert |
|---|---|
| Schwerkraft | 3.37 R/s² |
| Startgeschwindigkeit | 0 (aus der Ruhe) |
| Ball #1 | +0.5 Ballradien seitlich versetzt, 0.1 s Halten vor dem Fall |
| Abprall an Leichen | elastisch, e = 1.0 |
| Max. Geschwindigkeit | 3.6 R/s |
| Respawn | im selben Frame, gleicher Spawnpunkt |
| Integration | fester Zeitschritt 1/480 s (deterministisch, keine Zufallsphysik) |

### Farbe / Material
| Element | Regel |
|---|---|
| Ballfarben | Hue 0, 30, 60, 120, 180, 210, 270, 300, 330, weiß – S 0.90, V 0.92 |
| Farbzyklus | 3.0 s / 360° (Ring „cycle“, Regenbogen-Rotation, Spurfarbe) |
| Ring „cycle“ | S 0.62, V 0.97, Start-Hue 278 (lila) |
| Glossy-Ball | Radialverlauf weißlicher Kern → Farbe → 28 % dunkler; Kontur hell; Glow 2.6× Radius |
| Leiche glossy | grau-beige Kugel, helle Kontur · flat: #878787 |
| Spuren | Breite 0.0115 R, Rand Pastell (S 0.38), Kern 55 % Weiß, deckend |
| Tod-Partikel | 60 Stück, Ballfarbe ± Weiß, 0.7–1.5 s, starker Luftwiderstand → „Wolke“ |
| Finale | Ring → 900–1100 Partikel in Ringfarbe, radial nach außen, 0.9–1.8 s |

### Timing / Dramaturgie (Director-Kriterien)
| Kriterium | Ziel |
|---|---|
| Start | Ball #1 hängt 0.5 s still (ruhigerer Einstieg, Wunsch 2026-11; Referenz 0.1 s) |
| 1. Tod | 0.45–2.0 s (Referenz 0.67–0.90 s) |
| Lebensdauern | monoton steigend, Rampe ≈ 1.2, 1.8, 2.8, 3.8, 4.7, 5.5, 6.2, 6.8, 7.3, 7.7 … (Referenzform, auf ~55 s gestreckt) |
| Tode vor Ausbruch | ≥ 9 |
| Längste Lebensdauer | ≤ 11.5 s (sonst Langeweile) |
| Ausbruch | 50.5–60 s, Ziel 55.5 s |
| Nachlauf | 1.6 s nach dem Ausbruch, dann hartes Ende |
| Videolänge | **52–62 s** (Vorgabe; Referenzen waren 42–48 s) |

### Verboten / vermeiden
* Kamerafahrten, Zooms, Schnitte, Hintergründe, Verläufe, Vignetten.
* Mehrere gleichzeitige Bälle (zerstört die „ein Versuch nach dem anderen“-Logik).
* Zufällige Spawnpunkte pro Ball (zerstört den Butterfly-Effekt).
* Gedämpfte Abpraller (Ball käme zur Ruhe → eingefrorenes Bild).
* Spur-Linie vom Todespunkt zum Spawn (Bug-Muster, wird im Renderer verhindert).
* Fremde Marken/Watermarks – nur den eigenen Handle verwenden.

---

## 4. Wie das System das umsetzt

`simulate → direct → render → soundtrack → encode → QA`

* **Physik** (`butterfly/physics.py`): deterministisch, 480 Hz, exakte
  Dreieck-Kollision für Stacheln, Band und Lückenkanten.
* **Director** (`butterfly/director.py`): Die Story ist *emergent* – sie lässt sich
  nicht animieren. Der Director simuliert 1500 Spawnpunkte (Seed-gesteuert) und
  wählt den, dessen Zeitlinie der Referenz-Dramaturgie (Abschnitt 3) am nächsten
  kommt. Gleicher Seed = gleiches Video. Andere Seeds = neue Videos mit derselben DNA.
* **Renderer** (`butterfly/render.py`): Cairo, antialiased, Spuren auf einer
  persistenten Ebene (nur neue Segmente pro Frame → schnell).
* **Audio** (`butterfly/audio.py`): jede Kollision = nächste Note (gemeinfreie
  Melodien: Für Elise, Ode an die Freude, Halle des Bergkönigs), Tod = tiefe
  Oktave + „Pop“, Ausbruch = Arpeggio + Rauschen.
* **QA** (`tools/qa.py`): misst das fertige Video mit denselben Werkzeugen wie die
  Referenzen (Hook, Eskalation, Farbreihe, Schwerkraft, Layout, schwarze/eingefrorene
  Frames, Audio, Länge) und erzeugt einen Kontaktbogen.

Ergebnis der Renders mit Seed 7 (gemessen von `tools/qa.py` im fertigen MP4):

| Preset | 1. Tod | Lebensdauern (s) | Ausbruch | Schwerkraft |
|---|---|---|---|---|
| neon_trails | 0.88 s | 0.88 1.82 3.45 4.08 4.59 5.31 5.80 7.69 | 42.9 s | 3.38 |
| mono_gear | 0.90 s | 0.90 1.17 1.73 1.98 3.92 4.47 4.91 7.27 … | 42.9 s | 3.41 |
| rainbow_ring | 0.95 s | 0.95 1.50 2.12 3.78 4.18 4.39 5.13 6.45 … | 44.5 s | 3.35 |

![neon_trails](img/neon_trails.png)
![mono_gear](img/mono_gear.png)
![rainbow_ring](img/rainbow_ring.png)
![crystal_duo](img/crystal_duo.png)

---

## 5. Eigene Looks (nur Optik ändern)

Neue Looks verändern **nur** Farben/Formen, nie die Mechanik-DNA (Spawnlogik,
Physik, Farbreihe als Fortschritt, Dramaturgie). Beispiel `presets/crystal_duo.json`:

* **Stacheln „crystal“**: abwechselnd lang (0.835 R) / kurz (0.885 R), facettiert –
  linke Facette aufgehellt, rechte abgedunkelt, heller Grat. Kollision nutzt exakt
  dieselben Dreiecke (`arena.spike_tip_alt`), Optik und Physik stimmen überein.
* **Ring „duo“**: Cyan (188) ↔ Magenta (318) Verlauf, der mit dem 3-s-Zyklus um den
  Ring fließt (`style.ring_mode = "duo"`, `style.duo_hues`).
* **Neue Ballpalette** in Regenbogen-Reihenfolge (bleibt als Fortschrittsanzeige
  lesbar): 345, 18, 45, 85, 155, 195, 228, 262, 292, weiß.

`presets/meow_sunset.json`: gleiche Kristall-Stacheln, aber eigene Stachelfarben
(`spike_mode "alt"`: lange = Gold 44, kurze = Koralle 8, leichtes Schimmern) auf
Indigo↔Violett-Ring; Candy-Palette 5, 25, 52, 78, 140, 175, 205, 250, 300, weiß (S 0.75).
Ton: eigenes Sample (`assets/sounds/deep_meow.mp3`) bei jedem Bounce, auf die
Melodie-Noten gestimmt (Resampling, max. ±9 Halbtöne), wird beim nächsten Bounce
ausgeblendet, damit schnelle Bounce-Ketten klar bleiben; Ausbruch = steigender Meow-Dreiklang.

`presets/aurora_pulse.json`: Mint↔Himmelblau-Ring, Kristall-Stacheln Violett/Pink,
Neon-Palette (S 1.0). Optionale Effekte (`style.fx_*`, rein optisch):
* `fx_shockwave` – Ring in Ballfarbe wächst beim Bounce auf ~3.7 Ballradien (0.42 s, ease-out)
* `fx_corpse_flash` – getroffene graue Kugel glüht 0.45 s in der Ballfarbe auf
* `fx_ring_flash` – Ring/Stacheln blitzen beim Tod Richtung Weiß (Abklingzeit 0.12 s)
* `fx_comet_tail` – leuchtender Schweif der letzten N Sekunden statt fester Spuren

### Länge & Einstieg (Stand 2026-11-28)
* Videolänge **32–38 s** (`director.length`, Ziel 35 s), ≥ 7 Tode, max. 8.5 s pro Ball.
* **Direkter Einstieg**: Video beginnt 0.15 s vor dem 3. Treffer (`video.start_after_hits` = 2).
  Leichen, Partikel, Effekte und Ton der Zeit davor werden im Hintergrund berechnet,
  der Ton läuft also ohne Bruch weiter. QA prüft Farben ab dem ersten sichtbaren Ball.

### Referenz 4 – Bildschirmaufnahme (2026-11-29)
Original im Regenbogen-Ring-Stil, mit Ton. Gemessen (Ausschnitt auf den Ring zugeschnitten,
TikTok-UI ausgeblendet): Schwerkraft 3.47 R/s², Spawn (−0.21, −0.47), Ball 0.056 R, Scheitel nach
jedem Abprall ≈ −0.51 R (Energie erhalten), Leben 6–8 s, ~0.3 s Musik pro Bounce, Tod = kurzer Knall.
Ablauf: Ausbruch unten links → 1.2 s Zerfall → kompletter Neustart (roter Ball, erster Ball versetzt)
→ die Aufnahme loopt. Umsetzung: `video.loop_restart` hängt den Anfang des eigenen Laufs bis zum
Einstiegsframe an → letzter und erster Frame sind direkte Nachbarn (gemessen: Bilddifferenz wie
zwischen zwei normalen Frames).

### Viralitäts-Hebel, die das System steuern kann (Hypothesen, keine Garantie)
* **Beinahe-Ausbrüche**: Die Physik zählt Bälle, die in der Lückenöffnung waren
  und trotzdem sterben (`near_misses`). Mit `director.near_miss_weight` (z. B. 1.5)
  bevorzugt der Director Storys mit vielen „so knapp!“-Momenten.
* **Kurzer Nachlauf** (`video.tail_after_escape` 1.0 s) → schnellerer Loop-Neustart.
* **Wiedererkennbarer Meme-Sound**: `audio.pitch_range` begrenzt die Umstimmung
  (z. B. ±5 Halbtöne), damit der Sound erkennbar bleibt und trotzdem Melodie spielt.
* **Kommentar-Frage** in Bild („Did you recognize the music?“) und Beschreibung.

QA liest Palette, Längenfenster und Hook-Fenster aus dem Render-Report,
eigene Paletten werden also korrekt geprüft.

## 6. Neue Referenzen einarbeiten (Lernschleife)

1. `python3 tools/analyze_reference.py neue_ref.mov --sheet`
2. Werte mit Tabelle in Abschnitt 0 vergleichen. Weicht etwas *systematisch* ab
   (z. B. andere Schwerkraft, andere Lückenzahl), als neues Preset in
   `presets/<name>.json` anlegen – **nur die Abweichungen** eintragen.
3. Wenn eine Abweichung in *allen* neuen Referenzen auftaucht → `DEFAULTS` in
   `butterfly/config.py` ändern und diese Datei aktualisieren.
4. Rendern, `tools/qa.py` laufen lassen, Kontaktbogen ansehen.
