"""Native surface round trips, trim sense, corruption and honest solid reporting."""
import copy
import io
from pathlib import Path
import struct
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'pyrevit/DgnBridge.extension/lib'))
from dgnbridge.dgn_bspline import write_surfaces,read_surfaces,reconstruct_surface,reconstruct_face,surface_definition,cadkit_check_surfaces
from dgnbridge.dgn_bspline_study import run_transition_study,check_shell,edge_incidence,write_checkpoint
from dgnbridge.dgn_brep import explore,read_brep
from OCP.TopAbs import TopAbs_FACE
from dgnbridge.dgn_v7_solids import int32
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace,BRepBuilderAPI_NurbsConvert
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
from OCP.BRepTools import BRepTools


def patch():
    return dict(degree_u=3,degree_v=1,
                poles=[[[u*.1,-30.+v*.2,480.+(u%2)*.05*v] for u in range(5)] for v in range(2)],
                knots_u=[0.]*4+[.4]+[1.]*4,knots_v=[0.,0.,1.,1.],
                boundary=[[0.,0.],[1.,0.],[1.,1.],[.5,.8],[0.,1.],[0.,0.]])


class BSplineTests(unittest.TestCase):
    def setUp(self):
        base=ROOT/'.test-tmp'
        base.mkdir(exist_ok=True)
        self.temp=tempfile.TemporaryDirectory(dir=base)
        self.addCleanup(self.temp.cleanup)
        self.folder=Path(self.temp.name)
        self.path=self.folder/'surface.dgn'
        self.seed=ROOT/'assets/seed_v7_3d.dgn'

    def test_real_trimmed_nonuniform_surface_and_independent_control_points(self):
        source=patch()
        write_surfaces(self.path,self.seed,[(7,source)])
        decoded=read_surfaces(self.path)[0]
        self.assertEqual(decoded['group'],7)
        self.assertEqual(decoded['degree_u'],3)
        for a,b in zip(source['boundary'],decoded['boundary']):
            for x,y in zip(a,b): self.assertAlmostEqual(x,y,8)
        a,b=reconstruct_surface(source),reconstruct_surface(decoded)
        self.assertLess(max(a.Value(u/16.,v/16.).Distance(b.Value(u/16.,v/16.)) for u in range(17) for v in range(17)),1e-6)
        self.assertTrue(BRepCheck_Analyzer(reconstruct_face(decoded)).IsValid())
        independent=cadkit_check_surfaces(self.path,[decoded])
        self.assertEqual(independent['control_points_checked'],10)
        self.assertFalse(independent['surface_semantics_checked'])

    def test_missing_trim_or_wrong_trim_sense_rejected(self):
        write_surfaces(self.path,self.seed,[(1,patch())])
        data=bytearray(self.path.read_bytes())
        struct.pack_into('<H',data,1536+32,0)
        self.path.write_bytes(data)
        with self.assertRaisesRegex(ValueError,'trim sense'): read_surfaces(self.path)

    def test_description_and_knot_corruption_rejected(self):
        write_surfaces(self.path,self.seed,[(1,patch())])
        original=self.path.read_bytes()
        data=bytearray(original)
        data[1536+36:1536+40]=int32(1)
        self.path.write_bytes(data)
        with self.assertRaisesRegex(ValueError,'description'): read_surfaces(self.path)
        data=bytearray(original)
        data[1536+58+36:1536+58+40]=int32(-1)
        self.path.write_bytes(data)
        with self.assertRaisesRegex(ValueError,'knots'): read_surfaces(self.path)

    def test_missing_pole_record_and_extra_bytes_rejected(self):
        write_surfaces(self.path,self.seed,[(1,patch())])
        original=self.path.read_bytes()
        self.path.write_bytes(original[:-12]+b'\xff\xff')
        with self.assertRaises(ValueError): read_surfaces(self.path)
        self.path.write_bytes(original+b'junk')
        with self.assertRaisesRegex(ValueError,'after DGN'): read_surfaces(self.path)

    def test_boundary_continuations_preserve_all_vertices(self):
        row=patch()
        row['boundary']=[[i/100.,0.] for i in range(101)]+[[1.,1.],[0.,1.],[0.,0.]]
        write_surfaces(self.path,self.seed,[(1,row)])
        self.assertEqual(len(read_surfaces(self.path)[0]['boundary']),104)
        self.assertEqual(cadkit_check_surfaces(self.path,read_surfaces(self.path))['surface_headers'],1)

    def test_coordinate_overflow_and_open_boundary_are_not_written(self):
        for field in ('poles','boundary'):
            row=patch()
            if field=='poles': row['poles'][0][0][0]=3000.
            else: row['boundary'][-1]=[.2,.2]
            with self.assertRaises(ValueError): write_surfaces(self.path,self.seed,[(1,row)])
            self.assertFalse(self.path.exists())

    def test_closed_source_still_reports_surfaces_not_native_solid(self):
        shape=BRepBuilderAPI_NurbsConvert(BRepPrimAPI_MakeBox(.2,.3,.4).Shape()).Shape()
        buffer=io.BytesIO()
        BRepTools.Write_s(shape,buffer)
        report=run_transition_study(self.folder,self.seed,buffer.getvalue().decode(),'box')
        self.assertEqual(report['native_bspline_surfaces'],6)
        self.assertTrue(report['all_source_bodies_locally_reconstructed'])
        self.assertFalse(report['native_solid_for_whole_element'])
        self.assertFalse(report['customer_delivery_ready'])
        self.assertEqual(report['closed_brep_checkpoints'],1)
        check=report['bodies'][0]['local_shell_check']['checkpoint']
        saved=self.folder/check['file']
        self.assertTrue(saved.exists())
        self.assertGreater(check['topology']['edges'],0)
        self.assertTrue(check['topology']['all_regular_edges_used_twice'])
        self.assertFalse(check['native_dgn_solid'])
        self.assertFalse(check['attributes_embedded'])
        self.assertEqual(check['metrics']['solid_count'],1)
        self.assertAlmostEqual(check['metrics']['volume_m3'],.024,10)
        from dgnbridge.dgn_inventory import inspect_structure,transfer_status
        inventory=inspect_structure(self.folder/report['file'])
        self.assertEqual(inventory['models'][0]['surface_headers'],6)
        self.assertEqual(inventory['models'][0]['solid_headers'],0)
        report['key']='test_nurbs_box'
        transfer=transfer_status(dict(surface_fallbacks=[report]))
        self.assertEqual(transfer['status'],'blocked_missing_native_brep_writer')
        self.assertEqual(transfer['closed_brep_candidates'][0]['sha256'],check['sha256'])
        self.assertEqual(transfer['closed_brep_candidates'][0]['key'],'test_nurbs_box')
        self.assertEqual(transfer['native_brep_bodies_written'],0)
        original=saved.read_bytes()
        with self.assertRaises(FileExistsError):
            write_checkpoint(saved,read_brep(original.decode('utf-8')))
        self.assertEqual(saved.read_bytes(),original)

    def test_open_shell_cannot_publish_closed_checkpoint(self):
        shape=BRepPrimAPI_MakeBox(.2,.3,.4).Shape()
        faces=list(explore(shape,TopAbs_FACE))[:-1]
        target=self.folder/'open.closed.brep'
        check=check_shell(shape,faces,checkpoint_path=target)
        self.assertFalse(check['passed'])
        self.assertGreater(check['free_edges'],0)
        self.assertFalse(target.exists())

    def test_wrong_body_cannot_publish_closed_checkpoint(self):
        source=BRepPrimAPI_MakeBox(.2,.3,.4).Shape()
        different=BRepPrimAPI_MakeBox(.2,.3,.5).Shape()
        target=self.folder/'wrong.closed.brep'
        check=check_shell(source,list(explore(different,TopAbs_FACE)),checkpoint_path=target)
        self.assertFalse(check['passed'])
        self.assertFalse(target.exists())

    def test_periodic_seam_counts_both_face_uses(self):
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
        check=edge_incidence(BRepPrimAPI_MakeCylinder(.1,.2).Shape())
        self.assertTrue(check['all_regular_edges_used_twice'])
        self.assertEqual(check['nonmanifold_edges'],0)

    def test_source_trim_survives_extraction_and_no_overwrite(self):
        face=reconstruct_face(patch())
        row=surface_definition(face)
        self.assertLess(min(p[1] for p in row['boundary'] if abs(p[0]-.5)<1e-8),.81)
        write_surfaces(self.path,self.seed,[(1,row)])
        original=self.path.read_bytes()
        with self.assertRaises(FileExistsError): write_surfaces(self.path,self.seed,[(1,row)])
        self.assertEqual(self.path.read_bytes(),original)
