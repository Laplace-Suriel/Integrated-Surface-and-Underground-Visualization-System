import { BoundingSphere, Cartesian3, Matrix3, Matrix4, Quaternion, Transforms } from 'cesium'

// Resolve from live, visible bounds so hiding/deleting a layer or applying a
// registration cannot leave the camera orbiting an obsolete location.
export function resolveOrbitSphere(layers, target, cameraPosition) {
  const visible = layers.filter(layer => layer.visible && layer.sphere)
  if (!visible.length) return null
  if (target.all) return BoundingSphere.fromBoundingSpheres(visible.map(layer => layer.sphere))
  const selected = visible.find(layer => layer.id === target.layerId)
  if (selected) return selected.sphere
  return visible.reduce((nearest, layer) =>
    Cartesian3.distanceSquared(cameraPosition, layer.sphere.center) <
    Cartesian3.distanceSquared(cameraPosition, nearest.sphere.center) ? layer : nearest
  ).sphere
}

const scratch = {
  offset: new Cartesian3(), up: new Cartesian3(), direction: new Cartesian3(),
  right: new Cartesian3(), newPosition: new Cartesian3(), yawAxis: new Cartesian3(),
  pitchAxis: new Cartesian3(), enu: new Matrix4(), quaternion: new Quaternion(), matrix: new Matrix3()
}

function rotate(vector, axis, angle) {
  Quaternion.fromAxisAngle(axis, angle, scratch.quaternion)
  Matrix3.fromQuaternion(scratch.quaternion, scratch.matrix)
  Matrix3.multiplyByVector(scratch.matrix, vector, vector)
}

function updateFrame() {
  Cartesian3.negate(scratch.offset, scratch.direction)
  Cartesian3.normalize(scratch.direction, scratch.direction)
  Cartesian3.cross(scratch.direction, scratch.up, scratch.right)
  if (Cartesian3.magnitudeSquared(scratch.right) < 1e-12) {
    Cartesian3.cross(scratch.direction, Cartesian3.UNIT_Z, scratch.right)
    if (Cartesian3.magnitudeSquared(scratch.right) < 1e-12) {
      Cartesian3.cross(scratch.direction, Cartesian3.UNIT_X, scratch.right)
    }
  }
  Cartesian3.normalize(scratch.right, scratch.right)
  Cartesian3.cross(scratch.right, scratch.direction, scratch.up)
  Cartesian3.normalize(scratch.up, scratch.up)
}

// Free orbit without HPR pitch clamps. Keep the target and camera frame in ECEF.
export function orbitCameraAroundCenter(camera, center, headingDelta, pitchDelta) {
  Cartesian3.subtract(camera.positionWC, center, scratch.offset)
  if (Cartesian3.magnitude(scratch.offset) < 1e-6) return
  Cartesian3.clone(camera.upWC, scratch.up)
  updateFrame()
  Transforms.eastNorthUpToFixedFrame(center, undefined, scratch.enu)
  Matrix4.multiplyByPointAsVector(scratch.enu, Cartesian3.UNIT_Z, scratch.yawAxis)
  Cartesian3.normalize(scratch.yawAxis, scratch.yawAxis)
  rotate(scratch.offset, scratch.yawAxis, -headingDelta)
  rotate(scratch.up, scratch.yawAxis, -headingDelta)
  updateFrame()
  Cartesian3.clone(scratch.right, scratch.pitchAxis)
  rotate(scratch.offset, scratch.pitchAxis, -pitchDelta)
  rotate(scratch.up, scratch.pitchAxis, -pitchDelta)
  updateFrame()
  Cartesian3.add(center, scratch.offset, scratch.newPosition)
  camera.lookAtTransform(Matrix4.IDENTITY)
  Cartesian3.clone(scratch.newPosition, camera.position)
  Cartesian3.clone(scratch.direction, camera.direction)
  Cartesian3.clone(scratch.up, camera.up)
  Cartesian3.clone(scratch.right, camera.right)
}
