from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fastapi.testclient import TestClient

from backend.main import create_app


class BackendTests(unittest.TestCase):
    def test_dataset_persists_after_restart_and_can_be_deleted(self):
        with TemporaryDirectory() as directory:
            database_path = Path(directory) / "nested" / "test.db"
            with TestClient(create_app(database_path)) as client:
                self.assertEqual(client.get("/api/health").json()["database"], "sqlite")
                self.assertEqual(client.get("/api/datasets").json(), [])
                response = client.post("/api/datasets", json={
                    "name": "测试巷道", "kind": "point_cloud",
                    "tileset_url": "/data/test/tileset.json",
                    "description": "接口持久化测试",
                })
                self.assertEqual(response.status_code, 201)
                dataset = response.json()
                self.assertTrue(database_path.is_file())
            with TestClient(create_app(database_path)) as client:
                self.assertEqual(client.get("/api/datasets").json(), [dataset])
                self.assertEqual(client.get(f'/api/datasets/{dataset["id"]}').json(), dataset)
                self.assertEqual(client.delete(f'/api/datasets/{dataset["id"]}').status_code, 204)
                self.assertEqual(client.get(f'/api/datasets/{dataset["id"]}').status_code, 404)
                self.assertEqual(client.get("/api/datasets").json(), [])

    def test_invalid_input_does_not_create_records(self):
        with TemporaryDirectory() as directory:
            with TestClient(create_app(Path(directory) / "test.db")) as client:
                for payload in ({"name": "   "}, {"name": "巷道", "kind": "unknown"}):
                    self.assertEqual(client.post("/api/datasets", json=payload).status_code, 422)
                self.assertEqual(client.get("/api/datasets").json(), [])
                self.assertEqual(client.delete("/api/datasets/missing").status_code, 404)


if __name__ == "__main__":
    unittest.main()
