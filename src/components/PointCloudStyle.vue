<template>
  <div class="cloud-style" aria-label="点云显示设置">
    <label :for="`point-size-${layer.id}`">点大小 <span>{{ layer.pointSize }} px</span></label>
    <div class="size-row">
      <input :id="`point-size-${layer.id}`" type="range" min="1" max="20" step="0.5" :value="layer.pointSize" @input="updateSize($event.target.value)" />
      <input aria-label="点大小（像素）" type="number" min="1" max="20" step="0.5" :value="layer.pointSize" @change="updateSize($event.target.value)" />
    </div>
    <label :for="`point-color-mode-${layer.id}`">着色方式</label>
    <select :id="`point-color-mode-${layer.id}`" :value="layer.colorMode" @change="update({ colorMode: $event.target.value })">
      <option value="original">默认颜色</option><option value="solid">统一颜色</option><option value="elevation">按高程着色</option>
    </select>
    <div v-if="layer.colorMode === 'solid'" class="color-row">
      <label :for="`point-color-${layer.id}`">点云颜色</label>
      <input :id="`point-color-${layer.id}`" type="color" :value="layer.pointColor" @input="update({ pointColor: $event.target.value })" />
      <span>{{ layer.pointColor }}</span>
    </div>
    <div v-if="layer.colorMode === 'elevation'" class="elevation-scale">
      <span>{{ layer.elevationLabel }}</span><i :style="{ background: ELEVATION_GRADIENT }"></i>
      <div><span>{{ format(layer.elevationRange?.min) }} · 低</span><span>高 · {{ format(layer.elevationRange?.max) }}</span></div>
    </div>
    <template v-if="layer.canEditRendering">
      <label class="render-option"><input type="checkbox" :checked="layer.fullDetail" @change="update({ fullDetail: $event.target.checked })" />完整细节</label>
      <p>{{ layer.fullDetail ? '加载当前视野的完整点集，避免相邻瓦片疏密跳变；占用更多显存。' : '按距离加载不同精度，适合大数据；局部疏密可能随缩放变化。' }}</p>
      <label class="render-option"><input type="checkbox" :checked="layer.depthEnhancement" @change="update({ depthEnhancement: $event.target.checked })" />深度增强</label>
      <p>增强前后遮挡与表面起伏，减少高程颜色连成平面的观感。</p>
    </template>
    <p>仅影响当前图层显示，调整后立即生效。</p>
  </div>
</template>

<script setup>
import { ELEVATION_GRADIENT } from '../utils/pointCloudAppearance.js'
const props = defineProps({ layer: { type: Object, required: true } })
const emit = defineEmits(['size', 'appearance'])
function updateSize(value) {
  if (value === '' || !Number.isFinite(Number(value))) return
  emit('size', { id: props.layer.id, pointSize: Number(value) })
}
function update(value) { emit('appearance', { id: props.layer.id, ...value }) }
const format = value => Number.isFinite(value) ? value.toLocaleString('zh-CN', { maximumFractionDigits: 2 }) : '—'
</script>

<style scoped>
.cloud-style { display: flex; flex-direction: column; gap: 8px; padding-top: 10px; border-top: 1px solid #2b4659; color: #a0bbc9; font-size: 12px; }
label { display: flex; justify-content: space-between; align-items: center; }
.size-row { display: grid; grid-template-columns: minmax(0, 1fr) 64px; gap: 10px; align-items: center; }
input[type="range"] { width: 100%; accent-color: #55d2c7; }
input[type="number"], select { min-width: 0; width: 100%; box-sizing: border-box; border: 1px solid #345968; border-radius: 3px; padding: 6px; background: #102a3b; color: #d9eaf2; font: inherit; }
.color-row { display: flex; gap: 10px; align-items: center; }
input[type="color"] { width: 38px; height: 29px; padding: 2px; background: #102a3b; border: 1px solid #345968; cursor: pointer; }
.color-row span { font-family: monospace; }
.render-option { justify-content: flex-start; gap: 7px; }
.render-option input { accent-color: #55d2c7; }
.elevation-scale { display: flex; flex-direction: column; gap: 6px; font-size: 11px; }
.elevation-scale i { height: 7px; border-radius: 3px; }
.elevation-scale div { display: flex; justify-content: space-between; }
p { margin: 0; color: #7295a7; font-size: 11px; }
</style>
