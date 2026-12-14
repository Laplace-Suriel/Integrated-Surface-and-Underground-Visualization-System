"""Persistent local asset uploads, processing jobs and file publication."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from threading import Lock
import zipfile
import laspy

from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse
from typing import Annotated, Literal

from backend.asset_formats import publish_glb, unpack_tiles
from backend.database import connect_database
from backend.config import upload_limit_bytes, tiling_limit_points, format_size_limit
from backend.default_point_cloud import DefaultPointCloud, preview_from_cache
from backend.point_cloud import analyze_point_cloud, PointCloudError, SUPPORTED_EXTENSIONS
from backend.tiling import tile_point_cloud
from backend.mesh import ply_has_faces, publish_mesh
from backend.georeference import point_cloud_georeference, validate_source_crs
from pydantic import BaseModel, Field


class AssetLocation(BaseModel):
    source_crs: str = Field(default='', max_length=40)
    note: str = Field(default='', max_length=500)


ASSET_EXTENSIONS = SUPPORTED_EXTENSIONS | {'.obj', '.zip', '.glb', '.tif', '.tiff', '.geotiff'}
logger = logging.getLogger(__name__)


class AssetStore:
    def __init__(self, database: Path, root: Path):
        self.database = database
        self.root = root.resolve()
        self.executor = None
        self.previews = {}
        self.preview_lock = Lock()
        self.max_upload_bytes = upload_limit_bytes()
        self.max_tiling_points = tiling_limit_points()

    def start(self):
        self.root.mkdir(parents=True, exist_ok=True)
        with connect_database(self.database) as connection:
            connection.execute("UPDATE assets SET status='ERROR', error='后端在处理完成前停止，请重新上传' WHERE status IN ('UPLOADING', 'QUEUED', 'PROCESSING')")
            connection.execute("UPDATE registrations SET status='ERROR', error='后端在配准完成前停止，请重新计算' WHERE status IN ('QUEUED','PROCESSING')")
            connection.execute("UPDATE goaf_volumes SET status='ERROR', error='后端在土方量计算完成前停止，请重新计算' WHERE status IN ('QUEUED','PROCESSING')")
            connection.execute("UPDATE reconstructions SET status='ERROR', error='后端在重建完成前停止，请重新计算' WHERE status IN ('QUEUED','PROCESSING')")
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='asset-processor')

    def close(self):
        self.executor.shutdown(wait=True)

    def row(self, asset_id):
        with connect_database(self.database) as connection:
            row = connection.execute('SELECT * FROM assets WHERE id=? AND deleted_at IS NULL', (asset_id,)).fetchone()
        if row is None:
            raise HTTPException(404, '本地数据不存在')
        return dict(row)

    def public(self, row):
        data = dict(row)
        data['analysis'] = json.loads(data.pop('analysis_json')) if data['analysis_json'] else None
        data['mesh_info'] = json.loads(data.pop('mesh_info_json')) if data.get('mesh_info_json') else None
        data.pop('mesh_info_json', None)
        data.pop('analysis_json', None)
        tileset_path = data.pop('tileset_path')
        data.pop('deleted_at', None)
        data['tileset_url'] = f'/api/assets/{data["id"]}/tiles/{tileset_path}' if tileset_path and data['status'] == 'COMPLETE' else None
        data['source_url'] = f'/api/assets/{data["id"]}/source'
        data['type'] = 'DEM' if data['kind'] == 'terrain' else '3DTILES'
        saved_location = data.pop('georeference_json', None)
        if saved_location:
            data['georeference'] = json.loads(saved_location)
        if data['kind'] == 'point_cloud':
            data['georeference'] = point_cloud_georeference(
                self.root / str(data['id']) / ('source' + data['source_extension']), data['analysis'], data.get('source_crs'))
            if data.get('source_crs_note'):
                data['georeference']['note'] = data['source_crs_note']
        return data

    def update(self, asset_id, **fields):
        allowed = {'status', 'percent', 'tileset_path', 'analysis_json', 'mesh_info_json', 'kind', 'error', 'source_crs', 'source_crs_note'}
        if not fields or not set(fields).issubset(allowed):
            raise ValueError('Invalid asset update')
        with connect_database(self.database) as connection:
            connection.execute('UPDATE assets SET ' + ', '.join(f'{key}=?' for key in fields) + ' WHERE id=?',
                               [*fields.values(), asset_id])

    def preview(self, row):
        with self.preview_lock:
            folder = self.root / str(row['id'])
            saved = folder / 'preview.json'
            if saved.is_file():
                cloud = json.loads(saved.read_text(encoding='utf-8'))
                if 'outlier_analysis' not in cloud['analysis']:
                    # Upgrade old statistics once; published tiles and source remain intact.
                    source = folder / ('source' + row['source_extension'])
                    cloud['analysis'] = analyze_point_cloud(source, row['source_name'], row['coordinate_unit'])
                    saved.write_text(json.dumps(cloud, allow_nan=False), encoding='utf-8')
                    self.update(row['id'], analysis_json=json.dumps(cloud['analysis'], allow_nan=False))
                return cloud
            cloud = self.previews.setdefault(row['id'], DefaultPointCloud(folder)).read(self.max_upload_bytes)
            if cloud.get('analysis'):
                cloud['analysis']['filename'] = row['source_name']
                saved.write_text(json.dumps(cloud, allow_nan=False), encoding='utf-8')
                self.update(row['id'], analysis_json=json.dumps(cloud['analysis'], allow_nan=False))
            return cloud

    def process(self, asset_id):
        try:
            row = self.row(asset_id)
            self.update(asset_id, status='PROCESSING', percent=5)
            folder = self.root / str(asset_id)
            source = folder / ('source' + row['source_extension'])
            output = folder / 'tiles'
            is_mesh = row['source_extension'] == '.obj' or (row['source_extension'] == '.ply' and ply_has_faces(source))
            if is_mesh:
                self.update(asset_id, kind='model', percent=15)
                entry, metadata = publish_mesh(source, output, row['coordinate_unit'])
                self.update(asset_id, mesh_info_json=json.dumps(metadata, allow_nan=False), percent=95)
            elif row['kind'] == 'point_cloud':
                (folder / 'config.json').write_text(json.dumps({
                    'filename': source.name, 'coordinate_unit': row['coordinate_unit'],
                }), encoding='utf-8')
                declared = None
                if source.suffix.lower() in {'.las', '.laz'}:
                    with laspy.open(source) as reader:
                        declared = reader.header.point_count
                    # Cache + active partition files + output. This is a planning
                    # estimate; disk errors still propagate if free space changes.
                    required = min(declared, self.max_tiling_points) * 92 + 16 * 1024**2
                    if shutil.disk_usage(folder).free < required:
                        raise PointCloudError(f'切片临时缓存及输出预计需要至少 {format_size_limit(required)} 可用磁盘空间')
                last_progress = 5

                def report(value):
                    nonlocal last_progress
                    if value > last_progress:
                        self.update(asset_id, percent=value)
                        last_progress = value

                with TemporaryDirectory(prefix='.processing-', dir=folder) as temporary:
                    cache = Path(temporary) / 'source-xyz.bin'
                    analysis = analyze_point_cloud(
                        source, row['source_name'], row['coordinate_unit'], coordinate_cache=cache,
                        max_valid_points=self.max_tiling_points,
                        progress=lambda count: report(5 + min(24, int(24 * count / declared))) if declared else None
                    )
                    self.update(asset_id, percent=30, analysis_json=json.dumps(analysis, allow_nan=False))
                    preview = preview_from_cache(source, analysis, cache)
                    (folder / 'preview.json').write_text(json.dumps(preview, allow_nan=False), encoding='utf-8')
                    tile_point_cloud(source, output, analysis, report,
                                     coordinate_cache=cache, max_points=self.max_tiling_points)
                entry = 'tileset.json'
            elif row['source_extension'] == '.zip':
                entry = unpack_tiles(source, output)
            elif row['source_extension'] == '.glb':
                entry = publish_glb(source, output, row['coordinate_unit'])
            else:
                with source.open('rb') as stream:
                    signature = stream.read(4)
                if signature not in {b'II*\0', b'MM\0*', b'II+\0', b'MM\0+'}:
                    raise PointCloudError('不是有效的 TIFF/GeoTIFF 文件')
                entry = None
            self.update(asset_id, status='COMPLETE', percent=100, tileset_path=entry)
        except Exception as error:
            if isinstance(error, (PointCloudError, zipfile.BadZipFile)):
                logger.warning('Asset %s processing failed: %s', asset_id, error)
            else:
                logger.exception('Asset %s processing failed', asset_id)
            message = str(error) if isinstance(error, (PointCloudError, zipfile.BadZipFile)) else '文件处理失败，请检查格式和数据完整性'
            self.update(asset_id, status='ERROR', error=message[:1000])


def asset_router(store: AssetStore):
    router = APIRouter(prefix='/api/assets', tags=['本地数据资产'])

    @router.get('')
    def list_assets(kind: Literal['point_cloud', 'model', 'terrain'] | None = None):
        with connect_database(store.database) as connection:
            query = 'SELECT * FROM assets WHERE deleted_at IS NULL'
            parameters = ()
            if kind is not None:
                query += ' AND kind=?'
                parameters = (kind,)
            rows = connection.execute(query + ' ORDER BY id DESC', parameters).fetchall()
        return {'items': [store.public(row) for row in rows]}

    @router.post('', status_code=202)
    def upload_asset(file: UploadFile = File(...), coordinate_unit: Literal['m', 'cm', 'mm'] = Form('m'),
                     kind: Annotated[Literal['point_cloud', 'model', 'terrain'] | None, Form()] = None):
        filename = (file.filename or '').replace('\\', '/').rsplit('/', 1)[-1]
        extension = Path(filename).suffix.lower()
        asset_id = None
        try:
            if extension not in ASSET_EXTENSIONS:
                raise HTTPException(400, '支持点云 PCD/LAS/LAZ/PLY/XYZ/TXT/CSV、OBJ/PLY 网格、GLB、DEM GeoTIFF 和已切片的 3D Tiles ZIP')
            if file.size is not None and file.size > store.max_upload_bytes:
                raise HTTPException(413, f'本地上传单文件最大 {format_size_limit(store.max_upload_bytes)}')
            if file.size == 0:
                raise HTTPException(400, '请选择非空文件')
            selected_kind = kind
            inferred_kind = ('point_cloud' if extension in SUPPORTED_EXTENSIONS else
                    'terrain' if extension in {'.tif', '.tiff', '.geotiff'} else 'model')
            allowed = {'point_cloud': SUPPORTED_EXTENSIONS, 'model': {'.obj','.ply','.glb','.zip'},
                       'terrain': {'.tif','.tiff','.geotiff'}}
            if selected_kind and extension not in allowed[selected_kind]:
                raise HTTPException(400, '文件格式与所选数据类型不符，请选择点云、模型或 DEM 对应文件')
            kind = selected_kind or inferred_kind
            with connect_database(store.database) as connection:
                cursor = connection.execute(
                    '''INSERT INTO assets (name, source_name, source_extension, kind, status, size_bytes,
                       coordinate_unit, created_at) VALUES (?, ?, ?, ?, 'UPLOADING', ?, ?, ?)''',
                    (Path(filename).stem[:200], filename[:255], extension, kind, file.size or 0,
                     coordinate_unit, datetime.now(timezone.utc).isoformat()),
                )
                asset_id = cursor.lastrowid
            folder = store.root / str(asset_id)
            folder.mkdir()
            size = 0
            with (folder / ('source' + extension)).open('wb') as stream:
                while block := file.file.read(1024 * 1024):
                    size += len(block)
                    if size > store.max_upload_bytes:
                        raise HTTPException(413, f'本地上传单文件最大 {format_size_limit(store.max_upload_bytes)}')
                    stream.write(block)
            if not size:
                raise HTTPException(400, '请选择非空文件')
            if selected_kind and extension == '.ply':
                actual_kind = 'model' if ply_has_faces(folder / 'source.ply') else 'point_cloud'
                if actual_kind != selected_kind:
                    raise HTTPException(400, 'PLY 内容与所选类型不符：含面的 PLY 请选择模型，只有顶点的 PLY 请选择点云')
            with connect_database(store.database) as connection:
                connection.execute("UPDATE assets SET status='QUEUED', size_bytes=? WHERE id=?", (size, asset_id))
            store.executor.submit(store.process, asset_id)
            return store.public(store.row(asset_id))
        except Exception as error:
            if asset_id is not None:
                store.update(asset_id, status='ERROR', error=error.detail if isinstance(error, HTTPException) else '文件接收失败，请重新上传')
            raise
        finally:
            file.file.close()

    @router.get('/{asset_id}')
    def asset_detail(asset_id: int):
        return store.public(store.row(asset_id))

    @router.patch('/{asset_id}/location')
    def asset_location(asset_id: int, body: AssetLocation):
        row = store.row(asset_id)
        if row['kind'] != 'point_cloud' or row['status'] != 'COMPLETE':
            raise HTTPException(409, '请先完成点云处理后设置坐标系。')
        try:
            crs = validate_source_crs(body.source_crs)
        except ValueError as error:
            raise HTTPException(400, str(error)) from error
        analysis = json.loads(row['analysis_json']) if row.get('analysis_json') else None
        location = point_cloud_georeference(store.root / str(asset_id) / ('source' + row['source_extension']), analysis, crs)
        if crs and location['status'] != 'located':
            raise HTTPException(400, location['reason'])
        store.update(asset_id, source_crs=crs, source_crs_note=body.note.strip() if crs else None)
        return store.public(store.row(asset_id))

    @router.get('/{asset_id}/preview')
    def asset_preview(asset_id: int):
        row = store.row(asset_id)
        if row['status'] != 'COMPLETE' or row['kind'] != 'point_cloud':
            raise HTTPException(409, '只有处理完成的点云支持预览信息')
        cloud = store.preview(row)
        return {**cloud, 'filename': row['source_name'], 'asset_id': asset_id,
                'folder': '本地数据', 'analysis': {**cloud['analysis'], 'filename': row['source_name']}}

    @router.get('/{asset_id}/source')
    def asset_source(asset_id: int):
        row = store.row(asset_id)
        path = store.root / str(asset_id) / ('source' + row['source_extension'])
        if not path.is_file():
            raise HTTPException(404, '源文件不存在')
        return FileResponse(path, filename=row['source_name'], media_type='application/octet-stream')

    @router.get('/{asset_id}/tiles/{filename:path}')
    def asset_tile(asset_id: int, filename: str):
        row = store.row(asset_id)
        if row['status'] != 'COMPLETE':
            raise HTTPException(409, '数据尚未处理完成')
        root = (store.root / str(asset_id) / 'tiles').resolve()
        target = (root / filename).resolve()
        if not target.is_relative_to(root) or not target.is_file():
            raise HTTPException(404, '瓦片文件不存在')
        media = 'application/json' if target.suffix.lower() in {'.json', '.gltf'} else None
        return FileResponse(target, media_type=media)

    @router.delete('/{asset_id}', status_code=204)
    def delete_asset(asset_id: int):
        row = store.row(asset_id)
        if row['status'] in {'UPLOADING', 'QUEUED', 'PROCESSING'}:
            raise HTTPException(409, '请等待处理结束后移除数据')
        with connect_database(store.database) as connection:
            connection.execute('UPDATE assets SET deleted_at=? WHERE id=?',
                               (datetime.now(timezone.utc).isoformat(), asset_id))
        store.previews.pop(asset_id, None)
        # Soft deletion preserves the original and generated files for recovery.
        return Response(status_code=204)

    return router
