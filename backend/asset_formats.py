"""Publish prepared 3D Tiles archives and self-contained GLB models locally."""

import itertools
import json
from pathlib import Path, PurePosixPath
import shutil
import struct
from urllib.parse import unquote, urlsplit
import zipfile

import numpy as np

from backend.point_cloud import PointCloudError


def glb_document(path):
    with path.open('rb') as stream:
        header = stream.read(20)
        if len(header) != 20:
            raise PointCloudError('GLB 文件被截断')
        magic, version, length, chunk_length, chunk_type = struct.unpack('<4s4I', header)
        if magic != b'glTF' or version != 2 or length != path.stat().st_size or chunk_type != 0x4E4F534A:
            raise PointCloudError('请选择完整的 glTF 2.0 GLB 文件')
        if chunk_length > 16 * 1024 * 1024:
            raise PointCloudError('GLB 场景描述过大')
        return json.loads(stream.read(chunk_length))


def local_references(document, parent: Path, root: Path):
    """Reject missing dependencies and network URLs before publishing local assets."""
    if isinstance(document, dict):
        for key, value in document.items():
            if key in {'uri', 'url'} and isinstance(value, str):
                if value.startswith('data:'):
                    continue
                decoded = unquote(value)
                url = urlsplit(decoded)
                if url.scheme or url.netloc or decoded.startswith(('/', '\\')) or '\\' in decoded or ':' in decoded:
                    raise PointCloudError('资源含外部或绝对地址，请把所有依赖一起打包为本地相对路径')
                if url.query or url.fragment:
                    raise PointCloudError('本地资源地址暂不支持查询参数或片段')
                if '{' in decoded or '}' in decoded:
                    raise PointCloudError('暂不支持隐式切片模板，请导出显式 3D Tiles')
                resolved = (parent / decoded).resolve()
                if not resolved.is_relative_to(root.resolve()) or not resolved.is_file():
                    raise PointCloudError('资源依赖缺失或路径越界，请完整打包 tileset 和瓦片文件')
            elif isinstance(value, (dict, list)):
                local_references(value, parent, root)
    elif isinstance(document, list):
        for value in document:
            local_references(value, parent, root)


def unpack_tiles(source: Path, output: Path) -> str:
    output.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(source) as archive:
        members = archive.infolist()
        if len(members) > 20000 or sum(item.file_size for item in members) > 2 * 1024**3:
            raise PointCloudError('ZIP 超过 20000 个文件或解压大小超过 2 GiB')
        names = set()
        for item in members:
            name = item.filename
            parts = PurePosixPath(name).parts
            if ('\\' in name or ':' in name or name.startswith('/') or '..' in parts
                    or any(part.rstrip(' .') != part for part in parts)
                    or (item.external_attr >> 16) & 0o170000 == 0o120000):
                raise PointCloudError('ZIP 中存在不允许的文件路径或符号链接')
            target = (output / name).resolve()
            if not target.is_relative_to(output.resolve()):
                raise PointCloudError('ZIP 路径越界')
            if name.casefold() in names:
                raise PointCloudError('ZIP 含重名文件')
            names.add(name.casefold())
            if item.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(item) as incoming, target.open('wb') as outgoing:
                    shutil.copyfileobj(incoming, outgoing, 1024 * 1024)
    candidates = [path for path in output.rglob('tileset.json') if path.is_file()]
    if (output / 'tileset.json').is_file():
        main = output / 'tileset.json'
    elif candidates:
        min_depth = min(len(path.relative_to(output).parts) for path in candidates)
        roots = [path for path in candidates if len(path.relative_to(output).parts) == min_depth]
        if len(roots) != 1:
            raise PointCloudError('ZIP 含多个主 tileset.json，请只打包一个数据集')
        main = roots[0]
    else:
        raise PointCloudError('ZIP 中没有 tileset.json；请上传已切好的 3D Tiles 包')
    document = json.loads(main.read_text(encoding='utf-8-sig'))
    if not isinstance(document, dict) or not isinstance(document.get('root'), dict):
        raise PointCloudError('tileset.json 缺少有效的根瓦片')
    if not document.get('root', {}).get('boundingVolume'):
        raise PointCloudError('tileset.json 根瓦片缺少包围体')
    for path in output.rglob('*'):
        if path.suffix.lower() in {'.json', '.gltf'} and path.is_file():
            if path.stat().st_size > 16 * 1024**2:
                raise PointCloudError('ZIP 中 JSON 描述超过 16 MiB')
            local_references(json.loads(path.read_text(encoding='utf-8-sig')), path.parent, output)
        elif path.suffix.lower() == '.glb':
            local_references(glb_document(path), path.parent, output)
    return main.relative_to(output).as_posix()


def publish_glb(source: Path, output: Path, unit: str) -> str:
    document = glb_document(source)
    local_references(document, source.parent, source.parent)
    # A single GLB must be self-contained, even if a similarly named local file exists.
    for record in document.get('buffers', []) + document.get('images', []):
        if record.get('uri') and not record['uri'].startswith('data:'):
            raise PointCloudError('请上传嵌入全部缓冲和贴图的 GLB')
    nodes = document.get('nodes', [])
    meshes = document.get('meshes', [])
    accessors = document.get('accessors', [])
    corners = []
    rotate_up = np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]])

    def visit(index, parent, ancestry):
        if index in ancestry or len(ancestry) > 100:
            raise PointCloudError('GLB 节点层级无效')
        node = nodes[index]
        if 'skin' in node or node.get('extensions', {}).get('EXT_mesh_gpu_instancing'):
            raise PointCloudError('当前 GLB 发布支持静态模型，请先烘焙骨骼或实例变换')
        if 'matrix' in node:
            local = np.array(node['matrix'], dtype=float).reshape(4, 4, order='F')
        else:
            x, y, z, w = node.get('rotation', [0, 0, 0, 1])
            local = np.eye(4)
            local[:3, :3] = np.array([
                [1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)],
                [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)],
                [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)],
            ]) @ np.diag(node.get('scale', [1, 1, 1]))
            local[:3, 3] = node.get('translation', [0, 0, 0])
        world = parent @ local
        if 'mesh' in node:
            for primitive in meshes[node['mesh']]['primitives']:
                accessor = accessors[primitive['attributes']['POSITION']]
                low, high = accessor['min'], accessor['max']
                for corner in itertools.product(*zip(low, high)):
                    corners.append(rotate_up @ (world @ np.array([*corner, 1]))[:3])
        for child in node.get('children', []):
            visit(child, world, ancestry | {index})

    scenes = document.get('scenes', [])
    roots = (scenes[document.get('scene', 0)].get('nodes', []) if scenes else
             [index for index in range(len(nodes)) if not any(index in n.get('children', []) for n in nodes)])
    try:
        for index in roots:
            visit(index, np.eye(4), set())
    except (IndexError, KeyError, TypeError, ValueError) as error:
        raise PointCloudError('GLB 缺少静态场景、POSITION 包围盒或节点变换无效') from error
    if not corners or not np.isfinite(corners).all():
        raise PointCloudError('GLB 没有可发布的有效静态网格')
    scale = {'m': 1, 'cm': .01, 'mm': .001}[unit]
    minimum, maximum = np.min(corners, axis=0) * scale, np.max(corners, axis=0) * scale
    center = (minimum + maximum) / 2
    half = np.maximum((maximum - minimum) / 2, .001)
    # Root transform scales the source and centers it after Cesium's Y-up conversion.
    transform = np.diag([scale, scale, scale, 1.0])
    transform[:3, 3] = -center
    output.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, output / 'model.glb')
    # Bounding volumes are in tile-local coordinates, before the root transform.
    source_center, source_half = center / scale, half / scale
    tileset = {'asset': {'version': '1.1'}, 'geometricError': max(float(np.linalg.norm(half) * 2), 1),
               'root': {'transform': transform.flatten(order='F').tolist(),
                        'boundingVolume': {'box': [*source_center.tolist(), source_half[0], 0, 0, 0, source_half[1], 0, 0, 0, source_half[2]]},
                        'geometricError': 0, 'content': {'uri': 'model.glb'}},
               'extras': {'coordinateMode': 'centered_local'}}
    (output / 'tileset.json').write_text(json.dumps(tileset, allow_nan=False), encoding='utf-8')
    return 'tileset.json'
