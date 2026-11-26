"""UI-independent export choices; parameter identity never depends on display names."""

import os
import re
from .core import text


def parameter_matches(spec, query="", scope="all", source_names=None):
    if scope != "all" and spec["scope"] != scope:
        return False
    sources = source_names or {}
    haystack = u" ".join(text(value or "") for value in (
        spec["name"], spec["key"], spec.get("document_key"),
        sources.get(spec.get("document_key"), ""))).lower()
    return all(word in haystack for word in text(query or "").lower().split())


def default_filename(view_name):
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", text(view_name or "Revit_Export"))
    cleaned = cleaned.strip(" .")[:100] or "Revit_Export"
    return cleaned + ".dgn"


def export_destination(folder, filename):
    folder, filename = text(folder or "").strip(), text(filename or "").strip()
    if not folder or not os.path.isabs(folder) or not os.path.isdir(folder):
        raise ValueError("Bitte einen vorhandenen absoluten Zielordner waehlen.")
    if not filename or re.search(r'[<>:"/\\|?*\x00-\x1f]', filename) or filename.endswith((".", " ")):
        raise ValueError("Bitte einen gueltigen Dateinamen ohne Pfad eingeben.")
    if not filename.lower().endswith(".dgn"):
        filename += ".dgn"
    stem = filename.split(".")[0].upper()
    if stem in ("CON", "PRN", "AUX", "NUL") or re.match(r'^(COM|LPT)[1-9]$', stem):
        raise ValueError("Dieser Dateiname ist unter Windows reserviert.")
    if len(filename) > 180:
        raise ValueError("Bitte einen Dateinamen mit hoechstens 180 Zeichen waehlen.")
    destination = os.path.join(folder, filename)
    if os.path.exists(destination) or os.path.exists(destination + ".report.json"):
        raise ValueError("DGN oder Bericht existiert bereits. Bitte einen neuen Dateinamen waehlen.")
    return destination


def selection_error(element_count, parameter_count, max_values=250000):
    if not element_count:
        return "Die Ansicht enthaelt keine exportierbaren Bauteile."
    if element_count * parameter_count > max_values:
        return "Zu viele Parameterwerte ({0:,}). Bitte weniger Parameter oder eine kleinere Ansicht waehlen (max. {1:,}).".format(element_count * parameter_count, max_values)
    return None
