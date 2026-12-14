<template>
  <section class="reconstruction-panel" role="dialog" aria-label="泊松重建">
    <header><div><h2>泊松重建</h2><p>点云转表面 · 保留源坐标</p></div><button aria-label="关闭泊松重建" @click="$emit('close')">×</button></header>
    <div class="reconstruction-body">
      <p class="hint">选择本地目录中已处理完成的点云。自动估计并统一法线后重建三角网格，完成后保存为模型，可加载对照或下载 PLY。</p>
      <form @submit.prevent="submit">
        <label>源点云<select v-model.number="assetId" aria-label="重建源点云" :disabled="busy" required><option disabled value="">请选择点云</option><option v-for="asset in clouds" :key="asset.id" :value="asset.id">#{{ asset.id }} {{ asset.name }}</option></select></label>
        <div class="fields">
          <label>重建深度<input v-model.number="depth" aria-label="重建深度" type="number" min="5" max="10" :disabled="busy" required /></label>
          <label>体素大小（m，0 关闭）<input v-model.number="voxel" aria-label="重建体素大小" type="number" min="0" max="100" step="any" :disabled="busy" required /></label>
          <label>计算点数上限<input v-model.number="samples" aria-label="重建计算点数上限" type="number" min="100" max="500000" :disabled="busy" required /></label>
          <label>法线邻域点数<input v-model.number="neighbors" aria-label="法线邻域点数" type="number" min="10" max="100" :disabled="busy" required /></label>
          <label>低密度裁剪比例<input v-model.number="trim" aria-label="低密度裁剪比例" type="number" min="0" max="0.3" step="0.01" :disabled="busy" required /></label>
          <label>三角面上限<input v-model.number="triangles" aria-label="重建三角面上限" type="number" min="1000" max="2000000" :disabled="busy" required /></label>
        </div>
        <label class="check"><input v-model="crop" type="checkbox" :disabled="busy" />裁剪到点云包围范围</label>
        <p class="hint">深度越大，细节和内存消耗越高，建议先用 8。低密度裁剪 0.02 表示移除最低密度约 2% 的顶点；可能产生孔洞。超出点数上限时会从源文件均匀抽样。</p>
        <div class="actions"><button class="primary" type="submit" :disabled="busy || !assetId">{{ busy ? '正在重建…' : '开始泊松重建' }}</button><button type="button" :disabled="loading" @click="$emit('refresh')">刷新数据与记录</button></div>
      </form>
      <p v-if="!clouds.length" class="hint">请先通过「上传数据」导入一份点云。</p>
      <div v-if="job && busy" role="status"><span>{{ job.stage || status(job.status) }} · {{ job.percent }}%</span><progress :value="job.percent" max="100"></progress><small class="hint">计算在本地后台运行，关闭面板后仍会继续。</small></div>
      <p v-if="error || job?.error" class="error" role="alert">{{ error || job.error }}</p>
      <label v-if="history.length">重建记录<select :value="job?.id || ''" aria-label="泊松重建记录" :disabled="busy" @change="$emit('select', $event.target.value)"><option value="" disabled>选择重建记录</option><option v-for="item in history" :key="item.id" :value="item.id">{{ new Date(item.created_at).toLocaleString('zh-CN', { hour12: false }) }} · #{{ item.parameters.asset_id }} · {{ status(item.status) }}</option></select></label>
      <template v-if="job?.result">
        <div class="result"><strong>{{ job.result.source_name }}</strong><dl><dt>源点数</dt><dd>{{ count(job.result.source_point_count) }}</dd><dt>实际计算点数</dt><dd>{{ count(job.result.calculation_point_count) }}</dd><dt>网格顶点</dt><dd>{{ count(job.result.vertex_count) }}</dd><dt>三角面</dt><dd>{{ count(job.result.triangle_count) }}</dd><dt>闭合检查</dt><dd>{{ job.result.watertight ? '通过水密检查' : '存在边界或非水密结构' }}</dd></dl></div>
        <div class="actions"><button class="primary" :disabled="busy || applying" @click="$emit('load', job)">{{ applying ? '加载中…' : '加载重建模型' }}</button><a :href="`/api/assets/${job.result.model_asset_id}/source`" download>下载 PLY 模型</a></div>
        <p v-for="warning in job.result.warnings" :key="warning" class="hint">{{ warning }}</p>
      </template>
      <p v-else class="hint">泊松会补全缺失表面，开口和稀疏区域可能出现封口或外延面。重建结果需要结合源点云检查。</p>
    </div>
  </section>
</template>
<script setup>
import { computed, ref, watch } from 'vue'
const props = defineProps({ assets: { type: Array, default: () => [] }, history: { type: Array, default: () => [] }, job: Object, busy: Boolean, loading: Boolean, applying: Boolean, selectedAssetId: Number, error: String })
const emit = defineEmits(['close', 'refresh', 'start', 'select', 'load'])
const clouds = computed(() => props.assets.filter(asset => asset.kind === 'point_cloud' && asset.status === 'COMPLETE'))
const assetId = ref(''), depth = ref(8), voxel = ref(.05), samples = ref(200000), neighbors = ref(30), trim = ref(.02), triangles = ref(500000), crop = ref(true)
watch([clouds, () => props.selectedAssetId], ([items, selected]) => {
  if (props.busy) return
  if (items.some(a => a.id === selected)) assetId.value = selected
  else if (!items.some(a => a.id === assetId.value)) assetId.value = items[0]?.id || ''
}, { immediate: true })
watch(() => props.job?.id, () => {
  const p = props.job?.parameters
  if (!p) return
  assetId.value = p.asset_id; depth.value = p.depth; voxel.value = p.voxel_size_m
  samples.value = p.sample_limit; neighbors.value = p.normal_neighbors; trim.value = p.density_trim
  triangles.value = p.max_triangles; crop.value = p.crop_to_bounds
}, { immediate: true })
const status = value => ({ QUEUED: '排队中', PROCESSING: '计算中', COMPLETE: '已完成', ERROR: '失败' })[value] || value
const count = value => Number(value || 0).toLocaleString('zh-CN')
function submit() {
  emit('start', { asset_id: assetId.value, depth: depth.value, voxel_size_m: voxel.value, sample_limit: samples.value,
    normal_neighbors: neighbors.value, density_trim: trim.value, crop_to_bounds: crop.value, max_triangles: triangles.value })
}
</script>
<style scoped>
.reconstruction-panel { position:fixed; top:95px; right:24px; width:min(550px,calc(100vw - 48px)); max-height:calc(100vh - 265px); display:flex; flex-direction:column; z-index:330; color:#c9dfe9; background:#0a2031fa; border:1px solid #345a6a; border-radius:5px; box-shadow:0 18px 60px #0008; font-size:12px; }header { padding:16px 18px; display:flex; align-items:center; justify-content:space-between; background:#102d3e; border-bottom:1px solid #2a495b; }h2 { margin:0; font-size:16px; font-weight:500; }header p { margin:6px 0 0; color:#789aaa; font-size:11px; }header button { border:0; background:none; font-size:25px; }.reconstruction-body { padding:16px 18px; overflow-y:auto; }label { display:flex; flex-direction:column; gap:6px; margin:10px 0; color:#aac7d4; }select,input { min-width:0; font:inherit; padding:7px; color:#cee4ed; background:#102c40; border:1px solid #365768; border-radius:3px; }select { width:100%; }.fields { display:grid; grid-template-columns:1fr 1fr; gap:0 12px; }.check { flex-direction:row; align-items:center; }input { accent-color:#55cbbb; }.hint { color:#8baaba; font-size:11px; line-height:1.7; }.actions { display:flex; flex-wrap:wrap; gap:8px; margin:12px 0; }button,a { cursor:pointer; font:inherit; padding:7px 10px; color:#b4d9e0; background:#113243; border:1px solid #365768; border-radius:3px; text-decoration:none; }.primary { background:#19606c; border-color:#3b8a92; color:#dcfff8; }button:disabled { opacity:.4; cursor:default; }.error { color:#f0ad9e; line-height:1.7; }progress { display:block; width:100%; height:6px; margin:10px 0; accent-color:#55cbbb; }.result { margin-top:14px; padding:12px; border:1px solid #2b4b5c; background:#102c3b; }.result dl { display:grid; grid-template-columns:1fr 1fr; gap:8px; margin-bottom:0; }dt { color:#8baaba; }dd { margin:0; text-align:right; }
</style>
