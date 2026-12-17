<template>
  <div ref="el" class="chart-renderer">
    <div v-if="type === 'text'" class="text-comp md-body" v-html="renderedText"></div>
    <el-table
      v-else-if="type === 'table'"
      :data="rows"
      border
      stripe
      size="small"
      height="100%"
    >
      <el-table-column v-for="c in columns" :key="c" :prop="c" :label="colLabel(c)" :formatter="cellFormatter" />
    </el-table>
    <div v-else-if="type === 'kpi'" class="kpi-comp">
      <div class="kpi-value" :style="{ color: kpiColor }">{{ kpiValue }}</div>
      <div class="kpi-label">{{ kpiLabel }}</div>
      <div v-if="style.trendText" class="kpi-trend" :style="{ color: style.trendColor || '#f56c6c' }">
        {{ style.trendText }}
      </div>
    </div>
    <div v-show="type === 'chart'" ref="chartEl" class="chart-box"></div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'
import 'echarts-wordcloud'
import { md } from '../utils/md'
import { fieldMetaOf } from '../utils/fieldMeta'
import { darkMode } from '../store/theme'

const props = defineProps({
  item: { type: Object, required: true }, // 布局项：{type, subtype, data, style}
  data: { type: Object, default: null }, // /api/charts/data 响应
  raw: { type: Boolean, default: false }, // raw 模式：直接按字段名取数（如 NL2SQL 结果集）
})
const emit = defineEmits(['item-click']) // 点击联动：{field, value, sourceKey}，value=null 表示取消

const PALETTES = {
  default: ['#6a63f0', '#14b8a6', '#f5a623', '#ef6a6a', '#3aa5f5', '#4fbf67', '#a06ee8', '#f2834f', '#e87ab8'],
  business: ['#2f5cf6', '#00b2ff', '#00c853', '#ffb300', '#f4511e', '#8e24aa', '#00acc1', '#6d4c41', '#546e7a'],
  fresh: ['#00bfa5', '#7cb342', '#ffca28', '#ff7043', '#42a5f5', '#ab47bc', '#26c6da', '#ef5350', '#9ccc65'],
  dusk: ['#7e57c2', '#5c6bc0', '#26a69a', '#ffa726', '#ef5350', '#ec407a', '#66bb6a', '#8d6e63', '#78909c'],
}

const el = ref(null)
const chartEl = ref(null)
let chart = null
let ro = null

const type = computed(() => props.item.type || 'chart')
const subtype = computed(() => props.item.subtype || 'line')
const style = computed(() => props.item.style || {})
const rows = computed(() => props.data?.rows || [])
const columns = computed(() => props.data?.columns || [])
const aliases = computed(() => props.data?.aliases || null)

function sanitize(s) {
  let out = String(s ?? '').toLowerCase().replace(/\W+/g, '_').replace(/^_+|_+$/g, '')
  if (!out) out = 'f'
  if (/^\d/.test(out)) out = 'f_' + out
  return out
}

function dimKey(d) {
  if (props.raw) return d.field
  const found = aliases.value?.dimensions?.find(
    (a) => a.field === d.field && (a.grain || null) === (d.grain || null),
  )
  return found?.alias || sanitize(d.field) + (d.grain ? '_' + d.grain : '')
}

function measKey(m) {
  if (props.raw) return m.key || m.field
  const found = aliases.value?.measures?.find((a) => a.field === m.field && a.agg === m.agg)
  return found?.alias || m.alias || `${m.agg}_${sanitize(m.field === '*' ? '' : m.field)}`
}

function fmtNumber(v, mode) {
  if (v == null || v === '' || isNaN(v)) return '-'
  const n = Number(v)
  if (mode === 'money') {
    if (Math.abs(n) >= 1e8) return (n / 1e8).toFixed(2) + ' 亿'
    if (Math.abs(n) >= 1e4) return (n / 1e4).toFixed(2) + ' 万'
    return n.toLocaleString('zh-CN', { maximumFractionDigits: 2 })
  }
  if (mode === 'percent') return (n * 100).toFixed(2) + '%'
  return n.toLocaleString('zh-CN', { maximumFractionDigits: 2 })
}

// 输出列名 -> 原始字段名（明细模式别名即字段名，聚合模式按 aliases 反查）
function colField(c) {
  const a = aliases.value?.dimensions?.find((x) => x.alias === c)
  return a?.field || c
}

// 表头优先显示字段语义标注的别名
function colLabel(c) {
  return fieldMetaOf(props.item.datasetId, colField(c))?.alias || c
}

// 单元格按字段语义格式渲染：金额（万/亿）/百分比/两位小数/日期截取
const cellFormatter = (row, col, val) => {
  if (val == null || val === '') return '—' // 空值友好展示
  const m = fieldMetaOf(props.item.datasetId, colField(col.property))
  if (typeof val === 'number') {
    if (m?.format === 'money') return fmtNumber(val, 'money')
    if (m?.format === 'percent') return fmtNumber(val, 'percent')
    if (m?.format === 'num2') return val.toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
    return val.toLocaleString('zh-CN', { maximumFractionDigits: 2 })
  }
  if (m?.role === 'date' && typeof val === 'string') {
    if (m.format === 'month') return val.slice(0, 7)
    if (m.format === 'year') return val.slice(0, 4)
  }
  return val
}

const renderedText = computed(() => {
  try {
    return md(style.value.content || '')
  } catch {
    return ''
  }
})

const kpiValue = computed(() => {
  const meas = props.item.data?.measures || []
  if (!meas.length) return '-'
  const v = rows.value[0]?.[measKey(meas[0])]
  return fmtNumber(v, style.value.valueFormat || 'number') + (style.value.suffix || '')
})
const kpiLabel = computed(() => {
  const meas = props.item.data?.measures || []
  return style.value.label || meas[0]?.alias || meas[0]?.field || ''
})
const kpiColor = computed(() => style.value.color || (darkMode.value ? '#e5eaf3' : '#303133'))

const PLACEHOLDER = {
  graphic: [
    {
      type: 'text',
      left: 'center',
      top: 'middle',
      style: { text: '暂无数据：请配置维度/度量，或调整过滤条件、参数后重试', fill: '#909399', fontSize: 13 },
    },
  ],
}

function baseOption(st) {
  const palette = PALETTES[st.palette] || PALETTES.default
  return {
    color: palette,
    tooltip: { trigger: 'axis' },
    legend: { top: 0, type: 'scroll', show: st.legend !== false },
    grid: { left: 8, right: 18, top: st.legend !== false ? 36 : 14, bottom: 8, containLabel: true },
  }
}

function badgeStyle(color) {
  return { backgroundColor: color, color: '#fff', width: 16, height: 16, borderRadius: 8, align: 'center', fontSize: 11 }
}

function rankOption(st, cfg, palette) {
  const dims = cfg.dimensions || []
  const meas = cfg.measures || []
  if (!dims.length || !meas.length) return { ...baseOption(st), ...PLACEHOLDER }
  const k0 = dimKey(dims[0])
  const kM = measKey(meas[0])
  const list = rows.value
    .map((r) => ({ name: String(r[k0] ?? '-'), value: Number(r[kM]) || 0 }))
    .sort((a, b) => b.value - a.value) // 排行榜固定按数值降序，名次 = 顺序号
  const rich = {
    r0: badgeStyle('#f59e0b'), // 金
    r1: badgeStyle('#909399'), // 银
    r2: badgeStyle('#e67e22'), // 铜
    rn: badgeStyle('#5a6478'),
    n: { color: darkMode.value ? '#cdd6e4' : '#303133', fontSize: 12, align: 'left' },
  }
  const fmt = (v) => (st.valueFormat === 'money' ? `${(v / 10000).toLocaleString('zh-CN', { maximumFractionDigits: 2 })}万` : v.toLocaleString('zh-CN', { maximumFractionDigits: 2 }))
  return {
    color: [st.rankColor || palette[0]],
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'none' },
      formatter: (ps) => `${ps[0].name}：${fmt(ps[0].value)}`,
    },
    grid: { left: 8, right: 72, top: 10, bottom: 10, containLabel: true },
    xAxis: { type: 'value', show: false },
    yAxis: {
      type: 'category',
      inverse: true, // 第一名在最上方
      data: list.map((x) => x.name),
      axisLine: { show: false },
      axisTick: { show: false },
      axisLabel: {
        margin: 14,
        formatter: (v, idx) => `{r${idx < 3 ? idx : 'n'}|${idx + 1}} {n|${v}}`,
        rich,
        overflow: 'truncate',
      },
    },
    series: [
      {
        type: 'bar',
        data: list.map((x) => x.value),
        barWidth: 12,
        itemStyle: { borderRadius: 6 },
        label: {
          show: true,
          position: 'right',
          color: darkMode.value ? '#cdd6e4' : '#303133',
          fontSize: 12,
          formatter: (p) => fmt(p.value),
        },
      },
    ],
  }
}

function pieOption(st, cfg, palette) {
  const dims = cfg.dimensions || []
  const meas = cfg.measures || []
  if (!dims.length || !meas.length) return { ...baseOption(st), ...PLACEHOLDER, tooltip: { trigger: 'item' } }
  const k0 = dimKey(dims[0])
  const kM = measKey(meas[0])
  const isDonut = subtype.value === 'pie' && st.donut
  const isRose = subtype.value === 'rose'
  return {
    ...baseOption(st),
    tooltip: { trigger: 'item', formatter: '{b}: {c} ({d}%)' },
    series: [
      {
        type: 'pie',
        roseType: isRose ? 'radius' : undefined,
        radius: isRose ? '72%' : isDonut ? ['40%', '64%'] : '64%',
        center: ['50%', '55%'],
        data: rows.value.map((r) => ({ name: String(r[k0] ?? '-'), value: Number(r[kM]) || 0 })),
        label: { formatter: '{b}: {d}%', alignTo: 'edge', edgeDistance: 10, bleedMargin: 2, overflow: 'break', width: 84, fontSize: 11, lineOverflow: 'truncate' },
      },
    ],
  }
}

function barLineOption(st, cfg) {
  const dims = cfg.dimensions || []
  const meas = cfg.measures || []
  if (!dims.length || !meas.length) return { ...baseOption(st), ...PLACEHOLDER }
  const isBarLike = ['bar', 'stackbar', 'hbar'].includes(subtype.value)
  const seriesType = isBarLike ? 'bar' : 'line'
  const forceStack = subtype.value === 'stackbar' || st.stack
  const forceHorizontal = subtype.value === 'hbar' || st.horizontal
  const smooth = !isBarLike && st.smooth !== false
  const areaStyle = subtype.value === 'area' ? { opacity: 0.25 } : undefined

  const k0 = dimKey(dims[0])
  let xAxisData
  let series
  if (dims.length >= 2) {
    const k1 = dimKey(dims[1])
    const xKeys = [...new Set(rows.value.map((r) => String(r[k0] ?? '-')))]
    const sKeys = [...new Set(rows.value.map((r) => String(r[k1] ?? '-')))]
    const kM = measKey(meas[0])
    xAxisData = xKeys
    series = sKeys.map((s) => ({
      name: s,
      type: seriesType,
      stack: forceStack ? 'total' : undefined,
      smooth,
      areaStyle,
      data: xKeys.map((x) => {
        const hit = rows.value.find((r) => String(r[k0] ?? '-') === x && String(r[k1] ?? '-') === s)
        return hit ? Number(hit[kM]) || 0 : null
      }),
    }))
  } else {
    xAxisData = rows.value.map((r) => String(r[k0] ?? '-'))
    series = meas.map((m) => ({
      name: m.alias || measKey(m),
      type: seriesType,
      stack: forceStack ? 'total' : undefined,
      smooth,
      areaStyle,
      data: rows.value.map((r) => Number(r[measKey(m)]) || 0),
    }))
  }

  const catAxis = {
    type: 'category',
    data: xAxisData,
    axisLabel: { rotate: xAxisData.length > 8 ? 30 : 0, hideOverlap: true },
  }
  const valAxis = { type: 'value', axisLabel: { formatter: (v) => fmtNumber(v, 'money') } }
  return forceHorizontal
    ? { ...baseOption(st), xAxis: valAxis, yAxis: catAxis, series }
    : { ...baseOption(st), xAxis: catAxis, yAxis: valAxis, series }
}

function radarOption(st, cfg) {
  const dims = cfg.dimensions || []
  const meas = cfg.measures || []
  if (!dims.length || !meas.length) return { ...baseOption(st), ...PLACEHOLDER }
  const k0 = dimKey(dims[0])
  const indicators = [...new Set(rows.value.map((r) => String(r[k0] ?? '-')))]
  let maxV = 1
  const kMs = meas.map((m) => measKey(m))
  for (const r of rows.value) {
    for (const kM of kMs) maxV = Math.max(maxV, Number(r[kM]) || 0)
  }
  return {
    ...baseOption(st),
    tooltip: { trigger: 'item' },
    radar: { indicator: indicators.map((n) => ({ name: n, max: maxV * 1.15 })) },
    series: [
      {
        type: 'radar',
        data: meas.map((m) => ({
          name: m.alias || measKey(m),
          value: indicators.map((ind) => {
            const hit = rows.value.find((r) => String(r[k0] ?? '-') === ind)
            return hit ? Number(hit[measKey(m)]) || 0 : 0
          }),
        })),
        areaStyle: { opacity: 0.15 },
      },
    ],
  }
}

function scatterOption(st, cfg) {
  const dims = cfg.dimensions || []
  const meas = cfg.measures || []
  if (!dims.length || meas.length < 2) return { ...baseOption(st), ...PLACEHOLDER }
  const k0 = dimKey(dims[0])
  const kX = measKey(meas[0])
  const kY = measKey(meas[1])
  const isBubble = subtype.value === 'bubble' && meas.length >= 3
  const kZ = isBubble ? measKey(meas[2]) : null
  let minZ = Infinity, maxZ = -Infinity
  if (isBubble) {
    for (const r of rows.value) {
      const z = Number(r[kZ]) || 0
      minZ = Math.min(minZ, z); maxZ = Math.max(maxZ, z)
    }
  }
  const data = rows.value.map((r) => {
    const x = Number(r[kX]) || 0
    const y = Number(r[kY]) || 0
    const label = String(r[k0] ?? '')
    if (isBubble) {
      const z = Number(r[kZ]) || 0
      const size = 12 + (maxZ > minZ ? 36 * (z - minZ) / (maxZ - minZ) : 0)
      return { value: [x, y, label], symbolSize: size }
    }
    return { value: [x, y, label], symbolSize: 14 }
  })
  return {
    ...baseOption(st),
    grid: { left: 40, right: 40, top: st.legend !== false ? 40 : 20, bottom: 30, containLabel: true },
    xAxis: { type: 'value', name: meas[0].alias || meas[0].field, nameLocation: 'middle', nameGap: 28 },
    yAxis: { type: 'value', name: meas[1].alias || meas[1].field, nameLocation: 'middle', nameGap: 40 },
    series: [
      {
        type: 'scatter',
        data,
        emphasis: { label: { show: true, formatter: (p) => p.value[2], position: 'top' } },
      },
    ],
    tooltip: {
      trigger: 'item',
      formatter: (p) => `${p.value[2]}<br/>${meas[0].alias || meas[0].field}: ${p.value[0]}<br/>${meas[1].alias || meas[1].field}: ${p.value[1]}${isBubble ? `<br/>${meas[2].alias || meas[2].field}: ${p.value[3] ?? ''}` : ''}`,
    },
  }
}

function funnelOption(st, cfg) {
  const dims = cfg.dimensions || []
  const meas = cfg.measures || []
  if (!dims.length || !meas.length) return { ...baseOption(st), ...PLACEHOLDER }
  const k0 = dimKey(dims[0])
  const kM = measKey(meas[0])
  return {
    ...baseOption(st),
    tooltip: { trigger: 'item', formatter: '{b}: {c} ({d}%)' },
    series: [
      {
        type: 'funnel',
        left: '10%',
        width: '80%',
        sort: 'descending',
        gap: 3,
        label: { show: true, position: 'inside', formatter: '{b}: {c}' },
        data: rows.value.map((r) => ({ name: String(r[k0] ?? '-'), value: Number(r[kM]) || 0 })),
      },
    ],
  }
}

function gaugeOption(st, cfg) {
  const meas = cfg.measures || []
  if (!meas.length) return { ...baseOption(st), ...PLACEHOLDER }
  const v = Number(rows.value[0]?.[measKey(meas[0])]) || 0
  const maxVal = meas[1] ? Number(rows.value[0]?.[measKey(meas[1])]) || v * 1.3 : Math.max(v * 1.3, 1)
  return {
    ...baseOption(st),
    series: [
      {
        type: 'gauge',
        min: 0,
        max: maxVal,
        progress: { show: true },
        axisLine: { lineStyle: { width: 18 } },
        axisTick: { show: false },
        splitLine: { length: 12, distance: -6 },
        axisLabel: { fontSize: 11, formatter: (val) => fmtNumber(val, 'money') },
        pointer: { show: true, length: '60%' },
        anchor: { show: true, size: 12, itemStyle: { color: '#fff' } },
        title: { offsetCenter: [0, '70%'], fontSize: 13 },
        detail: { offsetCenter: [0, '95%'], formatter: (val) => fmtNumber(val, 'money') + (st.suffix || ''), fontSize: 16, fontWeight: 'bold' },
        data: [{ value: v, name: meas[0].alias || meas[0].field }],
      },
    ],
  }
}

function calendarOption(st, cfg) {
  const dims = cfg.dimensions || []
  const meas = cfg.measures || []
  if (!dims.length || !meas.length) return { ...baseOption(st), ...PLACEHOLDER }
  const k0 = dimKey(dims[0])
  const kM = measKey(meas[0])
  const data = rows.value
    .map((r) => [String(r[k0] ?? '').slice(0, 10), Number(r[kM]) || 0])
    .filter((d) => d[0] && /^\d{4}-\d{2}-\d{2}/.test(d[0]))
    .sort((a, b) => (a[0] < b[0] ? -1 : 1))
  if (!data.length) return { ...baseOption(st), ...PLACEHOLDER }
  const maxV = Math.max(...data.map((d) => d[1]), 1)
  return {
    ...baseOption(st),
    tooltip: { trigger: 'item' },
    calendar: {
      top: 40,
      left: 30,
      right: 30,
      cellSize: ['auto', 18],
      range: [data[0][0], data[data.length - 1][0]],
      itemStyle: { borderWidth: 0.5, borderColor: '#e0e0e0' },
    },
    visualMap: { min: 0, max: maxV, orient: 'horizontal', left: 'center', bottom: 0, inRange: { color: ['#ebedf0', '#c6e48b', '#7bc96f', '#239a3b', '#196127'] } },
    series: [{ type: 'heatmap', coordinateSystem: 'calendar', data }],
  }
}

function sankeyOption(st, cfg) {
  const dims = cfg.dimensions || []
  const meas = cfg.measures || []
  if (dims.length < 2 || !meas.length) return { ...baseOption(st), ...PLACEHOLDER }
  const k0 = dimKey(dims[0])
  const k1 = dimKey(dims[1])
  const kM = measKey(meas[0])
  const nodes = new Set()
  const links = []
  for (const r of rows.value) {
    nodes.add(String(r[k0] ?? ''))
    nodes.add(String(r[k1] ?? ''))
    links.push({ source: String(r[k0] ?? ''), target: String(r[k1] ?? ''), value: Number(r[kM]) || 0 })
  }
  return {
    ...baseOption(st),
    tooltip: { trigger: 'item', formatter: '{b}: {c}' },
    series: [
      {
        type: 'sankey',
        data: [...nodes].map((n) => ({ name: n })),
        links,
        emphasis: { focus: 'adjacency' },
        lineStyle: { color: 'gradient', curveness: 0.5 },
        label: { fontSize: 12 },
      },
    ],
  }
}

function buildTreeData(rowsArr, dimKeys, valueKey, depth) {
  if (depth >= dimKeys.length) return null
  const groups = {}
  for (const r of rowsArr) {
    const k = String(r[dimKeys[depth]] ?? '')
    if (!groups[k]) groups[k] = []
    groups[k].push(r)
  }
  return Object.entries(groups).map(([name, g]) => {
    const node = { name }
    const children = buildTreeData(g, dimKeys, valueKey, depth + 1)
    if (children) node.children = children
    else node.value = g.reduce((sum, r) => sum + (Number(r[valueKey]) || 0), 0)
    return node
  })
}

function sunburstTreemapOption(st, cfg) {
  const dims = cfg.dimensions || []
  const meas = cfg.measures || []
  if (!dims.length || !meas.length) return { ...baseOption(st), ...PLACEHOLDER }
  const dimKeys = dims.map((d) => dimKey(d))
  const kM = measKey(meas[0])
  const data = buildTreeData(rows.value, dimKeys, kM, 0)
  const isSunburst = subtype.value === 'sunburst'
  return {
    ...baseOption(st),
    tooltip: { trigger: 'item', formatter: '{b}: {c}' },
    series: [
      isSunburst
        ? { type: 'sunburst', data, radius: [0, '95%'], label: { rotate: 'radial' } }
        : { type: 'treemap', data, breadcrumb: { show: true, top: 'bottom' }, label: { show: true, formatter: '{b}: {c}' } },
    ],
  }
}

function wordcloudOption(st, cfg) {
  const dims = cfg.dimensions || []
  const meas = cfg.measures || []
  if (!dims.length || !meas.length) return { ...baseOption(st), ...PLACEHOLDER }
  const k0 = dimKey(dims[0])
  const kM = measKey(meas[0])
  return {
    ...baseOption(st),
    tooltip: { trigger: 'item', formatter: '{b}: {c}' },
    series: [
      {
        type: 'wordCloud',
        gridSize: 8,
        sizeRange: [14, 48],
        rotationRange: [-45, 45],
        shape: 'circle',
        drawOutOfBound: false,
        textStyle: { fontFamily: 'sans-serif', fontWeight: 'bold' },
        data: rows.value.map((r) => ({ name: String(r[k0] ?? ''), value: Number(r[kM]) || 0 })),
      },
    ],
  }
}

function buildOption() {
  const st = style.value
  const cfg = props.item.data || {}
  const palette = PALETTES[st.palette] || PALETTES.default

  switch (subtype.value) {
    case 'pie':
    case 'rose':
      return pieOption(st, cfg, palette)
    case 'radar':
      return radarOption(st, cfg)
    case 'scatter':
    case 'bubble':
      return scatterOption(st, cfg)
    case 'funnel':
      return funnelOption(st, cfg)
    case 'gauge':
      return gaugeOption(st, cfg)
    case 'calendar':
      return calendarOption(st, cfg)
    case 'sankey':
      return sankeyOption(st, cfg)
    case 'sunburst':
    case 'treemap':
      return sunburstTreemapOption(st, cfg)
    case 'wordcloud':
      return wordcloudOption(st, cfg)
    case 'rank':
      return rankOption(st, cfg, palette)
    default:
      return barLineOption(st, cfg) // line / bar / stackbar / hbar / area
  }
}

function render() {
  if (type.value !== 'chart') return
  // 皮肤切换时 ECharts 主题在 init 时固定，需要销毁重建
  const theme = darkMode.value ? 'dark' : undefined
  if (chart && chart.__theme !== theme) {
    chart.dispose()
    chart = null
  }
  if (!chart && chartEl.value) {
    chart = echarts.init(chartEl.value, theme)
    chart.__theme = theme
    bindLinkClick()
  }
  const opt = buildOption()
  opt.backgroundColor = 'transparent'
  chart?.setOption(opt, true)
}

/* ---------- 点击联动/下钻：开启任一后点击数据项，通知父级（联动过滤或逐级下钻） ---------- */
function bindLinkClick() {
  if (!chart) return
  chart.on('click', (p) => {
    if (!props.item.style?.linkEnabled && !props.item.data?.drill?.enabled) return
    const f = props.item.data?.dimensions?.[0]?.field
    if (!f) return
    emit('item-click', { field: f, value: p.name, sourceKey: props.item.i })
  })
  // 点击图表空白处：取消联动过滤
  chart.getZr().on('click', (e) => {
    if (!props.item.style?.linkEnabled) return
    if (!e.target) emit('item-click', { field: null, value: null, sourceKey: props.item.i })
  })
}

watch([() => props.item, () => props.data, darkMode], render, { deep: true })

onMounted(() => {
  ro = new ResizeObserver(() => chart?.resize())
  ro.observe(el.value)
  render()
  // grid 布局异步完成后再补一次 resize，避免 init 时容器尺寸为 0 导致画布塌陷
  setTimeout(() => chart?.resize(), 120)
  setTimeout(() => chart?.resize(), 400)
})

onBeforeUnmount(() => {
  ro?.disconnect()
  chart?.dispose()
  chart = null
})
</script>

<style scoped>
/* 组件外壳 / KPI / 文本容器样式由全局设计系统（styles.css）提供：.chart-renderer .chart-box .kpi-comp .kpi-value .kpi-label .text-comp */
.kpi-trend { font-size: var(--mb-fs-small); margin-top: 4px; font-weight: 600; }
</style>
