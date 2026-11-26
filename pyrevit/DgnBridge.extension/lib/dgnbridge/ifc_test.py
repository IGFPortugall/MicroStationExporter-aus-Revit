"""CPython: preserve Revit metadata in IFC, verify BRep solids, probe cadkit without mesh fallback."""

import io
import json
import math
from pathlib import Path
import time

from .package import read_json, validate_package, file_digest
from .cadkit_export import packed, sha
from .ifc_attributes import attach_parameters, verify_parameters, port_frame


def attach_json(file, product, name, value):
    import ifcopenshell
    prop = file.create_entity("IfcPropertySingleValue", Name="Json", NominalValue=file.create_entity("IfcText", packed(value)))
    pset = file.create_entity("IfcPropertySet", GlobalId=ifcopenshell.guid.new(), Name=name, HasProperties=[prop])
    file.create_entity("IfcRelDefinesByProperties", GlobalId=ifcopenshell.guid.new(), RelatedObjects=[product], RelatingPropertyDefinition=pset)


def get_json(product, name):
    import ifcopenshell.util.element
    value = ifcopenshell.util.element.get_psets(product, psets_only=True)[name]["Json"]
    return json.loads(value)


def match_products(file, mapping):
    import ifcopenshell
    represented = [p for p in file.by_type("IfcProduct") if p.Representation]
    if len(represented) > 200:
        raise ValueError("IFC contains more than 200 represented products; sample filter did not work")
    found = {}
    for row in mapping["elements"]:
        guid = row.get("ifc_guid") or ifcopenshell.guid.compress(row["export_guid_hex"])
        candidates = [p for p in represented if p.GlobalId == guid]
        if not candidates:
            candidates = [p for p in represented if (row.get("proxy_id") is not None and str(getattr(p, "Tag", "")) == str(row["proxy_id"])) or
                          (row.get("proxy_name") and row["proxy_name"] in (p.Name or ""))]
        if len(candidates) != 1:
            raise ValueError("IFC owner mapping missing or ambiguous: " + row["key"])
        found[row["key"]] = candidates[0]
    if len({p.id() for p in found.values()}) != len(found):
        raise ValueError("Two source elements map to the same IFC product")
    unassigned = [p.GlobalId for p in represented if p.id() not in {p.id() for p in found.values()} and not p.is_a("IfcOpeningElement")]
    if unassigned:
        raise ValueError("Unexpected represented products outside the sample: " + repr(unassigned[:10]))
    return found


def preserve_metadata(file, products, records, manifest, edges):
    import ifcopenshell
    import ifcopenshell.util.unit
    scale = ifcopenshell.util.unit.calculate_unit_scale(file)
    ports = {}
    for record in records:
        product = products[record["key"]]
        attach_json(file, product, "DgnBridgeSource", record)
        attach_json(file, product, "DgnBridgeParameterMap", attach_parameters(file, product, record))
        for port in record["connectors"]:
            placement = None
            if port.get("origin_mm") is not None:
                origin = [float(v) * 0.001 / scale for v in port["origin_mm"]]
                frame = port_frame(port)
                x, z = frame["x"], frame["z"]
                axis = file.createIfcAxis2Placement3D(file.createIfcCartesianPoint(origin), file.createIfcDirection([float(v) for v in z]), file.createIfcDirection([float(v) for v in x]))
                placement = file.createIfcLocalPlacement(None, axis)
            direction = {"In": "SINK", "Out": "SOURCE", "Bidirectional": "SOURCEANDSINK"}.get(port.get("direction"), "NOTDEFINED")
            target = file.create_entity("IfcDistributionPort", GlobalId=ifcopenshell.guid.new(), Name=port["key"],
                                        ObjectPlacement=placement, FlowDirection=direction)
            file.create_entity("IfcRelNests", GlobalId=ifcopenshell.guid.new(), RelatingObject=product, RelatedObjects=[target])
            attach_json(file, target, "DgnBridgeConnector", port)
            ports[port["key"]] = target
    relations = []
    for edge in edges:
        if edge["relation"] == "physical" and edge["a"] in ports and edge["b"] in ports:
            relation = file.create_entity("IfcRelConnectsPorts", GlobalId=ifcopenshell.guid.new(), RelatingPort=ports[edge["a"]], RelatedPort=ports[edge["b"]])
            relations.append(dict(global_id=relation.GlobalId, a=edge["a"], b=edge["b"]))
    first = products[records[0]["key"]]
    attach_json(file, first, "DgnBridgeExport", dict(manifest=manifest, connections=edges))
    return {key: port.GlobalId for key, port in ports.items()}, relations


def verify_metadata(file, products_by_key, records, manifest, edges, port_ids, relations):
    import ifcopenshell.util.placement
    import ifcopenshell.util.unit
    scale = ifcopenshell.util.unit.calculate_unit_scale(file)
    if len(file.by_type("IfcDistributionPort")) != len(port_ids):
        raise ValueError("IFC connector count changed")
    if len(file.by_type("IfcRelConnectsPorts")) != len(relations):
        raise ValueError("IFC physical relation count changed")
    orientation = []
    for record in records:
        product = file.by_guid(products_by_key[record["key"]])
        if get_json(product, "DgnBridgeSource") != record:
            raise ValueError("IFC source metadata mismatch")
        if get_json(product, "DgnBridgeParameterMap") != verify_parameters(product, record):
            raise ValueError("IFC parameter property map mismatch")
        for source in record["connectors"]:
            port = file.by_guid(port_ids[source["key"]])
            if get_json(port, "DgnBridgeConnector") != source:
                raise ValueError("IFC port metadata mismatch")
            if len(port.Nests) != 1 or port.Nests[0].RelatingObject.GlobalId != product.GlobalId:
                raise ValueError("IFC port owner mismatch")
            if source.get("origin_mm") is not None:
                placement = ifcopenshell.util.placement.get_local_placement(port.ObjectPlacement)
                position = placement[:3, 3]
                if any(abs(position[i] * scale * 1000.0 - source["origin_mm"][i]) > 0.00001 for i in range(3)):
                    raise ValueError("IFC port coordinate mismatch")
                frame = port_frame(source)
                if any(abs(placement[i, j] - frame[axis][i]) > 1e-6 for j, axis in enumerate(("x", "y", "z")) for i in range(3)):
                    raise ValueError("IFC port orientation mismatch")
                orientation.append(dict(key=source["key"], source_frame_exact_in_ifc=frame["exact"], source_frame_mirrored=frame["mirrored"]))
    for expected in relations:
        relation = file.by_guid(expected["global_id"])
        if relation.RelatingPort.GlobalId != port_ids[expected["a"]] or relation.RelatedPort.GlobalId != port_ids[expected["b"]]:
            raise ValueError("IFC physical connection mismatch")
    metadata = get_json(file.by_guid(products_by_key[records[0]["key"]]), "DgnBridgeExport")
    if metadata != dict(manifest=manifest, connections=edges):
        raise ValueError("IFC export graph metadata mismatch")
    return dict(elements=len(records), parameter_values=sum(len(r["parameters"]) for r in records),
                connectors=len(port_ids), graph_edges=len(edges), native_ifc_physical_relations=len(relations),
                all_source_records_equal=True, all_connector_records_equal=True, graph_equal=True,
                individual_parameter_properties_equal=True, port_orientation_checked=len(orientation),
                port_frames=orientation, port_frames_exact_in_ifc=all(row["source_frame_exact_in_ifc"] for row in orientation))


def shape_metrics(data):
    from OCP.BRep import BRep_Builder, BRep_Tool
    from OCP.BRepTools import BRepTools
    from OCP.TopoDS import TopoDS_Shape, TopoDS
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopAbs import TopAbs_SOLID, TopAbs_SHELL, TopAbs_FACE
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    shape = TopoDS_Shape()
    BRepTools.Read_s(shape, io.BytesIO(data.encode("utf-8")), BRep_Builder())
    if shape.IsNull():
        raise ValueError("IFC did not produce an OpenCascade shape")
    volumes = []
    closed = []
    explorer = TopExp_Explorer(shape, TopAbs_SOLID)
    while explorer.More():
        solid = explorer.Current()
        props = GProp_GProps()
        BRepGProp.VolumeProperties_s(solid, props)
        volumes.append(props.Mass())
        shells = TopExp_Explorer(solid, TopAbs_SHELL)
        flags = []
        while shells.More():
            flags.append(bool(BRep_Tool.IsClosed_s(shells.Current())))
            shells.Next()
        closed.append(bool(flags) and all(flags))
        explorer.Next()
    surfaces = {}
    explorer = TopExp_Explorer(shape, TopAbs_FACE)
    while explorer.More():
        name = str(BRepAdaptor_Surface(TopoDS.Face(explorer.Current())).GetType()).split(".")[-1]
        surfaces[name] = surfaces.get(name, 0) + 1
        explorer.Next()
    loose = TopExp_Explorer(shape, TopAbs_FACE, TopAbs_SOLID)
    loose_faces = 0
    while loose.More():
        loose_faces += 1
        loose.Next()
    box = Bnd_Box()
    BRepBndLib.AddOptimal_s(shape, box, False, False)
    lower, upper = box.CornerMin(), box.CornerMax()
    bounds = [lower.X(), lower.Y(), lower.Z(), upper.X(), upper.Y(), upper.Z()]
    valid = bool(BRepCheck_Analyzer(shape).IsValid())
    return dict(valid=valid, solid_count=len(volumes), solid_volumes_m3=volumes, volume_m3=sum(volumes),
                all_solid_shells_closed=bool(closed) and all(closed), surface_types=surfaces,
                faces_outside_solids=loose_faces,
                bounds_mm=[[bounds[i] * 1000. for i in range(3)], [bounds[i+3] * 1000. for i in range(3)]],
                true_solids=valid and bool(volumes) and all(closed) and all(v > 0 for v in volumes) and not loose_faces)


def inspect_product(file, product, target):
    import ifcopenshell.geom
    settings = ifcopenshell.geom.settings()
    settings.set("iterator-output", ifcopenshell.ifcopenshell_wrapper.SERIALIZED)
    settings.set("use-world-coords", True)
    shape = ifcopenshell.geom.create_shape(settings, product, geometry_library="opencascade")
    data = shape.geometry.brep_data
    metrics = shape_metrics(data)
    baseline = dict(metrics)
    reoriented = False
    if not metrics["true_solids"]:
        raw_path = target.with_suffix(".raw.brep")
        raw_path.write_text(data, encoding="utf-8", newline="\n")
        settings.set("reorient-shells", True)
        retry = ifcopenshell.geom.create_shape(settings, product, geometry_library="opencascade")
        data = retry.geometry.brep_data
        metrics = shape_metrics(data)
        reoriented = True
        metrics["baseline_brep_file"] = raw_path.name
        metrics["baseline_brep_sha256"] = file_digest(str(raw_path))
    target.write_text(data, encoding="utf-8", newline="\n")
    metrics["baseline"] = baseline
    metrics["reorient_shells_used"] = reoriented
    metrics["geometry_settings"] = {"use-world-coords": True, "reorient-shells": reoriented,
                                    "precision": settings.get("precision"), "precision-factor": settings.get("precision-factor")}
    metrics["brep_file"] = target.name
    metrics["brep_sha256"] = file_digest(str(target))
    metrics["ifc_guid"] = product.GlobalId
    metrics["ifc_geometry_types"] = sorted(set(item.is_a() for item in file.traverse(product.Representation) if item.is_a("IfcGeometricRepresentationItem")))
    metrics["source_is_faceted"] = any(t in metrics["ifc_geometry_types"] for t in ("IfcTriangulatedFaceSet", "IfcPolygonalFaceSet", "IfcFacetedBrep"))
    return metrics, data


def probe_cadkit(brep, seed_path):
    import cadkit
    from .cadkit_export import entity
    base = dict(schema_version=1, source=dict(format="unknown", version="IFC BRep test"), units=dict(unit="meter", meters_per_unit=1.0),
                layers=[], linetypes=[], text_styles=[], blocks=[], models=[], props={}, warnings=[])
    attempts = []
    for kind in (dict(type="brep", data=brep), dict(type="unknown", type_name="opencascade_brep")):
        row = entity(kind, "IFC_Solid_Test")
        row["props"]["opencascade.brep"] = brep
        base["models"] = [dict(name="Solid Test", id=None, kind="model", is_3d=True, entities=[row], props={})]
        phase = "neutral_document"
        try:
            document = cadkit.Document.from_json(packed(base))
            phase = "dgn_writer"
            seed = cadkit.V8Seed(Path(seed_path).read_bytes())
            prepared = seed.prepare_document(document)
            encoded = prepared.to_dgn(seed)
            readback = cadkit.read(encoded)
            import ezdgn
            independent = ezdgn.read_v8(encoded)
            entity_count = sum(len(m["entities"]) for m in readback.to_dict()["models"])
            raw_count = sum(len(m.elements) for m in independent.models)
            outcome = "no_geometry_written" if entity_count == 0 and raw_count == 0 else "unexpected_acceptance_unvalidated"
            attempts.append(dict(input_type=kind["type"], phase=phase, outcome=outcome, bytes=len(encoded),
                                 readback_entities=entity_count, independent_model_records=raw_count,
                                 preparation_warnings=prepared.warnings, readback_warnings=readback.warnings))
        except Exception as exc:
            attempts.append(dict(input_type=kind["type"], phase=phase, outcome="rejected", exception=type(exc).__name__, message=str(exc)[:4000]))
    return dict(writer="pycadkit", version=cadkit.__version__, attempts=attempts,
                native_dgn_solids_created=False, mesh_fallback_used=False,
                conclusion="unsupported_brep" if all(a["outcome"] in ("rejected", "no_geometry_written") for a in attempts) else "requires_further_validation")


def run_ifc_test(package, source_ifc, mapping_file, output, seed_path):
    import ifcopenshell
    import OCP
    started = time.monotonic()
    errors = validate_package(str(package))
    if errors:
        raise ValueError("Invalid package: " + "; ".join(errors[:5]))
    output = Path(output)
    output.mkdir(exist_ok=False)
    try:
        package = Path(package)
        records = [json.loads(x) for x in (package / "elements.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
        if not 1 <= len(records) <= 12:
            raise ValueError("IFC study accepts 1 to 12 source elements")
        manifest = read_json(str(package / "manifest.json"))
        edges = read_json(str(package / "connections.json"))
        mapping = read_json(str(mapping_file))
        if len(mapping["elements"]) != len(records) or {r["key"] for r in records} != {r["key"] for r in mapping["elements"]}:
            raise ValueError("Mapping does not cover the source package exactly")
        file = ifcopenshell.open(str(source_ifc))
        products = match_products(file, mapping)
        product_ids = {key: p.GlobalId for key, p in products.items()}
        ports, relations = preserve_metadata(file, products, records, manifest, edges)
        enriched = output / "test_with_metadata.ifc"
        file.write(str(enriched))
        reopened = ifcopenshell.open(str(enriched))
        import ifcopenshell.validate
        schema_log = ifcopenshell.validate.json_logger()
        ifcopenshell.validate.validate(reopened, schema_log)
        schema_issues = [dict(level=s.get("level"), message=str(s.get("message", ""))) for s in schema_log.statements]
        if any(s["level"] == "error" for s in schema_issues):
            raise ValueError("Enriched IFC failed schema validation: " + repr(schema_issues[:3]))
        metadata = verify_metadata(reopened, product_ids, records, manifest, edges, ports, relations)
        results = []
        probe_data = None
        for record in records:
            key = record["key"]
            try:
                metrics, data = inspect_product(reopened, reopened.by_guid(product_ids[key]), output / (key + ".brep"))
                metrics["key"] = key
                metrics["element_id"] = record.get("element_id")
                metrics["name"] = record.get("name")
                metrics["category"] = record.get("category")
                metrics["linked"] = bool(record["link_path"])
                reference = mapping.get("source_solids", {}).get(key, {})
                metrics["source_reference"] = reference
                metrics["solid_count_matches"] = metrics["solid_count"] == reference["solid_count"] if "solid_count" in reference else None
                if reference.get("volume_m3") is not None:
                    delta = abs(metrics["volume_m3"] - reference["volume_m3"])
                    metrics["volume_error_m3"] = delta
                    metrics["volume_matches"] = delta <= max(1e-9, abs(reference["volume_m3"]) * 0.001)
                if reference.get("bounds_mm"):
                    expected, actual = reference["bounds_mm"], metrics["bounds_mm"]
                    metrics["within_source_bounds"] = all(actual[0][i] >= expected[0][i] - 0.5 and actual[1][i] <= expected[1][i] + 0.5 for i in range(3))
                source_curved = any(t != "PlanarFace" for t in reference.get("face_types", []))
                metrics["curved_surfaces_preserved"] = (any(t != "GeomAbs_Plane" for t in metrics["surface_types"]) if source_curved else None)
                metrics["geometry_passed"] = (metrics["true_solids"] and metrics.get("volume_matches", True)
                                              and metrics.get("within_source_bounds", True) and metrics["solid_count_matches"] is not False)
                if probe_data is None and metrics["true_solids"]:
                    probe_data = data
                results.append(metrics)
            except Exception as exc:
                results.append(dict(key=key, geometry_passed=False, error=str(exc)))
        dgn = probe_cadkit(probe_data, seed_path) if probe_data else dict(native_dgn_solids_created=False, conclusion="no_valid_ifc_solid")
        report = dict(schema="dgnbridge.ifc-study.0.1", source_route=mapping.get("route"),
                      ifcopenshell_version=ifcopenshell.version, opencascade_binding_version=OCP.__version__,
                      source_ifc_sha256=file_digest(str(source_ifc)), enriched_ifc_sha256=file_digest(str(enriched)),
                      metadata=metadata, geometry=results, geometry_passed=all(r["geometry_passed"] for r in results),
                      ifc_schema_issues=schema_issues, express_rules_checked=False,
                      dgn=dgn, native_connectors_created=False, microstation_acceptance="not_tested",
                      elapsed_seconds=round(time.monotonic() - started, 3),
                      tolerances=dict(relative_volume=0.001, absolute_volume_m3=1e-9, source_bounds_mm=0.5),
                      limitations=["Temporary solid proxies test geometry, not the original Revit IFC class mapping",
                                   "Source section box selects whole elements; geometry is not clipped",
                                   "IFC ports and preserved graph data are not Bentley-native connectors",
                                   "A valid faceted BRep can be a solid; curved surface preservation is reported separately",
                                   "No tessellation fallback is used for the DGN-solid proof",
                                   "Failed baseline shapes are retried with reorient-shells; raw BRep and metrics are retained; source IFC is not repaired or rewritten geometrically"])
        (output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
        return report
    except Exception as exc:
        (output / "failure.json").write_text(json.dumps(dict(message=str(exc)), ensure_ascii=True), encoding="utf-8")
        raise
