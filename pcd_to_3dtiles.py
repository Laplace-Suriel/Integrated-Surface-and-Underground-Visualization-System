"""
PCD 转 Cesium 3D Tiles (PNTS) 转换脚本
==========================================
将本地点云文件 (.pcd) 转换为 Cesium 可直接加载的 3D Tiles 格式。

用法:
    python pcd_to_3dtiles.py input.pcd -o output_dir

依赖:
    pip install numpy

注意事项:
    1. PCD 坐标须为 WGS84 经纬度（度），或安装 pyproj 自动转换投影坐标
    2. 输出为 3D Tiles 1.0 标准的 PNTS 瓦片，Cesium 可直接加载
    3. 内部自动将 WGS84 经纬度转换为 ECEF 地心地固坐标
"""

import os
import sys
import json
import struct
import argparse
import math
from pathlib import Path

import numpy as np

# ──────────────────────────────────────────────
#  WGS84 → ECEF 转换（纯数学，零依赖）
# ──────────────────────────────────────────────

A = 6378137.0                     # 长半轴 (m)
F = 1.0 / 298.257223563          # 扁率
B = A * (1 - F)                   # 短半轴 (m)
E2 = 1 - (B / A) ** 2             # 第一偏心率平方


def geodetic_to_ecef(lon_deg, lat_deg, height_m):
    """WGS84 经纬度 → ECEF 地心地固坐标"""
    lon = math.radians(lon_deg)
    lat = math.radians(lat_deg)
    h = height_m

    sin_lat = math.sin(lat)
    cos_lat = math.cos(lat)
    sin_lon = math.sin(lon)
    cos_lon = math.cos(lon)

    N = A / math.sqrt(1 - E2 * sin_lat * sin_lat)

    x = (N + h) * cos_lat * cos_lon
    y = (N + h) * cos_lat * sin_lon
    z = (N * (1 - E2) + h) * sin_lat

    return x, y, z


def ecef_from_array(lons, lats, heights):
    """批量转换 WGS84 → ECEF"""
    n = len(lons)
    result = np.zeros((n, 3), dtype=np.float64)
    for i in range(n):
        result[i] = geodetic_to_ecef(lons[i], lats[i], heights[i])
    return result


# ══════════════════════════════════════════════
#  1. PCD 文件解析
# ══════════════════════════════════════════════

def parse_pcd_header(file_path):
    """解析 PCD 文件头"""
    header = {
        'version': None,
        'fields': [],
        'sizes': [],
        'types': [],
        'counts': [],
        'width': 0,
        'height': 1,
        'points': 0,
        'data_type': 'ascii',
    }
    with open(file_path, 'rb') as f:
        while True:
            line = f.readline()
            if not line:
                break
            line = line.strip().decode('latin-1')
            if not line or line.startswith('#'):
                continue

            parts = line.split()
            if not parts:
                continue

            key = parts[0].upper()
            vals = parts[1:]

            if key == 'VERSION':
                header['version'] = vals[0] if vals else None
            elif key == 'FIELDS':
                header['fields'] = vals
            elif key == 'SIZE':
                header['sizes'] = [int(v) for v in vals]
            elif key == 'TYPE':
                header['types'] = vals
            elif key == 'COUNT':
                header['counts'] = [int(v) for v in vals]
            elif key == 'WIDTH':
                header['width'] = int(vals[0])
            elif key == 'HEIGHT':
                header['height'] = int(vals[0])
            elif key == 'POINTS':
                header['points'] = int(vals[0])
            elif key == 'DATA':
                header['data_type'] = vals[0].lower()
                header['header_end'] = f.tell()
                break

    if header['points'] == 0:
        header['points'] = header['width'] * header['height']

    if not header['counts']:
        header['counts'] = [1] * len(header['fields'])

    header['point_size'] = sum(
        header['sizes'][i] * header['counts'][i]
        for i in range(len(header['fields']))
    )

    return header


def read_pcd_ascii(file_path, header):
    """读取 ASCII 模式 PCD"""
    fields = header['fields']
    x_idx = fields.index('x') if 'x' in fields else -1
    y_idx = fields.index('y') if 'y' in fields else -1
    z_idx = fields.index('z') if 'z' in fields else -1
    rgb_idx = fields.index('rgb') if 'rgb' in fields else -1

    coords = []
    colors = []

    with open(file_path, 'r', encoding='latin-1') as f:
        f.seek(header['header_end'])
        for line in f:
            line = line.strip()
            if not line:
                continue
            vals = line.split()
            if len(vals) < 3:
                continue

            try:
                x = float(vals[x_idx]) if x_idx >= 0 else 0
                y = float(vals[y_idx]) if y_idx >= 0 else 0
                z = float(vals[z_idx]) if z_idx >= 0 else 0
            except (ValueError, IndexError):
                continue

            coords.append([x, y, z])

            if rgb_idx >= 0 and rgb_idx < len(vals):
                try:
                    raw = struct.unpack('I', struct.pack('f', float(vals[rgb_idx])))[0]
                    r = (raw >> 16) & 0xFF
                    g = (raw >> 8) & 0xFF
                    b = raw & 0xFF
                    colors.append([r, g, b])
                except (ValueError, struct.error):
                    colors.append([128, 128, 128])
            else:
                colors.append([128, 128, 128])

    return np.array(coords, dtype=np.float64), np.array(colors, dtype=np.uint8)


def read_pcd_binary(file_path, header):
    """读取二进制模式 PCD"""
    fields = header['fields']
    sizes = header['sizes']
    types = header['types']
    counts = header['counts']
    point_size = header['point_size']

    x_off = _field_offset(fields, sizes, counts, 'x')
    y_off = _field_offset(fields, sizes, counts, 'y')
    z_off = _field_offset(fields, sizes, counts, 'z')
    rgb_off = _field_offset(fields, sizes, counts, 'rgb')

    if x_off < 0 or y_off < 0:
        print("错误: PCD 文件缺少 x/y 坐标字段")
        sys.exit(1)

    with open(file_path, 'rb') as f:
        f.seek(header['header_end'])
        data = f.read()

    n = header['points']
    coords = np.zeros((n, 3), dtype=np.float64)
    colors = np.zeros((n, 3), dtype=np.uint8) + 128

    for i in range(n):
        offset = i * point_size

        x = _read_binary_value(data, offset + x_off, sizes[fields.index('x')], types[fields.index('x')])
        y = _read_binary_value(data, offset + y_off, sizes[fields.index('y')], types[fields.index('y')])

        coords[i, 0] = x
        coords[i, 1] = y
        coords[i, 2] = _read_binary_value(data, offset + z_off, sizes[fields.index('z')], types[fields.index('z')]) if z_off >= 0 else 0

        if rgb_off >= 0:
            rgb_raw = struct.unpack_from('<I', data, offset + rgb_off)[0]
            colors[i, 0] = (rgb_raw >> 16) & 0xFF
            colors[i, 1] = (rgb_raw >> 8) & 0xFF
            colors[i, 2] = rgb_raw & 0xFF

    return coords, colors


def _field_offset(fields, sizes, counts, name):
    """获取字段在二进制记录中的字节偏移"""
    offset = 0
    for i, f in enumerate(fields):
        if f.lower() == name.lower():
            return offset
        offset += sizes[i] * counts[i]
    return -1


def _read_binary_value(data, offset, size, typ):
    """按类型读取二进制值"""
    if typ.upper() == 'F':
        if size == 4:
            return struct.unpack_from('<f', data, offset)[0]
        return struct.unpack_from('<d', data, offset)[0]
    elif typ.upper() == 'U':
        if size == 1:
            return struct.unpack_from('<B', data, offset)[0]
        elif size == 2:
            return struct.unpack_from('<H', data, offset)[0]
        return struct.unpack_from('<I', data, offset)[0]
    else:
        if size == 1:
            return struct.unpack_from('<b', data, offset)[0]
        elif size == 2:
            return struct.unpack_from('<h', data, offset)[0]
        return struct.unpack_from('<i', data, offset)[0]


# ══════════════════════════════════════════════
#  2. 坐标检测与转换
# ══════════════════════════════════════════════

def load_pcd(file_path):
    """加载 PCD 文件，返回坐标和颜色"""
    header = parse_pcd_header(file_path)
    print(f"  PCD 版本: {header['version']}")
    print(f"  数据模式: {header['data_type']}")
    print(f"  总点数: {header['points']}")
    print(f"  字段: {header['fields']}")
    print(f"  单点大小: {header['point_size']} 字节")

    if header['data_type'] == 'ascii':
        coords, colors = read_pcd_ascii(file_path, header)
    else:
        coords, colors = read_pcd_binary(file_path, header)

    print(f"  有效点数: {len(coords)}")
    return coords, colors

def detect_coordinate_system(coords):
    """检测坐标系统"""
    x_min, x_max = float(np.min(coords[:, 0])), float(np.max(coords[:, 0]))
    y_min, y_max = float(np.min(coords[:, 1])), float(np.max(coords[:, 1]))

    range_x = x_max - x_min
    range_y = y_max - y_min

    is_geo = (range_x < 360 and range_y < 180
              and x_max <= 180 and x_min >= -180
              and y_max <= 90 and y_min >= -90)

    if is_geo:
        print("  坐标系统: WGS84 经纬度 → 将转换为 ECEF")
    else:
        print(f"  坐标系统: 投影/笛卡尔坐标系")
        print(f"  范围 X:[{x_min:.2f}, {x_max:.2f}] Y:[{y_min:.2f}, {y_max:.2f}]")

    return is_geo


def convert_to_ecef(coords):
    """将经纬度坐标转 ECEF"""
    n = len(coords)
    ecef = np.zeros((n, 3), dtype=np.float64)
    for i in range(n):
        ecef[i] = geodetic_to_ecef(coords[i, 0], coords[i, 1], coords[i, 2])
    return ecef


def try_convert_projected(coords):
    """尝试用 pyproj 将投影坐标转 WGS84（安装 pyproj 后可用）"""
    try:
        import pyproj
    except ImportError:
        return None

    print("  检测到 pyproj，尝试自动转换投影坐标...")

    x_min, x_max = float(np.min(coords[:, 0])), float(np.max(coords[:, 0]))
    y_min, y_max = float(np.min(coords[:, 1])), float(np.max(coords[:, 1]))
    range_x = x_max - x_min
    range_y = y_max - y_min

    # 根据坐标特征推测 UTM 带号
    if 100000 < x_min < 1000000 and y_min > 0:
        zone = int((x_min / 1000000 + 31) % 60) or 60
        zone = max(1, min(60, zone))
        is_north = y_min > 0
        hem = 6 if is_north else 7
        src_crs = f'+proj=utm +zone={zone} +datum=WGS84 +units=m'
        if not is_north:
            src_crs += ' +south'
        print(f"  推测 UTM {zone}{'N' if is_north else 'S'}, 尝试转换...")
    else:
        # 尝试常见投影
        for crs_name, crs_str in [
            ("Web Mercator (EPSG:3857)", "EPSG:3857"),
            ("Albers 等面积", None),
        ]:
            if crs_name.startswith("Web Mercator"):
                try:
                    transformer = pyproj.Transformer.from_crs("EPSG:3857", "EPSG:4326", always_xy=True)
                    x0, y0 = transformer.transform(x_min, y_min)
                    if -180 <= x0 <= 180 and -90 <= y0 <= 90:
                        src_crs = "EPSG:3857"
                        print(f"  使用 {crs_name}")
                        break
                except Exception:
                    continue
        else:
            print("  无法自动识别投影坐标系")
            return None

    try:
        transformer = pyproj.Transformer.from_crs(src_crs, "EPSG:4326", always_xy=True)
        lons, lats = transformer.transform(coords[:, 0], coords[:, 1])
        result = np.column_stack([lons, lats, coords[:, 2]])
        print(f"  转换成功! 范围经度:[{float(np.min(lons)):.4f}, {float(np.max(lons)):.4f}] 纬度:[{float(np.min(lats)):.4f}, {float(np.max(lats)):.4f}]")
        return result
    except Exception as e:
        print(f"  转换失败: {e}")
        return None


# ══════════════════════════════════════════════
#  3. 3D Tiles PNTS 构建
# ══════════════════════════════════════════════

_tile_counter = [0]
out_dir = None


def build_pnts_tile(ecef_positions, colors, rtc_center):
    """
    构建单个 PNTS 瓦片二进制数据。

    ecef_positions: ECEF 坐标矩阵 (N×3)
    colors:    RGB 颜色矩阵 (N×3) uint8
    rtc_center: RTC_CENTER 在 ECEF 中的坐标 [x, y, z]
    """
    n = len(ecef_positions)

    # 相对于 RTC_CENTER 的偏移量 (float32)
    rel = ecef_positions - np.array(rtc_center, dtype=np.float64)
    rel_positions_f32 = rel.astype(np.float32)

    # Feature Table JSON
    ft_json = {
        'POINTS_LENGTH': n,
        'RTC_CENTER': [float(v) for v in rtc_center],
        'POSITION': {'byteOffset': 0},
    }

    has_rgb = colors.shape[1] == 3
    rgb_byte_offset = n * 12  # POSITION 之后
    if has_rgb:
        ft_json['RGB'] = {'byteOffset': rgb_byte_offset}

    ft_json_str = json.dumps(ft_json, separators=(',', ':'))
    ft_json_bytes = ft_json_str.encode('utf-8')

    # 补齐到 8 字节
    while len(ft_json_bytes) % 8 != 0:
        ft_json_bytes += b' '

    # Feature Table Binary: POSITION + RGB
    ft_binary = rel_positions_f32.tobytes()
    if has_rgb:
        ft_binary += colors.tobytes()
    while len(ft_binary) % 8 != 0:
        ft_binary += b'\x00'

    # Batch Table (空)
    bt_json_bytes = b'{}'
    bt_binary = b''

    # Header
    byte_length = 28 + len(ft_json_bytes) + len(ft_binary) + len(bt_json_bytes) + len(bt_binary)

    header = struct.pack(
        '<4sIIIIII',
        b'pnts',
        1,
        byte_length,
        len(ft_json_bytes),
        len(ft_binary),
        len(bt_json_bytes),
        len(bt_binary),
    )

    return header + ft_json_bytes + ft_binary + bt_json_bytes + bt_binary


def build_tileset(root_tile, geometric_error):
    """构建 tileset.json"""
    tileset = {
        'asset': {
            'version': '1.0',
            'generator': 'pcd_to_3dtiles.py',
        },
        'geometricError': geometric_error,
        'root': root_tile,
    }
    return json.dumps(tileset, indent=2)


def build_tile(ecef_positions, colors, rtc_center, max_points_per_tile):
    """
    递归构建瓦片结构。

    ecef_positions: ECEF 坐标 (N×3)
    rtc_center: 该瓦片的 RTC_CENTER（ECEF）
    """
    global out_dir, _tile_counter
    n = len(ecef_positions)

    rel = ecef_positions - np.array(rtc_center, dtype=np.float64)
    half_x = float(np.max(np.abs(rel[:, 0]))) or 1.0
    half_y = float(np.max(np.abs(rel[:, 1]))) or 1.0
    half_z = float(np.max(np.abs(rel[:, 2]))) or 1.0

    diagonal = math.sqrt(4 * half_x ** 2 + 4 * half_y ** 2 + 4 * half_z ** 2)
    geometric_error = max(diagonal, 1.0)

    bounding_volume = {
        'box': [0, 0, 0, half_x, 0, 0, 0, half_y, 0, 0, 0, half_z],
    }

    if n <= max_points_per_tile:
        tile_name = f'tile_{_tile_counter[0]:04d}.pnts'
        _tile_counter[0] += 1
        tile_path = os.path.join(out_dir, tile_name)

        pnts_data = build_pnts_tile(ecef_positions, colors, rtc_center)
        with open(tile_path, 'wb') as f:
            f.write(pnts_data)

        print(f"  生成瓦片: {tile_name} ({n} 个点, {len(pnts_data)} 字节)")

        return {
            'boundingVolume': bounding_volume,
            'geometricError': geometric_error,
            'refine': 'ADD',
            'content': {'uri': tile_name},
        }
    else:
        children = []
        num_children = min(4, max(1, int(math.ceil(n / max_points_per_tile))))
        indices = np.array_split(np.arange(n), num_children)

        for idx_set in indices:
            child = build_tile(
                ecef_positions[idx_set],
                colors[idx_set],
                rtc_center,
                max_points_per_tile,
            )
            children.append(child)

        return {
            'boundingVolume': bounding_volume,
            'geometricError': geometric_error,
            'refine': 'ADD',
            'children': children,
        }


# ══════════════════════════════════════════════
#  4. 主流程
# ══════════════════════════════════════════════

def convert_pcd_to_3dtiles(input_pcd, output_dir, max_points_per_tile):
    """主转换函数"""
    global out_dir
    out_dir = output_dir

    print(f"\n{'=' * 60}")
    print(f"  PCD → 3D Tiles (PNTS)")
    print(f"  输入: {input_pcd}")
    print(f"  输出: {output_dir}")
    print(f"{'=' * 60}")

    os.makedirs(output_dir, exist_ok=True)

    # ── 加载 PCD ──
    coords, colors = load_pcd(input_pcd)
    if len(coords) == 0:
        print("错误: 未读取到任何点")
        sys.exit(1)

    # ── 坐标检测与转换 ──
    is_geo = detect_coordinate_system(coords)

    if is_geo:
        print("  正在将 WGS84 经纬度转换为 ECEF 地心地固坐标...")
        ecef_positions = convert_to_ecef(coords)
    else:
        print("  坐标非经纬度，尝试投影转换...")
        geo_coords = try_convert_projected(coords)
        if geo_coords is not None:
            print("  正在将 WGS84 经纬度转换为 ECEF...")
            ecef_positions = convert_to_ecef(geo_coords)
        else:
            print("\n  ╔══════════════════════════════════════════════════╗")
            print("  ║  需要安装 pyproj：pip install pyproj           ║")
            print("  ║  或用 CloudCompare 将坐标转为 WGS84 经纬度    ║")
            print("  ╚══════════════════════════════════════════════════╝")
            sys.exit(1)

    # ── 计算 RTC_CENTER ──
    rtc_center = [
        float(np.mean(ecef_positions[:, 0])),
        float(np.mean(ecef_positions[:, 1])),
        float(np.mean(ecef_positions[:, 2])),
    ]
    print(f"  RTC_CENTER (ECEF): [{rtc_center[0]:.2f}, {rtc_center[1]:.2f}, {rtc_center[2]:.2f}]")

    # ── 构建 3D Tiles ──
    print(f"  构建 3D Tiles (每瓦片最多 {max_points_per_tile} 点)...")
    root_tile = build_tile(ecef_positions, colors, rtc_center, max_points_per_tile)

    # 覆盖 root 的 boundingVolume 和 geometricError（以最终 RTC_CENTER 为准）
    rel = ecef_positions - np.array(rtc_center)
    half_x = float(np.max(np.abs(rel[:, 0]))) or 1.0
    half_y = float(np.max(np.abs(rel[:, 1]))) or 1.0
    half_z = float(np.max(np.abs(rel[:, 2]))) or 1.0
    diagonal = math.sqrt(4 * half_x ** 2 + 4 * half_y ** 2 + 4 * half_z ** 2)

    root_tile['boundingVolume'] = {
        'box': [0, 0, 0, half_x, 0, 0, 0, half_y, 0, 0, 0, half_z],
    }
    root_tile['geometricError'] = max(diagonal, 1.0)
    root_tile['refine'] = 'ADD'

    # ── 写出 tileset.json ──
    tileset_json = build_tileset(root_tile, max(diagonal, 1.0))
    tileset_path = os.path.join(output_dir, 'tileset.json')
    with open(tileset_path, 'w', encoding='utf-8') as f:
        f.write(tileset_json)

    print(f"\n  √ 生成完成!")
    print(f"    tileset.json: {os.path.abspath(tileset_path)}")
    print(f"    总点数: {len(ecef_positions)}")
    print(f"{'=' * 60}\n")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(
        description='将 PCD 点云文件转换为 Cesium 3D Tiles (PNTS) 格式'
    )
    parser.add_argument('input', help='输入的 .pcd 文件路径')
    parser.add_argument('-o', '--output', default=None,
                        help='输出目录 (默认: 与输入文件同名)')
    parser.add_argument('-m', '--max-points', type=int, default=50000,
                        help='每瓦片最大点数 (默认: 50000)')

    args = parser.parse_args()

    if not os.path.exists(args.input):
        print(f"错误: 文件不存在 - {args.input}")
        sys.exit(1)

    if not args.input.lower().endswith('.pcd'):
        print(f"错误: 仅支持 .pcd 文件")
        sys.exit(1)

    output_dir = args.output or (Path(args.input).stem + '_3dtiles')

    convert_pcd_to_3dtiles(args.input, output_dir, args.max_points)
