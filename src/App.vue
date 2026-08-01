<template>
  <div id="cesiumContainer" ref="cesiumContainer"></div>

  <ControlPanel
    :layers="layers"
    :is-loading="isLoading"
    :is-orbiting="isOrbiting"
    :ion-assets="ionAssets"
    :ion-assets-loading="ionAssetsLoading"
    :ion-upload-queue="uploadQueue"
    :ion-upload-history="uploadHistory"
    :ion-uploading="isUploading"
    :terrain-enabled="terrainEnabled"
    :is-drawing-clip="isDrawingClip"
    :current-clip-points="currentClipPoints"
    :clip-regions="clipRegions"
    :clip-target-tileset-id="clipTargetTilesetId"
    :tilesets="tilesets"
    :selected-layer-id="selectedLayerId"
    :is-measuring="isMeasuring"
    :measure-points="measurePoints"
    :enu-lon="enuLon"
    :enu-lat="enuLat"
    :enu-height="enuHeight"
    @toggle="panelVisible = !panelVisible"
    @select-layer="onSelectLayer"
    @start-clip-drawing="startClipDrawing"
    @cancel-clip-drawing="cancelClipDrawing"
    @finish-clip-drawing="finishClipDrawing"
    @remove-clip-region="removeClipRegion"
    @toggle-clip-inverse="toggleClipInverse"
    @set-clip-target="setClipTarget"
    @start-measure="startMeasure"
    @clear-measurement="clearMeasurement"
    @toggle-layer="handleToggleLayer"
    @delete-layer="handleDeleteLayer"
    @zoom-to-layer="handleZoomToLayer"
    @show-layer-props="handleShowLayerProps"
    @fly-to="flyTo"
    @toggle-orbit="toggleOrbit"
    @toggle-terrain="toggleTerrain"
    @load-tileset="loadTileset"
    @list-assets="listIonAssets"
    @upload-ion="uploadToIon"
    @update:ion-assets="ionAssets = $event"
    @update-enu-origin="updateEnuOrigin"
  />

  <LogBar :logs="logs" />

  <!-- ── 鼠标坐标显示 ── -->
  <div class="cursor-coord">
    <span class="coord-item">经度 {{ cursorLon }}</span>
    <span class="coord-item">纬度 {{ cursorLat }}</span>
    <span class="coord-item">高程 {{ cursorHeight }}</span>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import * as Cesium from 'cesium'
import { fromArrayBuffer } from 'geotiff'
import { LASLoader } from '@loaders.gl/las'
import { load } from '@loaders.gl/core'
import { S3Client, PutObjectCommand } from '@aws-sdk/client-s3'
import 'cesium/Build/Cesium/Widgets/widgets.css'
import ControlPanel from './components/ControlPanel.vue'
import LogBar from './components/LogBar.vue'

const cesiumContainer = ref(null)
const logs = ref([])

let viewer = null
let worldTerrain = null
let flatTerrain = null
let enuMatrix = null
let enuOrigin = null
let pointCloudPrimitive = null
let demPrimitive = null
let lasPrimitive = null
let pcdPrimitive = null
let orbitTimer = null

const panelVisible = ref(true)
const pointCloudVisible = ref(true)
const demVisible = ref(true)
const pointCount = ref(0)
const demGrid = ref('')
const pointCloudLoaded = ref(false)
const demLoaded = ref(false)
const isOrbiting = ref(false)
const isLoading = ref(false)

const lasVisible = ref(true)
const lasLoaded = ref(false)
const lasCount = ref(0)

const pcdVisible = ref(true)
const pcdLoaded = ref(false)
const pcdCount = ref(0)

const tilesets = ref([])
const tilesetLoading = ref(false)

const ionAssets = ref([])
const ionAssetsLoading = ref(false)

const uploadQueue = ref([])
const uploadHistory = ref([])
const isUploading = ref(false)

const terrainEnabled = ref(true)

// ── 对象选择 ──
const selectedLayerId = ref(null)

// ── 多边形裁剪状态 ──
const isDrawingClip = ref(false)
const currentClipPoints = ref([])       // 世界坐标 Cartesian3[]
const clipRegions = ref([])             // { id, name, points, polygonCollection, inverse, enabled }
const clipTargetTilesetId = ref(null)   // 要裁剪的目标 tileset id，null 时不裁剪任何 tileset
let clipDrawHandler = null
let clipPreviewPrimitive = null

// ── 空间量测 ──
const isMeasuring = ref(false)
const measurePoints = ref([])        // Cartesian3[]
const measureEntities = ref([])      // 创建的 Entity 引用
let measurePickHandler = null

// ── 3D 场景拾取 ──
let pickHandler = null
let lastPickedFeature = null

// ── 鼠标坐标 ──
const cursorLon = ref('--')
const cursorLat = ref('--')
const cursorHeight = ref('--')
let mouseMoveHandler = null

const enuLon = ref(116.397)
const enuLat = ref(39.908)
const enuHeight = ref(50)

let dataBoundingSphere = null
let pcBoundingSphere = null
let lasBoundingSphere = null
let pcdBoundingSphere = null
let demBoundingSphere = null

const layers = computed(() => {
  const all = []
  if (pointCloudLoaded.value) {
    all.push({ id: 'point-cloud', name: '点云', type: 'pointcloud', visible: pointCloudVisible.value, detail: `${pointCount.value} 点`, indent: false })
  }
  if (lasLoaded.value) {
    all.push({ id: 'las', name: 'LAS', type: 'pointcloud', visible: lasVisible.value, detail: `${lasCount.value} 点`, indent: false })
  }
  if (pcdLoaded.value) {
    all.push({ id: 'pcd', name: 'PCD', type: 'pointcloud', visible: pcdVisible.value, detail: `${pcdCount.value} 点`, indent: false })
  }
  if (demLoaded.value) {
    all.push({ id: 'dem', name: 'DEM', type: 'dem', visible: demVisible.value, detail: demGrid.value, indent: false })
  }
  for (const ts of tilesets.value) {
    all.push({ id: `tileset-${ts.assetId}`, name: ts.name, type: 'tileset', visible: ts.visible, detail: `Asset ${ts.assetId}`, indent: false })
  }
  // 为每个裁剪区域添加子图层（两部分：挖孔/保留），始终显示在列表中
  for (const cr of clipRegions.value) {
    all.push({
      id: `clip-${cr.id}-out`,
      name: `├ ${cr.name} [挖孔]`,
      type: 'clip-out',
      visible: cr.enabled && !cr.inverse,
      detail: '保留外部',
      indent: true,
      clipId: cr.id
    })
    all.push({
      id: `clip-${cr.id}-in`,
      name: `├ ${cr.name} [保留]`,
      type: 'clip-in',
      visible: cr.enabled && cr.inverse,
      detail: '保留内部',
      indent: true,
      clipId: cr.id
    })
  }
  return all
})

function handleToggleLayer({ id, visible }) {
  if (id === 'point-cloud') togglePointCloud(visible)
  else if (id === 'las') toggleLas(visible)
  else if (id === 'pcd') togglePcd(visible)
  else if (id === 'dem') toggleDem(visible)
  else if (id.startsWith('tileset-')) toggleTileset(id, visible)
  else if (id.startsWith('clip-')) handleClipSubLayerToggle(id, visible)
}

function handleDeleteLayer({ id }) {
  if (id === 'point-cloud' && pointCloudPrimitive) {
    viewer.scene.primitives.remove(pointCloudPrimitive)
    pointCloudPrimitive = null; pointCloudLoaded.value = false; pointCount.value = 0; pcBoundingSphere = null
    log('已删除点云', 'info')
  } else if (id === 'las' && lasPrimitive) {
    viewer.scene.primitives.remove(lasPrimitive)
    lasPrimitive = null; lasLoaded.value = false; lasCount.value = 0; lasBoundingSphere = null
    log('已删除 LAS 点云', 'info')
  } else if (id === 'pcd' && pcdPrimitive) {
    viewer.scene.primitives.remove(pcdPrimitive)
    pcdPrimitive = null; pcdLoaded.value = false; pcdCount.value = 0; pcdBoundingSphere = null
    log('已删除 PCD 点云', 'info')
  } else if (id === 'dem' && demPrimitive) {
    viewer.scene.primitives.remove(demPrimitive)
    demPrimitive = null; demLoaded.value = false; demGrid.value = ''; demBoundingSphere = null
    log('已删除 DEM 地形', 'info')
  } else if (id.startsWith('tileset-')) {
    const assetId = parseInt(id.replace('tileset-', ''))
    const idx = tilesets.value.findIndex(ts => ts.assetId === assetId)
    if (idx !== -1) {
      const ts = tilesets.value[idx]
      // 如果删除的是裁剪目标，清除目标
      if (clipTargetTilesetId.value === assetId) {
        clipTargetTilesetId.value = null
      }
      ts.primitive.show = false
      viewer.scene.primitives.remove(ts.primitive)
      tilesets.value.splice(idx, 1)
      log(`已删除 3D Tiles: ${ts.name}`, 'info')
    }
    // 没有 tileset 了 → 清理裁剪区域和裁剪目标
    if (tilesets.value.length === 0 && clipRegions.value.length > 0) {
      clipRegions.value = []
      clipTargetTilesetId.value = null
      log('已清理裁剪区域（无可裁剪的数据）', 'info')
    }
  } else if (id.startsWith('clip-')) {
    const clipId = id.replace(/^clip-/, '').replace(/-(in|out)$/, '')
    removeClipRegion(clipId)
  }
  if (!layers.value.length) dataBoundingSphere = null
  // 所有非裁剪图层都没了 → 也清理 dataBoundingSphere
  const dataOnly = layers.value.filter(l => !l.id.startsWith('clip-'))
  if (dataOnly.length === 0) dataBoundingSphere = null
}

function onSelectLayer(layerId) {
  selectedLayerId.value = layerId

  // 清除 3D 拾取的高亮（从列表选中时）
  if (lastPickedFeature) {
    lastPickedFeature.color = Cesium.Color.WHITE
    lastPickedFeature = null
  }

  // 选择 tileset 图层时自动设为裁剪目标
  if (layerId && layerId.startsWith('tileset-')) {
    const assetId = parseInt(layerId.replace('tileset-', ''))
    clipTargetTilesetId.value = assetId
  }
}

function handleZoomToLayer({ id }) {
  let sphere = null
  if (id === 'point-cloud') sphere = pcBoundingSphere
  else if (id === 'las') sphere = lasBoundingSphere
  else if (id === 'pcd') sphere = pcdBoundingSphere
  else if (id === 'dem') sphere = demBoundingSphere
  else if (id.startsWith('tileset-')) {
    const assetId = parseInt(id.replace('tileset-', ''))
    const ts = tilesets.value.find(t => t.assetId === assetId)
    sphere = ts?.boundingSphere
  }
  if (sphere) {
    viewer.camera.flyToBoundingSphere(sphere, {
      duration: 1.5,
      offset: new Cesium.HeadingPitchRange(Cesium.Math.toRadians(0), Cesium.Math.toRadians(-60), sphere.radius * 3)
    })
    log('已聚焦到图层', 'info')
  }
}

function handleShowLayerProps({ id }) {
  const nameMap = { 'point-cloud': '点云', 'las': 'LAS 点云', 'pcd': 'PCD 点云', 'dem': 'DEM 地形' }
  const countMap = { 'point-cloud': pointCount.value, 'las': lasCount.value, 'pcd': pcdCount.value }

  let info = ''
  if (id.startsWith('tileset-')) {
    const assetId = parseInt(id.replace('tileset-', ''))
    const ts = tilesets.value.find(t => t.assetId === assetId)
    if (!ts) return
    info = `名称: ${ts.name} (Asset ${ts.assetId})`
    if (ts.boundingSphere) {
      info += `\n半径: ${ts.boundingSphere.radius.toFixed(2)} m`
      info += appendCenterCoords(ts.boundingSphere.center)
    }
    log(info, 'info')
    return
  }

  info = `名称: ${nameMap[id] || id}`
  if (countMap[id] !== undefined) info += `\n点数: ${countMap[id]}`
  if (id === 'dem') info += `\n网格: ${demGrid.value}`
  const sphereMap = { 'point-cloud': pcBoundingSphere, 'las': lasBoundingSphere, 'pcd': pcdBoundingSphere, 'dem': demBoundingSphere }
  const sphere = sphereMap[id]
  if (sphere) {
    info += `\n半径: ${sphere.radius.toFixed(2)} m`
    info += appendCenterCoords(sphere.center)
  }
  log(info, 'info')
}

function appendCenterCoords(cartesian) {
  if (!cartesian) return ''
  const carto = Cesium.Cartographic.fromCartesian(cartesian)
  const lon = Cesium.Math.toDegrees(carto.longitude)
  const lat = Cesium.Math.toDegrees(carto.latitude)
  const h = carto.height || 0
  let s = `\n中心(WGS84): ${lon.toFixed(6)}°, ${lat.toFixed(6)}°, ${h.toFixed(2)}m`

  // 如果存在 ENU 矩阵，计算局部坐标
  if (enuMatrix) {
    const local = Cesium.Matrix4.inverseTransformation(enuMatrix, new Cesium.Matrix4())
    const localPos = Cesium.Matrix4.multiplyByPoint(local, cartesian, new Cesium.Cartesian3())
    s += `\n中心(ENU): ${localPos.x.toFixed(2)}, ${localPos.y.toFixed(2)}, ${localPos.z.toFixed(2)} m`
  }
  return s
}

function log(msg, type = 'info') {
  const prefix = type === 'info' ? 'ℹ' : type === 'warn' ? '⚠' : type === 'error' ? '✖' : '✔'
  console.log(`[${prefix}] ${msg}`)
  const now = new Date()
  const time = now.toLocaleTimeString('zh-CN', { hour12: false })
  logs.value.push({ time, msg, type })
}

function localToWorld(localPos) {
  return Cesium.Matrix4.multiplyByPoint(
    enuMatrix,
    localPos instanceof Cesium.Cartesian3 ? localPos : new Cesium.Cartesian3(localPos[0], localPos[1], localPos[2]),
    new Cesium.Cartesian3()
  )
}

function updateEnuOrigin(lon, lat, height) {
  enuLon.value = lon
  enuLat.value = lat
  enuHeight.value = height
  enuOrigin = Cesium.Cartesian3.fromDegrees(lon, lat, height)
  enuMatrix = Cesium.Transforms.eastNorthUpToFixedFrame(enuOrigin)

  const newPos = localToWorld([0, 0, 300])
  viewer.camera.flyTo({
    destination: newPos,
    orientation: {
      heading: 0,
      pitch: Cesium.Math.toRadians(-45),
      roll: 0
    },
    duration: 1.5
  })

  log(`ENU 原点已更新: ${lon.toFixed(6)}°E, ${lat.toFixed(6)}°N, ${height.toFixed(2)}m`, 'success')
  log('已加载的数据需要重新加载才能使用新原点', 'warn')
}

onMounted(async () => {
  Cesium.Ion.defaultAccessToken = 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJqdGkiOiI3YWNmNjhlNy0xZDM4LTQ1MWEtYjM5Yi0wYzEzN2JkOTllZjUiLCJpZCI6NDM2MDI2LCJzdWIiOiJTdXJpZWxfTGFwbGFjZSIsImlzcyI6Imh0dHBzOi8vYXBpLmNlc2l1bS5jb20iLCJhdWQiOiJVbnRpdGxlZCIsImlhdCI6MTc3OTY4NzQwOX0.MR3cqvkLLW1qv3n8oYP75divjKjjOdO8gN1H9OpUXvk'

  worldTerrain = Cesium.Terrain.fromWorldTerrain({
    requestWaterMask: true,
    requestVertexNormals: true
  })

  flatTerrain = new Cesium.Terrain(new Cesium.EllipsoidTerrainProvider())

  viewer = new Cesium.Viewer(cesiumContainer.value, {
    animation: false,
    timeline: false,
    baseLayerPicker: false,
    geocoder: false,
    homeButton: false,
    sceneModePicker: false,
    navigationHelpButton: false,
    infoBox: false,
    selectionIndicator: false,
    fullscreenButton: true,
    shouldAnimate: false,
    terrain: worldTerrain
  })

  viewer.scene.globe.enableLighting = true
  viewer.scene.backgroundColor = Cesium.Color.fromCssColorString("#1e1e1e")
  viewer.scene.globe.depthTestAgainstTerrain = false

  viewer.scene.camera.frustum.near = 0.01
  viewer.scene.camera.frustum.far = 10000000
  viewer.scene.screenSpaceCameraController.minimumZoomDistance = 0.01
  viewer.scene.screenSpaceCameraController.maximumZoomDistance = 10000000

  enuOrigin = Cesium.Cartesian3.fromDegrees(enuLon.value, enuLat.value, enuHeight.value)
  enuMatrix = Cesium.Transforms.eastNorthUpToFixedFrame(enuOrigin)

  const initPos = localToWorld([0, 0, 300])
  viewer.camera.setView({
    destination: initPos,
    orientation: {
      heading: 0,
      pitch: Cesium.Math.toRadians(-45),
      roll: 0
    }
  })

  log('Cesium 引擎初始化完成（局部 ENU 坐标系 + 全球底图）', 'success')
  log('原点: 116.397°E, 39.908°N, 50m', 'info')
  log('局部坐标 (x, y, z) = 东, 北, 高（米）', 'info')

  await listIonAssets()

  // ── 初始化 3D 场景拾取 ──
  pickHandler = new Cesium.ScreenSpaceEventHandler(viewer.scene.canvas)
  pickHandler.setInputAction(function (movement) {
    const pickedObject = viewer.scene.pick(movement.position)

    // 恢复上一个 feature 的高亮
    if (lastPickedFeature) {
      lastPickedFeature.color = Cesium.Color.WHITE
      lastPickedFeature = null
    }

    if (Cesium.defined(pickedObject) && (pickedObject instanceof Cesium.Cesium3DTileFeature || pickedObject instanceof Cesium.Cesium3DTilePointFeature)) {
      // 高亮选中的 feature
      pickedObject.color = Cesium.Color.YELLOW
      lastPickedFeature = pickedObject

      // 找到该 feature 所属的 tileset → 对应到我们的图层列表
      const content = pickedObject.content
      const tileset = content && content.tileset
      if (tileset) {
        const match = tilesets.value.find(ts => ts.primitive === tileset)
        if (match) {
          selectedLayerId.value = `tileset-${match.assetId}`
          clipTargetTilesetId.value = match.assetId
          log(`已选中: ${match.name}`, 'info')
          return
        }
      }
      // 有 feature 但没找到对应 tileset
      selectedLayerId.value = null
    } else {
      // 点击空白处 → 清除选中
      selectedLayerId.value = null
    }
  }, Cesium.ScreenSpaceEventType.LEFT_CLICK)

  // ── 初始化鼠标坐标显示 ──
  mouseMoveHandler = new Cesium.ScreenSpaceEventHandler(viewer.scene.canvas)
  mouseMoveHandler.setInputAction(function (movement) {
    const ellipsoidPoint = viewer.scene.camera.pickEllipsoid(movement.endPosition)
    if (!ellipsoidPoint) {
      cursorLon.value = '--'
      cursorLat.value = '--'
      cursorHeight.value = '--'
      return
    }

    const carto = Cesium.Cartographic.fromCartesian(ellipsoidPoint)
    const lon = Cesium.Math.toDegrees(carto.longitude)
    const lat = Cesium.Math.toDegrees(carto.latitude)
    const h = viewer.scene.globe.getHeight(carto)
    const height = (h !== undefined && h !== null) ? h : 0

    cursorLon.value = lon.toFixed(6) + '°'
    cursorLat.value = lat.toFixed(6) + '°'
    cursorHeight.value = height.toFixed(2) + 'm'
  }, Cesium.ScreenSpaceEventType.MOUSE_MOVE)
})

onUnmounted(() => {
  stopOrbit()
  if (clipDrawHandler) {
    clipDrawHandler.destroy()
    clipDrawHandler = null
  }
  if (measurePickHandler) {
    measurePickHandler.destroy()
    measurePickHandler = null
  }
  if (mouseMoveHandler) {
    mouseMoveHandler.destroy()
    mouseMoveHandler = null
  }
  if (pickHandler) {
    pickHandler.destroy()
    pickHandler = null
  }
  if (viewer) {
    viewer.destroy()
  }
})

function togglePointCloud(visible) {
  pointCloudVisible.value = visible
  if (pointCloudPrimitive) {
    pointCloudPrimitive.show = visible
    log(visible ? '文本点云已显示' : '文本点云已隐藏', 'info')
  }
}

function toggleDem(visible) {
  demVisible.value = visible
  if (demPrimitive) {
    demPrimitive.show = visible
    log(visible ? 'DEM 已显示' : 'DEM 已隐藏', 'info')
  }
}

function toggleLas(visible) {
  lasVisible.value = visible
  if (lasPrimitive) {
    lasPrimitive.show = visible
    log(visible ? 'LAS 点云已显示' : 'LAS 点云已隐藏', 'info')
  }
}

function togglePcd(visible) {
  pcdVisible.value = visible
  if (pcdPrimitive) {
    pcdPrimitive.show = visible
    log(visible ? 'PCD 点云已显示' : 'PCD 点云已隐藏', 'info')
  }
}

function toggleTileset(layerId, visible) {
  const assetId = parseInt(layerId.replace('tileset-', ''))
  const ts = tilesets.value.find(t => t.assetId === assetId)
  if (ts) {
    ts.visible = visible
    ts.primitive.show = visible
    log(visible ? `3D Tiles ${ts.name} 已显示` : `3D Tiles ${ts.name} 已隐藏`, 'info')
  }
}

async function onLoadFile(file) {
  isLoading.value = true
  log(`开始加载文件: ${file.name} (${(file.size / 1024).toFixed(1)} KB)`, 'info')

  try {
    const name = file.name.toLowerCase()
    if (name.endsWith('.las') || name.endsWith('.laz')) {
      await loadLas(file)
    } else if (name.endsWith('.pcd')) {
      await loadPcd(file)
    } else if (name.endsWith('.tif') || name.endsWith('.tiff') || name.endsWith('.geotiff')) {
      await loadDem(file)
    } else if (name.endsWith('.csv') || name.endsWith('.txt') || name.endsWith('.xyz')) {
      await loadPointCloud(file)
    } else {
      log(`不支持的文件格式: ${name}`, 'error')
    }
  } catch (err) {
    log(`加载失败: ${err.message}`, 'error')
    console.error(err)
  } finally {
    isLoading.value = false
  }
}

function removeOldPrimitive(name) {
  if (name === 'las' && lasPrimitive) {
    viewer.scene.primitives.remove(lasPrimitive)
    lasPrimitive = null
  }
  if (name === 'pcd' && pcdPrimitive) {
    viewer.scene.primitives.remove(pcdPrimitive)
    pcdPrimitive = null
  }
}

function createPointCollection(positions, colors, pixelSize) {
  const collection = viewer.scene.primitives.add(
    new Cesium.PointPrimitiveCollection()
  )
  for (let i = 0; i < positions.length; i++) {
    collection.add({
      position: positions[i],
      color: colors[i],
      pixelSize: pixelSize || 3,
      outlineWidth: 0,
      disableDepthTestDistance: Number.POSITIVE_INFINITY
    })
  }
  log(`已渲染 ${positions.length} 个点`, 'success')
  return collection
}

function localPositionsToWorld(localArray) {
  return localArray.map(lp => localToWorld(lp))
}

async function loadPointCloud(file) {
  log('解析文本点云文件...', 'info')
  const text = await file.text()
  const lines = text.trim().split('\n').filter(l => l.trim())
  log(`共读取 ${lines.length} 行数据`, 'info')

  const localPositions = []
  const colors = []

  for (const line of lines) {
    const parts = line.trim().split(/[,\s]+/)
    if (parts.length < 3) continue

    const x = parseFloat(parts[0])
    const y = parseFloat(parts[1])
    const z = parseFloat(parts[2])

    if (isNaN(x) || isNaN(y)) continue

    localPositions.push([x, y, isNaN(z) ? 0 : z])

    if (parts.length >= 6) {
      const r = parseInt(parts[3]) / 255 || 1
      const g = parseInt(parts[4]) / 255 || 1
      const b = parseInt(parts[5]) / 255 || 1
      colors.push(new Cesium.Color(r, g, b, 1.0))
    }
  }

  if (localPositions.length === 0) {
    log('未解析到有效点云数据', 'error')
    return
  }

  if (pointCloudPrimitive) {
    viewer.scene.primitives.remove(pointCloudPrimitive)
  }

  const worldPositions = localPositionsToWorld(localPositions)
  const gradientColors = generateGradientColors(worldPositions)

  pointCloudPrimitive = createPointCollection(
    worldPositions,
    worldPositions.map((_, i) => colors[i] || gradientColors[i])
  )

  pointCount.value = localPositions.length
  pointCloudLoaded.value = true
  dataBoundingSphere = Cesium.BoundingSphere.fromPoints(worldPositions)
  pcBoundingSphere = dataBoundingSphere
  log(`点云范围: X[${detectRange(localPositions, 0)}] Y[${detectRange(localPositions, 1)}] Z[${detectRange(localPositions, 2)}`, 'info')
  flyTo('data')
}

function detectRange(posArray, axis) {
  let min = Infinity, max = -Infinity
  for (const p of posArray) {
    const val = Array.isArray(p) ? p[axis] : [p.x, p.y, p.z][axis]
    min = Math.min(min, val)
    max = Math.max(max, val)
  }
  return `${min.toFixed(2)} ~ ${max.toFixed(2)}`
}

function generateGradientColors(positions) {
  const heights = positions.map(p => Cesium.Cartesian3.magnitude(p)).sort((a, b) => a - b)
  const minH = heights[0]
  const maxH = heights[heights.length - 1]
  const range = maxH - minH

  return positions.map(p => {
    const h = Cesium.Cartesian3.magnitude(p)
    const t = range > 0 ? (h - minH) / range : 0.5
    return new Cesium.Color(
      0.2 + 0.8 * (1 - t),
      0.2 + 0.8 * (1 - Math.abs(t - 0.5) * 2),
      0.2 + 0.8 * t,
      1.0
    )
  })
}

async function loadDem(file) {
  log('解析 GeoTIFF DEM 文件...', 'info')
  const arrayBuffer = await file.arrayBuffer()
  const tiff = await fromArrayBuffer(arrayBuffer)
  const image = await tiff.getImage()
  const rasters = await image.readRasters()
  const data = rasters[0]
  const width = image.getWidth()
  const height = image.getHeight()
  const bbox = image.getBoundingBox()
  const [west, south, east, north] = bbox

  log(`DEM 尺寸: ${width}×${height}`, 'info')

  const sampleStep = Math.max(1, Math.floor(Math.max(width, height) / 200))
  const sw = Math.floor(width / sampleStep)
  const sh = Math.floor(height / sampleStep)

  const localPositions = []
  const vertexColors = []

  let minH = Infinity
  let maxH = -Infinity

  for (let y = 0; y < height; y += sampleStep) {
    for (let x = 0; x < width; x += sampleStep) {
      const v = data[y * width + x]
      if (v !== undefined && !isNaN(v) && isFinite(v)) {
        minH = Math.min(minH, v)
        maxH = Math.max(maxH, v)
      }
    }
  }

  const hRange = maxH - minH || 1
  log(`高程范围: ${minH.toFixed(1)} ~ ${maxH.toFixed(1)}m, 采样网格: ${sw}×${sh}`, 'info')

  for (let y = 0; y < height; y += sampleStep) {
    for (let x = 0; x < width; x += sampleStep) {
      const v = data[y * width + x]
      if (v === undefined || isNaN(v) || !isFinite(v)) continue

      const px = west + (x / (width - 1)) * (east - west)
      const py = south + (y / (height - 1)) * (north - south)
      localPositions.push([px, py, v])

      const t = (v - minH) / hRange
      vertexColors.push(getElevationColor(t))
    }
  }

  if (localPositions.length < 4) {
    log('DEM 有效点数不足', 'error')
    return
  }

  const worldPositions = localPositionsToWorld(localPositions)

  if (demPrimitive) {
    viewer.scene.primitives.remove(demPrimitive)
  }

  const indices = []
  const cols = sw
  for (let y = 0; y < sh - 1; y++) {
    for (let x = 0; x < cols - 1; x++) {
      const i = y * cols + x
      indices.push(i, i + 1, i + cols)
      indices.push(i + 1, i + cols + 1, i + cols)
    }
  }

  const rawPositions = new Float64Array(worldPositions.length * 3)
  const rawColors = new Uint8Array(worldPositions.length * 4)

  for (let i = 0; i < worldPositions.length; i++) {
    rawPositions[i * 3] = worldPositions[i].x
    rawPositions[i * 3 + 1] = worldPositions[i].y
    rawPositions[i * 3 + 2] = worldPositions[i].z
    rawColors[i * 4] = vertexColors[i].r * 255
    rawColors[i * 4 + 1] = vertexColors[i].g * 255
    rawColors[i * 4 + 2] = vertexColors[i].b * 255
    rawColors[i * 4 + 3] = 200
  }

  const geometry = new Cesium.Geometry({
    attributes: {
      position: new Cesium.GeometryAttribute({
        componentDatatype: Cesium.ComponentDatatype.DOUBLE,
        componentsPerAttribute: 3,
        values: rawPositions
      }),
      color: new Cesium.GeometryAttribute({
        componentDatatype: Cesium.ComponentDatatype.UNSIGNED_BYTE,
        componentsPerAttribute: 4,
        values: rawColors,
        normalize: true
      })
    },
    indices: new Uint16Array(indices),
    primitiveType: Cesium.PrimitiveType.TRIANGLES,
    boundingSphere: Cesium.BoundingSphere.fromPoints(worldPositions)
  })

  demPrimitive = viewer.scene.primitives.add(
    new Cesium.Primitive({
      geometryInstances: new Cesium.GeometryInstance({ geometry }),
      appearance: new Cesium.PerInstanceColorAppearance({
        closed: false,
        translucent: true,
        flat: true
      }),
      asynchronous: false
    })
  )

  demGrid.value = `${sw}×${sh}`
  demLoaded.value = true
  dataBoundingSphere = Cesium.BoundingSphere.fromPoints(worldPositions)
  demBoundingSphere = dataBoundingSphere
  log('DEM 地形网格已生成', 'success')
  flyTo('data')
}

function getElevationColor(t) {
  if (t < 0.2) {
    const s = t / 0.2
    return new Cesium.Color(0.2, 0.4 + 0.6 * s, 0.6 - 0.4 * s, 1.0)
  } else if (t < 0.5) {
    const s = (t - 0.2) / 0.3
    return new Cesium.Color(0.2 + 0.6 * s, 0.6 + 0.2 * s, 0.2, 1.0)
  } else if (t < 0.75) {
    const s = (t - 0.5) / 0.25
    return new Cesium.Color(0.8 + 0.2 * s, 0.8 - 0.3 * s, 0.2 - 0.1 * s, 1.0)
  } else {
    const s = (t - 0.75) / 0.25
    return new Cesium.Color(1.0, 0.5 - 0.3 * s, 0.1, 1.0)
  }
}

async function loadLas(file) {
  log('使用 @loaders.gl/las 解析 LAS 文件...', 'info')
  const data = await load(file, LASLoader)
  const rawPos = data.attributes.POSITION.value
  const rawColor = data.attributes.COLOR_0 ? data.attributes.COLOR_0.value : null

  let minX = Infinity, maxX = -Infinity
  let minY = Infinity, maxY = -Infinity
  for (let i = 0; i < rawPos.length; i += 3) {
    const x = rawPos[i]
    const y = rawPos[i + 1]
    if (isFinite(x)) { minX = Math.min(minX, x); maxX = Math.max(maxX, x) }
    if (isFinite(y)) { minY = Math.min(minY, y); maxY = Math.max(maxY, y) }
  }

  log(`LAS 坐标范围 X:[${minX.toFixed(2)}, ${maxX.toFixed(2)}] Y:[${minY.toFixed(2)}, ${maxY.toFixed(2)}]`, 'info')

  const localPositions = []
  const colors = []

  for (let i = 0; i < rawPos.length; i += 3) {
    const x = rawPos[i]
    const y = rawPos[i + 1]
    const z = rawPos[i + 2]
    if (!isFinite(x) || !isFinite(y)) continue

    localPositions.push([x, y, isFinite(z) ? z : 0])

    if (rawColor && i / 3 < rawColor.length / 4) {
      const ci = Math.floor(i / 3) * 4
      colors.push(new Cesium.Color(
        rawColor[ci] / 255,
        rawColor[ci + 1] / 255,
        rawColor[ci + 2] / 255,
        1.0
      ))
    }
  }

  log(`解析到 ${localPositions.length} 个有效点`, 'info')

  if (localPositions.length === 0) {
    log('LAS 文件无有效点', 'error')
    return
  }

  removeOldPrimitive('las')

  const worldPositions = localPositionsToWorld(localPositions)
  const gradientColors = generateGradientColors(worldPositions)
  lasPrimitive = createPointCollection(
    worldPositions,
    worldPositions.map((_, i) => colors[i] || gradientColors[i]),
    3
  )

  lasCount.value = localPositions.length
  lasLoaded.value = true
  dataBoundingSphere = Cesium.BoundingSphere.fromPoints(worldPositions)
  lasBoundingSphere = dataBoundingSphere
  flyTo('data')
}

async function loadPcd(file) {
  log('解析 PCD 文件...', 'info')
  const buffer = await file.arrayBuffer()
  const bytes = new Uint8Array(buffer)
  const headerEnd = findPcdHeaderEnd(bytes)
  const headerStr = new TextDecoder().decode(bytes.slice(0, headerEnd))
  const header = parsePcdHeader(headerStr)

  if (!header || header.points === 0) {
    log('PCD 文件头解析失败或无数据', 'error')
    return
  }

  log(`PCD 格式: ${header.dataType}, 点数: ${header.points}, 字段: ${header.fields.join(', ')}`, 'info')

  const fields = header.fields.map((f, i) => ({
    name: f.toLowerCase(),
    size: header.sizes[i],
    type: header.types[i],
    count: header.counts[i]
  }))

  const xField = fields.find(f => f.name === 'x')
  const yField = fields.find(f => f.name === 'y')
  const zField = fields.find(f => f.name === 'z')
  const rgbField = fields.find(f => f.name === 'rgb' || f.name === 'rgba')

  if (!xField || !yField) {
    log('PCD 文件缺少 x/y 坐标字段', 'error')
    return
  }

  const localPositions = []
  const colors = []

  if (header.dataType === 'ascii') {
    log('解析 ASCII 模式 PCD...', 'info')
    const bodyStr = new TextDecoder().decode(bytes.slice(headerEnd))
    const lines = bodyStr.trim().split('\n').filter(l => l.trim())
    for (const line of lines) {
      const vals = line.trim().split(/\s+/)
      const x = parseFloat(vals[header.fields.indexOf('x')])
      const y = parseFloat(vals[header.fields.indexOf('y')])
      const z = vals[header.fields.indexOf('z')] !== undefined
        ? parseFloat(vals[header.fields.indexOf('z')]) : 0
      if (isNaN(x) || isNaN(y)) continue

      localPositions.push([x, y, z])

      if (rgbField) {
        const idx = header.fields.indexOf('rgb')
        const raw = parseFloat(vals[idx])
        if (!isNaN(raw)) {
          colors.push(parsePcdRgb(raw))
        }
      }
    }
  } else {
    log('解析二进制模式 PCD...', 'info')
    const body = new DataView(buffer, headerEnd)
    const stride = header.pointSize
    const xOff = getFieldOffset(header, 'x')
    const yOff = getFieldOffset(header, 'y')
    const zOff = getFieldOffset(header, 'z')
    const rgbOff = rgbField ? getFieldOffset(header, 'rgb') : -1

    for (let i = 0; i < header.points; i++) {
      const offset = i * stride
      const x = readFieldValue(body, offset + xOff, xField)
      const y = readFieldValue(body, offset + yOff, yField)
      const z = zOff >= 0 ? readFieldValue(body, offset + zOff, zField) : 0
      if (!isFinite(x) || !isFinite(y)) continue

      localPositions.push([x, y, z])

      if (rgbOff >= 0) {
        const rawRgb = new Float32Array(body.buffer.slice(body.byteOffset + offset + rgbOff, body.byteOffset + offset + rgbOff + 4))[0]
        colors.push(parsePcdRgb(rawRgb))
      }
    }
  }

  log(`解析到 ${localPositions.length} 个有效点`, 'info')

  if (localPositions.length === 0) {
    log('PCD 文件无有效点', 'error')
    return
  }

  removeOldPrimitive('pcd')

  const worldPositions = localPositionsToWorld(localPositions)
  const gradientColors = generateGradientColors(worldPositions)
  pcdPrimitive = createPointCollection(
    worldPositions,
    worldPositions.map((_, i) => colors[i] || gradientColors[i])
  )

  pcdCount.value = localPositions.length
  pcdLoaded.value = true
  dataBoundingSphere = Cesium.BoundingSphere.fromPoints(worldPositions)
  pcdBoundingSphere = dataBoundingSphere
  flyTo('data')
}

function findPcdHeaderEnd(bytes) {
  for (let i = 0; i < bytes.length - 1; i++) {
    if (bytes[i] === 0x44 && bytes[i + 1] === 0x41 &&
        bytes[i + 2] === 0x54 && bytes[i + 3] === 0x41) {
      let j = i + 4
      while (j < bytes.length && bytes[j] !== 0x0a) j++
      return j + 1
    }
  }
  return bytes.length
}

function parsePcdHeader(str) {
  const lines = str.split('\n').map(l => l.trim()).filter(l => l && !l.startsWith('#'))
  const header = {
    version: null, fields: [], sizes: [], types: [],
    counts: [], width: 0, height: 1, points: 0,
    dataType: 'ascii', pointSize: 0
  }

  for (const line of lines) {
    const [key, ...vals] = line.split(/\s+/)
    switch (key.toUpperCase()) {
      case 'VERSION': header.version = vals[0]; break
      case 'FIELDS': header.fields = vals; break
      case 'SIZE': header.sizes = vals.map(Number); break
      case 'TYPE': header.types = vals; break
      case 'COUNT': header.counts = vals.map(Number); break
      case 'WIDTH': header.width = parseInt(vals[0]); break
      case 'HEIGHT': header.height = parseInt(vals[0]); break
      case 'POINTS': header.points = parseInt(vals[0]); break
      case 'DATA': header.dataType = vals[0].toLowerCase(); break
    }
  }

  if (header.points === 0) header.points = header.width * header.height
  if (header.counts.length === 0) header.counts = header.fields.map(() => 1)

  header.pointSize = 0
  for (let i = 0; i < header.fields.length; i++) {
    header.pointSize += (header.sizes[i] || 4) * (header.counts[i] || 1)
  }

  return header
}

function getFieldOffset(header, name) {
  let offset = 0
  for (let i = 0; i < header.fields.length; i++) {
    if (header.fields[i].toLowerCase() === name) return offset
    offset += (header.sizes[i] || 4) * (header.counts[i] || 1)
  }
  return -1
}

function readFieldValue(view, offset, field) {
  const size = field.size || 4
  if (field.type === 'F') {
    if (size === 4) return view.getFloat32(offset, true)
    return view.getFloat64(offset, true)
  }
  if (field.type === 'U') {
    if (size === 1) return view.getUint8(offset)
    if (size === 2) return view.getUint16(offset, true)
    return view.getUint32(offset, true)
  }
  if (size === 1) return view.getInt8(offset)
  if (size === 2) return view.getInt16(offset, true)
  return view.getInt32(offset, true)
}

function parsePcdRgb(raw) {
  const uint = new Uint32Array(new Float32Array([raw]).buffer)[0]
  const r = (uint >> 16) & 0xFF
  const g = (uint >> 8) & 0xFF
  const b = uint & 0xFF
  return new Cesium.Color(r / 255, g / 255, b / 255, 1.0)
}

const sourceTypeMap = {
  '.las': 'POINT_CLOUD',
  '.laz': 'POINT_CLOUD',
  '.pcd': 'POINT_CLOUD',
  '.ply': 'POINT_CLOUD',
  '.obj': '3D_MODEL',
  '.3ds': '3D_MODEL',
  '.dae': '3D_MODEL',
  '.gltf': '3D_MODEL',
  '.glb': '3D_MODEL',
  '.fbx': '3D_MODEL',
  '.citygml': 'CITYGML',
  '.gml': 'CITYGML',
  '.kml': 'KML',
  '.kmz': 'KML',
  '.geojson': 'GEOJSON',
  '.czml': 'CZML',
  '.tif': 'RASTER_IMAGERY',
  '.tiff': 'RASTER_IMAGERY',
  '.geotiff': 'RASTER_IMAGERY',
  '.jpg': 'RASTER_IMAGERY',
  '.jpeg': 'RASTER_IMAGERY',
  '.png': 'RASTER_IMAGERY'
}

const sourceTypeToAssetType = {
  'POINT_CLOUD': '3DTILES',
  '3D_MODEL': '3DTILES',
  'CITYGML': '3DTILES',
  'KML': '3DTILES',
  'GEOJSON': 'GEOJSON',
  'CZML': 'CZML',
  'RASTER_IMAGERY': 'IMAGERY',
  'RASTER_TERRAIN': 'TERRAIN'
}

function getSourceType(filename) {
  const ext = '.' + filename.split('.').pop().toLowerCase()
  return sourceTypeMap[ext] || null
}

async function uploadToIon(file) {
  const ext = '.' + file.name.split('.').pop().toLowerCase()
  const sourceType = getSourceType(file.name)
  if (!sourceType) {
    log(`不支持上传的文件格式: ${ext}`, 'error')
    return
  }

  isUploading.value = true

  const uploadEntry = {
    id: Date.now(),
    name: file.name,
    size: file.size,
    status: 'creating',
    percent: 0,
    file,
    assetId: null
  }
  uploadQueue.value.push(uploadEntry)
  const idx = uploadQueue.value.length - 1

  log(`[${file.name}] 步骤 1/4: 在 Cesium Ion 上创建 Asset...`, 'info')

  try {
    const token = Cesium.Ion.defaultAccessToken
    const assetType = sourceTypeToAssetType[sourceType] || '3DTILES'
    const postBody = {
      name: file.name.replace(/\.[^/.]+$/, ''),
      description: `通过 REST API 上传: ${file.name}`,
      type: assetType,
      options: {
        sourceType
      }
    }

    const createResp = await fetch('https://api.cesium.com/v1/assets', {
      method: 'POST',
      headers: {
        'Authorization': `Bearer ${token}`,
        'Content-Type': 'application/json'
      },
      body: JSON.stringify(postBody)
    })

    if (!createResp.ok) {
      const errText = await createResp.text()
      if (createResp.status === 404 && errText.includes('ResourceNotFound')) {
        throw new Error(`创建 Asset 失败: 当前 Token 缺少 assets:write 权限。请前往 https://cesium.com/ion/tokens 创建一个包含 assets:write 作用域的新 Token`)
      }
      throw new Error(`创建 Asset 失败: ${createResp.status} ${errText}`)
    }

    const createData = await createResp.json()
    const assetId = createData.assetMetadata.id
    const uploadLoc = createData.uploadLocation
    const onComplete = createData.onComplete

    uploadQueue.value[idx].assetId = assetId
    uploadQueue.value[idx].status = 'uploading'
    log(`[${file.name}] 步骤 2/4: 上传文件到 S3 (Asset ${assetId})...`, 'info')

    const s3Client = new S3Client({
      region: 'us-east-1',
      endpoint: uploadLoc.endpoint,
      credentials: {
        accessKeyId: uploadLoc.accessKey,
        secretAccessKey: uploadLoc.secretAccessKey,
        sessionToken: uploadLoc.sessionToken
      }
    })

    const fileBuffer = new Uint8Array(await file.arrayBuffer())

    const command = new PutObjectCommand({
      Bucket: uploadLoc.bucket,
      Key: uploadLoc.prefix + file.name,
      Body: fileBuffer
    })

    await s3Client.send(command)

    uploadQueue.value[idx].percent = 100
    log(`[${file.name}] 步骤 3/4: 通知 Cesium Ion 上传完成...`, 'info')

    const completeResp = await fetch(onComplete.url, {
      method: onComplete.method || 'POST',
      headers: {
        'Authorization': `Bearer ${token}`,
        'Content-Type': 'application/json'
      },
      body: JSON.stringify(onComplete.fields || {})
    })

    if (!completeResp.ok) {
      log(`[${file.name}] 通知完成失败: ${completeResp.status}`, 'warn')
    }

    uploadQueue.value[idx].status = 'processing'
    log(`[${file.name}] Asset ${assetId} 正在处理中，开始轮询状态...`, 'info')

    pollUploadStatus(file.name, assetId, idx)
  } catch (err) {
    log(`[${file.name}] 上传失败: ${err.message}`, 'error')
    console.error(err)
    if (uploadQueue.value[idx]) {
      uploadQueue.value[idx].status = 'error'
    }
    const failedAssetId = uploadQueue.value[idx]?.assetId
    if (failedAssetId) {
      log(`[${file.name}] 正在清理: 删除已创建的 Asset ${failedAssetId}...`, 'warn')
      await deleteAsset(failedAssetId)
    }
  } finally {
    isUploading.value = false
  }
}

async function deleteAsset(assetId) {
  try {
    const token = Cesium.Ion.defaultAccessToken
    const resp = await fetch(`https://api.cesium.com/v1/assets/${assetId}`, {
      method: 'DELETE',
      headers: { 'Authorization': `Bearer ${token}` }
    })
    if (resp.ok) {
      log(`Asset ${assetId} 已删除`, 'info')
    } else {
      log(`删除 Asset ${assetId} 失败: ${resp.status}`, 'warn')
    }
  } catch (e) {
    log(`删除 Asset ${assetId} 出错: ${e.message}`, 'warn')
  }
}

async function pollUploadStatus(name, assetId, queueIdx) {
  const token = Cesium.Ion.defaultAccessToken
  const maxAttempts = 120

  for (let i = 0; i < maxAttempts; i++) {
    await new Promise(resolve => setTimeout(resolve, 5000))

    try {
      const resp = await fetch(`https://api.cesium.com/v1/assets/${assetId}`, {
        headers: { 'Authorization': `Bearer ${token}` }
      })

      if (!resp.ok) continue

      const data = await resp.json()
      const status = data.status
      const percent = data.percentComplete || 0

      if (uploadQueue.value[queueIdx]) {
        uploadQueue.value[queueIdx].status = status === 'COMPLETE' ? 'completed' : status === 'ERROR' || status === 'DATA_ERROR' ? 'error' : 'processing'
        uploadQueue.value[queueIdx].percent = percent
      }

      if (status === 'COMPLETE') {
        log(`[${name}] Asset ${assetId} 处理完成！`, 'success')
        uploadHistory.value.push({
          id: assetId,
          name: name.replace(/\.[^/.]+$/, ''),
          time: new Date().toLocaleString('zh-CN'),
          size: uploadQueue.value[queueIdx]?.size || 0
        })
        log('正在刷新资产列表并加载上传的数据...', 'info')
        await listIonAssets()
        await loadTileset(assetId, name.replace(/\.[^/.]+$/, ''))
        return
      }

      if (status === 'ERROR' || status === 'DATA_ERROR') {
        log(`[${name}] Asset ${assetId} 处理失败 (${status})`, 'error')
        return
      }
    } catch (e) {
      log(`[${name}] 轮询状态出错: ${e.message}`, 'warn')
    }
  }

  log(`[${name}] Asset ${assetId} 轮询超时`, 'warn')
}

async function listIonAssets() {
  ionAssetsLoading.value = true
  log('正在获取 Cesium Ion Assets 列表...', 'info')

  try {
    const response = await fetch('https://api.cesium.com/v1/assets', {
      headers: {
        'Authorization': `Bearer ${Cesium.Ion.defaultAccessToken}`
      }
    })

    if (!response.ok) {
      throw new Error(`API 请求失败: ${response.status} ${response.statusText}`)
    }

    const data = await response.json()
    const defaultAssetIds = [1, 2, 3, 4, 96188, 2275207, 3830182, 3830183, 3830184, 3830185, 3830186]
    ionAssets.value = (data.items || []).filter(
      item => (item.type === '3DTILES' || item.type === 'TERRAIN' || item.type === 'IMAGERY')
        && !defaultAssetIds.includes(item.id)
    )

    log(`获取到 ${ionAssets.value.length} 个可用资产`, 'success')
  } catch (err) {
    log(`获取 Assets 列表失败: ${err.message}`, 'error')
    console.error(err)
    ionAssets.value = []
  } finally {
    ionAssetsLoading.value = false
  }
}

async function loadTileset(assetId, assetName) {
  if (!viewer) return
  tilesetLoading.value = true
  log(`正在加载 Cesium Ion 3D Tiles (Asset ${assetId})...`, 'info')

  try {
    const tileset = await Cesium.Cesium3DTileset.fromIonAssetId(assetId);

    if (!tileset) {
      log('3D Tiles 返回为空', 'error')
      return
    }

    viewer.scene.primitives.add(tileset)

    await tileset.readyPromise

    const center = tileset.boundingSphere.center
    const centerMag = Cesium.Cartesian3.magnitude(center)
    log(`Tileset 半径: ${tileset.boundingSphere.radius.toFixed(2)}m, 中心模长: ${centerMag.toFixed(2)}`, 'info')

    if (centerMag < 1000000) {
      log('检测到未地理配准的 3D Tiles（中心接近原点），应用 ENU 本地变换', 'warn')
      tileset.modelMatrix = enuMatrix
      dataBoundingSphere = tileset.boundingSphere
    } else {
      log('检测到已地理配准的 3D Tiles，保持原始坐标', 'info')
      dataBoundingSphere = tileset.boundingSphere
    }

    try {
      tileset.pointCloudShading = new Cesium.PointCloudShading({
        attenuation: false,
        geometricErrorScale: 1.0,
        maximumAttenuation: 0
      })
    } catch (e) {
      log('设置 pointCloudShading 失败（可能非点云 tileset）', 'warn')
    }

    tileset.maximumScreenSpaceError = 64

    const tsName = assetName || `Asset ${assetId}`
    tilesets.value.push({
      assetId,
      name: tsName,
      primitive: tileset,
      visible: true,
      boundingSphere: tileset.boundingSphere
    })

    log(`3D Tiles ${tsName} 加载成功`, 'success')

    // 将激活的裁剪应用到新加载的 tileset
    applyClipPolygonCollection()

    viewer.camera.flyToBoundingSphere(tileset.boundingSphere, {
      duration: 2.0,
      offset: new Cesium.HeadingPitchRange(
        Cesium.Math.toRadians(0),
        Cesium.Math.toRadians(-30),
        tileset.boundingSphere.radius * 2
      )
    })
    log('相机已飞向数据范围', 'info')
  } catch (err) {
    log(`3D Tiles 加载失败: ${err.message}`, 'error')
    console.error(err)
  } finally {
    tilesetLoading.value = false
  }
}


function flyTo(view) {
  if (!viewer) return

  if (view === 'data' && dataBoundingSphere) {
    viewer.camera.flyToBoundingSphere(dataBoundingSphere, {
      duration: 1.5,
      offset: new Cesium.HeadingPitchRange(
        Cesium.Math.toRadians(0),
        Cesium.Math.toRadians(-60),
        dataBoundingSphere.radius * 3
      )
    })
    log('已聚焦到数据范围', 'info')
    return
  }

  const center = dataBoundingSphere ? dataBoundingSphere.center : enuOrigin
  const radius = dataBoundingSphere ? Math.max(dataBoundingSphere.radius * 3, 500) : 1000

  const views = {
    top: {
      destination: new Cesium.Cartesian3(center.x, center.y, center.z + radius),
      orientation: { heading: 0, pitch: 0, roll: 0 }
    },
    perspective: {
      destination: new Cesium.Cartesian3(center.x + radius * 0.7, center.y + radius * 0.7, center.z + radius * 0.4),
      orientation: { heading: Cesium.Math.toRadians(45), pitch: Cesium.Math.toRadians(-25), roll: 0 }
    }
  }

  const v = views[view]
  if (v) {
    viewer.camera.flyTo(v)
    log(`已切换到${view === 'top' ? '俯视' : '透视'}图`, 'info')
  }
}

function toggleOrbit() {
  if (isOrbiting.value) {
    stopOrbit()
  } else {
    startOrbit()
  }
}

function toggleTerrain() {
  terrainEnabled.value = !terrainEnabled.value
  if (terrainEnabled.value) {
    viewer.scene.setTerrain(worldTerrain)
    log('地形已显示', 'info')
  } else {
    viewer.scene.setTerrain(flatTerrain)
    log('地形已隐藏（底图保留）', 'info')
  }
}

function startOrbit() {
  if (!viewer || !dataBoundingSphere) return

  isOrbiting.value = true
  const center = dataBoundingSphere.center
  const radius = Math.max(dataBoundingSphere.radius * 3, 1000)

  viewer.camera.lookAt(center, new Cesium.Cartesian3(0, 0, radius))

  let angle = 0
  const speed = 0.002

  orbitTimer = setInterval(() => {
    if (!viewer || !dataBoundingSphere) {
      stopOrbit()
      return
    }
    angle += speed
    const x = radius * Math.sin(angle)
    const y = radius * Math.cos(angle)
    const z = radius * 0.3 * Math.sin(angle * 0.5)
    viewer.camera.lookAt(dataBoundingSphere.center, new Cesium.Cartesian3(x, y, z))
    viewer.camera.lookAtTransform(Cesium.Matrix4.IDENTITY)
  }, 16)
  log('环绕漫游已启动', 'info')
}

function stopOrbit() {
  isOrbiting.value = false
  if (orbitTimer) {
    clearInterval(orbitTimer)
    orbitTimer = null
  }
  log('环绕漫游已停止', 'info')
}

// ── 多边形裁剪 ──

function handleClipSubLayerToggle(id, visible) {
  const isIn = id.endsWith('-in')
  const clipId = id.replace(/^clip-/, '').replace(/-(in|out)$/, '')
  const cr = clipRegions.value.find(r => r.id === clipId)
  if (!cr) return

  cr.enabled = visible
  if (visible) {
    cr.inverse = isIn
  }
  applyClipPolygonCollection()
  log(visible
    ? (cr.inverse ? `${cr.name}: 保留内部` : `${cr.name}: 挖孔（保留外部）`)
    : `${cr.name}: 裁剪已禁用`, 'info')
}

function startClipDrawing() {
  if (!viewer) return
  if (isDrawingClip.value) return
  isDrawingClip.value = true
  currentClipPoints.value = []
  log('裁剪绘制: 左键点击添加点，右键完成多边形（至少3个点）', 'info')

  clipDrawHandler = new Cesium.ScreenSpaceEventHandler(viewer.scene.canvas)

  clipDrawHandler.setInputAction(function (movement) {
    const cartesian = viewer.scene.pickPosition(movement.position)
    if (!Cesium.defined(cartesian)) {
      // 若 pickPosition 失败，用 camera.pickEllipsoid 兜底
      const ray = viewer.camera.getPickRay(movement.position)
      const ellipsoidPoint = viewer.scene.globe.ellipsoid.cartographicToCartesian(
        viewer.scene.camera.pickEllipsoid(movement.position) || Cesium.Cartographic.ZERO
      )
      if (Cesium.defined(ellipsoidPoint)) {
        currentClipPoints.value.push(Cesium.Cartesian3.clone(ellipsoidPoint))
      }
      return
    }
    currentClipPoints.value.push(Cesium.Cartesian3.clone(cartesian))
    updateClipPreview()
    log(`已选择点 #${currentClipPoints.value.length}`, 'info')
  }, Cesium.ScreenSpaceEventType.LEFT_CLICK)

  clipDrawHandler.setInputAction(function () {
    finishClipDrawing()
  }, Cesium.ScreenSpaceEventType.RIGHT_CLICK)
}

function updateClipPreview() {
  // 移除旧预览
  if (clipPreviewPrimitive) {
    viewer.scene.primitives.remove(clipPreviewPrimitive)
    clipPreviewPrimitive = null
  }
  const pts = currentClipPoints.value
  if (pts.length < 2) return

  // 绘制多边形轮廓线
  const polyPositions = [...pts, pts[0]] // 闭合
  const polyGeometry = new Cesium.PolylineGeometry({
    positions: polyPositions,
    width: 3
  })

  clipPreviewPrimitive = viewer.scene.primitives.add(
    new Cesium.Primitive({
      geometryInstances: new Cesium.GeometryInstance({ geometry: polyGeometry }),
      appearance: new Cesium.PolylineMaterialAppearance({
        material: Cesium.Material.fromType('Color', {
          color: Cesium.Color.ORANGERED
        }),
        translucent: false
      }),
      asynchronous: false
    })
  )
}

function finishClipDrawing() {
  if (!clipDrawHandler) return
  clipDrawHandler.destroy()
  clipDrawHandler = null

  const pts = currentClipPoints.value
  if (pts.length < 3) {
    log('裁剪多边形需要至少 3 个点', 'warn')
    cancelClipDrawing()
    return
  }

  isDrawingClip.value = false

  // 将世界坐标转为经纬度数组
  const lonLatArray = []
  for (const p of pts) {
    const carto = Cesium.Cartographic.fromCartesian(p)
    lonLatArray.push(Cesium.Math.toDegrees(carto.longitude))
    lonLatArray.push(Cesium.Math.toDegrees(carto.latitude))
  }

  // 创建 ClippingPolygon（API 需要 WGS84 经纬度坐标）
  const polygonPositions = Cesium.Cartesian3.fromDegreesArray(lonLatArray)
  const clippingPolygon = new Cesium.ClippingPolygon({
    positions: polygonPositions
  })

  const polygonCollection = new Cesium.ClippingPolygonCollection({
    polygons: [clippingPolygon],
    inverse: false
  })

  const cr = {
    id: `clip-${Date.now()}`,
    name: `裁剪区域 ${clipRegions.value.length + 1}`,
    points: pts.map(p => Cesium.Cartesian3.clone(p)),
    lonLatArray: lonLatArray.slice(), // 保存原始经纬度对，用于重建
    polygonCollection,
    inverse: false,
    enabled: true
  }
  clipRegions.value.push(cr)

  // 清理预览
  if (clipPreviewPrimitive) {
    viewer.scene.primitives.remove(clipPreviewPrimitive)
    clipPreviewPrimitive = null
  }

  // 如果没有指定裁剪目标且存在 tileset，自动选择第一个 tileset
  if (!clipTargetTilesetId.value && tilesets.value.length > 0) {
    clipTargetTilesetId.value = tilesets.value[0].assetId
    log(`自动选择裁剪目标: ${tilesets.value[0].name}`, 'info')
  }

  // 应用到裁剪目标
  applyClipPolygonCollection()
  log(`裁剪区域「${cr.name}」已创建（${pts.length} 个点），左键挖孔，切换保留内部可看另一部分`, 'success')
}

function cancelClipDrawing() {
  if (clipDrawHandler) {
    clipDrawHandler.destroy()
    clipDrawHandler = null
  }
  isDrawingClip.value = false
  currentClipPoints.value = []
  if (clipPreviewPrimitive) {
    viewer.scene.primitives.remove(clipPreviewPrimitive)
    clipPreviewPrimitive = null
  }
  log('裁剪绘制已取消', 'info')
}

function applyClipPolygonCollection() {
  const activeClips = clipRegions.value.filter(cr => cr.enabled)

  // 如果没有激活的裁剪区域或没有指定目标 tileset，清除所有 tileset 的裁剪
  if (activeClips.length === 0 || !clipTargetTilesetId.value) {
    for (const ts of tilesets.value) {
      if (ts.primitive.clippingPolygons) {
        ts.primitive.clippingPolygons.enabled = false
      }
    }
    return
  }

  // 只裁剪指定的目标 tileset
  const active = activeClips[activeClips.length - 1]
  const positions = Cesium.Cartesian3.fromDegreesArray(active.lonLatArray)
  const clippingPolygon = new Cesium.ClippingPolygon({
    positions: positions
  })
  const freshCollection = new Cesium.ClippingPolygonCollection({
    polygons: [clippingPolygon],
    inverse: active.inverse,
    enabled: true
  })
  active.polygonCollection = freshCollection

  for (const ts of tilesets.value) {
    if (ts.assetId === clipTargetTilesetId.value) {
      ts.primitive.clippingPolygons = freshCollection
    } else {
      // 非目标 tileset 清除裁剪
      if (ts.primitive.clippingPolygons) {
        ts.primitive.clippingPolygons.enabled = false
      }
    }
  }
}

function setClipTarget(assetId) {
  clipTargetTilesetId.value = assetId
  selectedLayerId.value = `tileset-${assetId}`
  applyClipPolygonCollection()
  const ts = tilesets.value.find(t => t.assetId === assetId)
  log(`裁剪目标已设为: ${ts ? ts.name : 'Asset ' + assetId}`, 'info')
}

function removeClipRegion(clipId) {
  const idx = clipRegions.value.findIndex(cr => cr.id === clipId)
  if (idx === -1) return
  clipRegions.value.splice(idx, 1)
  applyClipPolygonCollection()
  log(`已删除裁剪区域`, 'info')
}

function toggleClipInverse(clipId) {
  const cr = clipRegions.value.find(r => r.id === clipId)
  if (!cr) return
  cr.inverse = !cr.inverse
  applyClipPolygonCollection()
  log(cr.inverse ? `${cr.name}: 切换为保留内部` : `${cr.name}: 切换为挖孔（保留外部）`, 'info')
}

// ── 空间量测 ──

function startMeasure() {
  if (!viewer || isMeasuring.value) return
  isMeasuring.value = true
  log('量测模式: 左键点击添加测量点，右键完成', 'info')

  measurePickHandler = new Cesium.ScreenSpaceEventHandler(viewer.scene.canvas)

  measurePickHandler.setInputAction(function (movement) {
    const cartesian = viewer.scene.pickPosition(movement.position)
    if (!Cesium.defined(cartesian)) {
      const ellipsoidPoint = viewer.scene.camera.pickEllipsoid(movement.position)
      if (!ellipsoidPoint) return
      const carto = Cesium.Cartographic.fromCartesian(ellipsoidPoint)
      const height = carto.height || 0
      const pos = Cesium.Cartesian3.fromDegrees(
        Cesium.Math.toDegrees(carto.longitude),
        Cesium.Math.toDegrees(carto.latitude),
        height
      )
      if (pos) {
        addMeasurePoint(pos)
      }
      return
    }
    addMeasurePoint(cartesian)
  }, Cesium.ScreenSpaceEventType.LEFT_CLICK)

  measurePickHandler.setInputAction(function () {
    stopMeasure()
  }, Cesium.ScreenSpaceEventType.RIGHT_CLICK)
}

function addMeasurePoint(cartesian) {
  const pts = measurePoints.value
  pts.push(cartesian)

  // 在点位处添加一个点标记 + 标签
  const pointEntity = viewer.entities.add({
    position: cartesian,
    point: {
      pixelSize: 10,
      color: Cesium.Color.YELLOW,
      outlineColor: Cesium.Color.WHITE,
      outlineWidth: 2,
      heightReference: Cesium.HeightReference.NONE
    },
    label: {
      text: `P${pts.length}`,
      font: '12px sans-serif',
      fillColor: Cesium.Color.WHITE,
      backgroundColor: new Cesium.Color(0, 0, 0, 0.6),
      backgroundPadding: new Cesium.Cartesian2(4, 4),
      pixelOffset: new Cesium.Cartesian2(0, -20),
      heightReference: Cesium.HeightReference.NONE
    }
  })
  measureEntities.value.push(pointEntity)

  // 如果有 >= 2 个点，在最后一个点和前一个点之间画连线 + 距离标签
  if (pts.length >= 2) {
    const prev = pts[pts.length - 2]
    const curr = pts[pts.length - 1]

    const lineEntity = viewer.entities.add({
      polyline: {
        positions: [prev, curr],
        width: 2,
        material: Cesium.Color.YELLOW,
        clampToGround: false
      }
    })
    measureEntities.value.push(lineEntity)

    // 计算距离
    const dist = Cesium.Cartesian3.distance(prev, curr)
    const distText = dist >= 1000
      ? (dist / 1000).toFixed(2) + ' km'
      : dist.toFixed(2) + ' m'

    // 在连线中点添加距离标签
    const mid = Cesium.Cartesian3.midpoint(prev, curr, new Cesium.Cartesian3())
    const labelEntity = viewer.entities.add({
      position: mid,
      label: {
        text: distText,
        font: '13px sans-serif',
        fillColor: Cesium.Color.YELLOW,
        backgroundColor: new Cesium.Color(0, 0, 0, 0.7),
        backgroundPadding: new Cesium.Cartesian2(6, 4),
        pixelOffset: new Cesium.Cartesian2(0, 0),
        heightReference: Cesium.HeightReference.NONE,
        style: Cesium.LabelStyle.FILL_AND_OUTLINE,
        outlineWidth: 2,
        outlineColor: Cesium.Color.BLACK
      }
    })
    measureEntities.value.push(labelEntity)

    // 同时累计总长度
    let total = 0
    for (let i = 1; i < pts.length; i++) {
      total += Cesium.Cartesian3.distance(pts[i - 1], pts[i])
    }
    const totalText = total >= 1000
      ? `总长: ${(total / 1000).toFixed(2)} km`
      : `总长: ${total.toFixed(2)} m`

    // 更新最后一个点的 label 显示总长
    pointEntity.label.text = `P${pts.length}\n${totalText}`
  }

  log(`测量点 #${pts.length}`, 'info')
}

function stopMeasure() {
  if (measurePickHandler) {
    measurePickHandler.destroy()
    measurePickHandler = null
  }
  isMeasuring.value = false
  log('量测完成', 'info')
}

function clearMeasurement() {
  stopMeasure()
  // 移除所有测量实体
  for (const entity of measureEntities.value) {
    viewer.entities.remove(entity)
  }
  measureEntities.value = []
  measurePoints.value = []
  log('已清除所有测量标记', 'info')
}
</script>

<style>
/* ── App Shell ── */
#cesiumContainer {
  width: 100%;
  height: 100vh;
  position: fixed;
  top: 0;
  left: 0;
  z-index: 0;
}

/* ── Cesium widget overrides ── */
.cesium-viewer-bottom {
  display: none !important;
}

.cesium-widget-credits {
  display: none !important;
}

.cesium-viewer .cesium-widget-credits {
  display: none !important;
}

.cesium-viewer,
.cesium-widget {
  background: #0B0D14;
}

/* ── Scrollbar ── */
::-webkit-scrollbar {
  width: 4px;
}
::-webkit-scrollbar-track {
  background: transparent;
}
::-webkit-scrollbar-thumb {
  background: rgba(108, 142, 239, 0.25);
  border-radius: 2px;
}
::-webkit-scrollbar-thumb:hover {
  background: rgba(108, 142, 239, 0.4);
}

/* ── 鼠标坐标显示 ── */
.cursor-coord {
  position: fixed;
  bottom: 40px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 9999;
  display: flex;
  gap: 16px;
  padding: 6px 18px;
  background: rgba(0, 0, 0, 0.8);
  backdrop-filter: blur(8px);
  -webkit-backdrop-filter: blur(8px);
  border: 1px solid rgba(232, 237, 245, 0.12);
  border-radius: 8px;
  font-family: 'JetBrains Mono', monospace;
  font-size: 12px;
  color: #E8EDF5;
  pointer-events: none;
  white-space: nowrap;
}
.coord-item {
  color: var(--accent-teal, #38D9A9);
}
.coord-item + .coord-item {
  color: var(--accent-blue, #6C8EEF);
}
.coord-item + .coord-item + .coord-item {
  color: var(--accent-coral, #F9735C);
}
</style>
