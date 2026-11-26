"""B-spline transition experiment: complete element geometry, not a DGN solid.

Analytic bodies remain native solids; a mixed planar/B-spline body is a set
of native surfaces. Reconstructing a closed OCP shell does not change that
DGN classification or establish MicroStation/CARF acceptance.
"""
import hashlib
import io
import json
import math
from pathlib import Path

from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepBuilderAPI import BRepBuilderAPI_Sewing,BRepBuilderAPI_MakeSolid
from OCP.BRepLib import BRepLib
from OCP.BRep import BRep_Tool
from OCP.BRepTools import BRepTools
from OCP.TopExp import TopExp
from OCP.collections import IndexedDataMap_TopoDS_Shape_List_TopoDS_Shape_TopTools_ShapeMapHasher
from OCP.GeomAbs import GeomAbs_Plane,GeomAbs_BSplineSurface
from OCP.TopAbs import TopAbs_SOLID,TopAbs_FACE,TopAbs_SHELL,TopAbs_EDGE
from OCP.TopoDS import TopoDS

from .dgn_brep import read_brep,explore,recognize_body,profile_from_face,difference_check,translated
from .dgn_v7_solids import write_file
from .dgn_v7_check import inspect_file,metrics
from .dgn_v7_ifc import UnsupportedGeometry
from .dgn_bspline import surface_definition,write_surfaces,read_surfaces,reconstruct_surface,reconstruct_face,cadkit_check_surfaces


def check_surface_samples(face,row):
    original=BRepAdaptor_Surface(TopoDS.Face(face)).BSpline()
    decoded=reconstruct_surface(row)
    u0,u1,v0,v1=original.Bounds()
    error=max(original.Value(u0+(u1-u0)*u/32.,v0+(v1-v0)*v/16.).Distance(decoded.Value(u/32.,v/16.))
              for u in range(33) for v in range(17))
    if error>1e-6: raise ValueError('B-spline surface deviation exceeds 0.001 mm')
    return dict(surface_samples=561,maximum_deviation_mm=error*1000.)


def edge_incidence(shape):
    """Count face uses, including both occurrences of a periodic seam edge."""
    edges=IndexedDataMap_TopoDS_Shape_List_TopoDS_Shape_TopTools_ShapeMapHasher()
    TopExp.MapShapesAndAncestors_s(shape,TopAbs_EDGE,TopAbs_FACE,edges)
    counts=[]
    degenerate=0
    for i in range(1,edges.Extent()+1):
        if BRep_Tool.Degenerated_s(TopoDS.Edge(edges.FindKey(i))):
            degenerate+=1
        else:
            counts.append(edges.FindFromIndex(i).Extent())
    return dict(edges=edges.Extent(),degenerate_edges=degenerate,
                free_edges=sum(n==1 for n in counts),nonmanifold_edges=sum(n!=2 for n in counts),
                all_regular_edges_used_twice=bool(counts) and all(n==2 for n in counts))


def write_checkpoint(path,solid):
    """Persist a locally closed BRep, never advertise it as a DGN solid."""
    path=Path(path)
    if path.exists(): raise FileExistsError(str(path))
    buffer=io.BytesIO()
    BRepTools.Write_s(solid,buffer)
    data=buffer.getvalue()
    # Validate serialized bytes before publishing the artifact.
    decoded=read_brep(data.decode('utf-8'))
    measured=metrics(decoded)
    topology=edge_incidence(decoded)
    if measured['solid_count']!=1 or not topology['all_regular_edges_used_twice']:
        raise ValueError('BRep checkpoint must contain one closed manifold solid')
    expected=metrics(solid)['volume_m3']
    relative_error=abs(measured['volume_m3']-expected)/expected
    if relative_error>1e-10: raise ValueError('BRep checkpoint volume changed on serialization')
    bounds=measured['bounds_mm']
    delta=[-(bounds[0][i]+bounds[1][i])/2000. for i in range(3)]
    comparison=difference_check(translated(solid,delta),[translated(decoded,delta)],2e-6)
    with path.open('xb') as f: f.write(data)
    return dict(file=path.name,sha256=hashlib.sha256(data).hexdigest(),bytes=len(data),
                format='OpenCascade BRep',units='metres',metrics=measured,topology=topology,
                readback_difference=comparison,readback_relative_volume_error=relative_error,
                derived_from='decoded_dgn_surfaces',native_dgn_solid=False,
                attributes_embedded=False,native_carf_connectors=False)


def check_shell(source,faces,tolerance=2e-6,checkpoint_path=None):
    # This is a local geometry check, NOT a conversion of the DGN surfaces to a solid.
    sewing=BRepBuilderAPI_Sewing(tolerance)
    for face in faces: sewing.Add(face)
    sewing.Perform()
    sewed=sewing.SewedShape()
    shells=[sewed] if sewed.ShapeType()==TopAbs_SHELL else list(explore(sewed,TopAbs_SHELL))
    if len(shells)!=1 or sewing.NbFreeEdges() or sewing.NbMultipleEdges():
        return dict(passed=False,free_edges=sewing.NbFreeEdges(),multiple_edges=sewing.NbMultipleEdges(),shells=len(shells),tolerance_mm=tolerance*1000.)
    solid=BRepBuilderAPI_MakeSolid(TopoDS.Shell(shells[0])).Solid()
    BRepLib.OrientClosedSolid_s(solid)
    measured=metrics(solid)
    if not measured['true_solids']:
        return dict(passed=False,reason='Decoded surfaces did not form a valid positive solid',metrics=measured)
    bounds=measured['bounds_mm']
    delta=[-(bounds[0][i]+bounds[1][i])/2000. for i in range(3)]
    try:
        check=difference_check(translated(source,delta),[translated(solid,delta)],tolerance)
        expected=metrics(source)['volume_m3']
        error=abs(measured['volume_m3']-expected)/expected
        if error>1e-5:
            return dict(passed=False,reason='Transition shell volume error exceeds tolerance',
                        metrics=measured,relative_volume_error=error,tolerance_mm=tolerance*1000.)
        topology=edge_incidence(solid)
        if not topology['all_regular_edges_used_twice']:
            return dict(passed=False,reason='Sewn shell is not a closed manifold',topology=topology)
        result=dict(passed=True,metrics=measured,difference=check,tolerance_mm=tolerance*1000.,
                    relative_volume_error=error,topology=topology)
        if checkpoint_path is not None: result['checkpoint']=write_checkpoint(checkpoint_path,solid)
        return result
    except UnsupportedGeometry as exc:
        return dict(passed=False,reason=str(exc),metrics=measured,tolerance_mm=tolerance*1000.)


def run_transition_study(folder,seed,data,stem):
    folder=Path(folder)
    bodies=list(explore(read_brep(data),TopAbs_SOLID))
    solids,surfaces,origins,body_rows=[],[],[],[]
    spline_count=0
    for index,body in enumerate(bodies):
        try:
            parts,check=recognize_body(body)
            solids.extend((index+1,part) for part in parts)
            body_rows.append(dict(body_index=index,representation='native_analytic_solids',parts=len(parts),recognition=check))
        except UnsupportedGeometry:
            first=len(surfaces)
            for face in explore(body,TopAbs_FACE):
                face=TopoDS.Face(face)
                kind=BRepAdaptor_Surface(face).GetType()
                if kind==GeomAbs_BSplineSurface:
                    definition=surface_definition(face)
                    spline_count+=1
                elif kind==GeomAbs_Plane:
                    definition=dict(kind='plane',profile=profile_from_face(face))
                else:
                    raise UnsupportedGeometry('Surface fallback requires planar/non-rational B-spline faces only')
                surfaces.append((index+1,definition))
                origins.append(face)
            body_rows.append(dict(body_index=index,representation='native_surfaces_not_dgn_solid',
                                  first_surface=first,surface_count=len(surfaces)-first))
    if not spline_count: raise UnsupportedGeometry('No B-spline surfaces in this candidate')
    analytic=folder/(stem+'.analytic.candidate.dgn')
    patches=folder/(stem+'.surfaces.candidate.dgn')
    combined=folder/(stem+'.candidate.dgn')
    target=folder/(stem+'.dgn')
    if target.exists(): raise ValueError('Surface study output already exists')
    write_file(analytic,seed,solids)
    native_report,native_shapes=inspect_file(analytic) if solids else (dict(elements=[]),[])
    write_surfaces(patches,seed,surfaces)
    decoded=read_surfaces(patches)
    if len(decoded)!=len(origins): raise ValueError('Surface count changed')
    independent=cadkit_check_surfaces(patches,decoded)
    faces=[reconstruct_face(row) for row in decoded]
    samples=[check_surface_samples(face,row) for face,row in zip(origins,decoded) if row.get('kind')!='plane']
    for body_row,body in zip(body_rows,bodies):
        index=body_row['body_index']
        if body_row['representation']=='native_surfaces_not_dgn_solid':
            start=body_row['first_surface']
            decoded_faces=faces[start:start+body_row['surface_count']]
            checkpoint=folder/(stem+'.body_'+str(index)+'.closed.brep')
            body_row['strict_shell_check']=check_shell(body,decoded_faces,checkpoint_path=checkpoint)
            source_tolerance=max(BRep_Tool.Tolerance_s(TopoDS.Edge(e)) for e in explore(body,TopAbs_EDGE))
            body_row['source_maximum_edge_tolerance_mm']=source_tolerance*1000.
            # Record the strict failure. A source already tolerating >2 micrometres
            # may be checked at 0.02 mm, never beyond this explicit study ceiling.
            body_row['local_shell_check']=body_row['strict_shell_check']
            if not body_row['strict_shell_check']['passed'] and 2e-6<source_tolerance<=2e-5:
                body_row['local_shell_check']=check_shell(body,decoded_faces,2e-5,checkpoint_path=checkpoint)
            body_row['dgn_solid_status']='unsupported_general_brep_representation'
        else:
            parts=[s for r,s in zip(native_report['elements'],native_shapes) if r['group']==index+1]
            bounds=metrics(body)['bounds_mm']
            delta=[-(bounds[0][i]+bounds[1][i])/2000. for i in range(3)]
            body_row['readback_difference']=difference_check(translated(body,delta),[translated(p,delta) for p in parts],2e-6)
    # Preserve verified records byte-for-byte; only remove the second identical TCB.
    a,b=analytic.read_bytes(),patches.read_bytes()
    if a[:1536]!=b[:1536]: raise ValueError('Inconsistent DGN units')
    mixed=a[:-2]+b[1536:]
    with combined.open('xb') as f: f.write(mixed)
    import cadkit
    reread=json.loads(cadkit.read(mixed).to_json())
    kinds=[e['props'].get('dgn.type') for e in reread['models'][0]['entities']]
    if len(kinds)!=len(solids)+len(surfaces) or kinds.count(24)!=spline_count:
        raise ValueError('Mixed DGN lost a solid or surface record')
    shell_checks=[r['local_shell_check'] for r in body_rows if r['representation']=='native_surfaces_not_dgn_solid']
    report=dict(status='experimental_geometry_with_surfaces',file=target.name,bytes=len(mixed),
                sha256=hashlib.sha256(mixed).hexdigest(),source_bodies=len(bodies),bodies=body_rows,
                native_solid_parts=len(solids),native_bspline_surfaces=spline_count,native_planar_surfaces=len(surfaces)-spline_count,
                bspline_samples=samples,independent_reader=independent,
                native_solid_for_whole_element=False,customer_delivery_ready=False,microstation_acceptance=False,
                closed_brep_checkpoints=sum('checkpoint' in c for c in shell_checks),
                attributes_embedded=False,native_carf_connectors=False,
                all_source_bodies_locally_reconstructed=all(c['passed'] for c in shell_checks),
                limitation='Mixed native solids and surfaces; trimmed UV boundaries are polylines sampled to 0.0002 mm. Not a MicroStation SmartSolid. Attributes and connectors remain in source_metadata.json.')
    report_path=folder/(stem+'.report.json')
    with report_path.open('x',encoding='utf-8') as f: json.dump(report,f,indent=2,ensure_ascii=False)
    combined.rename(target)
    analytic.unlink()
    patches.unlink()
    return report
