# Format 5 – „Jingle Wall“ (musikalischer Wand-Parkour)

Aufruf: `python3 render_wallrun.py <NN_Name> [presets/wallrun_jingle.json] [--frames N]`
Code: `butterfly/parkour/wallrun.py` (Musik → Strecke → Physik → Prüfung),
`butterfly/parkour/wallrender.py` (3D-Wand, Kamera, Schnee, Ton), Preset `presets/wallrun_jingle.json`.

## 1. Analyse der Referenz (Bildschirmaufnahme 2026-12-11, 17,2 s, 1080×1920, 30 fps)

Die Datei hat **keine Tonspur** (nur Video + Metadaten). Die Musik („Jingle Bells“) wurde deshalb nicht
übernommen, sondern aus der gemeinfreien Komposition (J. L. Pierpont, 1857) komplett neu synthetisiert.

| Element | Beobachtung | Umsetzung |
|---|---|---|
| Aufbau | Lange, senkrechte Wand, die Kugel fällt Leiste für Leiste nach unten, oft im Zickzack hin und her | Wand-Ebene z = 0, alle Leisten ragen 0,36 heraus, Kugel bewegt sich in der Ebene z = 0,18 |
| Leisten | Farbige Holzleisten (grün, gelb, türkis, blau, lila, rosa) mit Schneekappe und welligem Schneerand auf der Vorderseite | Farbe = Tonhöhe (C rot, D orange, E gelb, F grün, G türkis, A blau, H lila), Länge = Tonhöhe (tief = lang, wie ein Xylophon) |
| Bewegung | Kurze Sprünge zwischen eng gestaffelten Leisten, Richtungswechsel, gelegentlich zwei Sprünge auf einer Leiste | Echte Stoß-Physik; Wiederholungstöne (E E) springen auf derselben Leiste |
| Kamera | Vor der Wand, etwas erhöht und seitlich, Blick schräg nach unten, leicht gedreht, folgt der Kugel weich nach unten, **keine Schnitte** | Eine durchgehende Kamera, Pitch 19°, Yaw −21°, Roll 6°, FOV 40°, Abstand 5,3, Gauß-geglättete Verfolgung |
| Licht | Tiefe Wintersonne durch ein Fenster: helle Lichtflächen mit Sprossenschatten, lange Schlagschatten nach rechts unten | Schattenkarte (2048², an Texel ausgerichtet → kein Flimmern) + projiziertes Fensterlicht („Gobo“) |
| Deko | Kranz, Bilder, Strümpfe, Regale mit Geschenken/Bäumchen/Kerzen, Fenster mit Schneelandschaft, Glocken, Lichterkette | Prozedural, nur auf freien Wandflächen (nie auf der Flugbahn oder an einer Leiste) |
| Kugel | Klare Glasmurmel mit orangefarbenem Kern | Glas-Shader mit Fresnel-Rand, Glanzpunkt und Spiralkern (zeigt die echte Drehung) |
| Atmosphäre | Leichter Schneefall vor der Wand, Schnee stiebt beim Aufprall | 420 Schneeflocken (welt-fest) + Schneewölkchen bei jedem Treffer |

## 2. System: die Strecke wird aus der Musik berechnet

1. **Musik → Trefferzeiten.** Melodie (Refrain zuerst als Hook, dann Strophe, die nahtlos zurück in den Refrain
   führt) bei 176 BPM → 99 Melodietöne. Lange Töne (> 2 Schläge) würden unmögliche Flüge brauchen: der Ton klingt
   weiter, die Kugel spielt auf Schlag 3/4 leise Akkordtöne („Fill“, wie bei einer Spieluhr) → 113 Treffer.
2. **Zustand bei Treffer i:** Position, Geschwindigkeit, Drehung (Spin).
3. **Wahl:** Neigung der Leiste i (−52° … +52°) und wo die Kugel auftrifft.
4. **Stoß:** Impuls-Modell einer Vollkugel: Normalanteil mit Restitution e = 0,72, Tangentialanteil mit
   Coulomb-Reibung μ = 0,3 und Rollkopplung (I = 2/5 m r²) → Spin ändert sich realistisch.
5. **Flug:** exakte Wurfparabel (g = 10 Einheiten/s², Kugelradius 0,1).
6. **Platzieren:** Leiste i+1 wird genau dort gebaut, wo die Kugel zur Zeit t(i+1) ist.
7. **Strahlsuche mit Rücksprung (Beam Search + Backtracking):** pro Ton die besten Varianten nach Kosten:
   Kugel bleibt im Bild (±1,15), angenehmes Tempo (2,0–4,3), stetiger Abstieg (~1,15/s), Hin-und-her-Bonus,
   moderate Neigungen, Abstand ≥ Radius + 0,035 zu allem, was nicht berührt wird (Leisten, alte Flugbahn).
   Sackgasse → zurück zum vorigen Ton und nächste Variante.
8. **Wiederholte Töne mit kurzem Abstand:** Neigung so gelöst, dass die Kugel nach genau Δt wieder auf
   **derselben** Leiste landet: `v_out(α)·n(α) = g·cos α·Δt/2` (Bisektion).
9. **Finale:** der letzte Ton (C) ist die Landung im Geschenkkarton (gepolsterter Boden, e = 0,38), danach
   kurzes Nachhüpfen/Ausrollen aus derselben Simulation.
10. **Loop:** Videolänge = Liedlänge (43,64 s). Der Schwenk am Ende fährt zur Startposition, die Kugel kommt
    wieder von oben (rückwärts verlängerte Startparabel), die Musik läuft im Takt weiter.

**Unabhängige Prüfung (`verify`)**: eine zweite Simulation (feste Schritte, exakte Parabel, Bisektion auf den
Kontaktzeitpunkt) rechnet ohne Kenntnis des Plans nur gegen alle Leisten. Ergebnis wird beim Render ausgegeben
(Trefferzahl, Reihenfolge, maximale Zeitabweichung).

## 3. Konfigurierbare Parameter (Preset)

`ball` (radius, restitution, friction, inertia) · `gravity` · `song` / `lead` · `start_velocity` ·
`course` (band, bar_thick, bar_depth, bar_len, margin, drop_rate, speed, zigzag, beam) ·
`box` · `camera` (fovy, dist, pitch, yaw, roll) · `sun_dir` · `seed`.
Neue Lieder: in `SONGS` Melodie als „Ton Dauer“-Liste + Akkorde pro Takt eintragen.

## 4. Ton

Alles synthetisiert, keine fremden Aufnahmen: Melodie = Kugel (Marimba + Glockenspiel-Oberton, Lautstärke
fest im Mix), Begleitung: Bass (Grundton/Quinte), E-Piano-Akkorde auf 2 und 4, Schellen in Achteln.
Leises gummiartiges „Tok“ unter jedem Treffer, weicher Plumps im Karton, leiser Luftzug beim Schwenk.

## 5. Qualitätsbericht

### Video 05 – `05_Jingle_Wall_3D.mp4` (2026-12-11, Preset `wallrun_jingle.json`, Seed 23)

| # | Prüfpunkt | Ergebnis |
|---|-----------|----------|
| 1 | Format | 1080×1920, 60 fps, H.264 + AAC, 2618 Frames = 43,63 s ✅ |
| 2 | Physik-Treffer | unabhängige Simulation (dt 1/2000 s + Bisektion): 113/113 Aufpralle, Reihenfolge korrekt ✅ |
| 3 | Musik-Sync | max. Zeitfehler Aufprall↔Note 1,4·10⁻⁶ ms (Ton und Bild aus derselben Zeitachse) ✅ |
| 4 | Keine Durchdringung | Abstand Ball↔Balken ≥ R+0,035 außerhalb der Kontakte (Planer-Prüfung) ✅ |
| 5 | Realistische Bewegung | g=10, e=0,72, Reibung 0,3, Spin; Balken wackeln beim Treffer gedämpft ✅ |
| 6 | Kamera | durchgehende Verfolgung, keine Schnitte, Ball immer in x 210–870 / y 470–1330 ✅ |
| 7 | Sicherheitszonen | Ball & Balken-Fokus nie rechts > 940 bzw. unter 1500 ✅ |
| 8 | Keine Schrift | ✅ |
| 9 | Audio | Musik dominiert, SFX leise; Mittel −16,7 dB, Spitze −1,4 dB, kein Clipping ✅ |
| 10 | Hook | Ball fällt ab Frame 0, erster Treffer nach <0,5 s ✅ |
| 11 | Finale | letzter Ton = Landung in der Geschenkbox, Ball bleibt liegen ✅ |
| 12 | Loop | 0,43-s-Kamera-Rücklauf mit Bewegungsunschärfe zum identischen Startbild, Audio nahtlos gewrappt ✅ |

Hinweis: Die Referenzaufnahme hatte keine Tonspur. Jingle Bells (J. Pierpont, 1857, gemeinfrei) ist komplett
im Code synthetisiert – keine fremden Aufnahmen.
