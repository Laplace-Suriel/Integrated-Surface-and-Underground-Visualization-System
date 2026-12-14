import test from 'node:test'
import assert from 'node:assert/strict'
import { BoundingSphere, Camera, Cartesian3, GeographicProjection, HeadingPitchRange, Matrix4, Transforms } from 'cesium'
import { orbitCameraAroundCenter, resolveOrbitSphere } from '../src/utils/cameraOrbit.js'

const frame = Transforms.eastNorthUpToFixedFrame(Cartesian3.fromDegrees(116.397, 39.908, 50))
const world = (x, y, z) => Matrix4.multiplyByPoint(frame, new Cartesian3(x, y, z), new Cartesian3())
const layer = (id, x, radius = 10) => ({ id, visible: true, sphere: new BoundingSphere(world(x, 0, 0), radius) })
const createCamera = () => new Camera({
  drawingBufferWidth: 1280, drawingBufferHeight: 720,
  mapProjection: new GeographicProjection(),
  screenSpaceCameraController: { minimumZoomDistance: 0.01, maximumZoomDistance: 10000000 }
})
const focus = (camera, sphere) => {
  camera.viewBoundingSphere(sphere, new HeadingPitchRange(0, -Math.PI / 4, sphere.radius * 5))
  camera.lookAtTransform(Matrix4.IDENTITY)
}

function assertCentered(camera, sphere, distance) {
  const direction = Cartesian3.normalize(Cartesian3.subtract(sphere.center, camera.positionWC, new Cartesian3()), new Cartesian3())
  assert.ok(Cartesian3.dot(direction, camera.directionWC) > 1 - 1e-10, 'target stays in the center of the view')
  assert.ok(Math.abs(Cartesian3.distance(camera.positionWC, sphere.center) - distance) < 1e-5, 'orbit distance stays constant')
  for (const vector of [camera.directionWC, camera.upWC, camera.rightWC]) {
    assert.ok(Math.abs(Cartesian3.magnitude(vector) - 1) < 1e-10)
  }
  assert.ok(Math.abs(Cartesian3.dot(camera.directionWC, camera.upWC)) < 1e-10)
}

test('switching between distant layers or focusing a layer orbits the current object', () => {
  const layers = [layer('first', 0), layer('second', 100000, 2)]
  const camera = createCamera()
  for (const layerId of ['second', 'first', 'second']) {
    const sphere = resolveOrbitSphere(layers, { layerId }, camera.positionWC)
    assert.equal(sphere, layers.find(item => item.id === layerId).sphere)
    focus(camera, sphere)
    const distance = Cartesian3.distance(camera.positionWC, sphere.center)
    for (let i = 0; i < 240; i++) {
      orbitCameraAroundCenter(camera, sphere.center, 0.08, 0.045)
      assertCentered(camera, sphere, distance)
    }
  }
})

test('reset orbits all visible layers and selecting the same layer again restores its center', () => {
  const layers = [layer('first', 0), layer('second', 100000), { ...layer('hidden', -1000000), visible: false }]
  const camera = createCamera()
  const sphere = resolveOrbitSphere(layers, { all: true }, camera.positionWC)
  for (const item of layers.slice(0, 2)) {
    assert.ok(Cartesian3.distance(item.sphere.center, sphere.center) + item.sphere.radius <= sphere.radius + 1e-8)
  }
  focus(camera, sphere)
  const distance = Cartesian3.distance(camera.positionWC, sphere.center)
  orbitCameraAroundCenter(camera, sphere.center, 0.4, 0.3)
  assertCentered(camera, sphere, distance)
  assert.equal(resolveOrbitSphere(layers, { layerId: 'second', all: false }, camera.positionWC), layers[1].sphere)
})

test('hidden and deleted targets fall back to the nearest visible data, empty scenes have no orbit', () => {
  const first = layer('first', 0)
  const second = { ...layer('second', 100000), visible: false }
  const third = layer('third', 200000)
  const position = world(200000, 0, 100)
  assert.equal(resolveOrbitSphere([first, second, third], { layerId: 'second' }, position), third.sphere)
  assert.equal(resolveOrbitSphere([first, third], { layerId: 'second' }, position), third.sphere)
  assert.equal(resolveOrbitSphere([second], { all: true }, position), null)
  assert.equal(resolveOrbitSphere([], {}, position), null)
})

test('registration updates use current bounds and underground flips keep the camera frame valid', () => {
  const layers = [layer('moving', 0)]
  layers[0].sphere = new BoundingSphere(world(300, 100, -800), 5)
  const camera = createCamera()
  const sphere = resolveOrbitSphere(layers, { layerId: 'moving' }, camera.positionWC)
  assert.equal(sphere, layers[0].sphere)
  focus(camera, sphere)
  const distance = Cartesian3.distance(camera.positionWC, sphere.center)
  for (let i = 0; i < 720; i++) {
    orbitCameraAroundCenter(camera, sphere.center, 0.03, 0.06)
    assertCentered(camera, sphere, distance)
  }
})

test('orbit handles a camera in a local reference frame without mixing coordinate spaces', () => {
  const sphere = layer('local', 400).sphere
  const camera = createCamera()
  camera.lookAtTransform(Transforms.eastNorthUpToFixedFrame(sphere.center), new HeadingPitchRange(0, -0.4, 100))
  const distance = Cartesian3.distance(camera.positionWC, sphere.center)
  orbitCameraAroundCenter(camera, sphere.center, 0.3, 0.2)
  assertCentered(camera, sphere, distance)
  assert.ok(Matrix4.equals(camera.transform, Matrix4.IDENTITY))
})
