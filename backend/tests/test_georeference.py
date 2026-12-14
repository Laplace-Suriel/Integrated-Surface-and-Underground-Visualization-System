from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import laspy
import numpy as np
from pyproj import CRS, Transformer
from fastapi.testclient import TestClient
from backend.main import create_app
from backend.georeference import point_cloud_georeference, validate_source_crs
from backend.database import connect_database
import json


class GeoreferenceTests(unittest.TestCase):
    def test_declared_projection_matches_exact_ecef_and_accounts_for_convergence(self):
        with TemporaryDirectory() as directory:
            source = Path(directory)/'points.txt'
            source.write_text('0 0 0')
            center = np.array([609441.4477648333, 3615091.319894601, 1390.3367908145963])
            analysis = {'coordinate_unit': 'm', 'centroid': dict(zip('xyz', center)), 'dimensions_m': {'x': 160, 'y': 84, 'z': 33}}
            result = point_cloud_georeference(source, analysis, 'EPSG:4547')
            self.assertEqual(result['status'], 'located')
            self.assertAlmostEqual(result['latitude'], 32.65502759, places=7)
            matrix = np.array(result['source_to_world']).reshape(4, 4).T
            transform = Transformer.from_crs(4547, 4978, always_xy=True)
            for delta in [[0, 0, 0], [80, 40, 16], [-80, -40, -16]]:
                point = center + delta
                approximate = (matrix @ np.append(point, 1))[:3]
                exact = np.array(transform.transform(*point))
                self.assertLess(np.linalg.norm(exact - approximate), .002)
            self.assertEqual(point_cloud_georeference(source, analysis)['status'], 'unlocated')

    def test_las_embedded_crs_and_units(self):
        with TemporaryDirectory() as directory:
            source = Path(directory)/'points.las'
            header = laspy.LasHeader(point_format=3, version='1.2')
            header.add_crs(CRS.from_epsg(4547))
            laspy.LasData(header).write(source)
            analysis = {'coordinate_unit': 'mm', 'centroid': {'x': 609441447.7648333, 'y': 3615091319.894601, 'z': 1390336.7908145963}, 'dimensions_m': {'x': 160}}
            result = point_cloud_georeference(source, analysis)
            self.assertEqual(result['status'], 'located')
            self.assertEqual(result['crs_origin'], 'LAS/LAZ 文件')
            self.assertAlmostEqual(result['height'], 1390.3367908145963)

    def test_location_configuration_persists_and_does_not_guess_missing_crs(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            analysis = {'coordinate_unit': 'm', 'centroid': {'x': 609441, 'y': 3615091, 'z': 1390}, 'dimensions_m': {'x': 160}}
            with TestClient(create_app(root/'app.db', root/'default')) as client:
                with connect_database(root/'app.db') as db:
                    db.execute("INSERT INTO assets (name,source_name,source_extension,kind,status,size_bytes,coordinate_unit,created_at,analysis_json) VALUES ('cloud','cloud.txt','.txt','point_cloud','COMPLETE',10,'m','2026-12-13',?)", (json.dumps(analysis),))
                folder = root/'assets'/'1'; folder.mkdir(); (folder/'source.txt').write_text('609441 3615091 1390')
                self.assertEqual(client.get('/api/assets/1').json()['georeference']['status'], 'unlocated')
                for invalid in ['4326', '999999999', '+proj=tmerc', 'EPSG:2227']:
                    self.assertEqual(client.patch('/api/assets/1/location', json={'source_crs': invalid}).status_code, 400)
                response = client.patch('/api/assets/1/location', json={'source_crs': '4547'})
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json()['source_crs'], 'EPSG:4547')
            with TestClient(create_app(root/'app.db', root/'default')) as client:
                self.assertEqual(client.get('/api/assets/1').json()['georeference']['status'], 'located')
                self.assertEqual(client.patch('/api/assets/1/location', json={'source_crs': ''}).json()['georeference']['status'], 'unlocated')

    def test_invalid_epsg_and_large_site_are_rejected(self):
        self.assertEqual(validate_source_crs('4547'), 'EPSG:4547')
        with TemporaryDirectory() as directory:
            source = Path(directory)/'points.txt'; source.write_text('0 0 0')
            result = point_cloud_georeference(source, {'coordinate_unit': 'm', 'centroid': {'x': 609441, 'y': 3615091, 'z': 1390}, 'dimensions_m': {'x': 6000}}, 'EPSG:4547')
            self.assertEqual(result['status'], 'unlocated')
