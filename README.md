# 1mio – Butterfly-Effect Ball Video Generator

Erzeugt vertikale Kurzvideos (1080×1920, 60 fps, mit Ton) im Stil der drei
Referenzvideos: Ein Ball fällt in einen Stachelring, stirbt, wird zur grauen
Plattform – jeder Tod verändert den nächsten Versuch, bis ein Ball durch die
Lücke entkommt und der Ring zerspringt.

Die komplette Analyse der Referenzen und das verbindliche Regelwerk stehen in
**[docs/VISUAL_DNA.md](docs/VISUAL_DNA.md)**.

## Setup
```bash
pip install -r requirements.txt     # numpy, pycairo  (+ ffmpeg im PATH)
pip install scipy                   # nur für tools/qa.py und tools/analyze_reference.py
```

## Rendern
```bash
python3 render_video.py --preset neon_trails            # Referenz 1-Stil
python3 render_video.py --preset mono_gear              # Referenz 2-Stil
python3 render_video.py --preset rainbow_ring           # Referenz 3-Stil
python3 render_video.py --preset crystal_duo            # eigener Look: Kristall-Stacheln, Cyan/Magenta
python3 render_video.py --preset meow_sunset            # Gold/Koralle-Stacheln, Candy-Bälle, Meow bei jedem Bounce
python3 render_video.py --preset aurora_pulse           # Aurora-Farben + Effekte (Schockwellen, Kometenschweif)
python3 render_video.py --preset fahh_ember             # Glut-Farben + Effekte, 'Fahh'-Sound bei jedem Bounce
python3 render_video.py --preset rizz_toxic             # Toxic-Farben, RIZZ-Sound, viele Beinahe-Ausbrüche
python3 render_video.py --preset frost_bite             # Eis-Ring, rote Zähne, RIZZ, 32-38 s mit direktem Einstieg
python3 render_video.py --all                           # alle Presets
python3 render_video.py --preset neon_trails --seed 12  # neue Story, gleiche DNA
python3 render_video.py --preset mono_gear --preview    # schnell: 540x960/30fps, identische Story
```
Eigener Bounce-Sound: im Preset `audio.bounce_sample` (Pfad zu mp3/wav) setzen,
`audio.bounce_sample_mode` = `pitched` (auf die Melodie gestimmt) oder `plain` (Originalton).

Optionen: `--melody fur_elise|ode_to_joy|mountain_king`, `--title "..."`,
`--bottom "..."` (leer = ausblenden), `--watermark "@deinhandle"`, `--no-audio`,
`--seconds N`, `--spawn X Y` (Director überspringen), `--out pfad.mp4`.

Ausgabe: `output/<preset>_s<seed>.mp4` + `.json` (Story-Report: Spawn, Todeszeiten,
Ausbruch, Anzahl Noten) + `_caption.txt` (Post-Beschreibung mit 5 Hashtags, nie
wiederholt – Verlauf in `captions/history.json`). Das MP4 wird erst nach erfolgreichem Encoding an seinen
Platz verschoben – es entstehen keine halben Dateien.

## Format 2: Escape the Rings
```bash
python3 render_rings.py rings_solo rings_duel rings_grow
```
Siehe [docs/RINGS_FORMAT.md](docs/RINGS_FORMAT.md).

## Format 3: 15-s-Satisfying-Tests
```bash
python3 render_satisfying.py
```
Siehe [docs/SATISFYING_TESTS.md](docs/SATISFYING_TESTS.md).

## Qualitätskontrolle
```bash
python3 tools/qa.py output/*.mp4          # PASS/FAIL je Check + Kontaktbogen *_sheet.png
python3 -m unittest discover -s tests     # schnelle Determinismus-/Physik-Tests
python3 tools/analyze_reference.py ref.mov --sheet   # neue Referenz vermessen
```

## Aufbau
```
butterfly/config.py     DEFAULTS = gemessene Visual DNA (eine Quelle der Wahrheit)
butterfly/physics.py    deterministische Simulation (480 Hz)
butterfly/director.py   sucht den Spawnpunkt, dessen Story der Referenz-Dramaturgie entspricht
butterfly/render.py     Cairo-Renderer (Ring, Spikes, Bälle, Leichen, Spuren, Partikel, Text)
butterfly/audio.py      Kollision = nächste Note einer gemeinfreien Melodie
butterfly/pipeline.py   simulate → direct → render → audio → ffmpeg (atomar)
butterfly/analysis.py   Videomessung (für Referenzen und QA)
presets/*.json          nur Abweichungen von DEFAULTS je Stil
tools/qa.py             Qualitäts-Gate für fertige Videos
tools/analyze_reference.py  Reverse-Engineering neuer Referenzen
```

## Neues Preset
Kopiere ein Preset, ändere nur, was abweichen soll (z. B. `arena.gaps`,
`style.ring_mode`, `colors.ball_hues`). Der Director sorgt automatisch dafür,
dass direkter Einstieg (Start vor dem 3. Treffer), Eskalation und Videolänge 32–38 s eingehalten werden –
meldet er `WARNING`, erfüllt kein Spawnpunkt die Kriterien (dann Seed oder
Geometrie ändern).
