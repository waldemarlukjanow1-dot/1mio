# Format 3 – Satisfying-Testlauf (2026-12-05)

`python3 render_satisfying.py` → `output/Testvideo_0{1,2,3}_*.mp4`
Alle: 1080×1920, 60 fps, **exakt 900 Frames = 15,000 s**, H.264 + AAC, nahtloser Loop
(gemessen: Bildsprung letzter → erster Frame kleiner als zwischen zwei normalen Frames:
0,39 / 1,30 / 0,51 gegenüber 4,07 / 1,53 / 0,90). Ton: alles selbst synthetisiert, keine fremde Musik.
Audio ist ebenfalls geloopt (Nachhall am Ende wird auf den Anfang gefaltet).

## Recherche – was ich übernommen habe
Belastbare Daten speziell zu Satisfying-Videos gibt es kaum (die meisten Quellen sind Tool-Anbieter-Blogs).
Was sich über mehrere Quellen deckt und hier umgesetzt ist:
* **Entscheidung in ~2–3 s** → jedes Video startet mitten in der Bewegung (kein Intro).
* **Loop statt Ende** – der letzte Frame soll den Replay „belohnen“ → alle drei loopen nahtlos.
* **Rhythmus / Wiederholung / Symmetrie** wirken meditativ → Raster, Sortier-Takt, Tropfen-Rhythmus.
* **Plattform-Trend: Watch-Time und Completion zählen** → Höhepunkt bei 11–14 s, nicht vorne.
* **Ruhige, aufgeräumte Eröffnung** – keine Texte, keine Labels.

## Die drei Videos
| # | Idee | Satisfying-Kern | Hook (0–2 s) | Höhepunkt | Loop |
|---|---|---|---|---|---|
| 01 Perfect Precision | 112 glänzende 3D-Kacheln sortieren sich per **Sortiernetz** – alle Tausche eines Schritts gleichzeitig, erst alle Zeilen, dann alle Spalten – zum perfekten Regenbogen | Perfekte Synchronität, nichts ist zufällig, „alles passt“; Klick-Cluster beim Aufsetzen, Marimba steigt pro Schritt | Chaos-Raster, das sich sofort im Takt bewegt | 9,1 s Einrasten (Thunk), zwei Lichtwellen | Diagonaler Karten-Flip zeigt das Chaos = Frame 0 |
| 02 Mesmerizing Physics | **Galton-Brett**: 900 Glasmurmeln, 136 Stahlstifte, echte Impuls-Physik (480 Hz). Die Glockenkurve entsteht von selbst | Glaubwürdige Physik, Gewimmel → Ordnung; jeder Stifttreffer klingt (links tief, rechts hoch, pentatonisch) | Murmelregen schon mitten im Stiftfeld | Leuchtende Gauß-Kurve legt sich exakt über den Haufen | Boden klappt auf, Murmeln fallen raus, voller Trichter fährt ein, Boden schließt |
| 03 Unexpected Satisfying | **Ebru-Marmorierung**: Farbtropfen auf Wasser schieben sich zu Ringen, Stahlkamm zieht Federn, Wirbel dreht alles zur Galaxie, **Papier hebt den Druck ab** | Exakte „mathematische Marmorierung“ (jede Operation umkehrbar → gestochen scharf), Verwandlung Kreis → Feder → Galaxie, Überraschung Papier | Tropfen-Plops im Takt, sofort Kreise | Wirbel (9–12 s) + Papierdruck | Papier hebt ab → sauberes Wasser, die ersten Tropfen fallen |

## Technische Erkenntnisse (für die nächste Runde)
* Galton-Brett: Ohne Rollwiderstand im Stiftfeld war die Verteilung fast **gleichmäßig** (Murmeln
  springen mehrere Spalten). Echte Bretter sind geneigt → `BOARD_DRAG = 7/s` ⇒ saubere Glocke
  (2, 3, 4, 21, 36, 70, 111, 128, 135, 130, 119, 75, 45, 15, 2, 3, 1). Trichter-Öffnung nach Beverloo
  so gewählt, dass er in ~7 s leer läuft.
* Marmorierung: Kamm-Zinken müssen **summiert** werden (alle ziehen gleichzeitig) – „nächster Zinken“
  erzeugt hässliche Sägezähne. Rechnet in 540×960 und wird skaliert (weiche Tusche-Kanten, 0,26 s/Frame).
* Kacheln: Sprite-Cache für ruhende Kacheln → 0,015 s/Frame statt 0,54 s.

## Meine Einschätzung (Hypothese – echte Zahlen liefert erst TikTok)
| Kriterium (1–5) | 01 Precision | 02 Physics | 03 Marbling |
|---|---|---|---|
| Satisfying-Faktor | 4 | 5 | 5 |
| Bis zum Ende schauen | 4 (Flip-Payoff) | 5 (Kurve am Schluss) | 5 (Papier-Überraschung) |
| Replay-Potenzial | 4 | 4 | 5 |
| Visuelle Einzigartigkeit | 3 | 4 | 5 |
| Hook-Stärke | 4 | 5 | 3 (startet mit 2 Tropfen) |
| Loop-Qualität | 5 | 5 | 5 |

**Stärkstes Video: 03 Marbling** – es sieht aus wie nichts anderes im Feed, verwandelt sich dreimal
(Ringe → Federn → Galaxie) und hat mit dem Papier ein echtes „Ohhh“-Ende, das man nochmal sehen will.
Schwäche: der Hook ist der ruhigste der drei.
**Sicherster Kandidat für Reichweite: 02 Galton** – sofort Gewimmel, jeder versteht es, Kommentar-Potenzial
(„Mathe-Unterricht hätte so sein sollen“).

**Nächste Runde weiterentwickeln:** die Marmorierung als Serie – jede Folge ein anderes Muster
(Blume, Herz, Pfauenauge, Initialen aus dem Kommentar), mit stärkerem Hook (Video startet bei schon
halb gefülltem Wasser) und einem anderen Endmotiv auf dem Papier. Als Kontrolle Galton-Varianten
(andere Stiftmuster, „welche Farbe gewinnt“).
