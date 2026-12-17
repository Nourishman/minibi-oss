// 侧边栏菜单元数据：默认定义 + 管理员自定义覆盖（系统设置里配置，实时生效）
import { brand } from '../store/theme'

// 侧边栏菜单的唯一定义处：新增页签时只需在这里加一行，
// 侧边栏顺序、页面标题、系统设置的「侧边栏菜单」自定义列表都会自动带上。
// icon 留空 = 使用内置 SVG 图标（AppIcon 按 key 匹配）；管理员可填字符图标覆盖
export const DEFAULT_MENUS = [
  { key: 'dashboards', icon: '', label: '报表中心' },
  { key: 'datasources', icon: '', label: '数据源管理' },
  { key: 'datasets', icon: '', label: '数据集' },
  { key: 'examples', icon: '', label: 'SQL 示例' },
  { key: 'assistant', icon: '', label: 'AI 助手' },
  { key: 'users', icon: '', label: '用户管理' },
  { key: 'audit', icon: '', label: '审计日志' },
  { key: 'subs', icon: '', label: '订阅推送' },
  { key: 'settings', icon: '', label: '系统设置' },
]

export const MENU_ORDER = DEFAULT_MENUS.map((m) => m.key)

export const DEFAULT_FOOTER = '轻量级智能 BI 平台'

export function menuMeta(key) {
  const d = DEFAULT_MENUS.find((m) => m.key === key) || { icon: '', label: key }
  const c = (brand.menu_items || []).find((m) => m.key === key)
  return { key, icon: c?.icon || d.icon, label: c?.label || d.label }
}

export function asideFooter() {
  return brand.aside_footer || DEFAULT_FOOTER
}
