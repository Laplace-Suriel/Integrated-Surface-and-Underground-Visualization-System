"""Persistent CPU reconstruction jobs and source-aligned model publication."""
from datetime import datetime, timezone
import importlib.util
import json
import logging
from pathlib import Path
import shutil
import subprocess
import sys
import time
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from backend.database import connect_database
from backend.mesh import publish_mesh
from backend.point_cloud import PointCloudError

logger = logging.getLogger(__name__)


class ReconstructionRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    asset_id: int = Field(gt=0)
    depth: int = Field(default=8, ge=5, le=10)
    sample_limit: int = Field(default=200000, ge=100, le=500000)
    voxel_size_m: float = Field(default=.05, ge=0, le=100)
    normal_neighbors: int = Field(default=30, ge=10, le=100)
    density_trim: float = Field(default=.02, ge=0, le=.3)
    crop_to_bounds: bool = True
    max_triangles: int = Field(default=500000, ge=1000, le=2000000)


class ReconstructionStore:
    def __init__(self, assets):
        self.assets = assets
        self.database = assets.database

    def row(self, job_id):
        with connect_database(self.database) as db:
            row = db.execute('SELECT * FROM reconstructions WHERE id=?', (job_id,)).fetchone()
        if row is None:
            raise HTTPException(404, '重建记录不存在')
        data = dict(row)
        data['parameters'] = json.loads(data.pop('parameters_json'))
        raw = data.pop('result_json')
        data['result'] = json.loads(raw) if raw else None
        data['stage'] = '排队中' if data['status'] == 'QUEUED' else '处理中'
        progress_path = self.assets.root.parent/'reconstructions'/job_id/'progress.json'
        if data['status'] == 'PROCESSING' and progress_path.is_file():
            try:
                data['stage'] = json.loads(progress_path.read_text(encoding='utf-8'))['stage']
            except (OSError, ValueError, KeyError):
                pass
        return data

    def update(self, job_id, **fields):
        with connect_database(self.database) as db:
            db.execute('UPDATE reconstructions SET ' + ', '.join(f'{key}=?' for key in fields) + ' WHERE id=?', [*fields.values(), job_id])

    def process(self, job_id, request):
        model_id = None
        work = self.assets.root.parent/'reconstructions'/job_id
        try:
            self.update(job_id, status='PROCESSING', percent=1)
            row = self.assets.row(request.asset_id)
            if row['kind'] != 'point_cloud' or row['status'] != 'COMPLETE':
                raise PointCloudError('源点云已被移除或尚未处理完成。')
            source_asset = self.assets.public(row)
            analysis = source_asset['analysis']
            if not analysis or analysis['valid_point_count'] < 100:
                raise PointCloudError('至少需要 100 个有效点。')
            source = self.assets.root/str(row['id'])/('source' + row['source_extension'])
            work.mkdir(parents=True, exist_ok=True)
            output = work/'reconstructed.ply'
            request_path = work/'request.json'
            request_path.write_text(json.dumps({'source': str(source), 'output': str(output), 'analysis': analysis,
                                                'parameters': request.model_dump()}, allow_nan=False), encoding='utf-8')
            with (work/'worker.log').open('wb') as log:
                process = subprocess.Popen([sys.executable, '-m', 'backend.poisson_worker', str(request_path)],
                    cwd=Path(__file__).resolve().parent.parent, stdout=log, stderr=subprocess.STDOUT,
                    creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                started = time.monotonic()
                try:
                    last = 1
                    while process.poll() is None:
                        if time.monotonic() - started > 900:
                            raise PointCloudError('重建超过 15 分钟，请降低深度或计算点数后重试。')
                        try:
                            value = json.loads((work/'progress.json').read_text(encoding='utf-8'))['percent']
                            if value > last:
                                self.update(job_id, percent=value); last = value
                        except (OSError, ValueError, KeyError):
                            pass
                        time.sleep(.3)
                finally:
                    if process.poll() is None:
                        process.kill()
                    process.wait()
            result_path = work/'result.json'
            response = json.loads(result_path.read_text(encoding='utf-8')) if result_path.is_file() else {}
            if response.get('error'):
                raise PointCloudError(response['error'])
            if process.returncode or not output.is_file() or 'result' not in response:
                raise PointCloudError('重建计算进程退出，请降低深度或点数上限后重试；详情见本地 worker.log。')
            self.assets.row(request.asset_id)  # Do not publish a result for a removed source.
            now = datetime.now(timezone.utc).isoformat()
            name = f'{row["name"]} · 泊松重建'[:200]
            location = source_asset.get('georeference')
            location_json = json.dumps(location, allow_nan=False) if location else None
            with connect_database(self.database) as db:
                cursor = db.execute('''INSERT INTO assets (name,source_name,source_extension,kind,status,percent,size_bytes,
                    coordinate_unit,created_at,source_crs,source_crs_note,georeference_json)
                    VALUES (?,?,'.ply','model','PROCESSING',95,?,'m',?,?,?,?)''',
                    (name, f'poisson-{row["id"]}-{job_id[:8]}.ply', output.stat().st_size, now,
                     row.get('source_crs'), row.get('source_crs_note'), location_json))
                model_id = cursor.lastrowid
            folder = self.assets.root/str(model_id)
            folder.mkdir()
            shutil.move(str(output), str(folder/'source.ply'))
            self.update(job_id, percent=95)
            entry, metadata = publish_mesh(folder/'source.ply', folder/'tiles', 'm')
            metadata.update({'reconstruction_method': 'poisson', 'source_asset_id': row['id']})
            # Share the source's local display reference regardless of load order.
            scale = {'m':1, 'cm':.01, 'mm':.001}[analysis['coordinate_unit']]
            manifest_path = folder/'tiles'/entry
            manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
            manifest['extras']['displayReference'] = [analysis['centroid'][axis] * scale for axis in 'xyz']
            manifest_path.write_text(json.dumps(manifest, allow_nan=False), encoding='utf-8')
            self.assets.update(model_id, status='COMPLETE', percent=100, tileset_path=entry, mesh_info_json=json.dumps(metadata, allow_nan=False))
            result = {**response['result'], 'model_asset_id': model_id, 'source_asset_id': row['id'], 'source_name': row['name']}
            self.update(job_id, status='COMPLETE', percent=100, result_json=json.dumps(result, allow_nan=False))
        except Exception as error:
            logger.exception('Poisson reconstruction %s failed', job_id)
            message = (error.detail if isinstance(error, HTTPException) else str(error))[:1500]
            self.update(job_id, status='ERROR', error=message or '泊松重建失败。')
            if model_id:
                self.assets.update(model_id, status='ERROR', error=message)


def reconstruction_router(store):
    router = APIRouter(prefix='/api/reconstructions', tags=['泊松重建'])

    @router.post('', status_code=202)
    def create(request: ReconstructionRequest):
        if importlib.util.find_spec('open3d') is None:
            raise HTTPException(503, '未安装 Open3D，请更新 backend/requirements.txt 依赖后重启服务。')
        row = store.assets.row(request.asset_id)
        if row['kind'] != 'point_cloud' or row['status'] != 'COMPLETE':
            raise HTTPException(400, '请选择已处理完成的本地点云。')
        job_id = str(uuid4())
        with connect_database(store.database) as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute("SELECT 1 FROM reconstructions WHERE status IN ('QUEUED','PROCESSING')").fetchone():
                raise HTTPException(409, '已有泊松重建任务运行中，请等待完成。')
            db.execute('INSERT INTO reconstructions (id,status,percent,parameters_json,created_at) VALUES (?,\'QUEUED\',0,?,?)',
                       (job_id, request.model_dump_json(), datetime.now(timezone.utc).isoformat()))
        store.assets.executor.submit(store.process, job_id, request)
        return store.row(job_id)

    @router.get('')
    def history():
        with connect_database(store.database) as db:
            ids = [row['id'] for row in db.execute('SELECT id FROM reconstructions ORDER BY created_at DESC LIMIT 20')]
        return {'items': [store.row(job_id) for job_id in ids]}

    @router.get('/{job_id}')
    def detail(job_id: str):
        return store.row(job_id)

    return router
