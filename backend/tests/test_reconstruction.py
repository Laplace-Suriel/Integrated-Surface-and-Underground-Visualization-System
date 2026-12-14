from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
import numpy as np
from plyfile import PlyData

from backend.main import create_app
from backend.reconstruction import ReconstructionRequest
from backend.poisson_worker import sample_source, reconstruct
from backend.point_cloud import PointCloudError


def sphere_points(count=1600):
    i = np.arange(count)
    z = 1 - 2 * (i + .5) / count
    angle = i * np.pi * (3 - np.sqrt(5))
    r = np.sqrt(1 - z*z)
    return np.column_stack([np.cos(angle)*r, np.sin(angle)*r, z]) * 5


class ReconstructionTests(unittest.TestCase):
    def wait(self, client, job_id):
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            result = client.get(f'/api/reconstructions/{job_id}').json()
            if result['status'] not in {'QUEUED', 'PROCESSING'}:
                return result
            time.sleep(.1)
        self.fail('reconstruction did not finish in 90s')

    def test_reconstruction_creates_persistent_source_aligned_model_and_preserves_crs(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            points = (sphere_points() + [609441, 3615091, 1390]) * 1000
            payload = '\n'.join(' '.join(f'{v:.7f}' for v in point) for point in points).encode()
            app = create_app(root/'app.db', root/'default')
            with TestClient(app) as client:
                uploaded = client.post('/api/assets', files={'file': ('sphere.xyz', payload)}, data={'coordinate_unit': 'mm'}).json()
                app.state.asset_store.executor.submit(lambda: None).result(timeout=30)
                source_id = uploaded['id']
                client.patch(f'/api/assets/{source_id}/location', json={'source_crs': '4544', 'note': 'test datum'})
                before = client.get(f'/api/assets/{source_id}/source').content
                response = client.post('/api/reconstructions', json={'asset_id': source_id, 'depth': 5, 'voxel_size_m': 0, 'sample_limit': 1600, 'density_trim': 0, 'crop_to_bounds': False, 'max_triangles': 1000})
                self.assertEqual(response.status_code, 202, response.text)
                job_id = response.json()['id']
                self.assertEqual(client.post('/api/reconstructions', json={'asset_id': source_id}).status_code, 409)
                self.assertEqual(client.get('/api/assets').status_code, 200)
                job = self.wait(client, job_id)
                self.assertEqual(job['status'], 'COMPLETE', job)
                self.assertLessEqual(job['result']['triangle_count'], 1000)
                self.assertGreater(job['result']['triangle_count'], 100)
                model_id = job['result']['model_asset_id']
                model = client.get(f'/api/assets/{model_id}').json()
                self.assertEqual(model['kind'], 'model')
                self.assertEqual(model['status'], 'COMPLETE')
                self.assertEqual(model['mesh_info']['reconstruction_method'], 'poisson')
                self.assertEqual(model['coordinate_unit'], 'm')
                self.assertEqual(model['georeference']['source_crs'], 'EPSG:4544')
                self.assertEqual(model['georeference']['note'], 'test datum')
                ply = PlyData.read(str(root/'assets'/str(model_id)/'source.ply'), mmap=False)
                vertices = np.column_stack([ply['vertex'][axis] for axis in 'xyz'])
                self.assertLess(np.linalg.norm(vertices.mean(axis=0) - [609441, 3615091, 1390]), 1)
                radii = np.linalg.norm(vertices - [609441, 3615091, 1390], axis=1)
                self.assertLess(float(np.median(np.abs(radii - 5))), .2)
                manifest = client.get(model['tileset_url']).json()
                np.testing.assert_allclose(manifest['extras']['displayReference'], points.mean(axis=0) / 1000, atol=1e-6)
                glb = client.get(model['tileset_url'].rsplit('/', 1)[0]+'/model.glb')
                self.assertEqual(glb.content[:4], b'glTF')
                self.assertEqual(client.get(f'/api/assets/{source_id}/source').content, before)
                self.assertEqual(client.post('/api/reconstructions', json={'asset_id': model_id}).status_code, 400)
                self.assertEqual(client.post('/api/reconstructions', json={'asset_id': source_id, 'depth': 20}).status_code, 422)
            with TestClient(create_app(root/'app.db', root/'default')) as client:
                self.assertEqual(client.get(f'/api/reconstructions/{job_id}').json()['status'], 'COMPLETE')
                self.assertEqual(client.get('/api/reconstructions').json()['items'][0]['id'], job_id)

    def test_sampling_uses_source_and_rejects_changed_counts(self):
        with TemporaryDirectory() as directory:
            source = Path(directory)/'points.xyz'
            source.write_text('\n'.join(f'{i} {i*2} {i*3}' for i in range(1000)) + '\nnan 1 2\n')
            points, seen = sample_source(source, {'valid_point_count':1000}, 100)
            self.assertEqual(seen, 1000)
            np.testing.assert_array_equal(points[:, 0], np.arange(0, 1000, 10))
            with self.assertRaises(PointCloudError):
                sample_source(source, {'valid_point_count':999}, 100)

    def test_degenerate_input_and_worker_failure_are_reported(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root/'plane.xyz'
            source.write_text('\n'.join(f'{i%20} {i//20} 0' for i in range(400)))
            analysis = {'valid_point_count':400,'coordinate_unit':'m','centroid':dict(x=10,y=10,z=0)}
            with self.assertRaisesRegex(PointCloudError, '平面'):
                reconstruct(source, analysis, ReconstructionRequest(asset_id=1).model_dump(), root/'out.ply')
            app = create_app(root/'app.db', root/'default')
            with TestClient(app) as client:
                uploaded = client.post('/api/assets', files={'file': ('plane.xyz', source.read_bytes())}).json()
                app.state.asset_store.executor.submit(lambda: None).result(timeout=30)
                job = client.post('/api/reconstructions', json={'asset_id':uploaded['id']}).json()
                final = self.wait(client, job['id'])
                self.assertEqual(final['status'], 'ERROR')
                self.assertIn('平面', final['error'])
                self.assertEqual(len(client.get('/api/assets?kind=model').json()['items']), 0)
                with patch('backend.reconstruction.importlib.util.find_spec', return_value=None):
                    self.assertEqual(client.post('/api/reconstructions', json={'asset_id':uploaded['id']}).status_code, 503)
