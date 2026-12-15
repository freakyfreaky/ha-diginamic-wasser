# diginamic Wasserzähler (Netze BW Bürgerportal) für Home Assistant

Custom Component für Wasserzähler, die über das **diginamic-Bürgerportal** der Netze BW
ausgelesen werden (z. B. `buergerportal.metering.diginamic.de/frontend/rietheim-weilheim/login`).

## Was du bekommst

| Entität | Beschreibung |
|---|---|
| `sensor` Zählerstand | Zählerstand in m³, `total_increasing`, direkt im **Energie-Dashboard** (Wasser) nutzbar |
| `sensor` Verbrauch letzter Tag | Tagesverbrauch laut Portal, Attribut `datum` nennt den Tag |
| `sensor` Letzte Messung | Zeitstempel des neuesten Zählerstands (Diagnose) |
| `binary_sensor` Alarm | An, sobald das Portal eine Meldung zum Zähler führt (Leckage, Rückfluss, …) |
| `button` Historie importieren | Trägt alle Zählerstände seit Zählerstart in die Langzeitstatistik nach (siehe unten) |

## Installation

**Manuell:** Ordner `custom_components/diginamic_wasser` nach `/config/custom_components/` kopieren
(z. B. mit dem Add-on *File editor*, *Studio Code Server*, *Samba* oder SSH), Home Assistant neu starten.

**Marketplace:** Repository als *benutzerdefiniertes Repository* (Kategorie *Integration*) hinzufügen.

Danach: *Einstellungen → Geräte & Dienste → Integration hinzufügen → „diginamic Wasserzähler“*.

- **Zählernummer:** die 14-stellige Nummer auf der Vorderseite des Wasserzählers.
- **Gemeinde-Kennung:** der Teil aus der Portal-Adresse zwischen `/frontend/` und `/login`
  (Rietheim-Weilheim: `rietheim-weilheim`).

Der Zählerstand-Sensor lässt sich unter *Einstellungen → Dashboards → Energie → Wasserquellen*
auswählen.

## Wie oft werden Daten geholt?

Das Portal liefert **einen Zählerstand pro Tag** (zum Tagesende, 23:59:59 Ortszeit).
Die Integration fragt standardmäßig alle **6 Stunden** ab (einstellbar von 1 bis 24 Stunden
unter *Konfigurieren*). Häufigere Abfragen bringen keine neuen Werte und belasten nur das Portal.

Der Wert für „heute“ erscheint erst nach Mitternacht. Der Zählerstand ist deshalb im
Normalfall höchstens einen Tag alt.

## Historie nachtragen

Das Portal hält alle Zählerstände seit der Installation des Zählers vor. Mit dem Button
**„Historie importieren“** (am Gerät, Bereich *Konfiguration*) werden sie in die Langzeitstatistik
des Zählerstand-Sensors übernommen. Im Energie-Dashboard erscheint dann der Verbrauch seit
Zählerstart statt erst ab dem Tag der Einrichtung.

**Ablauf:**

1. Integration einrichten und **5 bis 10 Minuten warten**, bis Home Assistant die erste
   Statistik für den Sensor angelegt hat. Ohne sie meldet der Button einen Fehler.
2. Button drücken. Eine Benachrichtigung nennt Anzahl und Zeitraum der übernommenen Werte.

**Was dabei passiert:**

- Die Werte schließen nahtlos an die Live-Statistik an. Dazu wird die Summe so gesetzt, dass
  `Summe − Zählerstand` über die ganze Historie konstant bleibt. Die Summen vor dem Start des
  Live-Sensors sind dadurch **negativ**. Das ist gewollt und im Dashboard nicht sichtbar, nur die
  Differenzen zählen.
- Es werden nur echte Portalwerte übernommen, nichts wird interpoliert. Fehlt ein Tag
  (Funklücke), landet dessen Verbrauch beim nächsten vorhandenen Wert. Kurzfristige
  Auswertungen nach Stunden sind für die Historie nicht aussagekräftig, Tage, Monate und
  Jahre stimmen.
- Der Import ist wiederholbar. Stunden, für die schon eine Statistik existiert, werden nie
  überschrieben.

## Hinweise und Grenzen

- **Inoffizielle Schnittstelle.** Die Integration nutzt dieselbe JSON-Schnittstelle wie die
  Webseite des Bürgerportals. Sie ist nicht dokumentiert und kann sich mit einem Portal-Update
  ändern. Bei Ausfall bleiben die Sensoren `nicht verfügbar`, bis das Portal wieder antwortet.
- **Die Zählernummer ist das Passwort.** Das Portal nutzt sie als einzige Anmeldung. Die
  Integration zeigt deshalb nur die letzten vier Stellen in Gerätenamen und Entitäts-IDs.
  In Screenshots oder Support-Anfragen trotzdem nicht die volle Nummer posten.
- Die Statistiken im Energie-Dashboard werden zum Zeitpunkt des Abrufs gebucht, nicht exakt
  um Mitternacht. Für Tagesbilanzen ist das genau genug.
- Der Tagesverbrauch aus dem Portal läuft dem Zählerstand teils um einen Tag hinterher und
  kann um Kleinigkeiten von der Differenz zweier Zählerstände abweichen.

