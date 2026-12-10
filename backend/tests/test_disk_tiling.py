import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest

from fastapi.testclient import TestClient
import numpy as np

from backend.main import create_app
from backend.point_cloud import analyze_point_cloud, iter_points, PointCloudError
from backend.tiling import tile_point_cloud, Partition


class DiskTilingTests(unittest.TestCase):
    def test_duplicate_and_skewed_points_terminate_and_preserve_every_record(self):
        for original in [np.zeros((80, 3)), np.concatenate((np.zeros((79, 3)), [[1e6, 2, 3]]))]:
            with self.subTest(outlier=original[-1].tolist()), TemporaryDirectory() as directory:
                root = Path(directory)
                source = root / 'cloud.xyz'
                np.savetxt(source, original)
                cache = root / 'cache.bin'
                analysis = analyze_point_cloud(source, source.name, 'mm', coordinate_cache=cache)
                counts = []
                observe = Partition.observe

                def checked_observe(partition, block):
                    counts.append(len(block))
                    observe(partition, block)

                with patch('backend.tiling.LEAF_POINTS', 7), patch('backend.tiling.COARSE_POINTS', 3), \
                     patch('backend.point_cloud.CHUNK_SIZE', 11), patch.object(Partition, 'observe', checked_observe):
                    tile_point_cloud(source, root / 'tiles', analysis, coordinate_cache=cache)
                restored = []

                def inspect(node):
                    data = (root / 'tiles' / node['content']['uri']).read_bytes()
                    _, _, _, ft_len, *_ = struct.unpack('<4s6I', data[:28])
                    feature = json.loads(data[28:28 + ft_len])
                    if 'children' in node:
                        for child in node['children']:
                            inspect(child)
                    else:
                        self.assertLessEqual(feature['POINTS_LENGTH'], 7)
                        points = np.frombuffer(data, '<f4', count=feature['POINTS_LENGTH'] * 3, offset=28 + ft_len).reshape(-1, 3)
                        restored.extend((points + feature['RTC_CENTER']).tolist())

                inspect(json.loads((root / 'tiles/tileset.json').read_text())['root'])
                document = json.loads((root / 'tiles/tileset.json').read_text())
                np.testing.assert_allclose(document['root']['transform'][12:15],
                                           np.array([analysis['centroid'][a] for a in 'xyz']) * .001)
                self.assertEqual(len(restored), len(original))
                restored = np.array(restored) / .001 + [analysis['centroid'][a] for a in 'xyz']
                np.testing.assert_allclose(restored[np.argsort(restored[:, 0])], original, atol=1e-4)
                self.assertLessEqual(max(counts), 11)
                self.assertFalse(list((root / 'tiles').glob('.tiling-*')))

    def test_ingestion_and_preview_only_decode_source_once(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            app = create_app(root / 'app.db', root / 'default')
            with TestClient(app) as client, patch('backend.point_cloud.iter_points', wraps=iter_points) as decode:
                response = client.post('/api/assets', files={'file': ('a.xyz', b'0 0 0\n1 0 0\nnan 0 0\n')})
                self.assertEqual(response.status_code, 202)
                app.state.asset_store.executor.submit(lambda: None).result(timeout=30)
                asset_id = response.json()['id']
                self.assertEqual(client.get(f'/api/assets/{asset_id}').json()['status'], 'COMPLETE')
                for _ in range(2):
                    preview = client.get(f'/api/assets/{asset_id}/preview').json()
                    self.assertEqual(preview['analysis']['valid_point_count'], 2)
                self.assertEqual(decode.call_count, 1)
                self.assertFalse(list((root / 'assets').rglob('*.bin')))

    def test_limit_and_error_cleanup(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'a.xyz'
            source.write_text('0 0 0\n1 0 0\n2 0 0\n')
            with self.assertRaisesRegex(PointCloudError, 'MINE_MAX_TILING_POINTS'):
                analyze_point_cloud(source, source.name, 'm', coordinate_cache=root / 'cache.bin', max_valid_points=2)
            analysis = analyze_point_cloud(source, source.name, 'm')
            with self.assertRaises(PointCloudError):
                tile_point_cloud(source, root / 'tiles', analysis, max_points=2)
            with patch('backend.tiling.write_pnts', side_effect=RuntimeError('test failure')):
                with self.assertRaises(RuntimeError):
                    tile_point_cloud(source, root / 'tiles', analysis)
            self.assertFalse(list((root / 'tiles').glob('.tiling-*')))
            # A mid-partition failure must close its input before Windows tries
            # to remove the temporary files, even while the exception is alive.
            observe = Partition.observe

            def fail_in_child(partition, points):
                if partition.path.name != 'root.bin':
                    raise RuntimeError('partition failed')
                observe(partition, points)

            with patch('backend.tiling.LEAF_POINTS', 1), patch.object(Partition, 'observe', fail_in_child):
                try:
                    tile_point_cloud(source, root / 'tiles', analysis)
                except RuntimeError as error:
                    self.assertEqual(str(error), 'partition failed')
                    self.assertFalse(list((root / 'tiles').glob('.tiling-*')))
                else:
                    self.fail('Expected the partition failure')
            app = create_app(root / 'app.db', root / 'default')
            app.state.asset_store.max_tiling_points = 2
            with TestClient(app) as client:
                response = client.post('/api/assets', files={'file': ('a.xyz', source.read_bytes())})
                app.state.asset_store.executor.submit(lambda: None).result(timeout=30)
                self.assertEqual(client.get(f'/api/assets/{response.json()["id"]}').json()['status'], 'ERROR')
                self.assertFalse(list((root / 'assets').rglob('.processing-*')))
