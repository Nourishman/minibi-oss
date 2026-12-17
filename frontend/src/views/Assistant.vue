<template>
  <div class="page" style="height: 100%; display: flex; flex-direction: column; overflow: hidden">
    <div class="page-header" style="flex: none">
      <div>
        <h2 class="page-title">AI 助手</h2>
        <div class="page-sub">
          自然语言转 SQL · 数据智能解读 · 通用问答
          <el-tag v-if="mock" size="small" type="warning" style="margin-left: 8px">模拟模式</el-tag>
        </div>
      </div>
      <el-radio-group v-model="mode">
        <el-radio-button value="chat"><AppIcon name="chat" :size="14" class="rb-ico" />智能问答</el-radio-button>
        <el-radio-button v-if="canNl2sql" value="nl2sql"><AppIcon name="search" :size="14" class="rb-ico" />NL2SQL 查询</el-radio-button>
      </el-radio-group>
    </div>

    <div style="flex: 1; display: flex; gap: 16px; min-height: 0">
      <!-- 左侧：NL2SQL 面板 -->
      <el-card v-if="mode === 'nl2sql'" class="nl-panel" shadow="never">
        <el-form label-position="top" size="small">
          <el-form-item label="数据源">
            <el-select v-model="dsId" style="width: 100%">
              <el-option v-for="d in datasources" :key="d.id" :value="d.id" :label="`${d.name}（${d.db_type}）`" />
            </el-select>
          </el-form-item>
          <el-form-item label="你的问题">
            <el-input
              v-model="question"
              type="textarea"
              :rows="3"
              placeholder="例如：各大区月度销售额趋势 / 哪个品类利润最高 / 各渠道销售额对比"
              @keydown.enter.exact.prevent="runNl2sql"
            />
          </el-form-item>
          <el-button type="primary" style="width: 100%" :loading="nlLoading" @click="runNl2sql">
            生成并执行 SQL
          </el-button>
        </el-form>

        <template v-if="nl">
          <el-alert
            v-if="nl.error"
            type="error"
            :title="nl.error"
            :closable="false"
            style="margin-top: 12px; white-space: pre-wrap"
          />
          <template v-else>
            <el-divider content-position="left">生成的 SQL</el-divider>
            <pre class="sql-box">{{ nl.sql || '（未生成 SQL）' }}</pre>
            <div class="tips">{{ nl.explanation }}</div>
            <div v-if="isAdmin()" style="margin: 10px 0; display: flex; gap: 8px">
              <el-button size="small" :disabled="!nl.sql" @click="saveAsDataset">保存为数据集</el-button>
            </div>
            <el-divider content-position="left">查询结果（{{ nl.rows.length }} 行）</el-divider>
            <el-table :data="nl.rows.slice(0, 50)" size="small" border max-height="240">
              <el-table-column v-for="c in nl.columns" :key="c" :prop="c" :label="c" min-width="110" />
            </el-table>
            <template v-if="nl.chart && nl.chart.type && nl.chart.type !== 'table' && nl.rows.length">
              <el-divider content-position="left">图表建议（{{ nl.chart.type }}）</el-divider>
              <div class="chart-suggest">
                <ChartRenderer raw :item="nlChartItem" :data="{ rows: nl.rows, columns: nl.columns }" />
              </div>
            </template>
          </template>
        </template>
      </el-card>

      <!-- 右侧 / 全宽：智能问答（复用 AIChat 组件） -->
      <el-card v-else class="chat-panel" shadow="never">
        <AIChat />
      </el-card>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import api from '../api'
import { ElMessage } from 'element-plus'
import ChartRenderer from '../components/ChartRenderer.vue'
import AIChat from '../components/AIChat.vue'
import AppIcon from '../components/AppIcon.vue'
import { hasMenu, isAdmin } from '../store/user'

// NL2SQL 需要数据源菜单（或 admin）；普通用户默认仅智能问答
const canNl2sql = computed(() => isAdmin() || hasMenu('datasources'))

const mode = ref('chat')
const mock = ref(true)
const datasources = ref([])
const dsId = ref(null)
const question = ref('')
const nlLoading = ref(false)
const nl = ref(null)

const nlChartItem = computed(() => {
  const c = nl.value?.chart || {}
  const t = ['line', 'bar', 'pie', 'area'].includes(c.type) ? c.type : 'bar'
  return {
    type: 'chart',
    subtype: t,
    data: {
      dimensions: [{ field: c.x || nl.value?.columns?.[0] }],
      measures: (c.y || [nl.value?.columns?.[1]]).map((y) => ({ field: y, agg: 'sum' })),
    },
    style: { palette: 'default', legend: t !== 'pie' },
  }
})

async function runNl2sql() {
  if (!dsId.value) return ElMessage.warning('请选择数据源')
  if (!question.value.trim()) return ElMessage.warning('请输入问题')
  nlLoading.value = true
  nl.value = null
  try {
    nl.value = await api.post('/llm/nl2sql', { datasource_id: dsId.value, question: question.value, limit: 200 })
  } catch {
    /* 拦截器已提示 */
  } finally {
    nlLoading.value = false
  }
}

async function saveAsDataset() {
  if (!nl.value?.sql) return
  const name = `NL2SQL-${new Date().toLocaleString('zh-CN', { hour12: false }).replace(/[/\s:]/g, '')}`
  await api.post('/datasets', { name, datasource_id: dsId.value, kind: 'sql', source: nl.value.sql, description: question.value })
  ElMessage.success(`已保存为数据集「${name}」`)
}

onMounted(async () => {
  // 无数据源菜单时不请求（避免 403 弹窗），NL2SQL 入口不显示，智能问答不受影响
  if (canNl2sql.value) {
    try {
      datasources.value = await api.get('/datasources')
    } catch {
      datasources.value = []
    }
    dsId.value = datasources.value[0]?.id
  }
  try {
    const s = await api.get('/llm/settings')
    mock.value = s.mock_mode
  } catch {
    mock.value = true
  }
})
</script>

<style scoped>
.nl-panel { width: 520px; flex: none; overflow: auto; border-radius: var(--mb-r-lg); }
.chat-panel { flex: 1; display: flex; flex-direction: column; min-width: 0; border-radius: var(--mb-r-lg); }
.chat-panel :deep(.el-card__body) { flex: 1; display: flex; flex-direction: column; min-height: 0; }

/* 图表建议容器 */
.chart-suggest {
  height: 260px;
  border: 1px solid var(--mb-border);
  border-radius: var(--mb-r-sm);
  padding: 4px;
  background: var(--mb-surface-2);
}

/* SQL 代码块：与全局 .md-body pre 保持同一深色代码面 */
.sql-box {
  background: #191e2b;
  color: #c8d0e0;
  padding: 12px 14px;
  border-radius: var(--mb-r-sm);
  font-size: var(--mb-fs-tiny);
  font-family: Consolas, Monaco, monospace;
  overflow: auto;
  white-space: pre-wrap;
  word-break: break-all;
  margin: 0;
}
.tips { color: var(--mb-text-3); font-size: var(--mb-fs-tiny); margin-top: 6px; }
.rb-ico { margin-right: 5px; vertical-align: -2px; }
</style>
