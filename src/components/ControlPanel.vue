<template>
  <div class="control-panel">
    <div class="panel-header">
      <div class="panel-header-left">
        <span class="status-dot" :class="{ active: layers.length > 0 }"></span>
        <h3 class="panel-title">GeoView</h3>
      </div>
      <button class="panel-toggle" @click="$emit('toggle')" title="收起面板">
        <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
          <path d="M6 4L10 8L6 12" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>
        </svg>
      </button>
    </div>

    <div class="panel-body">
    <div class="section">
      <div class="section-title">上传队列</div>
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
      <div v-else class="empty-hint">暂无上传任务，请从「数据加载」按钮上传文件</div>
    </div>

    <div class="section">
      <div class="section-title">已加载图层</div>
      <div class="layer-list">
        <div
          v-for="layer in layers"
          :key="layer.id"
          class="layer-item"
          :class="{
            'layer-sub': layer.indent,
            selected: selectedLayerId === layer.id
          }"
          @click.stop="$emit('select-layer', layer.id)"
          @contextmenu.prevent="onContextMenu($event, layer)"
        >
          <div class="layer-row">
            <label class="toggle-label" :class="{ 'toggle-sub': layer.indent }">
              <input type="checkbox" :checked="layer.visible" @change.stop="$emit('toggle-layer', { id: layer.id, visible: $event.target.checked })" />
              <span>{{ layer.name }}</span>
            </label>
            <span v-if="layer.detail" class="tag">{{ layer.detail }}</span>
          </div>
        </div>
      </div>

      <div class="property-panel" @click.stop>
        <div class="props-title">属性表</div>
        <template v-if="selectedLayer">
          <div class="props-object-name">{{ selectedLayerName }}</div>
          <div class="props-table">
            <div
              v-for="row in selectedLayer.attributes"
              :key="row.label"
              class="props-row"
            >
              <span class="props-label">{{ row.label }}</span>
              <span class="props-value">{{ row.value }}</span>
            </div>
          </div>
          <div v-if="selectedLayer.canEditPointSize" class="props-editor">
            <label class="props-editor-label" :for="`point-size-${selectedLayer.id}`">Point size</label>
            <div class="point-size-control">
              <input
                :id="`point-size-${selectedLayer.id}`"
                class="point-size-range"
                type="range"
                min="1"
                max="20"
                step="0.5"
                :value="selectedLayer.pointSize"
                @input="emitPointSize(selectedLayer.id, $event.target.value)"
              />
              <input
                class="point-size-input"
                type="number"
                min="1"
                max="20"
                step="0.5"
                :value="selectedLayer.pointSize"
                @input="emitPointSize(selectedLayer.id, $event.target.value)"
              />
            </div>
          </div>
        </template>
      </div>
    </div>

    <div class="section">
      <div class="section-title">地形</div>
      <div class="btn-group">
        <button class="action-btn small" :class="{ active: terrainEnabled }" @click="$emit('toggle-terrain')">
          {{ terrainEnabled ? '地形 开' : '地形 关' }}
        </button>
      </div>
    </div>

    <!-- ── 操作面板：选中对象后显示 ── -->
    <div v-if="selectedLayer" class="section">
      <div class="section-title">
        {{ selectedLayerName }} 操作
      </div>
      <!-- 通用操作 -->
      <div class="btn-group">
        <button class="action-btn small" @click="$emit('zoom-to-layer', { id: selectedLayerId })">聚焦</button>
        <button class="action-btn small" @click="$emit('delete-layer', { id: selectedLayerId })">删除</button>
        <button class="action-btn small" @click="$emit('show-layer-props', { id: selectedLayerId })">属性</button>
      </div>

      <!-- Tileset 特有：多边形裁剪区域列表 -->
      <template v-if="isSelectedTileset">
        <div v-if="clipRegions.length > 0" class="clip-region-list">
          <div class="ops-divider"></div>
          <div class="ops-subtitle">多边形裁剪</div>
          <div v-for="cr in clipRegions" :key="cr.id" class="clip-region-item">
            <div class="clip-region-info">
              <span class="clip-region-name">{{ cr.name }}</span>
              <span class="tag">{{ cr.points.length }} 点</span>
            </div>
            <div class="clip-region-actions">
              <button
                class="mini-btn"
                :class="{ active: cr.inverse }"
                @click="$emit('toggle-clip-inverse', cr.id)"
              >{{ cr.inverse ? 'remaining' : 'segmented' }}</button>
              <button class="mini-btn danger" @click="$emit('remove-clip-region', cr.id)" title="删除">✕</button>
            </div>
          </div>
        </div>
      </template>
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
import { reactive, ref, computed, onMounted, onUnmounted } from 'vue'

const props = defineProps({
  layers: Array,
  isLoading: Boolean,
  ionUploadQueue: { type: Array, default: () => [] },
  ionUploading: { type: Boolean, default: false },
  terrainEnabled: { type: Boolean, default: true },
  clipRegions: { type: Array, default: () => [] },
  clipTargetTilesetId: { type: Number, default: null },
  tilesets: { type: Array, default: () => [] },
  selectedLayerId: { type: String, default: null }
})

const emit = defineEmits([
  'toggle',
  'toggle-layer',
  'delete-layer',
  'zoom-to-layer',
  'show-layer-props',
  'toggle-terrain',
  'remove-clip-region',
  'toggle-clip-inverse',
  'set-clip-target',
  'select-layer',
  'update-layer-point-size'
])

// ── 选中对象相关 ──
const selectedLayer = computed(() => {
  if (!props.selectedLayerId) return null
  return props.layers.find(l => l.id === props.selectedLayerId) || null
})
const selectedLayerName = computed(() => {
  return selectedLayer.value?.name || '选中对象'
})
const isSelectedTileset = computed(() => {
  return selectedLayer.value?.type === 'tileset'
})

const contextMenu = reactive({ show: false, x: 0, y: 0, layer: null })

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

function emitPointSize(layerId, value) {
  emit('update-layer-point-size', {
    id: layerId,
    pointSize: Number(value)
  })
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
/* === Design Tokens === */
:root {
  --bg-surface: rgba(11, 13, 20, 0.82);
  --bg-elevated: rgba(26, 30, 46, 0.7);
  --bg-hover: rgba(108, 142, 239, 0.08);
  --border-subtle: rgba(232, 237, 245, 0.06);
  --border-accent: rgba(108, 142, 239, 0.2);
  --text-primary: #E8EDF5;
  --text-secondary: #7A8499;
  --text-muted: #5A6377;
  --accent-blue: #6C8EEF;
  --accent-teal: #38D9A9;
  --accent-coral: #F9735C;
  --radius-sm: 6px;
  --radius-md: 10px;
  --radius-lg: 14px;
}
.control-panel {
  position: fixed; top: 16px; left: 16px; z-index: 100;
  width: 320px; max-height: calc(100vh - 80px);
  background: var(--bg-surface);
  backdrop-filter: blur(24px) saturate(1.4);
  -webkit-backdrop-filter: blur(24px) saturate(1.4);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-lg);
  box-shadow: 0 8px 40px rgba(0,0,0,0.5), inset 0 1px 0 rgba(255,255,255,0.04);
  display: flex; flex-direction: column; overflow: hidden;
  transition: transform 0.35s cubic-bezier(0.16,1,0.3,1), opacity 0.25s ease;
}
.panel-header {
  display: flex; align-items: center; justify-content: space-between;
  padding: 14px 16px 12px; border-bottom: 1px solid var(--border-subtle); flex-shrink: 0;
}
.panel-header-left { display: flex; align-items: center; gap: 10px; }
.status-dot {
  width: 8px; height: 8px; border-radius: 50%; background: var(--text-muted);
  transition: background 0.35s ease, box-shadow 0.35s ease;
}
.status-dot.active { background: var(--accent-teal); box-shadow: 0 0 8px rgba(56,217,169,0.4); }
.panel-title {
  font-family: 'Inter',sans-serif; font-weight: 600; font-size: 15px;
  letter-spacing: -0.01em; color: var(--text-primary); margin: 0;
}
.panel-toggle {
  background: none; border: none; color: var(--text-muted);
  cursor: pointer; padding: 4px; border-radius: var(--radius-sm);
  display: flex; align-items: center; justify-content: center;
  transition: color 0.2s, background 0.2s;
}
.panel-toggle:hover { color: var(--text-primary); background: var(--bg-hover); }
.panel-body {
  flex: 1; overflow-y: auto; padding: 12px 16px 16px;
  display: flex; flex-direction: column; gap: 12px;
}
.section { display: flex; flex-direction: column; gap: 8px; }
.section-title {
  font-family: 'Inter',sans-serif; font-weight: 600; font-size: 11px;
  text-transform: uppercase; letter-spacing: 0.06em; color: var(--text-secondary); padding: 0 0 2px 0;
}
.section-title.collapsible { cursor: pointer; user-select: none; display: flex; align-items: center; gap: 4px; padding: 4px 0; margin: -4px 0; }
.section-title.collapsible:hover { color: var(--text-primary); }
.collapse-arrow { font-size: 8px; color: var(--text-muted); transition: transform 0.2s; display: inline-block; }
.collapse-arrow.expanded { transform: rotate(90deg); }
.action-btn {
  padding: 8px 14px; background: var(--bg-elevated); color: var(--text-primary);
  border: 1px solid var(--border-subtle); border-radius: var(--radius-md);
  cursor: pointer; font-family: 'Inter',sans-serif; font-size: 12px; font-weight: 500;
  transition: all 0.2s ease; text-align: center;
}
.action-btn:hover { background: var(--bg-hover); border-color: var(--border-accent); color: #fff; }
.action-btn:active { transform: scale(0.98); }
.action-btn.loading { opacity: 0.5; cursor: not-allowed; pointer-events: none; }
.action-btn.loading::after {
  content: ''; display: inline-block; width: 12px; height: 12px; margin-left: 6px;
  border: 1.5px solid var(--text-secondary); border-top-color: var(--accent-blue);
  border-radius: 50%; animation: spin 0.6s linear infinite; vertical-align: middle;
}
@keyframes spin { to { transform: rotate(360deg); } }
.action-btn.active { background: rgba(249,115,92,0.12); border-color: rgba(249,115,92,0.3); color: var(--accent-coral); }
.action-btn.primary { background: rgba(108,142,239,0.12); border-color: rgba(108,142,239,0.2); color: var(--accent-blue); }
.action-btn.primary:hover { background: rgba(108,142,239,0.2); border-color: rgba(108,142,239,0.35); }
.action-btn.small { font-size: 11px; padding: 6px 10px; }
.btn-group { display: flex; gap: 6px; }
.btn-group .action-btn { flex: 1; }
.upload-queue { display: flex; flex-direction: column; gap: 4px; }
.empty-hint { font-size: 12px; color: var(--text-secondary, #7A8499); padding: 8px 0; text-align: center; }
.upload-item { padding: 8px 10px; background: var(--bg-elevated); border-radius: var(--radius-sm); border: 1px solid var(--border-subtle); }
.upload-info { display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px; }
.upload-name { font-size: 12px; color: var(--text-primary); font-weight: 500; }
.upload-status-tag { font-size: 10px; padding: 1px 6px; border-radius: 4px; font-weight: 500; }
.upload-item.uploading .upload-status-tag { background: rgba(108,142,239,0.15); color: var(--accent-blue); }
.upload-item.processing .upload-status-tag { background: rgba(249,115,92,0.12); color: var(--accent-coral); }
.upload-item.done .upload-status-tag { background: rgba(56,217,169,0.12); color: var(--accent-teal); }
.upload-item.error .upload-status-tag { background: rgba(239,68,68,0.12); color: #ef4444; }
.progress-bar { height: 3px; background: rgba(255,255,255,0.06); border-radius: 2px; overflow: hidden; }
.progress-fill { height: 100%; background: linear-gradient(90deg,var(--accent-blue),var(--accent-teal)); transition: width 0.3s ease; border-radius: 2px; }
.layer-list {
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  height: 200px;
  overflow-y: auto;
  padding: 4px;
  display: flex;
  flex-direction: column;
  gap: 4px;
  background: rgba(0, 0, 0, 0.2);
}
.layer-item { background: var(--bg-elevated); border: 1px solid var(--border-subtle); border-radius: var(--radius-sm); overflow: hidden; transition: border-color 0.2s, box-shadow 0.2s; cursor: default; }
.layer-item:hover { border-color: rgba(232,237,245,0.1); }
.layer-item.selected { border-color: var(--accent-coral); box-shadow: 0 0 0 1px rgba(249,115,92,0.15); }
.layer-item.selected .toggle-label span { color: #fff; }
.layer-row { display: flex; justify-content: space-between; align-items: center; gap: 8px; padding: 8px 10px; }
.toggle-label { display: flex; align-items: center; gap: 8px; cursor: pointer; font-size: 13px; color: var(--text-primary); font-family: 'Inter',sans-serif; font-weight: 500; }
.toggle-label span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.toggle-label input[type="checkbox"] { appearance: none; width: 16px; height: 16px; border: 1.5px solid var(--text-muted); border-radius: 4px; background: transparent; cursor: pointer; position: relative; flex-shrink: 0; transition: all 0.2s; }
.toggle-label input[type="checkbox"]:checked { background: var(--accent-blue); border-color: var(--accent-blue); }
.toggle-label input[type="checkbox"]:checked::after { content: ''; position: absolute; top: 2px; left: 5px; width: 4px; height: 8px; border: solid #fff; border-width: 0 1.5px 1.5px 0; transform: rotate(45deg); }
.tag { font-family: 'JetBrains Mono',monospace; font-size: 10px; color: var(--text-secondary); background: rgba(255,255,255,0.04); padding: 2px 6px; border-radius: 4px; white-space: nowrap; }
.property-panel {
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  padding: 10px;
  min-height: 118px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  background: rgba(0, 0, 0, 0.2);
}
.props-title { font-family: 'Inter',sans-serif; font-size: 10px; font-weight: 600; color: var(--accent-coral); letter-spacing: 0.04em; }
.props-object-name { font-family: 'Inter',sans-serif; font-size: 12px; font-weight: 600; color: var(--text-primary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.props-table { display: flex; flex-direction: column; gap: 1px; border: 1px solid var(--border-subtle); border-radius: var(--radius-sm); overflow: hidden; background: rgba(0,0,0,0.16); }
.props-row { display: grid; grid-template-columns: minmax(76px, 0.85fr) minmax(0, 1.15fr); gap: 8px; padding: 5px 7px; border-bottom: 1px solid var(--border-subtle); font-family: 'Inter',sans-serif; font-size: 11px; line-height: 1.35; }
.props-row:last-child { border-bottom: 0; }
.props-label { color: var(--text-secondary); }
.props-value { color: var(--text-primary); text-align: right; overflow-wrap: anywhere; }
.props-editor { display: flex; flex-direction: column; gap: 6px; }
.props-editor-label { font-family: 'Inter',sans-serif; font-size: 11px; color: var(--text-secondary); }
.point-size-control { display: grid; grid-template-columns: minmax(0, 1fr) 56px; align-items: center; gap: 8px; }
.point-size-range { width: 100%; accent-color: var(--accent-blue); }
.point-size-input { width: 56px; box-sizing: border-box; padding: 5px 6px; background: rgba(0,0,0,0.22); border: 1px solid var(--border-subtle); border-radius: var(--radius-sm); color: var(--text-primary); font-family: 'JetBrains Mono',monospace; font-size: 11px; }
.point-size-input:focus { outline: none; border-color: var(--border-accent); }
.context-menu { position: fixed; z-index: 1000; background: rgba(11,13,20,0.92); backdrop-filter: blur(16px); border: 1px solid rgba(232,237,245,0.1); border-radius: var(--radius-md); padding: 4px 0; min-width: 140px; box-shadow: 0 8px 32px rgba(0,0,0,0.6); overflow: hidden; }
.context-item { padding: 8px 14px; cursor: pointer; font-family: 'Inter',sans-serif; font-size: 12px; color: var(--text-secondary); transition: background 0.12s, color 0.12s; }
.context-item:hover { background: var(--bg-hover); color: var(--text-primary); }
.empty-state { padding: 12px; text-align: center; color: var(--text-muted); font-size: 12px; font-family: 'Inter',sans-serif; }
/* === Polygon Clipping === */
.clip-region-list { display: flex; flex-direction: column; gap: 4px; }
.clip-region-item { display: flex; align-items: center; justify-content: space-between; padding: 6px 8px; background: var(--bg-elevated); border: 1px solid var(--border-subtle); border-radius: var(--radius-sm); }
.clip-region-info { display: flex; align-items: center; gap: 6px; }
.clip-region-name { font-family: 'Inter',sans-serif; font-size: 11px; color: var(--text-primary); font-weight: 500; }
.clip-region-actions { display: flex; gap: 3px; }
.mini-btn { padding: 2px 7px; background: transparent; color: var(--text-secondary); border: 1px solid var(--border-subtle); border-radius: 4px; cursor: pointer; font-family: 'Inter',sans-serif; font-size: 10px; font-weight: 500; transition: all 0.15s; }
.mini-btn:hover { background: var(--bg-hover); color: var(--text-primary); }
.mini-btn.active { background: rgba(56,217,169,0.1); border-color: rgba(56,217,169,0.3); color: var(--accent-teal); }
.mini-btn.danger:hover { background: rgba(239,68,68,0.1); border-color: rgba(239,68,68,0.3); color: #ef4444; }
/* === Operations Panel === */
.ops-divider { height: 1px; background: var(--border-subtle); margin: 0; }
.ops-subtitle { font-family: 'Inter',sans-serif; font-weight: 600; font-size: 11px; letter-spacing: 0.04em; color: var(--accent-coral); }
/* === Indented sub-layers === */
.layer-sub { margin-left: 16px; border-left: 1px solid rgba(232,237,245,0.06); }
.toggle-sub { font-size: 12px; }
.toggle-sub input[type="checkbox"] { width: 14px; height: 14px; }
/* === Scrollbar === */
::-webkit-scrollbar { width: 4px; }
::-webkit-scrollbar-track { background: transparent; }
::-webkit-scrollbar-thumb { background: rgba(108,142,239,0.15); border-radius: 2px; }
::-webkit-scrollbar-thumb:hover { background: rgba(108,142,239,0.3); }
</style>
