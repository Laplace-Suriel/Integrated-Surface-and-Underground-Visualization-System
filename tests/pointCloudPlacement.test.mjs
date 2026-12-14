import test from 'node:test'
import assert from 'node:assert/strict'
import { Cartesian3, Matrix4, Transforms } from 'cesium'
import { sourceCenterMeters, pointCloudModelMatrix, georeferencedPointCloudMatrix } from '../src/utils/pointCloudPlacement.js'

const enu = Transforms.eastNorthUpToFixedFrame(Cartesian3.fromDegrees(116.397, 39.908, 50))
const centers = [[609300, 3615150, 1390], [609420, 3615140, 1398]]
const extras = (index, mode = 'centered_local') => ({
  coordinateMode: mode, sourceCenter: centers[index], sourceUnit: 'm'
})

test('declared CRS placement restores centered/source tiles and registration without Beijing recentering', () => {
  const world = Transforms.eastNorthUpToFixedFrame(Cartesian3.fromDegrees(110, 32, 1390))
  const location = { status: 'located', source_to_world: Array.from({ length: 16 }, (_, i) => world[i]) }
  const point = new Cartesian3(609365, 3615145, 1395)
  const expected = Matrix4.multiplyByPoint(world, point, new Cartesian3())
  for (const mode of ['centered_local', 'source_cartesian']) {
    const model = georeferencedPointCloudMatrix(location, extras(0, mode))
    const source = mode === 'source_cartesian' ? point : Cartesian3.subtract(point, Cartesian3.fromArray(centers[0]), new Cartesian3())
    assert.ok(Cartesian3.distance(Matrix4.multiplyByPoint(model, source, new Cartesian3()), expected) < 1e-6)
  }
  assert.throws(() => georeferencedPointCloudMatrix({ status: 'unlocated' }, extras(0)), /定位/)
})

test('legacy and new tiles share source placement, independent of load order and units', () => {
  const point = new Cartesian3(609365, 3615145, 1395)
  for (const first of [0, 1]) {
    const reference = sourceCenterMeters(extras(first))
    const expected = Matrix4.multiplyByPoint(enu, Cartesian3.subtract(point, reference, new Cartesian3()), new Cartesian3())
    for (const mode of ['centered_local', 'source_cartesian']) {
      for (const index of [0, 1]) {
        for (const unit of ['m', 'mm']) {
          const metadata = { ...extras(index, mode), sourceUnit: unit,
            sourceCenter: centers[index].map(x => x * (unit === 'mm' ? 1000 : 1)) }
          const matrix = pointCloudModelMatrix(enu, reference, metadata)
          const rootMatrix = mode === 'source_cartesian'
            ? Matrix4.fromTranslation(Cartesian3.fromArray(centers[index])) : Matrix4.IDENTITY
          const local = Cartesian3.subtract(point, Cartesian3.fromArray(centers[index]), new Cartesian3())
          const actual = Matrix4.multiplyByPoint(Matrix4.multiply(matrix, rootMatrix, new Matrix4()), local, new Cartesian3())
          assert.ok(Cartesian3.distance(actual, expected) < 1e-7)
        }
      }
    }
  }
})

test('datasets preserve source horizontal distance and height difference', () => {
  const reference = sourceCenterMeters(extras(0))
  const displayed = centers.map((_, i) => Matrix4.multiplyByPoint(
    pointCloudModelMatrix(enu, reference, extras(i)), Cartesian3.ZERO, new Cartesian3()))
  assert.ok(Math.abs(Cartesian3.distance(...displayed) - Math.hypot(120, -10, 8)) < 1e-7)
  const local = displayed.map(p => Matrix4.multiplyByPoint(Matrix4.inverseTransformation(enu, new Matrix4()), p, new Cartesian3()))
  assert.ok(Math.abs(local[1].z - local[0].z - 8) < 1e-7)
})

test('legacy metadata can fall back to saved analysis, missing source location is rejected', () => {
  const analysis = { centroid: { x: 609300, y: 3615150, z: 1390 }, coordinate_unit: 'm' }
  assert.deepEqual(sourceCenterMeters(null, analysis), Cartesian3.fromArray(centers[0]))
  assert.throws(() => sourceCenterMeters(null, null), /源坐标/)
})

test('registration maps source coordinates through legacy/new tile centering exactly once', () => {
  const reference = sourceCenterMeters(extras(0))
  const point = new Cartesian3(609365, 3615145, 1395)
  const matrix = [[0,-1,0,4224500], [1,0,0,3005900], [0,0,1,2], [0,0,0,1]]
  const transformed = Matrix4.multiplyByPoint(Matrix4.fromRowMajorArray(matrix.flat()), point, new Cartesian3())
  const expected = Matrix4.multiplyByPoint(enu, Cartesian3.subtract(transformed, reference, new Cartesian3()), new Cartesian3())
  for (const mode of ['centered_local','source_cartesian']) {
    const model = pointCloudModelMatrix(enu, reference, extras(1,mode), null, matrix)
    const root = mode === 'source_cartesian' ? Matrix4.fromTranslation(Cartesian3.fromArray(centers[1])) : Matrix4.IDENTITY
    const local = Cartesian3.subtract(point, Cartesian3.fromArray(centers[1]), new Cartesian3())
    const actual = Matrix4.multiplyByPoint(Matrix4.multiply(model,root,new Matrix4()), local, new Cartesian3())
    assert.ok(Cartesian3.distance(actual,expected) < 1e-7)
  }
})
