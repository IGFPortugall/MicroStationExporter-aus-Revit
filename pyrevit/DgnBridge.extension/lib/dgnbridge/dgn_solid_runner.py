"""IronPython launcher for native DGN controls and existing small IFC packages."""

import os
import time
import uuid
from .core import text
from .ifc_runner import ifc_runtime
from .package import read_json


def source_arguments(study):
    if not study:
        return []
    paths = [os.path.join(study, name) for name in os.listdir(study)
             if name.startswith("dgnprep_") and not name.endswith(".partial") and os.path.isfile(os.path.join(study, name, "manifest.json"))]
    if len(paths) != 1 or not all(os.path.isfile(os.path.join(study, name)) for name in ("source.ifc", "mapping.json")):
        raise ValueError("Bitte den IFC-Testordner mit source.ifc, mapping.json und genau einem dgnprep-Unterordner waehlen.")
    return ["--package", paths[0], "--ifc", os.path.join(study,"source.ifc"), "--mapping", os.path.join(study,"mapping.json")]


def run_solid_study(study=None, progress=None, timeout_seconds=300):
    from System.Diagnostics import Process, ProcessStartInfo
    root, python, _ = ifc_runtime()
    arguments = source_arguments(study)
    parent = os.path.join(root, "exports")
    if not os.path.isdir(parent):
        os.makedirs(parent)
    output = os.path.join(parent, "dgntest_" + time.strftime("%Y%m%dT%H%M%SZ",time.gmtime()) + "_" + uuid.uuid4().hex[:8])
    status_path = output + ".worker.json"
    start = ProcessStartInfo()
    start.FileName, start.WorkingDirectory = python, root
    start.UseShellExecute, start.CreateNoWindow = False, True
    for value in [os.path.join(root,"tools","test_dgn_solids.py"),"--output",output,"--result",status_path] + arguments:
        start.ArgumentList.Add(text(value))
    process = Process()
    process.StartInfo = start
    started, launched = time.time(), False
    try:
        launched = process.Start()
        if not launched:
            raise RuntimeError("DGN-Solidtest konnte nicht gestartet werden")
        while not process.WaitForExit(150):
            if (progress is not None and progress() is False) or time.time()-started > timeout_seconds:
                process.Kill()
                process.WaitForExit()
                raise RuntimeError("DGN-Solidtest abgebrochen. Teildateien sind keine freigegebene Kundenausgabe: " + output)
        status = read_json(status_path) if os.path.isfile(status_path) else {}
        if process.ExitCode != 0 or not status.get("success"):
            raise RuntimeError((status.get("message") or "DGN-Solidtest fehlgeschlagen") + "\n" + output)
        return output, read_json(os.path.join(output,"report.json"))
    finally:
        if launched and not process.HasExited:
            process.Kill()
            process.WaitForExit()
        process.Dispose()
        if os.path.isfile(status_path):
            os.remove(status_path)
