"""Read experimental V7 bytes, cross-check cadkit, rebuild analytic OCP solids.

This is a local encoding/geometry test, NOT MicroStation or CARF acceptance.
No writer geometry is used for reconstruction. Wire tolerance is two V7 UOR.
"""

import io
import math
from pathlib import Path
import struct

import numpy as np

TOLERANCE = 2e-6


def i32(data, offset, signed=True):
    hi, lo = struct.unpack_from("<HH", data, offset)
    n = (hi << 16) | lo
    return n-(1 << 32) if signed and n & (1 << 31) else n


def f64(data, offset):
    words = struct.unpack_from("<4H", data, offset)
    first, rest = words[0], (words[1] << 32) | (words[2] << 16) | words[3]
    exponent = (first >> 7) & 255
    if not exponent:
        if first or rest:
            raise ValueError("Reserved VAX operand")
        return 0.
    fraction = ((first & 127) << 48) | rest
    return (-1 if first & 32768 else 1)*math.ldexp(0.5+fraction/(2.**56), exponent-128)


def axes(data, offset):
    w, x, y, z = [i32(data, offset+i*4) for i in range(4)]
    length = math.sqrt(w*w+x*x+y*y+z*z)
    if abs(length/(2**31-1)-1.) > 1e-8:
        raise ValueError("Invalid DGN quaternion")
    w, x, y, z = (v/length for v in (w, x, y, z))
    return np.array([1-2*y*y-2*z*z, 2*x*y-2*w*z, 2*x*z+2*w*y]), np.array([2*x*y+2*w*z, 1-2*x*x-2*z*z, 2*y*z-2*w*x])


def primitive(data, scale):
    kind = data[1] & 127
    if kind in (3, 4):
        count, offset = (2, 36) if kind == 3 else (struct.unpack_from("<H", data, 36)[0], 38)
        if offset+12*count != len(data):
            raise ValueError("Invalid point record size")
        return dict(kind="line", points=[np.array([i32(data, offset+j*12+i*4)*scale for i in range(3)]) for j in range(count)])
    if kind not in (15, 16) or len(data) != (92 if kind == 15 else 100):
        raise ValueError("Unsupported native boundary primitive")
    offset = 36 if kind == 15 else 44
    radii = [f64(data, offset+i*8)*scale for i in range(2)]
    if min(radii) <= 0 or abs(radii[0]-radii[1]) > 1e-12:
        raise ValueError("Only circular arcs supported by this test")
    x, y = axes(data, offset+16)
    center = np.array([f64(data, offset+32+i*8)*scale for i in range(3)])
    start, sweep = 0., math.tau
    if kind == 16:
        start = math.radians(i32(data, 36)/360000.)
        value = i32(data, 40, False)
        sweep = math.radians((value & 0x7fffffff)/360000.) * (-1 if value & 0x80000000 else 1)
        if value == 0:
            sweep = math.tau
    return dict(kind="arc", center=center, radius=radii[0], x=x, y=y, start=start, sweep=sweep)


def samples(p):
    if p["kind"] == "line":
        return p["points"]
    return [p["center"]+p["radius"]*(p["x"]*math.cos(t)+p["y"]*math.sin(t))
            for t in np.linspace(p["start"], p["start"]+p["sweep"], 9)]


def read_solids(path):
    data = Path(path).read_bytes()
    if data[:4] != b"\xc8\x09\xfe\x02" or not data[1214] & 64:
        raise ValueError("Expected 3D V7 file")
    if data[1120:1122] != b"m " or any(f64(data, 1240+i*8) for i in range(3)):
        raise ValueError("Unexpected native test units/origin")
    scale = 1./(i32(data, 1112)*i32(data, 1116))
    records, pos = [], 0
    while data[pos:pos+2] != b"\xff\xff":
        if len(data)-pos < 4:
            raise ValueError("Truncated DGN")
        size = 4+2*struct.unpack_from("<H", data, pos+2)[0]
        if size < 4 or pos+size > len(data):
            raise ValueError("Truncated DGN element")
        records.append((pos, data[pos:pos+size]))
        pos += size
    if pos+2 != len(data):
        raise ValueError("Unexpected data after DGN end marker")
    solids, index = [], 1
    while index < len(records):
        offset, root = records[index]
        if root[1] == 23:
            if len(root)!=118 or struct.unpack_from("<H",root,36)[0] not in (1,5):
                raise ValueError("Invalid or uncapped native cone")
            x,y=axes(root,38)
            start=np.array([f64(root,54+i*8)*scale for i in range(3)])
            end=np.array([f64(root,86+i*8)*scale for i in range(3)])
            r0,r1=f64(root,78)*scale,f64(root,110)*scale
            if min(r0,r1)<=0 or np.linalg.norm(end-start)<1e-8 or np.linalg.norm(np.cross(end-start,np.cross(x,y)))>TOLERANCE:
                raise ValueError("Invalid native right cone")
            extents=[]
            for j in range(6):
                n=i32(root,4+j*4,False)^0x80000000
                extents.append((n-(1<<32) if n & (1<<31) else n)*scale)
            normal=np.cross(x,y)
            radii=np.sqrt(np.maximum(0.,1.-normal*normal))
            lower=np.minimum(start-r0*radii,end-r1*radii)
            upper=np.maximum(start+r0*radii,end+r1*radii)
            if np.any(lower<np.array(extents[:3])-TOLERANCE) or np.any(upper>np.array(extents[3:])+TOLERANCE):
                raise ValueError("Cone bounds omit geometry")
            solids.append(dict(offset=offset,group=struct.unpack_from("<H",root,28)[0],method="cone",start=start,end=end,r0=r0,r1=r1,x=x,y=y))
            index+=1
            continue
        if root[1] != 19 or len(root) != 50 or not root[0] & 128:
            raise ValueError("Unexpected non-solid top-level record")
        words, count, method, nb = struct.unpack_from("<HHBB", root, 36)
        nb += 1
        group = struct.unpack_from("<H", root, 28)[0]
        children = records[index+1:index+1+count]
        if len(children) != count or count <= 2*nb or method not in (0, 1):
            raise ValueError("Missing native solid boundaries/rules")
        if words != 6+sum(len(c)//2 for _, c in children):
            raise ValueError("Solid description length mismatch")
        decoded = []
        for n, (_, child) in enumerate(children):
            if not child[0] & 128 or struct.unpack_from("<H", child, 28)[0] != group:
                raise ValueError("Solid component ownership mismatch")
            if struct.unpack_from("<H", child, 32)[0] & 15 != (0 if n < 2*nb else 4):
                raise ValueError("Boundary/rule class mismatch")
            decoded.append(primitive(child, scale))
        bounds = []
        for j in range(6):
            n = i32(root, 4+j*4, False) ^ 0x80000000
            bounds.append((n-(1 << 32) if n & (1 << 31) else n)*scale)
        pts = np.array([p for d in decoded for p in samples(d)])
        if np.any(pts.min(axis=0) < np.array(bounds[:3])-TOLERANCE) or np.any(pts.max(axis=0) > np.array(bounds[3:])+TOLERANCE):
            raise ValueError("Solid bounds omit geometry")
        solids.append(dict(offset=offset, group=group, method=method, boundary_count=nb, primitives=decoded))
        index += count+1
    if not solids:
        raise ValueError("No native solids")
    return solids


def cadkit_check(path, solids):
    import cadkit
    doc = cadkit.read(str(path)).to_dict()
    if doc["units"]["meters_per_unit"] != 1.:
        raise ValueError("Independent reader unit mismatch")
    entities = doc["models"][0]["entities"]
    if len(entities) != len(solids):
        raise ValueError("Independent reader solid grouping mismatch")
    vector = lambda d: np.array([d[c] for c in "xyz"])
    for actual, expected in zip(entities, solids):
        expected_type=23 if expected["method"]=="cone" else 19
        if actual["props"]["dgn.type"] != expected_type or actual["props"]["dgn.graphic_group"] != expected["group"]:
            raise ValueError("Independent native type/owner mismatch")
        if expected_type==23:
            continue
        children = actual["kind"]["children"]
        if len(children) != len(expected["primitives"]):
            raise ValueError("Independent primitive count mismatch")
        for child, p in zip(children, expected["primitives"]):
            geom = child["kind"]
            if p["kind"] == "line":
                coords = [vector(geom[k]) for k in ("start", "end")] if geom["type"] == "line" else [vector(v["position"]) for v in geom["vertices"]]
                if len(coords) != len(p["points"]) or np.max(np.abs(np.array(coords)-np.array(p["points"]))) > 1e-9:
                    raise ValueError("Independent line coordinate mismatch")
            elif geom["type"] in ("arc", "circle"):
                if np.linalg.norm(vector(geom["center"])-p["center"]) > 1e-9 or abs(geom["radius"]-p["radius"]) > 1e-9:
                    raise ValueError("Independent circle coordinate mismatch")
                if abs(abs(np.dot(vector(geom["normal"]), np.cross(p["x"], p["y"])))-1.) > 1e-8:
                    raise ValueError("Independent arc plane mismatch")
                if geom["type"] == "arc":
                    normal = vector(geom["normal"])
                    base = np.array([0.,1.,0.]) if abs(normal[0]) < 1./64 and abs(normal[1]) < 1./64 else np.array([0.,0.,1.])
                    x = np.cross(base, normal)
                    x /= np.linalg.norm(x)
                    y = np.cross(normal, x)
                    sweep = (geom["end_angle"]-geom["start_angle"]) % math.tau
                    pts = [vector(geom["center"])+geom["radius"]*(x*math.cos(t)+y*math.sin(t))
                           for t in np.linspace(geom["start_angle"],geom["start_angle"]+sweep,9)]
                    if max(min(np.linalg.norm(a-b) for b in samples(p)) for a in pts) > 1e-7:
                        raise ValueError("Independent arc path/orientation mismatch")
            else:
                raise ValueError("Independent reader did not decode analytic circle/arc")
    return dict(reader="cadkit 0.5.4", native_type_19=sum(s["method"]!="cone" for s in solids),native_type_23=sum(s["method"]=="cone" for s in solids),
                cone_semantics_checked_by_reader=False,coordinate_check_scope="type_19_only; type_23_header_only",coordinates_and_arc_planes=True,arc_paths_sampled=True,
                solid_semantics_checked_by_reader=False, warnings=doc.get("warnings", []))


def face_from_profile(profile):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeWire, BRepBuilderAPI_MakeFace
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.BRep import BRep_Builder
    from OCP.TopAbs import TopAbs_VERTEX
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    from OCP.gp import gp_Pnt, gp_Dir, gp_Ax2, gp_Circ
    wire = BRepBuilderAPI_MakeWire()
    for p in profile:
        if p["kind"] == "line":
            edges = [BRepBuilderAPI_MakeEdge(gp_Pnt(*a), gp_Pnt(*b)).Edge() for a, b in zip(p["points"], p["points"][1:])]
        else:
            circle = gp_Circ(gp_Ax2(gp_Pnt(*p["center"]), gp_Dir(*np.cross(p["x"], p["y"])), gp_Dir(*p["x"])), p["radius"])
            if abs(abs(p["sweep"])-math.tau) < 1e-10:
                edge = BRepBuilderAPI_MakeEdge(circle).Edge()
            else:
                first, last = p["start"], p["start"]+p["sweep"]
                edge = BRepBuilderAPI_MakeEdge(circle, min(first, last), max(first, last)).Edge()
            if p["sweep"] < 0:
                edge.Reverse()
            edges = [edge]
        for edge in edges:
            explorer = TopExp_Explorer(edge, TopAbs_VERTEX)
            while explorer.More():
                BRep_Builder().UpdateVertex(TopoDS.Vertex(explorer.Current()), TOLERANCE)
                explorer.Next()
            wire.Add(edge)
            if not wire.IsDone():
                raise ValueError("Disconnected DGN boundary")
    maker = BRepBuilderAPI_MakeFace(wire.Wire(), True)
    if not maker.IsDone() or not BRepCheck_Analyzer(maker.Face()).IsValid():
        raise ValueError("Invalid or nonplanar DGN boundary")
    return maker.Face()


def reconstruct(solid):
    from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism, BRepPrimAPI_MakeRevol
    from OCP.gp import gp_Pnt, gp_Dir, gp_Ax1, gp_Vec
    if solid["method"]=="cone":
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeCone, BRepPrimAPI_MakeCylinder
        from OCP.gp import gp_Ax2
        start,end=np.array(solid["start"]),np.array(solid["end"])
        delta=end-start
        axis=gp_Ax2(gp_Pnt(*start),gp_Dir(*delta),gp_Dir(*solid["x"]))
        if abs(solid["r0"]-solid["r1"])<1e-12:
            return BRepPrimAPI_MakeCylinder(axis,solid["r0"],float(np.linalg.norm(delta))).Shape()
        return BRepPrimAPI_MakeCone(axis,solid["r0"],solid["r1"],float(np.linalg.norm(delta))).Shape()
    p = [dict(primitive,points=[np.array(v) for v in primitive["points"]]) if primitive["kind"]=="line"
         else dict(primitive,**{key:np.array(primitive[key]) for key in ("center","x","y")}) for primitive in solid["primitives"]]
    nb = solid["boundary_count"]
    profile, top, rules = p[:nb], p[nb:2*nb], p[2*nb:]
    if solid["method"] == 0:
        if any(r["kind"] != "line" or len(r["points"]) != 2 for r in rules):
            raise ValueError("Invalid projection rules")
        displacement = rules[0]["points"][1]-rules[0]["points"][0]
        move = lambda v: v+displacement
        if np.linalg.norm(displacement) < TOLERANCE:
            raise ValueError("Zero DGN projection depth")
    else:
        if any(r["kind"] != "arc" for r in rules):
            raise ValueError("Invalid revolution rules")
        r = rules[0]
        origin, axis, angle = r["center"], np.cross(r["x"], r["y"]), r["sweep"]
        def move(point):
            v = point-origin
            return origin+v*math.cos(angle)+np.cross(axis,v)*math.sin(angle)+axis*np.dot(axis,v)*(1-math.cos(angle))
        for rule in rules:
            if abs(rule["sweep"]-angle) > 1e-10 or np.linalg.norm(np.cross(rule["center"]-origin, axis)) > TOLERANCE or np.linalg.norm(np.cross(rule["x"], rule["y"])-axis) > 1e-8:
                raise ValueError("Inconsistent revolution axes or direction")
    for before, after in zip(profile, top):
        a, b = samples(before), samples(after)
        if len(a) != len(b) or any(np.linalg.norm(move(x)-y) > TOLERANCE for x, y in zip(a, b)):
            raise ValueError("End boundary disagrees with sweep direction")
    vertices = [v for primitive in profile for v in (primitive["points"][:-1] if primitive["kind"] == "line" else samples(primitive)[:1])]
    if len(vertices) != len(rules):
        raise ValueError("Missing rule for boundary vertex")
    for vertex, rule in zip(vertices, rules):
        pts = samples(rule)
        if np.linalg.norm(pts[0]-vertex) > TOLERANCE or np.linalg.norm(pts[-1]-move(vertex)) > TOLERANCE:
            raise ValueError("Rule does not join corresponding boundary vertices")
    face = face_from_profile(profile)
    if solid["method"] == 0:
        return BRepPrimAPI_MakePrism(face, gp_Vec(*displacement), True).Shape()
    return BRepPrimAPI_MakeRevol(face, gp_Ax1(gp_Pnt(*origin), gp_Dir(*axis)), angle, True).Shape()


def metrics(shape):
    from OCP.BRepTools import BRepTools
    from .ifc_test import shape_metrics
    buffer = io.BytesIO()
    BRepTools.Write_s(shape, buffer)
    return shape_metrics(buffer.getvalue().decode("utf-8"))


def inspect_file(path):
    solids = read_solids(path)
    independent = cadkit_check(path, solids)
    rows, shapes = [], []
    for solid in solids:
        shape = reconstruct(solid)
        row = metrics(shape)
        if not row["true_solids"] or row["solid_count"] != 1:
            raise ValueError("Reconstructed native element is not one valid closed positive solid")
        rows.append(dict(group=solid["group"], method=solid["method"], file_offset=solid["offset"], **row))
        shapes.append(shape)
    return dict(format="DGN V7", dgn_native_types=sorted(set(23 if s["method"]=="cone" else 19 for s in solids)), unit="metre", resolution_mm=0.001,
                validation_vertex_tolerance_mm=TOLERANCE*1000., native_solids=len(rows),
                cadkit=independent, elements=rows, microstation_acceptance=False, carf_native_connectors=False), shapes
