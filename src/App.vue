<template>
  <DashboardScreen
    :cloud="defaultCloud" :loading="defaultCloudLoading" :error="defaultCloudError"
    :date="dateText" :time="timeText" :data-mode="isDataMode" :layers="layers"
    :selected-layer-id="selectedLayerId"
    :fps="perfStats.fps" :frame-ms="perfStats.frameMs" :tool-active="anyToolActive"
    :measurement="measurementSummary"
    :registration-preview="!!appliedRegistrationId"
    :active-tool="isMeasuring ? 'measure' : isDrawingClip ? 'clip' : isVolumeMeasuring ? 'volume' : ''"
    :active-panel="pointCloudInfoVisible ? 'info' : panelVisible ? 'layers' : 'overview'"
    @action="handleDashboardAction" @view="setDashboardView"
    @toggle-layer="handleToggleLayer" @select-layer="onSelectLayer"
  >
    <template #scene><div id="cesiumContainer" ref="cesiumContainer"></div></template>
  </DashboardScreen>

  <ControlPanel v-show="panelVisible" class="dashboard-layer-panel"
    :layers="layers"
    :is-loading="isLoading"
    :upload-queue="uploadQueue"
    :uploading="isUploading"
    :perf-stats="perfStats"
    :clip-regions="clipRegions"
    :clip-target-tileset-id="clipTargetTilesetId"
    :tilesets="tilesets"
    :selected-layer-id="selectedLayerId"
    @toggle="panelVisible = !panelVisible"
    @select-layer="onSelectLayer"
    @remove-clip-region="removeClipRegion"
    @toggle-clip-inverse="toggleClipInverse"
    @set-clip-target="setClipTarget"
    @toggle-layer="handleToggleLayer"
    @delete-layer="handleDeleteLayer"
    @zoom-to-layer="handleZoomToLayer"
    @show-layer-props="handleShowLayerProps"
    @update-layer-point-size="handleUpdateLayerPointSize"
  />

  <!-- ── 模式切换过渡遮罩 ── -->
  <div v-if="modeTransitioning" class="mode-transition"></div>

  <LogBar ref="logBarRef" :logs="logs" />

  <input ref="fileInputRef" type="file"
    accept=".las,.laz,.pcd,.ply,.xyz,.txt,.csv,.obj,.glb,.zip,.tif,.tiff,.geotiff"
    @change="onFileSelectAndUpload" hidden :disabled="isUploading" />

  <LocalAssets v-if="assetPanelVisible" :assets="localAssets" :loading="localAssetsLoading"
    :error="localAssetsError" :jobs="uploadQueue" :uploading="isUploading" v-model:unit="uploadUnit"
    @close="assetPanelVisible = false" @refresh="listLocalAssets" @choose-file="fileInputRef?.click()"
    @load="loadLocalAsset" @remove="removeLocalAsset" />

  <RegistrationPanel v-if="registrationVisible" :assets="localAssets" :history="registrationHistory"
    :job="registrationJob" :busy="registrationBusy" :loading="localAssetsLoading"
    :applying="registrationApplying" :applied-id="appliedRegistrationId" :error="registrationError"
    @close="registrationVisible = false" @refresh="refreshRegistrations" @start="startRegistration"
    @select="selectRegistration" @apply="applyRegistration" @reset="resetRegistrationPreview" />

  <GoafVolumePanel v-show="goafVolumeVisible" :visible="goafVolumeVisible"
    :selected-asset-id="selectedLayerId?.startsWith('tileset-') ? Number(selectedLayerId.slice(8)) : undefined"
    @close="goafVolumeVisible = false" @load="loadLocalAsset" />

  <!-- ── 设置弹出面板 ── -->
  <div v-if="settingsPanelVisible" class="settings-panel">
    <div class="settings-panel-header">
      <span class="settings-panel-title">设置</span>
      <button class="settings-panel-close" @click="settingsPanelVisible = false" title="关闭">✕</button>
    </div>
    <div class="settings-panel-section">
      <div class="settings-panel-subtitle">ENU 原点设置</div>
      <div class="settings-panel-enu">
        <div class="settings-panel-enu-row">
          <label class="settings-panel-enu-label">经度 (Lon)</label>
          <input class="settings-panel-enu-input" v-model.number="enuInputLon" type="number" step="0.001" placeholder="116.397" />
        </div>
        <div class="settings-panel-enu-row">
          <label class="settings-panel-enu-label">纬度 (Lat)</label>
          <input class="settings-panel-enu-input" v-model.number="enuInputLat" type="number" step="0.001" placeholder="39.908" />
        </div>
        <div class="settings-panel-enu-row">
          <label class="settings-panel-enu-label">高程 (H/m)</label>
          <input class="settings-panel-enu-input" v-model.number="enuInputHeight" type="number" step="1" placeholder="50" />
        </div>
        <button class="settings-panel-apply-btn" @click="applyEnuOrigin">应用原点</button>
      </div>
    </div>
    <div class="settings-panel-section">
      <div class="settings-panel-subtitle">本地场景数据</div>
      <div class="settings-panel-hint">全球视图使用本地椭球底面。需要实景地形时，请从本地数据管理上传 DEM GeoTIFF；当前不连接全球在线地形或影像服务。</div>
    </div>
    <div class="settings-panel-section">
      <div class="settings-panel-subtitle">瓦片显示精度</div>
      <div class="settings-panel-enu">
        <div class="settings-panel-enu-row">
          <label class="settings-panel-enu-label">ScreenSpaceError</label>
          <input class="settings-panel-enu-input" v-model.number="mssInput" type="number" step="1" min="1" placeholder="1" />
        </div>
        <div class="settings-panel-hint">数值越小瓦片越细致，值越大越省性能</div>
        <button class="settings-panel-apply-btn" @click="applyMaxScreenSpaceError">应用精度</button>
      </div>
    </div>
  </div>

  <!-- ── 体积计算面板 ── -->
  <div v-if="isVolumeMeasuring || volumeResult" class="volume-panel">
    <div class="volume-panel-header">
      <span class="volume-panel-title">体积计算</span>
      <button class="volume-panel-close" @click="clearVolumeMeasure" title="清除">✕</button>
    </div>
    <div class="volume-panel-row">
      <label class="volume-panel-label">基准高度 (m)</label>
      <input class="volume-panel-input" v-model.number="volumeBaseHeight" type="number" step="0.1" />
    </div>
    <template v-if="volumeResult">
      <div class="volume-panel-stat">面积: <b>{{ formatArea(volumeResult.area) }}</b></div>
      <div class="volume-panel-stat">体积: <b>{{ formatVolume(volumeResult.volume) }}</b></div>
      <div class="volume-panel-stat">顶点均高: <b>{{ volumeResult.avgHeight.toFixed(2) }} m</b></div>
      <div class="volume-panel-hint">体积 = 多边形表面与基准高度平面之间的土方量</div>
    </template>
    <div v-else class="volume-panel-hint">左键沿表面添加顶点（至少 3 个），右键完成</div>
  </div>

  <PointCloudInfo class="dashboard-info-panel" v-if="pointCloudInfoVisible" :default-cloud="defaultCloud"
    :default-loading="defaultCloudLoading" :default-error="defaultCloudError"
    @reload-default="reloadCurrentCloud" @close="pointCloudInfoVisible = false" />

</template>

<script setup>
import { ref, computed, watch, onMounted, onUnmounted, markRaw } from 'vue'
import * as Cesium from 'cesium'
import { fromArrayBuffer } from 'geotiff'
import { LASLoader } from '@loaders.gl/las'
import { load } from '@loaders.gl/core'
import 'cesium/Build/Cesium/Widgets/widgets.css'
import ControlPanel from './components/ControlPanel.vue'
import LogBar from './components/LogBar.vue'
import PointCloudInfo from './components/PointCloudInfo.vue'
import DashboardScreen from './components/DashboardScreen.vue'
import LocalAssets from './components/LocalAssets.vue'
import RegistrationPanel from './components/RegistrationPanel.vue'
import GoafVolumePanel from './components/GoafVolumePanel.vue'
import { backendJson, uploadLocalFile } from './services/localBackend.js'
import { validateUploadSize } from './services/uploadLimits.js'
import { createPlanarClipVolume, createPlanarClipCollection } from './utils/planarClipping.js'
import { sourceCenterMeters, pointCloudModelMatrix } from './utils/pointCloudPlacement.js'
import { outlierRatioText } from './utils/outlierMetrics.js'

const cesiumContainer = ref(null)
const logs = ref([])
const logBarRef = ref(null)
const pointCloudInfoVisible = ref(false)
const defaultCloud = ref(null)
const defaultCloudLoading = ref(false)
const defaultCloudError = ref('')
const pointCloudIsDefault = ref(false)
let defaultCloudController = null

// ── 大屏时钟 ──
const now = ref(new Date())
let clockTimer = null

// ── 性能监控 ──
const perfStats = ref({
  fps: 0,
  frameMs: '0.0',
  tilesLoaded: 0,
  tilesVisible: 0,
  memoryMB: '0.0',
  points: 0
})
let perfFrameCount = 0
let perfAccumMs = 0
let perfLastSample = 0
let perfLastFrame = 0

/** 每帧累加统计，每 1 秒输出一次性能指标（挂在 postRender 上） */
function updatePerfEachFrame() {
  if (!viewer) return
  const nowMs = performance.now()
  const delta = perfLastFrame ? nowMs - perfLastFrame : 0
  perfLastFrame = nowMs
  perfFrameCount++
  perfAccumMs += delta

  const elapsed = nowMs - perfLastSample
  if (elapsed < 1000) return

  const fps = Math.round((perfFrameCount * 1000) / Math.max(perfAccumMs, 1))
  const frameMs = (perfAccumMs / Math.max(perfFrameCount, 1)).toFixed(1)

  // 汇总所有已加载 3D Tiles 的瓦片数与内存占用
  // 注意：tileset.tilesLoaded 是布尔值（是否全部加载完成），瓦片数量要从 tileset.statistics 读取
  let tilesLoaded = 0
  let tilesVisible = 0
  let memory = 0
  let tilePoints = 0
  for (const ts of tilesets.value) {
    const p = ts.primitive
    if (!p) continue
    const stats = p.statistics
    if (stats) {
      if (typeof stats.numberOfLoadedTilesTotal === 'number') tilesLoaded += stats.numberOfLoadedTilesTotal
      if (typeof stats.selected === 'number') tilesVisible += stats.selected
      if (ts.visible && typeof stats.numberOfPointsSelected === 'number') tilePoints += stats.numberOfPointsSelected
    }
    if (typeof p.totalMemoryUsageInBytes === 'number') memory += p.totalMemoryUsageInBytes
  }

  // 点云渲染点数（文本点云 / LAS / PCD）
  const points = tilePoints + [pointCloudPrimitive, lasPrimitive, pcdPrimitive].reduce(
    (sum, c) => sum + (c ? c.length : 0),
    0
  )

  perfStats.value = {
    fps,
    frameMs,
    tilesLoaded,
    tilesVisible,
    memoryMB: (memory / (1024 * 1024)).toFixed(1),
    points
  }
  perfFrameCount = 0
  perfAccumMs = 0
  perfLastSample = nowMs
}

let viewer = null
let flatTerrain = null
let enuMatrix = null
let enuOrigin = null
let pointCloudDisplayReference = null
let pointCloudPrimitive = null
let demPrimitive = null
let lasPrimitive = null
let pcdPrimitive = null

// 局部模式：按住鼠标中键（滚轮键）拖动，绕数据中心旋转
let middleOrbitHandler = null
// 注意：该 Cesium 版本的 ScreenSpaceEventHandler 不派发鼠标 DRAG 事件，
// 只能自己用 MIDDLE_DOWN + MOUSE_MOVE + MIDDLE_UP 组合实现中键拖拽。
const middleOrbitState = { active: false, lastX: 0, lastY: 0 }
const middleOrbitScratch = {
  offset: new Cesium.Cartesian3(),
  up: new Cesium.Cartesian3(),
  direction: new Cesium.Cartesian3(),
  right: new Cesium.Cartesian3(),
  newPosition: new Cesium.Cartesian3(),
  yawAxis: new Cesium.Cartesian3(),
  pitchAxis: new Cesium.Cartesian3(),
  enu: new Cesium.Matrix4(),
  yawQuaternion: new Cesium.Quaternion(),
  pitchQuaternion: new Cesium.Quaternion(),
  yawMatrix: new Cesium.Matrix3(),
  pitchMatrix: new Cesium.Matrix3()
}

const panelVisible = ref(false)
const pointCloudVisible = ref(true)
const demVisible = ref(true)
const pointCount = ref(0)
const demGrid = ref('')
const pointCloudLoaded = ref(false)
const demLoaded = ref(false)
const isLoading = ref(false)

const lasVisible = ref(true)
const lasLoaded = ref(false)
const lasCount = ref(0)

const pcdVisible = ref(true)
const pcdLoaded = ref(false)
const pcdCount = ref(0)

const tilesets = ref([])
const tilesetLoading = ref(false)

const localAssets = ref([])
const localAssetsError = ref('')
const uploadUnit = ref('m')
const backendController = new AbortController()
const pollTimers = new Set()
const localAssetsLoading = ref(false)
const assetPanelVisible = ref(false)
const registrationVisible = ref(false)
const goafVolumeVisible = ref(false)
const registrationHistory = ref([])
const registrationJob = ref(null)
const registrationBusy = ref(false)
const registrationApplying = ref(false)
const registrationError = ref('')
const appliedRegistrationId = ref(null)
let registrationPollTimer = null

function toggleAssetPanel() {
  assetPanelVisible.value = !assetPanelVisible.value
  // 打开面板时自动拉取一次 Assets 列表
  if (assetPanelVisible.value && localAssets.value.length === 0) {
    listLocalAssets()
  }
}

const uploadQueue = ref([])
const isUploading = ref(false)
const fileInputRef = ref(null)

function triggerFileUpload() {
  if (isUploading.value) return
  assetPanelVisible.value = true
  void listLocalAssets()
}

function onFileSelectAndUpload(e) {
  const file = e.target.files[0]
  if (!file) return
  e.target.value = ''
  uploadToBackend(file)
}


// ── 显示模式（局部模式：仅显示加载的数据） ──
const isDataMode = ref(false)
const modeTransitioning = ref(false)

// ── 对象选择 ──
const selectedLayerId = ref(null)

const DEFAULT_POINT_SIZE = 3
const MIN_POINT_SIZE = 1
const MAX_POINT_SIZE = 20
const localPointSizes = ref({
  'point-cloud': DEFAULT_POINT_SIZE,
  las: DEFAULT_POINT_SIZE,
  pcd: DEFAULT_POINT_SIZE
})

// ── 多边形裁剪状态 ──
const isDrawingClip = ref(false)
const currentClipPoints = ref([])       // 世界坐标 Cartesian3[]
const clipRegions = ref([])             // { id, name, points, volume, inverse, enabled }
const clipTargetTilesetId = ref(null)   // 要裁剪的目标 tileset id，null 时不裁剪任何 tileset
let clipDrawHandler = null
let clipPreviewPrimitive = null
let clipCameraFrozen = false
let clipDrawPlane = null
let clipDrawEye = null

// ── 空间量测 ──
const isMeasuring = ref(false)
const measurePoints = ref([])        // Cartesian3[]
const measureEntities = ref([])      // 创建的 Entity 引用
const measurementSummary = computed(() => {
  let total = 0
  for (let i = 1; i < measurePoints.value.length; i++) {
    total += Cesium.Cartesian3.distance(measurePoints.value[i - 1], measurePoints.value[i])
  }
  return { count: measurePoints.value.length, total }
})
let measurePickHandler = null
let measureMissHintShown = false

// ── 体积计算 ──
const isVolumeMeasuring = ref(false)
const volumePoints = ref([])           // Cartesian3[]
const volumeEntities = ref([])         // 创建的 Entity 引用
const volumeBaseHeight = ref(0)        // 基准高度（椭球高，m）
const volumeResult = ref(null)         // { area, volume, avgHeight }
let volumePickHandler = null
let volumeOutlineEntity = null
let volumeLabelEntity = null

// 任一绘制/测量工具激活时，其它工具栏按钮禁用
const anyToolActive = computed(
  () => isMeasuring.value || isDrawingClip.value || isVolumeMeasuring.value
)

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

// ── 设置面板（ENU 原点） ──
const settingsPanelVisible = ref(false)
const enuInputLon = ref(enuLon.value)
const enuInputLat = ref(enuLat.value)
const enuInputHeight = ref(enuHeight.value)
watch(() => enuLon.value, (v) => { enuInputLon.value = v })
watch(() => enuLat.value, (v) => { enuInputLat.value = v })
watch(() => enuHeight.value, (v) => { enuInputHeight.value = v })

// ── 瓦片显示精度设置（maximumScreenSpaceError） ──
const maxScreenSpaceError = ref(1)
const mssInput = ref(maxScreenSpaceError.value)

function applyMaxScreenSpaceError() {
  const v = parseInt(mssInput.value, 10)
  if (!Number.isFinite(v) || v < 1) {
    mssInput.value = maxScreenSpaceError.value
    return
  }
  maxScreenSpaceError.value = v
  // 应用到已加载的所有 3D Tiles
  for (const ts of tilesets.value) {
    if (ts.primitive) ts.primitive.maximumScreenSpaceError = v
  }
  viewer?.scene?.requestRender?.()
  log(`瓦片显示精度已更新: ScreenSpaceError = ${v}`, 'success')
}

function applyEnuOrigin() {
  const lon = parseFloat(enuInputLon.value)
  const lat = parseFloat(enuInputLat.value)
  const height = parseFloat(enuInputHeight.value)
  if (isNaN(lon) || isNaN(lat) || isNaN(height)) return
  updateEnuOrigin(lon, lat, height)
}

let dataBoundingSphere = null
let pcBoundingSphere = null
let lasBoundingSphere = null
let pcdBoundingSphere = null
let demBoundingSphere = null

function clampPointSize(value) {
  const parsed = Number(value)
  if (!Number.isFinite(parsed)) return DEFAULT_POINT_SIZE
  return Math.min(MAX_POINT_SIZE, Math.max(MIN_POINT_SIZE, parsed))
}

function formatCount(value) {
  return Number(value || 0).toLocaleString('zh-CN')
}

function formatRadius(sphere) {
  return sphere ? `${sphere.radius.toFixed(2)} m` : '--'
}

function getPointSizeForLayer(id) {
  if (id?.startsWith('tileset-')) {
    const assetId = parseInt(id.replace('tileset-', ''))
    const ts = tilesets.value.find(t => t.assetId === assetId)
    return ts?.pointSize ?? DEFAULT_POINT_SIZE
  }
  return localPointSizes.value[id] ?? DEFAULT_POINT_SIZE
}

function setLocalPointSize(id, pointSize) {
  localPointSizes.value = {
    ...localPointSizes.value,
    [id]: clampPointSize(pointSize)
  }
}

function buildAttributes(rows) {
  return rows.filter(row => row.value !== undefined && row.value !== null)
}

function applyPointSizeToCollection(collection, pointSize) {
  if (!collection) return
  const nextSize = clampPointSize(pointSize)
  for (let i = 0; i < collection.length; i++) {
    collection.get(i).pixelSize = nextSize
  }
  viewer?.scene?.requestRender?.()
}

function applyTilesetPointSize(ts) {
  if (!ts?.primitive) return
  try {
    ts.primitive.style = new Cesium.Cesium3DTileStyle({
      pointSize: clampPointSize(ts.pointSize)
    })
    viewer?.scene?.requestRender?.()
  } catch (e) {
    log('设置 3D Tiles 点大小失败（可能非点云 tileset）', 'warn')
  }
}

// 各图层类型对应的标识颜色（用于图层勾选框的勾）
const LAYER_TYPE_COLORS = {
  'point-cloud': '#00757F',
  las: '#2E7D32',
  pcd: '#C05621',
  dem: '#B8860B',
  tileset: '#7B5CD6',
  'clip-out': '#D64545',
  'clip-in': '#D64545'
}

const layers = computed(() => {
  const all = []
  if (pointCloudLoaded.value) {
    const pointSize = getPointSizeForLayer('point-cloud')
    all.push({
      id: 'point-cloud',
      name: pointCloudIsDefault.value ? defaultCloud.value.filename : '点云',
      type: 'pointcloud',
      color: LAYER_TYPE_COLORS['point-cloud'],
      visible: pointCloudVisible.value,
      detail: pointCloudIsDefault.value ? `预览 ${formatCount(pointCount.value)} / 源 ${formatCount(defaultCloud.value.analysis.valid_point_count)} 点` : `${formatCount(pointCount.value)} 点`,
      indent: false,
      canEditPointSize: true,
      pointSize,
      attributes: buildAttributes([
        { label: '类型', value: pointCloudIsDefault.value ? '默认点云' : '文本点云' },
        { label: pointCloudIsDefault.value ? '预览点数' : '点数', value: formatCount(pointCount.value) },
        ...(pointCloudIsDefault.value ? [
          { label: '源文件点数', value: formatCount(defaultCloud.value.analysis.point_count) },
          { label: '有效点数', value: formatCount(defaultCloud.value.analysis.valid_point_count) },
          { label: '离群点比例', value: outlierRatioText(defaultCloud.value.analysis) },
          { label: '主轴跨度', value: `${defaultCloud.value.analysis.principal_axis_span_m.toFixed(2)} m（长度参考）` },
          { label: 'Z 向高差', value: `${defaultCloud.value.analysis.dimensions_m.z.toFixed(2)} m` },
          { label: '展示位置', value: '重心平移至局部原点（非地理定位）' },
          { label: '数据来源', value: defaultCloud.value.is_demo ? '合成演示数据' : 'point_clouds 目录' }
        ] : []),
        { label: '半径', value: formatRadius(pcBoundingSphere) },
        { label: 'Point size', value: `${pointSize}px` }
      ])
    })
  }
  if (lasLoaded.value) {
    const pointSize = getPointSizeForLayer('las')
    all.push({
      id: 'las',
      name: 'LAS',
      type: 'pointcloud',
      color: LAYER_TYPE_COLORS.las,
      visible: lasVisible.value,
      detail: `${formatCount(lasCount.value)} 点`,
      indent: false,
      canEditPointSize: true,
      pointSize,
      attributes: buildAttributes([
        { label: '类型', value: 'LAS 点云' },
        { label: '点数', value: formatCount(lasCount.value) },
        { label: '半径', value: formatRadius(lasBoundingSphere) },
        { label: 'Point size', value: `${pointSize}px` }
      ])
    })
  }
  if (pcdLoaded.value) {
    const pointSize = getPointSizeForLayer('pcd')
    all.push({
      id: 'pcd',
      name: 'PCD',
      type: 'pointcloud',
      color: LAYER_TYPE_COLORS.pcd,
      visible: pcdVisible.value,
      detail: `${formatCount(pcdCount.value)} 点`,
      indent: false,
      canEditPointSize: true,
      pointSize,
      attributes: buildAttributes([
        { label: '类型', value: 'PCD 点云' },
        { label: '点数', value: formatCount(pcdCount.value) },
        { label: '半径', value: formatRadius(pcdBoundingSphere) },
        { label: 'Point size', value: `${pointSize}px` }
      ])
    })
  }
  if (demLoaded.value) {
    all.push({
      id: 'dem',
      name: 'DEM',
      type: 'dem',
      color: LAYER_TYPE_COLORS.dem,
      visible: demVisible.value,
      detail: demGrid.value,
      indent: false,
      canEditPointSize: false,
      attributes: buildAttributes([
        { label: '类型', value: 'DEM 地形' },
        { label: '网格', value: demGrid.value },
        { label: '半径', value: formatRadius(demBoundingSphere) }
      ])
    })
  }
  for (const ts of tilesets.value) {
    const pointSize = ts.pointSize ?? DEFAULT_POINT_SIZE
    all.push({
      id: `tileset-${ts.assetId}`,
      name: ts.name,
      type: 'tileset',
      color: LAYER_TYPE_COLORS.tileset,
      visible: ts.visible,
      detail: `本地数据 #${ts.assetId}`,
      indent: false,
      canEditPointSize: !ts.meshInfo,
      pointSize,
      attributes: buildAttributes([
        { label: '类型', value: '3D Tiles' },
        { label: '本地数据 ID', value: ts.assetId },
        ...(ts.analysis ? [{ label: '源文件点数', value: formatCount(ts.analysis.point_count) },
          { label: '离群点比例', value: outlierRatioText(ts.analysis) },
          { label: '主轴跨度', value: `${ts.analysis.principal_axis_span_m.toFixed(2)} m（长度参考）` }] : []),
        ...(ts.meshInfo ? [{ label:'数据类型',value:'三角网格' }, { label:'顶点数',value:formatCount(ts.meshInfo.vertex_count) },
          { label:'三角面数',value:formatCount(ts.meshInfo.triangle_count) }] : []),
        { label: '半径', value: formatRadius(ts.boundingSphere) },
        { label: 'Point size', value: `${pointSize}px` }
      ])
    })
  }
  // 为每个裁剪区域添加子图层（两部分：segmented/remaining），始终显示在列表中
  for (const cr of clipRegions.value) {
    all.push({
      id: `clip-${cr.id}-out`,
      name: `${cr.name} [保留外部]`,
      type: 'clip-out',
      color: LAYER_TYPE_COLORS['clip-out'],
      visible: cr.enabled && !cr.inverse,
      detail: '保留外部',
      indent: true,
      clipId: cr.id,
      canEditPointSize: false,
      attributes: buildAttributes([
        { label: '类型', value: '裁剪区域' },
        { label: '模式', value: '保留外部' },
        { label: '点数', value: cr.points.length },
        { label: '状态', value: cr.enabled && !cr.inverse ? '启用' : '未启用' }
      ])
    })
    all.push({
      id: `clip-${cr.id}-in`,
      name: `${cr.name} [保留内部]`,
      type: 'clip-in',
      color: LAYER_TYPE_COLORS['clip-in'],
      visible: cr.enabled && cr.inverse,
      detail: '保留内部',
      indent: true,
      clipId: cr.id,
      canEditPointSize: false,
      attributes: buildAttributes([
        { label: '类型', value: '裁剪区域' },
        { label: '模式', value: '保留内部' },
        { label: '点数', value: cr.points.length },
        { label: '状态', value: cr.enabled && cr.inverse ? '启用' : '未启用' }
      ])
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

function handleUpdateLayerPointSize({ id, pointSize }) {
  const nextSize = clampPointSize(pointSize)
  if (id === 'point-cloud') {
    setLocalPointSize(id, nextSize)
    applyPointSizeToCollection(pointCloudPrimitive, nextSize)
  } else if (id === 'las') {
    setLocalPointSize(id, nextSize)
    applyPointSizeToCollection(lasPrimitive, nextSize)
  } else if (id === 'pcd') {
    setLocalPointSize(id, nextSize)
    applyPointSizeToCollection(pcdPrimitive, nextSize)
  } else if (id.startsWith('tileset-')) {
    const assetId = parseInt(id.replace('tileset-', ''))
    const ts = tilesets.value.find(t => t.assetId === assetId)
    if (!ts) return
    ts.pointSize = nextSize
    applyTilesetPointSize(ts)
  }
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
      // 目标 tileset 可能已变化，立即重新应用裁剪（清除旧目标的裁剪状态）
      applyClipPolygonCollection()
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
    // 立即把裁剪迁移到新目标
    applyClipPolygonCollection()
  }
}

/** 根据图层 id 取包围球（点云 / LAS / PCD / DEM / 3D Tiles） */
function getLayerSphere(layerId) {
  if (!layerId) return null
  if (layerId === 'point-cloud') return pcBoundingSphere
  if (layerId === 'las') return lasBoundingSphere
  if (layerId === 'pcd') return pcdBoundingSphere
  if (layerId === 'dem') return demBoundingSphere
  if (layerId.startsWith('tileset-')) {
    const assetId = parseInt(layerId.replace('tileset-', ''))
    const ts = tilesets.value.find(t => t.assetId === assetId)
    return ts?.boundingSphere || null
  }
  return null
}

function handleZoomToLayer({ id }) {
  const sphere = getLayerSphere(id)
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

// ── 日期时间 ──
const dateText = computed(() => {
  const d = now.value
  const weeks = ['星期日', '星期一', '星期二', '星期三', '星期四', '星期五', '星期六']
  return `${d.getFullYear()}年${d.getMonth() + 1}月${d.getDate()}日 ${weeks[d.getDay()]}`
})
const timeText = computed(() => {
  const d = now.value
  const pad = (n) => String(n).padStart(2, '0')
  return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
})

onMounted(async () => {
  Cesium.Ion.defaultAccessToken = ''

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
    fullscreenButton: false,
    shouldAnimate: false,
    baseLayer: false,
    terrain: flatTerrain
  })

  viewer.scene.globe.baseColor = Cesium.Color.fromCssColorString('#173d50')
  viewer.scene.globe.enableLighting = true
  viewer.scene.backgroundColor = Cesium.Color.fromCssColorString('#071521')
  viewer.scene.globe.depthTestAgainstTerrain = false

  // 太阳/月亮位置由场景时钟决定。时钟默认冻结在页面打开时刻，夜间打开会看不到太阳。
  // 固定到今天本地 16:00，保证全局模式随时能看到太阳。
  const dayTime = new Date()
  dayTime.setHours(16, 0, 0, 0)
  viewer.clock.currentTime = Cesium.JulianDate.fromDate(dayTime)

  viewer.scene.camera.frustum.near = 0.01
  viewer.scene.camera.frustum.far = 10000000
  viewer.scene.screenSpaceCameraController.minimumZoomDistance = 0.01
  viewer.scene.screenSpaceCameraController.maximumZoomDistance = 10000000

  // 每帧按当前数据的半径自适应滚轮缩放速度
  viewer.scene.postRender.addEventListener(updateWheelZoomEachFrame)
  // 每帧统计性能指标（FPS / 瓦片 / 内存 / 点数）
  viewer.scene.postRender.addEventListener(updatePerfEachFrame)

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

  log('Cesium 引擎初始化完成（局部 ENU 坐标系 + 本地椭球底面）', 'success')
  log('原点: 116.397°E, 39.908°N, 50m', 'info')
  log('局部坐标 (x, y, z) = 东, 北, 高（米）', 'info')

  // Both the catalog and default source use the local FastAPI backend.
  void listLocalAssets()
  void loadDefaultPointCloud()

  // ── 日期时间 ──
  clockTimer = setInterval(() => { now.value = new Date() }, 1000)

  // ── 初始化 3D 场景拾取 ──
  pickHandler = new Cesium.ScreenSpaceEventHandler(viewer.scene.canvas)
  pickHandler.setInputAction(function (movement) {
    if (anyToolActive.value) return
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
          // 拾取到新目标时立即迁移裁剪
          applyClipPolygonCollection()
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
  clearTimeout(registrationPollTimer)
  backendController.abort()
  for (const timer of pollTimers) clearTimeout(timer)
  defaultCloudController?.abort()
  if (clockTimer) {
    clearInterval(clockTimer)
    clockTimer = null
  }
  disposeMiddleOrbit()
  if (viewer?.scene?.postRender) {
    viewer.scene.postRender.removeEventListener(updateWheelZoomEachFrame)
    viewer.scene.postRender.removeEventListener(updatePerfEachFrame)
  }
  if (clipDrawHandler) {
    clipDrawHandler.destroy()
    clipDrawHandler = null
  }
  if (measurePickHandler) {
    measurePickHandler.destroy()
    measurePickHandler = null
  }
  if (volumePickHandler) {
    volumePickHandler.destroy()
    volumePickHandler = null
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

async function loadDefaultPointCloud() {
  if (!viewer || defaultCloudLoading.value) return
  defaultCloudLoading.value = true
  defaultCloudError.value = ''
  defaultCloudController = new AbortController()
  try {
    const response = await fetch('/api/point-cloud/default', { signal: defaultCloudController.signal })
    const payload = await response.json().catch(() => null)
    if (!response.ok || !payload) {
      throw new Error(typeof payload?.detail === 'string' ? payload.detail : '默认点云读取失败，请检查本地后端是否已启动。')
    }
    if (payload.status === 'empty') {
      if (pointCloudIsDefault.value && pointCloudPrimitive) {
        viewer.scene.primitives.remove(pointCloudPrimitive)
        pointCloudPrimitive = null
        pointCloudLoaded.value = false
        pointCount.value = 0
        pcBoundingSphere = null
        selectedLayerId.value = null
      }
      pointCloudIsDefault.value = false
      defaultCloud.value = payload
      log(payload.message, 'info')
      return
    }
    const worldPositions = localPositionsToWorld(payload.preview.points)
    const zMin = payload.analysis.bounds.z.min
    const zMax = payload.analysis.bounds.z.max
    const colors = payload.preview.points.map(p => {
      const sourceHeight = p[2] / ({ m: 1, cm: 0.01, mm: 0.001 }[payload.analysis.coordinate_unit]) + payload.analysis.centroid.z
      const t = zMax > zMin ? Math.max(0, Math.min(1, (sourceHeight - zMin) / (zMax - zMin))) : 0.5
      return t < 0.5
        ? Cesium.Color.lerp(Cesium.Color.fromCssColorString('#407ec2'), Cesium.Color.fromCssColorString('#4cdbca'), t * 2, new Cesium.Color())
        : Cesium.Color.lerp(Cesium.Color.fromCssColorString('#4cdbca'), Cesium.Color.fromCssColorString('#d1dba0'), (t - 0.5) * 2, new Cesium.Color())
    })
    const collection = createPointCollection(worldPositions, colors, getPointSizeForLayer('point-cloud'))
    if (pointCloudPrimitive) viewer.scene.primitives.remove(pointCloudPrimitive)
    pointCloudPrimitive = collection
    // Avoid storing the large preview array in Vue's reactive state.
    const { points, ...preview } = payload.preview
    const projectionStride = Math.max(1, Math.ceil(points.length / 1600))
    const projectionPoints = points.filter((_, index) => index % projectionStride === 0)
    defaultCloud.value = { ...payload, preview, projectionPoints }
    pointCloudIsDefault.value = true
    pointCloudVisible.value = true
    pointCount.value = worldPositions.length
    pointCloudLoaded.value = true
    pcBoundingSphere = Cesium.BoundingSphere.fromPoints(worldPositions)
    dataBoundingSphere = pcBoundingSphere
    selectedLayerId.value = 'point-cloud'
    isDataMode.value = true
    applyDataMode(true)
    setDashboardView('reset')
    log(`默认点云 ${payload.filename}：源文件 ${payload.analysis.point_count} 点，预览 ${worldPositions.length} 点${payload.is_demo ? '（合成演示数据）' : ''}`, 'success')
  } catch (cause) {
    if (cause.name !== 'AbortError') {
      defaultCloudError.value = cause instanceof TypeError ? '无法连接本地后端，请启动后端后重新加载默认点云。' : cause.message
      log(defaultCloudError.value, 'error')
    }
  } finally {
    defaultCloudLoading.value = false
    defaultCloudController = null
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
  const pointSize = clampPointSize(pixelSize)
  for (let i = 0; i < positions.length; i++) {
    collection.add({
      position: positions[i],
      color: colors[i],
      pixelSize: pointSize,
      outlineWidth: 0,
      disableDepthTestDistance: 0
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
  pointCloudIsDefault.value = false
  pointCloudLoaded.value = true
  dataBoundingSphere = Cesium.BoundingSphere.fromPoints(worldPositions)
  pcBoundingSphere = dataBoundingSphere
  log(`点云范围: X[${detectRange(localPositions, 0)}] Y[${detectRange(localPositions, 1)}] Z[${detectRange(localPositions, 2)}`, 'info')
  flyToData()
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
  if (image.getSamplesPerPixel() !== 1) {
    throw new Error('当前支持单波段 DEM 高程栅格，多波段 DOM 影像需要另行配置本地影像服务。')
  }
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
  flyToData()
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
  flyToData()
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
  flyToData()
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

async function listLocalAssets() {
  localAssetsLoading.value = true
  localAssetsError.value = ''
  try {
    const data = await backendJson('/api/assets', { signal: backendController.signal })
    localAssets.value = data.items
  } catch (error) {
    if (error.name !== 'AbortError') {
      localAssetsError.value = error.message
      log(error.message, 'error')
    }
  } finally { localAssetsLoading.value = false }
}

async function uploadToBackend(file) {
  if (isUploading.value) return
  const job = { id: Date.now(), name: file.name, size: file.size, status: 'uploading', percent: 0, error: '', assetId: null }
  uploadQueue.value.push(job)
  const entry = uploadQueue.value[uploadQueue.value.length - 1]
  isUploading.value = true
  localAssetsError.value = ''
  try {
    await validateUploadSize(file)
    const uploaded = await uploadLocalFile(file, uploadUnit.value, percent => { entry.percent = percent }, backendController.signal)
    entry.assetId = uploaded.id
    entry.status = 'processing'
    entry.percent = uploaded.percent
    log(`已保存 ${file.name}，正在本地处理…`, 'info')
    await listLocalAssets()
    let current = uploaded
    while (current.status !== 'COMPLETE' && current.status !== 'ERROR') {
      await new Promise(resolve => {
        const timer = setTimeout(() => { pollTimers.delete(timer); resolve() }, 1000)
        pollTimers.add(timer)
      })
      if (backendController.signal.aborted) return
      current = await backendJson(`/api/assets/${uploaded.id}`, { signal: backendController.signal })
      entry.percent = current.percent
      localAssets.value = localAssets.value.map(item => item.id === current.id ? current : item)
    }
    if (current.status === 'ERROR') throw new Error(current.error || '本地数据处理失败')
    entry.status = 'completed'
    entry.percent = 100
    await listLocalAssets()
    await loadLocalAsset(current)
    log(`${file.name} 已在本地处理完成`, 'success')
  } catch (error) {
    if (error.name !== 'AbortError') {
      entry.status = 'error'
      entry.error = error.message
      localAssetsError.value = error.message
      log(error.message, 'error')
      await listLocalAssets()
    }
  } finally { isUploading.value = false }
}

async function removeLocalAsset(asset) {
  try {
    const response = await fetch(`/api/assets/${asset.id}`, { method: 'DELETE', signal: backendController.signal })
    if (!response.ok) { const body = await response.json(); throw new Error(body.detail || '移除失败') }
    if (tilesets.value.some(item => item.assetId === asset.id)) handleDeleteLayer({ id: `tileset-${asset.id}` })
    if (defaultCloud.value?.asset_id === asset.id) defaultCloud.value = null
    await listLocalAssets()
    log(`已将 ${asset.name} 移出本地目录，服务器文件保留`, 'info')
  } catch (error) { localAssetsError.value = error.message }
}

async function reloadCurrentCloud() {
  try {
    if (defaultCloud.value?.asset_id) {
      const asset = await backendJson(`/api/assets/${defaultCloud.value.asset_id}`, { signal: backendController.signal })
      await loadLocalAsset(asset)
    } else await loadDefaultPointCloud()
  } catch (error) { defaultCloudError.value = error.message }
}

async function refreshRegistrations() {
  registrationError.value = ''
  await listLocalAssets()
  try {
    const data = await backendJson('/api/registrations', { signal: backendController.signal })
    registrationHistory.value = data.items
    if (!registrationBusy.value) {
      const running = data.items.find(item => ['QUEUED','PROCESSING'].includes(item.status))
      if (running) {
        registrationJob.value = running
        registrationBusy.value = true
        pollRegistration(running.id)
      } else if (!registrationJob.value) registrationJob.value = data.items[0] || null
    }
  } catch (error) {
    if (error.name !== 'AbortError') registrationError.value = error.message === 'Not Found'
      ? '当前后端尚无 ICP 配准接口，请重启 FastAPI 后端。' : error.message
  }
}

function selectRegistration(id) {
  registrationJob.value = registrationHistory.value.find(item => item.id === id) || null
  registrationError.value = ''
}

async function startRegistration(parameters) {
  if (registrationBusy.value) return
  registrationBusy.value = true
  registrationError.value = ''
  registrationJob.value = null
  try {
    const job = await backendJson('/api/registrations', { method:'POST',
      headers:{'Content-Type':'application/json'}, body:JSON.stringify(parameters), signal:backendController.signal })
    registrationJob.value = job
    registrationHistory.value = [job, ...registrationHistory.value].slice(0,20)
    pollRegistration(job.id)
  } catch (error) {
    registrationBusy.value = false
    if (error.name !== 'AbortError') registrationError.value = error.message
  }
}

async function pollRegistration(id) {
  clearTimeout(registrationPollTimer)
  try {
    const job = await backendJson(`/api/registrations/${id}`, { signal:backendController.signal })
    registrationJob.value = job
    registrationHistory.value = registrationHistory.value.map(item => item.id === id ? job : item)
    if (['QUEUED','PROCESSING'].includes(job.status)) {
      registrationPollTimer = setTimeout(() => pollRegistration(id), 800)
    } else {
      registrationBusy.value = false
      log(job.status === 'COMPLETE' ? 'ICP 配准已计算完成，可检查指标并应用预览' : `ICP 配准失败：${job.error}`, job.status === 'COMPLETE' ? 'success' : 'warn')
    }
  } catch (error) {
    registrationBusy.value = false
    if (error.name !== 'AbortError') registrationError.value = error.message
  }
}

function resetRegistrationPreview() {
  for (const ts of tilesets.value) {
    if (ts.kind !== 'point_cloud' || !ts.registrationMatrix) continue
    ts.primitive.modelMatrix = pointCloudModelMatrix(enuMatrix, pointCloudDisplayReference, ts.primitive.extras, ts.analysis)
    ts.registrationMatrix = null
    ts.boundingSphere = ts.primitive.boundingSphere
  }
  appliedRegistrationId.value = null
  applyClipPolygonCollection()
  setDashboardView('reset')
}

async function applyRegistration(job) {
  if (!job?.result || registrationApplying.value) return
  registrationApplying.value = true
  registrationError.value = ''
  try {
    deactivateOtherTools('register')
    for (const id of [job.parameters.fixed_asset_id, job.parameters.moving_asset_id]) {
      const asset = await backendJson(`/api/assets/${id}`, { signal:backendController.signal })
      await loadLocalAsset(asset)
      if (!tilesets.value.some(ts => ts.assetId === id) || localAssetsError.value) throw new Error(localAssetsError.value || '配准数据加载失败')
    }
    resetRegistrationPreview()
    const moving = tilesets.value.find(ts => ts.assetId === job.parameters.moving_asset_id)
    moving.primitive.modelMatrix = pointCloudModelMatrix(enuMatrix, pointCloudDisplayReference,
      moving.primitive.extras, moving.analysis, job.result.matrix)
    moving.registrationMatrix = job.result.matrix
    moving.boundingSphere = moving.primitive.boundingSphere
    appliedRegistrationId.value = job.id
    applyClipPolygonCollection()
    setDashboardView('reset')
    log('ICP 预览已应用到待配准点云，原始文件及瓦片保持不变', 'success')
  } catch (error) {
    if (error.name !== 'AbortError') registrationError.value = error.message
  } finally { registrationApplying.value = false }
}

async function loadLocalAsset(asset) {
  if (!viewer || asset.status !== 'COMPLETE') return
  tilesetLoading.value = true
  localAssetsError.value = ''
  try {
    if (asset.kind === 'terrain') {
      const response = await fetch(asset.source_url, { signal: backendController.signal })
      if (!response.ok) throw new Error('DEM 文件读取失败')
      await loadDem(new File([await response.blob()], asset.source_name))
      assetPanelVisible.value = false
      return
    }
    let ts = tilesets.value.find(item => item.assetId === asset.id)
    const preview = asset.kind === 'point_cloud'
      ? await backendJson(`/api/assets/${asset.id}/preview`, { signal: backendController.signal }) : null
    if (!ts) {
      if (!asset.tileset_url?.startsWith('/api/assets/')) throw new Error('本地瓦片地址无效')
      const primitive = await Cesium.Cesium3DTileset.fromUrl(asset.tileset_url)
      if (backendController.signal.aborted) { primitive.destroy(); return }
      try {
        const center = primitive.boundingSphere.center
        if (asset.kind === 'point_cloud' || asset.mesh_info) {
          const sourceCenter = sourceCenterMeters(primitive.extras, asset.analysis)
          const reference = pointCloudDisplayReference || sourceCenter
          primitive.modelMatrix = pointCloudModelMatrix(enuMatrix, reference, primitive.extras, asset.analysis)
          pointCloudDisplayReference = reference
        } else if (Cesium.Cartesian3.magnitude(center) < 1000000) primitive.modelMatrix = enuMatrix
        viewer.scene.primitives.add(primitive)
        primitive.maximumScreenSpaceError = maxScreenSpaceError.value
        ts = { assetId: asset.id, name: asset.name, primitive: markRaw(primitive), visible: true,
          pointSize: DEFAULT_POINT_SIZE, boundingSphere: primitive.boundingSphere,
          analysis: asset.analysis, meshInfo: asset.mesh_info, kind: asset.kind }
        tilesets.value.push(ts)
        if (!ts.meshInfo) applyTilesetPointSize(ts)
        primitive.tileFailed.addEventListener(error => { log(`瓦片读取失败: ${error.message}`, 'error') })
      } catch (error) {
        if (!viewer.scene.primitives.remove(primitive) && !primitive.isDestroyed()) primitive.destroy()
        throw error
      }
    }
    ts.visible = true
    ts.primitive.show = true
    if (pointCloudIsDefault.value && pointCloudPrimitive) {
      viewer.scene.primitives.remove(pointCloudPrimitive)
      pointCloudPrimitive = null; pointCloudLoaded.value = false; pointCount.value = 0; pcBoundingSphere = null
      pointCloudIsDefault.value = false
    }
    if (preview) {
      ts.analysis = preview.analysis
      const { points, ...metadata } = preview.preview
      const stride = Math.max(1, Math.ceil(points.length / 1600))
      defaultCloud.value = { ...preview, preview: metadata, projectionPoints: points.filter((_, i) => i % stride === 0) }
    } else {
      pointCloudIsDefault.value = false
      defaultCloud.value = { status: 'ready', filename: asset.source_name, asset_id: asset.id,
        folder: '本地数据', analysis: null, mesh_info: asset.mesh_info, preview: {}, projectionPoints: [] }
    }
    dataBoundingSphere = ts.boundingSphere
    selectedLayerId.value = `tileset-${asset.id}`
    clipTargetTilesetId.value = asset.id
    isDataMode.value = true
    applyDataMode(true)
    applyClipPolygonCollection()
    // Fit the asset just loaded. Other source-aligned layers may be kilometres
    // away; including them here makes a small model appear to be missing.
    setDashboardView('focus')
    assetPanelVisible.value = false
    defaultCloudError.value = ''
    log(`本地数据 ${asset.name} 已加载${preview || asset.mesh_info ? '，已按源坐标对齐（共用显示基准，保留相对位置与高差）' : ''}`, 'success')
  } catch (error) {
    if (error.name !== 'AbortError') { localAssetsError.value = error.message; log(`本地数据加载失败: ${error.message}`, 'error') }
  } finally { tilesetLoading.value = false }
}


/** 飞行聚焦到数据范围（数据加载完成后自动调用） */
function flyToData() {
  if (!viewer || !dataBoundingSphere) return
  viewer.camera.flyToBoundingSphere(dataBoundingSphere, {
    duration: 1.5,
    offset: new Cesium.HeadingPitchRange(
      Cesium.Math.toRadians(0),
      Cesium.Math.toRadians(-60),
      dataBoundingSphere.radius * 3
    )
  })
  log('已聚焦到数据范围', 'info')
}

function setDashboardView(view) {
  if (!viewer || anyToolActive.value) return
  const visibleClouds = tilesets.value.filter(ts => ts.visible && (ts.kind === 'point_cloud' || ts.meshInfo))
  const sphere = view === 'reset' && visibleClouds.length > 1
    ? Cesium.BoundingSphere.fromBoundingSpheres(visibleClouds.map(ts => ts.boundingSphere))
    : getLayerSphere(selectedLayerId.value) || dataBoundingSphere
  if (!sphere) return
  const offset = new Cesium.HeadingPitchRange(
    Cesium.Math.toRadians(view === 'side' ? 90 : view === 'top' ? 0 : -35),
    Cesium.Math.toRadians(view === 'top' ? -90 : view === 'side' ? -5 : -35),
    Math.max(sphere.radius * 4.8, 1)
  )
  if (isDataMode.value) {
    // Fit the data directly in local mode, retaining a world-space camera frame.
    viewer.camera.cancelFlight()
    viewer.camera.viewBoundingSphere(sphere, offset)
    viewer.camera.lookAtTransform(Cesium.Matrix4.IDENTITY)
    dataBoundingSphere = sphere
    viewer.scene.requestRender()
  } else {
    viewer.camera.flyToBoundingSphere(sphere, { duration: 0.8, offset })
  }
}

async function handleDashboardAction(action) {
  if (anyToolActive.value && action !== 'logs' && !(
    (action === 'measure' && isMeasuring.value) || (action === 'clip' && isDrawingClip.value)
    || (action === 'volume' && isVolumeMeasuring.value)
  )) return
  if (action === 'info') {
    pointCloudInfoVisible.value = !pointCloudInfoVisible.value
    panelVisible.value = false
  } else if (action === 'layers') {
    panelVisible.value = !panelVisible.value
    pointCloudInfoVisible.value = false
  } else if (action === 'overview') {
    pointCloudInfoVisible.value = panelVisible.value = assetPanelVisible.value = settingsPanelVisible.value = registrationVisible.value = goafVolumeVisible.value = false
  } else if (action === 'reload') await reloadCurrentCloud()
  else if (action === 'measure') toggleMeasure()
  else if (action === 'clip') toggleClipDrawing()
  else if (action === 'volume') toggleVolumeMeasure()
  else if (action === 'goaf-volume') {
    goafVolumeVisible.value = !goafVolumeVisible.value
    assetPanelVisible.value = pointCloudInfoVisible.value = settingsPanelVisible.value = registrationVisible.value = false
  }
  else if (action === 'assets') toggleAssetPanel()
  else if (action === 'register') {
    registrationVisible.value = !registrationVisible.value
    assetPanelVisible.value = pointCloudInfoVisible.value = settingsPanelVisible.value = false
    if (registrationVisible.value) await refreshRegistrations()
  }
  else if (action === 'upload') triggerFileUpload()
  else if (action === 'mode') toggleDataMode()
  else if (action === 'settings') settingsPanelVisible.value = !settingsPanelVisible.value
  else if (action === 'logs') logBarRef.value?.toggle()
  else if (action === 'fullscreen') {
    try {
      if (document.fullscreenElement) await document.exitFullscreen()
      else await document.documentElement.requestFullscreen()
    } catch (error) { log('当前窗口无法进入全屏，可使用浏览器 F11。', 'warn') }
  }
}

/** 收集场景中所有可见数据的包围球 */
function collectDataSpheres() {
  const spheres = []
  if (pcBoundingSphere) spheres.push(pcBoundingSphere)
  if (lasBoundingSphere) spheres.push(lasBoundingSphere)
  if (pcdBoundingSphere) spheres.push(pcdBoundingSphere)
  if (demBoundingSphere) spheres.push(demBoundingSphere)
  tilesets.value.forEach(t => {
    if (t.visible && t.boundingSphere) spheres.push(t.boundingSphere)
  })
  return spheres
}

/**
 * 每帧按"当前数据"的半径自适应滚轮缩放速度。
 * 优先使用当前选中图层的包围球；未选中时取相机最近的数据。
 * 令 zoomFactor ≈ 半径 / 相机到数据中心距离 × 1.5，
 * 使一格滚轮移动量 ≈ 数据半径的 15%，不同大小的数据缩放手感一致。
 */
function updateWheelZoomEachFrame() {
  if (!viewer) return
  const camera = viewer.camera
  const controller = viewer.scene.screenSpaceCameraController

  const selected = getLayerSphere(selectedLayerId.value)
  const spheres = selected ? [selected] : collectDataSpheres()
  if (!spheres.length) {
    controller.zoomFactor = 5.0 // 无数据时恢复 Cesium 默认缩放速度
    return
  }

  let best = null
  let bestDist = Infinity
  for (const s of spheres) {
    const d = Cesium.Cartesian3.distance(camera.position, s.center)
    if (d < bestDist) {
      bestDist = d
      best = s
    }
  }
  if (best) {
    controller.zoomFactor = Math.min(
      Math.max((best.radius / Math.max(bestDist, best.radius)) * 1.5, 0.2),
      3.0
    )
  }
}

function toggleDataMode() {
  if (!viewer || modeTransitioning.value) return
  // 播放切换动画：半程时真正切换场景，动画结束后恢复可点击
  modeTransitioning.value = true
  setTimeout(() => {
    isDataMode.value = !isDataMode.value
    applyDataMode(isDataMode.value)
  }, 250)
  setTimeout(() => {
    modeTransitioning.value = false
  }, 800)
}

function applyDataMode(mode) {
  const scene = viewer.scene
  // 隐藏/恢复场景环境元素
  scene.skyBox.show = !mode
  scene.sun.show = !mode
  scene.moon.show = !mode
  scene.skyAtmosphere.show = !mode
  scene.globe.show = !mode
  // DEM 是加载的数据之一，数据模式下隐藏，退出后按原开关恢复
  if (demPrimitive) demPrimitive.show = mode ? false : demVisible.value
  // 局部模式用自由环视相机，不受椭球体视角限制
  applyFreeCamera(mode)
  log(mode ? '已切换为局部模式：仅显示加载的数据' : '已切换为全局模式', 'info')
}

/**
 * 相机交互：
 * - 局部模式：左键=自由环视（FPS 式，可任意角度翻转，无椭球约束）；Shift+左键=平移；
 *             中键（滚轮键）按住拖动=绕数据中心旋转；右键/滚轮=缩放
 * - 全局模式：恢复 Cesium 默认交互
 */
function applyFreeCamera(free) {
  const c = viewer.scene.screenSpaceCameraController
  const LEFT = Cesium.CameraEventType.LEFT_DRAG
  const MID = Cesium.CameraEventType.MIDDLE_DRAG
  const RIGHT = Cesium.CameraEventType.RIGHT_DRAG
  const WHEEL = Cesium.CameraEventType.WHEEL
  const PINCH = Cesium.CameraEventType.PINCH
  const CTRL = Cesium.KeyboardEventModifier.CTRL
  const SHIFT = Cesium.KeyboardEventModifier.SHIFT

  if (free) {
    c.maximumTiltAngle = undefined
    viewer.camera.constrainedAxis = undefined
    c.rotateEventTypes = []
    c.lookEventTypes = [LEFT]
    c.tiltEventTypes = []
    c.translateEventTypes = [{ eventType: LEFT, modifier: SHIFT }] // Shift+左键=平移
    c.zoomEventTypes = [RIGHT, WHEEL, PINCH]
    if (!clipCameraFrozen) {
      setupMiddleOrbit()
    } else {
      disposeMiddleOrbit()
    }
  } else {
    c.maximumTiltAngle = undefined
    viewer.camera.constrainedAxis = Cesium.Cartesian3.UNIT_Z
    c.rotateEventTypes = LEFT
    c.lookEventTypes = { eventType: LEFT, modifier: SHIFT }
    c.tiltEventTypes = [
      MID,
      PINCH,
      { eventType: LEFT, modifier: CTRL },
      { eventType: RIGHT, modifier: CTRL }
    ]
    c.translateEventTypes = LEFT
    c.zoomEventTypes = [RIGHT, WHEEL, PINCH]
    disposeMiddleOrbit()
  }
}

/** 局部模式：按住鼠标中键（滚轮键）拖动，绕数据中心旋转 */
function setupMiddleOrbit() {
  if (middleOrbitHandler || !viewer) return
  middleOrbitHandler = new Cesium.ScreenSpaceEventHandler(viewer.scene.canvas)
  // 按下中键：开始
  middleOrbitHandler.setInputAction(function (e) {
    middleOrbitState.active = true
    middleOrbitState.lastX = e.position.x
    middleOrbitState.lastY = e.position.y
  }, Cesium.ScreenSpaceEventType.MIDDLE_DOWN)
  // 按住中键移动：增量旋转（左右=航向，上下=俯仰）
  middleOrbitHandler.setInputAction(function (e) {
    if (!viewer || !middleOrbitState.active) return
    const dx = e.endPosition.x - middleOrbitState.lastX
    const dy = e.endPosition.y - middleOrbitState.lastY
    middleOrbitState.lastX = e.endPosition.x
    middleOrbitState.lastY = e.endPosition.y
    if (dx === 0 && dy === 0) return
    orbitCameraAroundDataCenter(dx * 0.008, dy * 0.008)
  }, Cesium.ScreenSpaceEventType.MOUSE_MOVE)
  // 松开中键：结束
  middleOrbitHandler.setInputAction(function () {
    middleOrbitState.active = false
  }, Cesium.ScreenSpaceEventType.MIDDLE_UP)
}

function disposeMiddleOrbit() {
  if (middleOrbitHandler) {
    middleOrbitHandler.destroy()
    middleOrbitHandler = null
  }
}

function setClipCameraFrozen(frozen) {
  if (!viewer) return
  clipCameraFrozen = frozen
  viewer.scene.screenSpaceCameraController.enableInputs = !frozen
  if (frozen) {
    disposeMiddleOrbit()
  } else {
    applyFreeCamera(isDataMode.value)
  }
}

function setupClipDrawPlane() {
  const target = tilesets.value.find(ts => ts.assetId === clipTargetTilesetId.value)
  const center = target?.primitive.boundingSphere.center || dataBoundingSphere?.center || enuOrigin
  if (!center) return null
  const normal = Cesium.Cartesian3.clone(viewer.camera.directionWC, new Cesium.Cartesian3())
  Cesium.Cartesian3.normalize(normal, normal)
  return Cesium.Plane.fromPointNormal(center, normal)
}

function pickOnClipDrawPlane(windowPosition) {
  if (!clipDrawPlane) return null
  const ray = viewer.camera.getPickRay(windowPosition)
  if (!ray) return null
  return Cesium.IntersectionTests.rayPlane(ray, clipDrawPlane, new Cesium.Cartesian3())
}

/**
 * Rotate a vector in place around a normalized world-space axis.
 * @param {Cesium.Cartesian3} vector
 * @param {Cesium.Cartesian3} axis
 * @param {number} angle
 * @param {Cesium.Quaternion} quaternion
 * @param {Cesium.Matrix3} matrix
 */
function rotateVectorAroundAxis(vector, axis, angle, quaternion, matrix) {
  Cesium.Quaternion.fromAxisAngle(axis, angle, quaternion)
  Cesium.Matrix3.fromQuaternion(quaternion, matrix)
  Cesium.Matrix3.multiplyByVector(matrix, vector, vector)
}

/**
 * Rebuild an orthonormal camera frame from the orbit offset and a preferred up vector.
 * @param {Cesium.Cartesian3} offset
 * @param {Cesium.Cartesian3} up
 * @param {Cesium.Cartesian3} direction
 * @param {Cesium.Cartesian3} right
 */
function updateOrbitCameraFrame(offset, up, direction, right) {
  Cesium.Cartesian3.negate(offset, direction)
  Cesium.Cartesian3.normalize(direction, direction)

  Cesium.Cartesian3.cross(direction, up, right)
  if (Cesium.Cartesian3.magnitudeSquared(right) < 1e-12) {
    Cesium.Cartesian3.cross(direction, Cesium.Cartesian3.UNIT_Z, right)
    if (Cesium.Cartesian3.magnitudeSquared(right) < 1e-12) {
      Cesium.Cartesian3.cross(direction, Cesium.Cartesian3.UNIT_X, right)
    }
  }
  Cesium.Cartesian3.normalize(right, right)

  Cesium.Cartesian3.cross(right, direction, up)
  Cesium.Cartesian3.normalize(up, up)
}

/**
 * Orbit the camera around the data center without HPR pitch clamps.
 * @param {number} headingDelta heading delta in radians
 * @param {number} pitchDelta pitch delta in radians
 */
function orbitCameraAroundDataCenter(headingDelta, pitchDelta) {
  const camera = viewer.camera
  const center = (dataBoundingSphere && dataBoundingSphere.center) || enuOrigin
  if (!center) return
  const scratch = middleOrbitScratch
  const offset = Cesium.Cartesian3.subtract(
    camera.positionWC,
    center,
    scratch.offset
  )
  const dist = Cesium.Cartesian3.magnitude(offset)
  if (dist < 1e-6) return

  Cesium.Cartesian3.clone(camera.upWC, scratch.up)
  updateOrbitCameraFrame(offset, scratch.up, scratch.direction, scratch.right)

  Cesium.Transforms.eastNorthUpToFixedFrame(
    center,
    undefined,
    scratch.enu
  )
  Cesium.Matrix4.multiplyByPointAsVector(
    scratch.enu,
    Cesium.Cartesian3.UNIT_Z,
    scratch.yawAxis
  )
  Cesium.Cartesian3.normalize(scratch.yawAxis, scratch.yawAxis)

  rotateVectorAroundAxis(offset, scratch.yawAxis, -headingDelta, scratch.yawQuaternion, scratch.yawMatrix)
  rotateVectorAroundAxis(scratch.up, scratch.yawAxis, -headingDelta, scratch.yawQuaternion, scratch.yawMatrix)
  updateOrbitCameraFrame(offset, scratch.up, scratch.direction, scratch.right)

  Cesium.Cartesian3.clone(scratch.right, scratch.pitchAxis)
  rotateVectorAroundAxis(offset, scratch.pitchAxis, -pitchDelta, scratch.pitchQuaternion, scratch.pitchMatrix)
  rotateVectorAroundAxis(scratch.up, scratch.pitchAxis, -pitchDelta, scratch.pitchQuaternion, scratch.pitchMatrix)
  updateOrbitCameraFrame(offset, scratch.up, scratch.direction, scratch.right)

  Cesium.Cartesian3.add(center, offset, scratch.newPosition)
  camera.lookAtTransform(Cesium.Matrix4.IDENTITY)
  Cesium.Cartesian3.clone(scratch.newPosition, camera.position)
  Cesium.Cartesian3.clone(scratch.direction, camera.direction)
  Cesium.Cartesian3.clone(scratch.up, camera.up)
  Cesium.Cartesian3.clone(scratch.right, camera.right)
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
    activateClipRegion(cr)
  }
  applyClipPolygonCollection()
  log(visible
    ? (cr.inverse ? `${cr.name}: 保留内部` : `${cr.name}: 保留外部`)
    : `${cr.name}: 裁剪已禁用`, 'info')
}

/**
 * 工具互斥：激活任一工具前，先停用其它绘制/测量工具，
 * 保证同一时间只有一个工具处于激活状态。
 */
function deactivateOtherTools(activeTool) {
  if (activeTool !== 'clip' && isDrawingClip.value) cancelClipDrawing()
  if (activeTool !== 'measure' && isMeasuring.value) stopMeasure()
  if (activeTool !== 'volume' && isVolumeMeasuring.value) clearVolumeMeasure()
}

function toggleClipDrawing() {
  if (isDrawingClip.value) {
    cancelClipDrawing()
  } else {
    startClipDrawing()
  }
}

function startClipDrawing() {
  if (!viewer) return
  if (isDrawingClip.value) return
  if (!clipTargetTilesetId.value && tilesets.value.length > 0) {
    clipTargetTilesetId.value = tilesets.value[0].assetId
  }
  if (!tilesets.value.some(ts => ts.assetId === clipTargetTilesetId.value)) return
  deactivateOtherTools('clip')
  isDrawingClip.value = true
  currentClipPoints.value = []
  clipDrawPlane = setupClipDrawPlane()
  if (!clipDrawPlane) {
    isDrawingClip.value = false
    return
  }
  clipDrawEye = viewer.camera.frustum instanceof Cesium.OrthographicFrustum ||
    viewer.camera.frustum instanceof Cesium.OrthographicOffCenterFrustum
    ? null : Cesium.Cartesian3.clone(viewer.camera.positionWC)
  setClipCameraFrozen(true)
  log('裁剪绘制：视角已锁定，请沿边界依次绘制凸多边形（至少3点），右键完成；每条边生成一个平直切面', 'info')

  clipDrawHandler = new Cesium.ScreenSpaceEventHandler(viewer.scene.canvas)

  clipDrawHandler.setInputAction(function (movement) {
    const cartesian = pickOnClipDrawPlane(movement.position)
    if (!Cesium.defined(cartesian)) return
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
    arcType: Cesium.ArcType.NONE,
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

  let volume
  try {
    volume = createPlanarClipVolume(pts, clipDrawPlane.normal, clipDrawEye)
  } catch (error) {
    cancelClipDrawing()
    log(error.message, 'warn')
    return
  }
  isDrawingClip.value = false

  const cr = {
    id: `clip-${Date.now()}`,
    name: `裁剪区域 ${clipRegions.value.length + 1}`,
    points: pts.map(p => Cesium.Cartesian3.clone(p)),
    volume,
    inverse: false,
    enabled: true
  }
  clipRegions.value.push(cr)
  activateClipRegion(cr)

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
  clipDrawPlane = null
  clipDrawEye = null
  setClipCameraFrozen(false)
  log(`「${cr.name}」已按绘制视角裁剪（${pts.length} 个平直切面）；当前保留外部，可在图层中切换保留内部。一次启用一个区域。`, 'success')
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
  clipDrawPlane = null
  clipDrawEye = null
  setClipCameraFrozen(false)
  log('裁剪绘制已取消', 'info')
}

function activateClipRegion(region) {
  // One convex volume has an exact plane representation in both modes.
  // Combining arbitrary volumes requires Boolean shader logic, not one plane set.
  for (const cr of clipRegions.value) cr.enabled = cr.id === region.id
}

function applyClipPolygonCollection() {
  const active = clipRegions.value.find(cr => cr.enabled)
  for (const ts of tilesets.value) {
    if (ts.primitive.clippingPolygons) ts.primitive.clippingPolygons.enabled = false
    if (active && ts.assetId === clipTargetTilesetId.value) {
      // Read boundingSphere first so Cesium updates runtime/root transforms.
      void ts.primitive.boundingSphere
      ts.primitive.clippingPlanes = createPlanarClipCollection(
        active.volume, ts.primitive.clippingPlanesOriginMatrix, active.inverse,
        ts.primitive.clippingPlanes
      )
    } else {
      // PNTS draw commands may still reference this collection's GPU texture.
      // Disable it so Cesium can rebuild those commands before resource disposal.
      if (ts.primitive.clippingPlanes) ts.primitive.clippingPlanes.enabled = false
    }
  }
  viewer?.scene.requestRender()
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
  activateClipRegion(cr)
  applyClipPolygonCollection()
  log(cr.inverse ? `${cr.name}: 切换为保留内部` : `${cr.name}: 切换为保留外部`, 'info')
}

// ── 空间量测 ──

function toggleMeasure() {
  if (isMeasuring.value) {
    clearMeasurement()
  } else {
    startMeasure()
  }
}

function startMeasure() {
  if (!viewer || isMeasuring.value) return
  deactivateOtherTools('measure')
  isMeasuring.value = true
  measureMissHintShown = false
  log('量测模式: 左键点击添加测量点，右键完成', 'info')

  measurePickHandler = new Cesium.ScreenSpaceEventHandler(viewer.scene.canvas)

  measurePickHandler.setInputAction(function (movement) {
    const cartesian = pickLoadedSurface(movement.position)
    if (!cartesian) {
      if (!measureMissHintShown) {
        measureMissHintShown = true
        log('未命中点云或已加载模型，请点击可见的数据表面再选点。背景与空白处不会记录测量点。', 'warn')
      }
      return
    }
    addMeasurePoint(cartesian)
  }, Cesium.ScreenSpaceEventType.LEFT_CLICK)

  measurePickHandler.setInputAction(function () {
    // 右键：退出测量工具并清除选中的点与测量值
    clearMeasurement()
  }, Cesium.ScreenSpaceEventType.RIGHT_CLICK)
}

/**
 * Only accept a depth sample when the visible scene pick belongs to a loaded
 * data layer. pickPosition by itself also returns the globe/terrain behind a
 * point cloud, which creates convincing but unrelated far-away measurement points.
 */
function pickLoadedSurface(windowPosition) {
  if (!viewer) return null
  let picked
  try {
    // A single pixel keeps the feature pick and depth read at the same location.
    picked = viewer.scene.pick(windowPosition, 1, 1)
  } catch {
    return null
  }
  if (!Cesium.defined(picked)) return null

  const primitive = picked.primitive || picked.id?.primitive
  const pointCloudPrimitives = [pointCloudPrimitive, lasPrimitive, pcdPrimitive]
  const collection = pointCloudPrimitives.find(item => item && item.show && item.contains(primitive))
  if (collection && primitive.show) {
    // PointPrimitive's pick result contains the individual point, not the collection.
    // Its source position is more accurate than a reconstructed depth-buffer position.
    return Cesium.Matrix4.multiplyByPoint(collection.modelMatrix, primitive.position, new Cesium.Cartesian3())
  }

  const tileset = picked.content?.tileset || primitive?.tileset || primitive
  const layer = tilesets.value.find(item => item.visible && item.primitive === tileset)
  const sphere = layer?.primitive.boundingSphere || (primitive === demPrimitive && demVisible.value ? demBoundingSphere : null)
  if (!sphere || !viewer.scene.pickPositionSupported) return null

  try {
    const position = viewer.scene.pickPosition(windowPosition)
    if (!Cesium.defined(position) || ![position.x, position.y, position.z].every(Number.isFinite)) return null
    // Discard depth from unrelated geometry behind the picked data.
    if (Cesium.Cartesian3.distance(position, sphere.center) > sphere.radius + Math.max(.01, sphere.radius * .001)) return null
    return position
  } catch {
    return null
  }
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
      disableDepthTestDistance: Number.POSITIVE_INFINITY,
      heightReference: Cesium.HeightReference.NONE
    },
    label: {
      text: `P${pts.length}`,
      font: 'bold 13px sans-serif',
      fillColor: Cesium.Color.fromCssColorString('#FF4D4F'),
      backgroundColor: new Cesium.Color(0, 0, 0, 0.6),
      backgroundPadding: new Cesium.Cartesian2(4, 4),
      showBackground: true,
      disableDepthTestDistance: Number.POSITIVE_INFINITY,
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
        width: 3,
        material: Cesium.Color.fromCssColorString('#FF4D4F'),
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
        font: 'bold 14px sans-serif',
        fillColor: Cesium.Color.fromCssColorString('#FF4D4F'),
        backgroundColor: new Cesium.Color(0, 0, 0, 0.7),
        backgroundPadding: new Cesium.Cartesian2(6, 4),
        showBackground: true,
        disableDepthTestDistance: Number.POSITIVE_INFINITY,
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

// ── 体积计算 ──

function toggleVolumeMeasure() {
  if (isVolumeMeasuring.value) {
    clearVolumeMeasure()
  } else {
    startVolumeMeasure()
  }
}

function startVolumeMeasure() {
  if (!viewer || isVolumeMeasuring.value) return
  // 与其它绘制/测量模式互斥
  deactivateOtherTools('volume')
  isVolumeMeasuring.value = true
  volumePoints.value = []
  volumeResult.value = null
  log('体积计算: 左键沿表面添加多边形顶点，右键完成（至少 3 个点）', 'info')

  volumePickHandler = new Cesium.ScreenSpaceEventHandler(viewer.scene.canvas)
  volumePickHandler.setInputAction(function (movement) {
    let cartesian = viewer.scene.pickPosition(movement.position)
    if (!Cesium.defined(cartesian)) {
      // 兜底：拾取椭球/地形表面（体积对高度敏感，尽量取真实高程）
      const carto = viewer.scene.camera.pickEllipsoid(movement.position, viewer.scene.globe.ellipsoid)
      if (!Cesium.defined(carto)) return
      const terrainHeight = viewer.scene.globe.getHeight(carto)
      const height = (terrainHeight !== undefined && terrainHeight !== null) ? terrainHeight : 0
      cartesian = viewer.scene.globe.ellipsoid.cartographicToCartesian(
        Cesium.Cartographic.fromRadians(carto.longitude, carto.latitude, height)
      )
    }
    addVolumePoint(cartesian)
  }, Cesium.ScreenSpaceEventType.LEFT_CLICK)

  volumePickHandler.setInputAction(function () {
    finishVolumeMeasure()
  }, Cesium.ScreenSpaceEventType.RIGHT_CLICK)
}

function addVolumePoint(cartesian) {
  const pts = volumePoints.value
  pts.push(cartesian)

  const pointEntity = viewer.entities.add({
    position: cartesian,
    point: {
      pixelSize: 10,
      color: Cesium.Color.CYAN,
      outlineColor: Cesium.Color.WHITE,
      outlineWidth: 2
    }
  })
  volumeEntities.value.push(pointEntity)

  updateVolumeOutline()
  updateVolumeResult()
  log(`体积计算点 #${pts.length}`, 'info')
}

function updateVolumeOutline() {
  if (volumeOutlineEntity) {
    viewer.entities.remove(volumeOutlineEntity)
    volumeEntities.value = volumeEntities.value.filter(e => e !== volumeOutlineEntity)
    volumeOutlineEntity = null
  }
  const pts = volumePoints.value
  if (pts.length < 2) return
  const positions = pts.length >= 3 ? [...pts, pts[0]] : pts.slice()
  volumeOutlineEntity = viewer.entities.add({
    polyline: {
      positions,
      width: 2,
      material: Cesium.Color.CYAN,
      clampToGround: false
    }
  })
  volumeEntities.value.push(volumeOutlineEntity)
}

function computeVolumeData(pts) {
  // 将顶点转换到质心处的局部 ENU 平面，用扇面三角化估算水平投影面积与土方量
  const n = pts.length
  let lon = 0, lat = 0, h = 0
  for (const p of pts) {
    const c = Cesium.Cartographic.fromCartesian(p)
    lon += c.longitude
    lat += c.latitude
    h += c.height
  }
  lon /= n; lat /= n; h /= n

  const centroid = Cesium.Cartesian3.fromRadians(lon, lat, h)
  const toLocal = Cesium.Matrix4.inverse(
    Cesium.Transforms.eastNorthUpToFixedFrame(centroid),
    new Cesium.Matrix4()
  )
  const local = pts.map(p => Cesium.Matrix4.multiplyByPoint(toLocal, p, new Cesium.Cartesian3()))

  // 从质心向每条边构成三角形：质心处 z = 0，三角形平均绝对高程 = 质心高程 + 顶点相对高程均值
  let area = 0
  let volume = 0
  for (let i = 0; i < n; i++) {
    const j = (i + 1) % n
    const b = local[i]
    const c = local[j]
    const triArea = 0.5 * Math.abs(b.x * c.y - c.x * b.y)
    const triAvgHeight = h + (b.z + c.z) / 3
    area += triArea
    volume += triArea * (triAvgHeight - volumeBaseHeight.value)
  }
  return { area, volume, avgHeight: h }
}

function updateVolumeResult() {
  const pts = volumePoints.value
  if (pts.length < 3) {
    volumeResult.value = null
    return
  }
  volumeResult.value = computeVolumeData(pts)
  updateVolumeLabel()
}

function updateVolumeLabel() {
  if (volumeLabelEntity) {
    viewer.entities.remove(volumeLabelEntity)
    volumeEntities.value = volumeEntities.value.filter(e => e !== volumeLabelEntity)
    volumeLabelEntity = null
  }
  const pts = volumePoints.value
  if (pts.length < 3 || !volumeResult.value) return
  let lon = 0, lat = 0, h = 0
  for (const p of pts) {
    const c = Cesium.Cartographic.fromCartesian(p)
    lon += c.longitude
    lat += c.latitude
    h += c.height
  }
  const n = pts.length
  const r = volumeResult.value
  volumeLabelEntity = viewer.entities.add({
    position: Cesium.Cartesian3.fromRadians(lon / n, lat / n, h / n),
    label: {
      text: `面积: ${formatArea(r.area)}\n体积: ${formatVolume(r.volume)}`,
      font: '13px sans-serif',
      fillColor: Cesium.Color.CYAN,
      backgroundColor: new Cesium.Color(0, 0, 0, 0.7),
      backgroundPadding: new Cesium.Cartesian2(8, 6),
      pixelOffset: new Cesium.Cartesian2(0, -30),
      style: Cesium.LabelStyle.FILL_AND_OUTLINE,
      outlineWidth: 2,
      outlineColor: Cesium.Color.BLACK,
      horizontalOrigin: Cesium.HorizontalOrigin.CENTER,
      verticalOrigin: Cesium.VerticalOrigin.BOTTOM
    }
  })
  volumeEntities.value.push(volumeLabelEntity)
}

function finishVolumeMeasure() {
  if (volumePickHandler) {
    volumePickHandler.destroy()
    volumePickHandler = null
  }
  isVolumeMeasuring.value = false
  const pts = volumePoints.value
  if (pts.length < 3) {
    log('体积计算需要至少 3 个点', 'warn')
    return
  }
  const r = computeVolumeData(pts)
  volumeResult.value = r
  updateVolumeLabel()
  log(`体积计算完成: 面积 ${formatArea(r.area)}，体积 ${formatVolume(r.volume)}（基准高度 ${volumeBaseHeight.value} m）`, 'success')
}

function clearVolumeMeasure() {
  if (volumePickHandler) {
    volumePickHandler.destroy()
    volumePickHandler = null
  }
  isVolumeMeasuring.value = false
  for (const entity of volumeEntities.value) {
    viewer.entities.remove(entity)
  }
  volumeEntities.value = []
  volumePoints.value = []
  volumeResult.value = null
  volumeOutlineEntity = null
  volumeLabelEntity = null
  log('已清除体积计算标记', 'info')
}

function formatArea(area) {
  const a = Math.abs(area)
  if (a >= 1e6) return (area / 1e6).toFixed(3) + ' km²'
  if (a >= 1e4) return (area / 1e4).toFixed(2) + ' 万m²'
  return area.toFixed(2) + ' m²'
}

function formatVolume(volume) {
  const v = Math.abs(volume)
  if (v >= 1e8) return (volume / 1e8).toFixed(3) + ' 亿m³'
  if (v >= 1e4) return (volume / 1e4).toFixed(2) + ' 万m³'
  return volume.toFixed(2) + ' m³'
}

// 基准高度变化时实时重算
watch(volumeBaseHeight, () => {
  if (volumePoints.value.length >= 3) {
    volumeResult.value = computeVolumeData(volumePoints.value)
    updateVolumeLabel()
  }
})
</script>

<style>
/* Shared scrolling and scene transition; dashboard layout is in styles/dashboard.css. */
::-webkit-scrollbar { width: 4px; }
::-webkit-scrollbar-track { background: transparent; }
::-webkit-scrollbar-thumb { background: #315366; border-radius: 2px; }
/* ── 模式切换过渡遮罩（从工具栏处扩散的圆环） ── */
.mode-transition {
  position: fixed;
  top: 0;
  left: 0;
  width: 100%;
  height: 100%;
  z-index: 500;
  pointer-events: none;
  background: #04050a;
  animation: modeIris 0.8s cubic-bezier(0.7, 0, 0.3, 1) forwards;
}
@keyframes modeIris {
  0%   { clip-path: circle(0% at calc(100% - 120px) 50%); }
  50%  { clip-path: circle(130% at calc(100% - 120px) 50%); }
  75%  { clip-path: circle(130% at calc(100% - 120px) 50%); }
  100% { clip-path: circle(0% at calc(100% - 120px) 50%); }
}

/* ── 数据加载弹出面板 ── */
.asset-panel {
  position: fixed;
  top: 50%;
  transform: translateY(-50%);
  right: 128px;
  width: 300px;
  max-height: 70vh;
  z-index: 210;
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 14px;
  background: rgba(7, 26, 58, 0.78);
  backdrop-filter: blur(16px) saturate(1.4);
  -webkit-backdrop-filter: blur(16px) saturate(1.4);
  border: 1px solid rgba(0, 229, 255, 0.16);
  border-radius: 14px;
  box-shadow: 0 8px 40px rgba(0, 0, 0, 0.55), 0 0 20px rgba(0, 229, 255, 0.08), inset 0 1px 0 rgba(255, 255, 255, 0.05);
}
.asset-panel-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-bottom: 10px;
  border-bottom: 1px solid rgba(0, 229, 255, 0.12);
}
.asset-panel-title {
  font-family: 'Inter', sans-serif;
  font-weight: 600;
  font-size: 13px;
  letter-spacing: 0.03em;
  color: #E6FBFF;
}
.asset-panel-close {
  background: none;
  border: none;
  color: #B7E3F2;
  font-size: 14px;
  cursor: pointer;
  padding: 2px 6px;
  border-radius: 6px;
  transition: all 0.2s;
}
.asset-panel-close:hover {
  color: #E6FBFF;
  background: rgba(0, 229, 255, 0.1);
}
.asset-refresh-btn {
  padding: 8px 14px;
  background: rgba(0, 229, 255, 0.08);
  color: #E6FBFF;
  border: 1px solid rgba(0, 229, 255, 0.3);
  border-radius: 10px;
  cursor: pointer;
  font-family: 'Inter', sans-serif;
  font-size: 12px;
  font-weight: 500;
  transition: all 0.2s ease;
  text-align: center;
}
.asset-refresh-btn:hover {
  background: rgba(0, 229, 255, 0.16);
  border-color: rgba(0, 229, 255, 0.45);
}
.asset-refresh-btn.loading {
  opacity: 0.5;
  cursor: not-allowed;
  pointer-events: none;
}
.asset-panel-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
  overflow-y: auto;
  max-height: 320px;
}
.asset-panel-item {
  padding: 8px 10px;
  background: rgba(12, 36, 76, 0.6);
  border: 1px solid rgba(0, 229, 255, 0.14);
  border-radius: 8px;
  cursor: pointer;
  transition: all 0.2s;
}
.asset-panel-item:hover {
  background: rgba(0, 229, 255, 0.08);
  border-color: rgba(0, 229, 255, 0.35);
}
.asset-panel-info {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 4px;
}
.asset-panel-name {
  font-family: 'Inter', sans-serif;
  font-size: 12px;
  color: #E6FBFF;
  font-weight: 500;
}
.asset-panel-id {
  font-family: 'JetBrains Mono', monospace;
  font-size: 10px;
  color: #6E9FC4;
}
.asset-panel-meta {
  display: flex;
  gap: 6px;
  align-items: center;
}
.asset-panel-type,
.asset-panel-status {
  font-size: 10px;
  padding: 1px 6px;
  border-radius: 4px;
  font-weight: 500;
}
.asset-panel-type {
  background: rgba(0, 229, 255, 0.2);
  color: #4DC9FF;
}
.asset-panel-type.terrain {
  background: rgba(0, 229, 255, 0.12);
  color: #00E5FF;
}
.asset-panel-type.imagery {
  background: rgba(249, 115, 92, 0.12);
  color: #F9735C;
}
.asset-panel-status {
  background: rgba(0, 229, 255, 0.12);
  color: #B7E3F2;
}
.asset-panel-status.ready {
  background: rgba(0, 229, 255, 0.12);
  color: #00E5FF;
}
.asset-panel-empty {
  padding: 20px 12px;
  text-align: center;
  color: #6E9FC4;
  font-size: 12px;
  font-family: 'Inter', sans-serif;
}
.asset-panel-history {
  display: flex;
  flex-direction: column;
  gap: 6px;
  border-top: 1px solid rgba(0, 229, 255, 0.12);
  padding-top: 10px;
  overflow-y: auto;
  max-height: 160px;
}
.asset-panel-history-title {
  font-family: 'Inter', sans-serif;
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.04em;
  color: #B7E3F2;
}
.asset-panel-history-item {
  padding: 6px 8px;
  background: rgba(12, 36, 76, 0.6);
  border: 1px solid rgba(0, 229, 255, 0.14);
  border-radius: 8px;
  cursor: pointer;
  transition: all 0.2s;
}
.asset-panel-history-item:hover {
  background: rgba(0, 229, 255, 0.08);
  border-color: rgba(0, 229, 255, 0.35);
}
.asset-panel-history-name {
  display: block;
  font-family: 'Inter', sans-serif;
  font-size: 12px;
  color: #E6FBFF;
  font-weight: 500;
}
.asset-panel-history-meta {
  font-family: 'JetBrains Mono', monospace;
  font-size: 10px;
  color: #6E9FC4;
}

/* ── 设置弹出面板 ── */
.settings-panel {
  position: fixed;
  top: 50%;
  transform: translateY(-50%);
  right: 128px;
  width: 280px;
  max-height: 70vh;
  z-index: 210;
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 14px;
  background: rgba(7, 26, 58, 0.78);
  backdrop-filter: blur(16px) saturate(1.4);
  -webkit-backdrop-filter: blur(16px) saturate(1.4);
  border: 1px solid rgba(0, 229, 255, 0.16);
  border-radius: 14px;
  box-shadow: 0 8px 40px rgba(0, 0, 0, 0.55), 0 0 20px rgba(0, 229, 255, 0.08), inset 0 1px 0 rgba(255, 255, 255, 0.05);
}
.settings-panel-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-bottom: 10px;
  border-bottom: 1px solid rgba(0, 229, 255, 0.12);
}
.settings-panel-title {
  font-family: 'Inter', sans-serif;
  font-weight: 600;
  font-size: 13px;
  letter-spacing: 0.03em;
  color: #E6FBFF;
}
.settings-panel-close {
  background: none;
  border: none;
  color: #B7E3F2;
  font-size: 14px;
  cursor: pointer;
  padding: 2px 6px;
  border-radius: 6px;
  transition: all 0.2s;
}
.settings-panel-close:hover {
  color: #E6FBFF;
  background: rgba(0, 229, 255, 0.1);
}
.settings-panel-section {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.settings-panel-subtitle {
  font-family: 'Inter', sans-serif;
  font-weight: 600;
  font-size: 11px;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: #B7E3F2;
}
.settings-panel-enu {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.settings-panel-enu-row {
  display: flex;
  align-items: center;
  gap: 8px;
}
.settings-panel-enu-label {
  font-family: 'JetBrains Mono', monospace;
  font-size: 11px;
  color: #B7E3F2;
  width: 90px;
  flex-shrink: 0;
}
.settings-panel-enu-input {
  flex: 1;
  background: rgba(9, 30, 66, 0.55);
  border: 1px solid rgba(0, 229, 255, 0.14);
  border-radius: 6px;
  color: #E6FBFF;
  font-family: 'JetBrains Mono', monospace;
  font-size: 12px;
  padding: 6px 10px;
  outline: none;
  transition: border-color 0.2s;
}
.settings-panel-enu-input:focus {
  border-color: rgba(0, 229, 255, 0.55);
  box-shadow: 0 0 0 2px rgba(0, 229, 255, 0.08);
}
.settings-panel-apply-btn {
  margin-top: 4px;
  width: 100%;
  padding: 8px 14px;
  background: rgba(0, 229, 255, 0.08);
  color: #E6FBFF;
  border: 1px solid rgba(0, 229, 255, 0.3);
  border-radius: 10px;
  cursor: pointer;
  font-family: 'Inter', sans-serif;
  font-size: 12px;
  font-weight: 500;
  transition: all 0.2s ease;
  text-align: center;
}
.settings-panel-apply-btn:hover {
  background: rgba(0, 229, 255, 0.16);
  border-color: rgba(0, 229, 255, 0.45);
}
.settings-panel-hint {
  font-family: 'Inter', 'PingFang SC', 'Microsoft YaHei', sans-serif;
  font-size: 11px;
  line-height: 1.5;
  color: #6E9FC4;
}

/* ── 设置面板：开关 ── */
.settings-panel-toggle {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-left: auto;
  background: none;
  border: none;
  cursor: pointer;
  padding: 2px;
}
.settings-panel-toggle-track {
  width: 34px;
  height: 18px;
  border-radius: 999px;
  background: rgba(9, 30, 66, 0.7);
  border: 1px solid rgba(0, 229, 255, 0.2);
  position: relative;
  transition: all 0.25s ease;
}
.settings-panel-toggle.on .settings-panel-toggle-track {
  background: rgba(0, 229, 255, 0.35);
  border-color: rgba(0, 229, 255, 0.6);
  box-shadow: 0 0 10px rgba(0, 229, 255, 0.3);
}
.settings-panel-toggle-thumb {
  position: absolute;
  top: 2px;
  left: 2px;
  width: 12px;
  height: 12px;
  border-radius: 50%;
  background: #6E9FC4;
  transition: all 0.25s ease;
}
.settings-panel-toggle.on .settings-panel-toggle-thumb {
  left: 18px;
  background: #00E5FF;
  box-shadow: 0 0 6px rgba(0, 229, 255, 0.6);
}
.settings-panel-toggle-text {
  font-family: 'JetBrains Mono', monospace;
  font-size: 11px;
  color: #B7E3F2;
  min-width: 16px;
}
.settings-panel-toggle.on .settings-panel-toggle-text {
  color: #00E5FF;
}

/* ── 体积计算面板 ── */
.volume-panel {
  position: fixed;
  top: 50%;
  transform: translateY(-50%);
  right: 128px;
  width: 240px;
  z-index: 210;
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 14px;
  background: rgba(7, 26, 58, 0.78);
  backdrop-filter: blur(16px) saturate(1.4);
  -webkit-backdrop-filter: blur(16px) saturate(1.4);
  border: 1px solid rgba(0, 229, 255, 0.16);
  border-radius: 14px;
  box-shadow: 0 8px 40px rgba(0, 0, 0, 0.55), 0 0 20px rgba(0, 229, 255, 0.08), inset 0 1px 0 rgba(255, 255, 255, 0.05);
}
.volume-panel-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-bottom: 10px;
  border-bottom: 1px solid rgba(0, 229, 255, 0.12);
}
.volume-panel-title {
  font-family: 'Inter', sans-serif;
  font-weight: 600;
  font-size: 13px;
  letter-spacing: 0.03em;
  color: #E6FBFF;
}
.volume-panel-close {
  background: none;
  border: none;
  color: #B7E3F2;
  font-size: 14px;
  cursor: pointer;
  padding: 2px 6px;
  border-radius: 6px;
  transition: all 0.2s;
}
.volume-panel-close:hover {
  color: #E6FBFF;
  background: rgba(0, 229, 255, 0.1);
}
.volume-panel-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.volume-panel-label {
  font-family: 'Inter', sans-serif;
  font-size: 12px;
  color: #B7E3F2;
  white-space: nowrap;
}
.volume-panel-input {
  width: 110px;
  background: rgba(9, 30, 66, 0.55);
  border: 1px solid rgba(0, 229, 255, 0.14);
  border-radius: 6px;
  color: #E6FBFF;
  font-family: 'JetBrains Mono', monospace;
  font-size: 12px;
  padding: 6px 10px;
  outline: none;
  transition: border-color 0.2s;
}
.volume-panel-input:focus {
  border-color: rgba(0, 229, 255, 0.4);
}
.volume-panel-stat {
  font-family: 'Inter', sans-serif;
  font-size: 12px;
  color: #B7E3F2;
}
.volume-panel-stat b {
  color: #00E5FF;
  font-family: 'JetBrains Mono', monospace;
  font-weight: 600;
}
.volume-panel-hint {
  font-family: 'Inter', sans-serif;
  font-size: 11px;
  line-height: 1.5;
  color: #6E9FC4;
}

</style>

<style src="./styles/dashboard.css"></style>
