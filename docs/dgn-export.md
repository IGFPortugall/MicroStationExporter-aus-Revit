# DGN-Prototyp 0.2

## Fehlerkorrektur vom 26.11.2026 (Stand 0.5)

Der Button `DGN exportieren` brach bei der gespeicherten Parkhaus-Auswahl wegen einer abweichenden Grenze von 250.000 Dreiecken ab. Vorbereitung und Writer verwenden jetzt dieselbe Grenze von 2.000.000. Zusaetzlich lieferte `Face.Triangulate()` bei zehn kleinen Flaechen von zwei Rohrzubehoer-Familien und einer verknuepften Leuchte `None`. Ein gezielter Wiederholungsversuch mit `Triangulate(1.0)` liefert alle zehn Flaechen. Weiterhin fehlende Flaechen werden als Fehler behandelt; kein stilles Weglassen. Die Wiederholung wird in der Geometrie protokolliert.

Der grosse Regressionstest verwendet die gespeicherte Auswahl und die urspruenglichen Parameter-/Portdaten des 848-Bauteil-Pakets; die drei fehlgeschlagenen Geometrien wurden erneut aus Revit gelesen. Das ist **nicht** die inzwischen geaenderte aktuelle Sichtbarkeit. Ergebnis `Parkhaus_Regression_848_20261126.dgn`: 10.406.400 Byte, 848 Bauteile (269 aus Links), 1.110 Connector-Datensaetze, 1.184 Graphkanten. 313.122 Eingabedreiecke; 1.490 degenerierte Dreiecke im Bericht ausgewiesen, 311.632 ausgegeben. 40 geometrieleere Bauteile bleiben als Metadaten erhalten. Cadkit prueft Geometrie/Tags/JSON, ezdgn bestaetigt 311.632 Shapes und 25.376 gueltige Tag-Zuordnungen; maximaler Koordinatenfehler 1,75e-10 mm. OLE-Struktur ohne Lesefehler.

Die separat neu gelesene Ansicht 6184071 hatte beim Test nur noch 81 sichtbare Host-Bauteile, keine Links/Connectoren, 972 Dreiecke. Auch daraus entstand `Parkhaus_Ansicht_20261126.dgn` mit 98.816 Byte. Kein Modell-/Ansichtszustand wurde fuer die Tests veraendert. Der Button selbst wurde nicht automatisiert angeklickt. Beide Dateien sind V8-Facettenexporte mit Daten, keine nativen Solid-/CARF-Abnahmen.

## Dateivertrag

Die Ausgabe ist eine DGN V8 mit einem 3D-Modell, Master Units Meter und Sub Units Millimeter. Geometrie kommt aus den bereits nach Host-internen Millimetern transformierten Vorschauvertices. Cadkit konvertiert die Einheiten; Linktransformationen werden nicht nochmals angewendet.

Pro Revit-Bauteil entsteht eine Zelle `RVT_<Schluesselprefix>`. Ihre Komponenten sind Dreiecksflaechen (DGN Shapes, Typ 6), gegebenenfalls Linien/Polylinien/Punkte. Kategorie-IDs ergeben eindeutige Levelnamen. Ohne Geometrie bleibt eine unsichtbare Metadatenzelle. Die Bauteilkennung ist vollstaendig im Tag `DgnBridge/Key` gespeichert; Zellnamen sind nur eine Kurzkennung.

**Kein nativer Solid oder SmartSolid.** Die Messwerte des urspruenglichen Revit-Solids stehen in den Metadaten und beweisen keinen Volumenkoerper in der DGN. Ein nachtraegliches Verschweissen der Dreiecke wurde nicht implementiert und waere noch kein verlustfreier BRep-Transfer.

Attribute sind echte angehaengte DGN-Tags (Typ 37 mit Tag-Set-Definitionen), keine Item Types. Lesbare Parameter-Tags enthalten Scope, bereinigten Namen und Schluesselhash. Lange Anzeigevorschauen werden erkennbar gekuerzt. Die vollstaendigen Werte, Datentypen, Einheiten, Rohwerte und Status stehen verlustfrei im eingebetteten JSON. Fehlend/unbelegt ist nicht Null oder leer.

`DgnBridge/JsonChunks` gibt die Anzahl der Tags `Json_00000`, `Json_00001`, ... an. Diese enthalten je maximal 1000 ASCII-Zeichen eines JSON-Texts mit Unicode-Escapes. Zusammenfuegen, SHA-256 gegen `JsonSha256` pruefen, dann JSON parsen. Dadurch bleiben auch Sonderzeichen und sehr lange Werte erhalten. `read_payload()` zeigt den Decoder.

Connectoren erhalten eigene `PORT_...`-Zellen auf `RVT_Connectors`: Punkt am Anschluss und, falls verfuegbar, eine 50-mm-Richtungslinie. Ihre Tags enthalten den kompletten Anschlussdatensatz und den Bauteilschluessel. Ports ohne Position bleiben unsichtbare Datensaetze. Die unsichtbare Zelle `DGN_Bridge_Metadata` enthaelt das Quellmanifest und den deduplizierten Graphen inklusive externer Referenzen. Alle Daten sind in der DGN eingebettet. Eine unbekannte Bentley-Fachanwendung kann damit noch nicht automatisch Rohre weiterzeichnen.

Cadkit 0.5.4 schreibt den Einfuegeursprung der Zellen als Null. Die Komponenten bleiben an korrekten Weltkoordinaten. Position/Orientierung der Ports darf deshalb nicht aus dem Zellursprung abgeleitet werden. Materialfarben werden auf die Seed-Palette abgebildet; Transparenz und Render-Materialien werden nicht nachgebildet.

## Pruefung vor Freigabe der Datei

1. Paketchecksummen, Datenvertrag und Vorbereitungsfehler pruefen. Fehler verhindern den DGN-Export.
2. Cadkit zuruecklesen: ein 3D-Modell, alle Zellen, Tags, eingebetteten JSON-Daten sowie alle ausgegebenen Geometriepunkte vergleichen, Toleranz 0,00001 mm.
3. Ezdgn unabhaengig lesen: 3D-Dimension, alle Dreieckspunkte, Shape-/Tagzaehler, eindeutige Elementkennungen und gueltige Tag-Ziele pruefen.
4. Olefile: alle CFB-Streams lesen und Strukturprobleme ausschliessen.
5. Erst dann DGN und Bericht publizieren; vorhandene Dateien bleiben erhalten. Ein Prozessabbruch kann `.partial`-Dateien hinterlassen, diese sind keine fertige Ausgabe.

Dies belegt technische Lesbarkeit in zwei freien Bibliotheken. MicroStation-Oeffnen, Fit View, korrekte Schattierung, Tag-Anzeige und Speichern/erneutes Oeffnen bleiben eine externe Abnahme. Auch [cadkit selbst](https://github.com/TNYCL/cadkit/blob/965567ac854c37b04d2325fe130367b3dea09d03/docs/dgn/ACCEPTANCE.md) beansprucht bisher keine solche Abnahme.

## Messlauf vom 26.11.2026

Quelle: vorhandenes Revit-2026-Pruefpaket, orthogonale 3D-Ansicht mit direktem RVT-Link, zehn ausgewaehlte Parameterdefinitionen.

| Pruefung | Ergebnis |
|---|---|
| Bauteile | 273: 192 Host, 81 Link |
| Anschlussdatensaetze / Graphkanten | 184 / 160 |
| Geometrie | 66.403 Dreiecks-Shapes aus 66.539 Quelldreiecken |
| Degenerierte Dreiecke | 136 protokolliert entfernt; Kreuzproduktquadrat <= 1e-12 mm^4 |
| Bauteile ohne Geometrie | 5, als Daten erhalten |
| Hauptzellen | 458: 273 Bauteile + 184 Ports + 1 Exportmetadaten |
| Tags | 8.475, Werte/Zuordnungen zurueckgelesen |
| Geometriepruefpunkte | 199.911, groesste Abweichung ca. 2,91e-11 mm |
| Dateigroesse | 2.265.600 Byte, ca. 2,27 MB |
| Konvertierung des fertigen Pakets | ca. 5 Sekunden; Revit-Aufbereitung kommt hinzu |
| Automatisierte Tests | 30 bestanden, inklusive echter V8-Dateien und Fehlerfaellen |
| MicroStation | Nicht getestet; auf dem Exportrechner nicht installiert |

Die geringe Dateigroesse dieses Ausschnitts ist keine Zusage fuer das Gesamtprojekt oder einen zukuenftigen Export echter Volumenkoerper.

## Integration in Revit 2026

Der separate Schreiber wurde erfolgreich aus Revit/IronPython 2.7.12 gestartet: dasselbe 273-Bauteile-Paket ergab `cadkit_aus_revit.dgn`, 2.265.600 Byte, ca. 4,89 Sekunden. Auch der unabhaengige Leser verglich alle Dreieckspunkte, maximale Abweichung 2,91e-11 mm. Alle 8.475 Tag-Ziele existieren.

Danach wurde die inzwischen anders eingestellte aktuelle 3D-Ansicht erneut aus Revit gelesen und ohne manuelle Zwischenschritte bis zur DGN verarbeitet: 128 Bauteile (78 Host, 50 Link), 16.562 ausgegebene Dreiecke, 607.744 Byte. Elf Bauteile hatten keine Geometrie; diese Auswahl lieferte keine Connectoren. Der komplette Lauf dauerte ca. 42,7 Sekunden, davon ca. 1,32 Sekunden im DGN-Schreiber. Aktive Ansicht und Zustand des 3D-Schnittbereichs blieben unveraendert. Die abweichenden Zaehler folgen der aktuellen Ansichtsauswahl; die Connectorpruefung stammt aus dem oben dokumentierten 273-Bauteile-Paket.

Ein Abbruchtest aus IronPython beendete den Hilfsprozess ohne finale DGN und ohne finalen Bericht. Das neue Buttonskript kompiliert in IronPython. Nach pyRevit-Reload wurde `DGN Bridge > Export > DGN exportieren` als sichtbarer/geladener Befehl nachgewiesen. Die interaktive Dialogbedienung durch den Benutzer steht noch aus; der Button wurde nicht programmgesteuert angeklickt.

## Weiterer Nachweis fuer das eigentliche Ziel

Exakte Revit-Solid-Geometrie braucht einen eigenen Transferweg und einen freien Schreiber fuer die passenden DGN-Koerpertypen. Das aktuelle Dreiecksnetz ist dafuer kein Ersatz. Native Anschlussfunktion braucht zusaetzlich einen bekannten Zieldatentyp der tatsaechlichen Bentley-Fachanwendung. Bis dahin lauten `native_solids_created` und `native_connectors_created` im Bericht explizit `false`.
