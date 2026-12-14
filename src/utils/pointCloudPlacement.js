import { Cartesian3, Matrix4 } from 'cesium'

const UNIT_SCALES = { m: 1, cm: 0.01, mm: 0.001 }

export function sourceCenterMeters(extras, analysis) {
  const center = extras?.sourceCenter || (analysis?.centroid &&
    ['x', 'y', 'z'].map(axis => analysis.centroid[axis]))
  const scale = UNIT_SCALES[extras?.sourceUnit || analysis?.coordinate_unit]
  if (!Array.isArray(center) || center.length !== 3 || !center.every(Number.isFinite) || !scale) {
    throw new Error('点云缺少源坐标或单位信息，无法按原坐标对齐，请重新切片。')
  }
  return Cartesian3.fromArray(center.map(value => value * scale))
}

// All datasets use one display reference. Only a common translation is removed;
// source distances, directions and elevations between clouds remain unchanged.
export function pointCloudModelMatrix(enuMatrix, reference, extras, analysis, registration = null) {
  const center = sourceCenterMeters(extras, analysis)
  if (registration) {
    if (!Array.isArray(registration) || registration.length !== 4 ||
      !registration.every(row => Array.isArray(row) && row.length === 4 && row.every(Number.isFinite))) {
      throw new Error('配准矩阵无效')
    }
    const transform = Matrix4.fromRowMajorArray(registration.flat(), new Matrix4())
    const restoreCenter = extras?.coordinateMode === 'source_cartesian'
      ? Matrix4.IDENTITY : Matrix4.fromTranslation(center)
    const toDisplay = Matrix4.multiply(enuMatrix, Matrix4.fromTranslation(
      Cartesian3.negate(reference, new Cartesian3())), new Matrix4())
    return Matrix4.multiply(Matrix4.multiply(toDisplay, transform, new Matrix4()), restoreCenter, new Matrix4())
  }
  const translation = extras?.coordinateMode === 'source_cartesian'
    ? Cartesian3.negate(reference, new Cartesian3()) // root transform already restores source coordinates
    : Cartesian3.subtract(center, reference, new Cartesian3()) // legacy centered tiles
  return Matrix4.multiply(enuMatrix, Matrix4.fromTranslation(translation), new Matrix4())
}

export function georeferencedPointCloudMatrix(location, extras, analysis, registration = null) {
  if (location?.status !== 'located' || !Array.isArray(location.source_to_world) || location.source_to_world.length !== 16 || !location.source_to_world.every(Number.isFinite)) throw new Error('点云缺少有效的全球定位变换。')
  let matrix = Matrix4.fromArray(location.source_to_world, 0, new Matrix4())
  if (registration) matrix = Matrix4.multiply(matrix, Matrix4.fromRowMajorArray(registration.flat(), new Matrix4()), new Matrix4())
  if (extras?.coordinateMode !== 'source_cartesian') matrix = Matrix4.multiply(matrix, Matrix4.fromTranslation(sourceCenterMeters(extras, analysis)), new Matrix4())
  return matrix
}
