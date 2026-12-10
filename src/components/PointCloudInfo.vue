<template>
  <section class="cloud-info" role="dialog" aria-label="巷道点云基本信息">
    <header class="cloud-info-header">
      <div><h2>巷道点云基本信息</h2><p>读取原始文件 · 计算空间几何指标</p></div>
      <button class="close-button" aria-label="关闭点云信息" @click="$emit('close')">×</button>
    </header>
    <div class="cloud-info-body">
      <div class="default-source">
        <div><strong>{{ defaultCloud?.asset_id ? '当前点云 · 本地数据' : '默认点云 · point_clouds' }}</strong>
          <p>{{ defaultCloud?.filename || '将点云放入默认目录，刷新页面自动加载' }}<span v-if="defaultCloud?.is_demo">（合成演示数据）</span></p>
        </div>
        <button type="button" class="analyze-button" :disabled="defaultLoading" @click="$emit('reload-default')">
          {{ defaultLoading ? '读取中…' : defaultCloud?.asset_id ? '重新加载当前点云' : '重新加载默认点云' }}
        </button>
      </div>
      <p v-if="defaultError" class="error-text" role="alert">{{ defaultError }}</p>
      <p v-if="defaultCloud?.analysis" class="help-text">源文件 {{ count(defaultCloud.analysis.valid_point_count) }} 个有效点，展示预览 {{ count(defaultCloud.preview.point_count) }} 点。展示已居中，几何统计采用完整源坐标。</p>
      <form class="analysis-form" @submit.prevent="analyze">
        <label class="field-label" for="cloud-info-file">选择单条巷道点云</label>
        <input id="cloud-info-file" type="file" accept=".pcd,.las,.laz,.ply,.xyz,.txt,.csv"
          :disabled="busy" @change="selectFile" />
        <div class="unit-row">
          <label for="cloud-coordinate-unit">源坐标单位</label>
          <select id="cloud-coordinate-unit" v-model="coordinateUnit" :disabled="busy">
            <option value="m">米（m）</option><option value="cm">厘米（cm）</option><option value="mm">毫米（mm）</option>
          </select>
          <button class="analyze-button" type="submit" :disabled="!file || busy">
            {{ busy ? '读取并计算中…' : '读取基本信息' }}
          </button>
        </div>
        <p class="help-text">PCD / LAS / LAZ / PLY / XYZ / TXT / CSV · 单文件上限：{{ uploadLimitText }}</p>
        <details class="input-notes"><summary>坐标要求与文件处理说明</summary>
          <p>坐标须为局部或投影坐标，Z 为竖直方向。经纬度或地心坐标数据请先转换。</p>
          <p>分析文件发送到本地后端，完成后删除临时文件，结果保存在 SQLite；此操作不会上传到 ion 或加载三维模型。</p>
        </details>
        <p v-if="busy" class="status-text" role="status">正在传输和分析完整文件，大文件可能需要一些时间。</p>
        <p v-if="error" class="error-text" role="alert">{{ error }}</p>
      </form>

      <div v-if="history.length" class="history-row">
        <label for="cloud-analysis-history">最近分析</label>
        <select id="cloud-analysis-history" :value="result && result === defaultCloud?.analysis ? 'default' : (result?.analysis_id || '')" @change="selectHistory">
          <option value="" disabled>选择分析记录</option>
          <option v-if="defaultCloud?.analysis" value="default">当前点云 · {{ defaultCloud.filename }}</option>
          <option v-for="item in history" :key="item.analysis_id" :value="item.analysis_id">
            {{ item.filename }} · {{ formatDate(item.analyzed_at) }}
          </option>
        </select>
      </div>
      <template v-if="result">
        <button v-if="defaultCloud?.analysis && result !== defaultCloud.analysis" type="button" class="return-default" @click="result = defaultCloud.analysis">查看当前点云信息</button>
        <div class="result-heading"><strong>{{ result.filename }}</strong><span>{{ result.format }} · {{ formatBytes(result.file_size_bytes) }}</span></div>
        <div class="metric-grid">
          <div class="metric"><span>原始记录点数</span><b>{{ count(result.point_count) }}</b><small>完整读取，未抽样</small></div>
          <div class="metric"><span>有效点数</span><b>{{ count(result.valid_point_count) }}</b><small>排除 {{ count(result.invalid_point_count) }} 条无效记录</small></div>
          <div class="metric"><span>离群点比例</span><b>{{ outlierPercentText(result) }} <em v-if="result.outlier_analysis?.status === 'ready'">%</em></b><small>{{ outlierNote(result) }}</small></div>
          <div class="metric"><span>{{ result.outlier_analysis?.sampled ? '样本疑似离群点 / 样本点数' : '疑似离群点 / 统计点数' }}</span><b>{{ result.outlier_analysis?.status === 'ready' ? count(result.outlier_analysis.outlier_count) : '—' }} <em>/ {{ result.outlier_analysis ? count(result.outlier_analysis.sample_count) : '—' }}</em></b><small>仅统计坐标有效的点</small></div>
          <div class="metric"><span>主轴跨度（长度参考）</span><b>{{ number(result.principal_axis_span_m) }} <em>m</em></b><small>单一直巷参考，非中心线长度</small></div>
          <div class="metric"><span>Z 向高差</span><b>{{ number(result.dimensions_m.z) }} <em>m</em></b><small>最高与最低坐标差，非净高</small></div>
        </div>
        <h3>空间范围</h3>
        <table>
          <thead><tr><th>坐标轴</th><th>最小值（{{ result.coordinate_unit }}）</th><th>最大值（{{ result.coordinate_unit }}）</th><th>跨度（m）</th></tr></thead>
          <tbody><tr v-for="axis in ['x', 'y', 'z']" :key="axis">
            <td>{{ axis.toUpperCase() }}</td><td>{{ number(result.bounds[axis].min, 3) }}</td>
            <td>{{ number(result.bounds[axis].max, 3) }}</td><td>{{ number(result.dimensions_m[axis]) }}</td>
          </tr></tbody>
        </table>
        <dl class="extra-info">
          <dt>点云重心（源单位）</dt><dd>{{ ['x', 'y', 'z'].map(axis => number(result.centroid[axis], 3)).join(' / ') }}</dd>
          <dt>主轴方差占比</dt><dd>{{ number(result.principal_axis_variance_ratio * 100, 1) }}% <span>（描述延伸方向，不代表精度）</span></dd>
        </dl>
        <div class="method-note"><h3>指标口径</h3><p v-for="note in result.warnings" :key="note">{{ note }}</p></div>
      </template>
      <div v-else class="empty-info">选择一份巷道点云并读取，查看点数、坐标范围与长度参考。</div>
    </div>
  </section>
</template>

<script setup>
import { onMounted, onUnmounted, ref, watch } from 'vue'
import { uploadLimitText, loadUploadLimits, validateUploadSize } from '../services/uploadLimits.js'
import { outlierPercentText, outlierNote } from '../utils/outlierMetrics.js'

const props = defineProps({
  defaultCloud: { type: Object, default: null },
  defaultLoading: { type: Boolean, default: false },
  defaultError: { type: String, default: '' }
})
defineEmits(['close', 'reload-default'])
const file = ref(null)
const coordinateUnit = ref('m')
const busy = ref(false)
const error = ref('')
const result = ref(null)
const history = ref([])
watch(() => props.defaultCloud, cloud => {
  result.value = cloud?.analysis || null
}, { immediate: true })
let controller = null
const historyController = new AbortController()
const count = value => Number(value).toLocaleString('zh-CN')
const number = (value, digits = 2) => Number(value).toLocaleString('zh-CN', { minimumFractionDigits: digits, maximumFractionDigits: digits })
const formatDate = value => new Date(value).toLocaleString('zh-CN', { hour12: false })
const formatBytes = value => value >= 1024 ** 2 ? `${number(value / 1024 ** 2)} MiB` : `${number(value / 1024)} KiB`

function selectFile(event) {
  file.value = event.target.files?.[0] || null
  error.value = ''
}
function selectHistory(event) {
  if (event.target.value === 'default') {
    result.value = props.defaultCloud.analysis
    return
  }
  result.value = history.value.find(item => item.analysis_id === event.target.value) || null
}
async function responseJson(response) {
  const body = await response.json().catch(() => null)
  if (!response.ok) throw new Error(typeof body?.detail === 'string' ? body.detail : `请求失败（${response.status}），请检查后端是否已启动。`)
  if (!body) throw new Error('未收到有效结果，请检查后端与 /api 代理配置。')
  return body
}
async function analyze() {
  if (!file.value || busy.value) return
  busy.value = true
  error.value = ''
  controller = new AbortController()
  const form = new FormData()
  form.append('file', file.value)
  form.append('coordinate_unit', coordinateUnit.value)
  try {
    await validateUploadSize(file.value)
    const response = await fetch('/api/point-cloud/analyze', { method: 'POST', body: form, signal: controller.signal })
    result.value = await responseJson(response)
    history.value = [result.value, ...history.value].slice(0, 20)
  } catch (cause) {
    if (cause.name !== 'AbortError') error.value = cause instanceof TypeError ? '无法连接分析服务，请启动 FastAPI 后端后重试。' : cause.message
  } finally {
    busy.value = false
    controller = null
  }
}
onMounted(async () => {
  loadUploadLimits().catch(() => {})
  try {
    const saved = await responseJson(await fetch('/api/point-cloud/analyses', { signal: historyController.signal }))
    const ids = new Set(history.value.map(item => item.analysis_id))
    history.value = [...history.value, ...saved.filter(item => !ids.has(item.analysis_id))].slice(0, 20)
    // A previous manual upload must not masquerade as the current default source.
  } catch (cause) {
    if (cause.name !== 'AbortError') error.value = '历史记录读取失败，请确认本地后端已启动。'
  }
})
onUnmounted(() => { historyController.abort(); controller?.abort() })
</script>

<style scoped>
.cloud-info { position: fixed; z-index: 240; top: 100px; right: 264px; width: min(620px, calc(100vw - 288px)); max-height: calc(100vh - 160px); display: flex; flex-direction: column; color: #deedf4; background: rgba(6, 23, 43, .97); border: 1px solid rgba(0, 229, 255, .35); border-radius: 10px; box-shadow: 0 18px 70px #0008; font-size: 13px; }
.cloud-info-header { display: flex; justify-content: space-between; align-items: center; padding: 14px 20px; border-bottom: 1px solid #72cfe325; }
h2 { font-size: 17px; margin: 0; color: #edfdff; }
.cloud-info-header p { margin: 6px 0 0; color: #8baabb; font-size: 12px; }
.close-button { border: 0; background: transparent; color: #aac3d0; font-size: 26px; cursor: pointer; padding: 0 5px; }
.cloud-info-body { padding: 14px 20px; overflow-y: auto; }
.default-source { display: flex; align-items: center; gap: 12px; padding-bottom: 12px; border-bottom: 1px solid #72cfe325; margin-bottom: 12px; }
.default-source strong { color: #9ce8e9; font-size: 12px; }
.default-source p { color: #9bb7c5; font-size: 12px; line-height: 1.7; margin: 6px 0 0; overflow-wrap: anywhere; }
.default-source .analyze-button { flex-shrink: 0; font-size: 12px; }
.return-default { background: transparent; color: #7cebf0; border: 0; cursor: pointer; margin-top: 14px; padding: 0; }
.field-label { display: block; margin-bottom: 10px; color: #bfdde6; }
input[type=file] { display: block; width: 100%; font-size: 12px; color: #b9d3df; }
input::file-selector-button { color: #c6f6ff; background: #123d54; border: 1px solid #39859a; border-radius: 4px; padding: 7px 10px; margin-right: 10px; cursor: pointer; }
.unit-row { display: flex; gap: 12px; align-items: center; margin: 16px 0 10px; }
select { min-width: 0; background: #102b42; color: #d2edf5; border: 1px solid #34576e; border-radius: 4px; padding: 7px; font-size: 12px; }
.analyze-button { margin-left: auto; background: #087788; color: white; border: 1px solid #39bfd0; border-radius: 4px; padding: 8px 14px; cursor: pointer; }
.analyze-button:disabled { opacity: .45; cursor: default; }
.help-text { color: #8da8ba; font-size: 12px; line-height: 1.7; margin: 6px 0; }
.input-notes { color: #8da8ba; font-size: 12px; line-height: 1.7; }
.input-notes summary { cursor: pointer; color: #a8cbd8; }
.input-notes p { margin: 6px 0; }
.status-text { color: #6ee5e7; line-height: 1.6; }
.error-text { color: #ffb0a9; line-height: 1.6; }
.history-row { display: flex; align-items: center; gap: 12px; border-top: 1px solid #72cfe325; padding-top: 12px; margin-top: 12px; }
.history-row select { flex: 1; }
.result-heading { display: flex; flex-direction: column; gap: 6px; margin: 14px 0 10px; overflow-wrap: anywhere; }
.result-heading span { color: #8da8ba; font-size: 12px; }
.metric-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.metric { padding: 10px 14px; border: 1px solid #66d3e329; border-radius: 5px; background: #10314880; display: flex; flex-direction: column; gap: 6px; }
.metric span { color: #a3c3d3; font-size: 12px; }
.metric b { color: #7cebf0; font-size: 24px; font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
.metric em { font-style: normal; font-size: 13px; }
.metric small { color: #8da8ba; font-size: 11px; }
h3 { font-size: 13px; color: #c4e4ec; margin: 20px 0 10px; }
table { width: 100%; border-collapse: collapse; font-size: 12px; font-variant-numeric: tabular-nums; }
th, td { text-align: right; padding: 10px 4px; border-bottom: 1px solid #72cfe31c; overflow-wrap: anywhere; }
th { color: #8da8ba; font-weight: normal; }
th:first-child, td:first-child { text-align: left; }
.extra-info { display: grid; grid-template-columns: auto 1fr; gap: 10px; font-size: 12px; line-height: 1.6; }
.extra-info dt, .extra-info span { color: #8da8ba; }
.extra-info dd { margin: 0; text-align: right; overflow-wrap: anywhere; }
.method-note { padding: 1px 12px 8px; margin-top: 16px; background: #e3c65a09; border-left: 2px solid #ae9947; }
.method-note h3 { margin-top: 12px; color: #d5c68c; }
.method-note p { font-size: 12px; color: #b5b5a4; line-height: 1.7; margin: 8px 0; }
.empty-info { padding: 32px 12px; color: #8da8ba; line-height: 1.8; text-align: center; }
@media (max-width: 800px) { .cloud-info { right: 12px; width: calc(100vw - 24px); } }
</style>
