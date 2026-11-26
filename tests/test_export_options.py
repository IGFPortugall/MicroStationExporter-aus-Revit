"""Guards against wrong parameter scopes and unintended output paths."""

import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pyrevit", "DgnBridge.extension", "lib"))
from dgnbridge.export_options import export_destination, parameter_matches, selection_error


class ExportOptionsTests(unittest.TestCase):
    def test_same_named_local_parameters_stay_separate(self):
        a = dict(key="instance:local:a:1", name="Kennung", scope="instance", document_key="a")
        b = dict(a, key="instance:local:b:1", document_key="b")
        sources = {"a": "Architektur", "b": "Labor"}
        self.assertTrue(parameter_matches(a, "Kennung Architektur", source_names=sources))
        self.assertFalse(parameter_matches(b, "Kennung Architektur", source_names=sources))
        self.assertFalse(parameter_matches(a, "", "type", sources))

    def test_destination_rejects_path_escape_and_reserved_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("../other", "..\\other", "C:\\other", "CON", "AUX.dgn", "a:b", "a.", ""):
                with self.subTest(name=name), self.assertRaises(ValueError):
                    export_destination(tmp, name)
            self.assertEqual(export_destination(tmp, "Bogen"), os.path.join(tmp, "Bogen.dgn"))

    def test_existing_dgn_or_report_prevents_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            for filename in ("a.dgn", "b.dgn.report.json"):
                with open(os.path.join(tmp, filename), "w") as handle:
                    handle.write("existing")
            for name in ("a", "b"):
                with self.assertRaises(ValueError):
                    export_destination(tmp, name)

    def test_no_parameters_is_valid_but_empty_model_and_large_selection_are_not(self):
        self.assertIsNone(selection_error(1000, 0))
        self.assertIsNone(selection_error(1000, 250))
        self.assertIsNotNone(selection_error(1000, 251))
        self.assertIsNotNone(selection_error(0, 10))


if __name__ == "__main__":
    unittest.main()
