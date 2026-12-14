"""Reproducible georeferenced surface and underground PNTS examples."""
import argparse
import json
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
import numpy as np

from backend.tiling import write_pnts

ANCHOR = {'longitude': 116.397, 'latitude': 39.908, 'height': 50.0}


def ground_height(x, y):
    return 3 * np.sin(x / 80) * np.cos(y / 70) + .015 * x


def generate_examples(output: Path):
    output.mkdir(parents=True, exist_ok=True)
    # Building shell and roof, entirely above the synthetic DEM.
    facade = []
    for z in np.arange(2, 32.01, .5):
        for x in np.arange(-35, 5.01, .5):
            for y in [-20, 10]: facade.append([x, y, ground_height(x, y) + z])
        for y in np.arange(-20, 10.01, .5):
            for x in [-35, 5]: facade.append([x, y, ground_height(x, y) + z])
    for x in np.arange(-35, 5.01, .5):
        for y in np.arange(-20, 10.01, .5): facade.append([x, y, ground_height(x, y) + 32])
    # Curved tube, 25 m below the same DEM, with a vertical access shaft.
    tunnel = []
    for x in np.arange(-90, 90.01, .5):
        cy = 28 + 18 * np.sin(x / 65)
        for angle in np.linspace(0, 2*np.pi, 72, endpoint=False):
            y = cy + 4 * np.cos(angle)
            tunnel.append([x, y, ground_height(x, cy) - 25 + 4*np.sin(angle)])
    for z in np.arange(-25, 4.01, .5):
        for angle in np.linspace(0, 2*np.pi, 48, endpoint=False):
            tunnel.append([2*np.cos(angle), 28+2*np.sin(angle), ground_height(0,28)+z])
    datasets = []
    for identifier, name, points, role in [('surface', '示例 · 地上建筑', facade, 'surface'),
                                          ('underground', '示例 · 地下弯曲隧道与竖井', tunnel, 'underground')]:
        points = np.asarray(points)
        folder = output / identifier
        folder.mkdir(exist_ok=True)
        np.savetxt(folder / 'source.xyz', points, fmt='%.5f', header='Synthetic ENU metres. See manifest.json for WGS84 anchor.')
        minimum, maximum = points.min(0), points.max(0)
        center, half = (minimum+maximum)/2, np.maximum((maximum-minimum)/2, .001)
        write_pnts(folder/'cloud.pnts', points, float(minimum[2]), float(maximum[2]))
        document = {'asset': {'version': '1.0'}, 'geometricError': float(np.linalg.norm(half) * 2),
                    'root': {'boundingVolume': {'box': [*center.tolist(), half[0],0,0,0,half[1],0,0,0,half[2]]},
                             'geometricError': 0, 'content': {'uri': 'cloud.pnts'}},
                    'extras': {'coordinateMode': 'georeferenced_enu', 'anchor': ANCHOR,
                               'validPointCount': len(points), 'colorMode': 'height_gradient', 'role': role}}
        (folder/'tileset.json').write_text(json.dumps(document, allow_nan=False), encoding='utf-8')
        relative = points[:,2] - ground_height(points[:,0], points[:,1])
        datasets.append({'id': identifier, 'name': name, 'kind': 'point_cloud', 'point_count': len(points),
                         'tileset_url': f'/api/scene-examples/{identifier}/tileset.json',
                         'source_url': f'/api/scene-examples/{identifier}/source.xyz',
                         'relative_height_m': {'min': float(relative.min()), 'max': float(relative.max())},
                         'z_range_m': {'min': float(minimum[2]), 'max': float(maximum[2])}})
    combined = np.concatenate((np.asarray(facade), np.asarray(tunnel)))
    result = {'synthetic': True, 'anchor': ANCHOR, 'terrain': 'synthetic_dem', 'datasets': datasets,
              'analysis': {'point_count': len(combined), 'valid_point_count': len(combined), 'coordinate_unit': 'm',
                           'centroid': dict(zip('xyz', combined.mean(0).tolist())),
                           'dimensions_m': dict(zip('xyz', np.ptp(combined, axis=0).tolist())),
                           'principal_axis_span_m': float(np.ptp(combined[:,0])),
                           'bounds': {axis: {'min': float(combined[:,i].min()), 'max': float(combined[:,i].max())} for i,axis in enumerate('xyz')}},
              'projectionPoints': combined[::max(1, int(np.ceil(len(combined)/1600)))].tolist(),
              'description': '同一 WGS84/ENU 基准；地上建筑、地下约 25 m 弯曲隧道与联通竖井。合成数据，不代表真实地物。'}
    (output/'manifest.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    return result


def example_router(root: Path):
    router = APIRouter(prefix='/api/scene-examples', tags=['地上地下示例'])

    @router.post('')
    def generate():
        return generate_examples(root)

    @router.get('/{dataset}/{filename}')
    def file(dataset: str, filename: str):
        if dataset not in {'surface','underground'} or filename not in {'tileset.json','cloud.pnts','source.xyz'}:
            raise HTTPException(404, '示例文件不存在')
        path = root/dataset/filename
        if not path.is_file(): raise HTTPException(404, '请先生成地上地下示例')
        return FileResponse(path)

    return router


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, default=Path(__file__).parents[1]/'data'/'scene-examples')
    args = parser.parse_args()
    print(json.dumps(generate_examples(args.output), ensure_ascii=False, indent=2))
