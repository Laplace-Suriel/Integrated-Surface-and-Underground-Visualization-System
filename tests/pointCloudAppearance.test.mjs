import test from 'node:test'
import assert from 'node:assert/strict'
import { Cartesian3, Cesium3DTileStyle, Color, PointPrimitiveCollection } from 'cesium'
import { applyCollectionAppearance, elevationColor, heightRange, sourceElevationRange, pointCloudTileStyle, defaultPointCloudDetail, configurePointCloudRendering } from '../src/utils/pointCloudAppearance.js'

test('full detail defaults to manageable cloud sizes and depth enhancement preserves explicit pixel size', () => {
  assert.equal(defaultPointCloudDetail(3472256), true)
  assert.equal(defaultPointCloudDetail(33000000), false)
  assert.equal(defaultPointCloudDetail(undefined), false)
  const primitive = { pointCloudShading: {}, style: new Cesium3DTileStyle({ pointSize: 1 }) }
  configurePointCloudRendering(primitive, { fullDetail: true, depthEnhancement: true, pointSize: 1 }, 1)
  assert.equal(primitive.maximumScreenSpaceError, 0)
  assert.equal(primitive.dynamicScreenSpaceError, false)
  assert.equal(primitive.foveatedScreenSpaceError, false)
  assert.equal(primitive.pointCloudShading.attenuation, true)
  assert.equal(primitive.pointCloudShading.eyeDomeLighting, true)
  assert.equal(primitive.style.pointSize.evaluate(), 1)
  configurePointCloudRendering(primitive, { fullDetail: false, depthEnhancement: false, pointSize: 4 }, 3)
  assert.equal(primitive.maximumScreenSpaceError, 3)
  assert.equal(primitive.pointCloudShading.eyeDomeLighting, false)
  assert.equal(primitive.pointCloudShading.attenuation, false)
})

test('elevation colors use Z, handle flat clouds and convert source units to metres', () => {
  const range = sourceElevationRange({ coordinate_unit: 'mm', bounds: { z: { min: 1250000, max: 1252000 } } })
  assert.deepEqual(range, { min: 1250, max: 1252 })
  assert.equal(elevationColor(1250, range).toCssHexString(), '#407ec2')
  assert.equal(elevationColor(1251, range).toCssHexString(), '#4cdbca')
  assert.equal(elevationColor(1252, range).toCssHexString(), '#d1dba0')
  assert.equal(elevationColor(10, { min: 10, max: 10 }).toCssHexString(), '#4cdbca')
  assert.deepEqual(heightRange([NaN, -500, -490, Infinity]), { min: -500, max: -490 })
})

test('collection color changes preserve size, default colors and layer independence', () => {
  const collection = new PointPrimitiveCollection()
  const other = new PointPrimitiveCollection()
  const colors = [Color.RED, Color.BLUE, Color.GREEN]
  colors.forEach((color, i) => collection.add({ position: new Cartesian3(100000 * i, 0, i), color }))
  other.add({ position: new Cartesian3(0, 0, 0), color: Color.YELLOW, pixelSize: 3 })
  const metadata = { colors, heights: [-20, -10, 0], range: { min: -20, max: 0 } }
  const style = { pointSize: 8.5, colorMode: 'solid', pointColor: '#ee1188' }
  applyCollectionAppearance(collection, metadata, style)
  for (let i = 0; i < collection.length; i++) {
    assert.equal(collection.get(i).pixelSize, 8.5)
    assert.equal(collection.get(i).color.toCssHexString(), '#ee1188')
  }
  applyCollectionAppearance(collection, metadata, { ...style, colorMode: 'elevation' })
  for (let i = 0; i < collection.length; i++) {
    assert.ok(Color.equals(collection.get(i).color, elevationColor(metadata.heights[i], metadata.range)))
  }
  applyCollectionAppearance(collection, metadata, { ...style, colorMode: 'original', pointSize: 12 })
  for (let i = 0; i < collection.length; i++) {
    assert.ok(Color.equals(collection.get(i).color, colors[i]))
    assert.equal(collection.get(i).pixelSize, 12)
  }
  assert.equal(other.get(0).pixelSize, 3)
  assert.ok(Color.equals(other.get(0).color, Color.YELLOW))
  collection.destroy()
  other.destroy()
})

test('PNTS solid style replaces colors and native elevation retains the LOD-consistent baked gradient', () => {
  const base = { pointSize: 7, colorMode: 'solid', pointColor: '#ff2200' }
  const solid = new Cesium3DTileStyle(pointCloudTileStyle(base, { baked: true }))
  assert.ok(Color.equals(solid.color.evaluateColor(), Color.fromCssColorString('#ff2200')))
  assert.equal(solid.pointSize.evaluate(), 7)
  for (const colorMode of ['original', 'elevation']) {
    const restored = new Cesium3DTileStyle(pointCloudTileStyle({ ...base, colorMode }, { baked: true }))
    assert.equal(restored.color, undefined)
    assert.equal(restored.pointSize.evaluate(), 7)
  }
})

test('imported point clouds compile elevation shaders and match the same continuous color scale', () => {
  const elevation = { baked: false, origin: new Cartesian3(100, 200, 300), up: Cartesian3.UNIT_Z, range: { min: -10, max: 10 } }
  const style = new Cesium3DTileStyle(pointCloudTileStyle({ pointSize: 4, colorMode: 'elevation' }, elevation))
  const shader = style.getColorShaderFunction('getColor()', { POSITION_ABSOLUTE: 'worldPosition' }, {})
  assert.ok(shader.includes('worldPosition'))
  for (const [height, color] of [[-10, '#407ec2'], [0, '#4cdbca'], [10, '#d1dba0']]) {
    const feature = { getPropertyInherited: name => name === 'POSITION_ABSOLUTE' ? new Cartesian3(100, 200, 300 + height) : undefined }
    assert.equal(style.color.evaluateColor(feature).toCssHexString(), color)
  }
})
