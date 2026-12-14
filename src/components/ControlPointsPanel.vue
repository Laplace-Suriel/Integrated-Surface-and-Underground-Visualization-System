<template>
  <section class="survey-panel" role="dialog" aria-label="导线控制点">
    <header><div><h2>导线控制点</h2><p>导入坐标 · 点名标注 · 导线连线</p></div><button aria-label="关闭导线控制点" @click="$emit('close')">×</button></header>
    <div class="survey-body">
      <input ref="fileInput" class="file-input" type="file" accept=".txt,.csv,.tsv,.xyz,.xlsx,.xls" :disabled="busy" @change="readFile" />
      <button class="file-picker" :disabled="busy" @click="fileInput?.click()">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Zm0 0v6h6M12 17v-6m-3 3 3-3 3 3"/></svg>
        <span><strong>{{ busy ? '正在读取文件…' : table ? table.filename : '选择控制点文件' }}</strong><small>TXT / CSV / Excel · 最大 20 MiB</small></span><span class="file-picker-action">{{ table ? '重新选择' : '浏览文件' }}</span>
      </button>
      <p class="hint">支持空格、逗号或制表符分隔的 TXT，以及 XLSX / XLS。自动识别点名、X、Y、Z（或高程）表头；无表头默认「点名 X Y Z」或「X Y Z」。</p>
      <p v-if="busy" role="status">正在读取控制点文件…</p>
      <p v-if="error" role="alert" class="error">{{ error }}</p>
      <template v-if="table">
        <strong>{{ table.filename }}</strong>
        <label>工作表<select v-model.number="sheetIndex" aria-label="控制点工作表"><option v-for="(sheet, index) in table.sheets" :key="index" :value="index">{{ sheet.name }}</option></select></label>
        <div class="mapping">
          <label v-for="field in fields" :key="field.key">{{ field.label }}<select v-model.number="mapping[field.key]" :aria-label="`${field.label}列`"><option v-if="field.key === 'name'" :value="-1">自动编号</option><option v-for="col in columnCount" :key="col" :value="col - 1">第 {{ col }} 列{{ columnLabel(col - 1) }}</option></select></label>
          <label>数据起始行<input v-model.number="mapping.startRow" aria-label="控制点数据起始行" type="number" min="1" :max="rows.length" /></label>
        </div>
        <div class="preview-heading"><span>坐标预览</span><button type="button" :disabled="busy" @click="exchangeXY">⇄ 交换 X/Y</button></div>
        <div class="table-scroll"><table><thead><tr><th>点名</th><th>X</th><th>Y</th><th>Z / 高程</th></tr></thead><tbody><tr v-for="point in preview.points.slice(0, 8)" :key="point.row"><td>{{ point.name }}</td><td>{{ point.x }}</td><td>{{ point.y }}</td><td>{{ point.z }}</td></tr></tbody></table></div>
        <p class="hint">识别 {{ preview.points.length }} 个有效点，预览前 8 个。点击「交换 X/Y」互换两列，再次点击可恢复；添加到场景使用当前预览坐标。</p>
        <p v-if="preview.error" class="error">{{ preview.error }}</p>
        <label v-if="preview.invalid.length" class="warning"><input v-model="skipInvalid" type="checkbox" />跳过 {{ preview.invalid.length }} 行无效坐标（行 {{ preview.invalid.slice(0, 10).join('、') }}{{ preview.invalid.length > 10 ? '…' : '' }}）</label>
        <p v-if="preview.duplicates.length" class="warning">存在重复点名：{{ preview.duplicates.slice(0, 6).join('、') }}。将保留各行坐标。</p>
        <label>对应点云<select v-model="targetId" aria-label="对应点云"><option disabled value="">请先加载点云</option><option v-for="target in targets" :key="target.id" :value="target.id">{{ target.name }}</option></select></label>
        <label>控制点坐标单位<select v-model="unit" aria-label="控制点坐标单位"><option value="m">米（m）</option><option value="cm">厘米（cm）</option><option value="mm">毫米（mm）</option></select></label>
        <p class="hint">控制点需与对应点云使用同一坐标系。按点云的源坐标基准与配准变换对齐；此处不进行投影坐标系转换。控制点保留在本次场景中。</p>
        <div class="options"><label><input v-model="showLabels" type="checkbox" />点名</label><label><input v-model="showLine" type="checkbox" />按文件顺序连线</label></div>
        <button class="primary" :disabled="!canImport" @click="importPoints">添加到场景</button>
      </template>
      <p v-if="sceneError" class="error" role="alert">{{ sceneError }}</p>
      <section v-for="group in groups" :key="group.id" class="point-group">
        <div class="group-heading"><strong>{{ group.name }} · {{ group.points.length }} 点</strong><button @click="$emit('remove', group.id)">移除</button></div>
        <p class="hint">对应：{{ group.targetName }} · {{ group.unit }}</p>
        <div class="options"><label><input type="checkbox" :checked="group.visible" @change="$emit('style', { id: group.id, visible: $event.target.checked })" />显示</label><label><input type="checkbox" :checked="group.showLabels" @change="$emit('style', { id: group.id, showLabels: $event.target.checked })" />点名</label><label><input type="checkbox" :checked="group.showLine" @change="$emit('style', { id: group.id, showLine: $event.target.checked })" />导线</label><button @click="$emit('focus', { id: group.id })">聚焦全部</button></div>
        <div class="point-list"><button v-for="(point, index) in group.points" :key="index" :title="`${point.name}: ${point.x}, ${point.y}, ${point.z}`" @click="$emit('focus', { id: group.id, index })">{{ point.name }}</button></div>
      </section>
      <p v-if="!groups.length" class="hint">尚未添加控制点。示例：K01 500000.000 3400000.000 125.500</p>
    </div>
  </section>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { backendJson } from '../services/localBackend.js'
import { extractControlPoints, suggestControlColumns } from '../utils/controlPoints.js'
const props = defineProps({ targets: { type: Array, default: () => [] }, groups: { type: Array, default: () => [] }, selectedTargetId: String, sceneError: String })
const emit = defineEmits(['close', 'import', 'style', 'remove', 'focus'])
const fileInput = ref(null)
const table = ref(null), sheetIndex = ref(0), busy = ref(false), error = ref(''), targetId = ref(''), unit = ref('m'), showLabels = ref(true), showLine = ref(false), skipInvalid = ref(false)
const fields = [{ key: 'name', label: '点名' }, { key: 'x', label: 'X' }, { key: 'y', label: 'Y' }, { key: 'z', label: 'Z / 高程' }]
const mapping = ref({ name: 0, x: 1, y: 2, z: 3, startRow: 1 })
const rows = computed(() => table.value?.sheets[sheetIndex.value]?.rows || [])
const columnCount = computed(() => Math.max(0, ...rows.value.map(row => row.length)))
watch(rows, value => { if (value.length) mapping.value = suggestControlColumns(value); skipInvalid.value = false })
watch(() => props.targets, targets => {
  if (!targets.some(target => target.id === targetId.value)) targetId.value = targets.find(target => target.id === props.selectedTargetId)?.id || targets[0]?.id || ''
}, { immediate: true })
watch(() => props.selectedTargetId, value => { if (props.targets.some(target => target.id === value)) targetId.value = value })
watch(targetId, value => { unit.value = props.targets.find(target => target.id === value)?.unit || 'm' }, { immediate: true })
const preview = computed(() => {
  if (!rows.value.length) return { points: [], invalid: [], duplicates: [] }
  try { return extractControlPoints(rows.value, mapping.value) }
  catch (e) { return { points: [], invalid: [], duplicates: [], error: e.message } }
})
const canImport = computed(() => !busy.value && targetId.value && props.targets.some(t => t.id === targetId.value) && preview.value.points.length && !preview.value.error && (!preview.value.invalid.length || skipInvalid.value))
function exchangeXY() {
  mapping.value = { ...mapping.value, x: mapping.value.y, y: mapping.value.x }
}
function columnLabel(index) {
  const value = rows.value[mapping.value.startRow - 2]?.[index]
  return value === undefined ? '' : `（${String(value).slice(0, 14)}）`
}
async function readFile(event) {
  const file = event.target.files[0]
  event.target.value = ''
  if (!file) return
  error.value = ''; table.value = null
  if (file.size > 20 * 1024 ** 2) { error.value = '控制点文件最大 20 MiB。'; return }
  busy.value = true
  try {
    const body = new FormData(); body.append('file', file)
    const result = await backendJson('/api/control-points/parse', { method: 'POST', body })
    sheetIndex.value = 0; table.value = result
  } catch (e) { error.value = e.message }
  finally { busy.value = false }
}
function importPoints() {
  if (!canImport.value) return
  emit('import', { name: table.value.filename, points: preview.value.points, targetId: targetId.value, unit: unit.value, showLabels: showLabels.value, showLine: showLine.value })
}
</script>

<style scoped>
.survey-panel { position:fixed; top:95px; right:24px; width:min(560px, calc(100vw - 48px)); max-height:calc(100vh - 265px); display:flex; flex-direction:column; z-index:325; background:#0a2031fa; color:#c9dfe9; border:1px solid #345a6a; border-radius:5px; box-shadow:0 18px 60px #0008; font-size:12px; }
header { display:flex; align-items:center; justify-content:space-between; padding:15px 18px; background:#102d3e; border-bottom:1px solid #2a495b; }h2 { margin:0; font-size:16px; font-weight:500; }header p { margin:6px 0 0; color:#789aaa; font-size:11px; }header button { border:0; background:none; font-size:24px; }
.file-input { display:none; }
.preview-heading { display:flex; align-items:center; justify-content:space-between; gap:12px; margin:8px 0; color:#99bec9; }.preview-heading button { color:#8de2d4; border-color:#467580; }
button.file-picker { display:flex; align-items:center; gap:14px; width:100%; padding:18px 14px; margin:0 0 12px; border:1px dashed #467580; background:linear-gradient(120deg,#153e4b,#102b3b); text-align:left; }
button.file-picker:hover { border-color:#65c9c4; background:#16414b; }button.file-picker > svg { width:30px; height:34px; color:#7ce1d0; flex-shrink:0; }button.file-picker > span { min-width:0; }button.file-picker strong { display:block; color:#d2eeef; font-size:13px; font-weight:500; overflow-wrap:anywhere; }button.file-picker small { display:block; color:#7ca2b3; font-size:11px; margin-top:7px; }button.file-picker .file-picker-action { margin-left:auto; padding:7px 9px; border:1px solid #467580; border-radius:3px; color:#8de2d4; white-space:nowrap; flex-shrink:0; }
.survey-body { padding:16px 18px; overflow-y:auto; }label { display:flex; align-items:center; gap:8px; margin:10px 0; }select,input[type=number] { min-width:0; max-width:100%; flex:1; padding:6px; background:#102c40; border:1px solid #365768; border-radius:3px; color:#cee4ed; }input[type=number] { width:75px; }input { accent-color:#53dbd5; }button { cursor:pointer; color:#9bced4; border:1px solid #2c5263; background:#113243; padding:6px 9px; border-radius:3px; font:inherit; }button:disabled { opacity:.4; cursor:default; }.primary { width:100%; background:#19606c; color:#c9f4ee; margin-top:10px; }.hint { color:#789aaa; line-height:1.7; font-size:11px; }.error { color:#f1aa96; line-height:1.7; }.warning { color:#e0c282; line-height:1.7; }.file-picker { flex-wrap:wrap; color:#9cddd7; }.file-picker input { width:100%; }.mapping { display:grid; grid-template-columns:1fr 1fr; gap:0 12px; }.mapping label { min-width:0; }.table-scroll { overflow-x:auto; }table { width:100%; border-collapse:collapse; font-size:11px; }th,td { padding:7px; text-align:left; border-bottom:1px solid #284654; white-space:nowrap; }td { font-family:Consolas,'Microsoft YaHei',monospace; }.options { display:flex; flex-wrap:wrap; gap:8px 14px; align-items:center; }.options label { margin:5px 0; }.point-group { border-top:1px solid #345a6a; margin-top:18px; padding-top:14px; }.group-heading { display:flex; justify-content:space-between; gap:10px; }.group-heading strong { overflow-wrap:anywhere; }.point-list { display:flex; flex-wrap:wrap; gap:5px; max-height:130px; overflow-y:auto; margin-top:10px; }.point-list button { font-size:11px; }
</style>
