<template>
  <section class="local-assets" role="dialog" aria-label="本地数据管理">
    <header><div><h2>本地数据管理</h2><p>服务器存储 · 自动切片 · 持久化保存</p></div><button aria-label="关闭数据管理" @click="$emit('close')">×</button></header>
    <div class="local-assets-body">
      <div class="upload-area">
        <label>源坐标单位<select :value="unit" :disabled="uploading" @change="$emit('update:unit', $event.target.value)"><option value="m">米（m）</option><option value="cm">厘米（cm）</option><option value="mm">毫米（mm）</option></select></label>
        <button class="primary" :disabled="uploading" @click="$emit('choose-file')">{{ uploading ? '上传或处理进行中…' : '选择文件并上传' }}</button>
        <p>支持 OBJ、PLY 网格与 GLB 模型；PLY 自动识别网格或点云。点云 PCD / LAS / LAZ / XYZ / TXT / CSV 自动切片，也支持 DEM GeoTIFF 和完整 3D Tiles ZIP。上传上限：{{ uploadLimitText }}；OBJ/PLY 网格转换最多 512 MiB。</p>
        <p>点云与 OBJ/PLY 网格按源坐标对齐，Z 向为竖直方向。单文件 OBJ 加载几何和顶点色，外置 MTL/贴图请先打包为 GLB；GLB 居中展示，ZIP 保持原始坐标与比例。</p>
        <p>自动切片点数上限：{{ tilingLimitText }}。精细瓦片保留全部有效点，远景使用抽样层。</p>
      </div>
      <div v-for="job in jobs" :key="job.id" class="job-row"><div><strong>{{ job.name }}</strong><span>{{ statusText(job.status) }} {{ job.percent }}%</span></div><progress :value="job.percent" max="100"></progress><p v-if="job.error" class="asset-error">{{ job.error }}</p></div>
      <div class="list-heading"><strong>数据目录 <span>{{ assets.length }}</span></strong><button :disabled="loading" @click="$emit('refresh')">{{ loading ? '读取中…' : '刷新列表' }}</button></div>
      <p v-if="error" class="asset-error" role="alert">{{ error }}</p>
      <article v-for="asset in assets" :key="asset.id" class="local-asset-row">
        <div class="asset-title"><span class="asset-format">{{ asset.source_extension.slice(1).toUpperCase() }}</span><div><strong>{{ asset.name }}</strong><small>{{ asset.source_name }}</small></div><span class="asset-status" :class="asset.status.toLowerCase()">{{ statusText(asset.status) }}</span></div>
        <p class="asset-meta">{{ bytes(asset.size_bytes) }} · {{ asset.coordinate_unit }}<template v-if="asset.analysis"> · {{ asset.analysis.valid_point_count.toLocaleString('zh-CN') }} 点</template><template v-if="asset.mesh_info"> · 网格 · {{ asset.mesh_info.vertex_count.toLocaleString('zh-CN') }} 顶点 / {{ asset.mesh_info.triangle_count.toLocaleString('zh-CN') }} 三角面</template> · {{ date(asset.created_at) }}</p>
        <p v-if="asset.mesh_info?.material_omitted" class="asset-meta">该 OBJ 已加载几何；外置材质与贴图需先打包为 GLB 才能显示。</p>
        <p v-if="asset.error" class="asset-error">{{ asset.error }}</p>
        <div class="asset-actions"><button :disabled="asset.status !== 'COMPLETE'" @click="$emit('load', asset)">加载展示</button><a :href="asset.source_url" download>下载源文件</a><button class="remove-button" :disabled="['UPLOADING','QUEUED','PROCESSING'].includes(asset.status)" @click="$emit('remove', asset)">移出目录</button></div>
      </article>
      <p v-if="!assets.length && !loading" class="empty-assets">本地目录暂无数据。上传点云后会自动生成瓦片，刷新页面或重启服务后仍可加载。</p>
      <p class="storage-note">「移出目录」保留服务器上的原始文件与瓦片，避免误删。</p>
    </div>
  </section>
</template>
<script setup>
import { onMounted } from 'vue'
import { uploadLimitText, tilingLimitText, loadUploadLimits } from '../services/uploadLimits.js'
onMounted(() => { loadUploadLimits().catch(() => {}) })
defineProps({ assets: {type:Array,default:()=>[]}, jobs:{type:Array,default:()=>[]}, loading:Boolean, uploading:Boolean, error:String, unit:String })
defineEmits(['close','refresh','choose-file','load','remove','update:unit'])
const bytes = n => `${(n / 1024 ** 2).toFixed(2)} MiB`
const date = text => new Date(text).toLocaleString('zh-CN',{hour12:false})
const statusText = value => ({UPLOADING:'上传中',QUEUED:'排队中',PROCESSING:'处理中',COMPLETE:'已就绪',ERROR:'失败',uploading:'上传中',creating:'接收中',processing:'切片中',completed:'已完成',error:'失败'})[value] || value
</script>
<style scoped>
.local-assets { position:fixed; top:95px; right:24px; width:min(540px, calc(100vw - 48px)); max-height:calc(100vh - 150px); display:flex; flex-direction:column; z-index:320; color:#c9dfe9; background:#0a2031fa; border:1px solid #345a6a; border-radius:5px; box-shadow:0 18px 60px #0008; font-size:12px; }
header { padding:16px 20px; display:flex; align-items:center; justify-content:space-between; background:#102d3e; border-bottom:1px solid #2a495b; }h2 { margin:0; font-size:16px; font-weight:500; }header p { margin:6px 0 0; font-size:11px; color:#789aaa; }header > button { background:none; border:0; color:#9db8c7; font-size:25px; cursor:pointer; }
.local-assets-body { padding:16px 20px; overflow-y:auto; }.upload-area { background:#102d3b80; border:1px solid #2b4b5c; padding:12px; display:flex; align-items:center; flex-wrap:wrap; gap:10px; }.upload-area label { display:flex; align-items:center; gap:10px; color:#9db7c7; }.upload-area select { background:#102c40; color:#cee4ed; border:1px solid #365768; padding:6px; border-radius:3px; }.upload-area p { width:100%; color:#7595a6; font-size:11px; line-height:1.7; margin:0; }button { font:inherit; cursor:pointer; }.primary { margin-left:auto; background:#19606c; color:#c9f4ee; padding:7px 10px; border:1px solid #3b8a92; border-radius:3px; }button:disabled { opacity:.4; cursor:default; }
.job-row { margin-top:12px; padding:10px; background:#133243; }.job-row > div { display:flex; justify-content:space-between; gap:12px; }.job-row strong { font-weight:400; overflow-wrap:anywhere; }.job-row span { white-space:nowrap; color:#72cecb; }progress { width:100%; height:5px; accent-color:#4ccbbc; margin-top:10px; }
.list-heading { display:flex; justify-content:space-between; align-items:center; margin:20px 0 12px; }.list-heading strong { font-size:13px; font-weight:500; }.list-heading span { color:#638899; margin-left:8px; }.list-heading button { border:0; background:none; color:#7cb7c4; }
.local-asset-row { border:1px solid #284654; padding:12px; margin-bottom:10px; background:#0c2332; }.asset-title { display:flex; align-items:center; gap:10px; }.asset-format { border:1px solid #365a62; color:#69bfbf; padding:6px; font:10px Consolas,monospace; }.asset-title > div { flex:1; min-width:0; }.asset-title strong { display:block; font-size:13px; overflow-wrap:anywhere; font-weight:500; }.asset-title small { display:block; color:#668b9e; font-size:10px; margin-top:5px; overflow-wrap:anywhere; }.asset-status { font-size:10px; color:#b9b38b; white-space:nowrap; }.asset-status.complete { color:#65c5b6; }.asset-status.error { color:#dc9d87; }.asset-meta { color:#6f94a8; font-size:10px; line-height:1.6; margin:12px 0; }.asset-actions { display:flex; align-items:center; gap:12px; }.asset-actions button,.asset-actions a { text-decoration:none; background:#113243; border:1px solid #2c5263; color:#9bced4; font-size:11px; padding:6px 10px; border-radius:3px; }.asset-actions .remove-button { margin-left:auto; background:none; color:#b18e84; border-color:#5a4544; }.asset-error { color:#ddaa91; font-size:11px; line-height:1.6; margin:8px 0; }.empty-assets { padding:26px 12px; text-align:center; color:#7395a7; line-height:1.9; }.storage-note { font-size:10px; color:#627e91; line-height:1.7; }
</style>
