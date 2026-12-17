<template>
  <div class="page">
    <div class="page-header">
      <div>
        <h2 class="page-title">SQL 示例库</h2>
        <div class="page-sub">
          沉淀「问题 → SQL」示例对。AI 问数与 NL2SQL 时自动召回相似示例注入提示词——<b>示例越多，问数越准</b>
        </div>
      </div>
      <div style="display: flex; gap: 8px">
        <el-input
          v-model="keyword"
          placeholder="搜索问题 / SQL"
          clearable
          style="width: 240px"
          @keyup.enter="load"
          @clear="load"
        />
        <el-button @click="load">搜索</el-button>
        <el-button v-if="isAdmin()" type="primary" @click="openCreate">＋ 添加示例</el-button>
      </div>
    </div>

    <el-table :data="list" border>
      <el-table-column type="index" label="#" width="55" />
      <el-table-column prop="question" label="问题" min-width="240" show-overflow-tooltip />
      <el-table-column label="SQL" min-width="320">
        <template #default="{ row }">
          <span class="mono">{{ row.sql_text.replace(/\s+/g, ' ').slice(0, 90) }}</span>
        </template>
      </el-table-column>
      <el-table-column label="数据源" width="150">
        <template #default="{ row }">{{ dsName(row.datasource_id) || '通用' }}</template>
      </el-table-column>
      <el-table-column label="更新时间" width="170">
        <template #default="{ row }">{{ (row.created_at || '').replace('T', ' ').slice(0, 19) }}</template>
      </el-table-column>
      <el-table-column label="操作" width="150" fixed="right">
        <template #default="{ row }">
          <el-button v-if="isAdmin()" size="small" @click="openEdit(row)">编辑</el-button>
          <el-button v-if="isAdmin()" size="small" type="danger" plain @click="remove(row)">删除</el-button>
        </template>
      </el-table-column>
      <template #empty>
        <el-empty :image-size="90" description="暂无 SQL 示例——添加「问题 → SQL」示例对，让 AI 问数越用越准" />
      </template>
    </el-table>

    <el-dialog v-model="dlg" :title="form.id ? '编辑示例' : '添加示例'" width="680px">
      <el-form label-width="90px">
        <el-form-item label="问题" required>
          <el-input v-model="form.question" type="textarea" :rows="2" placeholder="用户的自然语言问题，如：各大区月度销售额趋势" />
        </el-form-item>
        <el-form-item label="SQL" required>
          <el-input v-model="form.sql_text" type="textarea" :rows="6" placeholder="对应的 SQL 查询" class="mono" />
        </el-form-item>
        <el-form-item label="数据源">
          <el-select v-model="form.datasource_id" clearable style="width: 100%" placeholder="可选：限定该示例只在指定数据源召回">
            <el-option v-for="d in datasources" :key="d.id" :value="d.id" :label="`${d.name}（${d.db_type}）`" />
          </el-select>
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="form.remark" placeholder="可选" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dlg = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="save">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import api from '../api'
import { ElMessage, ElMessageBox } from 'element-plus'
import { isAdmin } from '../store/user'

const list = ref([])
const datasources = ref([])
const keyword = ref('')
const dlg = ref(false)
const saving = ref(false)
const form = reactive({})

const dsName = (id) => datasources.value.find((d) => d.id === id)?.name || ''

async function load() {
  list.value = await api.get('/sql-examples', { params: { keyword: keyword.value, limit: 200 } })
}

function openCreate() {
  Object.assign(form, { id: null, question: '', sql_text: '', datasource_id: null, remark: '' })
  dlg.value = true
}

function openEdit(row) {
  Object.assign(form, { ...row })
  dlg.value = true
}

async function save() {
  if (!form.question.trim() || !form.sql_text.trim()) return ElMessage.warning('问题与 SQL 均必填')
  saving.value = true
  try {
    const payload = {
      question: form.question,
      sql_text: form.sql_text,
      datasource_id: form.datasource_id || null,
      remark: form.remark || null,
    }
    if (form.id) await api.put(`/sql-examples/${form.id}`, payload)
    else await api.post('/sql-examples', payload)
    ElMessage.success('已保存')
    dlg.value = false
    load()
  } finally {
    saving.value = false
  }
}

async function remove(row) {
  await ElMessageBox.confirm(`确定删除该示例？`, '删除确认', { type: 'warning' })
  await api.delete(`/sql-examples/${row.id}`)
  ElMessage.success('已删除')
  load()
}

onMounted(async () => {
  await load()
  try {
    datasources.value = await api.get('/datasources')
  } catch {
    datasources.value = []
  }
})
</script>

<style scoped>
.mono { font-family: Consolas, Monaco, monospace; font-size: var(--mb-fs-tiny); color: var(--mb-text-2); }
</style>
