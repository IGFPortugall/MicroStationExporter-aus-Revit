"""Auditable tessellated previews; never advertised as a lossless solid transfer."""

from pyrevit.api import DB
from .core import FEET_TO_MM, oriented_triangle, text
from .revit_source import eid, issue, xyz
from .geometry_policy import triangulate_face


class GeometryLimit(Exception):
    pass


def extract_geometry(candidate, issues, max_triangles=100000):
    output = {"element_key": candidate["key"], "representation": "tessellated_preview_not_brep",
              "coordinate_frame": "host_internal_mm", "complete": True,
              "meshes": [], "source_solids": [], "curves": [], "triangle_count": 0}
    options = DB.Options()
    options.DetailLevel = candidate["detail"]
    options.IncludeNonVisibleObjects = False
    options.ComputeReferences = False
    material_cache = {}

    def material_info(material_id):
        identifier = eid(material_id)
        if identifier not in material_cache:
            material = candidate["document"].GetElement(material_id) if identifier >= 0 else None
            info = {"source_element_id": identifier}
            if isinstance(material, DB.Material):
                color = material.Color
                info.update({"name": text(material.Name), "rgb": [int(color.Red), int(color.Green), int(color.Blue)],
                             "transparency_percent": int(material.Transparency)})
            material_cache[identifier] = info
        return material_cache[identifier]

    def mesh_record(mesh, transform, origin, material):
        count = int(mesh.NumTriangles)
        if output["triangle_count"] + count > max_triangles:
            raise GeometryLimit("Per-element triangle limit reached")
        vertices = [xyz(transform.OfPoint(p), FEET_TO_MM) for p in mesh.Vertices]
        triangles = []
        for index in range(count):
            triangle = mesh.get_Triangle(index)
            indices = [int(triangle.get_Index(i)) for i in range(3)]
            triangles.append(oriented_triangle(indices, transform.HasReflection))
        output["meshes"].append({"source": origin, "vertices_mm": vertices,
                                 "triangles": triangles, "material": material})
        output["triangle_count"] += count

    def curve_record(curve, transform):
        row = {"kind": text(curve.GetType().Name),
               "points_mm": [xyz(transform.OfPoint(p), FEET_TO_MM) for p in curve.Tessellate()]}
        if isinstance(curve, DB.Arc):
            row["center_mm"] = xyz(transform.OfPoint(curve.Center), FEET_TO_MM)
            row["radius_mm"] = float(curve.Radius) * FEET_TO_MM * abs(transform.Scale)
        return row

    def walk(geometry, transform, depth=0):
        if depth > 32:
            raise ValueError("Geometry instance recursion limit")
        for item in geometry:
            if isinstance(item, DB.GeometryInstance):
                walk(item.GetSymbolGeometry(), transform.Multiply(item.Transform), depth + 1)
            elif isinstance(item, DB.Solid) and not item.Faces.Size:
                continue
            elif isinstance(item, DB.Solid) and item.Faces.Size:
                index = len(output["source_solids"])
                solid = {"index": index, "face_count": int(item.Faces.Size), "edge_count": int(item.Edges.Size),
                         "volume_mm3": float(item.Volume) * FEET_TO_MM ** 3 * abs(transform.Determinant),
                         "surface_area_mm2": float(item.SurfaceArea) * FEET_TO_MM ** 2 * abs(transform.Scale) ** 2,
                         "face_types": [text(face.GetType().Name) for face in item.Faces]}
                try:
                    solid["topologically_closed"] = bool(DB.SolidUtils.ComputeIsTopologicallyClosed(item))
                except Exception:
                    solid["topologically_closed"] = None
                output["source_solids"].append(solid)
                for face_index, face in enumerate(item.Faces):
                    mesh, retried = triangulate_face(face)
                    source = {"solid_index": index, "face_index": face_index}
                    if retried:
                        source["triangulation_detail_retry"] = 1.0
                        output["faces_recovered_at_high_detail"] = output.get("faces_recovered_at_high_detail", 0) + 1
                    mesh_record(mesh, transform, source, material_info(face.MaterialElementId))
            elif isinstance(item, DB.Mesh):
                mesh_record(item, transform, {"kind": "source_mesh"}, material_info(item.MaterialElementId))
            elif isinstance(item, DB.Curve):
                output["curves"].append(curve_record(item, transform))
            elif isinstance(item, DB.PolyLine):
                output["curves"].append({"kind": "PolyLine", "points_mm": [xyz(transform.OfPoint(p), FEET_TO_MM) for p in item.GetCoordinates()]})
            elif isinstance(item, DB.Point):
                output.setdefault("points_mm", []).append(xyz(transform.OfPoint(item.Coord), FEET_TO_MM))
            else:
                output["complete"] = False
                issue(issues, "geometry_kind_unsupported", text(item.GetType().FullName), candidate["key"])

    try:
        geometry = candidate["element"].get_Geometry(options)
        if geometry:
            walk(geometry, candidate["transform"])
        if not output["meshes"] and not output["curves"] and not output.get("points_mm"):
            output["complete"] = False
            issue(issues, "empty_geometry", "No preview geometry returned for selected element", candidate["key"])
        location = candidate["element"].Location
        if isinstance(location, DB.LocationCurve):
            output["location_curve"] = curve_record(location.Curve, candidate["transform"])
        elif isinstance(location, DB.LocationPoint):
            output["location_point_mm"] = xyz(candidate["transform"].OfPoint(location.Point), FEET_TO_MM)
    except Exception as exc:
        output["complete"] = False
        issue(issues, "geometry_incomplete", text(exc), candidate["key"], "error")
    finally:
        options.Dispose()
    return output
