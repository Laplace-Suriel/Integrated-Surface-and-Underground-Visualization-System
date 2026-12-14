"""Tianditu INT DEM adapter and local browser-key configuration."""
from hashlib import sha256
import json
import os
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import zlib

from fastapi import APIRouter, Header, HTTPException, Response
import numpy as np

DEM_SIZE = 150
GRID_SIZE = 64


def decode_tianditu_dem(content: bytes) -> bytes:
    # Official GeoTerrainProvider uses zlib, unsigned little-endian INT heights,
    # and resamples the 150x150 grid to 64x64 using nearest grid coordinates.
    decoder = zlib.decompressobj()
    raw = decoder.decompress(content, DEM_SIZE * DEM_SIZE * 2 + 1)
    if len(raw) != DEM_SIZE * DEM_SIZE * 2 or not decoder.eof or decoder.unconsumed_tail:
        raise ValueError('天地图 DEM 不是有效的 150×150 INT 高程瓦片')
    source = np.frombuffer(raw, dtype='<u2').reshape(DEM_SIZE, DEM_SIZE)
    indices = np.floor(np.arange(GRID_SIZE) * (DEM_SIZE - 1) / (GRID_SIZE - 1)).astype(int)
    heights = source[np.ix_(indices, indices)].astype('<f4')
    heights[heights > 10000] = 0  # same invalid-value treatment as the official provider
    return heights.tobytes()


def configured_token(config_path: Path | None = None):
    value = os.environ.get('MINE_TIANDITU_TOKEN', '').strip()
    if not value and config_path and config_path.is_file():
        try:
            value = str(json.loads(config_path.read_text(encoding='utf-8')).get('token', '')).strip()
        except (ValueError, OSError):
            pass
    return value


def service_config(config_path: Path | None = None):
    return {'configured': bool(configured_token(config_path)),
            # Browser-type keys are public request credentials by design.
            'browser_key': configured_token(config_path),
            'provider': 'tianditu', 'minimum_level': 5, 'maximum_level': 14}


def fetch_service(url: str) -> tuple[bytes, str]:
    try:
        request = Request(url, headers={'User-Agent': 'MineVisualization/1.0'})
        with urlopen(request, timeout=15) as response:
            content = response.read(4 * 1024 * 1024 + 1)
            mime = response.headers.get_content_type()
        if len(content) > 4 * 1024 * 1024:
            raise HTTPException(502, '天地图瓦片响应过大')
        return content, mime
    except HTTPError as error:
        # Do not include upstream URLs/tokens in diagnostics.
        raise HTTPException(502, f'天地图服务返回 {error.code}，请检查 Key 权限、配额和网络') from None
    except (URLError, TimeoutError, OSError):
        raise HTTPException(502, '无法连接天地图服务，请检查网络或稍后重试') from None


def terrain_router(cache_root: Path, config_path: Path | None = None):
    router = APIRouter(prefix='/api/terrain', tags=['全球地形'])

    def token(client_token):
        value = configured_token(config_path) or (client_token or '').strip()
        if not value:
            raise HTTPException(409, '尚未配置天地图 Key，请在场景设置填写或配置 MINE_TIANDITU_TOKEN')
        if len(value) > 128 or not value.isalnum():
            raise HTTPException(400, '天地图 Key 格式无效')
        return value

    @router.get('/tianditu/{level}/{x}/{y}')
    def dem(level: int, x: int, y: int, x_tianditu_key: str | None = Header(default=None)):
        key = token(x_tianditu_key)
        if not 5 <= level <= 14 or not 0 <= x < 2 ** (level + 1) or not 0 <= y < 2 ** level:
            raise HTTPException(400, '地形瓦片坐标或级别无效')
        # Separate cache entries by credential without storing the credential.
        cache = cache_root / sha256(key.encode()).hexdigest()[:16] / f'{level}-{x}-{y}.f32'
        if cache.is_file():
            return Response(cache.read_bytes(), media_type='application/octet-stream')
        content, _ = fetch_service(f'https://t{(x + y) % 8}.tianditu.gov.cn/mapservice/swdx?x={x}&y={y}&l={level + 1}&tk={key}')
        try:
            decoded = decode_tianditu_dem(content)
        except (ValueError, zlib.error):
            raise HTTPException(502, '天地图返回了无效高程数据，请检查 Key 是否开通地形服务权限') from None
        cache.parent.mkdir(parents=True, exist_ok=True)
        # Per request paths avoid colliding writes from concurrent samplers.
        from uuid import uuid4
        temporary = cache.with_suffix(f'.{uuid4().hex}.tmp')
        temporary.write_bytes(decoded)
        temporary.replace(cache)
        return Response(decoded, media_type='application/octet-stream')

    @router.get('/imagery/{layer}/{level}/{x}/{y}')
    def imagery(layer: str, level: int, x: int, y: int, x_tianditu_key: str | None = Header(default=None)):
        key = token(x_tianditu_key)
        if layer not in {'img_w', 'cia_w'} or not 0 <= level <= 18 or not 0 <= x < 2 ** level or not 0 <= y < 2 ** level:
            raise HTTPException(400, '影像图层或瓦片坐标无效')
        content, mime = fetch_service(f'https://t{(x+y)%8}.tianditu.gov.cn/DataServer?T={layer}&x={x}&y={y}&l={level}&tk={key}')
        if not mime.startswith('image/'):
            raise HTTPException(502, '天地图未返回影像，请检查 Key 的服务权限')
        return Response(content, media_type=mime, headers={'Cache-Control': 'private, max-age=86400'})

    return router
