"""Deterministic synthetic boundary clouds with independently known volumes.

Run: python -m backend.examples.generate_goaf
"""
import json
from pathlib import Path
import numpy as np


def boundary_cloud(kind='l_shape', spacing=.5):
    x, y = np.meshgrid(np.arange(0, 20 + spacing/2, spacing),
                       np.arange(0, 12 + spacing/2, spacing), indexing='ij')
    mask = np.ones(x.shape, dtype=bool) if kind == 'box' else (x <= 10) | (y <= 6)
    x, y = x[mask], y[mask]
    floor = .05*x + .1*y
    # Linear roof/floor yields an exact analytical reference under integration.
    thickness = np.full_like(x, 4.) if kind == 'box' else 3 + .1*x + .05*y
    points = [np.column_stack((x,y,floor)), np.column_stack((x,y,floor+thickness))]
    # Add vertical wall samples along the actual polygon boundary.
    wall = (x == 0) | (y == 0) | (x == 20) | (y == 12)
    if kind != 'box':
        wall |= ((x == 10) & (y >= 6)) | ((y == 6) & (x >= 10))
    for t in np.arange(.125, 1, .125):
        points.append(np.column_stack((x[wall],y[wall],floor[wall]+t*thickness[wall])))
    return np.unique(np.concatenate(points), axis=0) + [500000., 4000000., 1000.]


def generate(directory: Path):
    directory.mkdir(parents=True, exist_ok=True)
    records = []
    for kind, area, volume in [('box', 240., 960.), ('l_shape', 180., 735.)]:
        points = boundary_cloud(kind)
        name = f'goaf_{kind}.xyz'
        np.savetxt(directory / name, points, fmt='%.6f', header='Synthetic goaf boundary; unit=m; spacing=0.5m')
        records.append({'filename':name, 'coordinate_unit':'m', 'point_count':len(points),
                        'grid_size_m':.5, 'expected_area_m2':area, 'expected_volume_m3':volume})
    manifest = {'description':'合成采空区边界点云；不代表实测数据',
                'formula':'L 形：20×12 矩形去掉 (10,20]×(6,12]；底板 z=0.05x+0.1y，净高 h=3+0.1x+0.05y；积分 h dA=735 m³。箱体：20×12×4=960 m³。',
                'datasets':records}
    (directory / 'goaf_manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    return manifest


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true', help='Calculate generated clouds and save the error report')
    args = parser.parse_args()
    directory = Path(__file__).parent
    manifest = generate(directory)
    if args.verify:
        from backend.goaf_volume import GoafVolumeRequest, calculate_goaf_volume
        results = []
        for item in manifest['datasets']:
            computed = calculate_goaf_volume(directory / item['filename'], 'm',
                                            GoafVolumeRequest(asset_id=1, grid_size_m=item['grid_size_m']))
            error = abs(computed['volume_m3'] - item['expected_volume_m3'])
            results.append({**item, 'computed_volume_m3':computed['volume_m3'],
                            'computed_area_m2':computed['footprint_area_m2'],
                            'absolute_error_m3':error, 'relative_error_percent':error / item['expected_volume_m3'] * 100,
                            'passed':error < 1e-6, 'method':computed['method']})
        report = {'tolerance_m3':1e-6, 'passed':all(item['passed'] for item in results),
                  'note':'Exactness applies to these noiseless, grid-aligned linear synthetic surfaces, not real survey accuracy.',
                  'results':results}
        (directory / 'goaf_validation.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
        print(json.dumps(report, ensure_ascii=True, indent=2))
        if not report['passed']:
            raise SystemExit(1)
    else:
        print(json.dumps(manifest, ensure_ascii=True, indent=2))
