"""Erstellt ein Pruefpaket aus einer 3D-Ansicht mit Parametern, Connectoren und Vorschaugeometrie. Erstellt noch keine DGN."""

import os
import traceback
from pyrevit import forms, revit, script, DB
from pyrevit.revit.db.query import get_all_views
from dgnbridge.core import text
from dgnbridge.revit_source import collect_candidates, parameter_catalog, name_of
from dgnbridge.exporter import prepare, ExportCancelled


class ViewChoice(forms.TemplateListItem):
    @property
    def name(self):
        return name_of(self.item)


class ParameterChoice(forms.TemplateListItem):
    @property
    def name(self):
        scope = "Exemplar" if self.item["scope"] == "instance" else "Typ"
        detail = self.item["kind"] + ":" + self.item["value"]
        if self.item.get("document_key"):
            detail += " / Modell " + self.item["document_key"][:8]
        return u"{0} | {1} | {2}".format(self.item["name"], scope, detail)


def main():
    document = revit.doc
    if text(document.Application.VersionNumber) != "2026":
        forms.alert("Dieser Prototyp ist fuer Revit 2026 vorgesehen.")
        return
    views = [v for v in get_all_views(doc=document, view_types=[DB.ViewType.ThreeD])
             if not v.IsTemplate and not v.IsPerspective]
    views.sort(key=lambda v: (v.Id != document.ActiveView.Id, name_of(v).lower()))
    view = forms.SelectFromList.show([ViewChoice(v) for v in views], title="DGN Bridge: Exportansicht", button_name="Ansicht pruefen")
    if view is None:
        return
    with forms.ProgressBar(title="Ansicht und direkte RVT-Verknuepfungen pruefen"):
        collected = collect_candidates(document, view)
        candidates, manifest = collected
        if not candidates:
            forms.alert("Keine geometrischen Modellbauteile in dieser Exportansicht gefunden.")
            return
        catalog = parameter_catalog(candidates)
    mode = forms.CommandSwitchWindow.show(["Parameter auswaehlen", "Ohne zusaetzliche Parameter"],
                                          message="{0} Bauteile gefunden. Kennungen und Connectoren werden immer erfasst.".format(len(candidates)))
    if mode is None:
        return
    chosen = []
    if mode == "Parameter auswaehlen":
        chosen = forms.SelectFromList.show([ParameterChoice(p) for p in catalog], multiselect=True,
                                           title="DGN Bridge: Parameter (Exemplar und Typ)", button_name="Parameter uebernehmen", width=1000)
        if chosen is None:
            return
    geometry_mode = forms.CommandSwitchWindow.show(["Mit Vorschaugeometrie", "Nur Parameter und Connectoren"],
                                                   message="Vorschaugeometrie ist ein Dreiecksnetz fuer die Pruefung, kein verlustfreier Volumenkoerper.")
    if geometry_mode is None:
        return
    parent = forms.pick_folder(title="Zielordner fuer neues DGN-Pruefpaket")
    if not parent:
        return
    with forms.ProgressBar(title="DGN-Pruefpaket {value}/{max_value}", cancellable=True, step=1) as bar:
        def progress(current, total):
            bar.update_progress(current, total)
            return not bar.cancelled
        result = prepare(document, view, list(chosen), parent,
                         include_geometry=geometry_mode == "Mit Vorschaugeometrie", progress=progress, collected=collected)
    manifest = result["manifest"]
    errors = sum(i["severity"] == "error" for i in manifest["issues"])
    forms.alert(u"Pruefpaket erstellt:\n{0}\n\n{1} Bauteile, {2} Connectoren.\n{3} Hinweise, davon {4} Fehler.\n\nNoch keine DGN und keine nativen MicroStation-Anschluesse.\nDetails: report.json".format(
        result["path"], manifest["counts"]["elements"], manifest["counts"]["connectors"], len(manifest["issues"]), errors),
        title="DGN Bridge: Vorbereitung abgeschlossen", warn_icon=bool(manifest["issues"]))


try:
    main()
except ExportCancelled as exc:
    forms.alert(text(exc), title="DGN Bridge: Abgebrochen")
except Exception as exc:
    script.get_logger().error(traceback.format_exc())
    forms.alert(u"Vorbereitung fehlgeschlagen:\n{0}\n\nDas Revit-Modell wurde nicht bearbeitet. Ein .partial-Ordner ist kein fertiges Paket.".format(text(exc)),
                title="DGN Bridge: Fehler")
