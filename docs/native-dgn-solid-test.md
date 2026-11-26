# Nativer DGN-Solidtest, Stand 26.11.2026

Das Lieferziel bleibt **eine DGN zum direkten Oeffnen in MicroStation CONNECT 10.17 mit Attributen und verwendbaren CARF-Live-Anschluessen**. Dieser Schritt prueft die Geometrie. Die Test-DGN ist noch keine fertige Kundenlieferung.

## BRep-Transfer: Formatpruefung 26.11.2026

**Kein neuer nativer BRep-Schreibweg nachgewiesen.** Der geschlossene
OpenCascade-Koerper kann nicht unveraendert als DGN-SmartSolid gespeichert
werden. Dafuer fehlen weiterhin die Kodierung der nativen Koerperdaten und
ihre nachgewiesene Einbettung in DGN. Ein umbenanntes BRep, eine Cell mit
Flaechen oder ein BRep als Attribut erfuellen das Lieferziel nicht.

Neu ist eine wiederholbare Strukturpruefung (`dgn_inventory.py`, CLI
`tools/inspect_dgn_structure.py`). Sie zaehlt Solid-, Surface-, Mesh- und
Cell-Header getrennt, erfasst unbekannte Typ-106-Elemente und XAttribute und
kennzeichnet deren Koerpersemantik ausdruecklich als ungeprueft. Beschädigte
V8-Streams duerfen nicht als leere erfolgreiche Modelle durchgehen. Der
Solidtest schreibt `dgn_structure.json` und verknuepft unter `brep_transfer`
die geschlossenen BRep-Pruefdateien samt SHA-256 mit dem Quellbauteil. Der
Dialog zeigt an, dass davon **null** als DGN-BRep geschrieben wurden.

Als externe Referenz wurde ein oeffentliches Bentley-Beispiel in einem
MIT-lizenzierten [MicroStationPython-Fork](https://github.com/javiervicho/MicroStationPython/tree/293aabf9773c63e2bc9e1826383ef6949963d4e4)
untersucht. `Solidmodeling.dgn` enthaelt 61 Hauptelemente, darunter neun
Typ-19-Solids, eine B-Spline-Flaeche und 17 Typ-106-Elemente mit opaken
parametrischen Daten. Letztere sind kein entschluesseltes Parasolid-BRep.
Die kleine Referenz, ihr Hash und die MIT-Lizenz liegen in
`tests/fixtures/bentley/`. Ihre Herkunft beweist keine Abnahme unter CONNECT
10.17. Auch weitere Beispiele fuer Constraints, Flaechen, Cells und komplexe
Elemente lieferten keine verifizierte allgemeine SmartSolid-Kodierung.

Der freie Python-Quellcode der Bentley-Solidfunktionen ist eine Bindung an
die MicroStation-Laufzeit, kein eigenstaendiger kostenloser Solid-Schreiber.
Der untersuchte [ps-parser](https://github.com/khoanguyen-3fc/ps-parser/tree/887f7b3be1e500d79583c133129b5d845cc1498c)
liest/bearbeitet vorhandene Parasolid-Daten; daraus folgt weder eine
OpenCascade-Konvertierung noch ein DGN-Backend. Er wurde nicht als
Plugin-Abhaengigkeit installiert.

Zusaetzlich wurde der vorhandene AutoCAD-2025-**Import** als unabhaengiger
Leser geprueft. Unsere elf Kontrollkoerper ergaben keine importierten
Objekte. Aus der originalen Bentley-Datei kamen 34 Linien-/Kurven-/Textobjekte,
aber ebenfalls kein `3DSOLID`. Damit laesst sich dieser Import nicht als
Solid-Abnahme verwenden. Der reproduzierbare Versuch steht unter
`tools/probe_autocad_dgn_import.py`; keine neue Software/Lizenz und keine
Aenderung am Revit-Modell.

Die Konsequenz fuer den Plan: Der verbleibende Schritt ist eine eigenstaendige
Format-/Backend-Entwicklung mit noch offener Machbarkeit, kein fehlendes
Solid-Flag. Weitere lokale Sewing-Tests allein loesen ihn nicht. Ohne
nachgewiesenen Encoder und geeigneten Leser bleibt die vollstaendige native
DGN-Ausgabe gesperrt; Attribute und aktive CARF-Anschluesse sind ebenfalls
noch nicht fuer diese native Route umgesetzt.

## Ergaenzung 0.5.1: gespeicherter geschlossener Pruefkoerper

Eine Kundenreferenz fuer den geschlossenen DGN-Uebergang ist aktuell nicht verfuegbar. Die freie ISFF-Dokumentation beschreibt Typ 19, Methode 2 als Volumen aus Randkurven, erlaubt dort aber keine komplexen B-Spline-Surface-Elemente als Kinder. Die sechs vorhandenen Flaechen unter einen solchen Header zu schreiben waere kein belegter BRep-Transfer. Auch der H-Schalter eines Typ-24-Elements beschreibt den Trimsinn und keine Solid-Topologie. Diese Varianten werden nicht als fertige Funktion ausgegeben.

Der Solidtest speichert jetzt den aus den DGN-Flaechen zusammengesetzten Koerper als `surface_element_732431.body_1.closed.brep`. Vor der Ausgabe werden geschlossene Topologie, Volumen und Differenzgeometrie kontrolliert; nach Serialisierung werden dieselben BRep-Bytes erneut eingelesen. Offene oder abweichende Koerper erhalten keine solche Datei. Vorhandene Dateien werden nicht ueberschrieben. Der Bericht bindet den Dateinamen und SHA-256 an den Quellkoerper und kennzeichnet `native_dgn_solid: false`.

Wiederholung mit dem vorhandenen IFC-Testpaket, ohne neue Revit-Auswahl: `exports/dgntest_20261126_closed_checkpoint/`.

- Genau ein gueltiger geschlossener Solid, weiterhin zwei B-Spline- und vier Planarflaechen.
- 54 regulaere Kanten, jede in zwei Flaechen verwendet; keine freien oder nichtmanifold Kanten.
- Volumen 0,02952965156327727 m3, Abweichung zur IFC-Referenz ca. 0,000170 %. Nahttoleranz 0,02 mm; der fehlgeschlagene 0,002-mm-Test bleibt protokolliert.
- BRep-Ruecklesetest: unveraendertes Volumen, Differenzgeometrie bestanden. SHA-256 `6f168f06e4ba2141c2442d633b154f27cba45ff48ecc6847ae7c2277bdddaecb`, 33.139 Byte.
- DGN-Geometrie bleibt byteidentisch zum Stand 0.5: **83 Solid-Teile und sechs Flaechen**, kein neuer nativer Uebergangs-Solid. Alle 40 Parameterwerte, zehn Connectoren und zehn Graphkanten im Begleit-JSON erneut geprueft.

Die BRep ist ausschliesslich ein internes Entwicklungsartefakt, kein Ersatz fuer die geforderte DGN-Kundenlieferung. Keine neue Laufzeitabhaengigkeit, kein Lizenzkauf. Die gesamte DGN-Solid-/CARF-Funktion bleibt unvollstaendig.

**Softwarepruefung:** 83 Tests im installierten Repository bestanden. Neue Negativfaelle fuer offene und geometrisch falsche Shells sowie ein periodischer Nahtkantentest; bestehender B-Spline-Test prueft nun auch Datei, Ruecklesen und Ueberschreibschutz. Der erste Gesamtlauf im OneDrive-Arbeitsordner scheiterte an einer Dateisperre beim Umbenennen eines temporaeren Pakets; der komplette Lauf im Repository ausserhalb OneDrive bestand. Keine Revit-Modell- oder Ansichtsveraenderung und keine MicroStation-/CARF-Abnahme in diesem Schritt.

### Kontrollversuch mit vorhandenem AutoCAD 2025

Der vorhandene AutoCAD Core Console 2025 (V.154.0.0) wurde mit einer neuen temporaeren Zeichnung getestet: ein echter `3DSOLID`-Quader und eine 3D-Kontrolllinie. `-DGNEXPORT`, V8, mit der mitgelieferten `V8-Metric-Seed3D.dgn` meldet Erfolg; die Ausgabe enthaelt jedoch **nur die Linie** (ein Typ-3-Element), keinen Quader. Der Versuch ist durch `tools/probe_autocad_dgn.py --console ... --seed ... --output <neuer Ordner>` reproduzierbar. Protokoll und Befund liegen unter `exports/autocad_solid_probe_20261126/`; Befund `solid_missing`, `solid_transfer_verified: false`.

Das ist ein negativer Test des installierten Exportwegs, kein Beweis ueber jeden anderen AutoCAD-Workflow. Es wurde kein AutoCAD-Backend an den pyRevit-Export angeschlossen. Fuer diesen optionalen Test waere eine bereits nutzbare AutoCAD-Installation erforderlich; er ist kein freier SDK-Ersatz. Keine Lizenz erworben oder aktiviert, keine Bentley-DLL separat verwendet.

Offizielle Grundlage: [AutoCAD 2025 -DGNEXPORT](https://help.autodesk.com/cloudhelp/2025/ENU/AutoCAD-Core/files/GUID-9E309147-34D2-4222-8D91-BC8AF7383CA1.htm), [Konvertierungstabelle](https://help.autodesk.com/cloudhelp/2025/ENU/AutoCAD-Core/files/GUID-669F40FE-72BF-48F2-B078-D2E7A7E7EAAC.htm). Die Tabelle fuehrt 3DSOLID nicht als unterstuetztes geometrisches Exportobjekt auf; entscheidend ist hier der gemessene Kontrollversuch.

## Vorheriger Stand 0.5: Kanalformteil und B-Spline-Flaechen

`DGN Solidtest > Vorhandenen IFC-Test verwenden` erzeugt jetzt zusaetzlich `native_source_with_surfaces_v7.dgn`, sofern ein unterstuetzter B-Spline-Fall gefunden wird. Die reine Solid-Teilstichprobe bleibt als `native_source_subset_v7.dgn` erhalten. Der normale Button `DGN exportieren` verwendet weiterhin seinen separat geprueften V8-Facetten-/Tag-Export.

Das Kanalformteil 732431 hat nun eine eigene `surface_element_732431.dgn`: drei Quellkoerper ergeben zehn native Solid-Teile. Der vierte Koerper besteht aus zwei nativen B-Spline-Flaechen (ISFF 24 mit Kontrollpunkten 21, Knoten 26 und UV-Begrenzungen 25) und vier begrenzten Ebenen (ISFF 18). Kein Ersatz durch Dreiecke oder einen Kegel. Der freie Schreiber benoetigt keine neue Bibliothek und keine gekaufte Lizenz.

Die beiden Flaechen behalten Grad 3/1, je 11 x 2 Kontrollpunkte und die Knotenfolge. Kontrollpunkte werden auf das V7-Raster von 0,001 mm gerundet. UV-Trimmkurven werden adaptiv als native Typ-25-Polylinien gespeichert; die Abweichung wird an Viertel-/Mittelwerten mit 0,0002 mm geprueft. Ein eigener Leser rekonstruiert ausschliesslich aus DGN-Bytes. 561 Flaechenpunkte je Patch weichen maximal **0,000584 mm** vom Original ab. Cadkit bestaetigt sechs Surface-Header und 44 Kontrollpunkte, dekodiert aber die Knoten-/Trim-Semantik nicht unabhaengig. Eine MicroStation-Abnahme ist weiterhin erforderlich.

**Geschlossener Koerper ist noch eine offene DGN-Funktion.** Bei 0,002 mm Nahttoleranz bleiben 30 freie Kanten. Die IFC-Referenz enthaelt bereits Kantentoleranzen bis 0,012931 mm. Ein zusaetzlicher, ausdruecklich dokumentierter lokaler Test bei maximal 0,02 mm ergibt eine gueltige geschlossene OpenCascade-Shell/einen Solid. Volumenabweichung ca. 0,000170 %; Differenzvolumina innerhalb dieser Toleranz null. Der strenge Fehlversuch bleibt im Bericht. Dieses lokale Zusammensetzen wandelt die gespeicherten DGN-Flaechen **nicht** in einen MicroStation-Solid um.

Die gemeinsame Stichproben-DGN umfasst **83 native Solid-Teile und sechs native Flaechen**, 60.924 Byte. Damit ist Geometrie aller acht Bauteile vorhanden; sieben Bauteile bleiben ausschliesslich native Solid-Teile. `all_elements_are_native_solids`, `attributes_embedded`, `native_carf_connectors` und `customer_delivery_ready` bleiben `false`. Alle 40 Parameterdatensaetze, zehn Connectoren und zehn Graphkanten stehen unveraendert in `source_metadata.json`, einschliesslich der Gruppenzuordnung fuer die gemischte Datei.

Unterstuetzt sind hier offene, nicht rationale B-Spline-Flaechen mit geklemmten Knoten, einer aeusseren UV-Begrenzung und ohne innere Loecher. Periodische/rationale Flaechen, weitere Freiformtypen und allgemeine getrimmte BReps bleiben offen. 80 automatisierte Tests bestanden, darunter acht Surface-Tests mit falschem Trimsinn, defekten Knoten/Laengen, fehlenden Kontrollpunkten, fortgesetzten Grenzen und einer geschlossenen B-Spline-Box, die trotzdem nicht als nativer DGN-Solid ausgegeben wird.

Installierter Worker auch aus Revit 2026 gestartet: Lauf `33f941116081`, Ausgabe `exports/dgntest_20261126T125137Z_2bf1daf3/`. Beide Buttonskripte und die drei geaenderten IronPython-Module kompilieren. Aktive Ansicht unveraendert; kein automatisierter Buttonklick. Die gemischte DGN hat SHA-256 `97e6a41e9a3f6f92f1d1adc1a3d44774ea5d31710d08d841f35512e84cb09c77`.

Formatgrundlagen: [oeffentliche ISFF-Beschreibung](http://dgnlib.maptools.org/dgn.html#type24), [GDAL 3.11.0 Datentypen](https://github.com/OSGeo/gdal/blob/v3.11.0/ogr/ogrsf_frmts/dgn/dgnlib.h), [GDAL-Leser](https://github.com/OSGeo/gdal/blob/v3.11.0/ogr/ogrsf_frmts/dgn/dgnread.cpp). [Bentleys Elementzuordnung](https://docs.bentley.com/LiveContent/web/MicroStation%20Help-v25/en/GUID-12693A30-899A-36E4-A76B-D3A936D0BD9C.html) unterscheidet B-Spline-Surfaces (24) von SmartSolids (2); eine gemeinsame Graphic Group ist kein Solid.

## Vorheriger Stand 0.4: BRep-Boegen und Armaturen

Der bestehende Button **DGN Solidtest** verwendet jetzt zusaetzlich `dgn_brep.py`. Er erkennt analytische Geometrie in den validierten, gegebenenfalls mit dem bereits dokumentierten `reorient-shells` eingelesenen BReps. Es werden keine Bauteilnamen, Kategorien oder festen Test-IDs zur Formersetzung benutzt.

Neue Verfahren:

- Schichtweise Extrusion zwischen parallelen Abschluss-/Stufenflaechen. Ebenenschnitte liefern die wirklichen Querschnitte; Bohrungen werden in analytische Profile mit Linien und Kreisboegen zerlegt. Damit sind auch abgestufte Flansche mit Laschen abbildbar.
- Zylinder- und Torussegmente aus den Flaechenparametern. Vollstaendige Torusringe werden in zwei gekappte Halbkoerper zerlegt. Bei linksorientierten Torusflaechen folgt die Drehachse dem Kreuzprodukt der beiden Parameterachsen. Dieser Fall tritt im realen Revit-Bogen auf und wird durch einen gespiegelten Kontrollkoerper abgesichert.
- Rechte Kegelstumpfe als nativer [ISFF-Typ 23](http://dgnlib.maptools.org/dgn.html#type23), einschliesslich gesetzter Solid-/Kappungseigenschaft. Spitzkegel, beliebige Schraegkegel und allgemeine Freiform-BReps sind damit nicht automatisch unterstuetzt.

Jeder Quellkoerper wird vor Ausgabe geometrisch verglichen. Nach dem Ruecklesen der DGN-Bytes wird derselbe Vergleich erneut ausgefuehrt: [OpenCascade-Booleanoperationen](https://occt3d.com/dev/doc/refman/html/class_b_rep_algo_a_p_i___common.html) pruefen fehlendes Material, zusaetzliches Material und Ueberlappung zwischen den erzeugten Teilen desselben Quellkoerpers. Ein gleicher Gesamtvolumenwert kann eine falsche Lage oder eine gefuellte Bohrung nicht verdecken. Bestehende Ueberlappungen zwischen verschiedenen originalen Revit-Teilkoerpern werden nicht eigenmaechtig entfernt.

Die Vergleiche laufen nahe am Ursprung, ohne Aenderung der exportierten Weltkoordinaten. Boolean-Toleranz vor Dateiausgabe: 0,0001 mm; nach DGN-Quantisierung: 0,002 mm. Volumengrenze fuer jede Differenz: `max(1e-15 m3, Quellvolumen * 1e-5)`; Koerper bis `1e-12 m3` werden ausdruecklich abgelehnt. Diese Toleranzen und Messwerte stehen je Quellkoerper im Bericht. Bei unvollstaendiger Erkennung wird das **gesamte Bauteil** aus der Test-DGN ausgelassen und mit Teilkoerperdiagnose dokumentiert.

Aktueller Lauf `exports/dgntest_20261126T121841Z_9994f76f/`, aus Revit gestartet und mit der vorhandenen Stichprobe `ifctest_54f7866d1027` geprueft:

| Neu abgedecktes Bauteil | Element-ID | Quellkoerper | Native DGN-Teile | Ruecklese-Differenzpruefung |
|---|---:|---:|---:|---|
| Revit-Bogen | 2270304 | 7 von 7 | 11 | bestanden |
| Armatur/Rohrzubehoer | 2527289 | 11 von 11 | 12 | bestanden |
| HLS-Bauteil | 2218521 | 1 von 1 | 4 | bestanden |

Zusammen mit den vier vorher unterstuetzten Bauteilen sind es **7 von 8 Bauteilen, 23 von 27 Quellkoerpern und 73 native DGN-Teile**. Alle 19 neu unterstuetzten BRep-Quellkoerper bestehen den Differenzvergleich auch nach Ruecklesen. Die maximalen Abweichungen gegenueber der IFC-Referenz betragen ca. **0,000560 % Volumen** und **0,000432 mm Begrenzung**. Das sind lokale Geometrienachweise innerhalb der genannten Toleranzen, keine MicroStation-Abnahme.

Das verbleibende Kanalformteil **732431** hat vier Quellkoerper. Drei lassen sich erkennen, der vierte enthaelt zwei B-Spline-Flaechen mit Grad 3/1 am Rechteck-/Runduebergang. Sein gesamtes Bauteil wird ausgelassen, statt einen unvollstaendigen Anschlusskoerper zu liefern. Einzelheiten stehen unter `unsupported[].body_diagnostics`. Dieser Fehler ist nicht durch eine weitere Extrusion oder einen Kegelstumpf geloest; dafuer braucht es eine belastbar definierte native DGN-Abbildung der Uebergangs-/B-Spline-Flaechen.

Aktuelle Dateien: `native_source_subset_v7.dgn` **46668 Byte**; `native_controls_v7.dgn` **9820 Byte** mit fuenf Kontrollfaellen, elf nativen Teilen und zehn Material-/Hohlraumproben, jetzt inklusive geneigtem Kegelstumpf. Die Groessen gelten nur fuer diese kleine Teilstichprobe ohne eingebettete Attribute.

**Pruefgrenze des zweiten DGN-Lesers:** cadkit liest Typ 19 strukturell und prueft seine Kurvenkoordinaten. Typ 23 erkennt es lediglich als Elementtyp/Graphic Group und meldet ihn als `Unknown`. Kegelparameter, Kappung, Grenzen und Volumen pruefen der eigene ISFF-Rueckleser und OpenCascade. Der Bericht kennzeichnet diese unterschiedliche Prueftiefe. Die Abnahme beider Typen in MicroStation CONNECT 10.17 steht weiterhin aus.

**Datenziel unveraendert:** Alle acht Datensaetze mit 40 Parameterwerten, zehn Connectoren und zehn Graphkanten wurden exakt im Begleit-JSON erhalten, auch fuer das ausgelassene Kanalformteil. Diese neue native DGN hat weiterhin keine eingebetteten Attribute oder aktiven CARF-Connectoren. Der bestehende V8-Facettenexport behaelt seine bisherigen Tags. Kein neuer Lizenzkauf und keine neue Laufzeitabhaengigkeit.

**Pruefstand:** 68 automatisierte Tests bestanden, darunter elf neue BRep-Tests fuer Hohlbogen, vollstaendigen Torusring, gespiegelte Flaechenrahmen, mehrteilige Armatur, Bohrung, gestuften Flansch, Kegel-Kappung, gleiche Volumina an falscher Stelle, doppelte Teile und fehlende Teile. Revit-Worker-Lauf `56ca90057295` erfolgreich; aktive Ansicht unveraendert. Kein neuer Export der aktuell geoeffneten Ansicht und keine MicroStation-/CARF-Abnahme.

Die folgenden Abschnitte dokumentieren den bisherigen Basisnachweis und die allgemeine Bedienung; die urspruenglichen Vier-von-acht-Zahlen sind durch den obigen Stand erweitert.

## Implementierter Weg

Ein eigener kleiner Python-Schreiber erzeugt DGN V7 mit **Typ 19: gekappte Projektions- und Rotationskoerper**. Grundlage sind die oeffentliche [Intergraph-ISFF-Beschreibung](http://dgnlib.maptools.org/dgn.html#type18) und die MIT-lizenzierten [GDAL-dgnlib-Schreibfunktionen, Version 3.11.0](https://github.com/OSGeo/gdal/blob/v3.11.0/ogr/ogrsf_frmts/dgn/dgnwrite.cpp). Keine ODA-Bibliothek, keine MicroStation-Installation und kein Lizenzkauf erforderlich. Der Schreiber ist auf analytische Sweeps begrenzt, kein allgemeiner BRep-/SmartSolid-Schreiber.

Der bestehende Button **DGN exportieren** schreibt weiterhin V8-Facetten mit Tags. Der neue Button **DGN Solidtest** prueft unabhaengig davon native V7-Solidbeschreibungen. Es gibt keinen stillen Wechsel zwischen den beiden Wegen.

Unterstuetzt sind Kreis-/Kreisringprofile sowie gerade Polygonprofile mit Oeffnungen als Extrusion; Kreisringprofile als Rotation bis 180 Grad in beiden Richtungen. Der IFC-Adapter liest `IfcExtrudedAreaSolid` und `IfcRevolvedAreaSolid`, inklusive verketteter Platzierungen und IFC-Laengeneinheiten. Polygonprofile werden exakt in Trapeze zerlegt, Kreisringe in zwei Halbringe. Die ausgegebenen Teile sind geschlossene Volumina mit analytischen Flaechen, keine Dreiecksnetze. **Ein Quellbauteil kann dabei aus mehreren aneinanderliegenden DGN-Solids bestehen.** Zusammenfuehrung zu einem bearbeitbaren Einzelkoerper und V8-Ausgabe sind noch offen.

Dateieinheit Meter, Aufloesung 0,001 mm, Koordinatenbereich etwa +/- 2147 m je Achse. Ueberlaeufe werden abgelehnt. Das V7-Quaternion muss gegenueber einer ueblichen lokalen Rotation konjugiert werden; Tests decken geneigte Achsen und positive/negative Bogenrichtungen ab.

Ein zusaetzlicher Vergleich deckte einen Fehler der bisherigen synthetischen IFC-Fixture auf: `PLANEANGLEUNIT` fehlte. Der installierte IfcOpenShell-Leser erzeugte damit den Hohlbogen in entgegengesetzter Richtung; mit explizitem `RADIAN` stimmt die Geometrie. Die Fixture ist korrigiert; der neue Adapter lehnt Revolutionskoerper ohne definierte Winkeleinheit ab und rechnet vorhandene Winkeleinheiten um. Dies ist ein lokaler reproduzierter Testbefund, keine Diagnose des Kundenfalls. Die geometrische Richtungsdefinition folgt [buildingSMART: IfcRevolvedAreaSolid](https://standards.buildingsmart.org/IFC/RELEASE/IFC4/ADD1/HTML/schema/ifcgeometricmodelresource/lexical/ifcrevolvedareasolid.htm).

## Bedienung

1. Die bestehende IFC-Testlaufzeit muss installiert sein (`tools/install_ifc_runtime.ps1`). Es werden keine weiteren Abhaengigkeiten benoetigt.
2. **DGN Bridge > Export > DGN Solidtest** waehlen.
3. Nur Kontrollkoerper testen oder einen vorhandenen `ifctest_...`-Ordner mit `source.ifc`, `mapping.json` und einem vollstaendigen `dgnprep_...`-Unterordner waehlen.
4. Ausgabe unter `exports/dgntest_<Zeit>_<Kennung>/`. Keine bestehende Datei wird ueberschrieben. Die aktuelle Revit-Ansicht wird nicht neu exportiert oder veraendert.

Alternativ ohne Revit:

```powershell
& .\.cadkit-venv\Scripts\python.exe .\tools\test_dgn_solids.py --output .\exports\native_controls
```

Mit einer vorhandenen Revit-Stichprobe zusaetzlich `--package <dgnprep-Ordner> --ifc <source.ifc> --mapping <mapping.json>` angeben. `--output` muss ein neuer Ordner sein. Der Abschlussstatus `partial_source_geometry` bedeutet ausdruecklich, dass Bauteile nicht enthalten sind.

## Nachweis und Grenzen der Pruefung

Die geschriebenen DGN-Bytes werden erneut gelesen. Geprueft werden Elementlaengen, Zuordnung der Komponenten, Grenzen, Einheiten, Profil-/Regelklassen, korrespondierende Endprofile und Drehsinn. **cadkit 0.5.4** liest dieselbe Datei unabhaengig und bestaetigt Typ-19-Gruppen, Koordinaten und Kreisebenen. Cadkit interpretiert diese Gruppen selbst nicht als Volumenkoerper.

Aus den zurueckgelesenen Profilen und Regelkurven rekonstruiert OpenCascade analytische Koerper. Pruefungen: gueltige geschlossene Shells, genau ein positiver Solid pro Element, keine losen Flaechen, Volumen und Hohlraum-/Materialproben. Verbindungstoleranz maximal zwei UOR = 0,002 mm; keine Flaechen werden trianguliert. Dies ist ein lokaler Geometrie-/Codierungsnachweis, **keine unabhaengige MicroStation-Solidabnahme**. Er garantiert noch nicht, dass MicroStation die Datei wie beabsichtigt bearbeitet.

Kontrollen: vier Faelle, zehn native Solidbeschreibungen, acht Material-/Hohlraumproben bestanden. Hohlrohr und beide Hohlbogenrichtungen behalten ihre leeren Innenraeume; die Wand ihre Oeffnung. Zusaetzliche Negativtests erkennen gefuellte Hohlrohre, umgedrehte Regelboegen, offene Profile, defekte Dateilaengen, Bereichsueberlaeufe und doppelte/ueberlappende Profiloeffnungen.

Urspruenglicher Basisnachweis der Revit-Stichprobe `ifctest_54f7866d1027` vor der BRep-Erweiterung (kein neuer Export der inzwischen geaenderten aktiven Ansicht):

| Quellbauteil | Element-ID | Native Teilkoerper | Ergebnis |
|---|---:|---:|---|
| Rohr | 2218513 | 1 | Analytische Extrusion |
| Verknuepfte Wand mit 15 Oeffnungen | 1406964 | 20 | Gerade Profile, Oeffnungen durch Zerlegung erhalten |
| Verknuepfte Decke | 1519060 | 24 | Konkaves gerades Profil, zerlegt |
| Runder Kanal | 732422 | 1 | Analytische Extrusion |
| Bogen | 2270304 | 0 | `IfcAdvancedBrep`, noch nicht unterstuetzt |
| Rohrzubehoer | 2527289 | 0 | `IfcAdvancedBrep`, noch nicht unterstuetzt |
| HLS-Bauteil | 2218521 | 0 | `IfcAdvancedBrep`, noch nicht unterstuetzt |
| Kanalformteil | 732431 | 0 | `IfcAdvancedBrep`, noch nicht unterstuetzt |

Insgesamt 46 native Solidbeschreibungen fuer vier von acht Quellbauteilen. Die vier nicht unterstuetzten Bauteile werden mit Identitaet und Grund ausgewiesen. Das Skript ersetzt ihre Geometrie nicht durch Netze. Maximaler Ruecklese-Grenzfehler gegenueber der analytischen IFC: ca. 0,000422 mm; relative Volumenabweichung maximal ca. 0,000038 %. Gegenueber Revit maximal ca. 0,00506 %; Revit-Begrenzungen werden auf Einschluss geprueft, da sie bei Kreisen konservativ groesser sein koennen.

`native_controls_v7.dgn`: 9702 Byte. `native_source_subset_v7.dgn`: 23510 Byte. Die geringen Groessen gelten nur fuer diese kleine Teilstichprobe ohne eingebettete Attribute und erlauben keine Hochrechnung auf einen vollstaendigen Modell-Export.

## Attribute und CARF

Alle acht Quellobjekte, 40 Parameterwerte, zehn Connectoren und zehn Graphkanten bleiben unveraendert in **source_metadata.json** erhalten und werden exakt zurueckgelesen. Die Zuordnung zu den ausgegebenen Solids erfolgt dort ueber den DGN-Graphic-Group-Wert. Nicht ausgegebene Bauteile behalten ihren Datensatz mit `graphic_group: null`.

**Diese neue V7-Datei enthaelt noch keine Attribut-Tags und keine Connector-Marker oder nativen CARF-Connectoren.** Die Begleitdatei ist ein Entwicklungsnachweis, kein Ersatz fuer die geforderte Ein-Datei-Lieferung. Die vorhandene V8-Facettenroute hat ihre bisherigen Tags und Connector-Daten weiterhin. Eine verlustfreie Verbindung beider Wege ist noch nicht umgesetzt.

## Naechste Schritte und Abnahme

1. Die kleine Kontrolldatei in MicroStation CONNECT 10.17 direkt oeffnen, Ansicht einpassen, Elementtyp/Volumen/Innenraeume pruefen, speichern und neu oeffnen. Ergebnisse fuer Projektions- und Rotationskoerper getrennt protokollieren. Dafuer ist die Zielinstallation erforderlich; bisher wurde dieser Schritt nicht ausgefuehrt.
2. Erst danach die gepruefte native Route an den normalen Export anschliessen. Offen bleiben allgemeine B-Spline-/Freiform-BReps, insbesondere das Kanal-Uebergangsstueck, beliebige Booleans, der vollstaendige Revit-Transfer gespiegelter Links und exakte Schnittbereichs-Clips. Analytische BReps des realen Bogens und der Armatur sind inzwischen lokal nachgewiesen; ein gespiegelter BRep-Kontrollkoerper ersetzt noch keinen Live-Linktest.
3. Attribut-/Connector-Datensaetze im DGN eindeutig und wiederlesbar an die zusammengesetzten Bauteile binden. V7-Tagbesitzer-/Anwendungsdaten und V8-Solid-Transfer gesondert untersuchen.
4. Mit einer CARF-Referenzdatei den nativen Objekt- und Anschlussvertrag nachweisen; generische Marker oder JSON sind keine aktiven CARF-Anschluesse. Bauteiltausch, Weiterzeichnen und Speichern/Neuladen auf der Zielinstallation bleiben Abnahmekriterien.

Planabschnitt 5 ist damit **teilweise umgesetzt**, aber das Gate fuer den produktiven Gesamt-Export bleibt offen.

## Ausgefuehrte Softwarepruefung

57 automatisierte Tests bestanden, einschliesslich zwoelf neuer nativer DGN-Tests. Die neuen Button-/Launcherdateien unter IronPython 2.7 kompiliert; der Launcher wurde in Revit 2026 mit der vorhandenen Stichprobe erfolgreich ausgefuehrt (`bd4c5a0142de`). Ausgabe: `exports/dgntest_20261126T115758Z_04808d39/`. Die aktive Revit-Ansicht blieb dabei unveraendert. Der Button wurde geladen; der manuelle Dialog-/Klicktest durch den Benutzer und die MicroStation-Abnahme stehen aus.
