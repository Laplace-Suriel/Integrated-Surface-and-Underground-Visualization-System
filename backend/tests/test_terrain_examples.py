import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest
import zlib

from fastapi.testclient import TestClient
import numpy as np

from backend.main import create_app
from backend.terrain import decode_tianditu_dem


class TerrainExampleTests(unittest.TestCase):
    def test_decode_matches_official_int_grid_and_rejects_invalid_payloads(self):
        source = np.arange(150 * 150, dtype='<u2').reshape(150,150) % 1000
        decoded = np.frombuffer(decode_tianditu_dem(zlib.compress(source.tobytes())), '<f4').reshape(64,64)
        indices = np.floor(np.arange(64)*149/63).astype(int)
        np.testing.assert_equal(decoded, source[np.ix_(indices,indices)])
        for raw in [b'', bytes(45001), bytes(44999), bytes(90000)]:
            with self.assertRaises(ValueError): decode_tianditu_dem(zlib.compress(raw))

    def test_dem_proxy_caches_and_does_not_echo_key_in_error(self):
        with TemporaryDirectory() as directory, patch.dict('os.environ', {'MINE_TIANDITU_TOKEN': 'testkey'}):
            root = Path(directory)
            with TestClient(create_app(root/'app.db',root/'default')) as client:
                raw = np.full((150,150),123,dtype='<u2').tobytes()
                with patch('backend.terrain.fetch_service', return_value=(zlib.compress(raw),'application/octet-stream')) as fetch:
                    for _ in range(2):
                        result = client.get('/api/terrain/tianditu/9/843/142')
                        self.assertEqual(result.status_code,200)
                        self.assertEqual(len(result.content),64*64*4)
                        self.assertEqual(np.frombuffer(result.content,'<f4')[0],123)
                    self.assertEqual(fetch.call_count,1)
                self.assertEqual(client.get('/api/terrain/tianditu/15/1/1').status_code,400)
                self.assertEqual(client.get('/api/terrain/imagery/unknown/1/1/1').status_code,400)

    def test_generated_examples_have_one_anchor_and_expected_above_below_ground_positions(self):
        with TemporaryDirectory() as directory:
            root=Path(directory)
            with TestClient(create_app(root/'app.db',root/'default')) as client:
                manifest=client.post('/api/scene-examples').json()
                self.assertTrue(manifest['synthetic'])
                self.assertEqual(len(manifest['datasets']),2)
                self.assertGreater(manifest['datasets'][0]['relative_height_m']['min'],1.9)
                self.assertLess(manifest['datasets'][1]['relative_height_m']['min'],-28)
                anchors=[]
                for item in manifest['datasets']:
                    document=client.get(item['tileset_url']).json()
                    anchors.append(document['extras']['anchor'])
                    self.assertEqual(document['extras']['coordinateMode'],'georeferenced_enu')
                    self.assertGreater(document['geometricError'],0)  # tileset-level SSE must not cull the root
                    tile=client.get(f"/api/scene-examples/{item['id']}/cloud.pnts").content
                    length=struct.unpack_from('<I',tile,12)[0]
                    feature=json.loads(tile[28:28+length])
                    self.assertEqual(feature['POINTS_LENGTH'],item['point_count'])
                    self.assertGreater(len(client.get(item['source_url']).content),0)
                self.assertEqual(anchors[0],anchors[1])
                self.assertEqual(client.get('/api/scene-examples/missing/tileset.json').status_code,404)


if __name__=='__main__': unittest.main()
