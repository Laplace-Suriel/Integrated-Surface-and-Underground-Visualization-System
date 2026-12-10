<template>
  <div class="control-panel">
    <div class="panel-header">
      <div class="panel-header-left">
        <span class="status-dot" :class="{ active: layers.length > 0 }"></span>
        <h3 class="panel-title">信息总览</h3>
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
      <div v-if="uploadQueue.length > 0" class="upload-queue">
          <div
            v-for="item in uploadQueue"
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
        <div v-else class="empty-hint">暂无上传任务，可从「本地数据」选择文件</div>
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
              <div class="toggle-label" :class="{ 'toggle-sub': layer.indent }">
                <input type="checkbox" :style="{ '--layer-check': layer.color || '#04121A' }" :checked="layer.visible" @change.stop="$emit('toggle-layer', { id: layer.id, visible: $event.target.checked })" />
                <span>{{ layer.name }}</span>
              </div>
              <span v-if="layer.detail" class="tag">{{ layer.detail }}</span>
            </div>
          </div>
        </div>
    </div>

    <div class="section">
      <div class="section-title">属性表</div>
        <div class="property-panel" @click.stop>
        <template v-if="selectedLayer">
          <div
            v-for="row in selectedLayer.attributes"
            :key="row.label"
            class="perf-row"
          >
            <span class="perf-label">{{ row.label }}</span>
            <span class="perf-value">{{ row.value }}</span>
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
        <div v-else class="empty-hint">请先选择一个图层查看属性</div>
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
          <div class="empty-hint">依次绘制凸多边形，每条边形成平直切面；一次启用一个区域。</div>
          <div v-for="cr in clipRegions" :key="cr.id" class="clip-region-item">
            <div class="clip-region-info">
              <span class="clip-region-name">{{ cr.name }}</span>
              <span class="tag">{{ cr.enabled ? '启用' : '未启用' }} · {{ cr.points.length }} 点</span>
            </div>
            <div class="clip-region-actions">
              <button
                class="mini-btn"
                :class="{ active: cr.inverse }"
                @click="$emit('toggle-clip-inverse', cr.id)"
              >{{ cr.inverse ? '保留内部' : '保留外部' }}</button>
              <button class="mini-btn danger" @click="$emit('remove-clip-region', cr.id)" title="删除">✕</button>
            </div>
          </div>
        </div>
      </template>
    </div>

    <div class="section">
      <div class="section-title">性能监控</div>
      <div class="perf-body">
          <div class="perf-row">
            <span class="perf-label">帧率 FPS</span>
            <span class="perf-value" :class="{ warn: perfStats.fps > 0 && perfStats.fps < 30 }">{{ perfStats.fps }}</span>
          </div>
          <div class="perf-row">
            <span class="perf-label">帧耗时</span>
            <span class="perf-value">{{ perfStats.frameMs }} ms</span>
          </div>
          <div class="perf-row">
            <span class="perf-label">3D Tiles 瓦片</span>
            <span class="perf-value">{{ perfStats.tilesLoaded }} <i>加载</i> / {{ perfStats.tilesVisible }} <i>可见</i></span>
          </div>
          <div class="perf-row">
            <span class="perf-label">瓦片内存</span>
            <span class="perf-value">{{ perfStats.memoryMB }} MB</span>
          </div>
          <div class="perf-row">
            <span class="perf-label">点云渲染点</span>
            <span class="perf-value">{{ formatCount(perfStats.points) }}</span>
          </div>
        </div>
    </div>

    </div>

    <Teleport to="body">
      <div
        v-if="contextMenu.show"
        class="context-menu"
        :style="{ left: contextMenu.x + 'px', top: contextMenu.y + 'px' }"
      >
        <div class="context-item" @click="onContextAction('zoom')">Zoom To</div>
        <div class="context-item" @click="onContextAction('delete')">Delete</div>
        <div class="context-item" @click="onContextAction('props')">属性</div>
      </div>
    </Teleport>
  </div>
</template>

<script setup>
import { reactive, ref, computed, onMounted, onUnmounted } from 'vue'

const props = defineProps({
  layers: Array,
  isLoading: Boolean,
  uploadQueue: { type: Array, default: () => [] },
  uploading: { type: Boolean, default: false },
  perfStats: { type: Object, default: () => ({ fps: 0, frameMs: '0.0', tilesLoaded: 0, tilesVisible: 0, memoryMB: '0.0', points: 0 }) },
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
  'remove-clip-region',
  'toggle-clip-inverse',
  'set-clip-target',
  'select-layer',
  'update-layer-point-size'
])

function formatCount(value) {
  return Number(value || 0).toLocaleString('zh-CN')
}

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
/* === Design Tokens（科技暗色 + 亮青蓝主题） === */
:root {
  --bg-surface: rgba(7, 26, 58, 0.72);
  --bg-elevated: rgba(12, 36, 76, 0.6);
  --bg-hover: rgba(0, 229, 255, 0.1);
  --border-subtle: rgba(0, 229, 255, 0.16);
  --border-accent: rgba(0, 229, 255, 0.5);
  --text-primary: #E6FBFF;
  --text-secondary: #B7E3F2;
  --text-muted: #6E9FC4;
  --accent-blue: #4DC9FF;
  --accent-teal: #00E5FF;
  --accent-coral: #F9735C;
  --radius-sm: 6px;
  --radius-md: 10px;
  --radius-lg: 14px;
}
.control-panel {
  position: fixed; top: 50%; left: 16px; z-index: 100;
  transform: translateY(-50%);
  width: 320px; max-height: calc(100vh - 80px);
  background: var(--bg-surface);
  backdrop-filter: blur(16px) saturate(1.4);
  -webkit-backdrop-filter: blur(16px) saturate(1.4);
  border: 1px solid var(--border-subtle);
  border-radius: 16px;
  box-shadow: 0 8px 40px rgba(0,0,0,0.5), 0 0 20px rgba(0, 229, 255, 0.1), inset 0 1px 0 rgba(255,255,255,0.05);
  display: flex; flex-direction: column; overflow: hidden;
  transition: transform 0.35s cubic-bezier(0.16,1,0.3,1), opacity 0.25s ease;
}
.panel-header {
  display: flex; align-items: center; justify-content: space-between;
  padding: 15px 16px 14px; flex-shrink: 0;
  background: linear-gradient(180deg, rgba(34, 82, 122, 0.9) 0%, rgba(20, 58, 88, 0.95) 60%, rgba(12, 38, 64, 0.85) 100%);
  border-bottom: 1px solid rgba(0, 229, 255, 0.3);
  box-shadow: 0 2px 14px rgba(0, 229, 255, 0.1), inset 0 1px 0 rgba(255, 255, 255, 0.08);
}
.panel-header-left { display: flex; align-items: center; gap: 10px; }
.status-dot {
  width: 8px; height: 8px; border-radius: 50%; background: var(--text-muted);
  transition: background 0.35s ease, box-shadow 0.35s ease;
}
.status-dot.active { background: var(--accent-teal); box-shadow: 0 0 8px rgba(0,229,255,0.5); }
.panel-title {
  font-family: 'Inter','PingFang SC','Microsoft YaHei',sans-serif; font-weight: 700; font-size: 16px;
  letter-spacing: 0.12em; color: #00E5FF; margin: 0; white-space: nowrap;
  text-shadow: 0 0 10px rgba(0, 229, 255, 0.6);
}
.panel-toggle {
  background: none; border: none; color: #6E9FC4;
  cursor: pointer; padding: 4px; border-radius: var(--radius-sm);
  display: flex; align-items: center; justify-content: center;
  transition: color 0.2s, background 0.2s;
}
.panel-toggle:hover { color: #00E5FF; background: rgba(0, 229, 255, 0.1); box-shadow: 0 0 10px rgba(0, 229, 255, 0.12); }
.panel-body {
  flex: 1; overflow-y: auto; padding: 14px 16px 18px;
  display: flex; flex-direction: column; gap: 14px;
}
.section { display: flex; flex-direction: column; gap: 10px; }
/* 分组标题：与右侧工具栏同款（居中、无底色、下边框） */
.section-title {
  font-family: 'Inter','PingFang SC','Microsoft YaHei',sans-serif;
  font-weight: 700;
  font-size: 13px;
  letter-spacing: 0.06em;
  text-align: center;
  color: #E6FBFF;
  padding: 2px 2px 8px;
  border-bottom: 1px solid rgba(0, 229, 255, 0.18);
}
.section-title.collapsible { cursor: pointer; user-select: none; display: flex; align-items: center; gap: 4px; padding: 4px 0; margin: -4px 0; }
.section-title.collapsible:hover { color: var(--text-primary); }
.collapse-arrow { font-size: 8px; color: var(--text-muted); transition: transform 0.2s; display: inline-block; }
.collapse-arrow.expanded { transform: rotate(90deg); }
/* 卡片式按钮：与右侧工具栏同风格（独立底色 + 圆角 + 悬停上浮 + 选中高亮） */
.action-btn {
  padding: 9px 14px; background: rgba(12, 36, 76, 0.55); color: #B7E3F2;
  border: 1px solid rgba(0, 229, 255, 0.12); border-radius: 12px;
  cursor: pointer; font-family: 'Inter','PingFang SC','Microsoft YaHei',sans-serif; font-size: 12px; font-weight: 500;
  transition: all 0.2s ease; text-align: center;
}
.action-btn:hover { background: rgba(0, 229, 255, 0.1); border-color: rgba(0, 229, 255, 0.32); color: #E6FBFF; box-shadow: 0 0 14px rgba(0, 229, 255, 0.15); transform: translateY(-1px); }
.action-btn:active { transform: translateY(0) scale(0.98); }
.action-btn.loading { opacity: 0.5; cursor: not-allowed; pointer-events: none; }
.action-btn.loading::after {
  content: ''; display: inline-block; width: 12px; height: 12px; margin-left: 6px;
  border: 1.5px solid var(--text-secondary); border-top-color: var(--accent-blue);
  border-radius: 50%; animation: spin 0.6s linear infinite; vertical-align: middle;
}
@keyframes spin { to { transform: rotate(360deg); } }
.action-btn.active { background: rgba(0,229,255,0.16); border-color: rgba(0,229,255,0.45); color: var(--accent-teal); box-shadow: inset 0 0 0 1px rgba(0,229,255,0.25), 0 0 16px rgba(0,229,255,0.2); }
.action-btn.primary { background: rgba(0,229,255,0.1); border-color: rgba(0,229,255,0.25); color: var(--accent-teal); }
.action-btn.primary:hover { background: rgba(0,229,255,0.16); border-color: rgba(0,229,255,0.4); }
.action-btn.small { font-size: 11px; padding: 6px 10px; }
.btn-group { display: flex; gap: 6px; }
.btn-group .action-btn { flex: 1; }
.upload-queue { display: flex; flex-direction: column; gap: 4px; }
.empty-hint { font-size: 12px; color: var(--text-secondary, #B7E3F2); padding: 8px 0; text-align: center; }
/* === Performance Monitor === */
.perf-body { display: flex; flex-direction: column; gap: 7px; padding: 6px 2px 8px; }
.perf-row { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; }
.perf-label { font-family: 'Inter','PingFang SC','Microsoft YaHei',sans-serif; font-size: 11px; color: var(--text-secondary); white-space: nowrap; }
.perf-value { font-family: 'JetBrains Mono',monospace; font-size: 12px; font-weight: 600; color: var(--text-primary); white-space: nowrap; }
.perf-value i { font-style: normal; font-size: 9px; font-weight: 400; color: var(--text-muted); }
.perf-value.warn { color: #F5C242; text-shadow: 0 0 8px rgba(245, 194, 66, 0.4); }
.upload-item { padding: 8px 10px; background: rgba(12, 36, 76, 0.45); border-radius: 8px; }
.upload-info { display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px; }
.upload-name { font-size: 12px; color: var(--text-primary); font-weight: 500; }
.upload-status-tag { font-size: 10px; padding: 1px 6px; border-radius: 4px; font-weight: 500; }
.upload-item.uploading .upload-status-tag { background: rgba(0,229,255,0.12); color: var(--accent-teal); }
.upload-item.processing .upload-status-tag { background: rgba(249,115,92,0.12); color: var(--accent-coral); }
.upload-item.done .upload-status-tag { background: rgba(0,229,255,0.12); color: var(--accent-teal); }
.upload-item.error .upload-status-tag { background: rgba(239,68,68,0.12); color: #ef4444; }
.progress-bar { height: 3px; background: rgba(255,255,255,0.06); border-radius: 2px; overflow: hidden; }
.progress-fill { height: 100%; background: linear-gradient(90deg,var(--accent-teal),#4DC9FF); transition: width 0.3s ease; border-radius: 2px; }
.layer-list {
  height: 200px;
  overflow-y: auto;
  padding: 4px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.layer-item { background: rgba(12, 36, 76, 0.45); border: 1px solid transparent; border-radius: 8px; overflow: hidden; transition: background 0.2s, box-shadow 0.2s; cursor: default; }
.layer-item:hover { background: rgba(0,229,255,0.08); box-shadow: 0 0 10px rgba(0,229,255,0.1); }
.layer-item.selected { background: rgba(0,229,255,0.12); box-shadow: inset 0 0 0 1px rgba(0,229,255,0.25), 0 0 12px rgba(0,229,255,0.15); }
.layer-item.selected .toggle-label span { color: #E6FBFF; }
.layer-row { display: flex; justify-content: space-between; align-items: center; gap: 8px; padding: 8px 10px; }
.toggle-label { display: flex; align-items: center; gap: 8px; cursor: pointer; font-size: 13px; color: var(--text-primary); font-family: 'Inter','PingFang SC','Microsoft YaHei',sans-serif; font-weight: 500; line-height: 1.5; }
.toggle-label span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.toggle-label input[type="checkbox"] { appearance: none; width: 16px; height: 16px; border: 1.5px solid var(--text-muted); border-radius: 4px; background: transparent; cursor: pointer; position: relative; flex-shrink: 0; transition: all 0.2s; }
.toggle-label input[type="checkbox"]:checked { background: var(--accent-teal); border-color: var(--accent-teal); box-shadow: 0 0 8px rgba(0,229,255,0.35); }
.toggle-label input[type="checkbox"]:checked::after { content: ''; position: absolute; top: 1px; left: 4px; width: 5px; height: 10px; border: solid #FFFFFF; border-width: 0 2px 2px 0; transform: rotate(45deg); filter: drop-shadow(0 0 2px var(--layer-check, rgba(0,0,0,0.5))); }
.tag { font-family: 'JetBrains Mono',monospace; font-size: 10px; color: var(--text-secondary); background: rgba(0,229,255,0.08); padding: 2px 6px; border-radius: 4px; white-space: nowrap; }
.property-panel {
  padding: 10px;
  min-height: 118px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
/* 属性值沿用性能监控样式，但允许换行以免长值溢出 */
.property-panel .perf-value {
  white-space: normal;
  text-align: right;
  overflow-wrap: anywhere;
}
.props-editor { display: flex; flex-direction: column; gap: 6px; }
.props-editor-label { font-family: 'Inter',sans-serif; font-size: 11px; color: var(--text-secondary); }
.point-size-control { display: grid; grid-template-columns: minmax(0, 1fr) 56px; align-items: center; gap: 8px; }
.point-size-range { width: 100%; accent-color: var(--accent-teal); }
.point-size-input { width: 56px; box-sizing: border-box; padding: 5px 6px; background: rgba(9,30,66,0.55); border: 1px solid var(--border-subtle); border-radius: var(--radius-sm); color: var(--text-primary); font-family: 'JetBrains Mono',monospace; font-size: 11px; }
.point-size-input:focus { outline: none; border-color: var(--border-accent); box-shadow: 0 0 0 2px rgba(0,229,255,0.1); }
.context-menu { position: fixed; z-index: 1000; background: rgba(7,26,58,0.92); backdrop-filter: blur(16px); border: 1px solid rgba(0,229,255,0.28); border-radius: var(--radius-md); padding: 4px 0; min-width: 140px; box-shadow: 0 8px 32px rgba(0,0,0,0.6), 0 0 16px rgba(0,229,255,0.12); overflow: hidden; }
.context-item { padding: 8px 14px; cursor: pointer; font-family: 'Inter',sans-serif; font-size: 12px; color: var(--text-secondary); transition: background 0.12s, color 0.12s; }
.context-item:hover { background: var(--bg-hover); color: var(--text-primary); }
.empty-state { padding: 12px; text-align: center; color: var(--text-muted); font-size: 12px; font-family: 'Inter',sans-serif; }
/* === Polygon Clipping === */
.clip-region-list { display: flex; flex-direction: column; gap: 4px; }
.clip-region-item { display: flex; align-items: center; justify-content: space-between; padding: 6px 8px; background: var(--bg-elevated); border: 1px solid var(--border-subtle); border-radius: var(--radius-sm); }
.clip-region-info { display: flex; align-items: center; gap: 6px; }
.clip-region-name { font-family: 'Inter','PingFang SC','Microsoft YaHei',sans-serif; font-size: 11px; color: var(--text-primary); font-weight: 500; }
.clip-region-actions { display: flex; gap: 3px; }
.mini-btn { padding: 2px 8px; background: rgba(12, 36, 76, 0.55); color: var(--text-secondary); border: 1px solid rgba(0, 229, 255, 0.12); border-radius: 8px; cursor: pointer; font-family: 'Inter',sans-serif; font-size: 10px; font-weight: 500; transition: all 0.15s; }
.mini-btn:hover { background: rgba(0,229,255,0.1); border-color: rgba(0,229,255,0.32); color: var(--text-primary); box-shadow: 0 0 10px rgba(0,229,255,0.12); }
.mini-btn.active { background: rgba(0,229,255,0.16); border-color: rgba(0,229,255,0.45); color: var(--accent-teal); box-shadow: inset 0 0 0 1px rgba(0,229,255,0.2), 0 0 10px rgba(0,229,255,0.15); }
.mini-btn.danger:hover { background: rgba(239,68,68,0.12); border-color: rgba(239,68,68,0.4); color: #ef4444; box-shadow: 0 0 10px rgba(239,68,68,0.15); }
/* === Operations Panel === */
.ops-divider { height: 1px; background: var(--border-subtle); margin: 0; }
.ops-subtitle { font-family: 'Inter','PingFang SC','Microsoft YaHei',sans-serif; font-weight: 600; font-size: 11px; letter-spacing: 0.04em; color: var(--accent-teal); }
/* === Indented sub-layers === */
.layer-sub { margin-left: 16px; border-left: 1px solid rgba(0,229,255,0.12); }
.toggle-sub { font-size: 12px; }
.toggle-sub input[type="checkbox"] { width: 14px; height: 14px; }
/* === Scrollbar === */
::-webkit-scrollbar { width: 4px; }
::-webkit-scrollbar-track { background: transparent; }
::-webkit-scrollbar-thumb { background: rgba(0,229,255,0.2); border-radius: 2px; }
::-webkit-scrollbar-thumb:hover { background: rgba(0,229,255,0.35); }
</style>
