import { createRouter, createWebHashHistory } from 'vue-router'
import { getToken, setToken } from '../api'
import { dashPerm, hasMenu, homePath, isAdmin, loadUser, setUser, user } from '../store/user'

const routes = [
  { path: '/', redirect: '/dashboards' },
  { path: '/login', component: () => import('../views/Login.vue') },
  { path: '/dashboards', component: () => import('../views/Dashboards.vue') },
  { path: '/datasources', component: () => import('../views/DataSources.vue') },
  { path: '/datasets', component: () => import('../views/Datasets.vue') },
  { path: '/examples', component: () => import('../views/Examples.vue') },
  { path: '/editor/:id', component: () => import('../views/Editor.vue') },
  { path: '/view/:id', component: () => import('../views/DashboardView.vue') },
  { path: '/assistant', component: () => import('../views/Assistant.vue') },
  { path: '/subs', component: () => import('../views/Subscriptions.vue') },
  { path: '/users', component: () => import('../views/Users.vue') },
  { path: '/audit', component: () => import('../views/AuditLogs.vue') },
  { path: '/settings', component: () => import('../views/Settings.vue') },
]

const router = createRouter({
  history: createWebHashHistory(),
  routes,
})

// 路由与模块菜单的对应关系
const MENU_OF = {
  dashboards: 'dashboards',
  view: 'dashboards',
  datasources: 'datasources',
  datasets: 'datasets',
  examples: 'examples',
  assistant: 'assistant',
  subs: 'subs',
  settings: 'settings',
}

// 集成免登（iframe）：第三方系统带入 sso_user/sso_ts/sso_sign 签名参数时自动登录
router.beforeEach(async (to) => {
  const search = new URLSearchParams(location.search)
  const ssoUser = (to.query.sso_user || search.get("sso_user") || "").toString()
  if (ssoUser) {
    const ssoTs = (to.query.sso_ts || search.get("sso_ts") || "").toString()
    const ssoSign = (to.query.sso_sign || search.get("sso_sign") || "").toString()
    const body = { user: ssoUser, ts: ssoTs, sign: ssoSign }
    try {
      const resp = await fetch("/api/auth/sso", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      })
      if (resp.ok) {
        const res = await resp.json()
        setToken(res.token)
        setUser(res.user)
      }
    } catch {
      /* 免登失败走正常登录流程 */
    }
    // 清除 sso 参数，避免残留在地址里
    history.replaceState(null, "", location.pathname + location.hash.split("?")[0])
    return { path: to.path, query: {}, replace: true }
  }
  if (to.path !== '/login' && !getToken()) return '/login'
  if (getToken() && !user.id) await loadUser()
  if (to.path === '/login') return getToken() && user.id ? homePath() : true
  if (!user.id) return '/login'
  const seg = to.path.split('/')[1]
  if (seg === 'users' || seg === 'audit') return isAdmin() ? true : homePath()
  if (seg === 'editor') {
    // 编辑器：admin 或该报表有 编辑/管理 权限
    if (isAdmin()) return true
    const p = dashPerm(to.params.id)
    return p.edit || p.manage ? true : homePath()
  }
  const need = MENU_OF[seg]
  if (need && !hasMenu(need)) return homePath()
  return true
})

export default router
