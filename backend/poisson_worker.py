"""Isolated CPU Poisson reconstruction; never import the native library in the API process."""
import json
import os
from pathlib import Path
import sys

import numpy as np
from plyfile import PlyData, PlyElement

from backend.point_cloud import iter_points, UNIT_SCALES, PointCloudError


def sample_source(source, analysis, limit):
    """Read full source in chunks and take deterministic record-stratified samples."""
    count = analysis['valid_point_count']
    wanted = min(count, limit)
    indices = np.floor(np.arange(wanted, dtype=np.float64) * count / wanted).astype(np.int64)
    sampled = []
    seen = 0
    for raw in iter_points(source, source.suffix.lower()):
        valid = raw[np.isfinite(raw).all(axis=1)]
        left = np.searchsorted(indices, seen)
        right = np.searchsorted(indices, seen + len(valid))
        if right > left:
            sampled.append(valid[indices[left:right] - seen])
        seen += len(valid)
    if seen != count or not sampled:
        raise PointCloudError('源点云已变化或有效点数不一致，请重新上传后重建。')
    return np.concatenate(sampled), seen


def reconstruct(source, analysis, parameters, output, progress=lambda value, stage: None):
    import open3d as o3d
    progress(5, '读取源点云')
    sampled, source_count = sample_source(source, analysis, parameters['sample_limit'])
    origin = np.array([analysis['centroid'][axis] for axis in 'xyz'], dtype=np.float64)
    scale = UNIT_SCALES[analysis['coordinate_unit']]
    points = (sampled - origin) * scale
    points = np.unique(points, axis=0)
    if len(points) < 100:
        raise PointCloudError('泊松重建至少需要 100 个不同的有效点。')
    singular = np.linalg.svd(points - points.mean(axis=0), compute_uv=False)
    if singular[0] <= 1e-12 or singular[-1] < singular[0] * 1e-6:
        raise PointCloudError('点云接近平面、直线或同一点，无法可靠重建三维表面。')
    cloud = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(points))
    if parameters['voxel_size_m'] > 0:
        cloud = cloud.voxel_down_sample(parameters['voxel_size_m'])
    if len(cloud.points) < 100:
        raise PointCloudError('体素降采样后不足 100 点，请减小体素大小。')
    progress(20, '估计法线')
    neighbours = min(parameters['normal_neighbors'], len(cloud.points) - 1)
    cloud.estimate_normals(o3d.geometry.KDTreeSearchParamKNN(knn=neighbours))
    progress(30, '统一法线方向')
    cloud.orient_normals_consistent_tangent_plane(neighbours)
    cloud.normalize_normals()
    progress(40, '泊松表面重建')
    mesh, density = o3d.geometry.TriangleMesh.create_from_point_cloud_poisson(
        cloud, depth=parameters['depth'], scale=1.1, linear_fit=False,
        n_threads=max(1, min(4, os.cpu_count() or 1)))
    progress(80, '裁剪低密度区域')
    densities = np.asarray(density)
    if not len(mesh.vertices) or not len(mesh.triangles) or not np.isfinite(densities).all():
        raise PointCloudError('未生成有效表面，请检查点云密度和重建参数。')
    before = len(mesh.vertices)
    quantile = parameters['density_trim']
    threshold = float(np.quantile(densities, quantile)) if quantile else None
    if quantile:
        mesh.remove_vertices_by_mask(densities < threshold)
    if parameters['crop_to_bounds']:
        bounds = cloud.get_axis_aligned_bounding_box()
        bounds = bounds.scale(1.02, bounds.get_center())
        mesh = mesh.crop(bounds)
    mesh.remove_degenerate_triangles()
    mesh.remove_duplicated_triangles()
    mesh.remove_unreferenced_vertices()
    if not len(mesh.triangles):
        raise PointCloudError('裁剪后没有有效三角面，请减小低密度裁剪比例。')
    if len(mesh.triangles) > parameters['max_triangles']:
        progress(86, '简化网格')
        mesh = mesh.simplify_quadric_decimation(parameters['max_triangles'])
        mesh.remove_degenerate_triangles()
        mesh.remove_unreferenced_vertices()
    mesh.compute_vertex_normals()
    vertices = np.asarray(mesh.vertices, dtype=np.float64) + origin * scale
    faces = np.asarray(mesh.triangles, dtype=np.int32)
    if not np.isfinite(vertices).all() or len(vertices) > 3_000_000 or len(faces) > 5_000_000:
        raise PointCloudError('重建网格超出发布上限，请降低重建深度或三角面上限。')
    # Double precision preserves survey coordinates in the downloadable mesh.
    records = np.empty(len(vertices), dtype=[(axis, '<f8') for axis in 'xyz'])
    for i, axis in enumerate('xyz'):
        records[axis] = vertices[:, i]
    triangles = np.empty(len(faces), dtype=[('vertex_indices', '<i4', (3,))])
    triangles['vertex_indices'] = faces
    PlyData([PlyElement.describe(records, 'vertex'), PlyElement.describe(triangles, 'face')], text=False, byte_order='<').write(str(output))
    progress(92, '保存模型')
    return {'source_point_count': source_count, 'sampled_point_count': len(sampled), 'calculation_point_count': len(cloud.points),
            'sampled': len(sampled) < source_count, 'vertex_count': len(vertices), 'triangle_count': len(faces),
            'vertices_before_trim': before, 'density_threshold': threshold, 'coordinate_unit': 'm',
            'watertight': bool(mesh.is_watertight()),
            'warnings': ['泊松重建会平滑和补全缺失表面，开口、稀疏区域可能产生封口或外延面；结果不代表实测表面。',
                         '低密度及包围范围裁剪可能留下孔洞，不能仅凭重建模型直接认定体积可靠。',
                         '使用源文件坐标，不应用当前场景的 ICP 显示预览；不保留原始点颜色与纹理。']}


def main():
    request_path = Path(sys.argv[1])
    request = json.loads(request_path.read_text(encoding='utf-8'))
    def progress(value, stage):
        path = request_path.parent/'progress.json'
        temporary = path.with_suffix('.tmp')
        temporary.write_text(json.dumps({'percent': value, 'stage': stage}, ensure_ascii=False), encoding='utf-8')
        try:
            temporary.replace(path)
        except PermissionError:
            # Windows readers can briefly hold the destination open; progress
            # reporting must not abort a valid reconstruction.
            pass
    try:
        result = reconstruct(Path(request['source']), request['analysis'], request['parameters'], Path(request['output']), progress)
        response = {'result': result}
    except Exception as error:
        response = {'error': str(error)[:1500]}
    (request_path.parent/'result.json').write_text(json.dumps(response, ensure_ascii=False, allow_nan=False), encoding='utf-8')
    if 'error' in response:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
