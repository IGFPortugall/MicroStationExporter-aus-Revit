"""Local native DGN study, deliberately separate from the faceted production UI."""

import hashlib
import json
import math
from pathlib import Path

from .dgn_v7_solids import line, projection, revolution, annulus_halves, cone, write_file
from .dgn_v7_check import inspect_file
from .dgn_v7_ifc import analytic_product, UnsupportedGeometry, split_polygons


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save_json(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")


def control_solids():
    result, cases = [], []
    outer = [(-1.5,0.),(1.5,0.),(1.5,2.8),(-1.5,2.8),(-1.5,0.)]
    inner = [(-.45,.8),(.45,.8),(.45,2.),(-.45,2.),(-.45,.8)]
    wall = [projection([line([(6.,x,z) for x,z in polygon])],(.2,0.,0.)) for polygon in split_polygons([outer,inner])]
    pipe = [projection(p, (0.,0.,1.5)) for p in annulus_halves((0.,0.,0.), .1, .08)]
    bend = [revolution(p, (2.,0.,0.), (0.,1.,0.), math.pi/2) for p in annulus_halves((2.4,0.,0.), .05, .04)]
    opposite = [revolution(p, (4.,0.,0.), (0.,1.,0.), -math.pi/2) for p in annulus_halves((4.4,0.,0.), .05, .04)]
    definitions = [("Hohlrohr",pipe,math.pi*(.1**2-.08**2)*1.5),
                   ("Hohlbogen_positiv",bend,math.pi*(.05**2-.04**2)*.4*math.pi/2),
                   ("Hohlbogen_negativ",opposite,math.pi*(.05**2-.04**2)*.4*math.pi/2),
                   ("Wand_mit_Oeffnung",wall,(3*2.8-.9*1.2)*.2),
                   ("Geneigter_Kegelstumpf",[cone((8.,0.,0.),(8.1,.2,.3),.05,.03)],math.pi*math.sqrt(.14)*(.05**2+.05*.03+.03**2)/3)]
    for group, (name, solids, volume) in enumerate(definitions, 1):
        result.extend((group, s) for s in solids)
        cases.append(dict(group=group, name=name, expected_volume_m3=volume, expected_native_parts=len(solids)))
    return result, cases


def compare_groups(report, cases):
    results = []
    for case in cases:
        rows = [r for r in report["elements"] if r["group"] == case["group"]]
        actual = sum(r["volume_m3"] for r in rows)
        expected = case["expected_volume_m3"]
        difference = abs(actual-expected)
        if not rows or difference > max(1e-9, expected*0.001):
            raise ValueError("DGN volume differs from source: " + case.get("name", str(case["group"])))
        if len(rows) != case["expected_native_parts"]:
            raise ValueError("Native body part lost")
        bounds = [[min(r["bounds_mm"][0][i] for r in rows) for i in range(3)],
                  [max(r["bounds_mm"][1][i] for r in rows) for i in range(3)]]
        bound_error, ifc_difference = None, None
        if case.get("ifc_bounds_mm"):
            bound_error = max(abs(bounds[j][i]-case["ifc_bounds_mm"][j][i]) for j in range(2) for i in range(3))
            if bound_error > 0.005:
                raise ValueError("DGN bounds differ from analytic IFC source")
            ifc_difference = abs(actual-case["ifc_volume_m3"])/case["ifc_volume_m3"]
            if ifc_difference > 1e-5 and abs(actual-case["ifc_volume_m3"]) > 1e-9:
                raise ValueError("DGN volume differs from analytic IFC source")
        if case.get("expected_bounds_mm"):
            expected_bounds = case["expected_bounds_mm"]
            if any(bounds[0][i] < expected_bounds[0][i]-.5 or bounds[1][i] > expected_bounds[1][i]+.5 for i in range(3)):
                raise ValueError("DGN geometry outside Revit source bounds")
        results.append(dict(**case, native_parts=len(rows), volume_m3=actual, relative_volume_error=difference/expected,
                            ifc_relative_volume_error=ifc_difference,ifc_max_bound_error_mm=bound_error,bounds_mm=bounds))
    return results


def run_study(output, seed_path, package=None, source_ifc=None, mapping_file=None):
    output = Path(output)
    if any((package,source_ifc,mapping_file)) and not all((package,source_ifc,mapping_file)):
        raise ValueError("Provide package, IFC and mapping together")
    output.mkdir(exist_ok=False)
    try:
        solids, cases = control_solids()
        candidate = output/"controls.candidate.dgn"
        write_file(candidate, seed_path, solids)
        controls, shapes = inspect_file(candidate)
        controls["cases"] = compare_groups(controls, cases)
        controls["hole_probes"] = check_control_holes(shapes, controls)
        candidate.rename(output/"native_controls_v7.dgn")
        controls["sha256"] = digest(output/"native_controls_v7.dgn")
        save_json(output/"controls_report.json", controls)
        result = dict(status="controls_passed", controls=controls, customer_delivery_ready=False,
                      dgn_version="V7", microstation_10_17_tested=False, native_carf_connectors=False,
                      attributes_in_native_dgn=False,
                      scope="Experimental analytic sweeps, cones and verified analytic BRep decomposition; no general B-spline/SmartSolid writer")
        if package:
            result["source"] = run_source(output, seed_path, package, source_ifc, mapping_file)
            result["status"] = "partial_source_geometry" if result["source"]["unsupported"] else "source_geometry_passed"
            from .dgn_inventory import inspect_structure, transfer_status
            result['brep_transfer'] = transfer_status(result['source'])
            geometry = result['source'].get('mixed_geometry') or result['source'].get('geometry')
            if geometry:
                inventory = inspect_structure(output/geometry['file'])
                save_json(output/'dgn_structure.json', inventory)
                result['brep_transfer']['structure_report'] = 'dgn_structure.json'
        save_json(output/"report.json", result)
        return result
    except Exception as exc:
        save_json(output/"FAILED.json", dict(message=str(exc), customer_delivery_ready=False))
        raise


def check_control_holes(shapes, report):
    from OCP.BRepClass3d import BRepClass3d_SolidClassifier
    from OCP.TopAbs import TopAbs_IN, TopAbs_ON
    from OCP.TopoDS import TopoDS
    from OCP.gp import gp_Pnt
    probes = [(1,(0.,0.,.75),False),(1,(.09,0.,.75),True),
              (2,(2.+.4/math.sqrt(2),0.,-.4/math.sqrt(2)),False),
              (2,(2.+.445/math.sqrt(2),0.,-.445/math.sqrt(2)),True),
              (3,(4.+.4/math.sqrt(2),0.,.4/math.sqrt(2)),False),
              (3,(4.+.445/math.sqrt(2),0.,.445/math.sqrt(2)),True),
              (4,(6.1,0.,1.4),False),(4,(6.1,1.,1.4),True),
              (5,(8.05,.1,.15),True),(5,(8.,1.,0.),False)]
    for group, point, expected in probes:
        inside = any(BRepClass3d_SolidClassifier(TopoDS.Solid(shape), gp_Pnt(*point), 1e-6).State() in (TopAbs_IN,TopAbs_ON)
                     for row, shape in zip(report["elements"], shapes) if row["group"] == group)
        if inside != expected:
            raise ValueError("Void/material probe failed for group " + str(group))
    return dict(passed=len(probes), cavity_and_material=True, positive_and_negative_bends=True)


def run_source(output, seed_path, package, source_ifc, mapping_file):
    import ifcopenshell
    from .ifc_test import match_products, inspect_product
    from .package import validate_package
    package = Path(package)
    validation = validate_package(str(package))
    if validation:
        raise ValueError("Source package validation failed: " + repr(validation))
    mapping = json.loads(Path(mapping_file).read_text(encoding="utf-8"))
    records = [json.loads(line) for line in (package/"elements.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    edges = json.loads((package/"connections.json").read_text(encoding="utf-8"))
    if not 1 <= len(records) <= 12 or {r["key"] for r in records} != {r["key"] for r in mapping["elements"]}:
        raise ValueError("Study requires matching small IFC test package (1..12 elements)")
    file = ifcopenshell.open(str(source_ifc))
    products = match_products(file, mapping)
    solids, cases, unsupported, owners, surface_fallbacks = [], [], [], [], []
    brep_sources = {}
    for group, record in enumerate(records, 1):
        key = record["key"]
        data = None
        try:
            recognition = None
            try:
                parts = analytic_product(file, products[key])
                baseline, data = inspect_product(file, products[key], output/(key+".ifc_reference.brep"))
            except UnsupportedGeometry:
                items = [i for r in products[key].Representation.Representations if r.RepresentationIdentifier=="Body" for i in r.Items]
                if not items or any(not i.is_a("IfcAdvancedBrep") for i in items):
                    raise
                from .dgn_brep import recognize_brep
                baseline, data = inspect_product(file, products[key], output/(key+".ifc_reference.brep"))
                parts, recognition = recognize_brep(data)
            ref = mapping["source_solids"][key]
            if not baseline["true_solids"]:
                raise ValueError("Analytic IFC source is not a valid closed solid")
            if ref.get("solid_count") is not None and baseline["solid_count"]!=ref["solid_count"]:
                raise ValueError("IFC reference lost a source BRep body")
            cases.append(dict(group=group,key=key,name=record.get("name"),element_id=record.get("element_id"),
                              expected_volume_m3=ref["volume_m3"],expected_bounds_mm=ref.get("bounds_mm"),expected_native_parts=len(parts),
                              ifc_volume_m3=baseline["volume_m3"],ifc_bounds_mm=baseline["bounds_mm"],source_body_count=baseline["solid_count"],
                              brep_recognition=recognition,ifc_reorient_shells_used=baseline["reorient_shells_used"]))
            if recognition:
                brep_sources[group]=(data,recognition)
            solids.extend((group, part) for part in parts)
            owners.append(dict(key=key,graphic_group=group,native_parts=len(parts)))
        except UnsupportedGeometry as exc:
            entry=dict(key=key,element_id=record.get("element_id"),name=record.get("name"),reason=str(exc),
                       body_diagnostics=getattr(exc,"body_diagnostics",None))
            owner=dict(key=key,graphic_group=None,native_parts=0)
            if data:
                from .dgn_bspline_study import run_transition_study
                try:
                    fallback=run_transition_study(output,seed_path,data,'surface_element_'+str(record['element_id']))
                    fallback['key']=key
                    surface_fallbacks.append(fallback)
                    entry['surface_study_file']=fallback['file']
                    owner['surface_study_file']=fallback['file']
                    owner['surface_study_body_groups']=[r['body_index']+1 for r in fallback['bodies']]
                except UnsupportedGeometry as surface_error:
                    entry['surface_study_unavailable']=str(surface_error)
            unsupported.append(entry)
            owners.append(owner)
    metadata = dict(records=records,connections=edges,owners=owners,unsupported=unsupported,
                    original_manifest=json.loads((package/"manifest.json").read_text(encoding="utf-8")),
                    source_ifc_sha256=digest(source_ifc),mapping_sha256=digest(mapping_file),
                    storage="Sidecar only; not DGN attributes or native CARF objects")
    metadata_path = output/"source_metadata.json"
    save_json(metadata_path, metadata)
    reread = json.loads(metadata_path.read_text(encoding="utf-8"))
    if reread != metadata:
        raise ValueError("Source metadata changed on disk")
    result = dict(source_elements=len(records), exported_elements=len(cases), unsupported=unsupported,
                  surface_fallbacks=surface_fallbacks,
                  metadata=dict(file=metadata_path.name, sha256=digest(metadata_path),
                                parameters=sum(len(r["parameters"]) for r in records),
                                connectors=sum(len(r["connectors"]) for r in records),connections=len(edges),
                                exact_json_readback=True, embedded_in_dgn=False), customer_delivery_ready=False)
    if solids:
        candidate = output/"source.candidate.dgn"
        write_file(candidate, seed_path, solids)
        report, shapes = inspect_file(candidate)
        report["cases"] = compare_groups(report, cases)
        from .dgn_brep import verify_readback
        for case in report["cases"]:
            if case["group"] in brep_sources:
                data,recognition=brep_sources[case["group"]]
                source_shapes=[shape for row,shape in zip(report["elements"],shapes) if row["group"]==case["group"]]
                case["brep_readback_difference"]=verify_readback(data,source_shapes,recognition)
        candidate.rename(output/"native_source_subset_v7.dgn")
        report["file"] = "native_source_subset_v7.dgn"
        report["sha256"] = digest(output/report["file"])
        result["geometry"] = report
        if surface_fallbacks:
            result['mixed_geometry']=combine_surface_fallbacks(output,output/report['file'],surface_fallbacks,len(records)+1)
            metadata['mixed_dgn_surface_owners']=result['mixed_geometry']['surface_owners']
            save_json(metadata_path,metadata)
            if json.loads(metadata_path.read_text(encoding='utf-8'))!=metadata:
                raise ValueError('Mixed source metadata changed on disk')
            result['metadata']['sha256']=digest(metadata_path)
    return result


def combine_surface_fallbacks(output,native_path,fallbacks,next_group):
    """One experimental file; keep surface bodies out of the native-solid count."""
    import struct,cadkit
    data=Path(native_path).read_bytes()
    expected_native=len(json.loads(cadkit.read(data).to_json())['models'][0]['entities'])+sum(f['native_solid_parts'] for f in fallbacks)
    combined=bytearray(data[:-2])
    owners=[]
    for fallback in fallbacks:
        part=bytearray((output/fallback['file']).read_bytes())
        if part[:1536]!=data[:1536]: raise ValueError('Surface file coordinate system differs')
        group_map={r['body_index']+1:next_group+i for i,r in enumerate(fallback['bodies'])}
        next_group+=len(group_map)
        pos=1536
        while part[pos:pos+2]!=b'\xff\xff':
            size=4+2*struct.unpack_from('<H',part,pos+2)[0]
            if size<36 or pos+size>len(part): raise ValueError('Invalid surface file record')
            group=struct.unpack_from('<H',part,pos+28)[0]
            struct.pack_into('<H',part,pos+28,group_map[group])
            pos+=size
        combined.extend(part[1536:-2])
        owners.append(dict(key=fallback['key'],graphic_groups=list(group_map.values()),representation='mixed_solids_and_surfaces'))
    combined.extend(b'\xff\xff')
    parsed=json.loads(cadkit.read(bytes(combined)).to_json())
    entities=parsed['models'][0]['entities']
    native_count=sum(e['props'].get('dgn.type') in (19,23) for e in entities)
    surface_count=sum(e['props'].get('dgn.type') in (18,24) for e in entities)
    if native_count!=expected_native or surface_count!=sum(f['native_bspline_surfaces']+f['native_planar_surfaces'] for f in fallbacks):
        raise ValueError('Combined file lost solids/surfaces')
    target=output/'native_source_with_surfaces_v7.dgn'
    with target.open('xb') as f: f.write(combined)
    return dict(file=target.name,bytes=len(combined),sha256=digest(target),surface_owners=owners,
                native_solid_parts=native_count,native_surface_parts=surface_count,
                all_elements_are_native_solids=False,customer_delivery_ready=False,
                attributes_embedded=False,native_carf_connectors=False,microstation_acceptance=False)
