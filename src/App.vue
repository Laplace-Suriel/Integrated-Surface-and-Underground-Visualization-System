<template>
  <div id="cesiumContainer" ref="cesiumContainer"></div>

  <!-- 顶部渐黑遮罩：从渐隐线高度向上渐黑 -->
  <div class="top-fade"></div>

  <!-- 顶部居中标题（科技感 HUD 标题框） -->
  <div class="app-header">
    <span class="h-line left"></span>
    <div class="header-icon">
      <svg width="24" height="24" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
        <path d="M12 2L2 7L12 12L22 7L12 2Z" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/>
        <path d="M2 17L12 22L22 17" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/>
        <path d="M2 12L12 17L22 12" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/>
      </svg>
    </div>
    <h1 class="header-title">地上下一体可视化系统</h1>
    <span class="h-line right"></span>
  </div>

  <!-- 右上角：日期时间与天气 HUD -->
  <div class="datetime-weather">
    <div class="dw-left">
      <div class="dw-time">{{ timeText }}</div>
      <div class="dw-date">{{ dateText }}</div>
    </div>
    <div class="dw-divider"></div>
    <div class="dw-right">
      <div class="dw-location">北京</div>
      <div class="dw-weather-line">
        <svg v-if="weatherIconType === 'sun'" class="dw-icon icon-sun" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">
          <circle cx="12" cy="12" r="4"/>
          <line x1="12" y1="2" x2="12" y2="5"/>
          <line x1="12" y1="19" x2="12" y2="22"/>
          <line x1="2" y1="12" x2="5" y2="12"/>
          <line x1="19" y1="12" x2="22" y2="12"/>
          <line x1="4.9" y1="4.9" x2="7" y2="7"/>
          <line x1="17" y1="17" x2="19.1" y2="19.1"/>
          <line x1="4.9" y1="19.1" x2="7" y2="17"/>
          <line x1="17" y1="7" x2="19.1" y2="4.9"/>
        </svg>
        <svg v-else-if="weatherIconType === 'cloud'" class="dw-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">
          <path d="M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z"/>
        </svg>
        <svg v-else-if="weatherIconType === 'rain'" class="dw-icon icon-rain" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">
          <path d="M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z"/>
          <line x1="8" y1="19" x2="8" y2="23"/>
          <line x1="12" y1="19" x2="12" y2="23"/>
          <line x1="16" y1="19" x2="16" y2="23"/>
        </svg>
        <svg v-else-if="weatherIconType === 'snow'" class="dw-icon icon-snow" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">
          <path d="M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z"/>
          <line x1="8" y1="20.5" x2="7" y2="22.5"/>
          <line x1="12" y1="20.5" x2="12" y2="23"/>
          <line x1="16" y1="20.5" x2="17" y2="22.5"/>
        </svg>
        <svg v-else-if="weatherIconType === 'fog'" class="dw-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">
          <line x1="5" y1="16" x2="19" y2="16"/>
          <line x1="7" y1="12" x2="17" y2="12"/>
          <line x1="9" y1="8" x2="15" y2="8"/>
        </svg>
        <svg v-else-if="weatherIconType === 'thunder'" class="dw-icon icon-thunder" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">
          <path d="M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z"/>
          <path d="M13 12.5l-3.5 4.5h3l-1.5 4"/>
        </svg>
        <svg v-else class="dw-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">
          <path d="M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z"/>
        </svg>
        <span class="dw-temp">{{ weatherTemp }}</span>
      </div>
      <div class="dw-weather">{{ weatherLabel }}</div>
    </div>
  </div>

  <ControlPanel
    :layers="layers"
    :is-loading="isLoading"
    :ion-upload-queue="uploadQueue"
    :ion-uploading="isUploading"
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

  <LogBar :logs="logs" />

  <!-- ── 右侧工具栏 ── -->
  <div class="side-toolbar">
    <div class="toolbar-header">
      <span class="toolbar-header-title">平台功能</span>
    </div>
    <div class="toolbar-body">
      <!-- ── 数据 ── -->
      <div class="toolbar-card-title">数据管理</div>
    <button class="toolbar-btn accent-cyan" title="数据加载" :class="{ active: assetPanelVisible }" @click="toggleAssetPanel" :disabled="anyToolActive">
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
        <rect x="3" y="3" width="18" height="18" rx="2"/>
        <line x1="3" y1="9" x2="21" y2="9"/>
        <line x1="9" y1="21" x2="9" y2="9"/>
        <circle cx="15" cy="15" r="1.5"/>
      </svg>
      <div class="toolbar-text">
        <span class="toolbar-label">数据加载</span>
        <span class="toolbar-desc">从云端加载瓦片数据</span>
      </div>
    </button>
    <button class="toolbar-btn accent-blue" title="数据上传" @click="triggerFileUpload" :disabled="anyToolActive || isUploading">
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
        <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>
        <polyline points="17 8 12 3 7 8"/>
        <line x1="12" y1="3" x2="12" y2="15"/>
      </svg>
      <div class="toolbar-text">
        <span class="toolbar-label">{{ isUploading ? '上传中...' : '数据上传' }}</span>
        <span class="toolbar-desc">上传本地点云/影像/模型</span>
      </div>
    </button>
    <input
      ref="fileInputRef"
      type="file"
      accept=".las,.laz,.pcd,.ply,.obj,.gltf,.glb,.tif,.tiff,.geotiff,.kml,.kmz,.geojson,.czml"
      @change="onFileSelectAndUpload"
      hidden
      :disabled="isUploading"
    />
      <!-- ── 分析工具 ── -->
      <div class="toolbar-card-title">分析工具</div>
    <button class="toolbar-btn accent-green" title="图层管理" :disabled="anyToolActive">
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
        <polygon points="12 2 2 7 12 12 22 7 12 2"/>
        <polyline points="2 17 12 22 22 17"/>
        <polyline points="2 12 12 17 22 12"/>
      </svg>
      <div class="toolbar-text">
        <span class="toolbar-label">图层管理</span>
        <span class="toolbar-desc">查看与管理已加载图层</span>
      </div>
    </button>
    <button class="toolbar-btn accent-amber" title="测量工具" :class="{ active: isMeasuring }" @click="toggleMeasure" :disabled="anyToolActive && !isMeasuring">
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
        <path d="M6 2L2 6l10 10 4-4z"/>
        <path d="M10 6l8 8"/>
        <path d="M2 16l6-6"/>
        <circle cx="14" cy="14" r="8"/>
      </svg>
      <div class="toolbar-text">
        <span class="toolbar-label">{{ isMeasuring ? '测量中...' : '测量工具' }}</span>
        <span class="toolbar-desc">测量两点间直线距离</span>
      </div>
    </button>
    <button class="toolbar-btn accent-orange" title="裁剪分析" :class="{ active: isDrawingClip }" @click="toggleClipDrawing" :disabled="anyToolActive && !isDrawingClip">
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
        <circle cx="6" cy="6" r="3"/>
        <circle cx="6" cy="6" r="8"/>
        <line x1="8.5" y1="8.5" x2="15" y2="15"/>
      </svg>
      <div class="toolbar-text">
        <span class="toolbar-label">{{ isDrawingClip ? '裁剪中...' : '裁剪分析' }}</span>
        <span class="toolbar-desc">绘制多边形裁剪数据</span>
      </div>
    </button>
    <button class="toolbar-btn accent-violet" title="体积计算" :class="{ active: isVolumeMeasuring }" @click="toggleVolumeMeasure" :disabled="anyToolActive && !isVolumeMeasuring">
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
        <path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/>
        <polyline points="3.27 6.96 12 12.01 20.73 6.96"/>
        <line x1="12" y1="22.08" x2="12" y2="12"/>
      </svg>
      <div class="toolbar-text">
        <span class="toolbar-label">{{ isVolumeMeasuring ? '计算中...' : '体积计算' }}</span>
        <span class="toolbar-desc">计算目标堆体体积</span>
      </div>
    </button>
    <button class="toolbar-btn accent-pink" title="属性查询" :disabled="anyToolActive">
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
        <circle cx="11" cy="11" r="8"/>
        <line x1="21" y1="21" x2="16.65" y2="16.65"/>
      </svg>
      <div class="toolbar-text">
        <span class="toolbar-label">属性查询</span>
        <span class="toolbar-desc">查询对象属性信息</span>
      </div>
    </button>
    <button class="toolbar-btn accent-teal" title="空间分析" :disabled="anyToolActive">
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
        <path d="M3 3h18v18H3z"/>
        <path d="M3 9h18"/>
        <path d="M9 3v18"/>
      </svg>
      <div class="toolbar-text">
        <span class="toolbar-label">空间分析</span>
        <span class="toolbar-desc">空间分析工具集合</span>
      </div>
    </button>
      <!-- ── 系统 ── -->
      <div class="toolbar-card-title">系统设置</div>
    <button class="toolbar-btn accent-indigo" title="设置" :class="{ active: settingsPanelVisible }" @click="settingsPanelVisible = !settingsPanelVisible" :disabled="anyToolActive">
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
        <circle cx="12" cy="12" r="3"/>
        <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z"/>
      </svg>
      <div class="toolbar-text">
        <span class="toolbar-label">设置</span>
        <span class="toolbar-desc">瓦片精度等参数设置</span>
      </div>
    </button>
    <button class="toolbar-btn accent-mint" title="切换显示模式" :class="{ active: isDataMode, switching: modeTransitioning }" @click="toggleDataMode" :disabled="anyToolActive">
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
        <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/>
        <circle cx="12" cy="12" r="3"/>
      </svg>
      <div class="toolbar-text">
        <span class="toolbar-label">显示模式</span>
        <span class="toolbar-desc">{{ isDataMode ? '当前：局部模式' : '当前：全局模式' }}</span>
      </div>
    </button>
    </div>
  </div>

  <!-- ── 数据加载弹出面板 ── -->
  <div v-if="assetPanelVisible" class="asset-panel">
    <div class="asset-panel-header">
      <span class="asset-panel-title">数据加载</span>
      <button class="asset-panel-close" @click="assetPanelVisible = false" title="关闭">✕</button>
    </div>
    <button
      class="asset-refresh-btn"
      :class="{ loading: ionAssetsLoading }"
      :disabled="ionAssetsLoading"
      @click="listIonAssets"
    >
      {{ ionAssetsLoading ? '获取中...' : '列出我的 Assets' }}
    </button>
    <div v-if="ionAssets.length > 0" class="asset-panel-list">
      <div
        v-for="asset in ionAssets"
        :key="asset.id"
        class="asset-panel-item"
        @click="loadTileset(asset.id, asset.name); assetPanelVisible = false"
      >
        <div class="asset-panel-info">
          <span class="asset-panel-name">{{ asset.name || `Asset ${asset.id}` }}</span>
          <span class="asset-panel-id">#{{ asset.id }}</span>
        </div>
        <div class="asset-panel-meta">
          <span class="asset-panel-type" :class="asset.type.toLowerCase()">{{ asset.type }}</span>
          <span class="asset-panel-status" :class="asset.status?.toLowerCase()">{{ asset.status }}</span>
        </div>
      </div>
    </div>
    <div v-else-if="!ionAssetsLoading" class="asset-panel-empty">暂无可用数据，点击上方按钮获取 Assets 列表</div>
    <div v-if="uploadHistory.length > 0" class="asset-panel-history">
      <div class="asset-panel-history-title">上传历史</div>
      <div
        v-for="item in uploadHistory"
        :key="item.id"
        class="asset-panel-history-item"
        @click="loadTileset(item.id, item.name); assetPanelVisible = false"
      >
        <span class="asset-panel-history-name">{{ item.name }}</span>
        <span class="asset-panel-history-meta">#{{ item.id }} | {{ item.time }}</span>
      </div>
    </div>
  </div>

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
      <div class="settings-panel-subtitle">地形设置</div>
      <div class="settings-panel-enu">
        <div class="settings-panel-enu-row">
          <label class="settings-panel-enu-label">全球地形</label>
          <button
            class="settings-panel-toggle"
            :class="{ on: terrainEnabled }"
            @click="toggleTerrain"
          >
            <span class="settings-panel-toggle-track">
              <span class="settings-panel-toggle-thumb"></span>
            </span>
            <span class="settings-panel-toggle-text">{{ terrainEnabled ? '开' : '关' }}</span>
          </button>
        </div>
        <div class="settings-panel-hint">开启后显示全球真实地形起伏，关闭后使用平坦底图</div>
      </div>
    </div>
    <div class="settings-panel-section">
      <div class="settings-panel-subtitle">瓦片显示精度</div>
      <div class="settings-panel-enu">
        <div class="settings-panel-enu-row">
          <label class="settings-panel-enu-label">ScreenSpaceError</label>
          <input class="settings-panel-enu-input" v-model.number="mssInput" type="number" step="1" min="1" placeholder="16" />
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

  <!-- ── 鼠标坐标显示 ── -->
  <div class="cursor-coord">
    <span class="coord-item">经度 {{ cursorLon }}</span>
    <span class="coord-item">纬度 {{ cursorLat }}</span>
    <span class="coord-item">高程 {{ cursorHeight }}</span>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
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

// ── 左上角：日期时间与天气 ──
const now = ref(new Date())
const weatherInfo = ref(null)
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
  for (const ts of tilesets.value) {
    const p = ts.primitive
    if (!p) continue
    const stats = p.statistics
    if (stats) {
      if (typeof stats.numberOfLoadedTilesTotal === 'number') tilesLoaded += stats.numberOfLoadedTilesTotal
      if (typeof stats.selected === 'number') tilesVisible += stats.selected
    }
    if (typeof p.totalMemoryUsageInBytes === 'number') memory += p.totalMemoryUsageInBytes
  }

  // 点云渲染点数（文本点云 / LAS / PCD）
  const points = [pointCloudPrimitive, lasPrimitive, pcdPrimitive].reduce(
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
let worldTerrain = null
let flatTerrain = null
let enuMatrix = null
let enuOrigin = null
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

const panelVisible = ref(true)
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

const ionAssets = ref([])
const ionAssetsLoading = ref(false)
const assetPanelVisible = ref(false)

function toggleAssetPanel() {
  assetPanelVisible.value = !assetPanelVisible.value
  // 打开面板时自动拉取一次 Assets 列表
  if (assetPanelVisible.value && ionAssets.value.length === 0) {
    listIonAssets()
  }
}

const uploadQueue = ref([])
const uploadHistory = ref([])
const isUploading = ref(false)
const fileInputRef = ref(null)

function triggerFileUpload() {
  if (isUploading.value) return
  fileInputRef.value?.click()
}

function onFileSelectAndUpload(e) {
  const file = e.target.files[0]
  if (!file) return
  e.target.value = ''
  uploadToIon(file)
}

const terrainEnabled = ref(true)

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
const clipRegions = ref([])             // { id, name, points, polygonCollection, inverse, enabled }
const clipTargetTilesetId = ref(null)   // 要裁剪的目标 tileset id，null 时不裁剪任何 tileset
let clipDrawHandler = null
let clipPreviewPrimitive = null
let clipCameraFrozen = false
let clipDrawPlane = null

// ── 空间量测 ──
const isMeasuring = ref(false)
const measurePoints = ref([])        // Cartesian3[]
const measureEntities = ref([])      // 创建的 Entity 引用
let measurePickHandler = null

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
const maxScreenSpaceError = ref(16)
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
      name: '点云',
      type: 'pointcloud',
      color: LAYER_TYPE_COLORS['point-cloud'],
      visible: pointCloudVisible.value,
      detail: `${formatCount(pointCount.value)} 点`,
      indent: false,
      canEditPointSize: true,
      pointSize,
      attributes: buildAttributes([
        { label: '类型', value: '文本点云' },
        { label: '点数', value: formatCount(pointCount.value) },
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
      detail: `Asset ${ts.assetId}`,
      indent: false,
      canEditPointSize: true,
      pointSize,
      attributes: buildAttributes([
        { label: '类型', value: '3D Tiles' },
        { label: 'Asset ID', value: ts.assetId },
        { label: '半径', value: formatRadius(ts.boundingSphere) },
        { label: 'Point size', value: `${pointSize}px` }
      ])
    })
  }
  // 为每个裁剪区域添加子图层（两部分：segmented/remaining），始终显示在列表中
  for (const cr of clipRegions.value) {
    all.push({
      id: `clip-${cr.id}-out`,
      name: `├ ${cr.name} [segmented]`,
      type: 'clip-out',
      color: LAYER_TYPE_COLORS['clip-out'],
      visible: cr.enabled && !cr.inverse,
      detail: '保留外部',
      indent: true,
      clipId: cr.id,
      canEditPointSize: false,
      attributes: buildAttributes([
        { label: '类型', value: '裁剪区域' },
        { label: '模式', value: 'segmented' },
        { label: '点数', value: cr.points.length },
        { label: '状态', value: cr.enabled && !cr.inverse ? '启用' : '未启用' }
      ])
    })
    all.push({
      id: `clip-${cr.id}-in`,
      name: `├ ${cr.name} [remaining]`,
      type: 'clip-in',
      color: LAYER_TYPE_COLORS['clip-in'],
      visible: cr.enabled && cr.inverse,
      detail: '保留内部',
      indent: true,
      clipId: cr.id,
      canEditPointSize: false,
      attributes: buildAttributes([
        { label: '类型', value: '裁剪区域' },
        { label: '模式', value: 'remaining' },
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

// ── 日期时间与天气 ──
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

/** WMO weathercode → 天气描述 */
function weatherDesc(code) {
  if (code === 0) return '晴'
  if (code === 1) return '基本晴朗'
  if (code === 2) return '多云'
  if (code === 3) return '阴'
  if (code === 45 || code === 48) return '雾'
  if (code >= 51 && code <= 57) return '毛毛雨'
  if (code >= 61 && code <= 67) return '雨'
  if (code >= 71 && code <= 77) return '雪'
  if (code >= 80 && code <= 82) return '阵雨'
  if (code >= 85 && code <= 86) return '阵雪'
  if (code >= 95) return '雷暴'
  return '--'
}

/** WMO weathercode → 图标类型 */
function weatherIconTypeOf(code) {
  if (code === 0 || code === 1) return 'sun'
  if (code === 2 || code === 3) return 'cloud'
  if (code === 45 || code === 48) return 'fog'
  if ((code >= 51 && code <= 57) || (code >= 61 && code <= 67) || (code >= 80 && code <= 82)) return 'rain'
  if ((code >= 71 && code <= 77) || (code >= 85 && code <= 86)) return 'snow'
  if (code >= 95) return 'thunder'
  return 'cloud'
}

const weatherIconType = computed(() => weatherIconTypeOf(weatherInfo.value?.weathercode))
const weatherLabel = computed(() => weatherDesc(weatherInfo.value?.weathercode))
const weatherTemp = computed(() => (weatherInfo.value ? `${Math.round(weatherInfo.value.temperature)}°C` : '--'))

/** 获取北京（ENU 原点）实时天气（Open-Meteo，无需 Key） */
async function fetchWeather() {
  try {
    const resp = await fetch('https://api.open-meteo.com/v1/forecast?latitude=39.908&longitude=116.397&current_weather=true')
    if (!resp.ok) throw new Error(`weather request failed: ${resp.status}`)
    const data = await resp.json()
    weatherInfo.value = data.current_weather || null
  } catch (e) {
    console.warn('获取天气失败', e)
    weatherInfo.value = null
  }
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

  log('Cesium 引擎初始化完成（局部 ENU 坐标系 + 全球底图）', 'success')
  log('原点: 116.397°E, 39.908°N, 50m', 'info')
  log('局部坐标 (x, y, z) = 东, 北, 高（米）', 'info')

  await listIonAssets()

  // ── 日期时间与天气 ──
  clockTimer = setInterval(() => { now.value = new Date() }, 1000)
  fetchWeather()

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

    // maximumScreenSpaceError 越小瓦片加载层级越细、画面越细致（值越大越省性能），可在设置面板调整
    tileset.maximumScreenSpaceError = maxScreenSpaceError.value

    const tsName = assetName || `Asset ${assetId}`
    tilesets.value.push({
      assetId,
      name: tsName,
      primitive: tileset,
      visible: true,
      pointSize: DEFAULT_POINT_SIZE,
      boundingSphere: tileset.boundingSphere
    })
    applyTilesetPointSize(tilesets.value[tilesets.value.length - 1])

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
  const center = (dataBoundingSphere && dataBoundingSphere.center) || enuOrigin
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
  }
  applyClipPolygonCollection()
  log(visible
    ? (cr.inverse ? `${cr.name}: remaining` : `${cr.name}: segmented`)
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
  deactivateOtherTools('clip')
  isDrawingClip.value = true
  currentClipPoints.value = []
  clipDrawPlane = setupClipDrawPlane()
  setClipCameraFrozen(true)
  log('裁剪绘制: 视角已锁定，可在当前屏幕平面任意落点，右键完成多边形（至少3个点）', 'info')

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
  clipDrawPlane = null
  setClipCameraFrozen(false)
  log(`裁剪区域「${cr.name}」已创建（${pts.length} 个点），左键 segmented，切换 remaining 可看另一部分`, 'success')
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
  setClipCameraFrozen(false)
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

  // Cesium 的 inverse 是集合级属性（一个 tileset 只能挂一个 ClippingPolygonCollection），
  // 所以所有生效区域共享同一个模式；以最后一个区域的设置为准，模式混合时给出提示
  const last = activeClips[activeClips.length - 1]
  if (activeClips.some(cr => cr.inverse !== last.inverse)) {
    log('多个裁剪区域的模式不一致（segmented/remaining），已按最后操作的区域统一应用到全部区域', 'warn')
  }

  // 将全部激活的裁剪多边形合并进同一个集合，多个区域同时生效
  const polygons = activeClips.map(cr => new Cesium.ClippingPolygon({
    positions: Cesium.Cartesian3.fromDegreesArray(cr.lonLatArray)
  }))
  const freshCollection = new Cesium.ClippingPolygonCollection({
    polygons,
    inverse: last.inverse,
    enabled: true
  })
  last.polygonCollection = freshCollection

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
  log(cr.inverse ? `${cr.name}: 切换为 remaining` : `${cr.name}: 切换为 segmented`, 'info')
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
    // 右键：退出测量工具并清除选中的点与测量值
    clearMeasurement()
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
      font: 'bold 13px sans-serif',
      fillColor: Cesium.Color.fromCssColorString('#FF4D4F'),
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
/* ── App Shell ── */
#cesiumContainer {
  width: 100%;
  height: 100vh;
  position: fixed;
  top: 0;
  left: 0;
  z-index: 0;
}

/* ── 顶部渐黑遮罩（从渐隐线高度向上渐黑） ── */
.top-fade {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  height: 200px;
  background: linear-gradient(180deg, rgba(0, 0, 0, 0.72) 0%, rgba(0, 0, 0, 0) 100%);
  pointer-events: none;
  z-index: 100;
}

/* ── 右上角：日期时间与天气 HUD ── */
.datetime-weather {
  position: fixed;
  top: 16px;
  right: 16px;
  z-index: 200;
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 10px 18px;
  background: rgba(7, 26, 58, 0.72);
  backdrop-filter: blur(16px) saturate(1.4);
  -webkit-backdrop-filter: blur(16px) saturate(1.4);
  border: 1px solid rgba(0, 229, 255, 0.16);
  border-radius: 14px;
  box-shadow: 0 8px 40px rgba(0, 0, 0, 0.5), 0 0 20px rgba(0, 229, 255, 0.08), inset 0 1px 0 rgba(255, 255, 255, 0.05);
}
.dw-left { display: flex; flex-direction: column; }
.dw-time {
  font-family: 'JetBrains Mono', monospace;
  font-size: 26px;
  font-weight: 700;
  line-height: 1.1;
  letter-spacing: 0.04em;
  color: #00E5FF;
  text-shadow: 0 0 12px rgba(0, 229, 255, 0.5);
}
.dw-date {
  font-family: 'Inter', 'PingFang SC', 'Microsoft YaHei', sans-serif;
  font-size: 12px;
  letter-spacing: 0.04em;
  color: #B7E3F2;
  margin-top: 3px;
}
.dw-divider {
  width: 1px;
  height: 44px;
  background: linear-gradient(180deg, transparent, rgba(0, 229, 255, 0.4), transparent);
}
.dw-right { display: flex; flex-direction: column; align-items: center; gap: 1px; }
.dw-location {
  font-family: 'Inter', 'PingFang SC', 'Microsoft YaHei', sans-serif;
  font-size: 10px;
  letter-spacing: 0.2em;
  color: #00E5FF;
  opacity: 0.85;
}
.dw-weather-line { display: flex; align-items: center; gap: 6px; }
.dw-icon {
  width: 24px;
  height: 24px;
  color: #B7E3F2;
  filter: drop-shadow(0 0 4px rgba(0, 229, 255, 0.35));
}
.dw-icon.icon-sun { color: #F5C242; filter: drop-shadow(0 0 6px rgba(245, 194, 66, 0.5)); }
.dw-icon.icon-rain { color: #4DC9FF; }
.dw-icon.icon-snow { color: #E6FBFF; }
.dw-icon.icon-thunder { color: #F9735C; }
.dw-temp {
  font-family: 'JetBrains Mono', monospace;
  font-size: 18px;
  font-weight: 600;
  line-height: 1.1;
  color: #E6FBFF;
}
.dw-weather {
  font-family: 'Inter', 'PingFang SC', 'Microsoft YaHei', sans-serif;
  font-size: 11px;
  color: #B7E3F2;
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
  background: #060D22;
}

/* ── Scrollbar ── */
::-webkit-scrollbar {
  width: 4px;
}
::-webkit-scrollbar-track {
  background: transparent;
}
::-webkit-scrollbar-thumb {
  background: rgba(0, 229, 255, 0.3);
  border-radius: 2px;
}
::-webkit-scrollbar-thumb:hover {
  background: rgba(0, 229, 255, 0.45);
}

/* ── 顶部居中标题（科技感 HUD：半透明深蓝矩形框） ── */
.app-header {
  position: fixed;
  top: 16px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 200;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  padding: 12px 44px;
  /* 半透明深蓝矩形标题框 */
  background: rgba(7, 26, 58, 0.6);
  backdrop-filter: blur(14px) saturate(1.4);
  -webkit-backdrop-filter: blur(14px) saturate(1.4);
  border: 1px solid rgba(0, 229, 255, 0.5);
  border-radius: 6px;
  box-shadow:
    0 0 18px rgba(0, 220, 255, 0.35),
    inset 0 1px 0 rgba(255, 255, 255, 0.06);
  transition: all 0.3s ease;
}
.app-header:hover {
  border-color: rgba(0, 229, 255, 0.7);
  box-shadow:
    0 0 28px rgba(0, 220, 255, 0.5),
    inset 0 1px 0 rgba(255, 255, 255, 0.08);
}
.header-icon {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
  background: rgba(0, 229, 255, 0.12);
  border: 1px solid rgba(0, 229, 255, 0.35);
  border-radius: 6px;
  color: #00E5FF;
  filter: drop-shadow(0 0 8px rgba(0, 229, 255, 0.5));
}
.header-title {
  font-family: 'Inter', 'Helvetica Neue', -apple-system, BlinkMacSystemFont, Arial, sans-serif;
  font-weight: 700;
  font-size: 20px;
  letter-spacing: 0.08em;
  color: #FFFFFF;
  margin: 0;
  white-space: nowrap;
  /* 青蓝色微弱发光 */
  text-shadow: 0 0 14px rgba(0, 229, 255, 0.55);
}
/* 标题两侧渐隐横线 */
.h-line {
  position: absolute;
  top: 50%;
  transform: translateY(-50%);
  width: 500px;
  height: 2px;
  pointer-events: none;
}
.h-line.left {
  right: calc(100% + 10px);
  background: linear-gradient(90deg, rgba(0, 229, 255, 0) 0%, rgba(0, 229, 255, 0.55) 100%);
  box-shadow: 0 0 8px rgba(0, 229, 255, 0.35);
}
.h-line.right {
  left: calc(100% + 10px);
  background: linear-gradient(90deg, rgba(0, 229, 255, 0.55) 0%, rgba(0, 229, 255, 0) 100%);
  box-shadow: 0 0 8px rgba(0, 229, 255, 0.35);
}

/* ── 右侧工具栏 ── */
.side-toolbar {
  position: fixed;
  top: 50%;
  right: 16px;
  transform: translateY(-50%);
  z-index: 200;
  display: flex;
  flex-direction: column;
  width: 260px;
  padding: 0;
  max-height: calc(100vh - 80px);
  overflow-y: auto;
  /* 隐藏滚动条：避免其占用右侧 padding 导致左右边距不对称（仍可滚轮滚动） */
  scrollbar-width: none;
  -ms-overflow-style: none;
  background: rgba(7, 26, 58, 0.72);
  backdrop-filter: blur(16px) saturate(1.4);
  -webkit-backdrop-filter: blur(16px) saturate(1.4);
  border: 1px solid rgba(0, 229, 255, 0.16);
  border-radius: 14px;
  box-shadow: 0 8px 40px rgba(0, 0, 0, 0.5), 0 0 20px rgba(0, 229, 255, 0.06), inset 0 1px 0 rgba(255, 255, 255, 0.05);
}
/* Webkit/Chromium 内核隐藏滚动条 */
.side-toolbar::-webkit-scrollbar {
  display: none;
}
/* 工具栏顶部整条标题栏：平台功能 */
.toolbar-header {
  width: 100%;
  padding: 15px 0 14px;
  text-align: center;
  background: linear-gradient(180deg, rgba(34, 82, 122, 0.9) 0%, rgba(20, 58, 88, 0.95) 60%, rgba(12, 38, 64, 0.85) 100%);
  border-bottom: 1px solid rgba(0, 229, 255, 0.3);
  box-shadow: 0 2px 14px rgba(0, 229, 255, 0.1), inset 0 1px 0 rgba(255, 255, 255, 0.08);
}
.toolbar-header-title {
  font-family: 'Inter', 'PingFang SC', 'Microsoft YaHei', sans-serif;
  font-size: 16px;
  font-weight: 700;
  letter-spacing: 0.12em;
  color: #00E5FF;
  text-shadow: 0 0 10px rgba(0, 229, 255, 0.6);
  white-space: nowrap;
}
.toolbar-header-title::after {
  content: '';
  display: block;
  width: 40px;
  height: 1px;
  margin: 6px auto 0;
  background: linear-gradient(90deg, transparent, rgba(0, 229, 255, 0.8), transparent);
  box-shadow: 0 0 6px rgba(0, 229, 255, 0.6);
}
.toolbar-body {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 8px;
  padding: 12px 10px 16px;
}
/* 大功能分组标题：居中、近白色，横跨两栏，无底色无发光 */
.toolbar-card-title {
  font-family: 'Inter', 'PingFang SC', 'Microsoft YaHei', sans-serif;
  font-weight: 700;
  font-size: 13px;
  letter-spacing: 0.06em;
  text-align: center;
  color: #E6FBFF;
  padding: 4px 2px 8px;
  grid-column: 1 / -1;
  border-bottom: 1px solid rgba(0, 229, 255, 0.18);
  margin-bottom: 2px;
}
/* 功能组件：两栏瓦片式按钮，自带底色，文字更亮 */
.toolbar-btn {
  --accent: #00E5FF;
  width: 100%;
  min-height: 64px;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 4px;
  padding: 8px 6px;
  background: rgba(16, 44, 92, 0.6);
  border: 1px solid rgba(0, 229, 255, 0.16);
  border-radius: 10px;
  color: #E6FBFF;
  cursor: pointer;
  transition: all 0.2s ease;
  position: relative;
  text-align: center;
}
/* 不同工具各自独立的跳色（图标、左侧竖条、hover/active 均跟随） */
.toolbar-btn.accent-blue   { --accent: #4DA6FF; }
.toolbar-btn.accent-green  { --accent: #3EDC97; }
.toolbar-btn.accent-amber  { --accent: #F5C242; }
.toolbar-btn.accent-orange { --accent: #FF8A4D; }
.toolbar-btn.accent-violet { --accent: #B57BFF; }
.toolbar-btn.accent-pink   { --accent: #FF6B9D; }
.toolbar-btn.accent-teal   { --accent: #00D9C0; }
.toolbar-btn.accent-indigo { --accent: #9AA7FF; }
.toolbar-btn.accent-mint   { --accent: #5EEAD4; }
/* 左侧竖向跳色条 */
.toolbar-btn::before {
  content: '';
  position: absolute;
  left: 0;
  top: 10px;
  bottom: 10px;
  width: 3px;
  border-radius: 0 3px 3px 0;
  background: var(--accent);
  box-shadow: 0 0 8px var(--accent);
  transition: opacity 0.2s ease;
}
.toolbar-btn:hover {
  background: color-mix(in srgb, var(--accent) 14%, transparent);
  border-color: color-mix(in srgb, var(--accent) 45%, transparent);
  box-shadow: 0 0 14px color-mix(in srgb, var(--accent) 25%, transparent);
}
.toolbar-btn.active {
  color: var(--accent);
  background: color-mix(in srgb, var(--accent) 20%, transparent);
  border-color: color-mix(in srgb, var(--accent) 55%, transparent);
  box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--accent) 30%, transparent), 0 0 16px color-mix(in srgb, var(--accent) 30%, transparent);
}
.toolbar-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}
.toolbar-btn:disabled:hover {
  background: rgba(16, 44, 92, 0.6);
  border-color: rgba(0, 229, 255, 0.16);
  box-shadow: none;
}
.toolbar-btn svg {
  width: 20px;
  height: 20px;
  flex-shrink: 0;
  color: var(--accent);
  filter: drop-shadow(0 0 4px color-mix(in srgb, var(--accent) 50%, transparent));
}
.toolbar-text {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2px;
  width: 100%;
  min-width: 0;
}
.toolbar-label {
  font-family: 'Inter', 'PingFang SC', 'Microsoft YaHei', sans-serif;
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 0.02em;
  color: #E6FBFF;
  white-space: nowrap;
}
.toolbar-desc {
  font-family: 'Inter', 'PingFang SC', 'Microsoft YaHei', sans-serif;
  font-size: 9px;
  line-height: 1.4;
  letter-spacing: 0.02em;
  color: #9AA9BD;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
/* hover/active 时略提亮，但仍低于主标题亮度，保持主次层级 */
.toolbar-btn:hover .toolbar-desc,
.toolbar-btn.active .toolbar-desc {
  color: #C7D4E3;
}

/* ── 模式切换：过渡时图标脉冲动画 ── */
.toolbar-btn.switching svg {
  animation: modeBtnPulse 0.45s ease;
}
@keyframes modeBtnPulse {
  0% { transform: scale(1); }
  50% { transform: scale(1.35); }
  100% { transform: scale(1); }
}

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
  background: rgba(7, 26, 58, 0.72);
  backdrop-filter: blur(8px);
  -webkit-backdrop-filter: blur(8px);
  border: 1px solid rgba(0, 229, 255, 0.2);
  border-radius: 8px;
  font-family: 'JetBrains Mono', monospace;
  font-size: 12px;
  color: #E6FBFF;
  pointer-events: none;
  white-space: nowrap;
}
.coord-item {
  color: #00E5FF;
}
.coord-item + .coord-item {
  color: #4DC9FF;
}
.coord-item + .coord-item + .coord-item {
  color: #B7E3F2;
}
</style>
