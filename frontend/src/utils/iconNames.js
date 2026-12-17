// AppIcon 内置图标目录：供图标选择器分组展示、校验自定义图标名
// 新增图标时在 AppIcon.vue 注册后，同步加到这里
export const ICON_GROUPS = [
  {
    title: '图表',
    icons: [
      'chart-line', 'chart-bar', 'chart-stackbar', 'chart-area', 'chart-pie', 'chart-rose',
      'chart-radar', 'chart-scatter', 'chart-bubble', 'chart-funnel', 'gauge', 'calendar',
      'sankey', 'sunburst', 'treemap', 'wordcloud', 'rank', 'kpi', 'table', 'text',
    ],
  },
  {
    title: '数据',
    icons: ['datasources', 'datasets', 'examples', 'doc', 'copy', 'tag', 'search', 'clock'],
  },
  {
    title: '智能',
    icons: ['assistant', 'robot', 'cpu', 'plug', 'bulb', 'wrench'],
  },
  {
    title: '协作',
    icons: ['users', 'chat', 'subs', 'mail', 'feather', 'bell', 'bookmark', 'print', 'download'],
  },
  {
    title: '系统',
    icons: [
      'dashboards', 'audit', 'settings', 'menu', 'shield', 'link', 'palette', 'contrast',
      'sun', 'moon', 'monitor', 'edit', 'trash', 'warning', 'alert-circle', 'info', 'back', 'refresh',
    ],
  },
]

export const ICON_NAMES = new Set(ICON_GROUPS.flatMap((g) => g.icons))

// 判断字符串是否为内置图标名（否则按字符图标/emoji 渲染）
export function isIconName(s) {
  return !!s && ICON_NAMES.has(s)
}
