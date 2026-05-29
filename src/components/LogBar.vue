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

const reversedLogs = computed(() => [...props.logs].reverse())

const latestLog = computed(() => {
  if (props.logs.length === 0) return '就绪'
  const last = props.logs[props.logs.length - 1]
  return last.msg
})
</script>

<style scoped>
.log-bar {
  position: fixed;
  bottom: 0;
  left: 0;
  right: 0;
  z-index: 1000;
  background: rgba(20, 20, 28, 0.92);
  backdrop-filter: blur(10px);
  border-top: 1px solid rgba(255, 255, 255, 0.08);
  font-size: 12px;
  color: #ccc;
  cursor: pointer;
  transition: height 0.2s;
  max-height: 35vh;
  display: flex;
  flex-direction: column;
}

.log-bar.expanded {
  height: auto;
}

.log-bar-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 16px;
  min-height: 32px;
  user-select: none;
}

.log-bar-icon {
  font-size: 11px;
}

.log-bar-status {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: #aaa;
  font-size: 12px;
}

.log-bar-count {
  background: rgba(255, 255, 255, 0.08);
  padding: 0 6px;
  border-radius: 4px;
  font-size: 10px;
  color: #888;
}

.log-bar-arrow {
  font-size: 10px;
  color: #666;
}

.log-bar-body {
  overflow-y: auto;
  padding: 0 16px 8px;
  display: flex;
  flex-direction: column;
  gap: 2px;
  max-height: calc(35vh - 32px);
}

.log-item {
  display: flex;
  gap: 8px;
  padding: 3px 6px;
  border-radius: 4px;
  font-family: 'Consolas', 'Courier New', monospace;
  font-size: 11px;
  line-height: 1.5;
}

.log-item.info { color: #aaa; background: rgba(255,255,255,0.02); }
.log-item.success { color: #4caf50; background: rgba(76,175,80,0.08); }
.log-item.warn { color: #ff9800; background: rgba(255,152,0,0.08); }
.log-item.error { color: #f44336; background: rgba(244,67,54,0.08); }

.log-time {
  color: #555;
  flex-shrink: 0;
}

.log-msg {
  word-break: break-all;
}

.log-empty {
  padding: 8px;
  text-align: center;
  color: #555;
  font-size: 11px;
}

::-webkit-scrollbar { width: 4px; }
::-webkit-scrollbar-track { background: transparent; }
::-webkit-scrollbar-thumb { background: rgba(255,255,255,0.1); border-radius: 2px; }
</style>
