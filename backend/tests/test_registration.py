import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest

from fastapi.testclient import TestClient
import numpy as np
from scipy.spatial.transform import Rotation

from backend.main import create_app
from backend.database import connect_database
from backend.registration import RegistrationRequest, run_icp, transform_points
from backend.point_cloud import PointCloudError


def options(**values):
    return RegistrationRequest(fixed_asset_id=1, moving_asset_id=2, **values)


class RegistrationTests(unittest.TestCase):
    def test_recovers_known_rigid_transform_at_survey_coordinates(self):
        rng = np.random.default_rng(11)
        local = rng.uniform([-4, -2, -1], [4, 2, 2], (2400, 3))
        pivot = np.array([609300., 3615150., 1390.])
        fixed = local + pivot
        rotation = Rotation.from_euler('xyz', [1, -1.5, 2], degrees=True).as_matrix()
        shift = np.array([.15, -.12, .08])
        moving = local @ rotation.T + pivot + shift
        result = run_icp(fixed, moving, options(voxel_size_m=.005, max_distance_m=.5, trim_fraction=1))
        actual = transform_points(moving, np.array(result['matrix']))
        np.testing.assert_allclose(actual, fixed, atol=1e-7)
        np.testing.assert_allclose(np.array(result['matrix'])[:3, :3], rotation.T, atol=1e-8)
        self.assertGreater(result['after']['fitness'], .99)
        self.assertLess(result['after']['rmse_m'], 1e-7)
        self.assertLess(result['after']['mean_distance_m'], result['before']['mean_distance_m'])

    def test_partial_overlap_outliers_and_failure_without_matches(self):
        rng = np.random.default_rng(12)
        fixed = rng.uniform(-3, 3, (3000, 3))
        source = fixed[:1800] + [.08, -.05, .04]
        moving = np.concatenate((source, rng.uniform(50, 60, (400, 3))))
        result = run_icp(fixed, moving, options(voxel_size_m=.005, max_distance_m=.3, trim_fraction=.9))
        np.testing.assert_allclose(transform_points(source, np.array(result['matrix'])), fixed[:1800], atol=1e-6)
        self.assertLess(result['after']['fitness'], .9)
        self.assertGreater(result['after']['fitness'], .7)
        with self.assertRaisesRegex(PointCloudError, '对应点不足'):
            run_icp(fixed, fixed + 100, options())
        line = np.column_stack((np.arange(20), np.zeros((20, 2))))
        with self.assertRaisesRegex(PointCloudError, '直线'):
            run_icp(line, line, options(voxel_size_m=.01))

    def test_initial_pose_and_nonconvergence_are_reported(self):
        fixed = np.random.default_rng(5).uniform(-2, 2, (700, 3))
        moving = fixed + [10, 0, 0]
        result = run_icp(fixed, moving, options(initial_translation_m=[-10,0,0], voxel_size_m=.005))
        np.testing.assert_allclose(transform_points(moving, np.array(result['matrix'])), fixed, atol=1e-7)
        result = run_icp(fixed, fixed + [.3,.2,.1], options(max_iterations=1, voxel_size_m=.005))
        self.assertFalse(result['converged'])
        self.assertTrue(any('迭代上限' in note for note in result['warnings']))

    def test_api_units_persistence_validation_and_interrupted_job(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            fixed = np.random.default_rng(7).uniform(-3, 3, (800, 3)) + [500000, 4000000, 1500]
            moving = fixed + [.1, -.15, .08]

            def body(points):
                text = io.StringIO()
                np.savetxt(text, points, fmt='%.9f')
                return text.getvalue().encode()

            app = create_app(root / 'app.db', root / 'default')
            with TestClient(app) as client:
                ids = []
                for points, unit in [(fixed, 'm'), (moving * 1000, 'mm')]:
                    response = client.post('/api/assets', files={'file': ('cloud.xyz', body(points))}, data={'coordinate_unit':unit})
                    ids.append(response.json()['id'])
                app.state.asset_store.executor.submit(lambda:None).result(timeout=30)
                payload = {'fixed_asset_id':ids[0], 'moving_asset_id':ids[1], 'voxel_size_m':.005, 'max_distance_m':.5}
                response = client.post('/api/registrations', json=payload)
                self.assertEqual(response.status_code, 202, response.text)
                job_id = response.json()['id']
                app.state.asset_store.executor.submit(lambda:None).result(timeout=30)
                saved = client.get(f'/api/registrations/{job_id}').json()
                self.assertEqual(saved['status'], 'COMPLETE', saved)
                np.testing.assert_allclose(transform_points(moving, np.array(saved['result']['matrix'])), fixed, atol=1e-6)
                self.assertEqual(client.post('/api/registrations', json={**payload,'moving_asset_id':ids[0]}).status_code, 422)
                self.assertEqual(client.post('/api/registrations', json={**payload,'fixed_asset_id':999}).status_code, 404)
                for field, value in [('max_iterations', 1000), ('voxel_size_m', 0), ('initial_rotation_deg',[0,0]), ('initial_translation_m',[float('inf'),0,0])]:
                    if field == 'initial_translation_m':
                        with self.assertRaises(ValueError):
                            RegistrationRequest(**{**payload,field:value})
                    else:
                        self.assertEqual(client.post('/api/registrations',json={**payload,field:value}).status_code,422)
                # Source files and tiles have not been modified by registration.
                np.testing.assert_allclose(np.loadtxt(root / f'assets/{ids[1]}/source.xyz'), moving * 1000, atol=1e-8)
                with connect_database(root / 'app.db') as connection:
                    connection.execute("INSERT INTO registrations (id,status,parameters_json,created_at) VALUES ('interrupted','PROCESSING',?,'test')", (json.dumps(payload),))
                self.assertEqual(client.post('/api/registrations', json=payload).status_code, 409)
            with TestClient(create_app(root / 'app.db', root / 'default')) as client:
                self.assertEqual(client.get(f'/api/registrations/{job_id}').json(), saved)
                self.assertEqual(client.get('/api/registrations/interrupted').json()['status'], 'ERROR')
                self.assertEqual(client.get('/api/registrations').status_code, 200)
