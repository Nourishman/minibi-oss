// Markdown 统一渲染：marked 解析 + DOMPurify 消毒，防止 AI 输出/文本组件中的 XSS
import { marked } from 'marked'
import DOMPurify from 'dompurify'

export function md(s) {
  try {
    return DOMPurify.sanitize(marked.parse(s || ''), {
      FORBID_TAGS: ['style', 'form', 'input', 'iframe', 'object', 'embed'],
      FORBID_ATTR: ['onerror', 'onclick', 'onload'],
    })
  } catch {
    return ''
  }
}
