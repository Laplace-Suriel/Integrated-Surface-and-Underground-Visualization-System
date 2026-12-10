"""Read source coordinates and compute geometry without sampling or cloud tiling."""

from pathlib import Path
from contextlib import closing, nullcontext
from typing import Iterator

import laspy
import numpy as np
from plyfile import PlyData
from scipy.spatial import cKDTree


SUPPORTED_EXTENSIONS = {".pcd", ".las", ".laz", ".ply", ".xyz", ".txt", ".csv"}
CHUNK_SIZE = 100_000
UNIT_SCALES = {"m": 1.0, "cm": 0.01, "mm": 0.001}
MAX_OUTLIER_POINTS = 100_000
OUTLIER_NEIGHBORS = 20
OUTLIER_STD_RATIO = 2.0


def analyze_outliers(points: np.ndarray, valid_count: int) -> dict:
    """Statistical outlier detection on valid XYZ, with an explicit sample denominator."""
    count = len(points)
    result = {"method": "statistical_knn", "sample_count": count,
              "sampled": count < valid_count, "neighbor_count": OUTLIER_NEIGHBORS,
              "std_ratio": OUTLIER_STD_RATIO, "ratio": None, "outlier_count": None,
              "threshold_m": None, "status": "insufficient_points"}
    if count <= OUTLIER_NEIGHBORS:
        return result
    if np.all(points == points[0]):
        result.update(status="ready", ratio=0.0, outlier_count=0, threshold_m=0.0)
        return result
    tree = cKDTree(points)
    distances = np.empty(count)
    for start in range(0, count, 10_000):
        neighbors, _ = tree.query(points[start:start + 10_000], k=OUTLIER_NEIGHBORS + 1)
        distances[start:start + len(neighbors)] = neighbors[:, 1:].mean(axis=1)
    threshold = float(distances.mean() + OUTLIER_STD_RATIO * distances.std())
    outliers = int(np.count_nonzero(distances > threshold))
    result.update(status="ready", ratio=outliers / count, outlier_count=outliers,
                  threshold_m=threshold)
    return result


class PointCloudError(ValueError):
    """A source format or geometry error that can be shown to the user."""


def _pcd_header(stream) -> dict:
    header = {}
    for _ in range(256):
        line = stream.readline(65537)
        if not line or len(line) > 65536:
            break
        try:
            text = line.decode("ascii").strip()
        except UnicodeDecodeError as error:
            raise PointCloudError("PCD 文件头不是有效的 ASCII 文本") from error
        if not text or text.startswith("#"):
            continue
        key, *values = text.split()
        header[key.upper()] = values
        if key.upper() == "DATA":
            break
    else:
        raise PointCloudError("PCD 文件头过长")
    if "DATA" not in header or not header["DATA"]:
        raise PointCloudError("PCD 文件缺少 DATA 声明")
    try:
        names = [name.lower() for name in header["FIELDS"]]
        sizes = [int(v) for v in header["SIZE"]]
        types = [v.upper() for v in header["TYPE"]]
        counts = [int(v) for v in header.get("COUNT", ["1"] * len(names))]
        if not names or len(set(names)) != len(names):
            raise ValueError()
        if not (len(names) == len(sizes) == len(types) == len(counts)):
            raise ValueError()
        if not {"x", "y", "z"}.issubset(names):
            raise PointCloudError("PCD 必须包含 x、y、z 三个坐标字段")
        mapping = {("F", 4): "<f4", ("F", 8): "<f8"}
        mapping.update({(kind, size): f'<{code}{size}'
                        for kind, code in [("I", "i"), ("U", "u")]
                        for size in [1, 2, 4, 8]})
        fields = []
        for name, size, kind, count in zip(names, sizes, types, counts):
            if (kind, size) not in mapping or not 1 <= count <= 4096:
                raise ValueError()
            if name in {"x", "y", "z"} and count != 1:
                raise PointCloudError("PCD 的 x、y、z 字段必须为标量")
            fields.append((name, mapping[kind, size], (count,)) if count > 1
                          else (name, mapping[kind, size]))
        declared = (int(header["POINTS"][0]) if "POINTS" in header
                    else int(header["WIDTH"][0]) * int(header.get("HEIGHT", ["1"])[0]))
        if declared < 0:
            raise ValueError()
        offsets = np.cumsum([0] + counts[:-1]).tolist()
        return {"dtype": np.dtype(fields), "count": declared,
                "indices": [offsets[names.index(axis)] for axis in "xyz"],
                "columns": sum(counts), "mode": header["DATA"][0].lower()}
    except (KeyError, IndexError, TypeError, ValueError) as error:
        if isinstance(error, PointCloudError):
            raise
        raise PointCloudError("PCD 字段、类型或点数声明无效") from error


def _text_chunks(stream, indices=(0, 1, 2), min_columns=3,
                 allow_header=False, strict=False) -> Iterator[np.ndarray]:
    rows = []
    first_record = True
    for line in stream:
        text = line.strip()
        if not text or text.startswith("#"):
            continue
        values = text.replace(",", " ").replace(";", " ").split()
        if allow_header and first_record and [v.lower() for v in values[:3]] == list("xyz"):
            first_record = False
            continue
        first_record = False
        if strict and len(values) != min_columns:
            raise PointCloudError("PCD 数据行字段数量与文件头不一致")
        try:
            if len(values) < min_columns:
                raise ValueError()
            rows.append(tuple(float(values[i]) for i in indices))
        except (ValueError, IndexError):
            rows.append((float("nan"),) * 3)
        if len(rows) == CHUNK_SIZE:
            yield np.asarray(rows, dtype=np.float64)
            rows = []
    if rows:
        yield np.asarray(rows, dtype=np.float64)


def iter_points(path: Path, extension: str) -> Iterator[np.ndarray]:
    if extension in {".las", ".laz"}:
        with laspy.open(path) as reader:
            actual = 0
            for points in reader.chunk_iterator(CHUNK_SIZE):
                actual += len(points)
                yield np.column_stack((points.x, points.y, points.z)).astype(np.float64)
            if actual != reader.header.point_count:
                raise PointCloudError("LAS/LAZ 实际点数与文件头不一致，文件可能不完整")
    elif extension == ".ply":
        ply = PlyData.read(str(path))
        try:
            vertices = ply["vertex"].data
            if not {"x", "y", "z"}.issubset(vertices.dtype.names or ()):
                raise KeyError()
        except KeyError as error:
            raise PointCloudError("PLY 文件缺少 vertex 或 x、y、z 字段") from error
        for start in range(0, len(vertices), CHUNK_SIZE):
            block = vertices[start:start + CHUNK_SIZE]
            yield np.column_stack([block[axis] for axis in "xyz"]).astype(np.float64)
    elif extension == ".pcd":
        with path.open("rb") as stream:
            header = _pcd_header(stream)
            actual = 0
            if header["mode"] == "ascii":
                for block in _text_chunks((line.decode("ascii") for line in stream),
                                          header["indices"], header["columns"], strict=True):
                    actual += len(block)
                    yield block
            elif header["mode"] == "binary":
                stride = header["dtype"].itemsize
                while data := stream.read(CHUNK_SIZE * stride):
                    if len(data) % stride:
                        raise PointCloudError("PCD 二进制数据被截断")
                    records = np.frombuffer(data, dtype=header["dtype"])
                    actual += len(records)
                    yield np.column_stack([records[axis] for axis in "xyz"]).astype(np.float64)
            elif header["mode"] == "binary_compressed":
                raise PointCloudError("暂不支持压缩 PCD，请先另存为 ASCII/Binary PCD 或 LAS/LAZ")
            else:
                raise PointCloudError("不支持的 PCD DATA 格式")
            if actual != header["count"]:
                raise PointCloudError(f'PCD 实际记录数 {actual} 与声明点数 {header["count"]} 不一致')
    else:
        with path.open("r", encoding="utf-8-sig") as stream:
            yield from _text_chunks(stream, allow_header=True)


def cached_point_chunks(path: Path) -> Iterator[np.ndarray]:
    """Read an internal XYZ float64 cache with bounded buffers and no source decoding."""
    with path.open('rb') as stream:
        while block := stream.read(CHUNK_SIZE * 24):
            if len(block) % 24:
                raise PointCloudError('点云坐标缓存不完整，请重新处理')
            yield np.frombuffer(block, dtype='<f8').reshape(-1, 3)


def analyze_point_cloud(path: Path, filename: str, coordinate_unit: str, *,
                        coordinate_cache: Path | None = None, max_valid_points: int | None = None,
                        progress=lambda count: None) -> dict:
    extension = Path(filename).suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise PointCloudError("支持 PCD、LAS、LAZ、PLY、XYZ、TXT、CSV 格式")
    scale = UNIT_SCALES.get(coordinate_unit)
    if scale is None:
        raise PointCloudError("请选择正确的坐标长度单位：m、cm 或 mm")
    minimum = np.full(3, np.inf)
    maximum = np.full(3, -np.inf)
    origin = None
    mean = np.zeros(3)
    moment = np.zeros((3, 3))
    total = valid = 0
    # Parallel variance combination avoids loss of precision at large survey coordinates.
    with (coordinate_cache.open('wb') if coordinate_cache is not None else nullcontext()) as cache, \
         closing(iter_points(path, extension)) as source_chunks:
        for raw in source_chunks:
            total += len(raw)
            progress(total)
            points = raw[np.isfinite(raw).all(axis=1)]
            if not len(points):
                continue
            if max_valid_points is not None and valid + len(points) > max_valid_points:
                raise PointCloudError(f'当前本地切片最多支持 {max_valid_points:,} 个有效点，可调整 MINE_MAX_TILING_POINTS')
            if np.abs(points).max() > 1e12:
                raise PointCloudError("坐标数值过大，请检查文件和坐标单位")
            if cache is not None:
                cache.write(np.asarray(points, dtype='<f8').tobytes())
            minimum = np.minimum(minimum, points.min(axis=0))
            maximum = np.maximum(maximum, points.max(axis=0))
            if origin is None:
                origin = points[0].copy()
            local = (points - origin) * scale
            block_mean = local.mean(axis=0)
            centered = local - block_mean
            delta = block_mean - mean
            combined = valid + len(local)
            moment += centered.T @ centered + np.outer(delta, delta) * (valid * len(local) / combined)
            mean += delta * (len(local) / combined)
            valid = combined
    if not valid:
        raise PointCloudError("文件中没有 XYZ 均为有限数值的有效点")
    eigenvalues, eigenvectors = np.linalg.eigh(moment / valid)
    axis = eigenvectors[:, -1]
    if axis[np.argmax(np.abs(axis))] < 0:
        axis = -axis
    low, high = float("inf"), -float("inf")
    sample_count = min(valid, MAX_OUTLIER_POINTS)
    sample_indices = (np.sort(np.random.default_rng(0).choice(valid, sample_count, replace=False))
                      if sample_count < valid else np.arange(valid))
    sample = np.empty((sample_count, 3))
    seen = 0
    projection_chunks = cached_point_chunks(coordinate_cache) if coordinate_cache is not None else iter_points(path, extension)
    with closing(projection_chunks):
        for raw in projection_chunks:
            points = raw[np.isfinite(raw).all(axis=1)]
            if len(points):
                local = (points - origin) * scale - mean
                begin, end = np.searchsorted(sample_indices, [seen, seen + len(points)])
                sample[begin:end] = local[sample_indices[begin:end] - seen]
                seen += len(points)
                projections = local @ axis
                low = min(low, float(projections.min()))
                high = max(high, float(projections.max()))
    if seen != valid:
        raise PointCloudError("点云文件在分析时发生变化，请重新读取")
    outlier_analysis = analyze_outliers(sample, valid)
    variance = max(float(eigenvalues.sum()), 0.0)
    dominance = float(np.clip(eigenvalues[-1] / variance, 0, 1)) if variance > 0 else 0.0
    warnings = ["主轴跨度是所有有效点在 PCA 主轴上的投影范围，仅供直巷长度参考；弯曲或分叉巷道的实际长度需提取中心线。",
                "坐标系未自动识别。长度按所选单位换算，适用于局部或投影笛卡尔坐标；经纬度、地心坐标请先转换。",
                "离群点采用 20 近邻平均距离 > 均值 + 2 倍标准差判定，仅提示疑似稀疏异常点；密度变化和边界也可能被标记，不代表测量精度，未自动删点。",
                "空间范围与主轴跨度仍基于全部有效点，可能受离群点影响。"]
    if outlier_analysis['sampled']:
        warnings.append(f"离群点比例为固定随机种子抽取 {sample_count:,} 个有效点的估计，近邻与阈值均在样本内计算；其余几何统计基于完整点集。")
    if outlier_analysis['status'] != 'ready':
        warnings.append("有效点不足 21 个，无法计算 20 近邻离群点比例。")
    if valid < total:
        warnings.append(f"已排除 {total - valid} 条无效记录（含 NaN、Inf 或无法解析的坐标）。")
    if dominance < 0.8:
        warnings.append("点云没有明显的单一延伸方向，主轴跨度不宜作为巷道长度。")
    return {
        "filename": filename, "format": extension[1:].upper(),
        "file_size_bytes": path.stat().st_size, "coordinate_unit": coordinate_unit,
        "point_count": total, "valid_point_count": valid, "invalid_point_count": total - valid,
        "outlier_analysis": outlier_analysis,
        "bounds": {name: {"min": float(minimum[i]), "max": float(maximum[i])}
                   for i, name in enumerate("xyz")},
        "dimensions_m": dict(zip("xyz", ((maximum - minimum) * scale).tolist())),
        "centroid": dict(zip("xyz", (origin + mean / scale).tolist())),
        "principal_axis": axis.tolist(), "principal_axis_span_m": high - low,
        "principal_axis_variance_ratio": dominance,
        "length_method": "pca_projection_span", "warnings": warnings,
    }
