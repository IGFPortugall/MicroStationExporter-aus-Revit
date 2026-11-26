"""CPython worker: checked DGN V8 cells, faceted geometry, tags and port metadata."""

import hashlib
import json
import math
import os
from pathlib import Path
import re
import time
import uuid

from .package import read_json, safe_path, validate_package
from .geometry_policy import MAX_TOTAL_TRIANGLES, check_triangle_count

CADKIT_VERSION = "0.5.4"
MAX_TRIANGLES = MAX_TOTAL_TRIANGLES
MAX_ELEMENTS = 5000
TOLERANCE_MM = 0.00001


def packed(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def point(values):
    if len(values) != 3 or any(not math.isfinite(float(v)) for v in values):
        raise ValueError("Invalid 3D coordinate")
    return dict(zip(("x", "y", "z"), values))


def attribute(name, value, group="DgnBridge"):
    return dict(tag=name, value=str(value), set=group, position=None, invisible=True)


def payload_attributes(value):
    data = packed(value)
    chunks = [data[i:i + 1000] for i in range(0, len(data), 1000)]
    return [attribute("JsonChunks", len(chunks)), attribute("JsonSha256", sha(data.encode("ascii")))] + [
        attribute("Json_{:05d}".format(i), chunk) for i, chunk in enumerate(chunks)]


def read_payload(entity):
    tags = {(a["set"], a["tag"]): a["value"] for a in entity["attributes"]}
    count = int(tags[("DgnBridge", "JsonChunks")])
    data = "".join(tags[("DgnBridge", "Json_{:05d}".format(i))] for i in range(count))
    if sha(data.encode("ascii")) != tags[("DgnBridge", "JsonSha256")]:
        raise ValueError("Embedded JSON checksum mismatch")
    return json.loads(data)


def entity(kind, layer, attributes=None, rgb=None, visible=True):
    rgb = rgb or [170, 170, 170]
    return dict(id=None, layer=layer, color=dict(type="rgb", r=rgb[0], g=rgb[1], b=rgb[2]),
                linetype=None, lineweight=dict(type="default"), visible=visible, kind=kind,
                attributes=attributes or [], props={})


def cell(name, origin, children, layer, attributes, visible=True):
    """cadkit 0.5.4 writes world-space cells with a zero insertion origin."""
    return entity(dict(type="group", group_kind="cell", name=name, origin=point([0., 0., 0.]), children=children),
                  layer, attributes, visible=visible)


def polyline(points, layer):
    return entity(dict(type="polyline", vertices=[dict(position=point(p), bulge=0.0, start_width=0.0, end_width=0.0)
                                                  for p in points], closed=False, normal=point([0., 0., 1.])), layer)


def anchor(geometry, record):
    for mesh in geometry.get("meshes", []):
        if mesh.get("vertices_mm"):
            return mesh["vertices_mm"][0]
    if geometry.get("location_point_mm"):
        return geometry["location_point_mm"]
    for curve in geometry.get("curves", []) + [geometry.get("location_curve", {})]:
        if curve.get("points_mm"):
            return curve["points_mm"][0]
    for port in record.get("connectors", []):
        if port.get("origin_mm"):
            return port["origin_mm"]
    return [0., 0., 0.]


def parameter_tag(parameter):
    readable = re.sub(r"[^a-zA-Z0-9_]", "_", parameter.get("name", "Parameter"))[:24]
    digest = sha(parameter["selection_key"].encode("utf-8"))[:12]
    return "{}_{}_{}".format(parameter["scope"], readable, digest)


def nondegenerate(vertices, indices):
    a, b, c = [vertices[i] for i in indices]
    u, v = [b[i] - a[i] for i in range(3)], [c[i] - a[i] for i in range(3)]
    cross = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
    return sum(x * x for x in cross) > 1e-12


def build_document(package):
    package = Path(package)
    errors = validate_package(str(package))
    if errors:
        raise ValueError("Invalid preparation package: " + "; ".join(errors[:10]))
    manifest = read_json(str(package / "manifest.json"))
    if any(i["severity"] == "error" for i in manifest.get("issues", [])):
        raise ValueError("Preparation contains errors; correct them before DGN export (report.json)")
    records = [json.loads(line) for line in (package / "elements.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    if not records or len(records) > MAX_ELEMENTS:
        raise ValueError("DGN prototype requires 1 to {} elements".format(MAX_ELEMENTS))
    edges = read_json(str(package / "connections.json"))
    entities = []
    triangles = 0
    source_triangles = 0
    degenerate_by_element = {}
    empty_keys = []
    ports_without_position = []
    for record in records:
        if not record.get("geometry_file"):
            raise ValueError("DGN requires preparation with geometry: " + record["key"])
        geometry = read_json(safe_path(str(package), record["geometry_file"]))
        category = record.get("category") or {}
        layer = "RVT_{}".format(category.get("id", "other")).replace("-", "N")
        children = []
        for mesh in geometry.get("meshes", []):
            source_triangles += len(mesh["triangles"])
            check_triangle_count(source_triangles, MAX_TRIANGLES)
            faces = [f for f in mesh["triangles"] if nondegenerate(mesh["vertices_mm"], f)]
            triangles += len(faces)
            if len(faces) != len(mesh["triangles"]):
                degenerate_by_element[record["key"]] = degenerate_by_element.get(record["key"], 0) + len(mesh["triangles"]) - len(faces)
            if faces:
                material = mesh.get("material") or {}
                children.append(entity(dict(type="mesh", vertices=[point(p) for p in mesh["vertices_mm"]],
                                            faces=faces), layer, rgb=material.get("rgb")))
        for curve in geometry.get("curves", []):
            if len(curve.get("points_mm", [])) >= 2:
                children.append(polyline(curve["points_mm"], layer))
        for p in geometry.get("points_mm", []):
            children.append(entity(dict(type="point", position=point(p)), layer))
        origin = anchor(geometry, record)
        if not children:
            empty_keys.append(record["key"])
            children = [entity(dict(type="point", position=point(origin)), "RVT_Metadata", visible=False)]
        stored = dict(record)
        stored["geometry_summary"] = {k: v for k, v in geometry.items() if k != "meshes"}
        stored["materials"] = [m.get("material") for m in geometry.get("meshes", [])]
        attrs = [attribute("Kind", "RevitElement"), attribute("Key", record["key"]),
                 attribute("Name", record.get("name", "")[:200]), attribute("Category", category.get("name", "")[:200]),
                 attribute("Geometry", "faceted_not_solid" if record["key"] not in empty_keys else "metadata_only"),
                 attribute("Source", record.get("source_key", "")), attribute("RevitId", record.get("element_id", ""))]
        for param in record["parameters"]:
            value = param.get("display_value")
            if value is None:
                value = packed(param.get("value")) if param["status"] == "value" else "[{}]".format(param["status"])
            value = str(value)
            attrs.append(attribute(parameter_tag(param), value if len(value) <= 200 else value[:200] + " [full value in JSON]", "RevitParameters"))
        attrs += payload_attributes(stored)
        entities.append(cell("RVT_" + record["key"][:24], origin, children, layer, attrs,
                             visible=record["key"] not in empty_keys))
        for port in record["connectors"]:
            origin = port.get("origin_mm")
            if origin is None:
                ports_without_position.append(port["key"])
            port_origin = origin if origin is not None else anchor(geometry, record)
            marker = [entity(dict(type="point", position=point(port_origin)), "RVT_Connectors", rgb=[255, 0, 0], visible=origin is not None)]
            axis = port.get("axis_z")
            if origin is not None and axis is not None:
                end = [origin[i] + 50.0 * axis[i] for i in range(3)]
                marker.append(entity(dict(type="line", start=point(origin), end=point(end)), "RVT_Connectors", rgb=[255, 0, 0]))
            attrs = [attribute("Kind", "ConnectorData"), attribute("Key", port["key"]),
                     attribute("OwnerKey", port["owner_key"]), attribute("NativeConnector", "false")]
            attrs += payload_attributes(port)
            entities.append(cell("PORT_" + sha(port["key"].encode("utf-8"))[:24], port_origin, marker,
                                 "RVT_Connectors", attrs, visible=origin is not None))
    metadata = dict(schema="dgnbridge.dgn.0.2", native_solids=False, native_connectors=False,
                    manifest=manifest, connections=edges)
    origin = entities[0]["kind"]["origin"]
    entities.append(cell("DGN_Bridge_Metadata", [origin[k] for k in ("x", "y", "z")],
                         [entity(dict(type="point", position=origin), "RVT_Metadata", visible=False)], "RVT_Metadata",
                         [attribute("Kind", "ExportMetadata"), attribute("Key", "export")] + payload_attributes(metadata), visible=False))
    doc = dict(schema_version=1, source=dict(format="unknown", version="DgnBridge 0.2"),
               units=dict(unit="millimeter", meters_per_unit=0.001), layers=[], linetypes=[], text_styles=[], blocks=[],
               models=[dict(name="Revit Export", id=None, kind="model", is_3d=True, entities=entities, props={})], props={}, warnings=[])
    details = dict(counts=dict(manifest["counts"], triangles=triangles, source_triangles=source_triangles,
                               removed_degenerate_triangles=source_triangles-triangles), metadata_only_elements=empty_keys,
                   degenerate_triangles_by_element=degenerate_by_element,
                   connectors_without_position=ports_without_position, preparation_issues=manifest.get("issues", []),
                   preparation_limits=manifest.get("limitations", []))
    return doc, details


def primitives(item):
    kind = item["kind"]
    name = kind["type"]
    if name == "group":
        for child in kind["children"]:
            yield from primitives(child)
    elif name == "mesh":
        for face in kind["faces"]:
            yield "closed", [kind["vertices"][i] for i in face]
    elif name == "polyline":
        yield "closed" if kind["closed"] else "open", [v["position"] for v in kind["vertices"]]
    elif name == "point":
        yield "point", [kind["position"]]
    elif name == "line":
        yield "line", [kind["start"], kind["end"]]
    else:
        raise ValueError("Unexpected geometry: " + name)


def verify_roundtrip(source, encoded):
    import cadkit
    from itertools import zip_longest
    readback = cadkit.read(encoded)
    if readback.format != "dgn_v8" or readback.warnings:
        raise ValueError("DGN reader warnings: " + repr(readback.warnings))
    converted = readback.convert_units("mm").to_dict()
    if len(converted["models"]) != 1 or not converted["models"][0]["is_3d"]:
        raise ValueError("Expected exactly one 3D model")
    actual = converted["models"][0]["entities"]
    expected = source["models"][0]["entities"]
    if len(actual) != len(expected):
        raise ValueError("Top-level cell count mismatch")
    mapping = {}
    maximum_error = 0.0
    vertex_count = 0
    for before, after in zip(expected, actual):
        if after["kind"]["type"] != "group" or after["kind"]["group_kind"] != "cell":
            raise ValueError("Expected cell")
        if before["visible"] != after["visible"] or before["layer"] != after["layer"] or before["kind"]["name"] != after["kind"]["name"]:
            raise ValueError("Cell presentation changed")
        tags_before = {(a["set"], a["tag"]): a["value"] for a in before["attributes"]}
        tags_after = {(a["set"], a["tag"]): a["value"] for a in after["attributes"]}
        if tags_before != tags_after or read_payload(before) != read_payload(after):
            raise ValueError("Attribute/JSON payload mismatch")
        mapping[tags_before[("DgnBridge", "Key")]] = after["id"]
        for p, q in zip_longest(primitives(before), primitives(after)):
            if p is None or q is None or p[0] != q[0] or len(p[1]) != len(q[1]):
                raise ValueError("Geometry topology mismatch for {}: {} -> {}".format(before["kind"]["name"], (p[0],len(p[1])) if p else None, (q[0],len(q[1])) if q else None))
            for a, b in zip(p[1], q[1]):
                error = max(abs(a[axis] - b[axis]) for axis in ("x", "y", "z"))
                maximum_error = max(maximum_error, error)
                vertex_count += 1
                if error > TOLERANCE_MM:
                    raise ValueError("Geometry deviation exceeds {} mm".format(TOLERANCE_MM))
        if max(abs(before["kind"]["origin"][a] - after["kind"]["origin"][a]) for a in ("x", "y", "z")) > TOLERANCE_MM:
            raise ValueError("Cell origin changed: {} -> {} ({})".format(before["kind"]["origin"], after["kind"]["origin"], before["kind"]["name"]))
    return dict(cells=len(actual), checked_vertices=vertex_count, maximum_error_mm=maximum_error,
                tags=sum(len(e["attributes"]) for e in actual), all_embedded_json_equal=True, dgn_ids=mapping)


def verify_independent(encoded, expected_triangles, expected_tags, source):
    import ezdgn
    import olefile
    import io
    import struct
    with olefile.OleFileIO(io.BytesIO(encoded), raise_defects=olefile.DEFECT_INCORRECT) as compound:
        for stream in compound.listdir(streams=True, storages=False):
            compound.openstream(stream).read()
        if compound.parsing_issues:
            raise ValueError("CFB structure issues: " + repr(compound.parsing_issues))
    independent = ezdgn.read_v8(encoded)
    if len(independent.models) != 1 or independent.models[0].metadata.dimension != 3:
        raise ValueError("Independent reader: expected one 3D model")
    model = independent.models[0]
    shapes = [e for e in model.elements if e.raw.element_type == 6]
    tags = [e for e in model.elements if e.raw.element_type == 37]
    if len(shapes) != expected_triangles or len(tags) != expected_tags:
        raise ValueError("Independent reader: shape/tag counts differ")
    if model.metadata.master_unit != "m":
        raise ValueError("Independent check currently requires the bundled metre seed")
    expected_shapes = (p[1] for e in source["models"][0]["entities"] for p in primitives(e) if p[0] == "closed")
    maximum_error = 0.0
    for shape, expected in zip(shapes, expected_shapes):
        positions = [v.master for v in shape.data.vertices]
        if len(positions) == 4 and positions[0] == positions[-1]:
            positions.pop()
        if len(positions) != 3:
            raise ValueError("Independent reader: expected triangle shape")
        for observed, wanted in zip(positions, expected):
            error = max(abs(observed[i] * 1000.0 - wanted[axis]) for i, axis in enumerate(("x", "y", "z")))
            maximum_error = max(maximum_error, error)
            if error > TOLERANCE_MM:
                raise ValueError("Independent reader: triangle coordinate mismatch")
    ids = {e.raw.element_id for e in model.elements}
    if len(ids) != len(model.elements):
        raise ValueError("Independent reader: duplicate element ids")
    owners = []
    for tag in tags:
        dependencies = [l.raw_bytes for l in tag.linkages if len(l.raw_bytes) >= 28 and
                        struct.unpack_from("<H", l.raw_bytes, 2)[0] == 0x56D0 and
                        struct.unpack_from("<H", l.raw_bytes, 4)[0] == 0x2710]
        if len(dependencies) != 1 or dependencies[0][9] != 9:
            raise ValueError("Independent reader: unexpected tag owner linkage")
        owner = struct.unpack_from("<Q", dependencies[0], 20)[0]
        if owner not in ids:
            raise ValueError("Independent reader: dangling tag owner")
        owners.append(owner)
    return dict(reader="ezdgn", version=ezdgn.__version__, model_dimension=3, triangle_shapes=len(shapes),
                tag_records=len(tags), checked_tag_owners=len(owners), graphic_records=len(model.elements),
                maximum_triangle_error_mm=maximum_error,
                cfb_check="olefile: all streams readable, no parsing issues")


def export_dgn(package, output, seed_path):
    import cadkit
    if cadkit.__version__ != CADKIT_VERSION:
        raise ValueError("Expected pycadkit==" + CADKIT_VERSION)
    output = Path(output).resolve()
    report_path = Path(str(output) + ".report.json")
    if output.suffix.lower() != ".dgn" or not output.parent.is_dir():
        raise ValueError("Choose a .dgn file in an existing folder")
    if output.exists() or report_path.exists():
        raise ValueError("Output already exists; choose a new filename")
    started = time.monotonic()
    doc, details = build_document(package)
    seed_data = Path(seed_path).read_bytes()
    seed = cadkit.V8Seed(seed_data)
    if not seed.is_3d or seed.is_nonempty or seed.has_raster_template:
        raise ValueError("An empty 3D seed without raster references is required")
    prepared = seed.prepare_document(cadkit.Document.from_json(packed(doc)))
    if prepared.warnings:
        raise ValueError("Preparation warnings: " + repr(prepared.warnings))
    encoded = prepared.to_dgn(seed)
    roundtrip = verify_roundtrip(doc, encoded)
    independent = verify_independent(encoded, details["counts"]["triangles"], roundtrip["tags"], doc)
    report = dict(schema="dgnbridge.export.0.2", status="prototype_written_and_read_back", dgn_created=True,
                  native_solids_created=False, native_connectors_created=False, microstation_acceptance="not_tested",
                  writer="pycadkit", writer_version=CADKIT_VERSION, output_file=output.name,
                  bytes=len(encoded), sha256=sha(encoded), seed_sha256=sha(seed_data), output_units=seed.units,
                  elapsed_seconds=round(time.monotonic() - started, 3), roundtrip=roundtrip,
                  independent_check=independent, **details)
    report["limitations"] = ["Faceted shapes in cells, not native solids or BRep", "DGN tags, not Item Types",
                             "Connector markers and complete port/graph metadata, not native application connectors",
                             "Material colours mapped to seed palette; transparency and render materials not reproduced",
                             "Cell insertion origins are zero; actual connector positions are in geometry and JSON tags",
                             "Revit view selection, link and section-box limitations from preparation still apply",
                             "MicroStation opening, rendering and save/reopen acceptance still required"]
    token = uuid.uuid4().hex
    temporary = Path(str(output) + "." + token + ".partial")
    temporary_report = Path(str(report_path) + "." + token + ".partial")
    report_published = False
    try:
        with temporary.open("xb") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        with temporary_report.open("x", encoding="utf-8") as handle:
            json.dump(report, handle, ensure_ascii=False, indent=2, allow_nan=False)
        if output.exists() or report_path.exists():
            raise ValueError("Output appeared while exporting; nothing overwritten")
        os.rename(temporary_report, report_path)
        report_published = True
        os.rename(temporary, output)
    except Exception:
        if report_published and not output.exists():
            report_path.unlink()
        raise
    finally:
        temporary.unlink(missing_ok=True)
        temporary_report.unlink(missing_ok=True)
    return report
