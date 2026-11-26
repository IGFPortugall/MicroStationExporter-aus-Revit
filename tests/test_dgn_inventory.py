"""External reference and negative controls for misleading solid classification."""
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'pyrevit'/'DgnBridge.extension'/'lib'))
from dgnbridge.dgn_inventory import inspect_structure
from dgnbridge.dgn_v7_solids import write_file
from dgnbridge.dgn_solid_study import control_solids

REFERENCE = ROOT/'tests'/'fixtures'/'bentley'/'Solidmodeling.dgn'


class DgnInventoryTests(unittest.TestCase):
    def test_bentley_extended_elements_are_not_misreported_as_smartsolids(self):
        self.assertEqual(hashlib.sha256(REFERENCE.read_bytes()).hexdigest(),
                         'f965ad826cd74f33b908399c6be4bc64aad75720de9c6769477864d1223281be')
        report = inspect_structure(REFERENCE)
        model = report['models'][0]
        self.assertEqual(model['top_level_elements'], 61)
        self.assertEqual(model['solid_headers'], 9)
        self.assertEqual(model['surface_headers'], 1)
        self.assertEqual(model['extended_elements_requiring_decoder'], 17)
        self.assertTrue(any(r['kind'] == 170 and r['bytes'] > 0 for r in report['auxiliary_records']))
        self.assertFalse(report['native_brep_semantics_verified'])
        self.assertTrue(report['reader_warnings'])

    def test_truncated_reference_cannot_pass_as_an_empty_model(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'truncated.dgn'
            path.write_bytes(REFERENCE.read_bytes()[:1024])
            with self.assertRaises((ValueError, RuntimeError)):
                inspect_structure(path)

    def test_analytic_headers_are_counted_without_asserting_target_acceptance(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'controls.dgn'
            write_file(path, ROOT/'assets'/'seed_v7_3d.dgn', control_solids()[0])
            report = inspect_structure(path)
            self.assertEqual(report['models'][0]['solid_headers'], 10)
            self.assertEqual(report['models'][0]['cone_headers'], 1)
            self.assertFalse(report['microstation_acceptance'])


if __name__ == '__main__':
    unittest.main()
