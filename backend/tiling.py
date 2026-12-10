"""Local point-cloud tiling with a spatial binary tree and PNTS content."""

import json
from contextlib import closing
from pathlib import Path
import struct
from tempfile import TemporaryDirectory

import numpy as np

from backend.point_cloud import iter_points, cached_point_chunks, PointCloudError, UNIT_SCALES
from backend.config import tiling_limit_points


LEAF_POINTS = 50_000
COARSE_POINTS = 2_000


class Partition:
    """Only bounded bounds/sample metadata lives in RAM; full coordinates stay on disk."""

    def __init__(self, path: Path):
        self.path = path
        self.count = 0
        self.minimum = np.full(3, np.inf)
        self.maximum = np.full(3, -np.inf)
        self.sample = np.empty((0, 3))
        self.rng = np.random.default_rng(0)

    def observe(self, points):
        if not len(points):
            return
        self.minimum = np.minimum(self.minimum, points.min(axis=0))
        self.maximum = np.maximum(self.maximum, points.max(axis=0))
        size = min(COARSE_POINTS, self.count + len(points))
        # Uniform reservoir merge without per-point Python loops or N-sized indices.
        old_size = int(self.rng.hypergeometric(self.count, len(points), size)) if self.count else 0
        old = self.sample[self.rng.choice(len(self.sample), old_size, replace=False)]
        new = points[self.rng.choice(len(points), size - old_size, replace=False)]
        self.sample = np.concatenate((old, new))
        self.count += len(points)


def split_partition(partition, directory, identifier):
    axis = int(np.argmax(partition.maximum - partition.minimum))
    # Sample median usually gives spatially balanced children, including long tunnels.
    cut = float(np.median(partition.sample[:, axis]))
    if not partition.minimum[axis] < cut < partition.maximum[axis]:
        cut = float((partition.minimum[axis] + partition.maximum[axis]) / 2)

    def partition_file(by_position=False):
        left = Partition(directory / f'{identifier}-left.bin')
        right = Partition(directory / f'{identifier}-right.bin')
        seen = 0
        with left.path.open('wb') as left_file, right.path.open('wb') as right_file, \
             closing(cached_point_chunks(partition.path)) as chunks:
            for points in chunks:
                if by_position:
                    boundary = max(0, min(len(points), partition.count // 2 - seen))
                    a, b = points[:boundary], points[boundary:]
                else:
                    mask = points[:, axis] < cut
                    a, b = points[mask], points[~mask]
                seen += len(points)
                for child, stream, block in [(left, left_file, a), (right, right_file, b)]:
                    child.observe(block)
                    stream.write(np.asarray(block, dtype='<f8').tobytes())
        if seen != partition.count:
            raise PointCloudError('点云分块缓存点数不一致')
        return left, right

    left, right = partition_file()
    # Identical coordinates or extreme duplicate/outlier distributions must still
    # terminate. Record-order halves preserve every point and cap recursion depth.
    if min(left.count, right.count) < partition.count / 16:
        left, right = partition_file(by_position=True)
    partition.path.unlink()
    return left, right


def write_pnts(path: Path, points: np.ndarray, z_min: float, z_max: float):
    center = (points.min(axis=0) + points.max(axis=0)) / 2
    positions = np.asarray(points - center, dtype='<f4').tobytes()
    height = np.clip((points[:, 2] - z_min) / (z_max - z_min or 1), 0, 1)
    palette = np.array([[64, 126, 194], [76, 219, 202], [209, 219, 160]])
    colors = np.column_stack([np.interp(height, [0, .5, 1], palette[:, i]) for i in range(3)])
    colors = np.round(colors).astype(np.uint8).tobytes()
    feature = json.dumps({
        'POINTS_LENGTH': len(points), 'POSITION': {'byteOffset': 0},
        'RGB': {'byteOffset': len(positions)}, 'RTC_CENTER': center.tolist(),
    }, separators=(',', ':')).encode()
    # Alignment is relative to the beginning of the tile, including its 28-byte header.
    feature += b' ' * (-(28 + len(feature)) % 8)
    binary = positions + colors
    binary += b'\0' * (-len(binary) % 8)
    length = 28 + len(feature) + len(binary)
    path.write_bytes(struct.pack('<4s6I', b'pnts', 1, length, len(feature), len(binary), 0, 0)
                     + feature + binary)


def tile_point_cloud(source: Path, output: Path, analysis: dict, progress=lambda value: None, *,
                     coordinate_cache: Path | None = None, max_points: int | None = None) -> dict:
    count = analysis['valid_point_count']
    limit = max_points if max_points is not None else tiling_limit_points()
    if count > limit:
        raise PointCloudError(f'当前本地切片最多支持 {limit:,} 个有效点，可调整 MINE_MAX_TILING_POINTS')
    center = np.array([analysis['centroid'][axis] for axis in 'xyz'])
    scale = UNIT_SCALES[analysis['coordinate_unit']]
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='.tiling-', dir=output) as temporary:
        directory = Path(temporary)
        root_partition = Partition(directory / 'root.bin')
        chunks = cached_point_chunks(coordinate_cache) if coordinate_cache is not None else iter_points(source, source.suffix.lower())
        with root_partition.path.open('wb') as stream, closing(chunks):
            for raw in chunks:
                points = raw[np.isfinite(raw).all(axis=1)]
                if root_partition.count + len(points) > count:
                    raise PointCloudError('读取点数发生变化，请重新上传')
                local = (points - center) * scale
                root_partition.observe(local)
                stream.write(np.asarray(local, dtype='<f8').tobytes())
                progress(35 + int(10 * root_partition.count / count))
        if root_partition.count != count:
            raise PointCloudError('读取点数发生变化，请重新上传')
        z_min = (analysis['bounds']['z']['min'] - center[2]) * scale
        z_max = (analysis['bounds']['z']['max'] - center[2]) * scale
        counter = 0
        completed = 0

        def node(partition, parent_error=None):
            nonlocal counter, completed
            minimum, maximum = partition.minimum, partition.maximum
            extent = maximum - minimum
            midpoint = (minimum + maximum) / 2
            half = np.maximum(extent / 2, .001)
            box = [*midpoint.tolist(), half[0], 0, 0, 0, half[1], 0, 0, 0, half[2]]
            leaf = partition.count <= LEAF_POINTS
            error = float(np.linalg.norm(extent) / 16) if not leaf else 0.0
            if parent_error is not None:
                error = min(error, parent_error / 2)
            filename = f'tile_{counter:06d}.pnts'
            counter += 1
            sample = np.fromfile(partition.path, dtype='<f8').reshape(-1, 3) if leaf else partition.sample
            write_pnts(output / filename, sample, z_min, z_max)
            result = {'boundingVolume': {'box': box}, 'geometricError': error,
                      'refine': 'REPLACE', 'content': {'uri': filename}}
            if leaf:
                completed += partition.count
                partition.path.unlink()
                progress(45 + int(50 * completed / count))
            else:
                left, right = split_partition(partition, directory, counter)
                result['children'] = [node(left, error), node(right, error)]
            return result

        root = node(root_partition)
        # Keep GPU vertex coordinates small, but restore the original Cartesian
        # placement at the root so independent datasets retain their alignment.
        translation = (center * scale).tolist()
        root['transform'] = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, *translation, 1]
        tileset = {'asset': {'version': '1.0', 'generator': 'mine-local-backend'},
                   'geometricError': max(root['geometricError'], 1), 'root': root,
                   'extras': {'coordinateMode': 'source_cartesian', 'sourceCenter': center.tolist(),
                              'sourceUnit': analysis['coordinate_unit'], 'validPointCount': count,
                              'colorMode': 'height_gradient', 'tilingMethod': 'disk_partitions'}}
        (output / 'tileset.json').write_text(json.dumps(tileset, allow_nan=False), encoding='utf-8')
        return {'tiles': counter, 'valid_points': count}
