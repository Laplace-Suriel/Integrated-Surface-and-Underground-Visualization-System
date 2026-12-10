import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest

from fastapi.testclient import TestClient
import numpy as np

from backend.main import create_app
from backend.default_point_cloud import DefaultPointCloud, DEMO_FILENAME


class DefaultPointCloudTests(unittest.TestCase):
    def test_empty_default_selection_config_units_and_replacement(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            folder = root / 'point_clouds'
            with TestClient(create_app(root / 'test.db', folder)) as client:
                self.assertEqual(client.get('/api/point-cloud/default').json()['status'], 'empty')
                (folder / DEMO_FILENAME).write_text('0 0 0\n100 0 0\n')
                demo = client.get('/api/point-cloud/default').json()
                self.assertTrue(demo['is_demo'])
                (folder / 'real.xyz').write_text('5000 7000 0\n15000 7000 0\n')
                response = client.get('/api/point-cloud/default')
                self.assertEqual(response.status_code, 200, response.text)
                real = response.json()
                self.assertEqual(real['filename'], 'real.xyz')
                self.assertFalse(real['is_demo'])
                self.assertEqual(real['analysis']['point_count'], 2)
                np.testing.assert_allclose(real['preview']['points'], [[-5000, 0, 0], [5000, 0, 0]])
                (folder / 'config.json').write_text(json.dumps({'filename': 'real.xyz', 'coordinate_unit': 'mm'}))
                converted = client.get('/api/point-cloud/default').json()
                self.assertEqual(converted['analysis']['principal_axis_span_m'], 10)
                self.assertEqual(converted['analysis']['bounds']['x']['min'], 5000)
                np.testing.assert_allclose(converted['preview']['points'], [[-5, 0, 0], [5, 0, 0]])
                (folder / 'real.xyz').write_text('0 0 0\n30000 0 0\n60000 0 0\n')
                replaced = client.get('/api/point-cloud/default').json()
                self.assertNotEqual(replaced['revision'], converted['revision'])
                self.assertEqual(replaced['analysis']['point_count'], 3)
                self.assertEqual(replaced['analysis']['principal_axis_span_m'], 60)
                # Default rereads do not create duplicate upload-history entries.
                self.assertEqual(client.get('/api/point-cloud/analyses').json(), [])
            with TestClient(create_app(root / 'test.db', folder)) as client:
                self.assertEqual(client.get('/api/point-cloud/default').json()['filename'], 'real.xyz')

    def test_bounded_preview_full_stats_and_cache(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            np.savetxt(folder / 'long.xyz', [[x, 0, 0] for x in range(10)] + [[float('nan'), 0, 0]])
            source = DefaultPointCloud(folder)
            with patch('backend.default_point_cloud.MAX_PREVIEW_POINTS', 3):
                result = source.read(100000)
            self.assertEqual(result['analysis']['point_count'], 11)
            self.assertEqual(result['analysis']['valid_point_count'], 10)
            self.assertEqual(result['analysis']['principal_axis_span_m'], 9)
            self.assertLessEqual(result['preview']['point_count'], 3)
            with patch('backend.default_point_cloud.analyze_point_cloud', side_effect=AssertionError('should be cached')):
                self.assertIs(source.read(100000), result)

    def test_invalid_configuration_and_files_fail_without_demo_fallback(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            folder = root / 'point_clouds'
            folder.mkdir()
            (folder / DEMO_FILENAME).write_text('0 0 0\n100 0 0\n')
            with TestClient(create_app(root / 'test.db', folder)) as client:
                for config in [[], {'filename': '../outside.xyz'}, {'filename': 'missing.xyz'},
                               {'coordinate_unit': 'degrees'}, {'coordinate_unit': []}, {'filename': ''}]:
                    (folder / 'config.json').write_text(json.dumps(config))
                    response = client.get('/api/point-cloud/default')
                    self.assertEqual(response.status_code, 400, response.text)
                (folder / 'config.json').write_text('{broken')
                self.assertEqual(client.get('/api/point-cloud/default').status_code, 400)
                (folder / 'config.json').write_text('{}')
                (folder / 'broken.pcd').write_text('invalid PCD')
                self.assertEqual(client.get('/api/point-cloud/default').status_code, 400)
