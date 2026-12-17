<template>
  <div class="page">
    <div class="page-header">
      <div>
        <h2 class="page-title">数据源管理</h2>
        <div class="page-sub">支持 MySQL / PostgreSQL / SQL Server / SQLite，可浏览表、视图与存储过程</div>
      </div>
      <el-button v-if="isAdmin()" type="primary" @click="openCreate">＋ 新建数据源</el-button>
    </div>

    <div class="table-card">
      <el-table :data="list" border>
        <el-table-column prop="id" label="ID" width="60" />
        <el-table-column prop="name" label="名称" min-width="170">
          <template #default="{ row }">
            {{ row.name }}
            <el-tag v-if="row.is_demo" size="small" type="success" style="margin-left: 6px">内置</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="类型" width="120">
          <template #default="{ row }">
            <el-tag>{{ typeLabel(row.db_type) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="连接信息" min-width="240">
          <template #default="{ row }">{{ connText(row) }}</template>
        </el-table-column>
        <el-table-column prop="description" label="描述" min-width="150" />
        <el-table-column label="操作" width="300" fixed="right">
          <template #default="{ row }">
            <el-button size="small" @click="test(row)">测试连接</el-button>
            <el-button size="small" type="primary" plain @click="browse(row)">浏览</el-button>
            <el-button v-if="isAdmin()" size="small" @click="openEdit(row)">编辑</el-button>
            <el-button v-if="isAdmin()" size="small" type="danger" plain :disabled="row.is_demo" @click="remove(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <el-dialog v-model="dlg" :title="form.id ? '编辑数据源' : '新建数据源'" width="560px">
      <el-form :model="form" label-width="110px">
        <el-form-item label="名称" required>
          <el-input v-model="form.name" placeholder="例如：生产MySQL" />
        </el-form-item>
        <el-form-item label="数据库类型" required>
          <el-select v-model="form.db_type" :disabled="!!form.id" style="width: 100%" @change="onTypeChange">
            <el-option v-for="t in types" :key="t.value" :value="t.value" :label="t.label" />
          </el-select>
          <div v-if="driverHint" class="tips" style="width: 100%">{{ driverHint }}</div>
        </el-form-item>
        <el-divider class="form-sep" />

        <template v-if="form.db_type && form.db_type !== 'sqlite'">
          <el-form-item label="主机">
            <el-input v-model="form.host" placeholder="127.0.0.1" />
          </el-form-item>
          <el-form-item label="端口">
            <el-input-number v-model="form.port" :min="1" :max="65535" style="width: 180px" />
          </el-form-item>
          <el-form-item v-if="form.db_type !== 'odbc'" label="用户名">
            <el-input v-model="form.username" />
          </el-form-item>
          <el-form-item v-if="form.db_type !== 'odbc'" label="密码">
            <el-input v-model="form.password" type="password" show-password :placeholder="form.id ? '留空表示不修改' : ''" />
          </el-form-item>
          <el-form-item label="数据库">
            <el-input v-model="form.database" :placeholder="dbFieldPlaceholder" />
          </el-form-item>
          <el-form-item v-if="form.db_type === 'sqlserver'" label="ODBC 驱动">
            <el-input v-model="form.odbc_driver" placeholder="ODBC Driver 17 for SQL Server" />
          </el-form-item>
        </template>
        <el-form-item v-else-if="form.db_type === 'sqlite'" label="数据库文件">
          <el-input v-model="form.database" placeholder="请输入服务器上的 SQLite 文件路径" />
        </el-form-item>
        <el-divider class="form-sep" />

        <el-form-item label="描述">
          <el-input v-model="form.description" type="textarea" :rows="2" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dlg = false">取消</el-button>
        <el-button type="primary" @click="save">保存</el-button>
      </template>
    </el-dialog>

    <el-drawer v-model="drawer" :title="`浏览数据对象 — ${current?.name || ''}`" size="72%">
      <div style="display: flex; gap: 16px; height: 100%">
        <div style="width: 300px; display: flex; flex-direction: column; overflow: hidden">
          <el-tabs v-model="objKind" @tab-change="loadObjects()">
            <el-tab-pane label="表" name="table" />
            <el-tab-pane label="视图" name="view" />
            <el-tab-pane label="存储过程" name="procedure" />
          </el-tabs>
          <el-input v-model="objFilter" placeholder="输入关键字过滤（服务端搜索）" size="small" clearable style="margin-bottom: 6px" />
          <div class="obj-total" v-if="objectsTotal">
            共 {{ objectsTotal }} 个<template v-if="objectsTruncated">，仅显示前 {{ objects.length }} 个，可输入关键字缩小范围</template>
          </div>
          <div class="obj-list" v-loading="objSearching">
            <div
              v-for="o in objects"
              :key="o.name"
              class="obj-item"
              :class="{ active: objName === o.name }"
              @click="pickObject(o)"
            >
              {{ o.name }}
              <el-tag v-if="o.mode === 'select_from'" size="small" type="warning" style="margin-left: 6px">函数</el-tag>
              <el-tag v-else-if="o.kind === 'procedure'" size="small" style="margin-left: 6px">过程</el-tag>
            </div>
            <el-empty v-if="!objects.length && !objSearching" description="无匹配对象" :image-size="60" />
          </div>
        </div>
        <div style="flex: 1; overflow: auto; min-width: 0">
          <template v-if="objName">
            <template v-if="objKind !== 'procedure'">
              <h4>字段（{{ fields.length }}）</h4>
              <div class="table-card">
                <el-table :data="fields" size="small" border max-height="200">
                  <el-table-column prop="name" label="字段名" min-width="140" />
                  <el-table-column prop="type" label="类型" width="150" />
                  <el-table-column label="可空" width="70">
                    <template #default="{ row }">{{ row.nullable ? '是' : '否' }}</template>
                  </el-table-column>
                </el-table>
              </div>
              <h4>数据预览</h4>
              <div class="table-card">
                <el-table :data="preview.rows" size="small" border max-height="380" v-loading="previewLoading">
                  <el-table-column v-for="c in preview.columns" :key="c" :prop="c" :label="c" min-width="120" />
                </el-table>
              </div>
            </template>
            <template v-else>
              <h4>{{ procModeLabel }}：{{ objName }}</h4>
              <div v-if="!procParams.length">
                <el-alert type="info" :closable="false" title="该过程没有输入参数" style="margin-bottom: 12px" />
              </div>
              <el-form v-else label-width="180px" style="max-width: 560px">
                <el-form-item v-for="(p, idx) in procParams" :key="idx" :label="p.name + (p.type ? ` (${p.type})` : '')">
                  <el-input v-model="p.value" placeholder="请输入参数值" clearable />
                </el-form-item>
              </el-form>
              <el-button type="primary" :loading="procLoading" @click="runProc">▶ 执行并预览结果</el-button>
              <template v-if="procResult">
                <h4>
                  结果：{{ procResult.row_count }} 行 / {{ procResult.elapsed_ms }}ms
                  <el-tag v-if="procResult.truncated" size="small" type="warning">已截断</el-tag>
                </h4>
                <div class="table-card">
                  <el-table :data="procResult.rows" size="small" border max-height="420">
                    <el-table-column v-for="c in procResult.columns" :key="c" :prop="c" :label="c" min-width="120" />
                  </el-table>
                </div>
              </template>
            </template>
          </template>
          <el-empty v-else description="选择左侧对象查看详情" />
        </div>
      </div>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import api from '../api'
import { ElMessage, ElMessageBox } from 'element-plus'
import { isAdmin } from '../store/user'

const list = ref([])
const types = ref([])
const dlg = ref(false)
const drawer = ref(false)
const current = ref(null)

const form = reactive({})
const objKind = ref('table')
const objects = ref([])
const objectsTotal = ref(0)
const objSearching = ref(false)
const objFilter = ref('')
const objName = ref('')
const fields = ref([])
const preview = ref({ columns: [], rows: [] })
const previewLoading = ref(false)
const procParams = ref([])
const procMode = ref('call')
const procResult = ref(null)
const procLoading = ref(false)

const procModeLabel = computed(() => (procMode.value === 'select_from' ? '函数' : '存储过程'))
const objectsTruncated = computed(() => objectsTotal.value > objects.value.length)

let filterTimer = null
watch(objFilter, () => {
  clearTimeout(filterTimer)
  filterTimer = setTimeout(() => loadObjects(objFilter.value), 300)
})
onBeforeUnmount(() => clearTimeout(filterTimer))

async function load() {
  list.value = await api.get('/datasources')
  if (!types.value.length) types.value = await api.get('/datasources/meta/types')
}
const typeLabel = (v) => types.value.find((t) => t.value === v)?.label || v

function connText(row) {
  if (row.db_type === 'sqlite') return row.database || '-'
  return `${row.username || '-'}@${row.host || '-'}:${row.port || '-'}/${row.database || '-'}`
}

const driverHint = computed(() => (
  {
    dm: '达梦需在后端安装 Python 驱动：pip install dmPython sqlalchemy_dm（安装后重启服务）',
    db2: 'DB2 需在后端安装：pip install ibm_db ibm_db_sa（安装后重启服务）',
    odbc: '通用 ODBC：请自行安装对应厂商 ODBC 驱动（Sybase/Informix/GBase/神通 等），连接串区分大小写',
  }[form.db_type] || ''
))

const dbFieldPlaceholder = computed(() => {
  if (form.db_type === 'odbc') return 'ODBC 连接串（DRIVER={...};SERVER=..;DB=..;UID=..;PWD=..）或 DSN=名称'
  if (form.db_type === 'mongodb') return '数据库名，如 sale_db'
  return '数据库名'
})

function onTypeChange(t) {
  const hit = (types.value || []).find((x) => x.value === t)
  if (hit && hit.default_port) form.port = hit.default_port
}

function openCreate() {
  Object.assign(form, { id: null, name: '', db_type: 'mysql', host: '127.0.0.1', port: 3306, username: '', password: '', database: '', odbc_driver: '', description: '' })
  dlg.value = true
}

function openEdit(row) {
  Object.assign(form, {
    id: row.id,
    name: row.name,
    db_type: row.db_type,
    host: row.host || '127.0.0.1',
    port: row.port,
    username: row.username || '',
    password: '',
    database: row.database || '',
    odbc_driver: row.extra_params?.odbc_driver || '',
    description: row.description || '',
  })
  dlg.value = true
}

async function save() {
  if (!form.name) return ElMessage.warning('请填写名称')
  const payload = {
    name: form.name,
    db_type: form.db_type,
    host: form.host,
    port: form.port,
    username: form.username,
    password: form.password || null,
    database: form.database,
    extra_params: form.odbc_driver ? { odbc_driver: form.odbc_driver } : null,
    description: form.description,
  }
  if (form.id) await api.put(`/datasources/${form.id}`, payload)
  else await api.post('/datasources', payload)
  ElMessage.success('保存成功')
  dlg.value = false
  load()
}

async function test(row) {
  const res = await api.post(`/datasources/${row.id}/test`)
  res.ok ? ElMessage.success(res.message) : ElMessage.error(res.message)
}

async function remove(row) {
  await ElMessageBox.confirm(`确定删除数据源「${row.name}」？其下数据集将被一并删除。`, '删除确认', { type: 'warning' })
  await api.delete(`/datasources/${row.id}`)
  ElMessage.success('已删除')
  load()
}

async function browse(row) {
  current.value = row
  drawer.value = true
  objKind.value = 'table'
  objName.value = ''
  procResult.value = null
  loadObjects()
}

async function loadObjects(search = '') {
  objName.value = ''
  procResult.value = null
  objSearching.value = true
  try {
    const res = await api.get(`/datasources/${current.value.id}/objects`, {
      params: { kind: objKind.value, search: search || '', limit: 200 },
    })
    objects.value = res.items
    objectsTotal.value = res.total
  } catch {
    /* 拦截器已提示 */
  } finally {
    objSearching.value = false
  }
}

async function pickObject(o) {
  objName.value = o.name
  fields.value = []
  preview.value = { columns: [], rows: [] }
  procResult.value = null
  if (objKind.value === 'procedure') {
    procParams.value = (o.params || []).map((p) => ({ ...p, value: '' }))
    procMode.value = o.mode || 'call'
    return
  }
  fields.value = await api.get(`/datasources/${current.value.id}/columns`, { params: { name: o.name, kind: objKind.value } })
  previewLoading.value = true
  try {
    preview.value = await api.get(`/datasources/${current.value.id}/preview`, { params: { name: o.name, kind: objKind.value, limit: 100 } })
  } finally {
    previewLoading.value = false
  }
}

async function runProc() {
  procLoading.value = true
  try {
    procResult.value = await api.post(`/datasources/${current.value.id}/proc`, {
      name: objName.value,
      params: procParams.value.map((p) => p.value),
      mode: procMode.value,
      limit: 500,
    })
  } catch {
    /* 拦截器已提示 */
  } finally {
    procLoading.value = false
  }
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

/* 表格内标签：去边框的柔和 chip */
.table-card :deep(.el-tag) { border: none; }

/* 弹窗内表单分组分隔线：统一间距节奏 */
.form-sep { margin: 4px 0 20px; }

/* 浏览抽屉：对象列表容器 */
.obj-list {
  flex: 1;
  overflow: auto;
  background: var(--mb-surface);
  border: 1px solid var(--mb-border);
  border-radius: var(--mb-r-sm);
}
.obj-item {
  padding: 8px 12px;
  font-size: var(--mb-fs-small);
  color: var(--mb-text-2);
  cursor: pointer;
  border-bottom: 1px solid var(--mb-border);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  transition: background var(--mb-dur-fast) var(--mb-ease), color var(--mb-dur-fast) var(--mb-ease), box-shadow var(--mb-dur-fast) var(--mb-ease);
}
.obj-item:hover { background: var(--mb-surface-2); color: var(--mb-text); }
.obj-item.active {
  background: var(--mb-primary-soft);
  color: var(--mb-primary);
  font-weight: 500;
  box-shadow: inset 2px 0 0 var(--mb-primary);
}
.obj-total { font-size: var(--mb-fs-tiny); color: var(--mb-text-3); margin-bottom: 6px; }

/* 抽屉内小节标题 */
h4 {
  margin: 18px 0 10px;
  font-size: var(--mb-fs-small);
  font-weight: 600;
  color: var(--mb-text);
  letter-spacing: 0.02em;
}
h4:first-child { margin-top: 2px; }
</style>
