"""IronPython bridge to the isolated CPython DGN worker; no Revit model changes."""

import os
import time
import uuid

from .core import text
from .package import read_json


class DgnCancelled(Exception):
    pass


def repository_root():
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))


def runtime_paths():
    root = repository_root()
    python = os.path.join(root, ".cadkit-venv", "Scripts", "python.exe")
    worker = os.path.join(root, "tools", "export_dgn.py")
    seed = os.path.join(root, "assets", "seed3d.dgn")
    if not all(os.path.isfile(p) for p in (python, worker, seed)):
        raise ValueError(u"DGN-Laufzeit fehlt. Einmal tools\\install_dgn_runtime.ps1 im Repository ausfuehren (Python 3, 64 Bit, ab 3.10).")
    return root, python, worker, seed


def run_dgn(package, output, progress=None, timeout_seconds=600):
    from System.Diagnostics import Process, ProcessStartInfo
    root, python, worker, seed = runtime_paths()
    output = os.path.abspath(output)
    report_file = output + ".report.json"
    if os.path.exists(output) or os.path.exists(report_file):
        raise ValueError("Die Zieldatei existiert bereits. Bitte einen neuen Dateinamen waehlen.")
    result_file = output + "." + uuid.uuid4().hex + ".worker.json"
    start = ProcessStartInfo()
    start.FileName = python
    start.WorkingDirectory = root
    start.UseShellExecute = False
    start.CreateNoWindow = True
    for value in (worker, "--package", os.path.abspath(package), "--output", output, "--seed", seed, "--result", result_file):
        start.ArgumentList.Add(text(value))
    process = Process()
    process.StartInfo = start
    started = time.time()
    try:
        if not process.Start():
            raise RuntimeError("DGN-Prozess konnte nicht gestartet werden")
        while not process.WaitForExit(150):
            cancelled = progress is not None and progress() is False
            timed_out = time.time() - started > timeout_seconds
            if cancelled or timed_out:
                if not process.HasExited:
                    process.Kill()
                process.WaitForExit()
                if os.path.isfile(output) and os.path.isfile(report_file):
                    return read_json(report_file)
                if cancelled:
                    raise DgnCancelled("DGN-Export abgebrochen. Das Pruefpaket bleibt fuer einen erneuten Versuch erhalten.")
                raise RuntimeError("DGN-Prozess hat das Zeitlimit von 600 Sekunden ueberschritten")
        status = read_json(result_file) if os.path.isfile(result_file) else {}
        if process.ExitCode != 0 or not status.get("success"):
            raise RuntimeError(status.get("message") or "DGN-Schreiber fehlgeschlagen (ExitCode {0})".format(process.ExitCode))
        if not os.path.isfile(output) or not os.path.isfile(report_file):
            raise RuntimeError("DGN oder Pruefbericht fehlt nach Prozessende")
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
