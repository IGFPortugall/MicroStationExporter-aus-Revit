"""Shared geometry limits and Revit tessellation recovery (IronPython compatible)."""

MAX_TOTAL_TRIANGLES = 2000000


def check_triangle_count(count, limit=MAX_TOTAL_TRIANGLES):
    if count > limit:
        raise ValueError("DGN triangle limit exceeded: {0} triangles, limit {1}. "
                         "Choose a smaller export view. No truncated DGN is written.".format(count, limit))


def triangulate_face(face):
    """Small real faces can return None at Revit's default display tolerance."""
    mesh = face.Triangulate()
    if mesh is not None and mesh.NumTriangles > 0:
        return mesh, False
    mesh = face.Triangulate(1.0)
    if mesh is None or mesh.NumTriangles == 0:
        raise ValueError("Revit returned no triangles for a face, including at detail 1.0")
    return mesh, True
