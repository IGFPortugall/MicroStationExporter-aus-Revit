"""Prueft bis zu acht Bauteile aus der aktuellen 3D-Ansicht mit Links, Parametern und Connectoren ueber IFC4. Temporaere Exportobjekte werden zurueckgesetzt. Ein Bericht trennt echte IFC-Koerper vom DGN-Solid-Nachweis."""

import os
import traceback
from pyrevit import revit, forms, script, DB
from dgnbridge.core import text
from dgnbridge.revit_source import parameter_catalog, name_of
from dgnbridge.ifc_source import collect_test, native_ifc_test
from dgnbridge.ifc_runner import ifc_runtime, run_ifc_analysis
from dgnbridge.exporter import ExportCancelled


class ParameterChoice(forms.TemplateListItem):
    @property
    def name(self):
        scope = "Exemplar" if self.item["scope"] == "instance" else "Typ"
        return u"{0} | {1} | {2}".format(self.item["name"], scope, self.item["key"])


def main():
    document = revit.doc
    view = document.ActiveView
    if text(document.Application.VersionNumber) != "2026" or not isinstance(view, DB.View3D) or view.IsPerspective:
        forms.alert("Bitte eine orthogonale 3D-Ansicht in Revit 2026 oeffnen.")
        return
    root, _, _ = ifc_runtime()
    parent = os.path.join(root, "exports")
    if not os.path.isdir(parent):
        os.makedirs(parent)
    with forms.ProgressBar(title="IFC-Test: acht Koerper aus aktueller Ansicht ermitteln"):
        collected = collect_test(document, view)
        selected, manifest, bodies = collected
        catalog = parameter_catalog(selected)
    defaults = set(("-1001203", "-1010106", "-1002001", "-1002051"))
    choices = [ParameterChoice(p, checked=p["kind"] == "builtin" and p["value"] in defaults) for p in catalog]
    chosen = forms.SelectFromList.show(choices, multiselect=True, title="IFC-Koerpertest: Parameter", button_name="Parameter uebernehmen", width=1000)
    if chosen is None:
        return
    summary = u"Modell: {0}\nAktuelle Ansicht: {1}\n\n{2} von {3} Kandidaten, davon {4} aus Links.\n{5} Parameterdefinitionen; Connectoren werden immer erfasst.\n\n{6}\n\nAusgabe: {7}\n\nDer Test erzeugt temporaere Koerperkopien und eine Exportansicht und setzt diese danach zurueck.\nDie geoeffnete Ansicht und ihr Schnittbereich bleiben erhalten.\nIFC-Koerper und DGN-Solids werden getrennt geprueft.".format(
        document.Title, name_of(view), len(selected), manifest["ifc_test"]["visible_candidate_count"],
        sum(bool(c["link_path"]) for c in selected), len(chosen),
        u"\n".join(u"- {0}: {1}".format(c["element"].Category.Name, c["element"].Id.Value) for c in selected), parent)
    action = forms.CommandSwitchWindow.show(["IFC-Test starten", "Abbrechen"], message=summary)
    if action != "IFC-Test starten":
        return
    with forms.ProgressBar(title="IFC-Test: Quelldaten und IFC erstellen {value}/{max_value}", cancellable=True) as bar:
        def progress(current, total):
            bar.update_progress(current, total)
            return not bar.cancelled
        study = native_ifc_test(document, view, list(chosen), parent, collected=collected, progress=progress)
    with forms.ProgressBar(title="IFC-Test: Koerper, Attribute und DGN-Schreiber pruefen", cancellable=True) as bar:
        def pulse():
            bar.update_progress(0, 1)
            return not bar.cancelled
        report = run_ifc_analysis(study, progress=pulse)
    checked = sum(bool(r["geometry_passed"]) for r in report["geometry"])
    metadata = report["metadata"]
    forms.alert(u"IFC-Koerpertest abgeschlossen:\n{0}\n\n{1}/{2} Bauteile bestehen die Koerperpruefung.\n{3} Parameterwerte, {4} Connectoren und {5} Verbindungen erhalten.\n\nNative DGN-Solids: {6}\nDie IFC-Datei enthaelt die Metadaten. Details: analysis\\report.json\n\nDer DGN-Solid-Test verwendet keinen Dreiecksnetz-Ersatz.".format(
        study["work"], checked, len(report["geometry"]), metadata["parameter_values"], metadata["connectors"], metadata["graph_edges"],
        "nachgewiesen" if report["dgn"]["native_dgn_solids_created"] else "nicht nachgewiesen"), title="IFC-Testergebnis", warn_icon=True)


try:
    main()
except ExportCancelled as exc:
    forms.alert(text(exc), title="IFC-Test abgebrochen")
except Exception as exc:
    script.get_logger().error(traceback.format_exc())
    forms.alert(u"IFC-Test fehlgeschlagen:\n{0}\n\nBereits geschriebene Testdaten stehen unter exports\\ifctest_... im Repository.".format(text(exc)), title="IFC-Test: Fehler")
