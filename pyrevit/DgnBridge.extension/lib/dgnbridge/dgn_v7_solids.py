"""Experimental ISFF/V7 capped projections, revolutions and right cones (metres).

Format references: public Intergraph ISFF, types 3, 4, 15, 16, 19 and 23;
GDAL v3.11.0 dgnwrite.cpp / dgnhelp.cpp (MIT). Not a general BRep writer.
"""

import math
import hashlib
from pathlib import Path
import struct

UOR_PER_METRE = 1000000
GRID_METRES = 1.0 / UOR_PER_METRE
SEED_SHA256 = "97c2f00ee6ea96873b7d16e5e898b4850e3d35448299d7d9d37e7d1792b56896"


def add(a, b):
    return tuple(x + y for x, y in zip(a, b))


def sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def mul(a, s):
    return tuple(x * s for x in a)


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def unit(a):
    size = math.sqrt(dot(a, a))
    if not math.isfinite(size) or size < 1e-12:
        raise ValueError("Invalid direction")
    return mul(a, 1.0/size)


def int32(value):
    value = int(value) & 0xffffffff
    return struct.pack("<HH", value >> 16, value & 65535)


def vax(value):
    if not math.isfinite(value):
        raise ValueError("Nonfinite VAX coordinate")
    if value == 0:
        return bytes(8)
    fraction, exponent = math.frexp(abs(value))
    exponent += 128
    if not 1 <= exponent <= 255:
        raise ValueError("Coordinate outside VAX D range")
    bits = (int(value < 0) << 63) | (exponent << 55) | int((2*fraction-1) * (1 << 55))
    return struct.pack("<4H", *(bits >> shift & 65535 for shift in (48, 32, 16, 0)))


def quaternion(x, y):
    x, y = unit(x), unit(y)
    if abs(dot(x, y)) > 1e-9:
        raise ValueError("Nonorthogonal arc frame")
    z = cross(x, y)
    m = [[x[i], y[i], z[i]] for i in range(3)]
    trace = sum(m[i][i] for i in range(3))
    if trace > 0:
        s = math.sqrt(trace+1)*2
        q = [s/4, (m[2][1]-m[1][2])/s, (m[0][2]-m[2][0])/s, (m[1][0]-m[0][1])/s]
    else:
        i = max(range(3), key=lambda j: m[j][j])
        j, k = (i+1) % 3, (i+2) % 3
        s = math.sqrt(1+m[i][i]-m[j][j]-m[k][k])*2
        q = [(m[k][j]-m[j][k])/s, 0., 0., 0.]
        q[i+1], q[j+1], q[k+1] = s/4, (m[j][i]+m[i][j])/s, (m[k][i]+m[i][k])/s
    return b"".join(int32(round(value * ((1 << 31)-1))) for value in (q[0], -q[1], -q[2], -q[3]))


def line(points):
    points = [tuple(float(x) for x in p) for p in points]
    if not 2 <= len(points) <= 60 or any(len(p) != 3 for p in points):
        raise ValueError("Line string requires 2..60 3D points")
    return dict(kind="line", points=points)


def arc(center, radius, x=(1.,0.,0.), y=(0.,1.,0.), start=0., sweep=math.tau):
    if not math.isfinite(radius) or radius <= 0 or not 1e-9 < abs(sweep) <= math.tau:
        raise ValueError("Invalid circle/arc")
    quaternion(x, y)
    return dict(kind="arc", center=tuple(center), radius=radius, x=unit(x), y=unit(y), start=start, sweep=sweep)


def endpoints(primitive):
    if primitive["kind"] == "line":
        return primitive["points"][0], primitive["points"][-1]
    return tuple(add(primitive["center"], mul(add(mul(primitive["x"], math.cos(t)), mul(primitive["y"], math.sin(t))), primitive["radius"]))
                 for t in (primitive["start"], primitive["start"]+primitive["sweep"]))


def transform(primitive, point_fn, vector_fn):
    if primitive["kind"] == "line":
        return line([point_fn(p) for p in primitive["points"]])
    return arc(point_fn(primitive["center"]), primitive["radius"], vector_fn(primitive["x"]), vector_fn(primitive["y"]), primitive["start"], primitive["sweep"])


def vertices(profile):
    result = []
    for primitive in profile:
        result.extend(primitive["points"][:-1] if primitive["kind"] == "line" else [endpoints(primitive)[0]])
    return result


def check_profile(profile):
    if not 1 <= len(profile) <= 256:
        raise ValueError("Invalid boundary count")
    for previous, following in zip(profile, profile[1:] + profile[:1]):
        delta = sub(endpoints(previous)[1], endpoints(following)[0])
        if math.sqrt(dot(delta, delta)) > 1e-8:
            raise ValueError("Open projection/revolution profile")


def projection(profile, displacement):
    check_profile(profile)
    if math.sqrt(dot(displacement, displacement)) < 1e-8:
        raise ValueError("Zero projection depth")
    top = [transform(p, lambda v: add(v, displacement), lambda v: v) for p in profile]
    rules = [line([p, add(p, displacement)]) for p in vertices(profile)]
    return dict(method=0, boundary_count=len(profile), primitives=profile+top+rules)


def rotate(v, axis, angle):
    return add(add(mul(v, math.cos(angle)), mul(cross(axis, v), math.sin(angle))), mul(axis, dot(axis, v)*(1-math.cos(angle))))


def revolution(profile, origin, axis, angle):
    check_profile(profile)
    if not 1e-6 <= abs(angle) <= math.pi:
        raise ValueError("Prototype accepts revolutions up to 180 degrees")
    axis = unit(axis)
    point_fn = lambda p: add(origin, rotate(sub(p, origin), axis, angle))
    top = [transform(p, point_fn, lambda v: rotate(v, axis, angle)) for p in profile]
    rules = []
    for p in vertices(profile):
        center = add(origin, mul(axis, dot(sub(p, origin), axis)))
        radial = sub(p, center)
        radius = math.sqrt(dot(radial, radial))
        if radius < 1e-8:
            raise ValueError("Profile touches revolution axis")
        x = unit(radial)
        rules.append(arc(center, radius, x, cross(axis, x), sweep=angle))
    return dict(method=1, boundary_count=len(profile), primitives=profile+top+rules)


def annulus_halves(center, outer, inner, x=(1.,0.,0.), y=(0.,1.,0.)):
    if not 0 < inner < outer:
        raise ValueError("Invalid hollow circular profile")
    result = []
    for start in (0., math.pi):
        a = arc(center, outer, x, y, start, math.pi)
        b = arc(center, inner, x, y, start+math.pi, -math.pi)
        result.append([a, line([endpoints(a)[1], endpoints(b)[0]]), b, line([endpoints(b)[1], endpoints(a)[0]])])
    return result


def cone(start,end,r0,r1):
    axis=unit(sub(end,start))
    if min(r0,r1)<=0 or not all(math.isfinite(r) for r in (r0,r1)):
        raise ValueError("Prototype requires positive cone end radii")
    base=(1.,0.,0.) if abs(axis[0])<.8 else (0.,1.,0.)
    x=unit(cross(base,axis))
    return dict(method="cone",start=tuple(start),end=tuple(end),r0=r0,r1=r1,x=x,y=cross(axis,x))


def primitive_bounds(p):
    if p["kind"] == "line":
        points = p["points"]
        return [[min(v[i] for v in points) for i in range(3)], [max(v[i] for v in points) for i in range(3)]]
    r = p["radius"]
    spans = [r*math.hypot(p["x"][i], p["y"][i]) for i in range(3)]
    return [sub(p["center"], spans), add(p["center"], spans)]


def merge_bounds(bounds):
    return [[min(b[0][i] for b in bounds) for i in range(3)], [max(b[1][i] for b in bounds) for i in range(3)]]


def header(kind, payload, bounds, group, level=1, component=False, class_id=0, attribute_offset=None):
    raw = bytearray(36) + payload
    if len(raw) % 2 or len(raw) > 768 or len(raw) < 48 or not 1 <= group <= 65535:
        raise ValueError("Invalid V7 record size/group")
    raw[0], raw[1] = level | (128 if component else 0), kind
    struct.pack_into("<H", raw, 2, len(raw)//2-2)
    for i, coordinate in enumerate(list(bounds[0])+list(bounds[1])):
        n = math.floor(coordinate*UOR_PER_METRE) if i < 3 else math.ceil(coordinate*UOR_PER_METRE)
        if not -(1 << 31) <= n < (1 << 31):
            raise ValueError("V7 coordinate range exceeded (about +/- 2147 m)")
        raw[4+i*4:8+i*4] = int32(n ^ 0x80000000)
    struct.pack_into("<HHH", raw, 28, group, ((len(raw) if attribute_offset is None else attribute_offset)-32)//2,
                     class_id | (0x0800 if attribute_offset is not None else 0))
    raw[35] = 3
    return bytes(raw)


def encode_primitive(p, group, rule=False):
    if p["kind"] == "line":
        points = p["points"]
        payload = b"" if len(points) == 2 else struct.pack("<H", len(points))
        for point in points:
            for v in point:
                n = round(v*UOR_PER_METRE)
                if not -(1 << 31) <= n < (1 << 31):
                    raise ValueError("V7 point coordinate overflow")
                payload += int32(n)
        kind = 3 if len(points) == 2 else 4
    else:
        full = abs(p["sweep"]-math.tau) < 1e-12 and abs(p["start"]) < 1e-12
        kind = 15 if full else 16
        payload = b""
        if not full:
            start = round(math.degrees(p["start"] % math.tau)*360000)
            sweep = round(abs(math.degrees(p["sweep"]))*360000)
            if p["sweep"] < 0:
                sweep |= 0x80000000
            payload = int32(start) + int32(sweep)
        payload += vax(p["radius"]*UOR_PER_METRE)*2 + quaternion(p["x"], p["y"])
        payload += b"".join(vax(v*UOR_PER_METRE) for v in p["center"])
    return header(kind, payload, primitive_bounds(p), group, component=True, class_id=4 if rule else 0)


def encode_solid(solid, group):
    if solid["method"] == "cone":
        payload=struct.pack("<H",1 if abs(solid["r0"]-solid["r1"])<1e-12 else 5)+quaternion(solid["x"],solid["y"])
        for center,radius in ((solid["start"],solid["r0"]),(solid["end"],solid["r1"])):
            payload+=b"".join(vax(v*UOR_PER_METRE) for v in center)+vax(radius*UOR_PER_METRE)
        bounds=merge_bounds([primitive_bounds(arc(solid[key],solid[radius],solid["x"],solid["y"])) for key,radius in (("start","r0"),("end","r1"))])
        return header(23,payload,bounds,group)
    nb = solid["boundary_count"]
    if solid["method"] not in (0, 1) or len(solid["primitives"]) <= 2*nb:
        raise ValueError("Invalid native solid description")
    children = [encode_primitive(p, group, i >= 2*nb) for i, p in enumerate(solid["primitives"])]
    words = sum(len(c)//2 for c in children)+6
    if words > 65535:
        raise ValueError("V7 native solid description too large")
    payload = struct.pack("<HHBB", words, len(children), solid["method"], nb-1) + bytes(8)
    root = header(19, payload, merge_bounds([primitive_bounds(p) for p in solid["primitives"]]), group,
                  component=True, attribute_offset=42)
    return root+b"".join(children)


def file_bytes(seed_path, solids):
    source = Path(seed_path).read_bytes()
    if hashlib.sha256(source).hexdigest() != SEED_SHA256:
        raise ValueError("Unexpected V7 seed checksum")
    if source[:4] not in (b"\xc8\x09\xfe\x02", b"\x08\x09\xfe\x02") or not source[1214] & 0x40:
        raise ValueError("Expected GDAL 3D V7 seed")
    size = (struct.unpack_from("<H", source, 2)[0]+2)*2
    tcb = bytearray(source[:size])
    tcb[1112:1116], tcb[1116:1120] = int32(1000), int32(UOR_PER_METRE//1000)
    tcb[1120:1124], tcb[1240:1264] = b"m mm", bytes(24)
    return bytes(tcb)+b"".join(encode_solid(solid, group) for group, solid in solids)+b"\xff\xff"


def write_file(path, seed_path, solids):
    data = file_bytes(seed_path, solids)
    with Path(path).open("xb") as stream:
        stream.write(data)
    return len(data)
