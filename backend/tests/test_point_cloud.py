import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest

from fastapi.testclient import TestClient
import laspy
import numpy as np
from plyfile import PlyData, PlyElement

from backend.main import create_app
from backend.point_cloud import analyze_point_cloud, PointCloudError


def tunnel_points():
    """A 100 m straight tunnel, rotated in XY, at large survey coordinates."""
    direction = np.array([0.6, 0.8, 0.0])
    side = np.array([-0.8, 0.6, 0.0])
    return np.array([
        np.array([5_000_000, 4_000_000, -100]) + distance * direction
        + 2 * np.cos(angle) * side + np.array([0, 0, 2 * np.sin(angle)])
        for distance in np.linspace(0, 100, 21)
        for angle in np.linspace(0, 2 * np.pi, 8, endpoint=False)
    ])


class PointCloudTests(unittest.TestCase):
    def test_outliers_detect_isolated_point_and_exclude_invalid_records(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'cloud.xyz'
            grid = np.indices((10, 10, 10)).reshape(3, -1).T.astype(float)
            np.savetxt(path, np.vstack([grid, [100, 100, 100], [np.nan, 0, 0]]))
            result = analyze_point_cloud(path, path.name, 'm')
            stats = result['outlier_analysis']
            self.assertEqual(result['invalid_point_count'], 1)
            self.assertEqual(stats['status'], 'ready')
            self.assertFalse(stats['sampled'])
            self.assertEqual(stats['outlier_count'], 1)
            self.assertEqual(stats['sample_count'], 1001)
            self.assertEqual(stats['ratio'], 1 / 1001)
            # The statistic must not silently remove the detected point from geometry.
            self.assertEqual(result['bounds']['x']['max'], 100)
            millimeters = analyze_point_cloud(path, path.name, 'mm')['outlier_analysis']
            self.assertEqual(millimeters['ratio'], stats['ratio'])
            self.assertAlmostEqual(millimeters['threshold_m'], stats['threshold_m'] * .001)

    def test_outliers_small_and_duplicate_clouds(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'cloud.xyz'
            for count in (1, 20, 21, 50):
                np.savetxt(path, np.zeros((count, 3)))
                result = analyze_point_cloud(path, path.name, 'm')
                stats = result['outlier_analysis']
                self.assertEqual(stats['sample_count'], count)
                if count <= 20:
                    self.assertEqual(stats['status'], 'insufficient_points')
                    self.assertIsNone(stats['ratio'])
                    self.assertIsNone(stats['outlier_count'])
                else:
                    self.assertEqual(stats['status'], 'ready')
                    self.assertEqual(stats['outlier_count'], 0)
                    self.assertEqual(stats['ratio'], 0)
                json.dumps(result, allow_nan=False)

    def test_outlier_sample_is_bounded_repeatable_and_cache_independent(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'cloud.xyz'
            points = np.random.default_rng(5).normal(size=(1000, 3)) + [5e6, 4e6, -100]
            np.savetxt(path, np.vstack([points, [np.nan, 0, 0]]))
            with patch('backend.point_cloud.MAX_OUTLIER_POINTS', 123):
                first = analyze_point_cloud(path, path.name, 'm')['outlier_analysis']
                with patch('backend.point_cloud.CHUNK_SIZE', 37):
                    cached = analyze_point_cloud(path, path.name, 'm', coordinate_cache=Path(directory) / 'cache.bin')['outlier_analysis']
            self.assertTrue(first['sampled'])
            self.assertEqual(first['sample_count'], 123)
            self.assertEqual(first['ratio'], first['outlier_count'] / 123)
            self.assertEqual(first['outlier_count'], cached['outlier_count'])
            self.assertAlmostEqual(first['threshold_m'], cached['threshold_m'])

    def test_rotated_tunnel_span_is_not_axis_aligned_extent(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "tunnel.xyz"
            points = tunnel_points()
            np.savetxt(path, points, fmt="%.9f")
            # Exercise combining several chunks instead of just one covariance block.
            with patch("backend.point_cloud.CHUNK_SIZE", 17):
                result = analyze_point_cloud(path, path.name, "m")
            self.assertEqual(result["point_count"], 168)
            self.assertEqual(result["valid_point_count"], 168)
            self.assertAlmostEqual(result["principal_axis_span_m"], 100, places=6)
            self.assertAlmostEqual(result["dimensions_m"]["z"], 4, places=6)
            self.assertLess(result["dimensions_m"]["x"], 100)
            np.testing.assert_allclose(result["principal_axis"], [0.6, 0.8, 0], atol=1e-7)
            self.assertEqual(result["length_method"], "pca_projection_span")

    def test_units_invalid_points_and_degenerate_cloud(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "tunnel.csv"
            path.write_text("x,y,z\n0,0,0\n100000,0,0\nnan,0,0\n0,inf,0\nbad,row\n", encoding="utf-8")
            result = analyze_point_cloud(path, path.name, "mm")
            self.assertEqual((result["point_count"], result["valid_point_count"], result["invalid_point_count"]), (5, 2, 3))
            self.assertEqual(result["principal_axis_span_m"], 100)
            self.assertEqual(result["bounds"]["x"]["max"], 100000)
            path.write_text("1 2 3\n1 2 3\n", encoding="utf-8")
            result = analyze_point_cloud(path, path.name, "m")
            self.assertEqual(result["principal_axis_span_m"], 0)
            self.assertEqual(result["principal_axis_variance_ratio"], 0)
            json.dumps(result, allow_nan=False)

    def test_pcd_ascii_and_binary_reordered_fields(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "tunnel.pcd"
            header = "VERSION .7\nFIELDS normal x y z\nSIZE 4 8 8 8\nTYPE F F F F\nCOUNT 3 1 1 1\nWIDTH 2\nHEIGHT 1\nPOINTS 2\nDATA "
            path.write_text(header + "ascii\n0 0 1 0 0 0\n0 0 1 100 0 0\n", encoding="ascii")
            self.assertEqual(analyze_point_cloud(path, path.name, "m")["principal_axis_span_m"], 100)
            dtype = np.dtype([("normal", "<f4", (3,)), ("x", "<f8"), ("y", "<f8"), ("z", "<f8")])
            records = np.zeros(2, dtype=dtype)
            records["x"] = [0, 100]
            path.write_bytes((header + "binary\n").encode() + records.tobytes())
            self.assertEqual(analyze_point_cloud(path, path.name, "m")["principal_axis_span_m"], 100)
            path.write_bytes(path.read_bytes()[:-1])
            with self.assertRaises(PointCloudError):
                analyze_point_cloud(path, path.name, "m")
            path.write_text(header + "binary_compressed\n", encoding="ascii")
            with self.assertRaisesRegex(PointCloudError, "压缩 PCD"):
                analyze_point_cloud(path, path.name, "m")

    def test_las_laz_and_ply(self):
        points = tunnel_points()
        with TemporaryDirectory() as directory:
            for extension in ["las", "laz"]:
                path = Path(directory) / ("tunnel." + extension)
                cloud = laspy.LasData(laspy.LasHeader(point_format=3, version="1.2"))
                cloud.header.offsets = points[0]
                cloud.header.scales = [0.0001] * 3
                cloud.x, cloud.y, cloud.z = points.T
                cloud.write(path)
                result = analyze_point_cloud(path, path.name, "m")
                self.assertEqual(result["point_count"], 168)
                self.assertAlmostEqual(result["principal_axis_span_m"], 100, places=3)
            vertices = np.array([tuple(row) for row in points], dtype=[(axis, "f8") for axis in "xyz"])
            for text in [True, False]:
                path = Path(directory) / "tunnel.ply"
                PlyData([PlyElement.describe(vertices, "vertex")], text=text).write(path)
                result = analyze_point_cloud(path, path.name, "m")
                self.assertEqual(result["point_count"], 168)
                self.assertAlmostEqual(result["principal_axis_span_m"], 100, places=6)

    def test_upload_errors_and_history_persist_after_restart(self):
        with TemporaryDirectory() as directory:
            database = Path(directory) / "test.db"
            app = create_app(database)
            with TestClient(app) as client:
                response = client.post("/api/point-cloud/analyze", files={"file": ("测试巷道.xyz", b"0 0 0\n100 0 0\n")}, data={"coordinate_unit": "m"})
                self.assertEqual(response.status_code, 201, response.text)
                result = response.json()
                self.assertEqual(result["principal_axis_span_m"], 100)
                self.assertEqual(result["filename"], "测试巷道.xyz")
                for filename, body, unit, code in [
                    ("a.exe", b"123", "m", 400), ("a.xyz", b"", "m", 400),
                    ("a.xyz", b"nan inf nan", "m", 400), ("a.pcd", b"invalid", "m", 400),
                    ("a.las", b"bad data", "m", 400), ("a.ply", b"bad data", "m", 400),
                    ("a.xyz", b"0 0 0", "degrees", 422),
                ]:
                    with self.subTest(filename=filename, unit=unit):
                        response = client.post("/api/point-cloud/analyze", files={"file": (filename, body)}, data={"coordinate_unit": unit})
                        self.assertEqual(response.status_code, code, response.text)
                with patch.object(app.state.asset_store, 'max_upload_bytes', 4):
                    response = client.post("/api/point-cloud/analyze", files={"file": ("a.xyz", b"0 0 0")}, data={"coordinate_unit": "m"})
                    self.assertEqual(response.status_code, 413)
            with TestClient(create_app(database)) as client:
                self.assertEqual(client.get("/api/point-cloud/analyses").json(), [result])
                self.assertEqual(client.get("/api/datasets").json(), [])


if __name__ == "__main__":
    unittest.main()
