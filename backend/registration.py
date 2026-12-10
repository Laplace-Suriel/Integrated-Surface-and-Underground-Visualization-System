"""Sampled, multiscale rigid ICP in a common source-coordinate frame (metres)."""

import json
import logging
from datetime import datetime, timezone
from uuid import uuid4

import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.database import connect_database
from backend.point_cloud import PointCloudError, UNIT_SCALES

logger = logging.getLogger(__name__)


class RegistrationRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    fixed_asset_id: int = Field(gt=0)
    moving_asset_id: int = Field(gt=0)
    voxel_size_m: float = Field(default=.2, ge=.001, le=100)
    max_distance_m: float = Field(default=1, ge=.001, le=1000)
    max_iterations: int = Field(default=60, ge=1, le=200)
    sample_limit: int = Field(default=30000, ge=100, le=50000)
    trim_fraction: float = Field(default=.8, ge=.1, le=1)
    # Applied about the moving sample centroid before ICP; source frames stay fixed.
    initial_translation_m: list[float] = Field(default_factory=lambda: [0, 0, 0], min_length=3, max_length=3)
    initial_rotation_deg: list[float] = Field(default_factory=lambda: [0, 0, 0], min_length=3, max_length=3)

    @model_validator(mode='after')
    def check_pair(self):
        if self.fixed_asset_id == self.moving_asset_id:
            raise ValueError('固定点云与待配准点云必须不同')
        if any(abs(x) > 1e7 for x in self.initial_translation_m) or any(abs(x) > 180 for x in self.initial_rotation_deg):
            raise ValueError('初始平移须在 ±10000000 m 内，旋转须在 ±180° 内')
        return self


def voxel_sample(points, size, limit):
    keys = np.floor(points / size).astype(np.int64)
    _, indices = np.unique(keys, axis=0, return_index=True)
    sample = points[np.sort(indices)]
    if len(sample) > limit:
        sample = sample[np.random.default_rng(0).choice(len(sample), limit, replace=False)]
    return sample


def transform_points(points, matrix):
    return points @ matrix[:3, :3].T + matrix[:3, 3]


def rigid_fit(source, target):
    a, b = source.mean(axis=0), target.mean(axis=0)
    u, singular, vt = np.linalg.svd((source - a).T @ (target - b))
    if singular[0] <= 1e-15 or singular[1] <= singular[0] * 1e-10:
        raise PointCloudError('对应点接近一条直线或同一点，无法确定三维刚体配准')
    correction = np.eye(3)
    correction[-1, -1] = np.sign(np.linalg.det(vt.T @ u.T))
    rotation = vt.T @ correction @ u.T
    matrix = np.eye(4)
    matrix[:3, :3] = rotation
    matrix[:3, 3] = b - rotation @ a
    return matrix


def evaluate(tree, points, distance):
    distances, _ = tree.query(points, k=1, workers=1)
    inliers = distances <= distance
    count = int(inliers.sum())
    return {'inlier_count': count, 'fitness': count / len(points),
            'rmse_m': float(np.sqrt(np.mean(distances[inliers] ** 2))) if count else None,
            'mean_distance_m': float(distances.mean())}


def run_icp(fixed, moving, request: RegistrationRequest, progress=lambda value: None):
    if min(len(fixed), len(moving)) < 6:
        raise PointCloudError('每份点云至少需要 6 个有效采样点')
    if not np.isfinite(fixed).all() or not np.isfinite(moving).all():
        raise PointCloudError('配准采样包含无效坐标')
    # Work close to zero to avoid numerical error with million-metre survey coordinates.
    pivot = fixed.mean(axis=0)
    fixed, moving = fixed - pivot, moving - pivot
    matrix = np.eye(4)
    matrix[:3, :3] = Rotation.from_euler('xyz', request.initial_rotation_deg, degrees=True).as_matrix()
    moving_center = moving.mean(axis=0)
    matrix[:3, 3] = moving_center + request.initial_translation_m - matrix[:3, :3] @ moving_center
    final_fixed = voxel_sample(fixed, request.voxel_size_m, request.sample_limit)
    final_moving = voxel_sample(moving, request.voxel_size_m, request.sample_limit)
    if min(len(final_fixed), len(final_moving)) < 6:
        raise PointCloudError('降采样后点数不足，请减小体素大小')
    final_tree = cKDTree(final_fixed)
    before = evaluate(final_tree, transform_points(final_moving, matrix), request.max_distance_m)
    iterations = 0
    converged = False
    for level, factor in enumerate([4, 2, 1]):
        target = voxel_sample(fixed, request.voxel_size_m * factor, request.sample_limit)
        source = voxel_sample(moving, request.voxel_size_m * factor, request.sample_limit)
        if min(len(target), len(source)) < 6:
            if factor != 1:
                continue
            raise PointCloudError('降采样后点数不足，请减小体素大小')
        tree = cKDTree(target)
        for step in range(request.max_iterations):
            transformed = transform_points(source, matrix)
            distances, indices = tree.query(transformed, k=1, workers=1)
            candidates = np.flatnonzero(distances <= request.max_distance_m * factor)
            if len(candidates) < 6:
                raise PointCloudError('有效对应点不足。请检查重叠区域、初始位姿，或适当增大对应距离')
            kept = max(6, int(len(candidates) * request.trim_fraction))
            candidates = candidates[np.argsort(distances[candidates])[:kept]]
            delta = rigid_fit(transformed[candidates], target[indices[candidates]])
            matrix = delta @ matrix
            iterations += 1
            progress(10 + int(85 * (level + (step + 1) / request.max_iterations) / 3))
            angular_change = Rotation.from_matrix(delta[:3, :3]).magnitude()
            if np.linalg.norm(delta[:3, 3]) < 1e-5 and angular_change < 1e-6:
                if factor == 1:
                    converged = True
                break
    after = evaluate(final_tree, transform_points(final_moving, matrix), request.max_distance_m)
    if after['inlier_count'] < 6:
        raise PointCloudError('最终对应点不足，未获得有效配准结果')
    original_matrix = matrix.copy()
    original_matrix[:3, 3] += pivot - matrix[:3, :3] @ pivot
    warnings = ['ICP 是局部精配准，需要初始位置接近且存在重叠；结果基于采样点，不能作为独立精度检验。',
                '匹配率是待配准采样点落入对应距离内的比例，RMSE 仅统计这些近邻；两者均不代表全量测量精度。']
    if not converged:
        warnings.append('精细层达到迭代上限，尚未满足收敛阈值，请检查预览或调整参数。')
    if after['fitness'] < .3:
        warnings.append('匹配率低于 30%，重叠可能不足或存在错误匹配，请谨慎检查。')
    if after['mean_distance_m'] > before['mean_distance_m'] * 1.01:
        warnings.append('整体平均近邻距离增大，请勿仅凭局部 RMSE 判断配准改善。')
    return {'matrix': original_matrix.tolist(), 'matrix_convention': 'row-major; p_fixed_m = R @ p_moving_source_m + t',
            'coordinate_unit': 'm', 'before': before, 'after': after, 'iterations': iterations,
            'converged': converged, 'fixed_sample_count': len(final_fixed), 'moving_sample_count': len(final_moving),
            'warnings': warnings}


class RegistrationStore:
    def __init__(self, assets):
        self.assets = assets
        self.database = assets.database

    def row(self, job_id):
        with connect_database(self.database) as connection:
            row = connection.execute('SELECT * FROM registrations WHERE id=?', (job_id,)).fetchone()
        if row is None:
            raise HTTPException(404, '配准记录不存在')
        result = dict(row)
        result['parameters'] = json.loads(result.pop('parameters_json'))
        result['result'] = json.loads(result.pop('result_json')) if result['result_json'] else None
        result.pop('result_json', None)
        return result

    def update(self, job_id, **fields):
        with connect_database(self.database) as connection:
            connection.execute('UPDATE registrations SET ' + ', '.join(f'{key}=?' for key in fields) + ' WHERE id=?',
                               [*fields.values(), job_id])

    def process(self, job_id, request):
        try:
            self.update(job_id, status='PROCESSING', percent=5)
            clouds = []
            for asset_id in [request.fixed_asset_id, request.moving_asset_id]:
                row = self.assets.row(asset_id)
                if row['status'] != 'COMPLETE' or row['kind'] != 'point_cloud':
                    raise PointCloudError('配准数据已被移除或尚未处理完成')
                cloud = self.assets.preview(row)
                analysis = cloud['analysis']
                center = np.array([analysis['centroid'][a] for a in 'xyz']) * UNIT_SCALES[analysis['coordinate_unit']]
                clouds.append(np.asarray(cloud['preview']['points'], dtype=np.float64).reshape(-1, 3) + center)
            last_progress = 5

            def progress(value):
                nonlocal last_progress
                if value > last_progress:
                    self.update(job_id, percent=value)
                    last_progress = value

            result = run_icp(*clouds, request, progress)
            self.update(job_id, status='COMPLETE', percent=100, result_json=json.dumps(result, allow_nan=False))
        except Exception as error:
            if isinstance(error, (PointCloudError, HTTPException)):
                logger.warning('Registration %s failed: %s', job_id, error)
            else:
                logger.exception('Registration %s failed', job_id)
            message = str(error) if isinstance(error, (PointCloudError, HTTPException)) else '配准失败，请检查数据与参数'
            self.update(job_id, status='ERROR', error=message[:1000])


def registration_router(store):
    router = APIRouter(prefix='/api/registrations', tags=['ICP 配准'])

    @router.post('', status_code=202)
    def create(request: RegistrationRequest):
        for asset_id in [request.fixed_asset_id, request.moving_asset_id]:
            row = store.assets.row(asset_id)
            if row['kind'] != 'point_cloud' or row['status'] != 'COMPLETE':
                raise HTTPException(400, '请选择两份已就绪的本地点云')
        with connect_database(store.database) as connection:
            connection.execute('BEGIN IMMEDIATE')
            if connection.execute("SELECT 1 FROM registrations WHERE status IN ('QUEUED','PROCESSING')").fetchone():
                raise HTTPException(409, '已有配准任务进行中，请等待完成')
            job_id = str(uuid4())
            connection.execute('INSERT INTO registrations (id, status, percent, parameters_json, created_at) VALUES (?, ?, ?, ?, ?)',
                               (job_id, 'QUEUED', 0, request.model_dump_json(), datetime.now(timezone.utc).isoformat()))
        store.assets.executor.submit(store.process, job_id, request)
        return store.row(job_id)

    @router.get('')
    def history():
        with connect_database(store.database) as connection:
            ids = [r['id'] for r in connection.execute('SELECT id FROM registrations ORDER BY created_at DESC LIMIT 20')]
        return {'items': [store.row(job_id) for job_id in ids]}

    @router.get('/{job_id}')
    def detail(job_id: str):
        return store.row(job_id)

    return router
