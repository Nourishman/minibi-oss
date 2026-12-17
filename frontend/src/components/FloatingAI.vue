<template>
  <div v-if="visible">
    <transition name="afp-fade">
      <div v-show="panelOpen" class="ai-float-panel" :style="panelStyle">
        <div class="afp-head">
          <span class="afp-title"><AppIcon name="robot" :size="16" />AI 助手</span>
          <el-tag v-if="mock" size="small" type="warning">模拟模式</el-tag>
          <span class="afp-space"></span>
          <el-button link @click="panelOpen = false"><AppIcon name="close" :size="15" /></el-button>
        </div>
        <AIChat compact />
      </div>
    </transition>
    <div
      class="ai-orb"
      :class="{ dragging }"
      :style="{ left: orbX + 'px', top: orbY + 'px' }"
      :title="panelOpen ? '关闭对话' : '点击打开 AI 助手（可自由拖动）'"
      @pointerdown="onDown"
      @pointermove="onMove"
      @pointerup="onUp"
      @pointercancel="onUp"
    >
      <span class="orb-icon"><AppIcon name="robot" :size="26" /></span>
      <span v-if="panelOpen" class="orb-close"><AppIcon name="close" :size="13" /></span>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import api from '../api'
import AIChat from './AIChat.vue'
import AppIcon from './AppIcon.vue'

const ORB_SIZE = 56
const PANEL_W = 420
const PANEL_H = 600

const route = useRoute()
const visible = computed(() => !route.path.startsWith('/assistant'))

const panelOpen = ref(false)
const dragging = ref(false)
const orbX = ref(Math.max(12, window.innerWidth - ORB_SIZE - 20))
const orbY = ref(Math.round(window.innerHeight / 2 - ORB_SIZE / 2))
const mock = ref(true)
let startX = 0
let startY = 0
let startLeft = 0
let startTop = 0
let moved = false

const clampX = (v) => Math.max(8, Math.min(v, window.innerWidth - ORB_SIZE - 8))
const clampY = (v) => Math.max(10, Math.min(v, window.innerHeight - ORB_SIZE - 10))

// 面板出现在悬浮球空间更充裕的一侧
const panelStyle = computed(() => {
  const w = Math.min(PANEL_W, window.innerWidth - 40)
  const h = Math.min(PANEL_H, window.innerHeight - 32)
  let left = orbX.value + ORB_SIZE + 12
  if (left + w > window.innerWidth - 12) left = Math.max(12, orbX.value - w - 12)
  const top = Math.max(10, Math.min(orbY.value - 30, window.innerHeight - h - 16))
  return { left: left + 'px', top: top + 'px', width: w + 'px', height: h + 'px' }
})

function onDown(e) {
  dragging.value = true
  moved = false
  startX = e.clientX
  startY = e.clientY
  startLeft = orbX.value
  startTop = orbY.value
  try {
    e.currentTarget.setPointerCapture(e.pointerId)
  } catch {
    /* 部分环境不支持指针捕获，拖动仍可用 */
  }
}

function onMove(e) {
  if (!dragging.value) return
  const dx = e.clientX - startX
  const dy = e.clientY - startY
  if (Math.abs(dx) > 4 || Math.abs(dy) > 4) moved = true
  orbX.value = clampX(startLeft + dx)
  orbY.value = clampY(startTop + dy)
}

function onUp() {
  if (!dragging.value) return
  dragging.value = false
  localStorage.setItem('minibi-orb-pos', JSON.stringify({ x: Math.round(orbX.value), y: Math.round(orbY.value) }))
  if (!moved) panelOpen.value = !panelOpen.value
}

function onKeydown(e) {
  if (e.key === 'Escape') panelOpen.value = false
}

function onResize() {
  orbX.value = clampX(orbX.value)
  orbY.value = clampY(orbY.value)
}

onMounted(() => {
  const saved = localStorage.getItem('minibi-orb-pos')
  if (saved) {
    try {
      const p = JSON.parse(saved)
      if (typeof p.x === 'number') orbX.value = clampX(p.x)
      if (typeof p.y === 'number') orbY.value = clampY(p.y)
    } catch {
      /* 忽略损坏数据 */
    }
  } else {
    const oldY = Number(localStorage.getItem('minibi-orb-y'))
    if (!isNaN(oldY) && oldY > 0) orbY.value = clampY(oldY)
  }
  window.addEventListener('keydown', onKeydown)
  window.addEventListener('resize', onResize)
  api
    .get('/llm/settings')
    .then((s) => (mock.value = s.mock_mode))
    .catch(() => (mock.value = true))
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeydown)
  window.removeEventListener('resize', onResize)
})

watch(panelOpen, (open) => {
  if (open) {
    orbX.value = clampX(orbX.value)
    orbY.value = clampY(orbY.value)
  }
})
</script>

<style scoped>
.ai-orb {
  position: fixed;
  width: 56px;
  height: 56px;
  border-radius: 50%;
  background: linear-gradient(135deg, var(--iris-400), var(--iris-600));
  box-shadow:
    var(--mb-shadow-primary),
    inset 0 2px 4px rgba(255, 255, 255, 0.28),
    inset 0 -6px 12px rgba(0, 0, 0, 0.14);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: grab;
  z-index: 2400;
  user-select: none;
  touch-action: none;
  transition: transform var(--mb-dur-fast) var(--mb-ease-spring), box-shadow var(--mb-dur) var(--mb-ease);
}
.ai-orb::after {
  content: '';
  position: absolute;
  inset: -2px;
  border-radius: 50%;
  border: 2px solid var(--iris-400);
  opacity: 0;
  animation: ai-orb-pulse 2.6s var(--mb-ease) infinite;
  pointer-events: none;
}
.ai-orb:hover { transform: scale(1.08); }
.ai-orb.dragging { cursor: grabbing; transition: none; transform: scale(1.05); }
.ai-orb.dragging::after { animation-play-state: paused; opacity: 0; }
.orb-icon { display: flex; color: #fff; pointer-events: none; filter: drop-shadow(0 1px 2px rgba(0, 0, 0, 0.25)); }
.orb-close { display: flex; color: var(--el-color-white, #fff); position: absolute; pointer-events: none; }

.ai-float-panel {
  position: fixed;
  z-index: 2399;
  background: var(--mb-surface);
  border: 1px solid var(--mb-border);
  border-radius: var(--mb-r-lg);
  box-shadow: var(--mb-shadow-lg);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}
.afp-head {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  border-bottom: 1px solid var(--mb-border);
  background: var(--mb-surface-2);
  flex: none;
}
.afp-title { display: inline-flex; align-items: center; gap: 6px; font-weight: 600; font-size: var(--mb-fs-body); color: var(--mb-text); letter-spacing: 0.01em; }
.afp-space { flex: 1; }
.afp-chat { flex: 1; min-height: 0; padding: 8px 10px; }

.afp-fade-enter-active, .afp-fade-leave-active {
  transition: opacity var(--mb-dur) var(--mb-ease), transform var(--mb-dur) var(--mb-ease);
  transform-origin: right bottom;
}
.afp-fade-enter-from, .afp-fade-leave-to { opacity: 0; transform: scale(0.9) translateY(10px); }

@keyframes ai-orb-pulse {
  0% { transform: scale(1); opacity: 0.5; }
  70%, 100% { transform: scale(1.6); opacity: 0; }
}
</style>
