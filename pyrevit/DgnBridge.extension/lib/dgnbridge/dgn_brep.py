"""Recognize bounded analytic BReps and verify by bidirectional solid difference.

All recognition and Boolean comparisons run near the origin, in metres.
No mesh fitting, faceting or name/category-specific geometry substitutions.
"""

import io
import math
import numpy as np
from OCP.BRep import BRep_Builder
from OCP.BRepTools import BRepTools, BRepTools_WireExplorer
from OCP.BRepAdaptor import BRepAdaptor_Surface, BRepAdaptor_Curve
from OCP.BRepAlgoAPI import BRepAlgoAPI_Common, BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_Transform
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps
from OCP.TopAbs import TopAbs_SOLID, TopAbs_FACE, TopAbs_WIRE, TopAbs_REVERSED
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS_Shape, TopoDS
from OCP.gp import gp_Pnt, gp_Dir, gp_Vec, gp_Trsf, gp_Pln, gp_Ax3

from . import dgn_v7_solids as native
from .dgn_v7_check import reconstruct, metrics
from .dgn_v7_ifc import UnsupportedGeometry

MAX_NATIVE_PARTS = 200
BOOLEAN_TOLERANCE = 1e-7


def vector(value):
    return np.array([value.X(), value.Y(), value.Z()])


def explore(shape, kind):
    iterator = TopExp_Explorer(shape, kind)
    while iterator.More():
        yield iterator.Current()
        iterator.Next()


def read_brep(data):
    shape = TopoDS_Shape()
    BRepTools.Read_s(shape, io.BytesIO(data.encode("utf-8")), BRep_Builder())
    if shape.IsNull() or not metrics(shape)["true_solids"]:
        raise UnsupportedGeometry("Invalid input BRep")
    return shape


def translated(shape, delta):
    trsf = gp_Trsf()
    trsf.SetTranslation(gp_Vec(*delta))
    return BRepBuilderAPI_Transform(shape, trsf, True).Shape()


def volume(shape):
    value = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, value)
    return abs(value.Mass())


def boolean(operation, a, b, tolerance=BOOLEAN_TOLERANCE):
    worker = operation(a, b)
    worker.SetFuzzyValue(tolerance)
    worker.Build()
    if not worker.IsDone() or worker.Shape().IsNull() or not BRepCheck_Analyzer(worker.Shape()).IsValid():
        raise UnsupportedGeometry("Analytic Boolean operation failed")
    return worker.Shape()


def difference_check(source, parts, tolerance=BOOLEAN_TOLERANCE):
    """Check missing, excess and overlapping material; volumes alone cannot pass."""
    if not parts or len(parts) > MAX_NATIVE_PARTS:
        raise UnsupportedGeometry("Invalid native decomposition size")
    combined = parts[0]
    for part in parts[1:]:
        combined = boolean(BRepAlgoAPI_Fuse, combined, part, tolerance)
    source_volume = volume(source)
    if source_volume <= 1e-12:
        raise UnsupportedGeometry("Source body below verification volume floor")
    missing = volume(boolean(BRepAlgoAPI_Cut, source, combined, tolerance))
    excess = volume(boolean(BRepAlgoAPI_Cut, combined, source, tolerance))
    overlap = max(0., sum(volume(p) for p in parts)-volume(combined))
    limit = max(1e-15, source_volume*1e-5)
    if max(missing, excess, overlap) > limit:
        raise UnsupportedGeometry("Analytic shape difference exceeds tolerance: missing={:.6g}, excess={:.6g}, overlap={:.6g} m3".format(missing,excess,overlap))
    return dict(source_volume_m3=source_volume, missing_m3=missing, excess_m3=excess, overlap_m3=overlap,
                limit_m3=limit, boolean_tolerance_m=tolerance, passed=True)


def local_reconstruction(definitions):
    result = []
    for definition in definitions:
        shape = reconstruct(definition)
        check = metrics(shape)
        if not check["true_solids"] or check["solid_count"] != 1:
            raise UnsupportedGeometry("Analytic candidate is not a closed valid solid")
        result.append(shape)
    return result


def profile_from_face(face):
    wires = list(explore(face, TopAbs_WIRE))
    if len(wires) != 1:
        raise UnsupportedGeometry("Native profile still contains holes")
    iterator = BRepTools_WireExplorer(TopoDS.Wire(wires[0]), face)
    profile = []
    while iterator.More():
        edge = iterator.Current()
        curve = BRepAdaptor_Curve(edge)
        start, end = curve.FirstParameter(), curve.LastParameter()
        if edge.Orientation() == TopAbs_REVERSED:
            start, end = end, start
        kind = str(curve.GetType()).split("_")[-1]
        if kind == "Line":
            profile.append(native.line([vector(curve.Value(start)),vector(curve.Value(end))]))
        elif kind == "Circle":
            circle = curve.Circle()
            position = circle.Position()
            sweep = end-start
            if abs(abs(sweep)-math.tau) < 1e-10:
                sweep = math.copysign(math.tau,sweep)
            profile.append(native.arc(vector(circle.Location()),circle.Radius(),vector(position.XDirection()),
                                      vector(position.YDirection()),start,sweep))
        else:
            raise UnsupportedGeometry("Unsupported BRep profile edge: " + kind)
        iterator.Next()
    native.check_profile(profile)
    return profile


def hole_free_faces(face):
    wires = list(explore(face,TopAbs_WIRE))
    if len(wires) == 1:
        return [face]
    surface = BRepAdaptor_Surface(face)
    if str(surface.GetType()).split("_")[-1] != "Plane":
        raise UnsupportedGeometry("Nonplanar sweep cap")
    plane = surface.Plane()
    origin, x = vector(plane.Location()), vector(plane.Position().XDirection())
    outer = BRepTools.OuterWire_s(face)
    cuts = []
    for wire in wires:
        if wire.IsSame(outer):
            continue
        props = GProp_GProps()
        BRepGProp.LinearProperties_s(wire, props)
        cuts.append(float(np.dot(vector(props.CentreOfMass())-origin,x)))
    lo, hi = surface.FirstUParameter(), surface.LastUParameter()
    stations = [lo-1.] + sorted(set(cuts)) + [hi+1.]
    result = []
    for a,b in zip(stations,stations[1:]):
        if b-a < 1e-8:
            raise UnsupportedGeometry("Sub-resolution profile strip")
        clip = BRepBuilderAPI_MakeFace(plane,a,b,surface.FirstVParameter()-1.,surface.LastVParameter()+1.).Face()
        intersection = boolean(BRepAlgoAPI_Common,face,clip)
        for fragment in explore(intersection,TopAbs_FACE):
            fragment = TopoDS.Face(fragment)
            if len(list(explore(fragment,TopAbs_WIRE))) != 1:
                raise UnsupportedGeometry("Hole decomposition requires another analytic split")
            result.append(fragment)
    if not result or len(result)>MAX_NATIVE_PARTS:
        raise UnsupportedGeometry("Profile decomposition failed")
    return result


def extrusion_candidates(shape):
    faces = [BRepAdaptor_Surface(TopoDS.Face(f)) for f in explore(shape,TopAbs_FACE)]
    planes = [f.Plane() for f in faces if str(f.GetType()).split("_")[-1] == "Plane"]
    if any(str(f.GetType()).split("_")[-1] not in ("Plane","Cylinder") for f in faces):
        return
    directions = []
    for plane in planes:
        n = vector(plane.Axis().Direction())
        if not any(abs(np.dot(n,p)) > 1.-1e-9 for p in directions):
            directions.append(n)
    body_bounds = metrics(shape)["bounds_mm"]
    span = max(np.linalg.norm(np.array(body_bounds[1])-body_bounds[0])/1000.,.01)+.01
    for axis in directions[:20]:
        raw = sorted(float(np.dot(vector(p.Location()),axis)) for p in planes if abs(np.dot(vector(p.Axis().Direction()),axis))>1.-1e-9)
        stations = []
        for value in raw:
            if not stations or value-stations[-1]>1e-7:
                stations.append(value)
        if len(stations)<2 or len(stations)>40:
            continue
        definitions = []
        try:
            for a,b in zip(stations,stations[1:]):
                if b-a < 4e-6:
                    raise UnsupportedGeometry("Sub-resolution extrusion layer")
                midpoint = (a+b)/2
                plane = gp_Pln(gp_Pnt(*(axis*midpoint)),gp_Dir(*axis))
                cutter = BRepBuilderAPI_MakeFace(plane,-span,span,-span,span).Face()
                section = boolean(BRepAlgoAPI_Common,shape,cutter)
                for face in explore(section,TopAbs_FACE):
                    for cap in hole_free_faces(TopoDS.Face(face)):
                        profile = profile_from_face(cap)
                        start = [native.transform(p,lambda v:np.array(v)+axis*(a-midpoint),lambda v:v) for p in profile]
                        definitions.append(native.projection(start,axis*(b-a)))
                        if len(definitions)>MAX_NATIVE_PARTS:
                            raise UnsupportedGeometry("Too many analytic extrusion parts")
            if definitions:
                yield definitions
        except (UnsupportedGeometry,ValueError,RuntimeError):
            continue


def round_key(values):
    return tuple(round(float(x),8) for x in values)


def round_sweep_candidates(shape):
    cylinders, tori, cones = {}, {}, {}
    for face in explore(shape,TopAbs_FACE):
        surf = BRepAdaptor_Surface(TopoDS.Face(face))
        kind = str(surf.GetType()).split("_")[-1]
        if kind == "Plane":
            continue
        if kind not in ("Cylinder","Torus","Cone"):
            raise UnsupportedGeometry("Nonanalytic circular-sweep surface: " + kind)
        obj = getattr(surf,kind)()
        pos = obj.Position()
        origin,axis,x,y = vector(pos.Location()),vector(pos.Direction()),vector(pos.XDirection()),vector(pos.YDirection())
        u0,u1,v0,v1 = surf.FirstUParameter(),surf.LastUParameter(),surf.FirstVParameter(),surf.LastVParameter()
        if kind == "Cylinder":
            start,end=origin+axis*v0,origin+axis*v1
            key=round_key(list(start)+list(end))
            data=cylinders.setdefault(key,dict(start=start,end=end,x=x,y=y,radii=set()))
            data["radii"].add(round(obj.Radius(),10))
        elif kind == "Torus":
            axis=np.cross(x,y)
            radial=x*math.cos(u0)+y*math.sin(u0)
            center=origin+obj.MajorRadius()*radial
            key=round_key(list(origin)+list(axis)+list(center)+[u1-u0])
            data=tori.setdefault(key,dict(origin=origin,axis=axis,center=center,x=radial,y=axis,angle=u1-u0,radii=set()))
            data["radii"].add(round(obj.MinorRadius(),10))
        else:
            start,end=origin+axis*v0*math.cos(obj.SemiAngle()),origin+axis*v1*math.cos(obj.SemiAngle())
            r0,r1=obj.RefRadius()+v0*math.sin(obj.SemiAngle()),obj.RefRadius()+v1*math.sin(obj.SemiAngle())
            key=round_key(list(start)+list(end)+[r0,r1])
            cones.setdefault(key,dict(start=start,end=end,r0=r0,r1=r1))
    result=[]
    def profiles(center,radii,x,y):
        radii=sorted(radii)
        if len(radii)==1:
            return [[native.arc(center,radii[0],x,y)]]
        if len(radii)==2:
            return native.annulus_halves(center,radii[1],radii[0],x,y)
        raise UnsupportedGeometry("Ambiguous concentric circular boundaries")
    for c in cylinders.values():
        result.extend(native.projection(p,c["end"]-c["start"]) for p in profiles(c["start"],c["radii"],c["x"],c["y"]))
    for t in tori.values():
        count=max(1,int(math.ceil((t["angle"]-1e-10)/math.pi)))
        sweep=min(math.pi,t["angle"]/count)
        for section in range(count):
            angle=section*sweep
            for profile in profiles(t["center"],t["radii"],t["x"],t["y"]):
                shifted=[native.transform(p,lambda v:np.array(t["origin"])+native.rotate(np.array(v)-t["origin"],t["axis"],angle),
                                          lambda v:native.rotate(v,t["axis"],angle)) for p in profile]
                result.append(native.revolution(shifted,t["origin"],t["axis"],sweep))
    for c in cones.values():
        result.append(native.cone(c["start"],c["end"],c["r0"],c["r1"]))
    if not result:
        raise UnsupportedGeometry("No circular sweep candidate")
    return result


def translate_definitions(definitions,offset):
    result=[]
    for d in definitions:
        if d.get("method")=="cone":
            result.append(native.cone(np.array(d["start"])+offset,np.array(d["end"])+offset,d["r0"],d["r1"]))
        else:
            result.append(dict(d,primitives=[native.transform(p,lambda v:np.array(v)+offset,lambda v:v) for p in d["primitives"]]))
    return result


def recognize_body(source):
    props=GProp_GProps()
    BRepGProp.VolumeProperties_s(source,props)
    offset=vector(props.CentreOfMass())
    local=translated(source,-offset)
    failures=[]
    for definitions in extrusion_candidates(local):
        try:
            check=difference_check(local,local_reconstruction(definitions))
            return translate_definitions(definitions,offset),dict(method="verified_layered_extrusion",**check)
        except (UnsupportedGeometry,ValueError,RuntimeError) as exc:
            failures.append(str(exc))
    try:
        definitions=round_sweep_candidates(local)
        check=difference_check(local,local_reconstruction(definitions))
        return translate_definitions(definitions,offset),dict(method="verified_circular_sweeps",**check)
    except (UnsupportedGeometry,ValueError,RuntimeError) as exc:
        failures.append(str(exc))
    raise UnsupportedGeometry("No verified analytic decomposition: " + "; ".join(failures[-3:]))


def recognize_brep(data):
    source=read_brep(data)
    bodies=list(explore(source,TopAbs_SOLID))
    if not bodies or len(bodies)>100:
        raise UnsupportedGeometry("BRep body count outside study limits")
    parts,rows,failures=[],[],[]
    for index,body in enumerate(bodies):
        try:
            definitions,check=recognize_body(body)
            rows.append(dict(source_body=index,first_part=len(parts),part_count=len(definitions),**check))
            parts.extend(definitions)
        except UnsupportedGeometry as exc:
            surfaces={}
            spline_surfaces=[]
            for face in explore(body,TopAbs_FACE):
                surface=BRepAdaptor_Surface(TopoDS.Face(face))
                name=str(surface.GetType()).split("_")[-1]
                surfaces[name]=surfaces.get(name,0)+1
                if name=="BSplineSurface":
                    spline=surface.BSpline()
                    spline_surfaces.append(dict(u_degree=spline.UDegree(),v_degree=spline.VDegree(),
                                                u_rational=spline.IsURational(),v_rational=spline.IsVRational()))
            failures.append(dict(source_body=index,reason=str(exc),surface_types=surfaces,bspline_surfaces=spline_surfaces))
    if failures:
        error=UnsupportedGeometry("BRep element incomplete: {}/{} bodies recognized; {}".format(len(rows),len(bodies),failures))
        error.body_diagnostics=dict(source_bodies=len(bodies),recognized_bodies=len(rows),failures=failures,recognized=rows)
        raise error
    return parts,rows


def verify_readback(data,shapes,recognition):
    bodies=list(explore(read_brep(data),TopAbs_SOLID))
    if len(bodies)!=len(recognition):
        raise ValueError("Source BRep body mapping lost")
    rows=[]
    for row,body in zip(recognition,bodies):
        props=GProp_GProps()
        BRepGProp.VolumeProperties_s(body,props)
        offset=vector(props.CentreOfMass())
        parts=shapes[row["first_part"]:row["first_part"]+row["part_count"]]
        if len(parts)!=row["part_count"]:
            raise ValueError("DGN readback omitted a BRep part")
        check=difference_check(translated(body,-offset),[translated(p,-offset) for p in parts],2e-6)
        rows.append(dict(source_body=row["source_body"],part_count=len(parts),**check))
    return rows
