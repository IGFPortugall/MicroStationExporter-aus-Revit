"""BRep recognition and real DGN readback: solid differences, holes and frames."""

import io
import math
from pathlib import Path
import struct
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'pyrevit/DgnBridge.extension/lib'))
from OCP.BRep import BRep_Builder
from OCP.BRepTools import BRepTools
from OCP.BRepPrimAPI import BRepPrimAPI_MakeTorus, BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakeCone, BRepPrimAPI_MakeBox, BRepPrimAPI_MakeSphere, BRepPrimAPI_MakePrism
from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform, BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeFace
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from OCP.TopoDS import TopoDS_Compound
from OCP.gp import gp_Ax2,gp_Pnt,gp_Dir,gp_Trsf,gp_Vec
from dgnbridge.dgn_brep import recognize_brep,recognize_body,verify_readback,difference_check,translated,boolean,local_reconstruction
from dgnbridge.dgn_v7_ifc import UnsupportedGeometry
from dgnbridge.dgn_v7_solids import file_bytes,cone
from dgnbridge.dgn_v7_check import inspect_file,read_solids


def serialized(shape):
    buffer=io.BytesIO()
    BRepTools.Write_s(shape,buffer)
    return buffer.getvalue().decode('utf-8')


def compound(shapes):
    result=TopoDS_Compound()
    builder=BRep_Builder()
    builder.MakeCompound(result)
    for shape in shapes: builder.Add(result,shape)
    return result


class BrepDgnTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.output=Path(self.temp.name)/'native.dgn'

    def tearDown(self):
        self.temp.cleanup()

    def roundtrip(self,shape):
        data=serialized(shape)
        parts,recognition=recognize_brep(data)
        self.output.write_bytes(file_bytes(ROOT/'assets/seed_v7_3d.dgn',[(1,p) for p in parts]))
        report,shapes=inspect_file(self.output)
        compared=verify_readback(data,shapes,recognition)
        self.assertTrue(all(c['passed'] for c in compared))
        return report,recognition

    def test_hollow_bend_keeps_bore(self):
        outer=BRepPrimAPI_MakeTorus(.4,.05,math.pi/3).Shape()
        inner=BRepPrimAPI_MakeTorus(.4,.04,math.pi/3).Shape()
        shape=boolean(BRepAlgoAPI_Cut,outer,inner)
        report,recognition=self.roundtrip(shape)
        self.assertEqual(len(recognition),1)
        self.assertEqual(report['native_solids'],2)
        self.assertAlmostEqual(sum(r['volume_m3'] for r in report['elements']),math.pi*(.05**2-.04**2)*.4*math.pi/3,places=10)

    def test_mirrored_brep_surface_frame_at_large_world_coordinates(self):
        shape=BRepPrimAPI_MakeTorus(.08,.025,math.pi/2).Shape()
        mirror=gp_Trsf()
        mirror.SetMirror(gp_Ax2(gp_Pnt(0,0,0),gp_Dir(0,1,0)))
        reflected=BRepBuilderAPI_Transform(shape,mirror,True).Shape()
        moved=translated(reflected,(-55.1234567,-35.2345678,487.3456789))
        report,recognition=self.roundtrip(moved)
        self.assertEqual(report['native_solids'],1)
        self.assertEqual(recognition[0]['method'],'verified_circular_sweeps')

    def test_full_toroidal_ring_splits_into_closed_native_halves(self):
        report,recognition=self.roundtrip(BRepPrimAPI_MakeTorus(.04,.005).Shape())
        self.assertEqual(report['native_solids'],2)
        self.assertEqual(len(recognition),1)
        self.assertAlmostEqual(sum(r['volume_m3'] for r in report['elements']),2*math.pi**2*.04*.005**2,places=11)

    def test_multibody_fitting_retains_every_source_body(self):
        cylinder=BRepPrimAPI_MakeCylinder(.015,.02).Shape()
        taper=translated(BRepPrimAPI_MakeCone(.015,.009,.006).Shape(),(0.,0.,.02))
        polygon=BRepBuilderAPI_MakePolygon()
        for i in range(6): polygon.Add(gp_Pnt(.02*math.cos(i*math.pi/3),.02*math.sin(i*math.pi/3),0.))
        polygon.Close()
        prism=BRepPrimAPI_MakePrism(BRepBuilderAPI_MakeFace(polygon.Wire()).Face(),gp_Vec(0,0,.004)).Shape()
        bore=BRepPrimAPI_MakeCylinder(.006,.004).Shape()
        nut=translated(boolean(BRepAlgoAPI_Cut,prism,bore),(.05,0.,0.))
        report,recognition=self.roundtrip(compound([cylinder,taper,nut]))
        self.assertEqual(len(recognition),3)
        self.assertIn(23,report['dgn_native_types'])
        self.assertEqual(report['cadkit']['native_type_23'],1)
        self.assertFalse(report['cadkit']['cone_semantics_checked_by_reader'])

    def test_stepped_hollow_flange_and_lug(self):
        ring=boolean(BRepAlgoAPI_Cut,BRepPrimAPI_MakeCylinder(.065,.028).Shape(),BRepPrimAPI_MakeCylinder(.038,.028).Shape())
        tab=BRepPrimAPI_MakeBox(gp_Pnt(.06,-.007,.026),.025,.014,.002).Shape()
        shape=boolean(BRepAlgoAPI_Fuse,ring,tab)
        report,recognition=self.roundtrip(shape)
        self.assertGreater(report['native_solids'],1)
        self.assertEqual(recognition[0]['method'],'verified_layered_extrusion')

    def test_equal_volume_wrong_position_is_rejected(self):
        source=BRepPrimAPI_MakeCylinder(.02,.1).Shape()
        with self.assertRaisesRegex(UnsupportedGeometry,'difference'):
            difference_check(source,[translated(source,(.01,0.,0.))])

    def test_filled_hole_and_overlapping_parts_are_rejected(self):
        outer=BRepPrimAPI_MakeCylinder(.02,.1).Shape()
        ring=boolean(BRepAlgoAPI_Cut,outer,BRepPrimAPI_MakeCylinder(.01,.1).Shape())
        with self.assertRaisesRegex(UnsupportedGeometry,'difference'):
            difference_check(ring,[outer])
        with self.assertRaisesRegex(UnsupportedGeometry,'overlap'):
            difference_check(outer,[outer,outer])

    def test_unsupported_body_does_not_silently_publish_partial_element(self):
        source=compound([BRepPrimAPI_MakeBox(.1,.1,.1).Shape(),translated(BRepPrimAPI_MakeSphere(.02).Shape(),(.3,0.,0.))])
        with self.assertRaises(UnsupportedGeometry) as raised:
            recognize_brep(serialized(source))
        self.assertEqual(raised.exception.body_diagnostics['source_bodies'],2)
        self.assertEqual(raised.exception.body_diagnostics['recognized_bodies'],1)
        self.assertEqual(raised.exception.body_diagnostics['failures'][0]['source_body'],1)

    def test_loose_face_beside_solid_is_rejected(self):
        solid=BRepPrimAPI_MakeBox(.1,.1,.1).Shape()
        from OCP.gp import gp_Pln
        face=BRepBuilderAPI_MakeFace(gp_Pln(gp_Pnt(1,0,0),gp_Dir(0,0,1)),0.,1.,0.,1.).Face()
        with self.assertRaisesRegex(UnsupportedGeometry,'Invalid'):
            recognize_brep(serialized(compound([solid,face])))

    def test_native_cone_cap_flag_and_bounds_are_checked(self):
        original=file_bytes(ROOT/'assets/seed_v7_3d.dgn',[(1,cone((.1,.2,.3),(.2,.3,.4),.02,.01))])
        data=bytearray(original)
        struct.pack_into('<H',data,1536+36,0x8005)
        self.output.write_bytes(data)
        with self.assertRaisesRegex(ValueError,'uncapped'):
            read_solids(self.output)
        data=bytearray(original)
        data[1536+4:1536+28]=bytes(24)
        self.output.write_bytes(data)
        with self.assertRaisesRegex(ValueError,'bounds'):
            read_solids(self.output)

    def test_readback_missing_part_is_rejected(self):
        shape=boolean(BRepAlgoAPI_Cut,BRepPrimAPI_MakeTorus(.4,.05,math.pi/3).Shape(),BRepPrimAPI_MakeTorus(.4,.04,math.pi/3).Shape())
        data=serialized(shape)
        parts,recognition=recognize_brep(data)
        with self.assertRaisesRegex(ValueError,'omitted'):
            verify_readback(data,local_reconstruction(parts)[:-1],recognition)


if __name__=='__main__':
    unittest.main()
