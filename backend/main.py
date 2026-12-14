"""FastAPI entry point: run from the repository root with uvicorn backend.main:app."""

from contextlib import asynccontextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
from typing import Literal
from uuid import uuid4
from tempfile import TemporaryDirectory

from fastapi import FastAPI, File, Form, HTTPException, Response, UploadFile, status
from pydantic import BaseModel, ConfigDict, Field
from laspy.errors import LaspyException
from plyfile import PlyParseError

from backend.database import connect_database, initialize_database
from backend.point_cloud import analyze_point_cloud, PointCloudError, SUPPORTED_EXTENSIONS
from backend.default_point_cloud import DefaultPointCloud
from backend.assets import AssetStore, asset_router
from backend.config import format_size_limit
from backend.registration import RegistrationStore, registration_router
from backend.goaf_volume import GoafVolumeStore, goaf_volume_router
from backend.terrain import terrain_router, service_config
from backend.examples.surface_underground import example_router
from backend.control_points import control_point_router
from backend.reconstruction import ReconstructionStore, reconstruction_router
from backend.georeference import point_cloud_georeference


DEFAULT_DATABASE_PATH = Path(__file__).resolve().parent / "data" / "app.db"


class DatasetCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    kind: Literal["point_cloud", "model", "terrain", "imagery"] = "point_cloud"
    tileset_url: str | None = Field(default=None, min_length=1, max_length=2048)
    description: str = Field(default="", max_length=5000)


class Dataset(DatasetCreate):
    id: str
    created_at: datetime


def create_app(database_path: str | Path | None = None,
               default_cloud_dir: str | Path | None = None,
               asset_dir: str | Path | None = None) -> FastAPI:
    db_path = Path(
        database_path
        if database_path is not None
        else os.environ.get("MINE_DATABASE_PATH", str(DEFAULT_DATABASE_PATH))
    ).resolve()
    default_cloud = DefaultPointCloud(
        Path(default_cloud_dir) if default_cloud_dir is not None
        else Path(__file__).resolve().parent.parent / "point_clouds"
    )
    assets = AssetStore(db_path, Path(asset_dir) if asset_dir else db_path.parent / 'assets')
    registrations = RegistrationStore(assets)

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        initialize_database(db_path)
        assets.start()
        try:
            yield
        finally:
            assets.close()

    application = FastAPI(
        title="矿山地上地下一体化可视化后端",
        description="本地文件上传、SQLite 资产管理、点云分析与 3D Tiles 切片发布。",
        version="0.2.0",
        lifespan=lifespan,
    )
    application.state.database_path = db_path
    application.state.asset_store = assets
    application.include_router(asset_router(assets))
    application.include_router(registration_router(registrations))
    application.include_router(goaf_volume_router(GoafVolumeStore(assets)))
    terrain_config = db_path.parent / 'tianditu.json'
    application.include_router(terrain_router(db_path.parent / 'terrain-cache', terrain_config))
    application.include_router(example_router(db_path.parent / 'scene-examples'))
    application.include_router(control_point_router())
    application.include_router(reconstruction_router(ReconstructionStore(assets)))

    @application.get('/api/config', tags=['系统'])
    def client_config():
        return {'max_upload_bytes': assets.max_upload_bytes,
                'max_upload_label': format_size_limit(assets.max_upload_bytes),
                'max_tiling_points': assets.max_tiling_points,
                'terrain': service_config(terrain_config)}

    @application.get("/api/point-cloud/default", tags=["点云分析"])
    def get_default_point_cloud():
        """Read statistics and a bounded preview from the same configured source."""
        try:
            cloud = default_cloud.read(assets.max_upload_bytes)
            if cloud.get('analysis'):
                source, _ = default_cloud.select()
                return {**cloud, 'georeference': point_cloud_georeference(source, cloud['analysis'])}
            return cloud
        except PointCloudError as error:
            raise HTTPException(400, str(error)) from error
        except (ValueError, UnicodeError, EOFError, OSError, KeyError, LaspyException, PlyParseError) as error:
            raise HTTPException(400, "默认点云读取失败，请检查文件是否完整以及目录访问权限") from error

    @application.get("/api/point-cloud/analyses", tags=["点云分析"])
    def list_point_cloud_analyses():
        with connect_database(db_path) as connection:
            rows = connection.execute(
                "SELECT result_json FROM point_cloud_analyses ORDER BY analyzed_at DESC, id DESC LIMIT 20"
            ).fetchall()
        return [json.loads(row["result_json"]) for row in rows]

    @application.post("/api/point-cloud/analyze", status_code=201, tags=["点云分析"])
    def analyze_uploaded_point_cloud(
        file: UploadFile = File(...),
        coordinate_unit: Literal["m", "cm", "mm"] = Form(...),
    ):
        """Analyze a local/projected Cartesian point cloud; keep results, discard source."""
        filename = (file.filename or "").replace("\\", "/").rsplit("/", 1)[-1]
        extension = Path(filename).suffix.lower()
        try:
            if extension not in SUPPORTED_EXTENSIONS:
                raise HTTPException(400, "支持 PCD、LAS、LAZ、PLY、XYZ、TXT、CSV 格式")
            if file.size is not None and file.size > assets.max_upload_bytes:
                raise HTTPException(413, f'点云文件最大 {format_size_limit(assets.max_upload_bytes)}')
            with TemporaryDirectory(prefix="mine-point-cloud-") as directory:
                source = Path(directory) / ("source" + extension)
                total_bytes = 0
                with source.open("wb") as stream:
                    while block := file.file.read(1024 * 1024):
                        total_bytes += len(block)
                        if total_bytes > assets.max_upload_bytes:
                            raise HTTPException(413, f'点云文件最大 {format_size_limit(assets.max_upload_bytes)}')
                        stream.write(block)
                if not total_bytes:
                    raise HTTPException(400, "请选择包含点数据的非空文件")
                try:
                    result = analyze_point_cloud(source, filename, coordinate_unit)
                except PointCloudError as error:
                    raise HTTPException(400, str(error)) from error
                except (ValueError, UnicodeError, EOFError, OSError, KeyError, LaspyException, PlyParseError) as error:
                    raise HTTPException(400, "无法解析点云，请检查文件格式及数据是否完整") from error
            result["analysis_id"] = str(uuid4())
            result["analyzed_at"] = datetime.now(timezone.utc).isoformat()
            with connect_database(db_path) as connection:
                connection.execute(
                    "INSERT INTO point_cloud_analyses (id, analyzed_at, result_json) VALUES (?, ?, ?)",
                    (result["analysis_id"], result["analyzed_at"], json.dumps(result, ensure_ascii=False, allow_nan=False)),
                )
            return result
        finally:
            file.file.close()

    @application.get("/api/health", tags=["系统"])
    def health() -> dict:
        with connect_database(db_path) as connection:
            connection.execute("SELECT 1").fetchone()
        return {"status": "ok", "database": "sqlite", "sqlite_version": sqlite3.sqlite_version}

    @application.get("/api/datasets", response_model=list[Dataset], tags=["数据集"])
    def list_datasets():
        with connect_database(db_path) as connection:
            return [dict(row) for row in connection.execute(
                "SELECT * FROM datasets ORDER BY created_at DESC, id DESC"
            ).fetchall()]

    @application.post(
        "/api/datasets", response_model=Dataset,
        status_code=status.HTTP_201_CREATED, tags=["数据集"],
    )
    def create_dataset(payload: DatasetCreate):
        dataset = {
            **payload.model_dump(),
            "id": str(uuid4()),
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        with connect_database(db_path) as connection:
            connection.execute(
                """INSERT INTO datasets
                   (id, name, kind, tileset_url, description, created_at)
                   VALUES (:id, :name, :kind, :tileset_url, :description, :created_at)""",
                dataset,
            )
        return dataset

    @application.get("/api/datasets/{dataset_id}", response_model=Dataset, tags=["数据集"])
    def get_dataset(dataset_id: str):
        with connect_database(db_path) as connection:
            row = connection.execute(
                "SELECT * FROM datasets WHERE id = ?", (dataset_id,)
            ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="数据集不存在")
        return dict(row)

    @application.delete(
        "/api/datasets/{dataset_id}", status_code=status.HTTP_204_NO_CONTENT,
        response_class=Response, tags=["数据集"],
    )
    def delete_dataset(dataset_id: str):
        with connect_database(db_path) as connection:
            cursor = connection.execute("DELETE FROM datasets WHERE id = ?", (dataset_id,))
            if cursor.rowcount == 0:
                raise HTTPException(status_code=404, detail="数据集不存在")
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    return application


app = create_app()
