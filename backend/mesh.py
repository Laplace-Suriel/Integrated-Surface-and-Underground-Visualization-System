"""Convert single-file OBJ/PLY meshes into source-aligned, self-contained GLB tiles."""

import json
from pathlib import Path
from tempfile import TemporaryFile

import numpy as np
from plyfile import PlyData
import trimesh

from backend.point_cloud import PointCloudError, UNIT_SCALES


MAX_MESH_VERTICES = 3_000_000
MAX_MESH_TRIANGLES = 5_000_000
MAX_MESH_BYTES = 512 * 1024**2


def ply_has_faces(source: Path) -> bool:
    """Inspect only the ASCII header, also for binary PLY; don't decode a huge point cloud."""
    with source.open('rb') as stream:
        if stream.readline(65537).strip() != b'ply':
            raise PointCloudError('不是有效的 PLY 文件')
        faces = 0
        vertices = 0
        format_seen = False
        consumed = 0
        while consumed < 1024**2:
            line = stream.readline(65537)
            consumed += len(line)
            if not line or len(line) > 65536:
                break
            fields = line.strip().split()
            if fields[:1] == [b'format']:
                if len(fields) != 3 or fields[1] not in {b'ascii', b'binary_little_endian', b'binary_big_endian'} or fields[2] != b'1.0':
                    raise PointCloudError('不支持的 PLY 编码')
                format_seen = True
            elif fields[:1] == [b'element']:
                try:
                    count = int(fields[2])
                    if len(fields) != 3 or count < 0:
                        raise ValueError()
                except (ValueError, IndexError) as error:
                    raise PointCloudError('PLY 元素点数或面数声明无效') from error
                if fields[1] == b'face':
                    faces = count
                elif fields[1] == b'vertex':
                    vertices = count
            elif fields == [b'end_header']:
                if not format_seen:
                    raise PointCloudError('PLY 文件头缺少 format 声明')
                if faces and (vertices > MAX_MESH_VERTICES or faces > MAX_MESH_TRIANGLES):
                    raise PointCloudError('PLY 网格顶点或面数超过单模型上限，请先简化模型')
                return faces > 0
    raise PointCloudError('PLY 文件头缺失、不完整或过长')


def triangulate_face(face, vertices):
    """Ear clipping for planar convex/concave PLY polygons, preserving winding."""
    indices = np.asarray(face)
    if indices.dtype.kind not in 'iu' or indices.ndim != 1 or len(indices) < 3:
        raise PointCloudError('PLY 面索引须包含至少 3 个整数顶点')
    if np.any(indices < 0) or np.any(indices >= len(vertices)):
        raise PointCloudError('PLY 面索引超出顶点范围')
    if len(indices) == 3:
        yield indices.tolist()
        return
    if len(indices) > 4096 or len(set(indices.tolist())) != len(indices):
        raise PointCloudError('PLY 多边形包含重复顶点或单面顶点过多')
    points = vertices[indices] - vertices[indices[0]]
    normal = np.sum(np.cross(points, np.roll(points, -1, axis=0)), axis=0)
    if np.linalg.norm(normal) < 1e-15:
        raise PointCloudError('PLY 多边形退化或自交')
    xy = np.delete(points, np.argmax(np.abs(normal)), axis=1)
    cross = lambda a, b: a[0] * b[1] - a[1] * b[0]
    area = sum(cross(a, b) for a, b in zip(xy, np.roll(xy, -1, axis=0)))
    sign = 1 if area > 0 else -1
    epsilon = max(float(np.ptp(xy, axis=0).max()) ** 2 * 1e-12, 1e-18)
    remaining = list(range(len(indices)))
    while len(remaining) > 3:
        for i, current in enumerate(remaining):
            prev, following = remaining[i - 1], remaining[(i + 1) % len(remaining)]
            a, b, c = xy[[prev, current, following]]
            if sign * cross(b - a, c - b) <= epsilon:
                continue
            others = [j for j in remaining if j not in {prev, current, following}]
            if any(sign * cross(b - a, xy[j] - a) >= -epsilon and
                   sign * cross(c - b, xy[j] - b) >= -epsilon and
                   sign * cross(a - c, xy[j] - c) >= -epsilon for j in others):
                continue
            yield indices[[prev, current, following]].tolist()
            remaining.pop(i)
            break
        else:
            raise PointCloudError('PLY 多边形无法三角化，请检查自交或重复边')
    yield indices[remaining].tolist()


def load_ply_mesh(source):
    document = PlyData.read(str(source))
    try:
        records = document['vertex'].data
        vertices = np.column_stack([records[a] for a in 'xyz']).astype(np.float64)
        faces = document['face'].data
        field = next(name for name in ['vertex_indices', 'vertex_index'] if name in (faces.dtype.names or ()))
    except (KeyError, StopIteration, ValueError) as error:
        raise PointCloudError('PLY 网格缺少 XYZ 顶点或 face.vertex_indices 面索引') from error
    if len(vertices) > MAX_MESH_VERTICES:
        raise PointCloudError(f'单个网格最多支持 {MAX_MESH_VERTICES:,} 个顶点，请先简化模型')
    if not np.isfinite(vertices).all():
        raise PointCloudError('网格包含 NaN 或 Inf 坐标')
    triangles = []
    for face in faces[field]:
        for triangle in triangulate_face(face, vertices):
            triangles.append(triangle)
            if len(triangles) > MAX_MESH_TRIANGLES:
                raise PointCloudError(f'单个网格最多支持 {MAX_MESH_TRIANGLES:,} 个三角面，请先简化模型')
    colors = None
    if {'red', 'green', 'blue'}.issubset(records.dtype.names or ()):
        channels = ['red', 'green', 'blue'] + (['alpha'] if 'alpha' in records.dtype.names else [])
        colors = np.column_stack([records[c] for c in channels])
        if not np.isfinite(colors).all():
            raise PointCloudError('PLY 顶点颜色包含无效值')
        if colors.dtype.kind == 'f' and colors.max(initial=0) <= 1:
            colors = colors * 255
        colors = np.clip(colors, 0, 255).astype(np.uint8)
    normals = None
    if {'nx', 'ny', 'nz'}.issubset(records.dtype.names or ()):
        normals = np.column_stack([records[a] for a in ['nx', 'ny', 'nz']]).astype(float)
        if not np.isfinite(normals).all():
            raise PointCloudError('PLY 法向量包含无效值')
    return trimesh.Scene(trimesh.Trimesh(vertices=vertices, faces=triangles, vertex_colors=colors,
                                        vertex_normals=normals, process=False))


def load_obj_mesh(source):
    # Preflight before the loader reads the full text into RAM. External material
    # references are deliberately not resolved for a single-file upload.
    vertices = triangles = 0
    has_material = False
    counts = {'v': 0, 'vt': 0, 'vn': 0}
    largest_index = {'v': 0, 'vt': 0, 'vn': 0}
    # Relative OBJ indices refer to records preceding each face, not the final
    # vertex count. Normalize them as we stream; some loaders use the latter.
    with TemporaryFile(mode='w+b') as normalized, source.open('r', encoding='utf-8-sig', errors='replace') as stream:
        for line in stream:
            fields = line.split('#', 1)[0].split()
            if not fields:
                continue
            if fields[0] in counts:
                counts[fields[0]] += 1
            if fields[0] == 'v':
                vertices += 1
            elif fields[0] == 'f':
                if len(fields) < 4:
                    raise PointCloudError('OBJ 面至少需要 3 个顶点')
                triangles += len(fields) - 3
                references = []
                for value in fields[1:]:
                    parts = value.split('/')
                    if not parts[0] or len(parts) > 3:
                        raise PointCloudError('OBJ 面索引格式无效')
                    for i, part in enumerate(parts):
                        if not part:
                            continue
                        index = int(part)
                        kind = ['v', 'vt', 'vn'][i]
                        if index == 0:
                            raise PointCloudError('OBJ 面索引不能为 0')
                        if index < 0:
                            index = counts[kind] + index + 1
                            if index < 1:
                                raise PointCloudError('OBJ 相对面索引超出范围')
                        largest_index[kind] = max(largest_index[kind], index)
                        parts[i] = str(index)
                    references.append('/'.join(parts))
                line = 'f ' + ' '.join(references) + '\n'
            elif fields[0] in {'mtllib', 'usemtl'}:
                has_material = True
                continue
            if vertices > MAX_MESH_VERTICES or triangles > MAX_MESH_TRIANGLES:
                raise PointCloudError(f'单个网格最多支持 {MAX_MESH_VERTICES:,} 个顶点、{MAX_MESH_TRIANGLES:,} 个三角面，请先简化模型')
            normalized.write(line.encode('utf-8'))
        if any(largest_index[kind] > count for kind, count in counts.items()):
            raise PointCloudError('OBJ 面索引超出范围')
        normalized.seek(0)
        scene = trimesh.load_scene(normalized, file_type='obj', resolver={}, process=False,
                                   skip_materials=True, maintain_order=True)
    # An OBJ may carry UVs but no accompanying image. Use its geometry/color only.
    for mesh in scene.geometry.values():
        if isinstance(mesh, trimesh.Trimesh) and mesh.visual.kind == 'texture':
            mesh.visual = trimesh.visual.ColorVisuals(mesh=mesh)
    return scene, has_material


def publish_mesh(source: Path, output: Path, unit: str):
    if source.stat().st_size > MAX_MESH_BYTES:
        raise PointCloudError('当前单文件网格转换最多支持 512 MiB，请先简化模型或转换为已切片 3D Tiles')
    try:
        scene, has_material = load_obj_mesh(source) if source.suffix.lower() == '.obj' else (load_ply_mesh(source), False)
        meshes = list(scene.geometry.values())
        if not meshes or any(not isinstance(m, trimesh.Trimesh) or not len(m.faces) for m in meshes):
            raise PointCloudError('模型没有有效网格面；纯顶点 PLY 请按点云上传')
        vertices_count = sum(len(m.vertices) for m in meshes)
        triangle_count = sum(len(m.faces) for m in meshes)
        if vertices_count > MAX_MESH_VERTICES or triangle_count > MAX_MESH_TRIANGLES:
            raise PointCloudError('模型超过网格转换顶点或三角面上限，请先简化模型')
        for mesh in meshes:
            if not np.isfinite(mesh.vertices).all() or np.abs(mesh.vertices).max() > 1e12:
                raise PointCloudError('网格坐标无效或数值过大')
            if np.any(mesh.faces < 0) or np.any(mesh.faces >= len(mesh.vertices)):
                raise PointCloudError('网格面索引超出顶点范围')
        # OBJ/PLY have Z-up source coordinates, consistent with the point-cloud
        # importer. Convert to glTF Y-up; Cesium converts it back at display time.
        bounds = scene.bounds
        center = bounds.mean(axis=0)
        scale = UNIT_SCALES[unit]
        transform = np.array([[1,0,0,0], [0,0,1,0], [0,-1,0,0], [0,0,0,1]], dtype=float)
        transform[:3, :3] *= scale
        transform[:3, 3] = -transform[:3, :3] @ center
        # Bake before float32 export, keeping survey-coordinate precision.
        for mesh in meshes:
            mesh.apply_transform(transform)
        # OBJ/PLY loaders create identity scene nodes; keep separate mesh groups.
        def materials(document):
            definitions = document.setdefault('materials', [])
            fallback = len(definitions)
            definitions.append({'pbrMetallicRoughness': {'metallicFactor':0, 'roughnessFactor':.8}, 'doubleSided':True})
            for material in definitions:
                material['doubleSided'] = True
            for mesh in document.get('meshes', []):
                for primitive in mesh['primitives']:
                    primitive.setdefault('material', fallback)

        document = trimesh.exchange.gltf.export_glb(scene, include_normals=True, tree_postprocessor=materials)
        output.mkdir(parents=True, exist_ok=True)
        (output / 'model.glb').write_bytes(document)
        translation = (center * scale).tolist()
        half = np.maximum((bounds[1] - bounds[0]) * scale / 2, .001)
        # Cesium tests the tileset-level error before requesting even a root
        # tile. Zero here skips single-tile models entirely; the leaf is exact.
        tileset = {'asset': {'version': '1.1'}, 'geometricError': max(float(np.linalg.norm(half) * 2), 1),
                   'root': {'transform': [1,0,0,0, 0,1,0,0, 0,0,1,0, *translation,1],
                            'boundingVolume': {'box': [0,0,0, half[0],0,0, 0,half[1],0, 0,0,half[2]]},
                            'geometricError': 0, 'content': {'uri': 'model.glb'}},
                   'extras': {'coordinateMode': 'source_cartesian', 'sourceCenter': center.tolist(),
                              'sourceUnit': unit, 'contentKind': 'mesh'}}
        (output / 'tileset.json').write_text(json.dumps(tileset, allow_nan=False), encoding='utf-8')
        metadata = {'format': source.suffix[1:].upper(), 'vertex_count': vertices_count, 'triangle_count': triangle_count,
                    'coordinate_unit': unit, 'file_size_bytes': source.stat().st_size,
                    'bounds': {a:{'min':float(bounds[0,i]),'max':float(bounds[1,i])} for i,a in enumerate('xyz')},
                    'dimensions_m': dict(zip('xyz', ((bounds[1] - bounds[0]) * scale).tolist())),
                    'has_vertex_colors': any(m.visual.kind == 'vertex' for m in meshes),
                    'material_omitted': has_material}
        return 'tileset.json', metadata
    except PointCloudError:
        raise
    except (ValueError, KeyError, IndexError, TypeError, OSError) as error:
        raise PointCloudError(f'{source.suffix[1:].upper()} 网格解析失败，请检查顶点、面索引及文件完整性') from error
