"""Read-only preparation orchestration, reusable from the ribbon and guarded checks."""

from .core import validate_selectors
from .geometry import extract_geometry
from .geometry_policy import MAX_TOTAL_TRIANGLES, check_triangle_count
from .package import PackageWriter
from .revit_source import collect_candidates, element_record, issue


class ExportCancelled(Exception):
    pass


def prepare(document, view, selectors, output_parent, include_geometry=True,
            max_elements=5000, max_triangles=100000, progress=None, collected=None,
            max_total_triangles=MAX_TOTAL_TRIANGLES, max_parameter_values=250000):
    validate_selectors(selectors)
    candidates, manifest = collected if collected is not None else collect_candidates(document, view, max_elements)
    if len(candidates) * len(selectors) > max_parameter_values:
        raise ValueError("Too many parameter values for this prototype. Select fewer parameters or a smaller view (limit {0}).".format(max_parameter_values))
    manifest["parameter_selection"] = selectors
    manifest["settings"] = {"include_preview_geometry": include_geometry,
                            "max_elements": max_elements, "max_triangles_per_element": max_triangles,
                            "max_total_triangles": max_total_triangles, "max_parameter_values": max_parameter_values}
    manifest["candidate_count"] = len(candidates)
    writer = PackageWriter(output_parent)
    total_triangles = 0
    try:
        for index, candidate in enumerate(candidates):
            if progress and progress(index, len(candidates)) is False:
                raise ExportCancelled("Preparation cancelled. Partial directory is not a completed package.")
            record = element_record(candidate, selectors, manifest["issues"])
            geometry = extract_geometry(candidate, manifest["issues"], max_triangles) if include_geometry else None
            total_triangles += geometry["triangle_count"] if geometry else 0
            check_triangle_count(total_triangles, max_total_triangles)
            writer.add(record, geometry)
        if progress and progress(len(candidates), len(candidates)) is False:
            raise ExportCancelled("Preparation cancelled before publication")
        manifest["parameter_status_counts"] = {}
        manifest["preview_triangles"] = total_triangles
        for record in writer.records:
            for parameter in record["parameters"]:
                status = parameter["status"]
                manifest["parameter_status_counts"][status] = manifest["parameter_status_counts"].get(status, 0) + 1
        counts = manifest["parameter_status_counts"]
        if counts.get("missing"):
            issue(manifest["issues"], "missing_parameters", "{0} selected parameter values are not present on their target elements".format(counts["missing"]))
        summary = writer.finish(manifest)
        return {"path": writer.path, "manifest": summary}
    except Exception as exc:
        writer.abort(exc)
        raise
