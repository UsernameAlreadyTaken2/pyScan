# pyScan

Tastendienst für den **Fujitsu fi-6130**: pyScan fragt jede Sekunde die Tasten und den Papiersensor des Scanners ab (`scanimage -A`). Wird bei eingelegtem Papier **Scan** gedrückt, startet es die Funktion, die am Display eingestellt ist (F1–F9).

## Tastenbelegung

Alle Tasten scannen **beidseitig**. Leere Seiten (leere Rückseiten, fast leere Adressblätter) werden aussortiert und landen in `~/Scans-blank`, gehen also nicht verloren.

**Einlegen:** Stapel ganz normal hinlegen, lesbar nach oben, Seite 1 oben. Der Scanner zieht das unterste Blatt zuerst ein, die Skripte drehen die Reihenfolge wieder richtig herum.

### Dokumente: 300 dpi, nach `PYSCAN_OUT` (office-Pi: Paperless)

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

Die Belegung steht in `devices.toml` (`[fi6130.actions.*]` = Auslöser, `[fi6130.commandos]` = Befehl). `[dir]` steht dort für den pyScan-Ordner, `[date]` für einen Zeitstempel als Dateiname.

## Dateien

| Datei            | Zweck |
|------------------|-------|
| `main.py`        | Hauptschleife: Scanner finden, Sensoren lesen, Aktion starten |
| `utils.py`       | `scanimage`-Aufrufe, Sensoren auswerten, Platzhalter ersetzen |
| `devices.toml`   | Scanner und Tastenbelegung |
| `scan_docs.sh`   | Dokumente scannen (Standard 300 dpi, q85, PDF, nach `PYSCAN_OUT`) |
| `scan_images.sh` | Fotos scannen (Standard 600 dpi, q95, JPG, zugeschnitten, nach `PYSCAN_PHOTO_OUT`) |
| `scan_lib.sh`    | gemeinsamer Teil: Optionen prüfen, Duplex-Scan |
| `pages.py`       | Nachbearbeitung: Reihenfolge, Drehen, Leerseiten, Zuschnitt, PDF/JPG/PNG |
| `test_utils.py`  | Unit-Tests: `python3 -m unittest test_utils` |

### Skripte von Hand aufrufen

```
scan_docs.sh   <name> [--dpi 300] [--quality 85] [--layout single|sheets|sides]
                      [--mode color|gray] [--format pdf|jpg|png] [--out DIR] [--keep-blank] [--crop]
scan_images.sh <name> [--dpi 600] [--quality 95] [--layout sides|single|sheets]
                      [--mode color|gray] [--format jpg|png|pdf] [--out DIR] [--keep-blank] [--no-crop]
```

- `single` = eine Datei, `sheets` = eine Datei pro Blatt, `sides` = eine Datei pro Seite.
- JPG und PNG gibt es nur mit `sides`.
- Unbekannte Werte brechen mit einer Fehlermeldung ab.

### Umgebungsvariablen

| Variable            | Standard          | Wirkung |
|---------------------|-------------------|---------|
| `PYSCAN_OUT`        | `~/Scans`         | Ziel für Dokumente |
| `PYSCAN_PHOTO_OUT`  | `~/Scans-Fotos`   | Ziel für Fotos (`PYSCAN_OUT` gilt hier bewusst nicht) |
| `PYSCAN_BLANK_OUT`  | `~/Scans-blank`   | Ziel für aussortierte leere Seiten |
| `SANE_CONFIG_DIR`   | –                 | eigener SANE-Ordner nur mit `fujitsu` (sonst dauert die Suche ~7 s und Tastendrücke gehen verloren) |
| `SANE_DEFAULT_DEVICE` | –               | `fujitsu:fi-6130dj:446340` |

## Betrieb

**office-Pi** (Scanner am USB, Scans nach Paperless):
- systemd-Dienst `/etc/systemd/system/pyscan.service` (User `pi`, `PYSCAN_OUT=~/paperless-ngx/consume`)
- udev-Regel `/etc/udev/rules.d/90-pyscan.rules` startet den Dienst, sobald sich der Scanner (USB 04c5:114f) meldet. Wird der Scanner ausgeschaltet, stoppt systemd den Dienst (`BindsTo=`).
- Log: `journalctl -u pyscan -f`

**Laptop** (nur übergangsweise, Scans nach `~/Scans`):
- User-Dienst `~/.config/systemd/user/pyscan.service`, Log: `journalctl --user -u pyscan -f`
- Abschalten, wenn der Scanner wieder am Pi hängt: `systemctl --user disable --now pyscan`

**Voraussetzungen:** `sane-utils` (`scanimage`), `python3-pil`, `tomlkit` (im venv bzw. Python von `main.py`).
