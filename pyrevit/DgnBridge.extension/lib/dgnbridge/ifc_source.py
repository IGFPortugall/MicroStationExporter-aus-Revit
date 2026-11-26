"""Small native IFC test from the active view; temporary solid proxies are rolled back."""

import os
import uuid
from System import Int64
from System.Collections.Generic import List
from pyrevit.api import DB
from .core import FEET_TO_MM, text
from .revit_source import collect_candidates, element_record, xyz, box_corners, eid
from .exporter import prepare
from .package import write_json


def exact_solids(candidate):
    options = DB.Options()
    options.DetailLevel = candidate["detail"]
    options.IncludeNonVisibleObjects = False
    bodies = []
    def walk(geometry, transform, depth=0):
        if depth > 32:
            raise ValueError("Geometry recursion limit")
        for item in geometry:
            if isinstance(item, DB.GeometryInstance):
                walk(item.GetSymbolGeometry(), transform.Multiply(item.Transform), depth + 1)
            elif isinstance(item, DB.Solid) and item.Faces.Size and item.Volume > 1e-12:
                if transform.HasReflection:
                    raise ValueError("Mirrored solid placement requires a separate transfer test")
                if not DB.SolidUtils.ComputeIsTopologicallyClosed(item):
                    raise ValueError("Open source solid")
                body = DB.SolidUtils.CreateTransformed(item, transform)
                bodies.append(body)
                if len(bodies) > 32:
                    raise ValueError("More than 32 solids in one test element")
    try:
        geometry = candidate["element"].get_Geometry(options)
        if geometry:
            walk(geometry, candidate["transform"])
    finally:
        options.Dispose()
    if not bodies:
        raise ValueError("No closed Revit solids")
    points = [xyz(p, FEET_TO_MM) for body in bodies for p in box_corners(body.GetBoundingBox())]
    summary = dict(solid_count=len(bodies), volume_m3=sum(b.Volume for b in bodies) * 0.3048 ** 3,
                   bounds_mm=[[min(p[i] for p in points) for i in range(3)], [max(p[i] for p in points) for i in range(3)]],
                   face_types=sorted(set(text(f.GetType().Name) for b in bodies for f in b.Faces)))
    return bodies, summary


def collect_test(document, view, limit=8):
    if view.Id != document.ActiveView.Id:
        raise ValueError("The IFC test uses the currently open view only")
    candidates, manifest = collect_candidates(document, view, max_elements=10000)
    if any(i["severity"] == "error" for i in manifest["issues"]):
        raise ValueError("View collection has errors; inspect links before the IFC test")
    priorities = [-2008044, -2008049, -2008055, -2001140, -2008000, -2008010, -2000011, -2000032]
    selected = []
    rejected = []
    used = set()
    bodies = {}
    summaries = {}
    def accept(candidate):
        if candidate["key"] in used:
            return False
        used.add(candidate["key"])
        try:
            solids, summary = exact_solids(candidate)
            selected.append(candidate)
            bodies[candidate["key"]] = solids
            summaries[candidate["key"]] = summary
            return True
        except Exception as exc:
            rejected.append(dict(key=candidate["key"], reason=text(exc)))
            return False
    ordered = sorted(candidates, key=lambda c: eid(c["element"].Id))
    by_key = dict((c["key"], c) for c in ordered)
    pipes = [c for c in ordered if not c["link_path"] and eid(c["element"].Category.Id) == -2008044]
    for candidate in pipes[:30]:
        record = element_record(candidate, [], [])
        peers = [by_key.get(ref["element_key"]) for port in record["connectors"] for ref in port["references"] if ref["relation"] == "physical"]
        peers = [p for p in peers if p and eid(p["element"].Category.Id) == -2008049]
        if peers and accept(candidate):
            accept(peers[0])
            break
    for linked in (True, False):
        for category in priorities:
            if len(selected) >= limit:
                break
            if any(bool(c["link_path"]) == linked and eid(c["element"].Category.Id) == category for c in selected):
                continue
            matching = [c for c in ordered if bool(c["link_path"]) == linked and eid(c["element"].Category.Id) == category]
            for candidate in matching[:10]:
                if accept(candidate):
                    break
    if not selected:
        for candidate in ordered[:30]:
            if accept(candidate):
                break
    if not selected:
        raise ValueError("No suitable closed solids in the current view")
    manifest["ifc_test"] = dict(selection="bounded sample from active view", visible_candidate_count=len(candidates),
                                selected_keys=[c["key"] for c in selected], rejected=rejected,
                                geometry_route="exact Revit solids -> temporary DirectShape -> native IFC4DTV",
                                source_solids=summaries)
    return selected, manifest, bodies


def create_proxies(document, selected, bodies):
    mapping = []
    for candidate in selected:
        key = candidate["key"]
        proxy = DB.DirectShape.CreateElement(document, DB.ElementId(DB.BuiltInCategory.OST_GenericModel))
        proxy.ApplicationId = "DgnBridge.IFCTest"
        proxy.ApplicationDataId = key
        proxy.Name = "DGNTEST_" + key
        proxy.SetShape(List[DB.GeometryObject](bodies[key]))
        mapping.append(dict(key=key, proxy_id=eid(proxy.Id), proxy_name=text(proxy.Name),
                            export_guid_hex=text(DB.ExportUtils.GetExportId(document, proxy.Id).ToString("N"))))
    return mapping


def native_ifc_test(document, view, selectors, parent, collected=None, progress=None):
    selected, manifest, bodies = collected if collected is not None else collect_test(document, view)
    if view.Id != document.ActiveView.Id:
        raise ValueError("Active view changed; restart the IFC test")
    work = os.path.join(parent, "ifctest_" + uuid.uuid4().hex[:12])
    os.makedirs(work)
    package = prepare(document, view, selectors, work, include_geometry=True, collected=(selected, manifest),
                      progress=progress, max_total_triangles=100000)
    raw_file = os.path.join(work, "source.ifc")
    transaction = DB.Transaction(document, "DGN Bridge temporary IFC test")
    options = DB.IFCExportOptions()
    rollback_ok = False
    try:
        transaction.Start()
        mapping = create_proxies(document, selected, bodies)
        view_type = next(v for v in DB.FilteredElementCollector(document).OfClass(DB.ViewFamilyType) if v.ViewFamily == DB.ViewFamily.ThreeDimensional)
        temporary_view = DB.View3D.CreateIsometric(document, view_type.Id)
        document.Regenerate()
        ids = List[DB.ElementId]([DB.ElementId(Int64(m["proxy_id"])) for m in mapping])
        temporary_view.IsolateElementsTemporary(ids)
        temporary_view.ConvertTemporaryHideIsolateToPermanent()
        document.Regenerate()
        options.FileVersion = DB.IFCVersion.IFC4DTV
        options.FilterViewId = temporary_view.Id
        options.WallAndColumnSplitting = False
        options.ExportBaseQuantities = True
        for name, value in (("ElementsForExport", ";".join(str(m["proxy_id"]) for m in mapping)),
                            ("SitePlacement", "Internal"), ("ExportInternalRevitPropertySets", "false"),
                            ("ExportIFCCommonPropertySets", "true"), ("StoreIFCGUID", "false"),
                            ("ExportLinkedFiles", "DontExport"), ("UseActiveViewGeometry", "false"),
                            ("ExportRoomsInView", "false"), ("ExportAnnotations", "false")):
            options.AddOption(name, value)
        if not document.Export(work, "source", options) or not os.path.isfile(raw_file):
            raise RuntimeError("Revit IFC export did not create the test file")
    finally:
        if transaction.GetStatus() == DB.TransactionStatus.Started:
            rollback_ok = transaction.RollBack() == DB.TransactionStatus.RolledBack
        options.Dispose()
        transaction.Dispose()
        if not rollback_ok:
            raise RuntimeError("Temporary IFC transaction rollback could not be confirmed")
    mapping_file = os.path.join(work, "mapping.json")
    write_json(mapping_file, dict(schema="dgnbridge.ifc-map.0.1", route="temporary_solid_proxies",
                                  source_package=os.path.relpath(package["path"], work), elements=mapping,
                                  source_solids=manifest["ifc_test"]["source_solids"],
                                  view_id=eid(view.Id), model_rollback_confirmed=rollback_ok))
    return dict(work=work, package=package["path"], ifc=raw_file, mapping=mapping_file)
