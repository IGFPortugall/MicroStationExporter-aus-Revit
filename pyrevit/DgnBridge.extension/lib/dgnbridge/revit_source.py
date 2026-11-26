"""Read-only Revit 2026 adapter. View candidates and full-element preview geometry."""

import math
from System import Enum, Guid, Int64
from pyrevit.api import DB
from pyrevit.revit.db.query import get_param

from .core import FEET_TO_MM, aabb_intersects, digest, element_key, port_key, text

DISPLAY_CATEGORY_IDS = set(int(value) for value in Enum.GetValues(DB.BuiltInCategory)
                           if text(value).endswith("CenterLine") or text(value) in ("OST_Cameras", "OST_Grids"))


def eid(value):
    return int(value.Value)


def name_of(element):
    if element is None:
        return None
    return text(DB.Element.Name.GetValue(element))


def xyz(value, scale=1.0):
    return [value.X * scale, value.Y * scale, value.Z * scale]


def matrix(transform):
    x, y, z, o = transform.BasisX, transform.BasisY, transform.BasisZ, transform.Origin
    return [[x.X, y.X, z.X, o.X * FEET_TO_MM],
            [x.Y, y.Y, z.Y, o.Y * FEET_TO_MM],
            [x.Z, y.Z, z.Z, o.Z * FEET_TO_MM], [0.0, 0.0, 0.0, 1.0]]


def issue(issues, code, message, owner=None, severity="warning"):
    entry = {"code": code, "severity": severity, "message": text(message)}
    if owner is not None:
        entry["element_key"] = owner
    issues.append(entry)


def source_identity(document):
    path = text(document.PathName)
    identity_kind = "path_and_project"
    if document.IsModelInCloud:
        cloud = document.GetCloudModelPath()
        token = "cloud:" + text(cloud.GetProjectGUID()) + ":" + text(cloud.GetModelGUID())
        identity_kind = "cloud_guids"
    else:
        if document.IsWorkshared:
            central = document.GetWorksharingCentralModelPath()
            if central:
                path = text(DB.ModelPathUtils.ConvertModelPathToUserVisiblePath(central))
        project_uid = text(document.ProjectInformation.UniqueId)
        if path:
            token = path.replace("/", "\\").lower() + "|" + project_uid
        else:
            token = "unsaved:" + project_uid + ":" + text(document.GetHashCode())
            identity_kind = "session_only"
    return {"key": digest(token), "title": text(document.Title),
            "identity_kind": identity_kind, "is_linked": bool(document.IsLinked),
            "has_unsaved_changes": bool(document.IsModified),
            "source_path_included": False}


def box_corners(box):
    return [box.Transform.OfPoint(DB.XYZ(x, y, z))
            for x in (box.Min.X, box.Max.X)
            for y in (box.Min.Y, box.Max.Y)
            for z in (box.Min.Z, box.Max.Z)]


def intersects_section(element, transform, section):
    box = element.get_BoundingBox(None)
    if box is None:
        return False
    if section is None:
        return True
    inverse = section.Transform.Inverse
    corners = [xyz(inverse.OfPoint(transform.OfPoint(p))) for p in box_corners(box)]
    return aabb_intersects(corners, xyz(section.Min), xyz(section.Max))


def is_model_element(element):
    if isinstance(element, (DB.RevitLinkInstance, DB.MEPSystem, DB.View, DB.Level, DB.Grid, DB.Group, DB.AssemblyInstance)):
        return False
    category = element.Category
    if category and eid(category.Id) in DISPLAY_CATEGORY_IDS:
        return False
    return bool(category and category.CategoryType == DB.CategoryType.Model and not element.ViewSpecific)


def collect_candidates(document, view, max_elements=5000):
    """Host-view-aware collector for host and direct RVT links; nested links fail visibly."""
    if text(document.Application.VersionNumber) != "2026":
        raise ValueError("This prototype is validated for Revit 2026 only")
    if not isinstance(view, DB.View3D) or view.IsTemplate or view.IsPerspective:
        raise ValueError("Select a non-template orthographic 3D view")
    if view.IsTemporaryHideIsolateActive() or view.IsInTemporaryViewMode(DB.TemporaryViewMode.TemporaryViewProperties):
        raise ValueError("Disable temporary hide/isolate and temporary view properties before preparing an export")
    issues = []
    source = source_identity(document)
    sources = {source["key"]: source}
    candidates = []
    links = []
    skipped = {"non_model": 0, "outside_section_or_no_bounds": 0}
    section = view.GetSectionBox() if view.IsSectionBoxActive else None
    host_elements = list(DB.FilteredElementCollector(document, view.Id).WhereElementIsNotElementType())

    def add_elements(elements, src_document, transform, path, detail):
        src = source_identity(src_document)
        sources[src["key"]] = src
        for element in elements:
            if isinstance(element, DB.RevitLinkInstance):
                if path:
                    issue(issues, "nested_link_unsupported", "Nested RVT link was not traversed: " + text(eid(element.Id)), severity="error")
                continue
            if not is_model_element(element):
                skipped["non_model"] += 1
                continue
            try:
                intersects = intersects_section(element, transform, section)
            except Exception as exc:
                issue(issues, "bounds_failed", text(exc), severity="error")
                continue
            if not intersects:
                skipped["outside_section_or_no_bounds"] += 1
                continue
            uid = text(element.UniqueId)
            candidates.append({"element": element, "document": src_document,
                               "source": src, "transform": transform, "link_path": list(path),
                               "detail": detail, "key": element_key(src["key"], path, uid)})
            if len(candidates) > max_elements:
                raise ValueError("Prototype limit exceeded ({0} elements). Use a smaller export view.".format(max_elements))

    add_elements(host_elements, document, DB.Transform.Identity, [], view.DetailLevel)
    for link in host_elements:
        if not isinstance(link, DB.RevitLinkInstance):
            continue
        linked = link.GetLinkDocument()
        link_info = {"instance_id": eid(link.Id), "instance_unique_id": text(link.UniqueId),
                     "name": name_of(link), "loaded": linked is not None}
        links.append(link_info)
        if linked is None:
            issue(issues, "unloaded_link", "Visible link is not loaded: " + text(eid(link.Id)), severity="error")
            continue
        transform = link.GetTransform()
        link_info["source_key"] = source_identity(linked)["key"]
        link_info["source_to_host_mm"] = matrix(transform)
        detail = view.DetailLevel
        try:
            settings = view.GetLinkOverrides(link.Id)
            if settings:
                link_info["display"] = {"visibility_type": text(settings.LinkVisibilityType),
                                        "linked_view_id": eid(settings.LinkedViewId)}
                if settings.LinkVisibilityType == DB.LinkVisibility.ByLinkView:
                    linked_view = linked.GetElement(settings.LinkedViewId)
                    if linked_view:
                        detail = linked_view.DetailLevel
                elif settings.GetViewDetailLevelType() == DB.LinkVisibility.Custom:
                    detail = settings.GetViewDetailLevel()
        except Exception as exc:
            issue(issues, "link_display_metadata", text(exc))
        try:
            linked_elements = list(DB.FilteredElementCollector(document, view.Id, link.Id).WhereElementIsNotElementType())
            add_elements(linked_elements, linked, transform, [text(link.UniqueId)], detail)
        except ValueError:
            raise
        except Exception as exc:
            issue(issues, "link_collection_failed", text(exc), severity="error")
    for item in sources.values():
        if item["identity_kind"] == "session_only":
            issue(issues, "unsaved_identity", "Unsaved model identity is only stable within this Revit session")
    orientation = view.GetOrientation()
    manifest = {
        "revit_version": text(document.Application.VersionNumber),
        "revit_build": text(document.Application.VersionBuild),
        "host_source_key": source["key"], "sources": sorted(sources.values(), key=lambda s: s["key"]),
        "links": links, "issues": issues, "selection_skipped": skipped,
        "coordinate_system": {"frame": "host_internal", "length_unit": "mm",
                              "direction_unit": "unit_vector", "geometry_transforms_applied": True,
                              "shared_coordinates_applied": False},
        "view": {"id": eid(view.Id), "unique_id": text(view.UniqueId), "name": name_of(view),
                 "detail_level": text(view.DetailLevel), "discipline": text(view.Discipline),
                 "section_box_active": bool(view.IsSectionBoxActive),
                 "section_box": {"minimum_mm": xyz(section.Min, FEET_TO_MM),
                                 "maximum_mm": xyz(section.Max, FEET_TO_MM),
                                 "box_to_host_mm": matrix(section.Transform)} if section else None,
                 "eye_mm": xyz(orientation.EyePosition, FEET_TO_MM),
                 "up": xyz(orientation.UpDirection), "forward": xyz(orientation.ForwardDirection)},
        "selection_semantics": "host_view_collector_plus_conservative_section_bbox_intersection",
        "geometry_semantics": "full_element_at_detail_level_not_clipped_to_section_box",
        "limitations": [
            "Preparation package only: no DGN, no lossless BRep and no native Bentley connectors.",
            "View collector plus bounding-box filtering is conservative; this is not pixel-exact visibility.",
            "Full-element geometry may include subgeometry hidden by view overrides. No section cutting.",
            "Only direct loaded RVT links are traversed. Nested links are reported as errors.",
            "External CAD/IFC imports expose only the Revit data actually available, not original BIM parameters or ports.",
            "Connector keys describe this snapshot. Revit may change connector IDs after geometry edits.",
        ],
    }
    return sorted(candidates, key=lambda c: c["key"]), manifest


def parameter_descriptor(parameter, scope, source_key):
    identifier = eid(parameter.Id)
    if identifier < 0:
        kind, value = "builtin", text(identifier)
    elif parameter.IsShared:
        kind, value = "guid", text(parameter.GUID).lower()
    else:
        kind, value = "local", text(identifier)
    namespace = source_key + ":" if kind == "local" else ""
    return {"key": scope + ":" + kind + ":" + namespace + value,
            "name": text(parameter.Definition.Name), "scope": scope, "kind": kind,
            "value": value, "document_key": source_key if kind == "local" else None}


def parameter_catalog(candidates):
    catalog = {}
    seen_types = set()
    for candidate in candidates:
        element, document = candidate["element"], candidate["document"]
        scoped = [("instance", element)]
        type_id = eid(element.GetTypeId())
        type_key = (candidate["source"]["key"], type_id)
        if type_id >= 0 and type_key not in seen_types:
            seen_types.add(type_key)
            scoped.append(("type", document.GetElement(element.GetTypeId())))
        for scope, target in scoped:
            if target is None:
                continue
            for parameter in target.Parameters:
                spec = parameter_descriptor(parameter, scope, candidate["source"]["key"])
                catalog[spec["key"]] = spec
    return sorted(catalog.values(), key=lambda s: (s["name"].lower(), s["scope"], s["key"]))


def parameter_value(candidate, spec):
    element, document = candidate["element"], candidate["document"]
    target = document.GetElement(element.GetTypeId()) if spec["scope"] == "type" else element
    row = {"selection_key": spec["key"], "name": spec["name"], "scope": spec["scope"], "status": "missing"}
    if target is None:
        return row
    if spec["kind"] == "local" and spec["document_key"] != candidate["source"]["key"]:
        row["status"] = "not_applicable_to_source"
        return row
    if spec["kind"] == "guid":
        parameter = get_param(target, Guid(spec["value"]))
    elif spec["kind"] in ("local", "builtin"):
        parameter = get_param(target, DB.ElementId(Int64(int(spec["value"]))))
    else:
        matches = list(target.GetParameters(spec["value"]))
        if len(matches) > 1:
            row["status"] = "ambiguous_name"
            return row
        parameter = matches[0] if matches else None
    if parameter is None:
        return row
    row["status"] = "value" if parameter.HasValue else "unset"
    row["storage_type"] = text(parameter.StorageType)
    row["data_type_id"] = text(parameter.Definition.GetDataType().TypeId)
    row["display_value"] = text(parameter.AsValueString())
    if not parameter.HasValue:
        row["value"] = None
    elif parameter.StorageType == DB.StorageType.String:
        row["value"] = text(parameter.AsString())
    elif parameter.StorageType == DB.StorageType.Integer:
        row["value"] = int(parameter.AsInteger())
    elif parameter.StorageType == DB.StorageType.Double:
        raw = float(parameter.AsDouble())
        row["raw_internal_value"] = raw
        row["value"] = raw
        row["value_unit"] = "revit_internal_for_spec"
        try:
            unit = parameter.GetUnitTypeId()
            if DB.UnitUtils.IsUnit(unit):
                row["value"] = float(DB.UnitUtils.ConvertFromInternalUnits(raw, unit))
                row["value_unit"] = text(unit.TypeId)
        except Exception:
            row["unit_conversion"] = "not_available_for_this_spec"
    elif parameter.StorageType == DB.StorageType.ElementId:
        ref_id = parameter.AsElementId()
        ref = document.GetElement(ref_id) if eid(ref_id) >= 0 else None
        row["value"] = {"element_id": eid(ref_id), "source_key": candidate["source"]["key"],
                        "unique_id": text(ref.UniqueId) if ref else None,
                        "name": name_of(ref) if ref else None}
    else:
        row["value"] = None
        row["status"] = "unsupported_storage"
    return row


def connector_records(candidate, issues):
    element = candidate["element"]
    manager = getattr(element, "ConnectorManager", None)
    mep = getattr(element, "MEPModel", None)
    if manager is None and mep is not None:
        manager = mep.ConnectorManager
    if manager is None:
        return []
    output = []
    for connector in manager.Connectors:
        row = {"key": port_key(candidate["key"], connector.Id), "owner_key": candidate["key"],
               "id": int(connector.Id), "connector_type": text(connector.ConnectorType),
               "domain": text(connector.Domain), "references": [], "unavailable_fields": []}
        transform = candidate["transform"]
        fields = {"origin_mm": lambda: xyz(transform.OfPoint(connector.Origin), FEET_TO_MM),
                  "axis_x": lambda: xyz(transform.OfVector(connector.CoordinateSystem.BasisX).Normalize()),
                  "axis_y": lambda: xyz(transform.OfVector(connector.CoordinateSystem.BasisY).Normalize()),
                  "axis_z": lambda: xyz(transform.OfVector(connector.CoordinateSystem.BasisZ).Normalize()),
                  "shape": lambda: text(connector.Shape), "direction": lambda: text(connector.Direction),
                  "is_connected": lambda: bool(connector.IsConnected),
                  "description": lambda: text(connector.Description)}
        for key, getter in fields.items():
            try:
                row[key] = getter()
            except Exception:
                row[key] = None
                row["unavailable_fields"].append(key)
        row["source_transform_mirrored"] = bool(transform.HasReflection)
        row["dimensions_mm"] = {}
        dimension_names = ["Radius"] if row.get("shape") == "Round" else ["Width", "Height"]
        for field in dimension_names:
            try:
                row["dimensions_mm"][field.lower()] = float(getattr(connector, field)) * FEET_TO_MM * abs(transform.Scale)
            except Exception:
                row["unavailable_fields"].append(field.lower())
        domain_system = {"DomainPiping": "PipeSystemType", "DomainHvac": "DuctSystemType", "DomainElectrical": "ElectricalSystemType"}
        try:
            system = connector.MEPSystem
            row["system"] = {"id": eid(system.Id), "unique_id": text(system.UniqueId), "name": name_of(system)} if system else None
        except Exception:
            row["system"] = None
        if row["domain"] in domain_system:
            try:
                row["system_type"] = text(getattr(connector, domain_system[row["domain"]]))
            except Exception:
                row["system_type"] = None
        try:
            for other in connector.AllRefs:
                owner = other.Owner
                peer = element_key(candidate["source"]["key"], candidate["link_path"], text(owner.UniqueId))
                relation = "logical" if "Logical" in (row["connector_type"], text(other.ConnectorType)) else "reference"
                if relation != "logical":
                    try:
                        if connector.IsConnectedTo(other):
                            relation = "physical"
                    except Exception:
                        pass
                row["references"].append({"element_key": peer, "connector_key": port_key(peer, other.Id),
                                          "connector_id": int(other.Id), "owner_unique_id": text(owner.UniqueId),
                                          "relation": relation})
        except Exception as exc:
            issue(issues, "connector_references_failed", text(exc), candidate["key"], "error")
        row["references"].sort(key=lambda r: (r["connector_key"], r["relation"]))
        output.append(row)
    return sorted(output, key=lambda r: r["id"])


def element_record(candidate, selectors, issues):
    element = candidate["element"]
    type_element = candidate["document"].GetElement(element.GetTypeId())
    record = {"key": candidate["key"], "source_key": candidate["source"]["key"],
              "element_id": eid(element.Id), "unique_id": text(element.UniqueId),
              "link_path": candidate["link_path"], "name": name_of(element),
              "revit_class": text(element.GetType().FullName),
              "category": {"id": eid(element.Category.Id), "name": text(element.Category.Name)},
              "type": {"id": eid(type_element.Id), "unique_id": text(type_element.UniqueId), "name": name_of(type_element)} if type_element else None,
              "source_to_host_mm": matrix(candidate["transform"]),
              "parameters": [], "connectors": []}
    for spec in selectors:
        try:
            row = parameter_value(candidate, spec)
        except Exception as exc:
            row = {"selection_key": spec["key"], "status": "error", "error": text(exc)}
            issue(issues, "parameter_read_failed", text(exc), candidate["key"], "error")
        if row["status"] == "ambiguous_name":
            issue(issues, "ambiguous_parameter", spec["name"], candidate["key"], "error")
        record["parameters"].append(row)
    try:
        record["connectors"] = connector_records(candidate, issues)
    except Exception as exc:
        issue(issues, "connectors_failed", text(exc), candidate["key"], "error")
    return record
