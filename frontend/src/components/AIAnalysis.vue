<template>
  <el-drawer v-model="visible" :title="`AI 智能分析 — ${item?.title || ''}`" size="480px">
    <div style="display: flex; gap: 8px; margin-bottom: 14px">
      <el-button size="small" type="primary" :loading="loading && kind === 'insight'" @click="run('insight')">内容解读</el-button>
      <el-button size="small" :loading="loading && kind === 'trend'" @click="run('trend')">趋势分析</el-button>
      <el-button size="small" :loading="loading && kind === 'anomaly'" @click="run('anomaly')">异常检测</el-button>
    </div>
    <div ref="thread" class="ai-thread">
      <div v-for="(m, i) in msgs" :key="i" class="chat-msg" :class="m.role">
        <div class="bubble md-body" v-html="md(m.content)"></div>
      </div>
      <el-skeleton v-if="loading && !msgs.length" :rows="4" animated />
    </div>
    <div class="ai-input-row">
      <el-input
        v-model="input"
        type="textarea"
        :rows="2"
        placeholder="继续追问，例如：为什么 7 月是高点？"
        @keydown.enter.exact.prevent="sendFollowup"
      />
      <el-button type="primary" :loading="loading" @click="sendFollowup">发送</el-button>
    </div>
  </el-drawer>
</template>

<script setup>
import { nextTick, ref } from 'vue'
import api, { authHeaders } from '../api'
import { md } from '../utils/md'

const visible = ref(false)
const item = ref(null)
const msgs = ref([])
const input = ref('')
const loading = ref(false)
const kind = ref('insight')
const thread = ref(null)
let getData = () => null

function scroll() {
  nextTick(() => {
    if (thread.value) thread.value.scrollTop = thread.value.scrollHeight
  })
}

// open(组件项, 数据取值函数)：数据取值函数返回 { columns, rows, aliases }
function open(it, dataGetter) {
  item.value = it
  getData = dataGetter || (() => null)
  msgs.value = []
  visible.value = true
  run('insight')
}

function chartContext() {
  const it = item.value
  const d = getData()
  const cols = d?.columns || []
  const head = cols.join(' | ')
  const rows = (d?.rows || []).slice(0, 60).map((r) => cols.map((c) => String(r[c] ?? '')).join(' | '))
  return (
    `当前图表「${it.title}」（类型：${it.subtype || it.type}）。` +
    `维度：${(it.data.dimensions || []).map((x) => x.field).join('、') || '无'}；` +
    `度量：${(it.data.measures || []).map((m) => m.alias || m.field).join('、') || '无'}。\n` +
    `数据（前 60 行）：\n${head}\n${rows.join('\n')}`
  )
}

async function run(k) {
  const it = item.value
  const d = getData()
  kind.value = k
  loading.value = true
  const prompt = { insight: '请做内容解读', trend: '请做趋势分析', anomaly: '请做异常检测' }[k]
  msgs.value.push({ role: 'user', content: prompt })
  scroll()
  try {
    let text = ''
    if (k === 'insight') {
      const res = await api.post('/llm/insight', {
        title: it.title,
        chart_type: it.subtype || it.type,
        dimensions: it.data.dimensions,
        measures: it.data.measures,
        columns: d?.columns || [],
        rows: (d?.rows || []).slice(0, 200),
      })
      text = res.text
    } else {
      const m = (it.data.measures || [])[0]
      const dim0 = (it.data.dimensions || [])[0]
      if (!m || !dim0) {
        text = '趋势/异常分析至少需要 1 个维度和 1 个度量。'
      } else {
        const labelKey = d?.aliases?.dimensions?.[0]?.alias || dim0.field
        const valueKey = d?.aliases?.measures?.[0]?.alias || m.alias || `${m.agg}_${m.field}`
        const rows = (d?.rows || []).map((r) => ({ label: String(r[labelKey] ?? ''), value: Number(r[valueKey]) || 0 }))
        const res = await api.post(`/llm/${k}`, { rows, label_field: 'label', value_field: 'value' })
        text = res.text
      }
    }
    msgs.value.push({ role: 'assistant', content: text })
  } catch {
    msgs.value.push({ role: 'assistant', content: '分析请求失败。' })
  } finally {
    loading.value = false
    scroll()
  }
}

async function sendFollowup() {
  const text = input.value.trim()
  if (!text || loading.value) return
  input.value = ''
  msgs.value.push({ role: 'user', content: text })
  loading.value = true
  const reply = { role: 'assistant', content: '' }
  msgs.value.push(reply)
  scroll()
  try {
    const reqMsgs = [
      { role: 'system', content: `你是 BI 数据分析助手，请基于下方图表数据回答用户的追问，用中文、简明扼要。\n${chartContext()}` },
      ...msgs.value.slice(0, -1).map((m) => ({ role: m.role, content: m.content })),
    ]
    const resp = await fetch('/api/llm/chat/stream', {
      method: 'POST',
      headers: authHeaders(),
      body: JSON.stringify({ messages: reqMsgs, no_tools: true }),
    })
    if (!resp.ok || !resp.body) throw new Error(`HTTP ${resp.status}`)
    const reader = resp.body.getReader()
    const dec = new TextDecoder()
    let buf = ''
    for (;;) {
      const { done, value } = await reader.read()
      if (done) break
      buf += dec.decode(value, { stream: true })
      const lines = buf.split('\n')
      buf = lines.pop()
      for (const line of lines) {
        if (!line.startsWith('data:')) continue
        const payload = line.slice(5).trim()
        if (payload === '[DONE]') continue
        try {
          const obj = JSON.parse(payload)
          if (obj.delta) {
            reply.content += obj.delta
            scroll()
          }
          if (obj.error) reply.content += `\n\n> **错误**：${obj.error}`
        } catch {
          /* 忽略不完整行 */
        }
      }
    }
    if (!reply.content.trim()) reply.content = '（模型未返回内容，可稍后重试）'
  } catch (e) {
    reply.content += `\n\n> **错误**：请求失败：${e.message}`
  } finally {
    loading.value = false
    scroll()
  }
}

defineExpose({ open })
</script>

<style scoped>
.ai-thread {
  flex: 1;
  overflow: auto;
  min-height: 120px;
  max-height: calc(100vh - 320px);
  padding: 8px 6px;
}
.ai-thread .chat-msg { animation: mb-card-in 0.4s var(--mb-ease) backwards; }
.ai-thread :deep(.el-skeleton) { --el-skeleton-color: var(--mb-surface-3); --el-skeleton-to-color: var(--mb-surface-2); padding: 8px 4px; }

/* 追问输入：浮动式圆角大卡 */
.ai-input-row {
  display: flex;
  align-items: flex-end;
  gap: 10px;
  margin-top: 12px;
  padding: 10px;
  background: var(--mb-surface);
  border: 1px solid var(--mb-border);
  border-radius: var(--mb-r-lg);
  box-shadow: var(--mb-shadow-md);
  flex: none;
  transition: border-color var(--mb-dur-fast) var(--mb-ease), box-shadow var(--mb-dur-fast) var(--mb-ease);
}
.ai-input-row:focus-within {
  border-color: var(--mb-primary);
  box-shadow: var(--mb-shadow-md), 0 0 0 4px var(--mb-primary-soft);
}
.ai-input-row :deep(.el-textarea__inner) {
  box-shadow: none;
  background: transparent;
  border-radius: var(--mb-r-sm);
  padding: 4px 6px;
  resize: none;
}
.ai-input-row .el-button { flex: none; border-radius: var(--mb-r-md); }
</style>
