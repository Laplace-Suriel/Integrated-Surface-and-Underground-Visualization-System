"""Roof/floor grid integration from full source clouds, never display LOD points.

This is a 2.5D envelope estimate: each XY column contains one floor and one roof.
Unsupported cells are excluded rather than filled by a convex hull.
"""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import numpy as np
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from backend.database import connect_database
from backend.point_cloud import PointCloudError, UNIT_SCALES, iter_points

logger = logging.getLogger(__name__)
MAX_GRID_NODES = 250_000


class GoafVolumeRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    asset_id: int = Field(gt=0)
    grid_size_m: float = Field(default=.5, ge=.01, le=100)
    min_thickness_m: float = Field(default=.2, ge=.001, le=1000)


def calculate_goaf_volume(source: Path, unit: str, request: GoafVolumeRequest,
                          progress=lambda value: None) -> dict:
    """Two streaming passes, bounded grid memory, double precision local coordinates."""
    scale = UNIT_SCALES[unit]
    minimum = np.full(3, np.inf)
    maximum = np.full(3, -np.inf)
    valid_count = invalid_count = 0
    before = source.stat()
    for raw in iter_points(source, source.suffix.lower()):
        valid = np.isfinite(raw).all(axis=1)
        invalid_count += int((~valid).sum())
        points = raw[valid] * scale
        if len(points):
            valid_count += len(points)
            minimum = np.minimum(minimum, points.min(axis=0))
            maximum = np.maximum(maximum, points.max(axis=0))
    span = maximum - minimum
    if valid_count < 8 or not np.isfinite(span).all() or np.any(span <= 1e-8):
        raise PointCloudError('点云不足以构成三维采空区，请提供同时包含顶板、底板的边界点云')
    # The last interval is clipped to the actual source bounds (no area padding).
    dimensions = np.ceil(span[:2] / request.grid_size_m).astype(np.int64) + 1
    if np.prod(dimensions.astype(object)) > MAX_GRID_NODES:
        raise PointCloudError('网格节点超过 25 万，请增大网格间距或先裁切采空区')
    nx, ny = map(int, dimensions)
    axes = [np.minimum(np.arange(n) * request.grid_size_m, extent)
            for n, extent in zip((nx, ny), span[:2])]
    midpoints = [(axis[:-1] + axis[1:]) / 2 for axis in axes]
    lower = np.full(nx * ny, np.inf)
    upper = np.full(nx * ny, -np.inf)
    counts = np.zeros(nx * ny, dtype=np.int64)
    seen = 0
    progress(20)
    for raw in iter_points(source, source.suffix.lower()):
        points = raw[np.isfinite(raw).all(axis=1)] * scale - minimum
        if not len(points):
            continue
        ix = np.searchsorted(midpoints[0], points[:, 0], side='right')
        iy = np.searchsorted(midpoints[1], points[:, 1], side='right')
        indices = ix * ny + iy
        np.minimum.at(lower, indices, points[:, 2])
        np.maximum.at(upper, indices, points[:, 2])
        np.add.at(counts, indices, 1)
        seen += len(points)
        progress(20 + int(60 * seen / valid_count))
    after = source.stat()
    if seen != valid_count or (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise PointCloudError('源点云在计算期间发生变化，请重新计算')
    lower, upper, counts = (a.reshape(nx, ny) for a in (lower, upper, counts))
    occupied = counts >= 2
    thickness = np.zeros((nx, ny))
    np.subtract(upper, lower, out=thickness, where=occupied)
    supported = occupied & (thickness >= request.min_thickness_m)
    cells = supported[:-1, :-1] & supported[1:, :-1] & supported[1:, 1:] & supported[:-1, 1:]
    ii, jj = np.nonzero(cells)
    if not len(ii):
        raise PointCloudError('没有顶底板均受支持的完整网格。请检查是否缺少顶板/底板，或调整网格间距、最小净高')
    a, b, c, d = thickness[ii, jj], thickness[ii+1, jj], thickness[ii+1, jj+1], thickness[ii, jj+1]
    areas = np.diff(axes[0])[ii] * np.diff(axes[1])[jj]
    # Each cell uses diagonal a-c; integrate linear height over the two triangles.
    heights = (2*a + b + 2*c + d) / 6
    area = float(areas.sum())
    volume = float(np.dot(areas, heights))
    sampled = np.arange(0, len(ii), max(1, int(np.ceil(len(ii) / 1600))))
    preview = [[float(axes[0][i]), float(axes[1][j]), float(axes[0][i+1]-axes[0][i]),
                float(axes[1][j+1]-axes[1][j]), float(heights[k])]
               for k in sampled for i, j in [(ii[k], jj[k])]]
    warnings = [
        '采用 Z 向单层顶底板包络：每列最低点为底板、最高点为顶板；多层重叠空腔、悬垂或孤立离群点可能造成高估，请先分区、清理数据。',
        '四角都有顶底板且净高达标才计入网格，缺测区不插值、不封补；开口和未扫描区域无法据此证明闭合。',
        '网格归并会平滑边界并混合坡面高差；请对比不同网格间距。结果为原位空腔几何估算，不含松散系数、回填压实系数。',
    ]
    if invalid_count:
        warnings.append(f'已跳过 {invalid_count} 条无效坐标记录。')
    progress(95)
    return {'method': 'roof_floor_grid_triangles', 'coordinate_unit': 'm',
            'volume_m3': volume, 'footprint_area_m2': area, 'mean_thickness_m': volume / area,
            'min_thickness_m': float(np.min(np.stack((a,b,c,d)))),
            'max_thickness_m': float(np.max(np.stack((a,b,c,d)))),
            'valid_point_count': valid_count, 'invalid_point_count': invalid_count,
            'grid_size_m': request.grid_size_m, 'grid_node_count': nx * ny,
            'supported_node_count': int(supported.sum()), 'occupied_node_count': int((counts > 0).sum()),
            'cell_count': len(ii), 'bounding_footprint_m2': float(span[0] * span[1]),
            'bounding_coverage_ratio': area / float(span[0] * span[1]),
            'source_origin_m': minimum.tolist(), 'dimensions_m': span.tolist(),
            'preview': {'cells': preview, 'sampled': len(sampled) < len(ii),
                        'columns': ['local_x_m', 'local_y_m', 'width_m', 'depth_m', 'mean_thickness_m']},
            'warnings': warnings}


class GoafVolumeStore:
    def __init__(self, assets):
        self.assets = assets
        self.database = assets.database

    def row(self, job_id):
        with connect_database(self.database) as connection:
            row = connection.execute('SELECT * FROM goaf_volumes WHERE id=?', (job_id,)).fetchone()
        if row is None:
            raise HTTPException(404, '采空区土方量记录不存在')
        data = dict(row)
        data['parameters'] = json.loads(data.pop('parameters_json'))
        result = data.pop('result_json')
        data['result'] = json.loads(result) if result else None
        return data

    def update(self, job_id, **fields):
        with connect_database(self.database) as connection:
            connection.execute('UPDATE goaf_volumes SET ' + ', '.join(f'{key}=?' for key in fields) + ' WHERE id=?',
                               [*fields.values(), job_id])

    def process(self, job_id, request):
        try:
            self.update(job_id, status='PROCESSING', percent=5)
            row = self.assets.row(request.asset_id)
            if row['status'] != 'COMPLETE' or row['kind'] != 'point_cloud':
                raise PointCloudError('请选择已就绪的本地点云')
            source = self.assets.root / str(row['id']) / ('source' + row['source_extension'])
            last = 5

            def progress(value):
                nonlocal last
                if value >= last + 5:
                    self.update(job_id, percent=value)
                    last = value

            result = calculate_goaf_volume(source, row['coordinate_unit'], request, progress)
            result['source_name'] = row['source_name']
            result['source_unit'] = row['coordinate_unit']
            self.update(job_id, status='COMPLETE', percent=100, result_json=json.dumps(result, ensure_ascii=False, allow_nan=False))
        except Exception as error:
            logger.exception('Goaf volume %s failed', job_id)
            message = error.detail if isinstance(error, HTTPException) else str(error) if isinstance(error, PointCloudError) else '土方量计算失败，请检查源点云与参数'
            self.update(job_id, status='ERROR', error=message[:1000])


def goaf_volume_router(store):
    router = APIRouter(prefix='/api/goaf-volumes', tags=['采空区土方量'])

    @router.get('/demo.xyz')
    def demo():
        return FileResponse(Path(__file__).parent / 'examples' / 'goaf_l_shape.xyz',
                            filename='goaf_l_shape.xyz', media_type='text/plain')

    @router.get('')
    def history():
        with connect_database(store.database) as connection:
            ids = [r['id'] for r in connection.execute('SELECT id FROM goaf_volumes ORDER BY created_at DESC LIMIT 20')]
        return {'items': [store.row(job_id) for job_id in ids]}

    @router.post('', status_code=202)
    def create(request: GoafVolumeRequest):
        row = store.assets.row(request.asset_id)
        if row['kind'] != 'point_cloud' or row['status'] != 'COMPLETE':
            raise HTTPException(400, '请选择已就绪的本地点云，网格和模型不支持此算法')
        with connect_database(store.database) as connection:
            connection.execute('BEGIN IMMEDIATE')
            if connection.execute("SELECT 1 FROM goaf_volumes WHERE status IN ('QUEUED','PROCESSING')").fetchone():
                raise HTTPException(409, '已有土方量任务进行中，请等待完成')
            job_id = str(uuid4())
            connection.execute('INSERT INTO goaf_volumes (id,status,parameters_json,created_at) VALUES (?,?,?,?)',
                               (job_id, 'QUEUED', request.model_dump_json(), datetime.now(timezone.utc).isoformat()))
        store.assets.executor.submit(store.process, job_id, request)
        return store.row(job_id)

    @router.get('/{job_id}')
    def detail(job_id: str):
        return store.row(job_id)

    return router
