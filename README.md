# 🎬 GTA 6 TikTok Clipper

Erzeugt automatisch TikTok-Clips aus GTA-6-Streams und Gameplay:

1. **Findet Material:** Top-Clips deiner Streamer (Twitch), ganze Streams (Twitch/YouTube) und eigene Aufnahmen.
2. **Sucht die viralen Momente:** Die KI (Claude) liest das Transkript und schaut auf Lautstärke-Peaks (Schreie, Lacher, Explosionen). Dabei bevorzugt sie Trend-Themen wie Strip-Club-Reaktionen, Casino, Heists und Verfolgungsjagden.
3. **Schneidet im TikTok-Stil (9:16):**
   - Facecam oben, Gameplay unten; ohne Facecam ein unscharfer Hintergrund
   - Wort-für-Wort-Untertitel mit gelbem aktivem Wort
   - Hook-Text in den ersten 3 Sekunden
   - Zoom-Punch auf den Höhepunkt mit „Boom“-Sound
   - Fortschrittsbalken, Streamer-Credit, laute TikTok-Lautstärke
4. **Prüft den Inhalt:** Ist es wirklich GTA 6? Ist es TikTok-sicher (keine Nacktheit)? Grenzfälle landen im Ordner `review` statt in `ready`.
5. **Schickt es aufs Handy:** Der Clip landet in der Fotos-App (über iCloud auch am iPhone) und im iCloud-Ordner, dazu die fertige Beschreibung mit Hashtags in einer `.txt`-Datei.

**Du musst nur noch in TikTok auf ➕ tippen, das neueste Video wählen, die Beschreibung einfügen und posten.**

---

## Einrichtung (einmalig, ca. 20 Minuten)

1. **Terminal öffnen** (Spotlight → „Terminal“) und das Projekt holen:
   ```bash
   git clone https://github.com/langellaofc/vst.git ~/gta6-clipper
   cd ~/gta6-clipper
   ```
2. **API-Key holen:** Auf <https://console.anthropic.com> einen Account anlegen, Guthaben aufladen (5–10 € reichen lange) und unter „API Keys“ einen Key erstellen.
3. **Setup starten:**
   ```bash
   bash scripts/setup_mac.sh
   ```
   Das Skript installiert ffmpeg und Python, fragt nach dem API-Key und legt `config.yaml` an.
4. **`config.yaml` anpassen** (mit TextEdit öffnen): deine Streamer unter `sources` eintragen.
5. **Testlauf:**
   ```bash
   bash scripts/run.sh demo   # Effekt-Demo ohne Internet
   bash scripts/run.sh        # echter Durchlauf
   ```
6. **Automatik einschalten** (läuft dann alle 4 Stunden):
   ```bash
   bash scripts/install_schedule.sh
   ```

Den Mac am Strom lassen. Unter Systemeinstellungen → Batterie bzw. Energie den Ruhezustand verhindern. Klappst du ihn zu, holt er den Durchlauf beim Aufwachen nach.

### Einzelnen Clip sofort machen
```bash
bash scripts/run.sh clip "https://www.twitch.tv/kaicenat/clip/XYZ" --name "Kai Cenat" --channel kaicenat
bash scripts/run.sh clip ~/Movies/GTA6-Aufnahmen/heist.mp4 --name "Gameplay"
```

---

## Ordner

| Ordner | Inhalt |
|---|---|
| `iCloud Drive/TikTok-Clips/ready/<Datum>/` | Fertige Clips (`.mp4`) mit Beschreibung (`.txt`) |
| `iCloud Drive/TikTok-Clips/review/<Datum>/` | Grenzfälle, bitte vor dem Posten anschauen |
| `data/clipper.log` | Protokoll |

## Wichtige Regeln, damit der Account wächst und nicht gesperrt wird

- **Nur Streamer clippen, die es erlauben.** Viele große Streamer haben Clipping-Programme und **bezahlen** pro Views (zum Beispiel über Whop „Content Rewards“ oder ihren Discord). So bekommst du die Erlaubnis und verdienst zusätzlich Geld.
- **Strip-Club & Co.:** Nacktheit wird auf TikTok sofort gelöscht und schadet dem Account. Das Tool nimmt dort nur die lustigen Reaktionen und lehnt explizite Szenen ab.
- **Im TikTok-Editor einen Trend-Sound leise darunterlegen** (Lautstärke ca. 5 %). Das bringt oft spürbar mehr Reichweite.
- **2–4 Posts am Tag** zu festen Zeiten, zum Beispiel 12, 17 und 20 Uhr.
- **`trend_keywords` regelmäßig anpassen:** Schau, was auf der „Für dich“-Seite zu GTA 6 gerade läuft.

## Kosten
- KI: ca. 0,02–0,05 € pro kurzem Clip, ca. 0,20–0,40 € pro analysiertem Stream (Claude Opus 5.5)
- Alles andere ist kostenlos und läuft lokal auf dem Mac.

## Technik
Python + ffmpeg + yt-dlp + faster-whisper (Spracherkennung lokal) + Claude API (Auswahl, Hooks, Captions, Inhaltsprüfung, Facecam-Erkennung).
Code in `clipper/`: `sources.py` (Download), `transcribe.py`, `ai.py`, `subtitles.py`, `render.py`, `deliver.py`, `pipeline.py`.
