import io
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest
import zipfile

from fastapi.testclient import TestClient
import numpy as np

from backend.main import create_app
from backend.database import connect_database
from backend.point_cloud import analyze_point_cloud
from backend.tiling import tile_point_cloud


def simple_glb():
    positions = np.array([[0, 0, 0], [2, 0, 0], [0, 2, 0]], dtype='<f4').tobytes()
    document = {'asset': {'version': '2.0'}, 'scene': 0, 'scenes': [{'nodes': [0]}],
                'nodes': [{'mesh': 0}], 'meshes': [{'primitives': [{'attributes': {'POSITION': 0}}]}],
                'buffers': [{'byteLength': len(positions)}],
                'bufferViews': [{'buffer': 0, 'byteLength': len(positions)}],
                'accessors': [{'bufferView': 0, 'componentType': 5126, 'count': 3, 'type': 'VEC3',
                               'min': [0, 0, 0], 'max': [2, 2, 0]}]}
    text = json.dumps(document).encode()
    text += b' ' * (-len(text) % 4)
    return struct.pack('<4s2I', b'glTF', 2, 28 + len(text) + len(positions)) + struct.pack('<2I', len(text), 0x4E4F534A) + text + struct.pack('<2I', len(positions), 0x004E4942) + positions


class AssetTests(unittest.TestCase):
    def test_automatic_upload_categories_and_ply_content_detection(self):
        vertices = b'ply\nformat ascii 1.0\nelement vertex 3\nproperty float x\nproperty float y\nproperty float z\nend_header\n0 0 0\n1 0 0\n0 1 0\n'
        faces = vertices.replace(b'end_header', b'element face 1\nproperty list uchar int vertex_indices\nend_header') + b'3 0 1 2\n'
        with TemporaryDirectory() as directory:
            root = Path(directory)
            app = create_app(root/'app.db', root/'default')
            with TestClient(app) as client:
                for filename, payload, expected in [
                    ('cloud.xyz', b'0 0 0\n1 2 3\n', 'point_cloud'),
                    ('model.obj', b'v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n', 'model'),
                    ('model.glb', simple_glb(), 'model'),
                    ('height.tif', b'II*\0' + bytes(20), 'terrain'),
                    ('vertices.ply', vertices, 'point_cloud'), ('faces.ply', faces, 'model')]:
                    response = client.post('/api/assets', files={'file': (filename, payload)})
                    self.assertEqual(response.status_code, 202, response.text)
                    ready = self.wait_job(app, client, response.json()['id'])
                    self.assertEqual(ready['status'], 'COMPLETE', ready)
                    self.assertEqual(ready['kind'], expected)

    def test_explicit_upload_category_is_saved_and_incompatible_content_is_rejected(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            app = create_app(root/'app.db', root/'default')
            with TestClient(app) as client:
                for filename, payload, kind in [('points.xyz',b'0 0 0\n1 0 0\n','point_cloud'),
                                                 ('model.glb',simple_glb(),'model'),
                                                 ('height.tif',b'II*\0' + bytes(20),'terrain')]:
                    response=client.post('/api/assets',files={'file':(filename,payload)},data={'kind':kind})
                    self.assertEqual(response.status_code,202,response.text)
                    self.assertEqual(response.json()['kind'],kind)
                    ready=self.wait_job(app,client,response.json()['id'])
                    self.assertEqual(ready['kind'],kind)
                    self.assertEqual(ready['status'],'COMPLETE',ready)
                for filename,kind in [('a.las','model'),('a.glb','terrain'),('a.tif','point_cloud')]:
                    response=client.post('/api/assets',files={'file':(filename,b'not used')},data={'kind':kind})
                    self.assertEqual(response.status_code,400,response.text)
                self.assertEqual(client.post('/api/assets',files={'file':('a.xyz',b'0 0 0')},data={'kind':'invalid'}).status_code,422)
                vertices=b'ply\nformat ascii 1.0\nelement vertex 3\nproperty float x\nproperty float y\nproperty float z\nend_header\n0 0 0\n1 0 0\n0 1 0\n'
                faces=vertices.replace(b'end_header',b'element face 1\nproperty list uchar int vertex_indices\nend_header')+b'3 0 1 2\n'
                for payload,kind in [(vertices,'model'),(faces,'point_cloud')]:
                    response=client.post('/api/assets',files={'file':('a.ply',payload)},data={'kind':kind})
                    self.assertEqual(response.status_code,400,response.text)
                    self.assertIn('PLY',response.json()['detail'])

    def test_category_filter_uses_persisted_kind_and_excludes_removed_assets(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            with TestClient(create_app(root/'app.db', root/'default')) as client:
                with connect_database(root/'app.db') as connection:
                    for name, kind, extension, status, deleted in [
                        ('cloud', 'point_cloud', '.ply', 'COMPLETE', None),
                        ('mesh', 'model', '.ply', 'COMPLETE', None),
                        ('elevation', 'terrain', '.tif', 'COMPLETE', None),
                        ('failed', 'point_cloud', '.las', 'ERROR', None),
                        ('removed', 'terrain', '.tif', 'COMPLETE', '2026-12-13'),
                    ]:
                        connection.execute('''INSERT INTO assets
                            (name,source_name,source_extension,kind,status,size_bytes,coordinate_unit,created_at,deleted_at)
                            VALUES (?,?,?,?,?,1,'m','2026-12-13',?)''',
                            (name,name+extension,extension,kind,status,deleted))
                self.assertEqual(len(client.get('/api/assets').json()['items']),4)
                for kind, names in [('point_cloud', ['failed','cloud']),('model',['mesh']),('terrain',['elevation'])]:
                    items=client.get('/api/assets',params={'kind':kind}).json()['items']
                    self.assertEqual([item['name'] for item in items],names)
                    self.assertTrue(all(item['kind']==kind for item in items))
                self.assertEqual(client.get('/api/assets?kind=invalid').status_code,422)
            with TestClient(create_app(root/'app.db',root/'default')) as client:
                self.assertEqual(client.get('/api/assets?kind=model').json()['items'][0]['name'],'mesh')

    def wait_job(self, app, client, asset_id):
        app.state.asset_store.executor.submit(lambda: None).result(timeout=30)
        return client.get(f'/api/assets/{asset_id}').json()

    def test_upload_publish_preview_restart_and_soft_delete(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            app = create_app(root / 'app.db', root / 'default')
            with TestClient(app) as client:
                response = client.post('/api/assets', files={'file': ('巷道.xyz', b'0 0 0\n10000 0 0\nnan 0 0\n')}, data={'coordinate_unit': 'mm'})
                self.assertEqual(response.status_code, 202, response.text)
                asset_id = response.json()['id']
                ready = self.wait_job(app, client, asset_id)
                self.assertEqual(ready['status'], 'COMPLETE', ready)
                self.assertEqual(ready['analysis']['valid_point_count'], 2)
                self.assertEqual(ready['analysis']['principal_axis_span_m'], 10)
                tileset = client.get(ready['tileset_url']).json()
                tile_url = ready['tileset_url'].rsplit('/', 1)[0] + '/' + tileset['root']['content']['uri']
                tile = client.get(tile_url)
                self.assertEqual(tile.status_code, 200)
                self.assertEqual(tile.content[:4], b'pnts')
                self.assertEqual(client.get(ready['source_url']).content, b'0 0 0\n10000 0 0\nnan 0 0\n')
                preview = client.get(f'/api/assets/{asset_id}/preview').json()
                self.assertEqual(preview['filename'], '巷道.xyz')
                self.assertEqual(preview['asset_id'], asset_id)
                np.testing.assert_allclose(preview['preview']['points'], [[-5, 0, 0], [5, 0, 0]])
                # Old persisted previews gain the statistic once without rebuilding tiles.
                saved = root / 'assets' / str(asset_id) / 'preview.json'
                old_preview = json.loads(saved.read_text(encoding='utf-8'))
                del old_preview['analysis']['outlier_analysis']
                saved.write_text(json.dumps(old_preview), encoding='utf-8')
                app.state.asset_store.update(asset_id, analysis_json=json.dumps(old_preview['analysis']))
                with patch('backend.assets.analyze_point_cloud', wraps=analyze_point_cloud) as analyze:
                    for _ in range(2):
                        updated = client.get(f'/api/assets/{asset_id}/preview')
                        self.assertEqual(updated.status_code, 200, updated.text)
                        self.assertEqual(updated.json()['analysis']['outlier_analysis']['status'], 'insufficient_points')
                    self.assertEqual(analyze.call_count, 1)
                self.assertIn('outlier_analysis', client.get(f'/api/assets/{asset_id}').json()['analysis'])
                self.assertEqual(client.get(tile_url).content, tile.content)
                saved.unlink()
                rebuilt = client.get(f'/api/assets/{asset_id}/preview')
                self.assertEqual(rebuilt.status_code, 200, rebuilt.text)
                self.assertEqual(rebuilt.json()['analysis']['outlier_analysis']['status'], 'insufficient_points')
                self.assertTrue(saved.is_file())
                # The file route cannot escape its published subtree.
                self.assertEqual(client.get(f'/api/assets/{asset_id}/tiles/%2e%2e%2fsource.xyz').status_code, 404)
            with TestClient(create_app(root / 'app.db', root / 'default')) as client:
                self.assertEqual(client.get('/api/assets').json()['items'][0]['id'], asset_id)
                self.assertEqual(client.delete(f'/api/assets/{asset_id}').status_code, 204)
                self.assertEqual(client.get('/api/assets').json(), {'items': []})
                self.assertEqual(client.get(ready['source_url']).status_code, 404)
                self.assertTrue((root / 'assets' / str(asset_id) / 'source.xyz').is_file())

    def test_spatial_tiling_full_leaf_coverage_bounds_and_alignment(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'cloud.xyz'
            original = np.array([[500000 + i * .1, 4000000 + (i % 3), 150 + (i % 5)] for i in range(101)])
            np.savetxt(source, original)
            analysis = analyze_point_cloud(source, source.name, 'm')
            with patch('backend.tiling.LEAF_POINTS', 12), patch('backend.tiling.COARSE_POINTS', 4):
                tile_point_cloud(source, root / 'tiles', analysis)
            document = json.loads((root / 'tiles/tileset.json').read_text())
            self.assertEqual(document['extras']['coordinateMode'], 'source_cartesian')
            self.assertEqual(document['root']['transform'][12:15], [analysis['centroid'][axis] for axis in 'xyz'])
            leaf_points = []

            def inspect(node, parent_error=float('inf')):
                self.assertLessEqual(node['geometricError'], parent_error)
                binary = (root / 'tiles' / node['content']['uri']).read_bytes()
                magic, version, size, ft_len, binary_len, batch_len, _ = struct.unpack('<4s6I', binary[:28])
                self.assertEqual((magic, version, size), (b'pnts', 1, len(binary)))
                self.assertEqual((28 + ft_len) % 8, 0)
                self.assertEqual(len(binary) % 8, 0)
                feature = json.loads(binary[28:28 + ft_len])
                points = np.frombuffer(binary, dtype='<f4', count=feature['POINTS_LENGTH'] * 3, offset=28 + ft_len).reshape(-1, 3) + feature['RTC_CENTER']
                box = node['boundingVolume']['box']
                self.assertTrue(np.all(np.abs(points - box[:3]) < np.array([box[3], box[7], box[11]]) + 1e-5))
                if node.get('children'):
                    for child in node['children']: inspect(child, node['geometricError'])
                else:
                    self.assertEqual(node['geometricError'], 0)
                    leaf_points.extend(points.tolist())
            inspect(document['root'])
            self.assertEqual(len(leaf_points), len(original))
            restored = np.array(leaf_points) + [analysis['centroid'][axis] for axis in 'xyz']
            np.testing.assert_allclose(restored[np.argsort(restored[:, 0])], original, atol=1e-5)
            self.assertFalse((root / 'tiles/coordinates.tmp').exists())

    def test_prepared_tiles_archive_and_glb(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            app = create_app(root / 'app.db', root / 'default')
            with TestClient(app) as client:
                glb = simple_glb()
                response = client.post('/api/assets', files={'file': ('triangle.glb', glb)})
                ready = self.wait_job(app, client, response.json()['id'])
                self.assertEqual(ready['status'], 'COMPLETE', ready)
                tileset = client.get(ready['tileset_url']).json()
                self.assertEqual(tileset['asset']['version'], '1.1')
                self.assertGreater(tileset['geometricError'], 0)
                self.assertEqual(client.get(ready['tileset_url'].replace('tileset.json', 'model.glb')).content, glb)
                # A complete archive can contain a wrapper folder.
                archive = io.BytesIO()
                with zipfile.ZipFile(archive, 'w') as saved:
                    saved.writestr('dataset/tileset.json', json.dumps(tileset))
                    saved.writestr('dataset/model.glb', glb)
                response = client.post('/api/assets', files={'file': ('prepared.zip', archive.getvalue())})
                ready = self.wait_job(app, client, response.json()['id'])
                self.assertEqual(ready['status'], 'COMPLETE', ready)
                self.assertIn('/dataset/tileset.json', ready['tileset_url'])

    def test_invalid_uploads_and_interrupted_jobs(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            app = create_app(root / 'app.db', root / 'default')
            with TestClient(app) as client:
                for name, data, status in [('a.exe', b'abc', 400), ('a.xyz', b'', 400)]:
                    self.assertEqual(client.post('/api/assets', files={'file': (name, data)}).status_code, status)
                with patch.object(app.state.asset_store, 'max_upload_bytes', 3):
                    self.assertEqual(client.post('/api/assets', files={'file': ('a.xyz', b'0 0 0')}).status_code, 413)
                response = client.post('/api/assets', files={'file': ('broken.pcd', b'broken')})
                ready = self.wait_job(app, client, response.json()['id'])
                self.assertEqual(ready['status'], 'ERROR')
                self.assertTrue(ready['error'])
                self.assertEqual(client.get(ready['source_url']).status_code, 200)
                with connect_database(root / 'app.db') as connection:
                    connection.execute("UPDATE assets SET status='PROCESSING' WHERE id=?", (ready['id'],))
            with TestClient(create_app(root / 'app.db', root / 'default')) as client:
                self.assertEqual(client.get(f'/api/assets/{ready["id"]}').json()['status'], 'ERROR')

    def test_zip_traversal_and_remote_references_rejected(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            app = create_app(root / 'app.db', root / 'default')
            with TestClient(app) as client:
                for paths in [ {'../escape.txt': b'bad'}, {'tileset.json': json.dumps({'root': {'boundingVolume': {'sphere': [0,0,0,1]}, 'content': {'uri': 'https://api.cesium.com/remote'}}})} ]:
                    archive = io.BytesIO()
                    with zipfile.ZipFile(archive, 'w') as saved:
                        for name, data in paths.items(): saved.writestr(name, data)
                    response = client.post('/api/assets', files={'file': ('unsafe.zip', archive.getvalue())})
                    ready = self.wait_job(app, client, response.json()['id'])
                    self.assertEqual(ready['status'], 'ERROR', ready)
                self.assertFalse((root / 'assets/escape.txt').exists())
