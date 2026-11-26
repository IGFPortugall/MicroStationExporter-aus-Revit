"""Actual DGN V8 round trips and failure cases using two independent readers."""

import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pyrevit" / "DgnBridge.extension" / "lib"))

from dgnbridge.package import PackageWriter, read_json
from dgnbridge.cadkit_export import build_document, export_dgn, read_payload, verify_roundtrip


def fixture(parent, errors=False, metadata_only=False):
    a = dict(key="host", source_key="document", unique_id="host_uid", element_id=1, name="T\u00fcr \U0001f6aa", category=dict(id=-2, name="T\u00fcren"),
             link_path=[], parameters=[dict(selection_key="instance:guid:1", scope="instance", name="Pr\u00fcftext", status="value",
                                           value="M\u00fcller \U0001f6aa / \u00b3 " * 800, display_value="M\u00fcller \U0001f6aa / \u00b3 " * 800)],
             connectors=[dict(key="host:1", owner_key="host", id=1, origin_mm=[-500., 1200., 3500.], axis_z=[0., 0., -1.],
                              references=[dict(element_key="link", connector_key="link:2", relation="physical")])])
    b = dict(key="link", source_key="other", unique_id="link_uid", element_id=1, name="Linked", category=dict(id=-3, name="Pipes"),
             link_path=["placement_1"], source_to_host_mm=[[-1,0,0,10000],[0,1,0,0],[0,0,1,0],[0,0,0,1]],
             parameters=[dict(selection_key="instance:guid:1", scope="instance", name="Pr\u00fcftext", status="missing")],
             connectors=[dict(key="link:2", owner_key="link", id=2, origin_mm=[-500., 1200., 3500.], axis_z=[0., 0., 1.],
                              references=[dict(element_key="host", connector_key="host:1", relation="physical"),
                                          dict(element_key="outside", connector_key="outside:9", relation="logical")])])
    g = dict(element_key="host", representation="tessellated_preview_not_brep", complete=True,
             meshes=[dict(vertices_mm=[[-500.,1200.,3500.],[-300.,1200.,3500.],[-500.,1600.,3500.],[-500.,1200.,4000.]],
                          triangles=[[0,2,1],[0,1,3],[1,2,3],[2,0,3],[0,0,0]], material=dict(rgb=[80,150,200]))],
             source_solids=[dict(volume_mm3=6666666.6667)], curves=[])
    h = copy.deepcopy(g)
    h["element_key"] = "link"
    for p in h["meshes"][0]["vertices_mm"]:
        p[0] = 10000. - p[0]
    if metadata_only:
        h["meshes"] = []
        h["complete"] = False
    writer = PackageWriter(str(parent))
    writer.add(a, g)
    writer.add(b, h)
    writer.finish(dict(issues=[dict(severity="error", code="unsupported_link", message="Nested link")] if errors else [], limitations=[]))
    return Path(writer.path)


class DgnTests(unittest.TestCase):
    def setUp(self):
        base = ROOT / ".test-tmp"
        base.mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=base)
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.package = fixture(self.folder)
        self.output = self.folder / "DGN mit Leerzeichen und \u00dc.dgn"
        self.seed = ROOT / "assets" / "seed3d.dgn"

    def test_real_dgn_geometry_unicode_parameters_ports_and_graph(self):
        import cadkit
        report = export_dgn(self.package, self.output, self.seed)
        self.assertEqual(self.output.read_bytes()[:8], bytes.fromhex("d0cf11e0a1b11ae1"))
        self.assertEqual(report["counts"]["triangles"], 8)
        self.assertEqual(report["counts"]["removed_degenerate_triangles"], 2)
        self.assertEqual(report["counts"]["connections"], 2)
        self.assertEqual(report["counts"]["linked_elements"], 1)
        self.assertFalse(report["native_solids_created"])
        self.assertFalse(report["native_connectors_created"])
        self.assertEqual(report["microstation_acceptance"], "not_tested")
        self.assertEqual(report["independent_check"]["triangle_shapes"], 8)
        cells = list(cadkit.read(self.output.read_bytes()).entities())
        payloads = [read_payload(e) for e in cells]
        original = [json.loads(x) for x in (self.package / "elements.jsonl").read_text(encoding="utf-8").splitlines()]
        for record in original:
            exported = next(p for p in payloads if p.get("key") == record["key"])
            self.assertEqual(exported["parameters"], record["parameters"])
            self.assertEqual(exported["connectors"], record["connectors"])
        metadata = next(p for p in payloads if p.get("schema") == "dgnbridge.dgn.0.2")
        self.assertEqual(metadata["connections"], read_json(str(self.package / "connections.json")))
        link = next(e for e in cells if read_payload(e).get("key") == "link")
        vertices = link["kind"]["children"][0]["kind"]["children"][0]["kind"]["vertices"]
        self.assertAlmostEqual(vertices[0]["position"]["x"], 10.5)

    def test_missing_geometry_keeps_metadata_cell(self):
        folder = self.folder / "other"
        folder.mkdir()
        package = fixture(folder, metadata_only=True)
        report = export_dgn(package, self.output, self.seed)
        self.assertEqual(report["metadata_only_elements"], ["link"])
        self.assertEqual(report["counts"]["elements"], 2)

    def test_input_checksum_failure_never_publishes(self):
        with (self.package / "elements.jsonl").open("a", encoding="utf-8") as f:
            f.write(" ")
        with self.assertRaisesRegex(ValueError, "Checksum mismatch"):
            export_dgn(self.package, self.output, self.seed)
        self.assertFalse(self.output.exists())

    def test_preparation_errors_never_publish(self):
        folder = self.folder / "other"
        folder.mkdir()
        with self.assertRaisesRegex(ValueError, "Preparation contains errors"):
            export_dgn(fixture(folder, errors=True), self.output, self.seed)
        self.assertFalse(self.output.exists())

    def test_no_overwrite_of_existing_output(self):
        self.output.write_bytes(b"existing customer file")
        with self.assertRaisesRegex(ValueError, "already exists"):
            export_dgn(self.package, self.output, self.seed)
        self.assertEqual(self.output.read_bytes(), b"existing customer file")

    def test_triangle_limit_is_not_silent_truncation(self):
        with patch("dgnbridge.cadkit_export.MAX_TRIANGLES", 1):
            with self.assertRaisesRegex(ValueError, "triangle limit"):
                export_dgn(self.package, self.output, self.seed)
        self.assertFalse(self.output.exists())

    def test_independent_check_failure_never_publishes(self):
        with patch("dgnbridge.cadkit_export.verify_independent", side_effect=ValueError("test reader failure")):
            with self.assertRaisesRegex(ValueError, "test reader failure"):
                export_dgn(self.package, self.output, self.seed)
        self.assertFalse(self.output.exists())
        self.assertFalse(Path(str(self.output) + ".report.json").exists())

    def test_roundtrip_detects_attribute_corruption(self):
        import cadkit
        doc, _ = build_document(self.package)
        seed = cadkit.V8Seed(self.seed.read_bytes())
        data = seed.prepare_document(cadkit.Document.from_json(json.dumps(doc))).to_dgn(seed)
        changed = copy.deepcopy(doc)
        changed["models"][0]["entities"][0]["attributes"][1]["value"] = "wrong owner"
        with self.assertRaisesRegex(ValueError, "Attribute/JSON"):
            verify_roundtrip(changed, data)


if __name__ == "__main__":
    unittest.main()
