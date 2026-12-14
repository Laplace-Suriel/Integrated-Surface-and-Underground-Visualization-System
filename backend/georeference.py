"""Resolve declared source CRS; never infer a projection zone from coordinate magnitudes."""
from functools import lru_cache
from pathlib import Path

import laspy
import numpy as np
from pyproj import CRS, Transformer
from pyproj.exceptions import CRSError, ProjError

SCALES = {'m': 1, 'cm': .01, 'mm': .001}


def validate_source_crs(value):
    if not value or not value.strip():
        return None
    value = value.strip()
    if value.isdigit():
        value = 'EPSG:' + value
    if not value.upper().startswith('EPSG:') or not value[5:].isdigit():
        raise ValueError('请填写 EPSG 编号，例如 EPSG:4547；须与源文件实际坐标系一致。')
    try:
        crs = CRS.from_user_input(value)
    except CRSError as error:
        raise ValueError('无法识别该 EPSG 编号。') from error
    if not crs.is_projected:
        raise ValueError('当前点云使用平面米制坐标，请选择投影坐标系 EPSG。')
    if any(abs(axis.unit_conversion_factor - 1) > 1e-8 for axis in crs.axis_info[:2]):
        raise ValueError('当前支持单位为米的投影坐标系。')
    return crs.to_string()


@lru_cache(maxsize=128)
def file_crs(path, size, modified):
    if Path(path).suffix.lower() not in {'.las', '.laz'}:
        return None
    try:
        with laspy.open(path) as source:
            crs = source.header.parse_crs()
            return crs.to_wkt() if crs and crs.is_projected else None
    except (ValueError, OSError, CRSError, RuntimeError):
        return None


@lru_cache(maxsize=256)
def source_placement(crs_text, center):
    crs = CRS.from_user_input(crs_text)
    geographic = Transformer.from_crs(crs, 'EPSG:4326', always_xy=True)
    ecef = Transformer.from_crs(crs, 'EPSG:4978', always_xy=True)
    x, y, height = center
    lon, lat = geographic.transform(x, y, errcheck=True)
    if not (-180 <= lon <= 180 and -90 <= lat <= 90):
        raise ValueError('源坐标转换结果不在有效经纬度范围内。')
    origin = np.array(ecef.transform(x, y, height, errcheck=True))
    # Linearize at this dataset's own center. This accounts for grid convergence
    # and projection scale while preserving published tiles and small GPU vertices.
    rotation = np.column_stack([
        (np.array(ecef.transform(*(np.array(center) + np.eye(3)[axis] * .5), errcheck=True)) -
         np.array(ecef.transform(*(np.array(center) - np.eye(3)[axis] * .5), errcheck=True)))
        for axis in range(3)
    ])
    matrix = np.eye(4)
    matrix[:3, :3] = rotation
    matrix[:3, 3] = origin - rotation @ np.array(center)
    if not np.isfinite(matrix).all():
        raise ValueError('源坐标转换失败。')
    return {'status': 'located', 'source_crs': crs.to_string(), 'crs_name': crs.name,
            'longitude': lon, 'latitude': lat, 'height': height,
            'source_to_world': matrix.T.flatten().tolist(),
            'method': 'local_projected_affine',
            'height_note': '源 Z 暂作为椭球高；正高/正常高需另行提供高程基准改正。'}


def point_cloud_georeference(source, analysis, source_crs=None):
    if not analysis:
        return {'status': 'unlocated', 'reason': '等待点云分析完成。'}
    source = Path(source)
    try:
        stat = source.stat()
        declared = source_crs or file_crs(str(source), stat.st_size, stat.st_mtime_ns)
        if not declared:
            return {'status': 'unlocated', 'reason': '文件缺少可识别的投影坐标系，请设置源 EPSG 后定位。'}
        scale = SCALES[analysis['coordinate_unit']]
        center = tuple(float(analysis['centroid'][axis]) * scale for axis in 'xyz')
        result = source_placement(declared, center)
        span = max(analysis.get('dimensions_m', {}).values(), default=0)
        # Refuse the local affine approximation beyond the supported site scale.
        if span > 5000:
            return {'status': 'unlocated', 'reason': '当前定位适用于 5 km 内的场地数据，请分区切片后定位。'}
        return {**result, 'crs_origin': '配置' if source_crs else 'LAS/LAZ 文件', 'max_span_m': span}
    except (ValueError, KeyError, OSError, CRSError, ProjError) as error:
        return {'status': 'unlocated', 'reason': f'源坐标定位失败：{error}'}
