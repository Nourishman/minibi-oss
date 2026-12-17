<template>
  <div class="page">
    <div class="page-header">
      <div>
        <h2 class="page-title">审计日志</h2>
        <div class="page-sub">谁在何时查看了、导出、打印了哪些报表（按时间倒序）</div>
      </div>
      <div class="filter-bar">
        <el-input
          v-model="filter.username"
          placeholder="按用户名过滤"
          clearable
          style="width: 180px"
          @keyup.enter="load(1)"
          @clear="load(1)"
        />
        <el-select v-model="filter.action" placeholder="全部动作" clearable style="width: 140px" @change="load(1)">
          <el-option value="view" label="查看报表" />
          <el-option value="export" label="导出报表" />
          <el-option value="print" label="打印报表" />
        </el-select>
        <el-button type="primary" @click="load(1)">查询</el-button>
        <el-button type="danger" :disabled="!sel.length" @click="delSelected">删除所选（{{ sel.length }}）</el-button>
        <el-button type="danger" plain @click="delFiltered">按筛选清空</el-button>
      </div>
    </div>

    <div class="table-card">
      <el-table :data="items" v-loading="loading" @selection-change="(rows) => (sel = rows)">
        <el-table-column type="selection" width="45" />
        <el-table-column prop="created_at" label="时间" width="170" class-name="time-col" />
        <el-table-column prop="username" label="用户" width="130" />
        <el-table-column label="动作" width="110">
          <template #default="{ row }">
            <el-tag :type="tagType(row.action)" size="small" effect="light" round>{{ row.action_label }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="target_name" label="报表" min-width="160" />
        <el-table-column prop="detail" label="详情" min-width="240" show-overflow-tooltip />
        <el-table-column prop="ip" label="来源 IP" width="130" class-name="time-col" />
        <template #empty>
          <el-empty description="暂无审计记录" :image-size="100" />
        </template>
      </el-table>
    </div>

    <div class="table-footer">
      <span class="tips">共 {{ total }} 条</span>
      <el-pagination
        layout="prev, pager, next"
        :total="total"
        :page-size="pageSize"
        :current-page="page"
        @current-change="(p) => load(p)"
      />
    </div>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import api from '../api'

const items = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = 50
const loading = ref(false)
const filter = reactive({ username: '', action: '' })
const sel = ref([])

async function delSelected() {
  if (!sel.value.length) return
  try {
    await ElMessageBox.confirm(`删除选中的 ${sel.value.length} 条审计记录？删除后不可恢复。`, '删除确认', { type: 'warning' })
    const res = await api.delete('/audit/logs', { data: { ids: sel.value.map((r) => r.id) } })
    ElMessage.success(`已删除 ${res.deleted} 条`)
    load(page.value)
  } catch {
    /* 取消或拦截器已提示 */
  }
}

async function delFiltered() {
  const scope = filter.username || filter.action ? '当前筛选条件下' : '全部'
  try {
    await ElMessageBox.confirm(`清空${scope}审计记录（共 ${total.value} 条）？删除后不可恢复。`, '清空确认', { type: 'warning' })
    const res = await api.delete('/audit/logs', { data: { all: true, username: filter.username || '', action: filter.action || '' } })
    ElMessage.success(`已删除 ${res.deleted} 条`)
    load(1)
  } catch {
    /* 取消或拦截器已提示 */
  }
}

const tagType = (a) => ({ view: 'info', export: 'success', print: 'warning' }[a] || '')

async function load(p = 1) {
  page.value = p
  loading.value = true
  try {
    const res = await api.get('/audit/logs', {
      params: {
        page: p,
        page_size: pageSize,
        username: filter.username || undefined,
        action: filter.action || undefined,
      },
    })
    items.value = res.items
    total.value = res.total
  } finally {
    loading.value = false
  }
}

onMounted(() => load(1))
</script>

<style scoped>
.tips { color: var(--mb-text-3); font-size: var(--mb-fs-tiny); }

.filter-bar { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }

/* 表格卡片化 */
.table-card {
  background: var(--mb-surface);
  border: 1px solid var(--mb-border);
  border-radius: var(--mb-r-lg);
  box-shadow: var(--mb-shadow-sm);
  padding: 8px;
  overflow: hidden;
  animation: mb-card-in 0.5s var(--mb-ease) 0.05s both;
  transition: box-shadow var(--mb-dur) var(--mb-ease), border-color var(--mb-dur) var(--mb-ease);
}
.table-card:hover { box-shadow: var(--mb-shadow-md); border-color: var(--mb-border-strong); }

/* 时间与 IP 等元信息弱化 */
.table-card :deep(.time-col) { color: var(--mb-text-3); font-size: var(--mb-fs-small); }

.table-footer {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-top: 16px;
}
</style>
