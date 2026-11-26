"""Strict analytic IFC subset to native V7 sweeps; never tessellate as fallback."""

import math
import numpy as np

from .dgn_v7_solids import arc, line, projection, revolution, annulus_halves


class UnsupportedGeometry(ValueError):
    pass


def polygon_area(points):
    return abs(sum(a[0]*b[1]-b[0]*a[1] for a, b in zip(points, points[1:]+points[:1])))/2


def split_polygons(loops):
    """Exact planar trapezoids for straight-edged polygons, with even/odd holes."""
    clean = []
    for loop in loops:
        if len(loop) < 4 or np.linalg.norm(np.array(loop[0])-loop[-1]) > 1e-9:
            raise UnsupportedGeometry("IFC polygon boundary is not explicitly closed")
        loop = [tuple(float(x) for x in p[:2]) for p in loop[:-1]]
        if len(set(loop)) < 3:
            raise UnsupportedGeometry("Degenerate polygon profile")
        clean.append(loop)
    xs = sorted(set(p[0] for loop in clean for p in loop))
    if len(xs) > 1000:
        raise UnsupportedGeometry("Profile decomposition exceeds study limit")
    edges = [(a, b) for loop in clean for a, b in zip(loop, loop[1:]+loop[:1])]
    result = []
    for left, right in zip(xs, xs[1:]):
        if right-left < 1e-9:
            continue
        mid = (left+right)/2
        crossings = [(a, b) for a, b in edges if min(a[0], b[0]) < mid < max(a[0], b[0])]
        ordinate = lambda e, x: e[0][1]+(x-e[0][0])*(e[1][1]-e[0][1])/(e[1][0]-e[0][0])
        crossings.sort(key=lambda e: ordinate(e, mid))
        if len(crossings) % 2:
            raise UnsupportedGeometry("Invalid polygon crossing parity")
        for low, high in zip(crossings[::2], crossings[1::2]):
            polygon = [(left, ordinate(low, left)), (right, ordinate(low, right)),
                       (right, ordinate(high, right)), (left, ordinate(high, left))]
            distinct = []
            for p in polygon:
                if not distinct or np.linalg.norm(np.array(p)-distinct[-1]) > 1e-10:
                    distinct.append(p)
            if len(distinct) > 1 and np.linalg.norm(np.array(distinct[0])-distinct[-1]) < 1e-10:
                distinct.pop()
            if len(distinct) >= 3 and polygon_area(distinct) > 1e-12:
                result.append(distinct+[distinct[0]])
    expected = polygon_area(clean[0])-sum(polygon_area(p) for p in clean[1:])
    actual = sum(polygon_area(p) for p in result)
    if expected <= 0 or abs(expected-actual) > max(1e-10, expected*1e-9):
        raise UnsupportedGeometry("Polygon holes overlap, cross outer boundary or area changed")
    return result


def analytic_product(file, product):
    import ifcopenshell.util.placement as placement
    import ifcopenshell.util.unit
    scale = ifcopenshell.util.unit.calculate_unit_scale(file)
    world = placement.get_local_placement(product.ObjectPlacement)
    bodies = [r for r in product.Representation.Representations if r.RepresentationIdentifier == "Body"]
    if len(bodies) != 1:
        raise UnsupportedGeometry("Expected exactly one IFC Body representation")
    result = []
    for item in bodies[0].Items:
        if not (item.is_a("IfcExtrudedAreaSolid") or item.is_a("IfcRevolvedAreaSolid")):
            raise UnsupportedGeometry("Unsupported native writer input: " + item.is_a())
        matrix = world @ (placement.get_axis2placement(item.Position) if item.Position else np.eye(4))
        point = lambda p: tuple((matrix @ np.array([p[0], p[1], p[2], 1.]))[:3]*scale)
        vector = lambda p: tuple(matrix[:3,:3] @ np.array(p))
        if np.linalg.det(matrix[:3,:3]) < 0.999999:
            raise UnsupportedGeometry("Mirrored/scaled IFC sweep frame not supported")
        profile = item.SweptArea
        profile_matrix = placement.get_axis2placement(profile.Position) if hasattr(profile, "Position") and profile.Position else np.eye(4)
        ppoint = lambda p: point((profile_matrix @ np.array([p[0], p[1], 0., 1.]))[:3])
        px, py = vector(profile_matrix[:3,0]), vector(profile_matrix[:3,1])
        if profile.is_a("IfcCircleHollowProfileDef"):
            profiles = annulus_halves(ppoint((0.,0.)), profile.Radius*scale, (profile.Radius-profile.WallThickness)*scale, px, py)
        elif profile.is_a("IfcCircleProfileDef"):
            profiles = [[arc(ppoint((0.,0.)), profile.Radius*scale, px, py)]]
        else:
            if profile.is_a("IfcRectangleProfileDef"):
                x, y = profile.XDim/2, profile.YDim/2
                loops = [[(-x,-y),(x,-y),(x,y),(-x,y),(-x,-y)]]
            elif profile.is_a("IfcArbitraryClosedProfileDef"):
                curves = [profile.OuterCurve] + (list(profile.InnerCurves) if profile.is_a("IfcArbitraryProfileDefWithVoids") else [])
                if any(not c.is_a("IfcPolyline") for c in curves):
                    raise UnsupportedGeometry("Only straight IFC polyline profile edges are supported")
                loops = [[tuple(p.Coordinates) for p in c.Points] for c in curves]
            else:
                raise UnsupportedGeometry("Unsupported IFC profile: " + profile.is_a())
            profiles = [[line([ppoint(p) for p in polygon])] for polygon in split_polygons(loops)]
        if item.is_a("IfcExtrudedAreaSolid"):
            direction = np.array(item.ExtrudedDirection.DirectionRatios)
            direction /= np.linalg.norm(direction)
            displacement = tuple(np.array(vector(direction))*item.Depth*scale)
            result.extend(projection(p, displacement) for p in profiles)
        else:
            if ifcopenshell.util.unit.get_project_unit(file,"PLANEANGLEUNIT") is None:
                raise UnsupportedGeometry("IFC revolution has no explicit project plane-angle unit")
            angle = item.Angle*ifcopenshell.util.unit.calculate_unit_scale(file,"PLANEANGLEUNIT")
            origin = point(item.Axis.Location.Coordinates)
            axis = vector(item.Axis.Axis.DirectionRatios if item.Axis.Axis else (0.,0.,1.))
            result.extend(revolution(p, origin, axis, angle) for p in profiles)
    if not result or len(result) > 2000:
        raise UnsupportedGeometry("Empty or oversized analytic product")
    return result
