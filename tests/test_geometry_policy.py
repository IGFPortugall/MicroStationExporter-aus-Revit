"""Regression for the failed customer view: limits and null face triangulations."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pyrevit" / "DgnBridge.extension" / "lib"))
from dgnbridge.geometry_policy import MAX_TOTAL_TRIANGLES, check_triangle_count, triangulate_face


class GeometryPolicyTests(unittest.TestCase):
    def test_customer_view_exceeds_old_limit_but_fits_shared_budget(self):
        check_triangle_count(312098)
        check_triangle_count(MAX_TOTAL_TRIANGLES)
        with self.assertRaisesRegex(ValueError, "2000001 triangles, limit 2000000"):
            check_triangle_count(MAX_TOTAL_TRIANGLES + 1)

    def test_null_and_empty_mesh_retry_at_high_detail(self):
        for first in (None, Mock(NumTriangles=0)):
            face = Mock()
            fine = Mock(NumTriangles=22)
            face.Triangulate.side_effect = [first, fine]
            self.assertEqual(triangulate_face(face), (fine, True))
            self.assertEqual(face.Triangulate.call_args_list, [unittest.mock.call(), unittest.mock.call(1.0)])

    def test_unrecoverable_face_is_not_silently_omitted(self):
        face = Mock()
        face.Triangulate.return_value = None
        with self.assertRaisesRegex(ValueError, "no triangles"):
            triangulate_face(face)

    def test_default_mesh_is_kept(self):
        face = Mock()
        mesh = Mock(NumTriangles=10)
        face.Triangulate.return_value = mesh
        self.assertEqual(triangulate_face(face), (mesh, False))
        face.Triangulate.assert_called_once_with()
