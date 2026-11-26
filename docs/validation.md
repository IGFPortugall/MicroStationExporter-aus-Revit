# Pruefplan

## Aktueller Nachweis BRep-Transfer, 26.11.2026

86 automatisierte Tests bestanden. Neu: externe Bentley-MIT-Referenz,
Ablehnung beschaedigter V8-Container, getrennte Bewertung von Solid-Headern
und opaken Koerperdaten. Ein geschlossener NURBS-Kontrollkoerper darf trotz
erfolgreicher lokaler Rekonstruktion nicht als DGN-BRep gelten.

Erneuter Acht-Bauteil-Lauf aus der Kommandozeile:
`exports/dgntest_20261126_brep_transfer_gate/`. Die DGN bleibt byteidentisch:
83 Solid-Teile und sechs Flaechen, 60924 Byte. `brep_transfer` verknuepft
einen geschlossenen BRep-Pruefkoerper mit Quellschluessel und SHA-256;
`native_brep_bodies_written` ist 0. 40 Parameterwerte, zehn Connectoren und
zehn Verbindungen bleiben im Begleit-JSON. Keine neue Revit-Livepruefung
oder Zielsoftware-Abnahme in diesem Schritt.

Zwei reproduzierte AutoCAD-Importproben:
`exports/autocad_import_controls_20261126/` und
`exports/autocad_import_bentley_20261126/`. Beide Prozesse enden erfolgreich,
beide liefern null `3DSOLID`. Die Bentley-Referenz liefert 34 andere Objekte.
Dieses Ergebnis bestaetigt keine Fehlerfreiheit unseres Schreibers und
qualifiziert AutoCAD nicht als Solid-Leser fuer diese Pruefung.

## Vorheriger Nachweis 0.5, 26.11.2026

80 automatisierte Tests bestanden. Zwoelf neue Regressionen betreffen leere Revit-Flaechennetze, die gemeinsame Exportgrenze, native B-Spline-Flaechen, UV-Trimmgrenzen, beschaedigte Datensaetze und die klare Trennung geschlossener lokaler Geometrie von nativen DGN-Solids. [Exportfehler und 848-Bauteil-Test](dgn-export.md), [B-Spline-Nachweis samt Toleranzgrenzen](native-dgn-solid-test.md).

Installierter Worker aus Revit erfolgreich (`33f941116081`), 83 native Solid-Teile plus sechs Flaechen in der gemeinsamen Acht-Bauteil-Testdatei. 40 Parameterdatensaetze, zehn Connectoren und zehn Graphkanten unveraendert im Begleitpaket. MicroStation CONNECT 10.17 und CARF Live sind weiterhin nicht abgenommen.

## Automatisierte Offline-Tests

Identitaet bei mehrfach platzierten Links, Dokumentnamensraeume, Connector-Owner, Transformationen von Punkten gegenueber Richtungen, Spiegelung, Schnittbereich-Randfaelle, keine Verbindung bei bloss deckungsgleichen Ports, Gegenstellen ausserhalb der Auswahl, deduplizierte Verbindungen, UTF-8, Checksummen, ungueltige Dreiecke, doppelte IDs, Abbruch und Pfadsicherheit.

## Live-Pruefung Revit 2026

Der Prototyp wurde am 26.11.2026 in Revit 2026 (Build 26.5.0.55), pyRevit 7.0.0.26278 und IronPython 2.7.12 auf einem vorhandenen Modell read-only ausgefuehrt. Die untersuchte 3D-Ansicht wurde ohne Aktivieren oder Bearbeiten gelesen; das Modell war bereits vor dem Test geaendert. Reale Pruefpakete bleiben lokal und werden nicht committet.

| Ergebnis des abgeschlossenen Durchlaufs | Wert |
| --- | ---: |
| Bauteile im Hauptmodell | 192 |
| Bauteile aus einem direkten RVT-Link | 81 |
| Bauteile insgesamt | 273 |
| Connectoren | 184 |
| Verbindungen | 160 (128 physisch, 32 logisch) |
| Verbindungen innerhalb des Pakets | 104 |
| Verbindungen zu Gegenstellen ausserhalb der Auswahl | 56 |
| Gewaehlte Parameterdefinitionen | 10 |
| Parameterwerte vorhanden / ungesetzt | 933 / 685 |
| Parameter nicht vorhanden / nicht fuer das Quellmodell anwendbar | 950 / 162 |
| Vorschau-Dreiecke | 66.539 |
| Gemeldete Fehler | 0 |
| Warnungen | 5 leere Geometrien, 1 Zusammenfassung fehlender Parameter |
| Laufzeit einschliesslich interner Paketpruefung | etwa 141 Sekunden |

Die leeren Geometrien betreffen zwei allgemeine Modellinstanzen und drei Rohrformteile. Sie bleiben mit Identitaet und Metadaten im Paket; ihre Vorschaugeometrie ist als unvollstaendig markiert. Die Warnungen sind zu pruefen, bevor Vollstaendigkeit zugesagt wird. Fehlende Parameter entstehen unter anderem durch die bewusst gemeinsame Auswahl fuer unterschiedliche Kategorien und beide Quellmodelle.

Die unabhängige Paketvalidierung mit CPython prueft dasselbe Ergebnis ausserhalb von Revit. 22 automatisierte Offline-Tests bestehen. Im Live-Test gefundene IronPython-Probleme mit Umlauten im ASCII-JSON-Encoder und mit zeilenweisem UTF-8-Lesen sind korrigiert: geschrieben wird UTF-8, gelesen werden die begrenzten Metadaten als ganzer Text. Der Anschlussgraph wird unabhaengig von Dictionary- und Datensatzreihenfolgen reproduzierbar erzeugt.

Der Test ist ein Funktionsnachweis an einem begrenzten Ausschnitt, kein Nachweis fuer grosse Gesamtmodelle, eine 500-MB-Grenze, DGN-Solids oder native Bentley-Anschluesse. Dialogbedienung ueber die neue Schaltflaeche und die folgenden Modellfaelle sind separat zu erproben.

## Noch abzuarbeitende Modellfaelle

| Fall | Erwartung |
| --- | --- |
| Rohr, Bogen, T-Stueck, Geraet, Daemmung | Geometrie und Anschluesse eindeutig zugeordnet |
| Getrennte Exemplar-/Typparameter, gleiche Namen | Keine Vermischung, Mehrdeutigkeit sichtbar |
| Zweifach platzierter Link, gedrehter/gespiegelter Link | Unterschiedliche Identitaeten, richtige Koordinaten/Achsen |
| Schnittbereich schneidet Rohr | Gesamtes Bauteil; Gegenstelle ausserhalb der Auswahl explizit |
| Link per Host-/verknuepfter Ansicht gesteuert | Kandidaten stimmen mit vereinbarter Sichtbarkeit ueberein |
| Verschachtelter oder ungeladener Link | Fehlerbericht, keine unbemerkte Vollstaendigkeitszusage |
| Importmesh, freie Form, Leergeometrie | Korrekter Typ und sichtbare Einschraenkungen |
| Laufabbruch und Elementlimit | Kein als fertig ausgegebenes Teilpaket |

## Spaeter: Bentley-Abnahme

Seit Stand 0.2 gibt es einen ersten cadkit-DGN-Schreiber. 30 automatisierte Tests bestehen; der grosse technische Test umfasst 273 Bauteile, 184 Anschlussdatensaetze und 160 Verbindungen in einer ca. 2,27 MB grossen DGN. Geometriepunkte und vollstaendige Tags/JSON-Daten wurden zurueckgelesen, Struktur und Dreieckskoordinaten zusaetzlich mit ezdgn/olefile geprueft. Details und Grenzen stehen in [dgn-export.md](dgn-export.md). Dies ist ein Facetten-/Zellenexport und noch kein Solid-Nachweis.

Vor einer Zusage echter DGN-Solids: DGN neu oeffnen, Koerpertyp, Lage, Volumen, Bounding Box, Hohlraeume und Messwerte gegen Referenz innerhalb vereinbarter Toleranzen pruefen. Attribute aus DGN zuruecklesen und strukturiert vergleichen. Connectoren in genau der Kundenanwendung durch tatsaechliches Anschliessen und Wiedereroeffnen testen. Ohne diese Zielanwendung ist die native Anschlussfunktion ungetestet.
