<template>
  <section class="goaf-panel" role="dialog" aria-label="采空区土方量计算">
    <header><div><h2>采空区土方量</h2><p>顶底板网格积分 · 原始点云全量计算</p></div><button aria-label="关闭采空区面板" @click="$emit('close')">×</button></header>
    <div class="body">
      <p class="hint">选择单个采空区的顶板、底板及边界点云，Z 向应为竖直方向。计算顶底板间的原位空腔体积，可作为开挖或回填的几何方量参考。</p>
      <form @submit.prevent="start()">
        <label>采空区点云<select v-model.number="assetId" required :disabled="busy"><option value="" disabled>选择已就绪的本地点云</option><option v-for="asset in clouds" :key="asset.id" :value="asset.id">#{{ asset.id }} {{ asset.name }}（{{ asset.coordinate_unit }}）</option></select></label>
        <div class="fields">
          <label>网格间距（m）<input v-model.number="grid" type="number" min="0.01" max="100" step="any" required :disabled="busy" /></label>
          <label>最小净高（m）<input v-model.number="minimum" type="number" min="0.001" max="1000" step="any" required :disabled="busy" /></label>
        </div>
        <p class="hint">间距建议略大于点间距。每个网格四角均有顶底板才计入；未覆盖区域不补齐。坐标单位按上传设置换算为米，计算不受显示裁剪、配准预览影响。</p>
        <div class="actions"><button class="primary" type="submit" :disabled="busy || !assetId">{{ busy ? '计算进行中…' : '计算采空区土方量' }}</button><button type="button" :disabled="demoBusy" @click="refresh">刷新数据与记录</button><button type="button" :disabled="!selectedAsset || busy" @click="$emit('load', selectedAsset)">定位点云</button></div>
      </form>
      <div class="demo-box"><strong>合成采空区验证</strong><p>带凹部的 L 形空腔，含坡面顶底板和侧壁。理论面积 180 m²、体积 735 m³；网格 0.5 m。</p><div class="actions"><button :disabled="busy" @click="runDemo">{{ demoBusy ? demoStatus : '生成示例并测试' }}</button><a href="/api/goaf-volumes/demo.xyz" download="goaf_l_shape.xyz">下载测试点云 ↗</a></div><p class="hint">示例为系统生成的模拟数据。点击后自动上传、加载并计算，不替换已有源文件。</p></div>
      <p v-if="busy && job && !demoBusy" role="status">{{ status(job.status) }} · {{ job.percent }}%<progress :value="job.percent" max="100"></progress></p>
      <p v-if="error || job?.error" class="error" role="alert">{{ error || job.error }}</p>
      <label v-if="history.length">计算记录<select :value="job?.id || ''" :disabled="busy" @change="selectJob($event.target.value)"><option value="" disabled>选择记录</option><option v-for="item in history" :key="item.id" :value="item.id">{{ new Date(item.created_at).toLocaleString('zh-CN', { hour12: false }) }} · #{{ item.parameters.asset_id }} · {{ status(item.status) }}</option></select></label>
      <template v-if="result">
        <p ref="resultStart" class="source">{{ result.source_name }} · 网格 {{ job.parameters.grid_size_m }} m · 净高阈值 {{ job.parameters.min_thickness_m }} m</p>
        <div class="volume"><span>采空区几何方量</span><strong>{{ number(result.volume_m3, 3) }} <small>m³</small></strong></div>
        <dl><dt>有效投影面积</dt><dd>{{ number(result.footprint_area_m2) }} m²</dd><dt>平均净高 / 最大净高</dt><dd>{{ number(result.mean_thickness_m) }} / {{ number(result.max_thickness_m) }} m</dd><dt>参与计算的源点</dt><dd>{{ result.valid_point_count.toLocaleString() }} 点</dd><dt>有效网格 / 网格节点</dt><dd>{{ result.cell_count.toLocaleString() }} / {{ result.grid_node_count.toLocaleString() }}</dd><dt>包围矩形内计入面积占比</dt><dd>{{ number(result.bounding_coverage_ratio * 100) }}%</dd></dl>
        <p class="hint">面积占比以 XY 包围矩形为分母；凹部、缺测和净高未达标区均不计入，不代表测量完整率。</p>
        <div v-if="job.id === demoJobId" class="verification" :class="{ failed: Math.abs(result.volume_m3 - 735) > .0001 }" role="status">示例验证{{ Math.abs(result.volume_m3 - 735) <= .0001 ? '通过' : '未通过' }}：理论 735.000 m³，绝对误差 {{ number(Math.abs(result.volume_m3 - 735), 6) }} m³（{{ number(Math.abs(result.volume_m3 - 735) / 735 * 100, 6) }}%）</div>
        <div class="plan"><svg viewBox="0 0 360 206" role="img" aria-label="采空区有效网格 XY 投影，颜色代表平均净高"><path d="M20 10V186H350" stroke="#3d6070" fill="none"/><rect v-for="(cell, i) in plan" :key="i" :x="cell.x" :y="cell.y" :width="cell.w" :height="cell.h" :fill="cell.color"><title>平均净高 {{ number(cell.height) }} m</title></rect><text x="338" y="201">X</text><text x="5" y="16">Y</text></svg><p>有效网格 XY 投影 · 低净高 <i></i> 高净高{{ result.preview.sampled ? ' · 抽样预览' : '' }}</p></div>
        <div class="actions"><button @click="download">下载计算报告 JSON</button></div>
        <details><summary>计算方法与适用范围</summary><p class="hint">点云按 XY 归并到最近网格节点，节点最低/最高 Z 为底板/顶板。每个有效四边形沿同一对角线划分为两个三角形，积分净高 × 投影面积。仅支持每个 XY 位置一个空腔的顶底板包络。</p><p v-for="note in result.warnings" :key="note" class="hint">{{ note }}</p></details>
      </template>
    </div>
  </section>
</template>

<script setup>
import { computed, nextTick, onUnmounted, ref, watch } from 'vue'
import { backendJson, uploadLocalFile } from '../services/localBackend.js'

const props = defineProps({ visible: Boolean, selectedAssetId: Number })
const emit = defineEmits(['close', 'load'])
const assets = ref([]), history = ref([]), job = ref(null), error = ref('')
const resultStart = ref(null)
const assetId = ref(''), grid = ref(.5), minimum = ref(.2)
const submitting = ref(false), demoBusy = ref(false), demoStatus = ref(''), demoJobId = ref('')
const controller = new AbortController()
let pollTimer = null
const running = computed(() => ['QUEUED', 'PROCESSING'].includes(job.value?.status))
const busy = computed(() => submitting.value || demoBusy.value || running.value)
const clouds = computed(() => assets.value.filter(a => a.kind === 'point_cloud' && a.status === 'COMPLETE'))
const selectedAsset = computed(() => clouds.value.find(a => a.id === assetId.value))
const result = computed(() => job.value?.result)
const status = value => ({ COMPLETE: '已完成', ERROR: '失败', QUEUED: '排队中', PROCESSING: '计算中' })[value] || value
const number = (value, digits = 2) => Number(value).toLocaleString('zh-CN', { minimumFractionDigits: digits, maximumFractionDigits: digits })
const options = () => ({ signal: controller.signal })

watch(() => props.visible, value => { if (value) void refresh() }, { immediate: true })
watch(() => job.value?.id, () => {
  const p = job.value?.parameters
  if (p) { assetId.value = p.asset_id; grid.value = p.grid_size_m; minimum.value = p.min_thickness_m }
})
watch(result, async value => {
  if (value && props.visible) {
    await nextTick()
    resultStart.value?.scrollIntoView({ block: 'start', behavior: 'smooth' })
  }
})

async function refresh() {
  error.value = ''
  try {
    const [catalog, records] = await Promise.all([backendJson('/api/assets', options()), backendJson('/api/goaf-volumes', options())])
    assets.value = catalog.items; history.value = records.items
    if (!submitting.value && !demoBusy.value) {
      const current = records.items.find(item => item.id === job.value?.id)
      if (current) job.value = current
      const active = records.items.find(item => ['QUEUED', 'PROCESSING'].includes(item.status))
      if (active) { job.value = active; void poll(active.id) }
      else if (!job.value) job.value = records.items[0] || null
    }
    if (!assetId.value || !clouds.value.some(a => a.id === assetId.value)) {
      assetId.value = clouds.value.find(a => a.id === props.selectedAssetId)?.id || clouds.value[0]?.id || ''
    }
  } catch (e) { if (e.name !== 'AbortError') error.value = e.message === 'Not Found' ? '后端尚未启用采空区接口，请重启后端服务。' : e.message }
}

async function start(isDemo = false) {
  submitting.value = true; error.value = ''
  try {
    const created = await backendJson('/api/goaf-volumes', { ...options(), method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ asset_id: assetId.value, grid_size_m: grid.value, min_thickness_m: minimum.value }) })
    job.value = created
    if (isDemo) demoJobId.value = created.id
    history.value = [created, ...history.value].slice(0, 20)
    void poll(created.id)
  } catch (e) { if (e.name !== 'AbortError') error.value = e.message }
  finally { submitting.value = false }
}

async function poll(id) {
  clearTimeout(pollTimer)
  try {
    const saved = await backendJson(`/api/goaf-volumes/${id}`, options())
    job.value = saved
    history.value = history.value.map(item => item.id === id ? saved : item)
    if (['QUEUED', 'PROCESSING'].includes(saved.status)) pollTimer = setTimeout(() => poll(id), 800)
  } catch (e) { if (e.name !== 'AbortError') error.value = `${e.message}；可点击刷新恢复任务状态。` }
}

function selectJob(id) { job.value = history.value.find(item => item.id === id) || null; error.value = '' }

async function runDemo() {
  demoBusy.value = true; error.value = ''; demoStatus.value = '正在准备点云…'
  try {
    const response = await fetch('/api/goaf-volumes/demo.xyz', options())
    if (!response.ok) throw new Error('测试点云获取失败，请检查后端服务')
    const file = new File([await response.blob()], 'goaf_l_shape.xyz', { type: 'text/plain' })
    let asset = await uploadLocalFile(file, 'm', percent => { demoStatus.value = `上传 ${percent}%` }, controller.signal)
    while (!['COMPLETE', 'ERROR'].includes(asset.status)) {
      demoStatus.value = `示例切片 ${asset.percent}%`
      await new Promise(resolve => setTimeout(resolve, 800))
      if (controller.signal.aborted) return
      asset = await backendJson(`/api/assets/${asset.id}`, options())
    }
    if (asset.status === 'ERROR') throw new Error(asset.error || '示例切片失败')
    assets.value = [asset, ...assets.value]; assetId.value = asset.id; grid.value = .5; minimum.value = .2
    emit('load', asset)
    await start(true)
  } catch (e) { if (e.name !== 'AbortError') error.value = e.message }
  finally { demoBusy.value = false }
}

const plan = computed(() => {
  if (!result.value) return []
  const r = result.value, scale = Math.min(320 / r.dimensions_m[0], 166 / r.dimensions_m[1])
  const left = 20 + (320 - r.dimensions_m[0] * scale) / 2
  return r.preview.cells.map(([x, y, w, h, height]) => ({ x: left + x * scale, y: 180 - (y + h) * scale,
    w: w * scale, h: h * scale, height, color: `hsl(${205 - 75 * (height - r.min_thickness_m) / (r.max_thickness_m - r.min_thickness_m || 1)} 58% 58%)` }))
})

function download() {
  const blob = new Blob([JSON.stringify(job.value, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(blob), link = document.createElement('a')
  link.href = url; link.download = `goaf-volume-${job.value.id}.json`; link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
onUnmounted(() => { controller.abort(); clearTimeout(pollTimer) })
</script>

<style scoped>
.goaf-panel{position:fixed;top:90px;right:24px;width:min(520px,calc(100vw - 48px));max-height:calc(100vh - 130px);display:flex;flex-direction:column;z-index:340;background:#0a2031fa;color:#c9dfe9;border:1px solid #345a6a;border-radius:5px;box-shadow:0 18px 60px #0008;font:12px 'Segoe UI','Microsoft YaHei',sans-serif}header{display:flex;align-items:center;justify-content:space-between;padding:16px 20px;background:#102d3e;border-bottom:1px solid #2a495b}h2{font-size:17px;font-weight:500;margin:0}header p{font-size:11px;color:#80a6b5;margin:6px 0 0}header button{background:none;border:0;font-size:25px;color:#a7c9d5}.body{overflow-y:auto;padding:12px 20px 20px}label{display:flex;flex-direction:column;gap:7px;margin:10px 0;color:#aac7d4}.fields{display:grid;grid-template-columns:1fr 1fr;gap:12px}select,input{min-width:0;width:100%;box-sizing:border-box;padding:8px;color:#cee4ed;background:#102c40;border:1px solid #365768;border-radius:3px;font:inherit}.hint{font-size:11px;line-height:1.8;color:#8baaba;margin:8px 0}.actions{display:flex;align-items:center;flex-wrap:wrap;gap:8px;margin:12px 0}button{cursor:pointer;font:inherit;padding:8px 10px;background:#123547;border:1px solid #365768;border-radius:3px;color:#bce0e5}button:disabled{opacity:.45;cursor:default}.primary{background:#19606c;border-color:#3b8a92;color:#dcfff8}a{color:#80cdd2;text-decoration:none;font-size:11px}.demo-box{padding:12px 14px;margin:16px 0;background:#163d452b;border:1px solid #2c565e;border-left:2px solid #59bdb4}.demo-box strong{font-weight:500;color:#a5ded4}.demo-box p{line-height:1.8;margin:7px 0}.demo-box .actions{margin:8px 0}.error{color:#f1ad9b;line-height:1.8}.source{color:#94b3c1;overflow-wrap:anywhere;margin:20px 0 12px}.volume{padding:16px;background:linear-gradient(100deg,#164d53aa,#102e3a);border:1px solid #31656a;display:flex;flex-direction:column;gap:10px}.volume span{font-size:11px;color:#9ac4c9}.volume strong{font:30px Consolas,monospace;color:#82ead7}.volume small{font:13px 'Segoe UI',sans-serif;color:#9ac4c9}dl{display:grid;grid-template-columns:1fr auto;gap:11px;margin:16px 0}dt{color:#88a8b8}dd{margin:0;text-align:right;font-family:Consolas,'Microsoft YaHei',monospace}.verification{padding:12px;color:#92e8ce;border:1px solid #386e62;background:#204b392a;line-height:1.8}.verification.failed{color:#efb58c;border-color:#835941}.plan{border:1px solid #284656;margin:14px 0;background:#071b29}.plan svg{width:100%;max-height:200px;display:block}.plan text{font:10px Consolas;fill:#8eacbc}.plan p{color:#83a8b7;text-align:center;font-size:10px;display:flex;align-items:center;justify-content:center;gap:8px}.plan i{display:inline-block;width:65px;height:5px;background:linear-gradient(90deg,hsl(205 58% 58%),hsl(130 58% 58%))}summary{color:#9cd0d6;cursor:pointer}progress{display:block;width:100%;height:6px;margin:8px 0;accent-color:#67cbbb}@media(max-width:1400px){.goaf-panel{top:80px;right:14px}}
</style>
