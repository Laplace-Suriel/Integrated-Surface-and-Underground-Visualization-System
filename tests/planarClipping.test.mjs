import test from 'node:test'
import assert from 'node:assert/strict'
import { Cartesian3, Matrix4, Plane, Transforms } from 'cesium'
import { createPlanarClipVolume, createPlanarClipCollection } from '../src/utils/planarClipping.js'

const square = [[-1, -1, 0], [1, -1, 0], [1, 1, 0], [-1, 1, 0]].map(p => new Cartesian3(...p))
const inside = (volume, point) => {
  const local = Cartesian3.subtract(point, volume.origin, new Cartesian3())
  return volume.planes.every(p => Cartesian3.dot(p.normal, local) + p.distance >= -1e-8)
}

test('perspective selection stays aligned with the drawn rectangle at different depths', () => {
  for (const points of [square, [...square].reverse()]) {
    const volume = createPlanarClipVolume(points, Cartesian3.UNIT_Z, new Cartesian3(0, 0, 10))
    assert.equal(inside(volume, new Cartesian3(0, 0, -3)), true)
    assert.equal(inside(volume, new Cartesian3(1.4, 0, -5)), true)
    assert.equal(inside(volume, new Cartesian3(1.6, 0, -5)), false)
    assert.equal(inside(volume, new Cartesian3(0.6, 0, 5)), false)
    for (const p of volume.planes) {
      const eye = Cartesian3.subtract(new Cartesian3(0, 0, 10), volume.origin, new Cartesian3())
      assert.ok(Math.abs(Cartesian3.dot(p.normal, eye) + p.distance) < 1e-8)
    }
  }
})

test('orthographic planes, transformed ENU tilesets and inside/outside modes agree', () => {
  const frame = Transforms.eastNorthUpToFixedFrame(Cartesian3.fromDegrees(116.397, 39.908, 50))
  const world = p => Matrix4.multiplyByPoint(frame, p, new Cartesian3())
  const normal = Matrix4.multiplyByPointAsVector(frame, Cartesian3.UNIT_Z, new Cartesian3())
  const volume = createPlanarClipVolume(square.map(world), normal)
  for (const keepInside of [true, false]) {
    const collection = createPlanarClipCollection(volume, frame, keepInside)
    const toWorld = Matrix4.multiply(frame, collection.modelMatrix, new Matrix4())
    const planes = Array.from({ length: collection.length }, (_, i) =>
      Plane.transform(collection.get(i), toWorld, new Plane(Cartesian3.UNIT_X, 0)))
    for (const [point, expectedInside] of [[new Cartesian3(0, 0, 4), true], [new Cartesian3(2, 0, -4), false]]) {
      const negative = planes.map(p => Plane.getPointDistance(p, world(point)) < 0)
      const clipped = collection.unionClippingRegions ? negative.some(Boolean) : negative.every(Boolean)
      assert.equal(clipped, keepInside ? !expectedInside : expectedInside)
    }
    collection.destroy()
  }
})

test('invalid polygons do not silently produce a different clipping region', () => {
  for (const points of [
    [square[0], square[2], square[1], square[3]],
    [square[0], square[1], new Cartesian3(0, -0.5, 0), square[2], square[3]],
    [square[0], square[0], square[2]],
    [square[0], square[1], new Cartesian3(0, 0, 1)],
    [new Cartesian3(), new Cartesian3(1, 0, 0), new Cartesian3(2, 0, 0)]
  ]) assert.throws(() => createPlanarClipVolume(points, Cartesian3.UNIT_Z))
})

test('mode switches and re-enabling preserve the tileset-owned clipping resources', () => {
  const volume = createPlanarClipVolume(square, Cartesian3.UNIT_Z)
  const collection = createPlanarClipCollection(volume, Matrix4.IDENTITY, false)
  for (const keepInside of [true, false, true]) {
    collection.enabled = false
    const updated = createPlanarClipCollection(volume, Matrix4.IDENTITY, keepInside, collection)
    assert.equal(updated, collection)
    assert.equal(updated.isDestroyed(), false)
    assert.equal(updated.enabled, true)
    assert.equal(updated.unionClippingRegions, keepInside)
    assert.equal(updated.length, 4)
    const expected = volume.planes[0].normal
    assert.equal(updated.get(0).normal.x, expected.x * (keepInside ? 1 : -1))
    assert.equal(updated.get(0).normal.y, expected.y * (keepInside ? 1 : -1))
  }
  const triangle = createPlanarClipVolume(square.slice(0, 3), Cartesian3.UNIT_Z)
  assert.equal(createPlanarClipCollection(triangle, Matrix4.IDENTITY, true, collection), collection)
  assert.equal(collection.length, 3)
  collection.destroy()
})
