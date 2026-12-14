import test from 'node:test'
import assert from 'node:assert/strict'
import { BoundingSphere, Camera, Cartesian3, GeographicProjection, HeadingPitchRange, Matrix4, Transforms } from 'cesium'
import { zoomCameraToSphere } from '../src/utils/cameraZoom.js'
import { orbitCameraAroundCenter, resolveOrbitSphere } from '../src/utils/cameraOrbit.js'

const frame = Transforms.eastNorthUpToFixedFrame(Cartesian3.fromDegrees(116.397, 39.908, 50))
const world = (x, y, z) => Matrix4.multiplyByPoint(frame, new Cartesian3(x, y, z), new Cartesian3())
const distance = (camera, sphere) => Cartesian3.distance(camera.positionWC, sphere.center)
const createCamera = () => new Camera({ drawingBufferWidth: 1280, drawingBufferHeight: 720,
  mapProjection: new GeographicProjection(),
  screenSpaceCameraController: { minimumZoomDistance: 0.01, maximumZoomDistance: 10000000 } })
function focus(camera, sphere) {
  camera.frustum.near = 0.01
  camera.viewBoundingSphere(sphere, new HeadingPitchRange(0, -0.4, Math.max(sphere.radius * 5, 1)))
  camera.lookAtTransform(Matrix4.IDENTITY)
}
function assertVisibleCenter(camera, sphere) {
  const direction = Cartesian3.normalize(Cartesian3.subtract(sphere.center, camera.positionWC, new Cartesian3()), new Cartesian3())
  assert.ok(Cartesian3.dot(direction, camera.directionWC) > 1 - 1e-9, 'target remains in front of the camera')
}

test('wheel zoom scales with target distance for tiny, large, elevated and underground objects', () => {
  const camera = createCamera()
  for (const radius of [0.01, 2, 1000]) {
    for (const z of [-800, 0, 100000]) {
      const sphere = new BoundingSphere(world(100000, 200000, z), radius)
      focus(camera, sphere)
      const before = distance(camera, sphere)
      assert.equal(zoomCameraToSphere(camera, sphere, 120 * 0.0013), true)
      assert.ok(Math.abs(distance(camera, sphere) / before - Math.exp(-0.156)) < 1e-7)
      assertVisibleCenter(camera, sphere)
      zoomCameraToSphere(camera, sphere, -120 * 0.0013)
      assert.ok(Math.abs(distance(camera, sphere) - before) < 1e-7)
    }
  }
})

test('fast repeated wheel input cannot cross the center or explode the viewing distance', () => {
  const camera = createCamera()
  const sphere = new BoundingSphere(world(0, 0, -1000), 2)
  focus(camera, sphere)
  for (let i = 0; i < 200; i++) {
    const before = distance(camera, sphere)
    zoomCameraToSphere(camera, sphere, 100000)
    assert.ok(distance(camera, sphere) >= before * Math.exp(-0.35) - 1e-8)
    assertVisibleCenter(camera, sphere)
  }
  assert.ok(distance(camera, sphere) >= 0.04 - 1e-8)
  for (let i = 0; i < 200; i++) {
    zoomCameraToSphere(camera, sphere, -100000)
    assert.ok(distance(camera, sphere) <= 20000 + 1e-7)
    assertVisibleCenter(camera, sphere)
  }
})

test('zoom uses the same target as orbit after layer selection, hiding and reset', () => {
  const camera = createCamera()
  const layers = [0, 100000].map((x, i) => ({ id: String(i), visible: true, sphere: new BoundingSphere(world(x, 0, 0), 10) }))
  for (const target of [{ layerId: '0' }, { layerId: '1' }, { all: true }]) {
    const sphere = resolveOrbitSphere(layers, target, camera.positionWC)
    focus(camera, sphere)
    orbitCameraAroundCenter(camera, sphere.center, 1, 2)
    for (const amount of [0.156, -0.156, 0.2]) {
      zoomCameraToSphere(camera, sphere, amount)
      assertVisibleCenter(camera, sphere)
    }
  }
  layers[1].visible = false
  assert.equal(resolveOrbitSphere(layers, { layerId: '1' }, camera.positionWC), layers[0].sphere)
})

test('zoom preserves an off-center view and world orientation when the camera has a local transform', () => {
  const sphere = new BoundingSphere(world(50, 100, -300), 10)
  const camera = createCamera()
  camera.lookAtTransform(Transforms.eastNorthUpToFixedFrame(sphere.center), new HeadingPitchRange(0, -0.4, 100))
  camera.lookRight(0.05)
  const direction = Cartesian3.clone(camera.directionWC)
  const up = Cartesian3.clone(camera.upWC)
  const bearing = Cartesian3.normalize(Cartesian3.subtract(sphere.center, camera.positionWC, new Cartesian3()), new Cartesian3())
  const before = distance(camera, sphere)
  zoomCameraToSphere(camera, sphere, 0.2)
  assert.ok(Math.abs(distance(camera, sphere) - before * Math.exp(-0.2)) < 1e-7)
  assert.ok(Cartesian3.equalsEpsilon(direction, camera.directionWC, 1e-10))
  assert.ok(Cartesian3.equalsEpsilon(up, camera.upWC, 1e-10))
  const afterBearing = Cartesian3.normalize(Cartesian3.subtract(sphere.center, camera.positionWC, new Cartesian3()), new Cartesian3())
  assert.ok(Cartesian3.equalsEpsilon(bearing, afterBearing, 1e-9))
})

test('invalid input and empty scenes leave camera unchanged; limits do not snap existing views', () => {
  const camera = createCamera()
  const sphere = new BoundingSphere(world(0, 0, 0), 1)
  focus(camera, sphere)
  const before = Cartesian3.clone(camera.positionWC)
  for (const amount of [NaN, Infinity, 0]) assert.equal(zoomCameraToSphere(camera, sphere, amount), false)
  assert.equal(zoomCameraToSphere(camera, null, 0.2), false)
  assert.ok(Cartesian3.equals(before, camera.positionWC))
  camera.lookAtTransform(Transforms.eastNorthUpToFixedFrame(sphere.center), new HeadingPitchRange(0, -0.4, 0.02))
  const close = distance(camera, sphere)
  zoomCameraToSphere(camera, sphere, 0.2)
  assert.ok(Math.abs(distance(camera, sphere) - close) < 1e-8)
  zoomCameraToSphere(camera, sphere, -0.2)
  assert.ok(distance(camera, sphere) > close)
})
