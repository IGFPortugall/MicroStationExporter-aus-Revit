"""Solid, metadata and negative DGN tests with analytic IFC geometry."""

import copy
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"pyrevit"/"DgnBridge.extension"/"lib"))
from dgnbridge.ifc_test import run_ifc_test, match_products, verify_metadata, shape_metrics
from dgnbridge.ifc_attributes import parameter_properties, port_frame

AVAILABLE = importlib.util.find_spec("ifcopenshell") is not None and importlib.util.find_spec("OCP") is not None


@unittest.skipUnless(AVAILABLE,"Install requirements-ifc-test.txt for the IFC tests")
class IfcSolidTests(unittest.TestCase):
    def setUp(self):
        from ifc_fixtures import control_case
        base=ROOT/".test-tmp"
        base.mkdir(exist_ok=True)
        self.temp=tempfile.TemporaryDirectory(dir=base)
        self.addCleanup(self.temp.cleanup)
        self.folder=Path(self.temp.name)
        self.case=control_case(self.folder)
        self.output=self.folder/"checked"

    def run_case(self):
        return run_ifc_test(self.case["package"],self.case["ifc"],self.case["mapping"],self.output,ROOT/"assets"/"seed3d.dgn")

    def test_analytic_pipe_bend_and_rotated_wall_are_true_solids(self):
        report=self.run_case()
        self.assertTrue(report["geometry_passed"],report["geometry"])
        self.assertEqual([r["solid_count"] for r in report["geometry"]],[1,1,1])
        self.assertTrue(all(r["all_solid_shells_closed"] for r in report["geometry"]))
        self.assertTrue(all(r["volume_error_m3"]<1e-8 for r in report["geometry"]))
        self.assertTrue(report["geometry"][0]["curved_surfaces_preserved"])
        self.assertTrue(report["geometry"][1]["curved_surfaces_preserved"])
        self.assertTrue(report["geometry"][2]["within_source_bounds"])
        self.assertEqual(report["metadata"]["parameter_values"],9)
        self.assertEqual(report["metadata"]["connectors"],4)
        self.assertEqual(report["metadata"]["graph_edges"],2)
        self.assertEqual(report["metadata"]["native_ifc_physical_relations"],1)
        self.assertTrue(report["metadata"]["individual_parameter_properties_equal"])
        self.assertEqual(report["metadata"]["port_orientation_checked"],4)
        self.assertEqual(report["dgn"]["conclusion"],"unsupported_brep")
        self.assertFalse(report["dgn"]["mesh_fallback_used"])
        self.assertFalse(report["dgn"]["native_dgn_solids_created"])
        self.assertEqual(report["ifc_schema_issues"],[])
        self.assertEqual(report["dgn"]["attempts"][1]["outcome"],"no_geometry_written")
        self.assertEqual(list(self.output.glob("*.dgn")),[])

    def test_open_surface_is_not_claimed_as_solid(self):
        import ifcopenshell
        f=ifcopenshell.open(str(self.case["ifc"]))
        p=f.by_guid(self.case["products"][0]["ifc_guid"])
        coords=f.createIfcCartesianPointList3D([[0.,0.,0.],[1.,0.,0.],[0.,1.,0.]])
        face=f.createIfcTriangulatedFaceSet(coords,None,False,[[1,2,3]],None)
        p.Representation.Representations[0].Items=[face]
        p.Representation.Representations[0].RepresentationType="Tessellation"
        f.write(str(self.case["ifc"]))
        report=self.run_case()
        self.assertFalse(report["geometry_passed"])
        self.assertFalse(report["geometry"][0]["true_solids"])
        self.assertEqual(report["geometry"][0]["solid_count"],0)

    def test_wrong_volume_and_position_are_reported(self):
        data=json.loads(self.case["mapping"].read_text(encoding="utf-8"))
        data["source_solids"]["pipe"]["volume_m3"]=123.
        data["source_solids"]["pipe"]["bounds_mm"]=[[0.,0.,0.],[1.,1.,1.]]
        self.case["mapping"].write_text(json.dumps(data),encoding="utf-8")
        report=self.run_case()
        self.assertFalse(report["geometry_passed"])
        self.assertFalse(report["geometry"][0]["volume_matches"])
        self.assertFalse(report["geometry"][0]["within_source_bounds"])

    def test_missing_owner_mapping_fails(self):
        import ifcopenshell
        mapping=json.loads(self.case["mapping"].read_text(encoding="utf-8"))
        mapping["elements"][0]["ifc_guid"]=ifcopenshell.guid.new()
        self.case["mapping"].write_text(json.dumps(mapping),encoding="utf-8")
        with self.assertRaisesRegex(ValueError,"owner mapping"):
            self.run_case()
        self.assertTrue((self.output/"failure.json").exists())

    def test_source_package_tampering_fails(self):
        with (self.case["package"]/"elements.jsonl").open("a",encoding="utf-8") as f:
            f.write(" ")
        with self.assertRaisesRegex(ValueError,"Checksum mismatch"):
            self.run_case()
        self.assertFalse(self.output.exists())

    def test_absent_ids_cannot_accidentally_match_single_product(self):
        import ifcopenshell
        file=ifcopenshell.open(str(self.case["ifc"]))
        for row in self.case["products"][1:]:
            file.remove(file.by_guid(row["ifc_guid"]))
        with self.assertRaisesRegex(ValueError,"owner mapping"):
            match_products(file,dict(elements=[dict(key="wrong",ifc_guid=ifcopenshell.guid.new())]))

    def test_existing_results_are_not_overwritten(self):
        self.output.mkdir()
        marker=self.output/"keep.txt"
        marker.write_text("keep")
        with self.assertRaises(FileExistsError):
            self.run_case()
        self.assertEqual(marker.read_text(),"keep")

    def test_missing_part_of_multisolid_element_fails(self):
        data=json.loads(self.case["mapping"].read_text(encoding="utf-8"))
        data["source_solids"]["pipe"]["solid_count"]=2
        self.case["mapping"].write_text(json.dumps(data),encoding="utf-8")
        report=self.run_case()
        self.assertFalse(report["geometry"][0]["solid_count_matches"])
        self.assertFalse(report["geometry"][0]["geometry_passed"])

    def test_solid_with_loose_face_is_not_a_complete_solid_result(self):
        import io
        from OCP.BRep import BRep_Builder
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
        from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
        from OCP.BRepTools import BRepTools
        from OCP.TopoDS import TopoDS_Compound
        from OCP.gp import gp_Pln
        compound=TopoDS_Compound()
        builder=BRep_Builder()
        builder.MakeCompound(compound)
        builder.Add(compound,BRepPrimAPI_MakeBox(1.,1.,1.).Shape())
        builder.Add(compound,BRepBuilderAPI_MakeFace(gp_Pln(),2.,3.,2.,3.).Face())
        stream=io.BytesIO()
        BRepTools.Write_s(compound,stream)
        metrics=shape_metrics(stream.getvalue().decode())
        self.assertEqual(metrics["solid_count"],1)
        self.assertEqual(metrics["faces_outside_solids"],1)
        self.assertFalse(metrics["true_solids"])

    def test_parameter_properties_keep_null_zero_and_scope(self):
        params=[dict(selection_key="instance:a",name="Mass",scope="instance",status="unset",value=None),
                dict(selection_key="type:a",name="Mass",scope="type",status="value",value=0)]
        groups,mapping=parameter_properties(dict(parameters=params))
        self.assertIsNone(groups["DgnBridge_Instance"][mapping[0]["property_name"]])
        self.assertEqual(groups["DgnBridge_Type"][mapping[1]["property_name"]],0)
        self.assertNotEqual(mapping[0]["property_name"],mapping[1]["property_name"])

    def test_mirrored_port_is_explicit_and_parallel_axes_rejected(self):
        port=dict(axis_x=[1.,0.,0.],axis_y=[0.,-1.,0.],axis_z=[0.,0.,1.])
        self.assertTrue(port_frame(port)["mirrored"])
        self.assertFalse(port_frame(port)["exact"])
        with self.assertRaisesRegex(ValueError,"not orthogonal"):
            port_frame(dict(port,axis_z=[1.,0.,0.]))


if __name__=="__main__":
    unittest.main()
