import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
import numpy as np
from plyfile import PlyData, PlyElement
import trimesh

from backend.main import create_app
from backend.database import connect_database
from backend.mesh import ply_has_faces, publish_mesh, triangulate_face
from backend.point_cloud import PointCloudError


def ply_bytes(text=True, byte_order='<', faces=True):
    vertices = np.array([(500000., 4000000., 150., 255, 0, 0, 0., 0., 1.),
                         (500002., 4000000., 150., 0, 255, 0, 0., 0., 1.),
                         (500002., 4000003., 150., 0, 0, 255, 0., 0., 1.),
                         (500000., 4000003., 150., 255, 255, 0, 0., 0., 1.)],
                        dtype=[(a, 'f8') for a in 'xyz'] + [(a, 'u1') for a in ['red','green','blue']] +
                              [(a, 'f4') for a in ['nx','ny','nz']])
    elements = [PlyElement.describe(vertices, 'vertex')]
    if faces:
        records = np.empty(1, dtype=[('vertex_indices', 'O')])
        records[0] = (np.array([0, 1, 2, 3], dtype='i4'),)
        elements.append(PlyElement.describe(records, 'face'))
    output = io.BytesIO()
    PlyData(elements, text=text, byte_order=byte_order).write(output)
    return output.getvalue()


class MeshTests(unittest.TestCase):
    def test_ply_encodings_colors_normals_precision_and_axes(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            for i, (text, order) in enumerate([(True, '<'), (False, '<'), (False, '>')]):
                with self.subTest(text=text, byte_order=order):
                    source = root / f'mesh{i}.ply'
                    source.write_bytes(ply_bytes(text, order))
                    self.assertTrue(ply_has_faces(source))
                    output = root / str(i)
                    entry, info = publish_mesh(source, output, 'm')
                    self.assertEqual((info['vertex_count'], info['triangle_count']), (4, 2))
                    self.assertTrue(info['has_vertex_colors'])
                    self.assertEqual(info['dimensions_m'], {'x':2.,'y':3.,'z':0.})
                    tiles = json.loads((output / entry).read_text())
                    self.assertGreater(tiles['geometricError'], 0)
                    self.assertEqual(tiles['root']['geometricError'], 0)
                    self.assertEqual(tiles['extras']['coordinateMode'], 'source_cartesian')
                    center = np.array(tiles['root']['transform'][12:15])
                    scene = trimesh.load_scene(output / 'model.glb', process=False)
                    mesh = next(iter(scene.geometry.values()))
                    # glTF Y-up is converted back to source Z-up by Cesium.
                    inverse_up = np.array([[1,0,0],[0,0,-1],[0,1,0]])
                    restored = mesh.vertices @ inverse_up.T + center
                    np.testing.assert_allclose(restored, [[500000,4000000,150], [500002,4000000,150],
                                                        [500002,4000003,150], [500000,4000003,150]], atol=1e-7)
                    np.testing.assert_array_equal(mesh.visual.vertex_attributes['color'][:, :3],
                                                  [[255,0,0], [0,255,0], [0,0,255], [255,255,0]])
                    np.testing.assert_allclose(mesh.vertex_normals, [[0,1,0]] * 4, atol=1e-7)
                    self.assertEqual(len(mesh.faces), 2)

    def test_obj_negative_indices_groups_units_and_materials(self):
        data = ('mtllib missing.mtl\nusemtl external\n'
                'v 500000000 4000000000 150000 1 0 0\n'
                'v 500002000 4000000000 150000 0 1 0\n'
                'v 500002000 4000003000 150000 0 0 1\n'
                'v 500000000 4000003000 150000 1 1 0\n'
                'g floor\nf -4 -3 -2 -1\n'
                'g reverse\nf 3 2 1\n')
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'survey.obj'
            source.write_text(data)
            _, info = publish_mesh(source, root / 'tiles', 'mm')
            self.assertEqual(info['triangle_count'], 3)
            self.assertTrue(info['material_omitted'])
            self.assertTrue(info['has_vertex_colors'])
            self.assertEqual(info['dimensions_m'], {'x':2.,'y':3.,'z':0.})
            tiles = json.loads((root / 'tiles/tileset.json').read_text())
            np.testing.assert_allclose(tiles['root']['transform'][12:15], [500001,4000001.5,150])
            loaded = trimesh.load_scene(root / 'tiles/model.glb', process=False)
            vertices = np.concatenate([m.vertices for m in loaded.geometry.values()])
            np.testing.assert_allclose(np.ptp(vertices, axis=0), [2,0,3])

    def test_concave_ply_polygons_preserve_area_and_winding(self):
        points = np.array([[0,0,0], [3,0,0], [3,3,0], [1.5,1,0], [0,3,0]], dtype=float)
        for order in [np.arange(5), np.arange(5)[::-1]]:
            faces = list(triangulate_face(order, points))
            self.assertEqual(len(faces), 3)
            areas = [np.cross(points[b] - points[a], points[c] - points[a])[2] / 2 for a,b,c in faces]
            expected_sign = 1 if order[0] == 0 else -1
            self.assertTrue(all(a * expected_sign > 0 for a in areas))
            self.assertAlmostEqual(sum(areas), 6 * expected_sign)
        for indices in [[0,1,9], [-1,1,2], [0,1], [0,1,1,2], [0.,1.,2.]]:
            with self.assertRaises(PointCloudError):
                list(triangulate_face(indices, points))

    def test_obj_relative_indices_are_scoped_to_each_face(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'groups.obj'
            source.write_text('v 0 0 0\nv 1 0 0\nv 0 1 0\nf -3 -2 -1\n'
                              'v 10 0 0\nv 11 0 0\nv 10 1 0\nf -3 -2 -1\n')
            publish_mesh(source, root / 'tiles', 'm')
            scene = trimesh.load_scene(root / 'tiles/model.glb', process=False)
            mesh = next(iter(scene.geometry.values()))
            centers = mesh.vertices[mesh.faces].mean(axis=1)
            self.assertAlmostEqual(abs(centers[1,0] - centers[0,0]), 10)

    def test_rejects_invalid_and_oversized_meshes(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'bad.obj'
            for face in ['f 0 1 2', 'f 1 2 9', 'f -9 -2 -1', 'f 1 2', 'f a b c', '']:
                source.write_text('v 0 0 0\nv 1 0 0\nv 0 1 0\n' + face)
                with self.subTest(face=face), self.assertRaises(PointCloudError):
                    publish_mesh(source, root / 'tiles', 'm')
            source.write_text('v nan 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3')
            with self.assertRaises(PointCloudError):
                publish_mesh(source, root / 'tiles', 'm')
            source.write_bytes(ply_bytes())
            with patch('backend.mesh.MAX_MESH_BYTES', 1), self.assertRaises(PointCloudError):
                publish_mesh(source, root / 'tiles', 'm')
            with patch('backend.mesh.MAX_MESH_VERTICES', 3), self.assertRaises(PointCloudError):
                ply_has_faces(source)
            source.write_bytes(b'ply\nformat ascii 1.0\nelement face nope\nend_header\n')
            with self.assertRaises(PointCloudError):
                ply_has_faces(source)

    def test_api_ply_detection_obj_persistence_and_old_database_migration(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            app = create_app(root / 'app.db', root / 'default')
            ready_models = []
            with TestClient(app) as client:
                for name, content, expected in [('surface.ply', ply_bytes(False), 'model'),
                                                ('points.ply', ply_bytes(faces=False), 'point_cloud'),
                                                ('triangle.obj', b'v 0 0 0\nv 2 0 0\nv 0 3 0\nf 1 2 3\n', 'model')]:
                    response = client.post('/api/assets', files={'file': (name, content)})
                    self.assertEqual(response.status_code, 202, response.text)
                    asset_id = response.json()['id']
                    app.state.asset_store.executor.submit(lambda:None).result(timeout=30)
                    asset = client.get(f'/api/assets/{asset_id}').json()
                    self.assertEqual(asset['status'], 'COMPLETE', asset)
                    self.assertEqual(asset['kind'], expected)
                    self.assertNotIn('mesh_info_json', asset)
                    if expected == 'model':
                        self.assertIsNone(asset['analysis'])
                        self.assertGreater(asset['mesh_info']['triangle_count'], 0)
                        self.assertEqual(client.get(asset['tileset_url'].replace('tileset.json','model.glb')).content[:4], b'glTF')
                        ready_models.append(asset)
                    else:
                        self.assertIsNone(asset['mesh_info'])
                        self.assertEqual(asset['analysis']['valid_point_count'], 4)
                        self.assertEqual(client.get(f'/api/assets/{asset_id}/preview').status_code, 200)
                    self.assertEqual(client.get(asset['source_url']).content, content)
            with TestClient(create_app(root / 'app.db', root / 'default')) as client:
                for saved in ready_models:
                    asset = client.get(f'/api/assets/{saved["id"]}').json()
                    self.assertEqual(asset['mesh_info'], saved['mesh_info'])
                    self.assertEqual(client.get(asset['tileset_url']).status_code, 200)
            # Simulate the pre-mesh schema and verify additive migration retains rows.
            with connect_database(root / 'app.db') as connection:
                connection.execute('ALTER TABLE assets DROP COLUMN mesh_info_json')
            with TestClient(create_app(root / 'app.db', root / 'default')) as client:
                assets = client.get('/api/assets').json()['items']
                self.assertEqual(len(assets), 3)
                self.assertTrue(all(a['mesh_info'] is None for a in assets))
