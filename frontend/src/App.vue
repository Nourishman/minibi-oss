<template>
  <!-- 登录页独立渲染（无侧边栏/顶栏） -->
  <router-view v-if="route.path === '/login'" />

  <el-container v-else class="app-shell">
    <el-aside
      :width="asideCollapsed ? '64px' : asideWidth + 'px'"
      class="app-aside"
      :class="{ collapsed: asideCollapsed, resizing: asideResizing }"
    >
      <div class="logo" :title="brand.app_name">
        <img v-if="brand.logo" :src="brand.logo" class="logo-img" alt="logo" />
        <span v-else class="logo-mark">
          <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
            <path d="M4 20V10" /><path d="M10 20V4" /><path d="M16 20v-7" /><path d="M22 20H2" />
          </svg>
        </span>
        <span class="logo-text">{{ brand.app_name }}</span>
      </div>
      <el-menu router :default-active="active">
        <el-tooltip v-for="m in visibleMenus" :key="m.key" :disabled="!asideCollapsed" :content="m.label" placement="right">
          <el-menu-item :index="'/' + m.key">
            <span v-if="customIcons[m.key] && !isIconName(customIcons[m.key])" class="menu-custom-icon">{{ customIcons[m.key] }}</span>
            <AppIcon v-else :name="customIcons[m.key] || m.key" />
            <span class="menu-text">{{ m.label }}</span>
          </el-menu-item>
        </el-tooltip>
      </el-menu>
      <div class="aside-collapse" :title="asideCollapsed ? '展开侧边栏' : '收起侧边栏'" @click="toggleAside">
        {{ asideCollapsed ? '»' : '«' }}
      </div>
      <div class="aside-footer">{{ asideFooter() }}</div>
      <div v-if="!asideCollapsed" class="aside-resize" title="拖拽调整宽度" @mousedown.prevent="startResize"></div>
    </el-aside>
    <el-container>
      <el-alert
        v-if="user.no_password"
        type="warning"
        :closable="false"
        show-icon
        style="flex: none"
      >
        <template #title>
          <span style="color: #f56c6c; font-weight: 600">
            首次登录，当前账户没有密码，请点击右上角头像 -&gt; [个人资料]更改密码
          </span>
        </template>
      </el-alert>
      <el-header class="app-header" height="48px">
        <span class="header-title">{{ pageTitle }}</span>
        <el-dropdown trigger="click" @command="onUserCommand">
          <div class="user-chip" title="点击编辑名称 / 修改头像">
            <el-avatar :size="28" :src="user.avatar || undefined">{{ (user.username || '?')[0] }}</el-avatar>
            <span class="user-name">{{ user.username }}</span>
          </div>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item command="profile">个人资料</el-dropdown-item>
              <el-dropdown-item v-if="isAdmin()" command="users">用户管理</el-dropdown-item>
              <el-dropdown-item command="logout" divided>退出登录</el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
      </el-header>
      <el-main class="app-main">
        <router-view v-slot="{ Component }">
          <transition name="mb-fade" mode="out-in">
            <component :is="Component" />
          </transition>
        </router-view>
      </el-main>
    </el-container>
    <Watermark v-if="user.id" />
    <FloatingAI v-if="hasMenu('assistant')" />
  </el-container>

  <!-- 个人资料：编辑名称 / 修改头像 -->
  <el-dialog v-model="profileDlg" title="个人资料" width="420px">
    <div class="pf-avatar-row">
      <el-avatar :size="64" :src="user.avatar || undefined">{{ (user.username || '?')[0] }}</el-avatar>
      <el-upload :show-file-list="false" accept=".png,.jpg,.jpeg,.gif,.webp" :http-request="uploadAvatar">
        <el-button size="small">更换头像</el-button>
      </el-upload>
    </div>
    <el-form label-width="70px" style="margin-top: 16px">
      <el-form-item label="登录邮箱">
        <el-input :model-value="user.email" disabled />
      </el-form-item>
      <el-form-item label="显示名称">
        <el-input v-model="profileName" maxlength="50" show-word-limit placeholder="请输入名称" />
      </el-form-item>
    </el-form>
    <el-divider content-position="left">修改密码</el-divider>
    <el-form label-width="82px">
      <el-form-item label="当前密码">
        <el-input
          v-model="pwdForm.old"
          type="password"
          show-password
          :placeholder="user.no_password ? '首次设置密码，无需填写' : '改密码时必填'"
        />
      </el-form-item>
      <el-form-item label="新密码">
        <el-input v-model="pwdForm.new" type="password" show-password placeholder="至少 6 位，不修改请留空" />
      </el-form-item>
      <el-form-item label="确认新密码">
        <el-input v-model="pwdForm.confirm" type="password" show-password />
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="profileDlg = false">取消</el-button>
      <el-button type="primary" :loading="savingProfile" @click="saveProfile">保存</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import api, { getToken } from './api'
import { brand, loadBrand } from './store/theme'
import { hasMenu, isAdmin, loadUser, logout, setUser, user } from './store/user'
import { DEFAULT_MENUS, MENU_ORDER, asideFooter, menuMeta } from './utils/menuMeta'
import { isIconName } from './utils/iconNames'
import AppIcon from './components/AppIcon.vue'
import FloatingAI from './components/FloatingAI.vue'
import Watermark from './components/Watermark.vue'

const route = useRoute()
const active = computed(() => '/' + (route.path.split('/')[1] || 'dashboards'))
const visibleMenus = computed(() => MENU_ORDER.filter((k) => hasMenu(k)).map(menuMeta))
// 管理员在系统设置里自定义过的图标（emoji/字符）优先，否则用内置 SVG 图标
const customIcons = computed(() =>
  Object.fromEntries((brand.menu_items || []).filter((i) => i.icon).map((i) => [i.key, i.icon])),
)

// 侧边栏收缩：收起后仅图标，悬停弹出菜单名；偏好存 localStorage
const asideCollapsed = ref(localStorage.getItem('minibi_aside_collapsed') === '1')
function toggleAside() {
  asideCollapsed.value = !asideCollapsed.value
  localStorage.setItem('minibi_aside_collapsed', asideCollapsed.value ? '1' : '0')
}

// 侧边栏拖拽调宽：右缘悬停出现拖拽条，140-420px，宽度持久化
const asideWidth = ref(Math.min(420, Math.max(140, Number(localStorage.getItem('minibi_aside_width')) || 200)))
const asideResizing = ref(false)

function startResize(e) {
  const startX = e.clientX
  const startW = asideWidth.value
  asideResizing.value = true
  const onMove = (ev) => {
    asideWidth.value = Math.min(420, Math.max(140, startW + ev.clientX - startX))
  }
  const onUp = () => {
    document.removeEventListener('mousemove', onMove)
    document.removeEventListener('mouseup', onUp)
    asideResizing.value = false
    localStorage.setItem('minibi_aside_width', String(asideWidth.value))
  }
  document.addEventListener('mousemove', onMove)
  document.addEventListener('mouseup', onUp)
}
const pageTitle = computed(() => {
  const k = route.path.split('/')[1]
  const extra = { editor: '报表编辑', view: '报表查看' }
  if (extra[k]) return extra[k]
  return DEFAULT_MENUS.some((m) => m.key === k) ? menuMeta(k).label : ''
})

/* ---------- 个人资料 ---------- */
const profileDlg = ref(false)
const profileName = ref('')
const savingProfile = ref(false)
const pwdForm = reactive({ old: '', new: '', confirm: '' })

function onUserCommand(cmd) {
  if (cmd === 'logout') return logout()
  if (cmd === 'users') return (location.hash = '#/users')
  profileName.value = user.username
  Object.assign(pwdForm, { old: '', new: '', confirm: '' })
  profileDlg.value = true
}

async function saveProfile() {
  const name = profileName.value.trim()
  if (!name) return ElMessage.warning('名称不能为空')
  const changingPwd = pwdForm.old || pwdForm.new || pwdForm.confirm
  if (changingPwd) {
    if (!user.no_password && !pwdForm.old) return ElMessage.warning('请输入当前密码')
    if (pwdForm.new.length < 6) return ElMessage.warning('新密码至少 6 位')
    if (pwdForm.new !== pwdForm.confirm) return ElMessage.warning('两次输入的新密码不一致')
  }
  savingProfile.value = true
  try {
    if (name !== user.username) setUser(await api.put('/auth/profile', { username: name }))
    if (changingPwd) {
      const res = await api.put('/auth/password', { old_password: pwdForm.old, new_password: pwdForm.new })
      setUser(res.user)
      ElMessage.success('密码已设置，下次登录可用账号密码登录')
    } else {
      ElMessage.success('已更新')
    }
    profileDlg.value = false
  } finally {
    savingProfile.value = false
  }
}

async function uploadAvatar({ file }) {
  const fd = new FormData()
  fd.append('file', file)
  const resp = await fetch('/api/auth/avatar', {
    method: 'POST',
    headers: { Authorization: `Bearer ${getToken()}` },
    body: fd,
  })
  const data = await resp.json()
  if (!resp.ok) return ElMessage.error(data.detail || '头像上传失败')
  setUser(data)
  ElMessage.success('头像已更新')
}

onMounted(() => {
  loadBrand()
  loadUser()
})
</script>
