<template>
  <div class="page">
    <div class="page-header">
      <div>
        <h2 class="page-title">数据集管理</h2>
        <div class="page-sub">基于表、视图、存储过程或自定义 SQL 创建可复用的数据集</div>
      </div>
      <el-button v-if="isAdmin()" type="primary" @click="openCreate">＋ 新建数据集</el-button>
    </div>

    <div class="table-card">
      <el-table :data="list" border>
        <el-table-column prop="id" label="ID" width="60" />
        <el-table-column prop="name" label="名称" min-width="170" />
        <el-table-column label="类型" width="110">
          <template #default="{ row }">
            <el-tag :type="kindTag(row.kind)">{{ kindLabel(row.kind) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="datasource_name" label="数据源" min-width="150" />
        <el-table-column label="同步策略" width="150">
          <template #default="{ row }">
            <el-tag :type="syncTag(row)" size="small">{{ syncLabel(row) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="来源" min-width="220">
          <template #default="{ row }">
            <span class="mono">{{ shortSource(row) }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="description" label="描述" min-width="140" />
        <el-table-column label="操作" width="280" fixed="right">
          <template #default="{ row }">
            <el-button size="small" type="primary" plain @click="openPreview(row)">预览</el-button>
            <el-button v-if="isAdmin()" size="small" @click="openFieldMeta(row)"><AppIcon name="tag" :size="13" class="btn-ico" />语义</el-button>
            <el-button v-if="isAdmin()" size="small" @click="openEdit(row)">编辑</el-button>
            <el-button v-if="isAdmin()" size="small" type="danger" plain @click="remove(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <el-dialog v-model="dlg" :title="form.id ? '编辑数据集' : '新建数据集'" width="720px" top="6vh">
      <el-form :model="form" label-width="100px">
        <el-form-item label="名称" required>
          <el-input v-model="form.name" />
        </el-form-item>
        <el-form-item label="数据源" required>
          <el-select v-model="form.datasource_id" style="width: 100%" placeholder="选择数据源" @change="onDatasourceChange">
            <el-option v-for="d in datasources" :key="d.id" :value="d.id" :label="`${d.name}（${d.db_type}）`" />
          </el-select>
        </el-form-item>
        <el-form-item label="类型" required>
          <el-radio-group v-model="form.kind" @change="onKindChange">
            <el-radio-button value="table">物理表</el-radio-button>
            <el-radio-button value="view">视图</el-radio-button>
            <el-radio-button value="proc">存储过程</el-radio-button>
            <el-radio-button value="sql">自定义 SQL</el-radio-button>
            <el-radio-button value="mongo">MongoDB 集合</el-radio-button>
          </el-radio-group>
        </el-form-item>

        <el-form-item v-if="form.kind === 'table' || form.kind === 'view' || form.kind === 'mongo'" label="选择对象" required>
          <el-select
            v-model="form.source"
            filterable
            remote
            clearable
            :remote-method="searchObjects"
            :loading="objSearching"
            style="width: 100%"
            placeholder="输入关键字搜索（如表名片段）"
          >
            <el-option v-for="o in objects" :key="o.name" :value="o.name" :label="o.name" />
          </el-select>
          <div class="tips" v-if="objectsTotal > 200">
            该数据源共有 {{ objectsTotal }} 个对象，默认显示前 200 个，请输入关键字过滤
          </div>
        </el-form-item>

        <template v-if="form.kind === 'proc'">
          <el-form-item label="过程/函数" required>
            <el-select
              v-model="form.source"
              filterable
              remote
              clearable
              :remote-method="searchObjects"
              :loading="objSearching"
              style="width: 100%"
              placeholder="输入关键字搜索存储过程/函数"
              @change="onProcPick"
            >
              <el-option v-for="o in objects" :key="o.name" :value="o.name" :label="procLabel(o)" />
            </el-select>
            <div class="tips" v-if="objectsTotal > 200">
              共 {{ objectsTotal }} 个过程/函数，默认显示前 200 个，请输入关键字过滤
            </div>
          </el-form-item>
          <el-form-item v-for="(p, idx) in form.proc_params" :key="idx" :label="p.name + (p.type ? ` (${p.type})` : '')">
            <el-input v-model="p.value" placeholder="参数值" />
          </el-form-item>
        </template>

        <el-form-item v-if="form.kind === 'sql'" label="SQL" required>
          <el-input v-model="form.source" type="textarea" :rows="7" placeholder="SELECT ... 或 EXEC dbo.存储过程 ..." class="mono" />
          <div class="tips">
            支持两类语句（结果均作为数据集）：① 只读查询（SELECT / WITH 开头，报表聚合时以子查询执行）；
            ② <b>单条 EXEC / CALL 存储过程语句</b>，如 EXEC dbo.P_销售报表 {ksrq}，聚合时自动本地汇总
          </div>
          <div class="tips">
            支持 SQL 参数：写作 <b>{参数名}</b> 或 <b>${参数名}</b>（如 WHERE FDATE &gt;= {ksrq}），保存后可在预览/图表中使用；
            从其他报表工具迁移的 [可选块] / 方括号参数模板会自动展平
          </div>
        </el-form-item>

        <el-form-item v-if="form.kind === 'sql' && sqlParamNames.length" label="SQL 参数">
          <div style="width: 100%">
            <div v-for="p in form.sql_params" :key="p.name" class="row-line param-line">
              <el-tag style="width: 110px; text-align: center" :title="p.name">{{ p.name }}</el-tag>
              <el-input v-model="p.label" placeholder="显示名，如：开始日期" style="width: 140px" clearable />
              <el-select v-model="p.type" style="width: 96px">
                <el-option value="text" label="文本" />
                <el-option value="date" label="日期" />
                <el-option value="number" label="数字" />
              </el-select>
              <el-input v-model="p.value" :placeholder="valuePlaceholder(p.type)" style="flex: 1" clearable />
            </div>
            <div class="tips">
              显示名会展示给报表查看者（不填则显示参数名）；类型决定查看页的输入控件（日期=日期选择器）；字符串参数自动加引号，数字直接替换
            </div>
          </div>
        </el-form-item>

        <el-form-item v-if="isProcSrc" label="结果集">
          <el-input-number v-model="form.result_index" :min="1" :max="9" style="width: 160px" />
          <div class="tips" style="width: 100%">
            存储过程返回多个结果集时，选择第几个作为数据集；保存后点「预览数据」可切换查看每个结果集的内容
          </div>
        </el-form-item>

        <el-divider class="form-sep" />

        <el-form-item label="同步策略">
          <div style="display: flex; gap: 8px; align-items: center; width: 100%">
            <el-select v-model="form.sync_strategy" style="width: 220px">
              <el-option label="实时（OLTP 直连）" value="realtime" />
              <el-option label="准实时（缓存批处理）" value="cache" />
              <el-option label="离线（T+1 每日快照）" value="daily" />
            </el-select>
            <el-input-number v-if="form.sync_strategy === 'cache'" v-model="form.cache_ttl" :min="1" :max="1440" style="width: 110px" />
            <span v-if="form.sync_strategy === 'cache'" class="tips">分钟</span>
          </div>
          <div class="tips" style="width: 100%">
            实时=每次查询直连源库；准实时=结果缓存 N 分钟、到期自动回源，减轻源库压力；离线 T+1=每天首次访问生成当日快照、全天不查源库。查看页手动刷新可强制回源。
          </div>
        </el-form-item>

        <el-divider class="form-sep" />

        <el-form-item label="描述">
          <el-input v-model="form.description" type="textarea" :rows="2" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="previewInDlg">预览数据</el-button>
        <el-button @click="dlg = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="save">保存</el-button>
      </template>

      <div v-if="dlgPreview">
        <el-divider content-position="left">预览（{{ dlgPreview.row_count }} 行）</el-divider>
        <div class="table-card">
          <el-table :data="dlgPreview.rows" size="small" border max-height="300">
            <el-table-column v-for="c in dlgPreview.columns" :key="c" :prop="c" :label="c" min-width="120" />
          </el-table>
        </div>
      </div>
    </el-dialog>

    <el-dialog v-model="pvDlg" :title="`预览 — ${pvRow?.name || ''}`" width="880px" top="6vh">
      <template v-if="pvParams.length">
        <el-form label-width="140px" style="margin-bottom: 8px">
          <el-form-item v-for="p in pvParams" :key="p.name" :label="`参数 ${p.name}`" style="margin-bottom: 8px">
            <el-input v-model="p.value" placeholder="参数值" style="width: 320px" @keyup.enter="doPreview" />
          </el-form-item>
          <el-button type="primary" :loading="pvLoading" @click="doPreview">开始预览</el-button>
        </el-form>
      </template>

      <template v-if="(pvData.result_sets || []).length > 1">
        <el-alert
          type="info"
          :closable="false"
          style="margin-bottom: 8px"
          :title="`该语句返回了 ${pvData.result_sets.length} 个结果集，可切换查看内容`"
        />
        <div style="display: flex; align-items: center; gap: 10px; margin-bottom: 8px; flex-wrap: wrap">
          <el-tabs v-model="pvActiveSet" style="flex: 1; min-width: 300px">
            <el-tab-pane
              v-for="s in pvData.result_sets"
              :key="s.index"
              :name="String(s.index)"
              :label="`结果${s.index}（${s.row_count} 行）`"
            />
          </el-tabs>
          <el-select v-model="pvUseIndex" style="width: 170px" size="small">
            <el-option v-for="s in pvData.result_sets" :key="s.index" :value="s.index" :label="`使用结果${s.index}`" />
          </el-select>
          <el-button size="small" type="primary" :disabled="pvUseIndex === (pvRow?.result_index || 1)" @click="applyResultIndex">
            应用为数据集
          </el-button>
        </div>
      </template>

      <div class="table-card">
        <el-table :data="activePvRows" size="small" border max-height="480" v-loading="pvLoading">
          <el-table-column v-for="c in activePvColumns" :key="c" :prop="c" :label="c" min-width="130" />
        </el-table>
      </div>
      <div class="tips" style="margin-top: 8px">
        共 {{ activePvMeta.row_count }} 行<template v-if="activePvMeta.truncated">（已截断）</template>
      </div>
    </el-dialog>

    <!-- 字段语义标注：别名 / 角色 / 格式 -->
    <el-dialog v-model="fmDlg" :title="`字段语义标注 — ${fmRow?.name || ''}`" width="860px" top="6vh">
      <div class="tips" style="margin-bottom: 10px">
        给字段标注别名、语义角色与展示格式；保存后编辑器字段下拉、报表表头与单元格格式即时生效。角色默认按原始类型推断（日期/数值/维度）
      </div>
      <template v-if="fmParams.length">
        <el-form label-position="left" label-width="80px">
          <el-form-item v-for="p in fmParams" :key="p.name" :label="`参数 ${p.name}`" style="margin-bottom: 8px">
            <el-input v-model="p.value" placeholder="参数值，如 2026-01-01" style="width: 320px" @keyup.enter="loadFmFields" />
          </el-form-item>
        </el-form>
        <el-button type="primary" size="small" :loading="fmLoading" style="margin-bottom: 10px" @click="loadFmFields">
          加载字段
        </el-button>
      </template>
      <el-alert v-if="fmError" :title="fmError" type="warning" :closable="false" style="margin-bottom: 8px" />
      <div class="table-card">
        <el-table v-loading="fmLoading" :data="fmFields" border size="small" max-height="52vh">
          <el-table-column prop="name" label="字段" width="150" />
          <el-table-column prop="type" label="原始类型" width="110" />
          <el-table-column label="语义角色" width="110">
            <template #default="{ row }">
              <el-select v-model="row.role" size="small" @change="row.format = ''">
                <el-option label="维度" value="dimension" />
                <el-option label="数值" value="number" />
                <el-option label="日期" value="date" />
              </el-select>
            </template>
          </el-table-column>
          <el-table-column label="别名（显示名）">
            <template #default="{ row }">
              <el-input v-model="row.alias" size="small" clearable maxlength="30" placeholder="如：销售额（不含税）" />
            </template>
          </el-table-column>
          <el-table-column label="展示格式" width="150">
            <template #default="{ row }">
              <el-select v-model="row.format" size="small" placeholder="默认">
                <template v-if="row.role === 'number'">
                  <el-option v-for="o in NUMBER_FORMATS" :key="o.value" :label="o.label" :value="o.value" />
                </template>
                <template v-else-if="row.role === 'date'">
                  <el-option v-for="o in DATE_FORMATS" :key="o.value" :label="o.label" :value="o.value" />
                </template>
              </el-select>
            </template>
          </el-table-column>
        </el-table>
      </div>
      <template #footer>
        <el-button @click="fmDlg = false">取消</el-button>
        <el-button type="primary" :loading="fmSaving" @click="saveFieldMeta">保存标注</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import api from '../api'
import { ElMessage, ElMessageBox } from 'element-plus'
import { isAdmin } from '../store/user'
import AppIcon from '../components/AppIcon.vue'
import { DATE_FORMATS, NUMBER_FORMATS, inferRole, setDatasetMetas } from '../utils/fieldMeta'

const list = ref([])
const datasources = ref([])
const objects = ref([])
const objectsTotal = ref(0)
const objSearching = ref(false)
const dlg = ref(false)
const saving = ref(false)
const form = reactive({})
const dlgPreview = ref(null)

const pvDlg = ref(false)
const pvRow = ref(null)
const pvData = ref({ columns: [], rows: [] })
const pvLoading = ref(false)
const pvParams = ref([])
const pvActiveSet = ref('1')
const pvUseIndex = ref(1)

const syncLabel = (row) =>
  row.sync_strategy === 'cache' ? `准实时 ${row.cache_ttl || 5}min` : { daily: '离线 T+1', realtime: '实时直连' }[row.sync_strategy] || '实时直连'
const syncTag = (row) => ({ realtime: '', cache: 'warning', daily: 'success' }[row.sync_strategy] || 'info')

const isProcSrc = computed(
  () => form.kind === 'sql' && /^(EXEC|EXECUTE|CALL)\b/i.test((form.source || '').trim()),
)

// 预览弹窗的活动结果集（单结果集时回退到顶层 rows）
const activeSet = computed(() => {
  const sets = pvData.value.result_sets || []
  if (!sets.length) return null
  return sets.find((s) => String(s.index) === String(pvActiveSet.value)) || sets[0]
})
const activePvRows = computed(() => (activeSet.value ? activeSet.value.rows : pvData.value.rows))
const activePvColumns = computed(() => (activeSet.value ? activeSet.value.columns : pvData.value.columns))
const activePvMeta = computed(() =>
  activeSet.value
    ? { row_count: activeSet.value.row_count, truncated: activeSet.value.truncated }
    : { row_count: pvData.value.row_count, truncated: pvData.value.truncated },
)

const KIND_LABEL = { table: '物理表', view: '视图', proc: '存储过程', sql: 'SQL', mongo: 'MongoDB 集合' }
const kindLabel = (k) => KIND_LABEL[k] || k

/* ---------- 字段语义标注：别名 / 角色（维度·数值·日期）/ 展示格式 ---------- */
const fmDlg = ref(false)
const fmRow = ref(null)
const fmFields = ref([])
const fmLoading = ref(false)
const fmSaving = ref(false)
const fmParams = ref([]) // 参数化 SQL 数据集：取字段前需填参数
const fmError = ref('')

async function openFieldMeta(row) {
  fmRow.value = row
  fmDlg.value = true
  fmError.value = ''
  fmFields.value = []
  fmParams.value = (row.sql_params || []).map((p) => ({ name: p.name, value: p.value ?? '' }))
  await loadFmFields()
}

async function loadFmFields() {
  fmLoading.value = true
  fmError.value = ''
  try {
    const fields = await api.post(`/datasets/${fmRow.value.id}/fields`, { params: paramObj(fmParams.value) })
    const meta = fmRow.value.field_meta || {}
    fmFields.value = fields.map((f) => ({
      name: f.name,
      type: f.type,
      role: f.role || inferRole(f.type),
      alias: meta[f.name]?.alias || '',
      format: meta[f.name]?.format || '',
    }))
  } catch {
    fmFields.value = []
    if (fmParams.value.length) fmError.value = '字段加载失败：请先填写 SQL 参数值，再点「加载字段」'
  } finally {
    fmLoading.value = false
  }
}

async function saveFieldMeta() {
  fmSaving.value = true
  try {
    const meta = {}
    for (const f of fmFields.value) {
      const entry = {}
      if (f.alias && f.alias.trim()) entry.alias = f.alias.trim()
      if (f.role && f.role !== inferRole(f.type)) entry.role = f.role
      if (f.format) entry.format = f.format
      if (Object.keys(entry).length) meta[f.name] = entry
    }
    const updated = await api.put(`/datasets/${fmRow.value.id}`, { field_meta: meta })
    Object.assign(fmRow.value, updated)
    setDatasetMetas([updated]) // 本页及后续打开的报表即时使用新标注
    ElMessage.success('标注已保存，报表表头别名与格式即时生效')
    fmDlg.value = false
  } catch {
    /* 拦截器已提示 */
  } finally {
    fmSaving.value = false
  }
}
const kindTag = (k) => ({ table: '', view: 'success', proc: 'warning', sql: 'info' }[k] || '')
const shortSource = (row) => (row.kind === 'sql' ? row.source.replace(/\s+/g, ' ').slice(0, 60) : row.source)
const procLabel = (o) => `${o.name}${o.params?.length ? `（${o.params.length} 参数）` : ''}`

// —— SQL 参数：从 SQL 文本中识别 {参数名}，与 form.sql_params 双向同步 ——
const sqlParamNames = computed(() => {
  if (form.kind !== 'sql' || !form.source) return []
  const names = []
  for (const m of form.source.matchAll(/\{([A-Za-z0-9_\u3400-\u4dbf\u4e00-\u9fff]{1,50})\}/g)) {
    if (!['fn', 'd', 't', 'ts', 'oj', 'call'].includes(m[1].toLowerCase()) && !names.includes(m[1])) names.push(m[1])
  }
  return names
})

watch(sqlParamNames, (names) => {
  const kept = (form.sql_params || []).filter((p) => names.includes(p.name))
  for (const n of names) {
    if (!kept.some((p) => p.name === n)) kept.push({ name: n, value: '', label: '', type: 'text' })
  }
  form.sql_params = kept
})

const valuePlaceholder = (t) => (t === 'date' ? '默认日期，如 2026-01-01' : t === 'number' ? '默认数字，如 100' : '默认值，如 2026-01-01')

const paramObj = (params) => {
  const o = {}
  for (const p of params || []) if (p.name && p.value !== '' && p.value != null) o[p.name] = p.value
  return o
}

async function load() {
  list.value = await api.get('/datasets')
  datasources.value = await api.get('/datasources')
}

async function loadObjects(search = '') {
  objects.value = []
  objectsTotal.value = 0
  // 自定义 SQL 类型不需要对象列表（objects 接口仅支持 table/view/procedure），不请求避免无谓报错
  if (!form.datasource_id || form.kind === 'sql') return
  const kindParam = form.kind === 'proc' ? 'procedure' : form.kind === 'mongo' ? 'table' : form.kind
  objSearching.value = true
  try {
    const res = await api.get(`/datasources/${form.datasource_id}/objects`, {
      params: { kind: kindParam, search: search || '', limit: 200 },
    })
    objects.value = res.items
    objectsTotal.value = res.total
  } catch {
    /* SQLite 无存储过程等 */
  } finally {
    objSearching.value = false
  }
}

function searchObjects(query) {
  loadObjects(query)
}

function onDatasourceChange() {
  form.source = '' // 切换数据源后清除已选对象
  loadObjects('')
}

function onKindChange() {
  form.source = ''
  form.sql_params = []
  form.proc_params = []
  form.proc_mode = null
  loadObjects()
}

function onProcPick(name) {
  const o = objects.value.find((x) => x.name === name)
  form.proc_params = (o?.params || []).map((p) => ({ ...p, value: '' }))
  form.proc_mode = o?.mode || 'call'
}

function openCreate() {
  Object.assign(form, { id: null, name: '', datasource_id: datasources.value[0]?.id, kind: 'table', source: '', sql_params: [], result_index: 1, proc_params: [], proc_mode: null, description: '', sync_strategy: 'realtime', cache_ttl: 5 })
  dlgPreview.value = null
  dlg.value = true
  loadObjects()
}

async function openEdit(row) {
  Object.assign(form, {
    id: row.id,
    name: row.name,
    datasource_id: row.datasource_id,
    kind: row.kind,
    source: row.source,
    sql_params: (row.sql_params || []).map((p) => ({ ...p })),
    result_index: row.result_index || 1,
    proc_params: (row.proc_params || []).map((p) => ({ ...p })),
    proc_mode: row.proc_mode,
    description: row.description || '',
    sync_strategy: row.sync_strategy || 'realtime',
    cache_ttl: row.cache_ttl || 5,
  })
  dlgPreview.value = null
  dlg.value = true
  await loadObjects()
  // 回填已有参数值
  const saved = row.proc_params || []
  saved.forEach((p, i) => {
    if (form.proc_params[i]) form.proc_params[i].value = p.value ?? ''
  })
}

async function previewInDlg() {
  if (!form.datasource_id || !form.source) return ElMessage.warning('请先选择数据源并填写来源')
  if (form.id) {
    // 已保存：走数据集预览（SQL 数据集带上当前参数值）
    dlgPreview.value = await api.post(`/datasets/${form.id}/preview`, {
      limit: 50,
      params: form.kind === 'sql' ? paramObj(form.sql_params) : null,
    })
  } else {
    // 未保存的数据集：走数据源级预览
    if (form.kind === 'proc') {
      dlgPreview.value = await api.post(`/datasources/${form.datasource_id}/proc`, {
        name: form.source, params: form.proc_params.map((p) => p.value), mode: form.proc_mode || 'call', limit: 50,
      })
    } else if (form.kind === 'sql') {
      ElMessage.warning('自定义 SQL 数据集请先保存后再预览')
      return
    } else {
      dlgPreview.value = await api.get(`/datasources/${form.datasource_id}/preview`, { params: { name: form.source, kind: form.kind, limit: 50 } })
    }
  }
}

async function save() {
  if (!form.name) return ElMessage.warning('请填写名称')
  if (!form.source) return ElMessage.warning('请填写数据来源')
  saving.value = true
  try {
    const payload = {
      name: form.name,
      datasource_id: form.datasource_id,
      kind: form.kind,
      source: form.source,
      sql_params: form.kind === 'sql' ? form.sql_params : null,
      result_index: form.kind === 'sql' ? form.result_index || 1 : 1,
      proc_params: form.kind === 'proc' ? form.proc_params : null,
      proc_mode: form.kind === 'proc' ? form.proc_mode : null,
      description: form.description,
      sync_strategy: form.sync_strategy || 'realtime',
      cache_ttl: form.cache_ttl || 5,
    }
    if (form.id) await api.put(`/datasets/${form.id}`, payload)
    else await api.post('/datasets', payload)
    ElMessage.success('保存成功')
    dlg.value = false
    load()
  } catch {
    /* 拦截器已提示 */
  } finally {
    saving.value = false
  }
}

async function openPreview(row) {
  pvRow.value = row
  pvParams.value = (row.sql_params || []).map((p) => ({ name: p.name, value: p.value ?? '' }))
  pvDlg.value = true
  if (pvParams.value.length) {
    pvData.value = { columns: [], rows: [] } // 有参数时等用户确认取值
  } else {
    await doPreview()
  }
}

async function doPreview() {
  pvLoading.value = true
  try {
    pvData.value = await api.post(`/datasets/${pvRow.value.id}/preview`, {
      limit: 100,
      params: paramObj(pvParams.value),
    })
    // 已存结果集序号若超出实际返回数（过程结果集数量可能变化），回退到第 1 个
    const sets = pvData.value.result_sets || []
    let cur = pvRow.value.result_index || 1
    if (sets.length && !sets.some((s) => s.index === cur)) cur = 1
    pvActiveSet.value = String(cur)
    pvUseIndex.value = cur
  } catch {
    /* 拦截器已提示 */
  } finally {
    pvLoading.value = false
  }
}

async function applyResultIndex() {
  await api.put(`/datasets/${pvRow.value.id}`, { result_index: pvUseIndex.value })
  pvRow.value = { ...pvRow.value, result_index: pvUseIndex.value }
  ElMessage.success(`已设置为使用结果${pvUseIndex.value}，图表将按此结果集取数`)
  load()
}

async function remove(row) {
  await ElMessageBox.confirm(`确定删除数据集「${row.name}」？`, '删除确认', { type: 'warning' })
  await api.delete(`/datasets/${row.id}`)
  ElMessage.success('已删除')
  load()
}

onMounted(load)
</script>

<style scoped>
/* 数据表卡片：容器承载外框/圆角/溢出，表格自身外框线隐藏 */
.table-card {
  background: var(--mb-surface);
  border: 1px solid var(--mb-border);
  border-radius: var(--mb-r-md);
  overflow: hidden;
}
.page > .table-card {
  box-shadow: var(--mb-shadow-sm);
  animation: mb-card-in 0.5s var(--mb-ease) both;
  transition: box-shadow var(--mb-dur) var(--mb-ease), border-color var(--mb-dur) var(--mb-ease);
}
.page > .table-card:hover { box-shadow: var(--mb-shadow-md); border-color: var(--mb-border-strong); }
.table-card :deep(.el-table--border::before),
.table-card :deep(.el-table--border::after),
.table-card :deep(.el-table__inner-wrapper::before),
.table-card :deep(.el-table__inner-wrapper::after),
.table-card :deep(.el-table__border-left-patch),
.table-card :deep(.el-table__border-bottom-patch),
.table-card :deep(.el-table__border-right-patch) { display: none; }
.table-card :deep(.el-table--border .el-table__row > .el-table__cell:last-child),
.table-card :deep(.el-table--border .el-table__header-wrapper tr > th.el-table__cell:last-child) { border-right: none; }

/* 弹窗内表单分组分隔线：统一间距节奏 */
.form-sep { margin: 4px 0 20px; }

/* 等宽代码文本 */
.mono { font-family: Consolas, Monaco, 'Courier New', monospace; font-size: var(--mb-fs-tiny); }

/* SQL 编辑区：深色代码底 + 圆角，聚焦时泛虹紫光环 */
.mono :deep(.el-textarea__inner) {
  background: #191e2b;
  color: #c8d0e0;
  border-radius: var(--mb-r-sm);
  padding: 12px 14px;
  line-height: 1.7;
  font-size: var(--mb-fs-small);
  caret-color: var(--iris-300);
  box-shadow: 0 0 0 1px rgba(255, 255, 255, 0.07) inset;
  transition: box-shadow var(--mb-dur-fast) var(--mb-ease);
}
.mono :deep(.el-textarea__inner::placeholder) { color: rgba(200, 208, 224, 0.35); }
.mono :deep(.el-textarea__inner:focus) {
  box-shadow: 0 0 0 1px var(--iris-400) inset, 0 0 0 4px rgba(106, 99, 240, 0.25);
}

/* 表格内标签：去边框的柔和 chip */
.table-card :deep(.el-tag) { border: none; }

.tips { color: var(--mb-text-3); font-size: var(--mb-fs-tiny); line-height: 1.6; }

.btn-ico { margin-right: 5px; vertical-align: -2px; }

.row-line { display: flex; gap: 8px; align-items: center; margin-bottom: 6px; }

/* SQL 参数行：浅底卡片化，层级更清晰 */
.param-line {
  background: var(--mb-surface-2);
  border: 1px solid var(--mb-border);
  border-radius: var(--mb-r-sm);
  padding: 8px 10px;
  margin-bottom: 8px;
  transition: background var(--mb-dur-fast) var(--mb-ease), border-color var(--mb-dur-fast) var(--mb-ease);
}
.param-line:hover { background: var(--mb-surface-3); border-color: var(--mb-border-strong); }
</style>
