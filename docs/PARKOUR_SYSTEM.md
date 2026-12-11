# Format 4 – Ball-Parkour (Master-System)

Stand 2026-12-10 · Probe: 2 × 15 s (2D + 3D). Render: `python3 render_parkour.py 2d|3d`.

## Recherche (ehrlich: keine Aufrufzahlen erfunden)
Belegt aus Artikeln, nicht aus eigenen TikTok-Daten:
- Murmelbahnen wirken über **vorhersehbares Chaos + Ursache-Wirkung** (Kettenreaktionen) –
  Beispiel Kaplamino ([WeTransfer WePresent](https://wepresent.wetransfer.com/stories/kaplamino-marble-runs),
  [KSL](https://www.ksl.com/article/46395098/have-you-seen-this-this-aint-your-childhood-marble-run)).
- **Hypnotische Masse / ASMR-Rollgeräusche** ([Bustle – 11,000 marbles](https://www.bustle.com/articles/87286-11000-marbles-rolling-together-is-the-most-weirdly-satisfying-thing-youll-see-today-video),
  [Bustle – bottle-rolling ASMR](https://www.bustle.com/life/bottle-rolling-videos-tiktok-psychology-asmr),
  [80.lv – satisfying 3D marble runs](https://80.lv/articles/satisfying-marble-run-3d-simulations-to-soothe-your-adhd),
  [BlenderNation – relaxing marble journey](https://www.blendernation.com/2025/09/11/video-relaxing-marble-journey/)).
- **Spannung / Wettkampf** (Marble-Races) ([VICE](https://www.vice.com/en/article/inside-the-hypnotic-world-of-youtube-marble-racers),
  [Daily Dot](https://dailydot.com/marble-run-youtube-videos), [Nerdbot 2026](https://nerdbot.com/2026/09/08/why-the-internet-cannot-stop-watching-marble-runs-and-falling-balls/)).
- **Hook in den ersten Sekunden + nahtlose Loops** ([dev.to – hook engineering](https://dev.to/bulkdl/hook-engineering-the-science-of-the-first-3-seconds-in-short-form-video-2026-2jp9),
  [dev.to – loop psychology](https://dev.to/tvscnvideo/why-are-oddly-satisfying-videos-so-addictive-the-psychology-behind-relaxing-loop-videos-5a13)).

## 10 Konzepte (Auswahl begründet)
| # | Konzept | Hook | Physik-Glaubwürdigkeit | Aufwand | gewählt |
|---|---|---|---|---|---|
| 1 | Domino Drop Tower (2D) | Hammer verfehlt knapp | echte Starrkörper (pymunk) | mittel | **2D** |
| 2 | Neon Rail Run (3D) | steiler Drop, Chrom-Kugel | Rollphysik + Steilkurven + Looping | hoch | **3D** |
| 3 | Glas-Spirale mit Booster | Spirale | mittel | mittel | |
| 4 | Zahnrad-Aufzug-Labyrinth | Mechanik | gut | hoch | |
| 5 | Falltür-Roulette | Zufall | gut | mittel | |
| 6 | Magnet-Sprung | Wow | schwach (Magnet schwer glaubhaft) | mittel | |
| 7 | Trampolin-Treppe | Rhythmus | gut | niedrig | |
| 8 | Split & Merge Race | Wettkampf | gut | mittel | |
| 9 | Schmelzende Brücke | Spannung | schwer glaubhaft | hoch | |
| 10 | Rückwärts-Förderband | Paradox | mittel | mittel | |

## Technik
**2D** (`butterfly/parkour/level2d.py`, `render2d.py`): pymunk (8 Substeps/Frame), Kollisions-Events → Sound
(Metall-Ticks nach Impuls, Domino-Klicks steigen als Dur-Tonleiter, Rollrauschen nach Geschwindigkeit,
Hammer-Wusch). Becher wird **aus der echten Flugbahn platziert** (`design_cup`), Hammer-Phase so, dass er
6,6 px über der Kugel durchschwingt (0 Treffer, geprüft). Zeitlupe 0,42× über dem Sprung, Kamera
gaussgeglättet (folgt x/y), Zoom in der Zeitlupe, Peitschenschwenk + Bewegungsunschärfe zurück zum
ersten Bild (Welt-Reset unter der Unschärfe). Blueprint-Look, Welt-x → Bild-x 150–960 (Sicherheitszone).

**3D** (`butterfly/parkour/track3d.py`, `render3d.py`): Strecke per 3D-Turtle (C1-glatt), Rollen ohne
Gleiten a = 5/7·g·sin θ − Rollwiderstand − Luftwiderstand, **Querneigung der Kurven aus der echten
Geschwindigkeit iteriert** (wie Velodrom, max. 64°), Normalkraft überall > 0 geprüft (Looping hält),
Flug ballistisch, Becher mit echten Wand-/Bodenkollisionen (Kugel springt bis knapp unter den Rand).
OpenGL über EGL (llvmpipe): Shadow-Map 2048² (PCF), prozedurale Umgebungsreflexion (Chrom),
Neon-Emission + 2-stufiger Bloom, ACES, 4× MSAA, Funken als Additiv-Punkte. Kamera = gemischte
Einstellungen (Verfolger auf der Bahn hinter der Kugel, Looping-Seitenansicht, harter Schnitt zur
tiefen Pendel-Fahrt, Sprung-Dolly auf den Becher, Orbit). ~0,2 s/Frame → 3,3 min pro Video.

## Interne Bewertung der Proben (ehrlich)
| Kriterium (Gewicht) | 2D Domino Drop Tower | 3D Neon Rail Run |
|---|---|---|
| Hook 0–0,5 s (15) | 10 – Hammer kommt sofort, Beinahe-Treffer erst bei 0,65 s | 12 – Drop + Titelfrage |
| Steigerung (15) | 13 | 13 |
| Höhepunkt 10–14 s (15) | 13 – Zeitlupe, Landung 11,8 s | 13 – Zeitlupe, Landung 12,2 s |
| Physik glaubwürdig (15) | 15 | 14 |
| Optik (10) | 7 | 9 |
| Sound (10) | 7 | 8 |
| Loop (10) | 9 | 9 |
| Sicherheitszonen/Lesbarkeit (10) | 9 | 8 |
| **Summe** | **83/100** | **86/100** |

## Verbesserungen für die nächste Runde (Lernspeicher – nach Feedback ergänzen)
- 2D: Beinahe-Treffer früher (≤ 0,4 s) und größer zeigen (Zoom auf Hammer), mehr Tiefe im Hintergrund,
  Becher-Landung mit kleinem Rand-Wackeln.
- 3D: Kugel am Start in eine Startrampe mit Tor setzen (Bild 0 ruhiger), Becher-Material goldener,
  Pendel noch näher (≤ 0,1 s), optional zweite Kugel als Rennen (Konzept 8).
- Beide: Aufrufe/Verweildauer nach dem Posten hier eintragen → Gewichte der Bewertung anpassen.
- Feedback-Log:
  - 2026-12-10 (Probe): **3D gefällt**. Besonders gut: der kurze Wechsel zu „2D“ (Looping-Seitenansicht) →
    öfter einbauen. Wünsche für das volle Video: 39–48 s, sofortiger Hook, nicht alles vorwegnehmen,
    **keine Schrift**, **leise Sounds** (auch am Ziel; Nutzer legt oft Musik darunter), Kugel weniger spiegelnd.

## Volles Video (Format 4, v1) – `render_parkour_film.py`
- Kurs `butterfly/parkour/course3d.py`: 3 Schienen, verbunden durch echte Sprünge (nächste Schiene startet
  tangential auf der Flugbahn). Elemente: Klinge im 1. Sekundenbruchteil, Abwärts-Spirale 360°, Sprung 1,
  Looping, Kettenlift (Mitnehmer, trägt über die Kuppe), Zickzack-Wand, Sprung 2, Wellen, 3-Klingen-Parcours,
  S-Steilkurven, Lift 2, große Abfahrt, Looping 2, Final-Sprung in Becher (Zeitlupe). Normalkraft überall > 0.
- Renderer `film3d.py`: harte Schnitte zwischen 3D-Kameras und **2D-Einstellungen** (orthografisch seitlich /
  von oben mit Schnittebene, damit nichts die Kugel verdeckt): Spirale (oben), Sprung 1, Looping, Lift,
  Zickzack, Looping 2. Becher erst im Finale sichtbar. Matte Keramik-Kugel mit Ringen (u_reflect 0.35).
- Ton leise (Peak 0.42, keine lauten Treffer, Ziel = leises Klopfen + zwei zarte Glasklänge).

## Variante 2 „Sunset Sprint“ (04, 2026-12-11) – `render_parkour_film.py <name> sunset_sprint`
- Varianten-System: `film3d.VARIANTS` (Kurs + Start + v0 + Theme + Shotliste + Zeitlupen). Themes `NEON` / `SUNSET`
  in `film3d.py`, Kurs `course3d.COURSE_SUNSET`. Neue Variante = neuer Kurs + Theme + `make_shots_*` eintragen.
- Look: Abendhimmel (violett → gold), Porzellan-Schiene, türkise Neonkanten, dunkelblaue Kugel mit Goldringen,
  türkiser Becher. Hook: 2D-Seitenansicht, Sprung schon nach 1,2 s. Danach Klingenpaar, Doppel-Looping (2D),
  Lift, Spirale (2D von oben), Sprung 2 (2D, Zeitlupe), 4-Klingen-Gasse, Lift 2, Steilabfahrt, Finalsprung in Becher.
- Nächstes Video wieder anderen Kurs/Look wählen (Abwechslungsregel).
