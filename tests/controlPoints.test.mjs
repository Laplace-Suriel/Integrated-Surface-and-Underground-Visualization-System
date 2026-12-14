import test from 'node:test'
import assert from 'node:assert/strict'
import { Cartesian3, Matrix4, Transforms } from 'cesium'
import { suggestControlColumns, extractControlPoints, parseCoordinate, controlPointSourceFrame, controlPointPositions } from '../src/utils/controlPoints.js'
import { pointCloudModelMatrix } from '../src/utils/pointCloudPlacement.js'

test('survey headers detect reordered named coordinates after title rows and preserve point names', () => {
  const rows = [['导线坐标表'], ['序号', '高程（m）', 'Y坐标', '点号', 'X(m)'], [1, -12.5, 3400000.2, '001', 500000.1]]
  const mapping = suggestControlColumns(rows)
  assert.deepEqual(mapping, { name: 3, x: 4, y: 2, z: 1, startRow: 3 })
  assert.deepEqual(extractControlPoints(rows, mapping).points[0], { name: '001', x: 500000.1, y: 3400000.2, z: -12.5, row: 3 })
  const xyz = [[1, 2, 3], [4, 5, 6]]
  assert.equal(extractControlPoints(xyz, suggestControlColumns(xyz)).points[0].name, 'K1')
  const numericNames = [['001', 10, 20, 30]]
  assert.equal(extractControlPoints(numericNames, suggestControlColumns(numericNames)).points[0].name, '001')
  const invalidFirst = [['K0', 'bad', 2, 3], ['K1', 1, 2, 3]]
  assert.deepEqual(extractControlPoints(invalidFirst, suggestControlColumns(invalidFirst)).invalid, [1])
})

test('invalid coordinates are reported by row, duplicates preserved and ambiguous mappings rejected', () => {
  const rows = [['点名', 'X', 'Y', 'Z'], ['A', '1,234.5', '2e3', '-.5'], ['B', '', 2, 3], ['C', '2m', 3, 4], ['A', 3, 4, 5]]
  const result = extractControlPoints(rows, suggestControlColumns(rows))
  assert.equal(result.points.length, 2)
  assert.deepEqual(result.invalid, [3, 4])
  assert.deepEqual(result.duplicates, ['A'])
  assert.equal(result.points[0].x, 1234.5)
  assert.equal(result.points[0].y, 2000)
  for (const value of ['', null, Infinity, 'NaN', '0x10', '1,2', '=1+2']) assert.equal(parseCoordinate(value), null)
  assert.throws(() => extractControlPoints(rows, { name: 0, x: 1, y: 1, z: 3, startRow: 2 }), /不同/)
  assert.throws(() => extractControlPoints(rows, { name: 0, x: 1, y: 2, z: 3, startRow: 99 }), /范围/)
})

test('control points align with both centered legacy and source tiles, in millimetres and after registration', () => {
  const enu = Transforms.eastNorthUpToFixedFrame(Cartesian3.fromDegrees(116.397, 39.908, 50))
  const reference = new Cartesian3(500000, 3400000, 120)
  const point = { x: 500002000, y: 3400003000, z: 125000 }
  const expected = Matrix4.multiplyByPoint(enu, new Cartesian3(2, 3, 5), new Cartesian3())
  for (const coordinateMode of ['centered', 'source_cartesian']) {
    const extras = { coordinateMode, sourceCenter: [500000000, 3400000000, 120000], sourceUnit: 'mm' }
    const primitive = { extras, modelMatrix: pointCloudModelMatrix(enu, reference, extras) }
    const frame = controlPointSourceFrame(primitive)
    const actual = controlPointPositions([point], { unit: 'mm' }, frame)[0]
    assert.ok(Cartesian3.distance(actual, expected) < 1e-6)
    const registration = [[1, 0, 0, 7], [0, 1, 0, -2], [0, 0, 1, 1], [0, 0, 0, 1]]
    primitive.modelMatrix = pointCloudModelMatrix(enu, reference, extras, null, registration)
    const registered = controlPointPositions([point], { unit: 'mm' }, controlPointSourceFrame(primitive))[0]
    const registeredExpected = Matrix4.multiplyByPoint(enu, new Cartesian3(9, 1, 6), new Cartesian3())
    assert.ok(Cartesian3.distance(registered, registeredExpected) < 1e-6)
  }
  const table = [['A01', 3614865.4255, 609607.83, 1306.8165]]
  const mapping = suggestControlColumns(table)
  assert.equal(extractControlPoints(table, mapping).points[0].x, 3614865.4255)
  const normalized = extractControlPoints(table, { ...mapping, x: mapping.y, y: mapping.x }).points
  assert.equal(normalized[0].x, 609607.83)
  assert.equal(normalized[0].y, 3614865.4255)
  assert.deepEqual(controlPointPositions(normalized, { unit: 'm' }, Matrix4.IDENTITY)[0], new Cartesian3(609607.83, 3614865.4255, 1306.8165))
})

test('georeferenced ENU points retain anchor, no recentering', () => {
  const frame = Transforms.eastNorthUpToFixedFrame(Cartesian3.fromDegrees(116, 40, 70))
  assert.ok(Matrix4.equals(controlPointSourceFrame({ extras: { coordinateMode: 'georeferenced_enu' }, modelMatrix: frame }), frame))
})
