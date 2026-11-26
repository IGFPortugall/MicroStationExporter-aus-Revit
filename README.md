# MicroStationExporter aus Revit

pyRevit-Prototyp fuer **Revit 2026**. Exportiert eine ausgewaehlte 3D-Ansicht als DGN V8: Bauteile aus Hauptmodell und direkten RVT-Verknuepfungen, ausgewaehlte Exemplar-/Typparameter und Connectoren samt Verbindungsgraph. Der freie Schreiber cadkit laeuft in einem separaten Python-Prozess. MicroStation und ein kostenpflichtiges SDK sind auf dem Exportrechner nicht erforderlich.

**Stand 0.5: Exportfehler behoben, B-Spline-Flaechentest ergaenzt.** Der normale Button erzeugt DGN V8 mit Facetten, Tags und Connector-Daten. Die widerspruechliche Grenze von 250.000 Dreiecken und leere Revit-Triangulierungen kleiner Flaechen sind behoben; der zuvor gescheiterte 848-Bauteil-Fall wurde bis zur geprueften 10,4-MB-DGN durchgetestet. **DGN Solidtest** ergaenzt die sieben bereits als native Teilkoerper unterstuetzten Quellbauteile um das Kanalformteil: drei seiner vier Koerper als native Solids, der Uebergang als native B-Spline-/Planarflaechen. Eine gemeinsame experimentelle DGN enthaelt damit Geometrie aller acht Stichprobenbauteile, aber noch nicht durchgehend native Solids. Attribute/Connectoren dieser Testdatei bleiben im Begleitpaket; CARF-Anschluesse und MicroStation-Abnahme fehlen. [Umfang, Toleranzen und Nachweise](docs/native-dgn-solid-test.md). Datenvertrag des Pruefpakets unveraendert 0.1.0.

**Ergaenzung: IFC-Koerpertest.** `DGN Bridge > Export > IFC-Koerpertest` prueft bis zu acht Bauteile aus der **aktuell geoeffneten orthogonalen 3D-Ansicht**, einschliesslich direkter Links. Die exakten Revit-Solids werden voruebergehend als DirectShapes exportiert, anschliessend werden alle temporaeren Modellobjekte zurueckgesetzt. IfcOpenShell und OpenCascade pruefen die IFC-Koerper; Parameter und Connectoren werden eingebettet und zurueckgelesen. Der Test faellt nicht auf Netze zurueck, wenn native DGN-Solids fehlen. Analytische Kontrollen und die Modellstichprobe bestaetigen echte IFC-Koerper, aber **cadkit 0.5.4 unterstuetzt den BRep-Transfer zu DGN nicht**. Details und Nachweise: [IFC-Test](docs/ifc-solid-test.md).

**Ergaenzung 0.5.1:** Der Solidtest speichert den lokal geschlossenen Kanal-Uebergang jetzt als gepruefte BRep samt Topologie- und Ruecklesekontrolle. Das ist ein internes Entwicklungsartefakt; die DGN-Solid-Abbildung bleibt offen. Auch der kontrollierte DGN-Export des bereits installierten AutoCAD 2025 uebertraegt den Testquader nicht. Keine neue Plugin-Abhaengigkeit, kein Lizenzkauf. [Befund und weitere Grenzen](docs/native-dgn-solid-test.md).

**BRep-Transferpruefung, 26.11.2026:** Externe Bentley-MIT-Referenz und
Strukturinventar ergaenzt; 86 Tests bestanden. Der Solidtest meldet den noch
fehlenden nativen BRep-Schreiber jetzt explizit im Dialog und unter
`brep_transfer` im Bericht. Das Kanalformteil hat weiterhin sechs Flaechen
anstelle eines nativen DGN-Uebergangskoerpers. Auch der untersuchte
AutoCAD-Import eignet sich nicht als Solid-Pruefer. Die lizenzkostenfreie
vollstaendige BRep-/CARF-Route ist damit weiterhin nicht nachgewiesen.

## Festgelegter Zielablauf

**Ziel beim Kunden: MicroStation CONNECT 10.17 mit CARF Live. Geliefert werden soll eine DGN-Datei zum direkten Oeffnen.** IFC/BRep bleiben interne Pruef- und Zwischenformate. Der Kunde importiert bisher IFC direkt in MicroStation; CARF-Attribute und Bauteiltausch muessen daher getrennt vom IFC-Import nachgewiesen werden. [Ausfuehrlicher Umsetzungsplan und aktueller Stand](docs/implementation-plan.md).

Der Button **DGN Bridge > Export > DGN exportieren** oeffnet ein eigenes Fenster fuer 3D-Ansicht, Parametersuche mit Exemplar-/Typfilter, Checkboxen, Zielordner und Dateiname. **Ansicht einlesen** ermittelt die vorhandenen Parameter. **DGN exportieren** startet Vorbereitung, Schreiben und technische Pruefung. Flaechen/Netze, vorhandene Kurven, Materialfarben, Quellflaechen-/Volumenwerte und Connector-Daten werden mitgefuehrt. Die letzte Parameterauswahl und der Zielordner werden benutzerbezogen gemerkt. Der IFC-Koerpertest bleibt separat. Drei farbige Ribbon-Icons mit Hell-/Dunkelvarianten unterscheiden Export, Vorbereitung und Koerpertest.

Interne Pakete landen automatisch im Unterordner `.dgnbridge-work`; die `.dgn` und ihr `.dgn.report.json` liegen direkt am gewaehlten Ziel. Zum Weitergeben der Geometrie und eingebetteten Daten ist kein JSON-Sidecar erforderlich. Der Bericht dokumentiert die Pruefung und die Grenzen. Echte DGN-Solids und native CARF-Connectoren bleiben das Entwicklungsziel.

**Vorgabe vom 26.11.2026: keine kostenpflichtige SDK-Lizenz.** Eingebunden sind `pycadkit==0.5.4`, `ezdgn==0.3.2` und `olefile==0.47`. ODA ist keine Abhaengigkeit. Lizenzen und Herkunft der mitgelieferten 3D-Vorlage: [Drittanbieter](THIRD_PARTY_NOTICES.md), [Seed](assets/README.md).

Die GitHub-Recherche liefert folgende Open-Source-Kandidaten. Fuer cadkit gibt es inzwischen eigene Schreib-/Lesetests; die Bewertung der weiteren Schreiber beruht auf Quellcode und Projektdokumentation. Eine MicroStation-Abnahme liegt nicht vor:

| Kandidat | Lizenz | Nutzbarer Umfang und offene Grenzen |
| --- | --- | --- |
| [TNYCL/cadkit](https://github.com/TNYCL/cadkit) | MIT oder Apache-2.0 | DGN-V8-Schreiber fuer einen Teil der Elementtypen, braucht eine vorhandene Seed-Datei. Zellen und Tags werden geschrieben; Netze werden als Shapes/Zellen ausgegeben. Kein nachgewiesener allgemeiner Solid-Export. Externe Abnahme steht laut Projekt aus. |
| [dgnlib im GDAL-Quellcode](https://github.com/OSGeo/gdal/tree/master/ogr/ogrsf_frmts/dgn) / [Standalone-Fork](https://github.com/rurban/dgnlib) | MIT/X | V7-Schreibfunktionen auch fuer Cone und 3D-Solid-/Surface-Header. Grundlage fuer einen begrenzten 3D-Versuch; kein fertiger Uebertrager beliebiger Revit-BRep-Koerper, Item Types oder nativer TGA-Connectoren. |
| [monozukuri-ai/ezdgn](https://github.com/monozukuri-ai/ezdgn) | MIT | V8 wird nur gelesen. Der V7-Schreiber ist auf 2D-Grundelemente begrenzt. Interessant fuer unabhaengiges Gegenlesen, derzeit kein 3D-Ausgabemodul. |

Fuer die Untersuchung sind Dateistruktur/Tags (cadkit) und echte Volumenkoerper getrennt nachzuweisen. Ein Flachennetz in einer gueltigen DGN erfuellt die Solid-Anforderung nicht. Fuer alle Kandidaten bleiben die nativen Connectoren der Kundenanwendung offen.

Der IFC-Test ergaenzt einen Weg fuer echte Solid-Geometrie mit eindeutiger Bauteilzuordnung und separaten OpenCascade-BRep-Dateien. Inzwischen bestehen acht Bauteile des Kundenmodells mit 27 Teilkoerpern die Pruefung; vier brauchen die dokumentierte IfcOpenShell-Option zur Flaechenorientierung. Die Dreiecksnetze des bisherigen DGN-Exports enthalten nicht die urspruenglichen exakten Flaechen. Ein freier DGN-BRep-Schreiber bleibt erforderlich. Native Anschluesse zum Weiterzeichnen muessen in CARF Live nachgewiesen werden; gespeicherte Portdaten allein beweisen diese Funktion nicht.

Der erste DGN-Schreiber ist jetzt als ausdruecklicher Prototyp eingebunden. Technisches Zuruecklesen prueft Einheiten, Lage, Facetten, Attribute und Portzuordnung. Der Koerpertyp ist dabei bewusst **Shape/Cell**, kein Solid. Oeffnen, Darstellung und Speichern in MicroStation muessen separat bestaetigt werden.

Quellen: [cadkit-Schreibumfang und Abnahmestatus](https://cadkit.org/docs/guides/write-dgn-v8/), [GDAL-DGN-Schreibfunktionen](https://github.com/OSGeo/gdal/blob/master/ogr/ogrsf_frmts/dgn/dgnwrite.cpp), [ezdgn-V8-Grenzen](https://github.com/monozukuri-ai/ezdgn/blob/main/docs/v8/SCOPE.md), [Revit 2026 SAT/STEP](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-DocumentPresent/files/GUID-3DB1BE86-401E-4A3A-8AAC-791A2862B230.htm).

## Installation

Voraussetzungen: Revit 2026, kompatibles pyRevit mit IronPython 2.7, sowie installiertes CPython 3.10 oder neuer (64 Bit; getestet mit 3.13). Nur die reine Vorbereitung kommt ohne Zusatzpakete aus. Die DGN-Bibliotheken werden einmalig installiert; beim Export ist kein Netzwerkzugriff erforderlich.

1. Dieses Repository lokal ablegen.
2. In PowerShell im Repository `& .\tools\install_dgn_runtime.ps1` ausfuehren. Erstellt eine isolierte `.cadkit-venv`; installiert keine Pakete in Revit.
3. Den Ordner `pyrevit` dieses Repositorys als pyRevit-Erweiterungspfad eintragen. Der Pfad muss auf den **Elternordner** von `DgnBridge.extension` zeigen.
4. pyRevit neu laden oder Revit neu starten, sobald kein anderer pyRevit-Dialog offen ist.
5. Reiter **DGN Bridge**, Panel **Export**, Schaltflaeche **DGN exportieren**. **Export vorbereiten** bleibt fuer Diagnosepakete vorhanden.

Beispiel fuer diesen Checkout:

```powershell
pyrevit extensions paths add "C:\Users\Portugall\ClaudeCode\MicroStationExporter-aus-Revit\pyrevit"
```

Zum Entfernen diesen Erweiterungspfad aus den pyRevit-Einstellungen entfernen und neu laden. Es werden keine ausgelieferten pyRevit-Erweiterungen veraendert.

Fuer den optionalen IFC-Test zusaetzlich `& .\tools\install_ifc_runtime.ps1` ausfuehren. Erfordert CPython ab 3.11 (64 Bit; getestet mit 3.13) und installiert IfcOpenShell/OpenCascade in derselben lokalen Umgebung. Danach die gewuenschte 3D-Ansicht oeffnen, **IFC-Koerpertest** starten, Parameter uebernehmen und die angezeigte Stichprobe starten. Die Ausgabe landet unter `exports/ifctest_<Kennung>/analysis/`, insbesondere `test_with_metadata.ifc`, `*.brep` und `report.json`. Die ausgewaehlten Bauteile werden als ganze Koerper geprueft, nicht am Schnittbereich beschnitten.

## Bedienung

1. Eine orthogonale 3D-Ansicht auswaehlen. Die aktive Ansicht steht oben.
2. Dauerhafte Sichtbarkeit, Filter und Phasen in dieser Ansicht vorbereiten. Temporaeres Ausblenden/Isolieren und temporaere Ansichtseigenschaften vorher beenden.
3. Die tatsaechlich vorhandenen Parameter aus Hauptmodell und Links auswaehlen. Exemplar- und Typparameter sind getrennt. Shared-Parameter werden ueber GUID, eingebaute Parameter ueber ID und andere Projektparameter modellgebunden identifiziert.
4. Bei **DGN exportieren** eine neue `.dgn`-Zieldatei festlegen und Export starten. Geometrie und Connectoren werden immer erfasst. Vorhandene Dateien werden nicht ueberschrieben.
5. Der Export schreibt erst nach erfolgreicher Geometrie-, Attribut- und unabhaengiger Strukturpruefung eine finale DGN. Abbruch und Zeitlimit beenden den separaten Prozess. Pruefpakete bleiben fuer Diagnose erhalten.
6. Den danebenliegenden `.dgn.report.json` beachten: fehlende Geometrie, entfernte degenerierte Dreiecke, Quellhinweise und offene Abnahmepunkte.
7. Bei **Export vorbereiten** kann weiterhin nur ein Diagnosepaket, optional ohne Geometrie, geschrieben werden.

Das Revit-Modell und seine Ansichten werden nicht bearbeitet. Der Export liest die Revit-API und schreibt die DGN mit cadkit; er benutzt keinen nativen Revit-Dokumentexport. Es gibt keine Modelltransaktionen, Saves oder Uploads. Modell- und Parameternamen koennen vertrauliche Projektinformationen enthalten: Exportdateien und Arbeitsordner gehoeren nicht ins Git-Repository.

## Paket

```text
dgnprep_<UTC-Zeit>_<Kennung>/
  manifest.json       Schema, Quellen, Ansicht, Transformationen, Einstellungen, Pruefsummen
  elements.jsonl      Eine Zeile pro Bauteil mit Parametern und Connectoren
  connections.json   Deduplizierter Verbindungsgraph
  geometry/*.json    Pro Bauteil zugeordnete Vorschaugeometrie und Quellkoerper-Messwerte
  report.json        Zaehler, Probleme und Grenzen des Prototyps
```

Details: [Datenvertrag](docs/data-contract.md), [Pruefplan](docs/validation.md).

Der erste vollstaendige Live-Test in Revit 2026 erfasste 273 Bauteile (81 aus einer RVT-Verknuepfung), 184 Connectoren und 160 Verbindungen. Fuenf Bauteile lieferten keine Vorschaugeometrie und sind entsprechend gekennzeichnet. Testergebnisse und verbleibende Nachweise stehen im Pruefplan.

## Tests

```powershell
& .\.cadkit-venv\Scripts\python.exe -m unittest discover -s tests -v
& .\.cadkit-venv\Scripts\python.exe tools/validate_package.py "C:\Pfad\zum\dgnprep_Paket"
& .\.cadkit-venv\Scripts\python.exe tools/export_dgn.py --package "C:\Pfad\zum\dgnprep_Paket" --output "C:\Export\Modell.dgn"
```

Mit installierten IFC-Abhaengigkeiten umfasst die Suite 37 Tests: Paketregeln, echte DGN-Rundlaeufe, Unicode, lange Werte, Links, Anschlussgraph, Schreibschutz, Fehlerabbrueche und IFC-Koerperkontrollen. Ohne IFC-Abhaengigkeiten werden sieben IFC-Tests ausdruecklich uebersprungen. CI installiert alle Testabhaengigkeiten. `validate_package.py` prueft nur das interne Paket. Der DGN-Schreiber liest die Ausgabe mit cadkit zurueck, vergleicht alle Geometriepunkte/Tags/JSON-Nutzdaten und kontrolliert sie zusaetzlich mit ezdgn und olefile. Das ersetzt keine MicroStation-Abnahme. Details: [DGN-Vertrag und Pruefergebnisse](docs/dgn-export.md).

## Bewusste Grenzen

- Direkte, geladene RVT-Verknuepfungen werden mit ihrer Sichtbarkeit in der Hostansicht ausgewertet. Verschachtelte Links werden als Fehler protokolliert; es gibt keinen stillen Export des gesamten Linkmodells.
- Die Auswahl benutzt den Revit-Ansichtscollector plus konservativen Bounding-Box-Test am 3D-Schnittbereich. Ueberdeckte Elemente bleiben enthalten. Randfaelle koennen zusaetzliche Kandidaten liefern.
- Ein ausgewaehltes Bauteil wird vollstaendig in der Detailstufe aufbereitet, **nicht am Schnittbereich abgeschnitten**. Untergeometrie kann von ansichtsspezifischen Darstellungsregeln abweichen.
- Koordinaten liegen im internen Koordinatensystem des Hauptmodells, in Millimetern. Verknuepfungstransformationen sind bereits angewendet. Shared Coordinates sind noch kein Ausgabeformat.
- Maximal 5.000 Kandidaten, 250.000 ausgewaehlte Parameterwerte und 2 Millionen Vorschau-Dreiecke pro Lauf; bei Ueberschreitung Abbruch statt stiller Kuerzung. Maximal 100.000 Dreiecke je Bauteil; Ueberschreitungen werden als unvollstaendige Geometrie und Fehler ausgewiesen.
- Vorbereitung und DGN-Schreiber verwenden dieselbe Grenze von 2 Millionen Eingabe-Dreiecken. Leere Triangulierungen werden einmal mit Revit-Detailstufe 1.0 wiederholt; weiterhin fehlende Flaechen bleiben Fehler. Vorbereitungsfehler verhindern die DGN-Ausgabe. Bauteile ohne Geometrie bleiben als unsichtbare Zellen mit Daten erhalten; ihr Schluessel steht im Bericht.
- Degenerierte Dreiecke mit Kreuzproduktquadrat <= 1e-12 mm^4 werden mit Zaehler und Bauteilzuordnung entfernt. Quellkoerper-Messwerte bleiben als Metadaten erhalten und sind kein DGN-Solid-Nachweis.
- Cadkit schreibt Zelleinfuegeurspruenge bei 0; alle Komponenten liegen in Weltkoordinaten. Connectorpositionen stehen korrekt in Markern und Daten. Farben werden an die Seed-Palette angenaehert; Transparenz wird nicht wiedergegeben.
- Vorhandene CAD-/IFC-Importe liefern nur die in Revit zugreifbaren Daten. Fehlende Originalparameter oder Anschluesse werden nicht rekonstruiert.
- Connectoren werden ueber API-Referenzen verbunden, niemals aufgrund raeumlicher Naehe. Gegenstellen ausserhalb der Exportauswahl bleiben explizit externe Referenzen. Physische und logische Verbindungen bleiben getrennt.
- Nach einem Abbruch bleibt ein `.partial`-Verzeichnis mit `failure.json`. Es ist kein fertiges Exportpaket.

## Naechste Nachweise

1. Verlustfreien Solid-Transfer mit eindeutiger Bauteilzuordnung pruefen.
2. Echte DGN-Koerper und gegebenenfalls Item Types nachweisen; die vorhandenen Zellen/Tags reichen fuer dieses Ziel nicht aus.
3. Fuer die bekannte Zielbasis MicroStation CONNECT 10.17 / CARF Live den genauen CARF-Build, Referenzdateien und den Bauteiltausch pruefen; erst dann native TGA-Anschluesse abbilden.
4. In der Zielanwendung speichern, neu oeffnen und Geometrie, Attribute und Anschlussfunktion pruefen.

## API-Quellen

- [Revit: sichtbare Elemente eines Links in der Hostansicht](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/968b52a0-de55-2f96-de40-968812bc41c7.htm)
- [Revit: Connector](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/11e07082-b3f2-26a1-de79-16535f44716c.htm)
- [Bentley: MicroStation Python](https://bentleysystems.service-now.com/community?id=kb_article&sysparm_article=KB0040614)
- [Bentley: Python-Beispiele 2026, Item Types](https://bentleysystems.service-now.com/community?id=kb_article_view&sysparm_article=KB0049541)

Die MIT-Lizenz dieses Repositorys umfasst den eigenen Code. Revit, pyRevit und Bentley-Produkte behalten ihre jeweiligen Lizenzbedingungen.
