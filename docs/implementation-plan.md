# Umsetzung: Revit 2026 nach MicroStation CONNECT 10.17 / CARF Live

Stand: 26.11.2026. Zielsystem durch den Auftraggeber benannt. Keine kostenpflichtige Writer-Lizenz, keine MicroStation-Installation auf dem Revit-Rechner. Kundenmodelle und Testergebnisse bleiben lokal.

Aktueller Engpass: Die weitere Untersuchung oeffentlicher Bentley-Dateien
ergab keine verifizierte allgemeine DGN-BRep-Kodierung. AutoCAD ist auch als
Solid-Leser fuer diese Kontrolle ungeeignet. Die native Writer-Machbarkeit
bleibt offen; weitere Sewing-Pruefungen oder Typ-19-Header allein schliessen
diese Luecke nicht. Neu: externe MIT-Referenz, Strukturinventar und expliziter
`brep_transfer`-Status im Solidtest. [Befunde und Grenzen](native-dgn-solid-test.md).

## Fortschritt 0.5.1 und naechste konkrete Schritte

- Erledigt: fehlende Ausgabe bei `DGN exportieren` lokalisiert und behoben. Gemeinsame Dreiecksgrenze, Wiederholung leerer Triangulierungen, grosse 848-Bauteil-Regression und separate aktuelle Ansicht bis zur fertigen DGN geprueft. [Nachweise](dgn-export.md).
- Erledigt: native B-Spline-Pole, Knoten, UV-Begrenzungen und begrenzte Ebenen schreiben und lesen. Kanalformteil komplett als gemischte Solid-/Flaechengeometrie in einer DGN; gemischte Gesamttestdatei fuer alle acht Bauteile. 80 Tests bestanden. [Toleranzen und Grenzen](native-dgn-solid-test.md).
- Offen: gespeicherte Uebergangsflaechen als echten geschlossenen DGN-Koerper repraesentieren. Ein lokal bei 0,02 mm rekonstruierter OpenCascade-Solid beweist die DGN-Solid-Semantik nicht. Die 0,002-mm-Pruefung scheitert sichtbar; Originalkantentoleranzen liegen bis 0,012931 mm.
- Erledigt: den geschlossenen Uebergangs-Pruefkoerper dauerhaft als BRep speichern und erneut einlesen; 54 Kanten jeweils mit zwei Flaechen, Volumen und Differenzgeometrie geprueft. Offene/falsche Koerper werden nicht als geschlossene Artefakte veroeffentlicht. Die DGN ist unveraendert eine gemischte Solid-/Flaechendatei.
- Erledigt: vorhandenen AutoCAD-2025-DGN-Export mit echtem Quader und Kontrolllinie untersucht. Trotz Erfolgsmeldung nur die Linie ausgegeben; kein geeigneter Solid-Backend-Nachweis. Reproduzierbares Diagnoseskript ergaenzt, keine AutoCAD-Abhaengigkeit im Plugin.
- Offen: belastbare native DGN-BRep-Abbildung fuer den gespeicherten Uebergang implementieren und gegen einen unabhaengigen Zielsystem-Leser pruefen. Aktuell keine Kundenreferenz verfuegbar (Antwort des Auftraggebers); diese nicht erneut voraussetzen. Die freie Typ-19-Methode 2 allein belegt keine Abbildung der sechs B-Spline-/Planarflaechen. Keine komplexen Surface-Elemente unter einen Solid-Header setzen, der laut ISFF nur primitive Rand-/Regelkurven erlaubt. Ohne nachgewiesene Formatabbildung bleibt dieses Gate offen, nicht als abgeschlossen melden.
- Anschliessend: native Attribute und CARF-Objekt-/Connector-Vertrag an Referenzbauteilen nachweisen; Speichern/Neuladen, Bauteiltausch und Weiterzeichnen in der Kundenumgebung pruefen. Diese Zielsoftware ist hier nicht installiert. Generische Tags und gespeicherte Portdaten bleiben funktional getrennt von CARF-Anschluessen.
- Erst nach bestandenen Nachweisen die native Route in den normalen Ein-Klick-Export aufnehmen. Bis dahin bleiben Facettenexport und native Geometriepruefung getrennt und eindeutig beschriftet. Keine Lizenz gekauft, keine neue Abhaengigkeit.

**Verbindliches Lieferziel:** Eine DGN-Datei zum direkten Oeffnen beim Kunden. IFC und OpenCascade-BRep sind interne Zwischen-/Pruefformate und ersetzen dieses Lieferziel nicht. Der heutige Kundenprozess importiert IFC direkt ueber MicroStation; eine CARF-IFC-Importschnittstelle wird nicht vorausgesetzt.

## Ziel und Abnahmekriterien

Eine eigene pyRevit-Oberflaeche waehlt eine orthogonale 3D-Ansicht, Parameter und Ausgabeort. Ein Export startet die Aufbereitung und Ausgabe. Direkte geladene Verknuepfungen werden mit ihrer Transformation beruecksichtigt. Geometrie, Attribute und Anschluesse behalten eine eindeutige Bauteilzuordnung. Die IFC-/Koerperuntersuchung bleibt ein separater Befehl.

Eine vollstaendige Umsetzung ist erst erreicht, wenn die Datei in MicroStation CONNECT 10.17 geoeffnet, gespeichert und erneut geoeffnet werden kann, echte geschlossene Volumenkoerper enthaelt und CARF Live die benoetigten Attribute und Anschluesse verwenden kann. Ein Bauteiltausch muss die vereinbarten Attribute und die Anschlusslage erhalten. Die Darstellung eines Bogens allein reicht nicht: Anschlussachsen, Drehsinn, Lage und Verbindungen muessen stimmen.

## Arbeitspakete in Ausfuehrungsreihenfolge

### 1. Ausgangslage und Fehler lokalisieren

- Vorhandenen Lauf `ifctest_54f7866d1027` getrennt nach Geometrie und Daten auswerten.
- Acht Quellbauteile ihren Kategorien und IFC-Repräsentationen zuordnen; Fehler je Bauteil statt pauschal als Exportfehler ausweisen.
- Pruefen, ob offene Shells bereits im IFC stehen, beim Einlesen entstehen oder lediglich durch die Analyse falsch bewertet werden.
- Originalbericht unveraendert aufbewahren; Wiederholungen in neue Ausgabeordner schreiben.
- Ist-Nachweis: 40 Parameterwerte, zehn Ports und zehn Graphkanten stimmen beim Ruecklesen ueberein. Vier von acht Bauteilen bestehen die aktuelle Solid-Pruefung. Cadkit 0.5.4 schreibt keine BRep-Solids.

### 2. Exportoberflaeche

- Bestehenden Button `DGN Bridge > Export > DGN exportieren` mit eigenem WPF-Fenster ersetzen.
- Aktuelle 3D-Ansicht vorauswaehlen, alternative 3D-Ansichten anbieten, Bauteile und Parameter explizit einlesen.
- Parameter mit Suche, Exemplar-/Typfilter, Quellmodell, eindeutiger Kennung und Checkboxen anzeigen. Auswahl beim Filtern erhalten; Mengenaktionen nur auf sichtbare Treffer anwenden.
- Ausgabeordner und Dateiname direkt im Fenster; keine bestehenden Dateien ueberschreiben.
- Exportumfang sichtbar: Flaechen/Netze, vorhandene Kurven, Materialfarben, Quellflaechen-/Volumenwerte, gewaehlte Parameter, Connector-Marker und Verbindungsdaten.
- Ein Exportbutton, Abbruch vor und waehrend des Exports; keine automatische Modellbearbeitung.
- Letzte Parameterauswahl und Zielordner benutzerbezogen merken. Modellspezifische Parameter bleiben modellgebunden.
- Technische Prototypgrenzen klar anzeigen; kein aktiver Schalter fuer noch nicht verfuegbare echte DGN-Solids oder CARF-Anschluesse.
- Pruefen: Fensterlayout, IronPython-Kompatibilitaet, Auswahl nach Filterwechsel, Namens-/Pfadvalidierung, vorhandene Dateien und Exportgrenzen. IFC-Test unabhaengig belassen.

### 3. IFC-Geometrie belastbar machen

- Originale Revit-Solids und exportierte IFC-Bodies vergleichen: Anzahl, Volumen, geschlossene Shells, Gueltigkeit, Grenzen und analytische Flaechen.
- Rohre, Boegen, Armaturen, Geraete, Kanaele, Formteile und verknuepfte Architektur gesondert pruefen.
- Bei Mehrkoerperbauteilen jedes IFC-RepresentationItem separat untersuchen; Compound/Shell nicht mit einem Solid gleichsetzen.
- Erforderliche Reparaturen nur innerhalb definierter Toleranzen; Rohdaten erhalten, Reparaturprotokoll und erneute unabhängige Pruefung. Keine stillschweigende Netz- oder Formersetzung.
- Negative Kontrollen: offene Flaechen, fehlende Teilkoerper, falsches Volumen, doppelt angewandte Transformation, Spiegelung, falsche Anschlussachsen.
- Gespiegelte Platzierungen und exakte Schnittbereichs-Clips bleiben eigene offene Funktionen, bis positiv und negativ getestet.

### 4. Attribute und Anschlussrahmen

- Vollstaendige Originaldatensaetze behalten: Identitaeten, Datentypen, Einheiten, Null/leer/fehlend, Exemplar-/Typwerte, Quellmodell und Linkpfad.
- Fuer den CARF-Import zusaetzlich sinnvoll benannte einzelne IFC-Properties bereitstellen; JSON bleibt der verlustfreie Nachweis, ist aber kein automatisch von CARF verstandenes Attribut-Mapping.
- Portbesitzer, Ursprung, drei Achsen, Form, Abmessungen, Domain, Flussrichtung und physische/logische Referenzen getrennt pruefen.
- IFC-Portplatzierungen nach Ruecklesen auch hinsichtlich Orientierung kontrollieren; gespiegelte/linksorientierte Frames explizit behandeln.
- Keine Verbindung nur durch raeumliche Naehe erzeugen. Externe Gegenstellen behalten.

### 5. Freier DGN-Solid-Schreiber: technische Entscheidung

- Installierten cadkit-Vertrag mit echten BRep-Daten pruefen (bereits negativ), Quellcode fuer native Solid-/Surface-Ausgabe und alternative freie Writer sichten.
- Fuer jeden Kandidaten zuerst einen Quader mit Ausschnitt, Hohlrohr und Hohlbogen mit Mehrkoerperfall ausgeben und unabhaengig lesen.
- DGN-Elementtyp, geschlossene Topologie, positive Volumina, Einheiten, Lage und Bearbeitbarkeit nachweisen. Eine Cell mit Dreiecksflaechen oder ein Solid-Header allein ist kein ausreichender Nachweis.
- Erst bei bestandenem Kernnachweis den produktiven Export anschliessen. Ohne geeigneten Writer bleibt der DGN-Facettenexport als solcher gekennzeichnet; IFC/BRep-Ergebnisse werden nicht als fertige native DGN verkauft.
- Keine SDK-Lizenz beschaffen, keine Lizenzbedingungen umgehen. Eigenentwicklung eines allgemeinen DGN-BRep-Writers ist ein separates Formatprojekt, falls kein freier Writer den Nachweis liefert.

### 6. CARF-Vertrag und Kundentest

- Herstellerdokumentation zu IFC-Attribut-Mapping, Datenmasken und Objektkonvertierung auswerten. Bekannte Zielbasis: MicroStation CONNECT 10.17, CARF Live; genauer CARF-Build und verwendeter Import-/Austauschbefehl noch offen.
- Bestaetigt: Der Kunde benutzt den direkten MicroStation-IFC-Import. CARF-Mapping-Einstellungen wirken dabei nicht automatisch. Neuere Herstellerfunktionen nicht ungeprueft auf dessen Build uebertragen.
- An einem kleinen Originalfall vergleichen: Revit/IFC, DGN direkt nach Import, DGN nach CARF-Bauteiltausch. Erforderliche Kundenreferenzen: je ein Bogen und eine Armatur mit vereinbarten Pflichtattributen.
- Zuordnung zu CARF-Objekttyp/Datenmaske/Katalog und Anschlusskonvention festlegen. Generische DGN-Tags sind keine nativen CARF-Attribute; gespeicherte Portdaten keine aktiven CARF-Anschluesse.
- Tests: Import, Speichern/Neuladen, Austauschen, Weiterzeichnen, Rotation und Spiegelung, wiederholte Linkinstanz, externe Verbindung.
- Kein Kontakt zum Kunden/Hersteller und keine Uebermittlung von Modelldaten ohne Auftrag.

### 7. Auslieferung

- Automatisierte Tests und dokumentierte lokale Nachweise fuer jeden unterstuetzten Weg.
- Installation ohne globale Python-Pakete; gepinnte freie Abhaengigkeiten und Lizenznachweise.
- Ausgabe mit Versions-/Faehigkeitsbericht, klaren Fehlern und ohne stilles Weglassen.
- Benutzeroberflaeche laden und manuell bedienen lassen; technische Kontrollen ersetzen den Kundenabnahmetest nicht.

## Offene Abhaengigkeiten

Echte allgemeine DGN-Solids und native CARF-Connectoren sind noch nicht nachgewiesen. Die lokale Entwicklung und die vorhandene IFC-/BRep-Analyse koennen weitergefuehrt werden; eine vollstaendige CARF-Abnahme setzt die Zielinstallation und passende Referenzdaten voraus. Diese Grenze ist keine abgeschlossene Implementierung.

## Ausgefuehrter Stand

- Eigenes WPF-Exportfenster implementiert: Ansicht, Parametersuche/Typfilter, auswahlstabile Checkboxen, Zielordner und Dateiname, ein Exportbutton. Drei Ribbon-Icons mit Hell-/Dunkelvarianten und getrenntem Pruefbereich. Keine Modellveraenderung durch die Oberflaeche.
- Vier fehlgeschlagene IFC-Faelle lokalisiert: alle `IfcAdvancedBrep`; Einlesen mit `reorient-shells=True` liefert die geschlossenen Koerper. Unveraenderte Roh-IFC, vorherige BReps und Bericht werden erhalten. Keine Toleranzaufweitung und kein Mesh-Ersatz.
- Wiederholung `analysis_oriented`: acht von acht Bauteilen, alle 27 Revit-Teilkoerper, Volumenabweichung maximal ca. 0,0582 %, Quellgrenzen eingehalten. Vier Bauteile brauchen den dokumentierten zweiten Leseversuch. Damit ist der IFC-/BRep-Nachweis dieser Stichprobe bestanden.
- 40 Parameterwerte, zehn Connectoren, zehn Graphkanten und alle zehn Anschlussrahmen zurueckgelesen. Zusaetzliche einzelne IFC-Properties fuer eine spaetere explizite Zuordnung; noch keine native CARF-Zuordnung.
- 45 automatisierte Tests bestanden; neue Kontrollen fuer Teilkoerperverlust, lose Restflaechen, Parameternamen/Kollisionen, Spiegelrahmen, Zielpfade und Auswahlgrenzen. Fensterlayout bei zwei Groessen gerendert, Python-UI unter IronPython 2.7 kompiliert.
- DGN-Writer-Gate weiterhin **nicht bestanden**: cadkit verwirft BRep-Eingaben bzw. schreibt keine Geometrie. GDAL-V8 braucht ODA; ezdgn-V8 ist ein Leser. Der eingebaute Revit-V8-DGN-Export ist laut Autodesk kein 3D-Ersatz. Keine dieser Grenzen wurde durch einen Dateinamenswechsel oder Facetten als vermeintliche Solids umgangen.
- Offen bleiben allgemeiner freier DGN-BRep-Schreiber, native CARF-Objekt-/Portabbildung, gespiegelter IFC-Solid-Transfer, vollstaendige Modellfallabdeckung und Kundenabnahme. Importfehler und Datenverlust beim Bauteiltausch werden getrennt untersucht.

### Fortschritt: nativer DGN-Solidtest

- Eigener freier V7-Schreiber fuer Typ-19-Projektions-/Rotationskoerper implementiert; unabhaengiger Testbutton **DGN Solidtest**, kein Wechsel des normalen V8-Exports. Formatgrundlage: oeffentliche ISFF und GDAL/dgnlib, keine neue kostenpflichtige Abhaengigkeit.
- Vier Kontrollfaelle mit zehn nativen Teilkoerpern bestanden: Hohlrohr, Hohlbogen in beiden Drehrichtungen, Wand mit Oeffnung. Acht Hohlraum-/Materialproben, geschlossene gueltige OpenCascade-Rekonstruktionen aus den DGN-Bytes; unabhängiges cadkit-Ruecklesen von Struktur, Koordinaten und Kreisebenen.
- Vorhandene Revit-Stichprobe: vier von acht Quellbauteilen, 46 native Teilkoerper. Wand mit 15 Oeffnungen und konkave Decke durch genaue Profilzerlegung; kreisfoermiges Rohr und Kanal jeweils ein Koerper. Vier `IfcAdvancedBrep`-Bauteile explizit nicht unterstuetzt. Reale Bogen-/Armatur-/Geraetegeometrien bleiben offen.
- 40 Parameterwerte, zehn Connectoren und zehn Graphkanten fuer alle acht Bauteile im Begleit-JSON exakt erhalten. **Noch nicht in dieser V7-DGN eingebettet und keine aktiven CARF-Anschluesse.** Der bestehende V8-Facettenweg behaelt seine Tags.
- Gate 5 teilweise umgesetzt, fuer produktiven Gesamt-Export weiterhin offen: Eine lokale Rekonstruktion beweist nicht die Solid-Bearbeitbarkeit in MicroStation. Naechster externer Nachweis ist die kleine Kontrolldatei auf CONNECT 10.17; anschliessend Erweiterung um allgemeine BReps sowie DGN-Attributbindung und CARF-Vertrag. [Ausfuehrlicher Teststand](native-dgn-solid-test.md).
- 57 automatisierte Tests bestanden. Fehlende Winkeleinheit in der synthetischen IFC-Fixture als Ursache einer Gegenrotation gefunden und korrigiert; unbekannte Winkeleinheit wird bei Revolutionskoerpern abgelehnt. IronPython-Launcher aus Revit erfolgreich getestet; neue Testdateien unter `exports/dgntest_20261126T115758Z_04808d39/`. Aktive Ansicht unveraendert.

### Fortschritt: BRep-Boegen, Armaturen und Flansche

- Analytischen BRep-Erkenner implementiert: gestufte Extrusionen mit Bohrungen, Zylinder-/Torussegmente, geschlossene Torusringe und native Typ-23-Kegelstumpfe. Keine Ersetzung anhand von Kategorie/Name und kein Netz-Fallback. Linksorientierte Torusrahmen im realen Bogen korrekt beruecksichtigt.
- Nachweis jetzt **7/8 Bauteile**: Bogen 7/7 Quellkoerper, Armatur 11/11, HLS-Bauteil 1/1. Insgesamt 73 native DGN-Teile fuer 23 Quellkoerper. Vor und nach DGN-Ruecklesen differenzgeometrischer Vergleich jedes neu unterstuetzten BRep-Koerpers, einschliesslich fehlendem/zusaetzlichem Material und unbeabsichtigten Ueberlappungen.
- Kanalformteil 732431 noch unvollstaendig: 3/4 Koerper erkannt, letzter Koerper mit zwei kubischen B-Spline-Regelflaechen am Rechteck-/Runduebergang. Das ganze Bauteil bleibt mit Diagnose aus der Test-DGN ausgeschlossen. Naechster Geometrieschritt ist eine definierte native DGN-Abbildung dieses Uebergangs, keine Naeherung als voller Kegel.
- 40 Parameterwerte, zehn Connectoren, zehn Graphkanten fuer alle acht Bauteile unveraendert im Begleit-JSON. DGN-Einbettung und aktiver CARF-Vertrag bleiben eigenstaendige offene Arbeitspakete.
- **68 Tests bestanden**, darunter elf neue BRep-Tests. Revit-Worker-Lauf `56ca90057295` erfolgreich, Ausgabe `exports/dgntest_20261126T121841Z_9994f76f/`; aktive Ansicht unveraendert. Kleine Kontrolldatei um einen geneigten Kegelstumpf erweitert. cadkit prueft Typ-23-Kegel nur strukturell; Parameter/Volumen pruefen eigener Leser und OpenCascade.
- Gate fuer die produktive Ein-Datei-Lieferung bleibt offen: MicroStation-10.17-Abnahme, B-Spline-Uebergang, eingebettete Attribute und native CARF-Anschluesse. Keine Lizenz beschafft und keine neue Abhaengigkeit eingefuehrt. Details im [aktuellen nativen DGN-Teststand](native-dgn-solid-test.md).
