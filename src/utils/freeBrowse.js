import { Cartesian3, Matrix3, Matrix4 } from 'cesium'

const PITCH_LIMIT = Math.PI / 2 - 0.01
const LOOK_SENSITIVITY = 0.0015 // radians per mouse pixel; application-only setting
const clampPitch = pitch => Math.max(-PITCH_LIMIT, Math.min(PITCH_LIMIT, pitch))

export function readBrowseAngles(camera, frame) {
  const rotation = Matrix4.getMatrix3(frame, new Matrix3())
  const local = Matrix3.multiplyByVector(Matrix3.transpose(rotation, new Matrix3()), camera.directionWC, new Cartesian3())
  return { yaw: Math.atan2(local.x, local.y), pitch: clampPitch(Math.asin(Math.max(-1, Math.min(1, local.z)))) }
}

// Use the fixed data ENU frame, not Earth up at the moving camera position.
// The camera's right vector stays in the data XY plane, including near zenith.
export function setBrowseAngles(camera, frame, angles) {
  angles.pitch = clampPitch(angles.pitch)
  angles.yaw = Math.atan2(Math.sin(angles.yaw), Math.cos(angles.yaw))
  const { yaw, pitch } = angles
  const rotation = Matrix4.getMatrix3(frame, new Matrix3())
  const direction = Matrix3.multiplyByVector(rotation, new Cartesian3(Math.sin(yaw) * Math.cos(pitch), Math.cos(yaw) * Math.cos(pitch), Math.sin(pitch)), new Cartesian3())
  const right = Matrix3.multiplyByVector(rotation, new Cartesian3(Math.cos(yaw), -Math.sin(yaw), 0), new Cartesian3())
  const up = Cartesian3.cross(right, direction, new Cartesian3())
  camera.lookAtTransform(Matrix4.IDENTITY)
  Cartesian3.clone(direction, camera.direction)
  Cartesian3.clone(right, camera.right)
  Cartesian3.clone(up, camera.up)
}

export function moveBrowseCamera(camera, frame, keys, speed, elapsed) {
  if (!Number.isFinite(speed) || !Number.isFinite(elapsed) || elapsed <= 0) return false
  const forward = Number(keys.has('KeyW')) - Number(keys.has('KeyS'))
  const sideways = Number(keys.has('KeyD')) - Number(keys.has('KeyA'))
  const vertical = Number(keys.has('KeyE')) - Number(keys.has('KeyQ'))
  if (!forward && !sideways && !vertical) return false
  const delta = Cartesian3.multiplyByScalar(camera.directionWC, forward, new Cartesian3())
  Cartesian3.add(delta, Cartesian3.multiplyByScalar(camera.rightWC, sideways, new Cartesian3()), delta)
  const up = Matrix4.multiplyByPointAsVector(frame, Cartesian3.UNIT_Z, new Cartesian3())
  Cartesian3.add(delta, Cartesian3.multiplyByScalar(up, vertical, new Cartesian3()), delta)
  if (Cartesian3.magnitudeSquared(delta) < 1e-12) return false
  Cartesian3.normalize(delta, delta)
  const fast = keys.has('ShiftLeft') || keys.has('ShiftRight')
  Cartesian3.multiplyByScalar(delta, Math.max(0, speed) * Math.min(elapsed, 0.05) * (fast ? 3 : 1), delta)
  const position = Cartesian3.add(camera.positionWC, delta, new Cartesian3())
  camera.lookAtTransform(Matrix4.IDENTITY)
  Cartesian3.clone(position, camera.position)
  return true
}

const isEditing = target => target?.closest?.('input, textarea, select, [contenteditable="true"]')

export function createFreeBrowse({ camera, canvas, frame, getSpeed, onSpeed, onCapture, onExit, requestRender }) {
  const keys = new Set()
  const angles = readBrowseAngles(camera, frame)
  const dataFrame = Matrix4.clone(frame)
  const doc = canvas.ownerDocument
  const win = doc.defaultView
  const listeners = []
  const tabIndex = canvas.getAttribute('tabindex')
  let disposed = false, captured = false, dragging = false, dragMode = !canvas.requestPointerLock
  let requested = false, lastTime = win.performance.now(), animationId
  function listen(target, type, callback, options) {
    target.addEventListener(type, callback, options)
    listeners.push(() => target.removeEventListener(type, callback, options))
  }
  function clear() { keys.clear(); dragging = false }
  function fallback() { if (!disposed) { dragMode = true; requested = false; onCapture(false, true) } }
  function captureMouse() {
    if (disposed) return
    canvas.focus({ preventScroll: true })
    if (captured || dragMode || requested) return
    requested = true
    try {
      canvas.requestPointerLock()?.then(() => {
        if (disposed && doc.pointerLockElement === canvas) doc.exitPointerLock()
      }).catch(fallback)
    } catch { fallback() }
  }
  canvas.setAttribute('tabindex', '0')
  setBrowseAngles(camera, dataFrame, angles)
  // Cesium cancels pointerdown, which suppresses compatibility mousedown events.
  listen(canvas, 'pointerdown', event => {
    if (event.button !== 0 || event.pointerType === 'touch') return
    dragging = true
    captureMouse()
    event.preventDefault()
  })
  listen(win, 'pointerup', () => { dragging = false })
  listen(win, 'pointercancel', clear)
  listen(doc, 'pointerlockchange', () => {
    const wasCaptured = captured
    captured = doc.pointerLockElement === canvas
    requested = false
    clear()
    onCapture(captured, dragMode)
    if (wasCaptured && !captured) onExit()
  })
  listen(doc, 'pointerlockerror', fallback)
  function look(event) {
    if (disposed) return
    angles.yaw += event.movementX * LOOK_SENSITIVITY
    angles.pitch -= event.movementY * LOOK_SENSITIVITY
    setBrowseAngles(camera, dataFrame, angles)
    requestRender()
  }
  listen(doc, 'mousemove', event => { if (captured) look(event) })
  listen(doc, 'pointermove', event => { if (!captured && dragMode && dragging) look(event) })
  listen(win, 'keydown', event => {
    if (event.code === 'Escape') { onExit(); return }
    if (isEditing(event.target) || event.ctrlKey || event.metaKey || event.altKey) return
    if (!captured && !(dragMode && doc.activeElement === canvas)) return
    if (!['KeyW', 'KeyA', 'KeyS', 'KeyD', 'KeyQ', 'KeyE', 'ShiftLeft', 'ShiftRight'].includes(event.code)) return
    keys.add(event.code)
    event.preventDefault()
  })
  listen(win, 'keyup', event => { keys.delete(event.code) })
  listen(win, 'blur', () => { clear(); onExit() })
  listen(doc, 'visibilitychange', () => { if (doc.hidden) { clear(); onExit() } })
  listen(canvas, 'blur', clear)
  listen(canvas, 'wheel', event => {
    if (!captured && !(dragMode && doc.activeElement === canvas)) return
    const pixels = event.deltaY * (event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? canvas.clientHeight : 1)
    onSpeed(Math.max(0.1, Math.min(1000, getSpeed() * Math.exp(Math.max(-0.3, Math.min(0.3, -pixels * 0.0015))))))
    event.preventDefault()
  }, { passive: false })
  function tick(time) {
    if (disposed) return
    const elapsed = (time - lastTime) / 1000
    lastTime = time
    if ((captured || (dragMode && doc.activeElement === canvas)) && moveBrowseCamera(camera, dataFrame, keys, getSpeed(), elapsed)) requestRender()
    animationId = win.requestAnimationFrame(tick)
  }
  animationId = win.requestAnimationFrame(tick)
  onCapture(false, dragMode)
  // Called synchronously by the Free Browse button's user gesture, so a second
  // click on the canvas is unnecessary in browsers that allow pointer lock.
  captureMouse()
  return () => {
    if (disposed) return
    disposed = true
    clear()
    win.cancelAnimationFrame(animationId)
    listeners.forEach(remove => remove())
    if (doc.pointerLockElement === canvas) doc.exitPointerLock()
    if (tabIndex === null) canvas.removeAttribute('tabindex')
    else canvas.setAttribute('tabindex', tabIndex)
    onCapture(false, false)
  }
}
