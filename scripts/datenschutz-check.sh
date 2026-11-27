#!/usr/bin/env bash
# Datenschutz-Prüfung: verhindert, dass persönliche Daten oder Geheimnisse
# in dieses öffentliche Repository gelangen.
#
# Aufruf:
#   scripts/datenschutz-check.sh            prüft die zum Commit vorgemerkten Zeilen (pre-commit)
#   scripts/datenschutz-check.sh --alle     prüft alle versionierten Dateien
#   scripts/datenschutz-check.sh --bereich A..B   prüft hinzugefügte Zeilen und Autoren der Commits A..B
#
# Eigene Sperrliste (eigene Domains, Namen, Hostnamen usw.), nie committen:
#   lokal:  .git/info/sperrliste  (eine Zeile = ein Suchbegriff, Groß-/Kleinschreibung egal, # = Kommentar)
#   CI:     Umgebungsvariable SPERRLISTE (Zeilen wie oben, als GitHub-Secret)
# Einzelne Zeile bewusst erlauben: Kommentar "datenschutz-ok" in der Zeile.
set -u
LC_ALL=C.UTF-8 2>/dev/null || true

modus="${1:-staged}"
root="$(git rev-parse --show-toplevel)" || exit 2
cd "$root" || exit 2

# Allgemeine Muster (erweiterte Regex)
muster=(
  'ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|gh[ousr]_[A-Za-z0-9]{20,}'  # GitHub-Tokens
  '-----BEGIN [A-Z ]*PRIVATE KEY-----'                                           # private Schlüssel
  'AKIA[0-9A-Z]{16}'                                                             # AWS-Schlüssel
  'xox[baprs]-[A-Za-z0-9-]{10,}'                                                 # Slack-Tokens
  '(^|[^0-9.])10\.[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}([^0-9]|$)'                  # private IPs 10.x
  '(^|[^0-9.])172\.(1[6-9]|2[0-9]|3[01])\.[0-9]{1,3}\.[0-9]{1,3}([^0-9]|$)'      # private IPs 172.16-31.x
  '(^|[^0-9.])192\.168\.([02-9]|[1-9][0-9]+)\.[0-9]{1,3}'                        # private IPs außer 192.168.1.x (Beispielnetz)
  '/home/[A-Za-z0-9._-]+/' '/Users/[A-Za-z0-9._-]+/' 'C:\\\\Users\\\\'          # Benutzerpfade
  '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.(local|lan|fritz\.box|home|internal)([^A-Za-z]|$)'  # lokale Mail-/Hostnamen
)
# Erlaubte Standardpfade
erlaubt='/(home|Users)/(user|runner|ubuntu)/|datenschutz-ok'

sperr=()
lade() { while IFS= read -r z; do z="${z%%#*}"; z="$(echo "$z" | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')"; [ -n "$z" ] && sperr+=("$z"); done; }
[ -f .git/info/sperrliste ] && lade < .git/info/sperrliste
[ -n "${SPERRLISTE:-}" ] && lade <<< "$SPERRLISTE"

# Jede Datenzeile: "Fundstelle<TAB>Inhalt". Ausgegeben wird nur die Fundstelle,
# damit Treffer nicht in Logs (z. B. GitHub Actions) sichtbar werden.
hunks='/^\+\+\+ /{f=substr($0,7);next} /^@@/{split($3,a,",");n=substr(a[1],2)+0;next} /^\+/{print P f":"n"\t"substr($0,2);n++}'
case "$modus" in
  staged)
    daten="$(git diff --cached -U0 --no-color --diff-filter=ACMR | awk -v P= "$hunks")"
    namen="$(git diff --cached --name-only --diff-filter=ACMR)"
    autor="$(git var GIT_AUTHOR_IDENT 2>/dev/null; git var GIT_COMMITTER_IDENT 2>/dev/null)" ;;
  --alle)
    daten="$(git grep -I -n -e '' 2>/dev/null | sed -E 's/^([^:]+:[0-9]+):/\1\t/')"
    namen="$(git ls-files)"
    autor="" ;;
  --bereich)
    b="${2:?Bereich fehlt, z. B. origin/master..HEAD}"
    daten="$(git log -p -U0 --no-color --format='@C %h' "$b" | awk '/^@C /{c=$2" ";next} /^\+\+\+ /{f=substr($0,7);next} /^@@/{split($3,a,",");n=substr(a[1],2)+0;next} /^\+/{print c f":"n"\t"substr($0,2);n++}')"
    namen="$(git log --name-only --format= "$b")"
    autor="$(git log --format='%h %an <%ae> | %cn <%ce>' "$b")" ;;
  *) echo "Unbekannter Modus: $modus"; exit 2 ;;
esac
# Das Prüfskript selbst enthält die Muster
daten="$(printf '%s\n' "$daten" | grep -v '^\([0-9a-f]* \)\?scripts/datenschutz-check.sh:')"

tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
printf '%s\n' "$daten" | cut -f1 > "$tmp/ort"
printf '%s\n' "$daten" | cut -f2- > "$tmp/inhalt"

fund=0
melde() { echo "  $1"; fund=1; }
for m in "${muster[@]}"; do
  t="$(grep -nE -- "$m" "$tmp/inhalt" | grep -Ev -- "$erlaubt" | cut -d: -f1 | awk 'NR==FNR{w[$1];next} FNR in w' - "$tmp/ort" | sort -u)"
  [ -n "$t" ] && { echo "Treffer für Muster: $m"; while IFS= read -r z; do melde "$z"; done <<< "$t"; }
done
for w in "${sperr[@]}"; do
  t="$(grep -niF -- "$w" "$tmp/inhalt" | grep -v datenschutz-ok | cut -d: -f1 | awk 'NR==FNR{w[$1];next} FNR in w' - "$tmp/ort" | sort -u)"
  # Begriff selbst nicht ausgeben (er ist ja geheim), nur Fundstelle
  [ -n "$t" ] && { echo "Treffer für Sperrlisten-Eintrag (nicht angezeigt):"; while IFS= read -r z; do melde "$z"; done <<< "$t"; }
  t="$(printf '%s\n' "$namen" | grep -iF -- "$w" | sort -u)"
  [ -n "$t" ] && { echo "Dateiname enthält Sperrlisten-Eintrag (Anzahl: $(printf '%s\n' "$t" | wc -l))"; fund=1; }
  [ -n "$autor" ] && printf '%s\n' "$autor" | grep -qiF -- "$w" && melde "Commit-Autor/Committer enthält Sperrlisten-Eintrag"
done
if [ -n "$autor" ] && printf '%s\n' "$autor" | grep -qE '@[A-Za-z0-9.-]+\.(local|lan|home|internal|fritz\.box)>'; then
  melde "Commit-Autor nutzt eine lokale Rechner-Adresse. Abhilfe: git config user.email <id>+<name>@users.noreply.github.com"
fi
for f in .env docker-compose.override.yml RUNNER_EINRICHTEN.md; do
  printf '%s\n' "$namen" | grep -qxF "$f" && melde "Datei darf nicht ins Repo: $f"
done

if [ "$fund" -ne 0 ]; then
  echo
  echo "Datenschutz-Prüfung fehlgeschlagen. Bitte Platzhalter verwenden (example.com, 192.168.1.x)."
  exit 1
fi
echo "Datenschutz-Prüfung: keine Funde."
