"""Eigene Exportoberflaeche fuer 3D-Ansicht, Parametersuche und Ausgabeort. Exportiert Flaechen, direkte RVT-Links, Attribute und Connector-Daten als DGN V8. Noch keine nativen Solids oder CARF-Anschluesse. Der IFC-Koerpertest bleibt separat."""

import os
import traceback
from pyrevit import forms, revit, script, DB
from pyrevit.revit.db.query import get_all_views
from dgnbridge.core import text
from dgnbridge.revit_source import collect_candidates, parameter_catalog, name_of
from dgnbridge.exporter import prepare, ExportCancelled
from dgnbridge.dgn_runner import runtime_paths, run_dgn, DgnCancelled
from dgnbridge.export_window import ExportWindow


class ViewChoice(forms.TemplateListItem):
    @property
    def name(self):
        return name_of(self.item)


def main():
    document = revit.doc
    if text(document.Application.VersionNumber) != "2026":
        forms.alert("Dieser Prototyp ist fuer Revit 2026 vorgesehen.")
        return
    root, _, _, _ = runtime_paths()
    views = [v for v in get_all_views(doc=document, view_types=[DB.ViewType.ThreeD]) if not v.IsTemplate and not v.IsPerspective]
    views.sort(key=lambda v: (v.Id != document.ActiveView.Id, name_of(v).lower()))
    if not views:
        forms.alert("Bitte zuerst eine orthogonale 3D-Ansicht anlegen.")
        return
    config = script.get_config()
    folder = text(config.get_option("output_folder", os.path.join(root, "exports")))
    if not os.path.isdir(folder):
        folder = root
    selected_keys = config.get_option("parameter_keys", [])

    def load_view(view):
        collected = collect_candidates(document, view)
        return collected, parameter_catalog(collected[0])

    window = ExportWindow([ViewChoice(v) for v in views], load_view, folder, selected_keys)
    window.ShowDialog()
    options = window.response
    if options is None:
        return
    view, collected = options["view"], options["collected"]
    chosen, destination = options["selectors"], options["destination"]
    config.output_folder = os.path.dirname(destination)
    config.parameter_keys = [p["key"] for p in chosen]
    try:
        script.save_config()
    except Exception as exc:
        script.get_logger().warning("Export settings could not be saved: {0}".format(text(exc)))
    work_root = os.path.join(os.path.dirname(destination), ".dgnbridge-work")
    if not os.path.isdir(work_root):
        os.makedirs(work_root)
    with forms.ProgressBar(title="DGN: Bauteile aufbereiten {value}/{max_value}", cancellable=True, step=1) as bar:
        def progress(current, total):
            bar.update_progress(current, total)
            return not bar.cancelled
        package = prepare(document, view, list(chosen), work_root, include_geometry=True, progress=progress,
                          collected=collected)
    with forms.ProgressBar(title="DGN schreiben und mit zwei Lesern pruefen", cancellable=True) as bar:
        def pulse():
            bar.update_progress(0, 1)
            return not bar.cancelled
        report = run_dgn(package["path"], destination, progress=pulse)
    counts = report["counts"]
    forms.alert(u"DGN erstellt und technisch zurueckgelesen:\n{0}\n\n{1} Bauteile ({2} aus Links), {3} Anschlussdatensaetze, {4} Verbindungen.\n{5:.2f} MB. {6} Bauteile ohne Geometrie.\n\nAttribute als DGN-Tags; Connectoren als Marker und Daten.\nKeine nativen Solids oder MEP-Anschluesse. MicroStation-Abnahme steht aus.\n\nPruefbericht: {0}.report.json".format(
        destination, counts["elements"], counts["linked_elements"], counts["connectors"], counts["connections"],
        report["bytes"] / 1000000.0, len(report["metadata_only_elements"])), title="DGN-Prototyp abgeschlossen", warn_icon=True)


try:
    main()
except (ExportCancelled, DgnCancelled) as exc:
    forms.alert(text(exc), title="DGN: Abgebrochen")
except Exception as exc:
    script.get_logger().error(traceback.format_exc())
    forms.alert(u"DGN-Export fehlgeschlagen:\n{0}\n\nVorhandene Pruefpakete stehen im Zielordner unter .dgnbridge-work. Das Revit-Modell wurde nicht bearbeitet.".format(text(exc)), title="DGN: Fehler")
