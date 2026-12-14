import test from 'node:test'
import assert from 'node:assert/strict'
import { Camera, Cartesian3, GeographicProjection, HeadingPitchRange, Matrix4, Transforms } from 'cesium'
import { readBrowseAngles, setBrowseAngles, moveBrowseCamera } from '../src/utils/freeBrowse.js'

const frame = Transforms.eastNorthUpToFixedFrame(Cartesian3.fromDegrees(116.397, 39.908, 50))
const worldUp = Matrix4.multiplyByPointAsVector(frame, Cartesian3.UNIT_Z, new Cartesian3())
function cameraAtData() {
  const camera = new Camera({ drawingBufferWidth: 1280, drawingBufferHeight: 720, mapProjection: new GeographicProjection() })
  camera.lookAtTransform(frame, new HeadingPitchRange(0.7, -0.4, 100))
  camera.lookAtTransform(Matrix4.IDENTITY)
  return camera
}

test('entering free browse removes roll, preserves position and uses the data XY plane', () => {
  const camera = cameraAtData()
  camera.twistRight(0.8)
  const position = Cartesian3.clone(camera.positionWC)
  const direction = Cartesian3.clone(camera.directionWC)
  setBrowseAngles(camera, frame, readBrowseAngles(camera, frame))
  assert.ok(Cartesian3.equalsEpsilon(position, camera.positionWC, 1e-9))
  assert.ok(Cartesian3.equalsEpsilon(direction, camera.directionWC, 1e-12))
  assert.ok(Math.abs(Cartesian3.dot(camera.rightWC, worldUp)) < 1e-12)
  assert.ok(Cartesian3.dot(camera.upWC, worldUp) > 0)
})

test('continuous mouse yaw/pitch cannot roll or flip, including near vertical views', () => {
  const camera = cameraAtData()
  const angles = readBrowseAngles(camera, frame)
  for (let i = 0; i < 2000; i++) {
    angles.yaw += 0.16
    angles.pitch += i % 400 < 200 ? 0.08 : -0.08
    setBrowseAngles(camera, frame, angles)
    assert.ok(Math.abs(angles.pitch) < Math.PI / 2)
    assert.ok(Math.abs(Cartesian3.dot(camera.rightWC, worldUp)) < 1e-12)
    assert.ok(Cartesian3.dot(camera.upWC, worldUp) > 0)
    assert.ok(Math.abs(Cartesian3.dot(camera.directionWC, camera.upWC)) < 1e-12)
  }
})

test('W/S follows view, A/D stays horizontal, Q/E elevates, opposite keys cancel', () => {
  const camera = cameraAtData()
  setBrowseAngles(camera, frame, { yaw: 0.7, pitch: 0.6 })
  for (const [code, axis, sign] of [['KeyW', camera.directionWC, 1], ['KeyS', camera.directionWC, -1],
    ['KeyD', camera.rightWC, 1], ['KeyA', camera.rightWC, -1], ['KeyE', worldUp, 1], ['KeyQ', worldUp, -1]]) {
    const before = Cartesian3.clone(camera.positionWC)
    moveBrowseCamera(camera, frame, new Set([code]), 10, 0.05)
    const delta = Cartesian3.subtract(camera.positionWC, before, new Cartesian3())
    assert.ok(Math.abs(Cartesian3.magnitude(delta) - 0.5) < 1e-8)
    assert.ok(Cartesian3.dot(Cartesian3.normalize(delta, delta), axis) * sign > 1 - 1e-8)
  }
  assert.equal(moveBrowseCamera(camera, frame, new Set(['KeyW', 'KeyS', 'KeyA', 'KeyD']), 10, 0.05), false)
})

test('diagonal motion is normalized, Shift accelerates and stalled frames cannot jump', () => {
  const camera = cameraAtData()
  setBrowseAngles(camera, frame, { yaw: 0.7, pitch: -0.4 })
  for (const [keys, elapsed, expected] of [[['KeyW', 'KeyD'], 0.05, 0.5], [['KeyW', 'ShiftLeft'], 0.05, 1.5], [['KeyW'], 60, 0.5]]) {
    const before = Cartesian3.clone(camera.positionWC)
    moveBrowseCamera(camera, frame, new Set(keys), 10, elapsed)
    assert.ok(Math.abs(Cartesian3.distance(before, camera.positionWC) - expected) < 1e-8)
  }
  assert.equal(moveBrowseCamera(camera, frame, new Set(['KeyW']), 10, NaN), false)
})
