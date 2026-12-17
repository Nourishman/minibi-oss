import { computed, reactive, ref, watch } from 'vue'
import api from '../api'

const DEFAULT_FAVICON =
  "data:image/svg+xml," +
  encodeURIComponent(
    "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'><defs><linearGradient id='g' x1='0' y1='0' x2='1' y2='1'><stop offset='0' stop-color='#8183f8'/><stop offset='1' stop-color='#5b4ce4'/></linearGradient></defs><rect width='64' height='64' rx='14' fill='url(#g)'/><g stroke='#fff' stroke-width='5' stroke-linecap='round'><path d='M18 46V30'/><path d='M32 46V18'/><path d='M46 46V26'/></g></svg>",
  )

// 全局品牌与皮肤状态（settings 页修改后全应用实时生效）
export const brand = reactive({
  app_name: 'MiniBI',
  logo: '',
  theme: 'light',
  welcome: '',
  quick_asks: [],
  menu_items: [],
  aside_footer: '',
})

const systemDark = ref(window.matchMedia('(prefers-color-scheme: dark)').matches)

// 个人皮肤偏好：空 = 跟随管理员设置的全局皮肤
export const personalTheme = ref('')
export function setPersonalTheme(t) {
  personalTheme.value = t || ''
}

const effectiveTheme = computed(() => personalTheme.value || brand.theme)
export const darkMode = computed(
  () => effectiveTheme.value === 'dark' || (effectiveTheme.value === 'auto' && systemDark.value),
)

// 有效主题（个人偏好/全局设置/系统偏好）变化时自动应用 dark class
watch(darkMode, () => applyTheme())

function applyTheme() {
  applyNarrow()
  document.documentElement.classList.toggle('dark', darkMode.value)
  document.title = brand.app_name || 'MiniBI'
  let link = document.querySelector("link[rel~='icon']")
  if (!link) {
    link = document.createElement('link')
    link.rel = 'icon'
    document.head.appendChild(link)
  }
  link.href = brand.logo || DEFAULT_FAVICON
}

// 窄屏断点：≤768px 时给 html 加 narrow class（侧边栏收起为图标、报表单列堆叠）
const narrowQuery = window.matchMedia('(max-width: 768px)')
export const isNarrow = ref(narrowQuery.matches)
function applyNarrow() {
  document.documentElement.classList.toggle('narrow', narrowQuery.matches)
  isNarrow.value = narrowQuery.matches
}
narrowQuery.addEventListener('change', applyNarrow)

let brandLoaded = false
let mediaBound = false

export async function loadBrand(force = false) {
  if (brandLoaded && !force) return
  try {
    const s = await api.get('/system/settings')
    Object.assign(brand, s)
    brandLoaded = true
  } catch {
    /* 后端不可用时保持默认 */
  }
  applyTheme()
  if (!mediaBound) {
    mediaBound = true
    window
      .matchMedia('(prefers-color-scheme: dark)')
      .addEventListener('change', (e) => {
        systemDark.value = e.matches
        applyTheme()
      })
  }
}

export async function saveBrand(payload) {
  const s = await api.put('/system/settings', payload)
  Object.assign(brand, s)
  applyTheme()
  return s
}

// 个人界面偏好：背景颜色（仅亮色模式生效，暗色保持深色）
export function applyUiPrefs(prefs) {
  const c = (prefs && prefs.bg_color) || ''
  document.documentElement.style.setProperty('--minibi-bg', c)
}
