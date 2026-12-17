// 水印：admin 在系统设置配置 {enabled, text, opacity}；text 支持动态 token
import { user } from '../store/user'

export function resolveWatermarkText(wm) {
  const text = (wm?.text || '').trim()
  if (!wm?.enabled || !text) return ''
  const now = new Date()
  const pad = (n) => String(n).padStart(2, '0')
  const date = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`
  return text
    .replace(/\{user\}/g, user.username || '')
    .replace(/\{datetime\}/g, `${date} ${pad(now.getHours())}:${pad(now.getMinutes())}`)
    .replace(/\{date\}/g, date)
    .trim()
}

function escapeXml(s) {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')
}

// 平铺水印背景（SVG data URL），供页面水印层使用
export function watermarkSvgUrl(text, dark) {
  if (!text) return ''
  const fill = dark ? '#aab4c4' : '#5a6478'
  const svg =
    `<svg xmlns='http://www.w3.org/2000/svg' width='280' height='160'>` +
    `<text x='140' y='80' transform='rotate(-22 140 80)' fill='${fill}' font-size='13' font-family='sans-serif' text-anchor='middle'>${escapeXml(text)}</text>` +
    `</svg>`
  return `url("data:image/svg+xml;utf8,${encodeURIComponent(svg)}")`
}
