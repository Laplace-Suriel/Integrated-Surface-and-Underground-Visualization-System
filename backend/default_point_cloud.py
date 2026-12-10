"""Resolve one local default source and prepare an analysis with a bounded preview."""

import json
import math
from contextlib import closing
from pathlib import Path
from threading import Lock

import numpy as np
from backend.config import format_size_limit

from backend.point_cloud import (
    analyze_point_cloud, iter_points, cached_point_chunks, PointCloudError, SUPPORTED_EXTENSIONS, UNIT_SCALES,
)


DEMO_FILENAME = "demo_straight_tunnel_100m.xyz"
MAX_PREVIEW_POINTS = 100_000


def preview_from_cache(source: Path, analysis: dict, cache: Path) -> dict:
    """Reuse the ingestion cache instead of decoding/analyzing a large LAZ again."""
    step = max(1, math.ceil(analysis['valid_point_count'] / MAX_PREVIEW_POINTS))
    center = np.array([analysis['centroid'][axis] for axis in 'xyz'])
    sampled = []
    seen = 0
    with closing(cached_point_chunks(cache)) as chunks:
        for points in chunks:
            sampled.extend(((points[(-seen) % step::step] - center) * UNIT_SCALES[analysis['coordinate_unit']]).tolist())
            seen += len(points)
    if seen != analysis['valid_point_count']:
        raise PointCloudError('点云预览缓存点数不一致')
    stat = source.stat()
    return {'status': 'ready', 'is_demo': False, 'analysis': analysis,
            'revision': f'{stat.st_size}-{stat.st_mtime_ns}-{analysis["coordinate_unit"]}',
            'preview': {'points': sampled, 'point_count': len(sampled), 'center_source': center.tolist(),
                        'coordinate_unit': 'm', 'placement': 'centered_local_preview'}}


class DefaultPointCloud:
    def __init__(self, directory: Path):
        self.directory = directory.resolve()
        self.lock = Lock()
        self.cache_key = None
        self.cache = None

    def select(self):
        self.directory.mkdir(parents=True, exist_ok=True)
        config_path = self.directory / "config.json"
        try:
            config = json.loads(config_path.read_text(encoding="utf-8-sig")) if config_path.exists() else {}
        except (ValueError, OSError) as error:
            raise PointCloudError("默认点云 config.json 无法读取，请检查 JSON 格式") from error
        if not isinstance(config, dict):
            raise PointCloudError("默认点云 config.json 必须是 JSON 对象")
        unit = config.get("coordinate_unit", "m")
        if not isinstance(unit, str) or unit not in UNIT_SCALES:
            raise PointCloudError("默认点云 coordinate_unit 须为 m、cm 或 mm")
        filename = config.get("filename")
        if filename is not None:
            if (not isinstance(filename, str) or not filename.strip()
                    or "/" in filename or "\\" in filename or ":" in filename):
                raise PointCloudError("默认点云 filename 须为本目录内的文件名")
            source = self.directory / filename
            if source.suffix.lower() not in SUPPORTED_EXTENSIONS or not source.is_file():
                raise PointCloudError("配置的默认点云不存在或格式不支持，请检查 point_clouds/config.json")
        else:
            files = sorted(
                (path for path in self.directory.iterdir()
                 if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS),
                key=lambda path: (path.name == DEMO_FILENAME, path.name.casefold()),
            )
            if not files:
                return None, unit
            source = files[0]
        if source.resolve().parent != self.directory:
            raise PointCloudError("默认点云必须位于 point_clouds 目录内")
        return source, unit

    def read(self, max_bytes: int) -> dict:
        with self.lock:
            source, unit = self.select()
            if source is None:
                self.cache_key = self.cache = None
                return {"status": "empty", "folder": "point_clouds",
                        "message": "请把当前展示的点云放入 point_clouds 目录，然后重新加载。"}
            stat = source.stat()
            if stat.st_size > max_bytes:
                raise PointCloudError(f'点云超过 {format_size_limit(max_bytes)}，请提高 MINE_MAX_UPLOAD_MIB 或先裁切、降采样')
            key = (source.name, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns, unit)
            if key == self.cache_key:
                return self.cache
            analysis = analyze_point_cloud(source, source.name, unit)
            step = max(1, math.ceil(analysis["valid_point_count"] / MAX_PREVIEW_POINTS))
            center = np.array([analysis["centroid"][axis] for axis in "xyz"])
            sampled = []
            seen = 0
            for raw in iter_points(source, source.suffix.lower()):
                points = raw[np.isfinite(raw).all(axis=1)]
                start = (-seen) % step
                sampled.extend(((points[start::step] - center) * UNIT_SCALES[unit]).tolist())
                seen += len(points)
            current = source.stat()
            if (current.st_size, current.st_mtime_ns, current.st_ctime_ns) != (stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns):
                raise PointCloudError("点云文件在读取时发生变化，请等待复制完成后重新加载")
            if seen != analysis["valid_point_count"]:
                raise PointCloudError("点云文件在读取时发生变化，请重新加载")
            result = {
                "status": "ready", "folder": "point_clouds", "filename": source.name,
                "is_demo": source.name == DEMO_FILENAME,
                "revision": f"{stat.st_size}-{stat.st_mtime_ns}-{stat.st_ctime_ns}-{unit}",
                "analysis": analysis,
                "preview": {"points": sampled, "point_count": len(sampled),
                            "center_source": center.tolist(), "coordinate_unit": "m",
                            "placement": "centered_local_preview"},
            }
            self.cache_key, self.cache = key, result
            return result
