import { Cartesian3, Matrix4 } from 'cesium'

const offset = new Cartesian3()
const position = new Cartesian3()

// Positive input zooms in. Use the current data target, never ellipsoid height
// or a background depth pick, and never step across the target's center.
export function zoomCameraToSphere(camera, sphere, amount) {
  if (!sphere || !Number.isFinite(amount) || amount === 0) return false
  Cartesian3.subtract(camera.positionWC, sphere.center, offset)
  const distance = Cartesian3.magnitude(offset)
  if (!Number.isFinite(distance) || distance < 1e-8) return false

  const radius = Math.max(sphere.radius, 0.01)
  const near = camera.frustum.near || 0.01
  const minimum = Math.max(radius * 0.01, near * 4, 0.01)
  const maximum = Math.max(minimum, Math.min(radius * 10000, 10000000))
  const step = Math.min(0.35, Math.max(-0.35, amount))
  const desired = distance * Math.exp(-step)
  // If a prior pan/flight is already outside these bounds, only block movement
  // farther outside; don't snap the camera to the limit.
  const next = step > 0
    ? Math.max(desired, Math.min(minimum, distance))
    : Math.min(desired, Math.max(maximum, distance))
  if (Math.abs(next - distance) < 1e-9) return false

  Cartesian3.multiplyByScalar(offset, next / distance, offset)
  Cartesian3.add(sphere.center, offset, position)
  camera.lookAtTransform(Matrix4.IDENTITY)
  Cartesian3.clone(position, camera.position)
  return true
}
