<template>
  <div v-if="text" class="wm-layer" :style="{ backgroundImage: svgUrl, opacity }"></div>
</template>

<script setup>
// 全站半透明平铺水印：admin 在系统设置配置内容与透明度；打印时一并输出
import { computed } from 'vue'
import { brand, darkMode } from '../store/theme'
import { resolveWatermarkText, watermarkSvgUrl } from '../utils/watermark'

const text = computed(() => resolveWatermarkText(brand.watermark))
const svgUrl = computed(() => watermarkSvgUrl(text.value, darkMode.value))
const opacity = computed(() => Number(brand.watermark?.opacity) || 0.06)
</script>

<style scoped>
.wm-layer {
  position: fixed;
  inset: 0;
  z-index: 99999;
  pointer-events: none;
  background-repeat: repeat;
  -webkit-print-color-adjust: exact;
  print-color-adjust: exact;
}
</style>
