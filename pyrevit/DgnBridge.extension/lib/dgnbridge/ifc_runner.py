"""IronPython launcher for the bounded IFC solid analysis."""

import os
import time
import uuid
from .core import text
from .package import read_json
from .dgn_runner import repository_root


def ifc_runtime():
    root = repository_root()
    python = os.path.join(root, ".cadkit-venv", "Scripts", "python.exe")
    library = os.path.join(root, ".cadkit-venv", "Lib", "site-packages", "ifcopenshell", "__init__.py")
    if not os.path.isfile(python) or not os.path.isfile(library):
        raise ValueError("IFC-Laufzeit fehlt. Bitte tools\\install_ifc_runtime.ps1 ausfuehren.")
    return root, python, os.path.join(root, "tools", "test_ifc_solids.py")


def run_ifc_analysis(study, progress=None, timeout_seconds=300):
    from System.Diagnostics import Process, ProcessStartInfo
    root, python, worker = ifc_runtime()
    output = os.path.join(study["work"], "analysis")
    report_file = os.path.join(output, "report.json")
    if os.path.exists(output):
        raise ValueError("Analysis output already exists")
    result_file = os.path.join(study["work"], uuid.uuid4().hex + ".worker.json")
    start = ProcessStartInfo()
    start.FileName = python
    start.WorkingDirectory = root
    start.UseShellExecute = False
    start.CreateNoWindow = True
    for value in (worker, "--package", study["package"], "--ifc", study["ifc"], "--mapping", study["mapping"], "--output", output, "--result", result_file):
        start.ArgumentList.Add(text(value))
    process = Process()
    process.StartInfo = start
    started = time.time()
    try:
        if not process.Start():
            raise RuntimeError("IFC analysis process could not start")
        while not process.WaitForExit(150):
            if (progress is not None and progress() is False) or time.time() - started > timeout_seconds:
                if not process.HasExited:
                    process.Kill()
                process.WaitForExit()
                if os.path.isfile(report_file):
                    return read_json(report_file)
                raise RuntimeError("IFC-Analyse abgebrochen oder Zeitlimit erreicht. Die Quelldateien bleiben erhalten.")
        status = read_json(result_file) if os.path.isfile(result_file) else {}
        if process.ExitCode != 0 or not status.get("success"):
            raise RuntimeError(status.get("message") or "IFC-Analyse fehlgeschlagen")
        return read_json(report_file)
    finally:
        try:
            if process.Id and not process.HasExited:
                process.Kill()
                process.WaitForExit()
        except Exception:
            pass
        process.Dispose()
        if os.path.isfile(result_file):
            os.remove(result_file)
