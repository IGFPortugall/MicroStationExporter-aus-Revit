"""Pure Python identity, coordinate and connection rules; also tested without Revit."""

import hashlib
import math

SCHEMA_VERSION = "0.1.0"
FEET_TO_MM = 304.8

try:
    text_type = unicode
except NameError:
    text_type = str


def text(value):
    if value is None:
        return None
    if isinstance(value, bytes) and not isinstance(value, text_type):
        try:
            return value.decode("utf-8")
        except UnicodeDecodeError:
            return value.decode("cp1252")
    return text_type(value)


def digest(value):
    return hashlib.sha256(text(value).encode("utf-8")).hexdigest()


def element_key(document_key, link_path, unique_id):
    import json
    return digest(json.dumps([document_key, list(link_path), unique_id], ensure_ascii=True))


def port_key(owner_key, connector_id):
    return owner_key + ":" + text(connector_id)


def matrix_point(matrix, point):
    return [sum(matrix[row][col] * point[col] for col in range(3)) + matrix[row][3]
            for row in range(3)]


def matrix_vector(matrix, vector):
    return [sum(matrix[row][col] * vector[col] for col in range(3)) for row in range(3)]


def determinant(matrix):
    a, b, c = matrix[0][:3], matrix[1][:3], matrix[2][:3]
    return (a[0] * (b[1] * c[2] - b[2] * c[1])
            - a[1] * (b[0] * c[2] - b[2] * c[0])
            + a[2] * (b[0] * c[1] - b[1] * c[0]))


def normalize(vector):
    length = math.sqrt(sum(v * v for v in vector))
    if length < 1e-12:
        raise ValueError("Zero direction vector")
    return [v / length for v in vector]


def oriented_triangle(indices, mirrored):
    return [indices[0], indices[2], indices[1]] if mirrored else list(indices)


def aabb_intersects(points, minimum, maximum, tolerance=1e-8):
    return all(max(p[i] for p in points) >= minimum[i] - tolerance and
               min(p[i] for p in points) <= maximum[i] + tolerance for i in range(3))


def connection_graph(records):
    """Keep API connections only, distinguish omitted peers, never infer by proximity."""
    elements = set(r["key"] for r in records)
    ports = dict((c["key"], c) for r in records for c in r["connectors"])
    edges = {}
    for source_key in sorted(ports):
        source = ports[source_key]
        for ref in source["references"]:
            target_key = ref["connector_key"]
            if target_key == source_key:
                continue
            if target_key in ports:
                state = "in_package"
            elif ref["element_key"] in elements:
                state = "connector_unavailable"
            else:
                state = "outside_export_scope"
            ref["target_state"] = state
            pair = tuple(sorted([source_key, target_key]))
            identity = pair + (ref["relation"],)
            if identity not in edges:
                edges[identity] = {"a": pair[0], "b": pair[1],
                                   "relation": ref["relation"],
                                   "target_state": state, "observed_from": []}
            if source_key not in edges[identity]["observed_from"]:
                edges[identity]["observed_from"].append(source_key)
    return [edges[k] for k in sorted(edges)]


def validate_selectors(selectors):
    keys = set()
    for spec in selectors:
        if spec["key"] in keys:
            raise ValueError("Duplicate parameter selection: " + spec["key"])
        keys.add(spec["key"])
        if spec["scope"] not in ("instance", "type"):
            raise ValueError("Invalid parameter scope")
        if spec["kind"] not in ("builtin", "guid", "local", "name"):
            raise ValueError("Invalid parameter selector")
        if spec["kind"] == "local" and not spec.get("document_key"):
            raise ValueError("Local parameter IDs require a source document key")
    return selectors
