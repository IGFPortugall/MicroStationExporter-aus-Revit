# Datenvertrag 0.1.0

Der Vertrag dient der Vorbereitung und Pruefung, nicht als Nachweis eines fertigen DGN-Exports.

## Identitaet

Ein Bauteilschluessel ist SHA-256 ueber ein JSON-Array aus Quellmodellkennung, Link-Instanzpfad und Revit-UniqueId. Zwei Platzierungen desselben Links erhalten unterschiedliche Bauteilschluessel. ElementId allein ist nie ein globaler Schluessel.

Cloudmodelle: Projekt-GUID und Modell-GUID. Dateimodelle: normalisierter Datei-/Zentralmodellpfad und Projekt-UniqueId, nur gehasht gespeichert. Ungespeicherte Modelle: sitzungsgebundene Kennung mit Warnung. Dateiumzuege koennen die Kennung aendern. Eine spaetere Revisionssynchronisation braucht eine eigene Modellregistrierung.

Connector: Bauteilschluessel plus Connector-Id. Diese Identitaet gilt fuer den Snapshot; keine Zusage stabiler Connector-IDs nach Familien-/Geometrieaenderungen.

## Koordinaten und Geometrie

Alle Vorschauvertices und Anschlusspositionen sind bereits in **Host-internen Millimetern**. Richtungsvektoren sind normiert. `source_to_host_mm` transformiert Punkte in Quell-Millimetern nach Host-Millimetern, mit spaltenweisen Basisvektoren und Translation in der letzten Spalte. Sie dient der Nachvollziehbarkeit und darf nicht nochmals auf die bereits transformierten Ausgabevertices angewendet werden.

Geometrieinstanzen werden mit kumulierten Instanztransformationen traversiert. Bei Spiegelungen wird die Dreiecksorientierung umgedreht. Connectoren befinden sich bereits im Koordinatensystem ihres Dokuments; auf sie wird nur die Linktransformation angewendet, nicht nochmals die Familieninstanztransformation.

`representation=tessellated_preview_not_brep`: Netze, optionale Kurven/Positionen, Materialien und Quellkoerper-Messwerte. Quellkoerpervolumen, Flaechenzahl und topologische Geschlossenheit beschreiben den Revit-Koerper, **nicht** einen erzeugten DGN-Solid. Toleranzen und die Revit-Triangulierung sind kein verlustfreier CAD-Austausch.

Der 3D-Schnittbereich beeinflusst die Kandidatenauswahl, nicht die exportierte Bauteilgeometrie. Bounding-Box-Schnitt ist konservativ. Detailstufen werden gespeichert; eine pixelgenaue Reproduktion von View-Overrides ist nicht zugesichert.

## Parameter

Jede Auswahl enthaelt `scope` (instance/type), `kind` (builtin/guid/local/name), `value` und einen eindeutigen `key`. Lokale Projektparameter sind an `document_key` gebunden. Namensauswahl meldet Mehrdeutigkeit, statt einen beliebigen Treffer zu verwenden.

Jedes Bauteil liefert fuer jede Auswahl einen Status: value, unset, missing, not_applicable_to_source, ambiguous_name, unsupported_storage oder error. Fehlend ist nicht gleich Null oder leer. Strings bleiben Strings, Integer bleiben Integer. Double-Werte enthalten Revit-Rohwert, Spec-ID sowie moeglichst umgerechneten Wert mit Forge-Unit-ID. Die formatierte Anzeige ist Zusatzinformation, nicht die Berechnungsgrundlage. ElementId-Werte werden samt Quellmodellkennung und gegebenenfalls Ziel-UniqueId gespeichert.

## Anschlussgraph

Connectoren enthalten Typ, Domain, Position, Achsen, Form/Abmessungen, Richtung, System und gelesene Referenzen. Nicht fuer diesen Connectortyp verfuegbare Eigenschaften stehen als null in der Ausgabe und werden in `unavailable_fields` aufgefuehrt.

Referenzen unterscheiden `physical`, `logical` und sonstige `reference`. `IsConnectedTo` bestaetigt eine physische Verbindung; aus Koordinaten wird keine Verbindung erfunden. `target_state` unterscheidet in_package, outside_export_scope und connector_unavailable. Verbindungen sind in `connections.json` dedupliziert. `observed_from` zeigt, von welcher Seite die Revit-API die Verbindung geliefert hat.

Die Graphdaten sind ein offenes eigenes Schema. Zielsoftware ist MicroStation CONNECT 10.17 mit CARF Live. Es gibt noch keinen Nachweis, dass CARF diese Daten als native Connectoren interpretiert; der derzeitige Kundenprozess importiert IFC direkt ueber MicroStation.

## Vollstaendigkeit und Integritaet

`completion=complete` bedeutet: der Vorbereitungslauf hat alle Kandidaten abgearbeitet. `complete_with_issues` bedeutet: Lauf abgeschlossen, Pruefbericht beachten. Beide bedeuten **nicht**, dass eine vollstaendige DGN vorliegt. `dgn_created`, `brep_included` und `native_connectors_created` bleiben false.

`manifest.json` enthaelt SHA-256 fuer die Nutzdaten. Der Validator prueft Identitaet, Zuordnung, Zaehler, Geometrieindizes, Dateien und Verweise. Checksummen schuetzen vor versehentlicher Veraenderung, sind keine digitale Signatur.
