"""Invariant tests for data that must survive a future DGN conversion."""

import copy
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pyrevit", "DgnBridge.extension", "lib"))

from dgnbridge.core import (aabb_intersects, connection_graph, determinant, element_key,
                            matrix_point, matrix_vector, oriented_triangle, port_key,
                            validate_selectors)
from dgnbridge.package import PackageWriter, file_digest, read_json, safe_path, validate_package, write_json


def element(key, peers=()):
    return {"key": key, "link_path": [], "parameters": [],
            "connectors": [{"key": port_key(key, 1), "owner_key": key, "id": 1,
                            "origin_mm": [0.0, 0.0, 0.0],
                            "references": [{"element_key": peer, "connector_key": port_key(peer, 1), "relation": "physical"} for peer in peers]}]}


def geometry(key):
    return {"element_key": key, "representation": "tessellated_preview_not_brep",
            "meshes": [{"vertices_mm": [[0., 0., 0.], [1., 0., 0.], [0., 1., 0.]], "triangles": [[0, 1, 2]]}]}


class IdentityTests(unittest.TestCase):
    def test_same_element_in_repeated_link_has_distinct_identity(self):
        self.assertNotEqual(element_key("doc", ["link_a"], "uid"), element_key("doc", ["link_b"], "uid"))

    def test_same_unique_id_in_different_document_is_distinct(self):
        self.assertNotEqual(element_key("doc_a", [], "uid"), element_key("doc_b", [], "uid"))

    def test_identity_is_delimiter_safe(self):
        self.assertNotEqual(element_key("a|b", [], "c"), element_key("a", [], "b|c"))

    def test_connector_keys_include_owner(self):
        self.assertNotEqual(port_key("a", 1), port_key("b", 1))

    def test_local_parameter_requires_document_namespace(self):
        with self.assertRaises(ValueError):
            validate_selectors([{"key": "x", "scope": "instance", "kind": "local"}])


class TransformTests(unittest.TestCase):
    def test_direction_is_not_translated(self):
        transform = [[0., -1., 0., 100.], [1., 0., 0., 200.], [0., 0., 1., 300.], [0., 0., 0., 1.]]
        self.assertEqual(matrix_point(transform, [10., 0., 0.]), [100., 210., 300.])
        self.assertEqual(matrix_vector(transform, [1., 0., 0.]), [0., 1., 0.])

    def test_mirror_reverses_triangle_winding(self):
        transform = [[-1., 0., 0., 0.], [0., 1., 0., 0.], [0., 0., 1., 0.], [0., 0., 0., 1.]]
        self.assertEqual(determinant(transform), -1.)
        self.assertEqual(oriented_triangle([0, 1, 2], determinant(transform) < 0), [0, 2, 1])

    def test_section_intersection_includes_boundary(self):
        self.assertTrue(aabb_intersects([[1., 0., 0.], [2., 1., 1.]], [0., 0., 0.], [1., 1., 1.]))
        self.assertFalse(aabb_intersects([[2., 0., 0.], [3., 1., 1.]], [0., 0., 0.], [1., 1., 1.]))


class ConnectionTests(unittest.TestCase):
    def test_graph_is_independent_of_input_order(self):
        forward = [element("a", ["b"]), element("b", ["a"])]
        reverse = [element("b", ["a"]), element("a", ["b"])]
        self.assertEqual(connection_graph(forward), connection_graph(reverse))

    def test_repeated_reference_is_not_repeated_observation(self):
        edges = connection_graph([element("a", ["b", "b"]), element("b", ["a"])])
        self.assertEqual(edges[0]["observed_from"], ["a:1", "b:1"])

    def test_reciprocal_connection_is_one_edge(self):
        edges = connection_graph([element("a", ["b"]), element("b", ["a"])])
        self.assertEqual(len(edges), 1)
        self.assertEqual(edges[0]["target_state"], "in_package")
        self.assertEqual(sorted(edges[0]["observed_from"]), ["a:1", "b:1"])

    def test_omitted_peer_is_explicit(self):
        records = [element("a", ["b"])]
        self.assertEqual(connection_graph(records)[0]["target_state"], "outside_export_scope")
        self.assertEqual(records[0]["connectors"][0]["references"][0]["target_state"], "outside_export_scope")

    def test_existing_element_without_port_is_distinguished(self):
        other = element("b")
        other["connectors"] = []
        self.assertEqual(connection_graph([element("a", ["b"]), other])[0]["target_state"], "connector_unavailable")

    def test_coincident_ports_do_not_create_connection(self):
        self.assertEqual(connection_graph([element("a"), element("b")]), [])


class PackageTests(unittest.TestCase):
    def setUp(self):
        self.test_root = os.path.join(ROOT, ".test-tmp")
        os.makedirs(self.test_root, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=self.test_root)

    def tearDown(self):
        self.assertTrue(os.path.realpath(self.temp.name).startswith(os.path.realpath(self.test_root) + os.sep))
        self.temp.cleanup()

    def make_package(self):
        writer = PackageWriter(self.temp.name)
        record = element("a", ["b"])
        record["name"] = "L\u00fcftung \u00d8 200"
        writer.add(record, geometry("a"))
        writer.finish({"issues": [], "limitations": []})
        return writer.path

    def test_roundtrip_and_unicode(self):
        path = self.make_package()
        self.assertEqual(validate_package(path), [])
        self.assertFalse(path.endswith(".partial"))
        with open(os.path.join(path, "elements.jsonl"), encoding="utf-8") as handle:
            self.assertEqual(json.loads(handle.readline())["name"], "L\u00fcftung \u00d8 200")

    def test_tampering_detected(self):
        path = self.make_package()
        with open(os.path.join(path, "elements.jsonl"), "a", encoding="utf-8") as handle:
            handle.write("\n")
        self.assertTrue(any("Checksum" in e for e in validate_package(path)))

    def test_failed_or_partial_directory_is_not_accepted_as_completed(self):
        path = self.make_package()
        os.rename(path, path + ".partial")
        path += ".partial"
        self.assertIn("Incomplete package directory", validate_package(path))
        self.assertEqual(validate_package(path, allow_partial=True), [])
        write_json(os.path.join(path, "failure.json"), {"reason": "failed validation"})
        self.assertIn("Incomplete package directory", validate_package(path, allow_partial=True))

    def test_large_unicode_record_roundtrip(self):
        writer = PackageWriter(self.temp.name)
        record = element("a")
        record["name"] = "L\u00fcftung \u00d8 \u6771\U0001f680" * 2000
        writer.add(record, None)
        writer.finish({"issues": [], "limitations": []})
        self.assertEqual(validate_package(writer.path), [])

    def test_invalid_mesh_detected_even_if_checksum_is_updated(self):
        path = self.make_package()
        relative = "geometry/a.json"
        data = read_json(os.path.join(path, relative))
        data["meshes"][0]["triangles"] = [[0, 1, 99]]
        write_json(os.path.join(path, relative), data)
        manifest = read_json(os.path.join(path, "manifest.json"))
        manifest["checksums"][relative] = file_digest(os.path.join(path, relative))
        write_json(os.path.join(path, "manifest.json"), manifest)
        self.assertIn("Invalid triangle index", validate_package(path))

    def test_duplicate_identity_cannot_be_published(self):
        writer = PackageWriter(self.temp.name)
        writer.add(element("a"), None)
        with self.assertRaises(ValueError):
            writer.add(element("a"), None)

    def test_abort_does_not_publish_finished_package(self):
        writer = PackageWriter(self.temp.name)
        writer.add(element("a"), None)
        writer.abort("cancelled")
        self.assertTrue(writer.path.endswith(".partial"))
        self.assertFalse(os.path.exists(writer.final_path))
        self.assertEqual(read_json(os.path.join(writer.path, "failure.json"))["completion"], "incomplete")

    def test_package_cannot_escape_directory(self):
        for value in ("../secret", "C:/secret", "geometry\\..\\secret"):
            with self.assertRaises(ValueError):
                safe_path(self.temp.name, value)


if __name__ == "__main__":
    unittest.main()
