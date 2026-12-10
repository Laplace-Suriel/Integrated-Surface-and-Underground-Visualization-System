import { Cartesian3, ClippingPlane, ClippingPlaneCollection, Color, Matrix4 } from 'cesium'

// Keep metre-sized plane coordinates near the data, rather than storing Earth-sized
// distances in the GPU's float texture. The vertices all lie on the drawing plane.
export function createPlanarClipVolume(points, drawingNormal, cameraPosition = null) {
  if (points.length < 3) throw new Error('裁剪需要至少 3 个顶点')
  const origin = Cartesian3.clone(points[0])
  const vertices = points.map(p => Cartesian3.subtract(p, origin, new Cartesian3()))
  const scale = Math.max(...vertices.map(p => Cartesian3.magnitude(p)))
  const epsilon = Math.max(scale * 1e-7, 1e-6)
  const normal = Cartesian3.normalize(drawingNormal, new Cartesian3())
  if (!vertices.every(p => Number.isFinite(Cartesian3.magnitude(p)) &&
    Math.abs(Cartesian3.dot(p, normal)) <= epsilon)) {
    throw new Error('裁剪顶点必须位于同一个平面')
  }
  const center = vertices.reduce((sum, p) => Cartesian3.add(sum, p, sum), new Cartesian3())
  Cartesian3.divideByScalar(center, vertices.length, center)
  const eye = cameraPosition && Cartesian3.subtract(cameraPosition, origin, new Cartesian3())
  const planes = vertices.map((a, i) => {
    const b = vertices[(i + 1) % vertices.length]
    const edge = Cartesian3.subtract(b, a, new Cartesian3())
    if (Cartesian3.magnitude(edge) <= epsilon) throw new Error('相邻顶点太近，请重新绘制')

    // Validate the drawn polygon before making the view frustum. All vertices
    // must lie on the same side of every edge (also rejects crossed polygons).
    const inward = Cartesian3.normalize(Cartesian3.cross(edge, normal, new Cartesian3()), new Cartesian3())
    if (Cartesian3.dot(inward, Cartesian3.subtract(center, a, new Cartesian3())) < 0) {
      Cartesian3.negate(inward, inward)
    }
    if (Cartesian3.dot(inward, Cartesian3.subtract(center, a, new Cartesian3())) <= epsilon ||
      vertices.some(p => Cartesian3.dot(inward, Cartesian3.subtract(p, a, new Cartesian3())) < -epsilon)) {
      throw new Error('请沿顺时针或逆时针绘制无交叉的凸多边形（例如矩形）')
    }

    // Perspective: each edge plane passes through the captured camera, so the
    // selected screen area matches at every depth. Orthographic: parallel planes.
    const planeNormal = eye
      ? Cartesian3.normalize(Cartesian3.cross(edge, Cartesian3.subtract(eye, a, new Cartesian3()), new Cartesian3()), new Cartesian3())
      : inward
    if (Cartesian3.dot(planeNormal, Cartesian3.subtract(center, a, new Cartesian3())) < 0) {
      Cartesian3.negate(planeNormal, planeNormal)
    }
    return { normal: planeNormal, distance: -Cartesian3.dot(planeNormal, a) }
  })
  return { origin, planes }
}

export function createPlanarClipCollection(volume, clippingOriginMatrix, keepInside, existing) {
  // Cesium composes its tileset clipping origin with collection.modelMatrix.
  // Cancel that origin, then place the captured volume in world coordinates.
  const modelMatrix = Matrix4.multiply(
    Matrix4.inverse(clippingOriginMatrix, new Matrix4()),
    Matrix4.fromTranslation(volume.origin, new Matrix4()),
    new Matrix4()
  )
  const planes = volume.planes.map(p => new ClippingPlane(
      Cartesian3.multiplyByScalar(p.normal, keepInside ? 1 : -1, new Cartesian3()),
      p.distance * (keepInside ? 1 : -1)
    ))
  // Preserve the tileset-owned collection and texture while switching modes or
  // regions. Replacing it destroys resources still referenced by PNTS commands.
  if (existing) {
    if (existing.length === planes.length) {
      planes.forEach((plane, i) => {
        existing.get(i).normal = plane.normal
        existing.get(i).distance = plane.distance
      })
    } else {
      existing.removeAll()
      planes.forEach(plane => existing.add(plane))
    }
    Matrix4.clone(modelMatrix, existing.modelMatrix)
    existing.unionClippingRegions = keepInside
    existing.enabled = true
    return existing
  }
  return new ClippingPlaneCollection({
    planes,
    modelMatrix,
    unionClippingRegions: keepInside,
    edgeColor: Color.ORANGERED,
    edgeWidth: 1,
    enabled: true
  })
}
