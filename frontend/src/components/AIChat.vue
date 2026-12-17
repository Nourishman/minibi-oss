<template>
  <div class="ai-chat">
    <div class="chat-tools">
      <el-alert
        v-if="viewingOthers"
        type="info"
        :closable="false"
        title="正在查看他人的对话记录（只读）"
        style="flex: 1; padding: 4px 10px"
      />
      <el-button link size="small" :disabled="sending" @click="newChat">＋ 新对话</el-button>
      <el-button link size="small" @click="openHistory"><AppIcon name="clock" :size="14" class="btn-ico" />历史对话</el-button>
    </div>
    <div ref="chatBox" class="chat-box">
      <div v-for="(m, i) in messages" :key="i" class="chat-msg" :class="m.role">
        <div class="bubble">
          <div v-if="m.toolSteps && m.toolSteps.length" class="tool-steps">
            <details v-for="(t, ti) in m.toolSteps" :key="ti" class="tool-step">
              <summary><AppIcon name="wrench" :size="12" class="tool-ico" />{{ t.title }}</summary>
              <template v-if="t.table">
                <div class="tool-table-hint">查询结果（前 {{ t.table.rows.length }} 行，点击外可展开/收起）</div>
                <el-table :data="t.table.rows" size="small" border max-height="280" style="margin: 6px 0">
                  <el-table-column
                    v-for="c in t.table.columns"
                    :key="c"
                    :prop="c"
                    :label="c"
                    min-width="110"
                    show-overflow-tooltip
                  />
                </el-table>
              </template>
              <pre v-else class="tool-detail">{{ t.detail }}</pre>
            </details>
          </div>
          <div v-if="m.chart" class="chart-card">
            <div class="chart-card-title"><AppIcon name="chart-bar" :size="14" class="chart-ico" />{{ m.chart.title || '查询结果图表' }}</div>
            <div style="height: 260px">
              <ChartRenderer raw :item="chartItem(m.chart)" :data="{ rows: m.chart.rows, columns: m.chart.columns }" />
            </div>
            <div v-if="isAdmin()" class="chart-actions">
              <el-button size="small" @click="saveChartDataset(m.chart)">保存为数据集</el-button>
              <el-button size="small" @click="saveChartExample(m.chart)">存为 SQL 示例</el-button>
            </div>
          </div>
          <div v-if="m.role === 'assistant' && !m.content && sending && i === messages.length - 1" class="thinking">
            <span class="dots"><i></i><i></i><i></i></span>
            <span>
              正在思考，请稍候…（已等待 {{ waitSec }} 秒）
              <span v-if="waitSec >= 45" class="wait-hint">，AI 工具调用与大模型响应较慢，请继续等待；若超过 3 分钟可重试</span>
            </span>
          </div>
          <div v-else class="md-body" v-html="md(m.content)"></div>
        </div>
      </div>
    </div>
    <div class="quick-asks" v-if="messages.length <= 1">
      <el-tag v-for="q in quickAsks" :key="q" class="quick-ask" @click="askQuick(q)">{{ q }}</el-tag>
    </div>
    <div class="chat-input">
      <el-input
        v-model="input"
        type="textarea"
        :rows="compact ? 1 : 2"
        :autosize="compact ? { minRows: 1, maxRows: 4 } : false"
        :placeholder="viewingOthers ? '只读模式：正在查看他人的对话' : placeholder"
        :disabled="viewingOthers"
        @keydown.enter.exact.prevent="send"
      />
      <el-button type="primary" :loading="sending" :disabled="viewingOthers" @click="send">发送</el-button>
    </div>

    <!-- 历史对话：查看 / 删除；admin 可查看全部用户 -->
    <el-dialog v-model="histDlg" title="历史对话" width="560px">
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px">
        <el-radio-group v-if="isAdmin()" v-model="histScope" size="small" @change="loadSessions">
          <el-radio-button value="mine">我的对话</el-radio-button>
          <el-radio-button value="all">全部用户</el-radio-button>
        </el-radio-group>
        <span class="hist-hint">共 {{ sessions.length }} 个会话</span>
      </div>
      <el-table :data="sessions" v-loading="histLoading" size="small" max-height="380">
        <el-table-column label="标题" min-width="220">
          <template #default="{ row }">
            <el-link type="primary" @click="viewSession(row)">{{ row.title }}</el-link>
          </template>
        </el-table-column>
        <el-table-column v-if="histScope === 'all'" prop="username" label="用户" width="110" />
        <el-table-column prop="count" label="条数" width="60" align="center" />
        <el-table-column prop="updated_at" label="更新时间" width="140" />
        <el-table-column label="操作" width="120" align="center">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="viewSession(row)">查看</el-button>
            <el-button link type="danger" size="small" @click="removeSession(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import api, { authHeaders } from '../api'
import ChartRenderer from './ChartRenderer.vue'
import AppIcon from './AppIcon.vue'
import { isAdmin } from '../store/user'
import { brand, loadBrand } from '../store/theme'
import { md } from '../utils/md'

const props = defineProps({
  compact: { type: Boolean, default: false }, // 悬浮球模式：更紧凑的输入框
})

const DEFAULT_WELCOME = `## 你好，我是 MiniBI 智能助手

我可以带你使用本系统的全部功能，还可以**直接查询你连接的数据库**回答数据问题。

- **数据源管理**：连接 MySQL / PostgreSQL / SQL Server / SQLite，浏览表、视图、存储过程
- **数据集**：基于表 / 视图 / 存储过程 / 自定义 SQL / EXEC 语句建模，支持 \`{参数}\` 占位
- **报表编辑器**：拖拽搭建看板（折线 / 柱状 / 饼图 / KPI / 数据表），双击标题改名
- **AI 工具**：开启后我可对你的数据源做只读查询、自动查数；也支持接入 **MCP 服务器**
- **外观品牌**：项目名称、图标、亮暗色皮肤自定义

点击下方的问题快速开始，或直接输入你的疑问。`

const DEFAULT_QUICK_ASKS = [
  '这个系统有哪些功能？',
  '怎么配置大模型 API？',
  '如何创建带参数的数据集？',
  '报表编辑器怎么用？',
  '连接数据库或对话没输出怎么办？',
]

// 欢迎语与快捷提问：管理员可在「系统设置」自定义，实时生效
const welcomeText = computed(() => brand.welcome || DEFAULT_WELCOME)
const quickAsks = computed(() => (brand.quick_asks?.length ? brand.quick_asks : DEFAULT_QUICK_ASKS))

watch(welcomeText, (v) => {
  const first = messages.value[0]
  if (first?.isWelcome && messages.value.length === 1) first.content = v
})

const mock = ref(true)
const messages = ref([{ role: 'assistant', content: welcomeText.value, isWelcome: true }])
const input = ref('')
const sending = ref(false)
const chatBox = ref(null)
const waitSec = ref(0)
let waitTimer = null

const placeholder = computed(() =>
  mock.value
    ? '当前为模拟模式，可询问系统功能与常见问题；配置大模型后可任意问答'
    : '输入你的问题，Enter 发送',
)

function scrollBottom() {
  nextTick(() => {
    if (chatBox.value) chatBox.value.scrollTop = chatBox.value.scrollHeight
  })
}

function askQuick(q) {
  if (sending.value) return
  input.value = q
  send()
}

function chartItem(c) {
  const t = ['line', 'bar', 'area', 'pie', 'rose', 'stackbar', 'hbar', 'funnel', 'radar', 'gauge', 'scatter', 'bubble', 'wordcloud', 'sankey', 'sunburst', 'treemap', 'calendar'].includes(c.type) ? c.type : 'bar'
  return {
    type: 'chart',
    subtype: t,
    data: {
      dimensions: [{ field: c.x }],
      measures: (c.y || []).map((y) => ({ field: y, agg: 'sum', alias: y })),
    },
    style: { palette: 'default', legend: (c.y || []).length > 1 },
  }
}

async function saveChartDataset(c) {
  const name = `${c.title || '图表数据'}-${Date.now() % 100000}`
  await api.post('/datasets', { name, datasource_id: c.ds_id, kind: 'sql', source: c.sql, description: '来自 AI 对话' })
  ElMessage.success(`已保存为数据集「${name}」`)
}

async function saveChartExample(c) {
  const lastUser = [...messages.value].reverse().find((m) => m.role === 'user')
  try {
    const { value } = await ElMessageBox.prompt('示例问题（用于相似召回）', '存为 SQL 示例', {
      inputValue: (lastUser?.content || '').slice(0, 120),
      inputPattern: /\S/,
      inputErrorMessage: '问题不能为空',
    })
    await api.post('/sql-examples', { question: value, sql_text: c.sql, datasource_id: c.ds_id })
    ElMessage.success('已存入 SQL 示例库')
  } catch {
    /* 取消 */
  }
}

/* ---------- 对话历史：自动保存会话 + 历史查看/删除 ---------- */
const currentSid = ref(null)
const viewingOthers = ref(false) // 查看他人会话时只读

async function ensureSid(firstQuestion) {
  if (viewingOthers.value) return 'readonly'
  if (currentSid.value) return 'append'
  try {
    const res = await api.post('/chats/sessions', {
      title: firstQuestion.slice(0, 40),
      messages: [{ role: 'user', content: firstQuestion }],
    })
    currentSid.value = res.id
    return 'created'
  } catch {
    return 'fail'
  }
}

function saveMessage(role, content) {
  if (!currentSid.value || viewingOthers.value || !content) return
  api.post(`/chats/sessions/${currentSid.value}/messages`, { role, content }).catch(() => {})
}

function newChat() {
  currentSid.value = null
  viewingOthers.value = false
  messages.value = [{ role: 'assistant', content: welcomeText.value, isWelcome: true }]
}

const histDlg = ref(false)
const histScope = ref('mine')
const sessions = ref([])
const histLoading = ref(false)

function openHistory() {
  histDlg.value = true
  loadSessions()
}

async function loadSessions() {
  histLoading.value = true
  try {
    sessions.value = await api.get('/chats/sessions', {
      params: histScope.value === 'all' ? { scope: 'all' } : {},
    })
  } catch {
    sessions.value = []
  } finally {
    histLoading.value = false
  }
}

async function viewSession(s) {
  try {
    const d = await api.get(`/chats/sessions/${s.id}`)
    viewingOthers.value = !d.owner
    currentSid.value = d.owner ? d.id : null
    messages.value = d.messages.length
      ? d.messages.map((m) => ({ role: m.role, content: m.content }))
      : [{ role: 'assistant', content: welcomeText.value, isWelcome: true }]
    histDlg.value = false
    scrollBottom()
  } catch {
    /* 拦截器已提示 */
  }
}

async function removeSession(s) {
  await ElMessageBox.confirm(`确定删除会话「${s.title}」？删除后不可恢复。`, '删除会话', { type: 'warning' })
  await api.delete(`/chats/sessions/${s.id}`)
  ElMessage.success('已删除')
  if (currentSid.value === s.id) newChat()
  loadSessions()
}

async function send() {
  const text = input.value.trim()
  if (!text || sending.value) return
  if (viewingOthers.value) return ElMessage.warning('正在查看他人的对话记录（只读），请点击「＋ 新对话」开始提问')
  input.value = ''
  messages.value.push({ role: 'user', content: text })
  const sidState = await ensureSid(text)
  if (sidState === 'append') saveMessage('user', text)
  const reply = reactive({ role: 'assistant', content: '', toolSteps: [], chart: null })
  messages.value.push(reply)
  sending.value = true
  waitSec.value = 0
  clearInterval(waitTimer)
  waitTimer = setInterval(() => (waitSec.value += 1), 1000)
  scrollBottom()

  try {
    const resp = await fetch('/api/llm/chat/stream', {
      method: 'POST',
      headers: authHeaders(),
      body: JSON.stringify({
        messages: messages.value.slice(0, -1).map((m) => ({ role: m.role, content: m.content })),
      }),
    })
    if (!resp.ok || !resp.body) {
      let detail = `HTTP ${resp.status}`
      try {
        const j = await resp.json()
        detail = typeof j.detail === 'string' ? j.detail : JSON.stringify(j).slice(0, 400)
      } catch {
        /* 忽略非 JSON 错误体 */
      }
      throw new Error(detail)
    }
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
            scrollBottom()
          }
          if (obj.tool) {
            const args = typeof obj.tool.args === 'object' && obj.tool.args ? JSON.stringify(obj.tool.args) : String(obj.tool.args || '')
            reply.toolSteps.push({
              title: `${obj.tool.name}（${args.length > 90 ? args.slice(0, 90) + '…' : args}）`,
              detail: String(obj.tool.result || ''),
              table: obj.tool.table || null,
            })
            scrollBottom()
          }
          if (obj.chart) {
            reply.chart = obj.chart
            scrollBottom()
          }
          if (obj.notice) {
            reply.content += `\n\n> **提示**：${obj.notice}`
            scrollBottom()
          }
          if (obj.error) reply.content += `\n\n> **错误**：${obj.error}`
        } catch {
          /* 忽略不完整行 */
        }
      }
    }
    if (!reply.content.trim() && !reply.toolSteps.length) {
      reply.content = [
        '> **提示**：本次没有收到任何输出，可能的原因：',
        '',
        '1. Base URL 不正确（通常需以 `/v1` 结尾）或模型名不存在',
        '2. 所用的 API 中转服务不支持 `/chat/completions` 或流式输出',
        '3. API Key 无效或额度不足',
        '',
        '请到「**系统设置**」点【测试连接】验证配置。',
      ].join('\n')
    }
  } catch (e) {
    reply.content += [
      '',
      '',
      `> **错误**：请求失败：${e.message}`,
      '>',
      '> 排查建议：',
      '> 1. 到「系统设置」点【测试连接】验证配置',
      '> 2. 检查 Base URL（如 `https://api.deepseek.com/v1`）与 API Key',
      '> 3. 若使用中转/代理服务，确认其支持 `/chat/completions`',
    ].join('\n')
  } finally {
    saveMessage('assistant', reply.content)
    sending.value = false
    clearInterval(waitTimer)
    scrollBottom()
  }
}

onMounted(async () => {
  loadBrand() // 拉取管理员自定义的欢迎语/快捷提问（幂等；完成后 watch 自动更新欢迎消息）
  try {
    const s = await api.get('/llm/settings')
    mock.value = s.mock_mode
  } catch {
    mock.value = true
  }
})
</script>

<style scoped>
.ai-chat { flex: 1; display: flex; flex-direction: column; min-height: 0; }

.chat-tools { display: flex; align-items: center; justify-content: flex-end; gap: 4px; padding: 2px 8px 0; flex: none; }
.hist-hint { font-size: var(--mb-fs-tiny); color: var(--mb-text-3); }

/* 消息流：新消息入场 + 助手气泡悬浮反馈 */
.chat-box { flex: 1; overflow: auto; padding: 8px 6px; }
.chat-box .chat-msg { animation: mb-card-in 0.4s var(--mb-ease) backwards; }
.chat-msg.assistant .bubble { transition: border-color var(--mb-dur) var(--mb-ease), box-shadow var(--mb-dur) var(--mb-ease); }
.chat-msg.assistant .bubble:hover { border-color: var(--mb-border-strong); box-shadow: var(--mb-shadow-sm); }

/* 快捷提问：渐变描边胶囊 */
.quick-asks { display: flex; flex-wrap: wrap; gap: 8px; padding: 10px 2px 6px; flex: none; }
.quick-ask {
  cursor: pointer;
  height: auto;
  padding: 6px 14px;
  border: 1px solid transparent;
  border-radius: 999px;
  font-size: var(--mb-fs-small);
  line-height: 1.5;
  color: var(--mb-text-2);
  background:
    linear-gradient(var(--mb-surface), var(--mb-surface)) padding-box,
    linear-gradient(135deg, var(--iris-300), var(--iris-500)) border-box;
  transition: all var(--mb-dur-fast) var(--mb-ease);
  animation: mb-card-in 0.45s var(--mb-ease) backwards;
}
.quick-ask:nth-child(1) { animation-delay: 0.05s; }
.quick-ask:nth-child(2) { animation-delay: 0.1s; }
.quick-ask:nth-child(3) { animation-delay: 0.15s; }
.quick-ask:nth-child(4) { animation-delay: 0.2s; }
.quick-ask:nth-child(n+5) { animation-delay: 0.25s; }
.quick-ask:hover {
  color: var(--mb-primary);
  background:
    linear-gradient(var(--mb-primary-soft), var(--mb-primary-soft)) padding-box,
    linear-gradient(135deg, var(--iris-400), var(--iris-600)) border-box;
  transform: translateY(-2px);
  box-shadow: var(--mb-shadow-sm);
}
.quick-ask:active { transform: translateY(0); }

/* 输入区：浮动式圆角大卡 */
.chat-input {
  display: flex;
  align-items: flex-end;
  gap: 10px;
  padding: 10px;
  margin-top: 8px;
  background: var(--mb-surface);
  border: 1px solid var(--mb-border);
  border-radius: var(--mb-r-lg);
  box-shadow: var(--mb-shadow-md);
  flex: none;
  transition: border-color var(--mb-dur-fast) var(--mb-ease), box-shadow var(--mb-dur-fast) var(--mb-ease);
}
.chat-input:focus-within {
  border-color: var(--mb-primary);
  box-shadow: var(--mb-shadow-md), 0 0 0 4px var(--mb-primary-soft);
}
.chat-input :deep(.el-textarea__inner) {
  box-shadow: none;
  background: transparent;
  border-radius: var(--mb-r-sm);
  padding: 4px 6px;
  resize: none;
}
.chat-input .el-button { flex: none; border-radius: var(--mb-r-md); }

.tips { color: var(--mb-text-3); font-size: var(--mb-fs-tiny); }

/* 思考中：三点呼吸动画 */
.thinking { display: flex; align-items: center; gap: 8px; color: var(--mb-text-3); font-size: var(--mb-fs-small); }
.wait-hint { color: var(--el-color-warning); }
.dots { display: inline-flex; align-items: center; gap: 4px; }
.dots i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: linear-gradient(135deg, var(--iris-400), var(--iris-600));
  display: inline-block;
  animation: dot-breathe 1.4s infinite var(--mb-ease);
}
.dots i:nth-child(2) { animation-delay: 0.18s; }
.dots i:nth-child(3) { animation-delay: 0.36s; }
@keyframes dot-breathe {
  0%, 70%, 100% { transform: scale(0.6); opacity: 0.35; }
  35% { transform: scale(1); opacity: 1; }
}

/* 图表结果卡 */
.chart-card {
  border: 1px solid var(--mb-primary-soft);
  background: var(--mb-primary-softer);
  border-radius: var(--mb-r-md);
  padding: 10px 12px;
  margin-bottom: 8px;
  box-shadow: var(--mb-shadow-sm);
}
.chart-card-title { font-size: var(--mb-fs-small); font-weight: 600; margin-bottom: 6px; color: var(--mb-text); }
.chart-actions { display: flex; gap: 8px; margin-top: 8px; }

/* 工具调用折叠：层级弱化 */
.tool-steps { margin-bottom: 8px; }
.tool-step {
  border: 1px solid var(--mb-border);
  background: var(--mb-surface-2);
  border-radius: var(--mb-r-sm);
  padding: 4px 10px;
  margin-bottom: 4px;
  font-size: var(--mb-fs-tiny);
  color: var(--mb-text-3);
  transition: border-color var(--mb-dur-fast) var(--mb-ease), color var(--mb-dur-fast) var(--mb-ease);
}
.tool-step:hover { border-color: var(--mb-border-strong); color: var(--mb-text-2); }
.tool-step summary { cursor: pointer; user-select: none; word-break: break-all; }
.tool-detail {
  margin: 6px 0 0;
  padding: 8px 10px;
  background: #191e2b;
  color: #c8d0e0;
  border-radius: var(--mb-r-sm);
  font-size: 11px;
  font-family: Consolas, Monaco, monospace;
  white-space: pre-wrap;
  word-break: break-all;
  max-height: 200px;
  overflow: auto;
}
.tool-table-hint { font-size: var(--mb-fs-tiny); color: var(--mb-text-3); margin-top: 6px; }

/* 图标与文字基线对齐 */
.btn-ico { margin-right: 5px; vertical-align: -2px; }
.tool-ico { margin-right: 5px; vertical-align: -1px; }
.chart-ico { margin-right: 6px; vertical-align: -2px; color: var(--mb-primary); }
</style>
