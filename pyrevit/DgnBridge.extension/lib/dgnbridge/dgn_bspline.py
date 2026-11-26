"""Experimental native V7 open, non-rational B-spline surfaces.

ISFF types 24/26/25/21; GDAL v3.11.0 dgnlib.h and dgnread.cpp define offsets
and description length. These are SURFACES, never labelled DGN solids.
"""
import math
import struct
from pathlib import Path

from .dgn_v7_solids import header, int32, file_bytes, UOR_PER_METRE, encode_primitive, primitive_bounds, merge_bounds, check_profile
from .dgn_v7_check import i32, primitive, face_from_profile
from .dgn_v7_ifc import UnsupportedGeometry


def normalized_knots(values, multiplicities, degree):
    if multiplicities[0] != degree + 1 or multiplicities[-1] != degree + 1:
        raise UnsupportedGeometry("B-spline requires clamped ends")
    start, end = values[0], values[-1]
    if end <= start:
        raise ValueError("Invalid B-spline knot domain")
    return [0.] * (degree + 1) + [
        (value - start) / (end - start)
        for value, count in zip(values[1:-1], multiplicities[1:-1]) for _ in range(count)
    ] + [1.] * (degree + 1)


def surface_definition(face):
    """Preserve poles/knots; stroke one outer UV trim to 0.0002 mm sampled error."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface, BRepAdaptor_Curve2d
    from OCP.BRepTools import BRepTools_WireExplorer
    from OCP.GeomAbs import GeomAbs_BSplineSurface
    from OCP.TopAbs import TopAbs_WIRE, TopAbs_REVERSED
    from OCP.TopoDS import TopoDS
    from .dgn_brep import explore
    face = TopoDS.Face(face)
    adaptor = BRepAdaptor_Surface(face)
    if adaptor.GetType() != GeomAbs_BSplineSurface:
        raise UnsupportedGeometry("Expected a B-spline surface")
    surface = adaptor.BSpline()
    if surface.IsURational() or surface.IsVRational() or surface.IsUPeriodic() or surface.IsVPeriodic():
        raise UnsupportedGeometry("Rational/periodic B-spline surfaces not implemented")
    if surface.IsUClosed() or surface.IsVClosed():
        raise UnsupportedGeometry("Closed B-spline surfaces not implemented")
    wires=list(explore(face, TopAbs_WIRE))
    if len(wires) != 1:
        raise UnsupportedGeometry("Trimmed B-spline surface with holes")
    u0, u1, v0, v1 = surface.Bounds()
    bounds = (adaptor.FirstUParameter(), adaptor.LastUParameter(), adaptor.FirstVParameter(), adaptor.LastVParameter())
    if any(abs(a-b) > 1e-8 * max(1., abs(b)) for a, b in zip(bounds, (u0,u1,v0,v1))):
        raise UnsupportedGeometry("B-spline face is trimmed within its natural domain")
    boundary=[]
    explorer=BRepTools_WireExplorer(TopoDS.Wire(wires[0]),face)
    while explorer.More():
        edge=explorer.Current()
        curve=BRepAdaptor_Curve2d(edge,face)
        points=stroke_trim(curve,surface)
        if edge.Orientation()==TopAbs_REVERSED: points.reverse()
        normalized=[[(p[0]-u0)/(u1-u0),(p[1]-v0)/(v1-v0)] for p in points]
        if any(x < -1e-8 or x > 1+1e-8 for p in normalized for x in p):
            raise UnsupportedGeometry('Trim outside natural UV domain')
        normalized=[[max(0.,min(1.,x)) for x in p] for p in normalized]
        if boundary and math.dist(boundary[-1],normalized[0])>1e-7:
            raise UnsupportedGeometry('Disconnected UV trim')
        boundary.extend(normalized if not boundary else normalized[1:])
        explorer.Next()
    if math.dist(boundary[0],boundary[-1])>1e-7:
        raise UnsupportedGeometry('Open UV trim')
    boundary[-1]=list(boundary[0])
    row = dict(degree_u=surface.UDegree(), degree_v=surface.VDegree(),
               poles=[[[surface.Pole(u,v).X(),surface.Pole(u,v).Y(),surface.Pole(u,v).Z()]
                       for u in range(1,surface.NbUPoles()+1)] for v in range(1,surface.NbVPoles()+1)],
               source_uv_bounds=[u0,u1,v0,v1], source_orientation=str(face.Orientation()),
               boundary=boundary,trim_sampling_tolerance_m=2e-7)
    for name in ('U','V'):
        count=getattr(surface,'Nb'+name+'Knots')()
        row['knots_'+name.lower()] = normalized_knots(
            [getattr(surface,name+'Knot')(i) for i in range(1,count+1)],
            [getattr(surface,name+'Multiplicity')(i) for i in range(1,count+1)],
            getattr(surface,name+'Degree')())
    validate_definition(row)
    return row


def stroke_trim(curve,surface):
    def value(t):
        p=curve.Value(t)
        return (p.X(),p.Y())
    def segment(a,b,depth):
        p,q=value(a),value(b)
        error=max(surface.Value(*value(a+(b-a)*s)).Distance(surface.Value(p[0]+(q[0]-p[0])*s,p[1]+(q[1]-p[1])*s)) for s in (.25,.5,.75))
        if depth>=2 and error<=2e-7: return [p,q]
        if depth>=14: raise UnsupportedGeometry('Trim sampling did not converge')
        mid=(a+b)/2.
        return segment(a,mid,depth+1)[:-1]+segment(mid,b,depth+1)
    return segment(curve.FirstParameter(),curve.LastParameter(),0)


def validate_definition(row):
    nu, nv = len(row['poles'][0]), len(row['poles'])
    if not 2 <= nu <= 60 or not 2 <= nv <= 256 or any(len(r)!=nu for r in row['poles']):
        raise UnsupportedGeometry("B-spline pole grid outside prototype limits")
    for axis, count in (('u',nu),('v',nv)):
        degree, knots = row['degree_'+axis], row['knots_'+axis]
        if not 1 <= degree <= 14 or count <= degree or len(knots) != count+degree+1:
            raise ValueError("Invalid B-spline order/knot count")
        if knots[:degree+1] != [0.]*(degree+1) or knots[-degree-1:] != [1.]*(degree+1):
            raise ValueError("Invalid B-spline endpoint multiplicity")
        if any(not math.isfinite(k) or k < 0 or k > 1 for k in knots) or any(a>b for a,b in zip(knots,knots[1:])):
            raise ValueError("Invalid B-spline knots")
        interior=knots[degree+1:-degree-1]
        if any(k<=0 or k>=1 or interior.count(k)>degree for k in interior):
            raise ValueError("Invalid interior knot multiplicity")
    if any(len(p)!=3 or any(not math.isfinite(x) or abs(x*UOR_PER_METRE)>=2**31-1 for x in p) for r in row['poles'] for p in r):
        raise ValueError("Invalid B-spline control point")
    boundary=row.get('boundary',[])
    if boundary:
        if not 4<=len(boundary)<=4096 or boundary[0]!=boundary[-1]:
            raise ValueError('Invalid closed trim boundary')
        if any(len(p)!=2 or any(not math.isfinite(x) or not 0<=x<=1 for x in p) for p in boundary):
            raise ValueError('Invalid UV boundary point')


def encode_surface(row, group):
    if row.get('kind')=='plane':
        profile=row['profile']
        check_profile(profile)
        children=[encode_primitive(p,group) for p in profile]
        words=sum(len(c)//2 for c in children)+6
        if words>65535: raise ValueError('Plane description too large')
        payload=struct.pack('<HHBB',words,len(children),1,len(profile)-1)+bytes(8)
        return header(18,payload,merge_bounds([primitive_bounds(p) for p in profile]),group,
                      component=True,attribute_offset=42)+b''.join(children)
    validate_definition(row)
    points = [p for r in row['poles'] for p in r]
    bounds = [[min(p[i] for p in points) for i in range(3)], [max(p[i] for p in points) for i in range(3)]]
    ku, kv = [row['knots_'+a][row['degree_'+a]+1:-row['degree_'+a]-1] for a in ('u','v')]
    children=[]
    if ku or kv:
        payload=b''.join(int32(round(k*(2**31-1))) for k in ku+kv)
        # ISFF primitive records can be as short as 38 bytes (one knot).
        children.append(surface_record(26,payload,bounds,group))
    boundary=row.get('boundary',[])
    for offset in range(0,len(boundary),90):
        points=boundary[offset:offset+90]
        payload=struct.pack('<HH',1,len(points))+b''.join(int32(round(x*(2**31-1))) for p in points for x in p)
        children.append(surface_record(25,payload,bounds,group))
    for poles in row['poles']:
        payload=struct.pack('<H',len(poles))+b''.join(int32(round(x*UOR_PER_METRE)) for p in poles for x in p)
        children.append(surface_record(21,payload,bounds,group))
    words=9+sum(len(c)//2 for c in children)  # excludes header + 32-bit desc_words (20 words)
    payload=int32(words)+struct.pack('<9H',row['degree_u']-1+16,len(row['poles'][0]),len(ku),8,
                                    row['degree_v']-1,len(row['poles']),len(kv),8,int(bool(boundary)))
    root=bytearray(surface_record(24,payload,bounds,group))
    if boundary: struct.pack_into('<H',root,32,0x8000) # remove outside outer boundary
    return bytes(root)+b''.join(children)


def surface_record(kind,payload,bounds,group):
    # Reuse validated common-header generation, then remove only temporary padding.
    # Short knots are valid per ISFF; analytic solids previously needed >=48 bytes.
    pad=max(0,12-len(payload))
    raw=bytearray(header(kind,payload+bytes(pad),bounds,group,component=True))
    if pad:
        del raw[-pad:]
        struct.pack_into('<H',raw,2,len(raw)//2-2)
        struct.pack_into('<H',raw,30,(len(raw)-32)//2)
    return bytes(raw)


def write_surfaces(path,seed,rows):
    data=file_bytes(seed,[])[:-2]+b''.join(encode_surface(row,group) for group,row in rows)+b'\xff\xff'
    with Path(path).open('xb') as f:
        f.write(data)


def read_surfaces(path):
    """Decode only bytes from disk; reject partial, trimmed or unhandled records."""
    data=Path(path).read_bytes()
    if len(data)<1538 or data[:4]!=b'\xc8\x09\xfe\x02' or not data[1214]&64:
        raise ValueError('Expected 3D V7 surface file')
    if data[1120:1124]!=b'm mm' or any(data[1240:1264]):
        raise ValueError('Unexpected B-spline file units/origin')
    scale=1./(i32(data,1112)*i32(data,1116))
    pos=4+2*struct.unpack_from('<H',data,2)[0]
    rows=[]
    def record(offset,kind):
        if offset+36>len(data) or data[offset+1]!=kind or not data[offset]&128:
            raise ValueError('Missing B-spline component type '+str(kind))
        length=4+2*struct.unpack_from('<H',data,offset+2)[0]
        if length<36 or length>768 or offset+length>len(data):
            raise ValueError('Invalid B-spline record length')
        rec=data[offset:offset+length]
        if struct.unpack_from('<H',rec,30)[0]!=(length-32)//2 or struct.unpack_from('<H',rec,32)[0] not in ((0,0x8000) if kind==24 else (0,)):
            raise ValueError('Unexpected B-spline attributes/properties')
        return rec,offset+length
    while data[pos:pos+2]!=b'\xff\xff':
        start=pos
        if pos+50<=len(data) and data[pos+1]==18:
            root=data[pos:pos+50]
            if struct.unpack_from('<H',root,2)[0]!=23 or root[40]!=1 or not root[0]&128:
                raise ValueError('Invalid bounded plane header')
            words,count=struct.unpack_from('<HH',root,36)
            if count!=root[41]+1: raise ValueError('Invalid plane boundary count')
            group=struct.unpack_from('<H',root,28)[0]
            pos+=50
            profile=[]
            for _ in range(count):
                if pos+4>len(data): raise ValueError('Truncated plane boundary')
                length=4+2*struct.unpack_from('<H',data,pos+2)[0]
                rec=data[pos:pos+length]
                if len(rec)!=length or not rec[0]&128 or struct.unpack_from('<H',rec,28)[0]!=group:
                    raise ValueError('Invalid plane component')
                profile.append(primitive(rec,scale))
                pos+=length
            if (pos-start)//2-19!=words: raise ValueError('Invalid plane description length')
            rows.append(dict(kind='plane',profile=profile,group=group))
            continue
        root,pos=record(pos,24)
        if len(root)!=58 or root[40]&0xf0!=16 or root[41] or root[48]&0xf0 or root[49]:
            raise ValueError('Unsupported B-spline surface flags/bounds')
        group=struct.unpack_from('<H',root,28)[0]
        du,dv=(root[40]&15)+1,(root[48]&15)+1
        nu,ku=struct.unpack_from('<2H',root,42)
        nv,kv=struct.unpack_from('<2H',root,50)
        nb=struct.unpack_from('<H',root,56)[0]
        if nb not in (0,1) or bool(struct.unpack_from('<H',root,32)[0]&0x8000)!=bool(nb):
            raise ValueError('Unsupported trim sense or boundary count')
        if ku not in (0,nu-du-1) or kv not in (0,nv-dv-1):
            raise ValueError('Invalid stored knot count')
        knots=[]
        components=[]
        if ku+kv:
            rec,pos=record(pos,26)
            components.append(rec)
            if len(rec)!=36+4*(ku+kv): raise ValueError('Knot record length mismatch')
            knots=[i32(rec,36+i*4)/(2**31-1) for i in range(ku+kv)]
        boundary=[]
        while nb and pos+2<len(data) and data[pos+1]==25:
            rec,pos=record(pos,25)
            components.append(rec)
            number,count=struct.unpack_from('<HH',rec,36)
            if number!=1 or not 1<=count<=90 or len(rec)!=40+8*count:
                raise ValueError('Invalid trim boundary record')
            boundary.extend([[i32(rec,40+8*j+4*i)/(2**31-1) for i in range(2)] for j in range(count)])
        if nb and not boundary: raise ValueError('Missing trim boundary')
        poles=[]
        for _ in range(nv):
            rec,pos=record(pos,21)
            components.append(rec)
            if len(rec)!=38+12*nu or struct.unpack_from('<H',rec,36)[0]!=nu:
                raise ValueError('Pole row length mismatch')
            poles.append([[i32(rec,38+12*j+4*i)*scale for i in range(3)] for j in range(nu)])
        if (pos-start)//2-20!=i32(root,36) or any(struct.unpack_from('<H',r,28)[0]!=group for r in components):
            raise ValueError('B-spline description length/group mismatch')
        row=dict(group=group,degree_u=du,degree_v=dv,poles=poles,boundary=boundary)
        for axis,degree,count,stored in [('u',du,nu,knots[:ku]),('v',dv,nv,knots[ku:])]:
            interior=stored or [i/(count-degree) for i in range(1,count-degree)]
            row['knots_'+axis]=[0.]*(degree+1)+interior+[1.]*(degree+1)
        validate_definition(row)
        bounds=[[((i32(root,4+(j*3+i)*4,False)^0x80000000)-(2**32 if (i32(root,4+(j*3+i)*4,False)^0x80000000)&0x80000000 else 0))*scale for i in range(3)] for j in range(2)]
        if any(p[i]<bounds[0][i]-1e-10 or p[i]>bounds[1][i]+1e-10 for r in poles for p in r for i in range(3)):
            raise ValueError('B-spline pole outside element range')
        rows.append(row)
    if pos+2!=len(data): raise ValueError('Data after DGN end marker')
    return rows


def reconstruct_surface(row):
    from OCP.Geom import Geom_BSplineSurface
    from OCP.collections import Array2_gp_Pnt,Array1_double,Array1_int
    from OCP.gp import gp_Pnt
    validate_definition(row)
    poles=Array2_gp_Pnt(1,len(row['poles'][0]),1,len(row['poles']))
    for v,items in enumerate(row['poles'],1):
        for u,p in enumerate(items,1): poles.SetValue(u,v,gp_Pnt(*p))
    arrays=[]
    for axis in ('u','v'):
        full=row['knots_'+axis]
        unique=sorted(set(full))
        knots=Array1_double(1,len(unique))
        mult=Array1_int(1,len(unique))
        for i,k in enumerate(unique,1):
            knots.SetValue(i,k)
            mult.SetValue(i,full.count(k))
        arrays.append((knots,mult))
    return Geom_BSplineSurface(poles,arrays[0][0],arrays[1][0],arrays[0][1],arrays[1][1],row['degree_u'],row['degree_v'],False,False)


def reconstruct_face(row):
    if row.get('kind')=='plane': return face_from_profile(row['profile'])
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace,BRepBuilderAPI_MakeWire,BRepBuilderAPI_MakeEdge
    from OCP.BRepLib import BRepLib
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.Geom2d import Geom2d_Line
    from OCP.gp import gp_Pnt2d,gp_Dir2d
    surface=reconstruct_surface(row)
    if not row.get('boundary'):
        face=BRepBuilderAPI_MakeFace(surface,2e-6).Face()
    else:
        wire=BRepBuilderAPI_MakeWire()
        for a,b in zip(row['boundary'],row['boundary'][1:]):
            if a==b: continue
            curve=Geom2d_Line(gp_Pnt2d(*a),gp_Dir2d(b[0]-a[0],b[1]-a[1]))
            wire.Add(BRepBuilderAPI_MakeEdge(curve,surface,0.,math.dist(a,b)).Edge())
        if not wire.IsDone(): raise ValueError('Invalid trim wire')
        face=BRepBuilderAPI_MakeFace(surface,wire.Wire(),True).Face()
        BRepLib.BuildCurves3d_s(face)
    if not BRepCheck_Analyzer(face).IsValid(): raise ValueError('Invalid decoded B-spline face')
    return face


def cadkit_check_surfaces(path,rows):
    """Independent check covers surface headers and B-spline control points.

    Cadkit does NOT decode type 25/26 trim/knots or B-spline surface semantics.
    """
    import json,cadkit
    doc=json.loads(cadkit.read(Path(path).read_bytes()).to_json())
    entities=doc['models'][0]['entities']
    if len(entities)!=len(rows): raise ValueError('Independent surface group count mismatch')
    count=0
    for row,entity in zip(rows,entities):
        expected=18 if row.get('kind')=='plane' else 24
        if entity['props'].get('dgn.type')!=expected or entity['kind']['type']!='group':
            raise ValueError('Independent surface header mismatch')
        if expected==18: continue
        poles=[c['kind']['control_points'] for c in entity['kind']['children'] if c['props'].get('dgn.type')==21]
        if len(poles)!=len(row['poles']): raise ValueError('Independent pole row count mismatch')
        for source,decoded in zip(row['poles'],poles):
            if len(source)!=len(decoded): raise ValueError('Independent pole count mismatch')
            for p,q in zip(source,decoded):
                if math.dist(p,[q[k] for k in ('x','y','z')])>1e-9:
                    raise ValueError('Independent pole coordinate mismatch')
                count+=1
    return dict(reader='cadkit 0.5.4',surface_headers=len(rows),control_points_checked=count,
                knots_and_trim_semantics_checked=False,planar_geometry_independently_checked=False,
                surface_semantics_checked=False,warnings=doc['warnings'])
