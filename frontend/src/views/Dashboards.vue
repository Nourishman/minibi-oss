<template>
  <div class="page">
    <div class="page-header">
      <div>
        <h2 class="page-title">报表中心</h2>
        <div class="page-sub">团队所有分析报表的入口——点击标题查看，或进入编辑器继续完善</div>
      </div>
      <el-button v-if="isAdmin()" type="primary" @click="createDash">＋ 新建报表</el-button>
    </div>

    <div class="card-grid">
      <el-card v-for="d in list" :key="d.id" class="dash-card" shadow="hover">
        <div class="dash-cover">
          <span class="dash-icon"><AppIcon name="dashboards" :size="34" /></span>
        </div>
        <div class="dash-body">
          <div class="dash-title" @click="$router.push(`/view/${d.id}`)">
            {{ d.name }}
            <el-tag v-if="d.name === '销售经营看板'" size="small" type="success" style="margin-left: 6px">示例</el-tag>
          </div>
          <div class="dash-desc">{{ d.description || '暂无描述' }}</div>
          <div class="dash-time">更新于 {{ (d.updated_at || '').replace('T', ' ').slice(0, 19) }}</div>
          <div class="dash-ops">
            <el-button v-if="dashPerm(d.id).edit || dashPerm(d.id).manage" size="small" type="primary" @click="$router.push(`/editor/${d.id}`)">编辑</el-button>
            <el-button size="small" @click="$router.push(`/view/${d.id}`)">查看</el-button>
            <el-dropdown v-if="isAdmin() || dashPerm(d.id).manage" trigger="click" @command="(c) => onCardCommand(c, d)">
              <el-button size="small">更多 ⌄</el-button>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item v-if="isAdmin()" command="copy"><AppIcon name="copy" :size="14" style="margin-right: 6px; vertical-align: -2px" />复制</el-dropdown-item>
                  <el-dropdown-item v-if="dashPerm(d.id).manage" command="rename"><AppIcon name="edit" :size="14" style="margin-right: 6px; vertical-align: -2px" />改名</el-dropdown-item>
                  <el-dropdown-item v-if="dashPerm(d.id).manage" command="desc"><AppIcon name="doc" :size="14" style="margin-right: 6px; vertical-align: -2px" />描述</el-dropdown-item>
                  <el-dropdown-item v-if="dashPerm(d.id).manage" command="del" divided><AppIcon name="trash" :size="14" style="margin-right: 6px; vertical-align: -2px" />删除</el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
          </div>
        </div>
      </el-card>
      <el-empty v-if="!list.length" :description="isAdmin() ? '还没有报表，点击右上角新建' : '暂无可查看的报表，请联系管理员授权'" class="dash-empty" />
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import api from '../api'
import { ElMessage, ElMessageBox } from 'element-plus'
import AppIcon from '../components/AppIcon.vue'
import { dashPerm, isAdmin } from '../store/user'

const router = useRouter()
const list = ref([])

async function load() {
  list.value = await api.get('/dashboards')
}

async function createDash() {
  const { value } = await ElMessageBox.prompt('请输入报表名称', '新建报表', { inputValue: '未命名报表' })
  const d = await api.post('/dashboards', { name: value, layout: { version: 1, grid: { cols: 12, rowHeight: 30 }, items: [] } })
  router.push(`/editor/${d.id}`)
}

async function copyDash(d) {
  const { value } = await ElMessageBox.prompt('新报表名称', '复制报表', { inputValue: d.name + ' - 副本' })
  await api.post('/dashboards', { name: value, description: d.description, layout: d.layout ? JSON.parse(d.layout) : null })
  ElMessage.success('已复制')
  load()
}

async function renameDash(d) {
  const { value } = await ElMessageBox.prompt('新名称', '重命名', { inputValue: d.name })
  await api.put(`/dashboards/${d.id}`, { name: value })
  load()
}

function onCardCommand(cmd, d) {
  if (cmd === 'copy') return copyDash(d)
  if (cmd === 'rename') return renameDash(d)
  if (cmd === 'desc') return editDesc(d)
  if (cmd === 'del') return removeDash(d)
}

async function editDesc(d) {
  const { value } = await ElMessageBox.prompt('报表描述（展示在报表中心卡片与查看页顶部）', '编辑描述', {
    inputValue: d.description || '',
    inputType: 'textarea',
  })
  await api.put(`/dashboards/${d.id}`, { name: d.name, description: value })
  ElMessage.success('描述已保存')
  load()
}

async function removeDash(d) {
  await ElMessageBox.confirm(`确定删除报表「${d.name}」？`, '删除确认', { type: 'warning' })
  await api.delete(`/dashboards/${d.id}`)
  ElMessage.success('已删除')
  load()
}

onMounted(load)
</script>

<style scoped>
.dash-card {
  width: 340px;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  transition:
    translate var(--mb-dur) var(--mb-ease),
    box-shadow var(--mb-dur) var(--mb-ease),
    border-color var(--mb-dur) var(--mb-ease);
}
/* 用 translate 而非 transform：全局 .card-grid 入场动画的 fill-mode 会锁定 transform */
.card-grid .dash-card:hover {
  translate: 0 -3px;
  box-shadow: var(--mb-shadow-md);
  border-color: var(--mb-border-strong);
}
.dash-card :deep(.el-card__body) {
  display: flex;
  flex-direction: column;
  flex: 1;
  min-height: 0;
  padding: 0;
}

.dash-cover {
  position: relative;
  height: 112px;
  flex: none;
  display: flex;
  align-items: center;
  justify-content: center;
  background:
    radial-gradient(90% 130% at 85% 0%, var(--mb-primary-soft), transparent 60%),
    linear-gradient(150deg, var(--mb-primary-soft), var(--mb-primary-softer) 75%);
  border-bottom: 1px solid var(--mb-border);
}
.dash-icon {
  width: 60px;
  height: 60px;
  display: grid;
  place-items: center;
  color: var(--mb-primary);
  background: var(--mb-surface);
  border: 1px solid var(--mb-border);
  border-radius: var(--mb-r-lg);
  box-shadow: var(--mb-shadow-sm);
  transition:
    transform var(--mb-dur) var(--mb-ease-spring),
    box-shadow var(--mb-dur) var(--mb-ease);
}
.dash-card:hover .dash-icon {
  transform: scale(1.08) rotate(-4deg);
  box-shadow: var(--mb-shadow-md);
}

.dash-body {
  display: flex;
  flex-direction: column;
  flex: 1;
  min-height: 0;
  padding: 16px 18px 14px;
}
.dash-title {
  display: flex;
  align-items: center;
  font-size: var(--mb-fs-title);
  font-weight: 600;
  letter-spacing: -0.01em;
  color: var(--mb-text);
  cursor: pointer;
  transition: color var(--mb-dur-fast) var(--mb-ease);
}
.dash-title:hover { color: var(--mb-primary); }
.dash-desc {
  color: var(--mb-text-3);
  font-size: var(--mb-fs-small);
  line-height: 1.6;
  margin: 6px 0 10px;
  min-height: 21px;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.dash-time {
  color: var(--mb-text-3);
  font-size: var(--mb-fs-tiny);
  letter-spacing: 0.02em;
  margin-bottom: 12px;
}
.dash-ops {
  display: flex;
  gap: 8px;
  margin-top: auto;
  padding-top: 12px;
  border-top: 1px solid var(--mb-border);
}
.dash-ops > * { flex: 1; min-width: 0; }
.dash-ops .el-button {
  width: 100%;
  margin: 0 !important;
  padding-left: 0;
  padding-right: 0;
}

.dash-empty { width: 100%; margin-top: 60px; }
</style>
