# Plan: Sync-Jobs und MCP auf dem VPS

Entwurf, noch nichts umgesetzt. Nicht committen: das Repo ist öffentlich, der Plan
enthält Betriebsdetails (Datei steht bewusst nur lokal).

## Ziel

Ein VPS hält Daten aktuell (intervals.icu-Archiv, später fddb u. a.) und stellt sie
per MCP bereit, auch für Claude auf dem Handy. Der VPS ist der einzige Schreiber
des Archivs und aktualisiert GitLab. Der Mac holt sich den Stand von dort.

## Architektur

```
Cron/systemd-Timer ──> Sync-Jobs ──> Datenverzeichnisse ──> git push (GitLab)
                       (Benutzer "sync", hat die API-Keys)   (Benutzer "sync")
                                         │ nur lesen
                                         ▼
                              MCP-Server (Benutzer "mcp", ohne Keys)
                                         │ HTTPS + OAuth (GitLab)
                                         ▼
                                Claude (Mac, Handy)
```

Wichtig: Der MCP-Prozess hat keine Zugangsdaten und kann deshalb weder schreiben noch
sich mit intervals.icu verbinden. Das löst auch das Ein-Key-Problem:

- `IntervalsClient` kennt nur GET (schon heute so). Dazu kommt ein Test, der das festschreibt.
- Der Key liegt nur im Sync-Benutzer (`.env`, Rechte 600), nie im MCP-Prozess.
- Schreibende Aktionen (Rad setzen usw.) bleiben im lokalen intervals-MCP auf dem Mac,
  jeweils mit ausdrücklichem Ja.

## Schreiber und Sperre über GitLab

Grundsatz: genau ein Schreiber (der VPS). Der Mac macht nur `git pull`.

Falls der Mac doch einmal selbst schreiben soll (z. B. manueller Lauf), gibt es zwei Wege:

1. **Besser:** der Mac stößt den Lauf auf dem VPS an (ssh `systemctl start ...`), statt selbst zu schreiben.
2. **Lock-Datei in GitLab:** `LOCK` (nicht verschlüsselt, in `.gitattributes` ausgenommen)
   mit Host, Zeitstempel und Ablaufzeit. Ablauf: pull, prüfen, ob ein gültiger Lock
   existiert; wenn nicht, Lock committen und pushen. Der Push ist die atomare Prüfung:
   hat jemand anderes in der Zwischenzeit gepusht, wird er abgelehnt, und man beginnt neu.
   Am Ende Lock entfernen und pushen. Ablaufzeit (z. B. 2 h) fängt abgestürzte Läufe ab.
   Das ist ein weicher Lock, aber für zwei Beteiligte ausreichend.

GitLabs eigene Dateisperren (Premium) brauchen wir nicht.

Zusätzlich lokal auf dem VPS: Lockdatei (`flock`), damit kein Lauf doppelt startet.

Hinweis zur Repo-Größe: Die Daten sind reproduzierbar komprimiert, unveränderte Dateien
kosten nichts. Viele kleine Commits sind trotzdem vermeidbar: ein Commit pro Lauf, nur
wenn sich etwas geändert hat.

## Datenschutz und Verschlüsselung

- Im Repo schützt git-crypt. Auf dem VPS liegt die Arbeitskopie aber entschlüsselt.
- Was Strato bei den Linux-VPS anbietet (Neuinstallation mit LUKS, Konsole für die
  Passphrase beim Booten), muss geprüft werden; ich kann das nicht verlässlich sagen.
- Realistisch: ein **LUKS-Container oder eine eigene Partition** nur für Daten, Keys und
  den Git-crypt-Schlüssel. Nach jedem Neustart einmal per ssh entsperren; bis dahin
  laufen Jobs und MCP nicht. Das schützt vor Zugriff auf Plattenabbilder und beim
  Anbieterwechsel, nicht vor Root auf dem laufenden System.
- Der git-crypt-Schlüssel in einer `.authinfo.gpg` (base64, da binär) schützt nur den
  Schlüssel, nicht die Daten: Nach `git-crypt unlock` liegen die Dateien im Klartext auf
  der Platte. Außerdem fragt gpg auf einem Server ohne Eingabe nach der Passphrase. Das
  ist also eine Ergänzung, kein Ersatz für LUKS.
- Alternative ohne Partition: Arbeitskopie nur im RAM (`tmpfs`, z. B. `/dev/shm`). Das
  Archiv ist rund 40 MB groß. Nach jedem Neustart entsperrst du einmal per ssh (gpg-
  Passphrase, `git-crypt unlock`, Klon neu aufbauen). Auf der Platte liegt nie Klartext.
  Sync-Jobs und MCP starten danach. Zu klären: ob der Aufwand pro Neustart passt.
- Dazu: eigener Benutzer pro Aufgabe, Firewall, nur ssh mit Schlüssel, Updates, TLS über
  Reverse-Proxy (Caddy/nginx), Backups nur verschlüsselt.
- Der git-crypt-Schlüssel und das GitLab-Deploy-Token sollten nur Lese-/Schreibrechte
  auf genau dieses eine Repo haben (Deploy Key oder Project Access Token).

## Authentifizierung des MCP

Ist beim Instruction-MCP (`coach-instructions-mcp`) schon gelöst und wird übernommen:

- GitLab ist der Authorization Server. Der MCP-Server liefert nur die Protected-Resource-
  Metadaten (RFC 9728) und prüft jedes Token bei GitLab (`/oauth/token/info`: gehört es zu
  unserer OAuth-Anwendung und hat es den Scope `read_user`?). Danach prüft er den
  Benutzernamen gegen eine Allowlist (`COACH_ALLOWED_USERS`). Ergebnis wird bis zu 10 Minuten
  gecacht. In Claude trägst du Application-ID und Secret als Connector-Zugangsdaten ein.
- Dahinter: `COACH_ALLOWED_HOSTS` gegen DNS-Rebinding, Reverse-Proxy mit TLS, ein
  Healthcheck, ein Log pro Anfrage ohne Argumente und Tokens.
- Das funktioniert auch vom Handy, weil es ein normaler Custom Connector ist.

## Aufteilung in Projekte

| Projekt | Inhalt | Sichtbarkeit |
|---|---|---|
| `iicu-journal` (hier) | Bibliothek und CLI: archive, journal, gear | öffentlich |
| neu: MCP-Server | Server, OAuth, Tools, Deploy-Dateien (systemd, Caddy), importiert `iicu-journal` | privat |
| fddb-Projekt | Export-Skripte, aufgeräumt, eigenes Datenverzeichnis | privat |
| Archiv-Repo | nur Daten, `gear.toml`, `update.sh` | privat, git-crypt |

Der MCP kommt in ein **neues, privates Projekt**: Auth, Hosting und Deploy gehören nicht
in ein öffentliches Paket. Das hier bleibt die Bibliothek. Dafür sollten die
Auswertungen strukturierte Daten liefern (bei `gear` schon so: `build_gear_report`
liefert Daten, `format_report` den Text).

## Instruction-MCP ("Coach Claudi") erweitern?

Stand der Analyse (`/Users/jkuepper/Sport/Coach Claudi/coach-instructions-mcp`):

- Eine Python-Datei (`coach_mcp.py`, ca. 600 Zeilen), `mcp>=2.3`, Streamable HTTP,
  uvicorn hinter Reverse-Proxy, systemd-Dienst, Konfiguration nur über Umgebungsvariablen.
- Ein privates GitLab-Repo mit `.md`/`.txt`-Dateien wird per Deploy Key geklont und
  aktuell gehalten (Webhook, alle 5 Minuten, beim Zugriff höchstens alle 20 s).
- Sieben Tools. Schreiben nur mit `COACH_WRITE=1`, jede Änderung ist ein Commit "(by Claude)".
- Öffentliches GitHub-Repo, Version 0.2.0, mit Tests (`test_local.py`).
- Es ist **genau für ein Repo und einen Zweck** gebaut: Konfiguration steht in
  Modulvariablen, die beim Import gelesen werden (mit `SystemExit` bei fehlenden Werten),
  und Tool-Texte sind fest auf "Coach Claudi" ausgelegt. Als Bibliothek ist es so noch
  nicht importierbar.

Das Muster passt trotzdem genau: Das Archiv ist ebenfalls ein GitLab-Repo, das der VPS
aktuell hält. Wiederverwendbar sind die Teile `Gate` (OAuth, Webhook, Healthcheck, Log),
`verify_gitlab_token` und die Git-Synchronisierung.

Optionen:

| | Beschreibung | Vorteile | Nachteile |
|---|---|---|---|
| A | Den Instruction-MCP um Daten-Tools erweitern | ein Connector, ein Deployment | öffentliches Repo mit privaten Daten-Tools, schreibbare Instruktionen und reine Lese-Daten in einem Prozess, Fehler betreffen alles |
| B | Neuer privater Daten-MCP, Auth und Git-Sync kopiert | unabhängig, klein, schnell gebaut | doppelter Code |
| C | Gemeinsamen Kern herauslösen (Auth, Git-Sync, Gate), beide Server bauen darauf | kein doppelter Code, später auch ein gemeinsamer Server möglich | erst Umbau am funktionierenden Dienst |

Empfehlung: **B jetzt, C bei Gelegenheit.** Der Instruction-MCP läuft, ist öffentlich und
sollte nicht für etwas Neues angefasst werden. Der Daten-MCP wird ein neues, privates
Projekt, das Auth und Git-Sync zunächst übernimmt. Sobald der zweite Server steht, sieht
man, was wirklich gemeinsam ist, und kann es als kleines Paket (`gate` + `gitsync`) herauslösen.
Zwei Connectoren in Claude (zwei URLs, dieselbe GitLab-Anwendung oder je eine eigene) sind
kein Nachteil. Ein gemeinsamer Server ist später immer noch möglich.

Unterschiede, die den Daten-MCP vom Instruction-MCP trennen:

- Er schreibt nie und hat keinen Deploy Key mit Schreibrecht, sondern nur Lesezugriff.
- Das Archiv ist mit git-crypt verschlüsselt: Der Schlüssel muss auf den VPS (im
  LUKS-Volume), und der Server liest eine entschlüsselte Arbeitskopie.
- Die Daten sind groß (viele Dateien): Tools müssen Ergebnisse begrenzen und
  auswerten (Zusammenfassung statt Rohdaten), sonst läuft der Kontext von Claude voll.
- Zeitstempel: jedes Tool nennt den Stand der Daten (Commit und Zeit des letzten Syncs).

## Reihenfolge

1. Lokal fertigstellen: `gear.toml` (Aliase, Rad je Laufradsatz), `IICU-STAND`-Baseline,
   Regelcheck mit dir, vollständiger Archivlauf.
2. Archiv-CLI betriebstauglich: Lockdatei, Statusdatei (`status.json`: Quelle, Zeit,
   Ergebnis), eindeutige Exit-Codes, Meldung bei Teilfehlern, Test "nur GET".
3. VPS vorbereiten: Benutzer, LUKS-Volume, ssh, Firewall, Deploy-Key für GitLab,
   Timer für `archive all` (z. B. stündlich, Details der letzten 30 Tage), danach Commit und Push.
4. MCP-Projekt anlegen: Tools `status`, `gear_report`, `search_notes`, `journal`;
   OAuth über GitLab; Reverse-Proxy mit TLS; Test vom Mac und vom Handy.
5. Instruction-MCP einordnen (Modul oder getrennt).
6. fddb: Skripte aufräumen, Export als Job, als weiteres Modul.

## Entschieden

- Instruction-MCP läuft schon auf dem Strato-VPS; Code öffentlich, Instruktionen privat in GitLab.
- Zwei getrennte MCP-Server (Instruktionen und Daten), dieselbe GitLab-OAuth-Anwendung.
  Pro Server eigene Hostnamen/Ports, eigene Allowlist und eigener Systembenutzer.

## Offene Fragen

- Was bietet Strato bei Neuinstallation/Konsole (LUKS)? Welche Distribution?
- fddb: Wie entsteht der Export (Datei, Rhythmus, manuell oder automatisch)?
- GitLab: Gibt es eine eigene Instanz oder gitlab.com (gilt für OAuth und Deploy-Key)?
- Wie oft soll synchronisiert werden, und reicht ein Zustand von vor einer Stunde?
