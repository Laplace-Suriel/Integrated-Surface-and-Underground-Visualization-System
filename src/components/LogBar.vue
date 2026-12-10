<template>
  <div class="log-bar" :class="{ expanded }" @click="toggle">
    <div class="log-bar-header">
      <span class="log-bar-icon">📋</span>
      <span class="log-bar-status">{{ latestLog }}</span>
      <span class="log-bar-count">{{ logs.length }}</span>
      <span class="log-bar-arrow">{{ expanded ? '▼' : '▲' }}</span>
    </div>
    <div class="log-bar-body" v-show="expanded">
      <div
        v-for="(log, i) in reversedLogs"
        :key="i"
        class="log-item"
        :class="log.type"
      >
        <span class="log-time">{{ log.time }}</span>
        <span class="log-msg">{{ log.msg }}</span>
      </div>
      <div v-if="logs.length === 0" class="log-empty">暂无日志</div>
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'

const props = defineProps({
  logs: { type: Array, default: () => [] }
})

const expanded = ref(false)

function toggle() {
  expanded.value = !expanded.value
}
defineExpose({ toggle })

const reversedLogs = computed(() => [...props.logs].reverse())

const latestLog = computed(() => {
  if (props.logs.length === 0) return '就绪'
  const last = props.logs[props.logs.length - 1]
  return last.msg
})
</script>

<style scoped>
/* ── LogBar ── */
.log-bar {
  position: fixed;
  bottom: 0;
  left: 0;
  right: 0;
  z-index: 1000;
  background: rgba(7, 26, 58, 0.78);
  backdrop-filter: blur(16px) saturate(1.2);
  -webkit-backdrop-filter: blur(16px) saturate(1.2);
  border-top: 1px solid rgba(0, 229, 255, 0.28);
  font-family: 'Inter', sans-serif;
  font-size: 12px;
  color: #B7E3F2;
  cursor: pointer;
  transition: all 0.25s ease;
  max-height: 35vh;
  display: flex;
  flex-direction: column;
}

.log-bar:hover {
  background: rgba(7, 26, 58, 0.86);
}

.log-bar.expanded {
  max-height: 35vh;
}

.log-bar-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 7px 16px;
  min-height: 32px;
  user-select: none;
  border-bottom: 1px solid transparent;
  transition: border-color 0.25s;
}

.log-bar.expanded .log-bar-header {
  border-bottom-color: rgba(0, 229, 255, 0.12);
}

.log-bar-icon {
  font-size: 11px;
  opacity: 0.5;
}

.log-bar-status {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: #B7E3F2;
  font-size: 12px;
  font-weight: 400;
}

.log-bar-count {
  font-family: 'JetBrains Mono', monospace;
  font-size: 10px;
  background: rgba(0, 229, 255, 0.1);
  padding: 1px 6px;
  border-radius: 4px;
  color: #6E9FC4;
  min-width: 18px;
  text-align: center;
}

.log-bar-arrow {
  font-family: 'JetBrains Mono', monospace;
  font-size: 10px;
  color: #6E9FC4;
  transition: transform 0.2s ease;
}

.log-bar.expanded .log-bar-arrow {
  transform: rotate(180deg);
}

.log-bar-body {
  overflow-y: auto;
  padding: 4px 16px 8px;
  display: flex;
  flex-direction: column;
  gap: 1px;
  max-height: calc(35vh - 33px);
}

.log-item {
  display: flex;
  gap: 10px;
  padding: 4px 8px;
  border-radius: 4px;
  font-family: 'JetBrains Mono', monospace;
  font-size: 11px;
  line-height: 1.5;
  transition: background 0.12s;
}

.log-item:hover {
  background: rgba(0, 229, 255, 0.05);
}

.log-item.info { color: #B7E3F2; }
.log-item.success { color: #00E5FF; background: rgba(0, 229, 255, 0.06); }
.log-item.warn { color: #F9735C; background: rgba(249, 115, 92, 0.06); }
.log-item.error { color: #EF4444; background: rgba(239, 68, 68, 0.06); }

.log-time {
  color: #6E9FC4;
  flex-shrink: 0;
  font-family: 'JetBrains Mono', monospace;
}

.log-msg {
  word-break: break-all;
}

.log-empty {
  padding: 10px;
  text-align: center;
  color: #6E9FC4;
  font-family: 'Inter', sans-serif;
  font-size: 12px;
}

/* ── Scrollbar ── */
::-webkit-scrollbar { width: 4px; }
::-webkit-scrollbar-track { background: transparent; }
::-webkit-scrollbar-thumb { background: rgba(0, 229, 255, 0.2); border-radius: 2px; }
::-webkit-scrollbar-thumb:hover { background: rgba(0, 229, 255, 0.35); }
</style>
