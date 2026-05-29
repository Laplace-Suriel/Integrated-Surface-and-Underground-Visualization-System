<template>
  <div class="control-panel">
    <div class="panel-header">
      <h3>数据控制台</h3>
      <button class="toggle-btn" @click="$emit('toggle')">✕</button>
    </div>

    <div class="section">
      <div class="section-title">上传到 Cesium Ion</div>
      <div class="file-upload">
        <label class="upload-btn primary" :class="{ loading: ionUploading }">
          {{ ionUploading ? '上传中...' : '选择文件并上传到 Cesium Ion' }}
          <input
            type="file"
            accept=".las,.laz,.pcd,.ply,.obj,.gltf,.glb,.tif,.tiff,.geotiff,.kml,.kmz,.geojson,.czml"
            @change="onFileSelectAndUpload"
            hidden
            :disabled="ionUploading"
          />
        </label>
      </div>
      <div v-if="ionUploadQueue.length > 0" class="upload-queue">
        <div
          v-for="item in ionUploadQueue"
          :key="item.id"
          class="upload-item"
          :class="item.status"
        >
          <div class="upload-info">
            <span class="upload-name">{{ item.name }}</span>
            <span class="upload-status-tag">{{ statusLabel(item.status) }}</span>
          </div>
          <div v-if="item.status === 'uploading' || item.status === 'processing'" class="progress-bar">
            <div class="progress-fill" :style="{ width: item.percent + '%' }"></div>
          </div>
        </div>
      </div>
    </div>

    <div v-if="layers.length > 0" class="section">
      <div class="section-title">已加载图层</div>
      <div
        v-for="layer in layers"
        :key="layer.id"
        class="layer-item"
        @contextmenu.prevent="onContextMenu($event, layer)"
      >
        <div class="layer-row">
          <label class="toggle-label">
            <input type="checkbox" :checked="layer.visible" @change="$emit('toggle-layer', { id: layer.id, visible: $event.target.checked })" />
            <span>{{ layer.name }}</span>
          </label>
          <span class="tag">{{ layer.detail }}</span>
        </div>
      </div>
    </div>

    <div class="section">
      <div class="section-title">示例数据</div>
      <button class="action-btn" :class="{ loading: isLoading }" :disabled="isLoading" @click="$emit('generate-sample')">
        {{ isLoading ? '加载中...' : '加载 Columbia 大学点云 (Asset 16421)' }}
      </button>
      <button
        class="action-btn list-btn"
        :class="{ loading: ionAssetsLoading }"
        :disabled="ionAssetsLoading"
        @click="$emit('list-assets')"
      >
        {{ ionAssetsLoading ? '获取中...' : '列出我的 Assets' }}
      </button>
      <div v-if="ionAssets.length > 0" class="ion-assets-panel">
        <div class="ion-assets-header">
          <span>我的 Ion Assets ({{ ionAssets.length }})</span>
          <button class="mini-close" @click="$emit('update:ionAssets', [])">✕</button>
        </div>
        <div class="ion-assets-list">
          <div
            v-for="asset in ionAssets"
            :key="asset.id"
            class="ion-asset-item"
            @click="$emit('load-tileset', asset.id, asset.name)"
          >
            <div class="asset-info">
              <span class="asset-name">{{ asset.name || `Asset ${asset.id}` }}</span>
              <span class="asset-id">#{{ asset.id }}</span>
            </div>
            <div class="asset-meta">
              <span class="asset-type-tag" :class="asset.type.toLowerCase()">{{ asset.type }}</span>
              <span class="asset-status" :class="asset.status?.toLowerCase()">{{ asset.status }}</span>
            </div>
          </div>
        </div>
      </div>
      <div v-if="ionUploadHistory.length > 0" class="upload-history">
        <div class="upload-history-header">上传历史</div>
        <div
          v-for="item in ionUploadHistory"
          :key="item.id"
          class="upload-history-item"
          @click="$emit('load-tileset', item.id, item.name)"
        >
          <span class="history-name">{{ item.name }}</span>
          <span class="history-meta">#{{ item.id }} | {{ item.time }}</span>
        </div>
      </div>
    </div>

    <div class="section">
      <div class="section-title">ENU 原点设置</div>
      <div class="enu-inputs">
        <div class="enu-row">
          <label class="enu-label">经度 (Lon)</label>
          <input class="enu-input" v-model.number="enuInputLon" type="number" step="0.001" placeholder="116.397" />
        </div>
        <div class="enu-row">
          <label class="enu-label">纬度 (Lat)</label>
          <input class="enu-input" v-model.number="enuInputLat" type="number" step="0.001" placeholder="39.908" />
        </div>
        <div class="enu-row">
          <label class="enu-label">高程 (H/m)</label>
          <input class="enu-input" v-model.number="enuInputHeight" type="number" step="1" placeholder="50" />
        </div>
        <button class="action-btn small enu-btn" @click="applyEnuOrigin">应用原点</button>
      </div>
    </div>

    <div class="section">
      <div class="section-title">相机漫游</div>
      <div class="btn-group">
        <button class="action-btn small" @click="$emit('fly-to', 'top')">俯视图</button>
        <button class="action-btn small" @click="$emit('fly-to', 'perspective')">透视图</button>
        <button class="action-btn small" @click="$emit('fly-to', 'data')">聚焦数据</button>
      </div>
      <div class="btn-group">
        <button class="action-btn small" :class="{ active: isOrbiting }" @click="$emit('toggle-orbit')">
          {{ isOrbiting ? '● 漫游中' : '○ 环绕漫游' }}
        </button>
      </div>
      <div class="btn-group">
        <button class="action-btn small" :class="{ active: terrainEnabled }" @click="$emit('toggle-terrain')">
          {{ terrainEnabled ? '地形 开' : '地形 关' }}
        </button>
      </div>
    </div>

    <div
      v-if="contextMenu.show"
      class="context-menu"
      :style="{ left: contextMenu.x + 'px', top: contextMenu.y + 'px' }"
    >
      <div class="context-item" @click="onContextAction('zoom')">Zoom To</div>
      <div class="context-item" @click="onContextAction('delete')">Delete</div>
      <div class="context-item" @click="onContextAction('props')">属性</div>
    </div>
  </div>
</template>

<script setup>
import { reactive, ref, watch, onMounted, onUnmounted } from 'vue'

const props = defineProps({
  layers: Array,
  isLoading: Boolean,
  isOrbiting: Boolean,
  ionAssets: { type: Array, default: () => [] },
  ionAssetsLoading: { type: Boolean, default: false },
  ionUploadQueue: { type: Array, default: () => [] },
  ionUploadHistory: { type: Array, default: () => [] },
  ionUploading: { type: Boolean, default: false },
  terrainEnabled: { type: Boolean, default: true },
  enuLon: { type: Number, default: 116.397 },
  enuLat: { type: Number, default: 39.908 },
  enuHeight: { type: Number, default: 50 }
})

const emit = defineEmits([
  'toggle',
  'toggle-layer',
  'delete-layer',
  'zoom-to-layer',
  'show-layer-props',
  'generate-sample',
  'fly-to',
  'toggle-orbit',
  'toggle-terrain',
  'load-tileset',
  'list-assets',
  'upload-ion',
  'update:ionAssets',
  'update-enu-origin'
])

const contextMenu = reactive({ show: false, x: 0, y: 0, layer: null })

const enuInputLon = ref(props.enuLon)
const enuInputLat = ref(props.enuLat)
const enuInputHeight = ref(props.enuHeight)

watch(() => props.enuLon, (v) => { enuInputLon.value = v })
watch(() => props.enuLat, (v) => { enuInputLat.value = v })
watch(() => props.enuHeight, (v) => { enuInputHeight.value = v })

function applyEnuOrigin() {
  const lon = parseFloat(enuInputLon.value)
  const lat = parseFloat(enuInputLat.value)
  const height = parseFloat(enuInputHeight.value)
  if (isNaN(lon) || isNaN(lat) || isNaN(height)) return
  emit('update-enu-origin', lon, lat, height)
}

function onFileSelectAndUpload(e) {
  const file = e.target.files[0]
  if (!file) return
  e.target.value = ''
  emit('upload-ion', file)
}

function statusLabel(status) {
  const labels = {
    creating: '创建中',
    uploading: '上传中',
    processing: '处理中',
    completed: '已完成',
    error: '失败'
  }
  return labels[status] || status
}

function onContextMenu(event, layer) {
  contextMenu.show = true
  contextMenu.x = event.clientX
  contextMenu.y = event.clientY
  contextMenu.layer = layer
}

function onContextAction(action) {
  if (!contextMenu.layer) return
  const layerId = contextMenu.layer.id
  hideContextMenu()
  if (action === 'zoom') emit('zoom-to-layer', { id: layerId })
  else if (action === 'delete') emit('delete-layer', { id: layerId })
  else if (action === 'props') emit('show-layer-props', { id: layerId })
}

function hideContextMenu() {
  contextMenu.show = false
  contextMenu.layer = null
}

function onDocumentClick() {
  hideContextMenu()
}

onMounted(() => {
  document.addEventListener('click', onDocumentClick)
})

onUnmounted(() => {
  document.removeEventListener('click', onDocumentClick)
})
</script>

<style scoped>
.control-panel {
  position: absolute;
  top: 12px;
  left: 12px;
  width: 280px;
  max-height: calc(100vh - 60px);
  overflow-y: auto;
  background: rgba(30, 30, 40, 0.93);
  backdrop-filter: blur(12px);
  border-radius: 12px;
  padding: 16px;
  color: #e0e0e0;
  font-size: 13px;
  z-index: 100;
  box-shadow: 0 4px 24px rgba(0, 0, 0, 0.4);
  border: 1px solid rgba(255, 255, 255, 0.08);
  opacity: 0.8;
}

.panel-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
  padding-bottom: 12px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.1);
}

.panel-header h3 {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
  color: #fff;
  letter-spacing: 0.5px;
}

.toggle-btn {
  background: none;
  border: none;
  color: #888;
  font-size: 16px;
  cursor: pointer;
  padding: 2px 6px;
  border-radius: 4px;
}

.toggle-btn:hover {
  color: #fff;
  background: rgba(255, 255, 255, 0.1);
}

.section {
  margin-bottom: 14px;
  padding-bottom: 14px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.06);
}

.upload-queue {
  margin-top: 8px;
}

.upload-item {
  padding: 6px 8px;
  border-radius: 6px;
  background: rgba(0, 0, 0, 0.2);
  margin-bottom: 4px;
}

.upload-item.error {
  border-left: 2px solid #e57373;
}

.upload-item.completed {
  border-left: 2px solid #81c784;
}

.upload-item.processing {
  border-left: 2px solid #ffd54f;
}

.upload-info {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: 11px;
}

.upload-name {
  color: #ccc;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  flex: 1;
}

.upload-status-tag {
  font-size: 9px;
  padding: 1px 5px;
  border-radius: 3px;
  white-space: nowrap;
  margin-left: 6px;
}

.upload-item.uploading .upload-status-tag { background: rgba(138, 180, 248, 0.2); color: #8ab4f8; }
.upload-item.creating .upload-status-tag { background: rgba(138, 180, 248, 0.15); color: #8ab4f8; }
.upload-item.processing .upload-status-tag { background: rgba(255, 213, 79, 0.2); color: #ffd54f; }
.upload-item.completed .upload-status-tag { background: rgba(129, 199, 132, 0.2); color: #81c784; }
.upload-item.error .upload-status-tag { background: rgba(229, 115, 115, 0.2); color: #e57373; }

.progress-bar {
  margin-top: 4px;
  height: 3px;
  background: rgba(255, 255, 255, 0.1);
  border-radius: 2px;
  overflow: hidden;
}

.progress-fill {
  height: 100%;
  background: #8ab4f8;
  border-radius: 2px;
  transition: width 0.5s;
}

.upload-history {
  margin-top: 6px;
}

.upload-history-header {
  font-size: 10px;
  color: #888;
  margin-bottom: 4px;
  text-transform: uppercase;
  letter-spacing: 0.5px;
}

.upload-history-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 4px 6px;
  border-radius: 4px;
  cursor: pointer;
  font-size: 11px;
  transition: background 0.12s;
}

.upload-history-item:hover {
  background: rgba(138, 180, 248, 0.12);
}

.history-name {
  color: #ccc;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  flex: 1;
}

.history-meta {
  color: #888;
  font-size: 10px;
  white-space: nowrap;
  margin-left: 6px;
}

.section:last-child {
  margin-bottom: 0;
  padding-bottom: 0;
  border-bottom: none;
}

.section-title {
  font-size: 12px;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 1px;
  color: #8ab4f8;
  margin-bottom: 8px;
}

.file-upload {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-bottom: 6px;
}

.upload-btn {
  display: flex;
  justify-content: center;
  padding: 10px 14px;
  border-radius: 8px;
  cursor: pointer;
  font-size: 13px;
  font-weight: 600;
  transition: all 0.2s;
  text-align: center;
}

.upload-btn.primary {
  background: rgba(138, 180, 248, 0.2);
  color: #8ab4f8;
  border: 1px dashed rgba(138, 180, 248, 0.4);
}

.upload-btn.primary:hover {
  background: rgba(138, 180, 248, 0.3);
  border-color: rgba(138, 180, 248, 0.6);
}

.upload-btn.loading {
  opacity: 0.6;
  cursor: not-allowed;
}

.enu-inputs {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.enu-row {
  display: flex;
  align-items: center;
  gap: 8px;
}

.enu-label {
  font-size: 11px;
  color: #aaa;
  width: 80px;
  flex-shrink: 0;
}

.enu-input {
  flex: 1;
  background: rgba(0, 0, 0, 0.3);
  border: 1px solid rgba(255, 255, 255, 0.12);
  border-radius: 4px;
  color: #e0e0e0;
  font-size: 12px;
  padding: 4px 8px;
  outline: none;
  transition: border-color 0.2s;
  font-family: 'Consolas', 'Courier New', monospace;
}

.enu-input:focus {
  border-color: #8ab4f8;
}

.enu-btn {
  margin-top: 4px;
  width: 100%;
  background: rgba(138, 180, 248, 0.15);
  color: #8ab4f8;
  border: 1px solid rgba(138, 180, 248, 0.3);
}

.enu-btn:hover {
  background: rgba(138, 180, 248, 0.25);
}

.layer-item {
  margin-bottom: 6px;
  border-radius: 6px;
  cursor: context-menu;
  transition: background 0.15s;
}

.layer-item:hover {
  background: rgba(255, 255, 255, 0.04);
}

.layer-item:last-child {
  margin-bottom: 0;
}

.layer-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 6px 8px;
  border-radius: 6px;
}

.toggle-label {
  display: flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
  font-size: 12px;
}

.toggle-label input[type="checkbox"] {
  accent-color: #8ab4f8;
}

.tag {
  font-size: 10px;
  color: #888;
  background: rgba(255, 255, 255, 0.08);
  padding: 2px 6px;
  border-radius: 4px;
  white-space: nowrap;
}

.btn-group {
  display: flex;
  gap: 6px;
  margin-bottom: 6px;
}

.btn-group:last-child {
  margin-bottom: 0;
}

.action-btn {
  flex: 1;
  padding: 7px 12px;
  background: rgba(255, 255, 255, 0.06);
  color: #ccc;
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 6px;
  cursor: pointer;
  font-size: 12px;
  transition: all 0.2s;
}

.action-btn:hover {
  background: rgba(255, 255, 255, 0.12);
  color: #fff;
}

.action-btn.small {
  font-size: 11px;
  padding: 6px 8px;
}

.action-btn.active {
  background: rgba(138, 180, 248, 0.2);
  border-color: rgba(138, 180, 248, 0.4);
  color: #8ab4f8;
}

.action-btn.loading {
  opacity: 0.6;
  cursor: not-allowed;
}

.context-menu {
  position: fixed;
  z-index: 1000;
  background: rgba(40, 40, 50, 0.96);
  backdrop-filter: blur(12px);
  border: 1px solid rgba(255, 255, 255, 0.12);
  border-radius: 8px;
  padding: 4px 0;
  min-width: 130px;
  box-shadow: 0 8px 32px rgba(0, 0, 0, 0.5);
}

.context-item {
  padding: 8px 16px;
  cursor: pointer;
  font-size: 13px;
  color: #ccc;
  transition: background 0.12s;
}

.context-item:hover {
  background: rgba(138, 180, 248, 0.2);
  color: #fff;
}

.list-btn {
  margin-top: 8px;
  width: 100%;
}

.ion-assets-panel {
  margin-top: 8px;
  border: 1px solid rgba(138, 180, 248, 0.25);
  border-radius: 8px;
  background: rgba(0, 0, 0, 0.25);
  overflow: hidden;
}

.ion-assets-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 8px 10px;
  font-size: 11px;
  font-weight: 600;
  color: #8ab4f8;
  background: rgba(138, 180, 248, 0.08);
  border-bottom: 1px solid rgba(138, 180, 248, 0.15);
}

.mini-close {
  background: none;
  border: none;
  color: #888;
  font-size: 12px;
  cursor: pointer;
  padding: 0 4px;
  line-height: 1;
}

.mini-close:hover {
  color: #fff;
}

.ion-assets-list {
  max-height: 220px;
  overflow-y: auto;
}

.ion-asset-item {
  padding: 7px 10px;
  cursor: pointer;
  border-bottom: 1px solid rgba(255, 255, 255, 0.04);
  transition: background 0.12s;
}

.ion-asset-item:last-child {
  border-bottom: none;
}

.ion-asset-item:hover {
  background: rgba(138, 180, 248, 0.12);
}

.asset-info {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 3px;
}

.asset-name {
  font-size: 12px;
  color: #e0e0e0;
  font-weight: 500;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  flex: 1;
}

.asset-id {
  font-size: 10px;
  color: #888;
  margin-left: 8px;
  flex-shrink: 0;
}

.asset-meta {
  display: flex;
  gap: 6px;
  align-items: center;
}

.asset-type-tag {
  font-size: 9px;
  padding: 1px 5px;
  border-radius: 3px;
  font-weight: 600;
  text-transform: uppercase;
}

.asset-type-tag.threetiles {
  background: rgba(138, 180, 248, 0.2);
  color: #8ab4f8;
}

.asset-type-tag.terrain {
  background: rgba(129, 199, 132, 0.2);
  color: #81c784;
}

.asset-type-tag.imagery {
  background: rgba(255, 213, 79, 0.2);
  color: #ffd54f;
}

.asset-status {
  font-size: 9px;
  padding: 1px 5px;
  border-radius: 3px;
  background: rgba(255, 255, 255, 0.06);
  color: #aaa;
}

.asset-status.completed {
  color: #81c784;
  background: rgba(129, 199, 132, 0.12);
}

::-webkit-scrollbar {
  width: 4px;
}

::-webkit-scrollbar-track {
  background: transparent;
}

::-webkit-scrollbar-thumb {
  background: rgba(255, 255, 255, 0.15);
  border-radius: 2px;
}
</style>
