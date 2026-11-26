"""Native format, analytic topology, cavities, placement and failure controls."""

import json
import math
from pathlib import Path
import struct
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"pyrevit"/"DgnBridge.extension"/"lib"))

from dgnbridge import dgn_v7_solids as writer
from dgnbridge.dgn_v7_check import inspect_file, read_solids, f64, reconstruct, metrics
from dgnbridge.dgn_v7_ifc import split_polygons, polygon_area, analytic_product, UnsupportedGeometry
from dgnbridge.dgn_solid_study import run_study, control_solids, compare_groups, check_control_holes

SEED = ROOT/"assets"/"seed_v7_3d.dgn"


class NativeDgnTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def file(self, solids):
        target = self.root/"test.dgn"
        target.write_bytes(writer.file_bytes(SEED, solids))
        return target

    def test_control_solids_have_cavities_and_both_bend_directions(self):
        solids, cases = control_solids()
        report, shapes = inspect_file(self.file(solids))
        checked = compare_groups(report, cases)
        self.assertEqual(report["native_solids"], 11)
        self.assertEqual(check_control_holes(shapes, report)["passed"], 10)
        self.assertLess(max(c["relative_volume_error"] for c in checked), 1e-10)
        self.assertTrue(all(r["all_solid_shells_closed"] for r in report["elements"]))
        self.assertTrue(any("GeomAbs_Torus" in r["surface_types"] for r in report["elements"]))
        self.assertTrue(any("GeomAbs_Cylinder" in r["surface_types"] for r in report["elements"]))
        self.assertFalse(report["microstation_acceptance"])

    def test_truncated_component_and_wrong_header_length_rejected(self):
        solids, _ = control_solids()
        path = self.file(solids[:1])
        original = path.read_bytes()
        path.write_bytes(original[:-16])
        with self.assertRaises(ValueError):
            read_solids(path)
        data = bytearray(original)
        struct.pack_into("<H", data, 1536+36, 1)
        path.write_bytes(data)
        with self.assertRaisesRegex(ValueError, "length"):
            read_solids(path)

    def test_wrong_bend_rule_direction_rejected(self):
        solids, _ = control_solids()
        path = self.file([solids[2]])
        data = bytearray(path.read_bytes())
        offset = 1536+50
        for _ in range(8):
            offset += 4+2*struct.unpack_from("<H", data, offset+2)[0]
        self.assertEqual(data[offset+1], 16)
        data[offset+41] ^= 128
        path.write_bytes(data)
        with self.assertRaisesRegex(ValueError, "axes or direction|sweep direction"):
            inspect_file(path)

    def test_filled_pipe_does_not_pass_hollow_volume(self):
        full = writer.projection([writer.arc((0.,0.,0.), .1)], (0.,0.,1.5))
        report, _ = inspect_file(self.file([(1,full)]))
        with self.assertRaisesRegex(ValueError, "volume"):
            compare_groups(report, [dict(group=1, expected_volume_m3=math.pi*(.1**2-.08**2)*1.5,expected_native_parts=1)])

    def test_known_vax_values_and_coordinate_overflow(self):
        self.assertEqual(writer.vax(1.), bytes.fromhex("8040000000000000"))
        self.assertEqual(f64(bytes.fromhex("80c0000000000000"),0), -1.)
        solid = writer.projection([writer.arc((3000.,0.,0.), .1)], (0.,0.,1.))
        with self.assertRaisesRegex(ValueError, "range|overflow"):
            writer.file_bytes(SEED,[(1,solid)])

    def test_open_profile_rejected(self):
        with self.assertRaisesRegex(ValueError, "Open"):
            writer.projection([writer.line([(0.,0.,0.),(1.,0.,0.)])],(0.,0.,1.))

    def test_tilted_frames_and_large_world_translation(self):
        for axis in ((1.,0.,0.),(0.,1.,0.),(0.,0.,1.),writer.unit((1.,2.,3.))):
            for angle in (.7,2.8,math.pi):
                x=writer.rotate((1.,0.,0.),axis,angle)
                y=writer.rotate((0.,1.,0.),axis,angle)
                z=writer.cross(x,y)
                center=(-55.1234567,-31.2345678,487.1234567)
                p=writer.projection([writer.arc(center,.1,x,y)],writer.mul(z,.8))
                report,_=inspect_file(self.file([(1,p)]))
                self.assertAlmostEqual(report["elements"][0]["volume_m3"],math.pi*.01*.8,delta=1e-7)

    def test_multiple_polygon_holes_keep_area(self):
        loops=[[(0.,0.),(4.,0.),(4.,3.),(0.,3.),(0.,0.)],
               [(1.,1.),(2.,1.),(2.,2.),(1.,2.),(1.,1.)],
               [(2.5,.5),(3.5,.5),(3.5,1.),(2.5,1.),(2.5,.5)]]
        parts=split_polygons(loops)
        self.assertAlmostEqual(sum(polygon_area(p) for p in parts),10.5)
        loops[2]=loops[1]
        with self.assertRaises(UnsupportedGeometry):
            split_polygons(loops)

    def test_existing_output_is_preserved(self):
        target=self.root/"existing.dgn"
        target.write_bytes(b"user file")
        solids,_=control_solids()
        with self.assertRaises(FileExistsError):
            writer.write_file(target,SEED,solids)
        self.assertEqual(target.read_bytes(),b"user file")
        with self.assertRaises(FileExistsError):
            run_study(self.root,SEED)

    def test_ifc_conversion_uses_all_placements_and_rejects_boolean(self):
        import ifcopenshell
        from ifc_fixtures import control_case
        fixture=control_case(self.root)
        file=ifcopenshell.open(str(fixture["ifc"]))
        for row in fixture["products"]:
            product=file.by_guid(row["ifc_guid"])
            if row["key"]=="wall":
                with self.assertRaises(UnsupportedGeometry):
                    analytic_product(file,product)
                continue
            solids=analytic_product(file,product)
            report,_=inspect_file(self.file([(1,s) for s in solids]))
            self.assertEqual(report["native_solids"],2)
            if row["key"]=="pipe":
                self.assertAlmostEqual(min(r["bounds_mm"][0][0] for r in report["elements"]),300.,places=5)
            else:
                self.assertAlmostEqual(max(r["bounds_mm"][1][2] for r in report["elements"]),1500.,places=5)

    def test_partial_source_study_preserves_metadata_for_omitted_objects(self):
        from ifc_fixtures import control_case
        fixture=control_case(self.root)
        report=run_study(self.root/"study",SEED,fixture["package"],fixture["ifc"],fixture["mapping"])
        self.assertEqual(report["status"],"partial_source_geometry")
        self.assertEqual(report["source"]["exported_elements"],2)
        self.assertFalse(report["source"]["metadata"]["embedded_in_dgn"])
        source=[json.loads(s) for s in (fixture["package"]/"elements.jsonl").read_text(encoding="utf-8").splitlines()]
        saved=json.loads((self.root/"study"/"source_metadata.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["records"],source)
        self.assertEqual([r for r in saved["owners"] if r["key"]=="wall"][0]["native_parts"],0)

    def test_ifc_revolution_without_angle_unit_is_rejected(self):
        import ifcopenshell
        from ifc_fixtures import control_case
        fixture=control_case(self.root)
        file=ifcopenshell.open(str(fixture["ifc"]))
        units=file.by_type("IfcUnitAssignment")[0]
        units.Units=[u for u in units.Units if u.UnitType!="PLANEANGLEUNIT"]
        product=[p for p in file.by_type("IfcBuildingElementProxy") if p.Name=="bend"][0]
        with self.assertRaisesRegex(UnsupportedGeometry,"plane-angle"):
            analytic_product(file,product)


if __name__=="__main__":
    unittest.main()
