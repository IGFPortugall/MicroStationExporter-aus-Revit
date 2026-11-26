"""Versioned preparation packages, atomic completion and offline validation."""

import io
import json
import math
import os
import uuid
import time

from .core import SCHEMA_VERSION, connection_graph, digest, text


def write_json(path, value):
    """Write Unicode directly: IronPython 2's ASCII JSON encoder misreads non-ASCII str."""
    with io.open(path, "w", encoding="utf-8") as handle:
        handle.write(text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)))


def read_json(path):
    with io.open(path, encoding="utf-8") as handle:
        return json.load(handle)


def file_digest(path):
    import hashlib
    checksum = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            checksum.update(block)
    return checksum.hexdigest()


class PackageWriter(object):
    """Only publish a completed directory after all records and checksums exist."""

    def __init__(self, parent):
        if not os.path.isdir(parent):
            raise ValueError("Output directory does not exist")
        stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
        self.name = "dgnprep_" + stamp + "_" + uuid.uuid4().hex[:8]
        self.final_path = os.path.join(parent, self.name)
        self.path = self.final_path + ".partial"
        os.makedirs(os.path.join(self.path, "geometry"))
        self.records = []
        self.keys = set()

    def add(self, record, geometry):
        if record["key"] in self.keys:
            raise ValueError("Duplicate element identity: " + record["key"])
        self.keys.add(record["key"])
        if geometry is not None:
            relative = "geometry/" + record["key"] + ".json"
            write_json(os.path.join(self.path, relative), geometry)
            record["geometry_file"] = relative
        else:
            record["geometry_file"] = None
        self.records.append(record)

    def finish(self, manifest):
        edges = connection_graph(self.records)
        with io.open(os.path.join(self.path, "elements.jsonl"), "w", encoding="utf-8") as handle:
            for record in self.records:
                handle.write(text(json.dumps(record, ensure_ascii=False, allow_nan=False)) + u"\n")
        write_json(os.path.join(self.path, "connections.json"), edges)
        manifest["schema_version"] = SCHEMA_VERSION
        manifest["created_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        manifest["package_type"] = "revit_dgn_preparation"
        manifest["dgn_created"] = False
        manifest["native_connectors_created"] = False
        manifest["brep_included"] = False
        manifest["counts"] = {
            "elements": len(self.records),
            "connectors": sum(len(r["connectors"]) for r in self.records),
            "connections": len(edges),
            "geometry_files": sum(bool(r["geometry_file"]) for r in self.records),
            "host_elements": sum(not r["link_path"] for r in self.records),
            "linked_elements": sum(bool(r["link_path"]) for r in self.records),
        }
        manifest["completion"] = "complete_with_issues" if manifest.get("issues") else "complete"
        manifest["checksums"] = {}
        for root, dirs, files in os.walk(self.path):
            for filename in sorted(files):
                full = os.path.join(root, filename)
                relative = os.path.relpath(full, self.path).replace("\\", "/")
                manifest["checksums"][relative] = file_digest(full)
        write_json(os.path.join(self.path, "manifest.json"), manifest)
        report = {
            "preparation_complete": True, "dgn_ready": False,
            "counts": manifest["counts"], "issues": manifest.get("issues", []),
            "limitations": manifest.get("limitations", []),
            "next_gate": "Validate BRep transfer and native connectors in the customer's target application",
        }
        write_json(os.path.join(self.path, "report.json"), report)
        errors = validate_package(self.path, allow_partial=True)
        if errors:
            raise ValueError("Package validation failed: " + "; ".join(errors[:10]))
        os.rename(self.path, self.final_path)
        self.path = self.final_path
        return manifest

    def abort(self, reason):
        if self.path.endswith(".partial"):
            write_json(os.path.join(self.path, "failure.json"), {"completion": "incomplete", "reason": text(reason)})


def safe_path(root, relative):
    if os.path.isabs(relative) or ":" in relative or "\\" in relative:
        raise ValueError("Unsafe package path")
    full = os.path.realpath(os.path.join(root, relative))
    base = os.path.realpath(root)
    if not full.startswith(base + os.sep):
        raise ValueError("Path leaves package")
    return full


def finite_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and not (math.isnan(value) or math.isinf(value))


def validate_package(root, allow_partial=False):
    """Check stored identity, references, geometry indices and integrity, not DGN quality."""
    errors = []
    try:
        if (os.path.normpath(root).endswith(".partial") and not allow_partial) or os.path.exists(os.path.join(root, "failure.json")):
            errors.append("Incomplete package directory")
        manifest = read_json(os.path.join(root, "manifest.json"))
        if manifest.get("schema_version") != SCHEMA_VERSION:
            errors.append("Unsupported schema_version")
        if manifest.get("completion") not in ("complete", "complete_with_issues"):
            errors.append("Incomplete package")
        if manifest.get("brep_included") or manifest.get("dgn_created") or manifest.get("native_connectors_created"):
            errors.append("Prototype must not claim BRep, DGN or native connector output")
        checksums = manifest["checksums"]
        for required in ("elements.jsonl", "connections.json"):
            if required not in checksums:
                errors.append("Missing payload checksum: " + required)
        for relative, expected in checksums.items():
            if file_digest(safe_path(root, relative)) != expected:
                errors.append("Checksum mismatch: " + relative)
        with io.open(os.path.join(root, "elements.jsonl"), encoding="utf-8") as handle:
            records = [json.loads(line) for line in handle.read().splitlines() if line.strip()]
        keys = [r["key"] for r in records]
        if len(set(keys)) != len(keys):
            errors.append("Duplicate element keys")
        if manifest["counts"]["elements"] != len(records):
            errors.append("Element count mismatch")
        port_keys = set()
        port_count = 0
        for record in records:
            for port in record["connectors"]:
                port_count += 1
                if port["key"] in port_keys:
                    errors.append("Duplicate connector keys")
                port_keys.add(port["key"])
                if port["owner_key"] != record["key"]:
                    errors.append("Connector owner mismatch")
                for field in ("origin_mm", "axis_x", "axis_y", "axis_z"):
                    if port.get(field) is not None and (len(port[field]) != 3 or not all(finite_number(v) for v in port[field])):
                        errors.append("Invalid connector coordinate")
            relative = record.get("geometry_file")
            if relative:
                if relative not in checksums:
                    errors.append("Geometry missing checksum")
                geometry = read_json(safe_path(root, relative))
                if geometry["element_key"] != record["key"]:
                    errors.append("Geometry owner mismatch")
                for mesh in geometry["meshes"]:
                    vertices = mesh["vertices_mm"]
                    if any(len(v) != 3 or not all(finite_number(x) for x in v) for v in vertices):
                        errors.append("Invalid geometry vertex")
                    for triangle in mesh["triangles"]:
                        if len(triangle) != 3 or any(not isinstance(i, int) or isinstance(i, bool) or i < 0 or i >= len(vertices) for i in triangle):
                            errors.append("Invalid triangle index")
        if manifest["counts"]["connectors"] != port_count:
            errors.append("Connector count mismatch")
        for record in records:
            for port in record["connectors"]:
                for ref in port["references"]:
                    if ref["target_state"] == "in_package" and ref["connector_key"] not in port_keys:
                        errors.append("Dangling in-package connector reference")
        stored_edges = read_json(os.path.join(root, "connections.json"))
        if stored_edges != connection_graph(records):
            errors.append("Connection graph does not match element connector records")
        if manifest["counts"]["connections"] != len(stored_edges):
            errors.append("Connection count mismatch")
    except Exception as exc:
        errors.append("Invalid package: " + text(exc))
    return errors
