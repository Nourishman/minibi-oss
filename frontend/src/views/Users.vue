<template>
  <div class="page">
    <div class="page-header">
      <div>
        <h2 class="page-title">用户管理</h2>
        <div class="page-sub">管理系统登录用户与授权；超级管理员（admin）为内置账号，不可删除，拥有全部功能权限</div>
      </div>
      <el-button type="primary" @click="load"><AppIcon name="refresh" :size="14" style="margin-right: 5px; vertical-align: -2px" />刷新</el-button>
    </div>
    <div class="table-card">
      <el-table :data="users" v-loading="loading">
        <el-table-column label="用户" min-width="180">
          <template #default="{ row }">
            <div class="user-cell">
              <el-avatar :size="32" :src="row.avatar || undefined" class="user-avatar">{{ (row.username || '?')[0] }}</el-avatar>
              <span class="user-name">{{ row.username }}</span>
              <el-tag v-if="row.is_super" type="danger" size="small" effect="light" round>超级管理员</el-tag>
              <el-tag v-else-if="row.role === 'admin'" type="warning" size="small" effect="light" round>管理员</el-tag>
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="email" label="邮箱" min-width="200" />
        <el-table-column label="授权" min-width="220">
          <template #default="{ row }">
            <span v-if="row.role === 'admin'" class="tips">全部权限</span>
            <span v-else class="tips">{{ permSummary(row) }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="created_at" label="注册时间" width="150" class-name="time-col" />
        <el-table-column label="操作" width="200" align="center">
          <template #default="{ row }">
            <el-button v-if="row.role !== 'admin'" link type="primary" @click="openPerm(row)">授权</el-button>
            <el-button v-if="row.role !== 'admin'" link type="warning" @click="resetPwd(row)">重置密码</el-button>
            <el-tooltip v-if="row.is_super" content="超级管理员不可删除" placement="top">
              <el-button link type="info" disabled>删除</el-button>
            </el-tooltip>
            <el-button v-else link type="danger" @click="remove(row)">删除</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无用户" :image-size="100" />
        </template>
      </el-table>
    </div>

    <!-- 普通用户授权：模块菜单 + 报表细分权限 -->
    <el-dialog v-model="permDlg" :title="`用户授权 — ${permUser?.username || ''}`" width="640px">
      <el-form label-position="top">
        <el-form-item label="模块菜单">
          <el-checkbox-group v-model="permForm.menus">
            <el-checkbox v-for="(label, key) in MENU_LABELS" :key="key" :value="key">{{ label }}</el-checkbox>
          </el-checkbox-group>
        </el-form-item>

        <el-form-item label="报表权限">
          <div style="width: 100%">
            <div v-for="p in permForm.dashboards" :key="p.id" class="dash-perm-row">
              <span class="dp-name" :title="p.name">{{ p.name }}</span>
              <el-checkbox-group v-model="p.flags" size="small">
                <el-checkbox value="view">查看</el-checkbox>
                <el-checkbox value="edit">编辑</el-checkbox>
                <el-checkbox value="manage">管理</el-checkbox>
                <el-checkbox value="share">分享</el-checkbox>
              </el-checkbox-group>
              <el-button link type="danger" size="small" @click="removeDashPerm(p)">移除</el-button>
            </div>
            <el-select
              :model-value="''"
              placeholder="＋ 添加报表授权"
              class="dp-add"
              @change="addDashPerm"
            >
              <el-option v-for="d in availDashboards" :key="d.id" :value="d.id" :label="d.name" />
            </el-select>
            <div class="tips">
              编辑 = 可进编辑器修改；管理 = 可改名/删除；分享 = 可复制报表链接。勾选编辑/管理/分享时自动含查看。
            </div>
          </div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="permDlg = false">取消</el-button>
        <el-button type="primary" :loading="permSaving" @click="savePerm">保存授权</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import api from '../api'
import AppIcon from '../components/AppIcon.vue'
import { user } from '../store/user'

const MENU_LABELS = {
  dashboards: '报表中心',
  datasources: '数据源管理',
  datasets: '数据集',
  examples: 'SQL 示例',
  assistant: 'AI 助手',
  subs: '订阅推送',
  settings: '个人大模型配置',
}
const FLAG_LABELS = { view: '查看', edit: '编辑', manage: '管理', share: '分享' }

const users = ref([])
const loading = ref(false)
const permDlg = ref(false)
const permUser = ref(null)
const permForm = reactive({ menus: [], dashboards: [] })
const permSaving = ref(false)
const dashOptions = ref([])
const permCache = reactive({})

async function load() {
  loading.value = true
  try {
    users.value = await api.get('/auth/users')
    for (const u of users.value) {
      if (u.role !== 'admin') {
        try {
          permCache[u.id] = await api.get(`/auth/users/${u.id}/perm`)
        } catch {
          permCache[u.id] = null
        }
      }
    }
  } finally {
    loading.value = false
  }
}

function permSummary(row) {
  const p = permCache[row.id]
  if (!p) return '默认授权'
  const menus = (p.menus || []).map((m) => MENU_LABELS[m] || m).join('、') || '无'
  const ds = p.dashboard_perms || []
  return `${menus}；报表授权 ${ds.length} 项`
}

async function openPerm(row) {
  permUser.value = row
  const [p, dashes] = await Promise.all([api.get(`/auth/users/${row.id}/perm`), api.get('/dashboards')])
  permForm.menus = [...(p.menus || [])]
  permForm.dashboards = (p.dashboard_perms || []).map((x) => ({
    id: Number(x.id),
    name: dashes.find((d) => Number(d.id) === Number(x.id))?.name || `报表${x.id}`,
    flags: ['view', 'edit', 'manage', 'share'].filter((f) => x[f]),
  }))
  dashOptions.value = dashes
  permDlg.value = true
}

const availDashboards = computed(() =>
  dashOptions.value.filter((d) => !permForm.dashboards.some((p) => String(p.id) === String(d.id))),
)

function dashName(id) {
  return dashOptions.value.find((d) => Number(d.id) === Number(id))?.name || `报表${id}`
}

function addDashPerm(id) {
  if (!id || permForm.dashboards.some((p) => String(p.id) === String(id))) return
  permForm.dashboards.push({ id: Number(id), name: dashName(id), flags: ['view'] })
}

function removeDashPerm(p) {
  permForm.dashboards = permForm.dashboards.filter((x) => x !== p)
}

async function savePerm() {
  permSaving.value = true
  try {
    const perms = permForm.dashboards.map((x) => ({
      id: x.id,
      view: x.flags.includes('view'),
      edit: x.flags.includes('edit'),
      manage: x.flags.includes('manage'),
      share: x.flags.includes('share'),
    }))
    permCache[permUser.value.id] = await api.put(`/auth/users/${permUser.value.id}/perm`, {
      menus: permForm.menus,
      dashboard_perms: perms,
    })
    ElMessage.success('授权已保存')
    permDlg.value = false
  } finally {
    permSaving.value = false
  }
}

async function resetPwd(row) {
  const { value } = await ElMessageBox.prompt(
    `为「${row.username}」设置新的登录密码（至少 6 位），设置后原密码立即失效。`,
    '重置密码',
    {
      inputType: 'password',
      inputPattern: /\S{6,}/,
      inputErrorMessage: '密码至少 6 位',
    },
  )
  await api.put(`/auth/users/${row.id}/password`, { new_password: value })
  ElMessage.success('密码已重置')
}

async function remove(row) {
  await ElMessageBox.confirm(`确定删除用户「${row.username}」（${row.email}）？`, '删除用户', { type: 'warning' })
  await api.delete(`/auth/users/${row.id}`)
  ElMessage.success('已删除')
  load()
}

onMounted(load)
</script>

<style scoped>
.tips { color: var(--mb-text-3); font-size: var(--mb-fs-tiny); line-height: 1.6; }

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
.table-card :deep(.time-col) { color: var(--mb-text-3); }

.user-cell { display: flex; align-items: center; gap: 10px; }
.user-cell .user-avatar {
  border-radius: var(--mb-r-sm);
  background: var(--mb-primary-soft);
  color: var(--mb-primary);
  font-weight: 600;
  flex: none;
}
.user-name { font-weight: 500; color: var(--mb-text); }

/* 授权弹窗：报表权限行 */
.dash-perm-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 12px;
  border: 1px solid var(--mb-border);
  border-radius: var(--mb-r-sm);
  margin-bottom: 8px;
  background: var(--mb-surface-2);
  transition: border-color var(--mb-dur-fast) var(--mb-ease), background var(--mb-dur-fast) var(--mb-ease);
}
.dash-perm-row:hover { border-color: var(--mb-border-strong); background: var(--mb-surface); }
.dp-name {
  width: 150px;
  font-size: var(--mb-fs-small);
  color: var(--mb-text-2);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.dp-add { width: 100%; margin-top: 6px; }
</style>
