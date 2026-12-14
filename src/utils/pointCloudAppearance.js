import { Color } from 'cesium'

export const ELEVATION_PALETTE = ['#407ec2', '#4cdbca', '#d1dba0']
export const ELEVATION_GRADIENT = `linear-gradient(90deg, ${ELEVATION_PALETTE.join(', ')})`
const palette = ELEVATION_PALETTE.map(value => Color.fromCssColorString(value))

// Small/medium local clouds can render all leaves without mixing the 2,000-point
// coarse samples with the much denser leaves. Larger clouds keep bounded LOD.
export function defaultPointCloudDetail(pointCount) {
  return Number.isFinite(pointCount) && pointCount > 0 && pointCount <= 5000000
}

export function configurePointCloudRendering(primitive, { fullDetail, depthEnhancement, pointSize }, screenSpaceError) {
  primitive.maximumScreenSpaceError = fullDetail ? 0 : screenSpaceError
  primitive.dynamicScreenSpaceError = false
  primitive.foveatedScreenSpaceError = false
  const shading = primitive.pointCloudShading
  // Cesium enables its EDL pass only when attenuation is enabled. The explicit
  // style pointSize still controls size, so the slider remains in pixels.
  shading.attenuation = depthEnhancement
  shading.eyeDomeLighting = depthEnhancement
  shading.eyeDomeLightingStrength = 0.25
  shading.eyeDomeLightingRadius = 1
  shading.maximumAttenuation = pointSize
}

export function elevationColor(height, range, result = new Color()) {
  const t = range.max > range.min ? Math.min(1, Math.max(0, (height - range.min) / (range.max - range.min))) : 0.5
  return t <= 0.5
    ? Color.lerp(palette[0], palette[1], t * 2, result)
    : Color.lerp(palette[1], palette[2], (t - 0.5) * 2, result)
}

export function heightRange(heights) {
  let min = Infinity, max = -Infinity
  for (const height of heights) {
    if (!Number.isFinite(height)) continue
    min = Math.min(min, height)
    max = Math.max(max, height)
  }
  return Number.isFinite(min) ? { min, max } : null
}

export function sourceElevationRange(analysis) {
  const scale = { m: 1, cm: 0.01, mm: 0.001 }[analysis?.coordinate_unit]
  const bounds = analysis?.bounds?.z
  return scale && Number.isFinite(bounds?.min) && Number.isFinite(bounds?.max)
    ? { min: bounds.min * scale, max: bounds.max * scale } : null
}

// Native PNTS already carries a consistent source-Z gradient across all LODs.
// Imported PNTS can use a world-space vertical projection via the style semantic.
export function pointCloudTileStyle({ pointSize, colorMode, pointColor }, elevation) {
  const style = { pointSize }
  if (colorMode === 'solid') style.color = `color('${pointColor}')`
  else if (colorMode === 'elevation' && !elevation.baked) {
    const { origin, up, range } = elevation
    const height = `(dot(\${POSITION_ABSOLUTE} - vec3(${origin.x}, ${origin.y}, ${origin.z}), vec3(${up.x}, ${up.y}, ${up.z})))`
    const t = range.max > range.min ? `clamp((${height} - (${range.min})) / ${range.max - range.min}, 0.0, 1.0)` : '0.5'
    style.defines = { elevationFraction: t }
    style.color = `mix(mix(color('${ELEVATION_PALETTE[0]}'), color('${ELEVATION_PALETTE[1]}'), clamp(\${elevationFraction} * 2.0, 0.0, 1.0)), color('${ELEVATION_PALETTE[2]}'), clamp(\${elevationFraction} * 2.0 - 1.0, 0.0, 1.0))`
  }
  return style
}

export function applyCollectionAppearance(collection, metadata, appearance) {
  const solid = Color.fromCssColorString(appearance.pointColor)
  const scratch = new Color()
  for (let i = 0; i < collection.length; i++) {
    const point = collection.get(i)
    point.pixelSize = appearance.pointSize
    point.color = appearance.colorMode === 'solid' ? solid
      : appearance.colorMode === 'elevation' ? elevationColor(metadata.heights[i], metadata.range, scratch)
        : metadata.colors[i]
  }
}
