import { reactive } from 'vue'
import api, { clearToken, getToken } from '../api'
import { applyUiPrefs, setPersonalTheme } from './theme'

// 当前登录用户全局状态（menus/dashboard_perms 为授权信息，admin 不受限）
export const user = reactive({
  id: null,
  username: '',
  email: '',
  avatar: '',
  role: 'user',
  is_super: false,
  menus: [],
  dashboard_perms: [],
  no_password: false, // 集成免登自动建号：尚未设置登录密码
  ui_prefs: {}, // 个人界面偏好 {bg_color}
})

// 当前用户对某报表的细分权限；admin 恒为满权
export function dashPerm(id) {
  if (user.role === 'admin') return { view: true, edit: true, manage: true, share: true }
  return (
    (user.dashboard_perms || []).find((p) => String(p.id) === String(id)) || {
      view: false,
      edit: false,
      manage: false,
      share: false,
    }
  )
}

export const isAdmin = () => user.role === 'admin'
export const hasMenu = (key) => isAdmin() || (user.menus || []).includes(key)

// 登录后默认落地页：按授权菜单取第一个可用模块
export function homePath() {
  for (const k of ['dashboards', 'assistant', 'settings', 'datasources', 'datasets', 'examples']) {
    if (hasMenu(k)) return '/' + k
  }
  return '/login'
}

export async function loadUser() {
  if (!getToken()) return null
  try {
    const u = await api.get('/auth/me')
    setUser(u) // 统一走 setUser（内含界面偏好应用）
    return u
  } catch {
    return null
  }
}

export function setUser(u) {
  Object.assign(user, u)
  applyUiPrefs(user.ui_prefs)
  setPersonalTheme(user.ui_prefs?.theme || '')
}

export function logout() {
  clearToken()
  Object.assign(user, {
    id: null,
    username: '',
    email: '',
    avatar: '',
    role: 'user',
    is_super: false,
    menus: [],
    dashboard_perms: [],
    no_password: false,
    ui_prefs: {},
  })
  applyUiPrefs({})
  setPersonalTheme('')
  location.hash = '#/login'
}
