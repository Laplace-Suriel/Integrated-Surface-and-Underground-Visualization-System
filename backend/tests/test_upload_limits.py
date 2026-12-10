import io
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest

from fastapi import HTTPException, UploadFile
from fastapi.testclient import TestClient

from backend.config import upload_limit_bytes, tiling_limit_points
from backend.assets import asset_router
from backend.main import create_app


class UploadLimitTests(unittest.TestCase):
    def test_default_and_environment_configuration(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(upload_limit_bytes(), 2 * 1024**3)
            self.assertEqual(tiling_limit_points(), 50_000_000)
        with patch.dict(os.environ, {'MINE_MAX_TILING_POINTS': '60000000'}):
            self.assertEqual(tiling_limit_points(), 60_000_000)
        with patch.dict(os.environ, {'MINE_MAX_UPLOAD_MIB': '4096'}):
            self.assertEqual(upload_limit_bytes(), 4 * 1024**3)
        for value in ['0', '-1', 'abc', '1.5']:
            with patch.dict(os.environ, {'MINE_MAX_UPLOAD_MIB': value}):
                with self.assertRaises(ValueError):
                    upload_limit_bytes()
            with patch.dict(os.environ, {'MINE_MAX_TILING_POINTS': value}):
                with self.assertRaises(ValueError):
                    tiling_limit_points()

    def test_config_and_all_file_routes_share_the_limit(self):
        with TemporaryDirectory() as directory, patch.dict(os.environ, {'MINE_MAX_UPLOAD_MIB': '4096'}):
            root = Path(directory)
            app = create_app(root / 'app.db', root / 'default')
            with TestClient(app) as client:
                config = client.get('/api/config').json()
                self.assertEqual(config['max_upload_bytes'], 4 * 1024**3)
                self.assertEqual(config['max_upload_label'], '4 GiB')
                self.assertEqual(config['max_tiling_points'], app.state.asset_store.max_tiling_points)
                data = b'0 0 0\n1 0 0\n'
                # Exercise exact byte boundaries with a small payload, without
                # allocating gigabytes just to test the size checks.
                app.state.asset_store.max_upload_bytes = len(data)
                upload = client.post('/api/assets', files={'file': ('a.xyz', data)})
                self.assertEqual(upload.status_code, 202, upload.text)
                app.state.asset_store.executor.submit(lambda: None).result(timeout=30)
                asset_id = upload.json()['id']
                self.assertEqual(client.get(f'/api/assets/{asset_id}/preview').status_code, 200)
                self.assertEqual(client.post('/api/point-cloud/analyze', files={'file': ('a.xyz', data)},
                                             data={'coordinate_unit': 'm'}).status_code, 201)
                for url in ['/api/assets', '/api/point-cloud/analyze']:
                    response = client.post(url, files={'file': ('a.xyz', data + b' ')}, data={'coordinate_unit': 'm'})
                    self.assertEqual(response.status_code, 413, response.text)
                    self.assertIn('12 bytes', response.json()['detail'])
                root.joinpath('default').mkdir(exist_ok=True)
                root.joinpath('default/a.xyz').write_bytes(data + b' ')
                self.assertIn('12 bytes', client.get('/api/point-cloud/default').json()['detail'])

    def test_asset_declared_size_above_old_limit_and_stream_enforcement(self):
        with TemporaryDirectory() as directory, patch.dict(os.environ, {'MINE_MAX_UPLOAD_MIB': '2048'}):
            root = Path(directory)
            app = create_app(root / 'app.db', root / 'default')
            router = asset_router(app.state.asset_store)
            endpoint = next(r.endpoint for r in router.routes if 'POST' in r.methods)
            with TestClient(app):
                # Declared-size branch accepts >512 MiB. Stream body remains tiny.
                source = UploadFile(file=io.BytesIO(b'0 0 0\n1 0 0\n'), filename='a.xyz', size=513 * 1024**2)
                self.assertIn('id', endpoint(source, 'm'))
                source = UploadFile(file=io.BytesIO(b'x'), filename='a.xyz', size=2 * 1024**3 + 1)
                with self.assertRaises(HTTPException) as error:
                    endpoint(source, 'm')
                self.assertEqual(error.exception.status_code, 413)
                # Missing size metadata must not bypass the streaming check.
                app.state.asset_store.max_upload_bytes = 4
                source = UploadFile(file=io.BytesIO(b'0 0 0'), filename='a.xyz')
                with self.assertRaises(HTTPException) as error:
                    endpoint(source, 'm')
                self.assertEqual(error.exception.status_code, 413)
