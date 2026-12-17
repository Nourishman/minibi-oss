<template>
  <div class="view-page">
    <div class="view-toolbar">
      <el-button @click="$router.push('/dashboards')"><AppIcon name="back" :size="15" class="btn-ico" />返回</el-button>
      <span class="view-title">{{ dash.name }}</span>
      <span class="view-desc">{{ dash.description }}</span>
      <span v-if="refreshMin" class="refresh-tip" :title="`查看页打开期间${refreshLabel}自动刷新数据`">
        <AppIcon name="clock" :size="12" style="vertical-align: -1.5px" /> {{ refreshLabel }}自动刷新 · 更新 {{ lastUpdated || '—' }}
      </span>
      <el-button link :loading="refreshing" title="手动刷新（强制回源，绕过缓存）" @click="refreshAll(true)"><AppIcon name="refresh" :size="15" /></el-button>
      <el-popover placement="bottom-end" :width="380" trigger="click">
        <template #reference>
          <el-badge :value="alertCount" :hidden="!alertCount" :max="99">
            <el-button :type="alertCount ? 'danger' : ''" :plain="!!alertCount" title="异常告警"><AppIcon name="bell" :size="15" /></el-button>
          </el-badge>
        </template>
        <div class="bm-head">异常告警：查询失败 / 数据延迟 / 指标超阈值（每次取数后自动检查）</div>
        <div v-if="!alertCount" class="cp-hint" style="padding: 6px 0">暂无告警</div>
        <div v-for="a in allAlerts" :key="a.key" style="margin-bottom: 8px">
          <div style="font-weight: 600; font-size: 13px"><AppIcon name="chart-bar" :size="13" style="margin-right: 4px; vertical-align: -2px" />{{ a.title }}</div>
          <div v-for="(m, i) in a.msgs" :key="i" class="alert-msg">{{ m }}</div>
        </div>
      </el-popover>
      <el-button style="margin-left: auto" @click="openExportDlg('print')"><AppIcon name="print" :size="15" class="btn-ico" />打印</el-button>
      <el-button type="success" plain @click="openExportDlg('export')"><AppIcon name="download" :size="15" class="btn-ico" />导出 Excel</el-button>
      <el-button v-if="dashPerm(dash.id).share" @click="shareLink"><AppIcon name="link" :size="15" class="btn-ico" />分享</el-button>
      <el-popover placement="bottom-end" :width="320" trigger="click">
        <template #reference>
          <el-button :type="myBookmarks.length ? 'warning' : ''" :plain="!!myBookmarks.length">
            <AppIcon name="bookmark" :size="15" class="btn-ico" />书签{{ myBookmarks.length ? `（${myBookmarks.length}）` : '' }}
          </el-button>
        </template>
        <div class="bm-head">保存当前「参数 + 联动 + 下钻」组合，点击名称一键切换</div>
        <div v-if="!myBookmarks.length" class="cp-hint" style="padding: 6px 0">
          暂无书签：先调好筛选/参数/下钻，再点下方「保存当前状态」
        </div>
        <div v-for="b in myBookmarks" :key="b.id" class="bm-row">
          <span class="bm-name" :title="`切换到「${b.name}」`" @click="applyBookmark(b)">{{ b.name }}</span>
          <el-button link type="danger" size="small" @click="deleteBookmark(b.id)"><AppIcon name="close" :size="13" /></el-button>
        </div>
        <el-button type="primary" size="small" style="width: 100%; margin-top: 8px" @click="saveBookmark">
          <AppIcon name="bookmark" :size="14" style="margin-right: 4px; vertical-align: -2px" />保存当前状态为书签
        </el-button>
      </el-popover>
      <el-button
        v-if="dashPerm(dash.id).edit || dashPerm(dash.id).manage"
        type="primary"
        plain
        @click="$router.push(`/editor/${dash.id}`)"
      >
        <AppIcon name="edit" :size="15" class="btn-ico" />进入编辑
      </el-button>
    </div>
    <div class="view-canvas">
      <GridLayout
        v-model:layout="layout"
        :col-num="12"
        :row-height="30"
        :margin="[10, 10]"
        :is-draggable="false"
        :is-resizable="false"
        vertical-compact
        use-css-transforms
      >
        <template #item="{ item }">
          <div class="comp-card" :data-comp="item.i">
            <div class="comp-head">
              <span class="comp-title" :style="titleStyle(item)">{{ item.title }}</span>
              <div v-if="linkCtx && linkCtx.sourceKey !== item.i && hasField(item, linkCtx.field)" class="link-tag" @click.stop="clearLink" title="点击取消联动过滤">
                <el-tag size="small" type="warning" :closable="true" @close.stop="clearLink">
                  {{ linkCtx.field }}={{ linkCtx.value }}
                </el-tag>
              </div>
              <el-tooltip
                v-if="(alerts[item.i] || []).length"
                :content="alerts[item.i].map((x) => x.msg).join('；')"
                placement="top"
              >
                <el-tag size="small" type="danger"><AppIcon name="warning" :size="12" style="margin-right: 2px; vertical-align: -1.5px" />{{ alerts[item.i].length }}</el-tag>
              </el-tooltip>
              <el-tooltip
                v-if="nullCount(item) > 0"
                content="数据含空值：图表按 0 计、表格显示 —；如需排除可在过滤条件中加「非空」"
                placement="top"
              >
                <el-tag size="small" type="info">空值 {{ nullCount(item) }}</el-tag>
              </el-tooltip>
              <el-tooltip
                v-if="outlierCount(item) > 0"
                content="按 3σ 准则发现疑似离群点；点组件「AI」可做异常归因分析"
                placement="top"
              >
                <el-tag size="small" type="warning">离群 {{ outlierCount(item) }}</el-tag>
              </el-tooltip>
              <div class="comp-ops">
                <el-button v-if="item.type !== 'text'" link size="small" title="指标历史趋势（每日作业快照）" @click.stop="openHistory(item)">
                  <AppIcon name="chart-line" :size="14" />
                </el-button>
                <el-button
                  v-if="item.type !== 'text'"
                  link
                  size="small"
                  type="success"
                  @click.stop="exportItem(item)"
                >
                  <AppIcon name="download" :size="14" style="margin-right: 3px; vertical-align: -2px" />导出
                </el-button>
                <el-button
                  v-if="item.type !== 'text' && hasMenu('assistant')"
                  link
                  size="small"
                  type="primary"
                  @click.stop="openAi(item)"
                >
                  <AppIcon name="robot" :size="14" style="margin-right: 3px; vertical-align: -2px" />AI
                </el-button>
              </div>
            </div>
            <div v-if="drillActive(item)" class="drill-bar">
              <el-breadcrumb separator="›">
                <el-breadcrumb-item v-for="(c, idx) in drillCrumbs(item)" :key="idx">
                  <span
                    :class="['drill-crumb', { current: idx === drillLevel(item) }]"
                    @click="gotoLevel(item, idx)"
                  >{{ c }}</span>
                </el-breadcrumb-item>
              </el-breadcrumb>
              <span class="cp-hint">{{ drillHint(item) }}</span>
            </div>
            <div v-if="itemParams(item).length" class="comp-params">
              <template v-for="p in itemParams(item)" :key="p.name">
                <span class="cp-label" :title="'{' + p.name + '}'">{{ p.label }}</span>
                <el-date-picker
                  v-if="p.type === 'date'"
                  v-model="viewParams[paramKey(item, p)]"
                  type="date"
                  value-format="YYYY-MM-DD"
                  :placeholder="p.default ? `默认 ${p.default}` : '选择日期'"
                  size="small"
                  clearable
                  style="width: 140px"
                  @change="queryItem(item)"
                />
                <el-input-number
                  v-else-if="p.type === 'number'"
                  v-model="viewParams[paramKey(item, p)]"
                  :placeholder="p.default ? `默认 ${p.default}` : '数值'"
                  size="small"
                  :controls="false"
                  style="width: 120px"
                  @change="queryItem(item)"
                />
                <el-input
                  v-else
                  v-model="viewParams[paramKey(item, p)]"
                  :placeholder="p.default ? `默认 ${p.default}` : '请输入参数值'"
                  size="small"
                  clearable
                  style="width: 150px"
                  @keyup.enter="queryItem(item)"
                />
              </template>
              <el-button type="primary" size="small" :loading="chartLoading[item.i]" @click="queryItem(item)">查询</el-button>
              <span class="cp-hint">留空使用默认值</span>
            </div>
            <div class="comp-body">
              <div v-if="compErrorMsg(item)" class="comp-error">
                <div style="font-weight: 600"><AppIcon name="alert-circle" :size="15" style="margin-right: 4px; vertical-align: -2.5px" />数据获取失败</div>
                <div class="tips" style="margin: 6px 0">{{ compErrorMsg(item) }}</div>
                <el-button size="small" type="primary" plain @click="fetchItem(item, true)">重试</el-button>
              </div>
              <ChartRenderer v-else :item="effItem(item)" :data="chartData[item.i]" @item-click="(p) => onLinkClick(p, item)" />
            </div>
          </div>
        </template>
      </GridLayout>
    </div>
    <!-- 导出 / 打印组件选择 -->
    <el-dialog
      v-model="expDlg"
      :title="expMode === 'export' ? '选择要导出的组件' : '选择要打印的组件'"
      width="440px"
    >
      <div style="margin-bottom: 10px">
        <el-checkbox :model-value="allChecked()" @change="toggleAll">全选</el-checkbox>
      </div>
      <el-checkbox-group v-model="expSel">
        <div v-for="it in layout.filter((x) => x.type !== 'text')" :key="it.i" style="margin-bottom: 6px">
          <el-checkbox :value="it.i" :disabled="!itemAoa(it)">
            <AppIcon :name="TYPE_ICON[it.type] || 'doc'" :size="14" style="margin-right: 4px; vertical-align: -2px" />{{ it.title || '未命名组件' }}
            <span v-if="!itemAoa(it)" class="cp-hint" style="margin-left: 6px">（暂无数据）</span>
          </el-checkbox>
        </div>
      </el-checkbox-group>
      <template #footer>
        <el-button @click="expDlg = false">取消</el-button>
        <el-button type="primary" @click="confirmExportDlg">{{ expMode === 'export' ? '导 出' : '打 印' }}</el-button>
      </template>
    </el-dialog>
    <!-- 指标历史趋势：每日作业追加的快照 -->
    <el-dialog v-model="histDlg" :title="`${histTitle} — 指标历史`" width="720px">
      <div v-if="histRows.length" style="height: 260px; margin-bottom: 10px">
        <ChartRenderer raw :item="histChartItem" :data="{ rows: histRows, columns: ['date', 'value'] }" />
      </div>
      <el-empty v-else description="暂无历史快照：每日作业到点自动追加，或在系统设置点「立即快照」" :image-size="60" />
      <el-table :data="histRows" size="small" max-height="220" border>
        <el-table-column prop="date" label="日期" width="120" />
        <el-table-column prop="value" label="指标值（首度量合计）" />
        <el-table-column prop="row_count" label="行数" width="90" />
      </el-table>
    </el-dialog>

    <AIAnalysis ref="aiRef" />
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { GridLayout } from 'grid-layout-plus'
import api from '../api'
import ChartRenderer from '../components/ChartRenderer.vue'
import AppIcon from '../components/AppIcon.vue'
import AIAnalysis from '../components/AIAnalysis.vue'
import { datasetSqlParams } from '../utils/sqlParams'
import { setDatasetMetas } from '../utils/fieldMeta'
import { resolveWatermarkText } from '../utils/watermark'
import { dashPerm, hasMenu, isAdmin, user } from '../store/user'

const route = useRoute()
const dash = ref({})
const layout = ref([])
const datasets = ref([])
const chartData = reactive({})
const chartLoading = reactive({})
const viewParams = reactive({}) // 键：`${datasetId}.${参数名}`，参数跟着报表（组件）走
const savedParams = ref({}) // 报表设计时保存的参数取值
const refreshing = ref(false)

// 组件自己数据集的参数定义（含显示名/类型）
function itemParams(item) {
  if (!item || !item.datasetId) return []
  return datasetSqlParams(datasets.value.find((d) => d.id === item.datasetId))
}

const paramKey = (item, p) => `${item.datasetId}.${p.name}`

// 组件标题样式（编辑器可配：对齐/加粗/颜色）
const titleStyle = (item) => ({
  textAlign: item.style?.titleAlign || 'left',
  fontWeight: item.style?.titleBold === false ? 500 : 700,
  color: item.style?.titleColor || '',
  flex: 1,
})

function paramsForDataset(dsId) {
  const out = {}
  for (const p of datasetSqlParams(datasets.value.find((d) => d.id === dsId))) {
    const v = viewParams[`${dsId}.${p.name}`]
    if (v !== undefined && v !== null && v !== '') out[p.name] = v
  }
  return Object.keys(out).length ? out : null
}

/* ---------- 组件联动：点击图表数据项，其他含同名字段的组件同步过滤 ---------- */
const linkCtx = ref(null) // { sourceKey, field, value }

function hasField(it, field) {
  return (it.data?.dimensions || []).some((d) => d.field === field)
}

function isLinkFiltered(it) {
  return !!linkCtx.value && linkCtx.value.sourceKey !== it.i && hasField(it, linkCtx.value.field)
}

function onLinkClick(p, sourceItem) {
  if (!p.field) {
    clearLink()
    return
  }
  // 启用下钻的组件：点击 = 逐级下钻（不再触发联动）
  const path = drillPath(sourceItem)
  if (path) {
    const st = drillState(sourceItem)
    if (st.level < path.length - 1 && path[st.level].kind === 'dim') {
      st.trail = [...st.trail.slice(0, st.level), p.value]
      st.level += 1
      fetchItem(sourceItem)
    }
    return
  }
  const same = linkCtx.value && linkCtx.value.sourceKey === p.sourceKey && linkCtx.value.value === p.value
  linkCtx.value = same ? null : { sourceKey: sourceItem.i, field: p.field, value: p.value }
  refreshAll()
}

/* ---------- 数据下钻：汇总→明细，多级路径（编辑器配置），面包屑回退 ---------- */
// 完整路径 = 第一维度（第 1 级）+ 配置层级；状态保存当前级数与各级选中值
const drillStates = reactive({})

function drillPath(it) {
  const d = it.data?.drill
  const base = (it.data?.dimensions || [])[0]
  if (!d?.enabled || !base?.field) return null
  const levels = (d.levels || []).filter((l) => (l.kind === 'detail' ? (l.fields || []).length > 0 : !!l.field))
  const path = [{ kind: 'dim', field: base.field, grain: base.grain || null }, ...levels]
  return path.length > 1 ? path : null
}

const drillActive = (it) => !!drillPath(it)

function drillState(it) {
  if (!drillStates[it.i]) drillStates[it.i] = { level: 0, trail: [] }
  return drillStates[it.i]
}

const drillLevel = (it) => drillState(it).level

// 当前级取数配置：替换维度 + 累加祖先过滤（日期粒度用 period 区间过滤）
function effConfig(it) {
  const path = drillPath(it)
  const st = drillState(it)
  const base = it.data || {}
  if (!path || st.level <= 0) {
    return { type: it.type, dimensions: base.dimensions || [], measures: base.measures || [], filters: base.filters || [], limit: base.limit }
  }
  const L = Math.min(st.level, path.length - 1)
  const spec = path[L]
  const filters = JSON.parse(JSON.stringify(base.filters || []))
  for (let i = 0; i < L; i++) {
    const a = path[i]
    if (a.grain) filters.push({ field: a.field, op: 'period', grain: a.grain, value: st.trail[i] })
    else filters.push({ field: a.field, op: 'eq', value: st.trail[i] })
  }
  if (spec.kind === 'detail') {
    return { type: 'table', dimensions: spec.fields.map((f) => ({ field: f })), measures: [], filters, limit: spec.limit || 200 }
  }
  return {
    type: it.type,
    dimensions: [{ field: spec.field, grain: spec.grain || null }, ...(base.dimensions || []).slice(1)],
    measures: base.measures || [],
    filters,
    limit: base.limit,
  }
}

// 查看页把「当前级」配置传给渲染器（编辑器画布始终用第 1 级）
function effItem(it) {
  if (!drillActive(it) || drillState(it).level <= 0) return it
  const cfg = effConfig(it)
  return { ...it, type: cfg.type, data: { ...it.data, dimensions: cfg.dimensions, measures: cfg.measures } }
}

const drillCrumbs = (it) => ['全部', ...drillState(it).trail.slice(0, drillState(it).level).map((v) => String(v))]

function drillHint(it) {
  const path = drillPath(it)
  const st = drillState(it)
  if (st.level < path.length - 1) {
    const next = path[st.level + 1]
    return `点击数据项下钻到「${next.kind === 'detail' ? '明细' : next.field}」`
  }
  return st.level > 0 ? '已到末级，点上方面包屑回退' : ''
}

function gotoLevel(it, lvl) {
  const st = drillState(it)
  if (lvl >= st.level) return
  st.level = lvl
  st.trail = st.trail.slice(0, lvl)
  fetchItem(it)
}

/* ---------- 书签/快照：保存「参数 + 联动 + 下钻」组合，一键切换（个人，存服务端） ---------- */
const myBookmarks = computed(() => (user.ui_prefs?.bookmarks || {})[dash.value.id] || [])

function bookmarkState() {
  const dsIds = new Set(layout.value.map((it) => it.datasetId).filter(Boolean))
  const params = {}
  for (const [k, v] of Object.entries(viewParams)) {
    if (dsIds.has(Number(k.split('.')[0])) && v !== '' && v != null) params[k] = v
  }
  return {
    params,
    link: linkCtx.value ? { ...linkCtx.value } : null,
    drill: JSON.parse(JSON.stringify(drillStates)),
  }
}

async function persistBookmarks(list) {
  const all = { ...(user.ui_prefs?.bookmarks || {}), [dash.value.id]: list }
  const u = await api.put('/auth/ui-prefs', { bookmarks: all })
  user.ui_prefs = u.ui_prefs
}

async function saveBookmark() {
  try {
    const { value } = await ElMessageBox.prompt('输入书签名称，如：华东-6月-明细', '保存书签', {
      inputPattern: /\S/,
      inputErrorMessage: '名称不能为空',
    })
    const list = [...myBookmarks.value, { id: 'b' + Date.now(), name: value.trim(), state: bookmarkState(), ts: Date.now() }]
    await persistBookmarks(list)
    ElMessage.success('书签已保存，点击名称一键切换')
  } catch {
    /* 取消 */
  }
}

function applyBookmark(b) {
  const st = b.state || {}
  const dsIds = new Set(layout.value.map((it) => it.datasetId).filter(Boolean))
  for (const k of Object.keys(viewParams)) {
    if (dsIds.has(Number(k.split('.')[0]))) delete viewParams[k]
  }
  Object.assign(viewParams, st.params || {})
  linkCtx.value = st.link ? { ...st.link } : null
  Object.keys(drillStates).forEach((k) => delete drillStates[k])
  Object.assign(drillStates, JSON.parse(JSON.stringify(st.drill || {})))
  refreshAll()
  ElMessage.success(`已切换到书签「${b.name}」`)
}

async function deleteBookmark(id) {
  try {
    await persistBookmarks(myBookmarks.value.filter((x) => x.id !== id))
    ElMessage.success('书签已删除')
  } catch {
    /* 拦截器已提示 */
  }
}

function clearLink() {
  linkCtx.value = null
  refreshAll()
}

function fetchItem(it, nocache = false) {
  chartLoading[it.i] = true
  const cfg = effConfig(it)
  const filters = JSON.parse(JSON.stringify(cfg.filters))
  if (isLinkFiltered(it)) {
    filters.push({ field: linkCtx.value.field, op: 'eq', value: linkCtx.value.value })
  }
  api
    .post('/charts/data', {
      dataset_id: it.datasetId,
      dimensions: cfg.dimensions,
      measures: cfg.measures,
      filters,
      sorts: it.data.sorts,
      limit: cfg.limit,
      params: paramsForDataset(it.datasetId),
      nocache,
    })
    .then((res) => {
      chartData[it.i] = res
      evalAlerts(it, res)
    })
    .catch((e) => {
      chartData[it.i] = { columns: [], rows: [] }
      alerts[it.i] = [{ type: 'error', msg: `查询失败：${e?.message || '数据源不可用'}` }]
    })
    .finally(() => (chartLoading[it.i] = false))
}

/* ---------- 异常告警：查询失败 / 数据延迟 / 指标超阈值，每次取数后自动检查 ---------- */
const alerts = reactive({}) // item.i -> [{type, msg}]

const alertCount = computed(() => Object.values(alerts).reduce((s, l) => s + (l?.length || 0), 0))

const allAlerts = computed(() =>
  layout.value
    .filter((it) => (alerts[it.i] || []).length)
    .map((it) => ({
      key: it.i,
      title: `${it.title || it.i}`,
      msgs: alerts[it.i].map((x) => x.msg),
    })),
)

function measureAlias(res, field, agg) {
  return res?.aliases?.measures?.find((a) => a.field === field && a.agg === agg)?.alias
}

async function evalAlerts(it, res) {
  const cfg = it.data?.alerts
  const list = []
  // 阈值规则：对取数结果按 合计/最大/最小 聚合后与阈值比较
  for (const r of cfg?.rules || []) {
    const [field, mAgg] = String(r.key || '').split('::')
    if (!field || r.value === '' || r.value == null || isNaN(Number(r.value))) continue
    const alias = measureAlias(res, field, mAgg)
    if (!alias) continue
    const vals = (res.rows || []).map((row) => Number(row[alias])).filter((v) => !isNaN(v))
    if (!vals.length) continue
    const agg = r.agg || 'sum'
    const v = agg === 'max' ? Math.max(...vals) : agg === 'min' ? Math.min(...vals) : vals.reduce((s, x) => s + x, 0)
    const threshold = Number(r.value)
    const hit = (r.op === 'gt' && v > threshold) || (r.op === 'lt' && v < threshold)
    if (hit) {
      list.push({
        type: 'threshold',
        msg: `指标超阈值：${field} ${agg === 'max' ? '最大' : agg === 'min' ? '最小' : '合计'} ${v.toLocaleString('zh-CN', { maximumFractionDigits: 2 })} ${r.op === 'gt' ? '>' : '<'} ${threshold.toLocaleString('zh-CN')}`,
      })
    }
  }
  // 数据延迟：查数据集最新日期，超过配置小时数即告警
  const stale = cfg?.stale
  if (stale?.field && stale?.hours > 0 && it.datasetId) {
    try {
      const r2 = await api.post('/charts/data', {
        dataset_id: it.datasetId,
        dimensions: [],
        measures: [{ field: stale.field, agg: 'max' }],
        filters: [],
        sorts: [],
        limit: 1,
        params: paramsForDataset(it.datasetId),
      })
      const alias = measureAlias(r2, stale.field, 'max')
      const maxV = r2?.rows?.[0]?.[alias]
      if (maxV != null && maxV !== '') {
        const t = new Date(String(maxV).replace(' ', 'T'))
        const ageH = (Date.now() - t.getTime()) / 3600000
        if (!isNaN(ageH) && ageH > stale.hours) {
          list.push({ type: 'stale', msg: `数据延迟：最新数据 ${String(maxV).slice(0, 16)}，已超 ${stale.hours} 小时未更新` })
        }
      }
    } catch {
      /* 延迟检查自身失败不产生告警 */
    }
  }
  alerts[it.i] = list
}

/* ---------- 空值 / 离群点友好提示 ---------- */
const compErrorMsg = (it) => (alerts[it.i] || []).find((x) => x.type === 'error')?.msg || ''

function measureKeys(it) {
  return ((chartData[it.i]?.aliases?.measures) || []).map((m) => m.alias)
}

// 度量列空值个数（null / 空串）
function nullCount(it) {
  const rows = chartData[it.i]?.rows
  const keys = measureKeys(it)
  if (!rows?.length || !keys.length) return 0
  let n = 0
  for (const r of rows) for (const k of keys) if (r[k] == null || r[k] === '') n++
  return n
}

// 首度量 3σ 离群点个数（样本>=5 才判断）
function outlierCount(it) {
  const rows = chartData[it.i]?.rows
  const keys = measureKeys(it)
  if (!rows?.length || !keys.length) return 0
  const vals = rows.map((r) => Number(r[keys[0]])).filter((v) => v !== null && v !== '' && !isNaN(v))
  if (vals.length < 5) return 0
  const mean = vals.reduce((s, v) => s + v, 0) / vals.length
  const sd = Math.sqrt(vals.reduce((s, v) => s + (v - mean) ** 2, 0) / vals.length)
  if (!sd) return 0
  return vals.filter((v) => Math.abs(v - mean) > 3 * sd).length
}

async function refreshAll(nocache = false) {
  refreshing.value = true
  try {
    await Promise.all(layout.value.filter((it) => it.type !== 'text' && it.datasetId).map((it) => fetchItem(it, nocache)))
    lastUpdated.value = new Date().toLocaleTimeString('zh-CN', { hour12: false })
  } finally {
    refreshing.value = false
  }
}

/* ---------------- 定时刷新：查看页打开期间按报表配置的间隔自动取数 ---------------- */
const REFRESH_LABEL = { 1: '每 1 分钟', 5: '每 5 分钟', 30: '每 30 分钟', 60: '每小时', 1440: '每天' }
const refreshMin = ref(0)
const lastUpdated = ref('')
const layoutMeta = ref({}) // 保存 layout 中 items/params 之外的配置（refresh），回写时不丢失
const refreshLabel = computed(() => REFRESH_LABEL[refreshMin.value] || `每 ${refreshMin.value} 分钟`)
let refreshTimer = null

function startAutoRefresh() {
  if (refreshTimer) clearInterval(refreshTimer)
  refreshTimer = null
  if (refreshMin.value > 0) refreshTimer = setInterval(refreshAll, refreshMin.value * 60000)
}

onBeforeUnmount(() => {
  if (refreshTimer) clearInterval(refreshTimer)
  refreshTimer = null
})

/* ---------------- 组件参数：填参后查询该组件，参数取值跟报表走 ---------------- */
// 持久化：admin 写回报表（所有查看者生效）；普通用户存本机 localStorage
function persistParams(item) {
  const vals = {}
  for (const p of itemParams(item)) {
    const v = viewParams[paramKey(item, p)]
    if (v !== undefined && v !== null && v !== '') vals[paramKey(item, p)] = v
  }
  if (!Object.keys(vals).length) return
  try {
    const lsKey = `minibi_vp_${dash.value.id}`
    const ls = JSON.parse(localStorage.getItem(lsKey) || '{}')
    Object.assign(ls, vals)
    localStorage.setItem(lsKey, JSON.stringify(ls))
  } catch {
    /* 忽略存储失败 */
  }
  if (isAdmin()) {
    api
      .put(`/dashboards/${dash.value.id}`, {
        // PUT 的 layout 为对象（GET 返回的是 JSON 字符串，此处与编辑器保存结构保持一致）
        layout: {
          version: 1,
          grid: { cols: 12, rowHeight: 30 },
          items: layout.value,
          params: { ...savedParams.value, ...vals },
          ...layoutMeta.value,
        },
      })
      .then(() => Object.assign(savedParams.value, vals))
      .catch(() => {})
  }
}

function queryItem(item) {
  persistParams(item)
  if (item.datasetId) fetchItem(item)
}

/* ---------------- 导出 / 打印 ---------------- */
// 把组件数据转为二维数组（用于 xlsx）；水印开启时顶部加一行合并水印
function itemAoa(it) {
  const d = chartData[it.i]
  if (!d || !d.columns?.length) return null
  const base = [d.columns, ...(d.rows || []).map((r) => d.columns.map((c) => r[c]))]
  const wm = resolveWatermarkText(brand.watermark)
  if (!wm) return base
  return [[wm, ...Array(Math.max(d.columns.length - 1, 0)).fill('')], [], ...base]
}

function aoaToSheet(XLSX, aoa) {
  const ws = XLSX.utils.aoa_to_sheet(aoa)
  const wm = resolveWatermarkText(brand.watermark)
  if (wm && aoa.length) ws['!merges'] = [{ s: { r: 0, c: 0 }, e: { r: 0, c: aoa[0].length - 1 } }]
  return ws
}

function safeSheetName(name, used) {
  let base = String(name || '数据').replace(/[\\/?*[\]:]/g, '_').slice(0, 28) || '数据'
  let n = base
  let i = 2
  while (used.has(n)) n = `${base}_${i++}`
  used.add(n)
  return n
}

// 导出单个组件数据
async function exportItem(item) {
  const XLSX = await import('xlsx')
  const aoa = itemAoa(item)
  if (!aoa) return ElMessage.warning('该组件暂无数据')
  const wb = XLSX.utils.book_new()
  XLSX.utils.book_append_sheet(wb, aoaToSheet(XLSX, aoa), safeSheetName(item.title || '数据', new Set()))
  XLSX.writeFile(wb, `${dash.value.name || '报表'}-${item.title || item.i}.xlsx`)
  ElMessage.success('已导出')
}

/* ---------- 导出 / 打印选择框：由用户勾选本页哪些组件 ---------- */
const TYPE_ICON = { chart: 'chart-bar', table: 'table', kpi: 'kpi', text: 'text' }
const expDlg = ref(false)
const expMode = ref('export') // export | print
const expSel = ref([])

const exportableItems = () => layout.value.filter((it) => it.type !== 'text' && itemAoa(it))

function openExportDlg(mode) {
  const items = exportableItems()
  if (!items.length) return ElMessage.warning('页面暂无可导出/打印的数据组件')
  expMode.value = mode
  expSel.value = items.map((it) => it.i) // 默认全选
  expDlg.value = true
}

const allChecked = () => {
  const ids = exportableItems().map((it) => it.i)
  return ids.length > 0 && expSel.value.length === ids.length
}

function toggleAll(checked) {
  expSel.value = checked ? exportableItems().map((it) => it.i) : []
}

function confirmExportDlg() {
  if (!expSel.value.length) return ElMessage.warning('请至少选择一个组件')
  const sel = expSel.value.slice()
  expDlg.value = false
  if (expMode.value === 'export') exportItems(sel)
  else setTimeout(() => doPrint(sel), 200) // 等弹窗关闭再打印
}

// 导出勾选的组件（每个组件一个工作表）
async function exportItems(ids) {
  const XLSX = await import('xlsx')
  const wb = XLSX.utils.book_new()
  const used = new Set()
  let count = 0
  for (const it of layout.value) {
    if (!ids.includes(it.i)) continue
    const aoa = itemAoa(it)
    if (!aoa) continue
    XLSX.utils.book_append_sheet(wb, aoaToSheet(XLSX, aoa), safeSheetName(it.title, used))
    count += 1
  }
  if (!count) return ElMessage.warning('所选组件暂无可导出的数据')
  XLSX.writeFile(wb, `${dash.value.name || '报表'}-${new Date().toISOString().slice(0, 10)}.xlsx`)
  const titles = layout.value
    .filter((it) => ids.includes(it.i))
    .map((it) => it.title)
    .join('、')
  reportAudit('export', `导出 ${count} 个组件：${titles}`)
  ElMessage.success(`已导出 ${count} 个组件的数据`)
}

// 打印勾选的组件：未勾选的临时标记 print-hidden，打印后移除
function doPrint(ids) {
  const sel = new Set(ids)
  const added = []
  for (const el of document.querySelectorAll('.view-canvas .vgl-item')) {
    const id = el.querySelector('.comp-card')?.getAttribute('data-comp')
    if (id && !sel.has(id)) {
      el.classList.add('print-hidden')
      added.push(el)
    }
  }
  window.print()
  added.forEach((el) => el.classList.remove('print-hidden'))
  reportAudit('print', `打印 ${sel.size} 个组件`)
}

// 审计上报：导出/打印留痕
function reportAudit(action, detail) {
  api
    .post('/audit/logs', {
      action,
      target_id: String(dash.value.id || ''),
      target_name: dash.value.name || '',
      detail,
    })
    .catch(() => {})
}

// 分享：复制当前报表链接（需 share 权限）
async function shareLink() {
  try {
    await navigator.clipboard.writeText(location.href)
    ElMessage.success('报表链接已复制，可发给有权限的同事打开')
  } catch {
    ElMessage.warning(location.href)
  }
}

/* ---------------- AI 分析抽屉 ---------------- */
const aiRef = ref(null)

function openAi(item) {
  aiRef.value?.open(item, () => chartData[item.i])
}

/* ---------------- 指标历史趋势：每日作业追加的快照，环比/回看 ---------------- */
const histDlg = ref(false)
const histTitle = ref('')
const histRows = ref([])
const histChartItem = {
  type: 'chart',
  subtype: 'line',
  data: { dimensions: [{ field: 'date' }], measures: [{ field: 'value', agg: 'sum' }] },
  style: { legend: false },
}

async function openHistory(item) {
  histTitle.value = item.title || item.i
  histDlg.value = true
  histRows.value = []
  try {
    histRows.value = await api.get(`/dashboards/${dash.value.id}/history`, { params: { item: item.i } })
  } catch {
    histRows.value = []
  }
}

onMounted(async () => {
  try {
    datasets.value = await api.get('/datasets')
    setDatasetMetas(datasets.value)
  } catch {
    datasets.value = [] // 无数据集菜单时降级：组件参数不显示，图表仍正常渲染
  }
  const d = await api.get(`/dashboards/${route.params.id}`)
  dash.value = d
  let parsed = {}
  try {
    parsed = JSON.parse(d.layout || '{}')
  } catch {
    parsed = {}
  }
  layout.value = parsed.items || []
  savedParams.value = parsed.params || {}
  refreshMin.value = parsed.refresh?.interval || 0
  layoutMeta.value = parsed.refresh ? { refresh: parsed.refresh } : {}
  // 恢复参数：本机上次取值 > 报表设计时保存的取值（键均为 数据集id.参数名）
  let localVals = {}
  try {
    localVals = JSON.parse(localStorage.getItem(`minibi_vp_${dash.value.id}`) || '{}')
  } catch {
    localVals = {}
  }
  for (const [k, v] of Object.entries({ ...savedParams.value, ...localVals })) {
    if (v !== '' && v != null) viewParams[k] = v
  }
  refreshAll()
  startAutoRefresh()
})
</script>

<style scoped>
.view-page { height: 100%; display: flex; flex-direction: column; overflow: hidden; }

/* 工具栏：半透明磨砂表面 + 底部细边框（与 .app-header 同一视觉语言） */
.view-toolbar {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 9px 18px;
  background: color-mix(in srgb, var(--mb-surface) 86%, transparent);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
  border-bottom: 1px solid var(--mb-border);
  flex: none;
  position: relative;
  z-index: 5;
}
/* 间距节奏统一由 gap 负责，清掉 Element 相邻按钮自带 margin（inline margin-left:auto 仍生效） */
.view-toolbar :deep(.el-button + .el-button) { margin-left: 0; }
.btn-ico { margin-right: 6px; vertical-align: -2px; }
.view-title {
  font-size: var(--mb-fs-title);
  font-weight: 700;
  letter-spacing: -0.01em;
  color: var(--mb-text);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 340px;
}
.view-desc {
  color: var(--mb-text-3);
  font-size: var(--mb-fs-small);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 380px;
}
/* 自动刷新状态：弱化信息收进胶囊，不抢工具栏主操作 */
.refresh-tip {
  color: var(--mb-text-3);
  font-size: var(--mb-fs-tiny);
  white-space: nowrap;
  padding: 3px 10px;
  border-radius: 999px;
  background: var(--mb-surface-3);
}
.alert-msg { font-size: var(--mb-fs-tiny); color: var(--el-color-danger); margin-top: 2px; line-height: 1.6; }
.comp-error {
  height: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  text-align: center;
  padding: 12px;
  color: var(--mb-text-2);
}
.view-canvas { flex: 1; overflow: auto; background: var(--minibi-bg, var(--mb-bg)); }
/* 组件内参数行：参数跟各自组件走 */
.comp-params {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  padding: 6px 12px;
  border-bottom: 1px solid var(--mb-border);
  background: var(--mb-surface-2);
  flex: none;
}
.cp-label { font-size: var(--mb-fs-tiny); font-weight: 600; color: var(--mb-primary); white-space: nowrap; }
.cp-hint { font-size: var(--mb-fs-tiny); color: var(--mb-text-3); }
/* 书签弹层 */
.bm-head { font-size: var(--mb-fs-tiny); color: var(--mb-text-3); margin-bottom: 6px; }
.bm-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 5px 0;
  border-bottom: 1px dashed var(--mb-border);
}
.bm-name {
  flex: 1;
  cursor: pointer;
  color: var(--mb-primary);
  font-size: var(--mb-fs-small);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  transition: color var(--mb-dur-fast) var(--mb-ease);
}
.bm-name:hover { color: var(--mb-primary-hover); text-decoration: underline; }
/* 下钻面包屑行 */
.drill-bar {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 4px 12px;
  border-bottom: 1px solid var(--mb-border);
  background: var(--mb-surface-2);
  flex: none;
}
.drill-crumb {
  font-size: var(--mb-fs-tiny);
  color: var(--mb-primary);
  cursor: pointer;
  transition: color var(--mb-dur-fast) var(--mb-ease);
}
.drill-crumb:hover { color: var(--mb-primary-hover); }
.drill-crumb.current { color: var(--mb-text); font-weight: 600; cursor: default; }
</style>
