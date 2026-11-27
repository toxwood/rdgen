# rdgen – Anpassungen dieses Forks

Stand: 26.11.2026 (zweite Runde 08:00). Basis: bryangerlach/rdgen, Commit `5a461be` (24.11.2026).


## Was geändert wurde

| Bereich | Datei | Änderung |
|---|---|---|
| Proxy-Betrieb | `rdgen/settings.py` | `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` aus Umgebungsvariablen. Mit `BEHIND_PROXY=true` wird `X-Forwarded-Proto` ausgewertet und Cookies gehen nur über HTTPS. `X-Forwarded-Host` wird nur mit `USE_X_FORWARDED_HOST=true` ausgewertet (bei Apache mit `ProxyPreserveHost On` nicht nötig). |
| CSRF-Schutz | `rdgen/settings.py`, `views.py`, `api_views.py` | Die CSRF-Middleware war im Original abgeschaltet. Sie ist wieder aktiv. Ausgenommen sind nur die Rückmeldungen der Build-Runner (`/updategh`, `/save_custom_client`, `/cleanzip`) und `/api/generate` (dort schützt der Token). |
| Zugriff und Freigabe | `models.py`, Migration `0003_accesssetting.py`, `views.py`, `urls.py`, `templates/registration/login.html`, `generator.html` | Drei Modi: **Nur Admin** (Standard, nur Konten mit Admin-Recht), **Angemeldete Nutzer**, **Öffentlich**. Der Admin schaltet oben auf der Generator-Seite unter „Freigabe“ um, die Einstellung wird in der Datenbank gespeichert. Neue Seiten: `/login/`, `/logout/`, `/admin/` (Nutzerverwaltung), `/access_mode` (Umschalten, nur Admin). |
| Zwei-Faktor-Anmeldung | `twofa.py`, `urls.py`, `views.py`, `settings.py`, `requirements.txt`, Templates `registration/login*.html`, `twofa_setup.html`, `_style.html` | TOTP-2FA mit django-otp, passend für Aegis, Google Authenticator, 2FAS usw. Anmeldung in zwei Schritten (Passwort, dann Code). Einrichtung unter `/2fa/` per QR-Code, dazu 10 Backup-Codes (je einmal gültig, neu erzeugbar). Für Admins Pflicht (`REQUIRE_2FA_FOR_ADMINS`), für andere Nutzer freiwillig. Fehlversuche werden gedrosselt. `/admin/` läuft über dieselbe Anmeldung. Die API mit `RDGEN_API_TOKEN` ist nicht betroffen. |
| Vorlagen | `template_views.py`, `models.py` (`ConfigTemplate`), Migration `0004_configtemplate.py`, `urls.py`, `generator.html` | Nur für Admins: Auswahlfeld „Vorlage“ unter Save/Load. Die Standard-Vorlage „Mein Server“ kommt aus `DEFAULT_SERVER`, `DEFAULT_KEY`, `DEFAULT_API` (und Firmen-/App-Name) und setzt nur diese Felder. Eigene Vorlagen speichern die kompletten aktuellen Formularwerte unter einem Namen (gleicher Name = aktualisieren) und lassen sich wieder übernehmen oder löschen. Gespeichert wird in der Datenbank, nicht im Browser. Freigegebene Nutzer sehen keine Vorlagen. |
| Host/Key nur für Admin | `forms.py`, `views.py` | Die Vorgaben (Host, Key, API, Firmen- und App-Name) werden nur für Admins vorausgefüllt. Freigegebene Nutzer sehen leere Felder und tragen ihren eigenen Server ein. |
| Versionen | `versions.py`, `forms.py`, `api_views.py` | Die Versionsauswahl kommt aus den GitHub-Releases von rustdesk/rustdesk: nightly, die aktuellste stabile Version und die drei davor. Die Liste wird 6 Stunden zwischengespeichert. Ohne GitHub gilt `RUSTDESK_FALLBACK_VERSIONS`. Die API (Webverwaltung) akzeptiert zusätzlich ältere stabile Releases. |
| Import/Export | unverändert | „Save/Load Configuration“ oben im Formular speichert und lädt die komplette Konfiguration als JSON-Datei. Das gab es schon im Original. |
| API-Token | `api_views.py` | Ist `RDGEN_API_TOKEN` gesetzt, verlangt `/api/generate` den Header `Authorization: Bearer <Token>`. Die Webverwaltung (rustdesk-api) sendet genau diesen Header. `/api/status` bleibt offen, weil rustdesk-api dort keinen Token mitschickt. |
| Offener Workflow-Start | `urls.py` | `/startgh` ist abgeschaltet. Die Route wurde nirgends genutzt und konnte ohne Prüfung beliebige Workflows mit deinem GitHub-Token starten. |
| Vorgaben | `forms.py` | Host, Key, API, Firmenname und App-Name werden aus `DEFAULT_*`-Variablen vorausgefüllt. Sie bleiben im Formular änderbar. |
| Plattformen | `forms.py`, `api_views.py`, `generator.html` | Standard: alle fünf (Windows 64/32 Bit, Linux, Android, macOS). `ALLOWED_PLATFORMS` kann sie bei Bedarf begrenzen. |
| Datenbank | `rdgen/settings.py`, `Dockerfile`, `docker-compose.yml` | `DB_PATH` legt die Datenbank (mit den Nutzerkonten) in ein Volume. Migrationen laufen beim Containerstart. |
| Patch-Quellen | alle `generator-*.yml`, `sh-generator-windows.yml` | Patches und `printer-adapter` kommen aus dem eigenen Fork (`github.repository`, `github.ref_name`) statt vom master-Branch von bryangerlach. |
| Eigene Runner | `generator-linux.yml`, `generator-android.yml`, `generator-windows.yml` | Repo-Variablen `RUNNER_LINUX`, `RUNNER_ANDROID` und `RUNNER_WINDOWS` (Runner-Label). Leer bedeutet GitHub-Runner wie bisher. Bei Linux wandern nur die x86_64-Jobs, aarch64 bleibt bei GitHub. |
| Tests | `rdgenerator/test_erweiterungen.py`, `rdgenerator/tests.py` | 26 neue Tests für Zugriffsmodi, Versionen, Token, CSRF, Proxy-Host, `/startgh`, Plattformen und Vorgaben. Im vorhandenen `tests.py` wird für einen Test der öffentliche Modus gesetzt, weil der Generator jetzt standardmäßig geschützt ist. |

## Umgebungsvariablen (neu)

| Variable | Beispiel | Bedeutung |
|---|---|---|
| `BEHIND_PROXY` | `true` | Betrieb hinter Apache mit HTTPS |
| `USE_X_FORWARDED_HOST` | `false` | nur setzen, wenn der Proxy den Host-Header nicht durchreicht |
| `DEBUG` | `false` | im Betrieb immer aus, die Fehlerseite zeigt sonst Einstellungen und Cookies |
| `ALLOWED_HOSTS` | `rdgen.example.com 192.168.1.10 localhost 127.0.0.1` | erlaubte Hostnamen |
| `CSRF_TRUSTED_ORIGINS` | `https://rdgen.example.com` | öffentliche Adresse mit Schema |
| `GENERATOR_ACCESS_DEFAULT` | `admin` | Zugriff bis zur ersten Umschaltung auf der Seite (`admin`, `users`, `public`) |
| `REQUIRE_2FA_FOR_ADMINS` | `true` | 2FA für Admin-Konten erzwingen |
| `TWOFA_ISSUER` | `rdgen` | Name des Eintrags in der Authenticator-App |
| `RUSTDESK_VERSION_COUNT` | `4` | Anzahl stabiler Versionen (aktuellste + 3) |
| `RUSTDESK_FALLBACK_VERSIONS` | `1.5.3 1.5.1 1.5.0` | Ersatzliste, wenn GitHub nicht erreichbar ist |
| `RUSTDESK_VERSIONS_OFFLINE` | `false` | `true` = GitHub nie abfragen, nur Ersatzliste |
| `RDGEN_API_TOKEN` | langer Zufallswert | gleicher Wert wie in der Webverwaltung |
| `DEFAULT_SERVER` | `example.com` | Vorgabe Host |
| `DEFAULT_KEY` | Inhalt von `id_ed25519.pub` | Vorgabe Key |
| `DEFAULT_API` | `https://rustdesk.example.com` | Vorgabe API-Server |
| `DEFAULT_COMPNAME`, `DEFAULT_APPNAME` | | Vorgabe Branding |
| `ALLOWED_PLATFORMS` | `windows windows-x86 linux android macos` | erlaubte Plattformen |
| `DB_PATH` | `/opt/rdgen/data/db.sqlite3` | Datenbank im Volume |

Zufallswerte erzeugen: `python3 -c 'import secrets; print(secrets.token_hex(50))'`

## Inbetriebnahme

1. **GitHub-Fork:** bryangerlach/rdgen forken, die lokalen Änderungen in den Fork übernehmen. Unter *Actions* die Workflows aktivieren.
2. **GitHub-Token:** Fine-grained Token nur für den Fork, Rechte *Actions* und *Workflows* lesen und schreiben.
3. **Secrets im Fork** (*Settings → Secrets and variables → Actions*): `GENURL=https://rdgen.example.com`, `ZIP_PASSWORD=<Zufallswert>`.
4. **Container:** Repo auf die VM klonen, in `docker-compose.yml` alle `BITTE_AENDERN`-Werte, `GHUSER`, `GHBEARER` und `DEFAULT_KEY` setzen.
   ```
   mkdir -p data exe png temp_zips
   sudo chown -R 1000:1000 data exe png temp_zips   # Container laeuft als UID 1000
   sudo chmod -R a+rX .                             # Quelltext fuer den Container lesbar
   docker compose up -d --build
   docker compose exec rdgen python manage.py createsuperuser
   ```
   Danach unter `https://rdgen.example.com/login/` anmelden. Admins werden direkt zur 2FA-Einrichtung geleitet (QR-Code scannen, Code bestätigen, Backup-Codes sichern).

   **Notfall ohne Handy und Backup-Codes:** `docker compose exec rdgen python manage.py shell -c "from django_otp.plugins.otp_totp.models import TOTPDevice; from django_otp.plugins.otp_static.models import StaticDevice; TOTPDevice.objects.filter(user__username='NAME').delete(); StaticDevice.objects.filter(user__username='NAME').delete()"` setzt die 2FA des Kontos zurück. Beim nächsten Login wird sie neu eingerichtet.
   Ohne `chown` scheitern Datenbank und Uploads mit „Permission denied“, ohne `chmod a+rX` kann der Container eingeschränkt lesbare Dateien nicht laden (in der Praxis am 26.11.2026 beides nötig).
5. **Reverse-Proxy (Apache):** vHost `rdgen.example.com` mit Zertifikat:
   ```
   ProxyPreserveHost On
   ProxyPass /.well-known/acme-challenge/ !
   ProxyPass / http://192.168.1.10:8000/
   ProxyPassReverse / http://192.168.1.10:8000/
   RequestHeader set X-Forwarded-Proto "https"
   RequestHeader set X-Forwarded-Port "443"
   ```
   Keine Zeile `RequestHeader set X-Forwarded-Host` setzen: Apache hängt den Header bei `ProxyPass` selbst an, doppelt ergibt er „rdgen.example.com, rdgen.example.com“ und Django antwortet mit Fehler 400 (DisallowedHost).
6. **Webverwaltung** (*ClientBuild → Settings*): rdgen API-Base `https://rdgen.example.com` (oder intern `http://192.168.1.10:8000`), rdgen API-Token wie `RDGEN_API_TOKEN`. Die Felder für den Client Builder (DVForge) bleiben leer.

Hinweis: `/admin/` funktioniert, ist aber ohne Stylesheets, weil gunicorn keine statischen Dateien ausliefert. Für die Nutzerverwaltung reicht `createsuperuser`.

## Eigene Build-Runner

Ohne weitere Einrichtung laufen die Builds auf den GitHub-Runnern. Eigene Runner (Linux, Android, Windows) werden über die Repo-Variablen unten aktiviert. Die persönliche Einrichtungsanleitung liegt nur lokal (`RUNNER_EINRICHTEN.md`, per `.gitignore` ausgeschlossen).

Änderungen dafür (26.11.2026):

- `generator-windows.yml`: Repo-Variable `RUNNER_WINDOWS` für den Build-Job, Flutter-Pfad wird ermittelt statt `C:/hostedtoolcache` fest vorzugeben.
- `generator-linux.yml`, `generator-android.yml`: Aufräum- und Swap-Schritte nur auf GitHub-Runnern (`runner.environment == 'github-hosted'`), sonst würden sie auf eigenen Runnern u. a. das Android-SDK löschen.
- `views.py`: Leeres `SH_SECRET` schickte jeden Windows-64-Build an `sh-generator-windows.yml` (`runs-on: self-hosted`). Jetzt nur mit gesetztem, passendem Secret. 3 neue Tests.

## Datenschutz: keine persönlichen Daten im Repo

Das Repository ist öffentlich. Echte Werte (Domains, IP-Adressen, Tokens, Keys) gehören nur in die lokale `.env`, nie in versionierte Dateien.

1. Lokale Werte: `cp .env.example .env` und dort eintragen. `docker compose` liest `.env` automatisch. `.env`, `docker-compose.override.yml` und `RUNNER_EINRICHTEN.md` sind per `.gitignore` ausgeschlossen.
2. Prüfung vor jedem Commit aktivieren (einmal pro Klon):
   ```
   git config core.hooksPath .githooks
   git config user.email <id>+<name>@users.noreply.github.com
   ```
3. Eigene Begriffe (Domain, Namen, Rechnername) in `.git/info/sperrliste` eintragen, eine Zeile pro Begriff. Diese Datei wird nie committet.
4. Auf GitHub prüft der Workflow `datenschutz.yml` jeden Push zusätzlich (eigene Muster und gitleaks). Die Sperrliste dafür als Repo-Secret `SPERRLISTE` hinterlegen. Ausgegeben werden nur Fundstellen, nie die Begriffe selbst.
5. Manuell prüfen: `scripts/datenschutz-check.sh --alle` (aktueller Stand) oder `scripts/datenschutz-check.sh --bereich origin/master..HEAD` (Commits vor dem Push).

## Durchgeführte Tests (lokal, 26.11.2026)

- `python manage.py check`: keine Probleme
- `python manage.py test`: 55 Tests (12 vorhandene, 43 neue, davon 9 für 2FA und 8 für Vorlagen) bestanden, offline und mit produktionsnahen Umgebungsvariablen
- `makemigrations --check`: Migration passt zum Modell
- Abruf der echten GitHub-Releases konnte in der Testumgebung nicht geprüft werden (GitHub dort gesperrt). Getestet ist die Auswertung mit nachgebildeten Antworten und die Ersatzliste.
- Manueller Ablauf mit `runserver` hinter simuliertem Proxy (`X-Forwarded-Proto: https`): Weiterleitung zum Login, Anmeldung, Formular sichtbar, fremde Origin abgelehnt (403), fremder Host abgelehnt (400)
- YAML-Prüfung aller geänderten Workflows und der `docker-compose.yml`; `actionlint` ohne neue Befunde gegenüber dem Original
- Nicht getestet: echter Build auf GitHub, Docker-Build, eigene Runner

## Offene Punkte

- GitHub-Fork und Token anlegen (Nutzer)
- Ältere Versionen: Die Workflows von rdgen sind auf 1.5.x abgestimmt. Ob jede neue oder ältere Version damit fehlerfrei baut, zeigt erst ein echter Build.
- macOS-Builds laufen nur auf GitHub-Runnern (macOS-VMs sind auf Proxmox nicht vorgesehen).
