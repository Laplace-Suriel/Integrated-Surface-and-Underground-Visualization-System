<template>
  <section class="local-assets" role="dialog" :aria-label="mode === 'upload' ? '上传数据' : '本地数据'">
    <header><div><h2>{{ mode === 'upload' ? '上传数据' : '本地数据' }}</h2><p>{{ mode === 'upload' ? '选择文件 · 保存到本地 · 自动加载' : '浏览已保存的数据 · 按分类加载展示' }}</p></div><button aria-label="关闭数据管理" @click="$emit('close')">×</button></header>
    <div class="local-assets-body">
      <template v-if="mode === 'upload'">
      <div class="upload-area">
        <label>源坐标单位<select :value="unit" :disabled="uploading" @change="$emit('update:unit', $event.target.value)"><option value="m">米（m）</option><option value="cm">厘米（cm）</option><option value="mm">毫米（mm）</option></select></label>
        <div class="import-actions"><button class="primary" :disabled="uploading" @click="$emit('choose-file')">{{ uploading ? '上传处理中…' : '选择文件并上传加载' }}</button></div>
        <p>选择文件后按后缀自动判断点云、模型或 DEM；PLY 根据是否含三角面识别。处理完成后自动加载到场景，并保存到本地数据目录。</p>
        <p>支持 OBJ、PLY 网格与 GLB 模型；PLY 自动识别网格或点云。点云 PCD / LAS / LAZ / XYZ / TXT / CSV 自动切片，也支持 DEM GeoTIFF 和完整 3D Tiles ZIP。上传上限：{{ uploadLimitText }}；OBJ/PLY 网格转换最多 512 MiB。</p>
        <p>点云与 OBJ/PLY 网格按源坐标对齐，Z 向为竖直方向。单文件 OBJ 加载几何和顶点色，外置 MTL/贴图请先打包为 GLB；GLB 居中展示，ZIP 保持原始坐标与比例。</p>
        <p>自动切片点数上限：{{ tilingLimitText }}。精细瓦片保留全部有效点，远景使用抽样层。</p>
      </div>
      <div v-for="job in jobs" :key="job.id" class="job-row"><div><strong>{{ job.name }}</strong><span>{{ statusText(job.status) }} {{ job.percent }}%</span></div><progress :value="job.percent" max="100"></progress><p v-if="job.error" class="asset-error">{{ job.error }}</p></div>
      <p v-if="error" class="asset-error" role="alert">{{ error }}</p>
      </template>
      <template v-else>
      <div class="list-heading"><strong>数据目录 <span>{{ assets.length }}</span></strong><button :disabled="loading" @click="$emit('refresh')">{{ loading ? '读取中…' : '刷新列表' }}</button></div>
      <nav class="asset-categories" aria-label="数据分类">
        <button type="button" :class="{ active: selectedCategory === 'all' }" :aria-pressed="selectedCategory === 'all'" @click="selectedCategory = 'all'">全部 <span>{{ assets.length }}</span></button>
        <button v-for="group in assetGroups" :key="group.kind" type="button" :class="{ active: selectedCategory === group.kind }" :aria-pressed="selectedCategory === group.kind" @click="selectedCategory = group.kind">{{ group.label }} <span>{{ group.assets.length }}</span></button>
      </nav>
      <p v-if="error" class="asset-error" role="alert">{{ error }}</p>
      <section v-for="group in visibleGroups" :key="group.kind" class="asset-group" :aria-label="`${group.label}数据`">
        <h3>{{ group.label }} <span>{{ group.assets.length }} 项</span></h3>
        <article v-for="asset in group.assets" :key="asset.id" class="local-asset-row">
        <div class="asset-title"><span class="asset-format">{{ asset.source_extension.slice(1).toUpperCase() }}</span><div><strong>{{ asset.name }}</strong><small>{{ asset.source_name }}</small></div><span class="asset-status" :class="asset.status.toLowerCase()">{{ statusText(asset.status) }}</span></div>
        <p class="asset-meta">{{ bytes(asset.size_bytes) }} · {{ asset.coordinate_unit }}<template v-if="asset.analysis"> · {{ asset.analysis.valid_point_count.toLocaleString('zh-CN') }} 点</template><template v-if="asset.mesh_info"> · 网格 · {{ asset.mesh_info.vertex_count.toLocaleString('zh-CN') }} 顶点 / {{ asset.mesh_info.triangle_count.toLocaleString('zh-CN') }} 三角面</template> · {{ date(asset.created_at) }}</p>
        <p v-if="asset.mesh_info?.material_omitted" class="asset-meta">该 OBJ 已加载几何；外置材质与贴图需先打包为 GLB 才能显示。</p>
        <p v-if="asset.error" class="asset-error">{{ asset.error }}</p>
        <div v-if="asset.kind === 'point_cloud' && asset.status === 'COMPLETE'" class="asset-location">
          <p>{{ asset.georeference?.status === 'located' ? `已定位 · ${asset.georeference.crs_name} · ${asset.georeference.longitude.toFixed(6)}°, ${asset.georeference.latitude.toFixed(6)}°` : '未定位：缺少源坐标系，仅在局部视图展示。' }}</p>
          <p v-if="asset.georeference?.note" class="location-note">{{ asset.georeference.note }}</p>
          <label>源坐标系<input v-model="sourceCrs[asset.id]" :placeholder="asset.source_crs || asset.georeference?.source_crs || 'EPSG:编号'" :aria-label="`${asset.name} 源坐标系`" /><button @click="saveLocation(asset)">应用定位</button></label>
          <small>填写文件真实 EPSG，X 为东、Y 为北；留空恢复文件定义。源 Z 暂按椭球高处理。</small>
        </div>
        <div class="asset-actions"><button :disabled="asset.status !== 'COMPLETE'" @click="$emit('load', asset)">加载展示</button><a :href="asset.source_url" download>下载源文件</a><button class="remove-button" :disabled="['UPLOADING','QUEUED','PROCESSING'].includes(asset.status)" @click="$emit('remove', asset)">移出目录</button></div>
        </article>
      </section>
      <p v-if="assets.length && !visibleGroups.length && !loading" class="empty-assets">暂无{{ selectedCategoryLabel }}数据，可通过工具栏「上传数据」添加。</p>
      <p v-if="!assets.length && !loading" class="empty-assets">本地目录暂无数据。请通过工具栏「上传数据」添加文件，保存后可在此直接加载。</p>
      <p class="storage-note">「移出目录」保留服务器上的原始文件与瓦片，避免误删。</p>
      </template>
    </div>
  </section>
</template>
<script setup>
import { computed, onMounted, ref } from 'vue'
import { uploadLimitText, tilingLimitText, loadUploadLimits } from '../services/uploadLimits.js'
import { ASSET_CATEGORIES } from '../utils/assetCategories.js'
onMounted(() => { loadUploadLimits().catch(() => {}) })
const props = defineProps({ mode: { type: String, default: 'browse' }, assets: {type:Array,default:()=>[]}, jobs:{type:Array,default:()=>[]}, loading:Boolean, uploading:Boolean, error:String, unit:String })
const selectedCategory = ref('all')
const categories = ASSET_CATEGORIES
const assetGroups = computed(() => {
  const groups = categories.map(category => ({ ...category, assets: props.assets.filter(asset => asset.kind === category.kind) }))
  const other = props.assets.filter(asset => !categories.some(category => category.kind === asset.kind))
  if (other.length) groups.push({ kind: 'other', label: '其他', assets: other })
  return groups
})
const visibleGroups = computed(() => assetGroups.value.filter(group => group.assets.length && (selectedCategory.value === 'all' || selectedCategory.value === group.kind)))
const selectedCategoryLabel = computed(() => assetGroups.value.find(group => group.kind === selectedCategory.value)?.label || '')
const emit = defineEmits(['close','refresh','choose-file','load','remove','location','update:unit'])
const sourceCrs = ref({})
function saveLocation(asset) {
  emit('location', { asset, sourceCrs: sourceCrs.value[asset.id] ?? asset.source_crs ?? '' })
}
const bytes = n => `${(n / 1024 ** 2).toFixed(2)} MiB`
const date = text => new Date(text).toLocaleString('zh-CN',{hour12:false})
const statusText = value => ({UPLOADING:'上传中',QUEUED:'排队中',PROCESSING:'处理中',COMPLETE:'已就绪',ERROR:'失败',uploading:'上传中',creating:'接收中',processing:'切片中',completed:'已完成',error:'失败'})[value] || value
</script>
<style scoped>
.local-assets { position:fixed; top:95px; right:24px; width:min(540px, calc(100vw - 48px)); max-height:calc(100vh - 245px); display:flex; flex-direction:column; z-index:320; color:#c9dfe9; background:#0a2031fa; border:1px solid #345a6a; border-radius:5px; box-shadow:0 18px 60px #0008; font-size:12px; }
header { padding:16px 20px; display:flex; align-items:center; justify-content:space-between; background:#102d3e; border-bottom:1px solid #2a495b; }h2 { margin:0; font-size:16px; font-weight:500; }header p { margin:6px 0 0; font-size:11px; color:#789aaa; }header > button { background:none; border:0; color:#9db8c7; font-size:25px; cursor:pointer; }
.local-assets-body { padding:16px 20px; overflow-y:auto; }.upload-area { background:#102d3b80; border:1px solid #2b4b5c; padding:12px; display:flex; align-items:center; flex-wrap:wrap; gap:10px; }.upload-area label { display:flex; align-items:center; gap:10px; color:#9db7c7; }.upload-area select { background:#102c40; color:#cee4ed; border:1px solid #365768; padding:6px; border-radius:3px; }.upload-area p { width:100%; color:#7595a6; font-size:11px; line-height:1.7; margin:0; }button { font:inherit; cursor:pointer; }.primary { margin-left:auto; background:#19606c; color:#c9f4ee; padding:7px 10px; border:1px solid #3b8a92; border-radius:3px; }button:disabled { opacity:.4; cursor:default; }
.job-row { margin-top:12px; padding:10px; background:#133243; }.job-row > div { display:flex; justify-content:space-between; gap:12px; }.job-row strong { font-weight:400; overflow-wrap:anywhere; }.job-row span { white-space:nowrap; color:#72cecb; }progress { width:100%; height:5px; accent-color:#4ccbbc; margin-top:10px; }
.list-heading { display:flex; justify-content:space-between; align-items:center; margin:20px 0 12px; }.list-heading strong { font-size:13px; font-weight:500; }.list-heading span { color:#638899; margin-left:8px; }.list-heading button { border:0; background:none; color:#7cb7c4; }
.asset-categories { display:flex; flex-wrap:wrap; gap:7px; margin-bottom:16px; }
.asset-location { margin:10px 0; padding:10px; border:1px solid #2c4b5d; background:#102c3b; }.asset-location p { margin:0 0 8px; color:#99bec9; line-height:1.6; }.asset-location label { display:flex; gap:8px; align-items:center; }.asset-location input { min-width:0; flex:1; padding:6px; color:#d2e8ec; border:1px solid #365768; background:#0a2031; border-radius:3px; }.asset-location button { padding:6px 8px; color:#a7e1d9; border:1px solid #365768; background:#17404c; }.asset-location small { display:block; color:#789aaa; font-size:10px; line-height:1.7; margin-top:7px; }
.import-actions { display:flex; width:100%; gap:8px; }.import-actions .primary { margin-left:0; flex:1; }
.asset-categories button { display:flex; align-items:center; gap:7px; padding:7px 11px; border:1px solid #2c4b5d; border-radius:3px; background:#0e2939; color:#91b4c5; }
.asset-categories button.active { border-color:#4eaaa8; background:#17464f; color:#b9f1e7; }
.asset-categories span { font:11px Consolas,monospace; opacity:.75; }
.asset-group { margin-bottom:18px; }
.asset-group h3 { display:flex; align-items:center; justify-content:space-between; margin:0 0 10px; padding:0 0 8px; border-bottom:1px solid #2b4859; color:#b4d7de; font-size:12px; font-weight:500; }
.asset-group h3 span { font-size:10px; color:#7499ab; font-weight:400; }
.local-asset-row { border:1px solid #284654; padding:12px; margin-bottom:10px; background:#0c2332; }.asset-title { display:flex; align-items:center; gap:10px; }.asset-format { border:1px solid #365a62; color:#69bfbf; padding:6px; font:10px Consolas,monospace; }.asset-title > div { flex:1; min-width:0; }.asset-title strong { display:block; font-size:13px; overflow-wrap:anywhere; font-weight:500; }.asset-title small { display:block; color:#668b9e; font-size:10px; margin-top:5px; overflow-wrap:anywhere; }.asset-status { font-size:10px; color:#b9b38b; white-space:nowrap; }.asset-status.complete { color:#65c5b6; }.asset-status.error { color:#dc9d87; }.asset-meta { color:#6f94a8; font-size:10px; line-height:1.6; margin:12px 0; }.asset-actions { display:flex; align-items:center; gap:12px; }.asset-actions button,.asset-actions a { text-decoration:none; background:#113243; border:1px solid #2c5263; color:#9bced4; font-size:11px; padding:6px 10px; border-radius:3px; }.asset-actions .remove-button { margin-left:auto; background:none; color:#b18e84; border-color:#5a4544; }.asset-error { color:#ddaa91; font-size:11px; line-height:1.6; margin:8px 0; }.empty-assets { padding:26px 12px; text-align:center; color:#7395a7; line-height:1.9; }.storage-note { font-size:10px; color:#627e91; line-height:1.7; }
</style>
