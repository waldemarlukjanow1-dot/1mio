# Projektregeln

## Jedes erstellte Video bekommt eine Beschreibung (dauerhafte Anweisung)
- Zu **jedem** Video, das erstellt wird, gehört eine passende Beschreibung mit
  **genau 5 Hashtags**.
- Die Beschreibung muss **jedes Mal anders** sein (Text und Hashtag-Kombination).
- Umsetzung: `render_video.py` erzeugt sie automatisch (`butterfly/caption.py`)
  aus der tatsächlichen Story des Videos (Anzahl Bälle, Ausbruchssekunde,
  Melodie, Look) und schreibt `output/<video>_caption.txt`.
- `captions/history.json` speichert alle bisherigen Beschreibungen und verhindert
  Wiederholungen → **immer mitcommitten**.
- Beim Abliefern eines Videos die Beschreibung immer auch im Chat mitliefern.

## Video-Vorgaben
- Länge **32–38 s** (Stand 2026-11-28; vorher 52–62 s). Regelwerk: `docs/VISUAL_DNA.md`.
- **Direkter Einstieg**: Das Video startet 0,15 s vor dem 3. Treffer (Bounce oder Tod),
  also so, wie `rizz_toxic_s66` bei 0:03 aussieht. Die Zeit davor wird nur im Hintergrund
  simuliert (`video.start_after_hits` = 2, `video.start_lead` = 0.15).
- Zuletzt gewünschter Bounce-Sound: „Jupiter“-Stimme `assets/sounds/jupiter_voice.wav` (Stand 2026-11-29).
- **Song-Modus** (`audio.song` + `audio.song_note_mode`): jeder Bounce spielt genau den
  nächsten **Ton** des Songs (automatische Ton-Erkennung, ~0,19 s), ein Tod startet den Song neu.
  Simulation dafür 1,35× schneller (`physics.time_scale`).
- **Referenz 4** (Bildschirmaufnahme 2026-11-29, `presets/elevator_loop.json`): Ballkurve in
  Originalgeschwindigkeit (Schwerkraft gemessen 3,47 R/s², kein time_scale), eine Lücke unten links,
  Spawn nahe (−0,21/−0,47) → hohe Bögen, Leben bis ~8 s; ~0,3 s Song pro Bounce;
  Ablauf: Ausbruch → 1,2 s Zerfall → Neustart von vorn bis zum Einstiegsframe = nahtlose Schleife
  (`video.loop_restart`). `assets/sounds/elevator_music.mp3` (3:10) ist in ~4 Abschnitte
  à ~47 s geteilt → je Video ein eigener `audio.song_start` (0.48 / 47.5 / 95 / 142.5).
  Musik von Kevin MacLeod (CC BY 4.0) → Credit-Zeile steht automatisch in der Beschreibung.
- **Ein-Ton-Variante** (`audio.melody_source`, z. B. `presets/feelgood_tones.json`): die Lead-Melodie
  wird automatisch aus dem Song transkribiert, jeder Bounce spielt EINEN klaren Ton davon,
  ein Tod startet die Melodie neu (`audio.melody_reset_on_death`).
- **Stimm-Sound** (`presets/jupiter_orbit.json`): „Jupiter“ (Piper TTS, Stimme `en_US-joe-medium`,
  CC0) bei jedem Bounce, Originalhöhe (`bounce_sample_mode: plain`), nie abgeschnitten
  (`bounce_sample_cut: false`), Beschreibung ohne Musik-Sätze (`caption_music: false`).
  Herkunft/Lizenz aller Sounds: `assets/sounds/README.md`.
- **Format 2 „Escape the Rings“** (Test 2026-11-29, 15-s-Tests): `render_rings.py` + `butterfly/rings.py`,
  Presets `rings_solo` / `rings_duel` / `rings_grow`, Doku `docs/RINGS_FORMAT.md`.
  `tools/qa.py` ist für Format 1 – Ring-Videos per Kontaktbogen + ffprobe prüfen.
  **Favorit des Nutzers: Duell** → `presets/rings_battle.json` (38–45 s, Harfe, Plopp, Gewinner-Sound,
  kein Zähler, kleiner farbiger Titel, Ringe öffnen sich nacheinander = spannendes Battle).
  Aktueller Bounce-Sound fürs Duell: `assets/sounds/plop.wav` (Nutzer-Plop, auf die Melodie gestimmt,
  `audio.bounce_voice: sample`), Ring weg = gleicher Plop eine Oktave tiefer (`presets/rings_battle_plop.json`).
- **Abwechslung (2026-11-30)**: Aufrufe fielen auf 100–200 → nicht mehrmals hintereinander dieselbe Vorlage
  nur umgefärbt posten. Form (Kreis/Sechseck `rings.sides`), Hintergrund, Ball-Stil, Titeltext, Melodie
  und Sound pro Video variieren. Neueste Varianten: `presets/hex_battle.json`, `presets/circle_coral_mint.json`, `presets/xmas_octagon.json` (Achtecke + Schnee + Jingle Bells),
  `presets/circle_rush.json` (nur Kreise, Anfang schnell → Ende spannend via `director.interval_ramp`).
  Ende „sped up“: `audio.winner_speed` (1.3 = Gewinner-Sound schneller + höher).
  **Neue Sounds (2026-12-14)**: `presets/rings_battle_sunset_kalimba.json` – Kalimba-Bounce (`bounce_voice: kalimba`),
  Kristall-Klirren beim Ringbruch (`break_sound: crystal`), Kalimba-Fanfare (`winner_sound: fanfare`), Menuett in G; alles synthetisiert.
- **Format 3 – 15-s-Satisfying-Tests** (2026-12-05): `render_satisfying.py` + `butterfly/satisfy/`
  (precision = Kachel-Sortiernetz, galton = Galton-Brett-Physik, marbling = Ebru-Marmorierung),
  exakt 900 Frames, nahtloser Loop; Auswertung `docs/SATISFYING_TESTS.md`.
  **Plinko-Pyramide** (Nutzerwunsch nach Video 2): `butterfly/satisfy/plinko.py`, 24 Felder
  x100 x75 x50 x30 x10 x9 x8 x7 x6 x5 x0 x0 | x0 x0 x5 … x100, immer nur 1 Ball, nächster erst nach Landung,
  Score oben. Director wählt pro Ball echte Physik-Würfe aus einer Bibliothek (Mitte → Rand → x100-Finale).
  **Plinko-Kettenreaktion** (`butterfly/satisfy/plinko_multi.py`, 43 s): Feldwert = neue Bälle
  (100 50 25 15 10 5 3 2 1 1 0 0 | 0 0 1 1 2 3 5 10 15 25 50 100), Start 3 Bälle, „BALLS LEFT“-Zähler,
  Spannungskurve (`target_queue`: erst 1–2 bzw. 0 mit letztem Ball unterwegs, dann Wachstum, x100 bei ~32 s),
  danach natürliche Verteilung; langsamer Fall ~3,3 s; dunkle Neon-Galaxie.
  **Plinko v2 (aktuell)** `butterfly/satisfy/plinko_chain.py`: KEINE Nullen (Mitte = 1), Bälle starten
  NUR bei einer Landung – Feld N schickt genau N Bälle (Salve ab dem Landeframe), Start 1 Ball,
  kleine Kugeln (R 6), Zähler „BALLS“ = alle losgeschickten Bälle; Regel wird im Test exakt geprüft.
  **Plinko Sunset** (`plinko_sunset.py`, 40 s, nach 0-Aufrufe-Video): **TikTok-Sicherheitszonen** –
  Brett x 140–940 (rechts frei für Like/Kommentar/Teilen), Felder enden y 1468 (Bildunterschrift ab ~1500),
  Zähler unter der oberen Leiste; Einstieg mitten im ersten Fall (erste Landung ~1 s), zwei x100 (22 s, 29 s).
  Ab jetzt bei ALLEN Formaten diese Sicherheitszonen einhalten.
- Nach jedem Render `python3 tools/qa.py <video>` ausführen und den Kontaktbogen ansehen.
- **Format 4 – Ball-Parkour** (2026-12-10, 15-s-Proben): `render_parkour.py 2d|3d` + `butterfly/parkour/`
  (2D: pymunk „Domino Drop Tower“; 3D: moderngl/EGL „Neon Rail Run“ mit Rollphysik, Steilkurven, Looping,
  Pendel, Sprung in Becher). System, Bewertung, Quellen, Lernspeicher: `docs/PARKOUR_SYSTEM.md` –
  nach Nutzer-Feedback dort den Feedback-Log ergänzen. Ausgabe-Namen `NN_Titel.mp4`.
  **Volles Video (Nutzerwunsch 2026-12-10)**: `render_parkour_film.py` (3D, 39–48 s, `course3d.py` + `film3d.py`):
  Varianten: `neon_gauntlet` (03), `sunset_sprint` (04) – Aufruf `render_parkour_film.py <name> <variante>`;
  öfter kurz in **2D** wechseln (orthografische Seiten-/Draufsicht), sofortiger Hook, nicht alles vorwegnehmen,
  **keine Schrift im Video**, **leise Sounds** (auch am Ziel), Kugel matt (wenig Spiegelung).
- **Format 5 – Jingle Wall** (2026-12-11, nach Referenz-Bildschirmaufnahme): `render_wallrun.py [name] [preset]`
  + `butterfly/parkour/wallrun.py` (musikgesteuerter Planer: jede Melodie-Note = ein Aufprall, Balken werden
  exakt dorthin gesetzt, wo der Ball zur Notenzeit ist; unabhängige Physik-Verifikation) + `wallrender.py`
  (cremefarbene Wand, verschneite Farbbalken, Glasmurmel, Fensterlicht, Deko, Geschenkbox-Finale, Kamera ohne Schnitte).
  Preset `presets/wallrun_jingle.json`, Doku + QC: `docs/WALLRUN_SYSTEM.md`. Jingle Bells = gemeinfrei, selbst synthetisiert.
- **Format 6 – Pendelwelle** (2026-12-11, „komplett neues Konzept“): `render_pendulum.py [name] [preset]` +
  `butterfly/pendulum/` (exakte Pendelphysik mit elliptischen Funktionen, RK4-Verifikation; 16 Leuchtkugeln,
  Pendel k macht in 42 s genau 16+k Schwingungen → nahtlose Schleife; Lichtschranke spielt Pentatonik-Ton je Durchgang).
  Preset `presets/pendulum_wave.json`, Doku + QC `docs/PENDULUM_SYSTEM.md`. Dunkles Studio, Draufsicht schräg.
