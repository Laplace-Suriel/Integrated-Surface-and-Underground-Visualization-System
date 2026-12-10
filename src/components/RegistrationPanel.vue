<template>
  <section class="registration-panel" role="dialog" aria-label="两点云 ICP 配准">
    <header><div><h2>两点云 ICP 配准</h2><p>多尺度刚体配准 · 旋转与平移</p></div><button aria-label="关闭配准面板" @click="$emit('close')">×</button></header>
    <div class="registration-body">
      <p class="hint">从本地数据中选择两份已就绪的点云。每次计算均使用原始坐标；ICP 需要初始位置接近且存在重叠，不会自动完成大范围粗配准。</p>
      <form @submit.prevent="submit">
        <label>固定点云<select v-model.number="fixedId" :disabled="busy" required><option value="" disabled>选择固定点云</option><option v-for="asset in clouds" :key="asset.id" :value="asset.id">#{{ asset.id }} {{ asset.name }}</option></select></label>
        <label>待配准点云<select v-model.number="movingId" :disabled="busy" required><option value="" disabled>选择待配准点云</option><option v-for="asset in clouds" :key="asset.id" :value="asset.id" :disabled="asset.id === fixedId">#{{ asset.id }} {{ asset.name }}</option></select></label>
        <div class="fields">
          <label>体素大小（m）<input type="number" v-model.number="voxel" min="0.001" max="100" step="any" :disabled="busy" required /></label>
          <label>最大对应距离（m）<input type="number" v-model.number="distance" min="0.001" max="1000" step="any" :disabled="busy" required /></label>
          <label>每层最多迭代<input type="number" v-model.number="iterations" min="1" max="200" :disabled="busy" required /></label>
          <label>每云计算点数上限<input type="number" v-model.number="samples" min="100" max="50000" :disabled="busy" required /></label>
          <label>保留近邻比例<input type="number" v-model.number="trim" min="0.1" max="1" step="0.05" :disabled="busy" required /></label>
        </div>
        <details><summary>初始位姿（可选）</summary><p class="hint">先绕待配准采样点重心按 X、Y、Z 顺序旋转，再沿源坐标轴平移。</p>
          <div class="fields triple"><label v-for="(axis, i) in ['X','Y','Z']" :key="axis">{{ axis }} 平移（m）<input type="number" v-model.number="translation[i]" min="-10000000" max="10000000" step="any" :disabled="busy" required /></label></div>
          <div class="fields triple"><label v-for="(axis, i) in ['X','Y','Z']" :key="axis">{{ axis }} 旋转（°）<input type="number" v-model.number="rotation[i]" min="-180" max="180" step="any" :disabled="busy" required /></label></div>
        </details>
        <div class="actions"><button type="submit" class="primary" :disabled="busy || applying || clouds.length < 2 || !fixedId || !movingId || fixedId === movingId">{{ busy ? '配准计算中…' : '计算 ICP 配准' }}</button><button type="button" :disabled="busy || applying || loading" @click="$emit('refresh')">刷新数据与记录</button></div>
      </form>
      <p v-if="clouds.length < 2" class="hint">请先通过“本地数据”上传并切片两份点云。</p>
      <p v-if="job && busy" role="status">{{ job.status === 'QUEUED' ? '任务排队中' : '正在配准' }} · {{ job.percent }}%<progress :value="job.percent" max="100"></progress></p>
      <p v-if="error || job?.error" class="error" role="alert">{{ error || job.error }}</p>
      <label v-if="history.length">配准记录<select :value="job?.id || ''" :disabled="busy" @change="$emit('select', $event.target.value)"><option value="" disabled>选择配准记录</option><option v-for="item in history" :key="item.id" :value="item.id">{{ new Date(item.created_at).toLocaleString('zh-CN', { hour12:false }) }} · #{{ item.parameters.moving_asset_id }} → #{{ item.parameters.fixed_asset_id }} · {{ status(item.status) }}</option></select></label>
      <template v-if="job?.result">
        <div class="result-title"><strong>#{{ job.parameters.moving_asset_id }} → #{{ job.parameters.fixed_asset_id }}</strong><span>{{ job.result.converged ? '满足迭代收敛阈值' : '未满足收敛阈值' }}</span></div>
        <p v-if="!job.result.converged || job.result.after.fitness < .3" class="quality-warning" role="status">参考结果：{{ !job.result.converged ? '未收敛' : '' }}{{ !job.result.converged && job.result.after.fitness < .3 ? '、' : '' }}{{ job.result.after.fitness < .3 ? '匹配率低于 30%' : '' }}。请检查重叠及初始位姿，勿直接认定为可靠对齐。</p>
        <table><thead><tr><th>采样评估</th><th>初始位姿后</th><th>ICP 后</th></tr></thead><tbody>
          <tr><td>近邻 RMSE（m）</td><td>{{ number(job.result.before.rmse_m) }}</td><td>{{ number(job.result.after.rmse_m) }}</td></tr>
          <tr><td>匹配率</td><td>{{ percent(job.result.before.fitness) }}</td><td>{{ percent(job.result.after.fitness) }}</td></tr>
          <tr><td>整体平均近邻距离（m）</td><td>{{ number(job.result.before.mean_distance_m) }}</td><td>{{ number(job.result.after.mean_distance_m) }}</td></tr>
        </tbody></table>
        <p class="hint">固定 {{ job.result.fixed_sample_count.toLocaleString() }} 点 · 待配准 {{ job.result.moving_sample_count.toLocaleString() }} 点 · 累计 {{ job.result.iterations }} 次迭代</p>
        <div class="actions"><button class="primary" :disabled="busy || applying" @click="$emit('apply', job)">{{ applying ? '加载预览中…' : appliedId === job.id ? '重新应用预览' : '应用配准预览' }}</button><button :disabled="!appliedId || applying" @click="$emit('reset')">恢复原坐标</button><button @click="download">下载矩阵 JSON</button></div>
        <p v-if="appliedId === job.id" class="success" role="status">已应用到整份待配准点云的显示。固定点云使用原始坐标，其他配准预览已清除。</p>
        <details><summary>源坐标变换矩阵（单位 m）</summary><pre>{{ job.result.matrix.map(row => row.map(v => v.toFixed(8)).join('  ')).join('\n') }}</pre><p class="hint">行主序 4×4：p固定 = R × p待配准 + t。输入坐标需先换算为米。</p></details>
      </template>
    </div>
  </section>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
const props = defineProps({ assets:{type:Array,default:()=>[]}, history:{type:Array,default:()=>[]}, job:Object,
  busy:Boolean, loading:Boolean, applying:Boolean, appliedId:String, error:String })
const emit = defineEmits(['close','refresh','start','select','apply','reset'])
const fixedId = ref(''), movingId = ref('')
const voxel = ref(.2), distance = ref(1), iterations = ref(60), samples = ref(30000), trim = ref(.8)
const translation = ref([0,0,0]), rotation = ref([0,0,0])
const clouds = computed(() => props.assets.filter(a => a.kind === 'point_cloud' && a.status === 'COMPLETE'))
watch(clouds, items => {
  if (!items.some(a => a.id === fixedId.value)) fixedId.value = items[0]?.id || ''
  if (!items.some(a => a.id === movingId.value) || fixedId.value === movingId.value) movingId.value = items.find(a => a.id !== fixedId.value)?.id || ''
}, { immediate:true })
watch(() => props.job?.id, () => {
  const p = props.job?.parameters
  if (!p) return
  fixedId.value = p.fixed_asset_id; movingId.value = p.moving_asset_id
  voxel.value = p.voxel_size_m; distance.value = p.max_distance_m; iterations.value = p.max_iterations
  samples.value = p.sample_limit; trim.value = p.trim_fraction
  translation.value = [...p.initial_translation_m]; rotation.value = [...p.initial_rotation_deg]
}, { immediate:true })
const number = value => value == null ? '无有效对应' : Number(value).toFixed(5)
const percent = value => `${(value * 100).toFixed(1)}%`
const status = value => ({ COMPLETE:'已完成', ERROR:'失败', QUEUED:'排队', PROCESSING:'计算中' })[value] || value
function submit() {
  emit('start', { fixed_asset_id:fixedId.value, moving_asset_id:movingId.value, voxel_size_m:voxel.value,
    max_distance_m:distance.value, max_iterations:iterations.value, sample_limit:samples.value, trim_fraction:trim.value,
    initial_translation_m:[...translation.value], initial_rotation_deg:[...rotation.value] })
}
function download() {
  const blob = new Blob([JSON.stringify(props.job, null, 2)], { type:'application/json' })
  const url = URL.createObjectURL(blob), link = document.createElement('a')
  link.href = url; link.download = `icp-${props.job.parameters.moving_asset_id}-to-${props.job.parameters.fixed_asset_id}.json`
  link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000)
}
</script>

<style scoped>
.quality-warning{padding:10px;background:#573b243f;border:1px solid #936849;color:#edc195;line-height:1.7}
.registration-panel{position:fixed;top:95px;right:24px;width:min(560px,calc(100vw - 48px));max-height:calc(100vh - 145px);display:flex;flex-direction:column;z-index:330;color:#c9dfe9;background:#0a2031fa;border:1px solid #345a6a;border-radius:5px;box-shadow:0 18px 60px #0008;font-size:12px}header{padding:16px 20px;display:flex;justify-content:space-between;align-items:center;background:#102d3e;border-bottom:1px solid #2a495b}h2{margin:0;font-size:16px;font-weight:500}header p{margin:6px 0 0;color:#789aaa;font-size:11px}header button{background:none;border:0;color:#9db8c7;font-size:25px}.registration-body{padding:16px 20px;overflow-y:auto}label{display:flex;flex-direction:column;gap:6px;margin:10px 0;color:#aac7d4}select,input{font:inherit;background:#102c40;color:#cee4ed;border:1px solid #365768;padding:7px;border-radius:3px;min-width:0}select{width:100%}.fields{display:grid;grid-template-columns:1fr 1fr;gap:0 12px}.triple{grid-template-columns:repeat(3,1fr)}.hint{color:#8baaba;font-size:11px;line-height:1.7;margin:9px 0}.actions{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0}button{cursor:pointer;font:inherit;border:1px solid #365768;border-radius:3px;background:#113243;color:#b4d9e0;padding:7px 10px}.primary{background:#19606c;border-color:#3b8a92;color:#dcfff8}button:disabled{opacity:.4;cursor:default}.error{color:#f0ad9e}.success{color:#79decb;font-size:11px;line-height:1.7}progress{display:block;width:100%;height:6px;margin:10px 0;accent-color:#55cbbb}.result-title{display:flex;justify-content:space-between;gap:10px;margin-top:18px}.result-title span{color:#8bbbc5;font-size:11px}table{width:100%;border-collapse:collapse;margin-top:10px;font-size:11px}th,td{padding:8px 5px;border-bottom:1px solid #2b4b5c;text-align:right}th:first-child,td:first-child{text-align:left}details{margin:12px 0}summary{cursor:pointer;color:#9dcfd8}pre{font:11px/1.8 Consolas,monospace;overflow-x:auto;background:#061724;padding:10px}@media(max-width:1400px){.registration-panel{top:85px;right:14px}}
</style>
