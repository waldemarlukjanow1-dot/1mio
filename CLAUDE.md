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
- Länge 52–62 s, ruhiger Start erlaubt; Regelwerk: `docs/VISUAL_DNA.md`.
- Nach jedem Render `python3 tools/qa.py <video>` ausführen und den Kontaktbogen ansehen.
