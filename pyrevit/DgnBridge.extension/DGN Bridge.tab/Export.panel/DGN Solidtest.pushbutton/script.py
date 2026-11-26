"""Erzeugt experimentelle native DGN-V7-Koerper aus Kontrollfaellen und optional einem vorhandenen IFC-Testpaket. Prueft Volumen, Hohlraeume und Drehsinn. Kein fertiger Kundenexport; CARF-Abnahme steht aus."""

import os
import traceback
from pyrevit import forms, script
from dgnbridge.core import text
from dgnbridge.ifc_runner import ifc_runtime
from dgnbridge.dgn_solid_runner import run_solid_study


def main():
    root, _, _ = ifc_runtime()
    mode = forms.CommandSwitchWindow.show(
        ["Kontrollkoerper testen", "Vorhandenen IFC-Test verwenden"],
        message="Nativer DGN-Solidtest: Hohlrohr, Hohlboegen und Wand mit Oeffnung.\nDie Ausgabe ist experimentell; Attribute/Connectoren liegen im Begleitpaket.\nKeine Aenderung am Revit-Modell.")
    if not mode:
        return
    study = None
    if mode == "Vorhandenen IFC-Test verwenden":
        study = forms.pick_folder(title="IFC-Testordner mit source.ifc und mapping.json", init_dir=os.path.join(root,"exports"))
        if not study:
            return
    with forms.ProgressBar(title="Native DGN-Koerper schreiben und zuruecklesen", cancellable=True) as bar:
        def pulse():
            bar.update_progress(0, 1)
            return not bar.cancelled
        output, report = run_solid_study(study, progress=pulse)
    source = report.get("source", {})
    details = ""
    if source:
        details = "\nQuellbauteile: {0}/{1} als native Teilkoerper ausgegeben.\nNicht unterstuetzt: {2}; Einzelheiten im Bericht.\n".format(
            source["exported_elements"],source["source_elements"],len(source["unsupported"]))
        mixed=source.get("mixed_geometry")
        if mixed:
            details += "\nZusaetzlicher Flaechentest: {0}\n{1} native Flaechen ergaenzen die Teilkoerper. Diese Datei enthaelt noch keine durchgehend nativen Volumenkoerper.\n".format(mixed["file"],mixed["native_surface_parts"])
        transfer = report.get("brep_transfer", {})
        if transfer.get("closed_brep_candidates"):
            details += "\nBRep-Uebertragung noch offen: {0} geschlossene lokale BRep-Koerper, davon 0 als DGN-BRep geschrieben. Der native BRep-Schreiber fehlt.\n".format(len(transfer["closed_brep_candidates"]))
    forms.alert("Lokale DGN-Solidpruefung bestanden.\n{0} native Kontrollkoerper; Hohlraeume und beide Bogenrichtungen geprueft.{1}\n\nAusgabe:\n{2}\n\nNoch keine Kundenfreigabe: Oeffnen/Bearbeiten in MicroStation 10.17 ist ungeprueft.\nAttribute und Connectoren dieser Test-DGN liegen nur in source_metadata.json; native CARF-Connectoren fehlen.".format(
        report["controls"]["native_solids"],details,output),title="DGN-Solidtest",warn_icon=True)


try:
    main()
except Exception as exc:
    script.get_logger().error(traceback.format_exc())
    forms.alert(text(exc),title="DGN-Solidtest: Fehler")
