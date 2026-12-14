<template>
  <div class="mine-dashboard" :class="{ 'scene-expanded': sceneExpanded }">
    <header class="dash-header">
      <div class="dash-brand"><span class="brand-mark"><svg viewBox="0 0 32 32" fill="none"><path d="m4 10 12-7 12 7-12 7L4 10Zm0 6 12 7 12-7M4 22l12 7 12-7" stroke="currentColor" stroke-width="1.7"/></svg></span><div><h1>矿山地上地下一体化三维可视化平台</h1><p>MINE SPATIAL VISUALIZATION</p></div></div>
      <nav class="dash-nav" aria-label="大屏功能导航">
        <button :class="{ selected: activePanel === 'overview' }" :disabled="toolActive" @click="$emit('action', 'overview')">空间总览</button>
        <button :class="{ selected: activePanel === 'info' }" :disabled="toolActive" @click="$emit('action', 'info')">点云分析</button>
        <button :class="{ selected: activePanel === 'layers' }" :disabled="toolActive" @click="$emit('action', 'layers')">图层管理</button>
      </nav>
      <div class="dash-clock"><strong>{{ time }}</strong><span>{{ date }}</span></div>
      <button class="fullscreen-button" title="切换大屏全屏" aria-label="切换大屏全屏" @click="$emit('action', 'fullscreen')"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M9 3H3v6m12-6h6v6M3 15v6h6m12-6v6h-6"/></svg></button>
    </header>

    <div class="dash-context"><div><span class="status-beacon" :class="{ ready: (analysis || mesh) && !error, error: !!error }"></span><span>矿山空间信息一张图</span><i>/</i><strong>{{ cloud?.filename || (loading ? '正在读取默认点云…' : '等待加载点云') }}</strong><span v-if="cloud?.is_demo" class="demo-tag">合成演示</span></div><span class="context-status">{{ error ? '读取异常' : loading ? '正在更新' : analysis || mesh ? '源文件已读取' : '暂无数据' }}</span></div>

    <section class="dash-kpis" :aria-label="mesh ? '网格核心指标' : '点云核心指标'">
      <article v-for="metric in metrics" :key="metric.label" class="dash-kpi">
        <div class="kpi-icon"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.4"><path :d="metric.icon"/></svg></div>
        <div class="kpi-content"><span>{{ metric.label }}</span><div><strong>{{ metric.value }}</strong><em>{{ metric.unit }}</em></div></div><small>{{ metric.note }}</small>
      </article>
    </section>

    <main class="dash-main">
      <aside class="dash-column dash-left" :class="{ 'has-mesh': !!mesh }">
        <section class="dash-card source-card">
          <div class="dash-card-heading"><h2>属性概况</h2><span>ATTRIBUTES</span></div>
          <div v-if="selectedLayer" class="source-name"><strong :title="selectedLayer.name">{{ selectedLayer.name }}</strong></div>
          <div class="source-attributes">
            <dl v-if="selectedLayer?.attributes?.length" class="dash-facts attribute-facts"><template v-for="row in selectedLayer.attributes" :key="row.label"><dt>{{ row.label }}</dt><dd>{{ row.value }}</dd></template></dl>
            <div v-else class="dash-empty">{{ selectedLayer ? '当前图层暂无属性' : '请先选择一个图层查看属性' }}</div>
          </div>
          <button v-if="selectedLayer?.canEditPointSize" class="source-reload" :disabled="toolActive" @click="$emit('action', 'layers')">点云显示设置 · 点大小 / 颜色 / 高程</button>
          <button v-if="cloud?.filename" class="source-reload" :disabled="loading || toolActive" @click="$emit('action', 'reload')"><span>↻</span> {{ loading ? '正在读取…' : mesh ? '重新加载当前模型' : cloud?.asset_id ? '重新读取当前点云' : '重新读取默认点云' }}</button>
          <button v-else class="source-reload" :disabled="toolActive" @click="$emit('action', 'assets')">选择本地数据</button>
          <p v-if="error" class="dash-error" role="alert">{{ error }}</p>
        </section>

        <section v-if="mesh" class="dash-card projection-card"><div class="dash-card-heading"><h2>模型坐标范围</h2><span>SOURCE</span></div><dl class="dash-facts"><template v-for="axis in ['x','y','z']" :key="axis"><dt>{{ axis.toUpperCase() }}</dt><dd>{{ number(mesh.bounds[axis].min) }} ~ {{ number(mesh.bounds[axis].max) }}</dd></template></dl><p class="card-footnote">单位 {{ mesh.coordinate_unit }} · 保留源坐标关系</p></section>

        <section v-if="!mesh" class="dash-card quality-card">
          <div class="dash-card-heading"><h2>离群点比例</h2><span>OUTLIERS</span></div>
          <div class="quality-content"><div class="quality-ring"><svg viewBox="0 0 100 100"><circle cx="50" cy="50" r="40" class="ring-track"/><circle cx="50" cy="50" r="40" class="ring-value" :stroke-dasharray="`${(outliersReady ? outliers.ratio * 100 : 0) * 2.5133} 251.33`"/></svg><strong>{{ outlierPercentText(analysis) }}<small v-if="outliersReady">%</small></strong></div><dl><dt><i class="legend-dot invalid"></i>{{ outliers?.sampled ? '样本疑似离群点' : '疑似离群点' }}</dt><dd>{{ outliersReady ? count(outliers.outlier_count) : '—' }}</dd><dt><i class="legend-dot"></i>参与统计点数</dt><dd>{{ outliers ? count(outliers.sample_count) : '—' }}</dd></dl></div>
          <p class="card-footnote">{{ outlierNote(analysis) }}</p>
        </section>
        <section v-else class="dash-card quality-card"><div class="dash-card-heading"><h2>网格信息</h2><span>MESH</span></div><dl class="dash-facts"><dt>顶点数</dt><dd>{{ count(mesh.vertex_count) }}</dd><dt>三角面数</dt><dd>{{ count(mesh.triangle_count) }}</dd><dt>顶点色</dt><dd>{{ mesh.has_vertex_colors ? '已保留' : '默认材质' }}</dd></dl></section>
      </aside>

      <section class="dash-scene" aria-label="三维场景">
        <div class="scene-heading"><div><span class="scene-heading-dot"></span><h2>地上地下三维场景</h2></div><div class="scene-heading-actions"><button :aria-pressed="sceneExpanded" @click="sceneExpanded = !sceneExpanded">{{ sceneExpanded ? '恢复布局' : '放大场景' }}</button><span class="scene-mode">{{ dataMode ? '局部视图' : '全球视图' }}</span></div></div>
        <div class="scene-viewport"><slot name="scene"/><div class="scene-grid"></div><span class="scene-corner top-left"></span><span class="scene-corner top-right"></span><span class="scene-corner bottom-left"></span><span class="scene-corner bottom-right"></span>
          <div class="scene-view-controls"><button :class="{ active: undergroundView }" :disabled="toolActive" @click="$emit('action', 'underground')">地下透视</button><button :class="{ active: freeBrowse }" :aria-pressed="freeBrowse" :disabled="!hasSceneData || toolActive" @click="$emit('action', 'browse')">{{ freeBrowse ? '退出浏览' : '自由浏览' }}</button><button :disabled="!hasSceneData || toolActive" @click="$emit('view', 'top')">俯视</button><button :disabled="!hasSceneData || toolActive" @click="$emit('view', 'side')">侧视</button><button :disabled="!hasSceneData || toolActive" @click="$emit('view', 'reset')">复位</button></div>
          <div v-if="freeBrowse" class="browse-hud" role="status">
            <strong>{{ browseCaptured ? '自由浏览中 · 横滚锁定' : browseDragMode ? '自由浏览 · WASD 移动，按住左键转向' : '正在捕获鼠标，可点击三维画面重试' }}</strong>
            <span>W/S 前后 · A/D 侧移 · Q/E 升降 · Shift 加速 · Esc 退出</span>
            <label>速度 <input aria-label="自由浏览速度（米每秒）" type="number" min="0.1" max="1000" step="0.1" :value="Number(browseSpeed.toFixed(1))" @change="$emit('browse-speed', $event.target.value)" /> m/s <small>滚轮调速</small></label>
          </div>
          <span v-if="freeBrowse && browseCaptured" class="browse-crosshair" aria-hidden="true">+</span>
          <div class="scene-description"><span class="scene-eyebrow">{{ dataMode ? mesh ? 'LOCAL MESH' : 'LOCAL POINT CLOUD' : 'GLOBAL SCENE' }}</span><strong>{{ cloud?.filename || '三维空间视图' }}</strong><span v-if="dataMode">{{ registrationPreview ? 'ICP 配准预览 · 原始数据未改写' : cloud?.asset_id && sourceInfo ? '按源坐标对齐 · 保留相对位置' : '局部坐标展示 · 非实际地理定位' }}</span><span v-else :title="terrainStatus">{{ terrainStatus }}</span></div>
          <div v-if="activeTool === 'measure'" class="scene-measurement" role="status"><strong>距离量测 · {{ measurement.count }} 个点</strong><span>累计距离 {{ number(measurement.total) }} m</span><small>左键点击数据表面，右键清除并退出</small></div>
          <div v-if="loading && dataMode" class="scene-status" role="status"><span class="loading-ring"></span>正在读取默认点云</div>
          <div v-else-if="dataMode && !analysis && !hasSceneData" class="scene-status"><p>{{ error || '将点云放入 point_clouds 目录以开始展示' }}</p><button @click="$emit('action', 'reload')">重新加载</button></div>
          <div v-if="selectedLayer?.canEditPointSize && selectedLayer.colorMode === 'elevation'" class="scene-legend">
            <span>{{ selectedLayer.elevationLabel }}</span><span>{{ elevationText(selectedLayer.elevationRange?.min) }}</span>
            <i :style="{ background: ELEVATION_GRADIENT }"></i><span>{{ elevationText(selectedLayer.elevationRange?.max) }}</span>
          </div>
          <div v-else-if="selectedLayer?.canEditPointSize && selectedLayer.colorMode === 'solid'" class="scene-legend"><span>统一颜色</span><i :style="{ background: selectedLayer.pointColor }"></i></div>
          <div v-if="!freeBrowse" class="scene-interaction"><template v-if="dataMode"><span>中键旋转</span><span>滚轮缩放</span><span>Shift + 左键平移</span></template><template v-else><span>左键平移</span><span>中键调整视角</span><span>滚轮缩放</span></template></div>
          <div class="scene-axis"><span class="axis-z">Z</span><span class="axis-y">Y</span><span class="axis-x">X</span><svg viewBox="0 0 70 70"><path d="M30 42V10" stroke="#6be4c4"/><path d="m30 42 27 13" stroke="#e0b761"/><path d="m30 42-22 14" stroke="#62a9f2"/></svg></div>
        </div>
        <div class="scene-toolbar" aria-label="三维场景工具">
          <button v-for="tool in tools" :key="tool.id" :class="{ active: activeTool === tool.id }" :title="tool.id === 'clip' && !canClip ? '加载 3D Tiles 图层后可使用裁剪' : tool.label" :disabled="(toolActive && activeTool !== tool.id) || (tool.id === 'clip' && !canClip)" @click="$emit('action', tool.id)">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path :d="tool.path"/></svg><span>{{ tool.label }}</span>
          </button>
        </div>
        <div class="scene-footer"><span><i class="legend-dot"></i>{{ layers.length }} 个已加载图层</span><span>{{ fps }} FPS <i>/</i> {{ frameMs }} ms</span></div>
      </section>

      <aside class="dash-column dash-right">
        <section class="dash-card extent-card">
          <div class="dash-card-heading"><h2>空间尺度</h2><span>EXTENT</span></div>
          <div v-for="axis in ['x', 'y', 'z']" :key="axis" class="extent-row" :class="`extent-${axis}`"><div><span>{{ axis.toUpperCase() }} 向跨度</span><strong>{{ sourceInfo ? number(sourceInfo.dimensions_m[axis]) : '—' }} <small>m</small></strong></div><div class="extent-track"><i :style="{ width: `${extentRatio(axis)}%` }"></i></div></div>
          <p class="card-footnote">坐标轴方向的包围盒尺寸，非巷道长宽高。</p>
        </section>

        <section v-if="!mesh" class="dash-card projection-card">
          <div class="dash-card-heading"><h2>平面投影</h2><span>XY</span></div>
          <div v-if="plan.length" class="projection-chart">
            <svg viewBox="0 0 300 162" role="img" aria-label="点云 XY 平面投影，基于预览点抽样">
              <path d="M20 10V143H290M20 43H290M20 76H290M20 109H290M74 10V143M128 10V143M182 10V143M236 10V143" class="chart-grid"/>
              <circle v-for="(p, i) in plan" :key="i" :cx="p[0]" :cy="p[1]" r="1.15" class="plan-dot"/>
              <text x="282" y="158">X</text><text x="7" y="16">Y</text>
            </svg>
          </div>
          <div v-else class="dash-empty">加载点云后显示空间投影</div>
          <div class="chart-caption"><span><i class="legend-dot"></i> 预览点投影</span><span>等比例 · 已居中</span></div>
        </section>
        <section v-else class="dash-card projection-card profile-card"><div class="dash-card-heading"><h2>模型显示</h2><span>SURFACE</span></div><dl class="dash-facts"><dt>源格式</dt><dd>{{ mesh.format }}</dd><dt>显示方式</dt><dd>三角面</dd><dt>源坐标轴</dt><dd>Z 向为竖直方向</dd></dl><p v-if="mesh.material_omitted" class="card-footnote">外置材质与贴图请先打包为 GLB。</p></section>

        <section class="dash-card layer-card">
          <div class="dash-card-heading"><h2>场景图层</h2><button @click="$emit('action', 'layers')">管理 ↗</button></div>
          <div class="dashboard-layer-list"><div v-for="layer in layers" :key="layer.id" class="dashboard-layer-row"><input type="checkbox" :checked="layer.visible" :aria-label="`${layer.name} 显示`" @change="$emit('toggle-layer', { id: layer.id, visible: $event.target.checked })"/><button :title="layer.name" @click="$emit('select-layer', layer.id)">{{ layer.name }}</button><span>{{ layer.type === 'pointcloud' ? '点云' : layer.type === 'tileset' ? '瓦片' : '图层' }}</span></div><p v-if="!layers.length" class="dash-empty">暂无已加载图层</p></div>
          <div v-if="mesh" class="method-reminder"><span>指标说明</span><p>网格按三角面显示，空间尺度按源坐标与所选单位计算。</p></div>
        </section>
      </aside>
    </main>

    <footer class="dash-footer"><span><i class="status-beacon" :class="{ ready: sourceInfo && !error }"></i> {{ mesh ? '网格模型展示' : analysis ? '点云空间展示' : '等待数据' }} <i>/</i> {{ dataMode ? '局部坐标预览' : '全球场景' }}</span><span>{{ mesh ? '统计基于模型网格' : '几何统计基于完整点集 · 离群点与投影按标注口径' }} <i>·</i> 长度单位 m</span><button @click="$emit('action', 'logs')">运行日志 ↗</button></footer>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { outlierPercentText, outlierNote } from '../utils/outlierMetrics.js'
import { ELEVATION_GRADIENT } from '../utils/pointCloudAppearance.js'
const elevationText = value => Number.isFinite(value) ? value.toLocaleString('zh-CN', { maximumFractionDigits: 2 }) : '—'
const sceneExpanded = ref(false)

const props = defineProps({
  cloud: { type: Object, default: null }, loading: Boolean, error: { type: String, default: '' },
  date: String, time: String, dataMode: Boolean, layers: { type: Array, default: () => [] },
  selectedLayerId: { type: String, default: null },
  fps: Number, frameMs: String, activeTool: String, toolActive: Boolean, activePanel: String,
  measurement: { type: Object, default: () => ({ count: 0, total: 0 }) },
  registrationPreview: Boolean,
  freeBrowse: Boolean, browseCaptured: Boolean, browseDragMode: Boolean, browseSpeed: { type: Number, default: 3 },
  undergroundView: Boolean, terrainStatus: String
})
defineEmits(['action', 'view', 'toggle-layer', 'select-layer', 'browse-speed'])
const analysis = computed(() => props.cloud?.analysis || null)
const mesh = computed(() => props.cloud?.mesh_info || null)
const sourceInfo = computed(() => analysis.value || mesh.value)
const selectedLayer = computed(() => props.layers.find(layer => layer.id === props.selectedLayerId) || null)
const hasSceneData = computed(() => props.layers.length > 0)
const canClip = computed(() => props.layers.some(layer => layer.type === 'tileset'))
const count = value => Number(value).toLocaleString('zh-CN')
const number = (value, digits = 2) => Number(value).toLocaleString('zh-CN', { maximumFractionDigits: digits, minimumFractionDigits: digits })
const outliers = computed(() => analysis.value?.outlier_analysis)
const outliersReady = computed(() => outliers.value?.status === 'ready')
const metrics = computed(() => mesh.value ? [
  { label:'模型顶点数',value:count(mesh.value.vertex_count),unit:'个',note:'源网格顶点',icon:'M4 4h4v4H4zm12 0h4v4h-4zM4 16h4v4H4zm12 0h4v4h-4z' },
  { label:'三角面数',value:count(mesh.value.triangle_count),unit:'面',note:'保留网格表面',icon:'m12 3 10 18H2L12 3Zm0 0v18M2 21l15-9' },
  { label:'X 向跨度',value:number(mesh.value.dimensions_m.x),unit:'m',note:'模型包围盒',icon:'M3 6v12m18-12v12M3 12h18' },
  { label:'Z 向高差',value:number(mesh.value.dimensions_m.z),unit:'m',note:'源竖直方向',icon:'M6 3h12M6 21h12M12 3v18' }
] : [
  { label: '源文件点数', value: analysis.value ? count(analysis.value.point_count) : '—', unit: '点', note: '完整点集 · 未抽样', icon: 'M4 4h3v3H4zm7 0h3v3h-3zm7 0h3v3h-3zM4 11h3v3H4zm7 0h3v3h-3zm7 0h3v3h-3zM4 18h3v3H4zm7 0h3v3h-3zm7 0h3v3h-3z' },
  { label: '离群点比例', value: outlierPercentText(analysis.value), unit: outliersReady.value ? '%' : '', note: outliersReady.value ? outliers.value.sampled ? '抽样估计 · 疑似离群' : '全量统计 · 疑似离群' : '暂未计算', icon: 'M12 3a9 9 0 1 0 9 9M12 3v9h9M17 3h4v4' },
  { label: '主轴跨度', value: analysis.value ? number(analysis.value.principal_axis_span_m) : '—', unit: 'm', note: '直巷长度参考', icon: 'M3 6v12m18-12v12M3 12h18M7 9l-4 3 4 3m10-6 4 3-4 3' },
  { label: 'Z 向高差', value: analysis.value ? number(analysis.value.dimensions_m.z) : '—', unit: 'm', note: '非巷道净高', icon: 'M6 3h12M6 21h12M12 3v18m-3-4 3 4 3-4M9 7l3-4 3 4' }
])
function extentRatio(axis) {
  if (!sourceInfo.value) return 0
  const maximum = Math.max(...Object.values(sourceInfo.value.dimensions_m))
  return maximum > 0 ? 100 * sourceInfo.value.dimensions_m[axis] / maximum : 0
}
function projection(axes, equalScale = false) {
  const points = props.cloud?.projectionPoints || []
  if (!points.length) return []
  const values = points.map(axes)
  let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity
  for (const [x, y] of values) { minX = Math.min(x, minX); maxX = Math.max(x, maxX); minY = Math.min(y, minY); maxY = Math.max(y, maxY) }
  let scaleX = 248 / (maxX - minX || 1), scaleY = 110 / (maxY - minY || 1)
  if (equalScale) scaleX = scaleY = Math.min(scaleX, scaleY)
  return values.map(([x, y]) => [156 + (x - (minX + maxX) / 2) * scaleX, 76 - (y - (minY + maxY) / 2) * scaleY])
}
const plan = computed(() => projection(p => [p[0], p[1]], true))
const tools = [
  { id: 'info', label: '点云信息', path: 'M4 20V10m6 10V4m6 16v-7m6 7H2' },
  { id: 'measure', label: '距离量测', path: 'm3 16 13-13 5 5L8 21 3 16Zm5-5 3 3m1-7 3 3' },
  { id: 'clip', label: '裁剪分析', path: 'M7 3v14h14M3 7h14v14M3 3l18 18' },
  { id: 'register', label: 'ICP配准', path: 'M3 4h7v7H3zM14 13h7v7h-7zM14 4h6v6m0-6-7 7M4 15v5h5m-5 0 7-7' },
  { id: 'reconstruct', label: '泊松重建', path: 'm12 3 9 6-3 11H6L3 9l9-6Zm0 0L6 20m6-17 6 17M3 9h18M6 20l15-11M18 20 3 9' },
  { id: 'volume', label: '体积计算', path: 'm12 3 9 5v9l-9 5-9-5V8l9-5Zm0 10v9M3 8l9 5 9-5' },
  { id: 'goaf-volume', label: '采空区方量', path: 'M3 4h18v16H3zM3 10h9v10M8 4v6m9-6v16M3 15h18' },
  { id: 'assets', label: '本地数据', path: 'M7 17a5 5 0 1 1 1-10 6 6 0 0 1 11 3 4 4 0 0 1-1 8h-3M12 12v9m-3-3 3 3 3-3' },
  { id: 'control-points', label: '导线控制点', path: 'm4 17 8-11 8 11M4 17h16M12 3v6M9 6h6M1 17h6m-3-3v6m13-3h6m-3-3v6' },
  { id: 'upload', label: '上传数据', path: 'M3 15v6h18v-6M12 3v13m-5-8 5-5 5 5' },
  { id: 'mode', label: '切换视图', path: 'M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12Zm10-3a3 3 0 1 0 0 6 3 3 0 0 0 0-6' },
  { id: 'settings', label: '场景设置', path: 'M4 6h16M4 12h16M4 18h16M9 3v6m7 0v6m-7 0v6' }
]
</script>

<style scoped>
.mine-dashboard { --dash-line: #234151; --dash-muted: #7495a6; --dash-accent: #53dbd5; --dash-panel: #0c1d2a; position: fixed; inset: 0; display: grid; grid-template-rows: 60px 24px 70px minmax(0, 1fr) 24px; gap: 10px; padding: 0 20px 8px; background: #06121e; background-image: radial-gradient(ellipse at 48% -35%, #163b54 0%, transparent 62%); color: #dceaf2; font-family: 'Segoe UI', 'Microsoft YaHei', sans-serif; font-size: 12px; }
.dash-header { display: flex; align-items: center; gap: 24px; border-bottom: 1px solid #345568; position: relative; }
.dash-header::after { content: ''; position: absolute; bottom: -1px; left: 0; width: 60px; height: 2px; background: var(--dash-accent); }
.dash-brand { display: flex; align-items: center; gap: 12px; }
.brand-mark { display: grid; place-items: center; width: 40px; height: 40px; border: 1px solid #37717b; background: #163c4799; color: var(--dash-accent); border-radius: 5px; }
.brand-mark svg { width: 29px; height: 29px; }
h1 { margin: 0; font-size: clamp(16px, 1.25vw, 25px); font-weight: 600; letter-spacing: 2px; color: #f0f7fc; }
.dash-brand p { margin: 5px 0 0; font-size: 9px; letter-spacing: 2.7px; color: #6e9caf; }
.dash-nav { margin-left: auto; align-self: stretch; display: flex; gap: 4px; }
.dash-nav button { background: transparent; color: #90acbc; border: 0; padding: 0 18px; font: inherit; font-size: 13px; cursor: pointer; position: relative; }
.dash-nav button.selected { background: linear-gradient(0deg, #2d9eae28, transparent); color: #6fe4df; }
.dash-nav button.selected::after { content: ''; position: absolute; bottom: -1px; left: 14px; right: 14px; height: 2px; background: var(--dash-accent); }
.dash-clock { display: flex; flex-direction: column; gap: 3px; text-align: right; padding-left: 24px; border-left: 1px solid var(--dash-line); }
.dash-clock strong { font-family: Consolas, monospace; font-size: 21px; font-weight: 400; letter-spacing: 2px; }
.dash-clock span { font-size: 10px; color: var(--dash-muted); white-space: nowrap; }
.fullscreen-button { width: 30px; height: 32px; padding: 5px; border: 1px solid #2b4758; background: #102837; color: #a8cbd6; cursor: pointer; }
.fullscreen-button svg { width: 18px; height: 18px; }
.dash-context, .dash-context > div { display: flex; align-items: center; gap: 10px; min-width: 0; }
.dash-context { justify-content: space-between; color: #849faf; }
.dash-context strong { font-weight: 400; color: #c6dce7; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.dash-context i, .dash-footer i:not(.status-beacon), .scene-footer i { font-style: normal; color: #3b5869; margin: 0 5px; }
.status-beacon { display: inline-block; width: 6px; height: 6px; border-radius: 50%; background: #506879; flex-shrink: 0; }
.status-beacon.ready { background: #51d6b5; box-shadow: 0 0 7px #51d6b544; }
.status-beacon.error { background: #ed9278; }
.context-status { color: #8aaaba; white-space: nowrap; }
.demo-tag { font-size: 10px; color: #d9ba74; border: 1px solid #6e603c; padding: 2px 5px; white-space: nowrap; }
.dash-kpis { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px; }
.dash-kpi { display: flex; align-items: center; gap: 18px; padding: 14px 22px; border: 1px solid #244251; background: linear-gradient(110deg, #12303cbb, #0b1b28); position: relative; overflow: hidden; }
.dash-kpi::before { position: absolute; content: ''; width: 2px; top: 22px; bottom: 22px; left: 0; background: #4bcac2; }
.kpi-icon { width: 39px; height: 39px; background: #284d542b; border: 1px solid #34585f; display: grid; place-items: center; border-radius: 5px; color: #72bdbf; }
.kpi-icon svg { width: 23px; height: 23px; }
.kpi-content { min-width: 0; }
.kpi-content > span { font-size: 12px; color: #9bb6c3; }
.kpi-content > div { display: flex; align-items: baseline; gap: 7px; margin-top: 4px; }
.kpi-content strong { font-size: clamp(24px, 1.9vw, 36px); font-family: Consolas, monospace; letter-spacing: -.5px; color: #eefafa; line-height: 1.1; font-weight: 500; }
.kpi-content em { font-style: normal; color: #88a9b5; font-size: 12px; }
.dash-kpi > small { margin-left: auto; color: #688b9d; font-size: 10px; white-space: nowrap; align-self: flex-end; }
.dash-main { display: grid; grid-template-columns: clamp(190px, 15vw, 250px) minmax(0, 1fr) clamp(190px, 15vw, 250px); gap: 14px; min-height: 0; }
.dash-column { display: grid; gap: 12px; min-height: 0; grid-template-rows: auto minmax(145px, 1fr) auto; }
.dash-right { grid-template-rows: auto minmax(140px, 1fr) auto; }
.dash-card { min-height: 0; background: linear-gradient(120deg, #0e2331df, #0a1927ed); border: 1px solid #233e4e; padding: 15px 17px; display: flex; flex-direction: column; overflow: hidden; }
.dash-card-heading { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-bottom: 15px; flex-shrink: 0; }
.dash-card-heading h2 { margin: 0; font-size: 14px; letter-spacing: 1px; font-weight: 500; border-left: 2px solid #50c9c9; padding-left: 9px; color: #dbeaf1; }
.dash-card-heading > span { color: #52798b; font-size: 9px; letter-spacing: 1px; }
.dash-card-heading button { background: none; border: 0; color: #6db9c5; font-size: 11px; cursor: pointer; }
.source-name { display: flex; align-items: center; gap: 9px; margin-bottom: 14px; min-width: 0; }
.source-name strong { font-weight: 500; font-size: 13px; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.dash-facts { display: grid; grid-template-columns: auto 1fr; column-gap: 8px; row-gap: 10px; margin: 0; font-size: 12px; }
.dash-facts dt { color: #7898aa; }
.dash-facts dd { text-align: right; margin: 0; color: #c4dbe5; font-family: Consolas, 'Microsoft YaHei', monospace; }
.dash-facts small { font-size: 10px; color: #7296a7; }
.source-reload { background: #14374444; border: 1px solid #28505e; color: #8ac1c9; margin-top: 15px; padding: 7px; font-size: 11px; cursor: pointer; }
.source-reload span { margin-right: 6px; }
.source-reload:disabled { opacity: .5; cursor: default; }
.projection-card { padding-bottom: 10px; }
.projection-card .dash-card-heading { margin-bottom: 3px; }
.projection-chart { display: flex; align-items: center; flex: 1; min-height: 60px; }
.projection-chart svg { display: block; width: 100%; max-height: 100%; }
.chart-grid { fill: none; stroke: #294252; stroke-width: .7; }
.projection-chart text { fill: #688a9e; font-size: 9px; }
.plan-dot { fill: #5bd8ca; opacity: .52; }
.chart-caption { display: flex; justify-content: space-between; font-size: 10px; color: #688b9c; margin-top: 5px; gap: 8px; }
.chart-caption > span:first-child { display: flex; align-items: center; gap: 5px; }
.legend-dot { display: inline-block; width: 5px; height: 5px; background: #53d7cb; border-radius: 50%; flex-shrink: 0; }
.legend-dot.invalid { background: #d9a76e; }
.quality-card .dash-card-heading { margin-bottom: 4px; }
.quality-content { display: flex; align-items: center; justify-content: space-around; gap: 16px; }
.quality-ring { position: relative; width: 90px; height: 90px; flex-shrink: 0; }
.quality-ring svg { width: 100%; height: 100%; transform: rotate(-90deg); }
.quality-ring circle { fill: none; stroke-width: 5px; }
.ring-track { stroke: #203e4b; }
.ring-value { stroke: #d9a76e; }
.quality-ring strong { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; font: 19px Consolas, monospace; color: #dbf5ee; }
.quality-ring small { font-size: 10px; margin-top: 4px; margin-left: 2px; color: #7a9caa; }
.quality-content dl { display: grid; grid-template-columns: 1fr; gap: 6px; margin: 0; }
.quality-content dt { font-size: 11px; color: #809dac; display: flex; align-items: center; gap: 7px; }
.quality-content dd { font: 16px Consolas, monospace; margin: 0 0 3px 12px; }
.card-footnote { color: #6f8c9f; font-size: 10px; line-height: 1.7; margin: 7px 0 0; }
.dash-scene { display: flex; flex-direction: column; min-width: 0; min-height: 0; border: 1px solid #2d4d5c; background: #071521; position: relative; }
.scene-heading { height: 44px; display: flex; align-items: center; justify-content: space-between; padding: 0 16px; border-bottom: 1px solid #243c4b; background: #10243099; flex-shrink: 0; }
.scene-heading > div { display: flex; align-items: center; gap: 9px; }
.scene-heading-dot { width: 5px; height: 5px; background: #64d7cc; transform: rotate(45deg); }
.scene-heading h2 { font-size: 13px; font-weight: 500; letter-spacing: 1px; margin: 0; }
.scene-mode { color: #76b6bc; border: 1px solid #31525b; padding: 3px 7px; font-size: 10px; }
.scene-viewport { flex: 1; position: relative; min-height: 0; overflow: hidden; }
.scene-grid { position: absolute; inset: 0; pointer-events: none; background-image: linear-gradient(#5b9fa60b 1px, transparent 1px), linear-gradient(90deg, #5b9fa60b 1px, transparent 1px); background-size: 50px 50px; mask-image: linear-gradient(transparent 30%, #0008); }
.scene-corner { width: 17px; height: 17px; position: absolute; pointer-events: none; opacity: .65; border-color: #528e9b; border-style: solid; }
.top-left { left: 10px; top: 10px; border-width: 1px 0 0 1px; }.top-right { right: 10px; top: 10px; border-width: 1px 1px 0 0; }.bottom-left { left: 10px; bottom: 10px; border-width: 0 0 1px 1px; }.bottom-right { right: 10px; bottom: 10px; border-width: 0 1px 1px 0; }
.scene-description { position: absolute; top: 24px; left: 24px; display: flex; flex-direction: column; gap: 8px; pointer-events: none; max-width: 55%; }
.scene-eyebrow { font-size: 9px; letter-spacing: 1.5px; color: #547c90; }
.scene-description strong { font-size: 12px; font-weight: 400; color: #95b7c6; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.scene-description > span:last-child { font-size: 10px; color: #527a8a; }
.scene-measurement { position: absolute; top: 115px; left: 24px; display: flex; flex-direction: column; gap: 8px; padding: 12px; border: 1px solid #42636c; background: #0b2434ed; color: #9ddbd5; pointer-events: none; z-index: 2; }
.scene-measurement strong { font-weight: 500; font-size: 12px; }.scene-measurement span { font: 15px Consolas, monospace; }.scene-measurement small { font-size: 10px; color: #7e9eac; }
.scene-view-controls { position: absolute; top: 21px; right: 21px; display: flex; z-index: 2; }
.scene-view-controls button { background: #102734dd; border: 1px solid #345563; padding: 5px 9px; color: #9cbdc8; font: inherit; font-size: 11px; cursor: pointer; }
.scene-view-controls button + button { border-left: 0; }
.scene-view-controls button:disabled { opacity: .4; cursor: default; }
.scene-status { position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 15px; padding: 35px; color: #9abaca; text-align: center; pointer-events: none; }
.scene-status button { pointer-events: auto; background: #173d4a; color: #a1dfdf; border: 1px solid #2b7278; padding: 8px 20px; cursor: pointer; }
.scene-legend { position: absolute; left: 24px; bottom: 48px; display: flex; align-items: center; gap: 8px; color: #6f95a8; font-size: 10px; pointer-events: none; }
.scene-legend i { width: 70px; height: 4px; background: linear-gradient(90deg, #407ec2, #4cdbca, #d1dba0); }
.scene-interaction { position: absolute; left: 24px; bottom: 21px; display: flex; gap: 15px; color: #506f83; font-size: 10px; pointer-events: none; }
.scene-axis { position: absolute; right: 20px; bottom: 17px; width: 65px; height: 65px; pointer-events: none; }
.scene-axis svg { width: 65px; height: 65px; }.scene-axis span { position: absolute; font: 10px Consolas, monospace; }.axis-z { left: 25px; top: 0; color: #6be4c4; }.axis-y { left: 0; bottom: 0; color: #62a9f2; }.axis-x { right: 2px; bottom: 1px; color: #e0b761; }
.scene-toolbar { display: grid; grid-template-columns: repeat(12, minmax(0, 1fr)); flex-shrink: 0; padding: 10px 8px; border-top: 1px solid #263f4c; background: #0c1e2c; }
.scene-toolbar button { display: flex; flex-direction: column; align-items: center; gap: 7px; color: #98b8c6; background: none; border: 0; border-right: 1px solid #233e4b; padding: 4px 1px; cursor: pointer; font-size: 10px; font-family: inherit; }
.scene-toolbar button:last-child { border-right: 0; }.scene-toolbar svg { width: 19px; height: 19px; color: #71a6b4; }.scene-toolbar button:hover, .scene-toolbar button.active { color: #78e7dc; }.scene-toolbar button.active svg { color: #78e7dc; }.scene-toolbar button:disabled { opacity: .3; cursor: default; }
.scene-footer { display: flex; justify-content: space-between; align-items: center; padding: 7px 12px; color: #63889a; font-size: 10px; border-top: 1px solid #1b3241; }
.scene-footer .legend-dot { margin-right: 6px; }
.extent-row { margin-bottom: 13px; }.extent-row > div:first-child { display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px; color: #8eabba; font-size: 11px; }.extent-row strong { font: 16px Consolas, monospace; color: #cee8ec; }.extent-row small { font-size: 10px; color: #6c91a4; }
.extent-track { height: 4px; background: #1a3342; }.extent-track i { display: block; height: 100%; background: #53c8bc; min-width: 0; }.extent-y .extent-track i { background: #5c9cce; }.extent-z .extent-track i { background: #b2a477; }
.extent-card .card-footnote { margin: 0; }
.dashboard-layer-list { max-height: 105px; overflow-y: auto; min-height: 27px; }
.dashboard-layer-row { display: flex; align-items: center; gap: 8px; padding: 7px 0; border-bottom: 1px solid #203947; }
.dashboard-layer-row input { accent-color: #54c7bd; width: 12px; height: 12px; cursor: pointer; }.dashboard-layer-row button { color: #b7d1db; background: none; border: none; padding: 0; font: inherit; text-align: left; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; flex: 1; cursor: pointer; }.dashboard-layer-row > span { color: #628b9e; font-size: 10px; }
.method-reminder { border-top: 1px solid #233c49; padding-top: 10px; margin-top: 12px; }.method-reminder > span { color: #b7b18e; font-size: 11px; }.method-reminder p { color: #738d9c; font-size: 10px; line-height: 1.8; margin: 5px 0 0; }
.dash-footer { display: flex; justify-content: space-between; align-items: center; color: #537589; font-size: 10px; gap: 12px; }.dash-footer > span:first-child { display: flex; align-items: center; gap: 7px; }.dash-footer button { background: none; border: 0; color: #7ba4b3; cursor: pointer; font: inherit; }
.dash-empty { display: grid; place-items: center; color: #587e92; padding: 20px 0; font-size: 11px; flex: 1; }.dash-error { color: #dda088; font-size: 11px; line-height: 1.6; margin-top: 10px; }
.loading-ring { width: 22px; height: 22px; border: 2px solid #214652; border-top-color: #64d8ce; border-radius: 50%; animation: dash-spin 1s linear infinite; }@keyframes dash-spin { to { transform: rotate(360deg); } }
@media (min-width: 1700px) { .mine-dashboard { grid-template-rows: 68px 26px 80px minmax(0, 1fr) 24px; padding: 0 20px 8px; gap: 12px; }.dash-main { gap: 18px; }.dash-column { gap: 16px; }.dash-card { padding: 20px 22px; }.dash-facts { row-gap: 15px; font-size: 13px; }.quality-ring { width: 112px; height: 112px; }.source-reload { padding: 10px; }.scene-toolbar { padding: 15px 12px; }.scene-toolbar button { font-size: 12px; }.extent-row { margin-bottom: 19px; }.dash-card-heading h2 { font-size: 16px; }.dash-kpi { padding: 18px 28px; }.kpi-content > span { font-size: 14px; }.dash-kpi > small { font-size: 12px; }.card-footnote, .method-reminder p { font-size: 11px; } }
@media (max-width: 1400px) { .mine-dashboard { gap: 8px; padding: 0 14px 6px; grid-template-rows: 56px 22px 64px minmax(0, 1fr) 24px; }.dash-header { gap: 14px; }.dash-brand { gap: 9px; }h1 { font-size: 16px; letter-spacing: 1px; }.dash-nav button { padding: 0 11px; font-size: 12px; }.dash-clock { padding-left: 14px; }.dash-main { gap: 10px; grid-template-columns: 190px minmax(0, 1fr) 190px; }.dash-card { padding: 12px 13px; }.dash-card-heading { margin-bottom: 11px; }.dash-kpi { padding: 12px 16px; gap: 12px; }.dash-kpi > small { display: none; }.dash-facts { row-gap: 8px; font-size: 11px; }.source-name { margin-bottom: 10px; }.source-reload { margin-top: 11px; }.quality-ring { width: 74px; height: 74px; }.quality-ring strong { font-size: 16px; }.extent-row { margin-bottom: 10px; }.dash-card-heading > span { font-size: 8px; }.method-reminder { margin-top: 9px; padding-top: 8px; } }
@media (max-height: 780px) { .dash-column { gap: 9px; grid-template-rows: auto minmax(100px, 1fr) auto; }.source-name { margin-bottom: 8px; }.dash-facts { row-gap: 7px; }.source-reload { padding: 5px; margin-top: 9px; }.dash-card { padding-top: 11px; padding-bottom: 10px; }.dash-card-heading { margin-bottom: 9px; }.quality-ring { width: 68px; height: 68px; }.quality-ring strong { font-size: 15px; }.quality-content dl { gap: 3px; }.quality-content dd { font-size: 14px; }.card-footnote { margin-top: 5px; }.extent-row { margin-bottom: 9px; }.extent-row > div:first-child { margin-bottom: 6px; }.dashboard-layer-list { max-height: 68px; }.method-reminder { padding-top: 7px; margin-top: 7px; }.method-reminder p { line-height: 1.6; }.scene-toolbar { padding-top: 8px; padding-bottom: 8px; } }
@media (max-width: 1080px) { .dash-nav { display: none; }.dash-clock { margin-left: auto; }.dash-main { grid-template-columns: 175px minmax(0, 1fr) 175px; }.dash-card { padding-left: 10px; padding-right: 10px; }.dash-card-heading h2 { font-size: 12px; }.scene-description { max-width: 40%; }.scene-view-controls { right: 14px; }.dash-footer > span:nth-child(2) { display: none; }.kpi-icon { display: none; } }
.dash-left { grid-template-rows: minmax(0, 1fr) auto; }
.dash-left.has-mesh { grid-template-rows: minmax(0, 1fr) auto auto; }
.source-name, .source-reload, .source-card .dash-error { flex-shrink: 0; }
.source-attributes { flex: 1; min-height: 0; overflow-y: auto; scrollbar-width: thin; scrollbar-color: #345968 transparent; }
.attribute-facts { grid-template-columns: minmax(0, 2fr) minmax(0, 3fr); row-gap: 0; }
.attribute-facts dt, .attribute-facts dd { min-width: 0; padding: 9px 0; border-bottom: 1px solid #203947; overflow-wrap: anywhere; line-height: 1.6; }
.attribute-facts dd { padding-left: 4px; }
.scene-heading-actions { display: flex; align-items: center; gap: 10px; }
.scene-view-controls { flex-wrap: wrap; justify-content: flex-end; max-width: 70%; }
.scene-description > span:last-child { max-width: 300px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.scene-heading-actions button { border: 1px solid #345563; background: #102734; color: #a0c6d0; padding: 4px 8px; font: inherit; font-size: 11px; cursor: pointer; }
.scene-view-controls button.active { color: #91f1df; background: #1b4a50; }
.browse-hud { position: absolute; left: 18px; bottom: 18px; z-index: 3; max-width: calc(100% - 120px); padding: 12px 15px; display: flex; flex-direction: column; gap: 7px; background: #0b2433ed; border: 1px solid #3c6e78; border-radius: 4px; color: #b7d5de; font-size: 11px; }
.browse-hud strong { color: #83e6d6; font-size: 12px; font-weight: 500; }
.browse-hud label { display: flex; align-items: center; gap: 8px; }
.browse-hud input { box-sizing: border-box; width: 76px; padding: 4px 6px; background: #102a3b; color: #d9eaf2; border: 1px solid #46707c; border-radius: 3px; font: inherit; }
.browse-hud small { color: #7d9eab; }
.browse-crosshair { position: absolute; left: 50%; top: 50%; transform: translate(-50%, -50%); pointer-events: none; color: #e1ffffa6; font: 22px monospace; }
.mine-dashboard.scene-expanded { grid-template-rows: 60px minmax(0, 1fr) 24px; }
.scene-expanded .dash-context, .scene-expanded .dash-kpis, .scene-expanded .dash-column { display: none; }
.scene-expanded .dash-main { grid-template-columns: minmax(0, 1fr); }
.scene-expanded .dash-scene { grid-column: 1; }
@media (max-width: 850px) {
  .dash-main { grid-template-columns: minmax(0, 1fr); }
  .dash-column { display: none; }
  .scene-toolbar { grid-template-columns: repeat(5, minmax(0, 1fr)); row-gap: 10px; }
  .scene-description { max-width: 35%; font-size: 10px; }
  .browse-hud { max-width: calc(100% - 60px); }
}
</style>
