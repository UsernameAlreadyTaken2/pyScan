# pyScan

Tastendienst für Scan-to-Paperless: Getestet mit dem **Fujitsu fi-6130**: pyScan fragt jede Sekunde die Tasten und den Papiersensor des Scanners ab (`scanimage -A`). Wird bei eingelegtem Papier **Scan** gedrückt, startet es die Funktion, die am Display eingestellt ist (F1–F9). **Send to** macht dasselbe und schickt zusätzlich einen Link aufs Handy (siehe unten).

Der Ursprung wurde manuell gecodet, nach den ersten Erfolgen hat Claude hier übernommen.

## Tastenbelegung

Alle Tasten scannen **beidseitig**. Leere Seiten (leere Rückseiten, fast leere Adressblätter) werden aussortiert und landen in `~/Scans-blank`, gehen also nicht verloren.

**Einlegen:** Stapel ganz normal hinlegen, lesbar nach oben, Seite 1 oben. Der Scanner zieht das unterste Blatt zuerst ein, die Skripte drehen die Reihenfolge wieder richtig herum.

### Dokumente: 300 dpi, nach `PYSCAN_OUT` (z. B. der Consume-Ordner von Paperless)

| Ergebnis             | Farbe  | Graustufen |
|----------------------|--------|------------|
| eine PDF             | **F1** | **F2**     |
| jedes Blatt eine PDF | **F3** | **F4**     |
| jede Seite eine PDF  | **F5** | **F6**     |

### Fotos: Farbe, jede Seite eine Datei, zugeschnitten, nach `~/Scans-Fotos` (nie Paperless)

| Taste  | Auflösung | Format |
|--------|-----------|--------|
| **F7** | 300 dpi   | PNG    |
| **F8** | 600 dpi   | JPG    |
| **F9** | 600 dpi   | PNG    |

Leere Seiten und Zuschnitt: Der fi-6130 scannt hinter dem Papier einen **grauen** Hintergrund mit. `pages.py` misst ihn an den Seitenrändern und erkennt alles, was sich davon abhebt, als Papier. Auf Leerseiten wird nur innerhalb des Papiers geprüft, und zugeschnitten wird auf die Papierkante.

### Send to: zusätzlich teilen per Link

**Send to** statt **Scan** führt dieselbe Funktion F1–F9 aus und dazu:

1. eine Kopie des Ergebnisses nach `~/Scans-share/<name>/`, bevor das Original an sein Ziel geht (Paperless holt Dateien sofort aus dem Consume-Ordner),
2. einen **ntfy-Push**: Antippen oder „Anzeigen“ öffnet direkt die **erste Datei**. Bei mehreren Dateien öffnet ein zweiter Knopf „Alle N Dateien“ den Ordner.

Die Links funktionieren in jedem Browser, aber **nur im Heimnetz** (`PYSCAN_SHARE_URL`, z. B. `http://<pi>:8091/…`, ohne Passwort). Kopien im Freigabeordner werden nach **14 Tagen** automatisch gelöscht. Die Originale bleiben.

Die Belegung steht in `devices.toml` (`[fi6130.actions.*]` = Auslöser, `[fi6130.commandos]` = Befehl). `[dir]` steht dort für den pyScan-Ordner, `[date]` für einen Zeitstempel als Dateiname. `[fi6130.share]` legt fest, dass der Sensor `email` (= Send to) den Sensor `scan` ersetzt und `--share` an den Befehl angehängt wird.

### OCR auf dem Notebook

Dokumente (F1–F6) bekommen ihre Texterkennung (OCR) auf dem Notebook statt auf dem Pi, wenn das Notebook **per Kabel** erreichbar ist: Paperless braucht dann pro Blatt ~30 s statt ~160 s.

1. `scan_lib.sh` pingt `PYSCAN_REMOTE`. Antwortet es, gehen die fertigen PDFs per ssh dorthin.
2. `remote_job.sh` (Notebook) macht die OCR mit `ocrmypdf` (deutsch, dreht Seiten wie Paperless) und schickt die PDFs mit Text an den Pi zurück (`receive_job.sh`).
3. Paperless sieht den Text und überspringt OCR und Archivkopie (`PAPERLESS_OCR_MODE=skip`, `PAPERLESS_OCR_SKIP_ARCHIVE_FILE=with_text`).

Notebook aus, im WLAN oder Fehler: Die PDFs gehen ohne Text weiter, Paperless macht die OCR wie früher. Fotos (F7–F9) gehen nie ans Notebook; `--no-ocr` schaltet es auch für Dokumente ab.

Jede Richtung hat einen eigenen Schlüssel, der nur sein eines Skript starten darf (`restrict,command=` in `authorized_keys`):
- Pi → Notebook: `~/.ssh/pyscan_notebook` startet `remote_job.sh`
- Notebook → Pi: `~/.ssh/pyscan_push` startet `receive_job.sh`

Notebook braucht: `openssh-server` (nur Schlüssel), `ocrmypdf`, `tesseract-ocr-deu`.

## Dateien

| Datei            | Zweck |
|------------------|-------|
| `main.py`        | Hauptschleife: Scanner finden, Sensoren lesen, Aktion starten |
| `utils.py`       | `scanimage`-Aufrufe, Sensoren auswerten, Platzhalter ersetzen |
| `devices.toml`   | Scanner und Tastenbelegung |
| `scan_docs.sh`   | Dokumente scannen (Standard 300 dpi, q85, PDF, nach `PYSCAN_OUT`) |
| `scan_images.sh` | Fotos scannen (Standard 600 dpi, q95, JPG, zugeschnitten, nach `PYSCAN_PHOTO_OUT`) |
| `scan_lib.sh`    | gemeinsamer Teil: Optionen prüfen, Duplex-Scan, Ergebnis verteilen, `--share` mit Push |
| `remote_job.sh`  | Notebook: OCR der PDFs vom Pi, Ergebnis zurückschicken |
| `receive_job.sh` | Pi: OCR-Ergebnis vom Notebook annehmen |
| `pages.py`       | Nachbearbeitung: Reihenfolge, Drehen, Leerseiten, Zuschnitt, PDF/JPG/PNG |
| `test_utils.py`  | Unit-Tests: `python3 -m unittest test_utils` |

### Skripte von Hand aufrufen

```
scan_docs.sh   <name> [--dpi 300] [--quality 85] [--layout single|sheets|sides]
                      [--mode color|gray] [--format pdf|jpg|png] [--out DIR] [--keep-blank] [--crop] [--share] [--no-ocr]
scan_images.sh <name> [--dpi 600] [--quality 95] [--layout sides|single|sheets]
                      [--mode color|gray] [--format jpg|png|pdf] [--out DIR] [--keep-blank] [--no-crop] [--share]
```

- `single` = eine Datei, `sheets` = eine Datei pro Blatt, `sides` = eine Datei pro Seite.
- JPG und PNG gibt es nur mit `sides`.
- `--share` macht die Kopie in den Freigabeordner und schickt den Push (wie Send to).
- Unbekannte Werte brechen mit einer Fehlermeldung ab.

### Umgebungsvariablen

| Variable            | Standard          | Wirkung |
|---------------------|-------------------|---------|
| `PYSCAN_OUT`        | `~/Scans`         | Ziel für Dokumente |
| `PYSCAN_PHOTO_OUT`  | `~/Scans-Fotos`   | Ziel für Fotos (`PYSCAN_OUT` gilt hier bewusst nicht) |
| `PYSCAN_BLANK_OUT`  | `~/Scans-blank`   | Ziel für aussortierte leere Seiten |
| `PYSCAN_SHARE_DIR`  | `~/Scans-share`   | Freigabeordner für `--share` |
| `PYSCAN_SHARE_URL`  | –                 | Adresse, unter der der Freigabeordner erreichbar ist (z. B. `http://<pi>:8091`) |
| `PYSCAN_NTFY_URL`   | –                 | ntfy-Topic für den Push; ohne diese Variable gibt es keinen Push |
| `PYSCAN_REMOTE`     | –                 | Notebook für die OCR, z. B. `user@notebook.lan` (am besten per Kabel); ohne diese Variable keine Auslagerung |
| `PYSCAN_REMOTE_KEY` | `~/.ssh/pyscan_notebook` | ssh-Schlüssel für das Notebook |
| `SANE_CONFIG_DIR`   | –                 | eigener SANE-Ordner nur mit `fujitsu` (sonst dauert die Suche ~7 s und Tastendrücke gehen verloren) |
| `SANE_DEFAULT_DEVICE` | –               | Scanner, wenn `device` in `devices.toml` leer ist: der volle Name aus `scanimage -L`, z. B. `fujitsu:fi-6130dj:<Seriennummer>` |

## Betrieb

**Pi** (Scanner am USB, Scans nach Paperless):
- systemd-Dienst `/etc/systemd/system/pyscan.service` (User `pi`, `PYSCAN_OUT=~/paperless-ngx/consume`)
- udev-Regel `/etc/udev/rules.d/90-pyscan.rules` startet den Dienst, sobald sich der Scanner (USB 04c5:114f) meldet. Wird der Scanner ausgeschaltet, stoppt systemd den Dienst (`BindsTo=`).
- Log: `journalctl -u pyscan -f`
- Freigabe: `pyscan-share.service` stellt `~/Scans-share` auf Port **8091** bereit (`python3 -m http.server`, nur LAN). Die Regel `/etc/tmpfiles.d/pyscan-share.conf` löscht dort alles, was älter als 14 Tage ist; das tägliche Aufräumen von systemd setzt sie um.
- Push über den eigenen ntfy-Server auf dem Pi (Port 8090)

**Laptop** (abgeschaltet; nur falls der Scanner dort angeschlossen wird, Scans nach `~/Scans`):
- User-Dienst `~/.config/systemd/user/pyscan.service`, Log: `journalctl --user -u pyscan -f`
- Einschalten mit `systemctl --user enable --now pyscan`, abschalten mit `systemctl --user disable --now pyscan`. Nie gleichzeitig mit dem Pi betreiben.

**Voraussetzungen:** `sane-utils` (`scanimage`), `python3-pil`, `tomlkit` (im venv bzw. Python von `main.py`).
