"""Explicit IFC properties for mapping, alongside the complete original JSON records."""

import hashlib
import json
import math
import re


def parameter_properties(record):
    groups = {}
    mapping = []
    for parameter in record["parameters"]:
        scope = "Instance" if parameter["scope"] == "instance" else "Type"
        pset = "DgnBridge_" + scope
        key = parameter["selection_key"]
        name = re.sub(r"[^\w -]", "_", parameter["name"], flags=re.UNICODE)[:80].strip() or "Parameter"
        name += "__" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]
        target = groups.setdefault(pset, {})
        if name + ".Status" in target:
            raise ValueError("Duplicate IFC parameter property identity")
        value = parameter.get("value")
        if isinstance(value, (dict, list)):
            value = json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError("IFC parameter value must be finite")
        target[name] = value
        target[name + ".Status"] = parameter["status"]
        if parameter.get("display_value") is not None:
            target[name + ".Display"] = str(parameter["display_value"])
        unit = parameter.get("value_unit") or ("revit_internal_for_spec" if parameter.get("storage_type") == "Double" else None)
        if unit:
            target[name + ".Unit"] = unit
        if parameter.get("data_type_id"):
            target[name + ".DataType"] = parameter["data_type_id"]
        mapping.append(dict(selection_key=key, name=parameter["name"], scope=parameter["scope"],
                            property_set=pset, property_name=name, value_convention="source_value_no_implicit_unit_conversion"))
    return groups, mapping


def attach_parameters(file, product, record):
    import ifcopenshell
    groups, mapping = parameter_properties(record)
    for name, values in groups.items():
        properties = []
        for key, value in sorted(values.items()):
            nominal = None
            if value is not None:
                kind = "IfcBoolean" if isinstance(value, bool) else "IfcInteger" if isinstance(value, int) else "IfcReal" if isinstance(value, float) else "IfcText"
                nominal = file.create_entity(kind, value)
            properties.append(file.create_entity("IfcPropertySingleValue", Name=key, NominalValue=nominal))
        pset = file.create_entity("IfcPropertySet", GlobalId=ifcopenshell.guid.new(), Name=name, HasProperties=properties)
        file.create_entity("IfcRelDefinesByProperties", GlobalId=ifcopenshell.guid.new(), RelatedObjects=[product], RelatingPropertyDefinition=pset)
    return mapping


def verify_parameters(product, record):
    expected, mapping = parameter_properties(record)
    actual = {}
    for relation in product.IsDefinedBy:
        if relation.is_a("IfcRelDefinesByProperties"):
            pset = relation.RelatingPropertyDefinition
            if pset.is_a("IfcPropertySet") and pset.Name in expected:
                if pset.Name in actual:
                    raise ValueError("Duplicate IFC parameter set")
                actual[pset.Name] = {p.Name: p.NominalValue.wrappedValue if p.NominalValue else None for p in pset.HasProperties}
    if actual != expected:
        raise ValueError("IFC individual parameter properties mismatch")
    return mapping


def port_frame(port):
    x = port.get("axis_x") or [1., 0., 0.]
    z = port.get("axis_z") or [0., 0., 1.]
    def normal(vector):
        if len(vector) != 3 or not all(math.isfinite(v) for v in vector):
            raise ValueError("Invalid connector axis")
        length = math.sqrt(sum(v * v for v in vector))
        if length < 1e-10:
            raise ValueError("Zero connector axis")
        return [v / length for v in vector]
    x, z = normal(x), normal(z)
    if abs(sum(x[i] * z[i] for i in range(3))) > 1e-6:
        raise ValueError("Connector axes are not orthogonal")
    y = [z[1] * x[2] - z[2] * x[1], z[2] * x[0] - z[0] * x[2], z[0] * x[1] - z[1] * x[0]]
    source_y = normal(port["axis_y"]) if port.get("axis_y") else None
    exact = source_y is not None and all(abs(y[i] - source_y[i]) <= 1e-6 for i in range(3)) and bool(port.get("axis_x")) and bool(port.get("axis_z"))
    mirrored = source_y is not None and sum(y[i] * source_y[i] for i in range(3)) < 0
    return dict(x=x, y=y, z=z, exact=exact, mirrored=mirrored)
