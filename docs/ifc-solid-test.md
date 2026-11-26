# IFC-Koerpertest

## Ergebnis und Abgrenzung

Die analytischen Kontrollfaelle liefern echte geschlossene OpenCascade-Koerper aus IFC4: Hohlrohr, Rohrbogen und gedrehte/verschobene Wand mit Durchbruch. Zusaetzlich liegt inzwischen der native Revit-Export der Modellstichprobe vor: acht Bauteile mit 27 Teilkoerpern bestehen nach der unten beschriebenen Lesekorrektur die Pruefung. Das ist ein IFC-/BRep-Nachweis, noch keine echte DGN-Solid-Ausgabe. Das Lieferziel bleibt eine DGN zum direkten Oeffnen in MicroStation.

Der anschliessende DGN-Versuch mit cadkit 0.5.4 scheitert am fehlenden BRep-Schreibweg:

- Ein neutraler Entitaetstyp `brep` wird bereits beim Einlesen des cadkit-Dokuments abgelehnt: `unknown variant brep`.
- Ein BRep-Datensatz als `unknown` fuehrt zwar zu 7.680 DGN-Bytes, aber zu **null Modellelementen**, sowohl laut cadkit als auch laut ezdgn. Eine Dateiendung bzw. ein erfolgreicher Funktionsaufruf ist somit kein Solid-Nachweis.
- Der Test verwendet keinen Mesh-Ersatz und veroeffentlicht keine dieser leeren Versuchsdateien als fertige DGN. Beide Befunde stehen im Bericht. Daraus folgt keine allgemeine Unmoeglichkeit eines freien DGN-Solid-Schreibers; die Aussage betrifft den eingebundenen cadkit-Schreibweg.

## Bedienung

1. Einmal `tools/install_ifc_runtime.ps1` ausfuehren (CPython 3.11+ x64; hier mit 3.13 getestet).
2. Die gewuenschte orthogonale **3D-Ansicht aktivieren**. Der Test waehlt keine andere Ansicht und blendet keine Kategorien um.
3. `DGN Bridge > Export > IFC-Koerpertest` starten.
4. Die Parameter uebernehmen bzw. aendern. Kennungen und Connectoren werden immer erfasst.
5. Die angezeigte Stichprobe von maximal acht Bauteilen pruefen und `IFC-Test starten` waehlen.

Ausgabe unter `exports/ifctest_<Kennung>/`:

```text
source.ifc                     nativer Revit-IFC4-DTV-Export der Solid-Proxys
mapping.json                   Zuordnung temporaerer IFC-Produkte zu Originalbauteilen
dgnprep_.../                   Parameter, Portdaten, Graph und Quellreferenz
analysis/test_with_metadata.ifc IFC mit vollstaendigen Metadaten und IFC-Ports
analysis/<Bauteilschluessel>.brep  native OpenCascade-Geometrie, in Metern
analysis/report.json           Geometrievergleich, Datenabgleich und DGN-Schreibversuche
analysis/failure.json          bei einem fehlgeschlagenen Analyselauf
```

Das Modell wird weder gespeichert noch synchronisiert. Der native IFC-Export braucht eine Revit-Transaktion. Alle temporaeren DirectShapes und die Exportansicht werden durch Rollback entfernt, auch bei Exportfehlern; ein nicht bestaetigter Rollback erzeugt einen Fehler. Bereits geschriebene Dateien bleiben erhalten. Vorhandene Testordner werden nicht ueberschrieben.

## Daten- und Geometrieweg

Die Kandidaten stammen aus dem bestehenden ansichtsbezogenen Collector, inklusive direkter geladener Links und konservativer Schnittbereichsauswahl. Hoechstens 10.000 Kandidaten werden zugelassen; die Koerperstichprobe umfasst hoechstens acht Bauteile und 32 Solids je Bauteil. Ein sichtbares, physisch verbundenes Rohr/Formstueck-Paar wird bevorzugt. Danach werden unterschiedliche Kategorien und Links beruecksichtigt. Ausgelassene ungeeignete Kandidaten stehen im Testmanifest. Gespiegelte Solid-Platzierungen sind fuer diesen Transfer noch nicht unterstuetzt.

Revit-Solids werden ueber `GetSymbolGeometry` und kumulierte Instanz-/Linktransformationen in Host-Koordinaten uebernommen, ohne Triangulierung. Temporare DirectShapes erhalten diese Solids. Der native Export benutzt `IFC4DTV`, `SitePlacement=Internal`, eine isolierte temporaere Exportansicht und eine ausdrueckliche Elementliste. Die Originalkategorien/-familien bleiben in den Metadaten; die IFC-Produkte sind Test-Proxys. Damit wird die Koerperuebertragung geprueft, nicht die fachliche IFC-Klassifizierung der Originalfamilien.

Die Zuordnung benutzt Export-GUID, temporaere Elementkennung oder einen eindeutigen Proxy-Namen. Fehlende/mehrdeutige Zuordnungen, doppelte Ziele und unerwartete dargestellte Produkte fuehren zum Fehler. Links werden genau einmal transformiert. Quellkoerper-Volumen und Bounding Boxes werden zum Vergleich gespeichert.

## Parameter und Anschluesse

`DgnBridgeSource.Json` enthaelt den vollstaendigen Originaldatensatz einschliesslich Parameterstatus, Datentypen, Einheiten, Quellmodell und Linkpfad. `DgnBridgeConnector.Json` enthaelt den kompletten Portdatensatz. Die Werte bleiben als JSON in IFC-Property-Sets erhalten; es findet keine automatische Umdeutung in Kunden-Property-Sets statt.

Zusaetzlich entstehen standardisierte `IfcDistributionPort`-Objekte, ihrem Bauteil ueber `IfcRelNests` zugeordnet. Vorhandene Positionen/Achsen werden in IFC-Platzierungen abgebildet. Physische Verbindungen zwischen ausgewaehlten Ports erhalten `IfcRelConnectsPorts`. Logische und externe Referenzen bleiben im vollstaendigen Graphen `DgnBridgeExport.Json` erhalten. Es werden keine Verbindungen anhand von Naehe erfunden. IFC-Ports sind noch keine nativen Bentley-MEP-Anschluesse.

Nach Schreiben/erneutem Lesen werden alle Quelldatensaetze, Parameter, Ports, Portbesitzer, Anschlusspositionen, physischen IFC-Relationen und Graphdaten verglichen. Die IFC-Schemapruefung ist aktiviert; EXPRESS-WHERE-Regeln werden nicht ausgefuehrt. Der Bericht unterscheidet das ausdruecklich.

Zusaetzlich enthalten `DgnBridge_Instance` und `DgnBridge_Type` einzelne Properties. Namen bestehen aus Parametername und stabilem Hash der Auswahlkennung; `.Status`, `.Display`, `.Unit` und `.DataType` ergaenzen den Quellwert. `DgnBridgeParameterMap.Json` ordnet sie den Originalparametern zu. Numerische Werte werden nicht still in andere Einheiten umgerechnet. Diese Properties werden ebenfalls zurueckgelesen. CARF-Attribute entstehen dadurch noch nicht automatisch, insbesondere nicht beim direkten MicroStation-IFC-Import.

Portplatzierungen werden nun auf Position und alle drei berechneten IFC-Achsen geprueft. Linkshaendige Quellrahmen werden im Bericht als nicht vollstaendig durch die rechtshaendige IFC-Platzierung dargestellt gekennzeichnet; der volle Originalrahmen bleibt im JSON erhalten. Ungueltige/parallel liegende Richtungsachsen werden abgelehnt.

## Koerperpruefung

IfcOpenShell gibt serialisierte OpenCascade-BReps mit Weltkoordinaten aus. OpenCascade liest diese unabhaengig ueber seine Python-Bindings und prueft Formgueltigkeit, Solid-Anzahl, geschlossene Shells, positive Volumina, Flaechentypen und Bounding Box. Es wird nicht das Volumen eines Dreiecksnetzes als Solid-Nachweis verwendet.

Liefert der erste Leselauf keine vollstaendigen Solids, wird mit `reorient-shells=True` erneut gelesen. Diese dokumentierte IfcOpenShell-Option richtet zusammenhaengende Flaechen konsistent aus. Die Rohgeometrie bleibt als `*.raw.brep` mit Pruefsumme und Ausgangsmetriken erhalten. Das Quell-IFC wird geometrisch nicht repariert. Der Bericht nennt den zweiten Leseweg und seine unveraenderten Praezisionseinstellungen. Lose Flaechen neben vorhandenen Solids verhindern einen vollstaendigen Koerpernachweis; sofern bekannt muss auch die Anzahl der Quellteilkoerper stimmen.

Vergleich gegen Revit: Volumenabweichung maximal 0,1 % oder 1e-9 m3, je nachdem was groesser ist. Die IFC-Geometrie muss innerhalb der konservativen Revit-Bounding-Box liegen, mit 0,5 mm Toleranz. Gekruemmte Flaechen und bereits facettierte IFC-Darstellungen werden gesondert ausgewiesen: Auch ein facettierter BRep kann ein geschlossener Solid sein, ohne die urspruengliche analytische Kruemmung zu erhalten.

## Durchgefuehrte Tests am 26.11.2026

- 37 automatisierte Tests einschliesslich bisherigem DGN-Export und sieben IFC-Tests. Positivfaelle: Hohlrohr, gekruemmter Hohlbogen, gedrehte/verschobene Wand mit Durchbruch, lange Unicode-Parameter, Nullwert, unbelegter Wert, interne und externe Verbindungen. Negativfaelle: offene Flaeche, falsches Volumen, falsche Lage, manipuliertes Paket, fehlende Zuordnung und vorhandener Ausgabeordner.
- Kontroll-IFC: drei Elemente, neun Parameterwerte, vier Ports, zwei Graphkanten und eine interne physische IFC-Verbindung. Die Kontrollgeometrie ist analytisch erzeugt und nicht aus dem Kundenmodell exportiert.
- Auswertung der Kontrolldatei erfolgreich ueber den separaten CPython-Prozess aus Revit/IronPython gestartet. Der Testbutton kompiliert unter IronPython 2.7.12 und wurde nach Reload als geladen nachgewiesen.
- Revit-Dry-Run in `LAKAS_BA2_HLS Modell`, Ansicht `3D-Ansicht - 2.OG - Materialauszug Laborbereich` (5745852): 850 Kandidaten, acht ausgewaehlte Bauteile, davon zwei aus Links. 27 geschlossene Revit-Solids mit planaren, zylindrischen, konischen, Rotations- und Regelflaechen wurden als DirectShapes akzeptiert. Alle acht temporaeren Objekte wurden zurueckgesetzt; keine persistenten Modellveraenderungen aus dem Dry-Run.
- Nativer Modelllauf `exports/ifctest_54f7866d1027`: erster Bericht vier von acht bestanden. PE-Bogen (2270304), Rohrzubehoer (2527289), HLS-Bauteil (2218521) und Luftkanalformteil (732431) enthalten `IfcAdvancedBrep`; der erste Leser lieferte nur einzelne Flaechen. Die Geometrie war somit nicht einfach im Export weggelassen.
- Wiederholung `analysis_oriented/report.json`: acht von acht bestanden, 27 geschlossene gueltige Teilkoerper. Bogen 7, Rohrzubehoer 11, HLS-Bauteil 1 und Kanalformteil 4 mit Flächenorientierung; Rohr, Wand, Decke und Kanal jeweils 1 ohne zweiten Leseversuch. Maximal ca. 0,0582 % Volumenabweichung. Alle Grenzen eingehalten; keine offenen Restflaechen. 40 Parameterwerte, zehn Ports, zehn Graphkanten und zwei interne physische IFC-Portrelationen erhalten. Alle zehn Portrahmen stimmen. IFC-Schemapruefung ohne Meldung.
- Aktuell 45 automatisierte Tests bestanden, einschliesslich UI-Optionsregeln und zusaetzlicher Geometrie-/Attributkontrollen. Der Originalbericht und die Quell-IFC bleiben unveraendert erhalten.
- **Noch ausstehend:** echte DGN-Solids und Oeffnen/Speichern in MicroStation. Die Datei- und Koerperkontrollen ersetzen diese Abnahme nicht.

## Quellen

- [IfcOpenShell: native BRep-Ausgabe](https://docs.ifcopenshell.org/ifcopenshell-python/geometry_processing.html)
- [IfcOpenShell: reorient-shells und Praezisionseinstellungen](https://docs.ifcopenshell.org/output/api/program_listing_file_src_ifcgeom_conversion_settings.h.html)
- [Autodesk: IFC-Export mit Transaktion und Rollback](https://aps.autodesk.com/blog/export-ifc-rvt-using-revit-automation-api-part-i)
- [Autodesk IFC-Exporter: Exportoptionen und Elementfilter](https://github.com/Autodesk/revit-ifc/blob/master/Source/Revit.IFC.Export/Utility/ExportOptionsCache.cs)
- [cadkit: DGN-V8-Schreibumfang](https://cadkit.org/docs/guides/write-dgn-v8/)
