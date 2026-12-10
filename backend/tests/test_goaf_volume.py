import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.database import connect_database
from backend.examples.generate_goaf import boundary_cloud, generate
from backend.goaf_volume import GoafVolumeRequest, calculate_goaf_volume
from backend.main import create_app
from backend.point_cloud import PointCloudError


def request(**kwargs):
    return GoafVolumeRequest(asset_id=1, **kwargs)


class GoafVolumeTests(unittest.TestCase):
    def calculate(self, points, unit='m', **kwargs):
        with TemporaryDirectory() as directory:
            source = Path(directory) / 'cloud.xyz'
            np.savetxt(source, points, fmt='%.9f')
            return calculate_goaf_volume(source, unit, request(**kwargs))

    def test_box_and_concave_sloped_goaf_known_integrals(self):
        box = self.calculate(boundary_cloud('box'))
        self.assertAlmostEqual(box['volume_m3'], 20*12*4, places=7)
        self.assertAlmostEqual(box['footprint_area_m2'], 240, places=7)
        # Independent analytic integral: rectangle minus the missing notch.
        expected = (3*240 + .1*240*10 + .05*240*6) - (3*60 + .1*60*15 + .05*60*9)
        concave = self.calculate(boundary_cloud())
        self.assertAlmostEqual(concave['volume_m3'], expected, places=7)
        self.assertAlmostEqual(concave['footprint_area_m2'], 180, places=7)
        self.assertAlmostEqual(concave['bounding_coverage_ratio'], .75)
        self.assertEqual(concave['cell_count'], 720)
        self.assertAlmostEqual(concave['mean_thickness_m'], expected/180, places=7)
        self.assertTrue(all(x < 10 or y < 6 for x, y, *_ in concave['preview']['cells']))

    def test_unit_conversion_translation_order_duplicates_and_grid_sensitivity(self):
        points = boundary_cloud()
        baseline = self.calculate(points)
        for unit, factor in [('cm', 100), ('mm', 1000)]:
            converted = self.calculate(points*factor, unit)
            self.assertAlmostEqual(converted['volume_m3'], baseline['volume_m3'], places=6)
        shuffled = np.concatenate([points, points[:100]])
        np.random.default_rng(42).shuffle(shuffled)
        translated = self.calculate(shuffled + [-500000, -4000000, -1000])
        self.assertAlmostEqual(translated['volume_m3'], baseline['volume_m3'], places=6)
        # Finer than source sampling creates unsupported cells; it must not silently fill them.
        with self.assertRaisesRegex(PointCloudError, '完整网格'):
            self.calculate(points, grid_size_m=.2)
        coarse = self.calculate(points, grid_size_m=1)
        self.assertGreater(abs(coarse['volume_m3'] - baseline['volume_m3']), .1)
        self.assertTrue(any('网格归并' in text for text in coarse['warnings']))

    def test_missing_floor_holes_degenerate_invalid_points_and_limits(self):
        x, y = np.meshgrid(np.arange(5.), np.arange(5.), indexing='ij')
        floor = np.column_stack((x.ravel(), y.ravel(), np.zeros(25)))
        roof = floor + [0, 0, 4]
        with self.assertRaises(PointCloudError):
            self.calculate(roof)
        with self.assertRaises(PointCloudError):
            self.calculate(np.column_stack((np.arange(20.), np.zeros((20, 2)))))
        # A missing interior floor node removes exactly its four adjacent cells.
        points = np.concatenate((np.delete(floor, 12, axis=0), roof, [[np.nan, 0, 0], [np.inf, 0, 0]]))
        result = self.calculate(points, grid_size_m=1)
        self.assertAlmostEqual(result['volume_m3'], 12*4)
        self.assertEqual(result['invalid_point_count'], 2)
        self.assertEqual(result['valid_point_count'], 49)
        with self.assertRaisesRegex(PointCloudError, '25 万'):
            self.calculate(boundary_cloud(), grid_size_m=.01)
        with self.assertRaisesRegex(PointCloudError, '完整网格'):
            self.calculate(boundary_cloud(), min_thickness_m=100)
        for params in [{'grid_size_m':0}, {'min_thickness_m':-1}, {'grid_size_m':float('nan')}, {'asset_id':0}, {'unused':1}]:
            with self.assertRaises(ValidationError):
                GoafVolumeRequest(**{'asset_id':1, **params})

    def test_clipped_last_cell_does_not_pad_area(self):
        points = np.array([[x,y,z] for x in [0.,.5,1.,1.2] for y in [0.,.5,.8] for z in [0.,2.]])
        result = self.calculate(points)
        self.assertAlmostEqual(result['footprint_area_m2'], 1.2*.8)
        self.assertAlmostEqual(result['volume_m3'], 1.2*.8*2)

    def test_generated_files_api_persistence_history_and_restart(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = generate(root / 'fixtures')
            for dataset in manifest['datasets']:
                result = calculate_goaf_volume(root / 'fixtures' / dataset['filename'], 'm', request())
                self.assertAlmostEqual(result['volume_m3'], dataset['expected_volume_m3'], places=6)
            app = create_app(root / 'app.db', root / 'default')
            with TestClient(app) as client:
                source = (root / 'fixtures/goaf_l_shape.xyz').read_bytes()
                response = client.post('/api/assets', files={'file': ('goaf_l_shape.xyz', source)}, data={'coordinate_unit':'m'})
                self.assertEqual(response.status_code, 202, response.text)
                asset_id = response.json()['id']
                app.state.asset_store.executor.submit(lambda:None).result(timeout=30)
                original = (root / f'assets/{asset_id}/source.xyz').read_bytes()
                payload = {'asset_id':asset_id, 'grid_size_m':.5}
                response = client.post('/api/goaf-volumes', json=payload)
                self.assertEqual(response.status_code, 202, response.text)
                job_id = response.json()['id']
                app.state.asset_store.executor.submit(lambda:None).result(timeout=30)
                saved = client.get(f'/api/goaf-volumes/{job_id}').json()
                self.assertEqual(saved['status'], 'COMPLETE', saved)
                self.assertAlmostEqual(saved['result']['volume_m3'], 735, places=6)
                self.assertEqual(saved['result']['valid_point_count'], len(boundary_cloud()))
                self.assertEqual(client.get('/api/goaf-volumes').json()['items'], [saved])
                self.assertEqual((root / f'assets/{asset_id}/source.xyz').read_bytes(), original)
                self.assertEqual(client.get('/api/goaf-volumes/demo.xyz').status_code, 200)
                self.assertEqual(client.get('/api/goaf-volumes/unknown').status_code, 404)
                self.assertEqual(client.post('/api/goaf-volumes', json={'asset_id':999}).status_code, 404)
                self.assertEqual(client.post('/api/goaf-volumes', json={**payload, 'grid_size_m':0}).status_code, 422)
                # Invalid/incomplete assets cannot enter the queue.
                with connect_database(root / 'app.db') as connection:
                    connection.execute("UPDATE assets SET kind='model' WHERE id=?", (asset_id,))
                self.assertEqual(client.post('/api/goaf-volumes', json=payload).status_code, 400)
                with connect_database(root / 'app.db') as connection:
                    connection.execute("UPDATE assets SET kind='point_cloud' WHERE id=?", (asset_id,))
                    connection.execute("INSERT INTO goaf_volumes (id,status,parameters_json,created_at) VALUES ('interrupted','PROCESSING',?,'test')", (json.dumps(payload),))
                self.assertEqual(client.post('/api/goaf-volumes', json=payload).status_code, 409)
            with TestClient(create_app(root / 'app.db', root / 'default')) as client:
                self.assertEqual(client.get(f'/api/goaf-volumes/{job_id}').json(), saved)
                self.assertEqual(client.get('/api/goaf-volumes/interrupted').json()['status'], 'ERROR')


if __name__ == '__main__':
    unittest.main()
