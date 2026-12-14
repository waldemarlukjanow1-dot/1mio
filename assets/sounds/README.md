# Sounds

| Datei | Herkunft | Lizenz / Hinweis |
|---|---|---|
| deep_meow.mp3 | vom Nutzer geliefert | – |
| fahh.mp3 | vom Nutzer geliefert (Meme) | – |
| rizz.mp3 | vom Nutzer geliefert (Meme) | – |
| elevator_music.mp3 | vom Nutzer geliefert, Kevin MacLeod "Local Forecast - Elevator" | CC BY 4.0 → Credit in Beschreibung |
| syn_cole_feel_good.mp3 | vom Nutzer geliefert, Syn Cole "Feel Good" [NCS Release] | NCS → Credit in Beschreibung |
| winner_surprise.wav | vom Nutzer geliefert (Bildschirmaufnahme „Surprise #soundeffects #memes“, 4,3 s) | – (Spracherkennung: keine Wörter) |
| plop.wav | vom Nutzer geliefert (Bildschirmaufnahme „Sound Effects Plop“, Ausschnitt 2,3–2,8 s) | – |
| jupiter_voice.wav | erzeugt mit Piper TTS, Stimme `en_US-joe-medium` | Stimme/Datensatz CC0; Spracherkennung (Vosk) versteht "jupiter" |

Stimme neu erzeugen: `pip install piper-tts`, Modell `en_US-joe-medium.onnx` (+ `.json`) von
huggingface.co/rhasspy/piper-voices laden, dann
`echo 'Jupiter!' | python3 -m piper -m en_US-joe-medium.onnx -f jupiter_voice.wav`.
Nicht `lessac` verwenden: dessen Datensatz-Lizenz erlaubt nur nichtkommerzielle Nutzung.
| kalimba / crystal / fanfare | im Code synthetisiert (`butterfly/rings.py`) | eigene Klänge, frei |
